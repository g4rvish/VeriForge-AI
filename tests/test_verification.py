"""Offline unit tests for Phase 5 verification engine and Constraint Register."""

from pathlib import Path
import tempfile
import unittest

from veriforge.doc_intel.provenance import ProvenanceStore, SourceRecord
from veriforge.planning.schemas import Constraint, DeliverableSpec, EngineeringPlan
from veriforge.verification.checks import MathAssertion, run_all_checks
from veriforge.verification.register import ConstraintRegister
from veriforge.verification.reviewer import (
    build_reviewer_messages,
    parse_review_response,
)


def _sample_plan() -> EngineeringPlan:
  return EngineeringPlan(
      task_summary="Steel beam design",
      constraints=[
          Constraint("H1", "Max bending stress", "<=", 250.0, unit="MPa", is_hard=True),
          Constraint("H2", "Max deflection", "<=", 25.0, unit="mm", is_hard=True),
          Constraint("S1", "Target cost", "<=", 5000.0, is_hard=False),
      ],
      deliverables=[
          DeliverableSpec("D1", "calc_memo.md", "md", "Calculation package", required=True),
      ],
      assumptions=["Steel grade A36 per project spec."],
      missing_info=[],
  )


class TestVerificationEngine(unittest.TestCase):

  def test_hard_gate_G_and_soft_constraint_behavior(self):
    plan = _sample_plan()
    reg = ConstraintRegister.from_plan(plan)
    # Initially all unverified -> G must be 0.
    self.assertEqual(reg.metrics().G, 0)

    # Pass both hard constraints, fail soft cost constraint -> G is STILL 1, p=2/3.
    reg.evaluate("H1", 210.0, "MPa")
    reg.evaluate("H2", 0.02, "m")  # 20 mm <= 25 mm
    reg.evaluate("S1", 5500.0, None)
    m = reg.metrics()
    self.assertEqual(m.G, 1)
    self.assertAlmostEqual(m.p, 2.0 / 3.0, places=5)

    # Break one hard constraint -> G drops to 0 immediately.
    reg_bad = ConstraintRegister.from_plan(plan)
    reg_bad.evaluate("H1", 260.0, "MPa")
    reg_bad.evaluate("H2", 20.0, "mm")
    reg_bad.evaluate("S1", 4000.0, None)
    self.assertEqual(reg_bad.metrics().G, 0)
    self.assertGreater(m.rank_tuple(), reg_bad.metrics().rank_tuple())

    with tempfile.TemporaryDirectory() as tmp:
      out = Path(tmp) / "reg.json"
      reg.save(out)
      reloaded = ConstraintRegister.load(out)
      self.assertEqual(reloaded.metrics().G, 1)
      self.assertIn("G=1", reloaded.markdown_report())

  def test_run_all_checks_catches_math_source_missing_and_empty_file(self):
    plan = _sample_plan()
    plan.missing_info.append("Soil bearing capacity not stated.")
    plan.assumptions.append("Assumed arbitrary load factor TBD.")
    reg = ConstraintRegister.from_plan(plan)

    prov = ProvenanceStore()
    prov.add(SourceRecord("P1", "fy", 250, "MPa", "rev1.pdf", "p1", "250 MPa"))
    prov.add(SourceRecord("P2", "fy", 345, "MPa", "rev2.pdf", "p1", "345 MPa"))

    with tempfile.TemporaryDirectory() as tmp:
      (Path(tmp) / "calc_memo.md").write_text("", encoding="utf-8")  # empty!
      rep = run_all_checks(
          plan=plan,
          register=reg,
          workspace_root=tmp,
          provenance=prov,
          math_assertions=[
              MathAssertion("M1", "w * L**2 / 8", {"w": 12.0, "L": 6.0}, claimed_value=60.0),
          ],
          constraint_values={
              "H1": (210.0, "MPa", "beam check"),
              "H2": (18.0, "mm", "deflection check"),
              "S1": (4500.0, None, "cost estimate"),
          },
          round_num=1,
      )
      self.assertFalse(rep.passed)
      types = {f.check_type for f in rep.failures()}
      self.assertTrue({"source", "math", "missing_info", "assumption", "completeness"}.issubset(types))
      feedback = rep.actionable_feedback()
      self.assertIn("Math mismatch", feedback)
      self.assertIn("empty", feedback)

  def test_path_traversal_blocked(self):
    plan = _sample_plan()
    plan.deliverables = [DeliverableSpec("BAD", "../outside.md", "md", "escape")]
    reg = ConstraintRegister.from_plan(plan)
    with tempfile.TemporaryDirectory() as tmp:
      rep = run_all_checks(plan, reg, tmp, constraint_values={
          "H1": (100, "MPa", "ok"), "H2": (10, "mm", "ok"), "S1": (100, None, "ok")
      })
      self.assertFalse(rep.passed)
      self.assertTrue(any("escapes workspace" in f.message for f in rep.failures()))

  def test_reviewer_prompt_and_strict_parser(self):
    plan = _sample_plan()
    reg = ConstraintRegister.from_plan(plan)
    with tempfile.TemporaryDirectory() as tmp:
      (Path(tmp) / "calc_memo.md").write_text("# Beam OK\n", encoding="utf-8")
      rep = run_all_checks(plan, reg, tmp, constraint_values={
          "H1": (200, "MPa", "ok"), "H2": (15, "mm", "ok"), "S1": (4000, None, "ok")
      })
      msgs = build_reviewer_messages("Design beam", plan, rep, None, "Delivered calc_memo.md")
      self.assertEqual(len(msgs), 2)
      self.assertEqual(msgs[0]["role"], "system")
      self.assertIn("did NOT produce", msgs[0]["content"])

    self.assertTrue(parse_review_response('{"verdict":"PASS","issues":[]}').passed)
    # Critical issue inside a "PASS" verdict must still fail honestly.
    self.assertFalse(
        parse_review_response(
            '{"verdict":"PASS","issues":[{"severity":"critical","description":"Unit wrong"}]}'
        ).passed
    )
    self.assertFalse(parse_review_response("").passed)
    self.assertEqual(parse_review_response("maybe looks okay").verdict, "UNPARSEABLE")
    self.assertFalse(parse_review_response("1. Missing shear check").passed)


if __name__ == "__main__":
  unittest.main()
