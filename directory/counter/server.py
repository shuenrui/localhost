#!/usr/bin/env python3
"""The "worked on my machine" counter — a tiny vote backend for recipe pages.

Python 3 standard library only (http.server + json + sqlite3). No pip installs.

    POST /vote    {"recipe": "<setup id>", "hw": "<hardware id>", "ok": true|false}
    GET  /counts?recipe=<id>   -> {"recipe": id, "counts": {"<hw>": {"ok": n, "fail": n}}}
    GET  /health               -> {"ok": true}

Privacy: only (recipe, hw, ok, day) rows are stored. No free text is ever
accepted into storage, and IP addresses live in memory only — they are used
for rate limiting and never written to disk.

Only ids listed in the ids file (written by directory/build.py) are accepted;
an unknown recipe or hardware id on /vote is a 404.

Rate limits (all 429):
  * 20 votes per IP per hour
  * 1 vote per IP per (recipe, hw) per UTC day
  * COUNTER_DAILY_MAX accepted votes per UTC day in total (default 3000)
  * 200 accepted votes per recipe per UTC day
  * at most 100000 tracked IPs; new IPs beyond that are rejected

Client IP: with COUNTER_TRUSTED_HOPS=0 (the default) X-Forwarded-For is
ignored completely and the socket address is used — a visitor cannot spoof
it. With N > 0 the Nth X-Forwarded-For entry counting from the RIGHT is used
(the one appended by our own proxy); if the header has fewer than N entries,
the socket address is used. Set to 1 when running behind one reverse proxy.

Env:
    COUNTER_DB            SQLite path (default ./counter.db)
    COUNTER_ORIGINS       comma-separated CORS allow-list
                          (default https://local.innstance.app,http://127.0.0.1:8848)
    COUNTER_TRUSTED_HOPS  trusted reverse-proxy hops (integer, default 0)
    COUNTER_DAILY_MAX     global accepted votes per UTC day (default 3000)
    COUNTER_IDS           ids file path (default ids.json next to server.py);
                          the server refuses to start if it is missing
    PORT                  listen port (default 3000), binds 0.0.0.0

Run locally:  python3 directory/counter/server.py
Tests:        python3 directory/counter/test_server.py
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import cast
from urllib.parse import parse_qs, urlparse

RECIPE_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,120}$")
HW_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
MAX_BODY = 512
HOURLY_MAX = 20
HOUR_SECS = 3600
RECIPE_DAILY_MAX = 200
MAX_TRACKED_IPS = 100000
DEFAULT_DAILY_MAX = 3000
DEFAULT_ORIGINS = "https://local.innstance.app,http://127.0.0.1:8848"
DEFAULT_IDS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ids.json")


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


class CounterServer(ThreadingHTTPServer):
    """Holds the DB connection and the in-memory rate-limit state."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, db_path=None, origins=None, ids_path=None,
                 trusted_hops=None, daily_max=None):
        # Known ids first: a missing/bad ids file must refuse startup before
        # any socket is bound.
        if ids_path is None:
            ids_path = os.environ.get("COUNTER_IDS", DEFAULT_IDS_PATH)
        self.ids_path = ids_path
        self.recipe_ids, self.hw_ids = load_ids(ids_path)

        if trusted_hops is None:
            trusted_hops = int(os.environ.get("COUNTER_TRUSTED_HOPS", "0"))
        self.trusted_hops = max(0, int(trusted_hops))
        if daily_max is None:
            daily_max = int(os.environ.get("COUNTER_DAILY_MAX", str(DEFAULT_DAILY_MAX)))
        self.daily_max = int(daily_max)
        self.recipe_daily_max = RECIPE_DAILY_MAX
        self.max_tracked_ips = MAX_TRACKED_IPS

        self.db_path = db_path or os.environ.get("COUNTER_DB", "./counter.db")
        if origins is None:
            origins = os.environ.get("COUNTER_ORIGINS", DEFAULT_ORIGINS)
        self.origins = {o.strip() for o in origins.split(",") if o.strip()}
        self.db_lock = threading.Lock()
        self.db = sqlite3.connect(self.db_path, check_same_thread=False)
        with self.db_lock:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS votes ("
                "id INTEGER PRIMARY KEY, recipe TEXT NOT NULL, hw TEXT NOT NULL, "
                "ok INTEGER NOT NULL, day TEXT NOT NULL)"
            )
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS votes_recipe_hw ON votes (recipe, hw)"
            )
            self.db.execute(
                "CREATE INDEX IF NOT EXISTS votes_day ON votes (day)"
            )
            self.db.commit()
            # Global daily caps are counted in memory, initialised from the DB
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
        # Rate-limit state: memory only, never persisted.
        self.rate_lock = threading.Lock()
        self.hour_hits: dict[str, deque] = {}   # ip -> accepted-vote timestamps
        self.day_seen: set = set()              # (ip, recipe, hw, day)
        self.day_seen_day = utc_day()
        super().__init__(addr, CounterHandler)

    def client_ip(self, handler) -> str:
        socket_ip = handler.client_address[0]
        if self.trusted_hops <= 0:
            # No trusted proxy: the header is attacker-controlled, ignore it.
            return socket_ip
        xff = handler.headers.get("X-Forwarded-For")
        if not xff:
            return socket_ip
        parts = [p.strip() for p in xff.split(",")]
        if len(parts) < self.trusted_hops:
            return socket_ip
        # The Nth entry from the right is the one our own proxy appended.
        return parts[-self.trusted_hops] or socket_ip

    def rate_check(self, ip: str, recipe: str, hw: str) -> bool:
        """True when the vote is allowed. Prunes stale state as it goes."""
        now = time.time()
        day = utc_day()
        with self.rate_lock:
            if day != self.day_seen_day:
                self.day_seen.clear()
                self.day_seen_day = day
            if day != self.day_counts_day:
                self.day_total = 0
                self.day_recipe = {}
                self.day_counts_day = day
            hits = self.hour_hits.get(ip)
            if hits is not None:
                while hits and now - hits[0] > HOUR_SECS:
                    hits.popleft()
                if not hits:
                    # Empty deque: drop the entry so spoofed or churned IPs
                    # cannot grow memory without bound.
                    del self.hour_hits[ip]
                    hits = None
                elif len(hits) >= HOURLY_MAX:
                    return False
            if (ip, recipe, hw, day) in self.day_seen:
                return False
            if self.day_total >= self.daily_max:
                return False
            if self.day_recipe.get(recipe, 0) >= self.recipe_daily_max:
                return False
            if hits is None:
                if len(self.hour_hits) >= self.max_tracked_ips:
                    return False
                hits = self.hour_hits[ip] = deque()
            hits.append(now)
            self.day_seen.add((ip, recipe, hw, day))
            self.day_total += 1
            self.day_recipe[recipe] = self.day_recipe.get(recipe, 0) + 1
            return True

    def record_vote(self, recipe: str, hw: str, ok: bool) -> None:
        with self.db_lock:
            self.db.execute(
                "INSERT INTO votes (recipe, hw, ok, day) VALUES (?, ?, ?, ?)",
                (recipe, hw, 1 if ok else 0, utc_day()),
            )
            self.db.commit()

    def counts(self, recipe: str) -> dict:
        with self.db_lock:
            rows = self.db.execute(
                "SELECT hw, SUM(ok), SUM(1 - ok) FROM votes "
                "WHERE recipe = ? GROUP BY hw",
                (recipe,),
            ).fetchall()
        return {hw: {"ok": int(ok), "fail": int(fail)} for hw, ok, fail in rows}

    def server_close(self):
        try:
            with self.db_lock:
                self.db.close()
        finally:
            super().server_close()


class CounterHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "localhost-counter/1.0"

    # Quiet by default; the maintainer can front this with a proxy log.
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

    def _send(self, code: int, obj, extra=None, close=False):
        body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if close:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        # Preflight (and bare OPTIONS): 204, CORS headers only for allowed origins.
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            self._send(200, {"ok": True})
        elif u.path == "/counts":
            q = parse_qs(u.query)
            recipe = (q.get("recipe") or [""])[0]
            if not RECIPE_RE.match(recipe):
                self._send(400, {"error": "invalid recipe id"})
                return
            self._send(200, {"recipe": recipe, "counts": self.srv.counts(recipe)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/vote":
            self._send(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, {"error": "bad Content-Length"})
            return
        if length > MAX_BODY:
            # Do not read the oversize body; close the connection instead.
            self._send(413, {"error": "body too large"}, close=True)
            return
        raw = self.rfile.read(length) if length > 0 else b""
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
        ip = self.srv.client_ip(self)
        if not self.srv.rate_check(ip, recipe, hw):
            self._send(429, {"error": "rate limited"})
            return
        # Only these four fields are stored; any extra keys are discarded.
        self.srv.record_vote(recipe, hw, ok)
        self._send(200, {"ok": True})


def main() -> int:
    port = int(os.environ.get("PORT", "3000"))
    try:
        srv = CounterServer(("0.0.0.0", port))
    except (FileNotFoundError, ValueError) as exc:
        print(f"counter: refusing to start: {exc}", file=sys.stderr, flush=True)
        return 1
    print(f"counter listening on 0.0.0.0:{port}  db={srv.db_path}  "
          f"origins={sorted(srv.origins)}  trusted_hops={srv.trusted_hops}  "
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