"""M1-MODEL-01: Rank-aware and extrapolating grouped-split baselines (INV-1, INV-2, INV-3).

Implements four deterministic out-of-fold / family-holdout baselines:
1. ``lgbm_regression``: M0-style LightGBM regressor on ``log10(true_ler)``.
2. ``lgbm_lambdarank``: LightGBM LambdaRank objective targeting top-k ranking directly.
3. ``ridge_logler``: Standardized Ridge regression on ``log10(true_ler)`` (extrapolates
   linearly beyond the training check-weight range, addressing M0's ``pair_2_2`` blind spot).
4. ``residual_hybrid``: Ridge linear trend + LightGBM residual fit on non-censored
   training folds, combining linear extrapolation with nonlinear Tanner/DEM interactions.

Windows DLL rule: ``lightgbm`` MUST be imported before ``pandas`` and ``pyarrow``.
INV-2 hard rule: all splits use ``qecscreen.splits.grouped_kfold`` or explicit
``family`` holdout — never random row splits.
"""

from __future__ import annotations

# lightgbm before pandas and pyarrow (Windows msvcp140.dll clash, AGENT_LOG 2026-10-01).
from lightgbm import LGBMRanker, LGBMRegressor  # isort: skip

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from qecscreen.metrics import MODEL_SCORE, ndcg_at_k, recall_at_k, refit_bootstrap_compare, spearman
from qecscreen.protocol import assert_single_protocol
from qecscreen.splits import grouped_kfold

__all__ = [
    "BASELINE_MODELS",
    "evaluate_models_on_frame",
    "family_holdout_splits",
    "fit_predict_model",
    "out_of_fold_ranker",
]

BASELINE_MODELS = (
    "lgbm_regression",
    "lgbm_lambdarank",
    "ridge_logler",
    "residual_hybrid",
)

_NON_FEATURE_COLS = frozenset({"code_id", "feature_set"})


def _lgbm_reg_params(seed: int, *, n_estimators: int = 300, num_leaves: int = 15) -> dict[str, Any]:
    return {
        "n_estimators": n_estimators,
        "learning_rate": 0.05,
        "num_leaves": num_leaves,
        "min_child_samples": 10,
        "subsample": 1.0,
        "colsample_bytree": 1.0,
        "random_state": int(seed),
        "deterministic": True,
        "n_jobs": 1,
        "verbose": -1,
    }


def _make_ridge(alpha: float = 10.0) -> Pipeline:
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
        ("ridge", Ridge(alpha=alpha)),
    ])


def _lambdarank_labels(y_log10_ler: np.ndarray, max_grade: int = 30) -> np.ndarray:
    """Map ascending ``log10(true_ler)`` (lower = better) to integer relevance grades ``0..max_grade``."""
    n = len(y_log10_ler)
    if n == 1:
        return np.array([max_grade], dtype=np.int32)
    # rank 1 = best (smallest LER) -> grade max_grade; rank n = worst -> grade 0.
    ranks = rankdata(y_log10_ler, method="average")
    frac = (n - ranks) / (n - 1)
    return np.rint(frac * max_grade).astype(np.int32)


def fit_predict_model(
    model_name: str,
    x_train: np.ndarray,
    y_train_log10: np.ndarray,
    x_test: np.ndarray,
    *,
    seed: int = 0,
) -> tuple[np.ndarray, np.ndarray]:
    """Fit ``model_name`` on non-censored training arrays and return ``(pred_score, pred_log10_ler)``.

    ``pred_score`` always follows the pinned orientation: higher = predicted better.
    """
    if model_name not in BASELINE_MODELS:
        raise ValueError(f"unknown model_name {model_name!r}; expected one of {BASELINE_MODELS}")

    if model_name == "lgbm_regression":
        reg = LGBMRegressor(**_lgbm_reg_params(seed))
        reg.fit(x_train, y_train_log10)
        pred_log10 = np.asarray(reg.predict(x_test), dtype="float64")
        return -pred_log10, pred_log10

    if model_name == "lgbm_lambdarank":
        max_grade = 30
        rel = _lambdarank_labels(y_train_log10, max_grade=max_grade)
        # Linear gain avoids 2^30 overflow in LightGBM's default exponential label_gain.
        label_gain = [float(i) for i in range(max_grade + 1)]
        ranker = LGBMRanker(
            objective="lambdarank",
            n_estimators=200,
            learning_rate=0.05,
            num_leaves=15,
            min_child_samples=10,
            random_state=int(seed),
            deterministic=True,
            n_jobs=1,
            verbose=-1,
            label_gain=label_gain,
        )
        ranker.fit(x_train, rel, group=[len(y_train_log10)])
        pred_score = np.asarray(ranker.predict(x_test), dtype="float64")
        return pred_score, -pred_score

    if model_name == "ridge_logler":
        ridge = _make_ridge(alpha=10.0)
        ridge.fit(x_train, y_train_log10)
        pred_log10 = np.asarray(ridge.predict(x_test), dtype="float64")
        return -pred_log10, pred_log10

    # residual_hybrid: Ridge linear trend + conservative LightGBM on residuals.
    ridge = _make_ridge(alpha=10.0)
    ridge.fit(x_train, y_train_log10)
    base_train = np.asarray(ridge.predict(x_train), dtype="float64")
    base_test = np.asarray(ridge.predict(x_test), dtype="float64")
    residuals = y_train_log10 - base_train
    res_lgbm = LGBMRegressor(**_lgbm_reg_params(seed, n_estimators=150, num_leaves=7))
    res_lgbm.fit(x_train, residuals)
    pred_log10 = base_test + np.asarray(res_lgbm.predict(x_test), dtype="float64")
    return -pred_log10, pred_log10


def family_holdout_splits(frame: pd.DataFrame) -> list[tuple[np.ndarray, np.ndarray]]:
    """Leave-one-family-out positional splits (INV-2)."""
    if "family" not in frame.columns:
        raise KeyError("family_holdout_splits requires a 'family' column")
    families = frame["family"]
    if families.isna().any():
        raise ValueError("family column contains nulls")
    unique_fams = sorted(families.unique().tolist())
    if len(unique_fams) < 2:
        raise ValueError(f"family_holdout_splits requires >= 2 families; got {unique_fams}")
    idx = np.arange(len(frame))
    splits: list[tuple[np.ndarray, np.ndarray]] = []
    for fam in unique_fams:
        is_test = (families == fam).to_numpy()
        splits.append((idx[~is_test], idx[is_test]))
    return splits


def out_of_fold_ranker(
    frame: pd.DataFrame,
    feature_cols: Sequence[str],
    *,
    model_name: str = "lgbm_regression",
    seed: int = 0,
    holdout: str = "program",
) -> pd.DataFrame:
    """Out-of-fold predictions using grouped program or family holdout (INV-1, INV-2, INV-3, INV-6).

    Returns a DataFrame aligned to ``frame``'s row order with ``code_id``,
    ``pred_score`` (higher = predicted better), ``pred_log10_ler``, ``fold``,
    and ``model_version``.
    """
    if "protocol_hash" in frame.columns:
        if frame["protocol_hash"].isna().any():
            raise ValueError("null protocol_hash in frame (CONTRACT INV-6)")
        assert_single_protocol(frame["protocol_hash"])

    cols = [c for c in feature_cols if c not in _NON_FEATURE_COLS]
    if not cols:
        raise ValueError("feature_cols must contain at least one feature column")

    censored = frame["censored"].to_numpy(dtype=bool)
    ler = frame["true_ler"].astype("float64").to_numpy()
    if not (np.isfinite(ler[~censored]) & (ler[~censored] > 0)).all():
        raise ValueError("a non-censored row has no positive finite true_ler to take log10 of")

    target = np.full(len(frame), np.nan, dtype="float64")
    target[~censored] = np.log10(ler[~censored])
    x = frame.loc[:, cols].astype("float64").to_numpy()

    if holdout == "program":
        n_programs = int(frame["construction_program_id"].nunique())
        splits = grouped_kfold(frame, n_splits=n_programs)
    elif holdout == "family":
        splits = family_holdout_splits(frame)
    else:
        raise ValueError(f"holdout must be 'program' or 'family'; got {holdout!r}")

    pred_score = np.full(len(frame), np.nan, dtype="float64")
    pred_log10 = np.full(len(frame), np.nan, dtype="float64")
    fold = np.full(len(frame), -1, dtype=np.int32)

    progs = frame["construction_program_id"].to_numpy()
    for i, (train, test) in enumerate(splits):
        # INV-2 runtime assertion: zero construction-program leakage across train and test.
        if set(progs[train]) & set(progs[test]):
            raise AssertionError("construction_program_id leaked across train and test split (INV-2)")
        fit_rows = train[~censored[train]]  # INV-3: never train on censored rows
        if len(fit_rows) == 0:
            raise ValueError(f"fold {i} has no non-censored training row")
        s_pred, l_pred = fit_predict_model(model_name, x[fit_rows], target[fit_rows], x[test], seed=seed)
        pred_score[test] = s_pred
        pred_log10[test] = l_pred
        fold[test] = i

    assert (fold >= 0).all() and np.isfinite(pred_score).all()
    return pd.DataFrame({
        "code_id": frame["code_id"].to_numpy(),
        MODEL_SCORE: pred_score,
        "pred_log10_ler": pred_log10,
        "fold": fold,
        "model_version": f"m1_{model_name}_v1",
    })


def evaluate_models_on_frame(
    frame: pd.DataFrame,
    feature_cols: Sequence[str],
    *,
    models: Sequence[str] = BASELINE_MODELS,
    seed: int = 20261207,
    refit_resamples: int = 30,
    holdout: str = "program",
) -> dict[str, dict[str, Any]]:
    """Run all requested models on ``frame`` and report Recall@30, NDCG@30, Spearman, and refit-variance CIs."""
    results: dict[str, dict[str, Any]] = {}
    for model_name in models:
        def _fit_predict(df: pd.DataFrame, s: int, _name: str = model_name) -> pd.DataFrame:
            preds = out_of_fold_ranker(df, feature_cols, model_name=_name, seed=s, holdout=holdout)
            out = df.copy()
            out[MODEL_SCORE] = preds[MODEL_SCORE].to_numpy()
            out["pred_log10_ler"] = preds["pred_log10_ler"].to_numpy()
            return out

        scored = _fit_predict(frame, seed)
        rec = recall_at_k(scored, MODEL_SCORE, k=30, top_n=10)
        ndcg = ndcg_at_k(scored, MODEL_SCORE, k=30)
        rho = spearman(scored, MODEL_SCORE)
        refit_rec = refit_bootstrap_compare(
            frame,
            _fit_predict,
            lambda f, col: recall_at_k(f, col, k=30, top_n=10),
            seed=seed,
            n_resamples=refit_resamples,
        )
        refit_rho = refit_bootstrap_compare(
            frame,
            _fit_predict,
            spearman,
            seed=seed,
            n_resamples=refit_resamples,
        )
        results[model_name] = {
            "recall_at_30": rec,
            "ndcg_at_30": ndcg,
            "spearman": rho,
            "refit_recall_at_30": refit_rec,
            "refit_spearman": refit_rho,
        }
    return results
