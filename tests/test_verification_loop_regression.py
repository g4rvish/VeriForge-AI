"""Regression tests ensuring post-repair verification ALWAYS executes.

Covers the exact bug discovered in the playground:
- Reviewer returns FAIL -> repair runs -> with VERIFORGE_MAX_REPAIR_ROUNDS=1,
  the old loop skipped post-repair checks and returned the worker's unverified
  "all constraints satisfied" text as if it had passed.
"""

import asyncio
import json
import sys
import types
import unittest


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


class FakeUsage:
  def __init__(self, p=100, c=40):
    self.prompt_tokens = p
    self.completion_tokens = c
    self.prompt_tokens_details = types.SimpleNamespace(cached_tokens=0)


class FakeReply:
  def __init__(self, text="", calls=None, finish="stop"):
    self.text = text
    self.calls = calls or {}
    self.finish = finish
    self.usage = FakeUsage()

  def message(self):
    msg = {"role": "assistant", "content": self.text or None}
    if self.calls:
      msg["tool_calls"] = [
          {"id": cid, "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
          for cid, c in self.calls.items()
      ]
    return msg


class FakeSession:
  def __init__(self):
    self.workdir = "/work"
    self.instruction = "Design beam and satisfy shear + bending constraints."
    self.mcp_servers = []
    self.limits = {"exec_timeout_sec": 60}
    self.final_message = ""
    self.logs = []
    self.probe_calls = 0

  def time_left(self):
    return 1800.0

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, p, c, cached):
    pass

  async def exec(self, command, timeout_sec=120):
    if "PROBE_SCRIPT" in command or "MISPLACED" in command or "INVALID BINARY" in command:
      self.probe_calls += 1
      return {
          "exit_code": 0,
          "output": json.dumps({"files": [{"path": "/work/memo.md", "size": 50, "ext": ".md"}], "misplaced": [], "issues": []}),
          "timed_out": False,
      }
    return {"exit_code": 0, "output": "ok", "timed_out": False}

  async def read_file(self, path):
    return b"ok"

  async def write_file(self, path, content, append=False):
    return len(content.encode("utf-8"))


class TestVerificationLoopRegression(unittest.TestCase):

  def setUp(self):
    self._orig_enable = harness.VERIFORGE_ENABLE_REVIEW
    self._orig_max = harness.VERIFORGE_MAX_REPAIR_ROUNDS
    harness.VERIFORGE_ENABLE_REVIEW = True
    harness.VERIFORGE_MAX_REPAIR_ROUNDS = 1  # exact playground config that hit the bug!

  def tearDown(self):
    harness.VERIFORGE_ENABLE_REVIEW = self._orig_enable
    harness.VERIFORGE_MAX_REPAIR_ROUNDS = self._orig_max

  def test_post_repair_verification_runs_and_blocks_false_pass(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    review_calls = 0

    scripted = [
        # 1. Worker submits draft falsely claiming all constraints satisfied.
        FakeReply(text="All constraints are satisfied."),
        # 2. Initial reviewer returns FAIL.
        FakeReply(text='{"verdict":"FAIL","issues":[{"severity":"high","description":"Missing shear check"}]}'),
        # 3. Worker finishes repair and AGAIN claims all constraints satisfied.
        FakeReply(text="Repaired! All constraints are satisfied."),
        # 4. Post-repair reviewer MUST run and catches remaining failure!
        FakeReply(text='{"verdict":"FAIL","issues":[{"severity":"critical","description":"Shear check still missing"}]}'),
    ]

    async def fake_stream(messages, tool_choice="auto", reserve=None, head=None):
      nonlocal review_calls
      if messages[0]["content"] == harness.REVIEWER_SYSTEM:
        review_calls += 1
      return scripted.pop(0)

    agent.stream = fake_stream
    final = asyncio.run(agent.run())

    self.assertEqual(agent.repair_rounds_used, 1)
    self.assertEqual(sess.probe_calls, 2, "Deterministic file probe MUST run again after repair")
    self.assertEqual(review_calls, 2, "Independent reviewer MUST run again after repair")
    self.assertTrue(any("phase=post_repair" in l and "veriforge probe" in l for l in sess.logs))
    self.assertTrue(any("phase=post_repair" in l and "veriforge review" in l for l in sess.logs))
    self.assertIn("UNVERIFIED / NOT PASSED — verdict=FAIL", final)
    self.assertIn("Shear check still missing", final)
    self.assertFalse(agent.repair_pending_verification)

  def test_post_repair_verification_passes_cleanly_when_fixed(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    review_calls = 0

    scripted = [
        FakeReply(text="Initial draft."),
        FakeReply(text='{"verdict":"FAIL","issues":[{"severity":"high","description":"Add citation"}]}'),
        FakeReply(text="Updated draft with citation."),
        FakeReply(text='{"verdict":"PASS","issues":[]}'),
    ]

    async def fake_stream(messages, tool_choice="auto", reserve=None, head=None):
      nonlocal review_calls
      if messages[0]["content"] == harness.REVIEWER_SYSTEM:
        review_calls += 1
      return scripted.pop(0)

    agent.stream = fake_stream
    final = asyncio.run(agent.run())

    self.assertEqual(sess.probe_calls, 2)
    self.assertEqual(review_calls, 2)
    self.assertEqual(agent.last_verification_verdict, "PASS")
    self.assertNotIn("UNVERIFIED / NOT PASSED", final)
    self.assertEqual(final, "Updated draft with citation.")

  def test_unparseable_reviewer_never_passes(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    scripted = [
        FakeReply(text="All constraints satisfied."),
        FakeReply(text="hmm seems mostly fine maybe"),
    ]

    async def fake_stream(messages, tool_choice="auto", reserve=None, head=None):
      return scripted.pop(0)

    agent.stream = fake_stream
    final = asyncio.run(agent.run())

    self.assertEqual(agent.last_verification_verdict, "UNPARSEABLE")
    self.assertIn("UNVERIFIED / NOT PASSED — verdict=UNPARSEABLE", final)

  def test_budget_exit_after_repair_marks_unverified(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    agent.budget.limits.max_llm_calls = 2

    scripted = [
        FakeReply(text="Draft 1 claiming PASS."),
        FakeReply(text='{"verdict":"FAIL","issues":[{"severity":"high","description":"Bad unit"}]}'),
        FakeReply(text="Stopped before post-repair check."),
    ]

    async def fake_stream(messages, tool_choice="auto", reserve=None, head=None):
      return scripted.pop(0)

    agent.stream = fake_stream
    final = asyncio.run(agent.run())

    self.assertTrue(agent.repair_pending_verification)
    self.assertIn("UNVERIFIED / NOT PASSED — verdict=SKIPPED", final)


if __name__ == "__main__":
  unittest.main()
