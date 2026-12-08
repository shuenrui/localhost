# "Worked on my machine" counter

Tiny vote backend for recipe pages: visitors report whether a setup worked on
their hardware. Python 3 stdlib only — no pip installs, no framework.

**Voting requires an account.** The hosting gateway hides visitor IPs, so
per-IP limits are meaningless; identity comes from an OAuth login instead
(ModelScope primary, GitHub optional). One account = one vote per
(recipe, hw); voting again updates the existing row, so people can change
their answer. There are no cookies — the site and the counter live on
different hosts, so the login redirect carries a signed vote token in `?vt=`
and the page keeps it in localStorage.

## Endpoints

- `GET /auth/providers` — `{"providers": [...]}` with the enabled providers.
- `GET /auth/login/<provider>?return=<url>` — 302 to the provider's authorize
  URL. `return` must start with an allowed `COUNTER_ORIGINS` origin (at a
  `/`, `?` or `#` boundary, so `https://good.host.evil.example` never passes);
  anything else is a 400. A random one-time state is kept in memory for
  10 minutes.
- `GET /auth/callback/<provider>?code&state` — validates and consumes the
  state, exchanges the code server-side, and 302s back to the return URL with
  `?vt=<vote token>` inserted before the hash fragment. Unknown, expired,
  reused or mismatched state is a 400; a failed provider exchange is a 502.
- `POST /vote` — **requires `Authorization: Bearer <vote token>`** (missing,
  invalid or expired → 401). JSON `{"recipe","hw","ok"}`; strict id regexes,
  boolean `ok`, 512-byte body cap (413). Only ids listed in `ids.json` are
  accepted; an unknown recipe or hardware id is a 404. A second vote from the
  same account on the same (recipe, hw) updates the row instead of adding one.
- `GET /counts?recipe=<id>` — per-hardware `{ok, fail}` tallies (unchanged).
- `GET /me?recipe=<id>` — with the Bearer token, the visitor's own answers:
  `{"voted": {"<recipe>|<hw>": true|false}}`.
- `GET /health` — `{"ok": true}`. CORS allow-list + OPTIONS preflight
  (allowed headers: `Content-Type, Authorization`).

## Login providers

A provider is enabled only when BOTH of its env vars are set:

- ModelScope: `MS_CLIENT_ID` / `MS_CLIENT_SECRET`
  (OAuth guide: https://modelscope.cn/learn/6670 ,
  docs: https://www.modelscope.cn/docs/accounts/oauth).
  Register the redirect URI `<COUNTER_PUBLIC_URL>/auth/callback/modelscope`.
- GitHub: `GH_CLIENT_ID` / `GH_CLIENT_SECRET`.
  Register the redirect URI `<COUNTER_PUBLIC_URL>/auth/callback/github`.

The provider table in `server.py` is generic; adding a provider is one dict
entry. `MS_AUTHORIZE_URL` / `MS_TOKEN_URL` / `MS_USERINFO_URL` (and the `GH_`
equivalents) override the provider URLs — **test hooks only**, used by
`test_server.py` to point at a fake provider on localhost.

Vote tokens are `base64url(json {v, exp}) + "." + base64url(HMAC-SHA256)`,
valid for 7 days. The voter identity is
`hex HMAC-SHA256(COUNTER_SIGNING_KEY, "<provider>:<provider user id>")` —
the same account on two providers is two different voters.

## Limits

- One row per (voter, recipe, hw); repeat votes update it.
- At most `COUNTER_DAILY_MAX` **new** votes per UTC day in total (default
  3000), and at most 200 new votes per recipe per UTC day (429). Changing an
  existing answer is never capped. Counted in memory, initialised from the DB
  at start, reset on a new UTC day.
- At most 4096 pending login states in memory.
- Per-IP limits and `COUNTER_TRUSTED_HOPS` are **gone**: behind the hosting
  gateway every visitor shares one socket address, so IP-based limits punished
  everyone and protected nothing.

## Env vars

- `COUNTER_SIGNING_KEY` — **required**, at least 32 characters. Keys voter ids
  and vote tokens. The server refuses to start without it. Keep it secret and
  stable: changing it invalidates every vote token and re-identifies nobody
  (old voter HMACs no longer match).
- `COUNTER_PUBLIC_URL` — this server's public origin, e.g.
  `https://local-counter.innstance.app`; used to build the OAuth
  `redirect_uri`. Login answers 503 without it.
- `MS_CLIENT_ID` / `MS_CLIENT_SECRET`, `GH_CLIENT_ID` / `GH_CLIENT_SECRET` —
  enable the providers (see above).
- `COUNTER_DB` — SQLite path (default `./counter.db`)
- `COUNTER_ORIGINS` — comma-separated allow-list of site origins, used for
  CORS **and** to validate the login return URL
  (default `https://local.innstance.app,http://127.0.0.1:8848`)
- `COUNTER_DAILY_MAX` — global new votes per UTC day (default `3000`)
- `COUNTER_IDS` — path to the known-ids file (default `ids.json` next to
  `server.py`). `directory/build.py` writes it on every build. The server
  refuses to start if the file is missing.
- `PORT` — listen port (default `3000`), binds `0.0.0.0`

A `counter.db` from the pre-login (per-IP) schema has no `voter` column;
anonymous rows cannot be attributed to accounts, so the server refuses to
start on it — move the old DB aside and start fresh.

Run locally: `python3 directory/build.py` (generates `ids.json`), then
`COUNTER_SIGNING_KEY=*** `python3 directory/counter/server.py`
Tests: `python3 directory/counter/test_server.py` (runs a fake OAuth provider
on localhost; no real provider is contacted).

Privacy: the only identity stored is the voter HMAC. Usernames, emails, raw
provider ids, access tokens, authorization codes and vote tokens are never
written to disk and never logged (request logging is off because URLs carry
codes, states and tokens).

Deployment is the maintainer's step — nothing here publishes or deploys.