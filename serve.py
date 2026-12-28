# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""WebSocket server entry point for VeriForge AI.

All agent reasoning, tool dispatch, document intelligence, verification,
self-correction, and budget management live in `harness.py` (and `veriforge/`).
This module exposes the WebSocket server expected by `submission.yaml`.
"""

from __future__ import annotations

from harness import Agent, REVIEWER_SYSTEM, solve
import taskbridge

__all__ = ["Agent", "REVIEWER_SYSTEM", "main", "solve"]


def main() -> None:
  """Starts the TaskBridge WebSocket server using `harness.solve`."""
  taskbridge.run(solve)


if __name__ == "__main__":
  main()
