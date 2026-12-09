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
| 3 | 2026-12-08 | Qwen4-Max | vote counter: stdlib server + tests + recipe-page buttons (branch wiki-counter) | 6df8c6f | ❌ review: spoofed X-Forwarded-For bypassed rate limit (200/200 fake votes accepted, attack_counter.py). Root cause was Severus's brief. Sent back as job 4 |
| 5 | 2026-12-08 | Qwen4-Max | source chips on recipe numbers, Suggest an edit + offline QR on every page type, llms.txt wiki routes | ee74912 | ✅ QR lib byte-identical to npm qrcode-generator 1.4.4 (MIT); 0 data files touched; suggest link prefilled; 0 network calls on QR; 0 JS errors; screenshots |
| 6 | 2026-12-08 | Qwen3.8-Flash-Next | ModelScope link checker + links: 100 HF repos checked, 83 same-files, 1 different-files, 16 not on ModelScope | ae7d87a | ✅ independent re-check of 15 repos (own code, names+sizes): 0 disagreements; 0 vacuous matches; no setup files touched |
| 4 | 2026-12-08 | Qwen4-Max | counter security fix: trusted-hops, daily caps, known-ids allow-list (branch wiki-counter) | 23819c0 | ✅ code passes 4 attacks. ⚠️ live finding: innstance gateway drops visitor IP, so per-IP limits collapse everyone into one bucket. Owner decision pending |
| 7 | 2026-12-08 | Qwen4-Max | login-gated counter: ModelScope/GitHub OAuth, signed vote tokens, 1 vote per account per recipe+hw (branch wiki-counter) | bb98dbd | ✅ Severus attacks: 7/7 open-redirect tricks → 400; forged/tampered/unsigned/expired tokens → 401; bogus state → 400; changed answer stays 1 row; DB holds only HMAC voter ids. Deployed to local-counter.innstance.app; real ModelScope login pending owner's OAuth app |
| 8 | 2026-12-09 | Qwen3.8-Flash-Next | ModelScope links per site (.cn + .ai), resumed after interrupted run | d01fe32 | ✅ independent re-check 8/8 (4 "both" repos: identical weight files on both sites; 4 "cn only": .ai API 404). Counts: cn 83 same-files, ai 43; both 43, cn-only 40, neither 17 |
| 9 | 2026-12-09 | Qwen4-Max | two ModelScope login providers (modelscope-cn / modelscope-ai), resumed after interrupted run (branch wiki-counter) | 0b68d04 | ✅ diff read (labels via textContent, per-provider env + voter ids, legacy MS_* fallback); 49/49 tests re-run by Severus |
| 10 | 2026-12-09 | Qwen4-Max | fix keep-alive request desync on the counter (body read before routing/auth; close on unread body; 8 raw-socket tests) (branch wiki-counter) | 1e54f27 | ✅ Severus's own attack script (attack_desync.py): before fix, a request hidden in a vote body got its own answer (smuggled) and a bad Content-Length let the next request through; after fix 0 smuggled answers, locally and LIVE through the innstance gateway. Deployed to local-counter 2026-12-09 |
| 11 | 2026-12-09 | Qwen4-Max | merge wiki-counter + origin/main into wiki-devcon, set COUNTER_URL (5ac5bb9, merge e33a4ad) | 5ac5bb9 | ✅ fast-forward of main; build byte-identical; validate 0 errors; counter 57/57; fit parity 3458/3458; verify_browser 297/0; page routed as local.innstance.app shows .cn + .ai links and live vote block, 0 JS errors |
| 12 | 2026-12-09 | Qwen4-Max | hide the vote block until a login provider is enabled | 7f1704e | ✅ diff read; Severus re-ran verify_browser 301 PASS / 0 FAIL; own screenshots: live counter (0 providers) → no vote box; mocked 2 providers → box with .cn then .ai buttons, clean on phone |
