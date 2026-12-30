"""Dynamic Constraint Register tracking PLE's hard-gate G and pass rate p.

For design-objective tasks, PLE scores `s = 0.4 * p + 0.6 * G * O'`, where
`G = 1` ONLY when every hard constraint passes (and `0` otherwise). Keeping
this register on disk guarantees constraints are never lost to chat compaction.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

from veriforge.planning.calc_tools import ConstraintEvaluation, check_constraint
from veriforge.planning.schemas import Constraint, EngineeringPlan

STATUS_PASS = "PASS"
STATUS_FAIL = "FAIL"
STATUS_UNVERIFIED = "UNVERIFIED"


@dataclass
class RegisterEntry:
  """Current verified state of one constraint."""

  constraint_id: str
  label: str
  is_hard: bool
  expected: str
  status: str = STATUS_UNVERIFIED  # PASS | FAIL | UNVERIFIED
  actual: float | int | bool | str | None = None
  actual_unit: str | None = None
  margin: float | None = None
  source_id: str | None = None
  evidence: str = ""
  round_num: int = 0


@dataclass
class RegisterMetrics:
  """Exact constraint satisfaction summary aligned with PLE scoring."""

  total: int
  passed: int
  failed: int
  unverified: int
  hard_total: int
  hard_passed: int
  hard_failed: int
  hard_unverified: int
  soft_failed: int
  p: float  # fraction of all constraints met (0.0 - 1.0)
  G: int  # 1 iff EVERY hard constraint is PASS, else 0
  min_hard_margin: float | None = None

  def rank_tuple(self) -> tuple[int, float, int, int, float]:
    """Comparison key for choosing the best solution across repair rounds."""
    margin_val = self.min_hard_margin if self.min_hard_margin is not None else 0.0
    return (
        self.G,
        round(self.p, 6),
        -self.hard_failed,
        -self.soft_failed,
        margin_val,
    )


class ConstraintRegister:
  """Dynamic per-task registry of engineering constraints and outcomes."""

  def __init__(self) -> None:
    self.constraints: dict[str, Constraint] = {}
    self.entries: dict[str, RegisterEntry] = {}

  @classmethod
  def from_plan(cls, plan: EngineeringPlan) -> ConstraintRegister:
    reg = cls()
    for c in plan.constraints:
      reg.register(c)
    return reg

  def register(self, constraint: Constraint) -> None:
    expected = (
        f"[{constraint.target}, {constraint.upper_bound}] {constraint.unit or ''}".strip()
        if constraint.operator == "range"
        else f"{constraint.operator} {constraint.target} {constraint.unit or ''}".strip()
    )
    self.constraints[constraint.constraint_id] = constraint
    self.entries[constraint.constraint_id] = RegisterEntry(
        constraint_id=constraint.constraint_id,
        label=constraint.label,
        is_hard=constraint.is_hard,
        expected=expected,
        source_id=constraint.source_id,
    )

  def evaluate(
      self,
      constraint_id: str,
      actual: float | int | bool | str,
      actual_unit: str | None = None,
      evidence: str = "",
      round_num: int = 0,
  ) -> ConstraintEvaluation:
    """Evaluates a value deterministically and updates the register."""
    if constraint_id not in self.constraints:
      raise KeyError(f"Unknown constraint_id: {constraint_id!r}")
    c = self.constraints[constraint_id]
    res = check_constraint(c, actual, actual_unit)
    entry = self.entries[constraint_id]
    entry.status = STATUS_PASS if res.passed else STATUS_FAIL
    entry.actual = res.actual
    entry.actual_unit = res.actual_unit
    entry.margin = res.margin
    entry.evidence = evidence or res.detail
    entry.round_num = round_num
    return res

  def metrics(self) -> RegisterMetrics:
    total = len(self.entries)
    passed = sum(1 for e in self.entries.values() if e.status == STATUS_PASS)
    failed = sum(1 for e in self.entries.values() if e.status == STATUS_FAIL)
    unverified = total - passed - failed

    hard = [e for e in self.entries.values() if e.is_hard]
    hard_total = len(hard)
    hard_passed = sum(1 for e in hard if e.status == STATUS_PASS)
    hard_failed = sum(1 for e in hard if e.status == STATUS_FAIL)
    hard_unverified = hard_total - hard_passed - hard_failed
    soft_failed = failed - hard_failed

    p = (passed / total) if total > 0 else 1.0
    # Strict hard gate: any FAIL or UNVERIFIED hard constraint yields G = 0.
    g = 1 if hard_passed == hard_total else 0
    hard_margins = [e.margin for e in hard if e.margin is not None]
    min_margin = min(hard_margins) if hard_margins else None

    return RegisterMetrics(
        total=total,
        passed=passed,
        failed=failed,
        unverified=unverified,
        hard_total=hard_total,
        hard_passed=hard_passed,
        hard_failed=hard_failed,
        hard_unverified=hard_unverified,
        soft_failed=soft_failed,
        p=p,
        G=g,
        min_hard_margin=min_margin,
    )

  def failing_entries(self) -> list[RegisterEntry]:
    """Returns failed/unverified entries sorted with hard constraints first."""
    items = [e for e in self.entries.values() if e.status != STATUS_PASS]
    items.sort(key=lambda e: (0 if e.is_hard else 1, 0 if e.status == STATUS_FAIL else 1, e.constraint_id))
    return items

  def to_dict(self) -> dict[str, Any]:
    return {
        "constraints": {k: asdict(v) for k, v in self.constraints.items()},
        "entries": {k: asdict(v) for k, v in self.entries.items()},
        "metrics": asdict(self.metrics()),
    }

  @classmethod
  def from_dict(cls, data: dict[str, Any]) -> ConstraintRegister:
    reg = cls()
    for k, raw_c in (data.get("constraints") or {}).items():
      reg.constraints[k] = Constraint(**raw_c)
    for k, raw_e in (data.get("entries") or {}).items():
      reg.entries[k] = RegisterEntry(**raw_e)
    return reg

  def save(self, path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

  @classmethod
  def load(cls, path: str | Path) -> ConstraintRegister:
    return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

  def markdown_report(self) -> str:
    m = self.metrics()
    lines = [
        f"Constraint Register: G={m.G} | p={m.p:.2%} "
        f"(hard {m.hard_passed}/{m.hard_total} pass, total {m.passed}/{m.total} pass)",
        "| ID | Hard | Status | Actual | Expected | Margin | Evidence |",
        "|---|---|---|---|---|---|---|",
    ]
    for e in self.entries.values():
      actual_str = (
          f"{e.actual} {e.actual_unit or ''}".strip()
          if e.actual is not None
          else "-"
      )
      margin_str = f"{e.margin:.4g}" if e.margin is not None else "-"
      lines.append(
          f"| {e.constraint_id} | {'YES' if e.is_hard else 'no'} | {e.status} | "
          f"{actual_str} | {e.expected} | {margin_str} | {e.evidence or '-'} |"
      )
    return "\n".join(lines)


def _norm_register_status(raw: Any) -> str:
  tok = str(raw or "").strip().upper()
  if tok in ("PASS", "PASSED", "OK", "TRUE", "YES", "FEASIBLE", "COMPLIANT", "SATISFIED"):
    return STATUS_PASS
  if tok in ("FAIL", "FAILED", "FALSE", "NO", "INFEASIBLE", "VIOLATED", "NON-COMPLIANT", "NONCOMPLIANT"):
    return STATUS_FAIL
  return STATUS_UNVERIFIED


def _is_hard_flag(item: dict[str, Any]) -> bool:
  if "is_hard" in item:
    return bool(item["is_hard"])
  if "hard" in item:
    return bool(item["hard"])
  kind = str(item.get("type") or item.get("severity") or item.get("priority") or "").strip().lower()
  if kind in ("hard", "critical", "safety", "mandatory", "g-gate", "gate"):
    return True
  if kind in ("soft", "objective", "preference"):
    return False
  return True  # Conservative default: treat untagged constraints as hard.


def audit_constraint_register_json(raw_text: str) -> tuple[str, list[str]]:
  """Audits a task-container Constraint Register JSON (strict or simple schema).

  Returns:
    Tuple `(summary_markdown, hard_issues)` where `hard_issues` lists any
    hard constraint that is FAIL or UNVERIFIED (threatening PLE's G=1 gate).
  """
  text = (raw_text or "").strip()
  if not text:
    return ("", [])
  try:
    data = json.loads(text)
  except json.JSONDecodeError as exc:
    return (
        f"Constraint Register (/tmp/veriforge_constraints.json) is INVALID JSON: {exc}",
        [f"CONSTRAINT REGISTER ERROR: /tmp/veriforge_constraints.json is invalid JSON ({exc})."],
    )

  rows: list[dict[str, Any]] = []
  if isinstance(data, dict) and isinstance(data.get("entries"), dict):
    # Native ConstraintRegister.to_dict() schema
    constraints_map = data.get("constraints") if isinstance(data.get("constraints"), dict) else {}
    for cid, entry in data["entries"].items():
      if isinstance(entry, dict):
        merged = {**constraints_map.get(cid, {}), **entry}
        merged.setdefault("constraint_id", cid)
        rows.append(merged)
  elif isinstance(data, dict) and any(
      isinstance(data.get(k), list)
      for k in ("hard_constraints", "soft_constraints", "constraints", "hard", "soft", "requirements")
  ):
    # Flexible grouped-list schema (e.g. {"hard_constraints": [...], "soft_constraints": [...]})
    for key in ("hard_constraints", "hard"):
      for r in data.get(key) or []:
        if isinstance(r, dict):
          rows.append({"is_hard": True, **r})
    for key in ("soft_constraints", "soft"):
      for r in data.get(key) or []:
        if isinstance(r, dict):
          rows.append({"is_hard": False, **r})
    for key in ("constraints", "requirements"):
      for r in data.get(key) or []:
        if isinstance(r, dict):
          rows.append(dict(r))
  elif isinstance(data, list):
    rows = [r for r in data if isinstance(r, dict)]
  elif isinstance(data, dict):
    for cid, entry in data.items():
      if isinstance(entry, dict):
        rows.append({"constraint_id": cid, **entry})

  if not rows:
    return ("", [])

  hard_total = hard_pass = total_pass = 0
  hard_issues: list[str] = []
  lines = ["| ID | Constraint | Hard | Status | Actual | Expected | Evidence |", "|---|---|---|---|---|---|---|"]
  for idx, r in enumerate(rows, start=1):
    cid = str(r.get("constraint_id") or r.get("id") or r.get("name") or f"C{idx}")
    label = str(r.get("label") or r.get("description") or cid)
    is_hard = _is_hard_flag(r)
    status = _norm_register_status(r.get("status") or r.get("result") or r.get("passed"))
    actual = r.get("actual")
    expected = r.get("expected") or r.get("target") or "-"
    evidence = str(r.get("evidence") or r.get("source") or r.get("notes") or "-")
    if status == STATUS_PASS:
      total_pass += 1
    if is_hard:
      hard_total += 1
      if status == STATUS_PASS:
        hard_pass += 1
      else:
        hard_issues.append(
            f"HARD CONSTRAINT {status} ({cid}: {label}) — expected {expected}, actual {actual}."
        )
    lines.append(
        f"| {cid} | {label[:60]} | {'YES' if is_hard else 'no'} | {status} | "
        f"{actual if actual is not None else '-'} | {expected} | {evidence[:80]} |"
    )

  g = 1 if hard_pass == hard_total else 0
  p = total_pass / len(rows) if rows else 1.0
  header = (
      f"Constraint Register: G={g} | p={p:.1%} "
      f"(hard {hard_pass}/{hard_total} pass, total {total_pass}/{len(rows)} pass)"
  )
  return ("\n".join([header] + lines[:40]), hard_issues)
