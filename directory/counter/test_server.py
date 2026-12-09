#!/usr/bin/env python3
"""Tests for the "worked on my machine" counter (stdlib unittest + urllib,
plus raw-socket keep-alive tests for request framing).

Each test gets a fresh server on a random port with a temp SQLite DB and a
temp ids file, plus a FAKE OAuth provider on another port. The provider URLs
are pointed at the fake through the MS_CN_*_URL / MS_AI_*_URL / GH_*_URL test
hooks, so no test ever touches modelscope.cn, modelscope.ai or github.com.

Run: python3 directory/counter/test_server.py
"""
import contextlib
import io
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server import (  # noqa: E402
    CounterServer, make_vote_token, verify_vote_token, voter_id, utc_day,
)

ALLOWED = "https://local.innstance.app"
ALLOWED_2 = "http://127.0.0.1:8848"
RECIPE = "qwen3-8b-q4-llama-cpp-spark"
HW = "dgx-spark"
HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "test-" + "signing-key-" + "0123456789abcdef"   # 33 chars, >= 32
MS_ID, MS_SECRET = "***", "ms-cn-test-secret"
MS_AI_ID, MS_AI_SECRET = "***", "ms-ai-test-secret"
GH_ID, GH_SECRET = "***", "gh-test-secret"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Surface 302s as HTTPError so tests can read the Location header."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


# --------------------------------------------------------------- fake OAuth
class FakeOAuthHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path == "/authorize":
            self.server.last_authorize = {k: v[0] for k, v in q.items()}
            for req in ("client_id", "redirect_uri", "state", "response_type"):
                if req not in q:
                    self._json(400, {"error": "missing " + req})
                    return
            # "user" is a test-only knob choosing which account logs in.
            user = q.get("user", ["ms-alice"])[0]
            code = "code-" + secrets.token_hex(6)
            self.server.codes[code] = user
            self._redirect(q["redirect_uri"][0] + "?code=" + code
                           + "&state=" + q["state"][0])
        elif u.path == "/userinfo":
            auth = self.headers.get("Authorization") or ""
            tok = auth[7:] if auth.lower().startswith("bearer ") else ""
            user = self.server.tokens.get(tok)
            if user is None:
                self._json(401, {"error": "bad token"})
                return
            # Deliberately carries identity fields the counter must NOT store.
            self._json(200, {
                "sub": user,
                "id": self.server.uid(user),
                "preferred_username": "name-" + user,
                "email": user + "@example.test",
                "login": "name-" + user,
            })
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path != "/token":
            self._json(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
        self.server.last_token_form = {k: v[0] for k, v in form.items()}
        code = (form.get("code") or [""])[0]
        user = self.server.codes.pop(code, None)   # codes are one-time too
        secret = (form.get("client_secret") or [""])[0]
        if user is None or secret not in self.server.client_secrets:
            self._json(400, {"error": "invalid_grant"})
            return
        tok = "at-" + secrets.token_hex(8)
        self.server.tokens[tok] = user
        self._json(200, {"access_token": tok, "token_type": "bearer"})


class FakeOAuth(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, client_secrets):
        self.codes = {}
        self.tokens = {}
        self.user_ids = {}
        self.client_secrets = set(client_secrets)
        self.last_authorize = None
        self.last_token_form = None
        super().__init__(("127.0.0.1", 0), FakeOAuthHandler)

    def uid(self, user):
        if user not in self.user_ids:
            self.user_ids[user] = 1000 + len(self.user_ids)
        return self.user_ids[user]

    def base(self):
        return f"http://127.0.0.1:{self.server_address[1]}"


class CounterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = os.path.join(self.tmp.name, "counter.db")
        self.ids_path = os.path.join(self.tmp.name, "ids.json")
        ids = {
            "recipes": [RECIPE, "demo-recipe"],
            "hardware": [HW, "gpu-24gb"] + [f"hw-{i:02d}" for i in range(21)],
        }
        with open(self.ids_path, "w", encoding="utf-8") as fh:
            json.dump(ids, fh)

        self.fake = FakeOAuth([MS_SECRET, MS_AI_SECRET, GH_SECRET])
        thread = threading.Thread(target=self.fake.serve_forever, daemon=True)
        thread.start()

        def stop_fake():
            self.fake.shutdown()
            self.fake.server_close()
            thread.join(timeout=5)

        self.addCleanup(stop_fake)

        # modelscope-cn enabled, pointed at the fake; modelscope-ai and
        # GitHub disabled unless a test opts in. No real provider is ever
        # contacted.
        env = {
            "MS_CN_CLIENT_ID": MS_ID,
            "MS_CN_CLIENT_SECRET": MS_SECRET,
            "MS_CN_AUTHORIZE_URL": self.fake.base() + "/authorize",
            "MS_CN_TOKEN_URL": self.fake.base() + "/token",
            "MS_CN_USERINFO_URL": self.fake.base() + "/userinfo",
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        for k in ("GH_CLIENT_ID", "GH_CLIENT_SECRET", "GH_AUTHORIZE_URL",
                  "GH_TOKEN_URL", "GH_USERINFO_URL",
                  "MS_AI_CLIENT_ID", "MS_AI_CLIENT_SECRET",
                  "MS_AI_AUTHORIZE_URL", "MS_AI_TOKEN_URL", "MS_AI_USERINFO_URL",
                  "MS_CLIENT_ID", "MS_CLIENT_SECRET",
                  "MS_AUTHORIZE_URL", "MS_TOKEN_URL", "MS_USERINFO_URL",
                  "COUNTER_PUBLIC_URL", "COUNTER_SIGNING_KEY"):
            os.environ.pop(k, None)

        self.srv = self.start_server()
        self.tok, _, _ = self.full_login()

    def enable_modelscope_ai(self):
        patcher = mock.patch.dict(os.environ, {
            "MS_AI_CLIENT_ID": MS_AI_ID,
            "MS_AI_CLIENT_SECRET": MS_AI_SECRET,
            "MS_AI_AUTHORIZE_URL": self.fake.base() + "/authorize",
            "MS_AI_TOKEN_URL": self.fake.base() + "/token",
            "MS_AI_USERINFO_URL": self.fake.base() + "/userinfo",
        })
        patcher.start()
        self.addCleanup(patcher.stop)

    def enable_github(self):
        patcher = mock.patch.dict(os.environ, {
            "GH_CLIENT_ID": GH_ID,
            "GH_CLIENT_SECRET": GH_SECRET,
            "GH_AUTHORIZE_URL": self.fake.base() + "/authorize",
            "GH_TOKEN_URL": self.fake.base() + "/token",
            "GH_USERINFO_URL": self.fake.base() + "/userinfo",
        })
        patcher.start()
        self.addCleanup(patcher.stop)

    def start_server(self, db_path=None, **kw):
        kw.setdefault("signing_key", KEY)
        srv = CounterServer(("127.0.0.1", 0),
                            db_path=db_path or self.db,
                            origins=ALLOWED + "," + ALLOWED_2,
                            ids_path=self.ids_path, **kw)
        # The public URL must carry the real bound port for redirect_uri.
        srv.public_url = f"http://127.0.0.1:{srv.server_address[1]}"
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()

        def stop():
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=5)

        self.addCleanup(stop)
        return srv

    def url(self, path, srv=None):
        if path.startswith("http://") or path.startswith("https://"):
            return path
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
            resp = OPENER.open(req, timeout=10)
        except urllib.error.HTTPError as e:
            resp = e
        with resp:
            payload = resp.read()
            try:
                parsed = json.loads(payload) if payload else None
            except ValueError:
                parsed = None
            return resp.status, parsed, resp.headers

    def vote(self, recipe=RECIPE, hw=HW, ok=True, token=None, headers=None, srv=None):
        h = dict(headers or {})
        if token:
            h["Authorization"] = "Bearer " + token
        return self.request("POST", "/vote",
                            {"recipe": recipe, "hw": hw, "ok": ok}, h, srv=srv)

    def login(self, provider="modelscope-cn", ret=None, srv=None):
        if ret is None:
            ret = ALLOWED + "/#/recipes/" + RECIPE
        return self.request(
            "GET", "/auth/login/" + provider + "?return="
            + urllib.parse.quote(ret, safe=""), srv=srv)

    def full_login(self, user="ms-alice", provider="modelscope-cn", ret=None, srv=None):
        """Drive login -> provider authorize -> callback; return (vt, final, cb)."""
        status, _, hdrs = self.login(provider, ret, srv)
        self.assertEqual(status, 302)
        loc = hdrs["Location"] + "&user=" + urllib.parse.quote(user)
        status, _, hdrs = self.request("GET", loc)
        self.assertEqual(status, 302)
        cb = hdrs["Location"]
        status, _, hdrs = self.request("GET", cb, srv=srv)
        self.assertEqual(status, 302)
        final = hdrs["Location"]
        vt = urllib.parse.parse_qs(urllib.parse.urlparse(final).query).get("vt", [""])[0]
        self.assertTrue(vt)
        return vt, final, cb

    def mint(self, uid, provider="modelscope-cn"):
        """A valid vote token without the OAuth dance (for cap tests)."""
        return make_vote_token(KEY.encode(), voter_id(KEY.encode(), provider, uid))

    def db_rows(self, srv=None):
        db = sqlite3.connect((srv or self.srv).db_path)
        try:
            return db.execute(
                "SELECT voter, recipe, hw, ok, day FROM votes").fetchall()
        finally:
            db.close()

    # ------------------------------------------------------------- happy path
    def test_health(self):
        status, body, _ = self.request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"ok": True})

    def test_valid_vote_then_counts(self):
        status, body, _ = self.vote(token=self.tok)
        self.assertEqual(status, 200)
        self.assertEqual(body, {"ok": True})
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(status, 200)
        self.assertEqual(body, {"recipe": RECIPE,
                                "counts": {HW: {"ok": 1, "fail": 0}}})
        # A fail vote on different hardware lands in its own lane.
        status, _, _ = self.vote(hw="gpu-24gb", ok=False, token=self.tok)
        self.assertEqual(status, 200)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"], {HW: {"ok": 1, "fail": 0},
                                          "gpu-24gb": {"ok": 0, "fail": 1}})

    def test_counts_empty_recipe(self):
        status, body, _ = self.request("GET", "/counts?recipe=no-votes-here")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"recipe": "no-votes-here", "counts": {}})

    # -------------------------------------------------------------- providers
    def test_providers_lists_only_enabled(self):
        status, body, _ = self.request("GET", "/auth/providers")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"providers": ["modelscope-cn"]})
        self.enable_modelscope_ai()
        self.enable_github()
        srv = self.start_server()
        status, body, _ = self.request("GET", "/auth/providers", srv=srv)
        self.assertEqual(body, {"providers": ["modelscope-cn", "modelscope-ai", "github"]})

    def test_providers_hide_disabled(self):
        self.enable_modelscope_ai()
        self.enable_github()
        srv = self.start_server()
        status, body, _ = self.request("GET", "/auth/providers", srv=srv)
        self.assertEqual(body, {"providers": ["modelscope-cn", "modelscope-ai", "github"]})
        # Disabling modelscope-ai hides it from /auth/providers and its login.
        with mock.patch.dict(os.environ, {"MS_AI_CLIENT_ID": "", "MS_AI_CLIENT_SECRET": ""}):
            srv2 = self.start_server()
        status, body, _ = self.request("GET", "/auth/providers", srv=srv2)
        self.assertEqual(body, {"providers": ["modelscope-cn", "github"]})
        status, _, _ = self.login(provider="modelscope-ai", srv=srv2)
        self.assertEqual(status, 404)

    def test_providers_empty_when_no_env(self):
        with mock.patch.dict(os.environ, {"MS_CN_CLIENT_ID": "", "MS_CN_CLIENT_SECRET": ""}):
            srv = self.start_server()
        status, body, _ = self.request("GET", "/auth/providers", srv=srv)
        self.assertEqual(body, {"providers": []})
        status, _, _ = self.login(srv=srv)
        self.assertEqual(status, 404)

    # ------------------------------------------------------------- login flow
    def test_login_redirect_params(self):
        status, _, hdrs = self.login()
        self.assertEqual(status, 302)
        loc = hdrs["Location"]
        self.assertTrue(loc.startswith(self.fake.base() + "/authorize?"))
        q = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
        self.assertEqual(q["client_id"], [MS_ID])
        self.assertEqual(q["response_type"], ["code"])
        self.assertEqual(q["scope"], ["openid profile"])
        self.assertEqual(q["redirect_uri"],
                         [self.srv.public_url + "/auth/callback/modelscope-cn"])
        self.assertTrue(q["state"][0])
        self.assertIn(q["state"][0], self.srv.states)

    def test_login_bad_return_400(self):
        bad = [
            "https://evil.example/#/recipes/" + RECIPE,
            ALLOWED + ".evil.example/x",          # origin-prefix confusion
            "javascript:alert(1)",
            "",                                    # missing return
        ]
        for ret in bad:
            path = "/auth/login/modelscope-cn"
            if ret:
                path += "?return=" + urllib.parse.quote(ret, safe="")
            status, _, _ = self.request("GET", path)
            self.assertEqual(status, 400, f"return {ret!r} should be 400")
        # The second allowed origin works, with its hash route.
        status, _, hdrs = self.login(ret=ALLOWED_2 + "/#/recipes/" + RECIPE)
        self.assertEqual(status, 302)

    def test_login_unknown_provider_404(self):
        status, _, _ = self.login(provider="nope")
        self.assertEqual(status, 404)
        # The pre-split "modelscope" name is gone.
        status, _, _ = self.login(provider="modelscope")
        self.assertEqual(status, 404)
        # GitHub and modelscope-ai are disabled in the default test env.
        status, _, _ = self.login(provider="github")
        self.assertEqual(status, 404)
        status, _, _ = self.login(provider="modelscope-ai")
        self.assertEqual(status, 404)

    def test_login_without_public_url_503(self):
        self.srv.public_url = ""
        status, _, _ = self.login()
        self.assertEqual(status, 503)

    def test_callback_unknown_state_400(self):
        status, body, _ = self.request(
            "GET", "/auth/callback/modelscope-cn?code=x&state=nope")
        self.assertEqual(status, 400)
        status, _, _ = self.request("GET", "/auth/callback/modelscope-cn?code=x")
        self.assertEqual(status, 400)

    def test_callback_reused_state_400(self):
        _, _, cb = self.full_login()
        status, _, _ = self.request("GET", cb)
        self.assertEqual(status, 400)

    def test_callback_missing_code_400(self):
        status, _, hdrs = self.login()
        state = urllib.parse.parse_qs(
            urllib.parse.urlparse(hdrs["Location"]).query)["state"][0]
        status, _, _ = self.request(
            "GET", "/auth/callback/modelscope-cn?state=" + state)
        self.assertEqual(status, 400)

    def test_callback_expired_state_400(self):
        status, _, hdrs = self.login()
        state = urllib.parse.parse_qs(
            urllib.parse.urlparse(hdrs["Location"]).query)["state"][0]
        self.srv.states[state]["exp"] = time.time() - 1
        status, _, _ = self.request(
            "GET", "/auth/callback/modelscope-cn?code=x&state=" + state)
        self.assertEqual(status, 400)
        self.assertNotIn(state, self.srv.states)

    def test_callback_state_provider_mismatch_400(self):
        self.enable_modelscope_ai()
        self.enable_github()
        srv = self.start_server()
        # A state created for modelscope-cn must not work on another
        # provider's callback — including the other ModelScope site.
        for wrong in ("modelscope-ai", "github"):
            status, _, hdrs = self.login(srv=srv)
            state = urllib.parse.parse_qs(
                urllib.parse.urlparse(hdrs["Location"]).query)["state"][0]
            status, body, _ = self.request(
                "GET", "/auth/callback/" + wrong + "?code=x&state=" + state, srv=srv)
            self.assertEqual(status, 400)
            self.assertEqual(body, {"error": "state provider mismatch"})

    def test_callback_issues_token_and_preserves_hash(self):
        ret = ALLOWED + "/?mode=pro#/recipes/" + RECIPE
        vt, final, _ = self.full_login(ret=ret)
        u = urllib.parse.urlparse(final)
        self.assertEqual(u.fragment, "/recipes/" + RECIPE)
        q = urllib.parse.parse_qs(u.query)
        self.assertEqual(q["mode"], ["pro"])
        self.assertEqual(q["vt"], [vt])
        self.assertLess(final.index("vt="), final.index("#"))
        # The token verifies and carries the HMAC of the provider account.
        want = voter_id(KEY.encode(), "modelscope-cn", "ms-alice")
        self.assertEqual(verify_vote_token(KEY.encode(), vt), want)
        # The token exchange sent the right form, server-side.
        form = self.fake.last_token_form
        self.assertEqual(form["grant_type"], "authorization_code")
        self.assertEqual(form["client_id"], MS_ID)
        self.assertEqual(form["client_secret"], MS_SECRET)
        self.assertEqual(form["redirect_uri"],
                         self.srv.public_url + "/auth/callback/modelscope-cn")

    def test_github_login_and_vote(self):
        self.enable_github()
        srv = self.start_server()
        vt, _, _ = self.full_login(user="gh-bob", provider="github", srv=srv)
        want = voter_id(KEY.encode(), "github", self.fake.uid("gh-bob"))
        self.assertEqual(verify_vote_token(KEY.encode(), vt), want)
        status, _, _ = self.vote(token=vt, srv=srv)
        self.assertEqual(status, 200)
        rows = self.db_rows(srv)
        self.assertEqual(rows[0][0], want)
        # Same account name on two providers = two different voters.
        vt2, _, _ = self.full_login(user="gh-bob", provider="modelscope-cn", srv=srv)
        self.assertNotEqual(verify_vote_token(KEY.encode(), vt2), want)

    def test_modelscope_ai_login_and_vote(self):
        self.enable_modelscope_ai()
        srv = self.start_server()
        vt, _, _ = self.full_login(user="ai-carol", provider="modelscope-ai", srv=srv)
        # ModelScope providers read the "sub" field (the username string).
        want = voter_id(KEY.encode(), "modelscope-ai", "ai-carol")
        self.assertEqual(verify_vote_token(KEY.encode(), vt), want)
        form = self.fake.last_token_form
        assert form is not None
        self.assertEqual(form["client_id"], MS_AI_ID)
        self.assertEqual(form["client_secret"], MS_AI_SECRET)
        self.assertEqual(form["redirect_uri"],
                         srv.public_url + "/auth/callback/modelscope-ai")
        self.assertEqual(self.vote(token=vt, srv=srv)[0], 200)
        # .cn and .ai are separate account systems: the same username on
        # both sites is two voters, one row each (accepted trade-off).
        vt2, _, _ = self.full_login(user="ai-carol", provider="modelscope-cn", srv=srv)
        self.assertNotEqual(verify_vote_token(KEY.encode(), vt2), want)
        self.assertEqual(self.vote(token=vt2, srv=srv)[0], 200)
        rows = self.db_rows(srv)
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0][0], rows[1][0])

    # ------------------------------------------------- legacy env fallback
    def test_legacy_ms_env_falls_back_to_cn(self):
        env = {"MS_CLIENT_ID": MS_ID, "MS_CLIENT_SECRET": MS_SECRET,
               "MS_CN_CLIENT_ID": "", "MS_CN_CLIENT_SECRET": ""}
        with mock.patch.dict(os.environ, env):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                srv = self.start_server()
        note = err.getvalue()
        self.assertIn("deprecation", note)
        self.assertIn("MS_CN_CLIENT_ID", note)
        self.assertEqual(len(note.strip().splitlines()), 1)
        status, body, _ = self.request("GET", "/auth/providers", srv=srv)
        self.assertEqual(body, {"providers": ["modelscope-cn"]})
        vt, _, _ = self.full_login(srv=srv)
        self.assertEqual(verify_vote_token(KEY.encode(), vt),
                         voter_id(KEY.encode(), "modelscope-cn", "ms-alice"))
        form = self.fake.last_token_form
        assert form is not None
        self.assertEqual(form["client_id"], MS_ID)
        self.assertEqual(self.vote(token=vt, srv=srv)[0], 200)

    def test_legacy_ms_env_ignored_when_cn_set(self):
        # MS_CN_* wins; the legacy secret is not even valid at the fake
        # provider, so a wrong fallback would fail the token exchange.
        env = {"MS_CLIENT_ID": "legacy-id", "MS_CLIENT_SECRET": "***",
               "MS_CN_CLIENT_ID": MS_ID, "MS_CN_CLIENT_SECRET": MS_SECRET}
        with mock.patch.dict(os.environ, env):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                srv = self.start_server()
        self.assertEqual(err.getvalue(), "")
        self.full_login(srv=srv)
        form = self.fake.last_token_form
        assert form is not None
        self.assertEqual(form["client_id"], MS_ID)

    # ------------------------------------------------------------- vote auth
    def test_vote_without_token_401(self):
        status, body, _ = self.vote()
        self.assertEqual(status, 401)
        status, _, _ = self.vote(headers={"Authorization": "Basic ***"})
        self.assertEqual(status, 401)
        status, _, _ = self.vote(headers={"Authorization": "Bearer"})
        self.assertEqual(status, 401)

    def test_tampered_token_401(self):
        payload, sig = self.tok.split(".")
        flipped = ("A" if payload[0] != "A" else "B") + payload[1:]
        for bad in (flipped + "." + sig,
                    payload + "." + ("A" if sig[0] != "A" else "B") + sig[1:],
                    make_vote_token(b"a-completely-different-key-0123456789",
                                    voter_id(KEY.encode(), "modelscope-cn", "ms-alice"))):
            status, _, _ = self.vote(token=bad)
            self.assertEqual(status, 401, f"token {bad[:20]!r}... should be 401")

    def test_expired_token_401(self):
        tok = make_vote_token(KEY.encode(),
                              voter_id(KEY.encode(), "modelscope-cn", "ms-alice"),
                              ttl=-10)
        status, _, _ = self.vote(token=tok)
        self.assertEqual(status, 401)

    def test_malformed_token_401(self):
        import base64
        good_payload = base64.urlsafe_b64encode(
            json.dumps({"v": "not-hex", "exp": int(time.time()) + 999}).encode()
        ).rstrip(b"=").decode()
        import hashlib
        import hmac as hmac_mod
        sig = base64.urlsafe_b64encode(hmac_mod.new(
            KEY.encode(), good_payload.encode(), hashlib.sha256).digest()
        ).rstrip(b"=").decode()
        for bad in ("garbage", "a.b.c", "", good_payload + "." + sig):
            status, _, _ = self.vote(token=bad)
            self.assertEqual(status, 401, f"token {bad[:20]!r} should be 401")

    # ------------------------------------------------- one account, one vote
    def test_same_account_twice_updates_row(self):
        status, _, _ = self.vote(ok=True, token=self.tok)
        self.assertEqual(status, 200)
        status, _, _ = self.vote(ok=False, token=self.tok)
        self.assertEqual(status, 200)
        rows = self.db_rows()
        self.assertEqual(len(rows), 1)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"][HW], {"ok": 0, "fail": 1})
        # ...and back again: still one row.
        status, _, _ = self.vote(ok=True, token=self.tok)
        self.assertEqual(status, 200)
        self.assertEqual(len(self.db_rows()), 1)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"][HW], {"ok": 1, "fail": 0})

    def test_two_accounts_two_rows(self):
        tok2, _, _ = self.full_login(user="ms-bob")
        self.assertEqual(self.vote(ok=True, token=self.tok)[0], 200)
        self.assertEqual(self.vote(ok=False, token=tok2)[0], 200)
        rows = self.db_rows()
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0][0], rows[1][0])
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"][HW], {"ok": 1, "fail": 1})

    def test_same_account_different_hw_two_rows(self):
        self.assertEqual(self.vote(hw=HW, token=self.tok)[0], 200)
        self.assertEqual(self.vote(hw="gpu-24gb", token=self.tok)[0], 200)
        self.assertEqual(len(self.db_rows()), 2)

    # ------------------------------------------------------------------- /me
    def test_me_shows_own_answer(self):
        status, body, _ = self.request(
            "GET", "/me?recipe=" + RECIPE,
            headers={"Authorization": "Bearer " + self.tok})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"voted": {}})
        self.vote(ok=True, token=self.tok)
        self.vote(hw="gpu-24gb", ok=False, token=self.tok)
        status, body, _ = self.request(
            "GET", "/me?recipe=" + RECIPE,
            headers={"Authorization": "Bearer " + self.tok})
        self.assertEqual(body, {"voted": {RECIPE + "|" + HW: True,
                                          RECIPE + "|gpu-24gb": False}})
        self.vote(ok=False, token=self.tok)
        status, body, _ = self.request(
            "GET", "/me?recipe=" + RECIPE,
            headers={"Authorization": "Bearer " + self.tok})
        self.assertEqual(body["voted"][RECIPE + "|" + HW], False)

    def test_me_requires_token_and_recipe(self):
        status, _, _ = self.request("GET", "/me?recipe=" + RECIPE)
        self.assertEqual(status, 401)
        status, _, _ = self.request(
            "GET", "/me?recipe=Bad-ID",
            headers={"Authorization": "Bearer " + self.tok})
        self.assertEqual(status, 400)
        status, _, _ = self.request(
            "GET", "/me", headers={"Authorization": "Bearer " + self.tok})
        self.assertEqual(status, 400)

    # ------------------------------------------------------------- validation
    def test_bad_recipe_id_400(self):
        for bad in ("Bad-ID", "x", "-leading", "a" * 122, "has space", "../etc"):
            status, _, _ = self.vote(recipe=bad, token=self.tok)
            self.assertEqual(status, 400, f"recipe {bad!r} should be 400")

    def test_bad_hw_id_400(self):
        for bad in ("DGX", "x", "a" * 42, "under_score", "has space"):
            status, _, _ = self.vote(hw=bad, token=self.tok)
            self.assertEqual(status, 400, f"hw {bad!r} should be 400")

    def test_ok_must_be_boolean(self):
        for bad in (1, 0, "true", None, [], {}):
            status, _, _ = self.request(
                "POST", "/vote", {"recipe": RECIPE, "hw": HW, "ok": bad},
                {"Authorization": "Bearer " + self.tok})
            self.assertEqual(status, 400, f"ok={bad!r} should be 400")

    def test_malformed_json_400(self):
        h = {"Authorization": "Bearer " + self.tok}
        status, _, _ = self.request("POST", "/vote", raw=b"{not json", headers=h)
        self.assertEqual(status, 400)
        status, _, _ = self.request("POST", "/vote", raw=b"[1,2,3]", headers=h)
        self.assertEqual(status, 400)

    def test_oversize_body_413(self):
        big = {"recipe": RECIPE, "hw": HW, "ok": True, "pad": "x" * 600}
        raw = json.dumps(big).encode("utf-8")
        self.assertGreater(len(raw), 512)
        status, _, _ = self.request("POST", "/vote", raw=raw,
                                    headers={"Authorization": "Bearer " + self.tok})
        self.assertEqual(status, 413)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"], {})

    def test_extra_keys_not_stored(self):
        status, _, _ = self.request(
            "POST", "/vote",
            {"recipe": RECIPE, "hw": HW, "ok": True, "comment": "free text"},
            {"Authorization": "Bearer " + self.tok})
        self.assertEqual(status, 200)
        with open(self.srv.db_path, "rb") as fh:
            blob = fh.read()
        self.assertNotIn(b"free text", blob)

    # ------------------------------------------------------------ known ids
    def test_unknown_recipe_id_404(self):
        status, body, _ = self.vote(recipe="not-in-the-directory", token=self.tok)
        self.assertEqual(status, 404)
        self.assertEqual(body, {"error": "unknown recipe or hardware id"})
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"], {})

    def test_unknown_hw_id_404(self):
        status, _, _ = self.vote(hw="not-in-the-directory", token=self.tok)
        self.assertEqual(status, 404)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"], {})

    def test_missing_ids_file_refuses_start(self):
        missing = os.path.join(self.tmp.name, "no-such-ids.json")
        with self.assertRaises(FileNotFoundError):
            CounterServer(("127.0.0.1", 0), db_path=self.db, ids_path=missing,
                          signing_key=KEY)
        env = dict(os.environ, COUNTER_IDS=missing, COUNTER_DB=self.db,
                   PORT="38971")
        env["COUNTER_SIGNING_KEY"] = KEY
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
            CounterServer(("127.0.0.1", 0), db_path=self.db, ids_path=bad,
                          signing_key=KEY)

    # ---------------------------------------------------------- signing key
    def test_missing_signing_key_refuses_start(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("COUNTER_SIGNING_KEY", None)
            with self.assertRaises(ValueError):
                CounterServer(("127.0.0.1", 0), db_path=self.db,
                              ids_path=self.ids_path, signing_key=None)
        env = dict(os.environ, COUNTER_IDS=self.ids_path, COUNTER_DB=self.db,
                   PORT="38972")
        env.pop("COUNTER_SIGNING_KEY", None)
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "server.py")],
            env=env, capture_output=True, text=True, timeout=15)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("refusing to start", proc.stderr)
        self.assertIn("COUNTER_SIGNING_KEY", proc.stderr)

    def test_short_signing_key_refuses_start(self):
        with self.assertRaises(ValueError):
            CounterServer(("127.0.0.1", 0), db_path=self.db,
                          ids_path=self.ids_path, signing_key="too-short")

    def test_legacy_db_refuses_start(self):
        legacy = os.path.join(self.tmp.name, "legacy.db")
        db = sqlite3.connect(legacy)
        db.execute("CREATE TABLE votes (id INTEGER PRIMARY KEY, "
                   "recipe TEXT NOT NULL, hw TEXT NOT NULL, "
                   "ok INTEGER NOT NULL, day TEXT NOT NULL)")
        db.execute("INSERT INTO votes (recipe, hw, ok, day) VALUES (?, ?, 1, ?)",
                   (RECIPE, HW, utc_day()))
        db.commit()
        db.close()
        with self.assertRaises(ValueError) as cm:
            CounterServer(("127.0.0.1", 0), db_path=legacy,
                          ids_path=self.ids_path, signing_key=KEY)
        self.assertIn("pre-login", str(cm.exception))

    # ------------------------------------------------------------ daily caps
    def test_global_daily_cap_new_votes_only(self):
        srv = self.start_server(daily_max=2)
        t1, t2, t3 = self.mint("cap-1"), self.mint("cap-2"), self.mint("cap-3")
        self.assertEqual(self.vote(token=t1, srv=srv)[0], 200)
        self.assertEqual(self.vote(token=t2, srv=srv)[0], 200)
        self.assertEqual(self.vote(token=t3, srv=srv)[0], 429)
        # Changing an existing answer is an update, not a new vote: allowed.
        self.assertEqual(self.vote(ok=False, token=t1, srv=srv)[0], 200)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE, srv=srv)
        self.assertEqual(body["counts"][HW], {"ok": 1, "fail": 1})

    def test_recipe_daily_cap(self):
        for i in range(200):
            status, _, _ = self.vote(token=self.mint(f"r-{i}"))
            self.assertEqual(status, 200, f"vote {i + 1} should pass")
        status, _, _ = self.vote(token=self.mint("r-200"))
        self.assertEqual(status, 429)
        # The cap is per recipe: the same account votes elsewhere fine.
        status, _, _ = self.vote(recipe="demo-recipe", token=self.mint("r-0"))
        self.assertEqual(status, 200)
        status, body, _ = self.request("GET", "/counts?recipe=" + RECIPE)
        self.assertEqual(body["counts"][HW]["ok"], 200)

    def test_daily_counters_initialised_from_db(self):
        self.assertEqual(self.vote(token=self.tok)[0], 200)
        srv = self.start_server(db_path=self.db, daily_max=1)
        self.assertEqual(srv.day_total, 1)
        self.assertEqual(srv.day_recipe.get(RECIPE), 1)
        self.assertEqual(self.vote(token=self.mint("fresh"), srv=srv)[0], 429)
        # The original voter can still change their answer.
        self.assertEqual(self.vote(ok=False, token=self.tok, srv=srv)[0], 200)

    # ---------------------------------------------------------------- privacy
    def test_no_identity_or_secrets_in_db(self):
        self.vote(token=self.tok)
        with open(self.srv.db_path, "rb") as fh:
            blob = fh.read()
        for secret in (
            b"ms-alice",            # raw provider sub
            b"name-ms-alice",       # preferred_username / login
            b"@example.test",       # email
            MS_SECRET.encode(), KEY.encode(),
            self.tok.encode(),      # the vote token itself
            b"at-",                 # access-token prefix
            b"code-",               # authorization-code prefix
            b"127.0.0.1",           # socket address
        ):
            self.assertNotIn(secret, blob, f"{secret!r} must never be stored")
        rows = self.db_rows()
        self.assertEqual(rows[0][0], voter_id(KEY.encode(), "modelscope-cn", "ms-alice"))
        db = sqlite3.connect(self.srv.db_path)
        try:
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            db.close()
        self.assertEqual(tables, {"votes"})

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
        status, _, hdrs = self.vote(token=self.tok,
                                    headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 200)
        self.assertIsNone(hdrs.get("Access-Control-Allow-Origin"))

    def test_options_preflight(self):
        status, _, hdrs = self.request(
            "OPTIONS", "/vote",
            headers={"Origin": ALLOWED,
                     "Access-Control-Request-Method": "POST",
                     "Access-Control-Request-Headers": "Content-Type, Authorization"})
        self.assertIn(status, (200, 204))
        self.assertEqual(hdrs.get("Access-Control-Allow-Origin"), ALLOWED)
        self.assertIn("POST", hdrs.get("Access-Control-Allow-Methods", ""))
        allow_headers = hdrs.get("Access-Control-Allow-Headers", "")
        self.assertIn("Content-Type", allow_headers)
        self.assertIn("Authorization", allow_headers)
        # Disallowed origin: preflight answers but grants nothing.
        status, _, hdrs = self.request(
            "OPTIONS", "/vote", headers={"Origin": "https://evil.example"})
        self.assertIn(status, (200, 204))
        self.assertIsNone(hdrs.get("Access-Control-Allow-Origin"))


# ------------------------------------------------- keep-alive / raw sockets
class KeepAliveTest(unittest.TestCase):
    """Request-desync regression tests on RAW sockets (not urllib).

    The hosting gateway reuses one keep-alive connection to the counter. A
    response that leaves body bytes unread makes those bytes the next
    request — which behind the gateway can belong to a different visitor
    (request smuggling). Each test drives one connection by hand and checks
    framing, not just status codes. No login is needed: every vote here is
    unauthenticated on purpose.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        ids_path = os.path.join(self.tmp.name, "ids.json")
        with open(ids_path, "w", encoding="utf-8") as fh:
            json.dump({"recipes": [RECIPE], "hardware": [HW]}, fh)
        self.srv = CounterServer(
            ("127.0.0.1", 0),
            db_path=os.path.join(self.tmp.name, "counter.db"),
            origins=ALLOWED, ids_path=ids_path, signing_key=KEY)
        thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        thread.start()

        def stop():
            self.srv.shutdown()
            self.srv.server_close()
            thread.join(timeout=5)

        self.addCleanup(stop)

    def connect(self):
        sock = socket.create_connection(
            ("127.0.0.1", self.srv.server_address[1]), timeout=5)
        self.addCleanup(sock.close)
        return sock

    @staticmethod
    def request_bytes(method, path, headers=(), body=b""):
        lines = [f"{method} {path} HTTP/1.1", "Host: 127.0.0.1"]
        lines += [f"{k}: {v}" for k, v in headers]
        return ("\r\n".join(lines) + "\r\n\r\n").encode("iso-8859-1") + body

    @staticmethod
    def read_response(sock):
        """Read exactly one HTTP response: (status, headers dict, body)."""
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise AssertionError("connection closed before headers ended")
            buf += chunk
        head, _, rest = buf.partition(b"\r\n\r\n")
        lines = head.decode("iso-8859-1").split("\r\n")
        status = int(lines[0].split()[1])
        headers = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
        length = int(headers.get("content-length", "0"))
        body = rest
        while len(body) < length:
            chunk = sock.recv(4096)
            if not chunk:
                raise AssertionError("connection closed mid-body")
            body += chunk
        return status, headers, body[:length]

    def assert_closed(self, sock):
        """After Connection: close the server must hang up (EOF)."""
        sock.settimeout(2)
        try:
            extra = sock.recv(4096)
        except socket.timeout:
            self.fail("server kept the connection open; expected it to close")
        self.assertEqual(extra, b"", "expected EOF after Connection: close")

    def vote_body(self):
        return json.dumps({"recipe": RECIPE, "hw": HW, "ok": True}).encode()

    # a. 401 must consume the body: the next request on the same socket works.
    def test_unauthenticated_vote_then_health_same_socket(self):
        sock = self.connect()
        body = self.vote_body()
        sock.sendall(self.request_bytes(
            "POST", "/vote", [("Content-Length", str(len(body)))], body))
        status, headers, payload = self.read_response(sock)
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(payload), {"error": "login required"})
        self.assertNotEqual(headers.get("connection"), "close")
        sock.sendall(self.request_bytes("GET", "/health"))
        status, _, payload = self.read_response(sock)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload), {"ok": True})

    # b. 404 (wrong path) must consume the body too.
    def test_wrong_path_then_health_same_socket(self):
        sock = self.connect()
        body = self.vote_body()
        sock.sendall(self.request_bytes(
            "POST", "/nope", [("Content-Length", str(len(body)))], body))
        status, _, payload = self.read_response(sock)
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(payload), {"error": "not found"})
        sock.sendall(self.request_bytes("GET", "/health"))
        status, _, payload = self.read_response(sock)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload), {"ok": True})

    # c. Invalid Content-Length: 400 and the server closes the connection.
    def test_bad_content_length_closes(self):
        sock = self.connect()
        body = self.vote_body()
        sock.sendall(self.request_bytes(
            "POST", "/vote", [("Content-Length", "abc")], body))
        status, headers, payload = self.read_response(sock)
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(payload), {"error": "bad Content-Length"})
        self.assertEqual(headers.get("connection"), "close")
        self.assert_closed(sock)

    # d. Transfer-Encoding is not implemented: 4xx/501 and the connection closes.
    def test_transfer_encoding_rejected_and_closes(self):
        sock = self.connect()
        sock.sendall(self.request_bytes(
            "POST", "/vote", [("Transfer-Encoding", "chunked")], b"0\r\n\r\n"))
        status, headers, _ = self.read_response(sock)
        self.assertTrue(400 <= status < 500 or status == 501,
                        f"expected 4xx/501, got {status}")
        self.assertEqual(headers.get("connection"), "close")
        self.assert_closed(sock)

    # e. Smuggle attempt: the body is a request prefix. Exactly ONE response
    #    (401) comes back; the body never becomes a second request.
    def test_smuggled_request_prefix_stays_a_body(self):
        sock = self.connect()
        smuggle = b"GET /auth/providers HTTP/1.1\r\nHost: x\r\n\r\n"
        sock.sendall(self.request_bytes(
            "POST", "/vote", [("Content-Length", str(len(smuggle)))], smuggle))
        status, headers, payload = self.read_response(sock)
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(payload), {"error": "login required"})
        self.assertNotEqual(headers.get("connection"), "close")
        # Nothing else may arrive: a desynced server would answer the
        # smuggled GET /auth/providers here.
        sock.settimeout(0.5)
        try:
            extra = sock.recv(4096)
        except socket.timeout:
            extra = None
        self.assertIsNone(extra, f"body produced extra bytes: {extra!r}")
        # The connection is still synced: a real request gets its answer.
        sock.settimeout(5)
        sock.sendall(self.request_bytes("GET", "/health"))
        status, _, payload = self.read_response(sock)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload), {"ok": True})

    # Rule 2: methods whose body we never read must close the connection.
    def test_get_with_body_closes(self):
        sock = self.connect()
        sock.sendall(self.request_bytes(
            "GET", "/health", [("Content-Length", "5")], b"hello"))
        status, headers, payload = self.read_response(sock)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(payload), {"ok": True})
        self.assertEqual(headers.get("connection"), "close")
        self.assert_closed(sock)

    def test_options_with_body_closes(self):
        sock = self.connect()
        sock.sendall(self.request_bytes(
            "OPTIONS", "/vote", [("Content-Length", "5")], b"hello"))
        status, headers, _ = self.read_response(sock)
        self.assertEqual(status, 204)
        self.assertEqual(headers.get("connection"), "close")
        self.assert_closed(sock)

    # Missing / negative / duplicate Content-Length: 400 and close.
    def test_missing_negative_duplicate_content_length_close(self):
        body = self.vote_body()
        variants = [
            [],                                        # missing
            [("Content-Length", "-5")],                # negative
            [("Content-Length", str(len(body))),
             ("Content-Length", str(len(body)))],      # duplicate
        ]
        for headers in variants:
            sock = self.connect()
            sock.sendall(self.request_bytes("POST", "/vote", headers, body))
            status, hdrs, _ = self.read_response(sock)
            self.assertEqual(status, 400, f"headers {headers!r}")
            self.assertEqual(hdrs.get("connection"), "close")
            self.assert_closed(sock)


if __name__ == "__main__":
    unittest.main(verbosity=2)