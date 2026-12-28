"""Offline unit tests for Phase 6 self-correction controller and snapshots."""

from pathlib import Path
import tempfile
import unittest

from veriforge.planning.schemas import Constraint, DeliverableSpec, EngineeringPlan
from veriforge.repair.controller import RepairController
from veriforge.repair.snapshot import BestResultKeeper
from veriforge.verification.checks import run_all_checks
from veriforge.verification.register import ConstraintRegister
from veriforge.verification.reviewer import ReviewIssue, ReviewResult


def _plan() -> EngineeringPlan:
  return EngineeringPlan(
      task_summary="Pump sizing task",
      constraints=[
          Constraint("H1", "NPSH margin", ">=", 1.5, unit="m", is_hard=True),
          Constraint("S1", "Power", "<=", 20.0, unit="kW", is_hard=False),
      ],
      deliverables=[DeliverableSpec("D1", "memo.md", "md", "Sizing memo")],
  )


class TestRepairEngine(unittest.TestCase):

  def test_snapshot_protects_G1_and_restores_on_regression(self):
    plan = _plan()
    with tempfile.TemporaryDirectory() as tmp:
      ws = Path(tmp) / "ws"
      snap = Path(tmp) / "snap"
      ws.mkdir()
      memo = ws / "memo.md"
      keeper = BestResultKeeper(snap)

      # Round 1: G=1 (H1 passes, S1 slightly over).
      memo.write_text("ROUND 1 GOOD G=1", encoding="utf-8")
      reg1 = ConstraintRegister.from_plan(plan)
      rep1 = run_all_checks(
          plan, reg1, ws, constraint_values={"H1": (2.0, "m", "ok"), "S1": (22.0, "kW", "over")}, round_num=1
      )
      self.assertTrue(keeper.consider(1, rep1.metrics, plan, ws, "round 1"))
      self.assertEqual(keeper.best.round_num, 1)

      # Round 2: regresses hard constraint (G=0) even though S1 improved!
      memo.write_text("ROUND 2 BROKEN G=0", encoding="utf-8")
      reg2 = ConstraintRegister.from_plan(plan)
      rep2 = run_all_checks(
          plan, reg2, ws, constraint_values={"H1": (0.8, "m", "fail"), "S1": (18.0, "kW", "ok")}, round_num=2
      )
      self.assertFalse(keeper.consider(2, rep2.metrics, plan, ws, "round 2"))
      self.assertEqual(keeper.best.round_num, 1)

      restored = keeper.restore_best(ws)
      self.assertEqual(restored, ["memo.md"])
      self.assertEqual(memo.read_text(encoding="utf-8"), "ROUND 1 GOOD G=1")

  def test_stall_detection_prevents_infinite_loop(self):
    plan = _plan()
    ctrl = RepairController(max_retries=5, min_time_left_sec=60)
    with tempfile.TemporaryDirectory() as tmp:
      (Path(tmp) / "memo.md").write_text("draft", encoding="utf-8")
      reg = ConstraintRegister.from_plan(plan)
      rep = run_all_checks(
          plan, reg, tmp, constraint_values={"H1": (0.5, "m", "low"), "S1": (18.0, "kW", "ok")}, round_num=1
      )
      d1 = ctrl.evaluate_round(1, rep, reg, time_left_sec=600)
      self.assertEqual(d1.action, "REPAIR")
      # Exact same failure again -> must stop early!
      d2 = ctrl.evaluate_round(2, rep, reg, time_left_sec=500)
      self.assertEqual(d2.action, "STOP_STALLED")
      self.assertIn("UNRESOLVED ISSUES REMAIN", d2.prompt)

  def test_max_retries_and_time_limit_and_pass(self):
    plan = _plan()
    with tempfile.TemporaryDirectory() as tmp:
      (Path(tmp) / "memo.md").write_text("ok", encoding="utf-8")

      # Max retries hit with distinct failures -> honest STOP_MAX_RETRIES.
      ctrl = RepairController(max_retries=1, min_time_left_sec=60)
      reg = ConstraintRegister.from_plan(plan)
      r1 = run_all_checks(plan, reg, tmp, constraint_values={"H1": (1.0, "m", "a"), "S1": (15, "kW", "ok")}, round_num=1)
      self.assertEqual(ctrl.evaluate_round(1, r1, reg, time_left_sec=600).action, "REPAIR")
      r2 = run_all_checks(plan, reg, tmp, constraint_values={"H1": (1.2, "m", "b"), "S1": (15, "kW", "ok")}, round_num=2)
      d2 = ctrl.evaluate_round(2, r2, reg, time_left_sec=600, best_round=1)
      self.assertEqual(d2.action, "STOP_MAX_RETRIES")
      self.assertTrue(d2.should_restore_best)

      # Low time left stops before repair.
      ctrl_t = RepairController(max_retries=3, min_time_left_sec=300)
      self.assertEqual(
          ctrl_t.evaluate_round(1, r1, reg, time_left_sec=120).action,
          "STOP_OUT_OF_TIME",
      )

      # Deterministic PASS + reviewer FAIL still triggers REPAIR; both PASS -> DONE.
      ctrl_ok = RepairController(max_retries=2, min_time_left_sec=60)
      r_pass = run_all_checks(plan, reg, tmp, constraint_values={"H1": (2.0, "m", "ok"), "S1": (15, "kW", "ok")}, round_num=1)
      bad_rev = ReviewResult(False, "FAIL", [ReviewIssue("high", "Missing citation")])
      self.assertEqual(ctrl_ok.evaluate_round(1, r_pass, reg, review=bad_rev, time_left_sec=600).action, "REPAIR")
      good_rev = ReviewResult(True, "PASS", [])
      self.assertEqual(ctrl_ok.evaluate_round(2, r_pass, reg, review=good_rev, time_left_sec=500).action, "DONE")


if __name__ == "__main__":
  unittest.main()
