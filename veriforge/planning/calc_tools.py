"""Deterministic engineering calculation, unit conversion, and check helpers.

Uses `pint` automatically if installed; otherwise falls back to an exact built-in
SI engineering unit conversion table covering the most common civil, structural,
mechanical, and electrical units. Uses an AST whitelist for safe math evaluation
(never raw `eval`).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
import importlib.util
import math
import operator
from typing import Any

from veriforge.planning.schemas import Constraint

# (dimension, scale_to_si_base)
_UNIT_TABLE: dict[str, tuple[str, float]] = {
    # Length -> meter (m)
    "m": ("length", 1.0),
    "mm": ("length", 1e-3),
    "cm": ("length", 1e-2),
    "km": ("length", 1e3),
    "in": ("length", 0.0254),
    "ft": ("length", 0.3048),
    # Area -> m^2
    "m2": ("area", 1.0),
    "m^2": ("area", 1.0),
    "mm2": ("area", 1e-6),
    "mm^2": ("area", 1e-6),
    "cm2": ("area", 1e-4),
    "cm^2": ("area", 1e-4),
    "in2": ("area", 0.0254**2),
    "ft2": ("area", 0.3048**2),
    # Mass -> kg
    "kg": ("mass", 1.0),
    "g": ("mass", 1e-3),
    "t": ("mass", 1e3),
    "lb": ("mass", 0.45359237),
    "lbm": ("mass", 0.45359237),
    # Force -> N
    "n": ("force", 1.0),
    "kn": ("force", 1e3),
    "mn": ("force", 1e6),
    "lbf": ("force", 4.4482216152605),
    "kip": ("force", 4448.2216152605),
    # Pressure / Stress -> Pa
    "pa": ("pressure", 1.0),
    "kpa": ("pressure", 1e3),
    "mpa": ("pressure", 1e6),
    "gpa": ("pressure", 1e9),
    "bar": ("pressure", 1e5),
    "psi": ("pressure", 6894.757293168),
    "ksi": ("pressure", 6_894_757.293168),
    # Moment / Torque / Energy -> N*m (J)
    "nm": ("moment", 1.0),
    "n*m": ("moment", 1.0),
    "n-m": ("moment", 1.0),
    "knm": ("moment", 1e3),
    "kn*m": ("moment", 1e3),
    "kn-m": ("moment", 1e3),
    "j": ("moment", 1.0),
    "kj": ("moment", 1e3),
    "mj": ("moment", 1e6),
    # Power -> W
    "w": ("power", 1.0),
    "kw": ("power", 1e3),
    "mw": ("power", 1e6),
    "hp": ("power", 745.6998715822702),
    # Time -> s
    "s": ("time", 1.0),
    "min": ("time", 60.0),
    "hr": ("time", 3600.0),
    "h": ("time", 3600.0),
    # Electrical -> base SI
    "v": ("voltage", 1.0),
    "kv": ("voltage", 1e3),
    "a": ("current", 1.0),
    "ma": ("current", 1e-3),
    "ohm": ("resistance", 1.0),
    "kohm": ("resistance", 1e3),
    "hz": ("frequency", 1.0),
    "khz": ("frequency", 1e3),
    "mhz": ("frequency", 1e6),
    # Dimensionless ratio / percent
    "%": ("ratio", 0.01),
    "percent": ("ratio", 0.01),
    "ratio": ("ratio", 1.0),
}

_TEMP_UNITS = frozenset({"c", "degc", "f", "degf", "k"})

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}
_SAFE_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_SAFE_FUNCS = {
    "abs": abs,
    "min": min,
    "max": max,
    "round": round,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "pi": math.pi,
    "e": math.e,
}


class UnitMismatchError(ValueError):
  """Raised when two engineering quantities have incompatible dimensions."""


def detect_available_libs() -> dict[str, bool]:
  """Reports which scientific/engineering libraries are installed locally."""
  pkgs = ("numpy", "scipy", "sympy", "pint", "pydantic", "pypdf", "openpyxl", "docx")
  return {name: importlib.util.find_spec(name) is not None for name in pkgs}


def _norm_unit(unit: str) -> str:
  return unit.strip().lower().replace("°", "").replace(" ", "")


def convert_unit(value: float, from_unit: str, to_unit: str) -> float:
  """Converts `value` from `from_unit` to `to_unit`."""
  fu = _norm_unit(from_unit)
  tu = _norm_unit(to_unit)
  if fu == tu:
    return float(value)

  # Temperature handled explicitly (affine, not purely multiplicative).
  if fu in _TEMP_UNITS and tu in _TEMP_UNITS:
    if fu in ("c", "degc"):
      kelvin = value + 273.15
    elif fu in ("f", "degf"):
      kelvin = (value - 32.0) * 5.0 / 9.0 + 273.15
    else:
      kelvin = float(value)
    if tu in ("c", "degc"):
      return kelvin - 273.15
    if tu in ("f", "degf"):
      return (kelvin - 273.15) * 9.0 / 5.0 + 32.0
    return kelvin

  # Prefer pint if available for compound units (e.g. kN/m^2, kg/m^3).
  try:
    import pint  # type: ignore

    ureg = pint.UnitRegistry()
    return float((value * ureg(from_unit)).to(to_unit).magnitude)
  except ImportError:
    pass
  except Exception as exc:
    raise UnitMismatchError(
        f"Cannot convert {from_unit!r} -> {to_unit!r}: {exc}"
    ) from exc

  if fu not in _UNIT_TABLE or tu not in _UNIT_TABLE:
    raise UnitMismatchError(
        f"Unknown unit(s) for fallback converter: {from_unit!r} -> {to_unit!r} "
        "(install `pint` for compound units)."
    )
  dim_f, scale_f = _UNIT_TABLE[fu]
  dim_t, scale_t = _UNIT_TABLE[tu]
  if dim_f != dim_t:
    raise UnitMismatchError(
        f"Incompatible dimensions: {from_unit!r} ({dim_f}) vs {to_unit!r} ({dim_t})"
    )
  return float(value) * scale_f / scale_t


@dataclass(frozen=True)
class ConstraintEvaluation:
  """Deterministic pass/fail outcome for a single constraint check."""

  constraint_id: str
  is_hard: bool
  passed: bool
  actual: float | int | bool | str
  actual_unit: str | None
  expected: str
  margin: float | None = None
  detail: str = ""


def check_constraint(
    constraint: Constraint,
    actual: float | int | bool | str,
    actual_unit: str | None = None,
) -> ConstraintEvaluation:
  """Evaluates `actual` against `constraint` with unit conversion & tolerance."""
  op = constraint.operator
  tol = constraint.tolerance

  if isinstance(constraint.target, bool):
    passed = (actual == constraint.target) if op == "==" else (actual != constraint.target)
    return ConstraintEvaluation(
        constraint_id=constraint.constraint_id,
        is_hard=constraint.is_hard,
        passed=bool(passed),
        actual=actual,
        actual_unit=actual_unit,
        expected=f"{op} {constraint.target}",
        detail="boolean check",
    )

  if isinstance(constraint.target, str):
    if op == "==":
      passed = str(actual).strip().lower() == constraint.target.strip().lower()
    elif op == "!=":
      passed = str(actual).strip().lower() != constraint.target.strip().lower()
    else:
      return ConstraintEvaluation(
          constraint_id=constraint.constraint_id,
          is_hard=constraint.is_hard,
          passed=False,
          actual=actual,
          actual_unit=actual_unit,
          expected=f"{op} {constraint.target}",
          detail=f"unsupported string operator {op!r}",
      )
    return ConstraintEvaluation(
        constraint_id=constraint.constraint_id,
        is_hard=constraint.is_hard,
        passed=passed,
        actual=actual,
        actual_unit=actual_unit,
        expected=f"{op} {constraint.target}",
        detail="string check",
    )

  # Numeric comparison with unit consistency enforcement.
  try:
    act_num = float(actual)
  except (TypeError, ValueError):
    return ConstraintEvaluation(
        constraint_id=constraint.constraint_id,
        is_hard=constraint.is_hard,
        passed=False,
        actual=actual,
        actual_unit=actual_unit,
        expected=f"{op} {constraint.target} {constraint.unit or ''}".strip(),
        detail="non-numeric actual value",
    )

  if constraint.unit and not actual_unit:
    return ConstraintEvaluation(
        constraint_id=constraint.constraint_id,
        is_hard=constraint.is_hard,
        passed=False,
        actual=actual,
        actual_unit=None,
        expected=f"{op} {constraint.target} {constraint.unit}",
        detail=f"missing unit (expected {constraint.unit})",
    )

  if constraint.unit and actual_unit:
    try:
      act_num = convert_unit(act_num, actual_unit, constraint.unit)
    except UnitMismatchError as exc:
      return ConstraintEvaluation(
          constraint_id=constraint.constraint_id,
          is_hard=constraint.is_hard,
          passed=False,
          actual=actual,
          actual_unit=actual_unit,
          expected=f"{op} {constraint.target} {constraint.unit}",
          detail=str(exc),
      )

  tgt = float(constraint.target)
  margin: float | None = None
  if op == "<=":
    passed = act_num <= tgt + tol
    margin = tgt - act_num
  elif op == "<":
    passed = act_num < tgt - tol
    margin = tgt - act_num
  elif op == ">=":
    passed = act_num >= tgt - tol
    margin = act_num - tgt
  elif op == ">":
    passed = act_num > tgt + tol
    margin = act_num - tgt
  elif op == "==":
    passed = math.isclose(act_num, tgt, rel_tol=tol, abs_tol=tol)
    margin = -abs(act_num - tgt)
  elif op == "!=":
    passed = not math.isclose(act_num, tgt, rel_tol=tol, abs_tol=tol)
    margin = abs(act_num - tgt)
  elif op == "range":
    hi = float(constraint.upper_bound)  # validated in Constraint.__post_init__
    passed = (tgt - tol) <= act_num <= (hi + tol)
    margin = min(act_num - tgt, hi - act_num)
  else:
    passed = False

  unit_str = f" {constraint.unit}" if constraint.unit else ""
  expected = (
      f"[{tgt}, {constraint.upper_bound}]{unit_str}"
      if op == "range"
      else f"{op} {tgt}{unit_str}"
  )
  return ConstraintEvaluation(
      constraint_id=constraint.constraint_id,
      is_hard=constraint.is_hard,
      passed=passed,
      actual=act_num,
      actual_unit=constraint.unit or actual_unit,
      expected=expected,
      margin=margin,
      detail="ok" if passed else f"violated (margin={margin:.4g})" if margin is not None else "violated",
  )


def safe_eval_expr(expression: str, variables: dict[str, float] | None = None) -> float:
  """Safely evaluates a pure arithmetic/math expression via AST whitelist."""
  env = dict(variables or {})
  tree = ast.parse(expression, mode="eval")

  def _eval(node: ast.AST) -> Any:
    if isinstance(node, ast.Expression):
      return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
      return float(node.value)
    if isinstance(node, ast.Name):
      if node.id in env:
        return float(env[node.id])
      if node.id in _SAFE_FUNCS and isinstance(_SAFE_FUNCS[node.id], float):
        return _SAFE_FUNCS[node.id]
      raise ValueError(f"Disallowed or unknown identifier: {node.id!r}")
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
      return _SAFE_BINOPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
      return _SAFE_UNARYOPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
      fn = _SAFE_FUNCS.get(node.func.id)
      if callable(fn):
        return fn(*[_eval(a) for a in node.args])
    raise ValueError(f"Disallowed syntax in expression: {ast.dump(node)}")

  return float(_eval(tree))
