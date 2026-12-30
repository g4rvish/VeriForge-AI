# VeriForge AI

**A self-verifying, cost-disciplined physical-engineering agent harness** for **Google – Agent Harness on Physical-Engineering's Last Exam (PLE)**, built on top of Google's `custom-openai` starter harness.

> [!IMPORTANT]
> **Status: Code Hardened & Locally Tested — Official `google-cloud/<id>` Run & `artifacts/` Pending**
> - **Offline & container verification:** **PASS** (`86/86` unit + integration + regression tests passing in `0.491 s`, `uid 1000` read-only Docker bundle `115 MiB`, live `kit validate`, `kit build`, `kit check` smoke + MCP, and live in-container `file_probe.py` execution).
> - **Local smoke benchmark (`qwen3:8b`, text-only, 8 GB VRAM):** **`0.000`** across measured runs (used strictly to uncover and fix harness failure modes — up to **87.5%** prompt cache hit rate observed).
> - **Official competition `artifacts/`:** **Not generated yet.** Before submitting to Kaggle, run `eval/run.py` on an eligible `google-cloud/<id>` model from a frozen commit, validate with `kit artifacts` and `kit check`, and commit `artifacts/` with its matching `manifest.json`. No benchmark scores or artifacts have been fabricated.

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
├── tests/                      # 86 offline unit + integration + regression tests (zero API cost)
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
| Offline unit + integration + regression tests (`tests/`) | **PASS** | `86/86` tests passing in `0.491 s` (adds bullet/table archive-member extraction, non-blocking reused-basename warnings, and non-thinking `drop_effort()` compatibility) |
| Production container test (`uid 1000`, `--read-only`) | **PASS** | Real `openai==3.26.1` + `websockets==15.0.1` (`28/28` pre-v0.3 suite) |
| `kit validate` | **PASS** | `ok: veriforge-ai, google-cloud/gpt-oss-120b; egress none` |
| `kit build` | **PASS** | `bundle 115 MiB`, `26 s` (`plebench-serve:dc12558ffef19033`; 0 extra dependency bloat) |
| Live `kit check` (Ollama `qwen3:8b`, RTX 5050) | **PASS** | `listen` 3 s, `smoke` (`hello.txt`, 84 s), `mcp` (`mcp.txt`, 131 s) |
| Live on-disk `file_probe.py` execution | **PASS** | Fired inside production container at Step 23 of `roof-deck-design` v0.2 |

### B. Engineering Benchmark Runs — **`0.000` on Local `qwen3:8b` (Harness Debugging Only)**

*(Local smoke tests via `openai-compatible/` — **not** official competition `artifacts/`.)*

| Run | Harness | Task (`grading: checks`) | Model & Context | Score | Runtime | Tokens (In / Cached / Out) | Cache Hit | Empirical Finding → Fix |
|---|---|---|---|---|---|---|---|---|
| 1 | v0.1 | `data-hall-mep-routing` | `qwen3:8b` (`4096`, `100% GPU`) | `0.000` | `696 s` | `21,760` / `2,619` / `14,062` | `12.0%` | Text-only 8B cannot read 7 PNGs; wrote broken Python via `echo` → explicit `write_file` rule |
| 2 | v0.1 | `data-hall-mep-routing` | `qwen3-16k` (`16384`, `20% CPU / 80% GPU`) | *timeout* | `>1,800 s` | — | — | CPU spill crippled throughput; halted cleanly by 30-min cap |
| 3 | v0.1 | `roof-deck-design` | `qwen3-8k` (`8192`, `100% GPU`) | `0.000` | `244 s` | `38,048` / `22,806` / `9,986` | `59.9%` | Fake 163 B plain-text `.xlsx` in `/filesystem/`; blind reviewer missed it → `file_probe.py` (`ab7dd87`) |
| 4 | v0.2 | `roof-deck-design` | `qwen3-8k` (`8192`, `100% GPU`) | `0.000` | `730 s` | `136,269` / `119,234` / `30,729` | **`87.5%`** | `file_probe.py` fired live; exposed 14× `ls` loop & 0 B `submission.zip` → ZIP audit + `BashRepeatGuard` (`b6d32df`) |
| 5 | v0.3 | `wind-diaphragm-shear` | `qwen3-8k` (`8192`, `100% GPU`) | *timeout* | `>900 s` | — | — | Exceeded 15-min cap cleanly; zero leaked containers |

Subsequent trace-driven hardening (verified offline & in regression tests):
- `58ddf02` — Mandatory post-repair re-verification; never emits a false `PASS` on unverified/unparseable/budget-stopped runs.
- `70b67ce` & `30af164` — General semantic optimization CSV validation (candidates, duplicates, summary pseudo-rows, rejection reasons, feasibility & optimality).
- `d4c8650` — Hardened `BashRepeatGuard`: workspace-fingerprint reset check + blocks varied complex inline `python3 -c` retry loops.
- `f794932` — Clean separation of `serve.py` (thin WebSocket entrypoint) and `harness.py` (agent logic).
- `9b5cf67` — Cross-platform `TemporaryDirectory` CSV probe fix (Windows + Linux), `.json`/`.ifc`/`.dxf` probe checks, and `/tmp/veriforge_constraints.json` `G`-gate auditing + survival across `compact()`.
- `feat/gemini-dev-backend` (`ff4832a`, `0bce9bf`, `7d5a9c5`, local HEAD) — Alternative free-tier Gemini dev backend (separate from official `submission.yaml`), preserved sanitized synthetic run evidence in `docs/runs/`, explicit malformed/unrecognized Constraint Register flagging, schema + workspace-scoped `read_file` prompt rules, and latency/`reported_models` tracking in `run_independent_review()`.

### C. Controlled Synthetic Comparison (Docker Playground, Not Official PLE Score)

Exact same commit (`0bce9bf`), prompt, Docker sandbox (`python:3.12-slim`, `--network none`, `--read-only`), `--max-repair-rounds 2`, `--max-llm-calls 14`. Evidence saved in [`docs/runs/`](docs/runs/).

| Metric | Gemini (`gemini-3.5-flash`) | Ollama (`qwen3-8k:latest`) |
|---|---|---|
| Verdict / Semantic CSV | **PASS** / `[]` | **PASS** / `[]` |
| Runtime | `473.86 s` (`188.13 s` excl. `285.73 s` stall) | `163.30 s` |
| LLM / Tool calls | `11` / `9` | `6` / `2` |
| Tokens (in / cached / out) | `43,689` / `2,683` / `2,758` | `7,777` / `5,134` / `6,588` |
| Constraint register / `verify.py` | Wrote custom schema (`register=no` → now flagged) / Yes | Not created (`register=no`) / No |
| Final-text vs disk CSV fidelity | Exact match | Minor mismatch (`D` shown as `No` in text, blank on disk) |

### D. Real PLE Local Pilot — Before vs. After Trace-Backed Fixes (`heat-rejection-life-cycle-cost`, `qwen3-8k:latest`)

Sanitized summaries only in [`docs/runs/`](docs/runs/) (no generated ZIP archives or restricted task inputs committed):

| Metric | Pilot v1 (`fc4b90d`) | Pilot v2 (`8e4cd96`) |
|---|---|---|
| Official Score | `0.000` | `0.000` |
| `exit_code` / `kit artifacts` | `1` — **REFUSED** (`empty`) | **`0` — Accepted** (`output/submission.zip`) |
| Task runtime / Requests | `110 s` / `4` | `251 s` / `14` |
| Tokens (in / cached / out) | `24,836` / `6,263` (`25.2%`) / `3,912` | `60,309` / `28,387` (`47.1%`) / `9,204` |
| Binary `cat *.docx` context poison | Poisoned 8K context | **Blocked live** → wrote `dc02_extractor.py` |
| Loop guard / missing-ZIP gate | Neither fired | **Both fired live** → agent created `output/submission.zip` |
| Verifier failure reason | Missing `output/submission.zip` | Missing inner engineering deliverables (ZIP only repackaged inputs + helper) → addressed by generic SHA-256 ZIP-content validator |
| GPU temp (max) / VRAM (max) | `87°C` / `6,168 MiB` | `87°C` / `6,168 MiB` (`THERMAL_ABORT=0`) |

### E. Second Local Vision/Tool Pilot (`cooling-water-flush-plan`, `ministral3-8k:latest`)

Sanitized summary in [`docs/runs/2026-12-30-ministral-flush-pilot.json`](docs/runs/2026-12-30-ministral-flush-pilot.json) (no ZIP archive or inputs committed):
- Attempt v1 (`e39b1e5`): stopped in `4 s` on HTTP `400: '"ministral3-8k:latest" does not support thinking'` → fixed in `65665a0` (`Agent.drop_effort()`).
- Attempt v2 (`65665a0`): `score=0.000`, `1,196 s`, `77` requests, `309,978 in / 229,254 cached (74.0%) / 18,483 out`, `GPU max 81°C` (`avg 62.4°C`), `VRAM max 6,587 MiB`, `kit artifacts` accepted `output/submission.zip` (`124,897 B`, 12 recreated input-named files). Verifier reported 0 parsed engineering rows; reviewer returned empty reply (`UNPARSEABLE`), and the harness emitted `[VERIFORGE STATUS: UNVERIFIED / NOT PASSED — verdict=UNPARSEABLE]` honestly.
- **Follow-up hardening (local HEAD):** extended `extract_required_archive_members()` to scan bullet lists and Markdown tables after archive directives, and added non-blocking `REUSED INPUT BASENAMES` warnings (never auto-failing legitimate document-revision tasks).

> **Data-use & submission boundary:** Do **not** send restricted `google/physical-engineerings-last-exam` dev tasks to free-tier Gemini until data-use permissions are confirmed. Official `submission.yaml` remains pinned to `google-cloud/gpt-oss-120b`.

---

## Quick Start (Offline, Zero API Cost)

```bash
# 1. Run all 86 unit + integration + regression tests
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
