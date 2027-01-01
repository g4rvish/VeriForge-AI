"""Regression tests for generic v0.5 engineering guardrails (Phase 1)."""

from __future__ import annotations

import asyncio
import json
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, patch
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
  sys.path.insert(0, str(REPO))


def _ensure_stubs() -> None:
  try:
    import openai  # noqa: F401
  except ImportError:
    mod = types.ModuleType("openai")
    class _APIStatusError(Exception):
      def __init__(self, msg="", status_code=429):
        super().__init__(msg)
        self.status_code = status_code
    mod.OpenAIError = Exception
    mod.APIError = Exception
    mod.APIConnectionError = Exception
    mod.APIStatusError = _APIStatusError
    mod.RateLimitError = type("RateLimitError", (_APIStatusError,), {})
    mod.BadRequestError = type("BadRequestError", (_APIStatusError,), {})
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
import openai  # noqa: E402
import harness  # noqa: E402
from veriforge.repair.budget import (
    BudgetLimits,
    BudgetTracker,
    ProgressStallTracker,
    is_daily_quota_error,
)
from veriforge.verification.file_probe import (
    PROBE_SCRIPT,
    format_probe_summary,
    parse_probe_output,
)


def _run_probe(workdir: pathlib.Path) -> dict:
  proc = subprocess.run(
      [sys.executable, "-c", PROBE_SCRIPT, str(workdir)],
      capture_output=True,
      text=True,
      check=True,
  )
  return parse_probe_output(proc.stdout)


class _DummySession:
  def __init__(self, workdir: str = "/tmp", instruction: str = "Complete the task."):
    self.workdir = workdir
    self.instruction = instruction
    self.mcp_servers = []
    self.final_message = ""
    self.logs: list[str] = []
    self.usages: list[tuple] = []

  def time_left(self) -> float:
    return 600.0

  async def log(self, msg: str) -> None:
    self.logs.append(msg)

  async def usage(self, model: str, inp: int, out: int, cache: int = 0) -> None:
    self.usages.append((model, inp, out, cache))

  async def exec(self, cmd: str, timeout_sec: int = 30) -> dict:
    return {"exit_code": 0, "output": ""}


class TestDailyQuotaStallAndBudget(unittest.TestCase):

  def test_detects_daily_quota_429_variants(self):
    self.assertTrue(is_daily_quota_error(
        "GenerateRequestsPerDayPerProjectPerModel-FreeTier limit exceeded"
    ))
    self.assertTrue(is_daily_quota_error(
        "Generate content requests per day limit exceeded on Free Tier."
    ))
    self.assertFalse(is_daily_quota_error("Rate limit exceeded: retry in 4s (RPM)"))
    self.assertFalse(is_daily_quota_error("Service temporarily unavailable (503)"))

  def test_daily_quota_429_fails_fast_without_backoff_sleep(self):
    agent = harness.Agent(_DummySession())
    try:
      import httpx  # real openai/httpx environment (e.g., Docker)
      req = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
      resp = httpx.Response(429, request=req)
      err = openai.RateLimitError(
          "Generate content requests per day limit exceeded on Free Tier.",
          response=resp,
          body={"error": {"code": 429}},
      )
    except ImportError:
      base_cls = (
          openai.RateLimitError
          if issubclass(openai.RateLimitError, openai.APIStatusError)
          else openai.APIStatusError
      )
      err = base_cls(
          "Generate content requests per day limit exceeded on Free Tier."
      )
      err.status_code = 429

    async def boom(*args, **kwargs):
      raise err

    agent.stream = boom
    with patch("harness.asyncio.sleep", new_callable=AsyncMock) as sleep_mock:
      with self.assertRaises(type(err)):
        asyncio.run(agent.complete())
      sleep_mock.assert_not_called()
    self.assertEqual(agent.budget.api_attempts, 1)
    self.assertEqual(agent.budget.worker_calls, 1)
    self.assertTrue(any("daily quota exhausted" in ln for ln in agent.session.logs))

  def test_budget_counts_worker_reviewer_compaction_and_retries(self):
    bt = BudgetTracker(BudgetLimits(max_llm_calls=4))
    bt.record_attempt(role="worker", is_retry=False)
    bt.record_attempt(role="worker", is_retry=True)
    bt.record_attempt(role="compaction", is_retry=False)
    self.assertIsNone(bt.check_limit())
    bt.record_attempt(role="reviewer", is_retry=False)
    stop = bt.check_limit()
    self.assertIsNotNone(stop)
    self.assertIn("worker=2", stop)
    self.assertIn("reviewer=1", stop)
    self.assertIn("compaction=1", stop)
    self.assertIn("retries=1", stop)

  def test_stall_guard_allows_legitimate_unique_readonly_analysis(self):
    st = ProgressStallTracker(max_stall_turns=3)
    for i in range(40):
      self.assertIsNone(
          st.record_turn(
              "same_fp",
              mutated=False,
              tool_names=("read_file",),
              action_sigs=(f"read_file:doc_{i}.pdf",),
          )
      )
    self.assertEqual(st.stalled_turns, 0)

  def test_stall_guard_trips_on_repeated_non_progressing_turns(self):
    st = ProgressStallTracker(max_stall_turns=3)
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",), action_sigs=("bash:ls",)))
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",), action_sigs=("bash:ls",)))
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",), action_sigs=("bash:ls",)))
    stop = st.record_turn("fp1", tool_names=("bash",), action_sigs=("bash:ls",))
    self.assertIsNotNone(stop)
    self.assertIn("stall guard", stop)

  def test_stall_guard_resets_on_mutation_or_fp_change(self):
    st = ProgressStallTracker(max_stall_turns=3)
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",), action_sigs=("bash:x",)))
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",), action_sigs=("bash:x",)))
    self.assertIsNone(st.record_turn("fp1", mutated=True, tool_names=("write_file",), action_sigs=("write_file:a.py",)))
    self.assertEqual(st.stalled_turns, 0)
    self.assertIsNone(st.record_turn("fp2", tool_names=("bash",), action_sigs=("bash:x",)))
    self.assertEqual(st.stalled_turns, 0)


class TestValidatorProbeAndNestedZip(unittest.TestCase):

  def test_invalid_ifc_dxf_xlsx_and_nested_zip_caught(self):
    with tempfile.TemporaryDirectory() as td:
      wd = pathlib.Path(td)
      out = wd / "output"
      out.mkdir()

      # Fake non-STEP IFC and fake non-DXF DXF and fake non-ZIP XLSX
      (out / "bad_header.ifc").write_text("NOT AN IFC FILE", encoding="utf-8")
      (out / "bad_header.dxf").write_text("NOT A DXF FILE", encoding="utf-8")
      (out / "fake.xlsx").write_text("col1,col2\n1,2\n", encoding="utf-8")

      # Valid STEP header IFC / ASCII DXF to test unavailable-validator warnings when libs absent
      (out / "sample.ifc").write_text("ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n", encoding="utf-8")
      (out / "sample.dxf").write_text("0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n", encoding="utf-8")

      zpath = out / "submission.zip"
      bad_xlsx = wd / "_bad.xlsx"
      with zipfile.ZipFile(bad_xlsx, "w") as xz:
        xz.writestr("[Content_Types].xml", "<Types/>")
        xz.writestr("xl/worksheets/sheet1.xml", "<worksheet><c><v>#REF!</v></c></worksheet>")
      stub_docx = wd / "_stub.docx"
      with zipfile.ZipFile(stub_docx, "w") as dz:
        dz.writestr("word/document.xml", "<w:document><w:p>Short</w:p></w:document>")
      with zipfile.ZipFile(zpath, "w") as zf:
        zf.write(bad_xlsx, "calc.xlsx")
        zf.write(stub_docx, "memo.docx")
        zf.writestr("empty.txt", "")
        zf.writestr("results.json", '{"val": NaN}')
        zf.writestr(
            "constraint_register.csv",
            "id,status,actual,expected,citation\nR01,TBD,,100,\nR02,PASS,120,100,Spec p.4\n",
        )
      bad_xlsx.unlink()
      stub_docx.unlink()

      probe = _run_probe(wd)
      joined = "\n".join(probe["issues"])
      self.assertIn("INVALID IFC FORMAT", joined)
      self.assertIn("INVALID DXF FORMAT", joined)
      self.assertIn("INVALID BINARY FORMAT", joined)
      self.assertIn("EXCEL FORMULA ERROR INSIDE ZIP", joined)
      self.assertIn("EMPTY/STUB DOCX INSIDE ZIP", joined)
      self.assertIn("EMPTY ZIP MEMBER", joined)
      self.assertIn("NUMERIC SANITY ERROR INSIDE ZIP", joined)
      self.assertIn("INCOMPLETE REGISTER CSV", joined)

      # Verify unavailable validators are EXPLICITLY reported (never silently skipped!)
      summary = format_probe_summary(probe)
      if probe["validators"].get("ezdxf") == "unavailable":
        self.assertIn("VALIDATOR UNAVAILABLE (ezdxf)", summary)
      if probe["validators"].get("ifcopenshell") == "unavailable":
        self.assertIn("VALIDATOR UNAVAILABLE (ifcopenshell)", summary)

  def test_clean_zip_and_register_pass(self):
    with tempfile.TemporaryDirectory() as td:
      wd = pathlib.Path(td)
      out = wd / "output"
      out.mkdir()
      zpath = out / "submission.zip"
      good_docx = wd / "_good.docx"
      with zipfile.ZipFile(good_docx, "w") as dz:
        dz.writestr(
            "word/document.xml",
            "<w:document><w:p>" + ("Verified engineering memo text. " * 4) + "</w:p></w:document>",
        )
      with zipfile.ZipFile(zpath, "w") as zf:
        zf.write(good_docx, "memo.docx")
        zf.writestr("results.json", json.dumps({"ok": True, "val": 42.5}))
        zf.writestr(
            "constraint_register.csv",
            "id,status,actual,expected,citation\nR01,PASS,120,100,Spec Rev2 p.4\n",
        )
      good_docx.unlink()
      probe = _run_probe(wd)
      self.assertEqual(probe["issues"], [])

  def test_ifc_script_without_validate_is_flagged(self):
    with tempfile.TemporaryDirectory() as td:
      wd = pathlib.Path(td)
      out = wd / "output"
      out.mkdir()
      (out / "solution.py").write_text(
          "import ifcopenshell\nm = ifcopenshell.file()\nm.write('out.ifc')\n",
          encoding="utf-8",
      )
      probe = _run_probe(wd)
      self.assertTrue(any("IFC SCRIPT MISSING SCHEMA CHECK" in i for i in probe["issues"]))


if __name__ == "__main__":
  unittest.main()
