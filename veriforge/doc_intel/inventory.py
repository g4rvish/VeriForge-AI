"""File inventory, hashing, classification, and revision detection.

Uses only the Python standard library so it can run identically in the serve
container, inside a task container via bash, or in offline unit tests.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import os
from pathlib import Path
import re
from typing import Iterable

IGNORE_DIRS = frozenset({
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
})

EXT_CATEGORY: dict[str, str] = {
    ".pdf": "pdf",
    ".xlsx": "spreadsheet",
    ".xlsm": "spreadsheet",
    ".xls": "spreadsheet",
    ".csv": "tabular",
    ".tsv": "tabular",
    ".docx": "document",
    ".doc": "document",
    ".odt": "document",
    ".rtf": "document",
    ".pptx": "presentation",
    ".ppt": "presentation",
    ".dwg": "cad",
    ".dxf": "cad",
    ".step": "cad",
    ".stp": "cad",
    ".iges": "cad",
    ".igs": "cad",
    ".ifc": "cad",
    ".stl": "cad",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".tif": "image",
    ".tiff": "image",
    ".svg": "image",
    ".json": "data",
    ".yaml": "data",
    ".yml": "data",
    ".xml": "data",
    ".toml": "data",
    ".ini": "data",
    ".txt": "text",
    ".md": "text",
    ".rst": "text",
    ".log": "text",
    ".py": "code",
    ".m": "code",
    ".cpp": "code",
    ".c": "code",
    ".h": "code",
    ".sh": "code",
    ".js": "code",
    ".ts": "code",
    ".zip": "archive",
    ".tar": "archive",
    ".gz": "archive",
    ".7z": "archive",
}

_REV_NUM_RE = re.compile(
    r"(?:^|[\s._\-])(?:rev(?:ision)?|r)[\s._\-]?(\d+)(?=$|[\s._\-])",
    re.IGNORECASE,
)
_REV_ALPHA_RE = re.compile(
    r"(?:^|[\s._\-])rev(?:ision)?[\s._\-]?([a-z])(?=$|[\s._\-])",
    re.IGNORECASE,
)
_VER_RE = re.compile(
    r"(?:^|[\s._\-])v(?:er(?:sion)?)?[\s._\-]?(\d+(?:\.\d+)*)(?=$|[\s._\-])",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    r"(?:^|[\s._\-])(20\d{2}[-_]?(?:0[1-9]|1[0-2])[-_]?(?:0[1-9]|[12]\d|3[01]))(?=$|[\s._\-])"
)
_STAGE_RE = re.compile(
    r"(?:^|[\s._\-])(draft|wip|prelim(?:inary)?|superseded|obsolete|old|backup|copy|final|approved|issued|ifc)(?=$|[\s._\-])",
    re.IGNORECASE,
)

# Higher score means later stage (superseded/draft < neutral < final/approved/ifc).
_STAGE_RANK = {
    "obsolete": -3,
    "superseded": -3,
    "old": -2,
    "backup": -2,
    "copy": -2,
    "draft": -1,
    "wip": -1,
    "prelim": -1,
    "preliminary": -1,
    "final": 2,
    "approved": 3,
    "issued": 3,
    "ifc": 4,
}


@dataclass(frozen=True)
class FileEntry:
  """Metadata for a single discovered project file."""

  rel_path: str
  name: str
  extension: str
  category: str
  size_bytes: int
  sha256: str
  mtime: float
  family_key: str
  revision_label: str | None = None
  revision_rank: tuple[int, ...] = ()
  stage: str | None = None
  date_stamp: str | None = None


@dataclass
class RevisionGroup:
  """Files sharing a normalized stem and extension."""

  family_key: str
  files: list[str] = field(default_factory=list)
  latest_candidate: str | None = None
  ambiguous: bool = False
  reason: str = ""


@dataclass
class InventoryReport:
  """Complete inventory of an engineering task workspace."""

  root: str
  total_files: int
  total_bytes: int
  counts_by_category: dict[str, int]
  files: list[FileEntry]
  duplicates_by_hash: dict[str, list[str]]
  revision_groups: list[RevisionGroup]

  def to_dict(self) -> dict:
    return asdict(self)

  def summary_text(self, max_files: int = 80) -> str:
    """Compact summary safe to inject into an LLM prompt."""
    lines = [
        f"Project Inventory ({self.total_files} files, {self.total_bytes:,} bytes):",
        "By type: "
        + ", ".join(
            f"{k}={v}" for k, v in sorted(self.counts_by_category.items())
        ),
    ]
    if self.duplicates_by_hash:
      lines.append(f"Exact duplicate groups: {len(self.duplicates_by_hash)}")
      for digest, paths in self.duplicates_by_hash.items():
        lines.append(f"  - [{digest[:8]}] " + ", ".join(paths))
    if self.revision_groups:
      lines.append(f"Revision families ({len(self.revision_groups)}):")
      for grp in self.revision_groups:
        tag = "AMBIGUOUS" if grp.ambiguous else f"latest={grp.latest_candidate}"
        lines.append(f"  - {grp.family_key}: {grp.files} -> {tag} ({grp.reason})")
    lines.append("Files:")
    for entry in self.files[:max_files]:
      meta = []
      if entry.revision_label:
        meta.append(entry.revision_label)
      if entry.stage:
        meta.append(entry.stage)
      if entry.date_stamp:
        meta.append(entry.date_stamp)
      suffix = f" [{' | '.join(meta)}]" if meta else ""
      lines.append(
          f"  - {entry.rel_path} ({entry.category}, {entry.size_bytes:,} B){suffix}"
      )
    if len(self.files) > max_files:
      lines.append(f"  ... ({len(self.files) - max_files} more files omitted)")
    return "\n".join(lines)


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
  digest = hashlib.sha256()
  with path.open("rb") as fh:
    while chunk := fh.read(chunk_size):
      digest.update(chunk)
  return digest.hexdigest()


def parse_revision_info(
    filename: str,
) -> tuple[str, str | None, tuple[int, ...], str | None, str | None]:
  """Extracts (family_key, revision_label, revision_rank, stage, date_stamp)."""
  p = Path(filename)
  ext = p.suffix.lower()
  stem = p.stem

  rev_label: str | None = None
  rev_parts: list[int] = []
  stage: str | None = None
  date_stamp: str | None = None

  m_rnum = _REV_NUM_RE.search(stem)
  m_ralpha = _REV_ALPHA_RE.search(stem)
  m_ver = _VER_RE.search(stem)
  m_date = _DATE_RE.search(stem)
  m_stage = _STAGE_RE.search(stem)

  if m_rnum:
    num = int(m_rnum.group(1))
    rev_label = f"Rev {num}"
    rev_parts = [2, num, 0]
  elif m_ralpha:
    ch = m_ralpha.group(1).upper()
    rev_label = f"Rev {ch}"
    rev_parts = [1, ord(ch) - ord("A") + 1, 0]
  elif m_ver:
    ver_str = m_ver.group(1)
    rev_label = f"v{ver_str}"
    nums = [int(x) for x in ver_str.split(".")]
    rev_parts = [3] + nums + [0] * max(0, 3 - len(nums))

  if m_date:
    date_stamp = re.sub(r"[-_]", "", m_date.group(1))

  if m_stage:
    stage = m_stage.group(1).lower()

  cleaned = stem
  for pat in (_REV_NUM_RE, _REV_ALPHA_RE, _VER_RE, _DATE_RE, _STAGE_RE):
    cleaned = pat.sub(" ", cleaned)
  cleaned = re.sub(r"[\s._\-]+", "_", cleaned).strip("_").lower()
  if not cleaned:
    cleaned = stem.lower()
  parent_norm = str(p.parent).replace("\\", "/")
  family_key = (
      f"{cleaned}{ext}"
      if parent_norm in ("", ".")
      else f"{parent_norm}/{cleaned}{ext}"
  )

  stage_score = _STAGE_RANK.get(stage, 0) if stage else 0
  date_int = int(date_stamp) if date_stamp else 0
  if rev_parts or stage or date_stamp:
    padded_rev = rev_parts if rev_parts else [0, 0, 0, 0]
    rank = (stage_score, *padded_rev, date_int)
  else:
    rank = ()

  return family_key, rev_label, rank, stage, date_stamp


def _classify_extension(ext: str) -> str:
  return EXT_CATEGORY.get(ext.lower(), "other")


def _select_latest_candidate(entries: list[FileEntry]) -> RevisionGroup:
  """Selects the latest file in a revision family without silent guessing."""
  group = RevisionGroup(
      family_key=entries[0].family_key,
      files=sorted(e.rel_path for e in entries),
  )
  unique_hashes = {e.sha256 for e in entries}
  if len(unique_hashes) == 1:
    group.latest_candidate = group.files[0]
    group.ambiguous = False
    group.reason = "identical content (same SHA-256)"
    return group

  ranked = [e for e in entries if e.revision_rank]
  if not ranked:
    group.ambiguous = True
    group.reason = "no revision, version, stage, or date markers found"
    return group

  best_rank = max(e.revision_rank for e in ranked)
  winners = [e for e in ranked if e.revision_rank == best_rank]
  unranked_diff = len(entries) - len(ranked)

  if len(winners) > 1:
    group.ambiguous = True
    group.reason = "multiple files share the top revision rank"
    return group
  if unranked_diff > 0 and winners[0].revision_rank[0] < 0:
    group.ambiguous = True
    group.reason = "only draft/superseded markers vs unlabelled file"
    return group

  group.latest_candidate = winners[0].rel_path
  group.ambiguous = False
  parts = []
  if winners[0].stage:
    parts.append(f"stage={winners[0].stage}")
  if winners[0].revision_label:
    parts.append(f"rev={winners[0].revision_label}")
  if winners[0].date_stamp:
    parts.append(f"date={winners[0].date_stamp}")
  group.reason = ", ".join(parts) or "highest rank"
  return group


def scan_workspace(
    root: str | Path,
    ignore_dirs: Iterable[str] = IGNORE_DIRS,
    max_hash_bytes: int = 200 * 1024 * 1024,
) -> InventoryReport:
  """Recursively inventories files under `root`."""
  root_path = Path(root).resolve()
  ignored = set(ignore_dirs)
  files: list[FileEntry] = []
  counts: dict[str, int] = {}
  by_hash: dict[str, list[str]] = {}
  by_family: dict[str, list[FileEntry]] = {}
  total_bytes = 0

  for dirpath, dirnames, filenames in os.walk(root_path):
    dirnames[:] = sorted(d for d in dirnames if d not in ignored)
    for fname in sorted(filenames):
      fpath = Path(dirpath) / fname
      if not fpath.is_file():
        continue
      stat = fpath.stat()
      rel = fpath.relative_to(root_path).as_posix()
      ext = fpath.suffix.lower()
      cat = _classify_extension(ext)
      digest = (
          _sha256_file(fpath)
          if stat.st_size <= max_hash_bytes
          else f"skipped-large-{stat.st_size}"
      )
      fam_key, rev_label, rev_rank, stage, date_stamp = parse_revision_info(rel)

      entry = FileEntry(
          rel_path=rel,
          name=fname,
          extension=ext,
          category=cat,
          size_bytes=stat.st_size,
          sha256=digest,
          mtime=stat.st_mtime,
          family_key=fam_key,
          revision_label=rev_label,
          revision_rank=rev_rank,
          stage=stage,
          date_stamp=date_stamp,
      )
      files.append(entry)
      total_bytes += stat.st_size
      counts[cat] = counts.get(cat, 0) + 1
      by_hash.setdefault(digest, []).append(rel)
      by_family.setdefault(fam_key, []).append(entry)

  duplicates = {
      h: sorted(paths)
      for h, paths in sorted(by_hash.items())
      if len(paths) > 1 and not h.startswith("skipped-large-")
  }
  rev_groups = [
      _select_latest_candidate(entries)
      for _, entries in sorted(by_family.items())
      if len(entries) > 1
  ]

  return InventoryReport(
      root=str(root_path),
      total_files=len(files),
      total_bytes=total_bytes,
      counts_by_category=counts,
      files=files,
      duplicates_by_hash=duplicates,
      revision_groups=rev_groups,
  )
