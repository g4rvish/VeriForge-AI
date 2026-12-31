"""Offline tests for the deterministic deliverable binary/location probe."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from veriforge.verification.file_probe import (
    PROBE_SCRIPT,
    format_probe_summary,
    parse_probe_output,
)


class TestFileProbe(unittest.TestCase):

  def test_detects_fake_xlsx_misplaced_file_and_bad_python(self):
    with tempfile.TemporaryDirectory() as tmp:
      parent = Path(tmp)
      workdir = parent / "task_dir"
      workdir.mkdir()

      # 1. Fake plain-text .xlsx inside workdir.
      (workdir / "fake.xlsx").write_text("col1,col2\n1,2\n", encoding="utf-8")
      # 2. Valid minimal OOXML zip inside workdir.
      with zipfile.ZipFile(workdir / "real.xlsx", "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
      # 3. Broken Python syntax.
      (workdir / "bad.py").write_text("def broken(:\n  pass\n", encoding="utf-8")
      # 4. Misplaced file directly in parent (/filesystem equivalent).
      (parent / "wrong_place.md").write_text("oops", encoding="utf-8")
      # 5. Empty 0-byte submission.zip & valid empty-member-rejected zip.
      (workdir / "submission.zip").write_bytes(b"")
      with zipfile.ZipFile(workdir / "empty_members.zip", "w"):
        pass

      proc = subprocess.run(
          [sys.executable, "-c", PROBE_SCRIPT, str(workdir)],
          capture_output=True,
          text=True,
          check=True,
      )
      probe = parse_probe_output(proc.stdout)
      joined = "\n".join(probe["issues"])
      self.assertIn("INVALID BINARY FORMAT", joined)
      self.assertIn("fake.xlsx", joined)
      self.assertNotIn("real.xlsx", joined)
      self.assertIn("PYTHON SYNTAX ERROR", joined)
      self.assertIn("MISPLACED deliverable", joined)
      self.assertIn("submission.zip", joined)
      self.assertIn("EMPTY ZIP archive", joined)
      self.assertIn("DETERMINISTIC FILE/FORMAT FAILURES", format_probe_summary(probe))

  def test_detects_corrupt_json_ifc_and_dxf_while_accepting_valid_headers(self):
    with tempfile.TemporaryDirectory() as tmp:
      workdir = Path(tmp) / "work"
      workdir.mkdir()

      (workdir / "bad.json").write_text("{broken: json", encoding="utf-8")
      (workdir / "good.json").write_text('{"ok": true}', encoding="utf-8")
      (workdir / "bad.ifc").write_text("not a step file", encoding="utf-8")
      (workdir / "good.ifc").write_text("ISO-10303-21;\nHEADER;\nENDSEC;\n", encoding="utf-8")
      (workdir / "bad.dxf").write_text("plain text drawing", encoding="utf-8")
      (workdir / "good.dxf").write_text("0\nSECTION\n2\nHEADER\n0\nENDSEC\n0\nEOF\n", encoding="utf-8")

      proc = subprocess.run(
          [sys.executable, "-c", PROBE_SCRIPT, str(workdir)],
          capture_output=True,
          text=True,
          check=True,
      )
      probe = parse_probe_output(proc.stdout)
      joined = "\n".join(probe["issues"])
      self.assertIn("INVALID JSON", joined)
      self.assertIn("bad.json", joined)
      self.assertNotIn("good.json", joined)
      self.assertIn("INVALID IFC FORMAT", joined)
      self.assertIn("bad.ifc", joined)
      self.assertNotIn("good.ifc", joined)
      self.assertIn("INVALID DXF FORMAT", joined)
      self.assertIn("bad.dxf", joined)
      self.assertNotIn("good.dxf", joined)

  def test_catches_wrong_output_subdirectory_from_instruction(self):
    from veriforge.verification.file_probe import (
        check_expected_deliverable_paths,
        extract_expected_deliverable_paths,
    )
    instruction = (
        "Package deliverables and write output/submission.zip to "
        "`/filesystem/project_alpha/output/submission.zip`."
    )
    # Passing workdir="" returns explicit absolute path only (no bogus relative guess).
    expected = extract_expected_deliverable_paths(instruction, workdir="")
    self.assertEqual(expected, ["/filesystem/project_alpha/output/submission.zip"])

    probe = {
        "files": [{"path": "/filesystem/output/submission.zip", "size": 21378, "ext": ".zip"}],
        "misplaced": [],
        "issues": [],
    }
    issues = check_expected_deliverable_paths(expected, probe)
    self.assertEqual(len(issues), 1)
    self.assertIn("WRONG OUTPUT PATH", issues[0])
    self.assertIn("/filesystem/project_alpha/output/submission.zip", issues[0])
    self.assertIn("/filesystem/output/submission.zip", issues[0])

    # Exact path present -> no issues.
    ok_probe = {
        "files": [{"path": "/filesystem/project_alpha/output/submission.zip", "size": 21378, "ext": ".zip"}],
        "misplaced": [],
        "issues": [],
    }
    self.assertEqual(check_expected_deliverable_paths(expected, ok_probe), [])

  def test_catches_bare_required_filename_near_miss_typo(self):
    from veriforge.verification.file_probe import (
        check_required_filenames,
        extract_required_filenames,
    )
    instruction = (
        "Review the input file Bramwick_Commons_Screening_Memo_v1.docx.\n"
        "Return your work as a single Word document named Bramwick_Commons_Screen_Memo.docx."
    )
    req = extract_required_filenames(instruction)
    self.assertEqual(req, ["Bramwick_Commons_Screen_Memo.docx"])

    wrong_probe = {
        "files": [
            {"path": "/filesystem/Bramwick_Commons_Screening_Memo.docx", "size": 40009, "ext": ".docx"},
            {"path": "/filesystem/Studies/Bramwick_Commons_Screening_Memo.docx", "size": 40009, "ext": ".docx"},
        ],
        "misplaced": [],
        "issues": [],
    }
    issues = check_required_filenames(req, wrong_probe)
    self.assertEqual(len(issues), 1)
    self.assertIn("MISSING REQUIRED FILENAME", issues[0])
    self.assertIn("Bramwick_Commons_Screen_Memo.docx", issues[0])
    self.assertIn("Bramwick_Commons_Screening_Memo.docx", issues[0])

    ok_probe = {
        "files": [{"path": "/filesystem/Bramwick_Commons_Screen_Memo.docx", "size": 40009, "ext": ".docx"}],
        "misplaced": [],
        "issues": [],
    }
    self.assertEqual(check_required_filenames(req, ok_probe), [])

  def test_detects_excel_errors_stub_docx_nan_infinity_and_zip_members(self):
    with tempfile.TemporaryDirectory() as tmp:
      workdir = Path(tmp) / "work"
      out = workdir / "output"
      out.mkdir(parents=True)

      with zipfile.ZipFile(out / "bad_sheet.xlsx", "w") as zf:
        zf.writestr("xl/worksheets/sheet1.xml", '<worksheet><c r="A1" t="e"><v>#DIV/0!</v></c></worksheet>')
      with zipfile.ZipFile(out / "stub.docx", "w") as zf:
        zf.writestr("word/document.xml", "<w:document><w:body><w:p><w:t>short</w:t></w:p></w:body></w:document>")
      (out / "metrics.json").write_text('{"installed_cost": Infinity}', encoding="utf-8")
      (out / "table.csv").write_text("id,val\nA,NaN\n", encoding="utf-8")
      with zipfile.ZipFile(out / "bundle.zip", "w") as zf:
        zf.writestr("memo.docx", b"ok")
        zf.writestr("calc.xlsx", b"ok")

      proc = subprocess.run(
          [sys.executable, "-c", PROBE_SCRIPT, str(workdir)],
          capture_output=True,
          text=True,
          check=True,
      )
      probe = parse_probe_output(proc.stdout)
      joined = "\n".join(probe["issues"])
      self.assertIn("EXCEL FORMULA ERROR", joined)
      self.assertIn("bad_sheet.xlsx", joined)
      self.assertIn("EMPTY/STUB DOCX", joined)
      self.assertIn("stub.docx", joined)
      self.assertIn("NUMERIC SANITY ERROR", joined)
      self.assertIn("metrics.json", joined)
      self.assertIn("table.csv", joined)
      summary = format_probe_summary(probe)
      self.assertIn("zip members: memo.docx, calc.xlsx", summary)


if __name__ == "__main__":
  unittest.main()
