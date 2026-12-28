# VeriForge AI

**A self-verifying physical-engineering agent harness** for **Google – Agent Harness on Physical-Engineering's Last Exam (PLE)**, built on top of Google's `custom-openai` starter harness.

> [!IMPORTANT]
> **Status: Active Development — NOT Finalized for Submission**
> - **Infrastructure & harness validation:** **PASS** (30/30 offline & in-container tests, `uid 1000` read-only Docker bundle, live `kit check` smoke + MCP checks, live Harbor evaluation pipeline, deterministic `file_probe.py` execution, and up to **87.5%** prompt cache hit rate).
> - **Engineering benchmark score (local `qwen3-8k` only):** **`0.000`** across measured runs (text-only 8B model cannot read drawing PNGs or reliably generate OOXML/IFC deliverables).
> - **Official competition `artifacts/`:** **Not generated yet.** Official submissions require running `eval/run.py` on an eligible `google-cloud/<id>` model from a frozen commit. No benchmark scores or artifacts have been fabricated.

---

## Why VeriForge AI?

PLE design-objective tasks score each deliverable as:

`s = 0.4 * p + 0.6 * G * O'`

where `p` is the fraction of constraints met and **`G = 1` only when every hard safety/feasibility constraint passes** — breaking even a single hard constraint caps the score at `0.4`. VeriForge AI protects `G = 1` using:
1. **Persistent engineering state** (survives chat compaction): file inventory/revision governance, provenance table, structured plan, and dynamic **Constraint Register**.
2. **Deterministic verification before LLM sign-off**: on-disk binary format checks (`PK\x03\x04` for OOXML/ZIP, `%PDF-`, `py_compile`), misplaced-file detection, math re-verification via safe AST evaluation, and unit consistency checks.
3. **Bounded self-correction + loop guards**: fresh-context independent QA reviewer (worker chain-of-thought stripped), snapshot protection for `G = 1` solutions, `FileReadCache`, `BashRepeatGuard`, and optional token/call/cost caps.

---

## Architecture

```mermaid
flowchart TD
    T["Task Container (No Internet)<br/>Project files, PDF/XLSX/DOCX/CAD, MCP servers"]
    E["Evaluator / WebSocket Bridge (taskbridge.py)"]
    S["Serve Container (serve.py -> harness.py, uid 1000, read-only root)"]
    M["Model API (google-cloud/&lt;id&gt; via egress proxy)"]

    T <--> E
    E <--> S
    S <--> M

    subgraph VF["veriforge/ (pure stdlib, 0 extra bundle bloat)"]
      DI["doc_intel/<br/>inventory, extractors,<br/>BM25 retrieval, provenance"]
      PL["planning/<br/>schemas, Kahn scheduler,<br/>safe calc &amp; unit tools"]
      VR["verification/<br/>ConstraintRegister (G-gate),<br/>checks, file_probe, reviewer"]
      RP["repair/<br/>BestResultKeeper, controller,<br/>BudgetTracker, caches &amp; guards"]
    end

    S --> VF
```

---

## Repository Layout

```text
VeriForge-AI/
├── submission.yaml             # Eligible model_api: google-cloud/gpt-oss-120b + /opt/harness build
├── harness.py                  # VeriForge AI agent logic (tools, cache, loop guard, file probe, semantic CSV, QA review)
├── serve.py                    # Slim WebSocket server entry point wrapping harness.solve
├── taskbridge.py               # Unmodified Google WebSocket/MCP transport layer
├── requirements.txt            # Pinned openai + websockets
├── veriforge/
│   ├── doc_intel/              # inventory.py, extractors.py, retrieval.py, provenance.py
│   ├── planning/               # schemas.py, planner.py (Kahn topo-sort), calc_tools.py
│   ├── verification/           # register.py (G-gate), checks.py, file_probe.py, reviewer.py
│   └── repair/                 # snapshot.py, controller.py, budget.py (BudgetTracker, FileReadCache, BashRepeatGuard)
├── tests/                      # 30 offline unit + end-to-end integration tests (zero API cost)
├── docs/EVALUATION_PLAN.md     # Official benchmark protocol & failure analysis
└── CONTRIBUTING.md             # 4-person setup & branch workflow
```

---

## Validation vs. Benchmark Results (All Real, ₹0 Spent)

### A. Infrastructure Validation — **PASS**

| Check | Result | Detail |
|---|---|---|
| Offline unit + integration tests (`tests/`) | **PASS** | `30/30` tests passing in `0.051 s` |
| Production container test (`uid 1000`, `--read-only`) | **PASS** | Real `openai==3.26.1` + `websockets==15.0.1` (`28/28` pre-v0.3 suite) |
| `kit validate` | **PASS** | `ok: veriforge-ai, google-cloud/gpt-oss-120b; egress none` |
| `kit build` | **PASS** | `bundle 115 MiB` (0 extra dependency bloat) |
| Live `kit check` (Ollama `qwen3:8b`, RTX 5050) | **PASS** | `listen` 3 s, `smoke` (`hello.txt`, 84 s), `mcp` (`mcp.txt`, 131 s) |
| Live on-disk `file_probe.py` execution | **PASS** | Fired in production container at Step 23 of `roof-deck-design` v0.2 |

### B. Engineering Benchmark Performance — **`0.000` on Local `qwen3-8k`**

*(Local smoke tests only via `openai-compatible/` — **not** valid competition `artifacts/`.)*

| Run | Harness | Task (`grading: checks`) | Model & Verified Context | Score | Runtime | Tokens (In / Cached / Out) | Cache Hit | Real Finding |
|---|---|---|---|---|---|---|---|---|
| 1 | v0.1 | `data-hall-mep-routing` | `qwen3:8b` (`4096`, `100% GPU`) | `0.000` | `696 s` | `21,760` / `2,619` / `14,062` | `12.0%` | Text-only 8B cannot inspect 7 PNGs; wrote broken Python via `echo` |
| 2 | v0.1 | `data-hall-mep-routing` | `qwen3-16k` (`16384`, `20% CPU / 80% GPU`) | *timeout* | `>1,800 s` | — | — | CPU spill crippled throughput; halted cleanly by 30-min cap |
| 3 | v0.1 | `roof-deck-design` | `qwen3-8k` (`8192`, `100% GPU`) | `0.000` | `244 s` | `38,048` / `22,806` / `9,986` | `59.9%` | Fake 163 B plain-text `.xlsx` in `/filesystem/`; blind reviewer missed it |
| 4 | v0.2 | `roof-deck-design` | `qwen3-8k` (`8192`, `100% GPU`) | `0.000` | `730 s` | `136,269` / `119,234` / `30,729` | **`87.5%`** | `file_probe.py` fired live; exposed 14× `ls` bash loop & 0 B `submission.zip` |
| 5 | v0.3 | `wind-diaphragm-shear` | `qwen3-8k` (`8192`, `100% GPU`) | *timeout* | `>900 s` | — | — | Exceeded 15-min cap cleanly; zero leaked containers |

> **Key takeaway:** Local `qwen3-8k` (text-only, 8 GB VRAM) is useful for **harness debugging**, not competitive PLE scores. Achieving non-zero engineering scores and valid submission `artifacts/` requires evaluating with an eligible frontier **`google-cloud/<id>`** model (see [`docs/EVALUATION_PLAN.md`](docs/EVALUATION_PLAN.md)).

---

## Quick Start (Offline, ₹0)

```bash
# 1. Run all 30 unit + integration tests
python3 -m unittest discover -s tests -v

# 2. Validate submission.yaml without Docker
cd ../ple && uv run python -m kit validate ../veriforge-ai

# 3. Build the production serve container (no paid API calls)
cd ../ple && uv run python -m kit build ../veriforge-ai
```

## License

Licensed under the [Apache License 2.0](LICENSE) (preserving Google LLC's copyright notice from the `custom-openai` starter harness).
