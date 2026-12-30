#!/usr/bin/env python3
"""Interactive CLI playground for VeriForge AI using local Ollama + Docker sandbox.

Reuses the real VeriForge AI harness (`harness.Agent` + `veriforge.*` modules)
without modifying `submission.yaml`, `serve.py`, `taskbridge.py`, or `artifacts/`.

Launch (inside Ubuntu WSL 2, from the repo root):
  uv run --no-project --with openai==3.26.1 --with websockets==15.0.1 \
    python scripts/playground.py

One-shot example:
  uv run --no-project --with openai==3.26.1 --with websockets==15.0.1 \
    python scripts/playground.py \
    --prompt "Compute bending moment M = wL^2/8 for w=12 kN/m, L=6 m and save report.md" \
    --file path/to/inputs.csv
"""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import shutil
import subprocess
import sys
import time
from typing import Any, Callable
import uuid

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
  sys.path.insert(0, str(REPO_ROOT))

from veriforge.doc_intel.inventory import scan_workspace  # noqa: E402
from veriforge.repair.backends import DEV_BACKENDS, resolve_backend_env  # noqa: E402

DEFAULT_MODEL = "qwen3-8k:latest"
DEFAULT_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_IMAGE = "python:3.12-slim"
DEFAULT_WORKSPACES_DIR = Path.home() / ".cache" / "veriforge-playground"
CONTAINER_WORKDIR = "/work"


def _slugify(text: str, max_len: int = 32) -> str:
  cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
  return (cleaned[:max_len].strip("-")) or "task"


def _sha256_file(path: Path) -> str:
  digest = hashlib.sha256()
  with path.open("rb") as fh:
    while chunk := fh.read(1024 * 1024):
      digest.update(chunk)
  return digest.hexdigest()


def _snapshot_hashes(root: Path) -> dict[str, tuple[int, str]]:
  snap: dict[str, tuple[int, str]] = {}
  if not root.exists():
    return snap
  for fp in sorted(root.rglob("*")):
    if fp.is_file():
      rel = fp.relative_to(root).as_posix()
      snap[rel] = (fp.stat().st_size, _sha256_file(fp))
  return snap


def resolve_sandbox_path(workdir: str, user_path: str) -> str:
  """Resolves `user_path` and strictly confines it inside `workdir`."""
  if not user_path or "\0" in user_path:
    raise ValueError(f"Invalid path: {user_path!r}")
  base = posixpath.normpath(workdir)
  joined = (
      user_path
      if user_path.startswith("/")
      else posixpath.join(base, user_path)
  )
  resolved = posixpath.normpath(joined)
  if resolved != base and not resolved.startswith(base + "/"):
    raise ValueError(
        f"Path escapes isolated sandbox workdir ({base}): {user_path!r}"
    )
  return resolved


def build_docker_run_cmd(
    container_name: str,
    workspace_dir: Path,
    image: str = DEFAULT_IMAGE,
    memory: str = "2g",
    cpus: str = "2",
    pids_limit: int = 256,
    uid: int | None = None,
    gid: int | None = None,
) -> list[str]:
  """Builds a hardened, network-isolated Docker sandbox command."""
  cmd = [
      "docker",
      "run",
      "-d",
      "--name",
      container_name,
      "--network",
      "none",
      "--read-only",
      "--tmpfs",
      "/tmp:size=256m,mode=1777",
      "--memory",
      memory,
      "--cpus",
      str(cpus),
      "--pids-limit",
      str(pids_limit),
      "--cap-drop",
      "ALL",
      "--security-opt",
      "no-new-privileges",
      "-e",
      "HOME=/tmp",
      "-e",
      "PYTHONDONTWRITEBYTECODE=1",
      "-w",
      CONTAINER_WORKDIR,
      "-v",
      f"{workspace_dir.resolve()}:{CONTAINER_WORKDIR}",
  ]
  if uid is not None and gid is not None:
    cmd.extend(["--user", f"{uid}:{gid}"])
  cmd.extend([image, "sleep", "infinity"])
  return cmd


@dataclass
class TaskWorkspace:
  task_dir: Path
  workspace_dir: Path
  inputs_dir: Path
  copied_inputs: list[str] = field(default_factory=list)
  initial_hashes: dict[str, tuple[int, str]] = field(default_factory=dict)


def create_task_workspace(
    base_dir: Path,
    prompt: str,
    input_files: list[str | Path] | None = None,
) -> TaskWorkspace:
  """Creates a fresh isolated workspace and safely copies input files."""
  stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
  short_id = uuid.uuid4().hex[:6]
  task_dir = (base_dir / f"{stamp}-{short_id}-{_slugify(prompt)}").resolve()
  workspace_dir = task_dir / "workspace"
  inputs_dir = workspace_dir / "inputs"
  workspace_dir.mkdir(parents=True, exist_ok=True)
  if input_files:
    inputs_dir.mkdir(parents=True, exist_ok=True)

  copied: list[str] = []
  used_names: set[str] = set()
  for idx, raw in enumerate(input_files or [], start=1):
    src = Path(raw).expanduser().resolve()
    if not src.is_file():
      raise FileNotFoundError(f"Input file not found: {src}")
    name = src.name
    if name in used_names:
      name = f"{idx}_{name}"
    used_names.add(name)
    dst = inputs_dir / name
    shutil.copy2(src, dst)
    copied.append(f"inputs/{name}")

  return TaskWorkspace(
      task_dir=task_dir,
      workspace_dir=workspace_dir,
      inputs_dir=inputs_dir,
      copied_inputs=copied,
      initial_hashes=_snapshot_hashes(workspace_dir),
  )


def diff_generated_files(ws: TaskWorkspace) -> list[dict[str, Any]]:
  """Returns files created or modified inside `ws.workspace_dir`."""
  after = _snapshot_hashes(ws.workspace_dir)
  changed: list[dict[str, Any]] = []
  for rel, (size, digest) in sorted(after.items()):
    prev = ws.initial_hashes.get(rel)
    if prev is None:
      changed.append({"path": rel, "size_bytes": size, "status": "created"})
    elif prev[1] != digest:
      changed.append({"path": rel, "size_bytes": size, "status": "modified"})
  return changed


class DockerSandboxSession:
  """`taskbridge.Session`-compatible adapter executing tools inside Docker."""

  def __init__(
      self,
      workspace_dir: Path,
      instruction: str,
      image: str = DEFAULT_IMAGE,
      timeout_sec: float = 900.0,
      memory: str = "2g",
      cpus: str = "2",
      stream_logs: bool = True,
  ):
    self.workspace_dir = workspace_dir.resolve()
    self.workdir = CONTAINER_WORKDIR
    self.instruction = instruction
    self.mcp_servers: list[dict[str, Any]] = []
    self.limits: dict[str, Any] = {
        "agent_timeout_sec": int(timeout_sec),
        "exec_timeout_sec": 120,
    }
    self.final_message = ""
    self.image = image
    self.memory = memory
    self.cpus = cpus
    self.stream_logs = stream_logs
    self.container_name = f"veriforge-pg-{uuid.uuid4().hex[:10]}"
    self._started = False
    self._deadline = time.monotonic() + timeout_sec if timeout_sec > 0 else None

    self.logs: list[str] = []
    self.tool_calls: list[str] = []
    self.verification_events: list[str] = []
    self.usage_events: list[dict[str, int | str]] = []

  def start(self) -> None:
    uid = os.getuid() if hasattr(os, "getuid") else None
    gid = os.getgid() if hasattr(os, "getgid") else None
    cmd = build_docker_run_cmd(
        container_name=self.container_name,
        workspace_dir=self.workspace_dir,
        image=self.image,
        memory=self.memory,
        cpus=self.cpus,
        uid=uid,
        gid=gid,
    )
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
      raise RuntimeError(
          f"Failed to start Docker sandbox ({self.image}): "
          f"{(proc.stderr or proc.stdout).strip()}"
      )
    self._started = True

  def stop(self) -> None:
    if self._started:
      subprocess.run(
          ["docker", "rm", "-f", self.container_name],
          capture_output=True,
          text=True,
          check=False,
      )
      self._started = False

  def time_left(self) -> float | None:
    if self._deadline is None:
      return None
    return max(0.0, self._deadline - time.monotonic())

  async def log(self, text: str) -> None:
    self.logs.append(text)
    low = text.lower()
    if low.startswith(("veriforge probe", "veriforge review", "veriforge budget")):
      self.verification_events.append(text)
      if self.stream_logs:
        print(f"  [verify] {text}", flush=True)
    elif low.startswith("veriforge bash loop"):
      self.verification_events.append(text)
      if self.stream_logs:
        print(f"  [guard]  {text}", flush=True)
    elif low.startswith(("bash ", "read_file ", "write_file ", "edit_file ")):
      self.tool_calls.append(text)
      if self.stream_logs:
        print(f"  [tool]   {text[:140]}", flush=True)
    elif self.stream_logs:
      print(f"  [log]    {text[:140]}", flush=True)

  async def usage(
      self, model: str, prompt_tokens: int, completion_tokens: int, cached: int
  ) -> None:
    self.usage_events.append({
        "model": model,
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "cached_tokens": int(cached),
    })

  def _host_path(self, container_path: str) -> Path:
    resolved = resolve_sandbox_path(self.workdir, container_path)
    rel = resolved[len(self.workdir) :].lstrip("/")
    host = (self.workspace_dir / rel).resolve()
    host.relative_to(self.workspace_dir)
    return host

  async def exec(self, command: str, timeout_sec: int = 120) -> dict[str, Any]:
    if not self._started:
      raise RuntimeError("Docker sandbox is not running")
    cmd = [
        "docker",
        "exec",
        "-w",
        self.workdir,
        self.container_name,
        "bash",
        "-lc",
        command,
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    timed_out = False
    try:
      out_bytes, _ = await asyncio.wait_for(
          proc.communicate(), timeout=max(1, int(timeout_sec))
      )
    except asyncio.TimeoutError:
      timed_out = True
      proc.kill()
      out_bytes, _ = await proc.communicate()
    output = (out_bytes or b"").decode("utf-8", errors="replace")
    return {
        "exit_code": -1 if timed_out else (proc.returncode or 0),
        "output": output,
        "timed_out": timed_out,
    }

  async def read_file(self, path: str) -> bytes:
    host = self._host_path(path)
    if not host.is_file():
      raise FileNotFoundError(f"No such file in sandbox: {path}")
    return host.read_bytes()

  async def write_file(
      self, path: str, content: str, append: bool = False
  ) -> int:
    host = self._host_path(path)
    host.parent.mkdir(parents=True, exist_ok=True)
    raw = content.encode("utf-8")
    mode = "ab" if append else "wb"
    with host.open(mode) as fh:
      fh.write(raw)
    return host.stat().st_size


@dataclass
class PlaygroundResult:
  prompt: str
  model: str
  base_url: str
  image: str
  task_dir: str
  workspace_dir: str
  final_answer: str
  runtime_sec: float
  repair_rounds_used: int
  final_verification_verdict: str
  tool_calls: list[str]
  verification_events: list[str]
  generated_files: list[dict[str, Any]]
  tokens: dict[str, int]
  cache_hits: int
  blocked_bash_loops: int
  backend: str = 'ollama'
  reported_models: list[str] = field(default_factory=list)
  call_latencies_ms: list[float] = field(default_factory=list)
  error: str | None = None

  def to_dict(self) -> dict[str, Any]:
    return asdict(self)


def load_harness_module(
    model: str,
    base_url: str,
    max_output_tokens: int = 2048,
    compact_at_tokens: int = 6000,
    enable_review: bool = True,
    max_repair_rounds: int = 1,
    max_llm_calls: int = 0,
    api_key: str | None = None,
):
  """Configures env vars and imports the real `harness.py` agent harness."""
  key = api_key or os.environ.get("OPENAI_API_KEY") or "ollama"
  os.environ["MODEL_NAME"] = model
  os.environ["MODEL_BASE_URL"] = base_url
  os.environ["MODEL_API_KEY"] = key
  os.environ["OPENAI_BASE_URL"] = base_url
  os.environ["OPENAI_API_KEY"] = key
  os.environ["MAX_OUTPUT_TOKENS"] = str(max_output_tokens)
  os.environ["COMPACT_AT_TOKENS"] = str(compact_at_tokens)
  os.environ["VERIFORGE_ENABLE_REVIEW"] = "1" if enable_review else "0"
  os.environ["VERIFORGE_MAX_REPAIR_ROUNDS"] = str(max_repair_rounds)
  os.environ["MAX_LLM_CALLS"] = str(max_llm_calls)

  import harness  # pylint: disable=import-outside-toplevel
  import openai  # pylint: disable=import-outside-toplevel

  # Keep module globals and client synced when switching backends (e.g. ollama -> gemini).
  harness.MODEL = model
  harness.COMPACT_AT_TOKENS = compact_at_tokens
  harness.VERIFORGE_ENABLE_REVIEW = enable_review
  harness.VERIFORGE_MAX_REPAIR_ROUNDS = max_repair_rounds
  harness.MAX_LLM_CALLS = max_llm_calls
  harness.client = openai.AsyncOpenAI(base_url=base_url, api_key=key)
  return harness


def _build_instruction(prompt: str, ws: TaskWorkspace) -> str:
  if not ws.copied_inputs:
    return prompt
  inv = scan_workspace(ws.inputs_dir)
  return (
      f"{prompt}\n\n"
      "=== ATTACHED INPUT FILES (copied under /work/inputs) ===\n"
      f"{inv.summary_text(max_files=40)}"
  )


def run_task(
    prompt: str,
    input_files: list[str | Path] | None = None,
    *,
    model: str | None = None,
    base_url: str | None = None,
    backend: str = 'ollama',
    image: str = DEFAULT_IMAGE,
    workspaces_dir: Path = DEFAULT_WORKSPACES_DIR,
    timeout_sec: float = 900.0,
    max_repair_rounds: int = 1,
    enable_review: bool = True,
    max_llm_calls: int = 0,
    stream_logs: bool = True,
    session_factory: Callable[..., Any] | None = None,
    agent_stream_override: Any | None = None,
) -> PlaygroundResult:
  """Executes one interactive engineering task in an isolated workspace."""
  resolved = resolve_backend_env(
      backend, model_override=model, base_url_override=base_url
  )
  model = resolved.model
  base_url = resolved.base_url
  ws = create_task_workspace(workspaces_dir, prompt, input_files)
  instruction = _build_instruction(prompt, ws)

  if stream_logs:
    print(f"\n[workspace] {ws.task_dir}")
    if ws.copied_inputs:
      print(f"[inputs]    {', '.join(ws.copied_inputs)}")
    print(f"[model]     {model} @ {base_url}")
    print(f"[sandbox]   Docker {image} (--network none, --read-only, /work)")

  harness_mod = load_harness_module(
      model=model,
      base_url=base_url,
      max_output_tokens=resolved.max_output_tokens,
      compact_at_tokens=resolved.compact_at_tokens,
      enable_review=enable_review,
      max_repair_rounds=max_repair_rounds,
      max_llm_calls=max_llm_calls,
      api_key=resolved.api_key,
  )

  factory = session_factory or DockerSandboxSession
  session = factory(
      workspace_dir=ws.workspace_dir,
      instruction=instruction,
      image=image,
      timeout_sec=timeout_sec,
      stream_logs=stream_logs,
  )
  agent = harness_mod.Agent(session)
  if agent_stream_override is not None:
    agent.stream = agent_stream_override

  t0 = time.monotonic()
  final_answer = ""
  err_text: str | None = None
  try:
    session.start()
    final_answer = asyncio.run(agent.run())
  except KeyboardInterrupt:
    err_text = "Interrupted by user."
  except Exception as exc:  # pylint: disable=broad-except
    err_text = f"{type(exc).__name__}: {exc}"
  finally:
    session.stop()

  runtime_sec = round(time.monotonic() - t0, 2)
  gen_files = diff_generated_files(ws)
  result = PlaygroundResult(
      prompt=prompt,
      model=model,
      base_url=base_url,
      image=image,
      task_dir=str(ws.task_dir),
      workspace_dir=str(ws.workspace_dir),
      final_answer=final_answer,
      runtime_sec=runtime_sec,
      repair_rounds_used=getattr(agent, "repair_rounds_used", 0),
      final_verification_verdict=getattr(agent, "last_verification_verdict", "NOT_RUN"),
      tool_calls=list(getattr(session, "tool_calls", [])),
      verification_events=list(getattr(session, "verification_events", [])),
      generated_files=gen_files,
      tokens={
          "input": agent.budget.prompt_tokens,
          "cached": agent.budget.cached_tokens,
          "output": agent.budget.completion_tokens,
          "llm_calls": agent.budget.llm_calls,
      },
      cache_hits=agent.read_cache.hits,
      blocked_bash_loops=agent.bash_guard.blocked,
      backend=resolved.name,
      reported_models=list(getattr(agent, 'reported_models', [])),
      call_latencies_ms=list(getattr(agent, 'call_latencies_ms', [])),
      error=err_text,
  )
  summary_path = ws.task_dir / "run_summary.json"
  summary_path.write_text(json.dumps(result.to_dict(), indent=2), encoding="utf-8")
  return result


def print_result(result: PlaygroundResult) -> None:
  """Prints a clean structured summary after a playground task completes."""
  bar = "=" * 68
  print(f"\n{bar}")
  print("VERIFORGE AI PLAYGROUND REPORT")
  print(bar)
  print(f"Workspace : {result.workspace_dir}")
  rm_str = ", ".join(result.reported_models) if result.reported_models else result.model
  print(f"Backend   : {result.backend} | Model: {result.model} (reported: {rm_str})")
  print(f"Verdict   : {result.final_verification_verdict}")
  print(f"Runtime   : {result.runtime_sec:.2f} s")
  print(
      f"Tokens    : {result.tokens['input']:,} in "
      f"({result.tokens['cached']:,} cached) / "
      f"{result.tokens['output']:,} out | "
      f"{result.tokens['llm_calls']} LLM call(s)"
  )
  print(
      f"Guards    : {result.repair_rounds_used} repair round(s), "
      f"{result.cache_hits} cache hit(s), "
      f"{result.blocked_bash_loops} blocked bash loop(s)"
  )
  if result.error:
    print(f"Error     : {result.error}")

  print(f"\nTool calls ({len(result.tool_calls)}):")
  if result.tool_calls:
    for idx, tc in enumerate(result.tool_calls, start=1):
      print(f"  {idx}. {tc[:160]}")
  else:
    print("  (none)")

  print(f"\nVerification & Guard events ({len(result.verification_events)}):")
  if result.verification_events:
    for ev in result.verification_events:
      print(f"  - {ev}")
  else:
    print("  (none)")

  print(f"\nGenerated / modified files ({len(result.generated_files)}):")
  if result.generated_files:
    for f in result.generated_files:
      print(f"  - {f['path']} ({f['status']}, {f['size_bytes']:,} B)")
  else:
    print("  (none)")

  print("\nFinal answer:")
  print(result.final_answer or "(empty)")
  print(f"\nSaved JSON report: {Path(result.task_dir) / 'run_summary.json'}")
  print(bar)


def interactive_loop(args: argparse.Namespace) -> int:
  print("VeriForge AI Interactive CLI Playground (local Ollama + Docker sandbox)")
  print(f"Model: {args.model} @ {args.base_url} | Sandbox: {args.image}")
  print(
      "Commands: /file <path> (attach file), /files (list), /clear (reset files), "
      "/status, /quit\n"
  )
  pending_files: list[str] = list(args.file or [])

  while True:
    try:
      line = input("Ask VeriForge > ").strip()
    except (EOFError, KeyboardInterrupt):
      print("\nBye!")
      return 0
    if not line:
      continue
    if line in ("/quit", "/exit", "exit", "quit"):
      print("Bye!")
      return 0
    if line.startswith("/file "):
      raw_path = line[6:].strip().strip('"').strip("'")
      p = Path(raw_path).expanduser().resolve()
      if not p.is_file():
        print(f"  File not found: {p}")
      else:
        pending_files.append(str(p))
        print(f"  Attached: {p}")
      continue
    if line == "/files":
      if not pending_files:
        print("  (no files attached)")
      else:
        for f in pending_files:
          print(f"  - {f}")
      continue
    if line == "/clear":
      pending_files.clear()
      print("  Cleared attached files.")
      continue
    if line == "/status":
      print(f"  Model: {args.model} | URL: {args.base_url} | Image: {args.image}")
      print(f"  Workspaces: {args.workspaces_dir}")
      print(f"  Attached files: {len(pending_files)}")
      continue

    result = run_task(
        prompt=line,
        input_files=pending_files,
        backend=args.backend,
        model=args.model,
        base_url=args.base_url,
        image=args.image,
        workspaces_dir=Path(args.workspaces_dir),
        timeout_sec=args.timeout_sec,
        max_repair_rounds=args.max_repair_rounds,
        enable_review=not args.no_review,
        max_llm_calls=args.max_llm_calls,
        stream_logs=not args.quiet,
    )
    print_result(result)
    pending_files.clear()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
  p = argparse.ArgumentParser(
      description="Interactive CLI playground for VeriForge AI (local Ollama + Docker sandbox)."
  )
  p.add_argument("--prompt", help="Run a single task non-interactively and exit.")
  p.add_argument(
      "--file",
      action="append",
      default=[],
      help="Attach an input file (repeatable). Copied safely into the task workspace.",
  )
  p.add_argument("--backend", choices=sorted(DEV_BACKENDS), default="ollama", help="Dev backend: ollama (default, local ₹0) or gemini (free-tier GEMINI_API_KEY).")
  p.add_argument("--model", default=None, help="Override backend default model name.")
  p.add_argument("--base-url", default=None, help="Override backend default OpenAI-compatible API URL.")
  p.add_argument("--image", default=DEFAULT_IMAGE, help=f"Cached Docker sandbox image (default: {DEFAULT_IMAGE}).")
  p.add_argument("--workspaces-dir", default=str(DEFAULT_WORKSPACES_DIR), help="Directory for isolated per-task workspaces.")
  p.add_argument("--timeout-sec", type=float, default=900.0, help="Per-task wall-clock limit in seconds (default: 900).")
  p.add_argument("--max-repair-rounds", type=int, default=1, help="Max independent review/repair rounds (default: 1).")
  p.add_argument("--max-llm-calls", type=int, default=0, help="Optional cap on LLM calls (0 = unlimited).")
  p.add_argument("--no-review", action="store_true", help="Disable independent review pass.")
  p.add_argument("--quiet", action="store_true", help="Suppress live tool/verify trace lines.")
  return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
  args = parse_args(argv)
  if args.prompt:
    res = run_task(
        prompt=args.prompt,
        input_files=args.file,
        backend=args.backend,
        model=args.model,
        base_url=args.base_url,
        image=args.image,
        workspaces_dir=Path(args.workspaces_dir),
        timeout_sec=args.timeout_sec,
        max_repair_rounds=args.max_repair_rounds,
        enable_review=not args.no_review,
        max_llm_calls=args.max_llm_calls,
        stream_logs=not args.quiet,
    )
    print_result(res)
    return 1 if res.error else 0
  return interactive_loop(args)


if __name__ == "__main__":
  raise SystemExit(main())
