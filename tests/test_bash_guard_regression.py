"""Regression tests for BashRepeatGuard bug discovered in 463s playground trace.

Covers:
1. Failed mutating commands (e.g. mkdir -p /work && python3 -c ...) do NOT reset the guard.
2. Ineffective exit-0 mutating commands (no workspace change) do NOT reset the guard.
3. Slightly varied repeated failing complex `python3 -c` commands ARE blocked and
   redirected to `write_file`.
4. Effective workspace changes (write_file / edit_file / bash changing files) DO reset it.
5. End-to-end Agent.bash() blocks the exact 11-call loop pattern quickly and marks
   failed commands unmistakably with STATUS: FAILED.
"""

import asyncio
import json
import sys
import types
import unittest


def _ensure_stubs() -> None:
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


_ensure_stubs()

import harness  # noqa: E402
from veriforge.repair.budget import BashRepeatGuard, is_complex_inline_python  # noqa: E402


class TestBashGuardRegression(unittest.TestCase):

  def test_failed_and_ineffective_mutating_commands_never_reset(self):
    g = BashRepeatGuard(max_repeats=2, max_failed_similar=2)
    cmd = "mkdir -p /work && echo nope"
    self.assertIsNone(g.check_before_run(cmd))
    g.record_outcome(cmd, exit_code=1, output="Permission denied", workspace_changed=False)
    # Ineffective exit=0 (no file changed) also must NOT reset.
    self.assertIsNone(g.check_before_run(cmd))
    g.record_outcome(cmd, exit_code=0, output="", workspace_changed=False)
    # 3rd identical attempt MUST be blocked!
    msg = g.check_before_run(cmd)
    self.assertIsNotNone(msg)
    self.assertIn("loop guard", msg)
    self.assertEqual(g.blocked, 1)

  def test_varied_failed_complex_python_c_blocked_and_redirects_to_write_file(self):
    g = BashRepeatGuard(max_repeats=2, max_failed_similar=2)
    cmd1 = 'mkdir -p /work && python3 -c """\nvalid = [{\'name\': \'C\', \'cost\': 9500}]\nprint(valid)\n"""'
    cmd2 = 'mkdir -p /work && python3 -c """\nvalid = [{\'name\': \'A\', \'cost\': 8000}, {\'name\': \'C\', \'cost\': 9500}]\nprint(valid)\n"""'
    cmd3 = 'mkdir -p /work && python3 -c """\nprint(12345)\n' + ("x = 1\n" * 40) + '"""'

    self.assertTrue(is_complex_inline_python(cmd1))
    self.assertIsNone(g.check_before_run(cmd1))
    tip1 = g.record_outcome(cmd1, exit_code=1, output="SyntaxError: invalid syntax")
    self.assertIn("write_file", tip1)

    self.assertIsNone(g.check_before_run(cmd2))
    g.record_outcome(cmd2, exit_code=1, output="SyntaxError: unexpected EOF")

    # 3rd attempt has different code inside, MUST still be blocked!
    blocked = g.check_before_run(cmd3)
    self.assertIsNotNone(blocked)
    self.assertIn("write_file", blocked)
    self.assertEqual(g.blocked, 1)

  def test_effective_workspace_change_resets_guard(self):
    g = BashRepeatGuard(max_repeats=2, max_failed_similar=2)
    cmd = "mkdir -p /work && python3 solve.py"
    self.assertIsNone(g.check_before_run(cmd))
    g.record_outcome(cmd, exit_code=1, output="NameError", workspace_changed=False)
    self.assertIsNone(g.check_before_run(cmd))
    g.record_outcome(cmd, exit_code=0, output="created report.csv", workspace_changed=True)
    # After real workspace change, guard is reset cleanly.
    self.assertIsNone(g.check_before_run(cmd))
    self.assertEqual(g.blocked, 0)

  def test_agent_bash_blocks_11_call_inline_python_loop(self):
    class _Sess:
      workdir = "/work"
      instruction = "Run optimization and write report.csv"
      mcp_servers = []
      limits = {"exec_timeout_sec": 60}
      final_message = ""
      logs = []
      exec_calls = 0

      def time_left(self):
        return 600.0

      async def log(self, text):
        self.logs.append(text)

      async def usage(self, *a):
        pass

      async def exec(self, command, timeout_sec=120):
        if "os.stat(p)" in command:
          # Constant fingerprint (no real file created!).
          return {"exit_code": 0, "output": "deadbeef00001111\n", "timed_out": False}
        self.exec_calls += 1
        return {"exit_code": 1, "output": "bash: line 1: syntax error", "timed_out": False}

      async def read_file(self, path):
        return b""

      async def write_file(self, path, content, append=False):
        return len(content.encode("utf-8"))

    sess = _Sess()
    agent = harness.Agent(sess)
    responses = []
    for i in range(6):
      cmd = (
          f'mkdir -p /work && python3 -c """\n'
          f'data = [{i}, {i+1}]\n'
          + ("pass\n" * 35)
          + '"""'
      )
      responses.append(asyncio.run(agent.bash(cmd)))

    # Must stop calling the container after only 2 failed attempts!
    self.assertEqual(sess.exec_calls, 2)
    self.assertEqual(agent.bash_guard.blocked, 4)
    self.assertIn("STATUS: FAILED", responses[0])
    self.assertIn("write_file", responses[0])
    self.assertIn("loop guard", responses[2])


if __name__ == "__main__":
  unittest.main()
