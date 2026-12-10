#!/usr/bin/env python3
"""Check the folder-tree front page inside the single-file site (SR-629 1b).

Serves directory/site on a free port (never 8848/8850, which the other
suites use) and drives the real page in headless Chromium:

  * "#/" shows the chapter folders the front page carries (seven since the
    owner's 2026-12-10 call to keep "Results & what broke" off the front
    pages), in order, and clicking Models then the model's maker folder
    reveals the merged model,
  * every chapter that has leaf links gives up one leaf, and each of those
    leaves is clicked for real and must open a view whose heading is not the
    notFound text,
  * "#/wiki" still renders the wiki view and "#/models" the models list,
  * 390x844 has no horizontal scroll (closed, and with a chapter open),
  * the dark toggle switches the palette and the choice survives a reload,
  * zero page errors, zero unexpected network requests, single file <= 2.8 MB.

Static checks read the built file itself: the tree is embedded exactly once,
every leaf is a hash route (never a path -- the host serves one file), and
every leaf id exists in the dataset, so no leaf can land on notFound.

Usage:
    PLAYWRIGHT_CHROMIUM=/usr/bin/chromium python3 directory/tools/check_spa_tree.py
    ... --shots directory/_review      # also write the review screenshots

Exit 1 on any failure.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import re
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))          # directory/tools
ROOT = os.path.dirname(HERE)                               # directory
SITE = os.path.join(ROOT, "site")
INDEX = os.path.join(SITE, "index.html")
COUNTER_URL = "https://local-counter.innstance.app"
SIZE_LIMIT = int(2.8 * 1024 * 1024)

# The chapters the front page shows, in order (DESIGN.md / the tree reference).
# "Results & what broke" is built but kept off the front pages by the owner's
# switch in tools/build_tree.py (HIDDEN_CHAPTERS, 2026-12-10).
CHAPTERS = ["Start here", "Machines", "Builds & people", "Models",
            "Recipes", "Techniques", "Trust & contribute"]
# The model the merge left behind (SR-628 step 0); its name and maker folder
# are read from the dataset, never typed.
MODEL_ID = "qwen3-6-35b-a3b"

fails: list[str] = []


def report(name: str, ok: bool, detail: str = "") -> None:
    line = ("PASS  " if ok else "FAIL  ") + name
    if detail:
        line += "  -- " + detail
    print(line, flush=True)
    if not ok:
        fails.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # keep the check output readable
        pass


def script_blob(html: str, sid: str) -> dict:
    m = re.search(r'<script id="%s" type="application/json">(.*?)</script>' % re.escape(sid),
                  html, re.S)
    if not m:
        raise SystemExit("no <script id=%r> in %s" % (sid, INDEX))
    return json.loads(m.group(1))


def leaves(node: dict, out: list) -> list:
    kids = node.get("children") or []
    if not kids and node.get("url"):
        out.append(node)
    for k in kids:
        leaves(k, out)
    return out


def static_checks(html: str) -> dict:
    """Everything that can be decided from the built file alone."""
    tree_doc = script_blob(html, "tree-data")
    data = script_blob(html, "data")
    tree = tree_doc["tree"]
    ids = {
        "recipes": {s["id"] for s in data["setups"]},
        "models": set(data["models"]),
        "builds": set(data["builds"]),
        "techniques": set(data["techniques"]),
        "publishers": set(data["publishers"]),
        "hardware": set(data["hardware"]),
    }
    bare = {"wiki", "hardware", "recipes", "models", "methodology", "contribute"}
    all_leaves: list[dict] = []
    leaves(tree, all_leaves)
    bad_path = [n["url"] for n in all_leaves if not n["url"].startswith("#/")]
    dead = []
    for n in all_leaves:
        parts = [p for p in n["url"].replace("#/", "", 1).split("/") if p]
        if len(parts) == 1:
            if parts[0] not in bare:
                dead.append(n["url"])
        elif len(parts) == 2:
            if parts[1] not in ids.get(parts[0], ()):
                dead.append(n["url"])
        else:
            dead.append(n["url"])
    report("tree embedded exactly once",
           html.count('<script id="tree-data"') == 1 and html.count('<script id="data"') == 1,
           "tree-data %d, data %d" % (html.count('<script id="tree-data"'),
                                      html.count('<script id="data"')))
    report("every leaf is a hash route (no path links)", not bad_path,
           ", ".join(bad_path[:3]))
    report("every leaf id exists in directory/data", not dead, ", ".join(dead[:3]))
    per_chapter = {c["name"]: len(leaves(c, [])) for c in tree["children"]}
    # Seven chapters ship; the single file can only link the routes its own
    # router serves, so five of them carry leaf links (Start here and Trust &
    # contribute hold no leaf this build can serve). The floor keeps the check
    # from passing on an empty tree.
    report("at least 5 chapters have leaf links",
           sum(1 for v in per_chapter.values() if v) >= 5,
           "; ".join("%s %d" % (k, v) for k, v in per_chapter.items()))
    return {"tree": tree, "data": data, "per_chapter": per_chapter}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="", help="directory for review screenshots")
    args = ap.parse_args()

    if not os.path.isfile(INDEX):
        print("site/index.html missing -- run python3 directory/build.py first", file=sys.stderr)
        return 1
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not importable -- see directory/tools/install_verify_env.sh",
              file=sys.stderr)
        return 1

    with open(INDEX, encoding="utf-8") as fh:
        html = fh.read()
    size = len(html.encode("utf-8"))
    report("single file <= 2.8 MB", size <= SIZE_LIMIT,
           "%d bytes (limit %d)" % (size, SIZE_LIMIT))
    docs = static_checks(html)
    tree, data = docs["tree"], docs["data"]
    chapters_with_leaves = [c["name"] for c in tree["children"]
                            if docs["per_chapter"].get(c["name"])]

    handler = functools.partial(Quiet, directory=SITE)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    base = "http://127.0.0.1:%d" % port
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    model = data["models"][MODEL_ID]
    maker = (model.get("publisher") or "?").title()
    js_errors: list[str] = []
    console_errors: list[str] = []
    counter_noise: list[str] = []
    requests: list[str] = []
    opened: list[tuple] = []

    click_chap = """(name) => {
        const b = [...document.querySelectorAll('.chap')]
            .find(x => x.querySelector('b').textContent.trim() === name);
        if (b) b.click();
        return !!b;
    }"""
    click_row = """(name) => {
        const r = [...document.querySelectorAll('#tw-br .t2 .row')]
            .find(x => x.getAttribute('data-n') === name);
        if (r) r.click();
        return !!r;
    }"""
    # No unused leaf on screen yet: open the deepest folder level that is
    # rendered and not already open ("+ N more" rows are skipped), then fall
    # back to expanding a "+ N more" row.
    drill = """() => {
        const btns = [...document.querySelectorAll('#tw-br button.row')]
            .filter(b => !/^m/.test(b.getAttribute('data-l') || ''));
        if (!btns.length) return false;
        const deep = Math.max(...btns.map(b => +b.getAttribute('data-l')));
        const b = btns.find(x => +x.getAttribute('data-l') === deep &&
            !x.parentElement.classList.contains('on'));
        if (!b) return false;
        b.click();
        return true;
    }"""
    more = """() => {
        const b = document.querySelector('#tw-br .row[data-l^="m"]');
        if (!b) return false;
        b.click();
        return true;
    }"""
    leaf_href = """(skip) => {
        const a = [...document.querySelectorAll('#tw-br a.row')]
            .find(x => skip.indexOf(x.getAttribute('href')) < 0);
        return a ? a.getAttribute('href') : null;
    }"""
    leaf_handle = """(href) => [...document.querySelectorAll('#tw-br a.row')]
        .find(x => x.getAttribute('href') === href) || null"""

    def open_chapter(page, chapter: str, skip=()) -> str | None:
        """Open a chapter and drill until an unused leaf link is on screen."""
        page.evaluate(click_chap, chapter)
        for _ in range(10):
            href = page.evaluate(leaf_href, list(skip))
            if href:
                return href
            if not (page.evaluate(drill) or page.evaluate(more)):
                break
        return page.evaluate(leaf_href, list(skip))

    try:
        with sync_playwright() as pw:
            exe = os.environ.get("PLAYWRIGHT_CHROMIUM", "/usr/bin/chromium")
            browser = pw.chromium.launch(executable_path=exe,
                                         args=["--no-sandbox", "--disable-dev-shm-usage"])
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(20000)
            page.on("pageerror", lambda e: js_errors.append("pageerror: %s" % e))

            def on_console(msg):
                if msg.type != "error":
                    return
                loc = (msg.location or {}).get("url", "")
                text = msg.text
                # The vote counter's silent /health probe is a pre-existing
                # optional request (app.js COUNTER_URL): it is allowed to fail
                # -- CORS from a 127.0.0.1 origin, or an unreachable host --
                # and the app degrades quietly. Everything else counts.
                if loc.startswith(COUNTER_URL) or COUNTER_URL in text:
                    counter_noise.append(text)
                    return
                console_errors.append("console: %s (%s)" % (text, loc))

            page.on("console", on_console)
            page.on("request", lambda r: requests.append(r.url))

            # ---------------------------------------------------- "#/" home
            page.goto(base + "/#/", wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            names = page.eval_on_selector_all(".chap b", "els => els.map(e => e.textContent.trim())")
            report('"#/" shows the 7 chapter folders in order', names == CHAPTERS,
                   "" if names == CHAPTERS else "got %r" % names)
            report("home route is the tree", page.evaluate(
                "() => document.body.getAttribute('data-route')") == "tree")
            report('"#/" with no query stays the tree (no redirect)',
                   page.evaluate("() => location.hash") == "#/",
                   page.evaluate("() => location.hash"))
            report("front page hides the raw-address breadcrumb",
                   page.evaluate("""() => { const r = document.getElementById('mast-route');
                     return !!r && getComputedStyle(r).display === 'none'; }"""))

            leaf_visible = ("(name) => [...document.querySelectorAll('#tw-br .t3 .row b')]"
                            ".some(b => b.textContent.trim() === name)")

            page.evaluate(click_chap, "Models")
            page.evaluate(click_row, maker)
            visible = page.evaluate(leaf_visible, model["name"])
            if not visible:
                # open() auto-opens the first folder, so the maker click may
                # have toggled it shut (or it sits past the "+ N more" cut).
                page.evaluate(click_row, maker)
                visible = page.evaluate(leaf_visible, model["name"])
            if not visible:
                page.evaluate("() => { const r = document.querySelector('#tw-br .row[data-l=\"m3\"]');"
                              " if (r) r.click(); }")
                visible = page.evaluate(leaf_visible, model["name"])
            report('Models > %s reveals %s' % (maker, model["name"]), bool(visible))

            # ------------------------------------------- one leaf per chapter
            hrefs: list[tuple[str, str]] = []
            skips: dict[str, list[str]] = {}
            used: list[str] = []
            for chapter in chapters_with_leaves:
                page.goto(base + "/#/", wait_until="domcontentloaded")
                page.wait_for_selector(".chap", timeout=10000)
                href = open_chapter(page, chapter, used)
                report("chapter %r exposes a leaf link" % chapter, bool(href),
                       "" if href else "no unused leaf link after opening every folder level")
                if href:
                    hrefs.append((chapter, href))
                    skips[chapter] = list(used)
                    used.append(href)

            for chapter, href in hrefs:
                page.goto(base + "/#/", wait_until="domcontentloaded")
                page.wait_for_selector(".chap", timeout=10000)
                # Same drill as the discovery pass, so the leaf is on screen.
                open_chapter(page, chapter, skips[chapter])
                handle = page.evaluate_handle(leaf_handle, href).as_element()
                if handle is None:
                    report("leaf %s (%s) is on screen" % (href, chapter), False,
                           "anchor not rendered")
                    continue
                handle.click()
                page.wait_for_function("() => document.body.getAttribute('data-route') !== 'tree'")
                route = page.evaluate("() => document.body.getAttribute('data-route')")
                h1 = page.evaluate(
                    "() => { const h = document.querySelector('#main h1');"
                    " return h ? h.textContent.trim() : ''; }")
                ok = route not in ("404", "tree") and h1 and h1 != "Not found"
                opened.append((chapter, href, route, h1, ok))
                report("leaf %s (%s) opens a real view" % (href, chapter), ok,
                       "" if ok else "route=%r h1=%r" % (route, h1))
            clicked_hrefs = {h for _, h, _, _, _ in opened}
            report("every chapter with leaf links gives up a clicked leaf",
                   len(clicked_hrefs) == len(chapters_with_leaves) and len(clicked_hrefs) >= 5,
                   "%d distinct leaves from %d chapters" % (len(clicked_hrefs),
                                                            len(chapters_with_leaves)))

            # ------------------------------------------------ unchanged routes
            page.goto(base + "/#/wiki", wait_until="domcontentloaded")
            page.wait_for_selector("#main h1", timeout=10000)
            h1 = page.evaluate("() => document.querySelector('#main h1').textContent.trim()")
            route = page.evaluate("() => document.body.getAttribute('data-route')")
            report('"#/wiki" still renders the wiki view',
                   route == "wiki" and h1 == "The local AI wiki", "route=%r h1=%r" % (route, h1))

            page.goto(base + "/#/models", wait_until="domcontentloaded")
            page.wait_for_selector("#main .models-home", timeout=10000)
            route = page.evaluate("() => document.body.getAttribute('data-route')")
            n_models = page.evaluate("() => document.querySelectorAll('#main .models-home [data-model-select]').length")
            report('"#/models" still renders the models list',
                   route == "models-home" and n_models > 0,
                   "route=%r model rows=%d" % (route, n_models))

            # --------------------------------------- old shared model links
            # SR-629 part 1c: "#/?model=<id>" was the v2 address for a selected
            # model. "#/" is the tree now, so the router redirects that address
            # to "#/models?<query>" and keeps the query; "#/" with no query
            # stays the tree (asserted above).
            page.goto(base + "/#/?model=" + MODEL_ID, wait_until="domcontentloaded")
            page.wait_for_selector("#main .models-home", timeout=10000)
            old = page.evaluate("""() => ({
              hash: location.hash,
              route: document.body.getAttribute('data-route'),
              selected: (document.querySelector('[data-toc-selected="true"]') || {})
                          .getAttribute('data-model-select') || null
            })""")
            report('old link "#/?model=<id>" redirects to "#/models?model=<id>" and keeps the selection',
                   old["hash"] == "#/models?model=" + MODEL_ID and old["route"] == "models-home"
                   and old["selected"] == MODEL_ID,
                   "hash=%r route=%r selected=%r" % (old["hash"], old["route"], old["selected"]))

            # ------------------------------------------------------ 390x844
            phone = browser.new_page(viewport={"width": 390, "height": 844})
            phone.set_default_timeout(20000)
            phone.on("pageerror", lambda e: js_errors.append("pageerror(phone): %s" % e))
            try:
                phone.goto(base + "/#/", wait_until="domcontentloaded")
                phone.wait_for_selector(".tw-outline .o-chap", timeout=10000)
                dims = phone.evaluate(
                    "() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
                report("390x844: no horizontal scroll (closed)", dims["sw"] <= dims["iw"],
                       "" if dims["sw"] <= dims["iw"] else
                       "scrollWidth %s > innerWidth %s" % (dims["sw"], dims["iw"]))
                if args.shots:
                    os.makedirs(args.shots, exist_ok=True)
                    phone.screenshot(path=os.path.join(args.shots, "home-390x844-light.png"),
                                     full_page=False)
                phone.evaluate("""(name) => {
                    const b = [...document.querySelectorAll('.o-row')]
                        .find(x => x.querySelector('b').textContent.trim() === name);
                    if (b) b.click();
                }""", "Models")
                dims = phone.evaluate(
                    "() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
                report("390x844: no horizontal scroll (chapter open)", dims["sw"] <= dims["iw"],
                       "" if dims["sw"] <= dims["iw"] else
                       "scrollWidth %s > innerWidth %s" % (dims["sw"], dims["iw"]))
            finally:
                phone.close()

            # ---------------------------------------------------- dark toggle
            page.goto(base + "/#/", wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            page.evaluate("() => localStorage.removeItem('qlr.theme')")
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            bg_js = "() => getComputedStyle(document.querySelector('.tw .stage')).backgroundColor"
            before = page.evaluate(bg_js)
            page.click("#theme")
            after = page.evaluate(bg_js)
            attr = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
            stored = page.evaluate("() => localStorage.getItem('qlr.theme')")
            report("dark toggle switches the theme",
                   attr == "dark" and stored == '"dark"' and after != before,
                   "" if attr == "dark" and after != before else
                   "data-theme=%r stored=%r bg %s -> %s" % (attr, stored, before, after))
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector(".chap", timeout=10000)
            attr2 = page.evaluate("() => document.documentElement.getAttribute('data-theme')")
            report("dark choice survives a reload", attr2 == "dark", "data-theme=%r" % attr2)

            # ------------------------------------------------------ screenshots
            if args.shots:
                os.makedirs(args.shots, exist_ok=True)
                big = browser.new_page(viewport={"width": 1920, "height": 1080})
                big.set_default_timeout(20000)
                try:
                    big.goto(base + "/#/", wait_until="domcontentloaded")
                    big.wait_for_selector(".chap", timeout=10000)
                    big.evaluate("() => localStorage.removeItem('qlr.theme')")
                    big.reload(wait_until="domcontentloaded")
                    big.wait_for_selector(".chap", timeout=10000)
                    big.wait_for_timeout(400)
                    big.screenshot(path=os.path.join(args.shots, "home-1920x1080-light.png"))
                    big.click("#theme")
                    big.wait_for_timeout(400)
                    big.screenshot(path=os.path.join(args.shots, "home-1920x1080-dark.png"))
                finally:
                    big.close()
                leaf = browser.new_page(viewport={"width": 1440, "height": 900})
                leaf.set_default_timeout(20000)
                try:
                    leaf.goto(base + "/#/", wait_until="domcontentloaded")
                    leaf.wait_for_selector(".chap", timeout=10000)
                    leaf.evaluate(click_chap, "Models")
                    leaf.evaluate(click_row, maker)
                    if not leaf.evaluate(leaf_visible, model["name"]):
                        leaf.evaluate(click_row, maker)
                    if not leaf.evaluate(leaf_visible, model["name"]):
                        leaf.evaluate("() => { const r = document.querySelector("
                                      "'#tw-br .row[data-l=\"m3\"]'); if (r) r.click(); }")
                    leaf.evaluate("""(name) => {
                        const r = [...document.querySelectorAll('#tw-br .t3 .row')]
                            .find(x => x.getAttribute('data-n') === name);
                        if (r) r.click();
                    }""", model["name"])
                    leaf.wait_for_selector("#tw-br .t4 a.row", timeout=10000)
                    leaf.click("#tw-br .t4 a.row")
                    leaf.wait_for_function("() => document.body.getAttribute('data-route') !== 'tree'")
                    leaf.wait_for_timeout(300)
                    leaf.screenshot(path=os.path.join(args.shots, "leaf-1440x900.png"))
                finally:
                    leaf.close()

            report("0 page errors", not js_errors, "; ".join(js_errors[:3]))
            report("0 console errors (vote-counter probe excepted)", not console_errors,
                   "; ".join(console_errors[:3]) if console_errors else
                   "%d counter-probe messages allowed" % len(counter_noise))
            stray = [u for u in requests
                     if not u.startswith(base) and not u.startswith(COUNTER_URL)]
            report("no unexpected network requests", not stray, "; ".join(stray[:3]))
            browser.close()
    finally:
        httpd.shutdown()

    print("leaves clicked: %d, fails %d" % (len(opened), len(fails)), flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
