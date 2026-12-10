#!/usr/bin/env python3
"""Model and recipe pages in the wiki look (SR-629 part 2a).

Renders the whole static body of every model page and every recipe page: the
short-page template from DESIGN.md (crumb chip > title + tabs > lead > three
key numbers with source tags > figures > good for / watch out > try it >
sources > history > suggest an edit, infobox on the right). Everything is
generated from directory/data -- no number is typed here, and a figure whose
data is missing is left out instead of being estimated.

Figures come from tools/figs.py (the shared diagram library). The numbers on
the figures follow the same rules as the rest of the site: the representative
speed is app.js's repDecode() (single-stream decode, chat > code > essay >
per-stream, highest non-peak), and a source tag is the measurement's own
provenance tier (box = we tested, forum = user report, vendor = their docs).
"""

from __future__ import annotations

import datetime
import html
import math
import os
import re

from tools import figs
from tools.figs import (CARD, INK, MUTE, PAPER, Fig, arrow, bars, box, esc, fit,
                        flow, leader, memory_bar, pill, text, text_w, v)

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # directory/
# The record behind a number we measured ourselves is the data file itself.
REPO_BLOB = "https://github.com/shuenrui/localhost/blob/main/directory/data"
CONTRIBUTE = "/contribute/"

STATUS_TAG = {"measured": "we", "reported": "user", "untested": "untested",
              "broken": "broke", "claimed": "docs"}
PROV_TAG = {"box": "we", "forum": "user", "vendor": "docs"}
# Source kinds: a model card, a repo or its docs are the maker's own words
# ("their docs"); a thread, post or blog is a builder's report ("user report").
KIND_TAG = {"model": "docs", "repo": "docs", "docs": "docs", "benchmark": "docs",
            "thread": "user", "post": "user", "blog": "user", "other": "user"}
TAG_WORD = figs.TAG_WORD


# --------------------------------------------------------------- data rules

def speeds(s):
    return [m for m in (s.get("measurements") or [])
            if m.get("unit") == "tok/s" and str(m.get("metric") or "").startswith("decode")]


def is_single(m):
    return m.get("concurrency") is None or m["concurrency"] <= 1


def rep_decode(s):
    """app.js repDecode(): the one speed a recipe may show."""
    rows = [m for m in speeds(s) if is_single(m)]
    for metric in ("decode_chat", "decode_code", "decode_essay", "decode_per_stream"):
        c = [m for m in rows if m.get("metric") == metric]
        if not c:
            continue
        non_peak = [m for m in c if m.get("stat") != "peak"]
        return sorted(non_peak or c, key=lambda m: -float(m["value"]))[0]
    return None


def hw_refs(s):
    out = []
    for h in s.get("hardware") or []:
        if isinstance(h, str):
            out.append((h, 1))
        elif h and h.get("id"):
            out.append((h["id"], int(h.get("count") or 1)))
    return out


def hw_label(data, hid, count=1):
    name = (data["hardware"].get(hid) or {}).get("name") or hid
    return ("%d× " % count + name) if count > 1 else name


def cmd_texts(s):
    """app.js cmdTexts(): recorded command steps, then run.command, deduped."""
    r = s.get("run") or {}
    out = []
    for st in r.get("steps") or []:
        if st.get("kind") == "cmd" and st.get("text") and st["text"] not in out:
            out.append(st["text"])
    if r.get("command") and r["command"] not in out:
        out.append(r["command"])
    return out


def is_stub_recipe(s):
    """Little data: no measurement of any kind is recorded."""
    return not (s.get("measurements") or [])


def is_stub_model(data, mid):
    mine = [s for s in data["setups"] if s.get("model") == mid]
    return not any(s.get("measurements") for s in mine)


# ------------------------------------------------------------- formatting

def num(x, nd=1):
    """A recorded number, one decimal at most, no trailing zero."""
    s = ("%." + str(nd) + "f") % float(x)
    return s.rstrip("0").rstrip(".") if "." in s else s


def params(x):
    return num(x, 2 if abs(float(x)) < 10 else 1)


def gb(x):
    if x is None:
        return None
    return num(x, 0 if float(x) >= 100 else 1) + " GB"


def ctx(n):
    """app.js ctx(): 262144 -> 256K, 1000000 -> 1.0M."""
    if n is None:
        return None
    n = int(n)
    if n >= 1000000:
        return num(n / 100000.0, 1) + "M"
    if n >= 1000:
        return str(int(round(n / 1024.0))) + "K"
    return str(n)


def date_word(iso):
    if not iso:
        return None
    try:
        d = datetime.date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)
    return "%d %s %d" % (d.day, d.strftime("%b"), d.year)


def sentences(text_, n=2, max_chars=320):
    """First n sentences of a recorded note, clipped on a sentence boundary."""
    t = " ".join(str(text_ or "").split())
    if not t:
        return ""
    out, count = [], 0
    buf = ""
    for ch in t:
        buf += ch
        if ch in ".!?" and (len(buf) > 1 and buf[-2] not in "0123456789" or buf.endswith("..")):
            out.append(buf.strip())
            buf = ""
            count += 1
            if count >= n:
                break
    if buf.strip() and count < n:
        out.append(buf.strip())
    s = " ".join(out).strip()
    if len(s) > max_chars:
        cut = s[:max_chars].rsplit(" ", 1)[0]
        s = cut.rstrip(",;:") + "…"
    elif len(s) < len(t):
        s = s.rstrip() + "…"
    return s


def plural(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else (many or one + "s"))


def quant_word(rv):
    """The quant as a reader says it: the head of quant_detail ("Q4_K_M, 2.73 GB
    (also published: ...)" -> "Q4_K_M") when it is short, else the quant field."""
    detail = (rv.get("quant_detail") or "").split(",")[0].strip()
    if detail and len(detail) <= 24:
        return detail
    return (rv.get("quant") or "").replace("gguf-", "").upper()


def tag_html(kind, word=None):
    return '<span class="wp-tag t-%s">%s</span>' % (kind, esc(word or TAG_WORD.get(kind, kind)))


def ref(n):
    return '<sup class="wp-ref"><a href="#src-%d">[%d]</a></sup>' % (n, n)


# ----------------------------------------------------------------- sources

class Sources:
    """Numbered source list; every entry carries its own tag and date."""

    def __init__(self):
        self.items = []
        self._seen = {}

    def add(self, url, text_, tag, when, external=True):
        key = (url, tag)
        if key in self._seen:
            return self._seen[key]
        n = len(self.items) + 1
        self.items.append({"n": n, "url": url, "text": text_, "tag": tag,
                           "when": when, "external": external})
        self._seen[key] = n
        return n

    def measurement(self, s, m, recipe_path):
        """The source behind one measurement: its own URL when it has one,
        otherwise the record of our own run (the data file with the method)."""
        tag = PROV_TAG.get(m.get("provenance"), "docs")
        when = "measured %s" % (date_word(m.get("date")) or "date not recorded")
        if m.get("source"):
            return self.add(m["source"], "Measurement source for %s" % (s.get("title") or s["id"]),
                            tag, when)
        return self.add("%s/setups/%s.json" % (REPO_BLOB, s["id"]),
                        "Our own run of %s: the record with its method" % (s.get("title") or s["id"]),
                        tag, when)

    def tag_of(self, n):
        """The tag of entry n, so a number wears the tag of the entry it cites."""
        for it in self.items:
            if it["n"] == n:
                return it["tag"]
        return "docs"

    def html(self):
        lis = []
        for it in self.items:
            link = ('<a href="%s" target="_blank" rel="noopener">%s</a>'
                    % (esc(it["url"], quote=True), esc(it["text"]))) if it["external"] else (
                    '<a href="%s">%s</a>' % (esc(it["url"], quote=True), esc(it["text"])))
            lis.append('<li id="src-%d" class="wp-src">%s %s <span class="wp-when">%s</span></li>'
                       % (it["n"], link, tag_html(it["tag"]), esc(it["when"] or "")))
        return '<ol class="wp-srcs">%s</ol>' % "".join(lis)


# ----------------------------------------------------------------- figures

def param_range(data):
    vals = [float((m.get("architecture") or {}).get("params_total_b"))
            for m in data["models"].values()
            if (m.get("architecture") or {}).get("params_total_b") is not None]
    return (min(vals), max(vals)) if vals else (1.0, 1.0)


def fig_model_block(data, m):
    """Figure A: one isometric block whose height is params_total_b; the part
    read per word is the highlighted slice, the rest is outline."""
    arch = m.get("architecture") or {}
    total = arch.get("params_total_b")
    if total is None:
        return None
    total = float(total)
    active = arch.get("params_active_b")
    active = float(active) if active is not None else None
    kind = arch.get("kind")
    native = (m.get("context") or {}).get("native")
    lo, hi = param_range(data)
    span = (math.log10(hi) - math.log10(lo)) or 1.0
    H = 60.0 + 160.0 * (math.log10(total) - math.log10(lo)) / span
    W, d = 720, 150
    x0 = 70 / figs._C + d
    shift = (H + 46) - x0 * figs._S
    bx, by = x0 + shift, shift
    fig = Fig(W, int(H + 240), "%s: %s parameters in total%s" % (
        m.get("name") or m.get("id"), params(total),
        (", %s read per word" % params(active)) if (kind == "moe" and active) else ""))
    moe = kind == "moe" and active is not None and active < total
    if moe:
        slice_h = H * active / total
        box(fig, bx, by, 0, d, d, slice_h, accent="blue")
        box(fig, bx, by, slice_h, d, d, H - slice_h, outline=True)
    else:
        box(fig, bx, by, 0, d, d, H, accent="blue")
    top_y = (bx + by) * figs._S - H
    foot_y = (bx + by + 2 * d) * figs._S
    right_x = (bx + d - by) * figs._C
    px = 380
    # total parameters -> the whole block
    leader(fig, px - 8, top_y + 16, right_x + 4, top_y + 26)
    pill(fig, px, top_y + 16, "%sB in total" % params(total), kind="docs", fs=13, anchor="start")
    # per word -> the highlighted slice (or the whole block when dense)
    if moe:
        sy = (bx + by) * figs._S - slice_h / 2
        leader(fig, px - 8, sy, right_x + 4, sy)
        pill(fig, px, sy, "%sB read per word" % params(active), kind="we", fs=13, anchor="start")
    elif kind == "moe":
        pill(fig, px, foot_y - 44, "share per word: not recorded", kind="untested", fs=12, anchor="start")
    else:
        pill(fig, px, foot_y - 44, "all %sB read per word" % params(total), kind="docs", fs=12,
             anchor="start")
    # context window
    if native is not None:
        pill(fig, px, foot_y - 8, "%s-token context window" % ctx(native), kind="ink", fs=12,
             anchor="start")
    fig.add(text(70, foot_y + 30, "height: parameters (log scale, one step per 10×)", fs=11.5,
                 weight=600, fill=MUTE))
    if moe:
        cap = ("Mixture-of-experts: the filled slice is the %sB of %sB read per word; the outlined "
               "rest is loaded but not read." % (params(active), params(total)))
    elif kind == "moe":
        cap = ("Mixture-of-experts: %sB in total; how much is read per word is not recorded, so the "
               "block is drawn whole." % params(total))
    else:
        cap = "Dense: the whole %sB block is read for every word." % params(total)
    return fig.render(), cap


def fig_model_speed(data, m, mine):
    """Figure B: measured tokens per second of this model's recipes, grouped
    by machine. Recipes without a measurement are not drawn."""
    rows = []
    untested = []
    for s in mine:
        rep = rep_decode(s)
        if not rep or rep.get("value") is None:
            untested.append(s)
            continue
        refs = hw_refs(s)
        machine = hw_label(data, refs[0][0], refs[0][1]) if refs else "machine not recorded"
        eng = data["engines"].get((s.get("engine") or {}).get("id")) or {}
        quant = quant_word(s.get("variation") or {})
        rows.append({"group": machine,
                     "label": "%s · %s" % (quant or "quant not recorded", eng.get("name") or (s.get("engine") or {}).get("id") or "engine not recorded"),
                     "value": float(rep["value"]),
                     "value_text": "%s tok/s" % num(rep["value"]),
                     "tag": PROV_TAG.get(rep.get("provenance"), "docs"),
                     "href": "/recipes/%s/" % s["id"]})
    if not rows:
        return None
    rows.sort(key=lambda r: (-r["value"], r["label"]))
    grouped = []
    for r in rows:  # keep machines in order of their fastest bar
        if r["group"] not in [g["group"] for g in grouped]:
            grouped.append({"group": r["group"], "rows": []})
        [g for g in grouped if g["group"] == r["group"]][0]["rows"].append(r)
    flat = [r for g in grouped for r in g["rows"]]
    fig = Fig(760, 100, "Measured tokens per second for %s, grouped by machine" % (m.get("name") or ""))
    y = bars(fig, flat, x0=8, y0=6, label_w=232, bar_w=300, row_h=30, group_h=34,
             value_w=96, tag_w=112, accent="blue")
    if untested:
        names = ", ".join(((s.get("variation") or {}).get("quant") or "?").replace("gguf-", "").upper() +
                          " " + ((data["engines"].get((s.get("engine") or {}).get("id")) or {}).get("name") or "")
                          for s in untested[:4])
        more = " +%d more" % (len(untested) - 4) if len(untested) > 4 else ""
        pill(fig, 8, y + 18, "untested", kind="untested", fs=11, anchor="start")
        fig.add(text(8 + text_w("untested", 11) + 34, y + 22,
                     fit("%s: %s%s" % (plural(len(untested), "recipe"), names, more), 600, 11.5, 600),
                     fs=11.5, weight=600, fill=MUTE))
        y += 34
    fig.h = int(y + 12)
    cap = ("Single-stream decode of every recipe for this model that has one, grouped by the first "
           "machine it lists; bar length is linear in tok/s.")
    return fig.render(), cap


def fig_recipe_flow(data, s, rep):
    """Figure A: the model file -> the engine -> the machine -> what comes out."""
    rv = s.get("variation") or {}
    re_ = s.get("engine") or {}
    eng = data["engines"].get(re_.get("id")) or {}
    refs = hw_refs(s)
    hw = data["hardware"].get(refs[0][0]) if refs else None
    size = rv.get("size_gb")
    mem = (hw or {}).get("memory_gb")
    bw = (hw or {}).get("bandwidth_gbs")
    scale_max = max([x for x in (size, mem) if x is not None] or [1.0]) or 1.0
    px_per_gb = 96.0 / float(scale_max)

    def hpx(val):
        return max(18.0, float(val) * px_per_gb) if val is not None else 40.0

    quant = quant_word(rv)
    file_lines = [gb(size) or "size not recorded"]
    if quant:
        file_lines.append(quant)
    tail = (rv.get("checkpoint") or "").split("/")[-1]
    if tail:
        file_lines.append(fit(tail, 150, 11.5, 600))
    flag = []
    if re_.get("spec_decode") and re_.get("spec_decode") != "none":
        flag.append("spec decode: %s" % re_["spec_decode"])
    elif re_.get("requires_fork"):
        flag.append("custom fork")
    else:
        flag.append("stock build, no spec decode")
    eng_lines = [eng.get("name") or re_.get("id") or "engine not recorded"] + flag
    if hw:
        mach_lines = [fit(hw.get("name") or refs[0][0], 168, 12.5, 800)]
        bits = [x for x in (("%s GB" % num(mem, 0)) if mem is not None else None,
                            ("%s GB/s" % num(bw, 0)) if bw is not None else None) if x]
        if bits:
            mach_lines.append(" · ".join(bits))
    else:
        mach_lines = ["machine not recorded"]
    stages = [
        {"title": "model file", "lines": file_lines, "height": hpx(size), "accent": "blue"},
        {"title": "engine", "lines": eng_lines, "height": 40.0, "accent": "red"},
        {"title": "machine", "lines": mach_lines, "height": hpx(mem), "accent": "green"},
    ]
    if rep:
        out = {"text": "%s tok/s" % num(rep["value"]), "tag": PROV_TAG.get(rep.get("provenance"), "docs")}
        out_cap = "The pill on the right is the recorded single-stream decode."
    elif s.get("status") == "broken":
        out = {"text": "broke", "tag": "broke"}
        out_cap = "The pill on the right says the record: this recipe is broken."
    else:
        out = {"text": "untested", "tag": "untested"}
        out_cap = "The pill on the right says the record: no speed is measured yet."
    fig = Fig(10, 10, "What this recipe is: the model file, the engine, the machine, and what comes out")
    w, h = flow(fig, stages, out=out)
    fig.w, fig.h = int(w + 16), int(h + 10)
    cap = ("The file and the machine are drawn to one GB scale (the taller block is %s); the engine "
           "block has no size. %s" % (gb(scale_max), out_cap))
    return fig.render(), cap


def gb_per_word(data, s):
    """Bytes of weights read per word: the file, times the share of parameters
    that is active (a dense model reads all of it). None when unknown."""
    size = (s.get("variation") or {}).get("size_gb")
    if size is None:
        return None
    arch = (data["models"].get(s.get("model")) or {}).get("architecture") or {}
    total, active = arch.get("params_total_b"), arch.get("params_active_b")
    if arch.get("kind") == "moe":
        if active is None or not total:
            return None
        return float(size) * float(active) / float(total)
    return float(size)


def fig_recipe_fit(data, s, rep):
    """Figure B: does the recorded requirement fit the machine's memory, and
    how close the measured speed is to the bandwidth ceiling."""
    refs = hw_refs(s)
    hw = data["hardware"].get(refs[0][0]) if refs else None
    needs = (s.get("requirements") or {}).get("memory_gb")
    mem = (hw or {}).get("memory_gb")
    bw = (hw or {}).get("bandwidth_gbs")
    parts, caps = [], []
    if needs is not None and mem is not None:
        fits = float(needs) <= float(mem)
        fig = Fig(760, 130, "Recorded memory requirement against the machine's memory")
        memory_bar(fig, 20, 40, 720, 34, total=float(mem), needs=float(needs),
                   total_label="%s on %s" % (gb(mem), hw.get("name") or refs[0][0]),
                   needs_label="needs %s" % gb(needs),
                   verdict=("fits by the recorded requirement" if fits
                            else "does not fit by the recorded requirement"),
                   verdict_kind="derived" if fits else "broke", accent="green")
        parts.append(fig.render())
        caps.append("The bar is the machine's %s of memory; the marker is this recipe's recorded "
                    "requirement of %s." % (gb(mem), gb(needs)))
    gpw = gb_per_word(data, s)
    if rep and bw and gpw:
        ceiling = float(bw) / gpw
        fig = Fig(760, 100, "Bandwidth ceiling against the measured speed")
        y = bars(fig, [
            {"label": "bandwidth ÷ GB per word", "value": ceiling,
             "value_text": "%s tok/s" % num(ceiling), "tag": "derived"},
            {"label": "measured", "value": float(rep["value"]),
             "value_text": "%s tok/s" % num(rep["value"]),
             "tag": PROV_TAG.get(rep.get("provenance"), "docs")},
        ], x0=8, y0=6, label_w=232, bar_w=300, row_h=30, value_w=96, tag_w=112, accent="green")
        fig.h = int(y + 10)
        parts.append(fig.render())
        caps.append("Ceiling = %s GB/s ÷ %s GB read per word = %s tok/s; the measured bar is the "
                    "recorded single-stream decode." % (num(bw, 0), num(gpw, 2), num(ceiling)))
    if not parts:
        return None
    return parts, caps


# ------------------------------------------------------------------- pages

def crumb(section, here, href):
    return ('<nav class="wp-crumb" aria-label="Breadcrumb"><a class="wp-chip k-%s" href="%s">%s</a>'
            '<span class="wp-crumb-sep" aria-hidden="true">›</span>'
            '<span class="wp-crumb-here">%s</span></nav>'
            % (section, esc(href, quote=True), esc(section.title()), esc(here)))


def tabs(n_sources):
    return ('<nav class="wp-tabs" aria-label="Page tabs">'
            '<a class="on" href="#article">Article</a>'
            '<a href="#sources">Sources (%d)</a>'
            '<a href="#history">History</a>'
            '<a href="#suggest">Suggest an edit</a></nav>' % n_sources)


def key_number(value, label, tag, n):
    return ('<div class="wp-num"><b class="wp-num-v">%s</b>'
            '<span class="wp-num-l">%s%s</span>%s</div>'
            % (esc(value), esc(label), ref(n) if n else "", tag_html(tag)))


def figure(svg, caption, fid):
    return ('<figure class="wp-fig" id="%s">%s<figcaption>%s</figcaption></figure>'
            % (fid, svg, esc(caption)))


def two_col(good, watch):
    def col(title, kind, items):
        if not items:
            return ""
        lis = "".join("<li>%s</li>" % i for i in items)
        return ('<section class="wp-card"><h2><span class="wp-pill p-%s">%s</span></h2><ul>%s</ul></section>'
                % (kind, title, lis))
    return '<div class="wp-two">%s%s</div>' % (col("Good for", "good", good),
                                               col("Watch out", "ink", watch))


def stub_banner(what):
    return ('<p class="wp-stub"><span class="wp-pill p-ink">Stub</span> %s</p>' % esc(what))


def history_block(rows):
    lis = "".join("<dt>%s</dt><dd>%s</dd>" % (esc(k), esc(val)) for k, val in rows)
    return ('<section class="wp-sec" id="history"><h2>History</h2>'
            '<p class="wp-note">What the record says about itself. A date the data does not carry '
            'is shown as not recorded, never filled in.</p><dl class="wp-dl">%s</dl></section>' % lis)


def suggest_block(path, what):
    return ('<section class="wp-sec" id="suggest"><h2>Suggest an edit</h2>'
            '<p>%s lives in <code>%s</code>. Read <a href="%s">how to contribute</a>, then open a '
            'pull request against that file; a number needs its source, and a number without one is '
            'deleted rather than kept.</p></section>'
            % (esc(what), esc(path), CONTRIBUTE))


def page(kind, ident, section, here, title, n_sources, stub, stub_text, lead, nums, figs_html,
         good, watch, try_html, actions_html, sources_html, history_html, suggest_html, infobox_html):
    return (
        '<div class="wp" id="wiki-page" data-wiki="%s" data-id="%s" data-stub="%d">'
        "%s"
        '<header class="wp-head"><h1>%s</h1>%s</header>'
        "%s"
        '<div class="wp-layout"><article class="wp-article" id="article">'
        '<p class="wp-lead">%s</p>'
        '<section class="wp-nums" aria-label="Key numbers">%s</section>'
        "%s%s%s%s%s%s%s"
        "</article>"
        '<aside class="wp-infobox" aria-label="Facts">%s</aside>'
        "</div></div>"
        % (kind, esc(ident, quote=True), 1 if stub else 0, crumb(section, here, "/%s/" % section),
           esc(title), tabs(n_sources), stub_banner(stub_text) if stub else "",
           lead, "".join(nums), figs_html, two_col(good, watch), try_html, actions_html,
           sources_html, history_html, suggest_html, infobox_html))


def infobox(title, rows, see):
    dl = "".join("<dt>%s</dt><dd>%s</dd>" % (esc(k), val) for k, val in rows)
    links = "".join('<a class="wp-pill" href="%s">%s</a>' % (esc(href, quote=True), esc(label))
                    for label, href in see)
    return ('<div class="wp-card wp-ibx"><h2>%s</h2><dl class="wp-dl">%s</dl>'
            '<div class="wp-see"><h3>See also</h3>%s</div></div>'
            % (esc(title), dl, links))


def link(href, label, external=False):
    if external:
        return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(href, quote=True), esc(label))
    return '<a href="%s">%s</a>' % (esc(href, quote=True), esc(label))


# ------------------------------------------------------------- model page

def model_page(data, mid):
    m = data["models"][mid]
    mine = [s for s in data["setups"] if s.get("model") == mid]
    arch = m.get("architecture") or {}
    c = m.get("context") or {}
    name = m.get("name") or mid
    src = Sources()
    card = src.add(m["url"], "Model card: %s" % name, "docs",
                   "record updated %s" % (date_word(m.get("updated")) or "not recorded"))
    reps = [(s, rep_decode(s)) for s in mine]
    reps = [(s, r) for s, r in reps if r]
    box_measured = [(s, r) for s, r in reps if r.get("provenance") == "box"]
    # Every speed drawn on the page gets its own numbered source; the tags on
    # the bars and rows are the same entries the Sources list carries.
    cite = {s["id"]: src.measurement(s, r, "/recipes/%s/" % s["id"]) for s, r in reps}

    total = arch.get("params_total_b")
    active = arch.get("params_active_b")
    kind = arch.get("kind")
    moe = kind == "moe"

    # ---- key numbers (three when the data supports three)
    nums = []
    if total is not None:
        nums.append(key_number("%sB" % params(total), "parameters in total", "docs", card))
    if moe and active is not None:
        nums.append(key_number("%sB" % params(active), "read per word", "docs", card))
    elif not moe and total is not None:
        nums.append(key_number("%sB" % params(total), "read per word, all of it", "docs", card))
    fastest = max(reps, key=lambda sr: float(sr[1]["value"])) if reps else None
    if fastest:
        s, r = fastest
        nums.append(key_number("%s tok/s" % num(r["value"]),
                               "fastest recorded, single stream", PROV_TAG.get(r.get("provenance"), "docs"),
                               cite[s["id"]]))
    elif c.get("native") is not None:
        nums.append(key_number("%s tokens" % ctx(c["native"]), "native context window", "docs", card))

    # ---- lead: two sentences from data
    kind_word = "mixture-of-experts" if moe else "dense"
    s1 = "%s is a %s model with %sB parameters in total" % (name, kind_word, params(total)) if total is not None \
        else "%s is a %s model" % (name, kind_word)
    if moe and active is not None:
        s1 += ", %sB of them read per word" % params(active)
    machines = {r[0] for s in mine for r in hw_refs(s)}
    if box_measured:
        s2 = ("This wiki records %s for it on %s; %d of them measured on our own machine"
              % (plural(len(mine), "recipe"), plural(len(machines), "machine"), len(box_measured)))
    elif reps:
        s2 = ("This wiki records %s for it on %s; none has been measured on our own machine yet"
              % (plural(len(mine), "recipe"), plural(len(machines), "machine")))
    else:
        s2 = ("This wiki records %s for it on %s, none of them measured yet"
              % (plural(len(mine), "recipe"), plural(len(machines), "machine")))
    lead = "%s. %s." % (s1, s2)

    # ---- figures
    figs_html = []
    fa = fig_model_block(data, m)
    if fa:
        figs_html.append(figure(fa[0], fa[1], "fig-what"))
    fb = fig_model_speed(data, m, mine)
    if fb:
        figs_html.append(figure(fb[0], fb[1], "fig-speed"))

    # ---- good for / watch out (2-3 bullets in total)
    good, watch = [], []
    if moe and active is not None and total:
        good.append("Reads %sB per word out of %sB in total." % (params(active), params(total)))
    elif total is not None:
        good.append("Dense: all %sB parameters are read for every word." % params(total))
    if box_measured:
        good.append("%d of its recipes were measured on our own machine." % len(box_measured))
    if m.get("known_regressions"):
        watch.append(esc(sentences(m["known_regressions"][0], 2)))
    elif m.get("notes"):
        watch.append(esc(sentences(m["notes"][0], 2)))
    untested = [s for s in mine if not s.get("measurements")]
    if untested:
        watch.append("%s of its %s have no measurement yet."
                     % (plural(len(untested), "recipe"), plural(len(mine), "recipe")))
    good, watch = good[:2], watch[:2]
    if len(good) + len(watch) > 3:
        watch = watch[:1] if len(good) >= 2 else watch[:2]

    # ---- try it: the recipes we measured
    if box_measured:
        rows = []
        for s, r in sorted(box_measured, key=lambda sr: -float(sr[1]["value"])):
            refs = hw_refs(s)
            eng = data["engines"].get((s.get("engine") or {}).get("id")) or {}
            rows.append(
                '<a class="wp-trow" href="/recipes/%s/"><span class="wp-trow-n">%s%s</span>'
                '<span class="wp-trow-m">%s · %s</span>%s<b class="wp-trow-v">%s tok/s</b></a>'
                % (esc(s["id"], quote=True), esc(s.get("title") or s["id"]), ref(cite[s["id"]]),
                   esc(hw_label(data, refs[0][0], refs[0][1]) if refs else "machine not recorded"),
                   esc(eng.get("name") or (s.get("engine") or {}).get("id") or "engine not recorded"),
                   tag_html("we"), num(r["value"])))
        try_html = ('<section class="wp-sec" id="try"><h2>Try it</h2>'
                    '<p class="wp-note">The recipes we measured for this model, fastest first.</p>%s</section>'
                    % "".join(rows))
    else:
        try_html = ('<section class="wp-sec" id="try"><h2>Try it</h2>'
                    '<p>No recipe for this model has been measured on our own machine yet. '
                    '%s</p></section>'
                    % link("/recipes/?family=%s" % mid, "See all %s for it." % plural(len(mine), "recipe")))

    # ---- infobox
    pub = data["publishers"].get(m.get("publisher")) or {}
    rows = [("Type", ("Mixture of experts" if moe else "Dense") + (" · hybrid layers" if arch.get("hybrid") else ""))]
    if total is not None:
        rows.append(("Parameters", "%sB in total" % params(total)))
    rows.append(("Per word", ("%sB" % params(active)) if (moe and active is not None)
                 else ("all of it" if not moe else "not recorded")))
    if c.get("native") is not None:
        rows.append(("Context", "%s native%s" % (ctx(c["native"]),
                     (" · %s max" % ctx(c["max"])) if c.get("max") and c.get("max") != c.get("native") else "")))
    rows.append(("Modalities", " · ".join(m.get("modalities") or []) or "not recorded"))
    rows.append(("License", m.get("license") or "not recorded"))
    rows.append(("Released", date_word(m.get("released")) or "not recorded"))
    if pub:
        rows.append(("Publisher", link("/publishers/%s/" % m["publisher"], pub.get("name") or m["publisher"])))
    rows.append(("Official card", link(m["url"], "model card", external=True)))
    rows.append(("Recipes", link("/recipes/?family=%s" % mid, plural(len(mine), "recipe"))))
    see = [("All recipes", "/recipes/"), ("Check my hardware", "/hardware/")]
    for hid in sorted(machines)[:4]:
        see.append((hw_label(data, hid), "/hardware/%s/" % hid))
    for eid in sorted({(s.get("engine") or {}).get("id") for s in mine if (s.get("engine") or {}).get("id")})[:4]:
        e = data["engines"].get(eid) or {}
        see.append((e.get("name") or eid, "/builds/%s/" % eid))

    measured_dates = [r.get("date") for _, r in reps if r.get("date")]
    history = history_block([
        ("Added to this wiki", "not recorded in the data"),
        ("Last measured", date_word(max(measured_dates)) if measured_dates else "no measurement recorded"),
        ("Record last updated", date_word(m.get("updated")) or "not recorded"),
        ("Released", date_word(m.get("released")) or "not recorded"),
    ])
    sources_html = ('<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>' % src.html())
    suggest = suggest_block("directory/data/models/%s.json" % mid, "This page")
    stub = is_stub_model(data, mid)
    stub_text = ("Nothing has been measured for this model yet: the parts below are what the record "
                 "does carry.")
    body = page("model", mid, "models", name, name, len(src.items), stub, stub_text, lead, nums,
                "".join(figs_html), good, watch, try_html, "", sources_html, history, suggest,
                infobox(name, rows, see))
    return body


# ------------------------------------------------------------ recipe page

def recipe_page(data, sid):
    s = next(x for x in data["setups"] if x["id"] == sid)
    m = data["models"].get(s.get("model")) or {}
    rv = s.get("variation") or {}
    re_ = s.get("engine") or {}
    eng = data["engines"].get(re_.get("id")) or {}
    req = s.get("requirements") or {}
    refs = hw_refs(s)
    hw = data["hardware"].get(refs[0][0]) if refs else None
    rep = rep_decode(s)
    title = s.get("title") or sid
    src = Sources()
    when_updated = "record updated %s" % (date_word(s.get("updated")) or "not recorded")
    # The record's own sources first (their notes say what each one backs);
    # the checkpoint page and the run repository follow when they are not
    # already in that list. Tags never blend: an entry is (url, tag).
    first_src = None
    for x in s.get("sources") or []:
        n = src.add(x["url"], "%s: %s" % (x.get("kind") or "source", x.get("note") or ""),
                    KIND_TAG.get(x.get("kind"), "docs"), when_updated)
        first_src = first_src or n
    ckpt = src.add(rv.get("url"), "Checkpoint page: %s" % (rv.get("checkpoint") or "not recorded"),
                   "docs", when_updated)
    repo = (s.get("run") or {}).get("repo")
    if repo:
        src.add(repo, "Run repository", "docs", when_updated)
    rep_n = src.measurement(s, rep, "/recipes/%s/" % sid) if rep else None

    # ---- key numbers
    nums = []
    if rv.get("size_gb") is not None:
        nums.append(key_number(gb(rv["size_gb"]), "model file", "docs", ckpt))
    if req.get("memory_gb") is not None:
        mem_meas = [x for x in (s.get("measurements") or []) if x.get("metric") == "memory_gb"]
        if mem_meas:
            mm = sorted(mem_meas, key=lambda x: (x.get("provenance") != "box", -float(x["value"])))[0]
            n = src.measurement(s, mm, "/recipes/%s/" % sid)
            nums.append(key_number(gb(req["memory_gb"]), "memory it needs",
                                   PROV_TAG.get(mm.get("provenance"), "docs"), n))
        else:
            nums.append(key_number(gb(req["memory_gb"]), "memory it needs",
                                   src.tag_of(first_src), first_src))
    if rep:
        nums.append(key_number("%s tok/s" % num(rep["value"]), "single-stream decode",
                               PROV_TAG.get(rep.get("provenance"), "docs"), rep_n))

    # ---- lead
    quant = quant_word(rv)
    s1 = "%s runs %s (%s, %s) served by %s" % (
        title, rv.get("checkpoint") or "an unrecorded checkpoint",
        quant or "quant not recorded", gb(rv.get("size_gb")) or "size not recorded",
        eng.get("name") or re_.get("id") or "an unrecorded engine")
    if hw:
        s1 += " on %s" % (hw.get("name") or refs[0][0])
    if rep:
        prov = rep.get("provenance")
        who = {"box": "we measured", "forum": "a community builder reported",
               "vendor": "the publisher claims"}[prov]
        s2 = "Its single-stream decode is %s tok/s, which %s on %s" % (
            num(rep["value"]), who, date_word(rep.get("date")) or "an unrecorded date")
    elif s.get("status") == "broken":
        s2 = "It is recorded as broken: it did not run as written"
    else:
        s2 = "No speed has been measured for it yet"
    lead = "%s. %s." % (s1, s2)

    # ---- figures
    figs_html = []
    fa = fig_recipe_flow(data, s, rep)
    figs_html.append(figure(fa[0], fa[1], "fig-what"))
    fb = fig_recipe_fit(data, s, rep)
    if fb:
        for i, (svg, cap) in enumerate(zip(fb[0], fb[1])):
            figs_html.append(figure(svg, cap, "fig-fit-%d" % (i + 1)))

    # ---- good for / watch out
    good, watch = [], []
    broken = s.get("status") == "broken"
    cmds = cmd_texts(s)
    if not broken:
        if rep and rep.get("provenance") == "box":
            good.append("Measured on our own machine: %s tok/s on %s."
                        % (num(rep["value"]), date_word(rep.get("date")) or "an unrecorded date"))
        elif rep:
            good.append("A recorded single-stream decode of %s tok/s." % num(rep["value"]))
        if not re_.get("requires_fork") and len(cmds) == 1:
            good.append("One command on a stock %s build." % (eng.get("name") or re_.get("id") or "engine"))
        caps = s.get("capabilities") or {}
        cap_on = [w for k, w in (("tools", "tool calling"), ("thinking", "thinking mode"),
                                 ("vision", "vision")) if caps.get(k) is True]
        if cap_on and len(good) < 2:
            good.append("Recorded as working: %s." % ", ".join(cap_on))
    if broken:
        kf = [f for f in (s.get("known_failures") or []) if f.get("status") not in ("resolved", "fixed")]
        if kf:
            watch.append(esc(sentences(kf[0].get("effect") or kf[0].get("trigger"), 2)))
    measured = bool(s.get("measurements"))
    for cv in s.get("caveats") or []:
        if len(watch) >= 2:
            break
        # A caveat that says the recipe is untested cannot stand on a page that
        # shows its measurements (six records still carry the radar's intake
        # note after they were measured); the data file keeps the sentence.
        if measured and re.match(r"^\s*untested\b", cv, re.I):
            continue
        watch.append(esc(sentences(cv, 2)))
    if re_.get("requires_fork") and len(watch) < 2:
        watch.append("Needs a custom fork of %s." % (eng.get("name") or re_.get("id") or "the engine"))
    good, watch = good[:2], watch[:2]
    if len(good) + len(watch) > 3:
        watch = watch[:1] if len(good) >= 2 else watch[:2]

    # ---- try it: the exact command
    if cmds:
        blocks = []
        for i, cmd in enumerate(cmds):
            blocks.append('<div class="wp-cmd"><code>%s</code>'
                          '<button type="button" class="copy wp-copy" data-copy="%s">%s</button></div>'
                          % (esc(cmd), esc(cmd, quote=True),
                             "Copy launch command" if i == 0 else "Copy"))
        steps = [st for st in ((s.get("run") or {}).get("steps") or []) if st.get("kind") == "do"]
        pre = "".join('<li class="wp-do">%s</li>' % esc(st.get("text")) for st in steps[:3])
        try_html = ('<section class="wp-sec" id="try"><h2>Try it</h2>'
                    '<p class="wp-note">The exact command as recorded. Nothing here is generated.</p>'
                    '%s%s</section>'
                    % ('<ol class="wp-steps">%s</ol>' % pre if pre else "", "".join(blocks)))
    else:
        try_html = ('<section class="wp-sec" id="try"><h2>Try it</h2>'
                    '<p>No launch command is recorded for this recipe; %s is the source. %s</p>'
                    '<div class="wp-cmd"><code>%s</code>'
                    '<button type="button" class="copy wp-copy" data-copy="%s">Copy recipe link</button>'
                    "</div></section>"
                    % ("the linked repository" if repo else "the record",
                       link(repo, "Open it", external=True) if repo else "",
                       esc("https://local.innstance.app/recipes/%s/" % sid),
                       esc("https://local.innstance.app/recipes/%s/" % sid, quote=True)))

    # ---- actions: copy is in Try it; hardware check and compare live here.
    # The vote block placeholder (SR-608 "worked on my machine"): app.js's
    # enhanceWikiPage finds this div and runs initCounter only when the
    # recipe body is static, so the slot must ship in the HTML. It stays
    # hidden unless the counter's /health answers within 3 s.
    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/hardware/">Check against my hardware</a>'
               '<button type="button" class="wp-btn" data-cmp="%s">Add to compare</button>'
               '</div>'
               '<div class="counter-block" id="counter-block" hidden></div>'
               % esc(sid, quote=True))

    # ---- infobox
    rows = [("Checkpoint", link(rv.get("url"), rv.get("checkpoint") or "not recorded", external=True)
             if rv.get("url") else esc(rv.get("checkpoint") or "not recorded"))]
    rows.append(("Quant", esc(rv.get("quant_detail") or rv.get("quant") or "not recorded")))
    if rv.get("size_gb") is not None:
        rows.append(("File size", gb(rv["size_gb"])))
    rows.append(("Engine", link("/builds/%s/" % re_.get("id"), eng.get("name") or re_.get("id") or "not recorded")
                 if re_.get("id") in data["engines"] else esc(re_.get("id") or "not recorded")))
    if refs:
        links = [link("/hardware/%s/" % hid, hw_label(data, hid, n)) for hid, n in refs[:3]]
        more = " +%d" % (len(refs) - 3) if len(refs) > 3 else ""
        rows.append(("Machine", " · ".join(links) + more))
    rows.append(("Memory needed", gb(req.get("memory_gb")) or "not recorded"))
    rows.append(("Disk", gb(req.get("disk_gb")) or "not recorded"))
    rows.append(("Status", tag_html(STATUS_TAG.get(s.get("status"), "untested"),
                                    {"measured": "measured", "reported": "reported",
                                     "untested": "untested", "broken": "broken",
                                     "claimed": "claimed"}.get(s.get("status"), s.get("status") or "unrecorded"))))
    dates = [x.get("date") for x in (s.get("measurements") or []) if x.get("date")]
    rows.append(("Last measured", date_word(max(dates)) if dates else "no measurement recorded"))
    rows.append(("Record updated", date_word(s.get("updated")) or "not recorded"))
    see = [(m.get("name") or s.get("model"), "/models/%s/" % s["model"]),
           ("All recipes for this model", "/recipes/?family=%s" % s["model"]),
           ("All recipes", "/recipes/")]
    if refs:
        see.append((hw_label(data, refs[0][0], refs[0][1]), "/hardware/%s/" % refs[0][0]))
    if re_.get("id") in data["engines"]:
        see.append((eng.get("name") or re_.get("id"), "/builds/%s/" % re_.get("id")))
    if rv.get("publisher") in data["publishers"]:
        p = data["publishers"][rv["publisher"]]
        see.append((p.get("name") or rv["publisher"], "/publishers/%s/" % rv["publisher"]))

    history = history_block([
        ("Added to this wiki", "not recorded in the data"),
        ("Last measured", date_word(max(dates)) if dates else "no measurement recorded"),
        ("Record last updated", date_word(s.get("updated")) or "not recorded"),
        ("Measurements on record", str(len(s.get("measurements") or []))),
    ])
    sources_html = ('<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>' % src.html())
    suggest = suggest_block("directory/data/setups/%s.json" % sid, "This page")
    stub = is_stub_recipe(s)
    stub_text = ("Nothing has been measured for this recipe yet: the parts below are what the record "
                 "does carry.")
    body = page("recipe", sid, "recipes", title, title, len(src.items), stub, stub_text, lead, nums,
                "".join(figs_html), good, watch, try_html, actions, sources_html, history, suggest,
                infobox(title, rows, see))
    return body


# ------------------------------------------------------------ article page

def fig_moe():
    """The one figure an MoE article needs: a token, a router that scores
    every expert, and only the picked experts doing work. Static SVG, same
    --w-* palette as the model-page figures, so the dark toggle carries it."""
    f = figs.Fig(760, 250, "A token arrives; the router scores all four experts; two are read, two are skipped")

    def rect(x, y, w, h, fill, stroke, sw=2.0, dash=""):
        return f.add('<rect x="%d" y="%d" width="%d" height="%d" rx="12" '
                     'style="fill:%s;stroke:%s;stroke-width:%.1f%s"/>'
                     % (x, y, w, h, fill, stroke, sw,
                        (";stroke-dasharray:" + dash) if dash else ""))

    # token
    rect(16, 104, 92, 42, "var(--w-face)", "var(--w-ink)")
    f.add(text(62, 130, "a token", fs=14, anchor="middle"))
    # router
    rect(148, 100, 122, 50, "var(--w-card)", "var(--w-ink)")
    f.add(text(209, 122, "router", fs=15, anchor="middle"))
    f.add(text(209, 140, "scores all", fs=10.5, weight=400, fill=MUTE, anchor="middle"))
    arrow(f, 110, 125, 144, 125)
    # experts: y positions fan out from the router
    ys = [22, 86, 150, 214]
    names = ["expert 1", "expert 2", "expert 3", "expert 4"]
    active = {1, 2}
    for i, y in enumerate(ys):
        on = i in active
        rect(330, y, 132, 40,
             "var(--w-card)" if on else "var(--w-paper)",
             "var(--w-ink)" if on else MUTE,
             2.5 if on else 1.5,
             "" if on else "5 4")
        f.add(text(396, y + 25, names[i], fs=13,
                    weight=700 if on else 400,
                    fill=INK if on else MUTE, anchor="middle"))
        arrow(f, 272, 125, 326, y + 20)
        lab = "read for this token" if on else "not read"
        f.add(text(478, y + 25, lab, fs=11.5, weight=400,
                   fill=INK if on else MUTE))
    return f.render()


def article_page(data, aid):
    """A wiki article rendered from directory/data/articles/<id>.json
    (SR-629). The data carries the words; the numbers carry source refs that
    must exist in sources[]; a quote is shown with the entry it cites. No
    number and no quote is invented here -- tools/check_sources.py (SR-630)
    is the gate that proves each quote is really on its page."""
    a = data["articles"][aid]
    title = a["title"]
    src = Sources()
    for s in a["sources"]:
        src.add(s["url"], s.get("note") or s["url"],
                KIND_TAG.get(s.get("kind"), "docs"),
                "checked %s" % (date_word(s.get("checked")) or "not recorded"))

    nums = []
    for kn in a.get("key_numbers") or []:
        nums.append(key_number(kn["value"], kn["label"],
                               src.tag_of(kn["ref"]), kn["ref"]))

    # quote n renders against source n+1 (its url's position in sources[])
    src_n = {}
    for i, s in enumerate(a["sources"]):
        src_n.setdefault(s["url"], i + 1)

    sec_html = []
    for sec in a.get("sections") or []:
        inner = "".join("<p>%s</p>" % esc(p) for p in sec.get("paras") or [])
        for qi in sec.get("quotes") or []:
            q = a["quotes"][qi]
            n = src_n.get(q["url"], qi + 1)
            inner += ('<blockquote class="wp-quote"><p>%s</p>'
                      '<cite>%s%s</cite></blockquote>'
                      % (esc(q["text"]), "the source says", ref(n)))
        sec_html.append('<section class="wp-sec"><h2>%s</h2>%s</section>'
                        % (esc(sec["h"]), inner))
    body_html = "".join(sec_html)

    fig_html = figure(fig_moe(),
                      "One token, one small decision: the router reads every expert score "
                      "and sends the token to a few. Mixtral does this with 8 experts and "
                      "picks 2 per token." + ref(2),
                      "fig-moe")

    def bullets(items):
        out = []
        for it in items or []:
            if isinstance(it, dict):
                out.append("%s%s" % (esc(it["text"]),
                                     ref(it["ref"]) if it.get("ref") else ""))
            else:
                out.append(esc(it))
        return out

    go = a.get("go_deeper") or []
    go_html = ""
    if go:
        lis = "".join('<li>%s</li>' % link(g["href"], g["label"]) for g in go)
        go_html = ('<section class="wp-sec" id="try"><h2>Go deeper</h2>'
                   '<ul>%s</ul></section>' % lis)

    hist = history_block([(h["k"], h["v"]) for h in a.get("history") or []])
    sources_html = ('<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>'
                    % src.html())
    suggest = suggest_block("directory/data/articles/%s.json" % aid, "This article")

    rows = [
        ("Section", "Wiki article"),
        ("Sources", "%d, each opened on %s" % (len(a["sources"]),
         date_word(a.get("updated")) or "record")),
        ("Quotes", "shown verbatim, checked against their page"),
        ("Last updated", date_word(a.get("updated")) or "not recorded"),
    ]
    see = [("The local AI wiki", "/wiki/"), ("All models", "/models/"),
           ("All recipes", "/recipes/")]
    inf = infobox(title, rows, see)

    body = page("article", aid, "wiki", title, title, len(src.items),
                False, "", esc(a["summary"]), nums,
                fig_html + body_html,
                bullets(a.get("good_for")), bullets(a.get("watch_out")),
                go_html, "", sources_html, hist, suggest, inf)
    return body
