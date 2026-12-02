# site_extra/ — static pages published beside the directory

`local.innstance.app` is published as a FOLDER: `site/index.html` (built by build.py) at the top,
plus everything in this folder copied on top of it. Publishing `site/index.html` alone deletes these pages.
Publish command (radar_intake.py and manual publishes): copy `site/index.html` + `site_extra/*` into one
folder, then `innstance publish --name local <folder>`.

## battle/ (SR-148, parent SR-86)
Qwen KL Local Hosting Night model battle, measured on our boxes 4–16 Nov 2026 on the frozen
question set v1.1. Data-only: `battle/index.html` holds no numbers, it reads `battle/results.json`.
Every run file is in `battle/runs/` and linked from the page with its sha256.
Built from shuenrui/spark-lab `data/event-2026-11-18/` (README there has the method and the night-of evidence).
This is a one-harness event result page. It is NOT a directory quality leaderboard (AGENTS.md law 4):
it is not linked from recipe cards and feeds no recipe data.
