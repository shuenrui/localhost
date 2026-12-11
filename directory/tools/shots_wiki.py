#!/usr/bin/env python3
"""Screenshots of the wiki entity pages for the owner's review (SR-629 2a/2b).

Serves directory/site_pages on 127.0.0.1:8848 and writes PNGs into
site_pages/_review/ (the folder the build keeps across rebuilds and that is
excluded from publishing). Sizes are viewports, not full-page captures, so a
file name says exactly what was rendered; the "-full" variants show the whole
page for reading.

Usage:
    PLAYWRIGHT_CHROMIUM=/usr/bin/chromium python3 directory/tools/shots_wiki.py
    # optional: name shot stems to shoot only those (skips the stub probe)
    PLAYWRIGHT_CHROMIUM=/usr/bin/chromium python3 directory/tools/shots_wiki.py start-1440
"""

from __future__ import annotations

import functools
import http.server
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))          # directory/tools
ROOT = os.path.dirname(HERE)                               # directory
SITE = os.path.join(ROOT, "site_pages")
OUT = os.path.join(SITE, "_review")
PORT = 8848
BASE = "http://127.0.0.1:%d" % PORT

DESK = {"width": 1440, "height": 900}
PHONE = {"width": 390, "height": 844}

# (file stem, path, viewport, theme, full page)
SHOTS = [
    ("model-qwen3-6-35b-a3b-1440x900-light", "/models/qwen3-6-35b-a3b/", DESK, "light", False),
    ("model-qwen3-6-35b-a3b-1440x900-dark", "/models/qwen3-6-35b-a3b/", DESK, "dark", False),
    ("recipe-userrepgen-4b-q4-k-m-llama-cpp-bartowski-1440x900-light",
     "/recipes/userrepgen-4b-q4-k-m-llama-cpp-bartowski/", DESK, "light", False),
    ("model-qwen3-8-27b-1440x900-light", "/models/qwen3-8-27b/", DESK, "light", False),
    ("model-qwen3-6-35b-a3b-390x844-light", "/models/qwen3-6-35b-a3b/", PHONE, "light", False),
    ("model-qwen3-6-35b-a3b-1440x900-light-full", "/models/qwen3-6-35b-a3b/", DESK, "light", True),
    ("recipe-userrepgen-4b-q4-k-m-llama-cpp-bartowski-1440x900-light-full",
     "/recipes/userrepgen-4b-q4-k-m-llama-cpp-bartowski/", DESK, "light", True),
    # SR-629 part 2b: machine and build pages in the same look.
    ("hardware-dgx-spark-1440x900-light", "/hardware/dgx-spark/", DESK, "light", False),
    ("hardware-dgx-spark-1440x900-dark", "/hardware/dgx-spark/", DESK, "dark", False),
    ("hardware-dgx-spark-390x844-light", "/hardware/dgx-spark/", PHONE, "light", False),
    ("hardware-gpu-8gb-1440x900-light", "/hardware/gpu-8gb/", DESK, "light", False),
    ("builds-atlas-1440x900-light", "/builds/atlas/", DESK, "light", False),
    # SR-629 part 2c/2d: publisher and technique pages in the same look.
    ("publisher-qwen-1440x900-light", "/publishers/qwen/", DESK, "light", False),
    ("publisher-qwen-390x844-light", "/publishers/qwen/", PHONE, "light", False),
    ("publisher-bartowski-1440x900-light", "/publishers/bartowski/", DESK, "light", False),
    ("technique-native-mtp-1440x900-light", "/techniques/native-mtp/", DESK, "light", False),
    ("technique-native-mtp-1440x900-dark", "/techniques/native-mtp/", DESK, "dark", False),
    # SR-631 (job B2a): the three landing pages, in the names the job asked for.
    ("start-1440", "/start/", DESK, "light", False),
    ("start-1440-dark", "/start/", DESK, "dark", False),
    ("start-390", "/start/", PHONE, "light", False),
    ("machines-1440", "/hardware/", DESK, "light", False),
    ("machines-1440-dark", "/hardware/", DESK, "dark", False),
    ("builds-1440", "/builds/", DESK, "light", False),
    ("builds-390", "/builds/", PHONE, "light", False),
    # full-page: the skyline wraps into rows, so a viewport shot only shows the
    # first rows; these prove every tower fits without overlap at 60-70 builds
    ("builds-1440-full", "/builds/", DESK, "light", True),
    ("builds-390-full", "/builds/", PHONE, "light", True),
    ("article-quantization-1440", "/wiki/quantization/", DESK, "light", False),
    ("article-quantization-390", "/wiki/quantization/", PHONE, "light", False),
    ("build-llamafile-1440", "/builds/llamafile/", DESK, "light", False),
    ("build-llamafile-390", "/builds/llamafile/", PHONE, "light", False),
    # People linked to their builds: a publisher page with a Builds section
    # and a build page carrying its "Made by" row.
    ("pub-simonw-1440", "/publishers/simonw/", DESK, "light", False),
    ("build-open-webui-made-1440", "/builds/open-webui/", DESK, "light", False),
    # SR-631 review: the tree front page itself. The 1440 shots open "Start
    # here" first so its "Open page" pill and the trunk line are visible.
    ("home-1440", "/", DESK, "light", False),
    ("home-1440-dark", "/", DESK, "dark", False),
    ("home-390", "/", PHONE, "light", False),
    # The six section pages that used to render in the old look (part A).
    ("old-models-1440", "/models/", DESK, "light", False),
    ("old-models-390", "/models/", PHONE, "light", False),
    ("old-recipes-1440", "/recipes/", DESK, "light", False),
    ("old-recipes-390", "/recipes/", PHONE, "light", False),
    ("old-publishers-1440", "/publishers/", DESK, "light", False),
    ("old-publishers-390", "/publishers/", PHONE, "light", False),
    ("old-techniques-1440", "/techniques/", DESK, "light", False),
    ("old-techniques-390", "/techniques/", PHONE, "light", False),
    ("old-methodology-1440", "/methodology/", DESK, "light", False),
    ("old-methodology-390", "/methodology/", PHONE, "light", False),
    ("old-contribute-1440", "/contribute/", DESK, "light", False),
    ("old-contribute-390", "/contribute/", PHONE, "light", False),
    # The three interactive pages that used to render in the old look (part B).
    # /compare/ is shot with two recipes selected, so the table is in the frame.
    ("old-compare-1440", "/compare/?sel=qwen35-27b-fp8-sglang,qwen36-27b-fp8-sglang", DESK, "light", False),
    ("old-compare-390", "/compare/?sel=qwen35-27b-fp8-sglang,qwen36-27b-fp8-sglang", PHONE, "light", False),
    ("old-battle-1440", "/battle/", DESK, "light", False),
    ("old-battle-390", "/battle/", PHONE, "light", False),
    ("old-hwcheck-1440", "/hardware/check/", DESK, "light", False),
    ("old-hwcheck-390", "/hardware/check/", PHONE, "light", False),
]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


def main() -> int:
    shots = SHOTS
    only = set(sys.argv[1:])
    if only:
        unknown = only - {s[0] for s in SHOTS}
        if unknown:
            print("unknown shot stems: %s" % ", ".join(sorted(unknown)), file=sys.stderr)
            return 1
        shots = [s for s in SHOTS if s[0] in only]
    if not os.path.isdir(SITE):
        print("site_pages/ missing — run python3 directory/build.py first", file=sys.stderr)
        return 1
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not importable — see directory/tools/install_verify_env.sh",
              file=sys.stderr)
        return 1
    os.makedirs(OUT, exist_ok=True)
    handler = functools.partial(Quiet, directory=SITE)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    written = []
    try:
        with sync_playwright() as pw:
            kwargs = {}
            exe = os.environ.get("PLAYWRIGHT_CHROMIUM")
            if exe:
                kwargs["executable_path"] = exe
            browser = pw.chromium.launch(**kwargs)
            for stem, path, vp, theme, full in shots:
                page = browser.new_page(viewport=vp)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(BASE + path, wait_until="domcontentloaded")
                if path == "/":
                    # Tree front page: no #wiki-page. The slide (>=1200px) or
                    # the outline (<1200px) is the ready signal; on desktop open
                    # "Start here" so its "Open page" pill + trunk are in shot.
                    if vp["width"] >= 1200:
                        page.wait_for_selector(".chap", timeout=10000)
                        page.evaluate("""(name) => {
                            const el = [...document.querySelectorAll('.chap-btn')]
                                .find(x => x.querySelector('b').textContent.trim() === name);
                            if (el) el.click();
                        }""", "Start here")
                        page.wait_for_selector("#tw-br .branch", timeout=10000)
                    else:
                        page.wait_for_selector(".tw-outline .o-chap", timeout=10000)
                else:
                    page.wait_for_selector("#wiki-page", timeout=10000)
                if theme == "dark":
                    page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
                page.wait_for_timeout(600 if path == "/" else 250)
                dest = os.path.join(OUT, stem + ".png")
                page.screenshot(path=dest, full_page=full)
                written.append((dest, errors))
                page.close()
            # One stub page, if the build has one (data-stub="1"). Skipped when
            # the caller named specific stems (only those shots are wanted).
            if not only:
                stub = browser.new_page(viewport=DESK)
                stub.goto(BASE + "/recipes/", wait_until="domcontentloaded")
                found = None
                for cand in ("/models/kolibri-1-1/", "/recipes/cadence-9b-q4-k-m-llama-cpp-bartowski/"):
                    stub.goto(BASE + cand, wait_until="domcontentloaded")
                    if stub.evaluate("() => { const w = document.getElementById('wiki-page');"
                                     " return !!w && w.getAttribute('data-stub') === '1'; }"):
                        found = cand
                        break
                if found:
                    stub.wait_for_selector("#wiki-page", timeout=10000)
                    dest = os.path.join(OUT, "stub-%s-1440x900-light.png"
                                        % found.strip("/").replace("/", "-"))
                    stub.screenshot(path=dest)
                    written.append((dest, []))
                else:
                    print("no stub page found")
            browser.close()
    finally:
        httpd.shutdown()
    bad = 0
    for dest, errors in written:
        print("%s%s" % (dest, ("  JS ERRORS: " + "; ".join(errors)) if errors else ""))
        bad += bool(errors)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
