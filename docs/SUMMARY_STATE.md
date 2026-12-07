# qecscreen — Verified State Summary (`2026-12-07 IST`)

**Owner-authored single source of truth on `main`. Worker agents: READ-ONLY.**

---

## 1. Current Verified Metrics & Milestone Ledger

* **M0 — Falsification:** **CLOSED `2026-10-03`** (`docs/m0-writeup.md`, commit `8d19b89`).
  * **Verdict:** **PROCEED, headline criterion FAIL** (recorded in `spec/evals.md §7`).
  * **Population / Dataset:** 242 of 244 enumerated BB codes (`n <= 72`, `d_upper >= 3`, 11 templates, `p = 0.002`, `r = d_upper`, Z-memory, pinned `ldpc 2.4.1` `BpOsdDecoder`, `MAX_SHOTS = 40,960`, 76.30 Kaggle CPU core-hours, 1 censored = `0.41%`). Committed byte-for-byte under `evidence/m0-verdict/2026-10-03-1131f10/data/` (CC-BY-4.0, D-037).
  * **Leave-one-program-out OOF results (242 codes, paired bootstrap 1,000 resamples):**

| Metric | LightGBM (`m0_lightgbm_v1`) | $\Phi = kd^2/n$ (`phi_from_d_upper`) | Model − $\Phi$ | Status |
|---|---:|---:|---:|---|
| **Recall@30-of-top-10** | `0.200 [0.000, 0.600]` | `0.000 [0.000, 0.000]` | `0.200 [0.000, 0.600]` | **FAIL** (CI includes 0; `0.100` excl. censored) |
| **Spearman** | `0.871 [0.838, 0.894]` | `0.242 [0.118, 0.354]` | `0.629 [0.521, 0.750]` | **PASS** (kill condition NOT met) |
| **Label-noise ceiling (Recall@30)** | `1.000 [1.000, 1.000]` | — | — | Confirms failure is model/split, not shot noise |

  * **Post-hoc single-feature Spearman diagnostics (point values only, `docs/m0-writeup.md`):** `-check_weight_mean = 0.719`, `d_upper = 0.310`, `k = -0.026`.
* **M1 — Dataset v0.1:** **ACTIVE — Phase 1A (Batch 1)** as of `2026-12-07` (D-038).
* **Test Suite Baseline (`main`):** 427 passed, 26 deselected (slow tests run in GitHub Actions CI across Python 3.11 / 3.12 / 3.13).

---

## 2. Proven M0 Traps & Failure Modes (NEVER REPEAT!)

1. **Unbuildable cancelling BB polynomials (D-036):** `codes/sample.py` admitted `mixed_3_5` codes at `l = 2` where `x^3 = x` cancelled a monomial over GF(2), passing `validate()` but dying inside `bb_schedule()`. **M1 must filter cancelling monomials before pinning any population.**
2. **`assert_single_protocol` all-null hole:** `set([None, None])` has length 1, so `assert_single_protocol` silently returned `None`. **Fix in M1-FIX-01.**
3. **Single-template top-10 + tree non-extrapolation:** All 10 true top-10 codes in M0 were `pair_2_2` (the only weight-4 template, `k = 2`). Holding out `pair_2_2` left LightGBM unable to extrapolate below its training check-weight range, and left 1 fold deciding the headline metric. **M1 must diversify families (BB + GB + HGP), add scale-invariant + circuit-level DEM features, and test rank-aware/extrapolating models + refit variance.**
4. **Fixed-prediction bootstrap understates uncertainty:** M0's bootstrap resampled codes with OOF predictions held fixed; refit variance was unmeasured. **Fix in M1-EVAL-01.**
5. **BP+OSD cost wall at `n >= 112` & OOM on 4-worker Kaggle:** M0 calibration measured `56 s/shot` on `[[144,12,12]]` gross, `154 s/shot` on `[[112]]`, and SIGKILL (`-9` OOM) on `[[140]]` at 4 workers. **Do NOT launch M1 bulk generation at larger `n` without Phase 1B paired decoder calibration + real memory/CPU projections.**
6. **BP+LSD is NOT a drop-in proxy for BP+OSD (D-031):** Paired McNemar calibration (`evidence/calibration/2026-09-27-7e91f82/`) proved BP+LSD failed `1.2–2.5×` more often than BP+OSD with a code- and `p`-dependent ratio, re-ranking codes. Never substitute a decoder without paired McNemar calibration AND a distinct `protocol_hash` (INV-6).
7. **Windows `lightgbm`/`pyarrow` DLL clash (`AGENT_LOG` 2026-10-01):** On Windows, `lightgbm` MUST be imported before `pyarrow`/`pandas` or LightGBM fit can access-violate. Keep `lightgbm` imported first in `models/` and `verdict.py`.
8. **Silent `pyarrow` / base-image drift on Kaggle & Colab:** Always re-run the clean-install no-downgrade check with full pip logs before M1 bulk generation (`spec/evals.md §7`).

---

## 3. Frontier QEC Industry Context (`2026-12`)

* **AI Code Discovery Demand:** OmniQEC (`arXiv:2607.25865`), IBM `OpenEvolve`, 2026 multi-agent coset-orbit balanced-product discovery ($n \le 400, w \le 10$), and the Unitary Foundation **QEC Challenge** (`unitaryfoundation/qldpc-challenge` / `qecchallenge.com`) all actively generate qLDPC candidates and still rely primarily on algebraic $kd^2/n$ ratios.
* **Frontier Decoders (Apache-2.0, Stim/DEM-native):**
  * **IBM Relay-BP** (`trmue/relay`, PyPI `relay-bp`, Apache-2.0, `manylinux` wheels): disordered-memory ensembled BP matching or beating BP+OSD by up to ~10× in LER on BB codes at BP-like speeds. Primary candidate for M1 Phase 1B paired calibration alongside BP+OSD.
  * **Google Tesseract** (`quantumlib/tesseract-decoder`, PyPI `tesseract-decoder`, Apache-2.0): $A^*$/beam search MLE decoder on Stim DEMs. Useful MLE reference in paired calibration.
  * **Riverlane Ambiguity Clustering (`Deltakit`):** Up to 27× faster than BP+OSD on BB codes (monitor as an external tooling adoption target).
* **Circuit-Level Scheduling:** General multi-family CSS screening (GB + HGP + BB) requires deterministic König-minimum ($\Delta_X + \Delta_Z$) X-then-Z edge-coloring scheduling and explicit X/Z-basis memory support for asymmetric CSS codes.

---

## 4. Pending Human-Gated `CONTRACT.md` Decisions (Queued for Phase 1B)

`CONTRACT.md` is **NOT** modified in Phase 1A. After Phase 1A merges and Phase 1B calibration runs, Pushkar will review and approve:
1. General M1 CSS scheduling method string (`css_edge_color_xz_phased_v1`) for multi-family datasets.
2. `MEMORY_BASIS` policy for asymmetric families (Z-only vs separate X and Z rows per code).
3. Whether M1 adopts a `protocol_v2` using `relay-bp` (strictly separate `protocol_hash`, never mixed with BP+OSD `protocol_v1`) to unlock `n <= 144..288` within ₹0 compute.
