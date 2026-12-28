"""Structured plan parsing, priority scheduling, and dependency validation.

Uses Kahn's topological sort with a min-heap so steps satisfying hard
constraints (G-gate) are scheduled ahead of lower-priority work while
honoring every dependency edge and detecting cycles explicitly.
"""

from __future__ import annotations

import heapq
import json
import re

from veriforge.planning.schemas import (
    EngineeringPlan,
    PLAN_JSON_SCHEMA,
    PRIORITY_WEIGHT,
    PlanStep,
)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


class PlanCycleError(ValueError):
  """Raised when plan step dependencies contain a cycle."""


def extract_json_object(raw_text: str) -> dict:
  """Extracts a JSON object from raw text or a markdown ```json block."""
  text = raw_text.strip()
  if not text:
    raise ValueError("Empty planner response; expected JSON object")
  try:
    parsed = json.loads(text)
    if isinstance(parsed, dict):
      return parsed
  except json.JSONDecodeError:
    pass

  fence = _JSON_FENCE_RE.search(text)
  if fence:
    parsed = json.loads(fence.group(1))
    if isinstance(parsed, dict):
      return parsed

  # Fallback: slice from first '{' to last '}'.
  start = text.find("{")
  end = text.rfind("}")
  if start != -1 and end > start:
    parsed = json.loads(text[start : end + 1])
    if isinstance(parsed, dict):
      return parsed

  raise ValueError("Could not locate valid JSON object in planner response")


def parse_plan_json(raw_text: str) -> EngineeringPlan:
  """Parses and validates an `EngineeringPlan` from model output."""
  data = extract_json_object(raw_text)
  plan = EngineeringPlan.from_dict(data)
  # Validate step ordering immediately so cycles never enter execution.
  plan.steps = prioritize_steps(plan)
  return plan


def _step_rank(step: PlanStep, hard_ids: set[str], index: int) -> tuple[int, int, int]:
  """Lower tuple runs earlier: (touches_hard_constraint, priority_weight, original_idx)."""
  touches_hard = 0 if any(cid in hard_ids for cid in step.constraint_ids) else 1
  weight = PRIORITY_WEIGHT[step.priority]
  return (touches_hard, weight, index)


def prioritize_steps(plan: EngineeringPlan) -> list[PlanStep]:
  """Returns steps in valid dependency order, prioritizing hard constraints.

  Raises:
    ValueError: If duplicate step IDs or unknown dependencies exist.
    PlanCycleError: If step dependencies form a cycle.
  """
  if not plan.steps:
    return []

  by_id: dict[str, PlanStep] = {}
  orig_idx: dict[str, int] = {}
  for idx, step in enumerate(plan.steps):
    if step.step_id in by_id:
      raise ValueError(f"Duplicate step_id: {step.step_id!r}")
    by_id[step.step_id] = step
    orig_idx[step.step_id] = idx

  hard_ids = {c.constraint_id for c in plan.hard_constraints()}
  indegree: dict[str, int] = {sid: 0 for sid in by_id}
  children: dict[str, list[str]] = {sid: [] for sid in by_id}

  for step in plan.steps:
    for dep in step.depends_on:
      if dep not in by_id:
        raise ValueError(
            f"Step {step.step_id!r} depends on unknown step {dep!r}"
        )
      children[dep].append(step.step_id)
      indegree[step.step_id] += 1

  heap: list[tuple[int, int, int, str]] = []
  for sid, deg in indegree.items():
    if deg == 0:
      r = _step_rank(by_id[sid], hard_ids, orig_idx[sid])
      heapq.heappush(heap, (*r, sid))

  ordered: list[PlanStep] = []
  while heap:
    _, _, _, sid = heapq.heappop(heap)
    ordered.append(by_id[sid])
    for nxt in children[sid]:
      indegree[nxt] -= 1
      if indegree[nxt] == 0:
        r = _step_rank(by_id[nxt], hard_ids, orig_idx[nxt])
        heapq.heappush(heap, (*r, nxt))

  if len(ordered) != len(plan.steps):
    stuck = sorted(sid for sid, deg in indegree.items() if deg > 0)
    raise PlanCycleError(f"Dependency cycle detected among steps: {stuck}")

  return ordered


def next_runnable_steps(plan: EngineeringPlan) -> list[PlanStep]:
  """Returns pending steps whose dependencies are all marked `done`."""
  done_ids = {s.step_id for s in plan.steps if s.status == "done"}
  hard_ids = {c.constraint_id for c in plan.hard_constraints()}
  runnable = [
      s
      for s in plan.steps
      if s.status == "pending" and all(d in done_ids for d in s.depends_on)
  ]
  runnable.sort(key=lambda s: _step_rank(s, hard_ids, 0))
  return runnable


def build_planner_prompt(task_instruction: str, inventory_summary: str) -> str:
  """Builds a concise prompt asking the model for a strict JSON plan."""
  schema_str = json.dumps(PLAN_JSON_SCHEMA, indent=2)
  return (
      "Extract all engineering requirements, mandatory hard constraints (is_hard=true "
      "for safety/feasibility gates), soft objectives, required deliverables, assumptions, "
      "missing information, and an ordered step-by-step execution plan.\n\n"
      "Respond with ONLY a valid JSON object matching this schema:\n"
      f"{schema_str}\n\n"
      f"=== PROJECT INVENTORY ===\n{inventory_summary}\n\n"
      f"=== TASK INSTRUCTION ===\n{task_instruction}"
  )
