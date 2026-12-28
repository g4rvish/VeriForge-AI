"""Bounded self-correction loop controller with loop detection and honesty.

Controls when to stop, when to repair, and guarantees we never spin forever
or falsely claim success when unresolved failures remain.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import re
from typing import Any

from veriforge.verification.checks import VerificationReport
from veriforge.verification.register import ConstraintRegister
from veriforge.verification.reviewer import ReviewResult

_WS_RE = re.compile(r"\s+")


@dataclass
class AttemptRecord:
  round_num: int
  passed: bool
  G: int
  p: float
  failure_count: int
  failure_signature: str
  improved_best: bool
  reviewer_verdict: str = "SKIPPED"


@dataclass
class RepairDecision:
  action: str  # DONE | REPAIR | STOP_MAX_RETRIES | STOP_STALLED | STOP_OUT_OF_TIME
  reason: str
  round_num: int
  prompt: str = ""
  should_restore_best: bool = False


def failure_signature(
    det_report: VerificationReport, review: ReviewResult | None = None
) -> str:
  """Stable digest of current failures to catch identical repeating loops."""
  parts = sorted(
      f"{f.check_type}|{f.severity}|{f.target_id or ''}|"
      f"{_WS_RE.sub(' ', f.message.strip().lower())}"
      for f in det_report.failures()
  )
  if review is not None and not review.passed:
    parts.extend(
        sorted(
            f"review|{i.severity}|{_WS_RE.sub(' ', i.description.strip().lower())}"
            for i in review.issues
        )
    )
  payload = "\n".join(parts).encode("utf-8")
  return hashlib.sha256(payload).hexdigest()[:16]


class RepairController:
  """Decides whether to finish, run a targeted repair, or halt cleanly."""

  def __init__(
      self,
      max_retries: int = 3,
      min_time_left_sec: float = 240.0,
      max_same_signature: int = 2,
  ):
    if max_retries < 0:
      raise ValueError("max_retries must be >= 0")
    self.max_retries = max_retries
    self.min_time_left_sec = min_time_left_sec
    self.max_same_signature = max(2, max_same_signature)
    self.history: list[AttemptRecord] = []
    self._seen_signatures: dict[str, int] = {}

  def evaluate_round(
      self,
      round_num: int,
      det_report: VerificationReport,
      register: ConstraintRegister,
      review: ReviewResult | None = None,
      improved_best: bool = False,
      time_left_sec: float | None = None,
      best_round: int | None = None,
  ) -> RepairDecision:
    """Evaluates verification results and emits the next control action."""
    review_ok = True if review is None else review.passed
    fully_passed = det_report.passed and review_ok
    sig = failure_signature(det_report, review)
    self._seen_signatures[sig] = self._seen_signatures.get(sig, 0) + 1

    self.history.append(
        AttemptRecord(
            round_num=round_num,
            passed=fully_passed,
            G=det_report.metrics.G,
            p=det_report.metrics.p,
            failure_count=len(det_report.failures())
            + (len(review.issues) if (review and not review.passed) else 0),
            failure_signature=sig,
            improved_best=improved_best,
            reviewer_verdict=review.verdict if review else "SKIPPED",
        )
    )

    if fully_passed:
      return RepairDecision(
          action="DONE",
          reason="All deterministic checks, hard constraints (G=1), and review passed.",
          round_num=round_num,
      )

    need_restore = best_round is not None and best_round < round_num

    if time_left_sec is not None and time_left_sec < self.min_time_left_sec:
      return RepairDecision(
          action="STOP_OUT_OF_TIME",
          reason=(
              f"Only {int(time_left_sec)}s remain (< {int(self.min_time_left_sec)}s "
              "minimum for another repair round)."
          ),
          round_num=round_num,
          prompt=self.unresolved_summary(det_report, review, best_round),
          should_restore_best=need_restore,
      )

    if self._seen_signatures[sig] >= self.max_same_signature:
      return RepairDecision(
          action="STOP_STALLED",
          reason=(
              f"Repeated identical failure signature ({sig}) "
              f"{self._seen_signatures[sig]} times; stopping to prevent an infinite loop."
          ),
          round_num=round_num,
          prompt=self.unresolved_summary(det_report, review, best_round),
          should_restore_best=need_restore,
      )

    retries_used = round_num - 1
    if retries_used >= self.max_retries:
      return RepairDecision(
          action="STOP_MAX_RETRIES",
          reason=f"Exhausted max_retries={self.max_retries}.",
          round_num=round_num,
          prompt=self.unresolved_summary(det_report, review, best_round),
          should_restore_best=need_restore,
      )

    return RepairDecision(
        action="REPAIR",
        reason=(
            f"Verification failed (G={det_report.metrics.G}, p={det_report.metrics.p:.2%}); "
            f"starting repair {retries_used + 1}/{self.max_retries}."
        ),
        round_num=round_num,
        prompt=self.build_repair_prompt(det_report, register, review, retries_used + 1),
    )

  def build_repair_prompt(
      self,
      det_report: VerificationReport,
      register: ConstraintRegister,
      review: ReviewResult | None,
      retry_num: int,
  ) -> str:
    """Builds focused, actionable feedback for the next repair attempt."""
    lines = [
        f"=== VERIFORGE REPAIR ROUND {retry_num}/{self.max_retries} ===",
        "Fix every issue below WITHOUT breaking any already-passing hard constraints.",
        "Re-run calculations in Python and update the required deliverable files.",
        "",
        det_report.actionable_feedback(),
        "",
        register.markdown_report(),
    ]
    if review is not None and not review.passed and review.issues:
      lines.append("")
      lines.append("Independent reviewer issues:")
      for idx, issue in enumerate(review.issues, start=1):
        hint = f" Fix: {issue.fix_hint}" if issue.fix_hint else ""
        lines.append(
            f"{idx}. [{issue.severity.upper()}] {issue.description}{hint}"
        )
    return "\n".join(lines)

  def unresolved_summary(
      self,
      det_report: VerificationReport,
      review: ReviewResult | None = None,
      best_round: int | None = None,
  ) -> str:
    """Honest disclosure of remaining errors when stopping without full PASS."""
    lines = [
        "=== VERIFORGE HONEST STATUS: UNRESOLVED ISSUES REMAIN ===",
        f"Best preserved snapshot: round {best_round}" if best_round is not None else "No prior passing snapshot saved.",
        det_report.actionable_feedback(),
    ]
    if review is not None and not review.passed and review.issues:
      lines.append("Unresolved reviewer issues:")
      for idx, issue in enumerate(review.issues, start=1):
        lines.append(f"  {idx}. [{issue.severity.upper()}] {issue.description}")
    return "\n".join(lines)

  def history_dicts(self) -> list[dict[str, Any]]:
    return [asdict(item) for item in self.history]
