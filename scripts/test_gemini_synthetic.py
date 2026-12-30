#!/usr/bin/env python3
"""Synthetic capability test suite for Gemini free-tier development backend.

Tests ONLY synthetic data (never touches restricted Hugging Face benchmark files!):
  1. Native Gemini `generateContent` call (records actual `modelVersion`, tokens, latency)
  2. OpenAI-compatible function calling (`compute_beam_moment`)
  3. Multi-turn conversation consuming tool output
  4. Image handling (synthetic pure-stdlib PNG badge)
  5. VeriForge `harness.Agent` verification + repair loop inside an isolated temp sandbox

Handles 429 (quota) and 503 (temporary unavailable) gracefully with bounded
backoff and Retry-After respect. Never prints or writes GEMINI_API_KEY.

Run (inside Ubuntu, with GEMINI_API_KEY in env or ~/projects/ple/local.env):
  uv run --no-project --with openai==3.26.1 --with websockets==15.0.1 \\
    python scripts/test_gemini_synthetic.py --env-file ~/projects/ple/local.env
"""

from __future__ import annotations

import argparse
import base64
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request
import zlib

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
  sys.path.insert(0, str(REPO_ROOT))

from veriforge.repair.backends import (  # noqa: E402
    OFFICIAL_GEMINI_NATIVE_URL,
    OFFICIAL_GEMINI_OPENAI_URL,
    classify_api_error,
    parse_retry_after_sec,
)

DEFAULT_MODEL = "gemini-3.5-flash"
DEFAULT_REPORT_PATH = Path.home() / ".cache" / "veriforge-gemini-tests" / "latest_report.json"
BACKOFF_SEC = (3.0, 8.0, 18.0)


def load_env_file_secret_only(path: Path) -> None:
  """Loads KEY=VALUE lines into os.environ without echoing any values."""
  if not path.is_file():
    return
  for raw in path.read_text(encoding="utf-8").splitlines():
    line = raw.strip()
    if not line or line.startswith("#") or "=" not in line:
      continue
    k, v = line.split("=", 1)
    k = k.strip()
    v = v.strip().strip('"').strip("'")
    if k and k not in os.environ:
      os.environ[k] = v


def make_synthetic_png(width: int = 64, height: int = 64, rgb: tuple[int, int, int] = (220, 30, 30)) -> bytes:
  """Generates a valid solid-color PNG using pure stdlib (zero external data)."""
  def _chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

  ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
  raw_rows = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
  idat = zlib.compress(raw_rows, level=9)
  return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _http_json_with_retry(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    timeout_sec: int = 60,
) -> tuple[dict[str, Any] | None, float, str | None, int | None]:
  """POST JSON with bounded backoff on 429/503. Never exposes key in errors."""
  data = json.dumps(payload).encode("utf-8")
  t0 = time.monotonic()
  last_err: str | None = None
  last_status: int | None = None
  for attempt in range(len(BACKOFF_SEC) + 1):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
      with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        return body, round((time.monotonic() - t0) * 1000, 1), None, resp.status
    except urllib.error.HTTPError as exc:
      last_status = exc.code
      err_body = ""
      try:
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
      except Exception:
        pass
      cat, retryable = classify_api_error(exc.code, err_body)
      last_err = f"{cat} (HTTP {exc.code}): {err_body[:180]}"
      if not retryable or attempt >= len(BACKOFF_SEC):
        return None, round((time.monotonic() - t0) * 1000, 1), last_err, last_status
      wait = parse_retry_after_sec(dict(exc.headers.items())) or BACKOFF_SEC[attempt]
      print(f"  [retry] {cat} HTTP {exc.code}; waiting {wait:.1f}s...", flush=True)
      time.sleep(wait)
    except Exception as exc:
      last_err = f"NETWORK_ERROR: {type(exc).__name__}: {str(exc)[:160]}"
      if attempt >= len(BACKOFF_SEC):
        return None, round((time.monotonic() - t0) * 1000, 1), last_err, last_status
      time.sleep(BACKOFF_SEC[attempt])
  return None, round((time.monotonic() - t0) * 1000, 1), last_err, last_status


@dataclass
class CheckResult:
  name: str
  status: str  # PASS | FAIL | SKIPPED_QUOTA | SKIPPED_UNAVAILABLE
  model_version: str = ""
  latency_ms: float = 0.0
  tokens: dict[str, int] = field(default_factory=dict)
  detail: str = ""


def _status_from_error(err: str | None) -> str:
  if not err:
    return "FAIL"
  if err.startswith("RATE_LIMIT"):
    return "SKIPPED_QUOTA"
  if err.startswith("TEMP_UNAVAILABLE"):
    return "SKIPPED_UNAVAILABLE"
  return "FAIL"


def run_native_check(model: str, api_key: str) -> CheckResult:
  url = f"{OFFICIAL_GEMINI_NATIVE_URL}/v1beta/models/{model}:generateContent"
  body, ms, err, _ = _http_json_with_retry(
      url,
      {"contents": [{"parts": [{"text": "Reply with exactly: OK"}]}]},
      {"Content-Type": "application/json", "x-goog-api-key": api_key},
  )
  if err or body is None:
    return CheckResult("native_generate", _status_from_error(err), latency_ms=ms, detail=err or "empty")
  usage = body.get("usageMetadata") or {}
  txt = ""
  cands = body.get("candidates") or []
  if cands:
    parts = (cands[0].get("content") or {}).get("parts") or []
    txt = "".join(p.get("text", "") for p in parts).strip()
  return CheckResult(
      "native_generate",
      "PASS" if txt else "FAIL",
      model_version=str(body.get("modelVersion") or ""),
      latency_ms=ms,
      tokens={
          "input": int(usage.get("promptTokenCount") or 0),
          "output": int(usage.get("candidatesTokenCount") or 0),
          "total": int(usage.get("totalTokenCount") or 0),
      },
      detail=f"reply={txt[:60]!r}",
  )


def run_function_calling_and_multiturn(model: str, api_key: str) -> tuple[CheckResult, CheckResult]:
  url = f"{OFFICIAL_GEMINI_OPENAI_URL}/chat/completions"
  headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
  tools = [
      {
          "type": "function",
          "function": {
              "name": "compute_beam_moment",
              "description": "Compute simply supported beam max bending moment M = w*L^2/8 (kN*m).",
              "parameters": {
                  "type": "object",
                  "properties": {
                      "w_kn_per_m": {"type": "number"},
                      "span_m": {"type": "number"},
                  },
                  "required": ["w_kn_per_m", "span_m"],
              },
          },
      }
  ]
  m1 = [
      {"role": "system", "content": "Always call compute_beam_moment to calculate bending moments."},
      {"role": "user", "content": "Find max moment for w=12 kN/m and span L=6 m."},
  ]
  body1, ms1, err1, _ = _http_json_with_retry(
      url, {"model": model, "messages": m1, "tools": tools, "tool_choice": "auto"}, headers
  )
  if err1 or body1 is None:
    st = _status_from_error(err1)
    return (
        CheckResult("function_calling", st, latency_ms=ms1, detail=err1 or "empty"),
        CheckResult("multi_turn_tool_result", st, detail="skipped after turn 1 failure"),
    )
  u1 = body1.get("usage") or {}
  msg1 = ((body1.get("choices") or [{}])[0]).get("message") or {}
  tcs = msg1.get("tool_calls") or []
  fc_ok = False
  tc_id = ""
  detail1 = "no tool call returned"
  if tcs:
    fn = tcs[0].get("function") or {}
    tc_id = tcs[0].get("id") or "call_1"
    args_str = fn.get("arguments") or "{}"
    try:
      args = json.loads(args_str) if isinstance(args_str, str) else args_str
      w = float(args.get("w_kn_per_m", -1))
      L = float(args.get("span_m", -1))
      fc_ok = fn.get("name") == "compute_beam_moment" and abs(w - 12.0) < 1e-6 and abs(L - 6.0) < 1e-6
      detail1 = f"tool={fn.get('name')} args={args}"
    except Exception as exc:
      detail1 = f"bad tool args: {exc}"

  fc_res = CheckResult(
      "function_calling",
      "PASS" if fc_ok else "FAIL",
      model_version=str(body1.get("model") or ""),
      latency_ms=ms1,
      tokens={
          "input": int(u1.get("prompt_tokens") or 0),
          "output": int(u1.get("completion_tokens") or 0),
          "total": int(u1.get("total_tokens") or 0),
      },
      detail=detail1,
  )
  if not fc_ok:
    return fc_res, CheckResult("multi_turn_tool_result", "FAIL", detail="turn 1 did not emit expected tool call")

  m2 = m1 + [
      msg1,
      {"role": "tool", "tool_call_id": tc_id, "content": json.dumps({"moment_kn_m": 54.0, "unit": "kN*m"})},
  ]
  body2, ms2, err2, _ = _http_json_with_retry(
      url, {"model": model, "messages": m2, "tools": tools, "tool_choice": "auto"}, headers
  )
  if err2 or body2 is None:
    return fc_res, CheckResult("multi_turn_tool_result", _status_from_error(err2), latency_ms=ms2, detail=err2 or "empty")
  u2 = body2.get("usage") or {}
  txt2 = str((((body2.get("choices") or [{}])[0]).get("message") or {}).get("content") or "")
  ok2 = "54" in txt2
  mt_res = CheckResult(
      "multi_turn_tool_result",
      "PASS" if ok2 else "FAIL",
      model_version=str(body2.get("model") or ""),
      latency_ms=ms2,
      tokens={
          "input": int(u2.get("prompt_tokens") or 0),
          "output": int(u2.get("completion_tokens") or 0),
          "total": int(u2.get("total_tokens") or 0),
      },
      detail=f"reply={txt2[:120]!r}",
  )
  return fc_res, mt_res


def run_image_check(model: str, api_key: str) -> CheckResult:
  png_bytes = make_synthetic_png(64, 64, (220, 30, 30))
  b64 = base64.b64encode(png_bytes).decode("ascii")
  url = f"{OFFICIAL_GEMINI_OPENAI_URL}/chat/completions"
  headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
  payload = {
      "model": model,
      "messages": [
          {
              "role": "user",
              "content": [
                  {"type": "text", "text": "What single primary color fills this synthetic square image? Reply in one short sentence."},
                  {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
              ],
          }
      ],
  }
  body, ms, err, _ = _http_json_with_retry(url, payload, headers)
  if err or body is None:
    return CheckResult("image_handling", _status_from_error(err), latency_ms=ms, detail=err or "empty")
  usage = body.get("usage") or {}
  txt = str((((body.get("choices") or [{}])[0]).get("message") or {}).get("content") or "")
  ok = "red" in txt.lower()
  return CheckResult(
      "image_handling",
      "PASS" if ok else "FAIL",
      model_version=str(body.get("model") or ""),
      latency_ms=ms,
      tokens={
          "input": int(usage.get("prompt_tokens") or 0),
          "output": int(usage.get("completion_tokens") or 0),
          "total": int(usage.get("total_tokens") or 0),
      },
      detail=f"reply={txt[:100]!r}",
  )


def run_harness_verify_repair_check(model: str, api_key: str) -> CheckResult:
  """Runs real VeriForge `harness.Agent` on a tiny synthetic optimization task."""
  from scripts import playground  # pylint: disable=import-outside-toplevel

  os.environ["OPENAI_API_KEY"] = api_key
  prompt = (
      "Select the cheapest design with load >= 1000 N and weight <= 20 kg. "
      "Design A: 800 N, 12 kg, 8000. Design B: 1200 N, 25 kg, 9000. "
      "Design C: 1100 N, 18 kg, 9500. Design D: 1300 N, 19 kg, 11000. "
      "Use Python via write_file to evaluate constraints, save results.csv with "
      "exactly one row per candidate (columns: Design,Cost,Status,Rejection Reason,Selected), "
      "and do not add a summary row."
  )
  with tempfile.TemporaryDirectory() as tmp:
    t0 = time.monotonic()
    res = playground.run_task(
        prompt=prompt,
        model=model,
        base_url=OFFICIAL_GEMINI_OPENAI_URL,
        workspaces_dir=Path(tmp) / "pg",
        timeout_sec=180.0,
        max_repair_rounds=2,
        enable_review=True,
        max_llm_calls=14,
        stream_logs=False,
    )
    ms = round((time.monotonic() - t0) * 1000, 1)
    status = "PASS" if res.final_verification_verdict == "PASS" and not res.error else "FAIL"
    return CheckResult(
        "harness_verify_and_repair",
        status,
        model_version=", ".join(res.reported_models) or "",
        latency_ms=ms,
        tokens=res.tokens,
        detail=(
            f"verdict={res.final_verification_verdict} repairs={res.repair_rounds_used} "
            f"files={[f['path'] for f in res.generated_files]} err={res.error or 'none'}"
        ),
    )


def main() -> int:
  p = argparse.ArgumentParser(description="Synthetic capability test suite for Gemini dev backend.")
  p.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini model id (default: {DEFAULT_MODEL}).")
  p.add_argument("--env-file", default=None, help="Optional git-ignored env file containing GEMINI_API_KEY.")
  p.add_argument("--report", default=str(DEFAULT_REPORT_PATH), help="Path to save sanitized JSON report.")
  p.add_argument("--skip-harness", action="store_true", help="Skip Docker harness verification+repair test.")
  args = p.parse_args()

  if args.env_file:
    load_env_file_secret_only(Path(args.env_file).expanduser())

  api_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
  if not api_key:
    print(
        "ERROR: GEMINI_API_KEY is not set. Store it in ~/projects/ple/local.env (chmod 600) "
        "or export it in your shell before running this test.",
        file=sys.stderr,
    )
    return 2

  results: list[CheckResult] = []
  print(f"Running synthetic Gemini tests against model={args.model} (zero benchmark data uploaded)...")

  r_nat = run_native_check(args.model, api_key)
  results.append(r_nat)
  print(f"  [{r_nat.status}] native_generate modelVersion={r_nat.model_version!r} {r_nat.latency_ms}ms {r_nat.detail}")

  r_fc, r_mt = run_function_calling_and_multiturn(args.model, api_key)
  results.extend([r_fc, r_mt])
  print(f"  [{r_fc.status}] function_calling model={r_fc.model_version!r} {r_fc.latency_ms}ms {r_fc.detail}")
  print(f"  [{r_mt.status}] multi_turn_tool_result model={r_mt.model_version!r} {r_mt.latency_ms}ms {r_mt.detail}")

  r_img = run_image_check(args.model, api_key)
  results.append(r_img)
  print(f"  [{r_img.status}] image_handling model={r_img.model_version!r} {r_img.latency_ms}ms {r_img.detail}")

  if not args.skip_harness:
    r_hr = run_harness_verify_repair_check(args.model, api_key)
    results.append(r_hr)
    print(f"  [{r_hr.status}] harness_verify_and_repair model={r_hr.model_version!r} {r_hr.latency_ms}ms {r_hr.detail}")

  report_path = Path(args.report).expanduser()
  report_path.parent.mkdir(parents=True, exist_ok=True)
  report_path.write_text(
      json.dumps(
          {
              "requested_model": args.model,
              "note": "Synthetic tests only; no API keys or restricted benchmark files stored.",
              "results": [asdict(r) for r in results],
          },
          indent=2,
      ),
      encoding="utf-8",
  )
  print(f"Saved sanitized report: {report_path}")
  return 0 if all(r.status == "PASS" for r in results) else 1


if __name__ == "__main__":
  raise SystemExit(main())
