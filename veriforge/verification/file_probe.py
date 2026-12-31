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
) -> list[str]:
  """Flags missing exact-case deliverable filenames and suggests closest near-misses."""
  if not required_names:
    return []
  misplaced_paths = {str(m.get("path")) for m in (probe.get("misplaced") or []) if m.get("path")}
  skip = {b.lower() for b in (already_flagged_basenames or set())}

  present_by_base: dict[str, list[str]] = {}
  all_paths: list[str] = []
  for f in (probe.get("files") or []):
    path = str(f.get("path") or "")
    size = int(f.get("size", 0))
    if not path or size <= 0 or path in misplaced_paths:
      continue
    base = posixpath.basename(path)
    present_by_base.setdefault(base, []).append(path)
    all_paths.append(path)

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
      issues.append(
          f"MISSING REQUIRED FILENAME: exact file '{req}' was NOT found inside workdir (or is 0 bytes)! "
          f"Closest match on disk: {near_paths} — check spelling/casing against the prompt and save/copy to the exact required filename '{req}'."
      )
    else:
      issues.append(
          f"MISSING REQUIRED FILENAME: exact file '{req}' was NOT found inside workdir (or is 0 bytes)."
      )
  return issues

# Pure-stdlib Python probe run inside the task container.
PROBE_SCRIPT = r"""
import json, os, pathlib, re, sys, zipfile

workdir = pathlib.Path(sys.argv[1]).resolve()
results = {"workdir": str(workdir), "files": [], "misplaced": [], "issues": []}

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
                        for zname in zf.namelist():
                            if zname.startswith("xl/worksheets/sheet") and zname.endswith(".xml"):
                                data = zf.read(zname).decode("utf-8", errors="ignore")
                                hits = [tok for tok in err_tokens if tok in data]
                                if hits or ' t="e"' in data:
                                    results["issues"].append(
                                        f"EXCEL FORMULA ERROR in {p} ({zname}): {hits or ['t=e error cell']}"
                                    )
                                    break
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
        except Exception as exc:
            results["issues"].append(f"INVALID ZIP archive: {p} ({exc})")
    elif ext == ".py":
        try:
            import py_compile
            py_compile.compile(str(p), doraise=True)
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
        except OSError:
            pass
    elif ext == ".ifc":
        try:
            ifc_head = p.read_bytes()[:64]
            if b"ISO-10303-21" not in ifc_head:
                results["issues"].append(
                    f"INVALID IFC FORMAT: {p} ({size} B) does not start with ISO-10303-21 STEP header."
                )
        except OSError:
            pass
    elif ext == ".dxf":
        try:
            dxf_head = p.read_bytes()[:256]
            is_binary_dxf = dxf_head.startswith(b"AutoCAD Binary DXF")
            is_ascii_dxf = b"SECTION" in dxf_head.upper() or dxf_head.lstrip().startswith((b"0\r\n", b"0\n", b"999\r\n", b"999\n"))
            if not (is_binary_dxf or is_ascii_dxf):
                results["issues"].append(
                    f"INVALID DXF FORMAT: {p} ({size} B) does not have a valid ASCII or binary DXF header."
                )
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
    return {"files": [], "misplaced": [], "issues": []}
  for candidate in (text, text[text.find("{") :] if "{" in text else ""):
    if not candidate:
      continue
    try:
      data = json.loads(candidate)
      if isinstance(data, dict) and "issues" in data:
        return {
            "files": data.get("files") or [],
            "misplaced": data.get("misplaced") or [],
            "issues": [str(i) for i in (data.get("issues") or [])],
        }
    except json.JSONDecodeError:
      continue
  return {"files": [], "misplaced": [], "issues": []}


def format_probe_summary(probe: dict[str, Any]) -> str:
  """Compact text summary injected into fresh-context review and repair."""
  files = probe.get("files") or []
  issues = probe.get("issues") or []
  lines = [f"On-disk deliverable probe: {len(files)} file(s) inspected, {len(issues)} issue(s)."]
  for f in files[:20]:
    members = f.get("members")
    suffix = f" [zip members: {', '.join(members[:10])}]" if members else ""
    lines.append(f"  - {f.get('path')} ({f.get('size', 0):,} B){suffix}")
  if issues:
    lines.append("DETERMINISTIC FILE/FORMAT FAILURES (must fix before finishing):")
    for idx, issue in enumerate(issues[:15], start=1):
      lines.append(f"  {idx}. {issue}")
  return "\n".join(lines)
