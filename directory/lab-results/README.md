# lab-results/ — one-off lab result sets shown on their own route

## battle-2026-11/ (SR-148, parent SR-86) → `#/battle`
Qwen KL Local Hosting Night model battle, measured on our boxes 4–16 Nov 2026 on the frozen
question set v1.1 (8 questions, rule-scored).
- `results.json` is embedded by `build.py` as `D.battle` and rendered by `viewBattle()` in app.js at
  `https://local.innstance.app/#/battle`. Every number on that page comes from this file.
- `runs/` holds every run file (full answers) plus the frozen questions (`prompts.json`), scorer
  (`score.py.txt`) and `FROZEN.md.txt`. The page links each file here with its sha256.
- `index.html` is the standalone version of the page (reads `results.json` next to it). The innstance
  server refuses folder publishes (503, 2 Dec 2026), so it is not served; kept for offline viewing.
- Built from shuenrui/spark-lab `data/event-2026-11-18/` (private; its README has the method and the
  night-of evidence: no live battle run reached our servers on the night).
- One harness, one event: this is NOT a directory quality leaderboard (AGENTS.md law 4). It is not
  linked from recipe cards and feeds no recipe data.
