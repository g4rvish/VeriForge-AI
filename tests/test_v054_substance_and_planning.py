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

  def _make_fake_ifcopenshell(self, root: pathlib.Path, elem_count: int, dist_count: int, grid_count: int = 0):
    pkg = root / "ifcopenshell"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text(
        '__version__ = "0.8.5"\n'
        "class _M:\n"
        f"    def by_type(self, t):\n"
        f"        if t == 'IfcElement': return [object()]*{elem_count}\n"
        f"        if t == 'IfcDistributionElement': return [object()]*{dist_count}\n"
        f"        if t == 'IfcGrid': return [object()]*{grid_count}\n"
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

  def _make_fake_ezdxf(self, root: pathlib.Path, ents: list[tuple[str, str]]):
    pkg = root / "ezdxf"
    pkg.mkdir(parents=True, exist_ok=True)
    spec = repr(ents)
    (pkg / "__init__.py").write_text(
        '__version__ = "1.4.4"\n'
        "class _Dxf:\n"
        "    def __init__(self, layer): self.layer = layer\n"
        "    def hasattr(self, k): return k == 'layer'\n"
        "class _Ent:\n"
        "    def __init__(self, t, l): self._t = t; self.dxf = _Dxf(l)\n"
        "    def dxftype(self): return self._t\n"
        "class _Doc:\n"
        f"    def modelspace(self): return [_Ent(t, l) for t, l in {spec}]\n"
        "def readfile(path): return _Doc()\n",
        encoding="utf-8",
    )

  def test_skeleton_ifc_model_is_flagged(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      fake = wd / "_fake"
      self._make_fake_ifcopenshell(fake, elem_count=0, dist_count=0, grid_count=0)
      out = wd / "output"
      out.mkdir()
      (out / "model.ifc").write_text(
          "ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n",
          encoding="utf-8",
      )
      probe = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake)})
      self.assertTrue(any("EMPTY/SKELETON IFC MODEL" in i for i in probe["issues"]), probe["issues"])
      self.assertIn("ifc elements=0 dist=0", format_probe_summary(probe))

  def test_grid_only_ifc_model_warns_instead_of_hard_failing(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      fake = wd / "_fake"
      self._make_fake_ifcopenshell(fake, elem_count=0, dist_count=0, grid_count=2)
      out = wd / "output"
      out.mkdir()
      (out / "coord_grid.ifc").write_text(
          "ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n",
          encoding="utf-8",
      )
      probe = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake)})
      self.assertFalse(any("EMPTY/SKELETON IFC MODEL" in i for i in probe["issues"]), probe["issues"])
      self.assertTrue(any("IFC HAS NO IfcElement" in w for w in probe["warnings"]), probe["warnings"])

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
      self.assertIn("ifc elements=24 dist=18", format_probe_summary(probe))

  def test_dxf_schedule_context_aware(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      out = wd / "output"
      out.mkdir()
      (out / "ct_schedule.dxf").write_text("0\nSECTION\n2\nHEADER\n0\nENDSEC\n0\nEOF\n", encoding="utf-8")

      # 1. Truly blank schedule (1 line, 0 text) -> hard error.
      fake_blank = wd / "_fake_blank"
      self._make_fake_ezdxf(fake_blank, [("LINE", "0")])
      p_blank = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake_blank)})
      self.assertTrue(any("EMPTY SCHEDULE DXF" in i for i in p_blank["issues"]), p_blank["issues"])

      # 2. Linework-only drawing with >=10 geometric entities -> warning only.
      fake_geom = wd / "_fake_geom"
      self._make_fake_ezdxf(fake_geom, [("LINE", "GRID")] * 12)
      p_geom = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake_geom)})
      self.assertFalse(any("EMPTY SCHEDULE DXF" in i for i in p_geom["issues"]), p_geom["issues"])
      self.assertTrue(any("SCHEDULE DXF HAS LOW TEXT COUNT" in w for w in p_geom["warnings"]), p_geom["warnings"])

      # 3. ATTRIB/ACAD_TABLE entities satisfy schedule text check cleanly.
      fake_tbl = wd / "_fake_tbl"
      self._make_fake_ezdxf(fake_tbl, [("ACAD_TABLE", "PLANT"), ("ATTRIB", "PLANT")])
      p_tbl = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake_tbl)})
      self.assertEqual(p_tbl["issues"], [])

  def test_empty_chart_vs_populated_xlsx_workbook(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      out = wd / "output"
      out.mkdir()
      empty_x = out / "empty.xlsx"
      with zipfile.ZipFile(empty_x, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData/></worksheet>")
      chart_x = out / "chart_only.xlsx"
      with zipfile.ZipFile(chart_x, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("xl/worksheets/sheet1.xml", "<worksheet><sheetData/></worksheet>")
        zf.writestr("xl/charts/chart1.xml", "<chartSpace/>")
      full_x = out / "full.xlsx"
      with zipfile.ZipFile(full_x, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet><sheetData><row r="1"><c r="A1"><v>42</v></c><c r="B1"><f>A1*2</f><v>84</v></c></row></sheetData></worksheet>',
        )
      probe = self._run_probe(wd)
      self.assertTrue(any("EMPTY WORKBOOK" in i and "empty.xlsx" in i for i in probe["issues"]), probe["issues"])
      self.assertFalse(any("EMPTY WORKBOOK" in i and "chart_only.xlsx" in i for i in probe["issues"]), probe["issues"])
      self.assertTrue(any("embedded charts/drawings" in w and "chart_only.xlsx" in w for w in probe["warnings"]), probe["warnings"])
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
