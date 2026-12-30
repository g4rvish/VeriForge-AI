"""Deterministic deliverable format, location, required-output, archive-content, and binary-IO guards.

Built directly from VeriForge AI's empirical failure analyses (zero benchmark-specific filenames):
- `roof-deck-design` v0.1: plain text written to `/filesystem/deck_design.xlsx`
- `heat-rejection-life-cycle-cost` pilot v1: binary `cat` context poison, missed missing `output/submission.zip`, unbounded reviewer prompt
- `heat-rejection-life-cycle-cost` pilot v2: valid `.zip` created by merely repackaging unchanged input files + helper script

Pure Python stdlib; zero extra runtime dependencies.
"""

from __future__ import annotations

import json
import re
from typing import Any

# Extensions whose raw contents must never be dumped with cat/head/tail/less/more.
BINARY_EXTENSIONS = (
    ".docx", ".doc", ".xlsx", ".xlsm", ".xls", ".pptx", ".ppt", ".pdf",
    ".zip", ".7z", ".tar", ".gz", ".bz2", ".xz",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp",
    ".dwg", ".rvt", ".pyc", ".so", ".bin", ".db", ".sqlite",
)

_RAW_READ_CMDS = {"cat", "tac", "nl", "head", "tail", "less", "more"}
_SHELL_SEP_RE = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")
_ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

_DELIV_EXT_RE = (
    r"\.(?:zip|xlsx|xlsm|xls|docx|doc|pptx|ppt|pdf|csv|tsv|json|ifc|dxf|py|md|txt|xml|html|png)"
)
_NON_ZIP_EXT_RE = (
    r"\.(?:xlsx|xlsm|xls|docx|doc|pptx|ppt|pdf|csv|tsv|json|ifc|dxf|py|md|txt|xml|html|png)"
)
_PATH_TOKEN = rf"(?:`([^`\n]+{_DELIV_EXT_RE})`|((?:/|\./)?[A-Za-z0-9_./-]+{_DELIV_EXT_RE}))"

# Only match explicit output/deliverable directives — never input reading references.
_REQUIRED_DELIV_PATTERNS = (
    re.compile(
        rf"\bwrite\s+(?:your\s+|the\s+)?(?:final\s+)?deliverables?\s+(?:to|at|as)\s+{_PATH_TOKEN}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\bsave\s+(?:your\s+|the\s+)?(?:final\s+|required\s+)?(?:deliverable|output|file|report|result|results|archive|package|workbook|model)s?\s+(?:to|at|as)\s+{_PATH_TOKEN}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?:output|deliverable)\s+path\s*[:=]\s*{_PATH_TOKEN}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\brequired\s+(?:deliverable|output)\s*[:=-]\s*{_PATH_TOKEN}",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?:produce|deliver)\s+(?:an?\s+|the\s+)?`?((?:/|\./)?[A-Za-z0-9_./-]*(?:output/[A-Za-z0-9_.-]+|submission\.zip))`?",
        re.IGNORECASE,
    ),
)

# Clauses that explicitly specify files required inside an archive/zip/package.
_ARCHIVE_CLAUSE_RE = re.compile(
    r"(?:(?:submission|output|final|deliverable)?\s*(?:archive|package|bundle|zip(?:\s+file)?)|[A-Za-z0-9_.-]+\.zip)"
    r"(?:(?!\.(?:\s|$))[^\n;]){0,60}?"
    r"\b(?:must\s+contain|should\s+contain|must\s+include|should\s+include|containing|including|contains|includes|required\s+members?|expected\s+members?)\b"
    r"((?:(?!\.(?:\s|$))[^\n;]){0,360})",
    re.IGNORECASE,
)
_ARCHIVE_MEMBER_TOKEN_RE = re.compile(
    rf"`([A-Za-z0-9_./-]+{_NON_ZIP_EXT_RE})`|(?<![A-Za-z0-9_/.-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*{_NON_ZIP_EXT_RE})(?![A-Za-z0-9_.-])",
    re.IGNORECASE,
)

# Explicit phrases allowing an archive to legitimately include/repackage input files.
_ALLOW_INPUT_ARCHIVE_RE = re.compile(
    r"\b(?:"
    r"include\s+all\s+(?:project|input|source|original|existing)\s+files"
    r"|bundle\s+(?:all\s+)?(?:the\s+)?(?:project|input|source|original)\s+files"
    r"|repackage\s+(?:the\s+)?(?:project|input|source|original)"
    r"|backup\s+of\s+(?:the\s+)?(?:project|workspace|inputs|source)"
    r"|copy\s+of\s+(?:the\s+)?(?:source|input|project)\s+files"
    r"|archive\s+(?:the\s+)?entire\s+(?:project|workspace|directory|folder)"
    r"|zip\s+(?:the\s+)?(?:entire\s+)?(?:project|input|source)\s+(?:directory|folder|files)"
    r"|preserve\s+(?:all\s+)?(?:original|input)\s+files\s+in(?:side)?\s+(?:the\s+)?(?:zip|archive|package)"
    r")\b",
    re.IGNORECASE,
)

_BINARY_MAGIC_PREFIXES = (
    "PK\x03\x04",
    "PK\x05\x06",
    "\x89PNG",
    "\x7fELF",
    "SQLite format 3",
)


def _strip_quotes(tok: str) -> str:
  tok = tok.strip()
  if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ("'", '"'):
    return tok[1:-1]
  return tok


def guard_binary_bash_command(command: str) -> str | None:
  """Blocks bare `cat`/`head`/`tail`/etc. targeting binary files.

  Does NOT block Python extraction scripts, `pdftotext`, `pdfinfo`, `unzip`,
  `file`, `ls`, `stat`, or pipes after a text-extracting command (e.g.
  `pdftotext report.pdf - | head -n 40`).
  """
  if not command:
    return None
  for seg in _SHELL_SEP_RE.split(command):
    tokens = seg.strip().split()
    if not tokens:
      continue
    idx = 0
    while idx < len(tokens) and _ENV_ASSIGN_RE.match(tokens[idx]):
      idx += 1
    if idx >= len(tokens):
      continue
    cmd = _strip_quotes(tokens[idx]).rsplit("/", 1)[-1].lower()
    if cmd not in _RAW_READ_CMDS:
      continue
    for raw_arg in tokens[idx + 1 :]:
      if raw_arg.startswith("-"):
        continue
      arg = _strip_quotes(raw_arg).rstrip(",;")
      low = arg.lower()
      for ext in BINARY_EXTENSIONS:
        if low.endswith(ext):
          return (
              f"BLOCKED RAW BINARY READ: `{arg}` is a binary file ({ext}). "
              f"Running `{cmd}` on it dumps raw bytes and corrupts your context window.\n"
              "Extract clean text using Python via `write_file` "
              "(e.g., `zipfile` + `xml.etree.ElementTree` or `python-docx` for `.docx`, "
              "`openpyxl` for `.xlsx`, `pypdf` or `pdftotext` for `.pdf`, `unzip -l` for `.zip`)."
          )
  return None


def sanitize_binary_output(output: str) -> tuple[str, bool]:
  """Detects raw binary/garbled stdout before it can poison the model context."""
  if not output:
    return (output, False)
  sample = output[:4000]
  n_sample = len(sample)
  is_magic = sample.lstrip().startswith(_BINARY_MAGIC_PREFIXES)
  n_nul = sample.count("\x00")
  n_repl = sample.count("\ufffd")
  n_ctrl = sum(1 for ch in sample if ord(ch) < 32 and ch not in ("\t", "\n", "\r"))
  looks_zip_ooxml = (
      sample.startswith("PK")
      and ("[Content_Types].xml" in sample or "word/" in sample or "xl/" in sample or "ppt/" in sample)
  )
  ratio_bad = (n_repl + n_ctrl) / max(1, n_sample)
  total_repl = output.count("\ufffd")

  triggered = (
      is_magic
      or looks_zip_ooxml
      or n_nul >= 10
      or (n_repl >= 20 and ratio_bad > 0.02)
      or total_repl >= 50
      or (n_ctrl >= 20 and (n_ctrl / max(1, n_sample)) > 0.05)
  )
  if not triggered:
    return (output, False)

  msg = (
      f"[BINARY OUTPUT SUPPRESSED: {len(output):,} chars contained raw binary/garbled bytes "
      f"(magic={is_magic or looks_zip_ooxml}, nul={n_nul}, replacement={total_repl}, ctrl={n_ctrl})]\n"
      "Do NOT dump raw binary files (.docx/.xlsx/.pptx/.pdf/.zip/images) to stdout. "
      "Write a small Python extraction script with `write_file` to extract clean UTF-8 text "
      "(e.g., `zipfile` + `xml.etree.ElementTree`, `openpyxl`, `python-docx`, `pypdf`, or `pdftotext`)."
  )
  return (msg, True)


def extract_required_deliverables(instruction: str) -> list[str]:
  """Extracts only explicitly required output paths from the task instruction."""
  if not instruction:
    return []
  raw_found: list[str] = []
  for pat in _REQUIRED_DELIV_PATTERNS:
    for m in pat.finditer(instruction):
      cand = next((g for g in m.groups() if g), "").strip().rstrip(".,;:")
      if not cand:
        continue
      if any(bad in cand for bad in ("<", ">", "*", "{", "}", "...")):
        continue
      if cand.lower().startswith(("http://", "https://")):
        continue
      if not re.search(rf"{_DELIV_EXT_RE}$", cand, re.IGNORECASE):
        continue
      raw_found.append(cand)

  unique: list[str] = []
  for p in raw_found:
    if p not in unique:
      unique.append(p)
  abs_paths = [p for p in unique if p.startswith("/")]
  final: list[str] = []
  for p in unique:
    if not p.startswith("/") and any(ap.endswith("/" + p.lstrip("./")) for ap in abs_paths):
      continue
    final.append(p)
  return final


def allow_input_only_archive(instruction: str) -> bool:
  """Returns True when the instruction explicitly asks to bundle/repackage inputs."""
  return bool(instruction and _ALLOW_INPUT_ARCHIVE_RE.search(instruction))


_ARCHIVE_BLOCK_INTRO_RE = re.compile(
    r"(?:(?:submission|output|final|deliverable)?\s*(?:archive|package|bundle|zip(?:\s+file)?)|[A-Za-z0-9_.-]+\.zip)"
    r"[^\n]{0,100}?"
    r"\b(?:must\s+contain|should\s+contain|must\s+include|should\s+include|containing|contains|includes|required\s+(?:files|members)|expected\s+(?:files|members))\b"
    r"[^\n]{0,80}?(?:below|following|\btable\b|\blist\b|:\s*$)",
    re.IGNORECASE,
)
_BULLET_LINE_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?[\s:-]+\|(?:[\s:-]+\|?)+\s*$")
_HEADING_RE = re.compile(r"^\s*#{1,6}\s+")


def _clean_member_token(raw: str) -> str | None:
  cand = raw.strip().lstrip("./").rstrip(".,;:")
  if not cand or cand.startswith("/"):
    return None
  if any(bad in cand for bad in ("<", ">", "*", "{", "}", "...", "http:", "https:")):
    return None
  if cand.lower() in ("task.md", "readme.md"):
    return None
  if not re.search(rf"{_NON_ZIP_EXT_RE}$", cand, re.IGNORECASE):
    return None
  return cand


def _extract_tokens_from_text(text: str, found: list[str]) -> None:
  for tok_m in _ARCHIVE_MEMBER_TOKEN_RE.finditer(text):
    cand = _clean_member_token(tok_m.group(1) or tok_m.group(2) or "")
    if cand and cand not in found:
      found.append(cand)


def _extract_from_following_block(lines: list[str], start_idx: int, found: list[str]) -> None:
  """Scans bullet lists or Markdown tables following an archive directive line."""
  in_list = False
  in_table = False
  table_col = 0
  saw_table_header = False
  gap_lines = 0

  for line in lines[start_idx:]:
    stripped = line.strip()
    if _HEADING_RE.match(line):
      if in_list or in_table:
        break
      # Stop if a new section starts before any list/table appeared.
      break
    if not stripped:
      if in_list or in_table:
        break
      gap_lines += 1
      if gap_lines > 2:
        break
      continue

    if stripped.startswith("|") and stripped.count("|") >= 2:
      if _TABLE_SEP_RE.match(line):
        in_table = True
        continue
      cells = [c.strip() for c in stripped.strip("|").split("|")]
      if not in_table and not saw_table_header:
        # Detect path/file column from header row if present.
        saw_table_header = True
        for ci, cell in enumerate(cells):
          if re.search(r"\b(?:file|filename|member|path|deliverable|artifact|name)\b", cell, re.IGNORECASE):
            table_col = ci
            break
        # If header cells themselves look like filenames (no header row), parse them.
        if re.search(rf"{_NON_ZIP_EXT_RE}\b", cells[0], re.IGNORECASE):
          in_table = True
          _extract_tokens_from_text(cells[0], found)
        continue
      in_table = True
      col_idx = table_col if table_col < len(cells) else 0
      # Extract only from the designated filename/path column (avoid prose inputs).
      _extract_tokens_from_text(cells[col_idx], found)
      continue

    bullet_m = _BULLET_LINE_RE.match(line)
    if bullet_m:
      if in_table:
        break
      in_list = True
      body = bullet_m.group(1)
      # Prefer the leading filename/token before any dash/colon description if present.
      head = re.split(r"\s+[—–-]\s+|: ", body, maxsplit=1)[0]
      before_len = len(found)
      _extract_tokens_from_text(head, found)
      if len(found) == before_len and head != body:
        # Only fall back if a backticked filename sits right at the start.
        bt_m = re.match(rf"^\s*`([^`]+{_NON_ZIP_EXT_RE})`", body, re.IGNORECASE)
        if bt_m:
          cand = _clean_member_token(bt_m.group(1))
          if cand and cand not in found:
            found.append(cand)
      continue

    if in_list or in_table:
      break
    # Allow brief introductory prose (up to 6 non-empty lines) before the list/table.
    gap_lines += 1
    if gap_lines > 6:
      break


def extract_required_archive_members(instruction: str) -> list[str]:
  """Extracts explicitly required inner file names/paths inside deliverable archives.

  Domain-agnostic: handles inline `archive must contain ...` clauses as well as
  subsequent bullet lists and Markdown tables (e.g., `containing the N files below`).
  Ignores wildcards, URLs, and absolute host paths.
  """
  if not instruction:
    return []
  found: list[str] = []
  # 1. Inline clauses.
  for clause_m in _ARCHIVE_CLAUSE_RE.finditer(instruction):
    clause = clause_m.group(1) or ""
    clause = re.split(
        r"\b(?:exclude|excluding|without|do not include|except)\b",
        clause,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    _extract_tokens_from_text(clause, found)

  # 2. Subsequent bullet lists and Markdown tables after block-intro directives.
  lines = instruction.splitlines()
  for idx, line in enumerate(lines):
    if _ARCHIVE_BLOCK_INTRO_RE.search(line):
      _extract_from_following_block(lines, idx + 1, found)
  return found


# Captures SHA-256 hashes of pre-existing workspace input files (up to 50 MB each, max 1000 unique).
BASELINE_SCRIPT = r"""
import hashlib, json, os, pathlib, sys

workdir = pathlib.Path(sys.argv[1]).resolve()
max_bytes = 50 * 1024 * 1024
hashes = set()
basenames = set()
if workdir.exists():
    for root, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in sorted(dirs) if d not in (".git", "__pycache__", ".venv", "output")]
        for fn in sorted(files):
            fp = pathlib.Path(root) / fn
            basenames.add(fn.lower())
            try:
                st = fp.stat()
                if st.st_size == 0 or st.st_size > max_bytes:
                    continue
                h = hashlib.sha256()
                with fp.open("rb") as fh:
                    while True:
                        chunk = fh.read(65536)
                        if not chunk:
                            break
                        h.update(chunk)
                hashes.add(h.hexdigest())
                if len(hashes) >= 1000:
                    break
            except OSError:
                continue
        if len(hashes) >= 1000:
            break
print(json.dumps({"hashes": sorted(hashes), "basenames": sorted(basenames)[:1000]}))
"""


def parse_baseline_info(raw_output: str) -> tuple[list[str], list[str]]:
  """Parses `(hashes, basenames)` emitted by `BASELINE_SCRIPT` (supports legacy list too)."""
  text = (raw_output or "").strip()
  if not text:
    return ([], [])
  candidates = [text]
  if "{" in text:
    candidates.append(text[text.find("{") :])
  if "[" in text:
    candidates.append(text[text.find("[") :])
  for candidate in candidates:
    try:
      data = json.loads(candidate)
      if isinstance(data, dict) and isinstance(data.get("hashes"), list):
        hashes = [str(x) for x in data["hashes"] if isinstance(x, str) and len(x) == 64]
        basenames = [str(x).lower() for x in (data.get("basenames") or []) if isinstance(x, str) and x.strip()]
        return (hashes, basenames)
      if isinstance(data, list):
        return ([str(x) for x in data if isinstance(x, str) and len(x) == 64], [])
    except json.JSONDecodeError:
      continue
  return ([], [])


def parse_baseline_hashes(raw_output: str) -> list[str]:
  """Backward-compatible wrapper returning only SHA-256 hex digests."""
  return parse_baseline_info(raw_output)[0]


# Pure-stdlib Python probe run inside the task container.
# argv[1]: workdir path
# argv[2] (optional): JSON list of explicitly required deliverable paths
# argv[3] (optional): JSON object {"required_members": [...], "allow_input_only": bool, "baseline_hashes": [...]}
PROBE_SCRIPT = r"""
import hashlib, json, os, pathlib, sys, zipfile

workdir = pathlib.Path(sys.argv[1]).resolve()
required_raw = json.loads(sys.argv[2]) if len(sys.argv) > 2 else []
archive_spec = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
req_members = [str(m).strip().lstrip("./") for m in (archive_spec.get("required_members") or []) if str(m).strip()]
allow_input_only = bool(archive_spec.get("allow_input_only", False))
baseline_hashes = set(str(h) for h in (archive_spec.get("baseline_hashes") or []))
baseline_basenames = set(str(b).lower() for b in (archive_spec.get("baseline_basenames") or []))

results = {
    "workdir": str(workdir),
    "files": [],
    "misplaced": [],
    "missing_required": [],
    "required": [],
    "warnings": [],
    "issues": [],
}
seen_paths = set()

def _is_junk_member(name: str) -> bool:
    norm = name.replace("\\", "/")
    parts = norm.split("/")
    if any(p in ("__pycache__", ".git") for p in parts):
        return True
    base = parts[-1].lower()
    return base.endswith(".pyc") or base == ".ds_store"

def _check_zip_contents(zf: zipfile.ZipFile, p: pathlib.Path, is_required: bool):
    file_infos = [info for info in zf.infolist() if not info.is_dir()]
    if not file_infos:
        results["issues"].append(f"EMPTY ZIP archive (0 members): {p}")
        return
    names_norm = [info.filename.replace("\\", "/").lstrip("./") for info in file_infos]
    basenames_low = {n.rsplit("/", 1)[-1].lower() for n in names_norm}
    names_low = {n.lower() for n in names_norm}

    # Check explicitly required inner members (exact path or basename match).
    if is_required and req_members:
        for mem in req_members:
            mem_norm = mem.replace("\\", "/").lstrip("./").lower()
            mem_base = mem_norm.rsplit("/", 1)[-1]
            if mem_norm not in names_low and mem_base not in basenames_low:
                results["issues"].append(f"MISSING REQUIRED ARCHIVE MEMBER in {p}: {mem}")

    # Detect unchanged repackaged inputs (hard issue) vs reused basenames with modified bytes (non-blocking warning).
    if (baseline_hashes or baseline_basenames) and not allow_input_only:
        n_unchanged = 0
        n_new = 0
        reused_modified_names = []
        max_hash_bytes = 50 * 1024 * 1024
        for info in file_infos:
            if _is_junk_member(info.filename):
                continue
            base_low = info.filename.replace("\\", "/").rsplit("/", 1)[-1].lower()
            is_unchanged = False
            if baseline_hashes and info.file_size <= max_hash_bytes:
                try:
                    h = hashlib.sha256()
                    with zf.open(info) as fh:
                        while True:
                            chunk = fh.read(65536)
                            if not chunk:
                                break
                            h.update(chunk)
                    if h.hexdigest() in baseline_hashes:
                        is_unchanged = True
                except Exception:
                    pass
            if is_unchanged:
                n_unchanged += 1
            else:
                n_new += 1
                if baseline_basenames and base_low in baseline_basenames:
                    reused_modified_names.append(info.filename.replace("\\", "/").rsplit("/", 1)[-1])
        total = n_unchanged + n_new
        if total > 0 and n_unchanged > 0 and n_new == 0:
            results["issues"].append(
                f"REPACKAGED INPUT-ONLY ARCHIVE: {p} contains only {n_unchanged} unchanged input file(s) and zero newly created/modified deliverables."
            )
        elif n_unchanged >= 5 and total > 0 and (n_unchanged / total) >= 0.85:
            results["issues"].append(
                f"REPACKAGED INPUT-DOMINATED ARCHIVE: {p} has {n_unchanged}/{total} unchanged input file(s) ({n_new} new/modified); package only required deliverables unless the task explicitly asks to include input files."
            )
        if reused_modified_names:
            examples = ", ".join(reused_modified_names[:5])
            results["warnings"].append(
                f"REUSED INPUT BASENAMES (non-blocking warning) in {p}: {len(reused_modified_names)}/{total} modified/recreated member(s) share filenames with pre-existing input files ({examples}). Confirm these are intentionally revised deliverables rather than recreated input copies."
            )

def check_file(p: pathlib.Path, misplaced: bool = False, is_required: bool = False):
    key = str(p)
    if key in seen_paths:
        return
    seen_paths.add(key)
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
    rec = {"path": key, "size": size, "ext": ext}
    if is_required:
        rec["required"] = True
    if misplaced:
        results["misplaced"].append(rec)
        results["issues"].append(f"MISPLACED deliverable outside workdir: {p} ({size} B)")
    if size == 0:
        label = "EMPTY REQUIRED DELIVERABLE" if is_required else "EMPTY file"
        results["issues"].append(f"{label} (0 bytes): {p}")
    elif ext in (".xlsx", ".xlsm", ".docx", ".pptx"):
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
                bad = zf.testzip()
                if bad:
                    results["issues"].append(f"CORRUPT ZIP archive: {p} (bad member {bad})")
                else:
                    _check_zip_contents(zf, p, is_required=is_required)
        except Exception as exc:
            results["issues"].append(f"INVALID ZIP archive: {p} ({exc})")
    elif ext == ".py":
        try:
            import py_compile
            py_compile.compile(str(p), doraise=True)
        except Exception as exc:
            results["issues"].append(f"PYTHON SYNTAX ERROR in {p}: {exc}")
    elif ext == ".json":
        try:
            json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            results["issues"].append(f"INVALID JSON in {p}: {exc}")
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

# 1. Explicitly check required deliverable paths first (never skipped).
required_resolved = []
for raw_req in required_raw:
    req_str = str(raw_req).strip()
    if not req_str:
        continue
    rp = pathlib.Path(req_str)
    if not rp.is_absolute():
        rp = (workdir / rp)
    rp_norm = str(rp)
    results["required"].append(rp_norm)
    required_resolved.append(rp_norm)
    if not rp.is_file():
        results["missing_required"].append(rp_norm)
        results["issues"].append(f"MISSING REQUIRED DELIVERABLE: {rp_norm}")
    else:
        check_file(rp, misplaced=False, is_required=True)

DELIV_EXTS = {".xlsx", ".xlsm", ".docx", ".pptx", ".pdf", ".zip", ".dxf", ".ifc", ".csv", ".md", ".py", ".json"}
# 2. Check files inside workdir (excluding obvious source subtrees if huge).
if workdir.exists():
    for root, dirs, files in os.walk(workdir):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", ".venv", "project", "inputs")]
        for fn in files:
            fp = pathlib.Path(root) / fn
            if fp.suffix.lower() in DELIV_EXTS:
                check_file(fp, misplaced=False, is_required=(str(fp) in required_resolved))

# 3. Also check parent directory (e.g. /filesystem) for accidentally misplaced files.
parent = workdir.parent
if parent.exists() and str(parent) != "/":
    for fp in sorted(parent.iterdir()):
        if fp.is_file() and fp.suffix.lower() in DELIV_EXTS:
            check_file(fp, misplaced=True, is_required=False)

print(json.dumps(results))
"""


def parse_probe_output(raw_output: str) -> dict[str, Any]:
  """Parses JSON returned by `PROBE_SCRIPT`, failing gracefully if absent."""
  text = (raw_output or "").strip()
  if not text:
    return {"files": [], "misplaced": [], "missing_required": [], "required": [], "warnings": [], "issues": []}
  for candidate in (text, text[text.find("{") :] if "{" in text else ""):
    if not candidate:
      continue
    try:
      data = json.loads(candidate)
      if isinstance(data, dict) and "issues" in data:
        return {
            "files": data.get("files") or [],
            "misplaced": data.get("misplaced") or [],
            "missing_required": [str(p) for p in (data.get("missing_required") or [])],
            "required": [str(p) for p in (data.get("required") or [])],
            "warnings": [str(w) for w in (data.get("warnings") or [])],
            "issues": [str(i) for i in (data.get("issues") or [])],
        }
    except json.JSONDecodeError:
      continue
  return {"files": [], "misplaced": [], "missing_required": [], "required": [], "warnings": [], "issues": []}


def format_probe_summary(probe: dict[str, Any], max_files: int = 12) -> str:
  """Bounded summary prioritizing required/output/misplaced files and all issues."""
  files = probe.get("files") or []
  issues = probe.get("issues") or []
  missing = probe.get("missing_required") or []
  misplaced_paths = {m.get("path") for m in (probe.get("misplaced") or [])}
  required_paths = set(probe.get("required") or [])

  header = f"On-disk deliverable probe: {len(files)} file(s) inspected, {len(issues)} issue(s)."
  if required_paths:
    header += f" Required deliverables: {len(required_paths) - len(missing)}/{len(required_paths)} present."
  lines = [header]

  if missing:
    lines.append("MISSING REQUIRED DELIVERABLES:")
    for p in missing:
      lines.append(f"  - MISSING: {p}")

  def _priority(rec: dict[str, Any]) -> tuple[int, str]:
    p = str(rec.get("path") or "")
    if rec.get("required") or p in required_paths:
      return (0, p)
    if p in misplaced_paths:
      return (1, p)
    if "/output/" in p or p.startswith("output/"):
      return (2, p)
    return (3, p)

  ordered = sorted(files, key=_priority)
  shown = ordered[:max_files]
  for f in shown:
    tag = " [REQUIRED]" if (f.get("required") or f.get("path") in required_paths) else ""
    lines.append(f"  - {f.get('path')} ({f.get('size', 0):,} B){tag}")
  omitted = len(ordered) - len(shown)
  if omitted > 0:
    lines.append(f"  ... ({omitted} other workspace/input file(s) omitted to bound reviewer context)")

  warnings = probe.get("warnings") or []
  if warnings:
    lines.append("WARNINGS (non-blocking — verify modified vs recreated):")
    for idx, warn in enumerate(warnings[:10], start=1):
      lines.append(f"  {idx}. {warn}")
  if issues:
    lines.append("DETERMINISTIC FILE/FORMAT FAILURES (must fix before finishing):")
    for idx, issue in enumerate(issues[:15], start=1):
      lines.append(f"  {idx}. {issue}")
  return "\n".join(lines)


def _truncate_head_tail(text: str, max_chars: int, label: str) -> str:
  text = text or ""
  if max_chars <= 0 or len(text) <= max_chars:
    return text
  marker = f"\n\n... [{label} truncated ({len(text):,} -> {max_chars:,} chars) for reviewer context budget] ...\n\n"
  budget = max(200, max_chars - len(marker))
  head_len = int(budget * 0.65)
  tail_len = budget - head_len
  return text[:head_len] + marker + (text[-tail_len:] if tail_len > 0 else "")


def build_reviewer_user_prompt(
    instruction: str,
    probe_summary: str,
    register_block: str,
    candidate_summary: str,
    required_paths: list[str] | None = None,
    max_instruction_chars: int = 10000,
    max_summary_chars: int = 6000,
) -> str:
  """Builds a bounded reviewer prompt while preserving essential requirements."""
  bounded_instr = _truncate_head_tail(instruction, max_instruction_chars, "task instruction")
  bounded_summary = _truncate_head_tail(candidate_summary, max_summary_chars, "worker summary")
  req_block = ""
  if required_paths:
    req_lines = "\n".join(f"- {p}" for p in required_paths)
    req_block = f"\n\n=== REQUIRED DELIVERABLES ===\n{req_lines}"
  return (
      f"=== TASK INSTRUCTION ===\n{bounded_instr}{req_block}\n\n"
      f"=== ON-DISK DELIVERABLE PROBE ===\n{probe_summary}{register_block}\n\n"
      f"=== WORKER FINAL SUMMARY ===\n{bounded_summary}\n\n"
      "Check for missing required deliverables, wrong units, unverified hard "
      "constraints, missing source citations, or unsupported claims."
  )
