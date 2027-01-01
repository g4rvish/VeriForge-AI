"""Regression tests for generic v0.5 engineering guardrails."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
  sys.path.insert(0, str(REPO))

from veriforge.repair.budget import ProgressStallTracker, is_daily_quota_error
from veriforge.verification.file_probe import PROBE_SCRIPT, parse_probe_output


def _run_probe(workdir: pathlib.Path) -> dict:
  proc = subprocess.run(
      [sys.executable, "-c", PROBE_SCRIPT, str(workdir)],
      capture_output=True,
      text=True,
      check=True,
  )
  return parse_probe_output(proc.stdout)


class TestDailyQuotaAndStallGuard(unittest.TestCase):

  def test_detects_daily_quota_429_variants(self):
    self.assertTrue(is_daily_quota_error(
        "GenerateRequestsPerDayPerProjectPerModel-FreeTier limit exceeded"
    ))
    self.assertTrue(is_daily_quota_error(
        "Generate content requests per day limit exceeded on Free Tier."
    ))
    self.assertFalse(is_daily_quota_error("Rate limit exceeded: retry in 4s (RPM)"))
    self.assertFalse(is_daily_quota_error("Service temporarily unavailable (503)"))

  def test_stall_tracker_resets_on_mutation_or_fp_change(self):
    st = ProgressStallTracker(max_stall_turns=3)
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",)))
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",)))
    # File mutation resets
    self.assertIsNone(st.record_turn("fp1", mutated=True, tool_names=("write_file",)))
    self.assertIsNone(st.record_turn("fp1", tool_names=("bash",)))
    # Workspace change resets
    self.assertIsNone(st.record_turn("fp2", tool_names=("bash",)))
    # Three stalled turns trip the guard
    self.assertIsNone(st.record_turn("fp2", tool_names=("bash",)))
    self.assertIsNone(st.record_turn("fp2", tool_names=("bash",)))
    stop = st.record_turn("fp2", tool_names=("bash",))
    self.assertIsNotNone(stop)
    self.assertIn("stall guard", stop)

  def test_stall_tracker_disabled_when_zero(self):
    st = ProgressStallTracker(max_stall_turns=0)
    for _ in range(50):
      self.assertIsNone(st.record_turn("fp1", tool_names=("bash",)))


class TestNestedZipAndRegisterProbe(unittest.TestCase):

  def test_zip_catches_excel_error_stub_docx_nan_and_incomplete_register(self):
    with tempfile.TemporaryDirectory() as td:
      wd = pathlib.Path(td)
      out = wd / "output"
      out.mkdir()
      zpath = out / "submission.zip"

      # Build nested invalid xlsx with #REF!
      bad_xlsx = wd / "_bad.xlsx"
      with zipfile.ZipFile(bad_xlsx, "w") as xz:
        xz.writestr("[Content_Types].xml", "<Types/>")
        xz.writestr("xl/worksheets/sheet1.xml", "<worksheet><c><v>#REF!</v></c></worksheet>")

      # Build stub docx (<40 chars)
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
            "id,status,actual,expected,citation\n"
            "R01,TBD,,100,\n"
            "R02,PASS,120,100,Spec p.4\n",
        )
      bad_xlsx.unlink()
      stub_docx.unlink()

      probe = _run_probe(wd)
      joined = "\n".join(probe["issues"])
      self.assertIn("EXCEL FORMULA ERROR INSIDE ZIP", joined)
      self.assertIn("EMPTY/STUB DOCX INSIDE ZIP", joined)
      self.assertIn("EMPTY ZIP MEMBER", joined)
      self.assertIn("NUMERIC SANITY ERROR INSIDE ZIP", joined)
      self.assertIn("INCOMPLETE REGISTER CSV", joined)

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
            "id,status,actual,expected,citation\n"
            "R01,PASS,120,100,Spec Rev2 p.4\n",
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
