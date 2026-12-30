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


if __name__ == "__main__":
  unittest.main()
