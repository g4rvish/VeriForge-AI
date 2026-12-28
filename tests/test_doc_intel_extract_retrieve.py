"""Offline unit tests for document extractors and BM25 keyword retrieval."""

from pathlib import Path
import tempfile
import unittest
import zipfile

from veriforge.doc_intel.extractors import ExtractedChunk, extract_file
from veriforge.doc_intel.retrieval import KeywordIndex


def _make_minimal_docx(path: Path, paragraphs: list[str]) -> None:
  body = "".join(
      f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs
  )
  xml = (
      '<?xml version="1.0" encoding="UTF-8"?>'
      '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
      f"<w:body>{body}</w:body></w:document>"
  )
  with zipfile.ZipFile(path, "w") as zf:
    zf.writestr("word/document.xml", xml)


def _make_minimal_xlsx(path: Path) -> None:
  workbook = (
      '<?xml version="1.0" encoding="UTF-8"?>'
      '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
      '<sheets><sheet name="Loads" sheetId="1" r:id="rId1"/></sheets></workbook>'
  )
  rels = (
      '<?xml version="1.0" encoding="UTF-8"?>'
      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>'
  )
  shared = (
      '<?xml version="1.0" encoding="UTF-8"?>'
      '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
      "<si><t>Dead Load</t></si><si><t>kN</t></si></sst>"
  )
  sheet1 = (
      '<?xml version="1.0" encoding="UTF-8"?>'
      '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
      "<sheetData>"
      '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1"><v>120.5</v></c>'
      '<c r="C1" t="s"><v>1</v></c></row>'
      "</sheetData></worksheet>"
  )
  with zipfile.ZipFile(path, "w") as zf:
    zf.writestr("xl/workbook.xml", workbook)
    zf.writestr("xl/_rels/workbook.xml.rels", rels)
    zf.writestr("xl/sharedStrings.xml", shared)
    zf.writestr("xl/worksheets/sheet1.xml", sheet1)


class TestExtractorsAndRetrieval(unittest.TestCase):

  def test_extract_csv_and_plain(self):
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp)
      csv_path = root / "materials.csv"
      csv_path.write_text("Material,Fy_MPa\nA36,250\nA992,345\n", encoding="utf-8")
      res = extract_file(csv_path, "data/materials.csv")
      self.assertTrue(res.ok)
      self.assertIn("A992 | 345", res.full_text())
      self.assertEqual(res.chunks[0].location, "rows 1,2-3")

      txt_path = root / "notes.md"
      txt_path.write_text("# Design Basis\nMax deflection L/360.\n", encoding="utf-8")
      res_txt = extract_file(txt_path, "notes.md")
      self.assertTrue(res_txt.ok)
      self.assertIn("L/360", res_txt.full_text())

  def test_extract_docx_stdlib(self):
    with tempfile.TemporaryDirectory() as tmp:
      p = Path(tmp) / "memo.docx"
      _make_minimal_docx(p, ["Project VeriForge Memo", "Seismic category D required."])
      res = extract_file(p, "memo.docx")
      self.assertTrue(res.ok)
      self.assertIn("Seismic category D required.", res.full_text())

  def test_extract_xlsx_stdlib(self):
    with tempfile.TemporaryDirectory() as tmp:
      p = Path(tmp) / "loads.xlsx"
      _make_minimal_xlsx(p)
      res = extract_file(p, "loads.xlsx")
      self.assertTrue(res.ok)
      self.assertEqual(res.chunks[0].location, "sheet Loads")
      self.assertIn("A1:Dead Load", res.full_text())
      self.assertIn("B1:120.5", res.full_text())

  def test_bm25_retrieval_ranks_relevant_chunk_first(self):
    idx = KeywordIndex()
    idx.add_chunks([
        ExtractedChunk("site.md", "lines 1-5", "Parking layout and asphalt slope."),
        ExtractedChunk("steel.md", "lines 1-5", "Beam W18x35 yield strength 345 MPa."),
        ExtractedChunk("drainage.md", "lines 1-5", "Stormwater culvert diameter 900 mm."),
    ])
    hits = idx.search("beam yield strength MPa", top_k=2)
    self.assertGreaterEqual(len(hits), 1)
    self.assertEqual(hits[0].chunk.file_path, "steel.md")


if __name__ == "__main__":
  unittest.main()
