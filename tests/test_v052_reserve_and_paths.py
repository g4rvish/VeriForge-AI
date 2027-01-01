"""Regression tests for v0.5.2 adaptive repair+reverify and baseline-safe filename hints."""

from __future__ import annotations

import asyncio
import json
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
  sys.path.insert(0, str(REPO))


def _stubs() -> None:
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
from veriforge.verification.file_probe import (  # noqa: E402
    PROBE_SCRIPT,
    check_required_filenames,
    parse_probe_output,
)


class _FakeSess:
  def __init__(self, workdir: str = "/filesystem"):
    self.workdir = workdir
    self.instruction = "Deliver final report."
    self.mcp_servers = []
    self.final_message = "Initial draft"
    self.logs: list[str] = []

  def time_left(self) -> float:
    return 600.0

  async def log(self, m: str) -> None:
    self.logs.append(m)

  async def usage(self, *a, **k) -> None:
    pass

  async def exec(self, cmd: str, timeout_sec: int = 30) -> dict:
    return {"exit_code": 0, "output": "{}"}


class TestV052ReserveAndPaths(unittest.TestCase):

  def test_full_cycle_reserve_review_repair_reverify_pass(self):
    sess = _FakeSess()
    agent = harness.Agent(sess)
    agent.budget.limits.max_llm_calls = 40
    # Simulate 15 worker calls used -> hits worker_cap (40 - 25 = 15)
    for _ in range(15):
      agent.budget.record_attempt(role="worker")

    events: list[str] = []

    async def fake_review(summary: str):
      events.append("review_initial" if len(events) == 0 else "review_post_repair")
      if len(events) == 1:
        agent.last_verification_verdict = "FAIL"
        agent.last_verification_details = "Missing exact file"
        agent.repair_pending_verification = False
        return ("FAIL", "Fix missing deliverable filename.")
      agent.last_verification_verdict = "PASS"
      agent.last_verification_details = ""
      agent.repair_pending_verification = False
      return ("PASS", "")

    async def fake_stream(messages, tool_choice, reserve, head=None):
      events.append("worker_repair")
      r = harness.Reply()
      r.text = "Copied revised deliverable to exact path and re-verified."
      r.finish = "stop"
      return r

    agent.run_independent_review = fake_review
    agent.stream = fake_stream

    old_res, old_rev, old_max = (
        harness.VERIFORGE_REVIEW_RESERVE_CALLS,
        harness.VERIFORGE_ENABLE_REVIEW,
        harness.VERIFORGE_MAX_REPAIR_ROUNDS,
    )
    harness.VERIFORGE_REVIEW_RESERVE_CALLS = 25
    harness.VERIFORGE_ENABLE_REVIEW = True
    harness.VERIFORGE_MAX_REPAIR_ROUNDS = 2
    try:
      out = asyncio.run(agent.run())
    finally:
      harness.VERIFORGE_REVIEW_RESERVE_CALLS = old_res
      harness.VERIFORGE_ENABLE_REVIEW = old_rev
      harness.VERIFORGE_MAX_REPAIR_ROUNDS = old_max

    self.assertEqual(events, ["review_initial", "worker_repair", "review_post_repair"])
    self.assertIn("Copied revised deliverable", out)
    self.assertNotIn("UNVERIFIED", out)
    self.assertLessEqual(agent.budget.api_attempts, 40)

  def test_reserve_repair_ceiling_forces_final_review_and_blocks_false_pass(self):
    sess = _FakeSess()
    agent = harness.Agent(sess)
    agent.budget.limits.max_llm_calls = 40
    for _ in range(15):
      agent.budget.record_attempt(role="worker")

    reviews = {"n": 0}

    async def fake_review(summary: str):
      reviews["n"] += 1
      agent.last_verification_verdict = "FAIL"
      agent.last_verification_details = "Still failing"
      agent.repair_pending_verification = False
      return ("FAIL", "Still failing required check.")

    async def fake_stream(messages, tool_choice, reserve, head=None):
      # Simulate consuming reserve down to max_calls - 2 during repair loop
      while agent.budget.api_attempts < 38:
        agent.budget.record_attempt(role="worker")
      r = harness.Reply()
      r.finish = "tool_calls"
      r.calls = {0: {
          "id": "c1",
          "name": "bash",
          "arguments": json.dumps({"command": "echo hi"}),
          "extra": {},
          "function_extra": {},
      }}
      return r

    agent.run_independent_review = fake_review
    agent.stream = fake_stream

    old_res, old_rev, old_max = (
        harness.VERIFORGE_REVIEW_RESERVE_CALLS,
        harness.VERIFORGE_ENABLE_REVIEW,
        harness.VERIFORGE_MAX_REPAIR_ROUNDS,
    )
    harness.VERIFORGE_REVIEW_RESERVE_CALLS = 25
    harness.VERIFORGE_ENABLE_REVIEW = True
    harness.VERIFORGE_MAX_REPAIR_ROUNDS = 2
    try:
      out = asyncio.run(agent.run())
    finally:
      harness.VERIFORGE_REVIEW_RESERVE_CALLS = old_res
      harness.VERIFORGE_ENABLE_REVIEW = old_rev
      harness.VERIFORGE_MAX_REPAIR_ROUNDS = old_max

    self.assertEqual(reviews["n"], 2)
    self.assertIn("UNVERIFIED / NOT PASSED", out)

  def test_parse_probe_output_preserves_workdir(self):
    raw = json.dumps({
        "workdir": "/filesystem",
        "files": [{"path": "/filesystem/a.txt", "size": 10}],
        "misplaced": [],
        "issues": [],
        "warnings": [],
        "validators": {},
    })
    parsed = parse_probe_output(raw)
    self.assertEqual(parsed["workdir"], "/filesystem")

  def test_unchanged_input_template_never_suggested_for_cp(self):
    with tempfile.TemporaryDirectory() as td:
      wd = pathlib.Path(td)
      # Unchanged input template (does NOT contain _v1 in name!)
      tmpl = wd / "Project_Report_Draft.docx"
      tmpl.write_bytes(b"unchanged template content bytes 123456")
      proc = subprocess.run(
          [sys.executable, "-c", PROBE_SCRIPT, str(wd)],
          capture_output=True, text=True, check=True,
      )
      probe = parse_probe_output(proc.stdout)
      baseline = {probe["files"][0]["path"]: probe["files"][0]["sha256"]}
      issues = check_required_filenames(
          ["Project_Report_Final.docx"],
          probe,
          fallback_workdir=str(wd),
          baseline_hashes=baseline,
      )
      self.assertEqual(len(issues), 1)
      self.assertNotIn("EXACT FIX: run `cp", issues[0])
      self.assertIn("DO NOT copy unchanged input templates", issues[0])
      self.assertIn(f'"{wd}/Project_Report_Final.docx"', issues[0])

  def test_revised_or_new_near_miss_suggests_full_abs_cp(self):
    with tempfile.TemporaryDirectory() as td:
      wd = pathlib.Path(td)
      tmpl = wd / "Project_Report_Draft.docx"
      tmpl.write_bytes(b"modified revised content bytes 999999")
      proc = subprocess.run(
          [sys.executable, "-c", PROBE_SCRIPT, str(wd)],
          capture_output=True, text=True, check=True,
      )
      probe = parse_probe_output(proc.stdout)
      # Baseline had a DIFFERENT hash (file was genuinely revised!)
      baseline = {probe["files"][0]["path"]: "0000000000000000"}
      issues = check_required_filenames(
          ["Project_Report_Final.docx"],
          probe,
          fallback_workdir=str(wd),
          baseline_hashes=baseline,
      )
      self.assertEqual(len(issues), 1)
      self.assertIn(f'cp "{tmpl}" "{wd}/Project_Report_Final.docx"', issues[0])


if __name__ == "__main__":
  unittest.main()
