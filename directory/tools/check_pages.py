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

SR-629 part 2a/2b adds the wiki-page checks, run on EVERY model, recipe,
machine and build page:
  * the short-page template is all there: crumb chip, the four tabs, an
    infobox, at least one inline SVG figure with a caption, at least one
    source entry with a tag, and a Copy button on recipe pages;
  * the old look is gone: the body's computed background is the paper colour,
    the computed font-family of h1 and body starts with Inter, and no serif
    web font is requested;
  * every number in the key-numbers block carries a source tag;
  * a stub page shows the stub banner exactly when its data is thin: no
    measurement (model/recipe), no single-stream decode (machine), no linked
    recipe (build);
  * no model/recipe/machine/build page is over 150 KB of HTML: the full
    records live in /assets/data.json and in each page's index.json, not in
    the HTML (SR-629 part 2b). Front pages and publisher/technique pages are
    outside this job's scope and keep their existing size;
  * every figure label sits inside its SVG's viewBox (2 px margin) and no two
    labels overlap, so a clipped or collided label cannot come back;
  * 390x844: no horizontal scroll, the infobox sits above the article, and
    the figures scale to the width;
  * dark mode: every figure text fill is a colour of the active palette (ink,
    muted ink, on-accent, section colours) and a label on a pill contrasts
    with that pill at >= 4.5:1. A figure whose labels are all pills or muted
    text is correct; it need not carry ink text;
  * no page errors and no request to a host other than this server and the
    vote counter (the source links are only fetched when a reader clicks).

SR-629 part 2c adds the three landing pages (job B2a, SR-631): /start/,
/hardware/ and /builds/ each answer 200 with exactly one h1 that matches its
own index.json, stay under 200 KB of HTML, raise no JS error at 1440 or 390,
scroll no wider than the phone viewport, still show their headings and counts
with JavaScript off, and fetch nothing from another host. The machines page
lists every recorded machine and the builds page every recorded build and
publisher, and every one of those links resolves. The front page still shows
its seven chapters, "Start here" among them, and that chapter links to
/start/ (in the tree, and in the static no-JS table of contents). Finally the
numbers printed on the three pages are re-derived from directory/data with
the landing module's own helpers: a number that is not in the data, and not
computed from it, fails.

Usage:
    PLAYWRIGHT_CHROMIUM=/usr/bin/chromium python3 directory/tools/check_pages.py

Prints one line per page and a summary "pages N, fails M". Exit 1 on any fail.
"""

from __future__ import annotations

import functools
import html
import http.server
import json
import os
import re
import sys
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))          # directory/tools
ROOT = os.path.dirname(HERE)                               # directory
SITE = os.path.join(ROOT, "site_pages")
if ROOT not in sys.path:  # build.py and tools/ live in directory/
    sys.path.insert(0, ROOT)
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


# ------------------------------------------------- wiki pages (SR-629 2a)

# The serif faces of the old System Sheet look; a wiki page must not load one.
SERIF_FONT_HINTS = ("cormorant", "lora-")
ALLOWED_HOSTS = {"127.0.0.1", "localhost", urllib.parse.urlparse(COUNTER_URL).hostname}

WIKI_JS = r"""
() => {
  const wp = document.getElementById('wiki-page');
  if (!wp) return null;
  const q = s => document.querySelector(s);
  const cs = getComputedStyle(document.body);
  const rect = e => e.getBoundingClientRect();
  const figs = [...document.querySelectorAll('.wp-fig')].map(f => {
    const svg = f.querySelector('svg');
    const sr = svg ? rect(svg) : {width: 0, right: 0};
    return {svg: !!svg,
            cap: !!(f.querySelector('figcaption') && f.querySelector('figcaption').textContent.trim()),
            w: sr.width, right: sr.right, parentW: f.clientWidth};
  });
  const nums = [...document.querySelectorAll('.wp-nums .wp-num')].map(n => ({
    hasNumber: /\d/.test(n.querySelector('.wp-num-v').textContent),
    tag: !!n.querySelector('.wp-tag')}));
  const srcs = [...document.querySelectorAll('.wp-src')].map(li => ({
    tag: !!li.querySelector('.wp-tag'), link: !!li.querySelector('a')}));
  const svgTexts = [...document.querySelectorAll('.wp-fig svg text')];
  // The text colours of the ACTIVE theme: ink, muted ink, the on-accent colours
  // and the section (tag) colours. --w-paper is a surface, not a text colour,
  // so it is not in this list: paper-coloured text would be invisible.
  const palette = ['--w-ink', '--w-mute', '--w-on-inkk', '--w-on-blue',
    '--w-on-yellow', '--w-on-green', '--w-on-red', '--w-blue-text', '--w-yellow-text',
    '--w-green-text', '--w-red-text'].map(n => cs.getPropertyValue(n).trim());
  // Per label: its fill, and the fill of the pill it sits on (a pill is a
  // <g class="wp-svg-pill"> holding one rect + one text), so the gate can ask
  // for 4.5:1 against the surface the reader actually sees.
  const texts = svgTexts.map(t => {
    const g = t.closest('g.wp-svg-pill');
    const r = g ? g.querySelector('rect') : null;
    return {fill: getComputedStyle(t).fill,
            pill: r ? getComputedStyle(r).fill : null,
            s: (t.textContent || '').trim().slice(0, 40)};
  });
  return {
    h1: q('h1') ? q('h1').textContent.trim() : null,
    kind: wp.getAttribute('data-wiki'),
    stub: wp.getAttribute('data-stub') === '1',
    stubBanner: !!q('.wp-stub'),
    chip: !!q('.wp-chip'),
    tabs: [...document.querySelectorAll('.wp-tabs a')].map(a => a.textContent.trim()),
    infobox: !!q('.wp-infobox'),
    figs, nums, srcs,
    copy: !!q('.wp-cmd .copy'),
    // Command text must stay readable on the surface the reader actually sees:
    // walk up from <code> to the first element with a real background, so a
    // leaked chip background (the 25 Dec bug) is caught, not excused by the
    // parent box's colour.
    cmds: [...document.querySelectorAll('.wp-cmd')].map(b => {
      const c = b.querySelector('code');
      if (!c) return null;
      const opaque = n => {
        while (n) {
          const bg = getComputedStyle(n).backgroundColor;
          if (bg && bg !== 'transparent' && !/rgba\(.*,\s*0\)$/.test(bg)) return bg;
          n = n.parentElement;
        }
        return getComputedStyle(document.body).backgroundColor;
      };
      return {fg: getComputedStyle(c).color, bg: opaque(c),
              s: (c.textContent || '').trim().slice(0, 28)};
    }).filter(Boolean),
    bg: cs.backgroundColor,
    bodyFont: cs.fontFamily,
    h1Font: getComputedStyle(q('h1')).fontFamily,
    paper: cs.getPropertyValue('--w-paper').trim(),
    ink: cs.getPropertyValue('--w-ink').trim(),
    texts,
    palette,
    sw: document.documentElement.scrollWidth,
    iw: window.innerWidth,
    articleTop: rect(q('.wp-article')).top + window.scrollY,
    infoboxTop: rect(q('.wp-infobox')).top + window.scrollY
  };
}
"""


# Figure geometry, in the SVG's own user units, so it reads the same at 1440
# and at 390. Waits for the web fonts: a bbox measured against a fallback face
# is not the box the reader gets.
FIG_JS = r"""
async () => {
  await document.fonts.ready;
  return [...document.querySelectorAll('.wp-fig svg')].map(svg => {
    const vb = svg.viewBox.baseVal;
    return {vb: [vb.x, vb.y, vb.width, vb.height],
            texts: [...svg.querySelectorAll('text')].map(t => {
              const b = t.getBBox();
              return {x: b.x, y: b.y, w: b.width, h: b.height,
                      s: (t.textContent || '').trim().slice(0, 40)};
            })};
  });
}
"""


def hex_rgb(value: str) -> str:
    """'#F7F5F0' -> 'rgb(247, 245, 240)' so it can be compared with a computed
    colour (which the browser always reports as rgb())."""
    h = value.strip().lstrip("#")
    if len(h) != 6:
        return value
    return "rgb(%d, %d, %d)" % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def rgb_tuple(value: str):
    """A computed colour ('rgb(r, g, b)' / 'rgba(r, g, b, a)') or a hex token
    -> (r, g, b); None when it is not a colour we can do maths on."""
    v = (value or "").strip()
    if v.startswith("rgb"):
        inner = v[v.find("(") + 1:v.find(")")]
        parts = [x.strip() for x in inner.split(",")[:3]]
        try:
            return tuple(int(float(x)) for x in parts)
        except ValueError:
            return None
    if v.startswith("#") and len(v) == 7:
        try:
            return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))
        except ValueError:
            return None
    return None


def luminance(rgb) -> float:
    c = [x / 255 for x in rgb]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a: str, b: str):
    """WCAG 2.x contrast ratio of two colours, or None if either is unreadable."""
    ra, rb = rgb_tuple(a), rgb_tuple(b)
    if ra is None or rb is None:
        return None
    la, lb = sorted([luminance(ra), luminance(rb)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def is_wiki_page(url_path: str, doc: dict | None) -> bool:
    return bool(doc) and doc.get("route") in ("model", "recipe", "machine", "build", "publisher", "technique")


def has_rep_decode(s: dict) -> bool:
    """Existence mirror of app.js repDecode / wiki_entity.rep_decode: a
    single-stream decode measurement with a value. A machine page is a stub
    exactly when none of the recipes on it has one."""
    for m in s.get("measurements") or []:
        if m.get("unit") != "tok/s" or not str(m.get("metric") or "").startswith("decode"):
            continue
        c = m.get("concurrency")
        if (c is None or c <= 1) and m.get("value") is not None:
            return True
    return False


def wiki_problems(info: dict, doc: dict, requests: list[str]) -> list[str]:
    """The desktop pass: template parts, old look gone, tags, stub banner."""
    p: list[str] = []
    if not info["chip"]:
        p.append("no crumb chip")
    tabs = info["tabs"]
    if len(tabs) != 4:
        p.append("%d tabs, want 4" % len(tabs))
    else:
        if tabs[0] != "Article" or tabs[2] != "History" or tabs[3] != "Suggest an edit":
            p.append("tab labels %r" % (tabs,))
        if not tabs[1].startswith("Sources"):
            p.append("second tab %r" % tabs[1])
    if not info["infobox"]:
        p.append("no infobox")
    if not info["figs"]:
        p.append("no figure")
    for f in info["figs"]:
        if not f["svg"]:
            p.append("figure without an inline SVG")
        if not f["cap"]:
            p.append("figure without a caption")
    if not any(s["tag"] and s["link"] for s in info["srcs"]):
        p.append("no source entry with a tag")
    if info["kind"] == "recipe" and not info["copy"]:
        p.append("no Copy button")
    for n in info["nums"]:
        if n["hasNumber"] and not n["tag"]:
            p.append("key number without a source tag")
    # command text readability, light theme (found 25 Dec: .wp-sec code leaked
    # a chip background under the inherited paper-coloured text of the command
    # box — near 1:1 contrast on the live site)
    for cmd in info.get("cmds") or []:
        ratio = contrast(cmd["fg"], cmd["bg"])
        if ratio is None:
            p.append("command text %r: unreadable colour pair" % cmd["s"])
        elif ratio < 4.5:
            p.append("command text %r on %s is %.2f:1, want 4.5:1"
                     % (cmd["s"], cmd["bg"], ratio))
    want_stub = {
        "model": lambda: not any(s.get("measurements") for s in doc.get("setups") or []),
        "recipe": lambda: not any(s.get("measurements") for s in doc.get("setups") or []),
        "machine": lambda: not any(has_rep_decode(s) for s in doc.get("setups") or []),
        "build": lambda: not (doc.get("setups") or []),
        "publisher": lambda: not (doc.get("setups") or []),
        "technique": lambda: not any((t.get("mechanism") or t.get("canonical_description"))
                                     for t in (doc.get("techniques") or {}).values()),
    }[doc["route"]]()
    if want_stub != info["stub"]:
        p.append("data-stub=%s but the record says %s" % (info["stub"], want_stub))
    if info["stub"] and not info["stubBanner"]:
        p.append("stub page without the stub banner")
    # the old look is gone
    paper = hex_rgb(info["paper"])
    if info["bg"] != paper:
        p.append("body background %s, want paper %s" % (info["bg"], paper))
    if not info["bodyFont"].startswith("Inter"):
        p.append("body font %r does not start with Inter" % info["bodyFont"][:30])
    if not info["h1Font"].startswith("Inter"):
        p.append("h1 font %r does not start with Inter" % info["h1Font"][:30])
    for url in requests:
        low = url.lower()
        if any(hint in low for hint in SERIF_FONT_HINTS):
            p.append("serif web font requested: %s" % url.rsplit("/", 1)[-1])
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme in ("data", "blob", "about"):
            continue
        if (parsed.hostname or "") not in ALLOWED_HOSTS:
            p.append("request to another host: %s" % url[:80])
    return p


def phone_problems(info: dict) -> list[str]:
    p: list[str] = []
    if info["sw"] > info["iw"]:
        p.append("390: horizontal scroll %d > %d" % (info["sw"], info["iw"]))
    if not info["infoboxTop"] < info["articleTop"]:
        p.append("390: infobox is not above the article")
    for f in info["figs"]:
        if f["w"] <= 0 or f["right"] > info["iw"] + 0.5:
            p.append("390: figure does not fit the width")
        elif f["w"] < 0.8 * f["parentW"]:
            p.append("390: figure does not scale to the width")
    return p


def fig_problems(figs: list) -> list[str]:
    """Every figure label must sit inside its viewBox (2 px of margin) and no
    two labels may overlap. A label that leaves the viewBox is clipped by the
    SVG; two labels that overlap are unreadable. Both are layout bugs, so the
    gate refuses them rather than leaving them to a screenshot review."""
    p: list[str] = []
    for i, f in enumerate(figs):
        x0, y0, w, h = f["vb"]
        boxes = f["texts"]
        for b in boxes:
            out = max(x0 - 2 - b["x"], y0 - 2 - b["y"],
                      b["x"] + b["w"] - (x0 + w + 2),
                      b["y"] + b["h"] - (y0 + h + 2))
            if out > 0:
                p.append("figure %d: label %r leaves the viewBox by %.1fpx"
                         % (i + 1, b["s"], out))
        for j in range(len(boxes)):
            for k in range(j + 1, len(boxes)):
                a, b = boxes[j], boxes[k]
                ox = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
                oy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
                # 0.01px: float noise in getBBox, not a visible overlap
                if ox > 0.01 and oy > 0.01:
                    p.append("figure %d: labels %r and %r overlap (%.1fx%.1fpx)"
                             % (i + 1, a["s"], b["s"], ox, oy))
    return p


def dark_problems(info: dict) -> list[str]:
    """Dark palette: every figure text fill is a colour of the ACTIVE theme's
    palette (ink, muted ink, on-accent, section colours), and a label that sits
    on a pill contrasts with that pill at >= 4.5:1.

    A figure whose labels are all pills or muted text is correct: it does not
    have to carry ink-coloured text. What is refused is a colour that only
    works on the light palette, and a label nobody can read on its own pill.
    """
    p: list[str] = []
    paper = hex_rgb(info["paper"])
    if info["bg"] != paper:
        p.append("dark: body background %s, want paper %s" % (info["bg"], paper))
    texts = info.get("texts") or []
    if not texts:
        p.append("dark: no figure text to read")
        return p
    allowed = {hex_rgb(c) for c in (info.get("palette") or []) if c}
    stray = sorted({t["fill"] for t in texts if t["fill"] not in allowed})
    if stray:
        p.append("dark: figure text in %s, outside the palette" % ", ".join(stray[:3]))
    for t in texts:
        if not t.get("pill"):
            continue
        ratio = contrast(t["fill"], t["pill"])
        if ratio is None:
            p.append("dark: label %r on %s: not a readable colour pair"
                     % (t["s"], t["pill"]))
        elif ratio < 4.5:
            p.append("dark: label %r on its pill is %.2f:1, want 4.5:1"
                     % (t["s"], ratio))
    # command text readability, dark theme (same leak: #121417 text landed on
    # #20242A — the check must bite in BOTH themes, not just the default)
    for cmd in info.get("cmds") or []:
        ratio = contrast(cmd["fg"], cmd["bg"])
        if ratio is None:
            p.append("dark: command text %r: unreadable colour pair" % cmd["s"])
        elif ratio < 4.5:
            p.append("dark: command text %r on %s is %.2f:1, want 4.5:1"
                     % (cmd["s"], cmd["bg"], ratio))
    return p


def nojs_problems(info: dict | None, want_h1: str) -> list[str]:
    """With JavaScript off the page must still carry its text: the h1, the key
    numbers, the figures (inline SVG), the sources and the infobox."""
    if info is None:
        return ["no-JS: no #wiki-page body in the HTML"]
    p: list[str] = []
    if info.get("h1") != want_h1:
        p.append("no-JS: h1 %r != %r" % (info.get("h1"), want_h1))
    if not info["nums"]:
        p.append("no-JS: no key numbers")
    if not info["figs"] or not all(f["svg"] and f["cap"] for f in info["figs"]):
        p.append("no-JS: a figure or its caption is missing")
    if not info["srcs"]:
        p.append("no-JS: no sources")
    if not info["infobox"]:
        p.append("no-JS: no infobox")
    return p


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # keep the check output readable
        pass


# ------------------------------------------------- landing pages (SR-631)

LANDING = ["/start/", "/hardware/", "/builds/"]
LANDING_LIMIT = 200 * 1024
_MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"


def _digit_runs(s) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)?", str(s))


def data_numbers(data: dict) -> set[str]:
    """Every number a landing page may print, derived from directory/data.

    Three families, all computed here and none typed:
      * every numeric value in the records, in the shapes the build prints it
        (0-3 decimals, thousands separators) plus the digit runs of its text;
      * every digit run inside a data string (machine names such as
        "RTX 3090", checkpoint names, dates);
      * the aggregates the landing pages compute, obtained by calling
        tools/wiki_landing.py's own helpers on the same records.
    A number on a page that is in none of these was typed by hand.
    """
    allowed: set[str] = set()

    def add_num(v):
        try:
            f = float(v)
        except (TypeError, ValueError):
            return
        for nd in (0, 1, 2, 3):
            allowed.add(("%." + str(nd) + "f") % f)
            allowed.add(("%g") % round(f, nd))
        if f.is_integer():
            allowed.add("{:,}".format(int(f)))
        allowed.add(str(v))

    def add_text(s):
        for run in _digit_runs(s):
            allowed.add(run)
            add_num(run.replace(",", ""))

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, bool):
            pass
        elif isinstance(o, (int, float)):
            add_num(o)
        elif isinstance(o, str):
            add_text(o)

    walk(data)

    from tools import wiki_landing as wl  # the pages' own derivations

    for st in wl.hw_stats(data).values():
        for k in ("recipes", "measured", "broke"):
            add_num(st[k])
        add_num(len(st["models"]))
        for n in st["engines"].values():
            add_num(n)
    for n in wl.engine_stats(data).values():
        add_num(n)
    for n in wl.status_counts(data).values():
        add_num(n)
    for n in wl.pub_recipe_counts(data).values():
        add_num(n)
    for hw in data["hardware"].values():
        add_num(wl.usable_gb(hw))
    for b in data["builds"].values():
        fact = wl.stars_of(b)
        if fact:
            add_num(fact["value"])
            add_text(wl.stars_label(fact["value"]))
    for s in data["setups"]:
        add_num((s.get("variation") or {}).get("size_gb"))
        add_num((s.get("requirements") or {}).get("memory_gb"))
        for m in s.get("measurements") or []:
            add_num(m.get("value"))
        rep = wl.we.rep_decode(s)
        if rep:
            add_num(rep["value"])
    kinds: dict[str, int] = {}
    for p in data["publishers"].values():
        k = p.get("kind") or "individual"
        kinds[k] = kinds.get(k, 0) + 1
    for n in kinds.values():
        add_num(n)
    add_num(len(data.get("articles") or {}))
    # the mini skyline's own "top N" cut-off, read from the function signature
    import inspect
    top = inspect.signature(wl._mini_skyline).parameters["top"].default
    if isinstance(top, int):
        add_num(top)
        add_num(min(top, len(data["builds"])))
    # the memory figure and the token race: the same maths the page does
    moe = wl.setup_by_id(data, wl.RACE_MOE)
    dense = wl.setup_by_id(data, wl.RACE_DENSE)
    weights = moe["variation"]["size_gb"]
    need = (moe.get("requirements") or {}).get("memory_gb")
    if need is None:
        mm = [m for m in moe.get("measurements", []) if m.get("metric") == "memory_gb"]
        need = mm[0]["value"] if mm else weights
    add_num(round(need - weights, 2))
    for hid in wl.MEM_CHIPS:
        hw = data["hardware"].get(hid)
        if hw:
            add_num(abs(wl.usable_gb(hw) - need))
    add_num(wl.we.rep_decode(moe)["value"] / wl.we.rep_decode(dense)["value"])
    return allowed


def page_numbers(html_text: str) -> list[str]:
    """Every number a reader sees on a page: the visible text of the body,
    minus the page's own furniture (scripts, styles, the step ordinals and the
    stepper, the [n] source refs, the "Sources (n)" tab count and dates)."""
    body = html_text.split("<body", 1)[-1]
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", body)
    body = re.sub(r'(?is)<nav class="ld-stepper".*?</nav>', " ", body)
    body = re.sub(r'(?is)<span class="ld-(?:step|rung)-n">.*?</span>', " ", body)
    body = re.sub(r"(?s)<[^>]+>", " ", body)
    text = html.unescape(body)
    text = re.sub(r"\[\d+\]", " ", text)
    text = re.sub(r"Sources \(\d+\)", " ", text)
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text)
    text = re.sub(r"\b\d{1,2} (?:%s) \d{4}\b" % _MONTHS, " ", text)
    return _digit_runs(text)


def landing_checks(browser, data: dict) -> None:
    """SR-631 (job B2a): /start/, /hardware/ and /builds/ in a real browser."""
    allowed = data_numbers(data)
    desk = browser.new_page(viewport={"width": 1440, "height": 1000})
    desk.set_default_timeout(20000)
    js_errors: list[str] = []
    requests: list[str] = []
    desk.on("pageerror", lambda err: js_errors.append("pageerror: %s" % err))
    desk.on("request", lambda r: requests.append(r.url))
    desk.on("console", lambda msg: js_errors.append("console: %s" % msg.text)
            if msg.type == "error" and COUNTER_URL not in (msg.text or "") else None)
    phone = browser.new_page(viewport={"width": 390, "height": 844})
    phone.set_default_timeout(20000)
    phone_errors: list[str] = []
    phone.on("pageerror", lambda err: phone_errors.append("pageerror: %s" % err))
    nojs_ctx = browser.new_context(java_script_enabled=False,
                                   viewport={"width": 1440, "height": 900})
    nojs = nojs_ctx.new_page()
    nojs.set_default_timeout(20000)
    try:
        for url_path in LANDING:
            js_errors.clear()
            requests.clear()
            problems = []
            resp = desk.goto(BASE + url_path, wait_until="domcontentloaded")
            status = resp.status if resp else 0
            if status != 200:
                problems.append("HTTP %s" % status)
            h1s = desk.evaluate(
                "() => [...document.querySelectorAll('h1')].map(h => h.textContent.trim())")
            if len(h1s) != 1:
                problems.append("%d h1 elements, want exactly 1" % len(h1s))
            doc = json_doc(url_path)
            if doc is None:
                problems.append("no index.json of its own")
            elif h1s and h1s[0] != doc.get("title"):
                problems.append("h1 %r != index.json title %r" % (h1s[0], doc.get("title")))
            size = os.path.getsize(os.path.join(SITE, url_path.strip("/"), "index.html"))
            if size > LANDING_LIMIT:
                problems.append("%.0f KB of HTML (limit 200 KB)" % (size / 1024.0))
            if js_errors:
                problems.append("%d JS errors at 1440: %s" % (len(js_errors), "; ".join(js_errors[:3])))
            for url in requests:
                parsed = urllib.parse.urlparse(url)
                if parsed.scheme in ("data", "blob", "about"):
                    continue
                if (parsed.hostname or "") not in ALLOWED_HOSTS:
                    problems.append("request to another host: %s" % url[:80])
            report("landing %s: 200, one h1, own index.json, <= 200 KB, no JS errors, "
                   "no external request" % url_path, not problems, "; ".join(problems))

            # 390x844: no horizontal scroll, no JS error.
            phone_errors.clear()
            phone.goto(BASE + url_path, wait_until="domcontentloaded")
            dims = phone.evaluate(
                "() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
            ok = dims["sw"] <= dims["iw"] and not phone_errors
            report("landing %s: 390x844 no horizontal scroll, no JS errors" % url_path, ok,
                   "" if ok else "scrollWidth %s > innerWidth %s; %s"
                   % (dims["sw"], dims["iw"], "; ".join(phone_errors[:2])))

            # JavaScript off: the headings and the counts are in the HTML.
            nojs.goto(BASE + url_path, wait_until="domcontentloaded")
            info = nojs.evaluate("""() => ({
                h1: document.querySelector('h1') ? document.querySelector('h1').textContent.trim() : null,
                nums: document.querySelectorAll('.wp-nums .wp-num').length,
                figs: document.querySelectorAll('.wp-fig svg').length})""")
            ok = bool(info["h1"]) and info["nums"] >= 1 and info["figs"] >= 1
            report("landing %s: no-JS still shows its heading, counts and figures" % url_path, ok,
                   "" if ok else "h1 %r, %d key numbers, %d figures"
                   % (info["h1"], info["nums"], info["figs"]))

            # every number on the page comes from directory/data
            with open(os.path.join(SITE, url_path.strip("/"), "index.html"), encoding="utf-8") as fh:
                stray = sorted({n for n in page_numbers(fh.read()) if n not in allowed})
            report("landing %s: every number comes from directory/data" % url_path, not stray,
                   "" if not stray else "%d hand-typed: %s" % (len(stray), ", ".join(stray[:12])))

        # The machines page lists every recorded machine; every link resolves.
        desk.goto(BASE + "/hardware/", wait_until="domcontentloaded")
        want = sorted("/hardware/%s/" % hid for hid in data["hardware"])
        got = desk.evaluate(
            "() => [...document.querySelectorAll('a.ld-node')].map(a => a.getAttribute('href'))")
        missing = [h for h in want if h not in got]
        dead = [h for h in want if desk.request.get(BASE + h).status != 200]
        report("landing /hardware/: all %d machines listed, every machine link resolves"
               % len(want), not missing and not dead,
               "" if not missing and not dead else "missing %s; dead %s" % (missing[:3], dead[:3]))

        # The builds page lists every build and every publisher; links resolve.
        desk.goto(BASE + "/builds/", wait_until="domcontentloaded")
        want_b = sorted("/builds/%s/" % bid for bid in data["builds"])
        got_b = desk.evaluate(
            "() => [...document.querySelectorAll('a.ld-tower')].map(a => a.getAttribute('href'))")
        want_p = sorted("/publishers/%s/" % pid for pid in data["publishers"])
        got_p = desk.evaluate(
            "() => [...document.querySelectorAll('.ld-person a')].map(a => a.getAttribute('href'))")
        missing = [h for h in want_b + want_p if h not in got_b + got_p]
        dead = [h for h in want_b + want_p if desk.request.get(BASE + h).status != 200]
        report("landing /builds/: all %d builds and %d publishers listed, every link resolves"
               % (len(want_b), len(want_p)), not missing and not dead,
               "" if not missing and not dead else "missing %s; dead %s" % (missing[:3], dead[:3]))

        # Front page: the chapters come from its own index.json, "Start here"
        # is one of them, and that chapter links to /start/ -- in the tree
        # (slide and phone outline) and in the static no-JS contents.
        with open(os.path.join(SITE, "index.json"), encoding="utf-8") as fh:
            home = json.load(fh)
        chapters = home["tree"]["children"]
        names_want = [c["name"] for c in chapters]
        start = next((c for c in chapters if c["name"] == "Start here"), None)
        report("front page: 7 chapters, Start here among them",
               len(chapters) == 7 and start is not None,
               "" if len(chapters) == 7 and start is not None else "chapters %r" % names_want)
        desk.goto(BASE + "/", wait_until="domcontentloaded")
        desk.wait_for_selector(".chap", timeout=10000)
        names = desk.eval_on_selector_all(".chap b", "els => els.map(e => e.textContent.trim())")
        report("front page: the tree renders the same 7 chapters", names == names_want,
               "" if names == names_want else "got %r" % names)
        href = desk.evaluate("""() => {
            const c = [...document.querySelectorAll('.chap')].find(
                x => x.querySelector('b').textContent.trim() === 'Start here');
            const a = c ? c.querySelector('a[href]') : null;
            return a ? a.getAttribute('href') : null; }""")
        ok = href == "/start/" and desk.request.get(BASE + "/start/").status == 200
        report("front page: the Start here chapter links to /start/ and it resolves", ok,
               "" if ok else "chapter link %r" % href)
        phone.goto(BASE + "/", wait_until="domcontentloaded")
        phone.wait_for_selector(".tw-outline .o-chap", timeout=10000)
        olink = phone.evaluate("""() => {
            const c = [...document.querySelectorAll('.tw-outline .o-chap')].find(
                x => x.querySelector('b').textContent.trim() === 'Start here');
            const a = c ? c.querySelector('a[href]') : null;
            return a ? a.getAttribute('href') : null; }""")
        report("front page 390: the Start here chapter links to /start/", olink == "/start/",
               "" if olink == "/start/" else "outline link %r" % olink)
        with open(os.path.join(SITE, "index.html"), encoding="utf-8") as fh:
            home_html = fh.read()
        brief = home_html.split('<section id="agent-brief">', 1)[-1].split("</section>", 1)[0]
        report("front page (no JS): the static contents links Start here to /start/",
               '<a href="/start/">Start here' in brief,
               "" if '<a href="/start/">Start here' in brief else "no /start/ link in #agent-brief")
    finally:
        desk.close()
        phone.close()
        nojs.close()
        nojs_ctx.close()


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
    # 1,048,576 tokens is 1M, not 10.5M: wiki_entity.ctx() divided by 1e5 and
    # appended "M" (found 25 Dec, 18 built pages). Negative: no page may show
    # 10.5M. Positive: every model recorded with native context 1048576 must
    # render its infobox context row as "1M native".
    ctx_targets = set()
    _models = full.get("models") or {}
    _mit = _models.items() if isinstance(_models, dict) else [(mm.get("id"), mm) for mm in _models]
    for _mid, mm in _mit:
        if _mid and mm and ((mm.get("context") or {}).get("native")) == 1048576:
            ctx_targets.add("/models/%s/" % _mid)
    ctx_seen_1m = set()
    recipe_id = full["setups"][0]["id"]
    model_id = full["model_order"][0]
    old_links = [
        ("#/wiki", "/"),
        ("#/recipes/" + recipe_id, "/recipes/%s/" % recipe_id),
        ("#/models/" + model_id, "/models/%s/" % model_id),
        ("#/builds/strata", "/builds/strata/"),
        ("#/hardware", "/hardware/"),
        ("#/models/qwen-qwen3-6-35b-a3b", "/models/qwen3-6-35b-a3b/"),
    ]

    opened = 0
    wiki_checked = 0
    sizes: list[tuple[int, str]] = []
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
            requests: list[str] = []
            page.on("request", lambda r: requests.append(r.url))
            # One phone-sized page for the wiki checks, reused for every page.
            phone_page = browser.new_page(viewport={"width": 390, "height": 844})
            phone_page.set_default_timeout(20000)
            phone_errors: list[str] = []
            phone_page.on("pageerror", lambda err: phone_errors.append("pageerror: %s" % err))
            # One page with JavaScript off: the wiki body must be in the HTML.
            nojs_ctx = browser.new_context(java_script_enabled=False,
                                           viewport={"width": 1440, "height": 900})
            nojs_page = nojs_ctx.new_page()
            nojs_page.set_default_timeout(20000)
            wiki_checked = 0

            def on_console(msg):
                if msg.type != "error":
                    return
                loc = (msg.location or {}).get("url", "")
                txt = msg.text or ""
                # Console noise from the counter host is not a page bug: the
                # deployed server's CORS allow-list covers production origins
                # only, so from the local test origin the /health probe is
                # rejected and the app degrades quietly (own feature check:
                # "vote block present, hidden when no provider answers").
                # Resource-level errors report loc = counter URL; the CORS
                # refusal sometimes resolves loc to the DOCUMENT (and even to
                # the NEXT page after a late arrival), so match the text too.
                if loc.startswith(COUNTER_URL) or COUNTER_URL in txt:
                    return
                js_errors.append("console: %s (%s)" % (msg.text, loc))

            page.on("console", on_console)

            for url_path in urls:
                js_errors.clear()
                requests.clear()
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
                    # SIZE (SR-629 part 2b): the HTML ships the body and a
                    # slim data slice; full records stay in data.json and
                    # index.json. 150 KB of HTML is the ceiling.
                    rel = url_path.lstrip("/")
                    html_path = os.path.join(SITE, rel) if rel.endswith(".html") \
                        else os.path.join(SITE, rel, "index.html")
                    size = os.path.getsize(html_path)
                    sizes.append((size, url_path))
                    status = resp.status if resp else 0
                    h1 = page.evaluate(
                        "() => { var h = document.querySelector('h1'); return h ? h.textContent.trim() : null; }")
                    hash_links = page.evaluate(
                        "() => Array.from(document.querySelectorAll('a[href]'))"
                        ".map(a => a.getAttribute('href')).filter(h => h.indexOf('#/') >= 0)")
                    want = json_title(url_path)
                    problems = []
                    with open(html_path, encoding="utf-8", errors="replace") as _fh:
                        _html = _fh.read()
                    if "10.5M" in _html:
                        problems.append("context 1,048,576 shown as 10.5M (the M formatter must "
                                        "divide by 1e6: it renders 1M)")
                    if url_path in ctx_targets and "1M native" in _html:
                        ctx_seen_1m.add(url_path)
                    if status != 200:
                        problems.append("HTTP %s" % status)
                    if is_wiki_page(url_path, doc) and size > 150 * 1024:
                        problems.append("page is %.0f KB of HTML (limit 150 KB)" % (size / 1024.0))
                    if want is None:
                        problems.append("index.json missing")
                    elif h1 != want:
                        problems.append("h1 %r != json title %r" % (h1, want))
                    if js_errors:
                        problems.append("%d JS errors: %s" % (len(js_errors), "; ".join(js_errors[:3])))
                    if hash_links:
                        problems.append("%d #/ links: %s" % (len(hash_links), ", ".join(hash_links[:3])))
                    if is_wiki_page(url_path, doc):
                        wiki_checked += 1
                        info = page.evaluate(WIKI_JS)
                        if info is None:
                            problems.append("no #wiki-page body in the HTML")
                        else:
                            problems.extend(wiki_problems(info, doc, list(requests)))
                            # figure geometry: every label inside its viewBox,
                            # no two labels overlapping (theme-independent)
                            problems.extend(fig_problems(page.evaluate(FIG_JS)))
                            # dark palette: same page, attribute the toggle sets
                            page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
                            dark = page.evaluate(WIKI_JS)
                            page.evaluate("() => document.documentElement.removeAttribute('data-theme')")
                            if dark:
                                problems.extend(dark_problems(dark))
                        phone_errors.clear()
                        phone_page.goto(BASE + url_path, wait_until="domcontentloaded")
                        pinfo = phone_page.evaluate(WIKI_JS)
                        if pinfo:
                            problems.extend(phone_problems(pinfo))
                        if phone_errors:
                            problems.append("390: %d JS errors: %s"
                                            % (len(phone_errors), "; ".join(phone_errors[:2])))
                        nojs_page.goto(BASE + url_path, wait_until="domcontentloaded")
                        problems.extend(nojs_problems(nojs_page.evaluate(WIKI_JS), want or ""))
                    report(name, not problems, "; ".join(problems))
                except Exception as exc:  # a broken page must not abort the sweep
                    opened += 1
                    report(name, False, str(exc).splitlines()[0])

            phone_page.close()
            nojs_page.close()
            nojs_ctx.close()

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

            # ------------------- SR-629 part 2a: the features that must survive
            # A recipe page in the new look still copies its command, still
            # adds to compare (and the compare page still lists it), still
            # links to My Hardware, and still carries the vote block, which
            # stays hidden when the counter offers no provider.
            fn_ctx = browser.new_context(permissions=["clipboard-read", "clipboard-write"],
                                         viewport={"width": 1440, "height": 900})
            fn = fn_ctx.new_page()
            fn.set_default_timeout(20000)
            fn_errors: list[str] = []
            fn.on("pageerror", lambda err: fn_errors.append(str(err)))
            recipe_url = BASE + "/recipes/%s/" % recipe_id
            fn.goto(recipe_url, wait_until="domcontentloaded")
            fn.wait_for_selector("#wiki-page", timeout=10000)
            opened += 1

            want_copy = fn.get_attribute(".wp-cmd .copy", "data-copy") or ""
            fn.click(".wp-cmd .copy")
            fn.wait_for_timeout(300)
            label = fn.inner_text(".wp-cmd .copy").strip()
            try:
                clip = fn.evaluate("() => navigator.clipboard.readText()")
            except Exception as exc:  # clipboard blocked in this context
                clip = "unreadable: %s" % exc
            report("recipe page: Copy button copies the recorded command",
                   label == "copied" and clip == want_copy,
                   "" if (label == "copied" and clip == want_copy)
                   else "label %r, clipboard %r, wanted %r" % (label, clip[:60], want_copy[:60]))

            fn.click('#wiki-page [data-cmp="%s"]' % recipe_id)
            fn.wait_for_timeout(300)
            cmp_label = fn.inner_text('#wiki-page [data-cmp="%s"]' % recipe_id).strip()
            rail = fn.evaluate("() => !!document.querySelector('.crail')")
            report("recipe page: Add to compare toggles and shows the rail",
                   cmp_label == "Remove from compare" and rail,
                   "" if (cmp_label == "Remove from compare" and rail)
                   else "label %r, rail %s" % (cmp_label, rail))

            fn.goto(BASE + "/compare/", wait_until="domcontentloaded")
            try:
                fn.wait_for_selector(".cmp-page", timeout=15000)
            except Exception:
                pass
            listed = fn.evaluate(
                "id => !!document.querySelector('.cmp-page') && "
                "!!document.querySelector('a[href=\"/recipes/' + id + '/\"]')", recipe_id)
            report("compare page lists the recipe added on the wiki page", listed,
                   "" if listed else "no /recipes/%s/ link on /compare/" % recipe_id)

            fn.goto(recipe_url, wait_until="domcontentloaded")
            fn.wait_for_selector("#wiki-page", timeout=10000)
            fn.click('a.wp-btn[href="/hardware/"]')
            fn.wait_for_function("() => location.pathname === '/hardware/'", timeout=8000)
            report("recipe page: Check against my hardware opens /hardware/",
                   urllib.parse.urlparse(fn.url).path == "/hardware/", fn.url)

            fn.goto(recipe_url, wait_until="domcontentloaded")
            fn.wait_for_selector("#wiki-page", timeout=10000)
            fn.wait_for_timeout(400)
            vote = fn.evaluate(
                """() => { const b = document.getElementById('counter-block');
                    if (!b) return null;
                    return {hidden: b.hidden, text: (b.textContent || '').trim().slice(0, 60)}; }""")
            ok = vote is not None and (vote["hidden"] or "Did this work for you?" in vote["text"])
            report("recipe page: vote block present, hidden when no provider answers", ok,
                   "" if ok else "vote block %r" % (vote,))
            report("recipe page: no JS errors while using the features", not fn_errors,
                   "; ".join(fn_errors[:3]))
            fn_ctx.close()

            # ------------------------------ SR-631 (job B2a): landing pages
            # The records the pages are built from, read the same way the
            # build reads them, so the number check compares against data.
            try:
                import build as _build
                landing_checks(browser, _build.collect())
            except Exception as exc:  # a broken landing page must not hide the rest
                report("landing pages (SR-631)", False, str(exc).splitlines()[0])

            for tp in sorted(ctx_targets):
                report("context 1048576 renders as 1M on %s" % tp,
                       tp in ctx_seen_1m,
                       "no \"1M native\" row found in the built page")
            browser.close()
    finally:
        httpd.shutdown()

    print("wiki pages checked: %d (model + recipe + machine + build + publisher + technique, desktop + dark + 390x844)" % wiki_checked, flush=True)
    if sizes:
        import statistics
        biggest = max(sizes)
        print("html sizes: largest %s %.0f KB, median %.0f KB"
              % (biggest[1], biggest[0] / 1024.0,
                 statistics.median(s for s, _ in sizes) / 1024.0), flush=True)
    print("pages %d, fails %d" % (opened, len(fails)), flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())