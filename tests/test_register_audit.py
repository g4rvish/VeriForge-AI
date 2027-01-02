"""Regression tests for Constraint Register auditing, G-gate blocking, and compaction survival."""

import asyncio
import json
import sys
import types
import unittest

from veriforge.planning.schemas import Constraint
from veriforge.verification.register import (
    ConstraintRegister,
    audit_constraint_register_json,
)


def _ensure_stubs() -> None:
  try:
    import openai  # noqa: F401
  except ImportError:
    mod = types.ModuleType("openai")
    for name in ("OpenAIError", "APIError", "APIConnectionError", "RateLimitError", "APIStatusError", "BadRequestError"):
      setattr(mod, name, type(name, (Exception,), {}))
    mod.AsyncOpenAI = type("AsyncOpenAI", (), {"__init__": lambda *a, **k: None})
    sys.modules["openai"] = mod
  try:
    import websockets.asyncio.server  # noqa: F401
  except ImportError:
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


_ensure_stubs()

import harness  # noqa: E402


class TestConstraintRegisterAudit(unittest.TestCase):

  def test_audits_native_register_schema_and_flags_hard_failures(self):
    reg = ConstraintRegister()
    reg.register(Constraint("H1", "Max deflection", "<=", 25.0, unit="mm", is_hard=True))
    reg.register(Constraint("H2", "Shear demand", "<=", 120.0, unit="kN", is_hard=True))
    reg.register(Constraint("S1", "Target mass", "<=", 500.0, unit="kg", is_hard=False))
    reg.evaluate("H1", 28.0, "mm", evidence="span/360 exceeded")
    reg.evaluate("S1", 520.0, "kg", evidence="slightly heavy")

    summary, hard_issues = audit_constraint_register_json(json.dumps(reg.to_dict()))
    self.assertIn("G=0", summary)
    self.assertIn("hard 0/2 pass", summary)
    self.assertEqual(len(hard_issues), 2)
    self.assertTrue(any("H1" in msg and "FAIL" in msg for msg in hard_issues))
    self.assertTrue(any("H2" in msg and "UNVERIFIED" in msg for msg in hard_issues))

  def test_audits_simple_list_schema_and_handles_invalid_json(self):
    simple = json.dumps([
        {"id": "C1", "description": "Voltage drop", "type": "hard", "status": "PASS", "actual": "2.1%", "expected": "<= 3%"},
        {"id": "C2", "description": "Cable cost", "type": "soft", "status": "FAIL", "actual": "1200", "expected": "<= 1000"},
    ])
    summary, hard_issues = audit_constraint_register_json(simple)
    self.assertIn("G=1", summary)
    self.assertEqual(hard_issues, [])

    bad_summary, bad_issues = audit_constraint_register_json("{not json")
    self.assertIn("INVALID JSON", bad_summary)
    self.assertEqual(len(bad_issues), 1)

  def test_audits_grouped_hard_and_soft_constraints_schema(self):
    grouped = json.dumps({
        "hard_constraints": [
            {"id": "G01", "name": "Risk Category III", "status": "satisfied"},
            {"id": "G02", "name": "Uplift check", "status": "pending"},
        ],
        "soft_constraints": [
            {"id": "S01", "name": "Cost target", "status": "failed"},
        ],
    })
    summary, hard_issues = audit_constraint_register_json(grouped)
    self.assertIn("G=0", summary)
    self.assertIn("hard 1/2 pass", summary)
    self.assertEqual(len(hard_issues), 1)
    self.assertIn("G02", hard_issues[0])
    self.assertIn("UNVERIFIED", hard_issues[0])

  def test_review_blocks_hard_constraint_failure_and_compact_preserves_register(self):
    register_payload = json.dumps([
        {"id": "H1", "description": "Fire separation", "is_hard": True, "status": "FAIL", "actual": "1 hr", "expected": ">= 2 hr"},
    ])

    class _Sess:
      workdir = "/work"
      instruction = "Design rated wall assembly."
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
        if "veriforge_constraints.json" in command:
          return {
              "exit_code": 0,
              "output": f"{harness._REGISTER_SENTINEL}\n{register_payload}",
              "timed_out": False,
          }
        return {
            "exit_code": 0,
            "output": json.dumps({"files": [{"path": "/work/design.md", "size": 200, "ext": ".md"}], "misplaced": [], "issues": []}),
            "timed_out": False,
        }

      async def read_file(self, path):
        return b""

      async def write_file(self, *a, **k):
        return 0

    sess = _Sess()
    agent = harness.Agent(sess)
    verdict, feedback = asyncio.run(agent.run_independent_review("Looks good!"))
    self.assertEqual(verdict, "FAIL")
    self.assertIn("HARD CONSTRAINT FAIL (H1: Fire separation)", feedback)

    # Verify compact() re-injects the persisted Constraint Register after summarization.
    agent.messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
    ] + [
        {"role": "assistant", "content": f"step {i}"} if i % 2 == 0 else {"role": "user", "content": f"ok {i}"}
        for i in range(18)
    ]

    class _Notes:
      text = "Compact summary of work so far."
      finish = "stop"
      usage = None

    async def fake_stream(messages, tool_choice="none", reserve=None, head=None):
      return _Notes()

    agent.stream = fake_stream
    compacted = asyncio.run(agent.compact(force=True))
    self.assertTrue(compacted)
    injected = agent.messages[2]["content"]
    self.assertIn("PERSISTED CONSTRAINT REGISTER", injected)
    self.assertIn("Fire separation", injected)

  def test_compact_skips_retrying_empty_notes_until_cooldown_expires(self):
    class _Sess:
      workdir = "/app"
      instruction = "Test compaction cooldown."
      mcp_servers = []
      limits = {"exec_timeout_sec": 60}
      logs = []

      def time_left(self):
        return 1800.0

      async def log(self, text):
        self.logs.append(text)

      async def usage(self, *a):
        pass

      async def exec(self, command, timeout_sec=120):
        return {"exit_code": 1, "output": ""}

    session = _Sess()
    agent = harness.Agent(session)
    agent.messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "task"},
    ] + [
        {"role": "assistant", "content": f"step {i}"} if i % 2 == 0 else {"role": "user", "content": f"ok {i}"}
        for i in range(18)
    ]

    calls = 0

    class _Notes:
      def __init__(self, text, finish="stop"):
        self.text = text
        self.finish = finish
        self.usage = None

    async def empty_stream(messages, tool_choice="none", reserve=None, head=None):
      nonlocal calls
      calls += 1
      return _Notes("", "stop")

    agent.stream = empty_stream
    # First non-forced attempt calls the model once and sets cooldown.
    self.assertFalse(asyncio.run(agent.compact(force=False)))
    self.assertEqual(calls, 1)
    # Immediate second non-forced attempt skips the model call.
    self.assertFalse(asyncio.run(agent.compact(force=False)))
    self.assertEqual(calls, 1)
    # Forced compaction still bypasses cooldown; valid notes clears it.
    async def good_stream(messages, tool_choice="none", reserve=None, head=None):
      nonlocal calls
      calls += 1
      return _Notes("Summary ready.", "stop")

    agent.stream = good_stream
    self.assertTrue(asyncio.run(agent.compact(force=True)))
    self.assertEqual(calls, 2)
    self.assertEqual(agent._compact_skip_until_msgs, 0)


if __name__ == "__main__":
  unittest.main()
