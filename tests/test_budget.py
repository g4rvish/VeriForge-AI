"""Offline unit tests for Phase 7 budget tracking, read cache, and state card."""

import unittest

from veriforge.doc_intel.provenance import ProvenanceStore, SourceRecord
from veriforge.planning.schemas import Constraint, EngineeringPlan
from veriforge.repair.budget import (
    BashRepeatGuard,
    BudgetLimits,
    BudgetTracker,
    FileReadCache,
    build_state_card,
)
from veriforge.verification.register import ConstraintRegister


class TestBudgetAndCache(unittest.TestCase):

  def test_budget_limits_and_cost_tracking(self):
    b = BudgetTracker(
        BudgetLimits(
            max_total_tokens=1000,
            max_llm_calls=3,
            max_cost_usd=0.05,
            prompt_usd_per_1m=10.0,
            completion_usd_per_1m=20.0,
            cached_usd_per_1m=1.0,
        )
    )
    self.assertIsNone(b.check_limit())
    b.record(prompt_tokens=600, completion_tokens=200, cached_tokens=200)
    self.assertIsNone(b.check_limit())
    # uncached=400*10 + cached=200*1 + out=200*20 = 8200 / 1e6 = 0.0082
    self.assertAlmostEqual(b.estimated_cost_usd, 0.0082, places=6)
    b.record(prompt_tokens=300, completion_tokens=100)
    self.assertIn("MAX_TASK_TOKENS", b.check_limit())

  def test_file_read_cache_dedups_and_invalidates(self):
    cache = FileReadCache(enabled=True)
    big = "A" * 1000
    self.assertIsNone(cache.note_read("/work/spec.md", big))
    note = cache.note_read("/work/spec.md", big)
    self.assertIsNotNone(note)
    self.assertEqual(cache.hits, 1)
    self.assertEqual(cache.saved_chars, 1000)

    # Read-only bash keeps cache; mutating bash clears it.
    self.assertFalse(cache.invalidate_if_mutating_bash("ls -la /work"))
    self.assertIsNotNone(cache.note_read("/work/spec.md", big))
    self.assertTrue(cache.invalidate_if_mutating_bash("python3 solve.py"))
    self.assertIsNone(cache.note_read("/work/spec.md", big))

  def test_state_card_compiles_all_sections(self):
    plan = EngineeringPlan(
        task_summary="Culvert hydraulics",
        constraints=[Constraint("H1", "Max headwater", "<=", 2.5, unit="m", is_hard=True)],
    )
    reg = ConstraintRegister.from_plan(plan)
    reg.evaluate("H1", 2.1, "m", "Manning eq")
    prov = ProvenanceStore()
    prov.add(SourceRecord("P1", "n_manning", 0.013, None, "spec.pdf", "p2", "n = 0.013"))
    b = BudgetTracker()
    b.record(100, 50, 20)
    card = build_state_card(plan, reg, prov, b)
    self.assertIn("VERIFORGE STATE CARD", card)
    self.assertIn("G=1", card)
    self.assertIn("n_manning", card)
    self.assertIn("Budget: 1 calls", card)

  def test_bash_repeat_guard_blocks_spin_loops(self):
    g = BashRepeatGuard(max_repeats=2)
    self.assertIsNone(g.check_before_run("ls project/"))
    self.assertIsNone(g.check_before_run("ls   project/"))
    msg = g.check_before_run("ls project/")
    self.assertIsNotNone(msg)
    self.assertIn("loop guard", msg)
    self.assertEqual(g.blocked, 1)
    g.reset()
    self.assertIsNone(g.check_before_run("ls project/"))


if __name__ == "__main__":
  unittest.main()
