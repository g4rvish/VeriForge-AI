"""Lightweight BM25-style keyword retrieval over extracted document chunks.

Zero external dependencies: fast, deterministic, and keeps model prompts small
by returning only the most relevant chunks with exact source locations.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import re

from veriforge.doc_intel.extractors import ExtractedChunk

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._\-][a-z0-9]+)*")
_STOPWORDS = frozenset({
    "the",
    "and",
    "for",
    "that",
    "this",
    "with",
    "from",
    "are",
    "was",
    "were",
    "have",
    "has",
    "not",
    "but",
    "you",
    "your",
    "all",
    "can",
    "will",
    "shall",
    "should",
    "into",
    "must",
    "may",
})


def tokenize(text: str) -> list[str]:
  return [
      tok
      for tok in _TOKEN_RE.findall(text.lower())
      if len(tok) > 1 and tok not in _STOPWORDS
  ]


@dataclass(frozen=True)
class SearchHit:
  """A ranked retrieval result."""

  score: float
  chunk: ExtractedChunk

  def formatted(self, max_chars: int = 1200) -> str:
    body = self.chunk.text
    if len(body) > max_chars:
      body = body[:max_chars] + "\n... [truncated]"
    return f"[{self.chunk.file_path} | {self.chunk.location} | score={self.score:.2f}]\n{body}"


class KeywordIndex:
  """In-memory BM25 index over `ExtractedChunk` objects."""

  def __init__(self, k1: float = 1.5, b: float = 0.75):
    self.k1 = k1
    self.b = b
    self._chunks: list[ExtractedChunk] = []
    self._term_freqs: list[Counter[str]] = []
    self._doc_lens: list[int] = []
    self._doc_freq: Counter[str] = Counter()
    self._avg_len: float = 0.0

  def add_chunks(self, chunks: list[ExtractedChunk]) -> None:
    for chunk in chunks:
      # Include filename/location tokens so queries mentioning a sheet or file boost it.
      tokens = tokenize(f"{chunk.file_path} {chunk.location} {chunk.text}")
      if not tokens:
        continue
      tf = Counter(tokens)
      self._chunks.append(chunk)
      self._term_freqs.append(tf)
      self._doc_lens.append(len(tokens))
      for term in tf:
        self._doc_freq[term] += 1
    if self._doc_lens:
      self._avg_len = sum(self._doc_lens) / len(self._doc_lens)

  def __len__(self) -> int:
    return len(self._chunks)

  def search(self, query: str, top_k: int = 5) -> list[SearchHit]:
    """Returns up to `top_k` highest-scoring chunks matching `query`."""
    q_tokens = tokenize(query)
    n_docs = len(self._chunks)
    if not q_tokens or n_docs == 0:
      return []
    avg_len = self._avg_len or 1.0
    hits: list[SearchHit] = []
    for idx in range(n_docs):
      tf = self._term_freqs[idx]
      dl = self._doc_lens[idx]
      score = 0.0
      for term in q_tokens:
        f = tf.get(term, 0)
        if f == 0:
          continue
        df = self._doc_freq[term]
        idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
        denom = f + self.k1 * (1.0 - self.b + self.b * dl / avg_len)
        score += idf * (f * (self.k1 + 1.0) / denom)
      if score > 0.0:
        hits.append(SearchHit(score=score, chunk=self._chunks[idx]))
    hits.sort(key=lambda h: h.score, reverse=True)
    return hits[:top_k]
