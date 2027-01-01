# VeriForge v0.5 — Phase 1 Offline Validation Report

- **Branch:** `exp/v05-engineering-guardrails` (isolated worktree `~/projects/veriforge-v05-exp`)
- **Shared `main`:** untouched at `9482a42` (`submission.yaml` pinned to `google-cloud/gpt-oss-120b`)
- **Additional spend:** ₹0

## Key Findings Caught & Fixed During Phase 1

1. **`ifcopenshell.validate` defaults to `express_rules=False`:**
   - Testing live inside `plebench-task-data-hall-mep-routing-offset:31e0b965f959d578d761` (`ifcopenshell 0.8.4.post1`) revealed that `validate(model, logger)` missed `IfcAxis2Placement3D(pt, z_dir, None)`.
   - Fixed by passing **`express_rules=True`**, which now catches the exact `(not exists(axis) ^ exists(refdirection))` violation deterministically (and updated `SYSTEM` prompt hint).
2. **Silent skip when `ifcopenshell` / `ezdxf` is absent:**
   - Fixed `file_probe.py` to record `validators` status and emit explicit `VALIDATOR UNAVAILABLE` warnings in `format_probe_summary()` so missing validators never masquerade as passing checks.
3. **Stall guard vs legitimate read-only engineering analysis:**
   - Upgraded `ProgressStallTracker` to track unique action signatures; 40 consecutive unique read-only inspections now reset the counter instead of terminating the task.
4. **Incomplete request-budget accounting:**
   - Added `BudgetTracker.record_attempt(role, is_retry)` via `Agent._call_stream()` (preserving `stream()`'s 4-arg signature for mock compatibility) so worker calls, reviewer calls, compaction calls, usage-less calls, and retry attempts all count against `MAX_LLM_CALLS`.
5. **Daily quota `429` fail-fast verified:**
   - Confirmed via unit test with real `openai`/`httpx` inside `plebench-serve` that `Generate content requests per day limit exceeded` raises immediately with **0 `asyncio.sleep()` calls**.

## Validator Availability Audit Across Containers

| Environment | `ifcopenshell` / `.validate` | `ezdxf` | `openpyxl` | `python-docx` |
|---|---|---|---|---|
| Host/WSL Python | missing | missing | missing | missing |
| `plebench-serve:*` (harness container) | missing | missing | missing | missing |
| `plebench-task-data-hall-mep-routing-offset` | **`0.8.4.post1` OK** | missing (warned) | missing | missing |
| `plebench-task-data-hall-mep-routing` | **`0.8.4.post1` OK** | missing (warned) | missing | missing |
| `plebench-task-solar-supplemental-review` | missing | missing | **`3.1.5` OK** | **`1.2.0` OK** |
| `plebench-task-solar-witness-test-package` | missing | missing | **`3.1.5` OK** | **`1.2.0` OK** |

*Note:* `PROBE_SCRIPT` executes inside the **task** container, where the task's relevant engineering libraries reside.

## Verification Results

- `python3 -m unittest discover -s tests` (host): **`71 / 71` OK** (`0.386 s`)
- `docker run --rm --network none ... /opt/harness/venv/bin/python -m unittest discover -s tests` (production serve container): **`71 / 71` OK** (`0.396 s`–`0.402 s`)
- Live `PROBE_SCRIPT` inside `plebench-task-data-hall-mep-routing-offset`: caught broken `IfcAxis2Placement3D` EXPRESS violation (`validators={'ifcopenshell': '0.8.4.post1', 'ezdxf': 'unavailable'}`) and emitted explicit `VALIDATOR UNAVAILABLE (ezdxf)` warning.
