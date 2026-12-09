# Built by Qwen

The local AI wiki (DevCon 2026 build, branch `wiki-devcon`) is written by Qwen models served through ModelScope's API-Inference, driven by a Hermes agent harness.

- **Qwen4-Max** (`Qwen-Ambassador/Qwen4-Max`): all code (build.py, app.js, counter server) and every page's prose.
- **Qwen3.8-Flash-Next** (`Qwen-Ambassador/Qwen3.8-Flash-Next`): bulk fact collection: build fact boxes, ModelScope link checks.
- **Severus (Claude)**: spec, task briefs, independent review of each commit, publish. Severus does not write product code; any review fix goes back to Qwen as a new job.

Every Qwen commit message starts with `qwen(max):` or `qwen(flash):`. `git log --oneline | grep -c '^.\{7\} qwen('` counts them.

## Job log
| # | date | model | job | commit | reviewed |
|---|---|---|---|---|---|
| 0 | 2026-12-08 | Qwen4-Max | load data/techniques into the site build (9 explainers) | 5d619b8 | ✅ diff + validate 0 errors + 9 in blob |
| 1 | 2026-12-08 | Qwen3.8-Flash-Next | 14 build fact files (stars, licence, last push, runs-on, quoted pros/cons) | 3730465 | ✅ independent audit: 66 checks vs live GitHub API + verbatim quotes, 0 problems |
| 2 | 2026-12-08 | Qwen4-Max | wiki ladder #/wiki, 14 build pages, 9 technique pages, Wiki tab, test gate extended | 0b3d317 | ✅ diff read (all data via esc()), verify_browser changes only add routes, validate 0 errors, own screenshots desk+phone, 0 JS errors |
| 3 | 2026-12-08 | Qwen4-Max | worked/didn't counter: stdlib backend, vote buttons, security fixes, login gate | 6df8c6f..bb98dbd | ✅ per SR-608 review comments: CORS origin-locked, trusted-hops XFF, 45/45 tests, attack harness pass (log backfilled 9 Dec) |
| 4 | 2026-12-09 | Qwen4-Max | ModelScope cn/ai provider split + keep-alive desync fix | 0b68d04, 1e54f27 | ✅ 57/57 tests; pre-fix attack 5 FAILs → fix 7/7 local AND live through gateway; deployed sha-verified, DB clean (SR-637) |
| 5 | 2026-12-09 | Qwen4-Max | SR-639: hide vote block entirely when providers empty or fetch fails | cc44447 | ✅ diff read (gate before render, remove(), esc/textContent kept), build.py reproduces clean, validate 0 errors, note strings gone, 4-case counter_gate_proof PASS + visual check; evidence ~/.hermes/state/sr639-evidence/ |
