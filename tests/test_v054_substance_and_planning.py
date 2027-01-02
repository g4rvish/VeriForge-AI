import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

from veriforge.verification.file_probe import PROBE_SCRIPT, format_probe_summary, parse_probe_output


class TestV054SubstanceAndPlanning(unittest.TestCase):
  def _run_probe(self, workdir: pathlib.Path, extra_env: dict[str, str] | None = None):
    env = dict(os.environ)
    if extra_env:
      env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-c", PROBE_SCRIPT, str(workdir)],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return parse_probe_output(proc.stdout)

  def _make_fake_ifcopenshell(self, root: pathlib.Path, elem_count: int, dist_count: int):
    pkg = root / "ifcopenshell"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text(
        '__version__ = "0.8.5"\n'
        "class _M:\n"
        f"    def by_type(self, t):\n"
        f"        if t == 'IfcElement': return [object()]*{elem_count}\n"
        f"        if t == 'IfcDistributionElement': return [object()]*{dist_count}\n"
        "        return []\n"
        "def open(path): return _M()\n",
        encoding="utf-8",
    )
    (pkg / "validate.py").write_text(
        "class _L:\n"
        "    def __init__(self): self.statements = []\n"
        "def json_logger(): return _L()\n"
        "def validate(model, logger, express_rules=False): pass\n",
        encoding="utf-8",
    )

  def test_skeleton_ifc_model_is_flagged(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      fake = wd / "_fake"
      self._make_fake_ifcopenshell(fake, elem_count=0, dist_count=0)
      out = wd / "output"
      out.mkdir()
      (out / "model.ifc").write_text(
          "ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n",
          encoding="utf-8",
      )
      probe = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake)})
      self.assertTrue(any("EMPTY/SKELETON IFC MODEL" in i for i in probe["issues"]), probe["issues"])
      summary = format_probe_summary(probe)
      self.assertIn("ifc elements=0 dist=0", summary)

  def test_populated_ifc_model_passes_and_reports_counts(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      fake = wd / "_fake"
      self._make_fake_ifcopenshell(fake, elem_count=24, dist_count=18)
      out = wd / "output"
      out.mkdir()
      (out / "model.ifc").write_text(
          "ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n",
          encoding="utf-8",
      )
      probe = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake)})
      self.assertFalse(any("EMPTY/SKELETON IFC MODEL" in i for i in probe["issues"]), probe["issues"])
      summary = format_probe_summary(probe)
      self.assertIn("ifc elements=24 dist=18", summary)

  def test_empty_vs_populated_xlsx_workbook(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      out = wd / "output"
      out.mkdir()
      empty_x = out / "empty.xlsx"
      with zipfile.ZipFile(empty_x, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData/></worksheet>")
      full_x = out / "full.xlsx"
      with zipfile.ZipFile(full_x, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet><sheetData><row r="1"><c r="A1"><v>42</v></c><c r="B1"><f>A1*2</f><v>84</v></c></row></sheetData></worksheet>',
        )
      probe = self._run_probe(wd)
      self.assertTrue(any("EMPTY WORKBOOK" in i and "empty.xlsx" in i for i in probe["issues"]), probe["issues"])
      self.assertFalse(any("EMPTY WORKBOOK" in i and "full.xlsx" in i for i in probe["issues"]), probe["issues"])
      summary = format_probe_summary(probe)
      self.assertIn("xlsx cells=0", summary)
      self.assertIn("xlsx cells=3", summary)

  def test_script_sprawl_and_early_output_nudges(self):
    import types
    import harness

    fake = types.SimpleNamespace(
        small_explore_scripts=set(),
        has_output_write=False,
        tool_call_count=0,
        _sprawl_nudged=False,
        _early_output_nudged=False,
    )
    fn = harness.Agent._record_write_and_nudge
    self.assertEqual(fn(fake, "inspect_a.py", 300), "")
    self.assertEqual(fn(fake, "search_b.py", 300), "")
    self.assertEqual(fn(fake, "check_c.py", 300), "")
    n4 = fn(fake, "dump_d.py", 300)
    self.assertIn("VERIFORGE EFFICIENCY NUDGE", n4)
    # Fires only once.
    self.assertEqual(fn(fake, "find_e.py", 300), "")
    # Reaching 18 non-output writes triggers early-output planning nudge once.
    got_plan = ""
    for i in range(13):
      got_plan = fn(fake, f"helper_{i}.py", 2000) or got_plan
    self.assertIn("VERIFORGE PLANNING NUDGE", got_plan)
    self.assertEqual(fn(fake, "helper_extra.py", 2000), "")
    # Big solution script in output/ marks has_output_write.
    self.assertEqual(fn(fake, "output/solution.py", 4000), "")
    self.assertTrue(fake.has_output_write)


if __name__ == "__main__":
  unittest.main()
