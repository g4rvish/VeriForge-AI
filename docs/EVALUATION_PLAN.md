# VeriForge AI — Evaluation Plan & Failure Analysis

> **Note:** Official competition `artifacts/` are **not** generated yet. Never fabricate scores, logs, or artifacts. Every benchmark row below must come strictly from real `eval/run.py` outputs (`results.json`).

---

## 1. Current Baseline Facts (Local Infrastructure & Trace Tests Only)

- **Infrastructure status:** Verified working on `feat/gemini-dev-backend` (`86/86` offline unit + integration + regression tests in `0.491 s`, `uid 1000` read-only container, `kit validate`, `kit build` at `115 MiB` / `plebench-serve:dc12558ffef19033`, `kit check` `smoke` + `mcp`, Harbor grading, live `file_probe.py` execution).
- **Local `qwen3:8b` smoke score:** **`0.000`** (text-only 8B model cannot read engineering drawings or consistently generate valid OOXML/IFC files, even after deterministic feedback).
- **Root causes fixed directly from real traces & playground runs:**
  1. `v0.1 → v0.2` (`ab7dd87`): Added `veriforge/verification/file_probe.py` (magic-byte OOXML/ZIP/PDF checks, `py_compile`, 0-byte check, parent-dir misplaced-file detection) + explicit `write_file` / `{workdir}` rules in `SYSTEM` prompt.
  2. `v0.2 → v0.3` (`b6d32df`): Added `.zip` member/integrity checks (`EMPTY ZIP`, `CORRUPT ZIP`) and `BashRepeatGuard` (stops identical consecutive `bash` spin loops after observing a 14× `ls` loop).
  3. `58ddf02`: Enforced mandatory post-repair re-verification (never returns worker's unverified draft as `PASS` after budget stop, low time, or unparseable reviewer output).
  4. `70b67ce` + `30af164`: Added domain-agnostic semantic optimization CSV validation (duplicate IDs, missing candidates, repeated labeled candidates, summary pseudo-rows, missing rejection reasons, infeasible/non-optimal selections).
  5. `d4c8650`: Hardened `BashRepeatGuard` so failed or ineffective mutating commands never reset counters (SHA-256 workspace fingerprint) and varied inline `python3 -c` failure loops redirect to `write_file`.
  6. `9b5cf67`: Fixed cross-platform `TemporaryDirectory` handling in `probe_deliverables()`, extended `file_probe.py` with `.json` / `.ifc` / `.dxf` checks, and wired `/tmp/veriforge_constraints.json` `G`-gate auditing into both `run_independent_review()` and `compact()` state survival.
  7. `fc4b90d` (local): Flagged unrecognized/empty Constraint Register schemas explicitly, clarified exact JSON schema and workspace-scoped `read_file` rules in `SYSTEM`, and logged `run_independent_review()` latency & `reported_models`.
  8. `8e4cd96` (local): Blocked raw binary `cat`/`head`/`tail` reads & sanitized binary/garbled stdout; added explicit required-deliverable checking (short-circuits before LLM review so missing outputs never `PASS`); bounded reviewer context while preserving essential requirements.
  9. `e39b1e5` (local): Generic ZIP-content validation — pre-task SHA-256 input baseline, inline required archive member extraction, and input-only / input-dominated repackaged archive detection (honoring explicit opt-in). Zero hardcoded benchmark filenames.
  10. `65665a0` (local): Extended `Agent.drop_effort()` to handle non-thinking models returning `'does not support thinking'` (exposed by `ministral3-8k:latest`).
  11. Bullet/table archive extraction & reused-basename warnings (local HEAD): Extended `extract_required_archive_members()` to parse subsequent bullet lists and Markdown tables (path column only), and surfaced modified/recreated members sharing pre-existing input basenames as **non-blocking warnings** (never auto-failing legitimate document-revision tasks).

### Real PLE Local Pilot v1 vs. v2 (`heat-rejection-life-cycle-cost`, `qwen3-8k:latest`)

- **Pilot v1 (`fc4b90d`, `docs/runs/2026-12-30-ollama-heat-rejection-pilot-v1.json`):** `score=0.000`, `110 s`, `4` requests, `24,836 in / 6,263 cached / 3,912 out`, `exit_code=1` (`kit artifacts` refused `empty`), GPU `max 87°C` / `6,168 MiB`. Failed because `cat *.docx` poisoned the 8K context, probe counted 40 input files (`issues=0`), and reviewer returned false `PASS`.
- **Pilot v2 (`8e4cd96`, `docs/runs/2026-12-30-ollama-heat-rejection-pilot-v2.json`):** `score=0.000`, `251 s`, `14` requests, `60,309 in / 28,387 cached (47.1%) / 9,204 out`, `exit_code=0` (`kit artifacts` accepted `output/submission.zip`), GPU `max 87°C` / `6,168 MiB` (`THERMAL_ABORT=0`). All three new guards fired live (`binary read blocked`, `bash loop blocked`, `missing_req=1`), forcing the agent to write `dc02_extractor.py` and build a valid ZIP — revealing that `submission.zip` merely repackaged unchanged input files + helper script (addressed by generic SHA-256 ZIP-content validation).

### Controlled Synthetic Comparison (Commit `0bce9bf`, `docs/runs/`)

Same prompt, Docker sandbox (`python:3.12-slim`, `--network none`, `--read-only`), `--max-repair-rounds 2`, `--max-llm-calls 14`:
- **Gemini (`gemini-3.5-flash`, synthetic only):** `PASS`, `semantic_issues=[]`, `473.86 s` (including one `285.73 s` unlogged-retry stall on call 5; `18.98 s` avg across the other 9 logged calls), `11` LLM calls (`10` logged in `call_latencies_ms` before telemetry fix), `9` tool calls, `43,689 in (2,683 cached) / 2,758 out`. Created both `/tmp/veriforge_constraints.json` (custom keys → `register=no`, now fixed to flag explicitly) and `verify.py`.
- **Ollama (`qwen3-8k:latest`, local RTX 5050):** `PASS`, `semantic_issues=[]`, `163.30 s`, `6` LLM calls (`5` logged), `2` tool calls, `7,777 in (5,134 cached) / 6,588 out`. Skipped `/tmp/veriforge_constraints.json` and `verify.py`; final text showed `No` for `D` though disk CSV left `Selected` blank for `A`/`B`/`D`.
- **Observed limitations:** `reported_models` is `[]` on both due to OpenAI-compatible streaming omitting `reply.model`; `compact()`'s `self.stream()` call is not yet recorded in `call_latencies_ms`; free-tier Gemini shows occasional `503` and multi-minute stalls.

---

## 1B. 29-Task Local Pipeline Execution Plan (Ollama + Local Judge, ₹0)

> **Important boundaries:**
> - **Do NOT send restricted `google/physical-engineerings-last-exam` dev tasks to free-tier Gemini** until data-use permission is confirmed.
> - **Local `openai-compatible/` runs validate the pipeline, graders, and harness only.** Official competition `artifacts/` require an eligible `google-cloud/<id>` model (`submission.yaml` stays pinned to `google-cloud/gpt-oss-120b`).
> - **Local judge approximation:** Per `ple/eval/README.md`, `claude-opus-5-5` is the leaderboard judge; any local Ollama judge only approximates scoring.

### Local Setup (Zero Cost, Separate Entry Copy)
1. Copy the harness into a temporary local entry directory (outside `VeriForge-AI` so `submission.yaml` stays untouched) with `model_api: openai-compatible/qwen3-8k:latest` and `model_base_url: https://llm.example.org/v1`.
2. Ensure Ollama is serving `qwen3-8k:latest` (`OLLAMA_KEEP_ALIVE=-1`) and start the Caddy auth gate (with Docker Desktop WSL 2 networking: `-p 8090:8090 --add-host=host.docker.internal:host-gateway -e MODEL_SERVER=host.docker.internal:11434 -e MODEL_API_KEY -v "$PWD/host/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2`).
3. Judge routing in `eval/run.py`:
   - When `model_api` is `openai-compatible/<model>` and neither `JUDGE_BASE_URL` nor `MODEL_PROXY_URL` is set, `eval/run.py` automatically uses the same gated local server (`--model-base-url http://127.0.0.1:8090/v1`) as the judge for `checks-judge` and `rubric` tasks.
   - Alternatively, set `JUDGE_BASE_URL`, `JUDGE_API_KEY`, and `JUDGE_MODEL` explicitly in `../ple/local.env` (never committed).
   - Always pass `--trials 1 --no-export --env-file local.env` for local debugging runs.

### Phased Task Batches (All 29 Dev Tasks from `ple/eval/README.md`)

- **Batch 1 — Deterministic `checks` tasks (12 tasks; zero LLM judge required):**
  - *Start with numerical/code/spec tasks (highest signal on text-only 8B):*
    `heat-rejection-life-cycle-cost`, `mv-conveyance-study`, `cooling-water-flush-plan`, `division-26-specifications`, `frame-extension-method`, `roof-deck-design`, `wind-diaphragm-shear`, `seismic-diaphragm-shear`
  - *Drawing/IFC-heavy (expect low/0 scores on text-only 8B; test container/probe behavior only):*
    `data-hall-device-takeoff`, `data-hall-mep-routing`, `data-hall-mep-routing-offset`, `data-center-site-model`
  - Example command (one task first to verify wall-clock time):
    ```bash
    cd ~/projects/ple
    uv run python eval/run.py /tmp/veriforge-ollama-entry       --model-base-url http://127.0.0.1:8090/v1       --tasks heat-rejection-life-cycle-cost       --trials 1 --no-export --env-file local.env
    ```
- **Batch 2 — Hybrid `checks-judge` tasks (3 tasks; deterministic checks + local judge):**
  `foundation-strategy`, `lv-cable-sizing`, `eor-review-corrections`
- **Batch 3 — `rubric` tasks (14 tasks; local judge scores deliverables):**
  `fire-test-validation-memo`, `landscape-sheet-revision`, `engineers-estimate-check`, `footing-settlement-verification`, `solar-supplemental-review`, `solar-witness-test-package`, `fire-solve-convergence`, `les-mesh-resolution`, `fill-compaction-acceptance`, `shoring-design-verification`, `emergency-spillway-check`, `pre-application-capacity-response`, `permission-to-operate-memo`, `backfeed-energization-reply`
- **Recovery / re-grade command** (re-grade failed judge calls without re-running the harness):
  ```bash
  cd ~/projects/ple
  uv run python eval/run.py --regrade runs/<name>-<time> --env-file local.env
  ```

### Known Hardware & Validity Constraints
- RTX 5050 Laptop GPU (8 GB VRAM) limits `qwen3-8k:latest` to 8,192-token context at 100% GPU (`qwen3-16k` spilled to CPU and timed out at `>1,800 s`).
- Run **`--trials 1`** sequentially — `OLLAMA_NUM_PARALLEL` defaults to 1, and each task container competes for Docker disk/RAM (24 GB host / 12 GB WSL 2).
- Several task world images are large (~17 GB for IFC/drawing tasks); prune unused images only carefully and keep `HF_TOKEN` out of git.
- Do **not** begin Batch 1–3 multi-task runs until runtime per task is measured on a single task first.

---

## 2. Official Evaluation & Submission Sequence (Target Deadline: Jan 5, 2027)

### Prerequisites
- Approved access to `google/physical-engineerings-last-exam` with `HF_TOKEN` in `../ple/local.env` (never committed).
- Active Google Cloud project with Vertex AI enabled and **Billing Budget & Alerts** configured (10%, 25%, 50%, 80%).
- `gcloud auth application-default login` completed and `kit/model_proxy/start.sh` running locally.

### Recommended Low-Cost Evaluation Sequence
1. **Single `checks`-graded smoke benchmark** (no LLM judge needed):
   ```bash
   cd ~/projects/ple
   uv run python eval/run.py ../veriforge-ai \
     --tasks roof-deck-design \
     --trials 1 --no-export \
     --env-file local.env
   ```
2. **Apples-to-apples ablation** (baseline `f655ff0` vs. current `main` on identical model & task set):
   - Use a temporary git worktree for `f655ff0` so `main` stays untouched.
   - Compare **mean score**, **hard-constraint pass rate (`G=1`)**, **runtime**, **input/cached/output tokens**, and **estimated USD cost** (both axes of the Stage 2 Pareto frontier).
3. **Model selection check** (test eligible models in `submission.yaml` before freezing):
   - Cost-efficient candidates: `google-cloud/gpt-oss-120b`, `google-cloud/gemma-4-26b`, `google-cloud/gemini-3.8-flash`
   - Stronger multimodal candidates (for drawing-heavy tasks): `google-cloud/gemini-4-hydrogen`, `google-cloud/gemini-3.1-pro-preview`, `google-cloud/claude-opus-5-5`
   - Adjust `COMPACT_AT_TOKENS` in `submission.yaml` to match the chosen model's context window.
   - Confirm Stage 2 minimum mean score floor (`≥ 0.138` required to qualify for the Pareto frontier).
4. **Freeze `main`, run full 29-task dev set, validate & commit `artifacts/`** (`manifest.json` hashes the exact harness files — do NOT edit code afterward without re-running!):
   ```bash
   cd ~/projects/ple
   uv run python eval/run.py ../veriforge-ai --env-file local.env
   uv run python -m kit artifacts ../veriforge-ai
   uv run python -m kit check ../veriforge-ai
   ```
   Verify:
   - `kit check` ends with **`ready to submit`**.
   - Every task folder under `artifacts/` is present, has no symlinks, and no file exceeds **95 MiB**.
   - Commit with `git add -A && git commit`, push to GitHub, and paste the **exact 40-character `git rev-parse HEAD` SHA** at the top of the Kaggle Writeup.

---

## 3. Cost vs. Performance Tracking Template

*(Fill strictly from `results.json` after real `google-cloud/<id>` runs — keep all prior failures!)*

| Commit | Harness | Model (`google-cloud/<id>`) | Tasks Run | Mean Score | Hard Gate `G=1` Rate | Avg Runtime | Total Tokens (In / Cached / Out) | Est. Cost (USD) | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `f655ff0` | Baseline (`custom-openai`) | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | Baseline reference |
| *HEAD* | VeriForge AI (post-`f794932`) | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | Full deterministic probe, semantic CSV, hardened guard, register survival, post-repair QA |

---

## 4. Remaining High-ROI Engineering Tasks (Before Freeze)
1. Wire `doc_intel/extractors.py` and `doc_intel/inventory.py` as an optional lightweight `/tmp` helper dropped into multi-document task containers (PDF/XLSX/DOCX/revisions).
2. Measure ablation impact of `VERIFORGE_ENABLE_REVIEW=1` vs `0` and `READ_CACHE_ENABLED=1` vs `0` on the **Pareto frontier** (score vs. USD/task).
3. Test multimodal `google-cloud/` models on drawing-heavy tasks (`data-hall-mep-routing`, `wind-diaphragm-shear`, `roof-deck-design`).
4. Confirm exact Kaggle Rules/Discussion wording if generating `artifacts/` on a cheaper/different model than the `model_api` declared in `submission.yaml`.
