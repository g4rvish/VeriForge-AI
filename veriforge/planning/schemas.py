"""Structured engineering plan schemas with strict validation and JSON export.

Uses stdlib dataclasses + explicit validators so the module has zero version
drift and runs identically inside serve containers, task containers, and
offline tests. Also exposes `PLAN_JSON_SCHEMA` for structured LLM output and
optional Pydantic model conversion if `pydantic` is installed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any

VALID_OPERATORS = frozenset({"<=", "<", ">=", ">", "==", "!=", "range"})
VALID_STEP_STATUSES = frozenset({"pending", "in_progress", "done", "blocked", "failed"})
VALID_PRIORITIES = frozenset({"critical", "high", "medium", "low"})

PRIORITY_WEIGHT = {
    "critical": 0,  # e.g., hard safety/feasibility constraints (G gate)
    "high": 1,
    "medium": 2,
    "low": 3,
}


@dataclass
class Requirement:
  """An extracted engineering requirement from the prompt or project docs."""

  req_id: str
  description: str
  source_id: str | None = None
  mandatory: bool = True

  def __post_init__(self) -> None:
    if not self.req_id.strip():
      raise ValueError("Requirement.req_id cannot be empty")
    if not self.description.strip():
      raise ValueError(f"Requirement {self.req_id!r} requires a description")


@dataclass
class Constraint:
  """A quantitative or boolean engineering constraint."""

  constraint_id: str
  label: str
  operator: str  # <=, <, >=, >, ==, !=, range
  target: float | int | bool | str
  unit: str | None = None
  upper_bound: float | int | None = None  # used when operator == "range"
  is_hard: bool = True  # True -> contributes to PLE hard gate G
  source_id: str | None = None
  tolerance: float = 1e-6

  def __post_init__(self) -> None:
    if not self.constraint_id.strip():
      raise ValueError("Constraint.constraint_id cannot be empty")
    if self.operator not in VALID_OPERATORS:
      raise ValueError(
          f"Constraint {self.constraint_id!r} has invalid operator {self.operator!r}"
      )
    if self.operator == "range" and self.upper_bound is None:
      raise ValueError(
          f"Constraint {self.constraint_id!r} with operator 'range' requires upper_bound"
      )


@dataclass
class DeliverableSpec:
  """A required output file or artifact."""

  deliverable_id: str
  path: str
  format: str  # e.g. pdf, xlsx, docx, csv, md, json, dxf
  description: str
  required: bool = True

  def __post_init__(self) -> None:
    if not self.path.strip():
      raise ValueError(f"Deliverable {self.deliverable_id!r} requires a path")


@dataclass
class PlanStep:
  """One executable engineering step with explicit dependencies."""

  step_id: str
  title: str
  action: str
  priority: str = "high"  # critical | high | medium | low
  depends_on: list[str] = field(default_factory=list)
  constraint_ids: list[str] = field(default_factory=list)
  deliverable_ids: list[str] = field(default_factory=list)
  tool_hint: str = "python"  # python | bash | mcp | write_file | review
  status: str = "pending"

  def __post_init__(self) -> None:
    if not self.step_id.strip():
      raise ValueError("PlanStep.step_id cannot be empty")
    if self.priority not in VALID_PRIORITIES:
      raise ValueError(
          f"PlanStep {self.step_id!r} has invalid priority {self.priority!r}"
      )
    if self.status not in VALID_STEP_STATUSES:
      raise ValueError(
          f"PlanStep {self.step_id!r} has invalid status {self.status!r}"
      )


@dataclass
class EngineeringPlan:
  """Complete structured plan persisted outside chat history."""

  task_summary: str
  requirements: list[Requirement] = field(default_factory=list)
  constraints: list[Constraint] = field(default_factory=list)
  deliverables: list[DeliverableSpec] = field(default_factory=list)
  steps: list[PlanStep] = field(default_factory=list)
  assumptions: list[str] = field(default_factory=list)
  missing_info: list[str] = field(default_factory=list)

  def hard_constraints(self) -> list[Constraint]:
    return [c for c in self.constraints if c.is_hard]

  def soft_constraints(self) -> list[Constraint]:
    return [c for c in self.constraints if not c.is_hard]

  def to_dict(self) -> dict[str, Any]:
    return asdict(self)

  @classmethod
  def from_dict(cls, data: dict[str, Any]) -> EngineeringPlan:
    if not isinstance(data, dict):
      raise ValueError("EngineeringPlan JSON must be an object")
    summary = str(data.get("task_summary") or "").strip()
    if not summary:
      raise ValueError("EngineeringPlan requires non-empty task_summary")
    return cls(
        task_summary=summary,
        requirements=[Requirement(**r) for r in data.get("requirements") or []],
        constraints=[Constraint(**c) for c in data.get("constraints") or []],
        deliverables=[DeliverableSpec(**d) for d in data.get("deliverables") or []],
        steps=[PlanStep(**s) for s in data.get("steps") or []],
        assumptions=[str(a) for a in data.get("assumptions") or []],
        missing_info=[str(m) for m in data.get("missing_info") or []],
    )

  def save(self, path: str | Path) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")

  @classmethod
  def load(cls, path: str | Path) -> EngineeringPlan:
    return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

  def compact_summary(self) -> str:
    """Short state snapshot safe to re-inject after context compaction."""
    lines = [
        f"Plan: {self.task_summary}",
        f"Constraints: {len(self.hard_constraints())} hard (G-gate), "
        f"{len(self.soft_constraints())} soft",
        f"Deliverables ({len(self.deliverables)}): "
        + ", ".join(d.path for d in self.deliverables),
    ]
    if self.missing_info:
      lines.append("Missing info: " + "; ".join(self.missing_info))
    if self.steps:
      lines.append("Steps:")
      for s in self.steps:
        deps = f" (after {', '.join(s.depends_on)})" if s.depends_on else ""
        lines.append(f"  - [{s.status}] {s.step_id} ({s.priority}): {s.title}{deps}")
    return "\n".join(lines)


PLAN_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["task_summary", "requirements", "constraints", "deliverables", "steps"],
    "properties": {
        "task_summary": {"type": "string"},
        "requirements": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["req_id", "description"],
                "properties": {
                    "req_id": {"type": "string"},
                    "description": {"type": "string"},
                    "source_id": {"type": ["string", "null"]},
                    "mandatory": {"type": "boolean"},
                },
            },
        },
        "constraints": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["constraint_id", "label", "operator", "target"],
                "properties": {
                    "constraint_id": {"type": "string"},
                    "label": {"type": "string"},
                    "operator": {"type": "string", "enum": sorted(VALID_OPERATORS)},
                    "target": {"type": ["number", "boolean", "string"]},
                    "unit": {"type": ["string", "null"]},
                    "upper_bound": {"type": ["number", "null"]},
                    "is_hard": {"type": "boolean"},
                    "source_id": {"type": ["string", "null"]},
                },
            },
        },
        "deliverables": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["deliverable_id", "path", "format", "description"],
                "properties": {
                    "deliverable_id": {"type": "string"},
                    "path": {"type": "string"},
                    "format": {"type": "string"},
                    "description": {"type": "string"},
                    "required": {"type": "boolean"},
                },
            },
        },
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["step_id", "title", "action"],
                "properties": {
                    "step_id": {"type": "string"},
                    "title": {"type": "string"},
                    "action": {"type": "string"},
                    "priority": {"type": "string", "enum": sorted(VALID_PRIORITIES)},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "constraint_ids": {"type": "array", "items": {"type": "string"}},
                    "deliverable_ids": {"type": "array", "items": {"type": "string"}},
                    "tool_hint": {"type": "string"},
                },
            },
        },
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "missing_info": {"type": "array", "items": {"type": "string"}},
    },
}
