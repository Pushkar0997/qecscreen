"""Tests for M1-EVAL-01 (NDCG@k, refit bootstrap, per-family metrics) and M1-MODEL-01 (ranker baselines)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from qecscreen import metrics
from qecscreen.metrics import (
    ENTRY_POINTS,
    MODEL_SCORE,
    ndcg_at_k,
    per_family_metrics,
    recall_at_k,
    refit_bootstrap_compare,
    spearman,
)
from qecscreen.models.ranker import (
    BASELINE_MODELS,
    family_holdout_splits,
    out_of_fold_ranker,
)

HASH = "a" * 64


def _synthetic_frame(n_programs: int = 5, per_prog: int = 10, seed: int = 0) -> pd.DataFrame:
    """Synthetic multi-family, multi-program frame with linear + nonlinear signal."""
    rng = np.random.default_rng(seed)
    rows = []
    families = ["BB", "GB", "HGP"]
    for p_idx in range(n_programs):
        prog = f"prog_{p_idx}"
        fam = families[p_idx % len(families)]
        # Distinct check-weight regime per program to test extrapolation.
        cw = 4.0 + p_idx
        for j in range(per_prog):
            f1 = cw + rng.normal(0, 0.2)
            f2 = rng.uniform(0.1, 1.0)
            log10_ler = -5.0 + 0.45 * f1 - 0.6 * f2 + rng.normal(0, 0.05)
            ler = 10.0**log10_ler
            rows.append({
                "code_id": f"{prog}_{j:02d}",
                "construction_program_id": prog,
                "family": fam,
                "protocol_hash": HASH,
                "censored": False,
                "true_ler": ler,
                "true_ler_ub": ler * 1.2,
                "phi_from_d_upper": float(rng.uniform(0.5, 5.0)),
                "feat_cw": f1,
                "feat_rate": f2,
                "perfect": -ler,
                "reversed": ler,
            })
    df = pd.DataFrame(rows)
    # Mark best row censored (INV-3 / D-035)
    best_i = int(df["true_ler"].idxmin())
    df.loc[best_i, "true_ler_ub"] = df.loc[best_i, "true_ler"]
    df.loc[best_i, "true_ler"] = np.nan
    df.loc[best_i, "censored"] = True
    return df


# --- M1-EVAL-01: INV-6 guards, NDCG@k, refit_bootstrap_compare, per_family_metrics ---


def test_entry_points_contains_all_m0_and_m1_metrics():
    expected = {
        "spearman",
        "recall_at_k",
        "bootstrap_compare",
        "ndcg_at_k",
        "refit_bootstrap_compare",
        "per_family_metrics",
    }
    assert set(ENTRY_POINTS) == expected


@pytest.mark.parametrize("name", list(ENTRY_POINTS))
def test_inv6_every_metric_entry_point_refuses_mixed_and_null_protocol_hash(name):
    df = _synthetic_frame(n_programs=4, per_prog=8, seed=1)

    def _call(frame):
        if name == "spearman":
            return spearman(frame, "perfect")
        if name == "recall_at_k":
            return recall_at_k(frame, "perfect", k=10, top_n=5)
        if name == "bootstrap_compare":
            return metrics.bootstrap_compare(frame, spearman, seed=1, model_col="perfect", phi_col="reversed", n_resamples=3)
        if name == "ndcg_at_k":
            return ndcg_at_k(frame, "perfect", k=10)
        if name == "refit_bootstrap_compare":
            return refit_bootstrap_compare(
                frame,
                lambda f, s: f.assign(**{MODEL_SCORE: f["perfect"]}),
                spearman,
                seed=1,
                n_resamples=3,
            )
        if name == "per_family_metrics":
            return per_family_metrics(frame, "perfect", spearman)
        raise AssertionError(name)

    mixed = df.copy()
    mixed.loc[0, "protocol_hash"] = "b" * 64
    with pytest.raises(ValueError, match="distinct protocols"):
        _call(mixed)

    null_df = df.copy()
    null_df["protocol_hash"] = None
    with pytest.raises(ValueError, match="null protocol_hash"):
        _call(null_df)


def test_ndcg_perfect_reversed_ties_and_row_order_invariance():
    df = _synthetic_frame(n_programs=4, per_prog=10, seed=2)
    res_perf = ndcg_at_k(df, "perfect", k=30)
    res_rev = ndcg_at_k(df, "reversed", k=30)
    assert math.isclose(res_perf.value, 1.0, rel_tol=1e-12)
    assert res_perf.n_censored == 1
    assert math.isclose(res_perf.value_censored_excluded, 1.0, rel_tol=1e-12)
    assert 0.0 < res_rev.value < 0.5

    # Coarse tied score must be invariant to row shuffling
    coarse = df.assign(coarse=np.round(df["feat_cw"]))
    expected = ndcg_at_k(coarse, "coarse", k=15).value
    for s in range(4):
        shuf = coarse.sample(frac=1, random_state=s).reset_index(drop=True)
        assert math.isclose(ndcg_at_k(shuf, "coarse", k=15).value, expected, rel_tol=1e-12)


def test_per_family_metrics_returns_family_and_program_breakdowns():
    df = _synthetic_frame(n_programs=4, per_prog=8, seed=3)
    out = per_family_metrics(df, "perfect", spearman)
    assert set(out["by_family"]) == {"BB", "GB", "HGP"}
    assert len(out["by_program"]) == 4
    for m in out["by_family"].values():
        assert m is not None and math.isclose(m.value, 1.0, rel_tol=1e-12)


def test_refit_bootstrap_compare_determinism_and_refit_invocation():
    df = _synthetic_frame(n_programs=4, per_prog=8, seed=4)
    calls = []

    def _fit_pred(sub: pd.DataFrame, s: int) -> pd.DataFrame:
        calls.append((len(sub), s))
        preds = out_of_fold_ranker(sub, ["feat_cw", "feat_rate"], model_name="ridge_logler", seed=s)
        out = sub.copy()
        out[MODEL_SCORE] = preds[MODEL_SCORE].to_numpy()
        return out

    res1 = refit_bootstrap_compare(df, _fit_pred, spearman, seed=42, n_resamples=6)
    assert len(calls) == 7  # 1 full + 6 resamples
    res2 = refit_bootstrap_compare(df, _fit_pred, spearman, seed=42, n_resamples=6)
    assert res1 == res2
    assert res1.model.low <= res1.model.high
    assert res1.n_resamples == 6


# --- M1-MODEL-01: 4 baselines, INV-2 program & family holdout, extrapolation ---


@pytest.mark.parametrize("model_name", list(BASELINE_MODELS))
def test_out_of_fold_ranker_all_four_models_program_and_family_holdout(model_name):
    df = _synthetic_frame(n_programs=6, per_prog=10, seed=7)
    preds_prog = out_of_fold_ranker(df, ["feat_cw", "feat_rate"], model_name=model_name, seed=0, holdout="program")
    assert len(preds_prog) == len(df)
    assert np.isfinite(preds_prog[MODEL_SCORE]).all()
    assert preds_prog["code_id"].tolist() == df["code_id"].tolist()
    assert preds_prog["model_version"].iloc[0] == f"m1_{model_name}_v1"

    preds_fam = out_of_fold_ranker(df, ["feat_cw", "feat_rate"], model_name=model_name, seed=0, holdout="family")
    assert len(preds_fam) == len(df)
    assert np.isfinite(preds_fam[MODEL_SCORE]).all()


def test_ridge_and_residual_hybrid_extrapolate_to_held_out_low_weight_program():
    """Program 0 has the lowest check weight (and best LER); linear trend extrapolates below training range."""
    df = _synthetic_frame(n_programs=5, per_prog=12, seed=9)
    preds_ridge = out_of_fold_ranker(df, ["feat_cw", "feat_rate"], model_name="ridge_logler", seed=0)
    preds_hybrid = out_of_fold_ranker(df, ["feat_cw", "feat_rate"], model_name="residual_hybrid", seed=0)

    scored_r = df.assign(**{MODEL_SCORE: preds_ridge[MODEL_SCORE].to_numpy()})
    scored_h = df.assign(**{MODEL_SCORE: preds_hybrid[MODEL_SCORE].to_numpy()})
    assert spearman(scored_r, MODEL_SCORE).value > 0.90
    assert recall_at_k(scored_r, MODEL_SCORE, k=15, top_n=10).value > 0.70
    assert spearman(scored_h, MODEL_SCORE).value > 0.90


def test_family_holdout_splits_have_zero_family_or_program_overlap():
    df = _synthetic_frame(n_programs=6, per_prog=5, seed=10)
    splits = family_holdout_splits(df)
    assert len(splits) == 3
    for train, test in splits:
        assert not (set(df.iloc[train]["family"]) & set(df.iloc[test]["family"]))
        assert not (set(df.iloc[train]["construction_program_id"]) & set(df.iloc[test]["construction_program_id"]))
