# Contributing & 4-Person Team Workflow

We use clean feature branches so all four teammates can test and improve VeriForge AI without breaking `main`.

## 1. Local Environment Setup (per teammate)
Inside **WSL 2 → Ubuntu 24.04 LTS** (always inside `~/projects/`, never `/mnt/c/...`):
1. Install Docker Desktop (WSL 2 engine enabled), `git`, `python3`, `uv`, and Harbor:
   ```bash
   uv tool install harbor==0.20.0 --with websockets
   ```
2. Clone both repos side by side:
   ```bash
   mkdir -p ~/projects && cd ~/projects
   git clone https://github.com/google-research/ple.git
   git clone https://github.com/garvishtandon/VeriForge-AI.git veriforge-ai
   ```
3. Run the offline test suite (zero API cost):
   ```bash
   cd ~/projects/veriforge-ai
   python3 -m unittest discover -s tests -v
   ```
4. Validate `submission.yaml` without Docker:
   ```bash
   cd ~/projects/ple
   uv run python -m kit validate ../veriforge-ai
   ```

## 2. Module Ownership (low merge-conflict split)
| Area | Folder | Focus |
|---|---|---|
| Document Intelligence | `veriforge/doc_intel/` | PDF/XLSX/DOCX/CSV parsing, revision governance, BM25 retrieval, provenance |
| Planning & Calc Engine | `veriforge/planning/` | Structured schemas, Kahn dependency scheduler, unit conversions, SciPy/SymPy/Pint |
| Verification Engine | `veriforge/verification/` | Constraint Register (`G`-gate), deterministic checks, `file_probe.py`, fresh reviewer |
| Repair & Optimization | `veriforge/repair/` | Snapshots, loop/stall detection, `BashRepeatGuard`, `FileReadCache`, `BudgetTracker` |

## 3. Rules Before Merging to `main`
- Never commit API keys, `*.env` files, or unverified/manual `artifacts/`.
- Every PR must pass `python3 -m unittest discover -s tests -v` and `uv run python -m kit validate ../veriforge-ai`.
- Keep `veriforge-ai/submission.yaml` set to an eligible `google-cloud/<id>` model on `main`. Use a separate copy (never committed to `main`) for local `openai-compatible/` Ollama tests.
- Freeze `main` before running the final 29-task `eval/run.py` so `artifacts/manifest.json` matches the submitted commit digest.
