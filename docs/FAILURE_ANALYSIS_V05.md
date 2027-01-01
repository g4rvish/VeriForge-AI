# VeriForge AI — Failure Analysis & v0.5 Improvement Plan

> **Branch:** `exp/v05-engineering-guardrails` (branched from `main` at `9482a42`).  
> **Shared `main` & `submission.yaml`:** untouched (`google-cloud/gpt-oss-120b`).  
> **Additional spend:** ₹0. All diagnostics are derived from actual local verifier outputs (`results.json`, `grade.json`, `paper_score.json`, `metrics.json`, `artifacts.json`, `trajectory.json`, `serve.log`, `final_message.md`, and egress logs). No hidden grader logic or hardcoded task answers are added to the solver.

---

## 1. Verified Baseline Snapshot (`main` at `9482a42`, 2027-01-01)

- **Completed tasks:** `16 / 29` (`8 / 16` non-zero)
- **Total score:** `0.700649`
- **Mean across 16 completed:** `0.043791`
- **Mean across all 29:** `0.024160`
- **Note:** Best-per-task scores combine runs across `gemini-3.1-flash-lite` and `gemini-3.5-flash-lite` (plus teammate runs); they are **development progress metrics**, not a single reproducible official submission score.

### Assigned 14-Task Queue

| Priority | Task ID | Best Known | Status |
|---|---|---:|---|
| A1 | `solar-witness-test-package` | — | Missing (3 failed attempts: `429` / Gemma `<thought>` loop) |
| A2 | `permission-to-operate-memo` | — | Missing |
| A3 | `backfeed-energization-reply` | — | Missing |
| A4 | `fire-test-validation-memo` | — | Missing |
| A5 | `fire-solve-convergence` | — | Missing |
| A6 | `les-mesh-resolution` | — | Missing |
| B1 | `data-hall-device-takeoff` | `0.000000` | Completed (needs score > 0) |
| B2 | `heat-rejection-life-cycle-cost` | `0.000000` | Completed (needs score > 0) |
| B3 | `data-hall-mep-routing` | `0.000000` | Completed (needs score > 0) |
| B4 | `data-hall-mep-routing-offset` | `0.000000` | Completed (needs score > 0) |
| C1 | `lv-cable-sizing` | `0.010909` | Completed (positive) |
| C2 | `division-26-specifications` | `0.069927` | Completed (positive) |
| C3 | `cooling-water-flush-plan` | `0.077778` | Completed (positive) |
| C4 | `solar-supplemental-review` | `0.129870` | Completed (`v0.4` upgraded from `0.000`) |

---

## 2. Per-Task Failure Analysis (All 8 Completed + `solar-witness-test-package`)

### 1. `solar-supplemental-review` — Best: **`0.129870`** (upgraded from `0.000000`)
- **Evidence:** Earlier `v0.3` and `v0.4` (`gemini-3.5-flash-lite`) wrote `Bramwick_Commons_Screening_Memo.docx` instead of `Bramwick_Commons_Screen_Memo.docx`. `v0.4`'s `extract_required_filenames()` caught the exact mismatch (`MISSING REQUIRED FILENAME`), and `gemini-3.5-flash-lite` responded with `chmod 664/777` instead of renaming.
- **Root cause:** Category **4 (incorrect filename)** + lightweight-model instruction-following gap.
- **Fix applied & validated:** `v0.4` + `gemini-3.1-flash-lite` delivered `Bramwick_Commons_Screen_Memo.docx` (7 clean files, `0.9 MiB` down from `48`) → **`0.129870`** (`9482a42`).
- **Expected benefit / next step:** Keep `0.129870`. Low priority rerun only with a stronger model (e.g., `gemini-4-hydrogen` or official `google-cloud/<id>`).
- **Selected model / est. budget:** `gemini-3.1-flash-lite` (done, ~90 calls).

### 2. `division-26-specifications` — Best: **`0.069927`** (v0.4 rerun: `0.000000`, not imported)
- **Evidence:**
  - Best (`0.069927`): `register_found: 0` (`register_recall_hard: 0.0`, 17 missing hard IDs), `mean_p: 0.185`, `4 sections; register forfeit on 4`.
  - `v0.4` rerun (`0.000000`): `register_found: 2` (`register_recall_hard: 0.1176`, **register forfeit dropped `4 → 0`**), but 2 sections were `missing` and `26 20 00` had `fidelity_coverage: 0.015` (*"not an edited guide specification"*).
- **Root cause:** Categories **6 (incomplete deliverables)** and **7 (constraint register violations)**.
- **General harness improvement (v0.5):**
  1. Edit provided guide/template files **in place** (preserve section structure & substantive length — never emit a thin stub).
  2. Inspect `.docx`/`.xlsx`/`.csv`/`.json` **inside `submission.zip`** in `PROBE_SCRIPT`, including `*register*.csv` row count & empty/placeholder detection.
- **Expected benefit:** High — combining real edited spec sections with populated register rows avoids both `missing` sections and register forfeits.
- **Selected model / est. budget:** `gemini-3.1-flash-lite`, ~80–110 calls.

### 3. `cooling-water-flush-plan` — Best: **`0.077778`** (v0.4 3.1fl: `0.000000`; 3.5fl: `429` backoff)
- **Evidence:**
  - Best (`0.077778`): `valid: 1.0`, `register forfeit ['R03','R06','R09','R12','R15','R16','R17','R19','R21','R32']` wiped out **9 families** (`H02`..`H20`) even though `C3`/`C4` passed `H01` and `H02`; `H03` failed (`skid_id 'FS-1200' names no rented [skid]`).
  - `v0.4` 3.1fl (`0.000000`, `239 s`): `valid: 0.0`, 14 register forfeits, missed `submission.zip` path.
  - `v0.4` 3.5fl (killed): hit daily `500 RPD` cap and looped in identical-payload exponential backoff retries (`127,837 B` up × 3).
- **Root cause:** Categories **7 (constraint register violations)**, **2 (unverified equipment IDs / assumptions)**, and **10 (API quota exhaustion + runaway `429` backoff)**.
- **General harness improvement (v0.5):**
  1. Fail fast on **daily quota** `429` (`GenerateRequestsPerDay` / `per day limit exceeded`) instead of sleeping in backoff.
  2. Audit `*register*.csv` inside `submission.zip` for empty/placeholder rows and verify referenced IDs against source schedules in `SYSTEM` prompt.
- **Expected benefit:** High (recovering forfeited families unlocks `p` and `h` credit).
- **Selected model / est. budget:** `gemini-3.5-flash-lite` or `gemini-3.1-flash-lite` after reset, ~80–120 calls.

### 4. `heat-rejection-life-cycle-cost` — Best: **`0.000000`**
- **Evidence:**
  - Best (`0.000000`, `419 s`): `exec_status: ok`, `valid: 0.0` (`"schedule not parseable: no PLANT rows on the cooling tower schedule layer"`). Reviewer flagged missing `CT_SCHEDULE_P.dxf`/`CT_CALC_P.xlsx` and placeholder register rows.
  - `v0.4` 3.5fl (`1815 s`, killed): **`7,064,932` in / `4,122,668` cache / `73,433` out** (~335 egress calls) with zero `serve.log` progress.
- **Root cause:** Categories **5 (invalid CAD/DXF schedule contract)**, **7 (constraint register placeholders)**, and **11 (repeated ineffective actions / runaway loop)**.
- **General harness improvement (v0.5):**
  1. Add **DXF readability + layer/entity summary** inside `PROBE_SCRIPT` (via `ezdxf` when installed) for both loose `.dxf` and `.dxf` inside `submission.zip`.
  2. Add a **productive-progress stall guard** & `MAX_LLM_CALLS` budget circuit breaker in `BudgetTracker` / `Agent.run`.
- **Expected benefit:** High — prevents 30-min quota burns and surfaces empty/malformed DXF layers immediately.
- **Selected model / est. budget:** `gemini-3.1-flash-lite`, capped at `MAX_LLM_CALLS=120`.

### 5. `data-hall-device-takeoff` — Best: **`0.000000`**
- **Evidence:**
  - Prev (`194 s`): `p=0/23 h=0/14 G=0 A=0 O'=0.0000`, `0/15` type marks right, `bom.csv` and `locations.csv` disagreed, reviewer **`SKIPPED` (`503`)**.
  - `v0.4` (`376 s`): `p=0/23 h=0/14 G=0 A=0 O'=1.0000`, still `bom.csv` vs `locations.csv` mismatch, reviewer **`UNPARSEABLE` (empty response)**.
- **Root cause:** Categories **1/6 (wrong takeoff counts & incomplete deliverables)**, **12 (reviewer `SKIPPED`/`UNPARSEABLE` with no retry)**.
- **General harness improvement (v0.5):**
  1. Cross-file count/quantity consistency check rule in `SYSTEM` prompt.
  2. Retry independent reviewer **once** on empty/`UNPARSEABLE` output or transient `503`/timeout (never on daily `429`).
- **Expected benefit:** Medium-high (catches BOM/location drift and ensures reviewer runs cleanly).
- **Selected model / est. budget:** `gemini-3.1-flash-lite`, ~60–90 calls.

### 6. `data-hall-mep-routing` — Best: **`0.000000`**
- **Evidence:** `valid: 1.0`, `script_seconds: 0.4`, **`clash_count: 15743`**, **`violation_rate: 0.6136`**, `gate_1_no_hard_clash: false`, `gate_2_connectivity: false` (all rows `A`–`F` and `CRAH-*` unserved/unreached). `v0.4` retry hit `429` after 25 steps.
- **Root cause:** Categories **1/5 (3D geometry clashes & disconnected routing graph)** and **12 (reviewer passed static script without checking execution/geometry)**.
- **General harness improvement (v0.5):**
  1. In `PROBE_SCRIPT`, detect `ifcopenshell`-based `output/solution.py` and run `ifcopenshell.validate` on any generated `.ifc` file.
  2. Require 3D AABB clash check + source-to-consumer connectivity verification in Python before saving final routing script (`SYSTEM`).
- **Expected benefit:** Medium-high (turns silent 15K-clash scripts into measurable repair targets).
- **Selected model / est. budget:** `gemini-3.1-flash-lite` or `gemini-4-hydrogen` (selective), ~70–100 calls.

### 7. `data-hall-mep-routing-offset` — Best: **`0.000000`**
- **Evidence:** `exec_status: ERR_VALIDATE`, **`"516 schema/EXPRESS violations, first: Attribute not optional"`** (`IfcAxis2Placement3D(#12, #13, $)` — `axis` provided without `refdirection`).
- **Root cause:** Categories **5 (invalid IFC/EXPRESS schema)** and **12 (missing programmatic IFC schema validation in probe)**.
- **General harness improvement (v0.5):** Run `ifcopenshell.validate.validate()` inside `PROBE_SCRIPT` whenever a `.ifc` file exists in `/output/` (or non-input dirs) and `ifcopenshell` is available. Zero LLM calls!
- **Expected benefit:** Very high — catches all 516 EXPRESS errors deterministically on the first probe.
- **Selected model / est. budget:** `gemini-3.1-flash-lite`, ~70–100 calls.

### 8. `lv-cable-sizing` — Best: **`0.010909`**
- **Evidence:** Regraded with `gemini-3.5-flash` after judge `429`s (`GRADER_FAILED.txt` from initial judge pass). Trajectory shows `pdftotext` repeated 14 times and `generate_improved_submission.py` run 7 times; reviewer `FAIL (3 issues)`.
- **Root cause:** Categories **1 (sizing/constraint calculation errors)**, **10 (judge quota exhaustion)**, **11 (repetitive PDF extraction)**.
- **General harness improvement (v0.5):** Zip-member validation + register audit + stall guard + extract PDF text once to a cached file instead of repeating `pdftotext`.
- **Expected benefit:** Medium.
- **Selected model / est. budget:** `gemini-3.1-flash-lite`, ~80–110 calls.

### 9. `solar-witness-test-package` (Priority A1 — Missing)
- **Evidence:** All 3 attempts failed before completing deliverables (`gemini-3.5-flash` `429`, `gemini-3-flash-preview` `429`, `gemma-4-26b-a4b-it` `16K` TPM + `<thought>` loop).
- **Root cause:** Category **10 (API quota exhaustion)** + **9 (TPM/reasoning mismatch on Gemma 4 26B)**.
- **Next step:** Run first on fresh `gemini-3.1-flash-lite` quota after `13:30 IST` Jan 2, 2027 (with `v0.5` guardrails and `JUDGE_MODEL` matched to an available model).

---

## 3. Summary of Generic `v0.5` Changes (Experimental Branch Only)

1. **Daily-quota `429` fail-fast** in `harness.py`: immediately raise on `GenerateRequestsPerDay` / `per day limit exceeded` instead of sleeping through `RETRY_WAITS`.
2. **Productive-progress stall guard & env-configurable `MAX_LLM_CALLS`** in `veriforge/repair/budget.py` + `harness.py`.
3. **Nested ZIP deliverable audit** in `veriforge/verification/file_probe.py`: inspect `.xlsx`/`.xlsm`/`.docx`/`.csv`/`.json`/`.dxf`/`.ifc` **inside** `.zip` deliverables (formula errors, empty DOCX, `NaN`/`Infinity`, corrupted members).
4. **Constraint-register CSV audit** inside `submission.zip` and `output/` (reports row count and flags empty/TBD/placeholder cells).
5. **Real CAD/BIM schema checks** inside `PROBE_SCRIPT`: `ifcopenshell.validate` for `.ifc` (capped at 5 errors) and `ezdxf` layer/entity audit for `.dxf` (graceful no-op if libraries aren't installed).
6. **Reviewer retry once** on empty/`UNPARSEABLE` response or transient `503`/timeout (never on daily `429`).
7. **Sharper generic `SYSTEM` prompt rules** for in-place template editing, cross-file count reconciliation, IFC/DXF verification, 3D clash/connectivity validation, and caching `pdftotext` output.
