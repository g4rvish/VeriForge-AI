"""Offline unit tests for inventory and provenance tracking (zero API calls)."""

from pathlib import Path
import tempfile
import unittest

from veriforge.doc_intel.inventory import parse_revision_info, scan_workspace
from veriforge.doc_intel.provenance import ProvenanceStore, SourceRecord


class TestInventory(unittest.TestCase):

  def test_parse_revision_variants(self):
    fam_a, lbl_a, rank_a, _, _ = parse_revision_info("Beam_Design_RevA.pdf")
    fam_b, lbl_b, rank_b, _, _ = parse_revision_info("Beam_Design_RevB.pdf")
    self.assertEqual(fam_a, fam_b)
    self.assertEqual(lbl_a, "Rev A")
    self.assertEqual(lbl_b, "Rev B")
    self.assertLess(rank_a, rank_b)

    fam_v1, lbl_v1, rank_v1, _, _ = parse_revision_info("loads_v1.2.xlsx")
    fam_v2, lbl_v2, rank_v2, _, _ = parse_revision_info("loads_v1.10.xlsx")
    self.assertEqual(fam_v1, fam_v2)
    self.assertEqual(lbl_v1, "v1.2")
    self.assertEqual(lbl_v2, "v1.10")
    self.assertLess(rank_v1, rank_v2)

  def test_scan_workspace_ignores_junk_and_detects_revisions_and_dupes(self):
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp)
      (root / ".git").mkdir()
      (root / ".git" / "config").write_text("ignore me")
      (root / "specs").mkdir()

      (root / "specs" / "foundation_Rev1.pdf").write_bytes(b"old rev")
      (root / "specs" / "foundation_Rev2.pdf").write_bytes(b"new rev")
      (root / "specs" / "foundation_Rev2_copy.pdf").write_bytes(b"new rev")
      (root / "calc.xlsx").write_bytes(b"sheet")
      (root / "calc_dup.xlsx").write_bytes(b"sheet")
      (root / "model.dxf").write_bytes(b"cad")
      (root / "report_draft.docx").write_bytes(b"draft text")
      (root / "report_final.docx").write_bytes(b"final text")

      report = scan_workspace(root)
      self.assertEqual(report.total_files, 8)
      self.assertEqual(report.counts_by_category["pdf"], 3)
      self.assertEqual(report.counts_by_category["spreadsheet"], 2)
      self.assertEqual(report.counts_by_category["cad"], 1)
      self.assertEqual(report.counts_by_category["document"], 2)
      self.assertEqual(len(report.duplicates_by_hash), 2)

      by_fam = {g.family_key: g for g in report.revision_groups}
      self.assertEqual(
          by_fam["report.docx"].latest_candidate, "report_final.docx"
      )
      self.assertFalse(by_fam["report.docx"].ambiguous)
      self.assertEqual(
          by_fam["specs/foundation.pdf"].latest_candidate,
          "specs/foundation_Rev2.pdf",
      )
      self.assertIn("Project Inventory", report.summary_text())

  def test_ambiguous_revision_flagged_honestly(self):
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp)
      (root / "loads_draft.xlsx").write_bytes(b"old")
      (root / "loads.xlsx").write_bytes(b"unlabelled")
      rep = scan_workspace(root)
      self.assertEqual(len(rep.revision_groups), 1)
      self.assertTrue(rep.revision_groups[0].ambiguous)

    with tempfile.TemporaryDirectory() as tmp2:
      r2 = Path(tmp2)
      (r2 / "spec_Rev1_20260501.pdf").write_bytes(b"v1a")
      (r2 / "spec_Rev1_20260501_draft.pdf").write_bytes(b"v1b")
      rep2 = scan_workspace(r2)
      self.assertFalse(rep2.revision_groups[0].ambiguous)
      self.assertEqual(
          rep2.revision_groups[0].latest_candidate, "spec_Rev1_20260501.pdf"
      )


class TestProvenance(unittest.TestCase):

  def test_roundtrip_and_conflict_detection(self):
    store = ProvenanceStore()
    store.add(
        SourceRecord(
            record_id="P1",
            label="Yield Strength Steel",
            value=250,
            unit="MPa",
            file_path="specs/materials_Rev1.pdf",
            location="page 4",
            raw_text="fy = 250 MPa",
            revision="Rev 1",
        )
    )
    store.add(
        SourceRecord(
            record_id="P2",
            label="Yield Strength Steel",
            value=345,
            unit="MPa",
            file_path="specs/materials_Rev2.pdf",
            location="page 4",
            raw_text="fy = 345 MPa (updated)",
            revision="Rev 2",
        )
    )
    conflicts = store.detect_conflicts()
    self.assertEqual(len(conflicts), 1)
    self.assertEqual(conflicts[0]["label"], "yield strength steel")

    with tempfile.TemporaryDirectory() as tmp:
      out = Path(tmp) / "prov.json"
      store.save(out)
      reloaded = ProvenanceStore.load(out)
      self.assertEqual(reloaded.get("P2").value, 345)
      self.assertIn(
          "specs/materials_Rev2.pdf (page 4, Rev 2)", reloaded.compact_table()
      )

  def test_rejects_missing_location(self):
    store = ProvenanceStore()
    with self.assertRaises(ValueError):
      store.add(
          SourceRecord(
              record_id="BAD",
              label="Load",
              value=10,
              unit="kN",
              file_path="a.pdf",
              location="",
              raw_text="10 kN",
          )
      )


if __name__ == "__main__":
  unittest.main()
