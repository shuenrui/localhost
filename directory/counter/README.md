# "Worked on my machine" counter

Tiny vote backend for recipe pages: visitors report whether a setup worked on
their hardware. Python 3 stdlib only — no pip installs, no framework.

- `POST /vote` — JSON `{"recipe","hw","ok"}`; strict id regexes, boolean `ok`,
  512-byte body cap (413). Only ids listed in `ids.json` are accepted; an
  unknown recipe or hardware id is a 404.
- `GET /counts?recipe=<id>` — per-hardware `{ok, fail}` tallies.
- `GET /health` — `{"ok": true}`. CORS allow-list + OPTIONS preflight.

Rate limits (all 429):
- 20 votes per IP per hour, and 1 vote per IP per (recipe, hw) per UTC day.
- Global caps against many real IPs: at most `COUNTER_DAILY_MAX` accepted
  votes per UTC day in total (default 3000), and at most 200 accepted votes
  per recipe per UTC day. Counted in memory, initialised from the DB at start
  and reset on a new UTC day.
- At most 100000 tracked IPs in memory; new IPs beyond that get 429.

Env vars:
- `COUNTER_DB` — SQLite path (default `./counter.db`)
- `COUNTER_ORIGINS` — comma-separated CORS origins
  (default `https://local.innstance.app,http://127.0.0.1:8848`)
- `COUNTER_TRUSTED_HOPS` — integer, default `0`. `0` ignores
  `X-Forwarded-For` completely and uses the socket address, so a visitor
  cannot spoof their IP. `N > 0` takes the Nth `X-Forwarded-For` entry
  counting from the RIGHT (the one appended by our own proxy); if the header
  has fewer than N entries, the socket address is used.
  **Set to 1 when running behind one reverse proxy.**
- `COUNTER_DAILY_MAX` — global accepted votes per UTC day (default `3000`)
- `COUNTER_IDS` — path to the known-ids file (default `ids.json` next to
  `server.py`). `directory/build.py` writes it on every build. The server
  refuses to start if the file is missing.
- `PORT` — listen port (default `3000`), binds `0.0.0.0`

Run locally: `python3 directory/build.py` (generates `ids.json`), then
`python3 directory/counter/server.py`
Tests: `python3 directory/counter/test_server.py`

Privacy: only `(recipe, hw, ok, day)` rows are stored — no free text. IPs are
used for rate limiting in memory only and are never written to disk. Never
trust the left-most `X-Forwarded-For` entry: any client can set it. Only
entries appended by your own proxy (counted from the right via
`COUNTER_TRUSTED_HOPS`) are trustworthy.

Deployment is the maintainer's step — nothing here publishes or deploys.