"""Offline tests for Gemini dev backend integration (no live key or billing)."""

from pathlib import Path
import sys
import unittest

from veriforge.repair.backends import (
    OFFICIAL_GEMINI_OPENAI_URL,
    classify_api_error,
    parse_retry_after_sec,
    resolve_backend_env,
)


class TestGeminiBackend(unittest.TestCase):

  def test_ollama_retained_as_default(self):
    res = resolve_backend_env("ollama", env={})
    self.assertEqual(res.name, "ollama")
    self.assertEqual(res.model, "qwen3-8k:latest")
    self.assertEqual(res.base_url, "http://127.0.0.1:11434/v1")
    self.assertFalse(res.supports_images)

  def test_gemini_uses_official_ple_url_and_requires_env_key(self):
    with self.assertRaises(RuntimeError) as ctx:
      resolve_backend_env("gemini", env={})
    self.assertIn("GEMINI_API_KEY", str(ctx.exception))

    res = resolve_backend_env("gemini", env={"GEMINI_API_KEY": "fake-test-key"})
    self.assertEqual(res.name, "gemini")
    self.assertEqual(res.model_api, "gemini/gemini-3.5-flash")
    self.assertEqual(res.base_url, OFFICIAL_GEMINI_OPENAI_URL)
    self.assertTrue(res.supports_images)
    self.assertEqual(res.compact_at_tokens, 150000)

  def test_error_classification_and_retry_after(self):
    self.assertEqual(classify_api_error(429, "quota exceeded"), ("RATE_LIMIT", True))
    self.assertEqual(classify_api_error(503, "Service unavailable"), ("TEMP_UNAVAILABLE", True))
    self.assertEqual(classify_api_error(401, "unauthorized"), ("AUTH_ERROR", False))
    self.assertEqual(classify_api_error(400, "bad request"), ("BAD_REQUEST", False))
    self.assertEqual(parse_retry_after_sec({"Retry-After": "12"}), 12.0)
    self.assertEqual(parse_retry_after_sec({"Retry-After": "999"}), 120.0)
    self.assertIsNone(parse_retry_after_sec({"Retry-After": "invalid"}))

  def test_official_submission_yaml_preserved_and_local_gemini_separate(self):
    repo = Path(__file__).resolve().parent.parent
    sub = (repo / "submission.yaml").read_text(encoding="utf-8")
    self.assertIn("model_api: google-cloud/", sub)
    self.assertNotIn("gemini/gemini-3.5-flash", sub)
    local_gem = (repo / "submission.local.gemini.yaml").read_text(encoding="utf-8")
    self.assertIn("model_api: gemini/gemini-3.5-flash", local_gem)
    self.assertNotIn("AIza", local_gem)

  def test_synthetic_png_generator_produces_valid_png(self):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.test_gemini_synthetic import make_synthetic_png

    png = make_synthetic_png(16, 16, (255, 0, 0))
    self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
    self.assertGreater(len(png), 50)

  def test_playground_overrides_stale_model_api_key_for_gemini(self):
    import os
    import types
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    if "openai" not in sys.modules:
      mod = types.ModuleType("openai")
      for name in ("OpenAIError", "APIError", "APIConnectionError", "RateLimitError", "APIStatusError", "BadRequestError"):
        setattr(mod, name, type(name, (Exception,), {}))
      class _FakeClient:
        def __init__(self, base_url=None, api_key=None):
          self.base_url = base_url
          self.api_key = api_key
      mod.AsyncOpenAI = _FakeClient
      sys.modules["openai"] = mod
    if "websockets.asyncio.server" not in sys.modules:
      pkg = types.ModuleType("websockets")
      pkg.__path__ = []
      aio = types.ModuleType("websockets.asyncio")
      aio.__path__ = []
      srv = types.ModuleType("websockets.asyncio.server")
      srv.serve = None
      exc = types.ModuleType("websockets.exceptions")
      exc.ConnectionClosed = Exception
      sys.modules["websockets"] = pkg
      sys.modules["websockets.asyncio"] = aio
      sys.modules["websockets.asyncio.server"] = srv
      sys.modules["websockets.exceptions"] = exc

    from scripts import playground
    orig_env = {k: os.environ.get(k) for k in ("MODEL_API_KEY", "MODEL_BASE_URL", "OPENAI_API_KEY", "OPENAI_BASE_URL")}
    try:
      os.environ["MODEL_API_KEY"] = "stale-ollama-caddy-key"
      os.environ["MODEL_BASE_URL"] = "http://127.0.0.1:8090/v1"
      h = playground.load_harness_module(
          model="gemini-3.5-flash",
          base_url=OFFICIAL_GEMINI_OPENAI_URL,
          api_key="real-gemini-key-placeholder",
      )
      self.assertEqual(os.environ["MODEL_API_KEY"], "real-gemini-key-placeholder")
      self.assertEqual(os.environ["MODEL_BASE_URL"], OFFICIAL_GEMINI_OPENAI_URL)
      # Only verify when AsyncOpenAI is our stub or exposes api_key cleanly.
      if hasattr(h.client, "api_key"):
        self.assertEqual(h.client.api_key, "real-gemini-key-placeholder")
    finally:
      for k, v in orig_env.items():
        if v is None:
          os.environ.pop(k, None)
        else:
          os.environ[k] = v


if __name__ == "__main__":
  unittest.main()
