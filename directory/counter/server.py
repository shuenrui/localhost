#!/usr/bin/env python3
"""The "worked on my machine" counter — a tiny vote backend for recipe pages.

Python 3 standard library only (http.server + json + sqlite3 + urllib).
No pip installs.

Voting requires an account. The hosting gateway hides visitor IPs, so
identity comes from an OAuth login (ModelScope .cn / .ai, GitHub optional),
never from the socket address. One account = one vote per (recipe, hw);
voting again UPDATES the existing row so people can change their answer.

ModelScope runs TWO separate login systems: modelscope.cn (China) and
modelscope.ai (global). Their OpenID configurations have different issuers
(https://www.modelscope.cn and https://www.modelscope.ai) and an app
registered on one site does not work on the other, so they are two
providers here: "modelscope-cn" and "modelscope-ai", each with its own
client id/secret. Voter ids are per provider, so the two sites' accounts
are separate voters.

    GET  /auth/providers           -> {"providers": ["modelscope-cn", ...enabled]}
    GET  /auth/login/<p>?return=   -> 302 to the provider authorize URL
    GET  /auth/callback/<p>?code&state -> 302 back to return with ?vt=<token>
    POST /vote    Authorization: Bearer <vote token>
                  {"recipe": "<setup id>", "hw": "<hardware id>", "ok": true|false}
    GET  /counts?recipe=<id>   -> {"recipe": id, "counts": {"<hw>": {"ok": n, "fail": n}}}
    GET  /me?recipe=<id>       Authorization: Bearer <vote token>
                               -> {"voted": {"<recipe>|<hw>": true|false}}
    GET  /health               -> {"ok": true}

Login flow (no cookies — the site and the counter live on different hosts):
login creates a random one-time state (10 min TTL, memory only), the provider
redirects back to /auth/callback/<p>, the code is exchanged server-side, and
the visitor is redirected to the return URL with a signed vote token in ?vt=
(inserted before the hash fragment). The page moves ?vt= into localStorage.

Privacy: the only identity ever stored is
voter = hex HMAC-SHA256(COUNTER_SIGNING_KEY, "<provider>:<provider user id>").
Usernames, emails, raw provider ids, access tokens, codes and vote tokens are
never written to disk and never logged.

Only ids listed in the ids file (written by directory/build.py) are accepted;
an unknown recipe or hardware id on /vote is a 404.

Limits:
  * one row per (voter, recipe, hw) — a repeat vote updates it, never adds one
  * COUNTER_DAILY_MAX NEW votes per UTC day in total (default 3000), and at
    most 200 new votes per recipe per UTC day; updates are not capped
  * 512-byte body cap on /vote (413)
  * at most 4096 pending login states in memory

Keep-alive safety: a POST body is read (or rejected with Connection: close)
before any routing/auth decision, and any response that may leave body bytes
unread closes the connection. Leftover bytes must never become the next
request on a reused connection — behind the shared gateway that next request
can belong to a different visitor (request smuggling).

Env:
    COUNTER_SIGNING_KEY   REQUIRED, >= 32 chars; HMAC key for voter ids and
                          vote tokens. The server refuses to start without it.
    COUNTER_PUBLIC_URL    this server's public origin, e.g.
                          https://local-counter.innstance.app — used to build
                          the OAuth redirect_uri. Login answers 503 without it.
    MS_CN_CLIENT_ID / MS_CN_CLIENT_SECRET  enable modelscope-cn (modelscope.cn)
    MS_AI_CLIENT_ID / MS_AI_CLIENT_SECRET  enable modelscope-ai (modelscope.ai)
    GH_CLIENT_ID / GH_CLIENT_SECRET    enable the GitHub provider
    MS_CLIENT_ID / MS_CLIENT_SECRET    deprecated: when set and MS_CN_* are
                                       not, they enable modelscope-cn and the
                                       server prints a deprecation note
    MS_CN_AUTHORIZE_URL / MS_CN_TOKEN_URL / MS_CN_USERINFO_URL  (test hooks
    MS_AI_AUTHORIZE_URL / MS_AI_TOKEN_URL / MS_AI_USERINFO_URL   only) override
    GH_AUTHORIZE_URL / GH_TOKEN_URL / GH_USERINFO_URL   provider URLs
    COUNTER_DB            SQLite path (default ./counter.db)
    COUNTER_ORIGINS       comma-separated allow-list of site origins; used for
                          CORS AND to validate the login return URL
                          (default https://local.innstance.app,http://127.0.0.1:8848)
    COUNTER_DAILY_MAX     global new votes per UTC day (default 3000)
    COUNTER_IDS           ids file path (default ids.json next to server.py);
                          the server refuses to start if it is missing
    PORT                  listen port (default 3000), binds 0.0.0.0

A counter.db from the pre-login (per-IP) schema has no voter column; anonymous
rows cannot be attributed to accounts, so the server refuses to start on it —
move the old DB aside and start fresh.

Run locally:  python3 directory/counter/server.py
Tests:        python3 directory/counter/test_server.py
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import cast
from urllib.parse import parse_qs, urlencode, urlparse

RECIPE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,120}$")
HW_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
VOTER_RE = re.compile(r"[0-9a-f]{64}")
MAX_BODY = 512
RECIPE_DAILY_MAX = 200
DEFAULT_DAILY_MAX = 3000
DEFAULT_ORIGINS = "https://local.innstance.app,http://127.0.0.1:8848"
DEFAULT_IDS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ids.json")
MIN_KEY_LEN = 32
STATE_TTL = 600            # seconds a login state stays valid
MAX_PENDING_STATES = 4096  # memory cap for in-flight logins
TOKEN_TTL = 7 * 86400      # vote token lifetime: 7 days
PROVIDER_TIMEOUT = 10      # seconds for token/userinfo calls

# Generic OAuth 2.0 / OIDC provider table. A provider is enabled only when
# BOTH of its env vars are set. url_env entries are test hooks: the test
# harness points them at a fake provider on localhost; production uses the
# defaults. ModelScope runs two separate login systems — modelscope.cn
# (China) and modelscope.ai (global) — with different issuers and per-site
# app registrations, so they are two providers, not one.
# Docs: https://www.modelscope.cn/docs/accounts/oauth
PROVIDERS = {
    "modelscope-cn": {
        "client_id_env": "MS_CN_CLIENT_ID",
        "client_secret_env": "MS_CN_CLIENT_SECRET",
        "authorize_url": "https://www.modelscope.cn/oauth/authorize",
        "token_url": "https://www.modelscope.cn/oauth/token",
        "userinfo_url": "https://www.modelscope.cn/oauth/userinfo",
        "scope": "openid profile",
        "id_field": "sub",
        "url_env": {
            "authorize_url": "MS_CN_AUTHORIZE_URL",
            "token_url": "MS_CN_TOKEN_URL",
            "userinfo_url": "MS_CN_USERINFO_URL",
        },
    },
    "modelscope-ai": {
        "client_id_env": "MS_AI_CLIENT_ID",
        "client_secret_env": "MS_AI_CLIENT_SECRET",
        "authorize_url": "https://www.modelscope.ai/oauth/authorize",
        "token_url": "https://www.modelscope.ai/oauth/token",
        "userinfo_url": "https://www.modelscope.ai/oauth/userinfo",
        "scope": "openid profile",
        "id_field": "sub",
        "url_env": {
            "authorize_url": "MS_AI_AUTHORIZE_URL",
            "token_url": "MS_AI_TOKEN_URL",
            "userinfo_url": "MS_AI_USERINFO_URL",
        },
    },
    "github": {
        "client_id_env": "GH_CLIENT_ID",
        "client_secret_env": "GH_CLIENT_SECRET",
        "authorize_url": "https://github.com/login/oauth/authorize",
        "token_url": "https://github.com/login/oauth/access_token",
        "userinfo_url": "https://api.github.com/user",
        "scope": "read:user",
        "id_field": "id",
        "url_env": {
            "authorize_url": "GH_AUTHORIZE_URL",
            "token_url": "GH_TOKEN_URL",
            "userinfo_url": "GH_USERINFO_URL",
        },
    },
}


def utc_day() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def load_ids(path: str) -> tuple[set, set]:
    """Load the known-ids allow-list written by build.py. Missing file is fatal."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"counter ids file not found: {path} — run 'python3 directory/build.py' "
            "to generate it, or point COUNTER_IDS at a valid ids file"
        ) from None
    if (not isinstance(data, dict)
            or not isinstance(data.get("recipes"), list)
            or not isinstance(data.get("hardware"), list)):
        raise ValueError(
            f"counter ids file {path} must be a JSON object "
            '{"recipes": [...], "hardware": [...]}'
        )
    return set(data["recipes"]), set(data["hardware"])


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def voter_id(key: bytes, provider: str, user_id) -> str:
    """The only identity we ever store: an HMAC of provider + provider id."""
    return hmac.new(key, (provider + ":" + str(user_id)).encode("utf-8"),
                    hashlib.sha256).hexdigest()


def make_vote_token(key: bytes, voter: str, ttl: int = TOKEN_TTL) -> str:
    """base64url(json {v, exp}) + '.' + base64url(HMAC-SHA256 over the payload)."""
    payload = _b64url(json.dumps({"v": voter, "exp": int(time.time()) + ttl},
                                 separators=(",", ":")).encode("utf-8"))
    sig = _b64url(hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest())
    return payload + "." + sig


def verify_vote_token(key: bytes, token: str) -> str | None:
    """Return the voter hex id, or None for any invalid/expired token."""
    if not isinstance(token, str) or token.count(".") != 1:
        return None
    payload, sig = token.split(".")
    try:
        want = hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64url_decode(sig), want):
            return None
        data = json.loads(_b64url_decode(payload))
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    voter, exp = data.get("v"), data.get("exp")
    if not isinstance(voter, str) or not VOTER_RE.fullmatch(voter):
        return None
    if isinstance(exp, bool) or not isinstance(exp, (int, float)) or exp < time.time():
        return None
    return voter


def append_vt(url: str, token: str) -> str:
    """Append ?vt=<token> (or &vt=) BEFORE the hash fragment, keeping the rest."""
    base, hash_sep, frag = url.partition("#")
    sep = "&" if "?" in base else "?"
    return base + sep + "vt=" + token + hash_sep + frag


class CounterServer(ThreadingHTTPServer):
    """Holds the DB connection, the signing key and the pending-login states."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, db_path=None, origins=None, ids_path=None,
                 daily_max=None, signing_key=None, public_url=None):
        # Known ids first: a missing/bad ids file must refuse startup before
        # any socket is bound.
        if ids_path is None:
            ids_path = os.environ.get("COUNTER_IDS", DEFAULT_IDS_PATH)
        self.ids_path = ids_path
        self.recipe_ids, self.hw_ids = load_ids(ids_path)

        if signing_key is None:
            signing_key = os.environ.get("COUNTER_SIGNING_KEY", "")
        if not isinstance(signing_key, str) or len(signing_key) < MIN_KEY_LEN:
            raise ValueError(
                f"COUNTER_SIGNING_KEY must be set to at least {MIN_KEY_LEN} "
                "characters — it keys voter ids and vote tokens; refusing to start"
            )
        self.key = signing_key.encode("utf-8")

        if daily_max is None:
            daily_max = int(os.environ.get("COUNTER_DAILY_MAX", str(DEFAULT_DAILY_MAX)))
        self.daily_max = int(daily_max)
        self.recipe_daily_max = RECIPE_DAILY_MAX

        self.db_path = db_path or os.environ.get("COUNTER_DB", "./counter.db")
        if origins is None:
            origins = os.environ.get("COUNTER_ORIGINS", DEFAULT_ORIGINS)
        self.origins = {o.strip().rstrip("/") for o in origins.split(",") if o.strip()}
        if public_url is None:
            public_url = os.environ.get("COUNTER_PUBLIC_URL", "")
        self.public_url = public_url.strip().rstrip("/")

        # Providers: enabled only when both env vars are set. URLs may be
        # overridden via the url_env hooks (used by the test harness only).
        # Back-compat: MS_CLIENT_ID / MS_CLIENT_SECRET used to enable a single
        # "modelscope" provider aimed at modelscope.cn. When they are set and
        # MS_CN_* are not, treat them as modelscope-cn and say so once.
        env = os.environ
        legacy_id = env.get("MS_CLIENT_ID", "").strip()
        legacy_secret = env.get("MS_CLIENT_SECRET", "").strip()
        if (legacy_id and legacy_secret
                and not env.get("MS_CN_CLIENT_ID", "").strip()
                and not env.get("MS_CN_CLIENT_SECRET", "").strip()):
            env = dict(env)
            env["MS_CN_CLIENT_ID"] = legacy_id
            env["MS_CN_CLIENT_SECRET"] = legacy_secret
            print("counter: deprecation: MS_CLIENT_ID/MS_CLIENT_SECRET enable "
                  "modelscope-cn; rename them to MS_CN_CLIENT_ID/MS_CN_CLIENT_SECRET",
                  file=sys.stderr, flush=True)
        self.providers: dict[str, dict] = {}
        for name, cfg in PROVIDERS.items():
            cid = env.get(cfg["client_id_env"], "").strip()
            sec = env.get(cfg["client_secret_env"], "").strip()
            if not cid or not sec:
                continue
            p = dict(cfg)
            for field, env_name in cfg["url_env"].items():
                p[field] = env.get(env_name, cfg[field])
            p["client_id"], p["client_secret"] = cid, sec
            self.providers[name] = p

        self.db_lock = threading.Lock()
        self.db = sqlite3.connect(self.db_path, check_same_thread=False)
        with self.db_lock:
            cols = [r[1] for r in self.db.execute("PRAGMA table_info(votes)")]
            if cols and "voter" not in cols:
                self.db.close()
                raise ValueError(
                    f"counter.db at {self.db_path} uses the pre-login schema "
                    "(no voter column); anonymous votes cannot be attributed to "
                    "accounts — move the old DB aside and start fresh"
                )
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS votes ("
                "id INTEGER PRIMARY KEY, voter TEXT NOT NULL, "
                "recipe TEXT NOT NULL, hw TEXT NOT NULL, "
                "ok INTEGER NOT NULL, day TEXT NOT NULL, "
                "UNIQUE (voter, recipe, hw))"
            )
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS votes_recipe_hw ON votes (recipe, hw)"
            )
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS votes_day ON votes (day)"
            )
            self.db.commit()
            # Daily caps count NEW rows per UTC day, initialised from the DB
            # so a restart mid-day does not reset the day's budget.
            day = utc_day()
            self.day_total = self.db.execute(
                "SELECT COUNT(*) FROM votes WHERE day = ?", (day,)
            ).fetchone()[0]
            self.day_recipe = {
                recipe: n for recipe, n in self.db.execute(
                    "SELECT recipe, COUNT(*) FROM votes WHERE day = ? GROUP BY recipe",
                    (day,),
                ).fetchall()
            }
        self.day_counts_day = day
        # Pending login states: memory only, never persisted, one-time use.
        self.state_lock = threading.Lock()
        self.states: dict[str, dict] = {}
        super().__init__(addr, CounterHandler)

    # ------------------------------------------------------------- login state
    def _prune_states(self, now: float) -> None:
        """Caller holds state_lock."""
        dead = [s for s, e in self.states.items() if e["exp"] < now]
        for s in dead:
            del self.states[s]

    def new_state(self, provider: str, ret: str) -> str | None:
        now = time.time()
        with self.state_lock:
            self._prune_states(now)
            if len(self.states) >= MAX_PENDING_STATES:
                return None
            state = secrets.token_urlsafe(32)
            self.states[state] = {"provider": provider, "return": ret,
                                  "exp": now + STATE_TTL}
            return state

    def take_state(self, state: str) -> dict | None:
        """Pop a state (one-time use). None when unknown, expired or empty."""
        if not state:
            return None
        now = time.time()
        with self.state_lock:
            entry = self.states.pop(state, None)
            self._prune_states(now)
        if entry is None or entry["exp"] < now:
            return None
        return entry

    def return_allowed(self, ret: str) -> bool:
        """The return URL must start with an allowed origin — and the origin
        must end at a boundary, so https://good.host.evil.example never passes."""
        if not ret:
            return False
        for o in self.origins:
            if ret == o or (ret.startswith(o) and ret[len(o)] in "/?#"):
                return True
        return False

    # ------------------------------------------------------------------- votes
    def record_vote(self, voter: str, recipe: str, hw: str, ok: bool) -> str:
        """One row per (voter, recipe, hw). Returns inserted/updated/capped.
        Daily caps apply to NEW rows only; changing an answer is never capped."""
        day = utc_day()
        with self.db_lock:
            if day != self.day_counts_day:
                self.day_counts_day = day
                self.day_total = self.db.execute(
                    "SELECT COUNT(*) FROM votes WHERE day = ?", (day,)
                ).fetchone()[0]
                self.day_recipe = {
                    r: n for r, n in self.db.execute(
                        "SELECT recipe, COUNT(*) FROM votes WHERE day = ? GROUP BY recipe",
                        (day,),
                    ).fetchall()
                }
            row = self.db.execute(
                "SELECT id, day FROM votes WHERE voter = ? AND recipe = ? AND hw = ?",
                (voter, recipe, hw),
            ).fetchone()
            if row is None:
                if (self.day_total >= self.daily_max
                        or self.day_recipe.get(recipe, 0) >= self.recipe_daily_max):
                    return "capped"
                self.db.execute(
                    "INSERT INTO votes (voter, recipe, hw, ok, day) VALUES (?, ?, ?, ?, ?)",
                    (voter, recipe, hw, 1 if ok else 0, day),
                )
                self.day_total += 1
                self.day_recipe[recipe] = self.day_recipe.get(recipe, 0) + 1
                result = "inserted"
            else:
                self.db.execute(
                    "UPDATE votes SET ok = ?, day = ? WHERE id = ?",
                    (1 if ok else 0, day, row[0]),
                )
                if row[1] != day:
                    # The row moved into today's tally.
                    self.day_total += 1
                    self.day_recipe[recipe] = self.day_recipe.get(recipe, 0) + 1
                result = "updated"
            self.db.commit()
            return result

    def counts(self, recipe: str) -> dict:
        with self.db_lock:
            rows = self.db.execute(
                "SELECT hw, SUM(ok), SUM(1 - ok) FROM votes "
                "WHERE recipe = ? GROUP BY hw",
                (recipe,),
            ).fetchall()
        return {hw: {"ok": int(ok), "fail": int(fail)} for hw, ok, fail in rows}

    def my_votes(self, voter: str, recipe: str) -> dict:
        with self.db_lock:
            rows = self.db.execute(
                "SELECT hw, ok FROM votes WHERE voter = ? AND recipe = ?",
                (voter, recipe),
            ).fetchall()
        return {recipe + "|" + hw: bool(ok) for hw, ok in rows}

    def server_close(self):
        try:
            with self.db_lock:
                self.db.close()
        finally:
            super().server_close()


def oauth_token(p: dict, code: str, redirect_uri: str) -> str:
    """Exchange the authorization code for an access token (server-side only).
    Raises OSError/ValueError on any failure; the caller answers a generic 502
    and nothing about the code or token is logged."""
    form = urlencode({
        "grant_type": "authorization_code",
        "client_id": p["client_id"],
        "client_secret": p["client_secret"],
        "code": code,
        "redirect_uri": redirect_uri,
    }).encode("utf-8")
    req = urllib.request.Request(
        p["token_url"], data=form, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded",
                 "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=PROVIDER_TIMEOUT) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    tok = data.get("access_token") if isinstance(data, dict) else None
    if not isinstance(tok, str) or not tok:
        raise ValueError("provider returned no access_token")
    return tok


def oauth_user(p: dict, access_token: str) -> dict:
    req = urllib.request.Request(
        p["userinfo_url"],
        headers={"Authorization": "Bearer " + access_token,
                 "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=PROVIDER_TIMEOUT) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("provider userinfo is not an object")
    return data


class CounterHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "localhost-counter/2.0"

    # Keep-alive body accounting. A response sent while request body bytes
    # may still be unread MUST close the connection: on HTTP/1.1 keep-alive
    # the leftover bytes would be parsed as the next request, which behind
    # the shared gateway can belong to a different visitor (request
    # smuggling). Set per request in parse_request; cleared by do_POST once
    # it has consumed the body.
    _body_left = False

    def parse_request(self):
        ok = super().parse_request()
        if ok:
            self._body_left = self._has_unread_body()
        return ok

    def _has_unread_body(self) -> bool:
        """True when this request may carry body bytes we have not read."""
        if self.headers.get("Transfer-Encoding"):
            return True
        cls = self.headers.get_all("Content-Length") or []
        if len(cls) > 1:          # duplicate lengths: a smuggling vector
            return True
        if not cls:
            return False
        try:
            return int(cls[0]) != 0
        except ValueError:
            return True

    # Quiet by default: request lines carry codes, states and vote tokens,
    # and none of them may ever reach a log.
    def log_message(self, format, *args):
        pass

    @property
    def srv(self) -> CounterServer:
        return cast(CounterServer, self.server)

    def _cors_headers(self) -> dict:
        origin = self.headers.get("Origin")
        if origin and origin in self.srv.origins:
            return {"Access-Control-Allow-Origin": origin, "Vary": "Origin"}
        return {}

    def _close_headers(self, close: bool) -> None:
        """Connection: close when asked, or when body bytes may be unread.

        One rule for every response path: never leave body bytes in the
        stream on a connection we keep alive."""
        if close or self._body_left:
            self.send_header("Connection", "close")
            self.close_connection = True

    def _send(self, code: int, obj, extra=None, close=False):
        body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self._close_headers(close)
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self._close_headers(False)
        self.end_headers()

    def _auth_voter(self) -> str | None:
        """Verify the Bearer vote token; send 401 and return None on failure."""
        h = self.headers.get("Authorization") or ""
        parts = h.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            self._send(401, {"error": "login required"})
            return None
        voter = verify_vote_token(self.srv.key, parts[1])
        if voter is None:
            self._send(401, {"error": "invalid or expired vote token"})
            return None
        return voter

    def do_OPTIONS(self):
        # Preflight (and bare OPTIONS): 204, CORS headers only for allowed origins.
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Max-Age", "600")
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self._close_headers(False)
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/health":
            self._send(200, {"ok": True})
        elif u.path == "/counts":
            recipe = (q.get("recipe") or [""])[0]
            if not RECIPE_RE.match(recipe):
                self._send(400, {"error": "invalid recipe id"})
                return
            self._send(200, {"recipe": recipe, "counts": self.srv.counts(recipe)})
        elif u.path == "/auth/providers":
            self._send(200, {"providers": list(self.srv.providers)})
        elif u.path.startswith("/auth/login/"):
            self._auth_login(u.path[len("/auth/login/"):], q)
        elif u.path.startswith("/auth/callback/"):
            self._auth_callback(u.path[len("/auth/callback/"):], q)
        elif u.path == "/me":
            voter = self._auth_voter()
            if voter is None:
                return
            recipe = (q.get("recipe") or [""])[0]
            if not RECIPE_RE.match(recipe):
                self._send(400, {"error": "invalid recipe id"})
                return
            self._send(200, {"voted": self.srv.my_votes(voter, recipe)})
        else:
            self._send(404, {"error": "not found"})

    def _auth_login(self, name: str, q: dict):
        p = self.srv.providers.get(name)
        if p is None:
            self._send(404, {"error": "unknown or disabled login provider"})
            return
        ret = (q.get("return") or [""])[0]
        if not ret:
            self._send(400, {"error": "missing return url"})
            return
        if not self.srv.return_allowed(ret):
            self._send(400, {"error": "return url not allowed"})
            return
        if not self.srv.public_url:
            self._send(503, {"error": "login not configured (COUNTER_PUBLIC_URL)"})
            return
        state = self.srv.new_state(name, ret)
        if state is None:
            self._send(503, {"error": "too many pending logins"})
            return
        redirect_uri = self.srv.public_url + "/auth/callback/" + name
        location = p["authorize_url"] + "?" + urlencode({
            "client_id": p["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": p["scope"],
            "state": state,
        })
        self._redirect(location)

    def _auth_callback(self, name: str, q: dict):
        p = self.srv.providers.get(name)
        if p is None:
            self._send(404, {"error": "unknown or disabled login provider"})
            return
        state = (q.get("state") or [""])[0]
        entry = self.srv.take_state(state)
        if entry is None:
            self._send(400, {"error": "unknown or expired state"})
            return
        if entry["provider"] != name:
            self._send(400, {"error": "state provider mismatch"})
            return
        code = (q.get("code") or [""])[0]
        if not code:
            self._send(400, {"error": "missing code"})
            return
        if not self.srv.public_url:
            self._send(503, {"error": "login not configured (COUNTER_PUBLIC_URL)"})
            return
        redirect_uri = self.srv.public_url + "/auth/callback/" + name
        try:
            access_token = oauth_token(p, code, redirect_uri)
            user = oauth_user(p, access_token)
        except (OSError, ValueError):
            # Never echo provider errors: they can carry codes or tokens.
            self._send(502, {"error": "login provider exchange failed"})
            return
        uid = user.get(p["id_field"])
        if uid is None or str(uid) == "":
            self._send(502, {"error": "login provider returned no user id"})
            return
        voter = voter_id(self.srv.key, name, uid)
        vt = make_vote_token(self.srv.key, voter)
        self._redirect(append_vt(entry["return"], vt))

    def do_POST(self):
        # Body FIRST, before any routing/auth decision. An early 404/401
        # that leaves the body unread desyncs the next request on this
        # keep-alive connection; behind the shared gateway that next
        # request can belong to a different visitor (request smuggling).
        if self.headers.get("Transfer-Encoding"):
            # Any transfer coding means an unknown body length: refuse and
            # close. 501: chunked transfer coding is not implemented.
            self._send(501, {"error": "Transfer-Encoding not supported"},
                       close=True)
            return
        cls = self.headers.get_all("Content-Length") or []
        if len(cls) != 1:
            # Missing or duplicated Content-Length: cannot frame the body.
            self._send(400, {"error": "bad Content-Length"}, close=True)
            return
        try:
            length = int(cls[0])
        except ValueError:
            length = -1
        if length < 0:
            self._send(400, {"error": "bad Content-Length"}, close=True)
            return
        if length > MAX_BODY:
            # Do not read the oversize body; close the connection instead.
            self._send(413, {"error": "body too large"}, close=True)
            return
        raw = self.rfile.read(length) if length > 0 else b""
        if len(raw) != length:
            # Peer hung up mid-body: the stream is broken, never reuse it.
            self._send(400, {"error": "incomplete body"}, close=True)
            return
        self._body_left = False   # body consumed: keep-alive is safe now

        u = urlparse(self.path)
        if u.path != "/vote":
            self._send(404, {"error": "not found"})
            return
        voter = self._auth_voter()
        if voter is None:
            return
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "invalid JSON"})
            return
        if not isinstance(data, dict):
            self._send(400, {"error": "body must be a JSON object"})
            return
        recipe, hw, ok = data.get("recipe"), data.get("hw"), data.get("ok")
        if not isinstance(recipe, str) or not RECIPE_RE.match(recipe):
            self._send(400, {"error": "invalid recipe id"})
            return
        if not isinstance(hw, str) or not HW_RE.match(hw):
            self._send(400, {"error": "invalid hardware id"})
            return
        if not isinstance(ok, bool):
            self._send(400, {"error": "ok must be a boolean"})
            return
        if recipe not in self.srv.recipe_ids or hw not in self.srv.hw_ids:
            self._send(404, {"error": "unknown recipe or hardware id"})
            return
        result = self.srv.record_vote(voter, recipe, hw, ok)
        if result == "capped":
            self._send(429, {"error": "daily vote cap reached"})
            return
        # Only (voter HMAC, recipe, hw, ok, day) is stored; extra keys discarded.
        self._send(200, {"ok": True})


def main() -> int:
    port = int(os.environ.get("PORT", "3000"))
    try:
        srv = CounterServer(("0.0.0.0", port))
    except (FileNotFoundError, ValueError) as exc:
        print(f"counter: refusing to start: {exc}", file=sys.stderr, flush=True)
        return 1
    print(f"counter listening on 0.0.0.0:{port}  db={srv.db_path}  "
          f"origins={sorted(srv.origins)}  providers={list(srv.providers)}  "
          f"public_url={srv.public_url or '(unset)'}  "
          f"daily_max={srv.daily_max}  ids={srv.ids_path}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())