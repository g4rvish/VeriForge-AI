"""Tests adaptive verification reserve prevents starving the reviewer."""

import asyncio
import pathlib
import sys
import types
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
  sys.path.insert(0, str(REPO))

def _stubs():
  try:
    import openai  # noqa: F401
  except ImportError:
    m = types.ModuleType("openai")
    for n in ("OpenAIError", "APIError", "APIConnectionError", "RateLimitError", "APIStatusError", "BadRequestError"):
      setattr(m, n, type(n, (Exception,), {}))
    m.AsyncOpenAI = type("AsyncOpenAI", (), {"__init__": lambda *a, **k: None})
    sys.modules["openai"] = m
  try:
    import websockets.asyncio.server  # noqa: F401
  except ImportError:
    p = types.ModuleType("websockets"); p.__path__ = []
    a = types.ModuleType("websockets.asyncio"); a.__path__ = []
    s = types.ModuleType("websockets.asyncio.server"); s.serve = None
    e = types.ModuleType("websockets.exceptions"); e.ConnectionClosed = Exception
    sys.modules["websockets"] = p
    sys.modules["websockets.asyncio"] = a
    sys.modules["websockets.asyncio.server"] = s
    sys.modules["websockets.exceptions"] = e

_stubs()
import harness  # noqa: E402


class _Sess:
  workdir = "/tmp"
  instruction = "Evaluate all requirements."
  mcp_servers = []
  final_message = "Draft summary"
  def __init__(self): self.logs = []
  def time_left(self): return 600.0
  async def log(self, m): self.logs.append(m)
  async def usage(self, *a, **k): pass
  async def exec(self, *a, **k): return {"exit_code": 0, "output": ""}


class TestAdaptiveReserve(unittest.TestCase):
  def test_reserve_invokes_review_before_budget_exhausted(self):
    sess = _Sess()
    agent = harness.Agent(sess)
    agent.budget.limits.max_llm_calls = 40
    # Simulate 15 worker calls used -> hits 40 - 25 = 15 worker_cap
    for _ in range(15):
      agent.budget.record_attempt(role="worker")

    called = {"review": False}
    async def fake_review(summary):
      called["review"] = True
      return ("FAIL", "Missing citations")
    agent.run_independent_review = fake_review
    async def fake_stream(msgs, tc, res, head=None):
      r = harness.Reply()
      r.text = 'Repaired summary'
      r.finish = 'stop'
      return r
    agent.stream = fake_stream

    old_res, old_rev = harness.VERIFORGE_REVIEW_RESERVE_CALLS, harness.VERIFORGE_ENABLE_REVIEW
    harness.VERIFORGE_REVIEW_RESERVE_CALLS = 25
    harness.VERIFORGE_ENABLE_REVIEW = True
    try:
      out = asyncio.run(agent.run())
    finally:
      harness.VERIFORGE_REVIEW_RESERVE_CALLS = old_res
      harness.VERIFORGE_ENABLE_REVIEW = old_rev

    self.assertTrue(called["review"])
    self.assertIn("UNVERIFIED", out)
    self.assertTrue(any("adaptive reserve" in ln for ln in sess.logs))


if __name__ == "__main__":
  unittest.main()
