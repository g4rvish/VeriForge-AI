# `solar-supplemental-review` — Preserved Execution Plan (HOLD: Compliance Gate)

> **Status: PAUSED pending dataset-compliance clarification.**  
> **Do NOT resume live PLE benchmark calls on unpaid/free-tier external APIs until confirming that the gated `google/physical-engineerings-last-exam` dataset terms allow transmitting task inputs to those tiers** (Google AI Studio's unpaid tier may use submitted prompts/files to improve products; paid/enterprise billing or eligible Vertex AI `google-cloud/<id>` endpoints avoid that).

---

## 1. Current Preserved Baseline (Untouched)

- **Shared `main`:** **`7bebad0`** (`22 / 29` usable, sum `2.131239`)
- **`solar-supplemental-review` best accepted score:** **`0.129870`** (`10.0 / 77.0` weighted points)
  - Run: `veriforge-v04-gemini31flashl-solar-supplemental-review-20270101-100322`
  - Model: `gemini-3.1-flash-lite` | Judge: `gemini-3.5-flash-lite`
  - Delivered exact required file: `Bramwick_Commons_Screen_Memo.docx` (7 clean files, `0.9 MiB`)
  - **Main gap (`47 / 77` weighted points):** marked Screens A, B, C, E as `PASS` instead of `INCONCLUSIVE` due to missing feeder/voltage-rise/flicker/impedance/protection data, and recommended advancing without a study agreement.
- **Keep `0.129870`** unless a new comparable run **strictly** beats it.

---

## 2. Ready Experimental Harness (`v0.5.2` — Frozen at `afafa4a`)

- **Branch:** `exp/v052-exact-filename-hint` (**`afafa4a`**, worktree `~/projects/veriforge-v052-exp`)
- **Verified offline & in Docker:** `79 / 79` host tests OK (`0.338 s`), `kit validate` OK, `kit build` `115 MiB` (`plebench-serve:d8b6e679a70b8579`), `8 / 8` new `v0.5.2` tests OK inside production serve image.
- **Generic improvements included:**
  1. Adaptive verification reserve (`VERIFORGE_REVIEW_RESERVE_CALLS=25`) supports **initial review → bounded worker repair → forced final post-repair verification** inside `MAX_LLM_CALLS`.
  2. Exact workspace path resolution (`parse_probe_output()` preserves `"workdir"` + `fallback_workdir`).
  3. Baseline SHA-256 snapshot blocks suggesting `cp` from unchanged input templates / `*_v1` reference files.
  4. Generic anti-rubber-stamp rule (`PASS` vs `FAIL` vs `INCONCLUSIVE` when required data is missing).

---

## 3. Exact Preserved Run Command (Execute ONLY After Compliance Clearance + Quota Reset)

- **Target quota reset:** `13:30 IST` Jan 2, 2027 (`08:00 UTC`).
- **Model:** `gemini-3.1-flash-lite` (preferred — proven filename discipline; fallback to `3.5-flash-lite` only if unavailable).
- **Optional experimental reviewer:** `gemini-3.8-flash` (1–2 calls max, only if permitted by compliance decision; keep separate judge provenance!).
- **Parameters:** `MAX_LLM_CALLS=130`, `RESERVE=25`, `COMPACT_AT_TOKENS=36000`, ₹0 additional budget, **no unrelated benchmarks**.

```bash
# Run inside WSL 2 Ubuntu ONLY after dataset compliance is confirmed and quota resets:
sudo modprobe -a nft_fib nft_fib_ipv4 nft_fib_ipv6 nft_fib_inet
bash /mnt/c/Users/garvi/.gemini/antigravity/brain/b3c72cf7-69fc-4f6b-beb7-9f965a025a6a/scratch/run_v052_solar.sh \
  gemini-3.1-flash-lite 130 25 36000
```

Post-run checklist:
1. Inspect `grade.json` for `Screen A/B/C/E` (`INCONCLUSIVE` vs unsupported `PASS`), study-agreement recommendation, and missing evidence citations.
2. Compare strictly against **`0.129870`**. Keep `0.129870` if not strictly higher.
3. Preserve all provenance (`afafa4a`, model, judge, runtime, tokens) and keep `main` untouched until validated and coordinated.

---

## 4. Note on Scheduled Timer `task-1821`

- Created at `2027-01-01T22:04:05+05:30` (`Timer: 15h 31m 9s`, targeting `13:35 IST` Jan 2, 2027).
- `task-1821.log` exists on disk with **`0 bytes`** (never fired, no error logged).
- `transcript.jsonl` shows **no** cancel call, **no** completion notice, and **no** server-restart notice between `22:04:05` and `23:28:11`.
- Therefore, either `manage_task(Action='list')` omits pending `schedule` timers in this runtime or the scheduler dropped it silently. **Intentionally NOT re-armed** because benchmark calls are held pending dataset-compliance resolution.
