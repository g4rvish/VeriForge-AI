"""Deterministic deliverable format & location probe for real task containers.

Built directly from VeriForge AI's empirical failure analysis on
`roof-deck-design` (where an LLM wrote 163-byte plain text to `/filesystem/
deck_design.xlsx` instead of a real OOXML workbook inside `workdir`).

Generates a self-contained Python snippet executed inside the task container
via `session.exec()` (zero external packages required).
"""

from __future__ import annotations

import difflib
import json
import posixpath
import re
from typing import Any

# Generic absolute/relative deliverable paths mentioned in a task prompt
# (e.g., `/filesystem/proj/output/submission.zip` or `output/report.xlsx`).
_EXPECTED_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_.\-/])((?:/[A-Za-z0-9_.\-]+)+|(?:[A-Za-z0-9_.\-]+/)+[A-Za-z0-9_.\-]+)"
    r"\.(zip|xlsx|xlsm|docx|pptx|pdf|dxf|ifc|csv|json)\b",
    re.IGNORECASE,
)


def extract_expected_deliverable_paths(
    instruction: str, workdir: str = ""
) -> list[str]:
  """Extracts unique explicit deliverable paths mentioned in `instruction`.

  Ignores obvious input/reference/project source paths when a line describes
  reading/opening inputs, and deduplicates while preserving order.
  """
  if not instruction:
    return []
  found: list[str] = []
  seen: set[str] = set()
  # Prefer explicit output-oriented lines first, then scan all lines.
  lines = instruction.splitlines()
  output_lines = [
      ln for ln in lines
      if re.search(r"\b(output|deliver|deliverable|submit|submission|save|write|create|produce|package|zip|export|place)\b", ln, re.I)
      and not re.search(r"\b(read from|input folder|given in|located in|reference)\b", ln, re.I)
  ]
  for ln in output_lines:
    for m in _EXPECTED_PATH_RE.finditer(ln):
      raw = f"{m.group(1)}.{m.group(2)}"
      if "/inputs/" in raw.lower() or raw.lower().startswith("inputs/"):
        continue
      if not raw.startswith("/") and not workdir:
        continue
      resolved = raw if raw.startswith("/") else posixpath.normpath(posixpath.join(workdir, raw))
      if resolved not in seen:
        seen.add(resolved)
        found.append(resolved)
  return found[:20]


def check_expected_deliverable_paths(
    expected_paths: list[str],
    probe: dict[str, Any],
) -> list[str]:
  """Flags explicitly requested paths missing from disk, hinting at misplaced copies."""
  if not expected_paths:
    return []
  present_files = {
      str(f.get("path")): int(f.get("size", 0))
      for f in (probe.get("files") or [])
      if f.get("path")
  }
  by_basename: dict[str, list[str]] = {}
  for path, size in present_files.items():
    if size > 0:
      by_basename.setdefault(posixpath.basename(path).lower(), []).append(path)

  issues: list[str] = []
  for exp in expected_paths:
    # Skip exact match if present and non-empty.
    if present_files.get(exp, 0) > 0:
      continue
    # Only flag absolute paths (relative names without a known prefix can be ambiguous
    # if the prompt mentions both a nested subfolder and basename).
    if not exp.startswith("/"):
      continue
    base = posixpath.basename(exp).lower()
    alts = [p for p in by_basename.get(base, []) if p != exp]
    if alts:
      issues.append(
          f"WRONG OUTPUT PATH: expected {exp}, which does NOT exist on disk! "
          f"Found {alts[:3]} instead — copy/write the verified deliverables to the exact required path {exp}."
      )
    else:
      issues.append(
          f"MISSING REQUIRED OUTPUT PATH: {exp} was not found inside the container (or is 0 bytes)."
      )
  return issues


_DELIV_EXT_PAT = r"(?:zip|xlsx|xlsm|docx|pptx|pdf|dxf|ifc|csv|json|md)"
_REQUIRED_FILENAME_RE = re.compile(
    rf"(?:"
    rf"\b(?:named|called|titled|filename|file\s+name|as|to)\s+[`\"']?([A-Za-z0-9][A-Za-z0-9_.\-/]*\.{_DELIV_EXT_PAT})[`\"']?"
    rf"|\b(?:deliver|deliverable|submit|submission|output|save|write|create|produce|export|package)\s+(?:the\s+(?:file\s+)?)?[`\"']?([A-Za-z0-9][A-Za-z0-9_.\-/]*\.{_DELIV_EXT_PAT})[`\"']?"
    rf")",
    re.IGNORECASE,
)


def extract_required_filenames(instruction: str) -> list[str]:
  """Extracts exact bare deliverable filenames explicitly requested in `instruction`.

  Catches prompts like:
    'Return your work as a single Word document named Report_Final.docx'
  while skipping obvious input/reference/template lines.
  """
  if not instruction:
    return []
  found: list[str] = []
  seen: set[str] = set()
  for ln in instruction.splitlines():
    if re.search(
        r"\b(read from|input folder|input file|given in|located in|attached|provided|reference|template|review the)\b",
        ln,
        re.I,
    ) and not re.search(r"\b(named|called|titled|save as|write to|deliver|return your work)\b", ln, re.I):
      continue
    for m in _REQUIRED_FILENAME_RE.finditer(ln):
      raw = (m.group(1) or m.group(2) or "").strip()
      if not raw or "/inputs/" in raw.lower() or raw.lower().startswith("inputs/"):
        continue
      base = posixpath.basename(raw)
      if base and base not in seen:
        seen.add(base)
        found.append(base)
  return found[:20]


def check_required_filenames(
    required_names: list[str],
    probe: dict[str, Any],
    already_flagged_basenames: set[str] | None = None,
    fallback_workdir: str = "",
    baseline_hashes: dict[str, str] | None = None,
) -> list[str]:
  """Flags missing exact-case deliverable filenames and suggests closest near-misses."""
  if not required_names:
    return []
  misplaced_paths = {str(m.get("path")) for m in (probe.get("misplaced") or []) if m.get("path")}
  skip = {b.lower() for b in (already_flagged_basenames or set())}

  present_by_base: dict[str, list[str]] = {}
  hash_by_path: dict[str, str] = {}
  all_paths: list[str] = []
  for f in (probe.get("files") or []):
    path = str(f.get("path") or "")
    size = int(f.get("size", 0))
    if not path or size <= 0 or path in misplaced_paths:
      continue
    base = posixpath.basename(path)
    present_by_base.setdefault(base, []).append(path)
    all_paths.append(path)
    if f.get("sha256"):
      hash_by_path[path] = str(f["sha256"])

  def _is_unchanged_input(p: str) -> bool:
    if "_v1" in posixpath.basename(p).lower():
      return True
    if not baseline_hashes:
      return False
    base_h = baseline_hashes.get(p)
    if base_h is None:
      return False
    cur_h = hash_by_path.get(p)
    if cur_h is None:
      return False
    return cur_h == base_h

  issues: list[str] = []
  for req in required_names:
    if req.lower() in skip:
      continue
    if req in present_by_base:
      continue
    req_ext = posixpath.splitext(req)[1].lower()
    same_ext_bases = sorted({
        posixpath.basename(p) for p in all_paths
        if posixpath.splitext(p)[1].lower() == req_ext
    })
    near = difflib.get_close_matches(req, same_ext_bases, n=2, cutoff=0.6)
    if near:
      near_paths = [p for nb in near for p in present_by_base.get(nb, [])][:3]
      wd = str(probe.get("workdir") or fallback_workdir or "").rstrip("/")
      dest = f"{wd}/{req}" if wd else req
      generated_near = [p for p in near_paths if not _is_unchanged_input(p)]
      if generated_near:
        src_pick = generated_near[0]
        issues.append(
            f"MISSING REQUIRED FILENAME: exact file '{req}' was NOT found inside workdir (or is 0 bytes)! "
            f"Closest generated/revised match: {generated_near}. "
            f"EXACT FIX: run `cp \"{src_pick}\" \"{dest}\"` (do NOT run chmod and do NOT overwrite any input or *_v1 reference file)."
        )
      else:
        issues.append(
            f"MISSING REQUIRED FILENAME: exact file '{req}' was NOT found inside workdir (or is 0 bytes)! "
            f"Only unchanged input/reference file(s) matched: {near_paths}. "
            f"DO NOT copy unchanged input templates merely to satisfy filename checks — generate a genuinely new or revised deliverable at \"{dest}\"."
        )
    else:
      issues.append(
          f"MISSING REQUIRED FILENAME: exact file '{req}' was NOT found inside workdir (or is 0 bytes)."
      )
  return issues

# Pure-stdlib Python probe run inside the task container.
PROBE_SCRIPT = r"""
import json, os, pathlib, re, sys, zipfile

workdir = pathlib.Path(sys.argv[1])
skip_unchanged_hashes = {}
if len(sys.argv) > 2 and sys.argv[2]:
    try:
        skip_unchanged_hashes = json.loads(sys.argv[2])
    except Exception:
        skip_unchanged_hashes = {}.resolve()
results = {"workdir": str(workdir), "files": [], "misplaced": [], "issues": [], "warnings": [], "validators": {}}

import csv as _csv, io as _io, tempfile as _tempfile

_PLACEHOLDER_RE = re.compile(r"^(?:tbd|todo|n/a|na|none|null|pending|\?+|-+)$", re.IGNORECASE)
_ERR_TOKENS = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#NUM!")

def _audit_register_csv(label: str, raw_txt: str, results: dict):
    try:
        rows = list(_csv.reader(_io.StringIO(raw_txt)))
    except Exception as exc:
        results["issues"].append(f"UNREADABLE REGISTER CSV {label}: {exc}")
        return
    if len(rows) <= 1:
        results["issues"].append(f"EMPTY CONSTRAINT REGISTER CSV {label}: 0 data rows found.")
        return
    header = [h.strip().lower() for h in rows[0]]
    body = [r for r in rows[1:] if any(c.strip() for c in r)]
    if not body:
        results["issues"].append(f"EMPTY CONSTRAINT REGISTER CSV {label}: all data rows are blank.")
        return
    key_cols = [
        i for i, h in enumerate(header)
        if any(k in h for k in ("status", "actual", "expected", "limit", "citation", "source", "evidence", "check", "pass", "result"))
    ]
    if key_cols:
        placeholder_rows = 0
        status_cols = [i for i, h in enumerate(header) if "status" in h or "result" in h]
        actual_cols = [i for i, h in enumerate(header) if "actual" in h or "value" in h]
        cite_cols = [i for i, h in enumerate(header) if "citation" in h or "source" in h or "evidence" in h]
        check_cols = status_cols + actual_cols + cite_cols
        for r in body:
            vals = [r[i].strip() for i in (check_cols or key_cols) if i < len(r)]
            if check_cols:
                if any(not v or _PLACEHOLDER_RE.match(v) for v in vals):
                    placeholder_rows += 1
            elif vals and all(not v or _PLACEHOLDER_RE.match(v) for v in vals):
                placeholder_rows += 1
        if placeholder_rows > 0:
            results["issues"].append(
                f"INCOMPLETE REGISTER CSV {label}: {placeholder_rows}/{len(body)} row(s) have only blank/placeholder values in key columns."
            )

def _audit_ifc_file(label: str, path_obj: pathlib.Path, rec: dict, results: dict):
    try:
        import ifcopenshell
        import ifcopenshell.validate
    except Exception as exc:
        results["validators"]["ifcopenshell"] = "unavailable"
        results["warnings"].append(
            f"VALIDATOR UNAVAILABLE (ifcopenshell): IFC schema/EXPRESS validation NOT performed on {label} ({exc})."
        )
        return
    results["validators"]["ifcopenshell"] = getattr(ifcopenshell, "__version__", "installed")
    try:
        model = ifcopenshell.open(str(path_obj))
        logger = ifcopenshell.validate.json_logger()
        try:
            ifcopenshell.validate.validate(model, logger, express_rules=True)
        except (ImportError, ModuleNotFoundError) as exc:
            # e.g. ifcopenshell 0.8.5 requires optional _pytest for express_rules=True.
            results["validators"]["ifcopenshell"] = f"{results['validators']['ifcopenshell']} (no-express-rules)"
            results["warnings"].append(
                f"VALIDATOR UNAVAILABLE (ifcopenshell express_rules): skipped EXPRESS rules on {label} ({exc})."
            )
            logger = ifcopenshell.validate.json_logger()
            ifcopenshell.validate.validate(model, logger, express_rules=False)
        errs = list(getattr(logger, "statements", []) or [])
        if errs:
            first = str(errs[0].get("message", errs[0]))[:160] if isinstance(errs[0], dict) else str(errs[0])[:160]
            results["issues"].append(
                f"IFC SCHEMA ERROR in {label}: {len(errs)} EXPRESS violation(s), first: {first}"
            )
        try:
            phys_elems = list(model.by_type("IfcElement") or [])
        except Exception:
            phys_elems = []
        try:
            dist_elems = list(model.by_type("IfcDistributionElement") or [])
        except Exception:
            dist_elems = []
        # Context-aware check: legitimate coordination/grid/annotation IFCs may have 0 IfcElement.
        non_spatial_count = 0
        for _ifc_t in ("IfcGrid", "IfcAnnotation", "IfcOpeningElement", "IfcSpatialZone", "IfcZone", "IfcProxy"):
            try:
                non_spatial_count += len(list(model.by_type(_ifc_t) or []))
            except Exception:
                pass
        rec["ifc_elements"] = len(phys_elems)
        rec["ifc_dist_elements"] = len(dist_elems)
        rec["ifc_non_spatial"] = non_spatial_count
        norm_lbl = label.replace("\\", "/").lower()
        is_deliv = ("/output/" in norm_lbl or "!" in norm_lbl or not any(
            seg in norm_lbl for seg in ("/project/", "/inputs/", "/reference/")
        ))
        if is_deliv and len(phys_elems) == 0:
            if non_spatial_count == 0:
                results["issues"].append(
                    f"EMPTY/SKELETON IFC MODEL in {label}: 0 IfcElement and 0 grid/annotation/zone objects found (a schema-valid empty model is NOT a valid engineering solution)."
                )
            else:
                results["warnings"].append(
                    f"IFC HAS NO IfcElement ({non_spatial_count} grid/annotation/zone object(s) present) in {label}: verify whether physical/distribution elements are required."
                )
    except (ImportError, ModuleNotFoundError) as exc:
        results["warnings"].append(
            f"VALIDATOR UNAVAILABLE (ifcopenshell): IFC validation skipped on {label} ({exc})."
        )
    except Exception as exc:
        results["issues"].append(f"IFC VALIDATION ERROR in {label}: {str(exc)[:180]}")

def _audit_dxf_file(label: str, path_obj: pathlib.Path, rec: dict, results: dict):
    try:
        import ezdxf
    except Exception as exc:
        results["validators"]["ezdxf"] = "unavailable"
        results["warnings"].append(
            f"VALIDATOR UNAVAILABLE (ezdxf): DXF layer/entity validation NOT performed on {label} ({exc})."
        )
        return
    results["validators"]["ezdxf"] = getattr(ezdxf, "__version__", "installed")
    try:
        doc = ezdxf.readfile(str(path_obj))
        msp = doc.modelspace()
        layers = {}
        text_ents = 0
        geom_ents = 0
        for ent in msp:
            ly = ent.dxf.layer if ent.dxf.hasattr("layer") else "0"
            layers[ly] = layers.get(ly, 0) + 1
            dt = ent.dxftype()
            if dt in ("TEXT", "MTEXT", "ATTRIB", "ATTDEF", "INSERT", "ACAD_TABLE"):
                text_ents += 1
            elif dt in ("LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "SOLID", "HATCH", "SPLINE"):
                geom_ents += 1
        total_ents = sum(layers.values())
        rec["dxf_entities"] = total_ents
        rec["dxf_text_entities"] = text_ents
        rec["dxf_layers"] = dict(sorted(layers.items(), key=lambda kv: -kv[1])[:12])
        norm_dxf_lbl = label.replace("\\", "/").lower()
        is_dxf_deliv = ("/output/" in norm_dxf_lbl or "!" in norm_dxf_lbl)
        if total_ents == 0:
            results["issues"].append(f"EMPTY DXF MODELSPACE in {label}: 0 entities found.")
        elif is_dxf_deliv and "schedule" in pathlib.Path(label.split("!")[-1]).name.lower() and text_ents < 2:
            if geom_ents >= 10:
                results["warnings"].append(
                    f"SCHEDULE DXF HAS LOW TEXT COUNT in {label}: {text_ents} text/table/block entity(ies), {geom_ents} geometry entity(ies) — verify tabular labels are not missing."
                )
            else:
                results["issues"].append(
                    f"EMPTY SCHEDULE DXF in {label}: only {text_ents} TEXT/MTEXT/ATTRIB/INSERT/ACAD_TABLE entity(ies) and {geom_ents} geometry entity(ies)."
                )
    except Exception as exc:
        results["issues"].append(f"INVALID/UNREADABLE DXF in {label}: {str(exc)[:180]}")

def _audit_zip_members(zip_path: pathlib.Path, zf: zipfile.ZipFile, names: list, results: dict):
    max_checked = 60
    for zmember in names[:max_checked]:
        if zmember.endswith("/"):
            continue
        low = zmember.lower()
        try:
            info = zf.getinfo(zmember)
            if info.file_size == 0:
                results["issues"].append(f"EMPTY ZIP MEMBER in {zip_path}: '{zmember}' is 0 bytes.")
                continue
            if info.file_size > 25_000_000:
                continue
            if low.endswith((".xlsx", ".xlsm", ".docx", ".pptx")):
                data = zf.read(zmember)
                if not data.startswith(b"PK\x03\x04"):
                    results["issues"].append(
                        f"INVALID OOXML INSIDE ZIP {zip_path}: '{zmember}' is not a real binary Office file."
                    )
                    continue
                with zipfile.ZipFile(_io.BytesIO(data)) as inner:
                    if inner.testzip():
                        results["issues"].append(f"CORRUPT OOXML INSIDE ZIP {zip_path}: '{zmember}'")
                    elif low.endswith((".xlsx", ".xlsm")):
                        for sn in inner.namelist():
                            if sn.startswith("xl/worksheets/sheet") and sn.endswith(".xml"):
                                stxt = inner.read(sn).decode("utf-8", errors="ignore")
                                hits = [tok for tok in _ERR_TOKENS if tok in stxt]
                                if hits or ' t="e"' in stxt:
                                    results["issues"].append(
                                        f"EXCEL FORMULA ERROR INSIDE ZIP {zip_path} ('{zmember}' {sn}): {hits or ['t=e error cell']}"
                                    )
                                    break
                    elif low.endswith(".docx"):
                        if "word/document.xml" not in inner.namelist():
                            results["issues"].append(f"INVALID DOCX INSIDE ZIP {zip_path}: '{zmember}' missing word/document.xml")
                        else:
                            dtxt = inner.read("word/document.xml").decode("utf-8", errors="ignore")
                            plain = re.sub(r"<[^>]+>", "", dtxt).strip()
                            if len(plain) < 40:
                                results["issues"].append(f"EMPTY/STUB DOCX INSIDE ZIP {zip_path}: '{zmember}' ({len(plain)} chars)")
            elif low.endswith(".csv"):
                raw = zf.read(zmember).decode("utf-8-sig", errors="replace")
                bad_num = re.search(r'(?:^|[,:\s\[])(-?Infinity|NaN)(?:$|[,:\s\]])', raw)
                if bad_num:
                    results["issues"].append(
                        f"NUMERIC SANITY ERROR INSIDE ZIP {zip_path} ('{zmember}'): literal '{bad_num.group(1)}'"
                    )
                if "register" in os.path.basename(low):
                    _audit_register_csv(f"{zip_path}!{zmember}", raw, results)
            elif low.endswith(".json"):
                raw = zf.read(zmember).decode("utf-8-sig", errors="replace")
                json.loads(raw)
                bad_num = re.search(r'(?:^|[,:\s\[\{])(-?Infinity|NaN)(?:$|[,:\s\]\}])', raw)
                if bad_num:
                    results["issues"].append(
                        f"NUMERIC SANITY ERROR INSIDE ZIP {zip_path} ('{zmember}'): literal '{bad_num.group(1)}'"
                    )
            elif low.endswith(".dxf"):
                data = zf.read(zmember)
                with _tempfile.NamedTemporaryFile(suffix=".dxf", delete=True) as tmp:
                    tmp.write(data)
                    tmp.flush()
                    _audit_dxf_file(f"{zip_path}!{zmember}", pathlib.Path(tmp.name), {}, results)
            elif low.endswith(".ifc"):
                data = zf.read(zmember)
                if b"ISO-10303-21" not in data[:64]:
                    results["issues"].append(f"INVALID IFC INSIDE ZIP {zip_path}: '{zmember}' missing STEP header")
                else:
                    with _tempfile.NamedTemporaryFile(suffix=".ifc", delete=True) as tmp:
                        tmp.write(data)
                        tmp.flush()
                        _audit_ifc_file(f"{zip_path}!{zmember}", pathlib.Path(tmp.name), {}, results)
        except Exception as exc:
            results["issues"].append(f"ZIP MEMBER ERROR in {zip_path} ('{zmember}'): {str(exc)[:140]}")


def check_file(p: pathlib.Path, misplaced: bool = False):
    try:
        st = p.stat()
    except OSError:
        return
    size = st.st_size
    ext = p.suffix.lower()
    head = b""
    try:
        with p.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        pass
    rec = {"path": str(p), "size": size, "ext": ext}
    if 0 < size <= 25_000_000 and not misplaced:
        try:
            import hashlib as _hashlib
            _h = _hashlib.sha256()
            with p.open("rb") as _fh:
                for _chunk in iter(lambda: _fh.read(65536), b""):
                    _h.update(_chunk)
            rec["sha256"] = _h.hexdigest()[:16]
        except OSError:
            pass
    if misplaced:
        results["misplaced"].append(rec)
        results["issues"].append(f"MISPLACED deliverable outside workdir: {p} ({size} B)")
    if size == 0:
        results["issues"].append(f"EMPTY file (0 bytes): {p}")
    elif ext in (".xlsx", ".xlsm", ".docx", ".pptx"):
        norm_p = str(p).replace("\\", "/").lower()
        if not head.startswith(b"PK\x03\x04"):
            results["issues"].append(
                f"INVALID BINARY FORMAT: {p} ({size} B) is NOT a real {ext} ZIP/OOXML file (looks like plain text!). Generate it with Python (openpyxl/python-docx/python-pptx)."
            )
        else:
            try:
                with zipfile.ZipFile(p) as zf:
                    bad = zf.testzip()
                    if bad:
                        results["issues"].append(f"CORRUPT OOXML archive: {p} (bad member {bad})")
                    elif ext in (".xlsx", ".xlsm") and "/output/" in norm_p:
                        err_tokens = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#NUM!")
                        populated_cells = 0
                        sheet_count = 0
                        for zname in zf.namelist():
                            if zname.startswith("xl/worksheets/sheet") and zname.endswith(".xml"):
                                sheet_count += 1
                                data = zf.read(zname).decode("utf-8", errors="ignore")
                                populated_cells += len(re.findall(r"<(?:v|f|is)(?:\s[^>]*)?>", data))
                                hits = [tok for tok in err_tokens if tok in data]
                                if hits or ' t="e"' in data:
                                    results["issues"].append(
                                        f"EXCEL FORMULA ERROR in {p} ({zname}): {hits or ['t=e error cell']}"
                                    )
                                    break
                        rec["xlsx_cells"] = populated_cells
                        has_embedded_visual = any(
                            zn.startswith(("xl/charts/", "xl/drawings/")) and zn.endswith(".xml")
                            for zn in zf.namelist()
                        )
                        if sheet_count > 0 and populated_cells == 0:
                            if has_embedded_visual:
                                results["warnings"].append(
                                    f"WORKBOOK HAS 0 SHEET CELLS (embedded charts/drawings present) in {p}."
                                )
                            else:
                                results["issues"].append(
                                    f"EMPTY WORKBOOK in {p}: 0 populated cells across {sheet_count} worksheet(s)."
                                )
                    elif ext == ".docx":
                        if "word/document.xml" not in zf.namelist():
                            results["issues"].append(f"INVALID DOCX archive: {p} missing word/document.xml")
                        elif "/output/" in norm_p or not any(seg in norm_p for seg in ("/project/", "/inputs/", "/reference/", "/templates/")):
                            xml_txt = zf.read("word/document.xml").decode("utf-8", errors="ignore")
                            plain = re.sub(r"<[^>]+>", "", xml_txt).strip()
                            if len(plain) < 40:
                                results["issues"].append(f"EMPTY/STUB DOCX content in {p} ({len(plain)} text chars)")
            except Exception as exc:
                results["issues"].append(f"CORRUPT OOXML archive: {p} ({exc})")
    elif ext == ".pdf":
        if not head.startswith(b"%PDF-"):
            results["issues"].append(
                f"INVALID BINARY FORMAT: {p} ({size} B) does NOT start with %PDF-. Generate it with a real PDF library."
            )
    elif ext == ".zip":
        try:
            with zipfile.ZipFile(p) as zf:
                names = zf.namelist()
                if not names:
                    results["issues"].append(f"EMPTY ZIP archive (0 members): {p}")
                bad = zf.testzip()
                if bad:
                    results["issues"].append(f"CORRUPT ZIP archive: {p} (bad member {bad})")
                rec["members"] = names[:20]
                if not bad and names:
                    _audit_zip_members(p, zf, names, results)
        except Exception as exc:
            results["issues"].append(f"INVALID ZIP archive: {p} ({exc})")
    elif ext == ".py":
        try:
            import py_compile
            py_compile.compile(str(p), doraise=True)
            norm_py = str(p).replace("\\", "/").lower()
            if "/output/" in norm_py:
                py_txt = p.read_text(encoding="utf-8", errors="ignore")
                if "ifcopenshell" in py_txt:
                    rec["uses_ifcopenshell"] = True
                    if "validate" not in py_txt:
                        results["issues"].append(
                            f"IFC SCRIPT MISSING SCHEMA CHECK: {p} imports ifcopenshell but never calls "
                            "ifcopenshell.validate — run it to write an IFC and validate EXPRESS rules before finishing."
                        )
        except Exception as exc:
            results["issues"].append(f"PYTHON SYNTAX ERROR in {p}: {exc}")
    elif ext == ".json":
        norm_p = str(p).replace("\\", "/").lower()
        try:
            raw_json = p.read_text(encoding="utf-8-sig")
            json.loads(raw_json)
            if "/output/" in norm_p:
                bad_num = re.search(r'(?:^|[,:\s\[\{])(-?Infinity|NaN)(?:$|[,:\s\]\}])', raw_json)
                if bad_num:
                    results["issues"].append(
                        f"NUMERIC SANITY ERROR in {p}: found literal '{bad_num.group(1)}' in deliverable output."
                    )
        except Exception as exc:
            results["issues"].append(f"INVALID JSON in {p}: {exc}")
    elif ext == ".csv" and "/output/" in str(p).replace("\\", "/").lower():
        try:
            raw_txt = p.read_text(encoding="utf-8-sig", errors="replace")
            bad_num = re.search(r'(?:^|[,:\s\[])(-?Infinity|NaN)(?:$|[,:\s\]])', raw_txt)
            if bad_num:
                results["issues"].append(
                    f"NUMERIC SANITY ERROR in {p}: found literal '{bad_num.group(1)}' in deliverable output."
                )
            if "register" in p.name.lower():
                _audit_register_csv(str(p), raw_txt, results)
        except OSError:
            pass
    elif ext == ".ifc":
        try:
            norm_ifc = str(p).replace("\\", "/").lower()
            is_unchanged_input = (
                "/output/" not in norm_ifc
                and rec.get("sha256")
                and skip_unchanged_hashes.get(str(p)) == rec.get("sha256")
            )
            if not is_unchanged_input:
                ifc_head = p.read_bytes()[:64]
                if b"ISO-10303-21" not in ifc_head:
                    results["issues"].append(
                        f"INVALID IFC FORMAT: {p} ({size} B) does not start with ISO-10303-21 STEP header."
                    )
                elif "/output/" in norm_ifc or not any(
                    seg in norm_ifc for seg in ("/project/", "/inputs/", "/reference/")
                ):
                    _audit_ifc_file(str(p), p, rec, results)
        except OSError:
            pass
    elif ext == ".dxf":
        try:
            norm_dxf = str(p).replace("\\", "/").lower()
            is_unchanged_input = (
                "/output/" not in norm_dxf
                and rec.get("sha256")
                and skip_unchanged_hashes.get(str(p)) == rec.get("sha256")
            )
            if not is_unchanged_input:
                dxf_head = p.read_bytes()[:256]
                is_binary_dxf = dxf_head.startswith(b"AutoCAD Binary DXF")
                is_ascii_dxf = b"SECTION" in dxf_head.upper() or dxf_head.lstrip().startswith((b"0\r\n", b"0\n", b"999\r\n", b"999\n"))
                if not (is_binary_dxf or is_ascii_dxf):
                    results["issues"].append(
                        f"INVALID DXF FORMAT: {p} ({size} B) does not have a valid ASCII or binary DXF header."
                    )
                elif "/output/" in norm_dxf or not any(
                    seg in norm_dxf for seg in ("/project/", "/inputs/", "/reference/")
                ):
                    _audit_dxf_file(str(p), p, rec, results)
        except OSError:
            pass
    results["files"].append(rec)

DELIV_EXTS = {".xlsx", ".xlsm", ".docx", ".pptx", ".pdf", ".zip", ".dxf", ".ifc", ".csv", ".md", ".py", ".json"}
# Check files inside workdir (excluding obvious source subtrees if huge).
if workdir.exists():
    for root, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".venv", "project", "inputs")]
        for fn in files:
            fp = pathlib.Path(root) / fn
            if fp.suffix.lower() in DELIV_EXTS:
                check_file(fp, misplaced=False)

# Also check parent directory (e.g. /filesystem) for accidentally misplaced files.
parent = workdir.parent
if parent.exists() and str(parent) != "/":
    for fp in sorted(parent.iterdir()):
        if fp.is_file() and fp.suffix.lower() in DELIV_EXTS:
            check_file(fp, misplaced=True)

print(json.dumps(results))
"""


def parse_probe_output(raw_output: str) -> dict[str, Any]:
  """Parses JSON returned by `PROBE_SCRIPT`, failing gracefully if absent."""
  text = (raw_output or "").strip()
  if not text:
    return {"workdir": "", "files": [], "misplaced": [], "issues": [], "warnings": [], "validators": {}}
  for candidate in (text, text[text.find("{") :] if "{" in text else ""):
    if not candidate:
      continue
    try:
      data = json.loads(candidate)
      if isinstance(data, dict) and "issues" in data:
        return {
            "workdir": str(data.get("workdir") or ""),
            "files": data.get("files") or [],
            "misplaced": data.get("misplaced") or [],
            "issues": [str(i) for i in (data.get("issues") or [])],
            "warnings": [str(w) for w in (data.get("warnings") or [])],
            "validators": dict(data.get("validators") or {}),
        }
    except json.JSONDecodeError:
      continue
  return {"workdir": "", "files": [], "misplaced": [], "issues": [], "warnings": [], "validators": {}}


def format_probe_summary(probe: dict[str, Any]) -> str:
  """Compact text summary injected into fresh-context review and repair."""
  files = probe.get("files") or []
  issues = probe.get("issues") or []
  lines = [f"On-disk deliverable probe: {len(files)} file(s) inspected, {len(issues)} issue(s)."]
  for f in files[:20]:
    members = f.get("members")
    dxf_layers = f.get("dxf_layers")
    suffix = f" [zip members: {', '.join(members[:10])}]" if members else ""
    if dxf_layers:
      suffix += f" [dxf entities={f.get('dxf_entities', 0)} text={f.get('dxf_text_entities', 0)} layers={dxf_layers}]"
    if f.get("ifc_elements") is not None:
      suffix += f" [ifc elements={f.get('ifc_elements')} dist={f.get('ifc_dist_elements', 0)}]"
    if f.get("xlsx_cells") is not None:
      suffix += f" [xlsx cells={f.get('xlsx_cells')}]"
    lines.append(f"  - {f.get('path')} ({f.get('size', 0):,} B){suffix}")
  warnings = probe.get("warnings") or []
  validators = probe.get("validators") or {}
  if validators:
    vtxt = ", ".join(f"{k}={v}" for k, v in sorted(validators.items()))
    lines.append(f"Validators: {vtxt}")
  if warnings:
    lines.append("VALIDATION WARNINGS (checks NOT performed — do NOT claim verified):")
    for idx, w in enumerate(warnings[:10], start=1):
      lines.append(f"  {idx}. {w}")
  if issues:
    lines.append("DETERMINISTIC FILE/FORMAT FAILURES (must fix before finishing):")
    for idx, issue in enumerate(issues[:15], start=1):
      lines.append(f"  {idx}. {issue}")
  return "\n".join(lines)
