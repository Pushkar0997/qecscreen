# BRIEF — qecscreen

*One page. Read in 3 minutes. Rewritten whenever project state changes.*

**What this is (in plain English):** Automated quantum error correction (QEC) code searches (OmniQEC, IBM OpenEvolve, multi-agent balanced-product search, Unitary Foundation QEC Challenge) generate thousands of candidate quantum LDPC codes, but running realistic noisy circuit simulations on every candidate is far too slow. Today, search loops filter candidates with a quick algebraic formula (`Φ = kd²/n`) that ignores circuit-level noise and decoder difficulty. `qecscreen` provides real, reproducible circuit-level error-rate measurements and a benchmark suite to test whether cheap structural and DEM-level models can screen candidate codes better than `Φ`.

**Repo:** `https://github.com/Pushkar0997/qecscreen` (public, Apache-2.0 source / CC-BY-4.0 dataset)
**M0 Snapshot:** `evidence/m0-verdict/2026-10-03-1131f10/data/` (242 BB codes, $n \le 72$, $p=0.002$, BP+OSD) · **M1 Dataset Release:** planned Zenodo DOI + HuggingFace mirror.

---

## Where things stand (`2026-12-07`)

* **Currently active milestone:** **M1 — Dataset v0.1 (Phase 1A / Batch 1: M0 Defect Fixes + Multi-Family/CSS Foundations + Frontier Calibration)** (activated `2026-12-07`, D-038).
* **Previous milestone:** **M0 closed 2026-10-03** ([docs/m0-writeup.md](docs/m0-writeup.md), `8d19b89`). Verdict: **PROCEED, headline criterion FAIL** (`spec/evals.md §7`):
  * **Recall@30-of-top-10 (leave-one-program-out):** LightGBM **0.200** `[0.000, 0.600]` vs. `Φ` **0.000** `[0.000, 0.000]` → **FAIL** (CI includes zero; all top-10 codes came from one held-out weight-4 template `pair_2_2`; label-noise ceiling is `1.000`).
  * **Global ranking (Spearman):** LightGBM **0.871** `[0.838, 0.894]` vs. `Φ` **0.242** `[0.118, 0.354]` (lead **+0.629** `[0.521, 0.750]`) → **kill condition not met**.
* **Operating mode:** **LaghavQ / PravahaQ 2-Agent Parallel Branch Isolation** (`docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md`). `main` is LOCKED to the Lead Coordinator. Two parallel worker branches own strictly disjoint files:
  * **Track 1 (`exp/m1-fixes-codes-circuits`):** Fix M0 bugs (`assert_single_protocol` null guard, BB monomial-cancellation admission filter), add **GB** & **HGP** code families + `ids.regenerate`, and build the **general König-depth CSS edge-coloring scheduler** & X/Z-memory circuit builder.
  * **Track 2 (`exp/m1-features-eval-frontier`):** Clean up M0 feature/doc debt, add **circuit-level DEM structural features** (zero-decoding hook-error/hyperedge proxies) + scale-invariant Tanner features (`m1_features_v1`), add **refit-variance + rank-aware extrapolation baselines**, and build the **frontier decoder paired calibration harness** (`BpOsdDecoder` vs optional Apache-2.0 `relay-bp` / `tesseract-decoder`).
* **Active remote resources:** none.

---

## Compute Topology (Tiered, ₹0 Spend Lock)

| Tier | Machine | Allowed Work |
|---|---|---|
| **Tier A (Local)** | Windows, 7.77 GB RAM, 2-core/4-thread i3, no GPU | Edits, math verification, fast offline `pytest -q` (`<2 min`, `OMP_NUM_THREADS=2`). **No heavy sweeps.** |
| **Tier B (Campus)** | `Tyrone` (`college-gpu` SSH, campus Ethernet only) — 96 Xeon Gold cores, 446 GiB RAM, 4× Tesla T4 | Optional high-throughput M1 CPU calibration & bulk decoding batches (queued in handoff). |
| **Tier C (Cloud)** | Kaggle (4 CPU / 30h GPU weekly, 12h sessions), Colab, GitHub Actions CI | CI full suite (3.11/3.12/3.13), Kaggle resumable M1 calibration & generation notebooks. |

---

## Three things to watch out for going into M1

1. **Enumeration hygiene before pinning.** Two M0 `mixed_3_5` codes had coinciding monomials (`x³ = x` at `l = 2`) that passed matrix checks but failed syndrome scheduling (`D-036`). Reject unbuildable parameter sets *before* freezing M1's population digest.
2. **Never let random splits or mixed protocols slip in.** Random row splits inflate scores via template siblings (`INV-2`), and mixing rows across different `protocol_hash` values invalidates every comparison (`INV-6`). Keep automated guards green.
3. **Measure decode cost before bulk runs.** M0 decode cost was ~1–2 s/shot on small BB codes (56 s/shot on `[[144]]` gross). Always run paired calibration (including `relay-bp` / `tesseract-decoder`) and a timed probe before launching M1 bulk runs (`spec/architecture.md §6`).

---

## Where everything is

| Need | File |
|---|---|
| Plain-English overview, results & usage | `README.md` |
| Beginner visual guide & interactive site | `docs/explainer.md`, `index.html` |
| Detailed M0 write-up (accessible + technical) | `docs/m0-writeup.md` |
| Plain-language project history | `NARRATIVE.md` |
| What must never break (human-gated) | `CONTRACT.md` |
| Multi-agent rules, invariants & compute routing | `AGENTS.md` |
| Verified state, M0 numbers & proven traps | `docs/SUMMARY_STATE.md` |
| Live 2-agent branch board & exact directives | `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md` |
| Session-by-session changelog | `AGENT_LOG.md` |
| What we're building, frontier context & distribution | `spec/product.md` |
| Stack, structure, capability register, compute budget | `spec/architecture.md` |
| Milestones (M0–M4) & exit criteria | `spec/plan.md` |
| Task checklist & backlog | `spec/tasks.md` |
| How correctness is proven & M0 verdict (§7) | `spec/evals.md` |
| Pre-release checklist | `spec/smoke.md` |
| Numbered design decisions (`D-001`–`D-038`) | `spec/decisions.md` |

---

## Standing rules

* **Cost ceiling:** ₹0/month. No servers, no paid APIs, no keys (`INV-9`).
* **`CONTRACT.md` is frozen** until Lead Coordinator proposes and Pushkar explicitly approves M1 protocol amendments (general CSS schedule string, X/Z basis for asymmetric families, optional `relay-bp` v2 protocol after calibration).
* **Anti-metrics (never optimize or headline):** `spearman_random_split`, in-distribution R², GitHub stars.
* **Real headline metric (from M2):** `Recall@30-of-top-10` on a **held-out code family** (with refit variance) vs. `Φ`.
* **Honesty & transparency:** Never round up a failed headline; publish outputs promptly (`INV-10`, Zenodo DOI for M1); never conflate `d_upper` with exact distance (`INV-5`) or predictions with measurements (`INV-1`).
* **Licences & authorship:** Apache-2.0 for source (`LICENSE`, `NOTICE`); CC BY 4.0 for datasets. Commits solely by **Pushkar Kumar** with DCO sign-off (`git commit -s`, `D-012`), zero AI/agent attribution.
