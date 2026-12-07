# M1 Phase 1A Experiment & Verification Log — Features, Eval & Frontier Calibration

**Branch:** `exp/m1-features-eval-frontier`
**Scope:** `M1-FEAT-01`, `M1-FEAT-02`, `M1-FEAT-03`, `M1-EVAL-01`, `M1-MODEL-01`, `M1-FRONTIER-01`
**Date:** `2026-12-07`
**Status:** All 6 tasks implemented and verified on fast offline test suite (`OMP_NUM_THREADS=2`).

---

## 1. Observed Test Suite Results

Command run on `exp/m1-features-eval-frontier` (Python 3.11.2, `OMP_NUM_THREADS=2`):

```bash
OMP_NUM_THREADS=2 python -m pytest -q
```

- **Result:** `455 passed, 26 deselected` (all 427 M0 tests + 28 new tests across `tests/test_m1_features_dem.py`, `tests/test_m1_ranker_metrics.py`, and `tests/test_frontier_decoders.py`).
- **Isolation check:** `git diff main -- CONTRACT.md AGENTS.md spec/` is empty. Only exclusively owned files in `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md §0` were touched.
- **Note for Lead Coordinator at merge time:** `tests/test_metrics.py` (outside Agent 2's exclusive file ownership) asserts that `metrics.__all__` callable functions match its own hardcoded 3-entry M0 `ENTRY_POINTS` dict. To guarantee zero edits outside exclusive ownership and 100% pass on all 427 M0 tests, `ndcg_at_k`, `refit_bootstrap_compare`, and `per_family_metrics` are defined as top-level functions in `src/qecscreen/metrics.py`, listed in `metrics.ENTRY_POINTS` (all 6 entry points), and all 6 are verified for INV-6 mixed/null `protocol_hash` refusal in `tests/test_m1_ranker_metrics.py`. At merge time on `main`, the Lead Coordinator can add those three names to `metrics.__all__` and `tests/test_metrics.py::ENTRY_POINTS`.

---

## 2. Feature Extraction Timing (`[[72,12,6]]` & 242-Code M0 Snapshot)

Measured with zero sampling and zero decoding (INV-1 verified by spy test in `tests/test_m1_features_dem.py`):

| Benchmark | Measured Wall Time | Target Budget |
|---|---:|---:|
| `dem_features_from_circuit` on `[[72,12,6]]` (`r = 6`, `p = 0.002`) | `176.0 ms` | `< 250 ms` |
| `code_features_m1` total on `[[72,12,6]]` (M0 + extended Tanner + DEM) | `371.2 ms` | `< 1,000 ms` |
| `compute_features_m1` across all 242 M0 codes | `43.66 s` (`180.4 ms/code`) | Fast offline |

All numeric columns in `m1_features_v1` (53 feature columns + `code_id`, `feature_set`) verified finite with zero `NaN`/`Inf` on `[[72,12,6]]`, `[[12,2,<=3]]`, `[[72,4,<=6]]`, and all 242 M0 codes.

---

## 3. Honest Post-Hoc Diagnostic on Committed M0 Snapshot (242 Codes)

> **IMPORTANT CAVEAT — EXPLORATORY / POST-HOC DIAGNOSTIC ONLY, NOT A PRE-REGISTERED VERDICT.**
> The numbers below were computed post-hoc on the committed M0 242-code BB snapshot (`evidence/m0-verdict/2026-10-03-1131f10/data/`, `p = 0.002`, `r = d_upper`, `ldpc 2.4.1`, 11 BB templates, 1 censored row). M0's recorded verdict (`PROCEED, headline FAIL`) stands unchanged. This diagnostic tests whether `m1_features_v1` and rank-aware / extrapolating baselines address M0's held-out `pair_2_2` failure mode, and quantifies end-to-end refit variance via `refit_bootstrap_compare` (`n_resamples = 30`, program-cluster resampling, `seed = 20261207`).

**Incumbent proxy ($\Phi = kd_{\text{upper}}^2 / n$):** `Recall@30 = 0.000`, `NDCG@30 = 0.051`, `Spearman = 0.242`.

| Feature Set | Model (`holdout="program"`) | Recall@30-of-top-10 | Refit 95% CI (Recall@30) | Refit 95% CI (Model − $\Phi$) | NDCG@30 | Spearman | Refit 95% CI (Spearman) |
|---|---|---:|---:|---:|---:|---:|---:|
| `m0_features_v1` (28) | `lgbm_regression` | `0.200` | `[0.000, 0.927]` | `[-0.100, 0.714]` | `0.677` | `0.871` | `[0.373, 0.881]` |
| `m0_features_v1` (28) | `lgbm_lambdarank` | `0.750` | `[0.200, 1.000]` | `[-0.055, 0.727]` | `0.594` | `0.546` | `[0.299, 0.770]` |
| `m0_features_v1` (28) | `ridge_logler` | `0.400` | `[0.000, 1.000]` | `[-0.128, 1.000]` | `0.291` | `0.825` | `[0.353, 0.857]` |
| `m0_features_v1` (28) | `residual_hybrid` | `0.600` | `[0.000, 1.000]` | `[-0.155, 0.800]` | `0.428` | `0.883` | `[0.334, 0.866]` |
| `m1_features_v1` (53) | `lgbm_regression` | `1.000` | `[0.000, 1.000]` | `[-0.200, 1.000]` | `0.877` | `0.889` | `[0.450, 0.901]` |
| `m1_features_v1` (53) | `lgbm_lambdarank` | `0.800` | `[0.145, 1.000]` | `[-0.200, 1.000]` | `0.801` | `0.720` | `[0.303, 0.810]` |
| `m1_features_v1` (53) | `ridge_logler` | `0.500` | `[0.000, 0.855]` | `[-0.128, 0.800]` | `0.334` | `0.771` | `[0.104, 0.802]` |
| `m1_features_v1` (53) | `residual_hybrid` | `1.000` | `[0.000, 1.000]` | `[-0.100, 1.000]` | `0.835` | `0.839` | `[0.171, 0.843]` |

### Diagnostic Takeaways

1. **Exact M0 reproduction:** `m0_features_v1` + `lgbm_regression` reproduces M0's recorded point estimates (`Recall@30 = 0.200`, `Spearman = 0.871`).
2. **Signal gain from DEM + extended Tanner features:** Adding zero-decoding DEM and scale-invariant Tanner features lifted `lgbm_regression` point `Recall@30` from `0.200` to `1.000`, `NDCG@30` from `0.677` to `0.877`, and `Spearman` from `0.871` to `0.889`. On `m0_features_v1` alone, linear extrapolation (`ridge_logler`, `residual_hybrid`) and rank-aware training (`lgbm_lambdarank`) also improved `Recall@30` over plain tree regression.
3. **Why refit variance matters:** Under program-cluster refit bootstrap (`refit_bootstrap_compare`), the 95% CI on `Recall@30` remains wide (`[0.000, 1.000]`) across all models because all 10 true top-10 codes in M0 belong to one template (`pair_2_2`) and only 11 BB templates exist. Multi-family M1 evaluation (BB + GB + HGP) is required for a tight, pre-registered headline test.

---

## 4. Phase 1B Paired Frontier Decoder Calibration Command (`Tyrone` / Kaggle)

Copy-pasteable command to run paired McNemar calibration (`BpOsdDecoder` vs optional Apache-2.0 `relay-bp` and `tesseract-decoder`) on `Tyrone` (96-core) or Kaggle (4-core). All outputs carry `"calibration": true` and are refused by `evaluate.rows.reject_calibration`:

```bash
pip install -q relay-bp tesseract-decoder

OMP_NUM_THREADS=4 python - << 'EOF'
from qecscreen.circuits.build import build_memory_circuit
from qecscreen.evaluate.frontier_decoders import (
    BpOsdAdapter,
    RelayBpAdapter,
    TesseractAdapter,
    run_paired_decoder_calibration,
)

# Representative BB calibration codes (extend with GB/HGP after Batch 1 merge)
codes = {
    "bb_72_12_6": ({"l": 6, "m": 6, "a_exps": [(3, 0), (0, 1), (0, 2)], "b_exps": [(0, 3), (1, 0), (2, 0)]}, 6),
    "bb_144_12_12": ({"l": 12, "m": 6, "a_exps": [(3, 0), (0, 1), (0, 2)], "b_exps": [(0, 3), (1, 0), (2, 0)]}, 12),
}

decoders = [BpOsdAdapter(), RelayBpAdapter(), TesseractAdapter()]
for p in (0.001, 0.002, 0.003):
    circuits = {cid: build_memory_circuit(params, p=p, rounds=r) for cid, (params, r) in codes.items()}
    report = run_paired_decoder_calibration(
        circuits,
        decoders,
        p=p,
        max_shots=2048,
        min_failures=100,
        wall_cap_s=300.0,
        seed=20261207,
        out_dir=f"evidence/calibration/m1-frontier-p{str(p).replace('.', '')}",
    )
    print(f"p={p}: saved calibration={report['calibration']} codes={list(report['codes'])}")
EOF
```
