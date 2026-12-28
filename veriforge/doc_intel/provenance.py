"""Provenance tracker for extracted engineering values.

Stores exact source metadata (file, location, revision, SHA-256, raw text)
outside the LLM chat history so values remain auditable even after compaction.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any


@dataclass
class SourceRecord:
  """A single extracted engineering fact or numerical parameter."""

  record_id: str
  label: str
  value: float | int | str
  unit: str | None
  file_path: str
  location: str
  raw_text: str
  sha256: str = ""
  revision: str | None = None
  confidence: str = "high"  # high | medium | low

  def citation(self) -> str:
    rev = f", {self.revision}" if self.revision else ""
    return f"{self.file_path} ({self.location}{rev})"


@dataclass
class ProvenanceStore:
  """JSON-serializable registry of all extracted source records."""

  records: dict[str, SourceRecord] = field(default_factory=dict)

  def add(self, record: SourceRecord) -> None:
    if not record.file_path or not record.location:
      raise ValueError("SourceRecord requires non-empty file_path and location")
    if record.confidence not in ("high", "medium", "low"):
      raise ValueError(f"Invalid confidence level: {record.confidence!r}")
    self.records[record.record_id] = record

  def get(self, record_id: str) -> SourceRecord | None:
    return self.records.get(record_id)

  def find_by_label(self, query: str) -> list[SourceRecord]:
    q = query.strip().lower()
    return [
        rec
        for rec in self.records.values()
        if q in rec.label.lower() or q in rec.record_id.lower()
    ]

  def detect_conflicts(self) -> list[dict[str, Any]]:
    """Flags records with the same normalized label but differing values/units."""
    grouped: dict[str, list[SourceRecord]] = {}
    for rec in self.records.values():
      key = rec.label.strip().lower()
      grouped.setdefault(key, []).append(rec)
    conflicts = []
    for key, recs in sorted(grouped.items()):
      if len(recs) < 2:
        continue
      distinct = {(str(r.value), (r.unit or "").strip()) for r in recs}
      if len(distinct) > 1:
        conflicts.append({
            "label": key,
            "entries": [
                {
                    "record_id": r.record_id,
                    "value": r.value,
                    "unit": r.unit,
                    "source": r.citation(),
                }
                for r in recs
            ],
        })
    return conflicts

  def to_dict(self) -> dict[str, Any]:
    return {
        "records": {k: asdict(v) for k, v in self.records.items()},
    }

  @classmethod
  def from_dict(cls, data: dict[str, Any]) -> ProvenanceStore:
    store = cls()
    for k, raw in (data.get("records") or {}).items():
      store.records[k] = SourceRecord(**raw)
    return store

  def save(self, path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

  @classmethod
  def load(cls, path: str | Path) -> ProvenanceStore:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return cls.from_dict(data)

  def compact_table(self, max_rows: int = 40) -> str:
    """Compact markdown table safe to re-inject after context compaction."""
    if not self.records:
      return "Provenance table: (empty)"
    lines = [
        "| ID | Parameter | Value | Unit | Source |",
        "|---|---|---|---|---|",
    ]
    for rec in list(self.records.values())[:max_rows]:
      lines.append(
          f"| {rec.record_id} | {rec.label} | {rec.value} | "
          f"{rec.unit or '-'} | {rec.citation()} |"
      )
    if len(self.records) > max_rows:
      lines.append(f"... ({len(self.records) - max_rows} more records omitted)")
    return "\n".join(lines)
