#!/usr/bin/env python3
"""SR-493 targeted proof: bulk Open all/Close all controls restored on the Models index.
Mirrors the exact gate assertions (verify_browser.py lines ~352-360) without running the full file."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os, sys, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
handler = partial(SimpleHTTPRequestHandler, directory=ROOT / "site")
srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
port = srv.server_address[1]

from playwright.sync_api import sync_playwright
CH = os.environ.get("PLAYWRIGHT_CHROMIUM", "")
fails = 0
with sync_playwright() as pw:
    kw = {"executable_path": CH} if CH else {}
    browser = pw.chromium.launch(args=["--no-sandbox"], **kw)
    page = browser.new_page(viewport={"width": 1440, "height": 1200})

    def goto(url):
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(350)

    n_models = None
    goto(f"http://127.0.0.1:{port}/#/")
    try:
        n_models = page.evaluate("Object.keys(D.MODELS || window.MODELS || {}).length")
    except Exception:
        n_models = None
    if not n_models:
        n_models = page.evaluate("(document.querySelectorAll('.mi-fam')||[]).length")
    has_open = page.locator("#mi-open-all").count()
    has_close = page.locator("#mi-close-all").count()
    ok = has_open == 1 and has_close == 1
    print(("PASS" if ok else "FAIL"), f"bulk controls render on Models index (open={has_open} close={has_close})")
    fails += 0 if ok else 1

    page.click("#mi-open-all")
    page.wait_for_timeout(300)
    opened = page.locator(".kept:not([hidden])").count()
    fams = page.locator(".mi-fam").count()
    try:
        total = len(list((ROOT / "data" / "models").glob("*.json")))
    except Exception:
        total = n_models
    ok = opened == total and fams == total
    print(("PASS" if ok else "FAIL"),
          f"Open all reveals every kept-by strip ({opened} open of {total}; {fams} rows in DOM)")
    fails += 0 if ok else 1

    page.click("#mi-close-all")
    page.wait_for_timeout(300)
    closed = page.locator(".kept:not([hidden])").count()
    ok = closed == 0
    print(("PASS" if ok else "FAIL"), f"Close all collapses every kept-by strip ({closed} open)")
    fails += 0 if ok else 1

    # per-family caret still works (the surviving mechanism the bulk handlers share)
    caret = page.locator("[data-mopen]").first
    if caret.count():
        mid = caret.get_attribute("data-mopen")
        caret.click()
        page.wait_for_timeout(250)
        one_open = page.locator(f"#kept-{mid}:not([hidden])").count()
        ok = one_open == 1
        print(("PASS" if ok else "FAIL"), f"single-family caret still toggles ({mid}: {one_open})")
        fails += 0 if ok else 1
    browser.close()

srv.shutdown(); srv.server_close()
print("MINI-GATE-RC", 1 if fails else 0)
sys.exit(1 if fails else 0)
