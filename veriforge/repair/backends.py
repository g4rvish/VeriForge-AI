"""Development backend registry (Ollama & Google AI Studio Gemini) + API error helpers.

Keeps official competition `submission.yaml` untouched on `google-cloud/<id>`
while allowing clean, secret-safe switching between local Ollama (zero cost)
and free-tier Gemini (`GEMINI_API_KEY` from environment only).
"""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Mapping

OFFICIAL_GEMINI_OPENAI_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
OFFICIAL_GEMINI_NATIVE_URL = "https://generativelanguage.googleapis.com"


@dataclass(frozen=True)
class BackendConfig:
  name: str
  model_api: str
  model: str
  base_url: str
  api_key_env: str | None
  compact_at_tokens: int
  max_output_tokens: int
  supports_images: bool
  native_base_url: str | None = None
  notes: str = ""


DEV_BACKENDS: dict[str, BackendConfig] = {
    "ollama": BackendConfig(
        name="ollama",
        model_api="openai-compatible/qwen3-8k:latest",
        model="qwen3-8k:latest",
        base_url="http://127.0.0.1:11434/v1",
        api_key_env=None,
        compact_at_tokens=6000,
        max_output_tokens=2048,
        supports_images=False,
        notes="Local RTX 5050 Ollama server (text-only, zero cost, 100% GPU at 8k ctx).",
    ),
    "gemini": BackendConfig(
        name="gemini",
        model_api="gemini/gemini-3.5-flash",
        model="gemini-3.5-flash",
        base_url=OFFICIAL_GEMINI_OPENAI_URL,
        api_key_env="GEMINI_API_KEY",
        compact_at_tokens=150000,
        max_output_tokens=8192,
        supports_images=True,
        native_base_url=OFFICIAL_GEMINI_NATIVE_URL,
        notes=(
            "Google AI Studio free-tier backend via official PLE local-model route. "
            "User-reported: gemini-3.8-flash returns 503; gemini-3.5-flash works and "
            "reports modelVersion gemini-3.6-flash. Never activate billing."
        ),
    ),
}


@dataclass(frozen=True)
class ResolvedBackend:
  name: str
  model_api: str
  model: str
  base_url: str
  api_key: str  # Never print or write this field to logs/JSON!
  compact_at_tokens: int
  max_output_tokens: int
  supports_images: bool
  native_base_url: str | None = None


def resolve_backend_env(
    backend_name: str,
    *,
    model_override: str | None = None,
    base_url_override: str | None = None,
    env: Mapping[str, str] | None = None,
) -> ResolvedBackend:
  """Resolves a dev backend cleanly without ever exposing secrets."""
  key = (backend_name or "").strip().lower()
  if key not in DEV_BACKENDS:
    raise ValueError(
        f"Unknown backend {backend_name!r}; choose one of {sorted(DEV_BACKENDS)}."
    )
  cfg = DEV_BACKENDS[key]
  environ = os.environ if env is None else env
  if cfg.api_key_env:
    secret = (environ.get(cfg.api_key_env) or "").strip()
    if not secret:
      raise RuntimeError(
          f"Backend {key!r} requires environment variable {cfg.api_key_env}. "
          "Store it securely in ~/projects/ple/local.env (chmod 600) or export it "
          "in your shell — never hardcode or commit API keys."
      )
  else:
    secret = (environ.get("OPENAI_API_KEY") or "ollama").strip() or "ollama"

  model = (model_override or cfg.model).strip()
  base_url = (base_url_override or cfg.base_url).strip()
  model_api = (
      f"gemini/{model}" if key == "gemini" else f"openai-compatible/{model}"
  )
  return ResolvedBackend(
      name=cfg.name,
      model_api=model_api,
      model=model,
      base_url=base_url,
      api_key=secret,
      compact_at_tokens=cfg.compact_at_tokens,
      max_output_tokens=cfg.max_output_tokens,
      supports_images=cfg.supports_images,
      native_base_url=cfg.native_base_url,
  )


def classify_api_error(status_code: int | None, message: str = "") -> tuple[str, bool]:
  """Returns `(category, retryable)` for an HTTP/API error."""
  msg = (message or "").lower()
  if status_code == 429 or "quota" in msg or "rate limit" in msg or "resource_exhausted" in msg:
    return ("RATE_LIMIT", True)
  if status_code in (502, 503, 504) or "unavailable" in msg or "overloaded" in msg:
    return ("TEMP_UNAVAILABLE", True)
  if status_code in (408, 409) or "timeout" in msg:
    return ("TIMEOUT_OR_CONFLICT", True)
  if status_code in (401, 403):
    return ("AUTH_ERROR", False)
  if status_code == 400:
    return ("BAD_REQUEST", False)
  if status_code is not None and status_code >= 500:
    return ("SERVER_ERROR", True)
  return ("OTHER", False)


def parse_retry_after_sec(headers: Mapping[str, str] | None, cap_sec: float = 120.0) -> float | None:
  """Parses a numeric Retry-After header safely, bounded by `cap_sec`."""
  if not headers:
    return None
  raw = headers.get("retry-after") or headers.get("Retry-After")
  if not raw:
    return None
  try:
    val = float(str(raw).strip())
    if val <= 0:
      return None
    return min(val, cap_sec)
  except ValueError:
    return None
