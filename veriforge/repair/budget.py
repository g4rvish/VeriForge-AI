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

_INLINE_PY_RE = re.compile(r"\bpython3?\s+-c\b", re.IGNORECASE)
_QUOTED_LITERAL_RE = re.compile(r'(""".*?"""|\'\'\'.*?\'\'\'|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')', re.DOTALL)
_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_ERROR_LINE_RE = re.compile(
    r"(syntaxerror|indentationerror|nameerror|typeerror|valueerror|filenotfounderror|"
    r"importerror|modulenotfounderror|permissionerror|unexpected eof|command not found|"
    r"no such file or directory|invalid syntax)",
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
    self.api_attempts = 0
    self.worker_calls = 0
    self.reviewer_calls = 0
    self.compaction_calls = 0
    self.retry_attempts = 0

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

  def record_attempt(self, role: str = "worker", is_retry: bool = False) -> None:
    """Counts every outgoing HTTP request, including retries and usage-less calls."""
    self.api_attempts += 1
    if is_retry:
      self.retry_attempts += 1
    if role == "reviewer":
      self.reviewer_calls += 1
    elif role == "compaction":
      self.compaction_calls += 1
    else:
      self.worker_calls += 1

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
    used_calls = max(self.llm_calls, self.api_attempts)
    if lim.max_llm_calls > 0 and used_calls >= lim.max_llm_calls:
      return (
          f"Reached MAX_LLM_CALLS limit ({used_calls}/{lim.max_llm_calls}; "
          f"worker={self.worker_calls}, reviewer={self.reviewer_calls}, "
          f"compaction={self.compaction_calls}, retries={self.retry_attempts})."
      )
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
    used_calls = max(self.llm_calls, self.api_attempts)
    return (
        f"Budget: {used_calls} calls "
        f"(worker={self.worker_calls}, reviewer={self.reviewer_calls}, "
        f"compaction={self.compaction_calls}, retries={self.retry_attempts}), "
        f"{self.prompt_tokens:,} in ({self.cached_tokens:,} cached), "
        f"{self.completion_tokens:,} out{cost_part}"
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


def is_complex_inline_python(command: str) -> bool:
  """True for multi-line or long inline `python3 -c` snippets."""
  if not _INLINE_PY_RE.search(command):
    return False
  return (
      len(command) > 160
      or "\n" in command
      or "\\n" in command
      or '"""' in command
      or "'''" in command
  )


def command_skeleton(command: str) -> str:
  """Collapses literals/numbers/whitespace to match slightly varied retries."""
  if is_complex_inline_python(command):
    return "COMPLEX_INLINE_PYTHON"
  text = _QUOTED_LITERAL_RE.sub("<STR>", command)
  text = _NUM_RE.sub("<N>", text)
  return re.sub(r"\s+", " ", text.strip().lower())


def _error_kind(output: str) -> str:
  m = _ERROR_LINE_RE.search(output or "")
  return m.group(1).lower() if m else "nonzero_exit"


class BashRepeatGuard:
  """Blocks exact repeats AND repeated slightly varied failing bash commands.

  Only resets on *effective* file modifications (`write_file`, `edit_file`, or
  a `bash` command that exited 0 AND changed the workspace state). Failed,
  timed-out, or ineffective mutating commands NEVER reset this guard.
  """

  def __init__(self, max_repeats: int = 2, max_failed_similar: int = 2):
    self.max_repeats = max(1, max_repeats)
    self.max_failed_similar = max(1, max_failed_similar)
    self._exact_counts: dict[str, int] = {}
    self._failed_skeleton_counts: dict[str, int] = {}
    self._failed_complex_py_count = 0
    self.blocked = 0

  @staticmethod
  def _norm(command: str) -> str:
    return re.sub(r"\s+", " ", command.strip())

  def check_before_run(self, command: str) -> str | None:
    """Returns a loop-breaker message if the command repeats or stalls."""
    key = self._norm(command)
    if not key:
      return None

    # 1. Exact duplicate call guard.
    count = self._exact_counts.get(key, 0) + 1
    self._exact_counts[key] = count
    if count > self.max_repeats:
      self.blocked += 1
      hint = (
          " Use write_file to create a .py script and execute it with `python3 script.py`."
          if is_complex_inline_python(command)
          else " Use the previous output, read a specific file with read_file, or move forward."
      )
      return (
          f"[VeriForge loop guard: you already ran this exact bash command "
          f"{count - 1} time(s) with no effective workspace changes. STOP repeating it.{hint}]"
      )

    # 2. Complex inline `python3 -c` failure guard (even with minor edits).
    if (
        is_complex_inline_python(command)
        and self._failed_complex_py_count >= self.max_failed_similar
    ):
      self.blocked += 1
      return (
          f"[VeriForge loop guard: complex inline `python3 -c` has already failed "
          f"{self._failed_complex_py_count} time(s). STOP using inline `python3 -c` "
          "for multi-line scripts. Use `write_file` to create a .py file (e.g. "
          "`solve.py`), then execute `python3 solve.py` in a separate bash call.]"
      )

    # 3. Similar failing command skeleton guard (catches minor variations).
    skel = command_skeleton(command)
    fail_cnt = self._failed_skeleton_counts.get(skel, 0)
    if fail_cnt >= self.max_failed_similar:
      self.blocked += 1
      return (
          f"[VeriForge loop guard: a very similar bash command already failed "
          f"{fail_cnt} time(s) ({skel[:80]}). STOP retrying slight variations. "
          "Switch approach (e.g., use `write_file` for scripts or inspect the exact error).]"
      )
    return None

  def record_outcome(
      self,
      command: str,
      exit_code: int,
      output: str = "",
      *,
      timed_out: bool = False,
      workspace_changed: bool = False,
  ) -> str:
    """Updates guard state from a real tool outcome and returns optional coaching tip."""
    failed = timed_out or exit_code != 0
    if failed:
      skel = command_skeleton(command)
      self._failed_skeleton_counts[skel] = self._failed_skeleton_counts.get(skel, 0) + 1
      if is_complex_inline_python(command):
        self._failed_complex_py_count += 1
        err_kind = _error_kind(output)
        return (
            f"\n[VeriForge tip: complex inline `python3 -c` failed ({err_kind}). "
            "Do NOT tweak and retry `python3 -c`. Use `write_file` to save a `.py` "
            "script, then run `python3 <script>.py` separately.]"
        )
      return ""

    # Only reset when a command succeeded AND genuinely modified the workspace!
    if workspace_changed:
      self.reset()
    return ""

  def reset(self) -> None:
    """Clears repeat/failure counters after a verified effective workspace change."""
    self._exact_counts.clear()
    self._failed_skeleton_counts.clear()
    self._failed_complex_py_count = 0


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


_DAILY_QUOTA_RE = re.compile(
    r"(generaterequestsperday|requests per day limit|per[- ]day limit|"
    r"daily quota|quota exceeded.*day)",
    re.IGNORECASE,
)


def is_daily_quota_error(message: str) -> bool:
  """Returns True when an HTTP 429 error reflects daily RPD exhaustion.

  Daily limits cannot recover within seconds/minutes of backoff retries; failing
  fast prevents burning time and spamming exhausted endpoints.
  """
  return bool(_DAILY_QUOTA_RE.search(message or ""))


class ProgressStallTracker:
  """Detects sustained lack of productive progress across turns.

  Legitimate read-only engineering analysis (reading *new* files, running *new*
  inspection queries) counts as progress and resets the counter. A turn counts
  as stalled ONLY when the workspace fingerprint is unchanged, no file mutation
  occurred, AND every tool call repeated an already-seen action signature.
  Set `max_stall_turns=0` to disable.
  """

  def __init__(self, max_stall_turns: int = 0):
    self.max_stall_turns = max(0, int(max_stall_turns))
    self.stalled_turns = 0
    self._last_fp: str | None = None
    self._seen_actions: set[str] = set()

  def record_turn(
      self,
      workspace_fp: str | None,
      *,
      mutated: bool = False,
      tool_names: tuple[str, ...] = (),
      action_sigs: tuple[str, ...] = (),
  ) -> str | None:
    """Updates stall counter; returns a stop reason string if tripped."""
    if self.max_stall_turns <= 0:
      return None
    if mutated:
      self.stalled_turns = 0
      self._last_fp = workspace_fp
      self._seen_actions.update(action_sigs)
      return None
    if workspace_fp is not None and self._last_fp is not None and workspace_fp != self._last_fp:
      self.stalled_turns = 0
      self._last_fp = workspace_fp
      self._seen_actions.update(action_sigs)
      return None
    if workspace_fp is not None and self._last_fp is None:
      self._last_fp = workspace_fp
    if not tool_names:
      # Conversational / planning turn without tool execution.
      return None
    if action_sigs:
      has_new_action = any(sig not in self._seen_actions for sig in action_sigs)
      self._seen_actions.update(action_sigs)
      if has_new_action:
        self.stalled_turns = 0
        return None
    self.stalled_turns += 1
    if self.stalled_turns >= self.max_stall_turns:
      return (
          f"Stopped after {self.stalled_turns} consecutive turns with no "
          "measurable workspace progress or new inspections (stall guard)."
      )
    return None
