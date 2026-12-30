"""Regression tests for generic ZIP-content validation (zero hardcoded task filenames)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from veriforge.verification.file_probe import (
    BASELINE_SCRIPT,
    PROBE_SCRIPT,
    allow_input_only_archive,
    extract_required_archive_members,
    format_probe_summary,
    parse_baseline_hashes,
    parse_baseline_info,
    parse_probe_output,
)


def _run_baseline(workdir: Path) -> list[str]:
  proc = subprocess.run(
      [sys.executable, "-c", BASELINE_SCRIPT, str(workdir)],
      capture_output=True,
      text=True,
      check=True,
  )
  return parse_baseline_hashes(proc.stdout)


def _run_probe(workdir: Path, required: list[str], spec: dict) -> dict:
  proc = subprocess.run(
      [sys.executable, "-c", PROBE_SCRIPT, str(workdir), json.dumps(required), json.dumps(spec)],
      capture_output=True,
      text=True,
      check=True,
  )
  return parse_probe_output(proc.stdout)


class TestZipContentValidation(unittest.TestCase):

  def test_extracts_required_archive_members_generically(self):
    instr = (
        "Write your deliverable to `/filesystem/proj/output/submission.zip`. "
        "The archive must contain `analysis/report.docx`, `schedule.xlsx`, and `model.dxf`; "
        "do not include `debug_notes.txt`."
    )
    members = extract_required_archive_members(instr)
    self.assertEqual(members, ["analysis/report.docx", "schedule.xlsx", "model.dxf"])
    self.assertNotIn("debug_notes.txt", members)
    self.assertFalse(allow_input_only_archive(instr))

  def test_detects_allow_input_only_archive_instruction(self):
    self.assertTrue(allow_input_only_archive("Please repackage the project files into backup.zip."))
    self.assertTrue(allow_input_only_archive("Your zip must include all input files alongside the memo."))
    self.assertFalse(allow_input_only_archive("Write your deliverable to `output/submission.zip`."))

  def test_flags_missing_required_archive_member_and_passes_when_present(self):
    with tempfile.TemporaryDirectory() as td:
      wd = Path(td) / "proj"
      (wd / "output").mkdir(parents=True)
      zpath = wd / "output" / "submission.zip"
      with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("report.docx", b"new report bytes")

      spec = {"required_members": ["report.docx", "calc.xlsx"], "allow_input_only": False, "baseline_hashes": []}
      probe = _run_probe(wd, [str(zpath)], spec)
      self.assertTrue(any("MISSING REQUIRED ARCHIVE MEMBER" in i and "calc.xlsx" in i for i in probe["issues"]))

      # Now add calc.xlsx under a harmless subfolder prefix.
      with zipfile.ZipFile(zpath, "a") as zf:
        zf.writestr("pkg/calc.xlsx", b"new calc bytes")
      probe2 = _run_probe(wd, [str(zpath)], spec)
      self.assertEqual([i for i in probe2["issues"] if "MISSING REQUIRED ARCHIVE MEMBER" in i], [])

  def test_flags_repackaged_input_only_archive(self):
    with tempfile.TemporaryDirectory() as td:
      wd = Path(td) / "proj"
      (wd / "inputs").mkdir(parents=True)
      (wd / "output").mkdir(parents=True)
      (wd / "inputs" / "a.txt").write_text("alpha input", encoding="utf-8")
      (wd / "inputs" / "b.csv").write_text("x,y\n1,2\n", encoding="utf-8")
      baseline = _run_baseline(wd)
      zpath = wd / "output" / "submission.zip"
      with zipfile.ZipFile(zpath, "w") as zf:
        zf.write(wd / "inputs" / "a.txt", "a.txt")
        zf.write(wd / "inputs" / "b.csv", "b.csv")

      probe = _run_probe(wd, [str(zpath)], {"required_members": [], "allow_input_only": False, "baseline_hashes": baseline})
      self.assertTrue(any("REPACKAGED INPUT-ONLY ARCHIVE" in i for i in probe["issues"]))

  def test_flags_input_dominated_archive_with_tiny_scratch_helpers(self):
    with tempfile.TemporaryDirectory() as td:
      wd = Path(td) / "proj"
      (wd / "specs").mkdir(parents=True)
      (wd / "output").mkdir(parents=True)
      for i in range(20):
        (wd / "specs" / f"doc_{i:02d}.txt").write_text(f"unchanged source {i}", encoding="utf-8")
      baseline = _run_baseline(wd)
      zpath = wd / "output" / "submission.zip"
      with zipfile.ZipFile(zpath, "w") as zf:
        for i in range(20):
          zf.write(wd / "specs" / f"doc_{i:02d}.txt", f"specs/doc_{i:02d}.txt")
        zf.writestr("helper.py", b"print('hi')")
        zf.writestr("notes.txt", b"extracted text")
      probe = _run_probe(wd, [str(zpath)], {"required_members": [], "allow_input_only": False, "baseline_hashes": baseline})
      self.assertTrue(any("REPACKAGED INPUT-DOMINATED ARCHIVE" in i for i in probe["issues"]))

  def test_allows_input_files_when_explicitly_requested_or_minority(self):
    with tempfile.TemporaryDirectory() as td:
      wd = Path(td) / "proj"
      (wd / "specs").mkdir(parents=True)
      (wd / "output").mkdir(parents=True)
      for i in range(5):
        (wd / "specs" / f"in_{i}.txt").write_text(f"input {i}", encoding="utf-8")
      baseline = _run_baseline(wd)
      zpath = wd / "output" / "submission.zip"

      # Case 1: Only input files, BUT instruction explicitly allows bundling inputs.
      with zipfile.ZipFile(zpath, "w") as zf:
        for i in range(5):
          zf.write(wd / "specs" / f"in_{i}.txt", f"in_{i}.txt")
      probe_ok1 = _run_probe(wd, [str(zpath)], {"required_members": [], "allow_input_only": True, "baseline_hashes": baseline})
      self.assertEqual(probe_ok1["issues"], [])

      # Case 2: 2 input files + 3 new deliverables (<85% unchanged inputs).
      with zipfile.ZipFile(zpath, "w") as zf:
        zf.write(wd / "specs" / "in_0.txt", "in_0.txt")
        zf.write(wd / "specs" / "in_1.txt", "in_1.txt")
        zf.writestr("report.md", b"# Engineering Report")
        zf.writestr("summary.csv", b"item,val\nA,1\n")
        zf.writestr("basis.txt", b"Design basis")
      probe_ok2 = _run_probe(wd, [str(zpath)], {"required_members": [], "allow_input_only": False, "baseline_hashes": baseline})
      self.assertEqual(probe_ok2["issues"], [])

  def test_no_benchmark_specific_filenames_in_file_probe(self):
    src = Path(__file__).resolve().parent.parent / "veriforge" / "verification" / "file_probe.py"
    txt = src.read_text(encoding="utf-8")
    for banned in ("CT_SCHEDULE", "CT_CALC", "dc02_extractor", "dc02_text", "Papago"):
      self.assertNotIn(banned, txt)


  def test_extracts_required_members_from_following_bullet_list(self):
    instr = (
        "## Deliverable\n\n"
        "Produce `output/submission.zip` containing the three files below.\n\n"
        "Follow the column schema exactly:\n"
        "- `plan.csv` — main schedule referencing `inputs/site.pdf`\n"
        "- `chemistry.xlsx`: chemical dosing table\n"
        "- basis.docx — engineering basis memo\n\n"
        "## Reference Documents\n"
        "- `standards/manual.pdf`\n"
    )
    members = extract_required_archive_members(instr)
    self.assertEqual(members, ["plan.csv", "chemistry.xlsx", "basis.docx"])
    self.assertNotIn("inputs/site.pdf", members)
    self.assertNotIn("standards/manual.pdf", members)

  def test_extracts_required_members_from_following_markdown_table(self):
    instr = (
        "The submission zip must contain the files listed below:\n\n"
        "| Required File | Description |\n"
        "|---|---|\n"
        "| `results/summary.csv` | Cross-check against `inputs/ref.csv` |\n"
        "| `report.pdf` | Final memo citing `specs/code.docx` |\n"
        "| `register.json` | Constraint register |\n\n"
        "## Grading\n"
    )
    members = extract_required_archive_members(instr)
    self.assertEqual(members, ["results/summary.csv", "report.pdf", "register.json"])
    self.assertNotIn("inputs/ref.csv", members)
    self.assertNotIn("specs/code.docx", members)

  def test_reused_input_basenames_emit_warning_not_failure(self):
    with tempfile.TemporaryDirectory() as td:
      wd = Path(td) / "proj"
      (wd / "specs").mkdir(parents=True)
      (wd / "output").mkdir(parents=True)
      with zipfile.ZipFile(wd / "specs" / "criteria.docx", "w") as zf_in:
        zf_in.writestr("word/document.xml", b"<w:document>original</w:document>")
      (wd / "specs" / "plan.dxf").write_bytes(b"0\nSECTION\n2\nHEADER\noriginal input dxf")
      proc = subprocess.run(
          [sys.executable, "-c", BASELINE_SCRIPT, str(wd)],
          capture_output=True,
          text=True,
          check=True,
      )
      hashes, basenames = parse_baseline_info(proc.stdout)
      self.assertEqual(len(hashes), 2)
      self.assertIn("criteria.docx", basenames)
      self.assertIn("plan.dxf", basenames)
      # Backward-compatible parse_baseline_hashes still returns list of digests.
      self.assertEqual(parse_baseline_hashes(proc.stdout), hashes)

      # Put MODIFIED versions of the same basenames inside submission.zip.
      zpath = wd / "output" / "submission.zip"
      with zipfile.ZipFile(zpath, "w") as zf:
        zf.writestr("criteria.docx", b"REVISED criteria document content")
        zf.writestr("plan.dxf", b"0\nSECTION\nREVISED plan drawing")

      probe = _run_probe(
          wd,
          [str(zpath)],
          {
              "required_members": [],
              "allow_input_only": False,
              "baseline_hashes": hashes,
              "baseline_basenames": basenames,
          },
      )
      # Must NOT fail automatically — legitimate tasks revise existing documents!
      self.assertEqual(probe["issues"], [])
      self.assertEqual(len(probe["warnings"]), 1)
      self.assertIn("REUSED INPUT BASENAMES", probe["warnings"][0])
      self.assertIn("criteria.docx", probe["warnings"][0])
      summary = format_probe_summary(probe)
      self.assertIn("WARNINGS (non-blocking", summary)
      self.assertIn("REUSED INPUT BASENAMES", summary)

      # Suppressed when allow_input_only is True.
      probe_allowed = _run_probe(
          wd,
          [str(zpath)],
          {
              "required_members": [],
              "allow_input_only": True,
              "baseline_hashes": hashes,
              "baseline_basenames": basenames,
          },
      )
      self.assertEqual(probe_allowed["issues"], [])
      self.assertEqual(probe_allowed["warnings"], [])

if __name__ == "__main__":
  unittest.main()
