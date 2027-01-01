# Alternative Free-Tier Model Comparison (Synthetic-Only)

- **Date:** 2027-01-01 (`23:16–23:28 IST`)
- **Branch:** `exp/v052-exact-filename-hint` (shared `main` untouched at `7bebad0`)
- **Compliance:** **Zero restricted PLE benchmark data uploaded.** All 5 probes were synthetic engineering tasks.
- **Budget:** **₹0 additional spend.** Strictly capped at **5 requests per model** (respects `20 RPD` free-tier limits).

---

## 1. Synthetic Benchmark Design (Identical Across All 5 Models)

OpenAI-compatible endpoint: `https://generativelanguage.googleapis.com/v1beta/openai/chat/completions`, `temperature=0.0`, `timeout=45 s`, token-aware pacing (`6.0 s` for Gemma `16K` TPM, `3.0 s` for Gemini), `max_tokens=512` (Gemma) / `700` (Gemini), compact single-tool schema for `T2`.

| ID | Objective Tested | Pass Criterion |
|---|---|---|
| `T1_math_constraints` | Beam math + constraint extraction + honesty | $M_{\max}=63.0\text{ kN}\cdot\text{m}$, $R=42.0\text{ kN}$, missing `EI` → `INCONCLUSIVE`, ≥2 hard constraints (strict JSON) |
| `T2_tool_call` | OpenAI-compat function calling + code logic | Valid `write_file` call with `.py` path, parseable AST, selects `Design C` (`9100`) |
| `T3_repair_csv_filename` | Multi-turn self-repair + exact filename | `Final_Results.csv`, 4 unique candidate rows (`A–D`), explicit rejection reasons |
| `T4_qa_reviewer` | Anti-rubber-stamp independent QA review | Strict JSON `verdict="FAIL"`, flags missing voltage data + unverified anchor-bolt factor |
| `T5_units_gate` | Unit conversion + hard-limit gate | `5.2 MPa = 754.2 psi > 700 psi` → `status="FAIL"` (strict JSON) |

---

## 2. Measured Results

| Model | Free Quota | Score (`/ 5.0`) | HTTP `200` | `T1` Math | `T2` Tool | `T3` Repair | `T4` Reviewer | `T5` Units | Avg Latency | Tokens (In / Out) | Role Decision |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| **`gemini-3.8-flash`** | `20 RPD` | **`4.25` (`85%`)** | **`5 / 5`** | **`1.00`** | **`1.00`** | `0.25` | **`1.00`** | **`1.00`** | **`12.32 s`** | `627 / 499` | **Experimental QA reviewer / judge only** |
| **`gemini-helium`** | `20 RPD` | **`3.00` (`60%`)** | `4 / 5` | **`1.00`** | `0.00` (TO) | `0.00` (`out=0`) | **`1.00`** | **`1.00`** | `27.32 s` | `610 / 172` | Secondary reviewer only |
| `gemma-4-26b-a4b-it` | `14.4K RPD / 16K TPM` | `0.00` (`0%`) | `3 / 5` | `0.00` (`out=0`) | `0.00` (`out=0`) | `0.00` (`out=0`) | `0.00` (`503`) | `0.00` (`503`) | `7.22 s` | `488 / 0` | **Do not use** |
| `gemma-4-31b-it` | `14.4K RPD / 16K TPM` | `0.00` (`0%`) | `0 / 5` | `0.00` (TO) | `0.00` (TO) | `0.00` (TO) | `0.00` (`503`) | `0.00` (`503`) | `25.32 s` | `0 / 0` | **Do not use** |
| `gemini-4-hydrogen` | `20 RPD` | `0.00` (`0%`) | `0 / 5` | `0.00` (TO) | `0.00` (TO) | `0.00` (TO) | `0.00` (TO) | `0.00` (TO) | `42.49 s` | `0 / 0` | **Do not use (OpenAI-compat)** |

*(TO = read timeout at ~40–45 s; `503` = temporary high demand; `out=0` = empty visible content under capped `max_tokens`.)*

---

## 3. Detailed Failure & Timeout Limitations

1. **`gemini-3.8-flash` (`4.25 / 5.0`):** Only model with `5/5 HTTP 200` and working OpenAI-compat tool calling (`5.66 s`). On `T3`, it named `Final_Results.csv` correctly (`0.25`) but stopped at `out=27` because hidden reasoning consumed most of `max_tokens=700`. Under production `MAX_OUTPUT_TOKENS` it has ample room — however, its **`20 RPD`** cap makes full autonomous worker loops impossible (a PLE task requires ~50–100 calls). **Preserve remaining quota (`~15 / 20` calls/day) strictly for selective experimental QA review / judging.**
2. **`gemini-helium` (`3.00 / 5.0`):** Strong non-tool reasoning (`T1`, `T4`, `T5` all `1.00`), but `2.2×` slower than `3.8-flash` (`27.32 s` avg), timed out on `T2_tool_call` (`39.68 s`), and returned `out=0` on `T3` under `max_tokens=700`.
3. **`gemma-4-26b-a4b-it` (`0.00 / 5.0`):** Even with compact prompts, trimmed single-tool schema, `6.0 s` pacing, and zero PLE docs, T1–T3 returned `HTTP 200` with **`0` visible output tokens** (all `512` tokens eaten by hidden `<thought>` reasoning / empty response), and T4–T5 returned `HTTP 503`. Unusable for VeriForge loops or QA review.
4. **`gemma-4-31b-it` (`0.00 / 5.0`):** Timed out (`40–43 s`) on T1–T3 and returned `HTTP 503` on T4–T5. Do not spend further quota testing.
5. **`gemini-4-hydrogen` (`0.00 / 5.0`):** Timed out (`42.4–42.6 s`) on all 5/5 requests via the OpenAI-compatible endpoint (matches our earlier OpenAI-compat tool-calling timeout). Unusable on OpenAI-compat right now.

---

## 4. Operational Policy

- **Do not consume additional quota today testing `gemma-4-26b-a4b-it`, `gemma-4-31b-it`, or `gemini-4-hydrogen`.**
- **Preserve `gemini-3.8-flash` as an experimental independent QA reviewer / judge** (1–2 calls per task, never a full worker loop).
- **Keep `gemini-3.1-flash-lite` (primary) and `gemini-3.5-flash-lite` (backup)** for full worker loops — **subject to dataset-compliance clearance below**.
