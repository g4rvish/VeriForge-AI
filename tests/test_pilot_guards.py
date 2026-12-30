"""Regression tests for heat-rejection-life-cycle-cost pilot v1 failures.

Covers:
1. Blocking raw binary bash reads (`cat *.docx`) without blocking legitimate
   extraction (`python3`, `pdftotext`, `unzip -l`, `pdftotext x.pdf - | head`).
2. Sanitizing raw/garbled binary stdout (magic bytes, NULs, UTF-8 U+FFFD floods)
   while passing clean extracted text through untouched.
3. Extracting ONLY explicitly required deliverable paths (never referenced inputs).
4. Deterministic FAIL (never PASS) when a required deliverable is missing or empty.
5. Bounded reviewer context preserving required deliverables, head/tail instruction,
   and all deterministic issues even when 40+ untouched input files exist.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

from veriforge.verification.file_probe import (
    PROBE_SCRIPT,
    build_reviewer_user_prompt,
    extract_required_deliverables,
    format_probe_summary,
    guard_binary_bash_command,
    parse_probe_output,
    sanitize_binary_output,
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


class TestBinaryReadAndOutputGuards(unittest.TestCase):

  def test_blocks_raw_binary_cat_and_head_on_office_and_pdf(self):
    for cmd in (
        "cd /work && cat specs/DC-02_Rev3.docx",
        "head -n 50 report.pdf",
        "tail workbook.xlsx",
        "cat archive.zip",
        "cat drawing.png",
    ):
      msg = guard_binary_bash_command(cmd)
      self.assertIsNotNone(msg, f"Expected block for: {cmd}")
      self.assertIn("BLOCKED RAW BINARY READ", msg)

  def test_allows_legitimate_document_extraction_commands(self):
    for cmd in (
        "python3 extract_docx.py specs/DC-02_Rev3.docx",
        "pdftotext report.pdf - | head -n 40",
        "unzip -l archive.zip",
        "ls -la specs/DC-02_Rev3.docx",
        "stat report.pdf",
        "cat task.md",
        "cat climate/PHOENIX.csv | head -n 20",
    ):
      self.assertIsNone(guard_binary_bash_command(cmd), f"Unexpected block for: {cmd}")

  def test_sanitizes_ooxml_zip_and_replacement_char_binary_output(self):
    garbled = "PK\x03\x04\x14\x00\x00[Content_Types].xml" + ("\ufffd" * 80) + "word/theme/theme1.xml"
    cleaned, was_bin = sanitize_binary_output(garbled)
    self.assertTrue(was_bin)
    self.assertIn("BINARY OUTPUT SUPPRESSED", cleaned)
    self.assertNotIn("\ufffd", cleaned)

  def test_preserves_clean_extracted_text_and_mentions_of_pdf_header(self):
    clean = "Mechanical Design Criteria Rev 3\nAmbient DB: 118 F\nChecks %PDF- header in script."
    out, was_bin = sanitize_binary_output(clean)
    self.assertFalse(was_bin)
    self.assertEqual(out, clean)


class TestRequiredDeliverablesAndProbe(unittest.TestCase):

  def test_extracts_explicit_output_paths_and_ignores_inputs(self):
    instr = (
        "You are working in `/filesystem/proj`. The project documents are under "
        "`/filesystem/proj/` (read `task.md` there first); write your deliverable to "
        "`/filesystem/proj/output/submission.zip`.\n"
        "Review `specs/DC-02_Rev3.docx`, `climate/phoenix.csv`, and `standards/ashrae.pdf`.\n"
        "Save the final report to `output/lcc_report.xlsx`."
    )
    req = extract_required_deliverables(instr)
    self.assertEqual(req, ["/filesystem/proj/output/submission.zip", "output/lcc_report.xlsx"])

  def test_ignores_prose_without_explicit_output_directive(self):
    instr = "Read `specs/criteria.docx` and `vendor/chillers.pdf`. Explain the load calculation."
    self.assertEqual(extract_required_deliverables(instr), [])

  def test_probe_flags_missing_required_deliverable_despite_40_input_files(self):
    with tempfile.TemporaryDirectory() as td:
      wd = Path(td) / "proj"
      specs = wd / "specs"
      specs.mkdir(parents=True)
      for i in range(40):
        (specs / f"input_{i:02d}.md").write_text(f"input {i}", encoding="utf-8")
      missing = str(wd / "output" / "submission.zip")
      proc = subprocess.run(
          [sys.executable, "-c", PROBE_SCRIPT, str(wd), json.dumps([missing])],
          capture_output=True,
          text=True,
          check=True,
      )
      probe = parse_probe_output(proc.stdout)
      self.assertEqual(probe["missing_required"], [missing])
      self.assertTrue(any("MISSING REQUIRED DELIVERABLE" in i for i in probe["issues"]))

      summary = format_probe_summary(probe, max_files=12)
      self.assertIn("MISSING REQUIRED DELIVERABLE", summary)
      self.assertIn("Required deliverables: 0/1 present", summary)
      self.assertIn("omitted to bound reviewer context", summary)

  def test_reviewer_never_returns_pass_when_required_deliverable_missing(self):
    with tempfile.TemporaryDirectory() as td:
      wd = Path(td) / "proj"
      wd.mkdir(parents=True)
      (wd / "task.md").write_text("input", encoding="utf-8")
      req_zip = str(wd / "output" / "submission.zip")

      class _Sess:
        workdir = str(wd)
        instruction = (
            f"Read `task.md`; write your deliverable to `{req_zip}`."
        )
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
          # Run real PROBE_SCRIPT locally against temp dir
          proc = subprocess.run(
              ["bash", "-lc", command],
              capture_output=True,
              text=True,
          )
          return {"exit_code": proc.returncode, "output": proc.stdout, "timed_out": False}

        async def read_file(self, path):
          return Path(path).read_bytes()

        async def write_file(self, *a, **k):
          return 0

      agent = harness.Agent(_Sess())
      called_llm = False

      async def should_not_call(*a, **k):
        nonlocal called_llm
        called_llm = True
        raise AssertionError("Reviewer LLM must NOT be called when required deliverable is missing!")

      agent.stream = should_not_call
      verdict, feedback = asyncio.run(agent.run_independent_review("Everything looks great!"))
      self.assertEqual(verdict, "FAIL")
      self.assertFalse(called_llm)
      self.assertIn("MISSING REQUIRED DELIVERABLE", feedback)
      self.assertIn(req_zip, feedback)

  def test_bash_tool_blocks_binary_read_and_sanitizes_binary_stdout(self):
    class _Sess:
      workdir = "/work"
      instruction = "Analyze."
      mcp_servers = []
      limits = {"exec_timeout_sec": 60}
      final_message = ""
      logs = []
      exec_calls = []

      def time_left(self):
        return 1800.0

      async def log(self, text):
        self.logs.append(text)

      async def usage(self, *a):
        pass

      async def exec(self, command, timeout_sec=120):
        self.exec_calls.append(command)
        return {
            "exit_code": 0,
            "output": "PK\x03\x04\x14\x00" + ("\ufffd" * 100) + "[Content_Types].xml",
            "timed_out": False,
        }

      async def read_file(self, path):
        return b""

      async def write_file(self, *a, **k):
        return 0

    sess = _Sess()
    agent = harness.Agent(sess)
    # 1. Pre-exec block for raw cat *.docx
    out1 = asyncio.run(agent.bash("cat specs/criteria.docx"))
    self.assertIn("BLOCKED RAW BINARY READ", out1)
    self.assertEqual(len(sess.exec_calls), 0)
    # 2. Post-exec sanitizer catches binary stdout from an indirect command
    out2 = asyncio.run(agent.bash("python3 dump_bytes.py"))
    self.assertIn("BINARY OUTPUT SUPPRESSED", out2)
    self.assertNotIn("\ufffd", out2)

  def test_build_reviewer_user_prompt_bounds_long_instruction_preserving_requirements(self):
    long_instr = (
        "Write your deliverable to `/filesystem/proj/output/submission.zip`.\n"
        + ("BACKGROUND DETAIL. " * 1500)
        + "\nFINAL GRADING CRITERION: Include life-cycle cost NPV table."
    )
    prompt = build_reviewer_user_prompt(
        long_instr,
        "On-disk deliverable probe: 40 file(s) inspected, 0 issue(s).",
        "",
        "Summary " * 1000,
        required_paths=["/filesystem/proj/output/submission.zip"],
        max_instruction_chars=3500,
        max_summary_chars=2500,
    )
    self.assertLess(len(prompt), 7000)
    self.assertIn("/filesystem/proj/output/submission.zip", prompt)
    self.assertIn("=== REQUIRED DELIVERABLES ===", prompt)
    self.assertIn("FINAL GRADING CRITERION: Include life-cycle cost NPV table.", prompt)
    self.assertIn("truncated", prompt)


  def test_drop_effort_handles_non_thinking_ollama_models(self):
    class _Sess:
      workdir = "/work"
      instruction = ""
      mcp_servers = []
      limits = {}
      final_message = ""
      def time_left(self): return 1800.0
      async def log(self, *a): pass
      async def usage(self, *a): pass
      async def exec(self, *a, **k): return {"exit_code": 0, "output": "", "timed_out": False}
      async def read_file(self, *a): return b""
      async def write_file(self, *a, **k): return 0

    agent = harness.Agent(_Sess())
    self.assertTrue(agent.effort)
    self.assertTrue(agent.drop_effort('"ministral3-8k:latest" does not support thinking'))
    self.assertEqual(agent.effort, {})
    self.assertFalse(agent.drop_effort('"ministral3-8k:latest" does not support thinking'))

if __name__ == "__main__":
  unittest.main()
