"""Offline end-to-end integration tests for harness.py + veriforge hooks.

Runs the real `Agent` class from `harness.py` using a fake Session and scripted
LLM stream replies (zero network, zero paid API calls). Stubs `openai` only if
not installed in the host test Python.
"""

import asyncio
import sys
import types
import unittest


def _ensure_openai_stub() -> None:
  try:
    import openai  # noqa: F401
    return
  except ImportError:
    pass
  mod = types.ModuleType("openai")

  class OpenAIError(Exception):
    pass

  class APIError(OpenAIError):
    pass

  class APIConnectionError(OpenAIError):
    pass

  class RateLimitError(APIError):
    pass

  class APIStatusError(APIError):
    pass

  class BadRequestError(APIError):
    pass

  class AsyncOpenAI:
    def __init__(self, *args, **kwargs):
      pass

  mod.OpenAIError = OpenAIError
  mod.APIError = APIError
  mod.APIConnectionError = APIConnectionError
  mod.RateLimitError = RateLimitError
  mod.APIStatusError = APIStatusError
  mod.BadRequestError = BadRequestError
  mod.AsyncOpenAI = AsyncOpenAI
  sys.modules["openai"] = mod


def _ensure_websockets_stub() -> None:
  try:
    import websockets.asyncio.server  # noqa: F401
    return
  except ImportError:
    pass
  pkg = types.ModuleType("websockets")
  pkg.__path__ = []
  aio_mod = types.ModuleType("websockets.asyncio")
  aio_mod.__path__ = []
  srv_mod = types.ModuleType("websockets.asyncio.server")
  srv_mod.serve = None
  exc_mod = types.ModuleType("websockets.exceptions")
  exc_mod.ConnectionClosed = Exception
  sys.modules["websockets"] = pkg
  sys.modules["websockets.asyncio"] = aio_mod
  sys.modules["websockets.asyncio.server"] = srv_mod
  sys.modules["websockets.exceptions"] = exc_mod


_ensure_openai_stub()
_ensure_websockets_stub()

import harness  # noqa: E402


class FakeUsage:
  def __init__(self, prompt_tokens=100, completion_tokens=50, cached=0):
    self.prompt_tokens = prompt_tokens
    self.completion_tokens = completion_tokens
    self.prompt_tokens_details = types.SimpleNamespace(cached_tokens=cached)


class FakeReply:
  def __init__(self, text="", calls=None, finish="stop", usage=None):
    self.text = text
    self.calls = calls or {}
    self.finish = finish
    self.usage = usage or FakeUsage()

  def message(self):
    msg = {"role": "assistant", "content": self.text or None}
    if self.calls:
      msg["tool_calls"] = [
          {
              "id": cid,
              "type": "function",
              "function": {"name": c["name"], "arguments": c["arguments"]},
          }
          for cid, c in self.calls.items()
      ]
    return msg


class FakeSession:
  def __init__(self, instruction="Design beam and deliver memo.md"):
    self.workdir = "/work"
    self.instruction = instruction
    self.mcp_servers = []
    self.limits = {"exec_timeout_sec": 60}
    self.final_message = ""
    self.files = {"/work/spec.md": b"Load w = 10 kN/m. " * 60}
    self.logs = []
    self.usage_events = []

  def time_left(self):
    return 1800.0

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, p, c, cached):
    self.usage_events.append((model, p, c, cached))

  async def read_file(self, path):
    if path not in self.files:
      raise FileNotFoundError(path)
    return self.files[path]

  async def write_file(self, path, content, append=False):
    raw = content.encode("utf-8")
    self.files[path] = (self.files.get(path, b"") + raw) if append else raw
    return len(self.files[path])

  async def exec(self, command, timeout_sec=120):
    return {"exit_code": 0, "output": "ok", "timed_out": False}


class TestServeIntegration(unittest.TestCase):

  def test_read_cache_dedup_and_invalidation(self):
    sess = FakeSession()
    agent = harness.Agent(sess)

    first = asyncio.run(agent.read_file("spec.md"))
    self.assertIn("Load w = 10 kN/m.", first)

    second = asyncio.run(agent.read_file("spec.md"))
    self.assertIn("VeriForge cache", second)
    self.assertEqual(agent.read_cache.hits, 1)

    asyncio.run(agent.write_file("spec.md", "Updated spec. " * 60))
    third = asyncio.run(agent.read_file("spec.md"))
    self.assertIn("Updated spec.", third)

  def test_independent_review_triggers_repair_without_leaking_worker_thoughts(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    seen_calls = []

    scripted = [
        # 1. Worker submits incomplete draft.
        FakeReply(text="Draft memo ready without shear check."),
        # 2. Fresh-context reviewer catches missing shear check -> FAIL.
        FakeReply(
            text='{"verdict":"FAIL","issues":[{"severity":"high","description":"Shear check missing","fix_hint":"Verify V <= phi Vn"}]}'
        ),
        # 3. Worker fixes and submits updated summary.
        FakeReply(text="Updated memo.md with verified bending and shear checks."),
        # 4. Second fresh-context reviewer -> PASS.
        FakeReply(text='{"verdict":"PASS","issues":[]}'),
    ]

    async def fake_stream(messages, tool_choice="auto", reserve=None, head=None):
      seen_calls.append(list(messages))
      return scripted.pop(0)

    agent.stream = fake_stream
    orig_enable = harness.VERIFORGE_ENABLE_REVIEW
    orig_max = harness.VERIFORGE_MAX_REPAIR_ROUNDS
    harness.VERIFORGE_ENABLE_REVIEW = True
    harness.VERIFORGE_MAX_REPAIR_ROUNDS = 2
    try:
      result = asyncio.run(agent.run())
    finally:
      harness.VERIFORGE_ENABLE_REVIEW = orig_enable
      harness.VERIFORGE_MAX_REPAIR_ROUNDS = orig_max

    self.assertIn("bending and shear checks", result)
    self.assertEqual(agent.repair_rounds_used, 1)
    # Reviewer call (#2) must contain ONLY system + user (fresh context!).
    self.assertEqual(len(seen_calls[1]), 2)
    self.assertIn("independent senior engineering QA reviewer", seen_calls[1][0]["content"])
    self.assertEqual(agent.budget.llm_calls, 4)

  def test_budget_limit_stops_loop_cleanly(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    agent.budget.limits.max_llm_calls = 1

    calls = 0

    async def fake_stream(messages, tool_choice="auto", reserve=None, head=None):
      nonlocal calls
      calls += 1
      if calls == 1:
        return FakeReply(
            calls={
                "c1": {
                    "id": "c1",
                    "name": "bash",
                    "arguments": '{"command": "echo step1"}',
                }
            },
            finish="tool_calls",
            usage=FakeUsage(100, 20),
        )
      return FakeReply(text="Stopped cleanly at budget cap.", usage=FakeUsage(100, 20))

    agent.stream = fake_stream
    out = asyncio.run(agent.run())
    self.assertIn("Stopped cleanly", out)
    self.assertTrue(any("budget stop" in log for log in sess.logs))


  def test_drop_effort_handles_non_thinking_ollama_models(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    self.assertTrue(agent.effort)
    self.assertTrue(
        agent.drop_effort(
            'Error code: 400 - {"error": {"message": \'"qwen2.5:3b" does not support thinking\'}}'
        )
    )
    self.assertEqual(agent.effort, {})
    self.assertFalse(agent.drop_effort("does not support thinking"))

  def test_missing_file_returns_error_instead_of_crashing_loop(self):
    sess = FakeSession()
    agent = harness.Agent(sess)
    edit_out = asyncio.run(
        agent.run_tool("edit_file", {"path": "missing.md", "old_text": "a", "new_text": "b"})
    )
    self.assertIn("does not exist", edit_out)
    self.assertIn("write_file", edit_out)
    read_out = asyncio.run(agent.run_tool("read_file", {"path": "missing.md"}))
    self.assertIn("FileNotFoundError", read_out)

  def test_pace_llm_call_respects_min_interval_and_disabled_default(self):
    import time
    sess = FakeSession()
    agent = harness.Agent(sess)
    orig = harness.MIN_CALL_INTERVAL_SEC
    try:
      harness.MIN_CALL_INTERVAL_SEC = 0.0
      asyncio.run(agent._pace_llm_call())
      harness.MIN_CALL_INTERVAL_SEC = 0.05
      t0 = time.monotonic()
      asyncio.run(agent._pace_llm_call())
      asyncio.run(agent._pace_llm_call())
      self.assertGreaterEqual(time.monotonic() - t0, 0.04)
    finally:
      harness.MIN_CALL_INTERVAL_SEC = orig

  def test_serve_entrypoint_exports_harness(self):
    import serve  # noqa: E402
    self.assertIs(serve.Agent, harness.Agent)
    self.assertIs(serve.solve, harness.solve)
    self.assertTrue(callable(serve.main))

if __name__ == "__main__":
  unittest.main()
