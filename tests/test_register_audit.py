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


  def test_flags_unrecognized_and_empty_register_schemas(self):
    # Exact custom schema Gemini produced on the synthetic optimization run
    gemini_custom = json.dumps({
        "hard_constraints": [{"id": "HC-01", "expression": "Load >= 1000 N"}],
        "soft_objectives": [{"id": "SO-01", "direction": "minimize"}],
        "evaluations": [{"design": "Design C", "selected": "yes"}],
        "selected_design": "Design C",
    })
    summary, issues = audit_constraint_register_json(gemini_custom)
    self.assertIn("UNRECOGNIZED/EMPTY SCHEMA", summary)
    self.assertIn("hard_constraints", summary)
    self.assertEqual(len(issues), 1)
    self.assertIn("CONSTRAINT REGISTER ERROR", issues[0])

    # Empty array/object and scalar JSON must also be flagged, never silently ignored
    for payload in ("{}", "[]", '{"note": "ok"}', "42", '"text"'):
      s, err = audit_constraint_register_json(payload)
      self.assertIn("UNRECOGNIZED/EMPTY SCHEMA", s, payload)
      self.assertEqual(len(err), 1, payload)

    # Whitespace/empty text stays a silent no-op (file absent/empty handled separately)
    self.assertEqual(audit_constraint_register_json(""), ("", []))
    self.assertEqual(audit_constraint_register_json("   \n  "), ("", []))

  def test_system_prompt_formats_cleanly_with_register_and_read_file_rules(self):
    rendered = harness.SYSTEM.format(workdir="/work", mcp="", minutes=60)
    self.assertIn('[{"id":"H1"', rendered)
    self.assertIn("/tmp/veriforge_constraints.json", rendered)
    self.assertIn("scoped strictly to /work", rendered)
    self.assertIn("use `bash`", rendered)

  def test_independent_review_records_latency_and_reported_model(self):
    class _Sess:
      workdir = "/work"
      instruction = "Check deliverables."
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
          return {"exit_code": 0, "output": "", "timed_out": False}
        return {
            "exit_code": 0,
            "output": json.dumps({"files": [{"path": "/work/out.txt", "size": 10, "ext": ".txt"}], "misplaced": [], "issues": []}),
            "timed_out": False,
        }

      async def read_file(self, path):
        return b""

      async def write_file(self, *a, **k):
        return 0

    agent = harness.Agent(_Sess())

    class _Reply:
      text = json.dumps({"verdict": "PASS", "issues": []})
      finish = "stop"
      usage = None
      model = "test-reviewer-model"

    async def fake_stream(messages, tool_choice="none", reserve=None, head=None):
      await asyncio.sleep(0.01)
      return _Reply()

    agent.stream = fake_stream
    verdict, _ = asyncio.run(agent.run_independent_review("Summary"))
    self.assertEqual(verdict, "PASS")
    self.assertEqual(len(agent.call_latencies_ms), 1)
    self.assertGreater(agent.call_latencies_ms[0], 0.0)
    self.assertIn("test-reviewer-model", agent.reported_models)

  def test_independent_review_records_latency_on_error(self):
    class _Sess:
      workdir = "/work"
      instruction = "Check deliverables."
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
          return {"exit_code": 0, "output": "", "timed_out": False}
        return {
            "exit_code": 0,
            "output": json.dumps({"files": [{"path": "/work/out.txt", "size": 10, "ext": ".txt"}], "misplaced": [], "issues": []}),
            "timed_out": False,
        }

      async def read_file(self, path):
        return b""

      async def write_file(self, *a, **k):
        return 0

    agent = harness.Agent(_Sess())

    async def fail_stream(*a, **k):
      await asyncio.sleep(0.01)
      raise asyncio.TimeoutError("simulated timeout")

    agent.stream = fail_stream
    verdict, _ = asyncio.run(agent.run_independent_review("Summary"))
    self.assertEqual(verdict, "SKIPPED")
    self.assertEqual(len(agent.call_latencies_ms), 1)
    self.assertGreater(agent.call_latencies_ms[0], 0.0)

if __name__ == "__main__":
  unittest.main()
