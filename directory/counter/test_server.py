#!/usr/bin/env python3
"""Tests for the "worked on my machine" counter (stdlib unittest + urllib).

Each test gets a fresh server on a random port with a temp SQLite DB and a
temp ids file, so rate-limit state never leaks between tests.

Run: python3 directory/counter/test_server.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server import CounterServer, HOUR_SECS, utc_day  # noqa: E402

ALLOWED = "https://local.innstance.app"
ALLOWED_2 = "http://127.0.0.1:8848"
RECIPE = "qwen3-8b-q4-llama-cpp-spark"
HW = "dgx-spark"
HERE = os.path.dirname(os.path.abspath(__file__))


class CounterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = os.path.join(self.tmp.name, "counter.db")
        # Known-ids allow-list for the tests: the real recipe/hw ids used
        # below, plus the synthetic hw-00..hw-20 lanes the hourly-cap test
        # needs, plus demo-recipe/gpu-24gb for the spoofing tests.
        self.ids_path = os.path.join(self.tmp.name, "ids.json")
        ids = {
            "recipes": [RECIPE, "demo-recipe"],
            "hardware": [HW, "gpu-24gb"] + [f"hw-{i:02d}" for i in range(21)],
        }
        with open(self.ids_path, "w", encoding="utf-8") as fh:
            json.dump(ids, fh)
        self.srv = self.start_server(db_path=self.db)

    def start_server(self, db_path=None, **kw):
        srv = CounterServer(("127.0.0.1", 0),
                            db_path=db_path or self.db,
                            origins=ALLOWED + "," + ALLOWED_2,
                            ids_path=self.ids_path, **kw)
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()

        def stop():
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=5)

        self.addCleanup(stop)
        return srv

    def url(self, path, srv=None):
        port = (srv or self.srv).server_address[1]
        return f"http://127.0.0.1:{port}{path}"

    def request(self, method, path, body=None, headers=None, raw=None, srv=None):
        """Return (status, parsed_json_or_None, headers). Never raises on 4xx/5xx."""
        data = raw if raw is not None else (
            json.dumps(body).encode("utf-8") if body is not None else None)
        req = urllib.request.Request(self.url(path, srv), data=data, method=method)
        if data is not None and raw is None:
            req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            resp = urllib.request.urlopen(req, timeout=10)
        except urllib.error.HTTPError as e:
            resp = e
        with resp:
            payload = resp.read()
            try:
                parsed = json.loads(payload) if payload else None
            except ValueError:
                parsed = None
            return resp.status, parsed, resp.headers

    def vote(self, recipe=RECIPE, hw=HW, ok=True, headers=None, srv=None):
        return self.request("POST", "/vote",
                            {"recipe": recipe, "hw": hw, "ok": ok}, headers,
                            srv=srv)

    # ------------------------------------------------------------- happy path
    def test_health(self):
        status, body, _ = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"ok": True})

    def test_valid_vote_then_counts(self):
        status, body, _ = self.vote(ok=True)
        self.assertEqual(status, 200)
        self.assertEqual(body, {"ok": True})
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(status, 200)
        self.assertEqual(body, {"recipe": RECIPE,
                                "counts": {HW: {"ok": 1, "fail": 0}}})
        # A fail vote on different hardware lands in its own lane.
        status, _, _ = self.vote(hw="gpu-24gb", ok=False)
        self.assertEqual(status, 200)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertIsNotNone(body)
        self.assertEqual(body["counts"], {HW: {"ok": 1, "fail": 0},
                                          "gpu-24gb": {"ok": 0, "fail": 1}})

    def test_counts_empty_recipe(self):
        status, body, _ = self.request("GET", "/counts?recipe=no-votes-here")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"recipe": "no-votes-here", "counts": {}})

    # ------------------------------------------------------------- validation
    def test_bad_recipe_id_400(self):
        for bad in ("Bad-ID", "x", "-leading", "a" * 122, "has space", "../etc"):
            status, _, _ = self.vote(recipe=bad)
            self.assertEqual(status, 400, f"recipe {bad!r} should be 400")

    def test_bad_hw_id_400(self):
        for bad in ("DGX", "x", "a" * 42, "under_score", "has space"):
            status, _, _ = self.vote(hw=bad)
            self.assertEqual(status, 400, f"hw {bad!r} should be 400")

    def test_ok_must_be_boolean(self):
        for bad in (1, 0, "true", None, [], {}):
            status, _, _ = self.request(
                "POST", "/vote", {"recipe": RECIPE, "hw": HW, "ok": bad})
            self.assertEqual(status, 400, f"ok={bad!r} should be 400")

    def test_malformed_json_400(self):
        status, _, _ = self.request("POST", "/vote", raw=b"{not json")
        self.assertEqual(status, 400)
        status, _, _ = self.request("POST", "/vote", raw=b"[1,2,3]")
        self.assertEqual(status, 400)

    def test_oversize_body_413(self):
        big = {"recipe": RECIPE, "hw": HW, "ok": True, "pad": "x" * 600}
        raw = json.dumps(big).encode("utf-8")
        self.assertGreater(len(raw), 512)
        status, _, _ = self.request("POST", "/vote", raw=raw)
        self.assertEqual(status, 413)
        # Nothing was stored.
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertIsNotNone(body)
        assert body is not None
        self.assertEqual(body["counts"], {})

    def test_extra_keys_not_stored(self):
        status, _, _ = self.request(
            "POST", "/vote",
            {"recipe": RECIPE, "hw": HW, "ok": True, "comment": "free text"})
        self.assertEqual(status, 200)
        with open(self.srv.db_path, "rb") as fh:
            blob = fh.read()
        self.assertNotIn(b"free text", blob)

    # ------------------------------------------------------------ known ids
    def test_unknown_recipe_id_404(self):
        status, body, _ = self.vote(recipe="not-in-the-directory")
        self.assertEqual(status, 404)
        self.assertEqual(body, {"error": "unknown recipe or hardware id"})
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertIsNotNone(body)
        assert body is not None
        self.assertEqual(body["counts"], {})

    def test_unknown_hw_id_404(self):
        status, _, _ = self.vote(hw="not-in-the-directory")
        self.assertEqual(status, 404)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertIsNotNone(body)
        assert body is not None
        self.assertEqual(body["counts"], {})

    def test_missing_ids_file_refuses_start(self):
        missing = os.path.join(self.tmp.name, "no-such-ids.json")
        with self.assertRaises(FileNotFoundError):
            CounterServer(("127.0.0.1", 0), db_path=self.db, ids_path=missing)
        # And the real entry point exits non-zero with a clear message.
        env = dict(os.environ, COUNTER_IDS=missing, COUNTER_DB=self.db,
                   PORT="38971")
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "server.py")],
            env=env, capture_output=True, text=True, timeout=15)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("ids", proc.stderr.lower())
        self.assertIn("refusing to start", proc.stderr)

    def test_malformed_ids_file_refuses_start(self):
        bad = os.path.join(self.tmp.name, "bad-ids.json")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write('{"recipes": "not-a-list"}')
        with self.assertRaises(ValueError):
            CounterServer(("127.0.0.1", 0), db_path=self.db, ids_path=bad)

    # ------------------------------------------------------------ rate limits
    def test_same_recipe_hw_twice_a_day_429(self):
        status, _, _ = self.vote()
        self.assertEqual(status, 200)
        status, _, _ = self.vote()
        self.assertEqual(status, 429)
        # Opposite verdict on the same pair is still one vote per day.
        status, _, _ = self.vote(ok=False)
        self.assertEqual(status, 429)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertIsNotNone(body)
        assert body is not None
        self.assertEqual(body["counts"][HW], {"ok": 1, "fail": 0})

    def test_hourly_cap_20_per_ip(self):
        for i in range(20):
            status, _, _ = self.vote(hw=f"hw-{i:02d}")
            self.assertEqual(status, 200, f"vote {i + 1} should pass")
        status, _, _ = self.vote(hw="hw-20")
        self.assertEqual(status, 429)

    def test_xff_ignored_when_hops_zero(self):
        # Default hops=0: the socket address is the client, so changing the
        # (attacker-controlled) X-Forwarded-For header grants no new quota.
        status, _, _ = self.vote(headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"})
        self.assertEqual(status, 200)
        status, _, _ = self.vote(headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"})
        self.assertEqual(status, 429)
        status, _, _ = self.vote(headers={"X-Forwarded-For": "203.0.113.8"})
        self.assertEqual(status, 429)

    def test_spoofed_xff_cannot_bypass_limits(self):
        # The reviewer's attack: 20 different spoofed X-Forwarded-For headers
        # for the same recipe+hw must yield exactly 1 accepted vote.
        status, _, _ = self.vote()
        self.assertEqual(status, 200)
        statuses = [
            self.vote(headers={"X-Forwarded-For": f"10.9.{i // 250}.{i % 250}"})[0]
            for i in range(20)
        ]
        self.assertEqual(statuses.count(200), 0)
        self.assertTrue(all(s == 429 for s in statuses))
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertIsNotNone(body)
        assert body is not None
        self.assertEqual(body["counts"][HW], {"ok": 1, "fail": 0})

    def test_hops1_picks_rightmost_entry(self):
        srv = self.start_server(trusted_hops=1)
        # Right-most entry is the client; the left entries are untrusted.
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.7"})
        self.assertEqual(status, 200)
        # Different spoofed left entry, same right-most client: still limited.
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.7"})
        self.assertEqual(status, 429)
        # Different right-most client (left entry reuses a seen ip): new quota.
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "203.0.113.7, 203.0.113.8"})
        self.assertEqual(status, 200)
        # Single-entry header with hops=1: that entry is the right-most one.
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "203.0.113.8"})
        self.assertEqual(status, 429)

    def test_hops2_short_header_falls_back_to_socket(self):
        srv = self.start_server(trusted_hops=2)
        # Fewer entries than hops: socket address is used, header ignored.
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "203.0.113.7"})
        self.assertEqual(status, 200)
        status, _, _ = self.vote(srv=srv)  # no header, same socket
        self.assertEqual(status, 429)
        # With 3 entries and hops=2 the middle (2nd from right) is the client.
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "a, 203.0.113.50, b"})
        self.assertEqual(status, 200)
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "c, 203.0.113.50, d"})
        self.assertEqual(status, 429)

    def test_recipe_daily_cap_429(self):
        # 200 distinct clients (right-most XFF entries, hops=1) vote for the
        # same recipe: all pass; the 201st distinct client is capped.
        srv = self.start_server(trusted_hops=1)
        for i in range(200):
            xff = f"10.0.0.1, 10.7.{i // 250}.{i % 250}"
            status, _, _ = self.vote(srv=srv, headers={"X-Forwarded-For": xff})
            self.assertEqual(status, 200, f"vote {i + 1} should pass")
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "10.0.0.1, 10.7.1.0"})
        self.assertEqual(status, 429)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE, srv=srv)
        self.assertIsNotNone(body)
        assert body is not None
        self.assertEqual(body["counts"][HW]["ok"], 200)

    def test_global_daily_cap_429(self):
        srv = self.start_server(trusted_hops=1, daily_max=2)
        for i in range(2):
            status, _, _ = self.vote(srv=srv,
                                     headers={"X-Forwarded-For": f"10.8.0.{i}"})
            self.assertEqual(status, 200)
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "10.8.0.99"})
        self.assertEqual(status, 429)

    def test_daily_counters_initialised_from_db(self):
        status, _, _ = self.vote()
        self.assertEqual(status, 200)
        # A restart mid-day keeps the day's budget: cap of 1 is already spent.
        srv = self.start_server(db_path=self.db, trusted_hops=1, daily_max=1)
        self.assertEqual(srv.day_total, 1)
        self.assertEqual(srv.day_recipe.get(RECIPE), 1)
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "10.8.0.77"})
        self.assertEqual(status, 429)

    # ---------------------------------------------------------------- memory
    def test_empty_hour_hits_entry_deleted(self):
        ip = "203.0.113.200"
        self.srv.hour_hits[ip] = deque([time.time() - HOUR_SECS - 1])
        self.srv.day_seen.add((ip, RECIPE, HW, utc_day()))
        # Rejected vote (already seen today): the stale deque is pruned and
        # the empty entry must be deleted, not kept.
        self.assertFalse(self.srv.rate_check(ip, RECIPE, HW))
        self.assertNotIn(ip, self.srv.hour_hits)

    def test_tracked_ip_hard_cap(self):
        srv = self.start_server(trusted_hops=1)
        srv.max_tracked_ips = 2
        for i in range(2):
            status, _, _ = self.vote(srv=srv,
                                     headers={"X-Forwarded-For": f"10.9.0.{i}"})
            self.assertEqual(status, 200)
        status, _, _ = self.vote(srv=srv,
                                 headers={"X-Forwarded-For": "10.9.0.99"})
        self.assertEqual(status, 429)

    def test_ips_never_written_to_disk(self):
        self.vote(headers={"X-Forwarded-For": "203.0.113.99"})
        with open(self.srv.db_path, "rb") as fh:
            blob = fh.read()
        self.assertNotIn(b"203.0.113.99", blob)
        self.assertNotIn(b"127.0.0.1", blob)

    # ------------------------------------------------------------------- CORS
    def test_cors_allowed_origin(self):
        for origin in (ALLOWED, ALLOWED_2):
            status, _, hdrs = self.request("GET", "/health",
                                           headers={"Origin": origin})
            self.assertEqual(status, 200)
            self.assertEqual(hdrs.get("Access-Control-Allow-Origin"), origin)

    def test_cors_other_origin_gets_no_header(self):
        status, _, hdrs = self.request("GET", "/health",
                                       headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 200)
        self.assertIsNone(hdrs.get("Access-Control-Allow-Origin"))
        status, _, hdrs = self.vote(headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 200)
        self.assertIsNone(hdrs.get("Access-Control-Allow-Origin"))

    def test_options_preflight(self):
        status, _, hdrs = self.request(
            "OPTIONS", "/vote",
            headers={"Origin": ALLOWED,
                     "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "Content-Type"})
        self.assertIn(status, (200, 204))
        self.assertEqual(hdrs.get("Access-Control-Allow-Origin"), ALLOWED)
        self.assertIn("POST", hdrs.get("Access-Control-Allow-Methods", ""))
        self.assertIn("Content-Type", hdrs.get("Access-Control-Allow-Headers", ""))
        # Disallowed origin: preflight answers but grants nothing.
        status, _, hdrs = self.request(
            "OPTIONS", "/vote", headers={"Origin": "https://evil.example"})
        self.assertIn(status, (200, 204))
        self.assertIsNone(hdrs.get("Access-Control-Allow-Origin"))


if __name__ == "__main__":
    unittest.main(verbosity=2)