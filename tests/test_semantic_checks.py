"""Regression tests for general semantic optimization CSV validation.

No hardcoded benchmark names or answers: tests synthesize generic engineering
optimization scenarios (pipes, beams, brackets) and verify detection of
duplicate IDs, missing candidates, blank constraints, missing rejection reasons,
invalid selected optima, and non-optimal selections.
"""

from pathlib import Path
import tempfile
import unittest

from veriforge.verification.semantic_checks import (
    detect_optimization_expectations,
    validate_optimization_csv,
    validate_workspace_optimization_csvs,
)


class TestSemanticOptimizationCSV(unittest.TestCase):

  def test_valid_optimization_csv_passes(self):
    prompt = (
        "Evaluate all 3 candidates: P1, P2, P3 to minimize cost. "
        "Output a CSV table with constraint status, rejection reason, and selected optimum."
    )
    exp = detect_optimization_expectations(prompt)
    self.assertTrue(exp.is_optimization_report)
    self.assertEqual(exp.expected_candidates, ["P1", "P2", "P3"])
    self.assertEqual(exp.objective_direction, "min")

    with tempfile.TemporaryDirectory() as tmp:
      p = Path(tmp) / "summary.csv"
      p.write_text(
          "candidate_id,cost,constraint_status,rejection_reason,selected\n"
          "P1,1200,FAIL,Exceeds pressure limit,no\n"
          "P2,1500,PASS,,yes\n"
          "P3,1800,PASS,,no\n",
          encoding="utf-8",
      )
      self.assertEqual(validate_optimization_csv(p, exp), [])

  def test_catches_duplicates_and_missing_candidates_regression(self):
    prompt = (
        "Compare all 4 options: OPT-A, OPT-B, OPT-C, OPT-D and minimize mass. "
        "Generate a CSV report including constraint outcomes, rejection reasons, and selected optimum."
    )
    exp = detect_optimization_expectations(prompt)
    with tempfile.TemporaryDirectory() as tmp:
      p = Path(tmp) / "opt_report.csv"
      # Duplicate OPT-A (case/space variation), missing OPT-C & OPT-D!
      p.write_text(
          "option_id,mass,status,rejection_reason,selected\n"
          "OPT-A,10,PASS,,yes\n"
          "opt-a ,10,PASS,,no\n"
          "OPT-B,8,FAIL,,no\n",
          encoding="utf-8",
      )
      issues = validate_optimization_csv(p, exp)
      joined = "\n".join(issues)
      self.assertIn("duplicate candidate identifier", joined)
      self.assertIn("missing required candidate", joined)
      self.assertIn("OPT-C", joined)
      self.assertIn("OPT-D", joined)
      self.assertIn("incomplete candidate coverage", joined)
      self.assertIn("missing rejection reason", joined)

  def test_catches_infeasible_selected_optimum_and_multiple_selected(self):
    prompt = (
        "Evaluate all candidates to minimize weight. "
        "Report results in CSV with feasibility, rejection reason, and selected optimum."
    )
    exp = detect_optimization_expectations(prompt)
    with tempfile.TemporaryDirectory() as tmp:
      p1 = Path(tmp) / "bad_sel.csv"
      p1.write_text(
          "id,weight,feasible,reason,selected\n"
          "X1,100,FAIL,Deflection exceeded,yes\n"
          "X2,140,PASS,,no\n",
          encoding="utf-8",
      )
      self.assertIn("failed constraints", "\n".join(validate_optimization_csv(p1, exp)))

      p2 = Path(tmp) / "two_sel.csv"
      p2.write_text(
          "id,weight,feasible,reason,selected\n"
          "X1,140,PASS,,yes\n"
          "X2,160,PASS,,yes\n",
          encoding="utf-8",
      )
      self.assertIn("expected exactly 1 selected optimum", "\n".join(validate_optimization_csv(p2, exp)))

  def test_catches_non_optimal_feasible_selection(self):
    prompt = (
        "Optimize bracket mass across candidates (minimize mass). "
        "Save a CSV table with constraint status, rejection reason, and selected best design."
    )
    exp = detect_optimization_expectations(prompt)
    with tempfile.TemporaryDirectory() as tmp:
      p = Path(tmp) / "non_opt.csv"
      p.write_text(
          "candidate,mass,status,rejection_reason,selected\n"
          "B1,12.5,PASS,,no\n"
          "B2,15.0,PASS,,yes\n"
          "B3,9.0,FAIL,Yield stress exceeded,no\n",
          encoding="utf-8",
      )
      issues = validate_optimization_csv(p, exp)
      self.assertTrue(any("worse than best feasible minimum" in i for i in issues))

  def test_skips_inputs_folder_and_non_optimization_prompts(self):
    with tempfile.TemporaryDirectory() as tmp:
      ws = Path(tmp)
      (ws / "inputs").mkdir()
      (ws / "inputs" / "raw.csv").write_text("id\nA\nA\n", encoding="utf-8")
      # Even with optimization prompt, inputs/raw.csv must NOT trigger false failure.
      self.assertEqual(
          validate_workspace_optimization_csvs(
              ws, "Optimize all 2 options in CSV with constraint status and selected optimum."
          ),
          [],
      )
      # Non-optimization prompt skips semantic optimization checks.
      self.assertEqual(
          detect_optimization_expectations("Summarize this meeting note.").is_optimization_report,
          False,
      )

  def test_serve_probe_blocks_duplicate_incomplete_csv_even_if_llm_claims_pass(self):
    import asyncio
    import json
    import sys
    import types

    if "openai" not in sys.modules:
      mod = types.ModuleType("openai")
      for name in ("OpenAIError", "APIError", "APIConnectionError", "RateLimitError", "APIStatusError", "BadRequestError"):
        setattr(mod, name, type(name, (Exception,), {}))
      mod.AsyncOpenAI = type("AsyncOpenAI", (), {"__init__": lambda *a, **k: None})
      sys.modules["openai"] = mod
    if "websockets.asyncio.server" not in sys.modules:
      pkg = types.ModuleType("websockets")
      pkg.__path__ = []
      aio = types.ModuleType("websockets.asyncio")
      aio.__path__ = []
      srv = types.ModuleType("websockets.asyncio.server")
      srv.serve = None
      exc = types.ModuleType("websockets.exceptions")
      exc.ConnectionClosed = Exception
      sys.modules["websockets"] = pkg
      sys.modules["websockets.asyncio"] = aio
      sys.modules["websockets.asyncio.server"] = srv
      sys.modules["websockets.exceptions"] = exc

    import harness

    class _Sess:
      workdir = "/work"
      instruction = (
          "Evaluate all 3 candidates: A1, A2, A3 to minimize cost. "
          "Write results.csv with constraint status, rejection reason, and selected optimum."
      )
      mcp_servers = []
      limits = {"exec_timeout_sec": 60}
      final_message = ""
      logs = []
      def time_left(self):
        return 1800.0
      async def log(self, text):
        self.logs.append(text)
      async def usage(self, *a):
        pass
      async def exec(self, command, timeout_sec=120):
        return {
            "exit_code": 0,
            "output": json.dumps({"files": [{"path": "/work/results.csv", "size": 90, "ext": ".csv"}], "misplaced": [], "issues": []}),
            "timed_out": False,
        }
      async def read_file(self, path):
        # Duplicate A1, missing A3, missing rejection reason!
        return (
            b"candidate_id,cost,constraint_status,rejection_reason,selected\n"
            b"A1,100,PASS,,yes\n"
            b"A1,100,PASS,,no\n"
            b"A2,80,FAIL,,no\n"
        )
      async def write_file(self, *a, **k):
        return 0

    sess = _Sess()
    agent = harness.Agent(sess)
    verdict, feedback = asyncio.run(agent.run_independent_review("Selected A1 — all done!"))
    self.assertEqual(verdict, "FAIL")
    self.assertIn("duplicate candidate identifier", feedback)
    self.assertIn("missing required candidate", feedback)
    self.assertIn("A3", feedback)
    self.assertIn("missing rejection reason", feedback)

  def test_repeated_labeled_candidates_extraction_and_coverage(self):
    prompt = (
        "Select the cheapest design satisfying load >= 1000 N and weight <= 20 kg. "
        "Design A: 800 N, 12 kg, 8000. Design B: 1200 N, 25 kg, 9000. "
        "Design C: 1100 N, 18 kg, 9500. Design D: 1300 N, 19 kg, 11000. "
        "Evaluate every constraint, reject invalid designs, and generate a CSV report."
    )
    exp = detect_optimization_expectations(prompt)
    self.assertTrue(exp.is_optimization_report)
    self.assertEqual(exp.expected_candidates, ["Design A", "Design B", "Design C", "Design D"])
    self.assertEqual(exp.expected_count, 4)

    with tempfile.TemporaryDirectory() as tmp:
      # Incomplete CSV with duplicate 'Selected' summary row -> must catch A, B, and summary row!
      bad = Path(tmp) / "bad.csv"
      bad.write_text(
          "Design,Cost,Status,Rejection Reason,Selected\n"
          "C,9500,PASS,,yes\n"
          "D,11000,PASS,,no\n"
          "Selected,9500,PASS,,yes\n",
          encoding="utf-8",
      )
      joined = "\n".join(validate_optimization_csv(bad, exp))
      self.assertIn("summary row", joined)
      self.assertIn("Design A", joined)
      self.assertIn("Design B", joined)
      self.assertIn("incomplete candidate coverage", joined)

      # Valid CSV with bare tokens (A, B, C, D) -> must PASS cleanly!
      good_bare = Path(tmp) / "good_bare.csv"
      good_bare.write_text(
          "Design,Cost,Status,Rejection Reason,Selected\n"
          "A,8000,FAIL,Load below 1000 N,no\n"
          "B,9000,FAIL,Weight above 20 kg,no\n"
          "C,9500,PASS,,yes\n"
          "D,11000,PASS,,no\n",
          encoding="utf-8",
      )
      self.assertEqual(validate_optimization_csv(good_bare, exp), [])

      # Valid CSV with full labels (Design A..D) -> must PASS cleanly too!
      good_full = Path(tmp) / "good_full.csv"
      good_full.write_text(
          "Design,Cost,Status,Rejection Reason,Selected\n"
          "Design A,8000,FAIL,Load below 1000 N,no\n"
          "Design B,9000,FAIL,Weight above 20 kg,no\n"
          "Design C,9500,PASS,,yes\n"
          "Design D,11000,PASS,,no\n",
          encoding="utf-8",
      )
      self.assertEqual(validate_optimization_csv(good_full, exp), [])

  def test_single_prose_label_not_treated_as_candidates(self):
    prompt = "Optimize beam cost in a CSV report. Design note: check deflection limits."
    exp = detect_optimization_expectations(prompt)
    self.assertTrue(exp.is_optimization_report)
    self.assertEqual(exp.expected_candidates, [])


if __name__ == "__main__":
  unittest.main()
