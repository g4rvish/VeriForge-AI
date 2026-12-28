# VeriForge AI — Evaluation Plan & Failure Analysis

> **Note:** Official competition `artifacts/` are **not** generated yet. Never fabricate scores, logs, or artifacts. Every table row below must come strictly from real `eval/run.py` outputs (`results.json`).

---

## 1. Current Baseline Facts (Local Infrastructure Tests Only)

- **Infrastructure status:** Verified working end-to-end (`kit build`, `uid 1000` read-only container, `kit check` `smoke` + `mcp`, Harbor grading, `file_probe.py` live execution).
- **Local `qwen3-8k` benchmark score:** **`0.000`** (text-only 8B model cannot read engineering drawings or consistently generate valid OOXML/IFC files, even after deterministic feedback).
- **Root causes fixed directly from traces:**
  1. `v0.1 → v0.2` (`ab7dd87`): Added `veriforge/verification/file_probe.py` (magic-byte OOXML/ZIP/PDF checks, `py_compile`, 0-byte check, parent-dir misplaced-file detection) + explicit `write_file` / `{workdir}` rules in `SYSTEM` prompt.
  2. `v0.2 → v0.3` (`b6d32df`): Added `.zip` member/integrity checks (`EMPTY ZIP`, `CORRUPT ZIP`) and `BashRepeatGuard` (stops 3× identical consecutive `bash` calls after observing a 14× `ls` loop).

---

## 2. Next Priority: Frontier `google-cloud/<id>` Evaluation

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
2. **Apples-to-apples comparison** (baseline `f655ff0` vs. current `main` on identical model & task set):
   - Use a temporary git worktree for `f655ff0` so `main` stays untouched.
   - Compare **score**, **hard-constraint pass rate (`G`)**, **runtime**, **input/cached/output tokens**, and **estimated USD cost**.
3. **Model selection check** (test eligible models in `submission.yaml` before freezing):
   - Efficient candidates: `google-cloud/gpt-oss-120b`, `google-cloud/gemma-4-26b`, `google-cloud/gemini-3.8-flash`
   - Stronger multimodal candidates (for PNG/drawing-heavy tasks!): `google-cloud/gemini-4-hydrogen`, `google-cloud/gemini-3.1-pro-preview`, `google-cloud/claude-opus-5-5`
   - Remember to adjust `COMPACT_AT_TOKENS` in `submission.yaml` to match the chosen model's context window.
4. **Freeze `main` and generate official `artifacts/`** (only after harness edits are final — `manifest.json` hashes the exact harness files!):
   ```bash
   cd ~/projects/ple
   uv run python eval/run.py ../veriforge-ai --env-file local.env
   uv run python -m kit artifacts ../veriforge-ai
   uv run python -m kit check ../veriforge-ai
   ```
   Confirm `kit check` ends with **`ready to submit`** before committing `artifacts/` and pushing to GitHub.

---

## 3. Cost vs. Performance Tracking Template

*(Fill strictly from `results.json` after real `google-cloud/<id>` runs — delete no prior failures!)*

| Commit | Harness | Model (`google-cloud/<id>`) | Tasks Run | Mean Score | Hard Gate `G=1` Rate | Avg Runtime | Total Tokens (In / Cached / Out) | Est. Cost (USD) | Notes |
|---|---|---|---|---|---|---|---|---|---|
| `f655ff0` | Baseline (`custom-openai`) | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | Baseline reference |
| *HEAD* | VeriForge AI v0.3+ | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | *TBD* | With file probe, loop guard, QA review |

---

## 4. Open Engineering Improvements (for Team of 4)
1. Wire `doc_intel/extractors.py` and `doc_intel/inventory.py` as a lightweight helper script dropped into `/tmp` inside the task container for multi-document tasks (PDF/XLSX/DOCX/revisions).
2. Add optional `pint` / `pydantic` / `pypdf` / `openpyxl` to `requirements.txt` (verify build size remains small under `/opt/harness/venv`).
3. Measure whether `file_probe.py` should also check `output/solution.py` execution or task-specific deliverable hints parsed from the instruction.
4. Evaluate multimodal `google-cloud/` models on drawing-heavy tasks (`data-hall-mep-routing`, `wind-diaphragm-shear`, `roof-deck-design`).
