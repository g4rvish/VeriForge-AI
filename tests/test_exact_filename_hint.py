"""Generic tests for exact required-filename pinning and actionable cp hint."""

import pathlib
import sys
import unittest

REPO = pathlib.Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
  sys.path.insert(0, str(REPO))

from veriforge.verification.file_probe import check_required_filenames, extract_required_filenames


class TestExactFilenameHint(unittest.TestCase):

  def test_extract_and_suggest_exact_cp_avoiding_v1_reference(self):
    instr = "Return your work as a single Word document named Alpha_Report_Summary.docx."
    reqs = extract_required_filenames(instr)
    self.assertEqual(reqs, ["Alpha_Report_Summary.docx"])
    probe = {
        "workdir": "/work",
        "files": [
            {"path": "/work/Alpha_Report_Summaries_v1.docx", "size": 2000},
            {"path": "/work/Alpha_Report_Summaries.docx", "size": 4000},
        ],
    }
    issues = check_required_filenames(reqs, probe)
    self.assertEqual(len(issues), 1)
    self.assertIn('cp "/work/Alpha_Report_Summaries.docx" "/work/Alpha_Report_Summary.docx"', issues[0])
    self.assertNotIn("chmod", issues[0].split("do NOT")[0])

  def test_exact_match_passes_cleanly(self):
    probe = {
        "workdir": "/work",
        "files": [{"path": "/work/Alpha_Report_Summary.docx", "size": 4000}],
    }
    self.assertEqual(check_required_filenames(["Alpha_Report_Summary.docx"], probe), [])


if __name__ == "__main__":
  unittest.main()
