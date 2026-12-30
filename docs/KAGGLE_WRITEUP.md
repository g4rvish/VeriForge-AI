# VeriForge AI: A Self-Verifying, Cost-Disciplined Harness for Physical-Engineering's Last Exam

**Code Commit SHA:** `15ece72ce89a4b42c1ee559e4e0eb4eecdefe5c1` *(update to final frozen `git rev-parse HEAD` after committing `artifacts/`)*  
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
| WSL 2 playground (`qwen2.5:3b`): 400 `"does not support thinking"`, `FileNotFoundError` crash on `edit_file`, empty reviewer response | `drop_effort()` missed Ollama wording; `run_tool()` didn't catch `OSError`; `tools` sent with `tool_choice="none"` | Broadened `drop_effort()`, caught `OSError` + clear `write_file` hint, omitted `tools` on tool-free review calls | `1e82d9b`, `d8fb72d`, `1aef5c1` |
| Real `roof-deck-design` (`gemini-3.5-flash-lite`): built all 4 real deliverables (`submission.zip` 21 KB) but scored `0.000` (refused) | Wrote `/filesystem/output/submission.zip` instead of nested project folder; `register=no` skipped `{"hard_constraints": [...]}` | Explicit absolute output-path audit (`file_probe.py`), grouped register JSON support (`register.py`), optional `MIN_CALL_INTERVAL_SEC` pacer + `180 s` retry backoff | `f1f2b0f`, `15ece72` |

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
- **Offline suite (`tests/`):** `60/60` unit, integration, and regression tests pass in `0.880 s`.
- **Container & kit checks:** `kit validate` PASS (`ok: veriforge-ai, google-cloud/gpt-oss-120b (gpt-oss 120B); egress none`), `kit build` PASS (`bundle 115 MiB, built in 41 s; plebench-serve:d59986075976e8e0`), `uid 1000` read-only container PASS, and live `kit check` (`listen`, `smoke`, `cancel`) PASS.
- **Live Docker playground (`qwen2.5:3b`, `--network none --read-only`):** Verified both failure refusal (`108 kNm` blank reviewer → `UNVERIFIED / UNPARSEABLE`, `5.79 s`) and clean pass after `1aef5c1` (`54.00 kNm` → `/work/report.md`, reviewer JSON `PASS`, `4.80 s`, **`85.7%` cache hit**).

### Real Official PLE Verifier Results (Free-Tier / Local, ₹0 Spent)

| Run | Task | Model | Score (`paper_score`) | Runtime | Tokens (In / Cached / Out) | Cache Hit |
|---|---|---|---|---|---|---|
| v0.1 | `data-hall-mep-routing` | `qwen3:8b` (4k) | `0.000` | `696 s` | `21,760 / 2,619 / 14,062` | `12.0%` |
| v0.2 | `roof-deck-design` | `qwen3-8k` (8k) | `0.000` | `730 s` | `136,269 / 119,234 / 30,729` | **`87.5%`** |
| `ff57a51` | `roof-deck-design` | `qwen2.5:3b` | `0.000` (`0 files`) | `868 s` | `20,223 / 13,942 / 34,484` | `68.9%` |
| `ff57a51` | `roof-deck-design` | `gemini-3.5-flash-lite` | `0.000` (`0 files`, wrong dir) | `590 s` | `2,133,971 / 1,914,142 / 20,023` | **`89.7%`** |
| **`15ece72`** | **`roof-deck-design`** | **`gemini-3.5-flash-lite`** | **`0.071429`** (`ok`, accepted `artifacts/`) | **`916 s`** | **`2,848,816 / 1,476,075 / 41,798`** | **`51.8%`** |

**Diagnostic Breakdown of `roof-deck-design` (`15ece72`, `paper_score.json` & `metrics.json`):**
- `veriforge probe`: `files=41, issues=0, register=yes`; `veriforge review`: `PASS` (`139` requests, survived 429/503 spikes cleanly).
- **`parse_ok: true`**, **`register_precision: 1.0`** (`31` constraints filed, **`0` wrong**), **`O_raw: 0.8172`** (raw design objective already reached 81.7% of optimum!).
- **Core insight:** `mean_p = 0.1786`, `register_recall_hard = 0.259`, `feasible_all = false` (`grader_reward = 0.012755`). The entire gap between **`0.071`** and **`~0.56+`** on this single run came from **hard-constraint recall** — not broken formatting or poor optimization — because `[h=1]` dropped to `0` and forfeited `0.6 × 0.8172 = 0.490` points.

**Remaining Dev-Set Expansion:** 1/29 tasks accepted so far (`[INSERT FULL 29-TASK results.json SUMMARY ONCE COMPLETED — NEVER FABRICATE.]`).

---

## 8. Limitations & Next Steps

1. **Drawing/image perception depends on the base model:** Text-only models cannot read engineering drawings; pairing VeriForge AI with a multimodal `google-cloud/` model is essential for drawing-heavy tasks.
2. **In-container document intelligence helper:** `veriforge/doc_intel/` (inventory, revision governance, BM25 retrieval, stdlib DOCX/XLSX extraction) is implemented and unit-tested locally, and can be deployed as an optional `/tmp` helper for large multi-document task folders.
3. **Full Pareto ablation:** Running matched ablations (`baseline` vs. `VeriForge AI`, `review on/off`, `gpt-oss-120b` vs. `gemini-3.8-flash` / `gemini-3.1-pro-preview`) on the 29 dev tasks will pin down the optimal score-per-dollar point before freezing.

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
