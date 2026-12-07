# qecscreen — Active 2-Task Agent Handoff (`2026-12-07 IST`)

**Last Repo Sync:** `2026-12-07` (`main`, M0 closed `2026-10-03` with verdict `PROCEED / headline FAIL`; M1 Phase 1A activated under D-038; `CONTRACT.md` untouched).
**Coordination Model:** LaghavQ / PravahaQ Strict 2-Agent Parallel Branch Isolation.

> **CURRENT ACTIVE DIRECTIVE — 2 LASER-FOCUSED, DISJOINT M1 PHASE 1A TRACKS (BATCH 1):**
> 1. **TASK 1 (Agent 1 — Branch `exp/m1-fixes-codes-circuits`):** Close M0 core bugs (`assert_single_protocol` null/malformed guard, BB non-cancellation filter preserving M0's frozen 244-code digest), implement **Generalized Bicycle (`GB`)** and **Hypergraph Product (`HGP`)** code families + `ids.regenerate`, and build the **general König-minimum deterministic CSS edge-coloring scheduler** + **X/Z-memory circuit builder** — with **zero regressions** on all M0 tests.
> 2. **TASK 2 (Agent 2 — Branch `exp/m1-features-eval-frontier`):** Clean up M0 Tanner doc/init debt, build **zero-decoding circuit-level DEM structural features (`m1_features_v1`)** + scale-invariant/asymmetry Tanner features (`<1s/code`), add **refit-variance + NDCG/per-family metrics** and **rank-aware extrapolating baselines (`models/ranker.py`)**, and build the **paired McNemar frontier-decoder calibration harness (`BpOsdDecoder` vs optional Apache-2.0 `relay-bp` / `tesseract-decoder`)**.
>
> **Hard Branch Isolation (NON-NEGOTIABLE):**
> - **NEVER commit or push directly to `main`** and **NEVER edit `main`-owned files** (`AGENTS.md`, `BRIEF.md`, `CONTRACT.md`, `AGENT_LOG.md`, `NARRATIVE.md`, `CITATION.cff`, `requirements.txt`, `pyproject.toml`, `.github/workflows/*`, `spec/*`, `docs/SUMMARY_STATE.md`, `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md`).
> - Stay strictly inside your single assigned branch & its `Exclusively Owned Files` below.
> - Author all commits solely as **Pushkar Kumar** (`git commit -s` DCO sign-off; **NEVER** add `Co-Authored-By:` or AI/agent attribution).
> - **Tier A Laptop Guardrail (7.77 GB RAM / 2-core i3 / no GPU):** Run ONLY fast offline `pytest -q` (`OMP_NUM_THREADS=2`, `<2 min`). NEVER run slow sweeps, large BP+OSD decodes, or `pytest -n auto` locally. Always use `python` (never `python3`).

---

## 0. Live Branch Status & Strict 2-Task Ownership Board (READ FIRST!)

| Branch | Active? | Assigned Agent | Base / Status | Exclusively Owned Files (DO NOT EDIT OUTSIDE!) | EXACT SINGLE TRACK TO COMPLETE |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **`main`** | **LOCKED** | **Lead Coordinator / Reviewer ONLY** | M0 closed (`427 passed, 26 deselected`); M1 Phase 1A specs & handoff landed | `AGENTS.md`, `BRIEF.md`, `CONTRACT.md`, `AGENT_LOG.md`, `NARRATIVE.md`, `CITATION.cff`, `requirements.txt`, `pyproject.toml`, `.github/workflows/*`, `spec/*`, `docs/SUMMARY_STATE.md`, `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md` | Audit pushes, run integration verification & CI checks, merge verified tracks, gate `CONTRACT.md` M1 amendments, queue Phase 1B `Tyrone`/Kaggle runs. |
| **`exp/m1-fixes-codes-circuits`** | **ACTIVE — TASK 1 (Batch 1)** | **Agent 1 (Codes & Circuits)** | Branched off `main` (`2026-12-07`) | `src/qecscreen/protocol.py`, `src/qecscreen/codes/sample.py`, `src/qecscreen/codes/gb.py`, `src/qecscreen/codes/hgp.py`, `src/qecscreen/codes/ids.py`, `src/qecscreen/circuits/schedule.py`, `src/qecscreen/circuits/build.py`, `tests/test_protocol.py`, `tests/test_gb_hgp_codes.py`, `tests/test_general_css_circuit.py`, `docs/EXP_M1_CODES_CIRCUITS_LOG.md` | **M1-FIX-01..02, M1-CODES-01..03, M1-CIRC-01..02:** Null-safe `assert_single_protocol`, BB non-cancellation guard, GB + HGP generators + `ids.regenerate`, König-depth CSS edge-coloring scheduler, X/Z-basis CSS memory circuit builder. |
| **`exp/m1-features-eval-frontier`** | **ACTIVE — TASK 2 (Batch 1)** | **Agent 2 (Features, Eval & Frontier)** | Branched off `main` (`2026-12-07`) | `src/qecscreen/features/__init__.py`, `src/qecscreen/features/tanner.py`, `src/qecscreen/features/dem_features.py`, `src/qecscreen/features/table.py`, `src/qecscreen/metrics.py`, `src/qecscreen/models/ranker.py`, `src/qecscreen/evaluate/frontier_decoders.py`, `tests/test_m1_features_dem.py`, `tests/test_m1_ranker_metrics.py`, `tests/test_frontier_decoders.py`, `docs/EXP_M1_FEATURES_EVAL_LOG.md` | **M1-FEAT-01..03, M1-EVAL-01, M1-MODEL-01, M1-FRONTIER-01:** Circuit-level DEM features + scale-invariant Tanner features (`m1_features_v1`), refit-variance & NDCG metrics, rank-aware extrapolating baselines, and paired frontier-decoder (`BpOsdDecoder` vs `relay-bp` / `tesseract-decoder`) calibration harness. |

---

## 1. TASK 1 — Agent 1 (`exp/m1-fixes-codes-circuits`): M0 Fixes + GB/HGP Families + General CSS Scheduler & X/Z Circuits

### Why This Unblocks M1
M0 had only one family (BB), a BB-only monomial scheduler that crashed on 2 cancelling `mixed_3_5` codes (D-036), Z-only memory circuits, and a null-column hole in `assert_single_protocol`. M1 requires >= 3 families (BB, GB, HGP), general deterministic CSS scheduling, and zero unbuildable codes.

### Exact Requirements (Tasks `M1-FIX-01..02`, `M1-CODES-01..03`, `M1-CIRC-01..02`)

1. **`M1-FIX-01` — Harden `assert_single_protocol` (`src/qecscreen/protocol.py`):**
   - **NEVER change any frozen constant, formula, or `protocol_hash()` output!**
   - Update ONLY `assert_single_protocol(protocol_hashes)` so any `None`, `NaN` (`pd.isna` / `math.isnan`), empty string, non-string, or string failing `_PROTOCOL_HASH_RE.fullmatch` raises `ValueError` (never returning `None` on an all-null column).
   - Add unit tests in `tests/test_protocol.py` for all-`None`, mixed `None`+valid, `float("nan")`, `pd.Series([None, None])`, and malformed hash strings.

2. **`M1-FIX-02` — BB Non-Cancellation Guard (`src/qecscreen/codes/sample.py`):**
   - Add helper `has_monomial_cancellation(l, m, a_exps, b_exps) -> bool` checking whether `(i % l, j % m)` has duplicates in `a_exps` or in `b_exps`.
   - Keep `admissible_codes(budget)` default behaviour 100% backwards-compatible so M0's frozen 244-code `m0_population()` digest (`5008e14e...`) and all existing tests pass byte-for-byte!
   - Add an explicit opt-in flag `reject_cancelling: bool = False` (or dedicated M1 helper `admissible_bb_codes_m1(budget)`) that rejects any cancelling `(l, m, a_exps, b_exps)` — and verify in tests that at `budget=72` with `reject_cancelling=True`, the exact 242 non-cancelling codes are returned and the two D-036 `mixed_3_5` codes (`be2d62a58d7d`, `41659195d87b`) are excluded!

3. **`M1-CODES-01` — Generalized Bicycle (`GB`) Codes (`src/qecscreen/codes/gb.py`):**
   - Clean-room implementation over cyclic group $\mathbb{Z}_l$ (`S_l` shift matrix): `A = sum_{e in a_exps} S_l^e (mod 2)`, `B = sum_{e in b_exps} S_l^e (mod 2)`, `H_X = [A | B]`, `H_Z = [B^T | A^T]`, `uint8` in `{0, 1}`.
   - Expose `PROGRAM_PREFIX = "gb_v1"`, `GB_TEMPLATES` (at least 8 structurally distinct canonical polynomial templates spanning weights 3–5, verified unique under A/B swap & shift and non-cancelling), `generate(l, a_exps, b_exps, seed=0) -> tuple[np.ndarray, np.ndarray]`, and `admissible_gb_codes(budget, *, min_d_upper=3)`.
   - Every emitted code MUST pass `qecscreen.codes.validate.validate(h_x, h_z)` (GF(2) rank, INV-8 — NEVER `numpy.linalg.matrix_rank`), `estimate_d_upper(h_x, h_z, seed=0) >= 3`, and non-cancellation!
   - Reference test in `tests/test_gb_hgp_codes.py`: assert known published GB codes (e.g. Panteleev–Kalachev `[[48, 6, 8]]` / `[[126, 28, 8]]` or `[[24, 2, 6]]` — verify exact `n`, `k`, CSS commutation, check weights, and `d_upper` upper-bound consistency).

4. **`M1-CODES-02` — Hypergraph Product (`HGP`) Codes (`src/qecscreen/codes/hgp.py`):**
   - Clean-room Tillich–Zémor HGP construction: given binary classical parity-check matrices $H_1 \in \mathbb{F}_2^{m_1 \times n_1}$, $H_2 \in \mathbb{F}_2^{m_2 \times n_2}$ (`uint8`), construct:
     - $H_X = [H_1 \otimes I_{n_2} \mid I_{m_1} \otimes H_2^T]$
     - $H_Z = [I_{n_1} \otimes H_2 \mid H_1^T \otimes I_{m_2}]$
     with $n = n_1 n_2 + m_1 m_2$ and exact CSS commutation $H_X H_Z^T = 0 \pmod 2$.
   - Expose `PROGRAM_PREFIX = "hgp_v1"`, deterministic parameterized classical LDPC base-matrix constructors (`hgp_v1_<template>`, e.g., circulant-based / quasi-cyclic / structured regular & irregular classical matrices so `params_json` is compact and 100% regenerable!), `generate(...)`, and `admissible_hgp_codes(budget, *, min_d_upper=3)` passing `validate()` + `d_upper >= 3`.
   - Include both symmetric ($H_1 = H_2$) and **asymmetric** ($H_1 \neq H_2$, e.g., different check weights/dimensions) templates so M1 tests true X/Z asymmetry!

5. **`M1-CODES-03` — Multi-Family Identity & Round-Trip (`src/qecscreen/codes/ids.py`):**
   - Extend `_FAMILIES` to `{"bb_v1": "BB", "gb_v1": "GB", "hgp_v1": "HGP"}`.
   - Keep `params_json(l, m, a_exps, b_exps)` 100% backwards-compatible for existing BB callers; add canonical `gb_params_json(...)`, `hgp_params_json(...)`, or a unified `canonical_params_json(program_id, params)` dispatcher.
   - Extend `regenerate(row)` to verify `code_id`, canonical `params_json`, and regenerate bit-identical `(H_X, H_Z)` for `BB`, `GB`, and `HGP` (INV-7). Test round-trip equality across all 3 families in `tests/test_gb_hgp_codes.py`.

6. **`M1-CIRC-01` — General Deterministic König-Minimum CSS Edge-Coloring Scheduler (`src/qecscreen/circuits/schedule.py`):**
   - Keep `bb_schedule()` completely untouched!
   - Add `CSS_EDGE_COLOR_SCHEDULING = "css_edge_color_xz_phased_v1"` and `css_edge_color_schedule(h_x, h_z) -> Schedule`.
   - Implement a **100% deterministic König-minimum bipartite edge-coloring** algorithm (augmenting-path / Hopcroft-Karp / bipartite maximum-matching peeling after regularizing or exact iterative augmenting-path edge coloring — note: regularizing to $\Delta$-regular + repeated maximum matching OR exact bipartite edge coloring with deterministic tie-breaking guarantees EXACTLY $\Delta = \max(\text{max\_check\_wt}, \text{max\_qubit\_deg})$ layers, NOT greedy $\Delta+2$!).
   - Verify structurally on EVERY call:
     1. Every layer is a valid matching (no check or data qubit appears twice in one layer).
     2. Summing layers reproduces `h_x` and `h_z` **edge for edge** (exact `np.array_equal`), else raise `ValueError`.
     3. Total depth equals $\Delta(H_X) + \Delta(H_Z)$ (provable König minimum for X-then-Z phased CSS!).
     4. Deterministic: calling twice on the same `(h_x, h_z)` returns identical `Schedule`.

7. **`M1-CIRC-02` — General CSS X/Z-Memory Circuit Builder (`src/qecscreen/circuits/build.py`):**
   - Keep `build_memory_circuit(code, p, rounds)` 100% backwards-compatible for M0 BB dicts!
   - Add `x_logical_basis(h_x, h_z) -> np.ndarray` (mirroring `z_logical_basis`, deterministic over `gf2_nullspace(h_z)` modulo `h_x`).
   - Add `build_css_memory_circuit(h_x, h_z, schedule, p, rounds, *, memory_basis="Z") -> stim.Circuit`:
     - Enforces `validate(h_x, h_z)` (INV-8) and verifies `schedule` matches `(h_x, h_z)`.
     - Supports `memory_basis="Z"` (noiseless `R` / `M` data boundaries, Z-check detectors at round 0 & final readout, `z_logical_basis` observables) AND `memory_basis="X"` (noiseless `RX` / `MX` data boundaries, X-check detectors at round 0 & final readout, `x_logical_basis` observables).
     - Preserves `uniform_depolarizing_v1` ancilla-timing placement (no ancilla idles while holding syndrome; `DEPOLARIZE1(p)` on idle qubits every tick; `DEPOLARIZE2(p)` on CX pairs; `X_ERROR`/`Z_ERROR` on resets; `M(p)`/`MX(p)` on ancilla readouts).
   - `tests/test_general_css_circuit.py`: verify on BB (`[[72,12,6]]`), GB, and asymmetric HGP codes in **both Z and X bases**: `p=0` produces 0 detection events & 0 logical errors over 1,000 shots; `circuit.detector_error_model(decompose_errors=False)` builds cleanly with `num_observables == k`; noise sensitivity (`p > 0` produces detection events); and Z-memory on BB `[[72,12,6]]` with `bb_schedule` matches `build_memory_circuit` identically!

### Task 1 Acceptance Criteria (Push ONLY to `origin/exp/m1-fixes-codes-circuits` — or commit locally on branch if offline)
- `OMP_NUM_THREADS=2 python -m pytest -q` PASSES ALL 427 existing M0 tests + all new tests (`test_protocol.py`, `test_gb_hgp_codes.py`, `test_general_css_circuit.py`) in `< 2 min`.
- `python C:\Users\Dell\.gemini\config\hooks\anti_slop_check.py <all_changed_files>` = `0` findings.
- `git diff main -- CONTRACT.md AGENTS.md spec/` is EMPTY.
- Write `docs/EXP_M1_CODES_CIRCUITS_LOG.md` with observed test outputs, GB/HGP admissible code counts at `budget in {48, 72, 100}`, König scheduler depth verification, and exact timing.

---

## 2. TASK 2 — Agent 2 (`exp/m1-features-eval-frontier`): DEM Features (`m1_features_v1`) + Refit Variance & Ranker + Frontier Decoder Calibration

### Why This Unblocks M1
M0 revealed three gaps on the modeling/evaluation/calibration side: (1) Tanner features alone failed to extrapolate to held-out weight-4 `pair_2_2` codes and lacked circuit-level hook-error signals; (2) bootstrap CIs didn't measure refit variance; (3) BP+OSD at `n >= 112` is too slow for M1 bulk generation, while IBM `relay-bp` and Google `tesseract-decoder` (both Apache-2.0) have emerged as 2025–2026 frontier decoders that must be calibrated via paired McNemar tests before any M1 `CONTRACT.md` decision.

### Exact Requirements (Tasks `M1-FEAT-01..03`, `M1-EVAL-01`, `M1-MODEL-01`, `M1-FRONTIER-01`)

1. **`M1-FEAT-01` — Tanner Cleanup & Scale-Invariant / Trapping-Set Proxy Features (`src/qecscreen/features/tanner.py`, `features/__init__.py`):**
   - Fix stale `"all 244 M0 codes"` wording in `tanner.py` docstring.
   - Keep existing `graph_features(h)` keys intact (100% backwards compatible with `m0_features_v1`).
   - Add `extended_tanner_features(h_x, h_z) -> dict[str, Any]`:
     - Check-overlap off-diagonal statistics (`O = H @ H.T`, zeroed diagonal): `overlap_max_{x,z}`, `overlap_mean_{x,z}`, `overlap_ge2_frac_{x,z}` (fraction of check pairs sharing $\ge 2$ qubits — direct 4-cycle / trapping-set density!).
     - Scale-invariant normalized ratios: `rate_k_over_n`, `d_over_sqrt_n` (computed from `d_upper`, named `d_upper_over_sqrt_n` per INV-5!), `cycle4_per_qubit_{x,z}`, `cycle6_per_qubit_{x,z}`, `check_weight_xz_ratio` (mean X check weight / mean Z check weight, capturing HGP asymmetry).
   - Replace placeholder `src/qecscreen/features/__init__.py` with clean explicit exports.

2. **`M1-FEAT-02` — Zero-Decoding Circuit-Level DEM Structural Features (`src/qecscreen/features/dem_features.py`):**
   - **INV-1 hard rule:** NEVER read `true_*`, `shots`, `failures`, or run any Monte Carlo sampling/decoding!
   - Implement `dem_features_from_circuit(circuit: stim.Circuit) -> dict[str, float | int]`:
     - Builds `dem = circuit.detector_error_model(decompose_errors=False).flattened()`.
     - Extracts exact structural circuit-level proxies in `< 0.1s`:
       - `dem_num_detectors`, `dem_num_observables`, `dem_num_mechanisms` (raw error instructions)
       - `dem_merged_mechanisms` (distinct `(detectors, observables)` symptoms)
       - `dem_total_error_prob` (sum of mechanism probabilities; per-qubit normalized `dem_error_prob_per_qubit`)
       - `dem_hyperedge_degree_mean`, `dem_hyperedge_degree_max`, `dem_hyperedge_frac_gt2` (fraction of error mechanisms flipping $> 2$ detectors — direct proxy for circuit-level hook errors & non-graphlike hyperedges that hurt BP!)
       - `dem_obs_flip_frac` (fraction of mechanisms flipping at least one logical observable)
       - `dem_detector_degree_mean`, `dem_detector_degree_max` (average/max mechanisms incident on a detector)
   - Also expose `circuit_dem_features(record: Mapping[str, Any], *, p: float = P_PILOT, rounds: int | None = None) -> dict[str, Any]` that builds the circuit cleanly (forward-compatible: supports M0 BB dicts via `build_memory_circuit` AND inspects/uses `build_css_memory_circuit` if merged later!).

3. **`M1-FEAT-03` — `m1_features_v1` Table Pipeline (`src/qecscreen/features/table.py`):**
   - **Keep `FEATURE_SET = "m0_features_v1"`, `FEATURE_COLUMNS`, `code_features`, `compute_features`, and `write_features` 100% backwards-compatible** so every M0 test & verdict check passes untouched!
   - Add `M1_FEATURE_SET = "m1_features_v1"`, `M1_FEATURE_COLUMNS`, `code_features_m1(record, *, p=P_PILOT)`, and `compute_features_m1(population, *, p=P_PILOT)` combining M0 features + `extended_tanner_features` + `circuit_dem_features`.
   - Assert in `tests/test_m1_features_dem.py`:
     - INV-1 spy test (never reads `true_*`, `shots`, `failures`), INV-5 naming check (`d_upper` never `d=`),
     - `< 1.0s` per code on `[[72,12,6]]` (M0 largest code),
     - Zero NaN/Inf values on representative M0 codes.

4. **`M1-EVAL-01` — Refit-Variance Bootstrap, NDCG@k & Per-Family Breakdown (`src/qecscreen/metrics.py`):**
   - Keep all existing exports (`recall_at_k`, `spearman`, `bootstrap_compare`, `ENTRY_POINTS`, INV-6 guards) 100% intact!
   - Add `ndcg_at_k(frame, score_col, k=30)` (DCG over inverse-rank or log-LER relevance, tie-safe, INV-6 guarded — add to `ENTRY_POINTS` so the guard test covers it!).
   - Add `refit_bootstrap_compare(frame, fit_predict_fn, metric, *, n_resamples=50, seed=...)`: measures **end-to-end refit variance** by refitting the model across program-cluster resamples / training seeds (closing M0's top statistical caveat!).
   - Add `per_family_metrics(frame, score_col, metric)` returning a clean dict keyed by `family` (when multiple families exist) and `construction_program_id` diagnostics (all INV-6 guarded).

5. **`M1-MODEL-01` — Rank-Aware & Extrapolating M1 Baseline Suite (`src/qecscreen/models/ranker.py`):**
   - Remember Windows DLL clash: import `lightgbm` FIRST at top of module!
   - Implement clean, deterministic OOF & family-holdout evaluators (strictly using `qecscreen.splits.grouped_kfold` or explicit `family` holdout — NEVER `train_test_split`, INV-2!):
     1. `lgbm_regression` (M0 baseline on `m1_features_v1` for apples-to-apples comparison)
     2. `lgbm_lambdarank` (LightGBM `lambdarank` / top-weighted objective targeting Recall@30-of-top-10 directly)
     3. `ridge_logler` (standardized Ridge linear regression on `log10(true_ler)` — linear models CAN extrapolate when a held-out program has lower check weight than all training programs, unlike trees!)
     4. `residual_hybrid` (Ridge linear trend + LightGBM residual on non-censored training folds — combines linear extrapolation with nonlinear Tanner/DEM interactions!)
   - Run an honest **post-hoc diagnostic** on the committed M0 242-code snapshot (`evidence/m0-verdict/2026-10-03-1131f10/data/`) comparing `m0_features_v1` vs `m1_features_v1` and all 4 model families (clearly labelled **exploratory / post-hoc diagnostic, NOT a pre-registered verdict**), reporting Recall@30, NDCG@30, Spearman, and refit-variance CIs in `docs/EXP_M1_FEATURES_EVAL_LOG.md`!

6. **`M1-FRONTIER-01` — Frontier Decoder Adapter & Paired McNemar Calibration Harness (`src/qecscreen/evaluate/frontier_decoders.py`):**
   - Build a clean `DecoderAdapter` protocol (`name`, `library`, `version`, `params`, `decode_batch(syndromes) -> pred_obs`) with adapters for:
     - `BpOsdAdapter` (pinned `ldpc` `BpOsdDecoder`, always available)
     - `RelayBpAdapter` (optional Apache-2.0 `relay-bp` — lazy import with clean `ImportError` installation message if not installed; NEVER silently fall back to BP+OSD or mock!)
     - `TesseractAdapter` (optional Apache-2.0 `tesseract-decoder` — lazy import with clean `ImportError` if not installed; NEVER silently fall back!)
   - Implement `run_paired_decoder_calibration(circuits_by_id, decoders, *, p, max_shots=2048, min_failures=100, wall_cap_s=300.0, seed=20261207, out_dir=None)`:
     - Samples shared detector syndromes once per circuit (paired shots, D-029 methodology), decodes every shot with each decoder, computes exact **McNemar p-value**, failure ratios, ms/shot, and peak RSS.
     - Marks every saved JSON artifact with `"calibration": true` so `evaluate.rows.reject_calibration` refuses it as a dataset label!
   - Unit tests in `tests/test_frontier_decoders.py`: test `BpOsdAdapter` on small BB `[[12,2,<=3]]` circuit, test paired calibration + McNemar math with deterministic dummy decoders, test `"calibration": true` rejection by `reject_calibration`, and verify missing optional packages raise clear `ImportError` (zero silent fallbacks!).

### Task 2 Acceptance Criteria (Push ONLY to `origin/exp/m1-features-eval-frontier` — or commit locally on branch if offline)
- `OMP_NUM_THREADS=2 python -m pytest -q` PASSES ALL 427 existing M0 tests + all new tests (`test_m1_features_dem.py`, `test_m1_ranker_metrics.py`, `test_frontier_decoders.py`) in `< 2 min`.
- `python C:\Users\Dell\.gemini\config\hooks\anti_slop_check.py <all_changed_files>` = `0` findings.
- `git diff main -- CONTRACT.md AGENTS.md spec/` is EMPTY.
- Write `docs/EXP_M1_FEATURES_EVAL_LOG.md` with observed test outputs, feature timing on `[[72,12,6]]`, honest post-hoc M0 242-code diagnostic table (`m0_features_v1` vs `m1_features_v1`, 4 baselines + refit variance), and exact copy-pasteable `Tyrone` / Kaggle Phase 1B paired calibration command (`BpOsdDecoder` vs `relay-bp` vs `tesseract-decoder`).

---

## 3. Phase 1B Compute Queue (For Lead Coordinator after Batch 1 Merges)

1. **Colab/Kaggle Clean-Install Check:** Re-verify `pip install -r requirements.txt` (`no-downgrade`, `0` compiler invocations) + test `pip install relay-bp tesseract-decoder` wheel availability (no Rust/C++ compiler) on Kaggle Linux Python 3.12.
2. **Paired Frontier Decoder Calibration (`Tyrone` 96-core or Kaggle 4-core):** Run `run_paired_decoder_calibration` on representative BB (`[[72]]`, `[[144]]`), GB, and HGP codes across `p in {0.001, 0.002, 0.003}` comparing `BpOsdDecoder` vs `relay-bp` vs `tesseract-decoder`.
3. **Human Sign-Off on `CONTRACT.md` M1 Amendments:** Based on empirical calibration numbers, decide M1 scheduling string, X/Z basis rule, and M1 decoder protocol (`v1` BP+OSD vs `v2` Relay-BP).
