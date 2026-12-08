#!/usr/bin/env python3
"""Tests for the "worked on my machine" counter (stdlib unittest + urllib).

Each test gets a fresh server on a random port with a temp SQLite DB, so
rate-limit state never leaks between tests.

Run: python3 directory/counter/test_server.py
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server import CounterServer  # noqa: E402

ALLOWED = "https://local.innstance.app"
ALLOWED_2 = "http://127.0.0.1:8848"
RECIPE = "qwen3-8b-q4-llama-cpp-spark"
HW = "dgx-spark"


class CounterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = os.path.join(self.tmp.name, "counter.db")
        self.srv = CounterServer(("127.0.0.1", 0), db_path=db,
                                 origins=ALLOWED + "," + ALLOWED_2)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop)

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(timeout=5)

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def request(self, method, path, body=None, headers=None, raw=None):
        """Return (status, parsed_json_or_None, headers). Never raises on 4xx/5xx."""
        data = raw if raw is not None else (
            json.dumps(body).encode("utf-8") if body is not None else None)
        req = urllib.request.Request(self.url(path), data=data, method=method)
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

    def vote(self, recipe=RECIPE, hw=HW, ok=True, headers=None):
        return self.request("POST", "/vote",
                            {"recipe": recipe, "hw": hw, "ok": ok}, headers)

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
        self.assertEqual(body["counts"], {})

    def test_extra_keys_not_stored(self):
        status, _, _ = self.request(
            "POST", "/vote",
            {"recipe": RECIPE, "hw": HW, "ok": True, "comment": "free text"})
        self.assertEqual(status, 200)
        with open(self.srv.db_path, "rb") as fh:
            blob = fh.read()
        self.assertNotIn(b"free text", blob)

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
        self.assertEqual(body["counts"][HW], {"ok": 1, "fail": 0})

    def test_hourly_cap_20_per_ip(self):
        for i in range(20):
            status, _, _ = self.vote(hw=f"hw-{i:02d}")
            self.assertEqual(status, 200, f"vote {i + 1} should pass")
        status, _, _ = self.vote(hw="hw-20")
        self.assertEqual(status, 429)

    def test_xff_first_address_is_the_ip(self):
        # Same socket, different forwarded clients: each gets its own quota.
        status, _, _ = self.vote(headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"})
        self.assertEqual(status, 200)
        status, _, _ = self.vote(headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"})
        self.assertEqual(status, 429)
        status, _, _ = self.vote(headers={"X-Forwarded-For": "203.0.113.8"})
        self.assertEqual(status, 200)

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