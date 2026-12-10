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

Then the old hash links (#/wiki, #/recipes/<id>, #/models/<id>,
#/builds/strata, #/hardware, and the merged duplicate #/models/qwen-qwen3-6-35b-a3b)
must land on their real paths.

Redirect pages (index.json route "redirect") are NOT checked by the generic
h1-vs-title rule: the check follows the redirect and asserts the landing URL
is the recorded target with HTTP 200.

SR-629 adds front-page checks: the 7 chapter folders are visible, clicking
Models then Qwen reveals Qwen3.6-35B-A3B, that leaf link resolves to a 200
page, the 390px phone view has no horizontal scroll, and the dark toggle
switches the palette and survives a reload (localStorage). It also checks
that every top-level folder except assets/ and _review/ has an index.html
and that the home page's level-1 folder links all return 200.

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
        if "_review" in dirpath.split(os.sep):
            continue  # screenshots for the owner, not part of the site
        if "index.html" in filenames:
            rel = os.path.relpath(dirpath, SITE)
            urls.append("/" if rel == "." else "/" + rel.replace(os.sep, "/") + "/")
    urls.sort()
    if os.path.isfile(os.path.join(SITE, "404.html")):
        urls.append("/404.html")
    return urls


def json_doc(url_path: str) -> dict | None:
    rel = url_path.strip("/")
    p = os.path.join(SITE, rel, "index.json") if rel else os.path.join(SITE, "index.json")
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def json_title(url_path: str) -> str | None:
    if url_path == "/404.html":
        return "Not found"
    doc = json_doc(url_path)
    return doc.get("title") if doc else None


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
    # The home page is the tree now (no setups/model_order in its index.json);
    # the full dataset lives in the one shared cached file.
    with open(os.path.join(SITE, "assets", "data.json"), encoding="utf-8") as fh:
        full = json.load(fh)
    recipe_id = full["setups"][0]["id"]
    model_id = full["model_order"][0]
    old_links = [
        ("#/wiki", "/wiki/"),
        ("#/recipes/" + recipe_id, "/recipes/%s/" % recipe_id),
        ("#/models/" + model_id, "/models/%s/" % model_id),
        ("#/builds/strata", "/builds/strata/"),
        ("#/hardware", "/hardware/"),
        ("#/models/qwen-qwen3-6-35b-a3b", "/models/qwen3-6-35b-a3b/"),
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
                    doc = json_doc(url_path)
                    if doc and doc.get("route") == "redirect":
                        # Redirect page: follow it; assert the landing URL is
                        # the recorded target and answers 200. The generic
                        # h1-vs-title rule does not apply ("Moved: ..." is the
                        # shim's own title, not the landing page's).
                        opened += 1
                        target = doc.get("redirect") or ""
                        with page.expect_response(
                                lambda r: urllib.parse.urlparse(r.url).path == target
                                and r.request.is_navigation_request(), timeout=15000) as ri:
                            try:
                                page.goto(BASE + url_path, wait_until="domcontentloaded")
                            except Exception:
                                pass  # the shim can abort the initial navigation; the landing response is what counts
                        landing = ri.value
                        page.wait_for_function("p => location.pathname === p", arg=target, timeout=5000)
                        got = urllib.parse.urlparse(page.url).path
                        problems = []
                        if landing.status != 200:
                            problems.append("landing HTTP %s" % landing.status)
                        if got != target:
                            problems.append("landed on %s, want %s" % (got, target))
                        if js_errors:
                            problems.append("%d JS errors: %s" % (len(js_errors), "; ".join(js_errors[:3])))
                        report(name + " (redirect)", not problems, "; ".join(problems))
                        continue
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

            # -------------------------------- SR-629 front-page (tree) checks
            # Seven chapters: the owner asked on 2026-12-10 to keep "Results &
            # what broke" off the front pages (tools/build_tree.py
            # HIDDEN_CHAPTERS); the chapter and its data stay in the repo.
            chapters_want = ["Start here", "Machines", "Builds & people", "Models",
                             "Recipes", "Techniques", "Trust & contribute"]
            js_errors.clear()
            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            opened += 1
            names = page.eval_on_selector_all(".chap b", "els => els.map(e => e.textContent.trim())")
            report("home: 7 chapter folders", names == chapters_want,
                   "" if names == chapters_want else "got %r" % names)
            report("home: raw-address breadcrumb is hidden",
                   page.evaluate("""() => { const r = document.getElementById('mast-route');
                     return !!r && getComputedStyle(r).display === 'none'; }"""))

            # Click Models then Qwen: the merged model must appear. The model
            # name and folder come from the shared dataset, never typed.
            mid = "qwen3-6-35b-a3b"
            m = full["models"][mid]
            folder = (m.get("publisher") or "?").title()
            page.evaluate("""(name) => {
                const b = [...document.querySelectorAll('.chap')].find(x => x.querySelector('b').textContent.trim() === name);
                if (b) b.click();
            }""", "Models")
            page.evaluate("""(name) => {
                const r = [...document.querySelectorAll('.t2 .row')].find(x => x.getAttribute('data-n') === name);
                if (r) r.click();
            }""", folder)
            leaf_js = "(name) => [...document.querySelectorAll('.t3 .row b')].some(b => b.textContent.trim() === name)"
            visible = page.evaluate(leaf_js, m["name"])
            if not visible:
                # open() auto-opens the first folder, so the Qwen click may
                # have toggled it shut (or it sits past the "+ N more" cut).
                page.evaluate("""(name) => {
                    const r = [...document.querySelectorAll('.t2 .row')].find(x => x.getAttribute('data-n') === name);
                    if (r) r.click();
                }""", folder)
                visible = page.evaluate(leaf_js, m["name"])
            if not visible:
                page.evaluate("""() => { const r = document.querySelector('.row[data-l="m3"]'); if (r) r.click(); }""")
                visible = page.evaluate(leaf_js, m["name"])
            report("home: Models > %s reveals %s" % (folder, m["name"]), bool(visible))

            # The model row is a folder (it has recipe children): click it to
            # open level 4, then take a real recipe leaf link from there.
            page.evaluate("""(name) => {
                const r = [...document.querySelectorAll('.t3 .row')].find(x => x.getAttribute('data-n') === name);
                if (r) r.click();
            }""", m["name"])
            href = page.evaluate(
                """() => { const a = document.querySelector('.t4 a.row'); return a ? a.getAttribute('href') : null; }""")
            ok, detail = False, "leaf link not found"
            if href:
                resp = page.goto(BASE + href, wait_until="domcontentloaded")
                opened += 1
                ok = resp.status == 200
                detail = "" if ok else "HTTP %s" % resp.status
            report("home: leaf link %s -> 200" % (href or "?"), ok, detail)

            # 390x844 phone: the vertical outline must not scroll sideways.
            phone = browser.new_page(viewport={"width": 390, "height": 844})
            try:
                phone.goto(BASE + "/", wait_until="domcontentloaded")
                phone.wait_for_selector(".tw-outline .o-chap", timeout=10000)
                opened += 1
                dims = phone.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
                ok = dims["sw"] <= dims["iw"]
                report("home: 390x844 no horizontal scroll", ok,
                       "" if ok else "scrollWidth %s > innerWidth %s" % (dims["sw"], dims["iw"]))
            finally:
                phone.close()

            # Dark toggle: switches the palette AND survives a reload.
            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            opened += 1
            bg_js = "() => getComputedStyle(document.querySelector('.tw .stage') || document.body).backgroundColor"
            before = page.evaluate(bg_js)
            page.click("#theme")
            after = page.evaluate(bg_js)
            attr = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
            stored = page.evaluate("() => localStorage.getItem('qlr.theme')")
            ok = attr == "dark" and stored == '"dark"' and after != before
            report("home: dark toggle switches theme", ok,
                   "" if ok else "data-theme=%r stored=%r bg %s -> %s" % (attr, stored, before, after))
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            attr2 = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
            report("home: dark choice survives reload", attr2 == "dark", "data-theme=%r" % attr2)

            # ------------------------- SR-629 part 1c: old selected-model link
            # "#/?<query>" was the v2 address for a selected model and "/" is
            # the tree now, so the home page must send it to "/models/?<query>"
            # with the query kept. The bare "#/" stays the tree (checked above).
            query = "model=" + model_id
            want_url = "/models/?" + query

            def land_on_models():
                try:
                    page.wait_for_function(
                        "want => location.pathname + location.search === want",
                        arg=want_url, timeout=8000)
                except Exception:
                    pass
                got = urllib.parse.urlparse(page.url)
                return got.path == "/models/" and got.query == query

            # (a) arriving on "/" for real: a full page load from elsewhere.
            js_errors.clear()
            page.goto(BASE + "/wiki/", wait_until="domcontentloaded")
            page.goto(BASE + "/#/?" + query, wait_until="domcontentloaded")
            opened += 1
            ok = land_on_models()
            report("old link #/?%s arriving on / -> %s" % (query, want_url), ok,
                   "" if ok else "landed on %s" % page.url)
            if js_errors:
                report("old link #/?%s: no JS errors" % query, False,
                       "; ".join(js_errors[:3]))

            # (b) the same address typed in place on the loaded home page.
            js_errors.clear()
            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            page.goto(BASE + "/#/?" + query, wait_until="domcontentloaded")
            opened += 1
            ok = land_on_models()
            report("old link #/?%s on the loaded home page -> %s" % (query, want_url), ok,
                   "" if ok else "landed on %s" % page.url)

            # -------------------------------- SR-629 section index checks
            tops = sorted(d for d in os.listdir(SITE)
                          if os.path.isdir(os.path.join(SITE, d)) and d not in ("assets", "_review"))
            missing = [d for d in tops if not os.path.isfile(os.path.join(SITE, d, "index.html"))]
            report("every top-level folder has index.html", not missing,
                   "missing: %s" % ", ".join(missing) if missing else "")

            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            hrefs = page.evaluate(
                r"""() => [...new Set([...document.querySelectorAll('a[href]')]
                    .map(a => a.getAttribute('href')).filter(h => /^\/[a-z0-9-]+\/$/.test(h)))]""")
            for h in sorted(hrefs):
                r = page.request.get(BASE + h)
                report("home folder link %s -> 200" % h, r.status == 200,
                       "" if r.status == 200 else "HTTP %s" % r.status)

            browser.close()
    finally:
        httpd.shutdown()

    print("pages %d, fails %d" % (opened, len(fails)), flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())