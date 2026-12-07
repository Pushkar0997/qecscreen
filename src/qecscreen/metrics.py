"""Ranking metrics over codes: Spearman, Recall@k, NDCG@k, and bootstrap intervals (M0/M1).

**Orientation, pinned (owner, 2026-10-01).** Every score is "higher =
predicted better". Φ (``phi_from_d_upper``) is used as it is. The model's
score is ``-pred_log10_ler``, column ``MODEL_SCORE`` (``with_model_score``).
The truth ranking is ascending in each row's ranking value (``ranking_value``):
``true_ler``, or ``true_ler_ub`` for a censored row (D-035, CONTRACT INV-3).

Every metric returns a ``RankingMetric``: its value, the number of censored
rows in its input, and its value with censored rows excluded (D-035).

Every entry point first checks that its input has one ``protocol_hash`` and
no null one (INV-6): rows measured under different protocols are never ranked
together.

``recall_at_k`` and ``ndcg_at_k`` handle ties at cut-offs by expectation under
uniformly random tie-breaking, so neither depends on row order or ``code_id``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from qecscreen.protocol import assert_single_protocol

__all__ = [
    "BOOTSTRAP_RESAMPLES",
    "ENTRY_POINTS",
    "MODEL_SCORE",
    "PHI_SCORE",
    "BootstrapComparison",
    "Interval",
    "RankingMetric",
    "RefitBootstrapComparison",
    "bootstrap_compare",
    "ranking_value",
    "recall_at_k",
    "spearman",
    "with_model_score",
]

# Every public ranking/evaluation entry point guarded by _check_protocol (INV-6).
ENTRY_POINTS = (
    "spearman",
    "recall_at_k",
    "bootstrap_compare",
    "ndcg_at_k",
    "refit_bootstrap_compare",
    "per_family_metrics",
)

BOOTSTRAP_RESAMPLES = 1_000  # tasks.md M0-METRIC-02
MODEL_SCORE = "pred_score"  # -pred_log10_ler: a prediction, so pred_-prefixed (INV-1)
PHI_SCORE = "phi_from_d_upper"


@dataclass(frozen=True)
class RankingMetric:
    """A metric's value, the censored rows it ranked, and its value without them (D-035).

    ``value_censored_excluded`` is null when the metric is undefined on the
    non-censored rows alone (fewer than two, or a constant column).
    """

    value: float
    n_censored: int
    value_censored_excluded: float | None


def _check_protocol(frame: pd.DataFrame) -> str:
    """INV-6: one ``protocol_hash``, and none null (a null set of hashes would pass as one)."""
    hashes = frame["protocol_hash"]
    if hashes.isna().any():
        raise ValueError("a row has a null protocol_hash; it cannot be ranked (CONTRACT INV-6)")
    return assert_single_protocol(hashes)


def ranking_value(frame: pd.DataFrame) -> pd.Series:
    """The truth ranking's key, ascending = better: ``true_ler``, or ``true_ler_ub`` if censored (D-035).

    Refuses a row that breaks INV-3's shape: a censored row with a non-null
    ``true_ler`` or no finite ``true_ler_ub``, a non-censored row without a
    finite ``true_ler``.
    """
    censored = frame["censored"]
    if censored.isna().any() or censored.dtype != bool:
        raise ValueError("censored must be a non-null bool column (INV-3)")
    ler = frame["true_ler"].astype("float64")
    ub = frame["true_ler_ub"].astype("float64")
    if ler[censored].notna().any():
        raise ValueError("a censored row has a true_ler; INV-3 stores it as null")
    if not np.isfinite(ub[censored]).all():
        raise ValueError("a censored row has no finite true_ler_ub to rank by (D-035)")
    if not np.isfinite(ler[~censored]).all():
        raise ValueError("a non-censored row has no finite true_ler")
    return ler.where(~censored, ub)


def with_model_score(frame: pd.DataFrame) -> pd.DataFrame:
    """``frame`` with ``MODEL_SCORE`` = ``-pred_log10_ler``: higher = predicted better."""
    return frame.assign(**{MODEL_SCORE: -frame["pred_log10_ler"].astype("float64")})


def _score(frame: pd.DataFrame, score_col: str) -> np.ndarray:
    score = frame[score_col].to_numpy(dtype="float64")
    if not np.isfinite(score).all():
        raise ValueError(f"{score_col} has a null or non-finite score")
    return score


def _spearman_rho(truth: np.ndarray, score: np.ndarray) -> float | None:
    """Spearman's rho between ``score`` and ``-truth``: Pearson on average ranks; null if undefined."""
    if len(truth) < 2:
        return None
    a, b = rankdata(score), rankdata(-truth)
    a, b = a - a.mean(), b - b.mean()
    denom = np.sqrt((a * a).sum() * (b * b).sum())
    if denom == 0:
        return None
    return float((a * b).sum() / denom)


def spearman(frame: pd.DataFrame, score_col: str) -> RankingMetric:
    """Spearman's rho between ``score_col`` and the negated ranking value; 1 = the true order.

    Ties take average ranks (scipy's ``rankdata``), on both sides. Raises if
    rho is undefined on the whole frame (fewer than two rows, or a constant
    score or truth).
    """
    _check_protocol(frame)
    truth = ranking_value(frame).to_numpy()
    score = _score(frame, score_col)
    rho = _spearman_rho(truth, score)
    if rho is None:
        raise ValueError(f"Spearman is undefined on these {len(frame)} rows (too few, or a constant column)")
    kept = ~frame["censored"].to_numpy()
    return RankingMetric(
        value=rho,
        n_censored=int((~kept).sum()),
        value_censored_excluded=_spearman_rho(truth[kept], score[kept]),
    )


def _top_m_probability(key: np.ndarray, m: int) -> np.ndarray:
    """Each row's probability of being among the ``m`` smallest ``key`` values, ties broken uniformly at random.

    A row strictly below the cut-off value is in with probability 1. A row in
    the tie group at the cut-off is in with probability (slots left) / (group
    size). Any other row is out. ``m`` must not exceed the row count.
    """
    cutoff = np.sort(key)[m - 1]
    better = key < cutoff
    tied = key == cutoff
    return np.where(better, 1.0, np.where(tied, (m - better.sum()) / tied.sum(), 0.0))


def _recall(truth: np.ndarray, score: np.ndarray, k: int, top_n: int) -> float | None:
    """Expected |true top-``top_n`` ∩ score top-``k``| / ``top_n``; null if fewer than ``max(k, top_n)`` rows.

    The two tie-breaks are independent, so the expectation is
    Σ P(row in true top-n) × P(row in score top-k), divided by ``top_n``.
    """
    if len(truth) < max(k, top_n):
        return None
    p_true = _top_m_probability(truth, top_n)  # ranking value ascending = better
    p_score = _top_m_probability(-score, k)  # score descending = better
    return float((p_true * p_score).sum() / top_n)


def recall_at_k(frame: pd.DataFrame, score_col: str, k: int = 30, top_n: int = 10) -> RankingMetric:
    """Recall@``k``-of-top-``top_n``: the share of the true top-``top_n`` that ``score_col``'s top ``k`` holds.

    The true top-``top_n`` is the ``top_n`` smallest ranking values
    (``ranking_value``, censored rows by ``true_ler_ub``, D-035); the score's
    top ``k`` is its ``k`` largest scores. Ties at either cut-off are broken
    uniformly at random, independently on the two sides, and the result is
    the expected recall (owner, 2026-10-01), so it does not depend on row
    order or on ``code_id``. Raises if the frame has fewer than
    ``max(k, top_n)`` rows; the censored-excluded value is null then.
    """
    _check_protocol(frame)
    if k < 1 or top_n < 1:
        raise ValueError(f"k and top_n must be >= 1; got k={k}, top_n={top_n}")
    truth = ranking_value(frame).to_numpy()
    score = _score(frame, score_col)
    recall = _recall(truth, score, k, top_n)
    if recall is None:
        raise ValueError(f"Recall@{k}-of-top-{top_n} is undefined on {len(frame)} rows (fewer than {max(k, top_n)})")
    kept = ~frame["censored"].to_numpy()
    return RankingMetric(
        value=recall,
        n_censored=int((~kept).sum()),
        value_censored_excluded=_recall(truth[kept], score[kept], k, top_n),
    )


def _ndcg(truth: np.ndarray, score: np.ndarray, k: int) -> float | None:
    """Expected NDCG@``k`` with inverse-rank relevance ``1 / rank(truth)`` under random tie-breaking."""
    n = len(truth)
    if n < 2:
        return None
    k_eff = min(k, n)
    # Inverse average-rank relevance: best (smallest truth) gets relevance 1.0, tie-safe.
    rel = 1.0 / rankdata(truth, method="average")
    discounts = 1.0 / np.log2(np.arange(2, k_eff + 2, dtype="float64"))

    # Expected discount for each item under uniformly random tie-breaking of score (descending).
    order = np.argsort(-score, kind="mergesort")
    sorted_score = score[order]
    exp_discount = np.zeros(n, dtype="float64")
    pos = 0
    while pos < n:
        end = pos + 1
        while end < n and sorted_score[end] == sorted_score[pos]:
            end += 1
        if pos < k_eff:
            group_disc = float(discounts[pos : min(end, k_eff)].sum())
            exp_discount[order[pos:end]] = group_disc / (end - pos)
        pos = end

    dcg = float((rel * exp_discount).sum())
    idcg = float((np.sort(rel)[::-1][:k_eff] * discounts).sum())
    if idcg <= 0.0:
        return None
    return float(dcg / idcg)


def ndcg_at_k(frame: pd.DataFrame, score_col: str, k: int = 30) -> RankingMetric:
    """NDCG@``k`` using inverse-rank relevance over ``ranking_value`` (M1-EVAL-01, INV-6).

    Higher ``score_col`` is predicted better; ties in ``score_col`` are broken
    by exact expectation over uniformly random permutations, so the metric is
    invariant to row order. Raises if ``k < 1`` or fewer than 2 rows.
    """
    _check_protocol(frame)
    if k < 1:
        raise ValueError(f"k must be >= 1; got k={k}")
    truth = ranking_value(frame).to_numpy()
    score = _score(frame, score_col)
    val = _ndcg(truth, score, k)
    if val is None:
        raise ValueError(f"NDCG@{k} is undefined on {len(frame)} rows (fewer than 2)")
    kept = ~frame["censored"].to_numpy()
    return RankingMetric(
        value=val,
        n_censored=int((~kept).sum()),
        value_censored_excluded=_ndcg(truth[kept], score[kept], k),
    )


@dataclass(frozen=True)
class Interval:
    """A point estimate on the full frame and its percentile bootstrap 95% interval."""

    estimate: float
    low: float
    high: float


@dataclass(frozen=True)
class BootstrapComparison:
    """The model, Φ, and the paired difference model − Φ, each with its interval.

    ``model_metric`` and ``phi_metric`` are the full-frame metrics, with their
    censored counts and censored-excluded values (D-035).
    """

    model: Interval
    phi: Interval
    difference: Interval
    model_metric: RankingMetric
    phi_metric: RankingMetric
    n_resamples: int
    seed: int


@dataclass(frozen=True)
class RefitBootstrapComparison:
    """End-to-end refit-variance bootstrap comparison (M1-EVAL-01).

    Measures combined model refit and program-cluster sampling variance by
    refitting via ``fit_predict_fn`` on each program-cluster resample.
    """

    model: Interval
    phi: Interval
    difference: Interval
    model_metric: RankingMetric
    phi_metric: RankingMetric
    n_resamples: int
    seed: int


def bootstrap_compare(
    frame: pd.DataFrame,
    metric: Callable[[pd.DataFrame, str], RankingMetric],
    *,
    seed: int,
    model_col: str = MODEL_SCORE,
    phi_col: str = PHI_SCORE,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
) -> BootstrapComparison:
    """Percentile bootstrap 95% intervals for ``metric`` of the model, of Φ, and of model − Φ.

    Each resample draws ``len(frame)`` codes (rows) with replacement, from
    ``numpy.random.default_rng(seed)``, and evaluates both scores on the same
    draw, so the difference is paired: its interval is the M0 question. The
    interval is the 2.5th and 97.5th percentiles of the resampled values
    (``numpy.percentile``, linear). A resample on which the metric is
    undefined raises rather than being dropped.
    """
    _check_protocol(frame)
    if n_resamples < 1:
        raise ValueError(f"n_resamples must be >= 1; got {n_resamples}")
    model_metric, phi_metric = metric(frame, model_col), metric(frame, phi_col)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(frame), size=(n_resamples, len(frame)))
    model_values = np.empty(n_resamples)
    phi_values = np.empty(n_resamples)
    for i, rows in enumerate(draws):
        sample = frame.iloc[rows]
        model_values[i] = metric(sample, model_col).value
        phi_values[i] = metric(sample, phi_col).value

    def interval(estimate: float, values: np.ndarray) -> Interval:
        low, high = np.percentile(values, [2.5, 97.5])
        return Interval(estimate=estimate, low=float(low), high=float(high))

    return BootstrapComparison(
        model=interval(model_metric.value, model_values),
        phi=interval(phi_metric.value, phi_values),
        difference=interval(model_metric.value - phi_metric.value, model_values - phi_values),
        model_metric=model_metric,
        phi_metric=phi_metric,
        n_resamples=n_resamples,
        seed=seed,
    )


def _ensure_model_score(scored: pd.DataFrame, model_col: str) -> pd.DataFrame:
    if model_col in scored.columns:
        return scored
    if model_col == MODEL_SCORE and "pred_log10_ler" in scored.columns:
        return with_model_score(scored)
    raise KeyError(f"fit_predict_fn output is missing {model_col!r} (and 'pred_log10_ler')")


def refit_bootstrap_compare(
    frame: pd.DataFrame,
    fit_predict_fn: Callable[[pd.DataFrame, int], pd.DataFrame],
    metric: Callable[[pd.DataFrame, str], RankingMetric],
    *,
    seed: int,
    model_col: str = MODEL_SCORE,
    phi_col: str = PHI_SCORE,
    n_resamples: int = 50,
    group_col: str = "construction_program_id",
) -> RefitBootstrapComparison:
    """End-to-end refit-variance bootstrap across program-cluster resamples (M1-EVAL-01, INV-2, INV-6).

    Each resample draws ``P`` construction-program clusters with replacement
    (preserving ``group_col`` identity so no program ever spans train and test
    inside ``fit_predict_fn``), refits the model with a fresh deterministic
    seed, and evaluates ``metric`` on both the refit model and ``phi_col``.
    """
    _check_protocol(frame)
    if n_resamples < 1:
        raise ValueError(f"n_resamples must be >= 1; got {n_resamples}")
    if group_col not in frame.columns:
        raise KeyError(f"refit_bootstrap_compare requires {group_col!r} for cluster resampling (INV-2)")
    programs = sorted(frame[group_col].dropna().unique().tolist())
    if len(programs) < 2:
        raise ValueError(f"need at least 2 distinct {group_col} clusters; got {len(programs)}")

    scored_full = _ensure_model_score(fit_predict_fn(frame, seed), model_col)
    model_metric = metric(scored_full, model_col)
    phi_metric = metric(scored_full, phi_col)

    by_prog = {prog: frame[frame[group_col] == prog] for prog in programs}
    rng = np.random.default_rng(seed)
    model_values = np.empty(n_resamples, dtype="float64")
    phi_values = np.empty(n_resamples, dtype="float64")

    for i in range(n_resamples):
        # Draw P program clusters with replacement; ensure at least 2 distinct clusters for grouped CV.
        for _ in range(32):
            chosen = rng.choice(programs, size=len(programs), replace=True).tolist()
            if len(set(chosen)) >= 2:
                break
        else:  # pragma: no cover - vanishingly unlikely for P >= 2
            chosen = [programs[0], programs[1], *programs[2:]]

        sample = pd.concat([by_prog[p] for p in chosen], ignore_index=True)
        resample_seed = int(rng.integers(0, 2**31 - 1))
        scored_sample = _ensure_model_score(fit_predict_fn(sample, resample_seed), model_col)
        model_values[i] = metric(scored_sample, model_col).value
        phi_values[i] = metric(scored_sample, phi_col).value

    def interval(estimate: float, values: np.ndarray) -> Interval:
        low, high = np.percentile(values, [2.5, 97.5])
        return Interval(estimate=estimate, low=float(low), high=float(high))

    return RefitBootstrapComparison(
        model=interval(model_metric.value, model_values),
        phi=interval(phi_metric.value, phi_values),
        difference=interval(model_metric.value - phi_metric.value, model_values - phi_values),
        model_metric=model_metric,
        phi_metric=phi_metric,
        n_resamples=n_resamples,
        seed=seed,
    )


def per_family_metrics(
    frame: pd.DataFrame,
    score_col: str,
    metric: Callable[[pd.DataFrame, str], RankingMetric],
) -> dict[str, dict[str, RankingMetric | None]]:
    """Per-family and per-construction-program metric breakdown (M1-EVAL-01, INV-6).

    Returns ``{"by_family": {...}, "by_program": {...}}``. Subgroups on which
    ``metric`` is undefined (e.g., too few rows or constant scores) map to
    ``None`` instead of raising.
    """
    _check_protocol(frame)
    _score(frame, score_col)
    ranking_value(frame)

    def _breakdown(col: str) -> dict[str, RankingMetric | None]:
        if col not in frame.columns:
            return {}
        out: dict[str, RankingMetric | None] = {}
        for key in sorted(frame[col].dropna().unique().tolist()):
            sub = frame[frame[col] == key]
            try:
                out[str(key)] = metric(sub, score_col)
            except ValueError:
                out[str(key)] = None
        return out

    return {
        "by_family": _breakdown("family"),
        "by_program": _breakdown("construction_program_id"),
    }
