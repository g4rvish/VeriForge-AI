"""Document text extraction with stdlib-first parsers and honest fallbacks.

Supported formats:
- Plain text / markdown / JSON / YAML / code / logs (UTF-8 with fallback)
- CSV / TSV (structured rows with line-numbered locations)
- DOCX (uses python-docx if installed, else stdlib zipfile + XML parser)
- XLSX / XLSM (uses openpyxl if installed, else stdlib zipfile + sharedStrings/sheet XML)
- PDF (uses pypdf, pymupdf/fitz, or `pdftotext` if available; reports clear fallback otherwise)
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET
import zipfile


@dataclass
class ExtractedChunk:
  """A chunk of extracted text tagged with its exact file location."""

  file_path: str
  location: str
  text: str


@dataclass
class ExtractionResult:
  """Result of extracting text from one document."""

  file_path: str
  method: str
  ok: bool
  chunks: list[ExtractedChunk] = field(default_factory=list)
  error: str | None = None

  def full_text(self, max_chars: int | None = None) -> str:
    joined = "\n\n".join(f"[{c.location}]\n{c.text}" for c in self.chunks)
    if max_chars is not None and len(joined) > max_chars:
      return joined[:max_chars] + f"\n... [truncated at {max_chars:,} chars]"
    return joined


def _read_text_with_fallback(path: Path) -> str:
  raw = path.read_bytes()
  for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
    try:
      return raw.decode(enc)
    except UnicodeDecodeError:
      continue
  return raw.decode("utf-8", errors="replace")


def _extract_plain(path: Path, rel_path: str, chunk_lines: int = 80) -> ExtractionResult:
  text = _read_text_with_fallback(path)
  lines = text.splitlines()
  chunks = []
  for start in range(0, max(1, len(lines)), chunk_lines):
    end = min(len(lines), start + chunk_lines)
    body = "\n".join(lines[start:end])
    if body.strip():
      chunks.append(
          ExtractedChunk(
              file_path=rel_path,
              location=f"lines {start + 1}-{end}",
              text=body,
          )
      )
  return ExtractionResult(file_path=rel_path, method="plain", ok=True, chunks=chunks)


def _extract_csv(path: Path, rel_path: str, delimiter: str, chunk_rows: int = 50) -> ExtractionResult:
  text = _read_text_with_fallback(path)
  reader = csv.reader(text.splitlines(), delimiter=delimiter)
  rows = list(reader)
  if not rows:
    return ExtractionResult(file_path=rel_path, method="csv", ok=True, chunks=[])
  header = rows[0]
  data_rows = rows[1:]
  chunks = []
  for start in range(0, max(1, len(data_rows)), chunk_rows):
    batch = data_rows[start : start + chunk_rows]
    lines = [" | ".join(header)] + [" | ".join(r) for r in batch]
    end_row = start + len(batch) + 1
    chunks.append(
        ExtractedChunk(
            file_path=rel_path,
            location=f"rows 1,{start + 2}-{end_row}" if batch else "row 1",
            text="\n".join(lines),
        )
    )
  return ExtractionResult(file_path=rel_path, method="csv", ok=True, chunks=chunks)


def _extract_docx_stdlib(path: Path, rel_path: str) -> ExtractionResult:
  ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
  with zipfile.ZipFile(path) as zf:
    if "word/document.xml" not in zf.namelist():
      return ExtractionResult(
          file_path=rel_path,
          method="docx-stdlib",
          ok=False,
          error="missing word/document.xml inside DOCX archive",
      )
    root = ET.fromstring(zf.read("word/document.xml"))
  paragraphs: list[str] = []
  for p in root.findall(".//w:body/w:p", ns):
    texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
    joined = "".join(texts).strip()
    if joined:
      paragraphs.append(joined)
  tables: list[str] = []
  for t_idx, tbl in enumerate(root.findall(".//w:body/w:tbl", ns), start=1):
    t_lines = []
    for row in tbl.findall("./w:tr", ns):
      cells = []
      for cell in row.findall("./w:tc", ns):
        c_text = " ".join(
            t.text for t in cell.findall(".//w:t", ns) if t.text
        ).strip()
        cells.append(c_text)
      t_lines.append(" | ".join(cells))
    if t_lines:
      tables.append(f"Table {t_idx}:\n" + "\n".join(t_lines))

  chunks = []
  if paragraphs:
    for i in range(0, len(paragraphs), 40):
      batch = paragraphs[i : i + 40]
      chunks.append(
          ExtractedChunk(
              file_path=rel_path,
              location=f"paragraphs {i + 1}-{i + len(batch)}",
              text="\n".join(batch),
          )
      )
  for idx, tbl_text in enumerate(tables, start=1):
    chunks.append(
        ExtractedChunk(file_path=rel_path, location=f"table {idx}", text=tbl_text)
    )
  return ExtractionResult(
      file_path=rel_path, method="docx-stdlib", ok=True, chunks=chunks
  )


def _extract_docx(path: Path, rel_path: str) -> ExtractionResult:
  try:
    import docx  # type: ignore
  except ImportError:
    return _extract_docx_stdlib(path, rel_path)
  doc = docx.Document(str(path))
  chunks = []
  paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
  for i in range(0, len(paras), 40):
    batch = paras[i : i + 40]
    chunks.append(
        ExtractedChunk(
            file_path=rel_path,
            location=f"paragraphs {i + 1}-{i + len(batch)}",
            text="\n".join(batch),
        )
    )
  for t_idx, tbl in enumerate(doc.tables, start=1):
    rows = [" | ".join(c.text.strip() for c in r.cells) for r in tbl.rows]
    if rows:
      chunks.append(
          ExtractedChunk(
              file_path=rel_path,
              location=f"table {t_idx}",
              text="\n".join(rows),
          )
      )
  return ExtractionResult(
      file_path=rel_path, method="python-docx", ok=True, chunks=chunks
  )


def _extract_xlsx_stdlib(path: Path, rel_path: str) -> ExtractionResult:
  ns_main = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
  ns_rel = {"r": "http://schemas.openxmlformats.org/package/2006/relationships"}
  with zipfile.ZipFile(path) as zf:
    names = set(zf.namelist())
    shared: list[str] = []
    if "xl/sharedStrings.xml" in names:
      sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
      for si in sroot.findall(".//m:si", ns_main):
        shared.append("".join(t.text or "" for t in si.findall(".//m:t", ns_main)))

    sheet_map: list[tuple[str, str]] = []
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
      wb = ET.fromstring(zf.read("xl/workbook.xml"))
      rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
      rid_to_target = {
          el.attrib["Id"]: el.attrib["Target"].lstrip("/")
          for el in rels.findall(".//r:Relationship", ns_rel)
          if "Id" in el.attrib and "Target" in el.attrib
      }
      for sh in wb.findall(".//m:sheets/m:sheet", ns_main):
        sname = sh.attrib.get("name", "Sheet")
        rid = sh.attrib.get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id",
            "",
        )
        target = rid_to_target.get(rid, "")
        if target and not target.startswith("xl/"):
          target = f"xl/{target}"
        if target in names:
          sheet_map.append((sname, target))
    if not sheet_map:
      sheet_map = [
          (Path(n).stem, n)
          for n in sorted(names)
          if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
      ]

    chunks = []
    for sname, spath in sheet_map:
      root = ET.fromstring(zf.read(spath))
      rows_out = []
      for row in root.findall(".//m:sheetData/m:row", ns_main):
        rnum = row.attrib.get("r", "?")
        vals = []
        for c in row.findall("./m:c", ns_main):
          ref = c.attrib.get("r", "")
          ctype = c.attrib.get("t", "")
          f_el = c.find("./m:f", ns_main)
          v_el = c.find("./m:v", ns_main)
          is_el = c.find("./m:is", ns_main)
          if ctype == "s" and v_el is not None and v_el.text is not None:
            idx = int(v_el.text)
            val = shared[idx] if idx < len(shared) else v_el.text
          elif ctype == "inlineStr" and is_el is not None:
            val = "".join(t.text or "" for t in is_el.findall(".//m:t", ns_main))
          elif v_el is not None and v_el.text is not None:
            val = v_el.text
          else:
            val = ""
          if f_el is not None and f_el.text:
            val = f"{val} [={f_el.text}]"
          if val:
            vals.append(f"{ref}:{val}")
        if vals:
          rows_out.append(f"r{rnum}: " + " | ".join(vals))
      if rows_out:
        chunks.append(
            ExtractedChunk(
                file_path=rel_path,
                location=f"sheet {sname}",
                text="\n".join(rows_out),
            )
        )
  return ExtractionResult(
      file_path=rel_path, method="xlsx-stdlib", ok=True, chunks=chunks
  )


def _extract_xlsx(path: Path, rel_path: str) -> ExtractionResult:
  try:
    import openpyxl  # type: ignore
  except ImportError:
    return _extract_xlsx_stdlib(path, rel_path)
  wb_val = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
  wb_frm = openpyxl.load_workbook(str(path), data_only=False, read_only=True)
  chunks = []
  try:
    for sname in wb_val.sheetnames:
      ws_v = wb_val[sname]
      ws_f = wb_frm[sname]
      lines = []
      for r_idx, (rv, rf) in enumerate(
          zip(ws_v.iter_rows(values_only=True), ws_f.iter_rows(values_only=True)),
          start=1,
      ):
        cells = []
        for c_idx, (v, f) in enumerate(zip(rv, rf), start=1):
          if v is None and f is None:
            continue
          if isinstance(f, str) and f.startswith("="):
            cells.append(f"C{c_idx}:{v} [{f}]")
          else:
            cells.append(f"C{c_idx}:{v}")
        if cells:
          lines.append(f"r{r_idx}: " + " | ".join(cells))
      if lines:
        chunks.append(
            ExtractedChunk(
                file_path=rel_path,
                location=f"sheet {sname}",
                text="\n".join(lines),
            )
        )
  finally:
    wb_val.close()
    wb_frm.close()
  return ExtractionResult(
      file_path=rel_path, method="openpyxl", ok=True, chunks=chunks
  )


def _extract_pdf(path: Path, rel_path: str) -> ExtractionResult:
  try:
    import pypdf  # type: ignore

    reader = pypdf.PdfReader(str(path))
    chunks = []
    for idx, page in enumerate(reader.pages, start=1):
      text = (page.extract_text() or "").strip()
      if text:
        chunks.append(
            ExtractedChunk(file_path=rel_path, location=f"page {idx}", text=text)
        )
    return ExtractionResult(
        file_path=rel_path, method="pypdf", ok=True, chunks=chunks
    )
  except ImportError:
    pass

  if shutil.which("pdftotext"):
    proc = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
      pages = proc.stdout.split("\f")
      chunks = [
          ExtractedChunk(
              file_path=rel_path, location=f"page {i}", text=p.strip()
          )
          for i, p in enumerate(pages, start=1)
          if p.strip()
      ]
      return ExtractionResult(
          file_path=rel_path, method="pdftotext", ok=True, chunks=chunks
      )
    return ExtractionResult(
        file_path=rel_path,
        method="pdftotext",
        ok=False,
        error=proc.stderr.strip() or f"pdftotext exited {proc.returncode}",
    )

  return ExtractionResult(
      file_path=rel_path,
      method="none",
      ok=False,
      error=(
          "No PDF extractor available (install pypdf or pdftotext, "
          "or use the task's document MCP server)."
      ),
  )


def extract_file(path: str | Path, rel_path: str | None = None) -> ExtractionResult:
  """Extracts text chunks from `path`, tagging every chunk with its location."""
  p = Path(path)
  label = rel_path or p.name
  ext = p.suffix.lower()
  try:
    if not p.is_file():
      return ExtractionResult(
          file_path=label, method="none", ok=False, error=f"File not found: {p}"
      )
    if ext == ".csv":
      return _extract_csv(p, label, delimiter=",")
    if ext == ".tsv":
      return _extract_csv(p, label, delimiter="\t")
    if ext == ".docx":
      return _extract_docx(p, label)
    if ext in (".xlsx", ".xlsm"):
      return _extract_xlsx(p, label)
    if ext == ".pdf":
      return _extract_pdf(p, label)
    if ext in (
        ".txt",
        ".md",
        ".rst",
        ".log",
        ".json",
        ".yaml",
        ".yml",
        ".xml",
        ".toml",
        ".ini",
        ".py",
        ".m",
        ".cpp",
        ".c",
        ".h",
        ".sh",
    ):
      return _extract_plain(p, label)
    return ExtractionResult(
        file_path=label,
        method="unsupported",
        ok=False,
        error=(
            f"Unsupported binary/specialty format {ext!r}; use a dedicated "
            "CLI/CAD/MCP tool."
        ),
    )
  except Exception as exc:  # pylint: disable=broad-except
    return ExtractionResult(
        file_path=label, method="error", ok=False, error=str(exc)
    )
