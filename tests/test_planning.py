"""Offline unit tests for Phase 4 planning schemas, scheduler, and calc tools."""

import json
from pathlib import Path
import tempfile
import unittest

from veriforge.planning.calc_tools import (
    UnitMismatchError,
    check_constraint,
    convert_unit,
    detect_available_libs,
    safe_eval_expr,
)
from veriforge.planning.planner import (
    PlanCycleError,
    next_runnable_steps,
    parse_plan_json,
    prioritize_steps,
)
from veriforge.planning.schemas import Constraint, EngineeringPlan, PlanStep


class TestPlanningAndCalc(unittest.TestCase):

  def test_parse_fenced_plan_and_prioritize_hard_constraints_first(self):
    raw = """Here is the plan:
```json
{
  "task_summary": "Design steel simply-supported beam",
  "requirements": [{"req_id": "R1", "description": "Carry 50 kN/m factored load"}],
  "constraints": [
    {"constraint_id": "C_HARD", "label": "Max stress", "operator": "<=", "target": 250, "unit": "MPa", "is_hard": true},
    {"constraint_id": "C_SOFT", "label": "Cost", "operator": "<=", "target": 5000, "is_hard": false}
  ],
  "deliverables": [{"deliverable_id": "D1", "path": "calc.md", "format": "md", "description": "Calc memo"}],
  "steps": [
    {"step_id": "S_COST", "title": "Optimize cost", "action": "Reduce weight", "priority": "low", "constraint_ids": ["C_SOFT"]},
    {"step_id": "S_CHECK", "title": "Verify stress", "action": "Check bending stress", "priority": "medium", "constraint_ids": ["C_HARD"]},
    {"step_id": "S_MEMO", "title": "Write memo", "action": "Generate calc.md", "priority": "high", "depends_on": ["S_CHECK", "S_COST"]}
  ]
}
```
"""
    plan = parse_plan_json(raw)
    order = [s.step_id for s in plan.steps]
    # S_CHECK touches hard constraint C_HARD, so it must come before S_COST.
    self.assertEqual(order, ["S_CHECK", "S_COST", "S_MEMO"])
    self.assertEqual([s.step_id for s in next_runnable_steps(plan)], ["S_CHECK", "S_COST"])

    with tempfile.TemporaryDirectory() as tmp:
      p = Path(tmp) / "plan.json"
      plan.save(p)
      reloaded = EngineeringPlan.load(p)
      self.assertEqual(len(reloaded.hard_constraints()), 1)
      self.assertIn("1 hard (G-gate)", reloaded.compact_summary())

  def test_cycle_detection_raises(self):
    plan = EngineeringPlan(
        task_summary="Cyclic plan",
        steps=[
            PlanStep("A", "Step A", "do A", depends_on=["B"]),
            PlanStep("B", "Step B", "do B", depends_on=["A"]),
        ],
    )
    with self.assertRaises(PlanCycleError):
      prioritize_steps(plan)

  def test_unit_conversion_and_mismatch(self):
    self.assertAlmostEqual(convert_unit(250, "MPa", "kPa"), 250_000.0, places=3)
    self.assertAlmostEqual(convert_unit(1, "kip", "kN"), 4.4482216, places=4)
    self.assertAlmostEqual(convert_unit(100, "C", "F"), 212.0, places=3)
    with self.assertRaises(UnitMismatchError):
      convert_unit(10, "kN", "m")

  def test_constraint_check_with_unit_conversion_and_missing_unit(self):
    c = Constraint("C1", "Deflection", "<=", 25.0, unit="mm", is_hard=True)
    ok_res = check_constraint(c, 0.02, "m")  # 20 mm <= 25 mm
    self.assertTrue(ok_res.passed)
    self.assertAlmostEqual(ok_res.margin, 5.0, places=4)

    fail_res = check_constraint(c, 0.03, "m")  # 30 mm > 25 mm
    self.assertFalse(fail_res.passed)
    self.assertLess(fail_res.margin, 0)

    missing_unit = check_constraint(c, 20.0, None)
    self.assertFalse(missing_unit.passed)
    self.assertIn("missing unit", missing_unit.detail)

    rng = Constraint("C2", "Temp", "range", 10.0, unit="C", upper_bound=40.0)
    self.assertTrue(check_constraint(rng, 25.0, "C").passed)
    self.assertFalse(check_constraint(rng, 50.0, "C").passed)

  def test_safe_eval_expr_and_blocks_injection(self):
    self.assertAlmostEqual(
        safe_eval_expr("w * L**2 / 8", {"w": 12.0, "L": 6.0}), 54.0, places=6
    )
    self.assertAlmostEqual(safe_eval_expr("sqrt(9) + pi"), 3.0 + 3.1415926535, places=5)
    with self.assertRaises(ValueError):
      safe_eval_expr("__import__('os').system('echo nope')")

  def test_detect_available_libs_returns_bools(self):
    libs = detect_available_libs()
    self.assertIn("pint", libs)
    self.assertIn("numpy", libs)
    self.assertIsInstance(libs["pint"], bool)


if __name__ == "__main__":
  unittest.main()
