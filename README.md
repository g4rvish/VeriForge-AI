# VeriForge AI

**A self-verifying, cost-disciplined physical-engineering agent harness** for **Google – Agent Harness on Physical-Engineering's Last Exam (PLE)**, built on top of Google's `custom-openai` starter harness.

> [!IMPORTANT]
> **Status: `v0.5.1` Integrated (`22 / 29` Dev Artifacts Accepted — Official `google-cloud/<id>` Run Pending)**
> - **Offline & container verification:** **PASS** (`72/72` unit + integration + regression tests OK, `uid 1000` read-only Docker bundle `115 MiB`, live `ifcopenshell.validate(..., express_rules=True)` verified inside the task container, `kit validate`, `kit build`, and `kit artifacts` **22/29 `ok`**).
> - **Dev-set progress (mixed local free-tier `gemini-3.1-flash-lite` / `gemini-3.5-flash-lite` runs, ₹0 spent; official submission remains pinned to `google-cloud/gpt-oss-120b`):**
>   - **Accepted tasks:** **`22 / 29`** (**`14 / 22`** non-zero) — **sum `2.205409`**
>   - **Team mean (22 accepted):** **`0.100246`** | **Team mean (all 29):** **`0.076049`**
>   - **Garvish's 14-task average:** **`0.128089`** (`14/14` completed, sum **`1.793244`**)
> - **Remaining blockers for official submission:** (1) 7 missing teammate tasks (`eor-review-corrections`, `engineers-estimate-check`, `footing-settlement-verification`, `fill-compaction-acceptance`, `shoring-design-verification`, `emergency-spillway-check`, `pre-application-capacity-response`); (2) official `google-cloud/<id>` evaluation run from a single frozen commit (`manifest.json` currently mixes `v0.3`/`v0.4`/`v0.5`/`v0.5.1` local runs); (3) reaching the Stage 2 mean score floor (`≥ 0.138`).

---

## Why VeriForge AI?

PLE evaluates long-horizon structural, civil, electrical, and mechanical engineering tasks across messy project folders using:

$$s = 0.4 \cdot p + 0.6 \cdot (G \cdot O')$$

where `p` measures constraint/process satisfaction, `O'` measures deliverable/objective quality, and **`G ∈ {0, 1}` is a hard safety and completeness gate**: breaking even one critical constraint caps the score at `0.4`. On top of that, Stage 2 ranks finalists (mean score ≥ `0.138`) on a **performance–cost Pareto frontier**.

VeriForge AI targets both axes directly with **zero extra bundle bloat** (all `veriforge/` modules are pure Python stdlib):

1. **Protect `G = 1` with deterministic checks before LLM sign-off**
   - On-disk binary & structural probe (`veriforge/verification/file_probe.py`): magic-byte OOXML/ZIP checks with `testzip()`, `%PDF-` check, `.zip` non-empty check, `py_compile` for `.py`, `json.loads` for `.json`, `ISO-10303-21` header for `.ifc`, ASCII/binary header check for `.dxf`, 0-byte checks, and parent-directory misplaced-file detection (e.g., `/filesystem/`).
   - Task-aware semantic optimization CSV validator (`veriforge/verification/semantic_checks.py`): catches duplicate candidate IDs, missing prompt-listed or repeated-labeled candidates (`Design A: ...`), duplicate `Selected`/`Best` summary pseudo-rows, blank constraint outcomes, missing rejection reasons for failing rows, multiple/missing/infeasible selected optima, and suboptimal feasible selections.
   - Persisted Constraint Register audit (`veriforge/verification/register.py`): parses `/tmp/veriforge_constraints.json` (native or simple list/dict schema), deterministically computes `G` and `p`, blocks false `PASS` on any `FAIL` or `UNVERIFIED` hard constraint, and **re-injects the register after `compact()`** so hard constraints survive multi-hour context compaction.
2. **Eliminate confirmation bias & silent false passes**
   - Fresh-context independent QA reviewer (`veriforge/verification/reviewer.py`): sees only the task instruction, on-disk probe report, Constraint Register audit, and worker summary — never the worker's chain-of-thought.
   - Guaranteed post-repair re-verification: repair rounds always re-run both deterministic probes and independent review. Unparseable reviewer output, budget exits mid-repair, or failed post-repair checks emit an explicit `[VERIFORGE STATUS: UNVERIFIED / NOT PASSED]` banner instead of falsely claiming success.
3. **Cut wasted tokens & spin loops (Pareto cost axis)**
   - `FileReadCache`: deduplicates unchanged text reads across turns (invalidated on writes/edits, potentially mutating `bash`, and compaction).
   - Hardened `BashRepeatGuard`: blocks exact repeats, repeated failing command skeletons, and varied complex inline `python3 -c` retry loops (redirecting the agent to `write_file` + `python3 script.py`). Resets **only** on verified effective workspace changes (SHA-256 fingerprint of paths/sizes/mtimes).
   - `BudgetTracker`: optional per-task caps on tokens, LLM calls, and estimated USD cost, plus Claude `cache_control` prompt-prefix marking.
4. **Full engineering library (`veriforge/`, ready for in-container helper wiring)**
   - `doc_intel/`: workspace inventory with SHA-256 dedup & revision governance (`inventory.py`), stdlib-first DOCX/XLSX/CSV/plain + optional PDF extractors (`extractors.py`), BM25 retrieval (`retrieval.py`), and source-cited provenance tracking (`provenance.py`).
   - `planning/`: structured engineering plan schemas (`schemas.py`), Kahn topological scheduler (`planner.py`), safe AST math evaluator & unit converter (`calc_tools.py`).
   - `repair/`: `BestResultKeeper` snapshot protection for `G = 1` candidates (`snapshot.py`) and stall-detecting `RepairController` (`controller.py`).

---

## Architecture

```mermaid
flowchart TD
    T["Task Container (No Internet)<br/>Project files, PDF/XLSX/DOCX/CAD, MCP servers"]
    E["Evaluator / WebSocket Bridge (taskbridge.py)"]
    S["Serve Container (serve.py -> harness.py, uid 1000, read-only root)"]
    M["Model API (google-cloud/&lt;id&gt; via egress proxy)"]

    T <--> E
    E <--> S
    S <--> M

    subgraph VF["veriforge/ (pure stdlib, 0 extra bundle bloat)"]
      DI["doc_intel/<br/>inventory, extractors,<br/>BM25 retrieval, provenance"]
      PL["planning/<br/>schemas, Kahn scheduler,<br/>safe calc &amp; unit tools"]
      VR["verification/<br/>file_probe (OOXML/PDF/ZIP/PY/JSON/IFC/DXF),<br/>semantic_checks (CSV), register (G-gate), reviewer"]
      RP["repair/<br/>FileReadCache, BashRepeatGuard,<br/>BudgetTracker, snapshot, controller"]
    end

    S --> VF
```

---

## Repository Layout

```text
VeriForge-AI/
├── submission.yaml             # Eligible model_api: google-cloud/gpt-oss-120b + /opt/harness build
├── serve.py                    # Slim WebSocket server entry point wrapping harness.solve
├── harness.py                  # Core agent loop, caching, loop guard, probes, register audit, QA review
├── taskbridge.py               # Unmodified Google WebSocket/MCP transport layer
├── requirements.txt            # Pinned openai==3.26.1 + websockets==15.0.1
├── scripts/
│   └── playground.py           # Isolated Docker CLI playground reusing the real VeriForge harness
├── veriforge/
│   ├── doc_intel/              # inventory.py, extractors.py, retrieval.py, provenance.py
│   ├── planning/               # schemas.py, planner.py (Kahn topo-sort), calc_tools.py
│   ├── verification/           # register.py (G-gate + JSON audit), checks.py, file_probe.py, semantic_checks.py, reviewer.py
│   └── repair/                 # snapshot.py, controller.py, budget.py (BudgetTracker, FileReadCache, BashRepeatGuard)
├── tests/                      # 60 offline unit + integration + regression tests (zero API cost)
├── docs/
│   ├── EVALUATION_PLAN.md      # Official benchmark protocol & failure analysis
│   └── KAGGLE_WRITEUP.md       # <=2,000-word Kaggle competition writeup draft
├── CONTRIBUTING.md             # 4-person setup & branch workflow
└── LICENSE                     # Apache License 2.0
```

---

## Validation vs. Benchmark Results (All Real, Zero Fabricated Data)

### A. Infrastructure & Harness Validation — **PASS**

| Check | Result | Detail |
|---|---|---|
| Offline unit + integration + regression tests (`tests/`) | **PASS** | `60/60` tests passing in `0.880 s` — covers `file_probe` (including explicit output-path checks & JSON/IFC/DXF), semantic CSV, `BashRepeatGuard`, `ConstraintRegister` audit & compaction survival, post-repair verification, `drop_effort`, missing-file handling, `MIN_CALL_INTERVAL_SEC` pacer, `playground.py` |
| Production container test (`uid 1000`, `--read-only`) | **PASS** | Real `openai==3.26.1` + `websockets==15.0.1` (`28/28` pre-v0.3 suite) |
| `kit validate` | **PASS** | `ok: veriforge-ai, google-cloud/gpt-oss-120b (gpt-oss 120B); egress none` |
| `kit build` | **PASS** | `bundle 115 MiB, built in 41 s; serve image plebench-serve:d59986075976e8e0` |
| Live `kit check` (Ollama `qwen3:8b`, RTX 5050) | **PASS** | `listen` 3 s, `smoke` (`hello.txt`, 84 s), `mcp` (`mcp.txt`, 131 s) |
| Live on-disk `file_probe.py` execution | **PASS** | Fired inside production container at Step 23 of `roof-deck-design` v0.2 |
| Live Docker playground (`qwen2.5:3b`, `--network none --read-only`) | **PASS** | `M = 54.00 kNm` → `report.md` (`43 B`), `file_probe` 0 issues, fresh reviewer JSON `PASS` in `4.80 s` (`2,371` in / `2,032` cached = **`85.7%`** / `132` out, 3 LLM calls) |

### B. Real Official PLE Verifier Runs (All Real, ₹0 Spent)

*(Executed via `eval/run.py` with `openai-compatible/` local/free-tier endpoints — keeping `main`'s `submission.yaml` pinned to `google-cloud/gpt-oss-120b`.)*

| Run | Harness | Task | Model | Score (`paper_score`) | Grader Detail | Runtime | Tokens (In / Cached / Out) | Cache Hit | Key Finding → Fix |
|---|---|---|---|---|---|---|---|---|---|
| 1 | v0.1 | `data-hall-mep-routing` | `qwen3:8b` (`4k`) | `0.000` | — | `696 s` | `21,760` / `2,619` / `14,062` | `12.0%` | Text-only 8B cannot read 7 PNGs; wrote broken Python via `echo` → `write_file` rule |
| 2 | v0.1 | `data-hall-mep-routing` | `qwen3-16k` (`16k`) | *timeout* | — | `>1,800 s` | — | — | CPU spill crippled throughput; halted cleanly by 30-min cap |
| 3 | v0.1 | `roof-deck-design` | `qwen3-8k` (`8k`) | `0.000` | — | `244 s` | `38,048` / `22,806` / `9,986` | `59.9%` | Fake 163 B plain-text `.xlsx` in `/filesystem/`; blind reviewer missed it → `file_probe.py` (`ab7dd87`) |
| 4 | v0.2 | `roof-deck-design` | `qwen3-8k` (`8k`) | `0.000` | — | `730 s` | `136,269` / `119,234` / `30,729` | **`87.5%`** | `file_probe.py` fired live; exposed 14× `ls` loop & 0 B `submission.zip` → ZIP audit + `BashRepeatGuard` (`b6d32df`) |
| 5 | v0.3 | `wind-diaphragm-shear` | `qwen3-8k` (`8k`) | *timeout* | — | `>900 s` | — | — | Exceeded 15-min cap cleanly; zero leaked containers |
| 6 | `ff57a51` | `roof-deck-design` | `qwen2.5:3b` (Ollama) | `0.000` | `0 files` | `868 s` | `20,223` / `13,942` / `34,484` | `68.9%` | 3B looped 34k output tokens; never wrote `submission.zip` |
| 7 | `ff57a51` | `roof-deck-design` | `gemini-3.5-flash-lite` | `0.000` | `0 files` (refused) | `590 s` | `2,133,971` / `1,914,142` / `20,023` | **`89.7%`** | Built all real deliverables (`submission.zip` 21 KB) in `/filesystem/output/` instead of nested project folder + `register=no` on grouped JSON → `f1f2b0f` |
| **8** | **`15ece72`** | **`roof-deck-design`** | **`gemini-3.5-flash-lite`** | **`0.071429`** | **`parse_ok: true`, `O_raw=0.8172`, `prec=1.0`, `recall_h=0.259`, `register=yes`, accepted `artifacts/`** | **`916 s`** | **`2,848,816` / `1,476,075` / `41,798`** | **`51.8%`** | First real non-zero accepted PLE score! Survived 429/503 storms cleanly; entire remaining gap is **constraint recall** (`[h=1]=0` forfeited `0.6 × 0.8172`) |

Subsequent trace-driven hardening (verified offline & in regression tests):
- `58ddf02` — Mandatory post-repair re-verification; never emits a false `PASS` on unverified/unparseable/budget-stopped runs.
- `70b67ce` & `30af164` — General semantic optimization CSV validation (candidates, duplicates, summary pseudo-rows, rejection reasons, feasibility & optimality).
- `d4c8650` — Hardened `BashRepeatGuard`: workspace-fingerprint reset check + blocks varied complex inline `python3 -c` retry loops.
- `f794932` — Clean separation of `serve.py` (thin WebSocket entrypoint) and `harness.py` (agent logic).
- `9b5cf67` — Cross-platform `TemporaryDirectory` CSV probe fix (Windows + Linux), `.json`/`.ifc`/`.dxf` probe checks, and `/tmp/veriforge_constraints.json` `G`-gate auditing + survival across `compact()`.
- `1e82d9b` — Extended `drop_effort()` to auto-drop `reasoning_effort` on non-thinking Ollama models (`"does not support thinking"`).
- `d8fb72d` — Caught `OSError` in `run_tool()` and missing-file `edit_file()` gracefully (returns actionable `write_file` hint instead of crashing).
- `1aef5c1` — Omitted `tools` / `tool_choice` on tool-free calls (fixing empty fresh-context reviewer responses on Ollama/small endpoints; prior `qwen2.5:3b` trace with wrong `108 kNm` calculation was honestly flagged `UNVERIFIED / UNPARSEABLE` instead of passing).
- `f1f2b0f` — Extracted explicit absolute output paths from task instructions (preventing wrong-subfolder `./output/` drops) and added grouped `hard_constraints`/`soft_constraints` JSON support to `audit_constraint_register_json()`.
- `15ece72` — Added optional `MIN_CALL_INTERVAL_SEC` pacer (default `0`, zero Stage 2 overhead) + `180 s` retry backoff for transient 429/503 spikes.

---

## Quick Start (Offline, Zero API Cost)

```bash
# 1. Run all 60 unit + integration + regression tests
python3 -m unittest discover -s tests -v

# 2. Validate submission.yaml without Docker
cd ../ple && uv run python -m kit validate ../veriforge-ai

# 3. Build the production serve container (no paid API calls)
cd ../ple && uv run python -m kit build ../veriforge-ai
```

## Documentation

- [`docs/KAGGLE_WRITEUP.md`](docs/KAGGLE_WRITEUP.md) — Competition writeup draft (≤ 2,000 words, ready for final SHA & real `results.json` metrics).
- [`docs/EVALUATION_PLAN.md`](docs/EVALUATION_PLAN.md) — Low-cost Vertex AI evaluation sequence, model selection, and artifact freeze checklist.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — Team environment setup and module ownership.

## License

Licensed under the [Apache License 2.0](LICENSE) (preserving Google LLC's copyright notice from the `custom-openai` starter harness).

## Development Scoreboard (22 / 29 Accepted)

> **Provenance notice:** Scores below are genuine `eval/run.py` verifier outputs from local free-tier runs (`gemini-3.1-flash-lite` / `gemini-3.5-flash-lite`, ₹0 additional spend) across `v0.3`–`v0.5.1`. Official `submission.yaml` remains pinned to `google-cloud/gpt-oss-120b`. Full per-run telemetry is tracked in [docs/EXPERIMENT_TRACKER.csv](docs/EXPERIMENT_TRACKER.csv).

| Task ID | Owner | Score | Run Provenance |
|---|---|---:|---|
| `permission-to-operate-memo` | Garvish | **`0.340909`** | `veriforge-v05-b82ab26-gemini31flashl-permission-to-operate-memo-20270101-125812` |
| `solar-witness-test-package` | Garvish | **`0.268657`** | `veriforge-v05-b82ab26-gemini31flashl-solar-witness-test-package-20270101-124647` |
| `les-mesh-resolution` | Garvish | **`0.243902`** | `veriforge-v05-b82ab26-gemini35flashl-les-mesh-resolution-20270101-144823` |
| `frame-extension-method` | Teammate | **`0.208600`** | `veriforge-ai-20261231-064948` |
| `fire-test-validation-memo` | Garvish | **`0.187500`** | `veriforge-v05-b82ab26-gemini31flashl-fire-test-validation-memo-20270101-140009` |
| `backfeed-energization-reply` | Garvish | **`0.163934`** | `veriforge-v051-7ebaedb-gemini35flashl-backfeed-energization-reply-20270101-153349` |
| `fire-solve-convergence` | Garvish | **`0.155039`** | `veriforge-v05-b82ab26-gemini31flashl-fire-solve-convergence-20270101-140602` |
| `solar-supplemental-review` | Garvish | **`0.181818`** | `veriforge-v052-d34d5b6-gemini31flashl-solar-supplemental-review-20270102-123642` |
| `roof-deck-design` | Teammate | **`0.095238`** | `veriforge-ai-20261231-171739` |
| `seismic-diaphragm-shear` | Teammate | **`0.082353`** | `veriforge-ai-20261231-061649` |
| `lv-cable-sizing` | Garvish | **`0.081558`** | `veriforge-v051-7ebaedb-gemini35flashl-lv-cable-sizing-20270101-154248` |
| `cooling-water-flush-plan` | Garvish | **`0.100000`** | `veriforge-v052-d34d5b6-gemini35flashl-cooling-water-flush-plan-20270102-132819` |
| `division-26-specifications` | Garvish | **`0.069927`** | `veriforge-free-gemini31flas-division-26-specifications-20261231-114648` |
| `landscape-sheet-revision` | Teammate | **`0.025974`** | `veriforge-ai-20261231-105838` |
| `data-center-site-model` | Teammate | **`0.000000`** | `veriforge-ai-20261231-092259` |
| `data-hall-device-takeoff` | Garvish | **`0.000000`** | `veriforge-free-gemini31flas-data-hall-device-takeoff-20261231-114157` |
| `data-hall-mep-routing` | Garvish | **`0.000000`** | `veriforge-free-data-hall-mep-routing-20261231-104140` |
| `data-hall-mep-routing-offset` | Garvish | **`0.000000`** | `veriforge-free-gemini31flas-data-hall-mep-routing-offset-20261231-113408` |
| `foundation-strategy` | Teammate | **`0.000000`** | `veriforge-ai-20261231-111003` |
| `heat-rejection-life-cycle-cost` | Garvish | **`0.000000`** | `veriforge-free-31fl-heat-rejection-life-cycle-cost-20261231-112546` |
| `mv-conveyance-study` | Teammate | **`0.000000`** | `veriforge-ai-20261231-113022` |
| `wind-diaphragm-shear` | Teammate | **`0.000000`** | `veriforge-ai-20261231-060204` |
| `emergency-spillway-check` | Teammate | *missing* | — |
| `engineers-estimate-check` | Teammate | *missing* | — |
| `eor-review-corrections` | Teammate | *missing* | — |
| `fill-compaction-acceptance` | Teammate | *missing* | — |
| `footing-settlement-verification` | Teammate | *missing* | — |
| `pre-application-capacity-response` | Teammate | *missing* | — |
| `shoring-design-verification` | Teammate | *missing* | — |
