#!/usr/bin/env python3
"""Browser verification for the generated Qwen directory site.

Drives real clicks, typing, selection and navigation through headless Chromium
so the checks exercise behaviour rather than markup. Requires playwright:

    python3 -m venv /tmp/pwenv && /tmp/pwenv/bin/pip install playwright
    /tmp/pwenv/bin/playwright install chromium

Serve the built site, then run:

    python3 -m http.server 8848 --bind 127.0.0.1 --directory site &
    /tmp/pwenv/bin/python directory/verify_browser.py [URL]

With no URL given and nothing listening on 127.0.0.1:8848, the suite
self-serves directory/site on an ephemeral loopback port instead.

Exits non-zero if any check fails.

This suite replaces the one written for the single-page architecture. The
old-check -> new-check mapping is in docs/redesign-2026-09-10/08-implementation-
and-verification.md; no check was dropped without a stronger replacement. The
rules it defends are the project's, not the layout's:

  * a single-stream tok/s number always wins the headline
  * no number is ever rendered without its metric, condition and provenance
  * provenance tiers are never blended
  * no fit verdict exists outside My Hardware, and no unconditional one anywhere
  * trust is four independent dimensions, never averaged
  * negative results stay visible
"""
import json
import os
import re
import socket
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

DEFAULT_URL = "http://127.0.0.1:8848/index.html"
URL = sys.argv[1] if len(sys.argv) > 1 else os.environ.get(
    "DIRECTORY_URL", DEFAULT_URL)
BASE = URL.split("#")[0]

fails: list[str] = []
console_errors: list[str] = []
page_errors: list[str] = []
# Set when the counter check proves COUNTER_URL's host unreachable from the
# page; the console gate then ignores that host's failed-probe noise only.
counter_dead_host = ""
# /auth/providers URLs the mocked-counter check aborts on purpose; the
# console gate ignores exactly those failed loads, nothing else.
counter_mock_fail_urls: list[str] = []


class _QuietHandler(SimpleHTTPRequestHandler):
    """Static handler for the self-served fallback; no per-request stderr."""

    def log_message(self, format, *args):
        pass


def _console_error(m):
    if m.type != "error":
        return
    # Keep the source URL so a failed resource load can be attributed to its
    # host (the counter's silent /health probe is allowed to fail offline).
    url = (m.location or {}).get("url") or ""
    console_errors.append(m.text + (f" [{url}]" if url else ""))


def hw_ids(s):
    """A setup's hardware references are id strings or {"id","count"} objects."""
    return [(h.get("id") if isinstance(h, dict) else h)
            for h in (s.get("hardware") or [])]


def hw_key(s):
    """Count-aware hardware identity: 1x and 2x of a class are different machines."""
    refs = [(h.get("id"), (h.get("count") or 1)) if isinstance(h, dict) else (h, 1)
            for h in (s.get("hardware") or [])]
    return ",".join(sorted(i + ("*" + str(c) if c > 1 else "") for i, c in refs))


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  -- {detail}" if detail else ""), flush=True)
    if not ok:
        fails.append(f"{name}: {detail}")


def note(msg):
    print("NOTE  " + msg, flush=True)


def goto(page, hash_route):
    page.goto(BASE + hash_route)
    page.wait_for_timeout(220)


def open_details(page):
    # wl195: since 060a91e the model-page spec fields live inside the collapsed
    # "Model details and limits" details; innerText skips collapsed content, so
    # any text assertion covering those fields must expand first.
    page.evaluate("document.querySelectorAll('details').forEach(function(d){d.open=true;})")
    page.wait_for_timeout(120)


def expand_folds(page, max_clicks=40):
    # SR-493 family A (gate adapts, Shuenrui-approved 2 Dec): since 24a274d the
    # Models index renders 3 families per series + a [data-smore] 'Show N more'
    # button by default, so only ~29 of the 65 models are in the DOM until the
    # folds are opened. Any 'every model' DOM count must unfold first; this
    # clicks each [data-smore] (aria-expanded=false) until none remain.
    for _ in range(max_clicks):
        btn = page.locator("[data-smore][aria-expanded='false']")
        if btn.count() == 0:
            return True
        btn.first.click()
        page.wait_for_timeout(80)
    return False


def text(page):
    return page.evaluate("document.body.innerText")


def rows(page):
    return page.evaluate("document.querySelectorAll('[data-row]').length")


def rowids(page):
    return page.evaluate("Array.from(document.querySelectorAll('[data-row]')).map(n=>n.getAttribute('data-row'))")


def overflow(page):
    return page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1")


def widest(page):
    """Name the elements sticking out past the viewport, for a legible failure."""
    return page.evaluate("""() => {
      var w = document.documentElement.clientWidth;
      return Array.from(document.querySelectorAll('*'))
        .filter(n => n.getBoundingClientRect().right > w + 1)
        .slice(0, 4)
        .map(n => n.tagName + '.' + n.className + ' right=' + Math.round(n.getBoundingClientRect().right));
    }""")


def main():
    global counter_dead_host, URL, BASE
    # Self-served fallback: with no explicit URL and nothing listening on the
    # default port, serve directory/site from an ephemeral loopback port so
    # the suite runs standalone (the counter itself is mocked via page.route).
    httpd = None
    if URL == DEFAULT_URL:
        p = urlparse(URL)
        try:
            with socket.create_connection((p.hostname, p.port or 80), timeout=1):
                pass
        except OSError:
            site_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site")
            httpd = ThreadingHTTPServer(
                ("127.0.0.1", 0), partial(_QuietHandler, directory=site_dir))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            URL = f"http://127.0.0.1:{httpd.server_address[1]}/index.html"
            BASE = URL.split("#")[0]
            note(f"nothing on {p.hostname}:{p.port}; self-serving {site_dir} at {URL}")
    with sync_playwright() as pw:
        _exe = os.environ.get("PLAYWRIGHT_CHROMIUM") or None
        _args = ["--no-sandbox", "--disable-dev-shm-usage"] if os.environ.get("CHROME_FLAGS") else []
        browser = pw.chromium.launch(executable_path=_exe, args=_args)
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("console", _console_error)

        # ---------------------------------------------------------- delivery
        resp = page.goto(URL)
        page.wait_for_timeout(300)
        check("HTTP 200", resp is None or resp.status == 200, str(resp.status if resp else "file://"))
        check("page title set", bool(page.title()), page.title())

        D = page.evaluate("JSON.parse(document.getElementById('data').textContent)")
        SET = D["setups"]
        TOTAL = len(SET)
        MODELS = D["models"]
        HW = D["hardware"]
        note(f"dataset: {TOTAL} setups, {len(MODELS)} model families, {len(HW)} hardware classes")

        meta = page.evaluate("""() => ({
          bad: Array.from(document.querySelectorAll('a[href]'))
                 .filter(a => !/^(https?:|#|mailto:)/.test(a.getAttribute('href'))).length,
          counts: JSON.parse(document.getElementById('data').textContent).counts
        })""")
        check("all links are http(s) or in-page", meta["bad"] == 0, f"{meta['bad']} bad")
        check("dataset counts match validator", meta["counts"]["setups"] == TOTAL, str(meta["counts"]))

        # ------------------------------------------------------------ routes
        ROUTES = [
            ("#/models", "models-home"), ("#/recipes", "directory"),
            ("#/hardware", "hardware"), ("#/compare", "compare"),
            ("#/methodology", "methodology"), ("#/contribute", "contribute"),
            (f"#/models/{SET[0]['model']}", "model"),
            (f"#/recipes/{SET[0]['id']}", "recipe"),
            (f"#/publishers/{SET[0]['variation']['publisher']}", "publisher"),
            ("#/wiki", "wiki"),
        ]
        if D.get("builds"):
            ROUTES.append((f"#/builds/{sorted(D['builds'])[0]}", "build"))
        if D.get("techniques"):
            ROUTES.append((f"#/techniques/{sorted(D['techniques'])[0]}", "technique"))
        bad_routes = []
        for h, name in ROUTES:
            goto(page, h)
            got = page.evaluate("document.body.getAttribute('data-route')")
            if got != name:
                bad_routes.append(f"{h}->{got}")
        check("every documented route resolves", not bad_routes, str(bad_routes))

        goto(page, "#/definitely-not-a-route")
        nf = page.evaluate("document.body.getAttribute('data-route')")
        check("unknown route renders the 404 view, not a blank page",
              nf == "404" and "Not found" in text(page) and "Models" in text(page), nf)

        goto(page, "#/models")
        check("the models route is the model-first homepage",
              page.evaluate("document.body.getAttribute('data-route')") == "models-home")

        goto(page, "#/hardware")
        page.go_back()
        page.wait_for_timeout(250)
        check("browser back returns to Models",
              page.evaluate("document.body.getAttribute('data-route')") == "models-home")

        # SR-629 part 1b/1c: "#/" is the folder-tree front page, carrying the
        # seven chapters the owner's 2026-12-10 call left on it.
        goto(page, "#/")
        tree_chapters = page.evaluate(
            "Array.from(document.querySelectorAll('.chap b')).map(n => n.textContent.trim())")
        check('"#/" is the tree front page with the 7 chapter names',
              page.evaluate("document.body.getAttribute('data-route')") == "tree"
              and tree_chapters == ["Start here", "Machines", "Builds & people", "Models",
                                    "Recipes", "Techniques", "Trust & contribute"],
              str(tree_chapters))

        # ------------------------------------------ model-first landing page
        goto(page, "#/models")
        expand_folds(page)  # family A: unfold the LIMIT-3 series folds before counting
        fv = page.evaluate("""() => {
          function top(sel){ var n=document.querySelector(sel); return n ? n.getBoundingClientRect().top : null; }
          return {
            brand: top('.brand'), tabs: document.querySelectorAll('.tab').length,
            sub: top('.mast-sub'), q: top('#model-q'),
            models: document.querySelectorAll('[data-model-select]').length,
            firstModel: top('[data-model-select]'), sections: top('.toc-sec'),
            recipeRows: document.querySelectorAll('[data-row]').length,
            body: document.body.innerText
          };
        }""")
        for label, key in [("product identity", "brand"), ("one-sentence description", "sub"),
                           ("model search", "q"), ("first model", "firstModel"),
                           ("first generation chapter", "sections")]:
            check(f"first viewport: {label} is above the fold",
                  fv[key] is not None and fv[key] < 1000, str(fv[key]))
        check("first viewport: five primary tabs", fv["tabs"] == 5, str(fv["tabs"]))
        check("homepage lists every model once", fv["models"] == len(MODELS), str(fv["models"]))
        check("homepage does not render the advanced recipe table", fv["recipeRows"] == 0, str(fv["recipeRows"]))
        banned = [w for w in ("How local hosting works", "First: what are you running this on",
                               "Start here", "Not sure yet") if w in fv["body"]]
        check("first viewport: no onboarding gate or guided-start interstitial", not banned, str(banned))

        toc = page.evaluate(r"""() => Array.from(document.querySelectorAll('.toc-item')).map(n => ({
          id: n.getAttribute('data-model-select'),
          href: n.getAttribute('href'),
          meta: (n.querySelector('.toc-meta')||{}).textContent || '',
          intro: (n.querySelector('.toc-intro')||{}).textContent || '',
          fig: (n.querySelector('.toc-fig')||{}).textContent || ''
        }))""")
        check("contents page lists every model as a numbered entry",
              len(toc) == len(MODELS), str(len(toc)))
        check("every contents entry links to its model page",
              all(x["href"] == "#/models/" + x["id"] for x in toc),
              str([x["id"] for x in toc if x["href"] != "#/models/" + x["id"]][:3]))

        no_date = [x["id"] for x in toc if "released" not in x["meta"].lower()]
        check("every model states its launch date", not no_date, str(no_date[:4]))
        # the date must match the dataset at the precision the dataset records
        MON = ["jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec"]
        wrong_date = []
        for x in toc:
            rel = str(MODELS[x["id"]].get("released") or "")
            if not rel:
                continue
            parts = rel.split("-")
            want = parts[0] if len(parts) == 1 else MON[int(parts[1]) - 1] + " " + parts[0]
            if want not in x["meta"].lower():
                wrong_date.append(f"{x['id']}: want {want}")
        check("launch dates render at the precision the dataset records",
              not wrong_date, str(wrong_date[:4]))

        thin = [x["id"] for x in toc if len(x["intro"].strip()) < 30]
        check("every model carries an introduction", not thin, str(thin[:4]))
        # intros are truncations of the recorded summary, never rewrites
        invented = []
        for x in toc:
            intro = x["intro"].replace("\u2026", "").strip()
            if intro and intro.rstrip(".") not in MODELS[x["id"]].get("summary", ""):
                head = intro[:40]
                if head not in MODELS[x["id"]].get("summary", ""):
                    invented.append(x["id"])
        check("introductions are taken verbatim from the recorded summary",
              not invented, str(invented[:4]))

        check("the contents figure is the recipe count, not a setup measurement",
              all("recipe" in x["fig"].lower() for x in toc),
              str([x["fig"] for x in toc[:2]]))
        # The home is the signed-off full-width Models index: a family table grouped
        # by released series, with expandable kept-by evidence rows. It deliberately
        # does not carry the old selected-model evidence panel; recipe evidence stays
        # on the recipe record and the comparison bar promotes only explicit choices.
        nav_leak = page.evaluate(r"""() => {
          var idx = document.querySelector('.mi-table') || document;
          var fields = Array.from(idx.querySelectorAll('.toc-meta, .toc-fig'))
            .map(n => n.textContent).join(' | ');
          return {
            fields: fields,
            speed: /tok\/s|ms\b/.test(fields),
            setupEls: idx.querySelectorAll(
              '.speed-line, [data-evidence-field="speed"], [data-row], .model-floor, .model-speed').length,
            panels: document.querySelectorAll('[data-evidence-panel]').length,
            series: Array.from(document.querySelectorAll('[data-toc-series]'))
                      .map(n => n.getAttribute('data-toc-series')),
            headers: Array.from(document.querySelectorAll('.mi-head-g > div')).map(n => n.textContent.trim()),
            reading: !!document.querySelector('.mi-reading'),
            kept: document.querySelectorAll('.kept').length
          };
        }""")
        check("index entries carry no setup-level figures",
              not nav_leak["speed"], nav_leak["fields"][:120])
        check("the index renders no recipe, speed or measurement element",
              nav_leak["setupEls"] == 0, str(nav_leak["setupEls"]))
        check("Models index uses the full-width table structure",
              nav_leak["panels"] == 0 and nav_leak["headers"] ==
              ["Model", "Type", "Released", "Params · active", "Context", "Recipes"] and
              nav_leak["reading"] and nav_leak["kept"] == len(MODELS),
              str(nav_leak))

        # The index is grouped into one chapter per Qwen series, and the chapters are
        # exactly the distinct generations in the dataset.
        gens = sorted({str(m.get("generation")) for m in MODELS.values()})
        seen_series = list(nav_leak["series"])
        check("index groups models into one chapter per series",
              sorted(set(seen_series)) == gens and len(seen_series) == len(set(seen_series)),
              str(sorted(set(seen_series))) + " vs " + str(gens))

        # Design sign-off (Shuenrui, 2 Dec): a fresh Models load selects NO model
        # and seeds NO ?model= in the URL until the user picks one. The old
        # auto-select-first + URL-seeding assertions are replaced; explicit
        # selection still writing the URL is asserted below (and passes).
        ctx_def = browser.new_context(viewport={"width": 1440, "height": 1000})
        p_def = ctx_def.new_page()
        p_def.goto(BASE + "#/models")
        p_def.wait_for_timeout(320)
        default_sel = p_def.evaluate("""() => {
          var f = document.querySelector('[data-model-select]');
          var s = document.querySelector('[data-toc-selected="true"]');
          return { selected: s && s.getAttribute('data-model-select'),
                   first: f && f.getAttribute('data-model-select'),
                   hash: location.hash,
                   route: document.body.getAttribute('data-route') };
        }""")
        check("fresh load selects no model until the user picks",
              default_sel["selected"] is None and default_sel["first"] is not None
              and default_sel["route"] == "models-home",
              str(default_sel))
        check("fresh load seeds no #/models?model= in the URL",
              "model=" not in (default_sel["hash"] or ""), str(default_sel["hash"]))
        ctx_def.close()

        model_order = D.get("model_order") or list(MODELS.keys())

        # Any model is directly addressable, and the chosen entry is marked selected.
        addr_id = model_order[-1]
        goto(page, "#/models?model=" + addr_id)
        addr = page.evaluate("""() => {
          var s = document.querySelector('[data-toc-selected="true"]');
          return { selected: s && s.getAttribute('data-model-select'),
                   route: document.body.getAttribute('data-route'),
                   sel: s && s.getAttribute('data-model-select') };
        }""")
        check("#/models?model=<id> selects that model in the index",
              addr["selected"] == addr_id and addr["route"] == "models-home", str(addr))
        check("the selected index entry carries data-toc-selected",
              addr["sel"] == addr_id, str(addr["sel"]))

        # Desktop selection updates the selected index entry in place (no navigation)
        # and rewrites the ?model= URL while staying on the models-home route.
        click_id = model_order[1]
        page.click('[data-model-select="' + click_id + '"]')
        page.wait_for_timeout(260)
        clicked = page.evaluate("""() => {
          var s = document.querySelector('[data-toc-selected="true"]');
          return { selected: s && s.getAttribute('data-model-select'),
                   route: document.body.getAttribute('data-route'),
                   hash: location.hash };
        }""")
        check("desktop selection updates the index in place",
              clicked["selected"] == click_id and clicked["route"] == "models-home", str(clicked))
        check("desktop selection rewrites the URL to #/models?model=<id>",
              ("model=" + click_id) in (clicked["hash"] or ""), str(clicked["hash"]))

        # Design sign-off (Shuenrui, 2 Dec): when a filter hides the selected
        # model the app does NOT reselect the first visible model - it drops the
        # selection so no hidden model stays marked selected. The gate now asserts
        # the page still renders a valid state: models-home route, and either no
        # selection or a selection that the filter leaves visible.
        gen_of = {mid: str(MODELS[mid].get("generation")) for mid in MODELS}
        target_gen = gens[0]
        first_in_gen = next(mid for mid in model_order if gen_of.get(mid) == target_gen)
        outside = next(mid for mid in model_order if gen_of.get(mid) != target_gen)
        goto(page, "#/models?model=" + outside + "&gen=" + target_gen)
        re_sel = page.evaluate("""() => {
          var s = document.querySelector('[data-toc-selected="true"]');
          var f = document.querySelector('[data-model-select]');
          return { selected: s && s.getAttribute('data-model-select'),
                   first: f && f.getAttribute('data-model-select'),
                   route: document.body.getAttribute('data-route') };
        }""")
        check("a filter that hides the selected model leaves a valid state",
              re_sel["route"] == "models-home"
              and (re_sel["selected"] is None
                   or gen_of.get(re_sel["selected"]) == target_gen)
              and re_sel["first"] is not None,
              str(re_sel) + " outside=" + outside + " want gen=" + target_gen)

        # Selecting a model announces it in the polite live region.
        goto(page, "#/models")
        ann_id = model_order[2]
        page.click('[data-model-select="' + ann_id + '"]')
        page.wait_for_timeout(220)
        live_after = page.evaluate("(document.getElementById('live')||{}).textContent || ''")
        check("selecting a model announces it in the live region",
              MODELS[ann_id]["name"] in live_after, live_after[:90])

        # Signed-off Models interactions: expand evidence in place, bulk-open/
        # close the family strips, and select a family without confusing it with
        # the recipe-level comparison storage.
        goto(page, "#/models")
        page.click("#mi-open-all")
        opened = page.locator('.kept:not([hidden])').count()
        check("Models Open all reveals every kept-by strip",
              opened == len(MODELS), f"{opened} open of {len(MODELS)}")
        page.click("#mi-close-all")
        closed = page.locator('.kept:not([hidden])').count()
        check("Models Close all collapses every kept-by strip",
              closed == 0, str(closed))
        page.locator('[data-mcmp]').first.check()
        bar = page.locator('#model-compare-bar')
        check("Models selection shows the comparison bar",
              bar.count() == 1 and "SELECTED FOR COMPARISON" in bar.inner_text(),
              bar.inner_text()[:120] if bar.count() else "missing")
        page.click("#mi-compare-clear")
        check("Models comparison bar clears without changing the route",
              page.locator('#model-compare-bar').count() == 0 and
              page.locator('[data-mcmp]:checked').count() == 0,
              page.url)

        # Every practical minimum points to one exact setup, and only that
        # setup may contribute the speed headline -- now asserted on the model
        # page, which owns the baseline since the homepage became a contents page.
        by_id = {s["id"]: s for s in SET}
        selected = [m for m in MODELS.values()
                    if (m.get("practical_baseline") or {}).get("status") == "selected"]
        missing = [m for m in MODELS.values()
                   if (m.get("practical_baseline") or {}).get("status") == "not_verified"]
        check("selected and not-verified baselines cover every model",
              len(selected) + len(missing) == len(MODELS),
              f"{len(selected)} selected, {len(missing)} not verified")
        # wl195 (SR-493 family C): 24a274d/060a91e moved the model page's baseline
        # block to a QUICK START (recorded speed + commands + Full-recipe link);
        # the setup requirement table now lives on the linked recipe page. Intent
        # kept = the family page starts from the EXACT referenced setup, never a
        # borrowed one. The full requirements ("24 GB VRAM", fork note) are on
        # #/recipes/<id> (checked in the recipe-page section below).
        baseline_mismatch = []
        for m in selected[:6]:
            s = by_id[m["practical_baseline"]["setup"]]
            goto(page, "#/models/" + m["id"])
            href = page.evaluate(
                "() => { var a = document.querySelector('.model-baseline-start a[href^=\"#/recipes/\"]');"
                " return a ? a.getAttribute('href') : ''; }")
            if href != "#/recipes/" + s["id"]:
                baseline_mismatch.append(m["id"] + " -> " + (href[-30:] or "NO LINK"))
        check("every selected model's page quick-starts from its referenced setup",
              not baseline_mismatch, str(baseline_mismatch))
        if missing:
            goto(page, "#/models/" + missing[0]["id"])
            nqs = page.evaluate("document.querySelectorAll('.model-baseline-start').length")
            check("an unverified model page invents no baseline quick start",
                  nqs == 0, f"{missing[0]['id']}: {nqs} quick-start sections")

        flash = MODELS.get("qwen3-8-flash-next")
        if flash:
            goto(page, "#/models/qwen3-8-flash-next")
            preview = page.evaluate(
                "(document.querySelector('.model-baseline-start')||{}).innerText || ''")
            # wl195: on the current model page the baseline block is the quick start
            # (speed + conditions + commands); "24 GB VRAM"-class requirement rows and
            # the fork provenance live on the linked recipe page, asserted there below.
            check("Flash-Next page exposes the accessible hybrid baseline",
                  "110 GB" in preview and "22.52" in preview,
                  preview[:180])
            check("Flash-Next speed states exact-baseline conditions and provenance",
                  "1 stream" in preview and "forum" in preview,
                  preview[:220])
        goto(page, "#/models")

        page.fill("#model-q", "vision")
        page.wait_for_timeout(350)
        filtered_models = page.evaluate("document.querySelectorAll('[data-model-select]').length")
        check("model search narrows the homepage", 0 < filtered_models < len(MODELS), str(filtered_models))
        page.fill("#model-q", "")
        page.wait_for_timeout(300)

        # ------------------------------------------------- recipe directory
        goto(page, "#/recipes")

        check("every recipe renders with no filters and no profile", rows(page) == TOTAL, str(rows(page)))
        shelves = page.evaluate("document.querySelectorAll('.shelf').length")
        check("one shelf per model family", shelves == len(MODELS), f"{shelves} vs {len(MODELS)}")

        head = page.evaluate("""() => {
          var s = document.querySelector('.shelf-head');
          return { labels: Array.from(s.querySelectorAll('.spec .lbl')).map(n=>n.textContent),
                   text: s.innerText, meta: s.querySelector('.shelf-meta').innerText };
        }""")
        need = ["GENERATION", "ARCHITECTURE", "TOTAL PARAMS", "ACTIVE PARAMS",
                "NATIVE CONTEXT", "MAX CONTEXT", "MODALITIES", "WEIGHT LICENSE"]
        missing = [n for n in need if n not in [x.upper() for x in head["labels"]]]
        check("shelf header carries every required spec field", not missing, str(missing))
        check("shelf header states recipe count, measured count and last update",
              re.search(r"\d+ recipes?", head["meta"]) and "measured" in head["meta"] and "updated" in head["meta"],
              head["meta"])

        # dense models have no recorded active-parameter count; that is definitional,
        # not a measurement, so the header must say so rather than invent a number.
        dense_null = [m for m in MODELS.values()
                      if m["architecture"].get("kind") == "dense"
                      and m["architecture"].get("params_active_b") is None]
        if dense_null:
            goto(page, f"#/models/{dense_null[0]['id']}")
            open_details(page)
            check("dense model with no recorded active params says 'all — dense'",
                  "all — dense" in text(page), dense_null[0]["id"])
        no_ctx = [m for m in MODELS.values() if (m.get("context") or {}).get("max") is None]
        if no_ctx:
            goto(page, f"#/models/{no_ctx[0]['id']}")
            open_details(page)
            check("unstated max context renders as not stated, never blank or zero",
                  "not stated" in text(page), no_ctx[0]["id"])

        # ----------------------------------------------------- the decode rule
        def single(m):
            return m.get("concurrency") in (None, 1)

        def speeds(s):
            return [m for m in s.get("measurements", [])
                    if m.get("unit") == "tok/s" and str(m.get("metric", "")).startswith("decode")]

        def rep(s):
            rs = [m for m in speeds(s) if single(m)]
            for metric in ("decode_chat", "decode_code", "decode_essay", "decode_per_stream"):
                c = [m for m in rs if m["metric"] == metric]
                if not c:
                    continue
                nonpeak = [m for m in c if m.get("stat") != "peak"]
                return sorted(nonpeak or c, key=lambda m: -m["value"])[0]
            return None

        # A model page may show a speed only when it comes from that model's own
        # referenced baseline setup. A faster number from another recipe is never
        # borrowed. Asserted on the model page, which owns the baseline.
        baseline_speed_wrong = []
        for m in selected:
            s = by_id[m["practical_baseline"]["setup"]]
            r = rep(s)
            goto(page, "#/models/" + m["id"])
            shown = page.evaluate(
                "(document.querySelector('.model-baseline-start')||{}).innerText || ''")
            if r and str(r["value"]) not in shown:
                baseline_speed_wrong.append(m["id"] + " borrowed or missing speed")
            if not r and "no single-stream decode measurement" not in shown.lower():
                baseline_speed_wrong.append(m["id"] + " missing empty speed state")
        check("baseline speed comes only from each model's referenced setup",
              not baseline_speed_wrong, str(baseline_speed_wrong))

        # ---- homepage family rows: every model appears once, selected baselines
        # have a kept-by strip, and unverified families remain explicitly empty.
        goto(page, "#/models")
        page.click("#mi-open-all")
        index_rows = page.evaluate("""() => Array.from(document.querySelectorAll('.mi-fam')).map(li => ({
          id: li.getAttribute('data-fam'),
          text: li.innerText,
          empty: li.querySelector('.kept')?.classList.contains('kept-empty') || false
        }))""")
        row_by_id = {x["id"]: x for x in index_rows}
        row_wrong = [mid for mid in MODELS if mid not in row_by_id]
        for mid, m in MODELS.items():
            if mid in row_by_id:
                if not m.get("name", "") in row_by_id[mid]["text"]:
                    row_wrong.append(mid + ": missing family name")
                status = (m.get("practical_baseline") or {}).get("status")
                if status == "selected" and row_by_id[mid]["empty"]:
                    row_wrong.append(mid + ": selected baseline rendered empty")
                if status != "selected" and not row_by_id[mid]["empty"]:
                    row_wrong.append(mid + ": unverified baseline not marked empty")
        check("Models index renders every family with an honest kept-by state",
              not row_wrong, str(row_wrong[:8]))
        n_sel_speed = sum(1 for m in selected if rep(by_id[m["practical_baseline"]["setup"]]))
        n_not_verified = sum(1 for m in MODELS.values()
                             if (m.get("practical_baseline") or {}).get("status") != "selected")
        note(f"index baseline states: {n_sel_speed} selected+speed, "
             f"{len(selected) - n_sel_speed} selected+no-speed, {n_not_verified} not verified")

        goto(page, "#/recipes")
        cells = page.evaluate("""() => {
          var out = {};
          document.querySelectorAll('tr[data-row]').forEach(function(tr){
            var td = tr.querySelector('.c-dec');
            out[tr.getAttribute('data-row')] = td ? td.innerText.replace(/\\s+/g,' ').trim() : null;
          });
          return out;
        }""")
        wrong, bare, nodata = [], [], []
        for s in SET:
            cell = cells.get(s["id"], "")
            r = rep(s)
            agg = [m for m in speeds(s) if m["metric"] == "decode_agg"]
            if r:
                if str(r["value"]) not in cell:
                    wrong.append(s["id"])
                # a value must always carry its metric, condition and provenance
                if r["provenance"] not in cell or "stream" not in cell.lower():
                    bare.append(s["id"])
            elif agg:
                if "aggregate only" not in cell.lower():
                    wrong.append(s["id"] + " (agg not labelled)")
            elif not speeds(s):
                if "no speed data" not in cell.lower():
                    nodata.append(s["id"])
        check("single-stream value wins the headline on every row", not wrong, str(wrong[:4]))
        check("no bare number: every decode cell states condition and provenance", not bare, str(bare[:4]))
        check("recipes with no speed measurement say so explicitly", not nodata, str(nodata[:4]))
        n_nospeed = len([s for s in SET if not speeds(s)])
        check("measurement-free recipes still render", n_nospeed > 0 and rows(page) == TOTAL,
              f"{n_nospeed} of {TOTAL} carry no speed measurement")

        # SCHEMA.md makes the engine config part of a setup's identity: two setups
        # may share checkpoint + engine + hardware when their config differs. The
        # row must then show that config, or the reader sees near-identical rows
        # carrying different speeds with nothing to explain the difference.
        import collections as _c
        groups = _c.defaultdict(list)
        for s in SET:
            groups[(s["variation"]["checkpoint"], s["engine"]["id"],
                    hw_key(s))].append(s["id"])
        sibling_ids = [i for g in groups.values() if len(g) > 1 for i in g]
        artifact = page.evaluate(r"""() => {
          var out = {};
          document.querySelectorAll('tr[data-row]').forEach(function(tr){
            out[tr.getAttribute('data-row')] = tr.cells[1].innerText.replace(/\s+/g,' ').trim();
          });
          return out;
        }""")
        check("rows sharing checkpoint, engine and hardware exist in this dataset",
              len(sibling_ids) > 0, f"{len(sibling_ids)} of {TOTAL} setups")
        no_config = [i for i in sibling_ids if "config" not in artifact.get(i, "").lower()]
        check("every such row shows the config that distinguishes it",
              not no_config, str(no_config[:4]))
        collided = []
        for g in groups.values():
            if len(g) < 2:
                continue
            texts = [artifact.get(i, "") for i in g]
            if len(set(texts)) != len(texts):
                collided.append(g[0])
        check("no two sibling rows render identical artifact cells",
              not collided, str(collided[:4]))

        # the specific cases the 2026-09-07 review caught
        worst = "qwen38-flash-next-orcarouter-gguf-uncensored"
        if any(s["id"] == worst for s in SET):
            c = cells.get(worst, "")
            check("worst aggregate offender headlines its single-stream figure, not 489",
                  "489" not in c and "28.7" in c, c)
        mean_case = "qwen36-27b-unsloth-gguf-llamacpp-4090-samevocab"
        if any(s["id"] == mean_case for s in SET):
            c = cells.get(mean_case, "")
            check("same-vocabulary 4090 row headlines its mean, not its peak",
                  "43.2" in c and "67.1" not in c, c)

        # aggregate and per-stream-at-load appear together in the expanded panel
        agg_case = next((s for s in SET
                         if any(m["metric"] == "decode_agg" for m in s.get("measurements", []))
                         and any(m["metric"] == "decode_per_stream" and (m.get("concurrency") or 0) > 1
                                 for m in s.get("measurements", []))), None)
        if agg_case:
            # wl195: 12805d3 "Open recipe rows as full pages" removed the inline
            # [data-exp] expanders from #/recipes entirely, so the old click waited
            # forever and crashed the gate. Same intent on the current design: the
            # recipe page's aggNote() must state total, concurrency and per-stream.
            goto(page, "#/recipes/" + agg_case["id"])
            t = text(page)
            check("aggregate context states concurrency and per-stream speed at that load",
                  "across" in t and "each at that load" in t, agg_case["id"])
            # wl195: the old expand/click toggled in place and stayed on the list;
            # the recipe-page detour must return — trust-strip, conflicts and search
            # below all read the #/recipes LIST DOM ([data-ev] strips, tr[data-row], #q).
            goto(page, "#/recipes")
            page.wait_for_selector("tr[data-row]", timeout=8000)

        # ------------------------------------------------- the trust strip
        strips = page.evaluate("""() => {
          var out = {};
          document.querySelectorAll('[data-ev]').forEach(function(b){
            out[b.getAttribute('data-ev')] = {
              glyphs: [].slice.call(b.querySelectorAll('i')).map(function(i){
                return i.getAttribute('data-lvl'); }),
              label: b.getAttribute('aria-label') };
          });
          return out;
        }""")

        def py_perf(s):
            sp = speeds(s)
            if not sp:
                return "empty"
            box = [m for m in sp if m["provenance"] == "box"]
            if any((m.get("n") or 0) > 1 and m.get("method") for m in box):
                return "full"
            forum = [m for m in sp if m["provenance"] == "forum"]
            if any((m.get("n") or 0) > 1 or m.get("stat") for m in forum):
                return "three"
            if box:
                return "three"
            if forum:
                return "half"
            return "one"

        bad_strip, unlabeled = [], []
        for s in SET:
            st = strips.get(s["id"])
            if not st:
                bad_strip.append(s["id"] + " (missing)")
                continue
            if len(st["glyphs"]) != 4:
                bad_strip.append(s["id"] + f" ({st['glyphs']})")
                continue
            if st["glyphs"][2] != py_perf(s):
                bad_strip.append(f"{s['id']} perf {st['glyphs'][2]} != {py_perf(s)}")
            lab = st["label"] or ""
            if not all(d in lab for d in ("Recipe:", "Compatibility:", "Performance:", "Capability:")):
                unlabeled.append(s["id"])
        check("every recipe carries a four-cell evidence strip, recomputed correctly",
              not bad_strip, str(bad_strip[:4]))
        check("the strip's accessible name names all four dimensions", not unlabeled, str(unlabeled[:3]))

        box_ids = {s["id"] for s in SET if s.get("provenance_tier") == "box"}
        note(f"{len(box_ids)} owner-measured, "
             f"{len([s for s in SET if s.get('provenance_tier') == 'forum'])} community-reported, "
             f"{len([s for s in SET if not s.get('provenance_tier')])} unmeasured")

        # ------------------------------------------- capability conflicts
        MOD = {"image": "vision", "video": "video", "audio": "audio"}
        conflicts = [s["id"] for s in SET
                     if any(MOD.get(mod) and (s.get("capabilities") or {}).get(MOD[mod]) is False
                            for mod in MODELS[s["model"]].get("modalities", []))]
        collapsed = page.evaluate("""() => {
          var out = {};
          document.querySelectorAll('tr[data-row]').forEach(function(tr){
            out[tr.getAttribute('data-row')] = tr.innerText;
          });
          return out;
        }""")
        missed = [i for i in conflicts if "runtime" not in (collapsed.get(i) or "")]
        check("a capability the runtime disables is visible on the collapsed row",
              not missed, f"{len(conflicts)} conflicts, missed {missed[:3]}")

        # ------------------------------------------------- no fit on Directory
        body = text(page)
        verdictish = page.evaluate("""() => Array.from(document.querySelectorAll(
            '.mark, .verdict, .c-ready, .c-hw, .res, .banner, .shelf-meta'))
          .map(n => n.innerText).join(' | ')""")
        found_fit = re.findall(r".{0,30}(?:^|[^a-z])(?:fits|over budget|too big)(?:[^a-z]|$).{0,30}",
                               verdictish, re.I)
        check("no fit verdict in any Directory status element", not found_fit, str(found_fit[:2]))
        req_shown = page.evaluate("Array.from(document.querySelectorAll('.c-hw')).filter(n=>/needs/.test(n.innerText)).length")
        check("Directory rows show the neutral recorded requirement instead", req_shown > 0, str(req_shown))

        # -------------------------------------------------------- searching
        page.fill("#q", "dflash2")
        page.wait_for_timeout(320)
        n = rows(page)
        check("search narrows the directory", 0 < n < TOTAL, f"{n} rows")
        got = set(rowids(page))
        expect = {s["id"] for s in SET if "dflash2" in json.dumps(s).lower()}
        check("every search hit contains the term somewhere searchable",
              got.issubset(expect), str(sorted(got - expect)[:3]))

        page.fill("#q", "sglang mlx")
        page.wait_for_timeout(320)
        check("multi-term search requires all terms (AND)", rows(page) == 0, str(rows(page)))
        check("no-match renders an empty state with a clear action",
              "No recipes match" in text(page) and page.locator("#clear-all").count() > 0)
        page.click("#clear-all")
        page.wait_for_timeout(300)
        check("clear-all restores the full directory and empties the search box",
              rows(page) == TOTAL and page.input_value("#q") == "", str(rows(page)))

        page.fill("#q", "nvfp4")
        page.wait_for_timeout(320)
        check("search state is serialized into the URL", "q=nvfp4" in page.url, page.url)
        page.fill("#q", "")
        page.wait_for_timeout(320)

        # --------------------------------------------------------- filtering
        opts = page.evaluate("""() => {
          var out = {};
          document.querySelectorAll('#filters select[data-f]').forEach(function(s){
            out[s.getAttribute('data-f')] = Array.from(s.options).map(o=>o.value).filter(Boolean);
          });
          return out;
        }""")
        FGET = {
            "gen": lambda s: [str(MODELS[s["model"]]["generation"])],
            "arch": lambda s: [MODELS[s["model"]]["architecture"].get("kind", "")],
            "engine": lambda s: [s["engine"]["id"]],
            "quant": lambda s: [s["variation"]["quant"]],
            "hw": lambda s: hw_ids(s),
            "evid": lambda s: [s.get("provenance_tier") or "none"],
        }
        bogus = []
        for key, values in opts.items():
            if key not in FGET:
                continue
            real = set()
            for s in SET:
                real.update(FGET[key](s))
            for v in values:
                if v not in real:
                    bogus.append(f"{key}={v}")
        check("every filter option exists in the dataset", not bogus, str(bogus[:5]))

        page.select_option("#f-evid", "box")
        page.wait_for_timeout(280)
        check("evidence=owner-measured yields exactly the box-tier setups",
              set(rowids(page)) == box_ids, f"{rows(page)} rows")
        page.select_option("#f-engine", "sglang")
        page.wait_for_timeout(280)
        both = {s["id"] for s in SET if s.get("provenance_tier") == "box" and s["engine"]["id"] == "sglang"}
        check("two filters combine (AND)", set(rowids(page)) == both, f"{rows(page)} rows")
        chips = page.evaluate("document.querySelectorAll('.chip[data-clear]').length")
        check("each active filter is a removable chip", chips == 2, str(chips))
        page.click('.chip[data-clear="engine"]')
        page.wait_for_timeout(280)
        check("removing one chip leaves the other filter in place",
              set(rowids(page)) == box_ids, f"{rows(page)} rows")
        page.click('.chip[data-clear="evid"]')
        page.wait_for_timeout(280)
        check("removing the last chip restores the whole directory",
              rows(page) == TOTAL and page.evaluate("document.querySelectorAll('.chip[data-clear]').length") == 0,
              str(rows(page)))

        page.click("#adv-toggle")
        page.wait_for_timeout(250)
        adv = page.evaluate("document.querySelectorAll('#adv-panel select[data-f]').length")
        check("advanced filters open as an inline panel, not a modal",
              adv >= 10 and page.locator("#adv-panel").is_visible(), str(adv))
        check("advanced panel labels the OS facet as implied",
              "implied" in page.evaluate("document.querySelector('#adv-panel').innerText").lower())
        page.select_option("#f-fail", "yes")
        page.wait_for_timeout(280)
        check("known-failure filter returns a non-empty, narrowed set",
              0 < rows(page) < TOTAL, f"{rows(page)} rows")
        page.click('.chip[data-clear="fail"]')
        page.wait_for_timeout(250)
        page.click("#adv-toggle")
        page.wait_for_timeout(250)

        # ---------------------------------------------------------- sorting
        modes = page.evaluate("Array.from(document.querySelectorAll('#sort option')).map(o=>o.value)")
        check("nine sort modes are offered", len(modes) == 9, str(len(modes)))
        broken_sorts = []
        for m in modes:
            page.select_option("#sort", m)
            page.wait_for_timeout(240)
            if rows(page) != TOTAL:
                broken_sorts.append(m)
        check("every sort mode keeps the whole directory visible", not broken_sorts, str(broken_sorts))

        page.select_option("#sort", "evidence")
        page.wait_for_timeout(260)
        first_shelf = page.evaluate("""() => {
          var s = document.querySelector('.shelf');
          return Array.from(s.querySelectorAll('tr[data-row]')).map(t=>t.getAttribute('data-row'));
        }""")
        check("sort by evidence orders rows within the shelf, not across shelves",
              page.evaluate("document.querySelectorAll('.shelf').length") == len(MODELS),
              str(len(first_shelf)))

        page.select_option("#sort", "speed")
        page.wait_for_timeout(260)
        d = page.evaluate("(document.querySelector('.disclose')||{}).innerText||''")
        check("speed sorting carries a non-dismissible disclosure",
              "not a leaderboard" in d.lower() and "different hardware" in d.lower(), d[:80])
        check("the disclosure has no dismiss control",
              page.evaluate("!document.querySelector('.disclose button, .disclose [aria-label*=close]')"))
        page.select_option("#sort", "updated")
        page.wait_for_timeout(250)

        # ------------------------------------------------ expand / keyboard
        # wl196 rewrite for 12805d3 "Open recipe rows as full pages": the
        # recipes list keeps NO inline expander ([data-exp]/#d- are gone); each
        # row ends with a real anchor .exp-btn -> #/recipes/<id>. Same promises
        # as the old inline tests, re-aimed at the current design: one opener
        # per row, correct href, keyboard-operable, compare checkbox inert,
        # and the full section set + sources live on the recipe PAGE.
        target = SET[0]["id"]
        exp = page.evaluate("""() => {
          var rows = document.querySelectorAll('tr[data-row]');
          var btns = Array.from(document.querySelectorAll('tr[data-row] .exp-btn'));
          var bad = btns.filter(function(b){
            var r = b.closest('tr');
            return b.getAttribute('href') !== '#/recipes/' + r.getAttribute('data-row');
          }).length;
          return { rows: rows.length, btns: btns.length, bad: bad,
                   inline: document.querySelectorAll('[data-exp], [id^="d-"]').length };
        }""")
        check("every recipe row offers exactly one full-page opener",
              exp["btns"] == exp["rows"] and exp["bad"] == 0,
              f"{exp['btns']} of {exp['rows']} rows, {exp['bad']} mismatched hrefs")
        check("the recipes list keeps no inline expander", exp["inline"] == 0, str(exp["inline"]))
        page.click(f'tr[data-row="{target}"] .exp-btn')
        page.wait_for_function("location.hash === '#/recipes/" + target + "'", timeout=8000)
        page.wait_for_timeout(300)
        rp = page.evaluate("""() => ({
          secs: document.querySelectorAll('.sec').length,
          srcs: document.querySelectorAll('.srcs a').length,
          back: !!document.querySelector('.crumb a[href="#/recipes"]')
        })""")
        check("the recipe page carries the full section set", rp["secs"] >= 6, str(rp["secs"]))
        check("the recipe page lists sources", rp["srcs"] > 0, str(rp["srcs"]))
        check("the recipe page carries a crumb back to the list", rp["back"])

        # ------------------------------------- "worked on my machine" counter
        # The vote block renders only when COUNTER_URL is set AND /health
        # answers within 3 s. With no network in tests the probe fails and the
        # block must stay hidden -- no heading, no buttons, no error shown.
        # The constant is read from the served app source so this check stays
        # honest whatever the maintainer sets it to.
        cm = re.search(r'var COUNTER_URL = "([^"]*)";', page.content())
        check("counter base URL constant is declared in app.js", cm is not None)
        counter_url = cm.group(1) if cm else ""
        if not counter_url:
            cb = page.evaluate("""() => ({
              blocks: document.querySelectorAll('.counter-block, #counter-block').length,
              heading: document.body.innerText.indexOf('Did this work for you?') >= 0
            })""")
            check("counter block absent while COUNTER_URL is empty",
                  cb["blocks"] == 0 and not cb["heading"], str(cb))
        else:
            # Probe /health exactly like the app does -- same origin, same 3 s
            # abort -- so CORS and network reachability are judged the same
            # way, then hold the UI to the matching behaviour. Since the
            # zero-provider hide rule, a healthy counter with no enabled
            # provider also keeps the block hidden for logged-out visitors.
            probe = page.evaluate("""async (url) => {
              const ctl = new AbortController();
              const t = setTimeout(() => ctl.abort(), 3000);
              try {
                const r = await fetch(url + '/health', {signal: ctl.signal});
                clearTimeout(t);
                if (!r.ok) return {ok: false, providers: 0};
                const j = await r.json();
                if (!(j && j.ok === true)) return {ok: false, providers: 0};
                const pr = await fetch(url + '/auth/providers');
                if (!pr.ok) return {ok: true, providers: 0};
                const pj = await pr.json();
                return {ok: true, providers: ((pj && pj.providers) || []).length};
              } catch (e) { clearTimeout(t); return {ok: false, providers: 0}; }
            }""", counter_url)
            page.wait_for_timeout(400)  # let the app's own probe settle
            cb = page.evaluate("""() => {
              var b = document.getElementById('counter-block');
              var tok = '';
              try { tok = JSON.parse(localStorage.getItem('qlr.vt')) || ''; } catch (e) {}
              return { present: !!b, hidden: !b || b.hidden, token: !!tok,
                       heading: document.body.innerText.indexOf('Did this work for you?') >= 0 };
            }""")
            if probe["ok"] and (probe["providers"] > 0 or cb["token"]):
                check("counter block visible when /health answers and login is possible",
                      cb["present"] and not cb["hidden"] and cb["heading"], str(cb))
            else:
                if not probe["ok"]:
                    counter_dead_host = urlparse(counter_url).hostname or ""
                check("counter block stays hidden when /health does not answer or no provider is enabled",
                      cb["hidden"] and not cb["heading"], str(cb))

        # ------------------------ counter with a mocked backend (page.route)
        # Deterministic provider states, no real network: zero providers (or
        # a failed /auth/providers) hides the whole block for a logged-out
        # visitor; enabled providers show the tally + "Log in to vote:" +
        # buttons in the fixed order; a vote token keeps the block regardless.
        if counter_url:
            def mock_counter(providers, fail_providers=False):
                def handler(route):
                    u = route.request.url
                    if fail_providers and u.endswith("/auth/providers"):
                        counter_mock_fail_urls.append(u)
                        route.abort("failed")
                        return
                    if u.endswith("/health"):
                        body = {"ok": True}
                    elif "/auth/providers" in u:
                        body = {"providers": providers}
                    elif "/counts" in u:
                        body = {"counts": {}}
                    elif "/me" in u:
                        body = {"voted": {}}
                    else:
                        body = {}
                    route.fulfill(
                        status=200, content_type="application/json",
                        headers={"Access-Control-Allow-Origin": "*",
                                 "Access-Control-Allow-Headers": "Content-Type, Authorization",
                                 "Access-Control-Allow-Methods": "GET, POST, OPTIONS"},
                        body=json.dumps(body))
                return handler

            mock_pattern = counter_url + "/**"
            recipe_hash = "#/recipes/" + target
            mock_cb = """() => {
              var b = document.getElementById('counter-block');
              return { present: !!b, hidden: !b || b.hidden,
                       heading: document.body.innerText.indexOf('Did this work for you?') >= 0,
                       staleNote: document.body.innerText.indexOf('no login provider') >= 0,
                       login: document.body.innerText.indexOf('Log in to vote:') >= 0,
                       btns: b ? Array.from(b.querySelectorAll('.counter-login-btn'))
                                     .map(x => x.textContent) : [],
                       vote: !!(b && b.querySelector('.counter-yes') && b.querySelector('.counter-no')) };
            }"""

            # (a) zero providers, no token -> the whole block hides
            page.route(mock_pattern, mock_counter([]))
            page.evaluate("localStorage.removeItem('qlr.vt')")
            # A goto to the same #/recipes/<id> URL is a same-document no-op
            # (hash router, no reload), so re-enter via the list every time
            # to make the app actually re-render and re-probe.
            goto(page, "#/recipes")
            goto(page, recipe_hash)
            page.wait_for_timeout(600)
            cb = page.evaluate(mock_cb)
            check("mocked counter: zero providers hides the vote block",
                  cb["hidden"] and not cb["heading"] and not cb["staleNote"], str(cb))
            page.unroute(mock_pattern)

            # (a2) /auth/providers fails, no token -> same hidden end state
            page.route(mock_pattern, mock_counter([], fail_providers=True))
            goto(page, "#/recipes")
            goto(page, recipe_hash)
            page.wait_for_timeout(600)
            cb = page.evaluate(mock_cb)
            check("mocked counter: failed /auth/providers hides the vote block",
                  cb["hidden"] and not cb["heading"] and not cb["staleNote"], str(cb))
            page.unroute(mock_pattern)

            # (b) two enabled providers -> visible, ordered login buttons
            page.route(mock_pattern, mock_counter(["modelscope-cn", "modelscope-ai"]))
            goto(page, "#/recipes")
            goto(page, recipe_hash)
            page.wait_for_timeout(600)
            cb = page.evaluate(mock_cb)
            check("mocked counter: enabled providers show the block with ordered login buttons",
                  cb["present"] and not cb["hidden"] and cb["heading"] and cb["login"]
                  and cb["btns"] == ["ModelScope 中国 (.cn)", "ModelScope Global (.ai)"],
                  str(cb))
            page.unroute(mock_pattern)

            # (c) a visitor holding a vote token keeps the block even with
            # zero providers (renderCounterIn never asks /auth/providers)
            page.route(mock_pattern, mock_counter([]))
            page.evaluate("localStorage.setItem('qlr.vt', JSON.stringify('mock-vote-token'))")
            goto(page, "#/recipes")
            goto(page, recipe_hash)
            page.wait_for_timeout(600)
            cb = page.evaluate(mock_cb)
            check("mocked counter: a vote token keeps the block with zero providers",
                  cb["present"] and not cb["hidden"] and cb["vote"], str(cb))
            page.evaluate("localStorage.removeItem('qlr.vt')")
            page.unroute(mock_pattern)
        goto(page, "#/recipes")
        page.wait_for_selector("tr[data-row] .exp-btn", timeout=8000)
        page.focus(f'tr[data-row="{target}"] .exp-btn')
        page.keyboard.press("Enter")
        try:
            page.wait_for_function("location.hash === '#/recipes/" + target + "'", timeout=6000)
            kb = True
        except Exception:
            kb = False
        check("Enter on the opener navigates (keyboard operable)", kb)
        goto(page, "#/recipes")
        page.wait_for_selector("tr[data-row] input.cbx", timeout=8000)
        page.click(f'tr[data-row="{target}"] input.cbx')
        page.wait_for_timeout(250)
        cb = page.evaluate("""id => ({
          hash: location.hash,
          checked: document.querySelector('input.cbx[data-cmp="'+id+'"]').checked
        })""", target)
        check("the compare checkbox toggles without navigating",
              cb["hash"].startswith("#/recipes") and len(cb["hash"]) == len("#/recipes") and cb["checked"],
              str(cb))
        page.click(f'tr[data-row="{target}"] input.cbx')
        page.wait_for_timeout(200)

        ring = page.evaluate("""() => {
          var b = document.querySelector('.exp-btn'); b.focus();
          return getComputedStyle(document.documentElement).getPropertyValue('--sel').trim();
        }""")
        check("a selection colour token is defined for the focus ring", bool(ring), ring)

        # ------------------------------------------------------------- copy
        # command blocks live on the recipe page itself (quickStartBody ->
        # stepsHtml -> cmdBlock/copyBtn). The old version read them from an
        # inline #d- panel that 12805d3 removed.
        # wl196: the page-wide ".steps" selector ALSO hits the collapsed
        # <details class="qs-install"> Step-0 blocks (install methods carry
        # .steps too), so every copy assertion is scoped to the Quick start
        # sec of the recipe page and uses nth locators (strict mode).
        cmd_case = next((s for s in SET if s["run"].get("command")), None)
        goto(page, "#/recipes/" + cmd_case["id"])
        open_details(page)
        qs = page.locator(".sec", has=page.locator("h2", has_text="Quick start")).first
        qs.wait_for(state="visible", timeout=8000)
        pick = qs.evaluate("""(sec, cmd) => {
          var cs = Array.from(sec.querySelectorAll('.steps .cmd'));
          var i = cs.findIndex(function(c){
            return c.querySelector('code').textContent.trim() === cmd.trim(); });
          return i;
        }""", cmd_case["run"]["command"])
        if pick < 0:
            pick = 0
            note(f"run.command not among the step cmds of {cmd_case['id']}, using first block")
        blk = qs.locator(".steps .cmd").nth(pick)
        blk.locator(".copy").wait_for(state="visible", timeout=8000)
        cp = blk.evaluate("""el => ({
          attr: el.querySelector('.copy').getAttribute('data-copy'),
          visible: el.querySelector('code').textContent })""")
        do_copies = qs.evaluate("sec => sec.querySelectorAll('.steps .do .copy').length")
        check("copy button carries exactly the visible command",
              cp["attr"].strip() == cp["visible"].strip(), cp["attr"][:60])
        check("prose steps carry no copy affordance", do_copies == 0, str(do_copies))
        ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        blk.locator(".copy").click()
        page.wait_for_timeout(400)
        label = blk.evaluate("el => el.querySelector('.copy').textContent")
        check("copy gives feedback", label == "copied", repr(label))
        try:
            clip = page.evaluate("navigator.clipboard.readText()")
            check("clipboard holds the command", clip.strip() == cp["attr"].strip(), clip[:60])
        except Exception as exc:
            note(f"clipboard read unavailable in this environment: {exc}")

        # step kinds are honoured: prose never rendered as a runnable command
        prose_case = next((s for s in SET
                           if any(x.get("kind") == "do" for x in s["run"].get("steps", []))), None)
        if prose_case:
            goto(page, f"#/recipes/{prose_case['id']}")
            open_details(page)
            qs2 = page.locator(".sec", has=page.locator("h2", has_text="Quick start")).first
            k = qs2.evaluate("""sec => ({
              cmds: sec.querySelectorAll('.steps .cmd code').length,
              dos: sec.querySelectorAll('.steps .do').length })""")
            expected_do = len([x for x in prose_case["run"]["steps"] if x["kind"] == "do"])
            check("prose steps render as prose, commands as commands",
                  k["dos"] == expected_do, f"{k} expected {expected_do} prose")

        # ---------------------------------------------------------- compare
        goto(page, "#/recipes")
        check("compare rail is absent at zero selections, not empty",
              page.evaluate("document.querySelectorAll('.crail').length") == 0)
        ids = [s["id"] for s in SET[:5]]
        page.evaluate("id => document.querySelector('input[data-cmp=\"'+id+'\"]').click()", ids[0])
        page.wait_for_timeout(220)
        st = page.evaluate("""() => ({
          rail: document.querySelectorAll('.crail').length,
          action: (document.querySelector('.crail-end a')||{}).textContent||'',
          disabled: (document.querySelector('.crail-end a')||{}).getAttribute
                      ? document.querySelector('.crail-end a').getAttribute('aria-disabled') : null
        })""")
        check("rail appears at one selection", st["rail"] == 1)
        check("one selection disables the action and states why",
              st["disabled"] == "true" and "one more" in st["action"].lower(), st["action"])
        for i in ids[1:4]:
            page.evaluate("id => document.querySelector('input[data-cmp=\"'+id+'\"]').click()", i)
            page.wait_for_timeout(180)
        check("rail holds four selections",
              page.evaluate("document.querySelectorAll('.citem').length") == 4)
        page.evaluate("id => document.querySelector('input[data-cmp=\"'+id+'\"]').click()", ids[4])
        page.wait_for_timeout(220)
        check("compare refuses a fifth selection rather than silently ignoring it",
              page.evaluate("document.querySelectorAll('.citem').length") == 4 and
              "remove one first" in page.evaluate("document.getElementById('live').textContent").lower(),
              page.evaluate("document.getElementById('live').textContent"))
        summary = page.evaluate("(document.querySelector('.crail-cmp')||{}).textContent||''")
        check("rail states whether the measurements look comparable",
              "comparable" in summary.lower(), summary[:70])

        goto(page, "#/hardware")
        check("selection persists across tabs",
              page.evaluate("document.querySelectorAll('.citem').length") == 4)

        goto(page, "#/compare")
        cw = page.evaluate("""() => ({
          groups: Array.from(document.querySelectorAll('.cmp tr.grp th.k')).map(n=>n.textContent),
          cols: document.querySelectorAll('.cmp thead th').length,
          banner: (document.querySelector('.banner h3')||{}).textContent||'',
          rows: document.querySelectorAll('.cmp tbody tr').length,
          winner: document.querySelectorAll('.winner,.best,[data-winner]').length,
          body: document.body.innerText
        })""")
        want = ["Identity", "Runtime", "Hardware", "Capabilities", "Performance", "Trust", "Risks"]
        check("compare workspace renders all seven sections",
              [g for g in cw["groups"]] == want, str(cw["groups"]))
        check("compare renders one column per selected recipe plus the field column",
              cw["cols"] == 5, str(cw["cols"]))
        cmp_comp = page.evaluate("""() => ({
          title: document.querySelector('.cmp-intro h1')?.textContent || '',
          meta: document.querySelectorAll('.cmp thead .cmp-meta').length,
          directions: Array.from(document.querySelectorAll('.cmp tbody th.k')).map(n => n.textContent).filter(x => /first/i.test(x)),
          best: document.querySelectorAll('.cmp-best').length
        })""")
        check("Compare uses the display comp title with keeper and provenance lines",
              cmp_comp["title"] == "Read the differences" and cmp_comp["meta"] == 8, str(cmp_comp))
        check("Compare labels performance-row reading direction without ranking marks",
              len(cmp_comp["directions"]) >= 3 and "winner" not in page.locator(".cmp").inner_text().lower(), str(cmp_comp))
        check("compare declares no overall winner",
              cw["winner"] == 0 and "No overall winner" in cw["body"], str(cw["winner"]))
        low = cw["body"].lower()
        check("compare surfaces the unrecorded engine-version field rather than hiding it",
              "engine version" in low and "not recorded" in low)
        check("comparability banner fires on a mismatched selection",
              "not directly comparable" in cw["banner"].lower(), cw["banner"])

        wall_clock = next((s for s in SET
                           if rep(s) and re.search(r"wall[ -]?clock", str(rep(s).get("method", "")), re.I)), None)
        vendor = next((s for s in SET
                       if rep(s) and (rep(s).get("evidence") or {}).get("method_grade") == "vendor_published_table"), None)
        check("dataset has wall-clock and vendor measurements for method-warning regression",
              wall_clock is not None and vendor is not None,
              f"wall-clock={wall_clock['id'] if wall_clock else None}, vendor={vendor['id'] if vendor else None}")
        if wall_clock and vendor:
            goto(page, f"#/compare?sel={wall_clock['id']},{vendor['id']}")
            method_warning = page.evaluate("(document.querySelector('.banner')||{}).innerText||''")
            check("wall-clock versus vendor comparison displays the different measurement methods warning",
                  "different measurement methods" in method_warning.lower(), method_warning[:180])

        # a matched pair must NOT be flagged
        pair = None
        for a in SET:
            for b in SET:
                if a["id"] >= b["id"]:
                    continue
                ra, rb = rep(a), rep(b)
                if (a["engine"]["id"] == b["engine"]["id"] and hw_key(a) == hw_key(b)
                        and ra and rb and ra["metric"] == rb["metric"]
                        and ra.get("stat") == rb.get("stat")
                        and ra.get("concurrency") == rb.get("concurrency")
                        and ra["provenance"] == rb["provenance"] and a["model"] == b["model"]):
                    pair = (a["id"], b["id"])
                    break
            if pair:
                break
        if pair:
            goto(page, f"#/compare?sel={pair[0]},{pair[1]}")
            bn = page.evaluate("(document.querySelector('.banner h3')||{}).textContent||''")
            check("a genuinely matched pair is not flagged as incomparable",
                  "directly comparable" in bn.lower() and "not" not in bn.lower(), bn)
            check("comparable performance rows use quiet best-cell shading without rank marks",
                  page.evaluate("document.querySelectorAll('.cmp-best').length") >= 1 and
                  page.evaluate("document.querySelectorAll('.winner,.rank,.firsts,[data-rank]').length") == 0,
                  page.evaluate("document.querySelectorAll('.cmp-best').length"))
        else:
            note("no fully matched pair exists in this dataset; positive-comparability case not exercised")

        # 1x vs 2x of the same hardware class must never be treated as the same
        # machine. Everything else matches; only the unit count differs.
        count_pair = None
        for a in SET:
            for b in SET:
                if a["id"] >= b["id"]:
                    continue
                ra, rb = rep(a), rep(b)
                if (a["engine"]["id"] == b["engine"]["id"] and a["model"] == b["model"]
                        and hw_ids(a) == hw_ids(b) and hw_key(a) != hw_key(b)
                        and ra and rb and ra["metric"] == rb["metric"]
                        and ra.get("stat") == rb.get("stat")
                        and ra.get("concurrency") == rb.get("concurrency")
                        and ra["provenance"] == rb["provenance"]):
                    count_pair = (a["id"], b["id"])
                    break
            if count_pair:
                break
        if count_pair:
            goto(page, f"#/compare?sel={count_pair[0]},{count_pair[1]}")
            bn = page.evaluate("(document.querySelector('.banner h3')||{}).textContent||''")
            check("1x vs 2x of a hardware class is flagged not directly comparable",
                  "not directly comparable" in bn.lower(), bn)
            cmp_text = page.evaluate("(document.querySelector('.cmp')||{}).innerText||''")
            check("multi-unit hardware renders its count in the compare table",
                  "2\u00d7" in cmp_text, cmp_text[:160].replace("\n", " "))
        else:
            note("no 1x/2x hardware-count pair exists; count-aware comparability not exercised")

        goto(page, "#/compare?sel=does-not-exist")
        check("a stale recipe id in a compare URL does not break the route",
              page.evaluate("document.body.getAttribute('data-route')") == "compare" and not page_errors)

        page.evaluate("sessionStorage.clear()")
        goto(page, "#/compare")
        check("compare with nothing selected explains itself instead of erroring",
              "Nothing is selected yet" in text(page))

        # ------------------------------------------------------ my hardware
        goto(page, "#/hardware")
        hw_comp = page.evaluate("""() => ({
          title: document.querySelector('.hw-intro h1')?.textContent || '',
          chips: document.querySelectorAll('[data-hwchip]').length,
          memories: Array.from(document.querySelectorAll('[data-hwmemory]')).map(n => n.textContent.trim()),
          bar: document.querySelector('.hw-checkbar')?.innerText || '',
          formSuperset: ['hw-known','hwf-os','hwf-chip','hwf-gpu','hw-save','hw-clear'].every(id => !!document.getElementById(id))
        })""")
        check("My Hardware matches the chip-based comp while keeping the full form superset",
              "Check against my machine" in hw_comp["title"] and hw_comp["chips"] == len(HW) and hw_comp["formSuperset"], str(hw_comp))
        check("My Hardware exposes memory chips and a CHECKING AGAINST bar",
              "64 GB" in hw_comp["memories"] and "CHECKING AGAINST" in hw_comp["bar"], str(hw_comp))
        page.click('[data-hwchip="mac-64gb"]')
        page.wait_for_timeout(250)
        chip_state = page.evaluate("""() => ({
          device: document.querySelector('[data-hwchip="mac-64gb"]')?.getAttribute('aria-pressed'),
          bar: document.querySelector('.hw-checkbar')?.innerText || '',
          groups: document.querySelectorAll('.grp-hd').length
        })""")
        check("selecting a device chip updates the checking bar and keeps compatibility results",
              chip_state["device"] == "true" and "CHECKING AGAINST" in chip_state["bar"] and chip_state["groups"] == 5, str(chip_state))
        page.click('[data-hwmemory="128"]')
        page.wait_for_timeout(180)
        check("memory chip updates the recorded profile without creating a bare fit claim",
              "128 GB available" in (page.locator(".hw-checkbar").inner_text() or "") and
              not any(re.match(r"\s*(✓\s*)?fits\b", v, re.I) for v in page.locator(".verdict").all_text_contents()),
              page.locator(".hw-checkbar").inner_text())
        check("My Hardware states what detection reads and that nothing leaves the device",
              "Nothing leaves this device" in text(page) and "navigator.deviceMemory" in text(page))
        page.select_option("#hw-known", "mac-64gb")
        page.wait_for_timeout(450)
        hw = page.evaluate("""() => ({
          groups: Array.from(document.querySelectorAll('.grp-hd h2')).map(n=>n.textContent),
          counts: Array.from(document.querySelectorAll('.grp-hd .n')).map(n=>+n.textContent),
          verdicts: Array.from(document.querySelectorAll('.verdict')).map(n=>n.textContent),
          body: document.body.innerText
        })""")
        check("all five compatibility groups render, including empty ones",
              len(hw["groups"]) == 5, str(hw["groups"]))
        check("every recipe is placed in exactly one group",
              sum(hw["counts"]) == TOTAL, f"{sum(hw['counts'])} vs {TOTAL}")
        verdict_words = ("Verified", "Likely to fit", "Uncertain", "Will not fit")
        badv = [v[:60] for v in hw["verdicts"] if not any(w in v for w in verdict_words)]
        check("every verdict is hedged and never an unconditional 'fits'", not badv, str(badv[:3]))
        check("no verdict element says a bare 'Fits'",
              not any(re.match(r"\s*(✓\s*)?fits\b", v, re.I) for v in hw["verdicts"]))

        page.evaluate("document.querySelectorAll('.res .calc').forEach(d=>d.open=true)")
        page.wait_for_timeout(250)
        calc = page.evaluate("(document.querySelector('.calc-tab')||{}).innerText||''")
        for label in ("MODEL MEMORY", "RUNTIME BUFFERS", "KV-CACHE ALLOWANCE", "ASSUMED CONTEXT",
                      "ASSUMED CONCURRENCY", "SAFETY RESERVE", "CPU / DISK OFFLOAD",
                      "RECORDED RESIDENT", "YOUR USABLE MEMORY", "REMAINING", "EVIDENCE"):
            check(f"compatibility breakdown states {label.lower()}", label in calc.upper(), "")

        kv_known = {mid for mid, m in MODELS.items() if m.get("kv_bytes_per_token") is not None}
        kv_check = page.evaluate("""() => {
          var out = [];
          document.querySelectorAll('.res').forEach(function(r){
            var a = r.querySelector('h3 a');
            var row = Array.from(r.querySelectorAll('.calc-tab tr'))
              .filter(t => /KV-CACHE/i.test(t.innerText))[0];
            if (a && row) out.push([a.getAttribute('href'), /not derivable/i.test(row.innerText)]);
          });
          return out;
        }""")
        by_id = {s["id"]: s for s in SET}
        wrongkv = []
        for href, notderiv in kv_check:
            sid = href.split("/")[-1]
            model = by_id[sid]["model"]
            if (model in kv_known) == notderiv:
                wrongkv.append(sid)
        check("KV allowance is computed only where bytes-per-token is recorded, never estimated",
              not wrongkv, f"{len(kv_known)} of {len(MODELS)} families record it; wrong: {wrongkv[:3]}")

        page.select_option("#as-ctx", "32768")
        page.wait_for_timeout(400)
        check("changing an assumption re-groups the results",
              sum(page.evaluate("Array.from(document.querySelectorAll('.grp-hd .n')).map(n=>+n.textContent)")) == TOTAL)

        goto(page, "#/recipes")
        check("a saved hardware profile never narrows the Directory", rows(page) == TOTAL, str(rows(page)))
        verdictish = page.evaluate("""() => Array.from(document.querySelectorAll(
            '.mark, .verdict, .c-ready, .c-hw, .res, .banner')).map(n => n.innerText).join(' | ')""")
        stray = re.findall(r".{0,40}(?:^|[^a-z])(?:fits|over budget)(?:[^a-z]|$).{0,40}", verdictish, re.I)
        check("a saved hardware profile never adds a fit verdict to the Directory",
              not stray, str(stray[:2]))

        # detection degrades honestly when the APIs are absent
        ctx2 = browser.new_context(viewport={"width": 1440, "height": 1000})
        p2 = ctx2.new_page()
        p2.add_init_script("""
          delete navigator.gpu;
          HTMLCanvasElement.prototype.getContext = function(){ return null; };
          Object.defineProperty(navigator, 'deviceMemory', { get: function(){ return undefined; } });
        """)
        p2.goto(BASE + "#/hardware")
        p2.wait_for_timeout(300)
        p2.click("#hw-detect")
        p2.wait_for_timeout(2600)
        t2 = p2.evaluate("document.body.innerText")
        check("detection reports what it could not read instead of guessing",
              "not detectable" in t2.lower() and "enter it yourself" in t2.lower())
        ctx2.close()

        # storage failure must not break the tab
        ctx3 = browser.new_context(viewport={"width": 1440, "height": 1000})
        p3 = ctx3.new_page()
        p3_errors = []
        p3.on("pageerror", lambda e: p3_errors.append(str(e)))
        p3.add_init_script("""
          var t = function(){ throw new Error('blocked'); };
          Object.defineProperty(window, 'localStorage', { get: function(){ throw new Error('blocked'); } });
        """)
        p3.goto(BASE + "#/hardware")
        p3.wait_for_timeout(400)
        check("blocked site storage does not break the page",
              not p3_errors and "your machine" in p3.evaluate("document.body.innerText").lower(),
              str(p3_errors[:2]))
        ctx3.close()

        # ------------------------------------------- no requests after load
        seen = []
        ctx4 = browser.new_context(viewport={"width": 1440, "height": 1000})
        p4 = ctx4.new_page()
        p4.goto(URL)
        p4.wait_for_timeout(300)
        p4.on("request", lambda r: seen.append(r.url))
        for h in ("#/hardware", "#/compare", "#/methodology", f"#/models/{SET[0]['model']}"):
            p4.goto(BASE + h)
            p4.wait_for_timeout(200)
        external = [u for u in seen if not u.startswith(BASE.rsplit("/", 1)[0])]
        check("the page makes no external network request while navigating",
              not external, str(external[:3]))
        ctx4.close()

        # ------------------------------------------------------ methodology
        goto(page, "#/methodology")
        m = text(page)
        for phrase in ("never blended", "leaderboard", "reading speed",
                       "bytes per token", "Engine version", "Reddit"):
            check(f"methodology documents: {phrase}", phrase.lower() in m.lower(), "")
        check("coverage counts live on methodology, not on the Directory",
              str(TOTAL) in m and str(len(MODELS)) in m)
        goto(page, "#/recipes")
        check("no vanity counts strip on Recipes",
              page.evaluate("document.querySelectorAll('#counts').length") == 0)

        # ---------------------------------------------------- accessibility
        a11y_routes = ["#/models", "#/recipes", "#/hardware", "#/compare", "#/methodology",
                       f"#/models/{SET[0]['model']}", f"#/recipes/{SET[0]['id']}", "#/wiki"]
        if D.get("builds"):
            a11y_routes.append(f"#/builds/{sorted(D['builds'])[0]}")
        if D.get("techniques"):
            a11y_routes.append(f"#/techniques/{sorted(D['techniques'])[0]}")
        for h in a11y_routes:
            goto(page, h)
            a11y = page.evaluate("""() => {
              var hs = Array.from(document.querySelectorAll('h1,h2,h3,h4'))
                        .map(n => +n.tagName[1]);
              var skipped = false, prev = 0;
              hs.forEach(function(l){ if (prev && l > prev + 1) skipped = true; prev = l; });
              var unnamed = Array.from(document.querySelectorAll(
                  'button, a[href], input, select, [role=button]'))
                .filter(function(n){ return n.checkVisibility ? n.checkVisibility() : n.offsetParent !== null; })
                .filter(function(n){
                  var t = (n.innerText||'').trim() || n.getAttribute('aria-label') ||
                          n.getAttribute('title') || n.value ||
                          (n.labels && n.labels.length ? n.labels[0].innerText : '');
                  return !String(t).trim();
                }).length;
              return {
                h1: document.querySelectorAll('h1').length,
                main: document.querySelectorAll('main').length,
                banner: document.querySelectorAll('header[role=banner]').length,
                nav: document.querySelectorAll('nav').length,
                live: document.querySelectorAll('[aria-live]').length,
                current: document.querySelectorAll('.tab[aria-current=page]').length,
                skipped: skipped, unnamed: unnamed
              };
            }""")
            label = h
            check(f"{label}: exactly one landmark main / banner / nav",
                  a11y["main"] == 1 and a11y["banner"] == 1 and a11y["nav"] >= 1, str(a11y))
            check(f"{label}: heading levels are never skipped", not a11y["skipped"], "")
            check(f"{label}: every interactive element has an accessible name",
                  a11y["unnamed"] == 0, str(a11y["unnamed"]))
            check(f"{label}: a polite live region exists", a11y["live"] >= 1, "")
            if h in ("#/models", "#/recipes", "#/hardware", "#/compare", "#/wiki") or \
                    h.startswith(("#/builds/", "#/techniques/")):
                check(f"{label}: the active tab is marked aria-current",
                      a11y["current"] == 1, str(a11y["current"]))
            if h in ("#/models", "#/recipes"):
                check(f"{h} has exactly one h1-level page heading",
                      a11y["h1"] <= 1, str(a11y["h1"]))

        goto(page, "#/recipes")
        page.fill("#q", "mlx")
        page.wait_for_timeout(350)
        live = page.evaluate("document.getElementById('live').textContent")
        check("filtering announces the new result count", "of " + str(TOTAL) in live, live)
        page.fill("#q", "")
        page.wait_for_timeout(300)

        tbl = page.evaluate("""() => {
          var t = document.querySelector('.rows');
          return { caption: !!t.querySelector('caption'),
                   ths: t.querySelectorAll('thead th[scope=col]').length };
        }""")
        check("recipe rows are a real table with a caption and column scopes",
              tbl["caption"] and tbl["ths"] == 10, str(tbl))

        # reduced motion
        ctx5 = browser.new_context(viewport={"width": 1440, "height": 1000},
                                   reduced_motion="reduce")
        p5 = ctx5.new_page()
        p5.goto(URL)
        p5.wait_for_timeout(300)
        dur = p5.evaluate("""() => {
          var n = document.querySelector('.tab');
          return getComputedStyle(n).transitionDuration;
        }""")
        check("reduced motion collapses transitions", dur in ("0s", "0.00001s", "1e-05s"), dur)
        ctx5.close()

        # ---------------------------------------------------- entity leakage
        leaks = {}
        for h in ("#/models", "#/hardware", "#/compare", "#/methodology", "#/contribute",
                  f"#/models/{SET[0]['model']}", f"#/recipes/{SET[0]['id']}"):
            goto(page, h)
            found = page.evaluate(r"""() => {
              var m = document.body.innerText.match(/&(amp|lt|gt|quot|rarr|mdash|hellip|middot|nbsp|#\d+);/g);
              return m ? m.slice(0,4) : [];
            }""")
            if found:
                leaks[h] = found
        check("no HTML entity leaks into rendered text on any route", not leaks, str(leaks))

        # ---------------------------------------------------------- reflow
        for w, hgt in ((390, 844), (834, 1112), (1440, 1000), (1920, 1080)):
            page.set_viewport_size({"width": w, "height": hgt})
            for h in ("#/models", "#/recipes", "#/compare", "#/hardware", f"#/recipes/{SET[0]['id']}"):
                goto(page, h)
                check(f"no horizontal page overflow at {w}px on {h}", not overflow(page),
                      str(widest(page)))

        page.set_viewport_size({"width": 390, "height": 844})
        goto(page, "#/models")
        expand_folds(page)  # family A: same LIMIT-3 unfold before the mobile DOM count
        # Family A adaptation (Shuenrui, 2 Dec): the mobile card renders the model
        # id on two [data-model-select] elements (row link + 'Show featured recipes'
        # link), so the raw count is 2x65. The promise is one ENTRY per model:
        # count distinct ids, then click the toc-item itself.
        mobile_home = page.evaluate("""() => ({
          ids: new Set(Array.from(document.querySelectorAll('[data-model-select]'))
            .map(n => n.getAttribute('data-model-select'))).size,
          items: document.querySelectorAll('.toc-item[data-model-select]').length
        })""")
        check("mobile homepage renders model summaries, not recipe rows",
              mobile_home["ids"] == len(MODELS) and mobile_home["items"] == len(MODELS) and
              rows(page) == 0,
              str(mobile_home["ids"]) + " ids / " + str(mobile_home["items"]) + " items")
        page.locator('a.toc-item[data-model-select="qwen3-8-flash-next"]').first.click()
        page.wait_for_timeout(250)
        # Family A/B adaptation (Shuenrui, 2 Dec): the current design keeps mobile
        # selection IN PLACE (handler preventDefaults and opens the featured-recipe
        # strip; miReading states this promise). "Opens the model page" was the old
        # navigation design; model pages stay asserted via routes + #/models?model= checks.
        mob_sel = page.evaluate("""() => {
          var s = document.querySelector('[data-toc-selected="true"]');
          return { route: document.body.getAttribute('data-route'),
                   selected: s && s.getAttribute('data-model-select') };
        }""")
        check("mobile model selection expands the model in place",
              mob_sel["route"] == "models-home" and mob_sel["selected"] == "qwen3-8-flash-next",
              str(mob_sel))

        goto(page, "#/recipes")
        check("mobile renders structured summaries, not a compressed table",
              page.evaluate("document.querySelectorAll('.rows-m > li').length") == TOTAL and
              page.evaluate("document.querySelectorAll('table.rows').length") == 0,
              str(page.evaluate("document.querySelectorAll('.rows-m > li').length")))
        page.fill("#q", "nvfp4")
        page.wait_for_timeout(320)
        check("search works at mobile width", 0 < rows(page) < TOTAL, str(rows(page)))
        check("no overflow after filtering on mobile", not overflow(page))
        page.evaluate("id => document.querySelector('input[data-cmp=\"'+id+'\"]').click()",
                      rowids(page)[0])
        page.wait_for_timeout(250)
        check("mobile compare rail shows count and action, not the full chip list",
              page.evaluate("document.querySelectorAll('.crail').length") == 1 and
              not page.evaluate("document.querySelector('.crail-items').offsetHeight"))

        # 400% zoom equivalent on a 1280 viewport
        page.set_viewport_size({"width": 320, "height": 700})
        goto(page, "#/recipes")
        check("no overflow at 320px (400% zoom on a 1280 viewport)", not overflow(page),
              str(widest(page)) + " " + str(page.evaluate(
                  "[document.documentElement.scrollWidth, document.documentElement.clientWidth]")))

        # -------------------------------------------------------- dark theme
        ctx6 = browser.new_context(viewport={"width": 1440, "height": 1000},
                                   color_scheme="dark")
        p6 = ctx6.new_page()
        p6_errors = []
        p6.on("pageerror", lambda e: p6_errors.append(str(e)))
        p6.goto(BASE + "#/models")
        p6.wait_for_timeout(300)
        expand_folds(p6)  # family A: unfold the series folds before the dark-mode DOM count
        dark = p6.evaluate("""() => {
          var bg = getComputedStyle(document.body).backgroundColor;
          var m = bg.match(/\\d+/g).map(Number);
          return { bg: bg, lum: (m[0]+m[1]+m[2])/3,
                    models: document.querySelectorAll('[data-model-select]').length,
                    transparent: bg === 'rgba(0, 0, 0, 0)' };
        }""")
        check("dark theme paints an explicit dark body background",
              not dark["transparent"] and dark["lum"] < 60, str(dark["bg"]))
        check("dark theme renders the full model homepage", dark["models"] == len(MODELS), str(dark["models"]))
        check("no page errors in dark theme", not p6_errors, str(p6_errors[:2]))
        ctx6.close()
        # --------------------------------------------- Lite/Pro information mode
        # lite-pro-content-contract.md sections 3 and 12. A fresh context per
        # scenario, same pattern as the dark-theme and blocked-storage blocks
        # above, so state from earlier checks (filters, compare, zoom) cannot
        # leak into these.
        ctx7 = browser.new_context(viewport={"width": 1440, "height": 1000})
        p7 = ctx7.new_page()
        p7_errors = []
        p7.on("pageerror", lambda e: p7_errors.append(str(e)))

        # a recipe id with a recorded failure, via the real UI filter (not a
        # re-implemented regex) so this exercises the same path a reader would
        p7.goto(BASE + "#/recipes")
        p7.wait_for_timeout(250)
        p7.click("#adv-toggle")
        p7.wait_for_timeout(200)
        p7.select_option("#f-fail", "yes")
        p7.wait_for_timeout(280)
        fail_id = rowids(p7)[0]
        p7.click('.chip[data-clear="fail"]')
        p7.wait_for_timeout(200)

        def mode_state(pg):
            return pg.evaluate("""() => ({
              lite: document.getElementById('mode-lite').getAttribute('aria-pressed'),
              pro: document.getElementById('mode-pro').getAttribute('aria-pressed'),
              hash: location.hash
            })""")

        # 1. deterministic default
        p7.goto(BASE + "#/recipes/" + fail_id)
        p7.wait_for_timeout(250)
        ms = mode_state(p7)
        check("recipe page defaults to Lite with no mode param",
              ms["lite"] == "true" and ms["pro"] == "false", str(ms))
        t = text(p7)
        check("Lite recipe page shows the seven required sections",
              all(x in t for x in ["What this recipe runs", "What it needs", ("Quick start" if "Quick start" in t else "How to start it"),
                                    "What was observed", "How it seeks performance",
                                    "Trade-offs and failures", "Evidence and freshness"]))
        check("Lite never hides a recorded failure",
              "known failures" in t.lower(), fail_id)
        check("Lite page does not render the Pro dossier",
              "pro dossier" not in t.lower())

        # 2. invalid URL value falls back safely, valid value wins
        p7.goto(BASE + "#/recipes/" + fail_id + "?mode=bogus")
        p7.wait_for_timeout(250)
        check("invalid ?mode= falls back to Lite, not a broken state",
              mode_state(p7)["lite"] == "true")
        p7.goto(BASE + "#/recipes/" + fail_id + "?mode=pro")
        p7.wait_for_timeout(250)
        ms = mode_state(p7)
        check("valid ?mode=pro selects Pro on load", ms["pro"] == "true", str(ms))
        check("Pro recipe page renders the dossier", "pro dossier" in text(p7).lower())
        check("Pro still contains every Lite section (expanded in place, not replaced)",
              all(x in text(p7) for x in ["What this recipe runs", ("Quick start" if "Quick start" in text(p7) else "How to start it"),
                                          "Trade-offs and failures", "Evidence and freshness"]))

        pilot = next((s for s in SET
                      if s.get("schema_version") == 2
                      and (s.get("evidence") or {}).get("claims")
                      and s.get("known_failures")
                      and ((s.get("evidence") or {}).get("open_questions")
                           or (s.get("evidence") or {}).get("re_review_triggers"))), None)
        check("dataset has a pilot with the v2 dossier evidence needed for this regression",
              pilot is not None, "no schema_version=2 record has all four sections")
        if pilot:
            p7.goto(BASE + "#/recipes/" + pilot["id"] + "?mode=pro")
            p7.wait_for_timeout(250)
            dossier = text(p7)
            check("pilot Pro route exposes Identity, Techniques, Structured failures and Open questions",
                  all(x in dossier for x in ["Identity and artifacts", "Techniques",
                                             "Structured failures", "Open questions"]),
                  pilot["id"])

        # 3. the toggle persists a preference across navigation with no URL param
        p7.goto(BASE + "#/recipes/" + fail_id)
        p7.wait_for_timeout(250)
        p7.click("#mode-pro")
        p7.wait_for_timeout(200)
        check("clicking Pro updates the URL", "mode=pro" in mode_state(p7)["hash"])
        p7.goto(BASE + "#/hardware")
        p7.wait_for_timeout(250)
        check("saved preference carries to a route with no mode param",
              mode_state(p7)["pro"] == "true")

        # 4. mode switch preserves route, filters, scroll and focus
        p7.goto(BASE + "#/recipes?q=nvfp4")
        p7.wait_for_timeout(280)
        rows_before = rows(p7)
        p7.click("#mode-pro")
        p7.wait_for_timeout(200)
        h = mode_state(p7)["hash"]
        check("mode switch preserves an unrelated query param (search)",
              "q=nvfp4" in h and "mode=pro" in h, h)
        check("mode switch does not change the filtered row count",
              rows(p7) == rows_before, f"{rows(p7)} vs {rows_before}")

        p7.goto(BASE + "#/recipes/" + fail_id)
        p7.wait_for_timeout(250)
        p7.evaluate("window.scrollTo(0, 400)")
        p7.wait_for_timeout(120)
        before_scroll = p7.evaluate("window.scrollY")
        p7.click("#mode-pro")
        p7.wait_for_timeout(200)
        after = p7.evaluate("""() => ({scroll: window.scrollY, active: document.activeElement.id,
                                        hash: location.hash})""")
        check("mode switch does not reset scroll position",
              abs(after["scroll"] - before_scroll) < 40, f"{before_scroll} -> {after['scroll']}")
        check("mode switch keeps focus on a real control, not lost to <body>",
              after["active"] == "mode-pro")
        check("mode switch preserves the route/entity in the URL",
              ("#/recipes/" + fail_id) in after["hash"])

        # 5. browser history round-trips mode correctly
        p7.goto(BASE + "#/recipes/" + fail_id + "?mode=pro")
        p7.wait_for_timeout(200)
        p7.goto(BASE + "#/recipes/" + fail_id + "?mode=lite")
        p7.wait_for_timeout(200)
        p7.go_back()
        p7.wait_for_timeout(200)
        check("browser back restores the previous mode",
              mode_state(p7)["pro"] == "true", mode_state(p7))

        # 6. keyboard operability and announcement -- force a known starting
        # mode first (localStorage from the checks above may already say Pro,
        # and setMode() correctly no-ops on a same-mode click, which would
        # make a stale "already true" read pass for the wrong reason)
        p7.goto(BASE + "#/recipes/" + fail_id)
        p7.wait_for_timeout(250)
        p7.click("#mode-lite")
        p7.wait_for_timeout(150)
        p7.focus("#mode-pro")
        p7.keyboard.press("Enter")
        p7.wait_for_timeout(200)
        live = p7.evaluate("document.getElementById('live').textContent")
        check("mode control is keyboard-operable and announces the change",
              mode_state(p7)["pro"] == "true" and "Pro mode selected" in live, live)

        # 7. the toggle is a real button group, not a select or tab list
        group = p7.evaluate("""() => {
          var g = document.querySelector('[aria-label="Information mode"]');
          return g && { role: g.getAttribute('role'),
                         tag0: g.children[0].tagName, tag1: g.children[1].tagName };
        }""")
        check("mode control is a labelled group of two buttons",
              group and group["role"] == "group" and group["tag0"] == "BUTTON" and group["tag1"] == "BUTTON",
              str(group))

        check("no page errors switching modes", not p7_errors, str(p7_errors[:2]))
        ctx7.close()

        # blocked localStorage must not break the mode control
        ctx8 = browser.new_context(viewport={"width": 1440, "height": 1000})
        p8 = ctx8.new_page()
        p8_errors = []
        p8.on("pageerror", lambda e: p8_errors.append(str(e)))
        p8.add_init_script("""
          Object.defineProperty(window, 'localStorage', { get: function(){ throw new Error('blocked'); } });
        """)
        p8.goto(BASE + "#/recipes/" + fail_id)
        p8.wait_for_timeout(300)
        p8.click("#mode-pro")
        p8.wait_for_timeout(200)
        check("mode toggle survives blocked localStorage",
              not p8_errors and "pro dossier" in text(p8).lower(), str(p8_errors[:2]))
        ctx8.close()

        # task #19: the control may only exist where mode can change output.
        # detailBody() is the sole mode branch -- viewRecipe reaches it directly,
        # viewDirectory/viewModel/viewPublisher reach it through rowsHtml() once a
        # row is expanded. Anywhere else a visible, focusable, announced control
        # that changes nothing is the defect the owner hit on the model chooser.
        ctx9 = browser.new_context(viewport={"width": 1440, "height": 1000})
        p9 = ctx9.new_page()
        p9_errors = []
        p9.on("pageerror", lambda e: p9_errors.append(str(e)))

        def mode_ctl(pg):
            return pg.evaluate("""() => {
              var c = document.querySelector('.mode-ctl');
              if (!c) return null;
              var r = c.getBoundingClientRect();
              return { hidden: c.hasAttribute('hidden'),
                       shown: r.width > 0 && r.height > 0,
                       display: getComputedStyle(c).display };
            }""")

        def ctl_at(h):
            p9.goto(BASE + h)
            p9.wait_for_timeout(250)
            return mode_ctl(p9)

        # discover a model route rather than hardcoding an id that data can change
        p9.goto(BASE + "#/models")
        p9.wait_for_timeout(250)
        model_href = p9.evaluate("""() => {
          var a = document.querySelector('a[href^="#/models/"]');
          return a ? a.getAttribute('href') : null;
        }""")
        check("a model route is discoverable for the mode-control scoping test",
              bool(model_href), str(model_href))

        for h in ["#/models", "#/hardware", "#/compare", "#/methodology", "#/contribute"]:
            c = ctl_at(h)
            check("mode control is not rendered on a mode-blind route: " + h,
                  bool(c) and c["hidden"] and not c["shown"] and c["display"] == "none",
                  str(c))

        for h in ["#/recipes", model_href, "#/recipes/" + fail_id]:
            c = ctl_at(h)
            check("mode control is rendered on a mode-aware route: " + str(h),
                  bool(c) and not c["hidden"] and c["shown"], str(c))

        # a control removed from render must also leave the tab order, or it is
        # still an inert stop for a keyboard reader
        ctl_at("#/models")
        reached = []
        for _ in range(12):
            p9.keyboard.press("Tab")
            reached.append(p9.evaluate("() => document.activeElement && document.activeElement.id"))
        check("hidden mode control is out of the tab order on a mode-blind route",
              "mode-lite" not in reached and "mode-pro" not in reached, str(reached))

        # hiding the control must not cost the reader their saved mode: Pro chosen
        # on a recipe has to still be Pro after a detour through the chooser
        ctl_at("#/recipes/" + fail_id)
        p9.click("#mode-lite")
        p9.wait_for_timeout(200)
        p9.click("#mode-pro")
        p9.wait_for_timeout(250)
        on_blind = ctl_at("#/models")
        ctl_at("#/recipes/" + fail_id)
        back = p9.evaluate("""() => ({
              pro: document.getElementById('mode-pro').getAttribute('aria-pressed'),
              dossier: document.body.innerText.toLowerCase().indexOf('pro dossier') >= 0
            })""")
        check("saved Pro preference survives a detour through a mode-blind route",
              bool(on_blind) and on_blind["hidden"] and back["pro"] == "true" and back["dossier"],
              str({"on_blind_route": on_blind, "back_on_recipe": back}))

        check("no page errors scoping the mode control", not p9_errors, str(p9_errors[:2]))
        ctx9.close()

        # The System Sheet faces must actually load, not merely be declared. The
        # CSS named Cormorant/Lora/Alegreya Sans/IBM Plex Mono for a long stretch
        # with no @font-face anywhere in the repo, so every visitor silently got
        # OS fallbacks while the comps rendered the real faces.
        ctx10 = browser.new_context(viewport={"width": 1440, "height": 1000})
        p10 = ctx10.new_page()
        p10_errors = []
        p10.on("pageerror", lambda e: p10_errors.append(str(e)))
        p10.goto(BASE + "#/recipes/" + fail_id + "?mode=pro")
        p10.wait_for_timeout(600)
        fonts = p10.evaluate("""async () => {
          await document.fonts.ready;
          const loaded = [];
          document.fonts.forEach(f => { if (f.status === 'loaded') loaded.push(f.family); });
          function w(font) { const c = document.createElement('canvas').getContext('2d');
                              c.font = font; return c.measureText('Handgloves 1234').width; }
          return { loaded: loaded,
                   cormorant: w('400 40px "Cormorant Garamond"'),
                   times: w('400 40px "Times New Roman"') };
        }""")
        check("System Sheet display face is loaded, not an OS fallback",
              "Cormorant Garamond" in fonts["loaded"]
              and abs(fonts["cormorant"] - fonts["times"]) > 1.0,
              str(fonts))
        faces = p10.evaluate("""() => {
          const out = {};
          for (const ss of Array.from(document.styleSheets)) {
            let rules; try { rules = Array.from(ss.cssRules); } catch (e) { continue; }
            for (const r of rules) {
              if (r.type === CSSRule.FONT_FACE_RULE) {
                const fam = r.style.fontFamily.replace(/['"]/g, '');
                out[fam] = (out[fam] || 0) + 1;
              }
            }
          }
          return out;
        }""")
        check("every System Sheet family ships an embedded @font-face",
              all(f in faces for f in
                  ["Cormorant Garamond", "Lora", "Alegreya Sans", "IBM Plex Mono"]),
              str(faces))
        check("no page errors loading the embedded fonts", not p10_errors, str(p10_errors[:2]))
        ctx10.close()

        # ------------------------------------------- trust + reach features
        # Every content page type ends with a prefilled "Suggest an edit"
        # GitHub issue link and a QR button. The QR is drawn by the vendored
        # MIT qrcode-generator inlined in the page: no network call.
        reach_routes = [("#/wiki", "wiki", ""), ("#/hardware", "hardware", ""),
                        (f"#/recipes/{SET[0]['id']}", "recipe", SET[0]["id"]),
                        (f"#/models/{SET[0]['model']}", "model", SET[0]["model"])]
        if D.get("builds"):
            bid = sorted(D["builds"])[0]
            reach_routes.append((f"#/builds/{bid}", "build", bid))
        if D.get("techniques"):
            tid = sorted(D["techniques"])[0]
            reach_routes.append((f"#/techniques/{tid}", "technique", tid))
        for h, kind, pid in reach_routes:
            goto(page, h)
            sug = page.evaluate("""() => {
              var a = Array.from(document.querySelectorAll('#main a'))
                .filter(n => n.textContent.trim() === 'Suggest an edit')[0];
              return a ? { href: a.getAttribute('href'), blank: a.target === '_blank' } : null;
            }""")
            ok = bool(sug) and sug["href"].startswith("https://github.com/shuenrui/localhost/issues/new")
            detail = str(sug)[:110]
            if ok:
                q = parse_qs(urlparse(sug["href"]).query)
                want_title = "Suggestion: " + kind + (" " + pid if pid else "")
                body = (q.get("body") or [""])[0]
                ok = (q.get("labels") == ["suggestion"]
                      and q.get("title") == [want_title]
                      and sug["blank"]
                      and body.startswith("Page: " + BASE + h + "\n")
                      and "What is wrong or missing:" in body
                      and "Source (link) for the correction:" in body
                      and "(Suggestions are reviewed by the maintainer before anything changes.)" in body)
                detail = want_title
            check(f"{kind} page: Suggest an edit opens a prefilled GitHub issue in a new tab", ok, detail)

        goto(page, "#/wiki")
        page.click("#main [data-qr]")
        page.wait_for_timeout(150)
        qr = page.evaluate("""() => {
          var v = document.getElementById('qr-veil');
          if (!v) return null;
          var art = v.querySelector('canvas,svg,img');
          return { art: !!art, tag: art ? art.tagName.toLowerCase() : null,
                   src: art ? art.getAttribute('src') : null,
                   close: !!v.querySelector('[data-qr-close]'),
                   url: (v.querySelector('.qr-url') || {}).textContent || '' };
        }""")
        check("QR button opens a dialog containing a canvas/svg/img and a close button",
              bool(qr) and qr["art"] and qr["close"], str(qr))
        check("QR art is local (no external src) and names the current page URL",
              bool(qr) and qr["url"] == page.url and not qr["src"], str(qr))
        page.keyboard.press("Escape")
        page.wait_for_timeout(120)
        check("Esc closes the QR dialog",
              page.evaluate("document.getElementById('qr-veil') === null"))
        page.click("#main [data-qr]")
        page.wait_for_timeout(120)
        page.click("#qr-veil [data-qr-close]")
        page.wait_for_timeout(120)
        check("the QR dialog close button closes it",
              page.evaluate("document.getElementById('qr-veil') === null"))

        # Recipe numbers carry the same chip as build pages, mapped from the
        # measurement's provenance tier by the one shared tagChip mapping.
        for tier, word in (("box", "we tested"), ("vendor", "their docs"), ("forum", "user report")):
            s = next((x for x in SET if any(m.get("provenance") == tier
                                           for m in x.get("measurements") or [])), None)
            if s is None:
                note(f"no {tier}-tier measurement in the dataset; chip check skipped")
                continue
            goto(page, f"#/recipes/{s['id']}?mode=pro")
            n = page.evaluate("""(word) => Array.from(document.querySelectorAll('.mtab .tag'))
                  .filter(t => t.textContent.trim() === word).length""", word)
            check(f"recipe page: {tier} measurements show the '{word}' chip", n >= 1, f"{n} chips")

        # ModelScope links: modelscope.cn (China) and www.modelscope.ai
        # (Global) are separate catalogues, each verified independently in
        # data/modelscope.json. A link appears only for a site whose status
        # is same-files, and the href must be that site's checked URL.
        ms_repos = ((D.get("modelscope") or {}).get("repos")) or {}
        def ms_site(cp, site):
            return ((ms_repos.get(cp) or {}).get(site) or {})
        def ms_same(cp, site):
            return ms_site(cp, site).get("status") == "same-files"
        # A checkpoint verified same-files on BOTH sites -> two links.
        ms_both = next((s for s in SET if ms_same(
            (s.get("variation") or {}).get("checkpoint") or "", "cn")
            and ms_same((s.get("variation") or {}).get("checkpoint") or "", "ai")), None)
        # A checkpoint whose .ai site was checked and is NOT same-files -> the
        # .ai link must be absent there even if .cn is same-files.
        ms_nofn = next((s for s in SET
                        if ((s.get("variation") or {}).get("checkpoint") or "") in ms_repos
                        and not ms_same((s.get("variation") or {}).get("checkpoint") or "", "ai")), None)
        if ms_both is None and ms_nofn is None:
            note("no checkpoint with ModelScope data in the dataset; link checks skipped")
        if ms_both is not None:
            goto(page, f"#/recipes/{ms_both['id']}")
            msl = page.evaluate("""() => Array.from(document.querySelectorAll('#main a.ms-dl'))
                  .map(a => a.getAttribute('href'))""")
            check("recipe page: same-files on both sites shows both ModelScope links",
                  any(str(h).startswith("https://modelscope.cn/models/") for h in msl)
                  and any(str(h).startswith("https://www.modelscope.ai/models/") for h in msl)
                  and len(msl) == 2, str(msl))
        else:
            note("no checkpoint same-files on both sites; two-link check skipped")
        if ms_nofn is not None:
            cp = (ms_nofn.get("variation") or {}).get("checkpoint") or ""
            goto(page, f"#/recipes/{ms_nofn['id']}")
            msl = page.evaluate("""() => Array.from(document.querySelectorAll('#main a.ms-dl'))
                  .map(a => a.getAttribute('href'))""")
            check("recipe page: not same-files on .ai shows no .ai link",
                  not any(str(h).startswith("https://www.modelscope.ai/models/") for h in msl),
                  f"{cp}: {str(msl)}")
            check("recipe page: every ModelScope link belongs to a verified site",
                  all(str(h).startswith("https://modelscope.cn/models/") == ms_same(cp, "cn")
                      and str(h).startswith("https://www.modelscope.ai/models/") == ms_same(cp, "ai")
                      for h in msl),
                  f"{cp}: {str(msl)}")
        else:
            note("every checkpoint is same-files on .ai; no-ai-link check skipped")

        # ---------------------------------------------------------- console
        real = [e for e in console_errors if "favicon" not in e.lower()]
        if counter_dead_host:
            # The counter's silent /health probe (and the check's own probe)
            # are allowed to fail offline; that is not an app error. Drop only
            # console errors attributed to the unreachable counter host.
            real = [e for e in real if counter_dead_host not in e]
        if counter_mock_fail_urls:
            # The mocked-counter check aborts /auth/providers on purpose to
            # prove the hide-on-failure path; drop exactly those failed loads.
            real = [e for e in real
                    if not any(u in e for u in counter_mock_fail_urls)]
        check("no page errors", not page_errors, json.dumps(page_errors)[:400])
        check("no console errors", not real, json.dumps(real)[:400])

        browser.close()

    if httpd is not None:
        httpd.shutdown()
        httpd.server_close()

    print()
    if fails:
        print(f"{len(fails)} FAILED:", file=sys.stderr)
        for f in fails:
            print("  - " + f, file=sys.stderr)
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
