"""Deterministic verification suite covering all non-LLM engineering checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import math
from pathlib import Path
import re
from typing import Any

from veriforge.doc_intel.provenance import ProvenanceStore
from veriforge.planning.calc_tools import safe_eval_expr
from veriforge.planning.schemas import EngineeringPlan
from veriforge.verification.register import ConstraintRegister, RegisterMetrics

_RISKY_ASSUMPTION_RE = re.compile(
    r"\b(guess(?:ed|ing)?|tbd|todo|placeholder|unverified|made\s+up|arbitrary)\b",
    re.IGNORECASE,
)


@dataclass
class VerificationFinding:
  """One deterministic check result."""

  check_type: str  # source | math | unit | constraint | missing_info | assumption | completeness
  severity: str  # critical | high | medium | low
  passed: bool
  message: str
  fix_hint: str = ""
  target_id: str | None = None


@dataclass
class MathAssertion:
  """A formula claim to verify independently using safe AST evaluation."""

  assertion_id: str
  expression: str
  variables: dict[str, float]
  claimed_value: float
  rel_tol: float = 1e-3
  abs_tol: float = 1e-6


@dataclass
class VerificationReport:
  """Aggregated output of a full deterministic verification pass."""

  round_num: int
  metrics: RegisterMetrics
  findings: list[VerificationFinding] = field(default_factory=list)

  @property
  def passed(self) -> bool:
    """True only when G=1 and no critical/high findings failed."""
    if self.metrics.G != 1:
      return False
    return not any(
        (not f.passed) and f.severity in ("critical", "high")
        for f in self.findings
    )

  def failures(self) -> list[VerificationFinding]:
    sev_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    items = [f for f in self.findings if not f.passed]
    items.sort(key=lambda f: (sev_order.get(f.severity, 9), f.check_type))
    return items

  def actionable_feedback(self, max_items: int = 20) -> str:
    """Structured failure brief fed into Phase 6's repair loop."""
    fails = self.failures()
    header = (
        f"Verification Round {self.round_num}: "
        f"{'PASS' if self.passed else 'FAIL'} | "
        f"G={self.metrics.G} | p={self.metrics.p:.2%} | "
        f"{len(fails)} issue(s)"
    )
    if not fails:
      return header
    lines = [header, "Issues to fix (highest severity first):"]
    for idx, f in enumerate(fails[:max_items], start=1):
      hint = f" Fix: {f.fix_hint}" if f.fix_hint else ""
      target = f" [{f.target_id}]" if f.target_id else ""
      lines.append(
          f"{idx}. [{f.severity.upper()} | {f.check_type}]{target} {f.message}.{hint}"
      )
    if len(fails) > max_items:
      lines.append(f"... ({len(fails) - max_items} more issues omitted)")
    return "\n".join(lines)

  def to_dict(self) -> dict[str, Any]:
    return {
        "round_num": self.round_num,
        "passed": self.passed,
        "metrics": asdict(self.metrics),
        "findings": [asdict(f) for f in self.findings],
    }


def check_source_provenance(store: ProvenanceStore) -> list[VerificationFinding]:
  findings: list[VerificationFinding] = []
  for conflict in store.detect_conflicts():
    srcs = "; ".join(
        f"{e['record_id']}={e['value']} {e['unit'] or ''} from {e['source']}"
        for e in conflict["entries"]
    )
    findings.append(
        VerificationFinding(
            check_type="source",
            severity="high",
            passed=False,
            message=f"Conflicting values for {conflict['label']!r}: {srcs}",
            fix_hint="Verify which document revision governs and mark superseded entries.",
            target_id=conflict["label"],
        )
    )
  for rec in store.records.values():
    if rec.confidence == "low":
      findings.append(
          VerificationFinding(
              check_type="source",
              severity="medium",
              passed=False,
              message=f"Low-confidence parameter {rec.record_id} ({rec.label}) from {rec.citation()}",
              fix_hint="Re-read the original document or verify via MCP/Python extractor.",
              target_id=rec.record_id,
          )
      )
  return findings


def check_math_assertions(
    assertions: list[MathAssertion],
) -> list[VerificationFinding]:
  findings: list[VerificationFinding] = []
  for a in assertions:
    try:
      expected = safe_eval_expr(a.expression, a.variables)
    except Exception as exc:
      findings.append(
          VerificationFinding(
              check_type="math",
              severity="high",
              passed=False,
              message=f"Could not evaluate assertion {a.assertion_id!r} ({a.expression}): {exc}",
              fix_hint="Rewrite formula using standard arithmetic/math expressions and numeric variables.",
              target_id=a.assertion_id,
          )
      )
      continue
    ok = math.isclose(
        a.claimed_value, expected, rel_tol=a.rel_tol, abs_tol=a.abs_tol
    )
    if ok:
      findings.append(
          VerificationFinding(
              check_type="math",
              severity="low",
              passed=True,
              message=f"Verified {a.assertion_id}: {a.claimed_value:.6g} == {expected:.6g}",
              target_id=a.assertion_id,
          )
      )
    else:
      findings.append(
          VerificationFinding(
              check_type="math",
              severity="critical",
              passed=False,
              message=(
                  f"Math mismatch for {a.assertion_id}: claimed {a.claimed_value:.6g}, "
                  f"independent recomputation gives {expected:.6g} ({a.expression})"
              ),
              fix_hint=f"Recalculate using {expected:.6g} and re-check downstream values.",
              target_id=a.assertion_id,
          )
      )
  return findings


def check_missing_info(plan: EngineeringPlan) -> list[VerificationFinding]:
  return [
      VerificationFinding(
          check_type="missing_info",
          severity="high",
          passed=False,
          message=f"Unresolved missing information: {item}",
          fix_hint="Search project files/MCP tools for this data, or document an explicit code-based assumption.",
      )
      for item in plan.missing_info
  ]


def check_assumptions(plan: EngineeringPlan) -> list[VerificationFinding]:
  findings: list[VerificationFinding] = []
  for idx, text in enumerate(plan.assumptions, start=1):
    if _RISKY_ASSUMPTION_RE.search(text):
      findings.append(
          VerificationFinding(
              check_type="assumption",
              severity="medium",
              passed=False,
              message=f"Weak/placeholder assumption #{idx}: {text}",
              fix_hint="Replace with a cited engineering standard, calculation, or verified project input.",
              target_id=f"A{idx}",
          )
      )
  return findings


def check_deliverables(
    plan: EngineeringPlan, workspace_root: str | Path
) -> list[VerificationFinding]:
  root = Path(workspace_root).resolve()
  findings: list[VerificationFinding] = []
  for d in plan.deliverables:
    if not d.required:
      continue
    candidate = (root / d.path).resolve()
    try:
      candidate.relative_to(root)
    except ValueError:
      findings.append(
          VerificationFinding(
              check_type="completeness",
              severity="critical",
              passed=False,
              message=f"Deliverable path escapes workspace: {d.path!r}",
              fix_hint="Write deliverable inside the task working directory.",
              target_id=d.deliverable_id,
          )
      )
      continue
    if not candidate.is_file():
      findings.append(
          VerificationFinding(
              check_type="completeness",
              severity="critical",
              passed=False,
              message=f"Missing required deliverable: {d.path}",
              fix_hint=f"Generate {d.path} ({d.format}): {d.description}",
              target_id=d.deliverable_id,
          )
      )
      continue
    if candidate.stat().st_size == 0:
      findings.append(
          VerificationFinding(
              check_type="completeness",
              severity="critical",
              passed=False,
              message=f"Required deliverable is empty (0 bytes): {d.path}",
              fix_hint=f"Populate {d.path} with complete engineering output.",
              target_id=d.deliverable_id,
          )
      )
      continue
    expected_ext = f".{d.format.lower().lstrip('.')}"
    if d.format and candidate.suffix.lower() != expected_ext:
      findings.append(
          VerificationFinding(
              check_type="completeness",
              severity="high",
              passed=False,
              message=(
                  f"Deliverable extension mismatch for {d.path}: "
                  f"got {candidate.suffix!r}, expected {expected_ext!r}"
              ),
              fix_hint=f"Save the deliverable in {d.format} format.",
              target_id=d.deliverable_id,
          )
      )
      continue
    findings.append(
        VerificationFinding(
            check_type="completeness",
            severity="low",
            passed=True,
            message=f"Deliverable present: {d.path} ({candidate.stat().st_size:,} bytes)",
            target_id=d.deliverable_id,
        )
    )
  return findings


def run_all_checks(
    plan: EngineeringPlan,
    register: ConstraintRegister,
    workspace_root: str | Path,
    provenance: ProvenanceStore | None = None,
    math_assertions: list[MathAssertion] | None = None,
    constraint_values: dict[str, tuple[Any, str | None, str]] | None = None,
    round_num: int = 1,
) -> VerificationReport:
  """Runs the complete deterministic verification suite."""
  findings: list[VerificationFinding] = []

  if constraint_values:
    for cid, (val, unit, evidence) in constraint_values.items():
      register.evaluate(cid, val, unit, evidence=evidence, round_num=round_num)

  for entry in register.entries.values():
    if entry.status == "FAIL":
      is_unit_err = "unit" in entry.evidence.lower() or "dimension" in entry.evidence.lower()
      findings.append(
          VerificationFinding(
              check_type="unit" if is_unit_err else "constraint",
              severity="critical" if entry.is_hard else "medium",
              passed=False,
              message=(
                  f"{'HARD' if entry.is_hard else 'Soft'} constraint {entry.constraint_id} "
                  f"({entry.label}) failed: got {entry.actual} {entry.actual_unit or ''}, "
                  f"expected {entry.expected} ({entry.evidence})"
              ),
              fix_hint=(
                  "Fix unit conversion and re-check."
                  if is_unit_err
                  else "Modify design parameters to satisfy this constraint before finalizing."
              ),
              target_id=entry.constraint_id,
          )
      )
    elif entry.status == "UNVERIFIED":
      findings.append(
          VerificationFinding(
              check_type="constraint",
              severity="critical" if entry.is_hard else "medium",
              passed=False,
              message=(
                  f"{'HARD' if entry.is_hard else 'Soft'} constraint {entry.constraint_id} "
                  f"({entry.label}) has not been verified yet"
              ),
              fix_hint="Compute and record the actual value + unit for this constraint.",
              target_id=entry.constraint_id,
          )
      )

  if provenance is not None:
    findings.extend(check_source_provenance(provenance))
  if math_assertions:
    findings.extend(check_math_assertions(math_assertions))
  findings.extend(check_missing_info(plan))
  findings.extend(check_assumptions(plan))
  findings.extend(check_deliverables(plan, workspace_root))

  return VerificationReport(
      round_num=round_num,
      metrics=register.metrics(),
      findings=findings,
  )
