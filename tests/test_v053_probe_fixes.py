import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

from veriforge.verification.file_probe import PROBE_SCRIPT, parse_probe_output


class TestV053ProbeFixes(unittest.TestCase):
  def _run_probe(self, workdir: pathlib.Path, cad_baseline: dict[str, str] | None = None, extra_env: dict[str, str] | None = None):
    cmd = [sys.executable, "-c", PROBE_SCRIPT, str(workdir)]
    if cad_baseline is not None:
      cmd.append(json.dumps(cad_baseline))
    env = None
    if extra_env:
      import os
      env = dict(os.environ)
      env.update(extra_env)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True, env=env)
    return parse_probe_output(proc.stdout)

  def test_unchanged_input_ifc_and_dxf_are_skipped(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      bim = wd / "50_bim"
      bim.mkdir()
      bad_ifc = bim / "input_model.ifc"
      bad_ifc.write_text("NOT_A_VALID_IFC_HEADER", encoding="utf-8")
      bad_dxf = bim / "input_plan.dxf"
      bad_dxf.write_text("NOT_A_VALID_DXF_HEADER", encoding="utf-8")
      h_ifc = hashlib.sha256(bad_ifc.read_bytes()).hexdigest()[:16]
      h_dxf = hashlib.sha256(bad_dxf.read_bytes()).hexdigest()[:16]
      baseline = {str(bad_ifc): h_ifc, str(bad_dxf): h_dxf}

      # With baseline hashes, unchanged read-only inputs are skipped.
      probe_skip = self._run_probe(wd, cad_baseline=baseline)
      self.assertEqual(probe_skip["issues"], [])

      # Without baseline hashes (or once modified), invalid headers are flagged.
      probe_flag = self._run_probe(wd, cad_baseline={})
      self.assertEqual(len(probe_flag["issues"]), 2)

      # Files inside /output/ are always validated even if hash matches baseline.
      out = wd / "output"
      out.mkdir()
      out_ifc = out / "model.ifc"
      out_ifc.write_text("NOT_A_VALID_IFC_HEADER", encoding="utf-8")
      baseline[str(out_ifc)] = hashlib.sha256(out_ifc.read_bytes()).hexdigest()[:16]
      probe_out = self._run_probe(wd, cad_baseline=baseline)
      self.assertTrue(any("INVALID IFC FORMAT" in i and "output/model.ifc" in i.replace("\\", "/") for i in probe_out["issues"]))

  def test_ifcopenshell_express_missing_pytest_is_warning_not_error(self):
    with tempfile.TemporaryDirectory() as tmp:
      wd = pathlib.Path(tmp)
      fake_pkg_root = wd / "_fake_site"
      ifc_pkg = fake_pkg_root / "ifcopenshell"
      ifc_pkg.mkdir(parents=True)
      (ifc_pkg / "__init__.py").write_text(
          '__version__ = "0.8.5"\ndef open(path): return object()\n',
          encoding="utf-8",
      )
      (ifc_pkg / "validate.py").write_text(
          "class _L:\n"
          "    def __init__(self): self.statements = []\n"
          "def json_logger(): return _L()\n"
          "def validate(model, logger, express_rules=False):\n"
          "    if express_rules:\n"
          "        raise ModuleNotFoundError(\"No module named '_pytest'\")\n",
          encoding="utf-8",
      )
      out = wd / "output"
      out.mkdir()
      ifc_file = out / "model.ifc"
      ifc_file.write_text("ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n", encoding="utf-8")

      probe = self._run_probe(wd, extra_env={"PYTHONPATH": str(fake_pkg_root)})
      self.assertFalse(any("IFC VALIDATION ERROR" in i for i in probe["issues"]), probe["issues"])
      self.assertTrue(
          any("VALIDATOR UNAVAILABLE (ifcopenshell express_rules)" in w for w in probe["warnings"]),
          probe["warnings"],
      )
      self.assertEqual(probe["validators"].get("ifcopenshell"), "0.8.5 (no-express-rules)")


if __name__ == "__main__":
  unittest.main()
