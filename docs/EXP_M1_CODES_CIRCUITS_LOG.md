# M1 Phase 1A — Codes & Circuits Branch Log (`exp/m1-fixes-codes-circuits`)

**Date:** `2026-12-07`  
**Scope:** `M1-FIX-01`, `M1-FIX-02`, `M1-CODES-01`, `M1-CODES-02`, `M1-CODES-03`, `M1-CIRC-01`, `M1-CIRC-02`  
**Base commit:** `fce9918` (`main` untouched; `git diff origin/main -- CONTRACT.md AGENTS.md spec/` empty)

---

## 1. Delivered Changes (Exclusively Owned Files)

| Task ID | Files | Summary |
|---|---|---|
| `M1-FIX-01` | `src/qecscreen/protocol.py`, `tests/test_protocol.py` | Hardened `assert_single_protocol()` to reject `None`, `NaN`, empty/non-strings, and non-64-lowercase-hex hashes with `ValueError`. Frozen constants, LER formula, and `protocol_hash()` unchanged. |
| `M1-FIX-02` | `src/qecscreen/codes/sample.py`, `tests/test_gb_hgp_codes.py` | Added `has_monomial_cancellation(l, m, a_exps, b_exps)`, opt-in `reject_cancelling: bool = False` on `admissible_codes(budget)`, and `admissible_bb_codes_m1(budget)`. Default `admissible_codes(72)` stays 244 codes with frozen M0 digest `5008e14eb8292df8...`; `reject_cancelling=True` returns 242 codes excluding `bb_v1_mixed_3_5-41659195d87b` (`l=2, m=7, n=28`) and `bb_v1_mixed_3_5-be2d62a58d7d` (`l=2, m=14, n=56`). |
| `M1-CODES-01` | `src/qecscreen/codes/gb.py`, `tests/test_gb_hgp_codes.py` | Clean-room Generalized Bicycle (`gb_v1`) generator over `Z_l` with 10 canonical non-cancelling templates spanning polynomial weights 3–5 (`template_key`-unique), `admissible_gb_codes(budget)`, and published Panteleev–Kalachev reference checks (`[[48,6,8]]`, `[[46,2,9]]`, `[[126,28,8]]`). |
| `M1-CODES-02` | `src/qecscreen/codes/hgp.py`, `tests/test_gb_hgp_codes.py` | Clean-room Tillich–Zemor Hypergraph Product (`hgp_v1`) generator (`classical_circulant`, `hgp_from_matrices`, `generate`, `admissible_hgp_codes`) with 10 templates (5 symmetric + 5 asymmetric) and compact regenerable parameters. Verified on planar surface `[[13,1,3]]`, toric `[[18,2,3]]`, and Hamming product `[[58,16,3]]`. |
| `M1-CODES-03` | `src/qecscreen/codes/ids.py`, `tests/test_gb_hgp_codes.py` | Extended `_FAMILIES` to `{"bb_v1": "BB", "gb_v1": "GB", "hgp_v1": "HGP"}`, added `gb_params_json`, `hgp_params_json`, `canonical_params_json`, and extended `regenerate(row)` with INV-7 bit-identical round-trip checks across BB, GB, and HGP. |
| `M1-CIRC-01` | `src/qecscreen/circuits/schedule.py`, `tests/test_general_css_circuit.py` | Added deterministic Konig-minimum (`Delta(H_X) + Delta(H_Z)`) Kempe-chain bipartite edge-coloring X-then-Z CSS scheduler `css_edge_color_schedule(h_x, h_z)` (`css_edge_color_xz_phased_v1`) and `verify_schedule_matches()`. Left `bb_schedule()` untouched. |
| `M1-CIRC-02` | `src/qecscreen/circuits/build.py`, `tests/test_general_css_circuit.py` | Added `x_logical_basis(h_x, h_z)` and `build_css_memory_circuit(h_x, h_z, schedule, p, rounds, memory_basis="Z"\|"X")` preserving `uniform_depolarizing_v1` ancilla timing. Verified `p=0` zero detection events over 1,000 shots, valid Stim DEM, `num_observables == k`, noise sensitivity, and byte-identical Z-basis BB equality with `build_memory_circuit()`. |

---

## 2. Observed Admissible Code Counts (`d_upper >= 3`, `validate()` passing)

| Budget (`n <=`) | GB Admissible (`gb_v1_*`) | GB Templates Active | GB Enum Time | HGP Admissible (`hgp_v1_*`) | HGP Templates Active | HGP X/Z-Asymmetric | HGP Enum Time |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `48` | `79` | `10 / 10` | `0.88 s` | `42` | `8 / 10` | `35` | `1.04 s` |
| `72` | `140` | `10 / 10` | `2.08 s` | `106` | `10 / 10` | `93` | `3.14 s` |
| `100` | `207` | `10 / 10` | `4.07 s` | `206` | `10 / 10` | `187` | `8.23 s` |

---

## 3. Konig Scheduler Depth Verification (`css_edge_color_xz_phased_v1`)

| Code | `m_x` | `m_z` | `n` | `Delta(H_X)` | `Delta(H_Z)` | Measured Depth | Matches `Delta_X + Delta_Z` | Runtime |
|---|---:|---:|---:|---:|---:|---:|:---:|---:|
| BB `[[72,12,6]]` | 36 | 36 | 72 | 6 | 6 | 12 | Yes | `1.17 ms` |
| GB `[[48,6,8]]` | 24 | 24 | 48 | 8 | 8 | 16 | Yes | `0.81 ms` |
| GB `[[126,28,8]]` | 63 | 63 | 126 | 10 | 10 | 20 | Yes | `2.27 ms` |
| HGP sym `[[13,1,3]]` | 6 | 6 | 13 | 4 | 4 | 8 | Yes | `0.25 ms` |
| HGP sym `[[58,16,3]]` | 21 | 21 | 58 | 7 | 7 | 14 | Yes | `0.53 ms` |
| HGP asym `[[29]]` | 14 | 12 | 29 | 5 | 5 | 10 | Yes | `0.31 ms` |

---

## 4. Verification Results

- **Fast suite (`OMP_NUM_THREADS=2 python -m pytest -q`):** `474 passed` (all `427` M0 tests + `47` new fast tests), `0` failed, runtime `~54 s` (`< 2 min`).
- **Targeted slow test (`test_m1_fix02_budget_72_m0_preserved_and_m1_is_242`):** `1 passed` (confirmed `m0_population()` length `244`, digest `5008e14eb8292df8...`, and `admissible_bb_codes_m1(72)` length `242`).
- **Protected file guard (`git diff origin/main -- CONTRACT.md AGENTS.md spec/`):** empty.
- **Anti-slop / hygiene checks:** `tests/test_hygiene.py` passes (INV-2, INV-4, INV-8, INV-9, and torch-isolation guards all green). Note: local Windows hook `C:\Users\Dell\.gemini\config\hooks\anti_slop_check.py` is not present in the remote Linux sandbox; manual audit verified zero attribution trailers, zero unresolved placeholders, and zero debug prints across all 11 changed files.
