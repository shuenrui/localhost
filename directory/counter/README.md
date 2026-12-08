# "Worked on my machine" counter

Tiny vote backend for recipe pages: visitors report whether a setup worked on
their hardware. Python 3 stdlib only — no pip installs, no framework.

- `POST /vote` — JSON `{"recipe","hw","ok"}`; strict id regexes, boolean `ok`,
  512-byte body cap (413), 20 votes/IP/hour and 1 vote/IP/(recipe,hw)/day (429).
- `GET /counts?recipe=<id>` — per-hardware `{ok, fail}` tallies.
- `GET /health` — `{"ok": true}`. CORS allow-list + OPTIONS preflight.

Env vars:
- `COUNTER_DB` — SQLite path (default `./counter.db`)
- `COUNTER_ORIGINS` — comma-separated CORS origins
  (default `https://local.innstance.app,http://127.0.0.1:8848`)
- `PORT` — listen port (default `3000`), binds `0.0.0.0`

Run locally: `python3 directory/counter/server.py`
Tests: `python3 directory/counter/test_server.py`

Privacy: only `(recipe, hw, ok, day)` rows are stored — no free text. IPs are
used for rate limiting in memory only and are never written to disk. Behind a
proxy, the first `X-Forwarded-For` address is the client; set the proxy to
overwrite that header so clients cannot spoof it.

Deployment is the maintainer's step — nothing here publishes or deploys.