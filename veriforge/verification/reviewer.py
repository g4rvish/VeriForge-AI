"""Independent fresh-context LLM reviewer prompt builder and strict parser.

The reviewer receives ONLY the task instruction, plan, provenance table,
deterministic verification report, and deliverable summary — NEVER the
worker's chain-of-thought — avoiding confirmation bias.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re

from veriforge.doc_intel.provenance import ProvenanceStore
from veriforge.planning.planner import extract_json_object
from veriforge.planning.schemas import EngineeringPlan
from veriforge.verification.checks import VerificationReport

REVIEWER_SYSTEM = (
    "You are an independent senior engineering QA reviewer. You did NOT produce "
    "the solution below. Your job is to catch real engineering errors, missing "
    "deliverables, wrong units, unverified hard safety constraints, or unsupported "
    "claims.\n"
    "Respond ONLY with valid JSON matching:\n"
    '{"verdict": "PASS" | "FAIL", "issues": [{"severity": "critical"|"high"|"medium"|"low", '
    '"description": "...", "fix_hint": "..."}]}'
)

_NUMBERED_RE = re.compile(r"^\s*\d+[.)]\s+(.+)$", re.MULTILINE)


@dataclass
class ReviewIssue:
  severity: str
  description: str
  fix_hint: str = ""


@dataclass
class ReviewResult:
  passed: bool
  verdict: str  # PASS | FAIL | UNPARSEABLE
  issues: list[ReviewIssue] = field(default_factory=list)
  raw_text: str = ""


def build_reviewer_messages(
    task_instruction: str,
    plan: EngineeringPlan,
    det_report: VerificationReport,
    provenance: ProvenanceStore | None,
    deliverable_summary: str,
) -> list[dict[str, str]]:
  """Constructs isolated messages for an independent reviewer call."""
  prov_text = provenance.compact_table() if provenance else "(no provenance records)"
  user_content = (
      f"=== TASK INSTRUCTION ===\n{task_instruction}\n\n"
      f"=== PLAN SUMMARY ===\n{plan.compact_summary()}\n\n"
      f"=== VERIFIED SOURCE DATA ===\n{prov_text}\n\n"
      f"=== DETERMINISTIC CHECK REPORT ===\n{det_report.actionable_feedback()}\n\n"
      f"=== FINAL DELIVERABLE SUMMARY ===\n{deliverable_summary}\n\n"
      "Check whether every mandatory requirement and hard safety constraint is "
      "rigorously satisfied, units are consistent, and nothing is fabricated."
  )
  return [
      {"role": "system", "content": REVIEWER_SYSTEM},
      {"role": "user", "content": user_content},
  ]


def parse_review_response(raw_text: str) -> ReviewResult:
  """Strictly parses reviewer output; blank or ambiguous replies NEVER pass."""
  text = (raw_text or "").strip()
  if not text:
    return ReviewResult(
        passed=False,
        verdict="UNPARSEABLE",
        issues=[ReviewIssue("high", "Reviewer returned an empty response.")],
        raw_text=text,
    )

  # Preferred: strict JSON output.
  try:
    data = extract_json_object(text)
    verdict = str(data.get("verdict") or "").strip().upper()
    issues = [
        ReviewIssue(
            severity=str(item.get("severity") or "medium").lower(),
            description=str(item.get("description") or "").strip(),
            fix_hint=str(item.get("fix_hint") or "").strip(),
        )
        for item in (data.get("issues") or [])
        if isinstance(item, dict) and str(item.get("description") or "").strip()
    ]
    if verdict == "PASS" and not any(i.severity in ("critical", "high") for i in issues):
      return ReviewResult(passed=True, verdict="PASS", issues=issues, raw_text=text)
    if verdict in ("PASS", "FAIL"):
      return ReviewResult(passed=False, verdict="FAIL", issues=issues, raw_text=text)
  except Exception:
    pass

  # Conservative text fallback: exact PASS token alone counts as PASS.
  if text.upper() in ("PASS", "VERDICT: PASS"):
    return ReviewResult(passed=True, verdict="PASS", issues=[], raw_text=text)

  numbered = _NUMBERED_RE.findall(text)
  if numbered:
    return ReviewResult(
        passed=False,
        verdict="FAIL",
        issues=[ReviewIssue("high", line.strip()) for line in numbered],
        raw_text=text,
    )

  return ReviewResult(
      passed=False,
      verdict="UNPARSEABLE",
      issues=[ReviewIssue("high", f"Ambiguous reviewer output: {text[:240]}")],
      raw_text=text,
  )
