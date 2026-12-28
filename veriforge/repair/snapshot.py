"""Best-result snapshot manager protecting verified G=1 solutions.

Before or after each repair round, `BestResultKeeper` ranks the candidate
deliverables using PLE's constraint tuple `(G, p, -hard_failed, -soft_failed,
min_hard_margin)`. If a later repair round regresses (for example breaking a
hard constraint from G=1 to G=0), the previous best files can be restored.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import shutil

from veriforge.planning.schemas import EngineeringPlan
from veriforge.verification.register import RegisterMetrics


@dataclass
class BestSnapshot:
  """Metadata for the highest-ranked verified candidate so far."""

  round_num: int
  rank: tuple[int, float, int, int, float]
  metrics: RegisterMetrics
  summary: str
  saved_files: list[str] = field(default_factory=list)


class BestResultKeeper:
  """Persists and restores the best deliverable set across repair rounds."""

  def __init__(self, snapshot_dir: str | Path):
    self.snapshot_dir = Path(snapshot_dir).resolve()
    self.files_dir = self.snapshot_dir / "files"
    self.meta_path = self.snapshot_dir / "best_meta.json"
    self.best: BestSnapshot | None = None

  def _safe_rel_paths(
      self, plan: EngineeringPlan, workspace_root: Path
  ) -> list[tuple[str, Path]]:
    root = workspace_root.resolve()
    pairs: list[tuple[str, Path]] = []
    for d in plan.deliverables:
      candidate = (root / d.path).resolve()
      try:
        rel = candidate.relative_to(root).as_posix()
      except ValueError:
        # Ignore escaping paths; checks.py reports them as critical failures.
        continue
      if candidate.is_file():
        pairs.append((rel, candidate))
    return pairs

  def consider(
      self,
      round_num: int,
      metrics: RegisterMetrics,
      plan: EngineeringPlan,
      workspace_root: str | Path,
      summary: str = "",
  ) -> bool:
    """Saves this candidate if strictly better than the current best.

    Returns:
      True if this candidate became the new best snapshot, else False.
    """
    new_rank = metrics.rank_tuple()
    if self.best is not None and new_rank <= self.best.rank:
      return False

    ws_root = Path(workspace_root).resolve()
    pairs = self._safe_rel_paths(plan, ws_root)

    if self.files_dir.exists():
      shutil.rmtree(self.files_dir)
    self.files_dir.mkdir(parents=True, exist_ok=True)

    saved: list[str] = []
    for rel, src in pairs:
      dst = self.files_dir / rel
      dst.parent.mkdir(parents=True, exist_ok=True)
      shutil.copy2(src, dst)
      saved.append(rel)

    self.best = BestSnapshot(
        round_num=round_num,
        rank=new_rank,
        metrics=metrics,
        summary=summary,
        saved_files=saved,
    )
    self.meta_path.write_text(
        json.dumps(
            {
                "round_num": round_num,
                "rank": list(new_rank),
                "G": metrics.G,
                "p": metrics.p,
                "hard_failed": metrics.hard_failed,
                "soft_failed": metrics.soft_failed,
                "saved_files": saved,
                "summary": summary,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return True

  def restore_best(self, workspace_root: str | Path) -> list[str]:
    """Restores the saved best deliverables back into `workspace_root`."""
    if self.best is None or not self.files_dir.exists():
      return []
    ws_root = Path(workspace_root).resolve()
    restored: list[str] = []
    for rel in self.best.saved_files:
      src = (self.files_dir / rel).resolve()
      dst = (ws_root / rel).resolve()
      try:
        src.relative_to(self.files_dir)
        dst.relative_to(ws_root)
      except ValueError:
        continue
      if src.is_file():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        restored.append(rel)
    return restored
