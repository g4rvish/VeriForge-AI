"""Automated offline tests for scripts/playground.py (zero network / Ollama)."""

import json
from pathlib import Path
import sys
import tempfile
import types
import unittest


def _ensure_deps_stubbed() -> None:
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


_ensure_deps_stubbed()

from scripts import playground  # noqa: E402


class FakeUsage:
  def __init__(self, p=120, c=40, cached=20):
    self.prompt_tokens = p
    self.completion_tokens = c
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
          {"id": cid, "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}}
          for cid, c in self.calls.items()
      ]
    return msg


class FakeLocalSandbox:
  """Mimics DockerSandboxSession strictly inside a temp dir (no Docker needed)."""

  def __init__(self, workspace_dir, instruction, image, timeout_sec, stream_logs=False):
    self.workspace_dir = Path(workspace_dir).resolve()
    self.workdir = "/work"
    self.instruction = instruction
    self.mcp_servers = []
    self.limits = {"exec_timeout_sec": 60}
    self.final_message = ""
    self.tool_calls = []
    self.verification_events = []
    self.started = False
    self.stopped = False

  def start(self):
    self.started = True

  def stop(self):
    self.stopped = True

  def time_left(self):
    return 600.0

  async def log(self, text):
    low = text.lower()
    if low.startswith(("veriforge probe", "veriforge review", "veriforge bash loop")):
      self.verification_events.append(text)
    elif low.startswith(("bash ", "read_file ", "write_file ", "edit_file ")):
      self.tool_calls.append(text)

  async def usage(self, model, p, c, cached):
    pass

  async def exec(self, command, timeout_sec=120):
    if "PROBE_SCRIPT" in command or "DETERMINISTIC" in command or "MISPLACED" in command:
      return {"exit_code": 0, "output": json.dumps({"files": [{"path": "/work/memo.md", "size": 25, "ext": ".md"}], "misplaced": [], "issues": []}), "timed_out": False}
    return {"exit_code": 0, "output": "ok", "timed_out": False}

  async def read_file(self, path):
    rel = playground.resolve_sandbox_path("/work", path)[len("/work"):].lstrip("/")
    return (self.workspace_dir / rel).read_bytes()

  async def write_file(self, path, content, append=False):
    rel = playground.resolve_sandbox_path("/work", path)[len("/work"):].lstrip("/")
    dst = self.workspace_dir / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(content, encoding="utf-8")
    return dst.stat().st_size


class TestPlayground(unittest.TestCase):

  def test_hardened_docker_command(self):
    with tempfile.TemporaryDirectory() as tmp:
      cmd = playground.build_docker_run_cmd("test-ctr", Path(tmp), "python:3.12-slim", uid=1000, gid=1000)
      self.assertIn("--network", cmd)
      self.assertEqual(cmd[cmd.index("--network") + 1], "none")
      self.assertIn("--read-only", cmd)
      self.assertIn("--cap-drop", cmd)
      self.assertEqual(cmd[cmd.index("--cap-drop") + 1], "ALL")
      self.assertIn("no-new-privileges", cmd)
      self.assertIn(f"{Path(tmp).resolve()}:/work", cmd)

  def test_path_traversal_blocked(self):
    self.assertEqual(playground.resolve_sandbox_path("/work", "out/a.md"), "/work/out/a.md")
    with self.assertRaises(ValueError):
      playground.resolve_sandbox_path("/work", "../../etc/passwd")
    with self.assertRaises(ValueError):
      playground.resolve_sandbox_path("/work", "/etc/shadow")

  def test_separate_workspaces_and_safe_input_copy(self):
    with tempfile.TemporaryDirectory() as tmp:
      src = Path(tmp) / "loads.csv"
      src.write_text("Load,kN\nDead,50\n", encoding="utf-8")
      base = Path(tmp) / "runs"

      ws1 = playground.create_task_workspace(base, "First task", [src])
      ws2 = playground.create_task_workspace(base, "Second task", [src])
      self.assertNotEqual(ws1.task_dir, ws2.task_dir)
      self.assertEqual(ws1.copied_inputs, ["inputs/loads.csv"])
      # Original file remains untouched.
      self.assertEqual(src.read_text(encoding="utf-8"), "Load,kN\nDead,50\n")

  def test_end_to_end_run_task_with_repair_and_report(self):
    with tempfile.TemporaryDirectory() as tmp:
      base = Path(tmp) / "pg_runs"
      inp = Path(tmp) / "spec.md"
      inp.write_text("Span = 6 m, w = 12 kN/m", encoding="utf-8")

      created_sessions = []

      def factory(**kwargs):
        s = FakeLocalSandbox(**kwargs)
        created_sessions.append(s)
        return s

      scripted = [
          FakeReply(
              calls={"c1": {"id": "c1", "name": "write_file", "arguments": json.dumps({"path": "memo.md", "content": "M = wL^2/8 = 54 kN*m\n"})}},
              finish="tool_calls",
          ),
          FakeReply(text="Draft memo.md written."),
          # Independent reviewer catches missing unit/citation -> triggers 1 repair!
          FakeReply(text='{"verdict":"FAIL","issues":[{"severity":"high","description":"Cite spec.md"}]}'),
          FakeReply(text="Updated memo.md citing spec.md (M = 54 kN*m)."),
          FakeReply(text='{"verdict":"PASS","issues":[]}'),
      ]

      async def fake_stream(messages, tool_choice="auto", reserve=None, head=None):
        return scripted.pop(0)

      res = playground.run_task(
          prompt="Compute max bending moment",
          input_files=[inp],
          workspaces_dir=base,
          stream_logs=False,
          session_factory=factory,
          agent_stream_override=fake_stream,
          max_repair_rounds=2,
          enable_review=True,
      )
      self.assertTrue(created_sessions[0].started)
      self.assertTrue(created_sessions[0].stopped)
      self.assertIn("citing spec.md", res.final_answer)
      self.assertEqual(res.repair_rounds_used, 1)
      self.assertEqual(len(res.tool_calls), 1)
      self.assertTrue(any(f["path"] == "memo.md" and f["status"] == "created" for f in res.generated_files))
      self.assertTrue(any("veriforge review" in ev for ev in res.verification_events))
      summary_file = Path(res.task_dir) / "run_summary.json"
      self.assertTrue(summary_file.is_file())
      self.assertEqual(json.loads(summary_file.read_text(encoding="utf-8"))["repair_rounds_used"], 1)


if __name__ == "__main__":
  unittest.main()
