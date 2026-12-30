# VeriForge AI: A Self-Verifying, Cost-Disciplined Harness for Physical-Engineering's Last Exam

**Code Commit SHA:** *TBD — currently in active local dev on `feat/gemini-dev-backend` (not merged/frozen; replace with final frozen `git rev-parse HEAD` after committing official `artifacts/`)*  
**GitHub Repository:** `https://github.com/garvishtandon/VeriForge-AI`  
**Declared `model_api`:** `google-cloud/gpt-oss-120b` *(update if a different eligible `google-cloud/<id>` model is selected before freezing)*  
**License:** Apache-2.0  

---

## 1. Executive Summary

Physical-Engineering's Last Exam (PLE) breaks standard coding-agent loops in two concrete ways: a single violated hard constraint collapses the task score (`G = 0`), and long multi-file investigations burn tokens on repeated reads, broken inline scripts, and silent format mistakes. **VeriForge AI** wraps Google's `custom-openai` starter harness with pure-stdlib, zero-bloat deterministic verification, compaction-surviving constraint tracking, independent fresh-context QA review, and workspace-fingerprinted loop guards — directly optimizing both axes of PLE's **performance–cost Pareto frontier** without adding a single extra runtime dependency (`115 MiB` serve bundle).

---

## 2. Core Insight: Engineering Around the Scoring Function and Pareto Frontier

PLE grades design-objective tasks using:

$$s = 0.4 \cdot p + 0.6 \cdot (G \cdot O')$$

where `p` captures constraint/process satisfaction, `O'` captures deliverable quality/design objective, and **`G ∈ {0, 1}` is a multiplicative hard safety and completeness gate**. If a deliverable is placed in the wrong folder, written as plain text inside an `.xlsx` extension, omits a required candidate, or violates one hard code limit, **`G` drops to `0` and 60% of the score disappears instantly**. Meanwhile, Stage 2 evaluates finalists (mean score ≥ `0.138`) over 56 hidden tasks × 3 runs and ranks them on the **performance–cost Pareto frontier**.

Every architectural choice in VeriForge AI maps to one of two failure modes:

1. **Silent `G = 0` failures** — caused by fake binary deliverables, misplaced files, incomplete optimization tables, forgotten constraints after chat compaction, or self-confirming worker summaries.
2. **Cost blowups & spin loops** — caused by re-reading unchanged files, retrying nearly identical failing `bash` / `python3 -c` snippets, and unbounded repair loops.

---

## 3. Architecture

VeriForge AI keeps the evaluator bridge (`taskbridge.py`) unmodified, isolates the WebSocket entry point in `serve.py`, and implements all agent logic in `harness.py` plus pure-stdlib modules under `veriforge/`:

```text
Task Container (no internet) <--> taskbridge.py <--> serve.py -> harness.py (uid 1000, read-only)
                                                                       |
                         +---------------------------------------------+--------------------------------+
                         |                                             |                                |
                Deterministic Gates                          Independent QA & Repair            Cost & Loop Control
        - file_probe.py (OOXML/ZIP/PDF/PY/JSON/IFC/DXF)   - reviewer.py (fresh context,       - FileReadCache (dedup reads)
        - semantic_checks.py (optimization CSV rules)       no worker chain-of-thought)        - BashRepeatGuard (workspace
        - register.py (/tmp/veriforge_constraints.json    - Mandatory post-repair re-check     fingerprint + inline py guard)
          G-gate audit + compaction survival)             - Unverified status banner on fail  - BudgetTracker + cache_control
```

Additional pure-stdlib engineering modules live in `veriforge/doc_intel/` (SHA-256 inventory & revision governance, DOCX/XLSX/CSV/PDF extractors, BM25 retrieval, provenance conflict detection), `veriforge/planning/` (typed schemas, Kahn topological scheduler, safe AST math & unit conversion), and `veriforge/repair/` (`BestResultKeeper` snapshot protection for `G = 1` candidates and stall-detecting `RepairController`). Because `requirements.txt` contains only `openai==3.26.1` and `websockets==15.0.1`, the serve container stays lean and fast to build (`115 MiB`).

---

## 4. Defense-in-Depth Verification Pipeline

Before any task can finish with a clean summary, VeriForge AI enforces a strict sequence:

1. **On-disk binary & structural probe (`file_probe.py`):** Runs inside the task container to check every deliverable in `workdir` (and detects misplaced files in the parent folder such as `/filesystem/`). It flags 0-byte files, plain-text spoofs inside `.xlsx`/`.xlsm`/`.docx`/`.pptx` (validating `PK\x03\x04` and `zipfile.testzip()`), missing `%PDF-` headers, empty or corrupt `.zip` archives, Python syntax errors via `py_compile`, malformed `.json` files, invalid `.ifc` (`ISO-10303-21`) headers, and invalid `.dxf` headers.
2. **Domain-agnostic semantic optimization CSV validation (`semantic_checks.py`):** When the task instruction asks for an optimization/selection CSV report, the harness fetches generated CSVs (skipping `inputs/`) and checks candidate coverage (prompt-listed IDs, counts, and repeated labeled entries like `Design A:` / `Design B:`), duplicate IDs, duplicate `Selected`/`Best` summary pseudo-rows, blank constraint outcomes, missing rejection reasons for failing rows, multiple/missing/infeasible selected optima, and non-optimal feasible selections relative to stated `min`/`max` objectives.
3. **Persisted Constraint Register `G`-gate audit (`register.py`):** The agent maintains hard vs. soft constraints in `/tmp/veriforge_constraints.json`. Both before review and immediately after `compact()` summarization, `harness.py` reads and audits this file (supporting either native `ConstraintRegister` JSON or a simple list/dict format). Any `FAIL` or `UNVERIFIED` hard constraint deterministically blocks sign-off (`G = 0`), and the audited table is re-injected into context so constraints survive multi-hour compaction.
4. **Fresh-context independent QA reviewer (`reviewer.py`):** Only after deterministic probes pass does a fresh-context reviewer run. It receives the task instruction, on-disk probe summary, Constraint Register table, and worker summary — **never the worker's chain-of-thought**, eliminating confirmation bias. It must return strict JSON (`PASS`/`FAIL` + severity-tagged issues).
5. **Guaranteed post-repair re-verification & honest failure disclosure:** When review or deterministic probes fail, feedback drives bounded repair (`VERIFORGE_MAX_REPAIR_ROUNDS=2`). Every repair round **must** undergo a fresh probe + review pass. If the run hits time/budget limits mid-repair, fails post-repair verification, or receives unparseable reviewer output, the final message is explicitly wrapped in `[VERIFORGE STATUS: UNVERIFIED / NOT PASSED]` rather than falsely claiming success.

---

## 5. Trace-Driven Engineering: Real Failures Turned Into Regression Tests

Rather than guessing what fails on PLE, we built an isolated local Docker playground (`scripts/playground.py`) and ran real container tests (using local Ollama `qwen3:8b` strictly for low-cost harness debugging). Every major defense came from an observed failure trace:

| Observed Failure Trace | Root Cause | Concrete Fix | Commit |
|---|---|---|---|
| `roof-deck-design` v0.1 (`qwen3:8b`): wrote 163 B plain text to `/filesystem/deck_design.xlsx` | Model dropped deliverable in parent dir and spoofed OOXML; text-only reviewer missed it | Built `file_probe.py` (magic bytes, `testzip()`, `%PDF-`, `py_compile`, parent-dir scan) + hard-fail short-circuit | `ab7dd87` |
| `roof-deck-design` v0.2 (`qwen3:8b`): 14× identical `ls` loop and 0 B `submission.zip` | Nothing stopped repeated read-only bash loops or empty ZIP archives | Added `.zip` member/integrity audit + `BashRepeatGuard` | `b6d32df` |
| Playground run: reviewer returned `FAIL`, worker ran repair, harness returned unverified draft claiming "all constraints satisfied" | `VERIFORGE_MAX_REPAIR_ROUNDS=1` skipped post-repair checks | Mandatory `phase=post_repair` probe + review; unverified banner on skipped/unparseable/budget exits | `58ddf02` |
| Playground run: valid CSV passed binary check while duplicating `Selected`, omitting candidates, and skipping rejection reasons | Binary validity does not guarantee table semantics | Added domain-agnostic `semantic_checks.py` + repeated-labeled-candidate & pseudo-row checks | `70b67ce`, `30af164` |
| Playground run: 11 varied inline `python3 -c` failures reset loop guard | Guard reset on any mutating keyword even when exit code ≠ 0 | SHA-256 workspace-fingerprint reset check + skeleton guard blocking complex inline `python3 -c` retries | `d4c8650` |
| Cross-platform test & CAD/register audit | Windows `NamedTemporaryFile` lock error; register not surviving compaction; no `.json`/`.ifc`/`.dxf` check | Fixed `TemporaryDirectory` CSV staging; added `.json`/`.ifc`/`.dxf` header probes; wired `/tmp/veriforge_constraints.json` into review + `compact()` | `9b5cf67` |
| Controlled Gemini vs. Ollama synthetic trace (`0bce9bf`) | Custom wrapper keys in `/tmp/veriforge_constraints.json` silently returned `register=no`; `read_file /tmp/...` wasted a call; `run_independent_review()` bypassed `call_latencies_ms` | Explicit malformed/unrecognized register errors, exact JSON schema + workspace-scoped `read_file` prompt rules, and latency/`reported_models` logging in `run_independent_review()` | `fc4b90d` |
| `heat-rejection-life-cycle-cost` pilot v1 (`qwen3-8k`) | `cat *.docx` dumped 20K binary chars into 8K context; probe counted 40 input files (`issues=0`) and missed missing `output/submission.zip`; bloated reviewer gave false `PASS` | Binary command & stdout sanitizer, explicit required-deliverable hard-fail check, and bounded reviewer context | `8e4cd96` |
| `heat-rejection-life-cycle-cost` pilot v2 (`qwen3-8k`) | Valid `.zip` merely repackaged unchanged input files + helper script | Pre-task SHA-256 input baseline, explicit required archive member check, and input-only/input-dominated archive detection (honoring explicit opt-in) | `e39b1e5` |
| `cooling-water-flush-plan` (`ministral3-8k`) | HTTP `400` on `reasoning_effort` for non-thinking model; required archive members listed in bullet/table blocks; 12 recreated input-named files bypassed SHA-256 unchanged check | Fixed `drop_effort()` (`65665a0`), parsed subsequent bullet/table blocks for archive members, and surfaced reused input basenames as non-blocking warnings | *`feat/gemini-dev-backend`* |

---

## 6. Cost & Efficiency Engineering

To stay competitive on the Stage 2 Pareto frontier:

- **Prompt prefix caching:** Automatic `cache_control` breakpoint marking for Claude plus preserved stable system prefixes across turns; local multi-turn runs reached **87.5% cached input tokens** (`119,234 / 136,269` on `roof-deck-design` v0.2).
- **Duplicate-read suppression:** `FileReadCache` replaces redundant unchanged reads (> 400 chars) with compact pointers, automatically invalidated on edits, writes, potentially mutating `bash`, or compaction.
- **Hardened spin-loop prevention:** `BashRepeatGuard` stops both exact repeats and slightly mutated failing inline scripts before they burn dozens of turns.
- **Explicit budget controls:** `BudgetTracker` supports optional `MAX_TASK_TOKENS`, `MAX_LLM_CALLS`, and `MAX_TASK_COST_USD` caps with exact uncached/cached/output accounting.
- **Zero dependency bloat:** Pure-stdlib `veriforge/` keeps `kit build` at `115 MiB`.

---

## 7. Validation & Experimental Results

### Infrastructure Validation (All Verified)
- **Offline suite (`tests/`):** `86/86` unit, integration, and regression tests pass in `0.491 s`.
- **Container & kit checks:** `kit validate` PASS (`google-cloud/gpt-oss-120b; egress none`), `kit build` PASS (`115 MiB`, `26 s`, `plebench-serve:dc12558ffef19033`), `uid 1000` read-only container PASS, and live `kit check` (`listen` 3 s, `smoke` 84 s, `mcp` 131 s) PASS.
- **Live probe execution:** Confirmed `file_probe.py` ran inside the production container during `roof-deck-design` v0.2.

### Local Smoke Runs vs. Official `google-cloud/<id>` Evaluation
All completed end-to-end runs so far used local text-only `qwen3:8b` (8 GB VRAM) strictly for trace debugging and scored **`0.000`** (a text-only 8B model cannot inspect engineering drawing PNGs or reliably construct complex OOXML/IFC artifacts):

| Run | Task | Model | Score | Runtime | Tokens (In / Cached / Out) | Cache Hit |
|---|---|---|---|---|---|---|
| v0.1 | `data-hall-mep-routing` | `qwen3:8b` (4k) | `0.000` | `696 s` | `21,760 / 2,619 / 14,062` | `12.0%` |
| v0.1 | `roof-deck-design` | `qwen3:8b` (8k) | `0.000` | `244 s` | `38,048 / 22,806 / 9,986` | `59.9%` |
| v0.2 | `roof-deck-design` | `qwen3:8b` (8k) | `0.000` | `730 s` | `136,269 / 119,234 / 30,729` | **`87.5%`** |
| v0.3 | `wind-diaphragm-shear` | `qwen3:8b` (8k) | *timeout* | `>900 s` | — | — |

### Controlled Synthetic Playground Comparison (Not Official PLE Score)

On commit `0bce9bf` with identical prompt, hardened Docker sandbox (`python:3.12-slim`, `--network none`, `--read-only`), `--max-repair-rounds 2`, and `--max-llm-calls 14` (sanitized evidence in `docs/runs/`):

| Model | Verdict / CSV Check | Runtime | LLM / Tool Calls | Tokens (In / Cached / Out) | Register / `verify.py` |
|---|---|---|---|---|---|
| Gemini (`gemini-3.5-flash`) | `PASS` / `[]` | `473.86 s` (`285.73 s` stall on call 5) | `11` / `9` | `43,689 / 2,683 / 2,758` | Custom schema (`register=no`) / Yes |
| Ollama (`qwen3-8k:latest`) | `PASS` / `[]` | `163.30 s` | `6` / `2` | `7,777 / 5,134 / 6,588` | Not created (`register=no`) / No |

### Local Real-Task Pilot v1 vs. v2 (`heat-rejection-life-cycle-cost`, `qwen3-8k:latest`)

- **v1 (`fc4b90d`):** `0.000`, `110 s`, `4` requests, `24,836 / 6,263 / 3,912` tokens, `kit artifacts` refused (`empty` — missing `output/submission.zip`).
- **v2 (`8e4cd96`):** `0.000`, `251 s`, `14` requests, `60,309 / 28,387 / 9,204` tokens (`47.1%` cache hit), `kit artifacts` accepted (`output/submission.zip`). Binary guard, loop guard, and missing-deliverable gate all fired live; remaining `0.000` reflects 8B text-only model limits (repackaged inputs without engineering outputs), motivating generic SHA-256 ZIP-content validation.

**Official Dev-Set Evaluation (`google-cloud/<id>`, 29 tasks):**  
`[INSERT REAL METRICS FROM artifacts/ AND eval/run.py results.json — Mean Score, Hard-Gate G=1 Pass Rate, Mean Cost (USD/task), Avg Runtime, and Baseline f655ff0 vs. VeriForge AI Ablation Table. Never fabricate or estimate.]`

---

## 8. Limitations & Next Steps

1. **Drawing/image perception depends on the base model:** Text-only models cannot read engineering drawings; pairing VeriForge AI with a multimodal `google-cloud/` model is essential for drawing-heavy tasks.
2. **In-container document intelligence helper:** `veriforge/doc_intel/` (inventory, revision governance, BM25 retrieval, stdlib DOCX/XLSX extraction) is implemented and unit-tested locally, and can be deployed as an optional `/tmp` helper for large multi-document task folders.
3. **Telemetry & streaming gaps:** OpenAI-compatible streaming does not populate `reply.model` (`reported_models: []` on both Gemini and Ollama), and `compact()` calls `self.stream()` directly without appending to `call_latencies_ms`.
4. **Data-use & free-tier API constraints:** Restricted PLE dev tasks are kept off free-tier Gemini until data-use permission is confirmed; free-tier Gemini also showed occasional `503` responses and a `285.73 s` latency spike.
5. **Full Pareto ablation:** Running matched ablations (`baseline` vs. `VeriForge AI`, `review on/off`, `gpt-oss-120b` vs. `gemini-3.8-flash` / `gemini-3.1-pro-preview`) on the 29 dev tasks will pin down the optimal score-per-dollar point before freezing.

---

## 9. Reproducibility

```bash
python3 -m unittest discover -s tests -v
cd ../ple && uv run python -m kit validate ../veriforge-ai
cd ../ple && uv run python -m kit build ../veriforge-ai
cd ../ple && uv run python eval/run.py ../veriforge-ai --env-file local.env
cd ../ple && uv run python -m kit artifacts ../veriforge-ai
cd ../ple && uv run python -m kit check ../veriforge-ai
```

All code is released under the Apache License 2.0.
