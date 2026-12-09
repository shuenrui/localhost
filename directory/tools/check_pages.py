#!/usr/bin/env python3
"""Check the multi-page build (directory/site_pages/) in a real browser.

Serves site_pages on 127.0.0.1:8850 with http.server, opens EVERY page with
Playwright and checks, per page:
  * HTTP 200,
  * the rendered h1 text equals the page's title in its index.json,
  * zero JS errors (page errors and console errors; the vote counter's
    /health probe is allowed to fail when its host is unreachable, exactly
    as verify_browser.py allows for the single file),
  * no link pointing at a "#/" route (internal links must be paths).

Then five old hash links (#/wiki, #/recipes/<id>, #/models/<id>,
#/builds/strata, #/hardware) must land on their real paths.

Usage:
    PLAYWRIGHT_CHROMIUM=/usr/bin/chromium python3 directory/tools/check_pages.py

Prints one line per page and a summary "pages N, fails M". Exit 1 on any fail.
"""

from __future__ import annotations

import functools
import http.server
import json
import os
import sys
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))          # directory/tools
ROOT = os.path.dirname(HERE)                               # directory
SITE = os.path.join(ROOT, "site_pages")
PORT = 8850
BASE = "http://127.0.0.1:%d" % PORT
COUNTER_URL = "https://local-counter.innstance.app"

fails: list[str] = []


def report(name: str, ok: bool, detail: str = "") -> None:
    line = ("PASS  " if ok else "FAIL  ") + name
    if detail:
        line += "  -- " + detail
    print(line, flush=True)
    if not ok:
        fails.append(name)


def page_urls() -> list[str]:
    urls = []
    for dirpath, _dirnames, filenames in os.walk(SITE):
        if "index.html" in filenames:
            rel = os.path.relpath(dirpath, SITE)
            urls.append("/" if rel == "." else "/" + rel.replace(os.sep, "/") + "/")
    urls.sort()
    if os.path.isfile(os.path.join(SITE, "404.html")):
        urls.append("/404.html")
    return urls


def json_title(url_path: str) -> str | None:
    rel = url_path.strip("/")
    p = os.path.join(SITE, rel, "index.json") if rel else os.path.join(SITE, "index.json")
    if url_path == "/404.html":
        return "Not found"
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("title")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # keep the check output readable
        pass


def main() -> int:
    if not os.path.isdir(SITE):
        print("site_pages/ missing — run python3 directory/build.py first", file=sys.stderr)
        return 1
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not importable — see directory/tools/install_verify_env.sh", file=sys.stderr)
        return 1

    handler = functools.partial(Quiet, directory=SITE)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    urls = page_urls()
    # Deterministic picks for the old-link checks: first recipe, first model.
    with open(os.path.join(SITE, "index.json"), encoding="utf-8") as fh:
        home = json.load(fh)
    recipe_id = home["setups"][0]["id"]
    model_id = home["model_order"][0]
    old_links = [
        ("#/wiki", "/wiki/"),
        ("#/recipes/" + recipe_id, "/recipes/%s/" % recipe_id),
        ("#/models/" + model_id, "/models/%s/" % model_id),
        ("#/builds/strata", "/builds/strata/"),
        ("#/hardware", "/hardware/"),
    ]

    opened = 0
    try:
        with sync_playwright() as pw:
            kwargs = {}
            exe = os.environ.get("PLAYWRIGHT_CHROMIUM")
            if exe:
                kwargs["executable_path"] = exe
            if os.environ.get("CHROME_FLAGS"):
                kwargs["args"] = ["--no-sandbox", "--disable-dev-shm-usage"]
            browser = pw.chromium.launch(**kwargs)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            page.set_default_timeout(20000)

            js_errors: list[str] = []
            page.on("pageerror", lambda err: js_errors.append("pageerror: %s" % err))

            def on_console(msg):
                if msg.type != "error":
                    return
                loc = (msg.location or {}).get("url", "")
                if loc.startswith(COUNTER_URL):
                    return  # the counter host may be unreachable; the app degrades quietly
                js_errors.append("console: %s (%s)" % (msg.text, loc))

            page.on("console", on_console)

            for url_path in urls:
                js_errors.clear()
                name = url_path
                try:
                    resp = page.goto(BASE + url_path, wait_until="domcontentloaded")
                    opened += 1
                    status = resp.status if resp else 0
                    h1 = page.evaluate(
                        "() => { var h = document.querySelector('h1'); return h ? h.textContent.trim() : null; }")
                    hash_links = page.evaluate(
                        "() => Array.from(document.querySelectorAll('a[href]'))"
                        ".map(a => a.getAttribute('href')).filter(h => h.indexOf('#/') >= 0)")
                    want = json_title(url_path)
                    problems = []
                    if status != 200:
                        problems.append("HTTP %s" % status)
                    if want is None:
                        problems.append("index.json missing")
                    elif h1 != want:
                        problems.append("h1 %r != json title %r" % (h1, want))
                    if js_errors:
                        problems.append("%d JS errors: %s" % (len(js_errors), "; ".join(js_errors[:3])))
                    if hash_links:
                        problems.append("%d #/ links: %s" % (len(hash_links), ", ".join(hash_links[:3])))
                    report(name, not problems, "; ".join(problems))
                except Exception as exc:  # a broken page must not abort the sweep
                    opened += 1
                    report(name, False, str(exc).splitlines()[0])

            for frag, want_path in old_links:
                js_errors.clear()
                try:
                    page.goto(BASE + "/" + frag, wait_until="domcontentloaded")
                    page.wait_for_timeout(300)
                    opened += 1
                    got = urllib.parse.urlparse(page.url).path
                    report("old link %s -> %s" % (frag, want_path), got == want_path,
                           "" if got == want_path else "landed on %s" % page.url)
                except Exception as exc:
                    opened += 1
                    report("old link %s -> %s" % (frag, want_path), False, str(exc).splitlines()[0])

            browser.close()
    finally:
        httpd.shutdown()

    print("pages %d, fails %d" % (opened, len(fails)), flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())