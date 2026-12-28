"""General, domain-agnostic semantic validator for structured optimization CSVs.

Complements binary file-integrity checks (`file_probe.py`) by catching valid
CSV files that are semantically broken — e.g., duplicate candidate IDs, missing
candidates, blank constraint outcomes, missing rejection reasons for failing
options, multiple/missing/infeasible selected optima, or choosing a non-optimal
feasible row when an objective direction is stated in the task instruction.

Zero external dependencies and zero hardcoded benchmark names or answers.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any

_OPT_PROMPT_RE = re.compile(
    r"\b(optimiz\w*|optimum|optimal|candidate\w*|design\s+option\w*|"
    r"all\s+(?:options|candidates|designs|configurations|alternatives)|"
    r"evaluate\s+all|compare\s+all|select\s+the\s+(?:best|minimum|lightest|cheapest|optimal))\b",
    re.IGNORECASE,
)
_CSV_PROMPT_RE = re.compile(r"\bcsv\b", re.IGNORECASE)
_CONSTR_PROMPT_RE = re.compile(
    r"\b(constraint\w*|feasible|infeasible|pass\s*/?\s*fail|compliant|safety|limit\w*|margin\w*)\b",
    re.IGNORECASE,
)
_REJECT_PROMPT_RE = re.compile(
    r"\b(reject\w*|reason\w*|infeasible|violat\w*|why\s+(?:each|it|they)\s+fail\w*)\b",
    re.IGNORECASE,
)
_SELECT_PROMPT_RE = re.compile(
    r"\b(select\w*|chosen|recommend\w*|optimum|optimal|best\s+(?:design|option|candidate)|"
    r"lightest|cheapest|lowest\s+cost|minimum\s+(?:cost|mass|weight))\b",
    re.IGNORECASE,
)
_MIN_OBJ_RE = re.compile(
    r"\b(minimi[sz]e|minimum|lowest|lightest|cheapest|smallest)\b",
    re.IGNORECASE,
)
_MAX_OBJ_RE = re.compile(
    r"\b(maximi[sz]e|maximum|highest|largest|greatest)\b",
    re.IGNORECASE,
)
_COUNT_RE = re.compile(
    r"\b(?:all|exactly|evaluate|compare|include)\s+(\d{1,3})\s+"
    r"(?:candidate\w*|option\w*|design\w*|section\w*|size\w*|configuration\w*|alternative\w*)\b",
    re.IGNORECASE,
)
# Explicit candidate list after e.g. "candidates: A, B, C" or "options [D1, D2, D3]".
_LIST_RE = re.compile(
    r"\b(?:candidates?|options?|designs?|alternatives?)\s*(?::|=|\bare\b|\()\s*"
    r"([A-Za-z0-9_.\-/]+(?:\s*,\s*(?:and\s+)?[A-Za-z0-9_.\-/]+){1,40})",
    re.IGNORECASE,
)

# Explicit repeated labeled entries like "Design A: ... Design B: ... Design C: ..."
_LABELED_ENTRY_RE = re.compile(
    r"\b(design|option|candidate|alternative|configuration|config|case|variant|section|proposal|plan)\s+"
    r"([A-Za-z0-9][A-Za-z0-9_\-]{0,15})\s*:",
    re.IGNORECASE,
)

# Summary pseudo-rows that duplicate an already-listed optimum instead of using a selection column.
_SUMMARY_ROW_LABELS = frozenset({
    "selected",
    "optimum",
    "optimal",
    "best",
    "winner",
    "recommended",
    "chosen",
    "summary",
    "total",
})
_ID_HINTS = ("candidate_id", "design_id", "option_id", "candidate", "option", "design", "section", "id", "name", "label", "code", "size", "item")
_STATUS_HINTS = ("constraint_status", "feasibility", "feasible", "outcome", "status", "result", "compliant", "pass_fail", "valid", "verdict", "passed", "pass")
_REASON_HINTS = ("rejection_reason", "reject_reason", "failure_reason", "reason", "reject", "violation", "cause", "explanation", "notes", "comment")
_SELECTED_HINTS = ("is_selected", "is_optimal", "is_best", "selected", "chosen", "optimal", "optimum", "best", "winner", "recommended")
_OBJ_HINTS = ("objective", "total_cost", "cost", "mass", "weight", "price", "volume", "area", "power", "loss", "energy", "score")

_PASS_TOKENS = frozenset({"pass", "passed", "feasible", "ok", "true", "yes", "compliant", "valid", "accepted", "selected", "1"})
_FAIL_TOKENS = frozenset({"fail", "failed", "infeasible", "false", "no", "non-compliant", "noncompliant", "invalid", "rejected", "violated", "0"})
_TRUE_TOKENS = frozenset({"true", "yes", "y", "1", "selected", "chosen", "optimal", "optimum", "best", "winner", "recommended", "*"})
_FALSE_TOKENS = frozenset({"false", "no", "n", "0", "", "-", "none", "not selected", "rejected"})
_EMPTY_REASON_TOKENS = frozenset({"", "-", "--", "n/a", "na", "none", "null", "tbd", "todo", "unknown"})


@dataclass
class OptimizationExpectations:
  """Semantic validation expectations inferred strictly from the prompt."""

  is_optimization_report: bool = False
  expected_candidates: list[str] = field(default_factory=list)
  expected_count: int | None = None
  require_constraints: bool = False
  require_rejection_reasons: bool = False
  require_selected_optimum: bool = False
  objective_direction: str | None = None  # "min" | "max" | None

  def to_dict(self) -> dict[str, Any]:
    return asdict(self)


def _norm_token(value: str) -> str:
  return re.sub(r"\s+", " ", (value or "").strip().lower())


def _extract_repeated_labeled_candidates(text: str) -> list[str]:
  """Extracts repeated labeled candidates like 'Design A:', 'Design B:', etc."""
  by_noun: dict[str, list[str]] = {}
  seen_per_noun: dict[str, set[str]] = {}
  for m in _LABELED_ENTRY_RE.finditer(text):
    noun = m.group(1).lower()
    raw_id = m.group(2).strip()
    label = f"{noun.capitalize()} {raw_id}"
    key = raw_id.lower()
    # Skip prose words like "Design note:" or "Option details:"
    if key in {"note", "notes", "info", "details", "summary", "specs", "spec", "table", "report", "list", "criteria", "constraints", "objective", "selection", "results", "result", "data", "requirements"}:
      continue
    seen = seen_per_noun.setdefault(noun, set())
    if key not in seen:
      seen.add(key)
      by_noun.setdefault(noun, []).append(label)
  # Only accept nouns that appear at least twice, picking the largest family.
  families = [vals for vals in by_noun.values() if len(vals) >= 2]
  if not families:
    return []
  families.sort(key=len, reverse=True)
  return families[0]


def _candidate_matches(expected_label: str, seen_ids: set[str]) -> bool:
  """Matches either full label ('design a') or bare token ('a') in the CSV."""
  norm = _norm_token(expected_label)
  if norm in seen_ids:
    return True
  parts = norm.split()
  if len(parts) == 2 and parts[1] in seen_ids:
    return True
  return False


def detect_optimization_expectations(instruction: str) -> OptimizationExpectations:
  """Infers general semantic CSV requirements from task instruction text."""
  text = instruction or ""
  is_opt = bool(_OPT_PROMPT_RE.search(text))
  mentions_csv = bool(_CSV_PROMPT_RE.search(text))
  if not (is_opt and (mentions_csv or "table" in text.lower() or "report" in text.lower())):
    return OptimizationExpectations(is_optimization_report=False)

  expected_cands: list[str] = []
  m_list = _LIST_RE.search(text)
  if m_list:
    raw_items = re.split(r"\s*,\s*(?:and\s+)?", m_list.group(1).strip())
    cleaned = [re.sub(r"^(?:and|or)\s+", "", x.strip().rstrip(".)"), flags=re.IGNORECASE) for x in raw_items]
    # Keep concise identifier-like tokens (avoid matching prose sentences).
    if len(cleaned) >= 2 and all(1 <= len(x) <= 24 for x in cleaned):
      expected_cands = cleaned
  # Fallback / stronger signal: repeated labeled entries ("Design A: ... Design B: ...").
  labeled_cands = _extract_repeated_labeled_candidates(text)
  if len(labeled_cands) > len(expected_cands):
    expected_cands = labeled_cands

  expected_count: int | None = None
  m_cnt = _COUNT_RE.search(text)
  if m_cnt:
    expected_count = int(m_cnt.group(1))
  elif expected_cands:
    expected_count = len(expected_cands)

  obj_dir: str | None = None
  if _MIN_OBJ_RE.search(text) and not _MAX_OBJ_RE.search(text):
    obj_dir = "min"
  elif _MAX_OBJ_RE.search(text) and not _MIN_OBJ_RE.search(text):
    obj_dir = "max"

  return OptimizationExpectations(
      is_optimization_report=True,
      expected_candidates=expected_cands,
      expected_count=expected_count,
      require_constraints=bool(_CONSTR_PROMPT_RE.search(text)),
      require_rejection_reasons=bool(_REJECT_PROMPT_RE.search(text)),
      require_selected_optimum=bool(_SELECT_PROMPT_RE.search(text)),
      objective_direction=obj_dir,
  )


def _find_column(headers: list[str], hints: tuple[str, ...], exclude: set[int] | None = None) -> int | None:
  excluded = exclude or set()
  normed = [re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_") for h in headers]
  # Pass 1: exact normalized match in hint priority order.
  for hint in hints:
    for idx, col in enumerate(normed):
      if idx not in excluded and col == hint:
        return idx
  # Pass 2: substring match in hint priority order.
  for hint in hints:
    for idx, col in enumerate(normed):
      if idx not in excluded and hint in col:
        return idx
  return None


def _parse_float(raw: str) -> float | None:
  cleaned = re.sub(r"[,$\s]", "", (raw or "").strip())
  if not cleaned:
    return None
  try:
    return float(cleaned)
  except ValueError:
    return None


def _classify_outcome(raw: str) -> str:
  tok = _norm_token(raw)
  if tok in _PASS_TOKENS:
    return "PASS"
  if tok in _FAIL_TOKENS:
    return "FAIL"
  if "infeasible" in tok or "fail" in tok or "reject" in tok or "violat" in tok:
    return "FAIL"
  if "feasible" in tok or "pass" in tok or "compliant" in tok:
    return "PASS"
  return "UNKNOWN"


def validate_optimization_csv(
    csv_path: str | Path,
    expectations: OptimizationExpectations,
) -> list[str]:
  """Returns a list of deterministic semantic validation error messages."""
  path = Path(csv_path)
  issues: list[str] = []
  try:
    text = path.read_text(encoding="utf-8-sig", errors="replace")
  except OSError as exc:
    return [f"SEMANTIC CSV ERROR ({path.name}): cannot read file ({exc})"]

  rows = list(csv.reader(text.splitlines()))
  # Strip completely blank trailing lines.
  rows = [r for r in rows if any(cell.strip() for cell in r)]
  if not rows:
    return [f"SEMANTIC CSV ERROR ({path.name}): CSV has no header or data rows."]

  headers = [h.strip() for h in rows[0]]
  data_rows = rows[1:]
  if not data_rows:
    return [f"SEMANTIC CSV ERROR ({path.name}): CSV has header only (0 candidate rows)."]

  n_cols = len(headers)
  jagged = [i + 2 for i, r in enumerate(data_rows) if len(r) != n_cols]
  if jagged:
    issues.append(
        f"SEMANTIC CSV ERROR ({path.name}): malformed row column counts at line(s) {jagged[:5]} (expected {n_cols})."
    )

  # Map semantic columns.
  used: set[int] = set()
  id_col = _find_column(headers, _ID_HINTS, used)
  if id_col is None:
    id_col = 0
  used.add(id_col)
  status_col = _find_column(headers, _STATUS_HINTS, used)
  if status_col is not None:
    used.add(status_col)
  reason_col = _find_column(headers, _REASON_HINTS, used)
  if reason_col is not None:
    used.add(reason_col)
  sel_col = _find_column(headers, _SELECTED_HINTS, used)
  if sel_col is not None:
    used.add(sel_col)
  obj_col = _find_column(headers, _OBJ_HINTS, used)

  # 1. Unique non-empty identifiers.
  seen_ids: dict[str, int] = {}
  dup_ids: list[str] = []
  blank_id_rows: list[int] = []
  row_ids: list[str] = []
  for r_idx, row in enumerate(data_rows, start=2):
    raw_id = row[id_col].strip() if id_col < len(row) else ""
    key = _norm_token(raw_id)
    row_ids.append(key)
    if not key:
      blank_id_rows.append(r_idx)
      continue
    if key in seen_ids:
      dup_ids.append(raw_id)
    else:
      seen_ids[key] = r_idx

  if blank_id_rows:
    issues.append(
        f"SEMANTIC CSV ERROR ({path.name}): blank identifier(s) at row(s) {blank_id_rows[:5]}."
    )
  if dup_ids:
    issues.append(
        f"SEMANTIC CSV ERROR ({path.name}): duplicate candidate identifier(s): {sorted(set(dup_ids))}."
    )

  # 2. Candidate coverage (only against prompt-specified IDs or counts).
  summary_rows = [k for k in seen_ids if k in _SUMMARY_ROW_LABELS]
  if summary_rows:
    issues.append(
        f"SEMANTIC CSV ERROR ({path.name}): duplicate/pseudo summary row(s) detected: "
        f"{sorted(summary_rows)}. Use one row per candidate and mark the optimum in a selection column."
    )
  seen_id_keys = set(seen_ids)
  if expectations.expected_candidates:
    missing = [
        orig for orig in expectations.expected_candidates
        if not _candidate_matches(orig, seen_id_keys)
    ]
    if missing:
      issues.append(
          f"SEMANTIC CSV ERROR ({path.name}): missing required candidate(s): {missing}."
      )
  real_candidate_count = len(seen_id_keys - _SUMMARY_ROW_LABELS)
  if expectations.expected_count is not None and real_candidate_count < expectations.expected_count:
    issues.append(
        f"SEMANTIC CSV ERROR ({path.name}): incomplete candidate coverage — "
        f"found {real_candidate_count} unique candidate(s), expected at least {expectations.expected_count}."
    )

  # 3. Constraint outcomes.
  outcomes: list[str] = []
  if status_col is not None:
    bad_status_rows: list[int] = []
    for r_idx, row in enumerate(data_rows, start=2):
      raw_st = row[status_col].strip() if status_col < len(row) else ""
      cls = _classify_outcome(raw_st)
      outcomes.append(cls)
      if cls == "UNKNOWN":
        bad_status_rows.append(r_idx)
    if bad_status_rows:
      issues.append(
          f"SEMANTIC CSV ERROR ({path.name}): missing or unrecognized constraint outcome(s) "
          f"in column '{headers[status_col]}' at row(s) {bad_status_rows[:5]}."
      )
  elif expectations.require_constraints:
    issues.append(
        f"SEMANTIC CSV ERROR ({path.name}): missing constraint/feasibility outcome column."
    )

  # 4. Rejection reasons for every FAIL/infeasible row.
  if outcomes:
    fail_rows = [i for i, o in enumerate(outcomes) if o == "FAIL"]
    if expectations.require_rejection_reasons and fail_rows:
      if reason_col is None:
        issues.append(
            f"SEMANTIC CSV ERROR ({path.name}): failing/infeasible row(s) present but no "
            "rejection reason column found."
        )
      else:
        missing_reasons: list[str] = []
        for idx in fail_rows:
          row = data_rows[idx]
          reason = row[reason_col].strip() if reason_col < len(row) else ""
          if _norm_token(reason) in _EMPTY_REASON_TOKENS:
            missing_reasons.append(row[id_col].strip() if id_col < len(row) else f"row {idx + 2}")
        if missing_reasons:
          issues.append(
              f"SEMANTIC CSV ERROR ({path.name}): missing rejection reason(s) for failing candidate(s): "
              f"{missing_reasons[:8]}."
          )

  # 5. Selected optimum uniqueness, feasibility, and objective optimality.
  if sel_col is not None:
    selected_indices: list[int] = []
    for idx, row in enumerate(data_rows):
      val = _norm_token(row[sel_col]) if sel_col < len(row) else ""
      if val in _TRUE_TOKENS:
        selected_indices.append(idx)
    if expectations.require_selected_optimum and len(selected_indices) != 1:
      issues.append(
          f"SEMANTIC CSV ERROR ({path.name}): expected exactly 1 selected optimum in "
          f"'{headers[sel_col]}', found {len(selected_indices)}."
      )
    elif len(selected_indices) > 1:
      issues.append(
          f"SEMANTIC CSV ERROR ({path.name}): multiple rows ({len(selected_indices)}) marked as selected."
      )
    if len(selected_indices) == 1:
      sel_idx = selected_indices[0]
      if outcomes and outcomes[sel_idx] == "FAIL":
        sel_name = data_rows[sel_idx][id_col].strip() if id_col < len(data_rows[sel_idx]) else f"row {sel_idx + 2}"
        issues.append(
            f"SEMANTIC CSV ERROR ({path.name}): selected optimum '{sel_name}' failed constraints / is infeasible."
        )
      # Objective optimality check when direction + numeric objective are both known.
      if (
          obj_col is not None
          and expectations.objective_direction in ("min", "max")
          and outcomes
      ):
        feasible_vals: list[tuple[float, int]] = []
        for idx, row in enumerate(data_rows):
          if outcomes[idx] == "PASS" and obj_col < len(row):
            num = _parse_float(row[obj_col])
            if num is not None:
              feasible_vals.append((num, idx))
        sel_num = _parse_float(data_rows[sel_idx][obj_col]) if obj_col < len(data_rows[sel_idx]) else None
        if feasible_vals and sel_num is not None:
          best_val = (
              min(v for v, _ in feasible_vals)
              if expectations.objective_direction == "min"
              else max(v for v, _ in feasible_vals)
          )
          if expectations.objective_direction == "min" and sel_num > best_val + 1e-6:
            issues.append(
                f"SEMANTIC CSV ERROR ({path.name}): selected optimum has '{headers[obj_col]}'={sel_num}, "
                f"worse than best feasible minimum {best_val}."
            )
          elif expectations.objective_direction == "max" and sel_num < best_val - 1e-6:
            issues.append(
                f"SEMANTIC CSV ERROR ({path.name}): selected optimum has '{headers[obj_col]}'={sel_num}, "
                f"worse than best feasible maximum {best_val}."
            )
  elif expectations.require_selected_optimum:
    issues.append(
        f"SEMANTIC CSV ERROR ({path.name}): missing selected/optimum indicator column."
    )

  return issues


def validate_workspace_optimization_csvs(
    workspace_root: str | Path,
    instruction: str,
) -> list[str]:
  """Validates generated optimization CSVs under `workspace_root` (ignores inputs/)."""
  expectations = detect_optimization_expectations(instruction)
  if not expectations.is_optimization_report:
    return []
  root = Path(workspace_root).resolve()
  if not root.exists():
    return []
  all_issues: list[str] = []
  for fp in sorted(root.rglob("*.csv")):
    rel_parts = set(fp.relative_to(root).parts[:-1])
    if rel_parts & {"inputs", "project", ".git", "__pycache__", ".venv"}:
      continue
    all_issues.extend(validate_optimization_csv(fp, expectations))
  return all_issues
