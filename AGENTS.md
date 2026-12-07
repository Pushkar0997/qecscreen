# AGENTS.md — qecscreen

**Read this completely before touching any code.**

This is a research-infrastructure project run by one undergraduate with roughly 10 hours a week, zero budget, and agentic tools doing most of the execution. Optimise for correct, small, reversible steps that a fresh session can pick up cold.

---

## 1. Read order

1. `AGENTS.md` — this file
2. `CONTRACT.md` — what must never break (human-gated; NEVER edit without explicit owner approval)
3. `docs/SUMMARY_STATE.md` — verified M0 numbers, proven failure modes / traps, frontier QEC context
4. `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md` — live 2-agent branch board, exclusive file ownership, exact current tasks
5. `spec/architecture.md` — stack, structure, capability register
6. `spec/plan.md` and `spec/tasks.md` — active milestone and task backlog
7. `AGENT_LOG.md` — top 3 entries, for recent session state

Read `spec/evals.md` before claiming anything works. Read `spec/decisions.md` before proposing an architectural change — it may already have been rejected with reasons.

**If a task conflicts with `CONTRACT.md`, the contract wins.** Stop and flag it. Do not silently resolve.

---

## 1b. Parallel Multi-Agent Branch Isolation (LaghavQ / PravahaQ Protocol)

When working in parallel across multiple agents, these rules are **NON-NEGOTIABLE**:

1. **`main` IS LOCKED TO THE LEAD COORDINATOR / REVIEWER:** Worker agents must **NEVER commit or push directly to `main`** and must **NEVER edit `main`-owned shared ledgers** (`AGENTS.md`, `BRIEF.md`, `CONTRACT.md`, `AGENT_LOG.md`, `NARRATIVE.md`, `CITATION.cff`, `requirements.txt`, `pyproject.toml`, `.github/workflows/*`, `spec/*`, `docs/SUMMARY_STATE.md`, `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md`). Only the Lead Coordinator audits branches, runs integration checks, merges verified wins into `main`, and updates shared specs/ledgers.
2. **Pick ONE Branch & Verify Immediately:** Before writing any code, run `git fetch --all --prune`, check `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md §0`, checkout ONLY your assigned branch (`exp/m1-fixes-codes-circuits` or `exp/m1-features-eval-frontier`), and verify `git branch --show-current` is NOT `main`.
3. **Strict File Ownership (Zero Merge Conflicts):** Edit **ONLY** the files listed in your branch's `Exclusively Owned Files` column in `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md §0`. Never modify the sibling branch's files or `main`-owned files.
4. **Per-Branch Logging & Anti-Slop Gate:** Log observed test outputs, benchmarks, and caveats in your branch's own `docs/EXP_*_LOG.md`. Before committing, pass:
   - `python -m pytest -q` (default fast suite, `<2 min`, `OMP_NUM_THREADS=2`), AND
   - `python C:\Users\Dell\.gemini\config\hooks\anti_slop_check.py <changed_files>` (`0` findings).
5. **Commit Authorship (Hard Lock):** All commits must be authored solely as **Pushkar Kumar** (with DCO `-s` when committing). **NEVER** add `Co-Authored-By:` or any AI/agent attribution in commit messages, PRs, or code comments.
6. **Zero-Regressions Guarantee on M0:** No M1 change may silently alter `protocol_hash` for M0 protocol v1, break M0's frozen 244-code `m0_population()` digest (`5008e14e...`), or break any existing M0 invariant test.

---

## 2. Hard invariants

Never break these without explicit human approval. Full statements with detection methods are in `CONTRACT.md`; these are the operational summaries.

### INV-1 — Predictions are never presented as measurements
`pred_*` and `true_*` never merge. No helper silently falls back to the model.

### INV-2 — Splits are grouped by construction program
`train_test_split` on code rows is banned. Headline metric is family-holdout.

### INV-3 — Thin labels are censored, not estimated
Fewer than 100 observed logical failures means `censored = True` and a null `true_ler`.

### INV-4 — One LER formula, defined in CONTRACT
Per round, per logical qubit. Produced only by `qecscreen.protocol.logical_error_rate`.

### INV-9 — Zero recurring cost
No servers, no paid services or APIs, no managed databases. The package needs no key; the one credential permitted is a read-only GitHub token for this project's own repository, read from Kaggle/Colab secrets by a notebook's install cell (D-028). The repo is public (D-030), so that token is optional: the install cell uses it only if the secret exists and otherwise installs from the plain URL. Runs on a laptop, Kaggle or Colab. If a task appears to need one of these, stop and flag it — there is always another way and the constraint is not negotiable.

### INV-11 — Licence and attribution files are not optional
`LICENSE`, `NOTICE` and `CITATION.cff` stay current. Never delete or empty them, never
add a GPL/AGPL dependency that would force relicensing, and never merge an external
contribution without DCO sign-off (`git commit -s`) — see D-012, which explains why
that is impossible to retrofit.

### INV-10 — Publish before polishing
The M0 verdict is posted publicly within **7 days** of being recorded, whatever it says, including if it kills the project. Any task whose effect is to make an unpublished thing nicer is deferred. This exists because the stated failure mode for this project is a perfectionist spiral, not a lack of ability.

---

## 3. Stack — pinned

| Layer | Choice | Version |
|---|---|---|
| Language | Python | 3.11, 3.12 **and** 3.13 |
| Circuit simulation | `stim` | ≥1.14,<2 |
| (transitive, not used) | `sinter` | ≥1.14,<2 — installed only because `ldpc` depends on it; off the label path (D-026), version never in `protocol_hash` |
| Decoder | `ldpc` (Roffe) | ≥2.1,<3 |
| Arrays | `numpy` | ≥1.26,<3 |
| Tables | `pandas` + `pyarrow` | ≥2.2 / ≥15 |
| Graphs | `networkx` | ≥3.2 |
| Baseline model | `scikit-learn`, `lightgbm` | ≥1.4 / ≥4.3 |
| Statistics | `scipy` | ≥1.12 |
| GNN (M3 only) | `torch`, `torch-geometric` | pinned at M3, not before |
| Tests | `pytest` | ≥8.0 |
| Env | `pip` + `requirements.txt` | — |

`pip` and `requirements.txt` rather than Poetry or uv, because Kaggle and Colab are pip environments and the project must install in one cell.

**Do not add a dependency** without checking: is it needed, is it maintained, does it install on Kaggle without a compiler, does it need an API key, **and is its licence compatible with Apache-2.0 redistribution**. A GPL or AGPL dependency would force this project to relicense — flag it and stop rather than adding it. Record every addition in `spec/decisions.md`.

**Do not import torch outside `src/qecscreen/models/gnn/`.** It is a heavy optional dependency and the data pipeline must run without it.

---

## 4. Working rules

**One task per change, one commit, task ID in the message.** Do not batch. Do not refactor files you were not asked to touch. Commit format: `<type>(<scope>): <task-id> <summary>`.

**State the milestone before you start.** First line of any session response: which milestone is active and which task you propose. If you cannot say, you have not read `spec/plan.md`.

**Report what you changed.** Files created, files modified, public functions whose signature changed, spec files that now need updating, and anything you noticed but did not fix.

**Update the spec in the same change as the code.** A spec that has drifted is worse than none, because the next agent trusts it.

**When that rule conflicts with one-task-one-commit, spec-and-code-together wins.** A change that alters `CONTRACT.md` or a `spec/` document *and* the code implementing it ships as a single commit, even when it spans two task IDs or two approved items. Splitting them produces a commit in which the spec and the implementation disagree, and the next agent trusts the spec. When you merge for this reason, name every task ID in the commit message and say why in `AGENT_LOG.md` — the merge should be visible, not silent.

**Do not invent values.** If you need a constant, a convention, or a capability and it is not in `CONTRACT.md` or `spec/architecture.md`, stop and ask. Do not pick one and proceed. This project is full of choices that look arbitrary and are not.

**Prefer improving over adding.** Given a choice between a new feature and making an existing one correct, make it correct.

**If a task fails twice, stop.** Do not try a third time. Two failures means the task is underspecified — escalate to rewrite the *task*, not to a bigger model doing the same work.

**Long-running jobs are checkpointed.** Any data-generation run writes partial results to Parquet every batch and can resume from disk. Kaggle sessions die at 12 hours and Colab dies whenever it feels like it. A job that loses 6 hours of work because it held everything in memory is a defect, not bad luck.

---

## 5. Definition of done

- [ ] Tests pass clean — no errors, no new warnings. **Locally, run only the default suite** (`pytest -q`); the slow tests run in CI, which runs the full suite on every leg. The owner's laptop is not for heavy compute
- [ ] Acceptance criteria observably met
- [ ] Relevant test in `spec/evals.md` passes
- [ ] `spec/smoke.md` passes for the affected area
- [ ] Spec updated if behaviour diverged
- [ ] `spec/tasks.md` checkbox ticked
- [ ] `AGENT_LOG.md` entry written
- [ ] If the session produced a finding worth explaining to a person — a wrong assumption corrected, a criterion that changed, a surprising measurement — append an entry to `NARRATIVE.md`. Routine task completion does not qualify.
- [ ] Committed with the task ID in the message
- [ ] **Pushed to `origin`**
- [ ] **CI checked on the pushed commit** through the public GitHub API (`https://api.github.com/repos/Pushkar0997/qecscreen/actions/runs?head_sha=<full sha>`), and its conclusion reported. Not done while that run is still in progress or has failed

Push at the end of **every** session, including a session that ends mid-task — the remote is the backup, and it is the only thing that lets CI look at the work at all. Commits that sit locally are invisible to CI and die with the laptop; this rule exists because twelve of them once accumulated in a single day.

Because the slow tests run only in CI, a pushed commit is not verified until CI has finished on it. Report the run's conclusion for the exact pushed SHA, not for an earlier commit, and do not report the work as done while that run is queued, in progress or red.

"It runs" is not done. "The numbers look reasonable" is emphatically not done — reasonable-looking wrong numbers are this project's characteristic failure. And work that exists on exactly one disk is not done either.

---

## 6. Vocabulary

Use these words with these meanings, consistently.

- **Code** — a quantum error-correcting code, specified by `H_X` and `H_Z`. Never means source code. When you mean source code, say "source".
- **Construction program** — the parameterised recipe that generates a family of codes (e.g. the BB polynomial template). The unit of grouping for splits.
- **Family** — a class of construction programs: BB, GB, HGP, TB. The unit of the headline holdout.
- **Label** — a measured `true_ler` from a real Stim + decoder run: a **Z-basis memory** LER, per round per logical qubit (D-025).
- **Prediction** — model output, always `pred_*`.
- **Proxy** — a cheap scalar used for screening. Φ = kd²/n is *the incumbent proxy*, and it is the baseline we must beat.
- **Screening** — ranking many candidates cheaply to decide which few get expensive evaluation. The task this project exists to improve.
- **Protocol** — the frozen tuple of noise model, p, rounds, decoder and scheduling. Identified by `protocol_hash`.
- **Censored** — a row with too few observed failures to be a point estimate.

Avoid: "accuracy" (say which metric), "performance" (say LER or say runtime), "distance" without saying exact or upper bound.

---

## 7. Compute budget & tiered routing

No metered paid services (INV-9). The constrained resource is **CPU hours**, and it binds before anything else.

| Tier / Resource | Specs / Ceiling | Allowed Work & Rules |
|---|---|---|
| **Tier A — Local Laptop** | Windows, **7.77 GB RAM**, 2-core/4-thread Intel i3, no GPU | Control plane ONLY: edits, math verification, fast offline `pytest -q` (`<2 min`, `OMP_NUM_THREADS=2`, `n_jobs=2`). **NEVER** run slow sweeps, large decoders, or `pytest -n auto` locally. Always use `python` (never `python3`). |
| **Tier B — College Server (`Tyrone`)** | SSH `college-gpu` (campus Ethernet only): 96 Xeon Gold cores, 446 GiB RAM, 4× Tesla T4 | Optional high-throughput M1 decoder calibration & bulk decoding batches (and M3 GNN training). Never assume live off-campus access; queue runnable jobs in `docs/NEXT_DIRECTIONS_AGENT_HANDOFF.md`. Never commit SSH IPs/creds. |
| **Tier C — Kaggle** | ~30 h/week, 12 h max session, 4 CPU cores (or GPU/TPU) | Publicly reproducible bulk generation & calibration notebooks (6-cell D-028 template). Every run must checkpoint to disk per batch. |
| **Tier C — Colab Free** | Variable, unreliable | Interactive checks and install verification only. |
| **GitHub Actions CI** | Free for public repos (3.11, 3.12, 3.13) | Full test suite (`-m "slow or not slow"`) and no-compiler install check ONLY. **Never** bulk data generation. |

Worst-case arithmetic, written down so a future change fails loudly rather than silently overspending — see `spec/architecture.md §6`. Any change to `MAX_SHOTS`, `SHOT_BATCH` or `osd_order` requires recomputing it in the same commit.

If a generation run is projected to exceed its milestone's stated CPU budget, stop and report rather than starting it.
