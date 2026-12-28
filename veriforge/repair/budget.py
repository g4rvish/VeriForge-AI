"""Token/cost/call budget guards, duplicate-read cache, and state card builder."""

from __future__ import annotations

from dataclasses import dataclass
import re

from veriforge.doc_intel.provenance import ProvenanceStore
from veriforge.planning.schemas import EngineeringPlan
from veriforge.verification.register import ConstraintRegister

# Conservative whitelist: if a bash command contains anything beyond simple
# inspection commands (or pipes to writers/redirects), clear the read cache.
_MUTATION_HINT_RE = re.compile(
    r"(>|>>|\btee\b|\bsed\s+-i|\brm\b|\bmv\b|\bcp\b|\bchmod\b|\bchown\b|"
    r"\btouch\b|\bmkdir\b|\bpython3?\b|\bperl\b|\bnode\b|\bunzip\b|\btar\b|"
    r"\bpip\b|\buv\b|\bmake\b|\bawk\b)",
    re.IGNORECASE,
)


@dataclass
class BudgetLimits:
  """Optional per-task caps (0 or None means unlimited)."""

  max_total_tokens: int = 0
  max_llm_calls: int = 0
  max_cost_usd: float = 0.0
  prompt_usd_per_1m: float = 0.0
  completion_usd_per_1m: float = 0.0
  cached_usd_per_1m: float = 0.0


class BudgetTracker:
  """Tracks token usage, call counts, and optional cost/token caps."""

  def __init__(self, limits: BudgetLimits | None = None):
    self.limits = limits or BudgetLimits()
    self.prompt_tokens = 0
    self.completion_tokens = 0
    self.cached_tokens = 0
    self.llm_calls = 0

  @property
  def total_tokens(self) -> int:
    return self.prompt_tokens + self.completion_tokens

  @property
  def estimated_cost_usd(self) -> float:
    uncached = max(0, self.prompt_tokens - self.cached_tokens)
    return (
        uncached * self.limits.prompt_usd_per_1m
        + self.cached_tokens * self.limits.cached_usd_per_1m
        + self.completion_tokens * self.limits.completion_usd_per_1m
    ) / 1_000_000.0

  def record(
      self,
      prompt_tokens: int = 0,
      completion_tokens: int = 0,
      cached_tokens: int = 0,
  ) -> None:
    self.prompt_tokens += max(0, int(prompt_tokens))
    self.completion_tokens += max(0, int(completion_tokens))
    self.cached_tokens += max(0, int(cached_tokens))
    self.llm_calls += 1

  def check_limit(self) -> str | None:
    """Returns a stop-reason string if any configured cap is exceeded."""
    lim = self.limits
    if lim.max_llm_calls > 0 and self.llm_calls >= lim.max_llm_calls:
      return f"Reached MAX_LLM_CALLS limit ({self.llm_calls}/{lim.max_llm_calls})."
    if lim.max_total_tokens > 0 and self.total_tokens >= lim.max_total_tokens:
      return f"Reached MAX_TASK_TOKENS limit ({self.total_tokens:,}/{lim.max_total_tokens:,})."
    if lim.max_cost_usd > 0 and self.estimated_cost_usd >= lim.max_cost_usd:
      return (
          f"Reached MAX_TASK_COST_USD limit "
          f"(${self.estimated_cost_usd:.4f}/${lim.max_cost_usd:.4f})."
      )
    return None

  def summary(self) -> str:
    cost_part = (
        f", est. ${self.estimated_cost_usd:.4f}"
        if (
            self.limits.prompt_usd_per_1m
            or self.limits.completion_usd_per_1m
            or self.limits.max_cost_usd
        )
        else ""
    )
    return (
        f"Budget: {self.llm_calls} calls, {self.prompt_tokens:,} in "
        f"({self.cached_tokens:,} cached), {self.completion_tokens:,} out{cost_part}"
    )


class FileReadCache:
  """Prevents re-sending identical unchanged text files into context."""

  def __init__(self, enabled: bool = True):
    self.enabled = enabled
    self._seen: dict[str, int] = {}  # resolved_path -> char_count
    self.hits = 0
    self.saved_chars = 0

  def note_read(self, resolved_path: str, content: str) -> str | None:
    """Returns a compact dedup hint if unchanged, else records and returns None."""
    if not self.enabled:
      return None
    size = len(content)
    prev = self._seen.get(resolved_path)
    if prev is not None and prev == size and size > 400:
      self.hits += 1
      self.saved_chars += size
      return (
          f"[VeriForge cache: {resolved_path} ({size:,} chars) was already read "
          "and has not been modified since. Refer to the earlier read above, or "
          "inspect specific lines with bash if you need a fresh excerpt.]"
      )
    self._seen[resolved_path] = size
    return None

  def invalidate(self, resolved_path: str) -> None:
    self._seen.pop(resolved_path, None)

  def invalidate_all(self) -> None:
    self._seen.clear()

  def invalidate_if_mutating_bash(self, command: str) -> bool:
    """Conservatively clears cache whenever a bash command might write files."""
    if _MUTATION_HINT_RE.search(command):
      self.invalidate_all()
      return True
    return False


class BashRepeatGuard:
  """Catches repeated identical bash calls (e.g. 14x identical `ls` loops)."""

  def __init__(self, max_repeats: int = 2):
    self.max_repeats = max(1, max_repeats)
    self._counts: dict[str, int] = {}
    self.blocked = 0

  @staticmethod
  def _norm(command: str) -> str:
    return re.sub(r"\s+", " ", command.strip())

  def check_before_run(self, command: str) -> str | None:
    """Returns a loop-breaker message if `command` is repeating too often."""
    key = self._norm(command)
    if not key:
      return None
    count = self._counts.get(key, 0) + 1
    self._counts[key] = count
    if count > self.max_repeats:
      self.blocked += 1
      return (
          f"[VeriForge loop guard: you already ran this exact bash command "
          f"{count - 1} time(s) with no file edits in between. STOP repeating it. "
          "Use the previous output, read a specific file with read_file/python3, "
          "or move forward to creating/verifying deliverables.]"
      )
    return None

  def reset(self) -> None:
    """Clears repeat counts after any file modification."""
    self._counts.clear()


def build_state_card(
    plan: EngineeringPlan | None = None,
    register: ConstraintRegister | None = None,
    provenance: ProvenanceStore | None = None,
    budget: BudgetTracker | None = None,
) -> str:
  """Builds a concise state block safe to re-inject after context compaction."""
  sections: list[str] = ["=== VERIFORGE STATE CARD ==="]
  if budget is not None:
    sections.append(budget.summary())
  if plan is not None:
    sections.append(plan.compact_summary())
  if register is not None:
    sections.append(register.markdown_report())
  if provenance is not None and provenance.records:
    sections.append(provenance.compact_table(max_rows=20))
  return "\n\n".join(sections)
