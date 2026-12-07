# BRIEF — qecscreen

*One page. Read in 3 minutes. Rewritten whenever state changes.*

**What this is:** A public labelled dataset and circuit-level ranking model that predict which quantum LDPC codes will perform well **at circuit level**, replacing the $\Phi = kd^2/n$ proxy used by AI code-search loops (OmniQEC, IBM OpenEvolve, multi-agent balanced-product search, Unitary Foundation QEC Challenge).

**Repo:** `https://github.com/Pushkar0997/qecscreen` (public, Apache-2.0 source / CC-BY-4.0 dataset)
**M0 Snapshot:** `evidence/m0-verdict/2026-10-03-1131f10/data/` (242 BB codes, $n \le 72$, $p=0.002$, BP+OSD)
**M1 Dataset Release:** not yet released (in M1 Batch 1 prep)

---

## Where things stand (`2026-12-07`)

* **Milestone:** **M1 — Dataset v0.1 (Batch 1: M0 Defect Fixes + Multi-Family/CSS Foundations + Frontier Calibration)**
* **Previous milestone:** **M0 closed 2026-10-03** (`docs/m0-writeup.md`, `8d19b89`). Verdict: **PROCEED, headline criterion FAIL** — LightGBM beat $\Phi$ cleanly on global Spearman (`0.871` vs `0.242`, diff `0.629 [0.521, 0.750]`), so the kill condition did not fire, but Recall@30-of-top-10 failed to separate (`0.200 [0.000, 0.600]` vs `0.000`) because all 10 top codes came from one held-out weight-4 template (`pair_2_2`).
* **Operating mode:** **LaghavQ / PravahaQ 2-Agent Parallel Branch Isolation.** `main` is LOCKED to the Lead Coordinator. Two parallel worker branches own strictly disjoint files:
  * **Track 1 (`exp/m1-fixes-codes-circuits`):** Fix M0 bugs (`assert_single_protocol` null guard, BB monomial-cancellation admission guard), add **GB** & **HGP** code families + `ids.regenerate`, and build the **general König-depth CSS edge-coloring scheduler** & X/Z-memory circuit builder.
  * **Track 2 (`exp/m1-features-eval-frontier`):** Fix M0 feature/doc debt, add **circuit-level DEM structural features** (zero-decoding hook-error/hyperedge proxies) + scale-invariant Tanner features, add **refit-variance + rank-aware extrapolation baselines**, and build the **frontier decoder paired calibration harness** (`BpOsdDecoder` vs Apache-2.0 `relay-bp` / `tesseract-decoder`).
* **Active remote resources:** none.

---

## Compute Topology (Tiered, ₹0 Spend Lock)

| Tier | Machine | Allowed Work |
|---|---|---|
| **Tier A (Local)** | Windows, 7.77 GB RAM, 2-core/4-thread i3, no GPU | Edits, math verification, fast offline `pytest -q` (`<2 min`, `OMP_NUM_THREADS=2`). **No heavy sweeps.** |
| **Tier B (Campus)** | `Tyrone` (`college-gpu` SSH, campus Ethernet only) — 96 Xeon Gold cores, 446 GiB RAM, 4× Tesla T4 | Optional high-throughput M1 CPU calibration & bulk decoding batches (queued in handoff). |
| **Tier C (Cloud)** | Kaggle (4 CPU / 30h GPU weekly, 12h sessions), Colab, GitHub Actions CI | CI full suite (3.11/3.12/3.13), Kaggle resumable M1 calibration & generation notebooks. |

---

## Where everything is

| Need | File |
|---|---|
| What must never break (human-gated) | `CONTRACT.md` |
| Multi-agent rules, invariants & compute routing | `AGENTS.md` |
| Verified state, M0 numbers & proven traps | `docs/SUMMARY_STATE.md` |
| Live 2-agent branch board & exact directives | `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md` |
| Append-only session journal | `AGENT_LOG.md` |
| What we're building, frontier context & distribution | `spec/product.md` |
| Stack, structure, capability register, compute math | `spec/architecture.md` |
| Milestones & exit criteria | `spec/plan.md` |
| Atomic task backlog | `spec/tasks.md` |
| Verification specs & recorded verdicts | `spec/evals.md` |
| Decision log with rejected alternatives | `spec/decisions.md` |

---

## Standing rules

* **Cost ceiling:** ₹0/month. No servers, no paid APIs, no keys. (INV-9)
* **`CONTRACT.md` is frozen** until Lead Coordinator proposes and Pushkar explicitly approves M1 protocol amendments (general CSS schedule string, X/Z basis for asymmetric families, optional Relay-BP v2 protocol after calibration).
* **Anti-metric — never optimise or headline:** `spearman_random_split`, in-distribution $R^2$, GitHub stars.
* **Real metric:** Recall@30 of the true top-10 on **family-holdout** (with refit variance), vs $\Phi$ and single-feature baselines.
* **Publish before polishing:** M1 closes only with a resolvable Zenodo DOI + HuggingFace mirror (INV-10).
* **Authorship & Licence:** Apache-2.0 (source), CC-BY-4.0 (dataset). Commits solely by **Pushkar Kumar** (DCO sign-off `git commit -s`, zero AI/agent trailers).
