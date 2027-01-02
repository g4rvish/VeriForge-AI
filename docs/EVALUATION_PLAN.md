# VeriForge AI — Evaluation Plan & Failure Analysis

> **Note:** Official competition `artifacts/` are **not** generated yet. Never fabricate scores, logs, or artifacts. Every benchmark row below must come strictly from real `eval/run.py` outputs (`results.json`).

---

## 1. Current Baseline Facts (Local Infrastructure & Trace Tests Only)

- **Infrastructure status:** Verified working (`55/55` offline unit + integration + regression tests in `1.22 s`, `uid 1000` read-only container, `kit validate`, `kit build` at `115 MiB`, `kit check` `smoke` + `mcp`, Harbor grading, live `file_probe.py` execution).
- **Local `qwen3:8b` smoke score:** **`0.000`** (text-only 8B model cannot read engineering drawings or consistently generate valid OOXML/IFC files, even after deterministic feedback).
- **Root causes fixed directly from real traces & playground runs:**
  1. `v0.1 → v0.2` (`ab7dd87`): Added `veriforge/verification/file_probe.py` (magic-byte OOXML/ZIP/PDF checks, `py_compile`, 0-byte check, parent-dir misplaced-file detection) + explicit `write_file` / `{workdir}` rules in `SYSTEM` prompt.
  2. `v0.2 → v0.3` (`b6d32df`): Added `.zip` member/integrity checks (`EMPTY ZIP`, `CORRUPT ZIP`) and `BashRepeatGuard` (stops identical consecutive `bash` spin loops after observing a 14× `ls` loop).
  3. `58ddf02`: Enforced mandatory post-repair re-verification (never returns worker's unverified draft as `PASS` after budget stop, low time, or unparseable reviewer output).
  4. `70b67ce` + `30af164`: Added domain-agnostic semantic optimization CSV validation (duplicate IDs, missing candidates, repeated labeled candidates, summary pseudo-rows, missing rejection reasons, infeasible/non-optimal selections).
  5. `d4c8650`: Hardened `BashRepeatGuard` so failed or ineffective mutating commands never reset counters (SHA-256 workspace fingerprint) and varied inline `python3 -c` failure loops redirect to `write_file`.
  6. Current HEAD: Fixed cross-platform `TemporaryDirectory` handling in `probe_deliverables()`, extended `file_probe.py` with `.json` / `.ifc` / `.dxf` checks, and wired `/tmp/veriforge_constraints.json` `G`-gate auditing into both `run_independent_review()` and `compact()` state survival.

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

---

## 5. Verified v0.5 / v0.5.1 Consolidation (2027-01-01)

- **Integrated commits:** `b82ab26` (`exp/v05-engineering-guardrails`, frozen `v0.5`) + `7ebaedb` (`exp/v051-adaptive-budget`, adaptive verification reserve & generic evidence/register discipline).
- **Verified offline & container checks:** `72/72` regression tests OK, `ifcopenshell.validate(..., express_rules=True)` verified inside `plebench-task-data-hall-mep-routing-offset`, `kit validate` OK, `kit build` OK, `kit artifacts` **`22/29` usable (`ok`)**.
- **Latest score upgrades (old → new, genuine verifier outputs):**
  - `backfeed-energization-reply`: `0.032787` (`v0.5`, `3.1-flash-lite`) → **`0.163934`** (`v0.5.1`, `3.5-flash-lite`, **`5.0×`**)
  - `lv-cable-sizing`: `0.010909` (`v0.3`, `3.1-flash-lite`, judge `3.5-flash`) → **`0.081558`** (`v0.5.1`, `3.5-flash-lite`, judge `3.5-flash-lite`, **`7.5×`**; `register_rows: 1 → 10`, `sheet_row_agreement: 0.0 → 1.0`)
  - `solar-supplemental-review`: **`0.181818`** (`v0.5.2` `d34d5b6`, `3.1-flash-lite → 3.5-flash-lite`, **+40.0%** from `0.129870`; `v0.5.3` `71fb03b` scored `0.155844` in 22% less time and was not imported)
  - `cooling-water-flush-plan`: **`0.100000`** (`v0.5.2` `d34d5b6`, `3.5-flash-lite → 3.5-flash-lite`, **+28.6%** from `0.077778`, register forfeits `10→8`, passed independent verification)
- **Aggregate verified stats (mixed local free-tier runs):**
  - Accepted: **`22 / 29`** (`14` non-zero) | Sum: **`2.205409`**
  - Garvish's 14-task avg: **`0.128089`** (`14/14`, sum `1.793244`)
  - Team mean (22 accepted): **`0.100246`** | Team mean (all 29): **`0.076049`**
- **Note on provenance:** `manifest.json` records `no harness` for `v0.5`/`v0.5.1` runs because they ran from non-git temporary local copies (`veriforge-v05-local`, `veriforge-v051-local`). Exact git SHAs (`b82ab26`, `7ebaedb`), models, and judges are documented in `docs/EXPERIMENT_TRACKER.csv`. Official submission requires a single frozen `google-cloud/<id>` evaluation run.
