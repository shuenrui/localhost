#!/usr/bin/env python3
"""Model, recipe, machine and build pages in the wiki look (SR-629 part 2a/2b).

Renders the whole static body of every model, recipe, machine and build page:
the short-page template from DESIGN.md (crumb chip > title + tabs > lead >
three key numbers with source tags > figures > good for / watch out > try it >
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
REPO_ROOT = "https://github.com/shuenrui/localhost/blob/main"
REPO_BLOB = REPO_ROOT + "/directory/data"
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


def rep_score(s):
    """The one non-speed measurement a decision recipe shows when no decode
    speed exists: a Decision Index score (quality_index) outranks per-check
    rates (bench_other). Decision models answer /v1/systemone, so a decode
    metric never applies to them — their absence is not "nothing measured"."""
    box = [m for m in (s.get("measurements") or [])
           if m.get("provenance") == "box" and m.get("value") is not None
           and m.get("metric") in ("quality_index", "bench_other")]
    qi = [x for x in box if x["metric"] == "quality_index"]
    if qi:
        return sorted(qi, key=lambda x: -float(x["value"]))[0]
    return box[0] if box else None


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
    """app.js ctx(): 262144 -> 256K, 1048576 -> 1M. The M branch must divide
    by 1e6 (app.js: Math.round(n/100000)/10); dividing by 1e5 and appending
    "M" rendered 1,048,576 as 10.5M on 18 pages (found 25 Dec)."""
    if n is None:
        return None
    n = int(n)
    if n >= 1000000:
        return num(round(n / 100000.0) / 10.0, 1) + "M"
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


def two_col(good, watch, watch_kind="ink"):
    def col(title, kind, items):
        if not items:
            return ""
        lis = "".join("<li>%s</li>" % i for i in items)
        return ('<section class="wp-card"><h2><span class="wp-pill p-%s">%s</span></h2><ul>%s</ul></section>'
                % (kind, title, lis))
    return '<div class="wp-two">%s%s</div>' % (col("Good for", "good", good),
                                               col("Watch out", watch_kind, watch))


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
         good, watch, try_html, actions_html, sources_html, history_html, suggest_html, infobox_html,
         watch_kind="ink"):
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
        % (kind, esc(ident, quote=True), 1 if stub else 0,
           crumb(section, here, "/" if section == "wiki" else "/%s/" % section),
           esc(title), tabs(n_sources), stub_banner(stub_text) if stub else "",
           lead, "".join(nums), figs_html, two_col(good, watch, watch_kind), try_html, actions_html,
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


# ------------------------------------------------------- people and builds
# A build is linked to the people who make it, and a publisher to the builds
# it makes, from the records alone: the GitHub owner of the build's repo must
# equal the GitHub owner of the publisher's home page (case-insensitive).
# A few publishers are recorded with a Hugging Face org or their own site as
# their home, so no owner can be read from the URL; those pairs are named
# here, in code, and never written into the data files. mlx-community is
# deliberately absent: it is a community org for MLX exports, not the maker
# of any build recorded here.
BUILD_MAKER_ALIASES = {
    "unsloth-studio": "unsloth",
    "ollama": "ollama",
    "llama-cpp": "ggml-org",
    "strata": "strata-engine",
    "atomic-chat": "atomicchat",
    "cactus": "cactus-compute",
    "tensorrt-llm": "nvidia",  # repo NVIDIA/TensorRT-LLM; nvidia's record points at huggingface.co/nvidia
}


def gh_owner(url):
    """The GitHub owner of a repo or profile URL, lower-cased; None when the
    URL is not a github.com address (Hugging Face, a vendor's own site, ...)."""
    m = re.match(r"https?://(?:www\.)?github\.com/([^/?#]+)", (url or "").strip(), re.I)
    return m.group(1).lower() if m else None


def build_makers(data):
    """build id -> publisher id, for every build whose maker is recorded.

    One maker per build: an alias wins over an owner match, and an owner that
    several publisher records share resolves to the first id in sorted order,
    so the mapping cannot change between builds.
    """
    pubs = data.get("publishers") or {}
    builds = data.get("builds") or {}
    by_owner = {}
    for pid in sorted(pubs):
        owner = gh_owner((pubs[pid] or {}).get("url"))
        if owner and owner not in by_owner:
            by_owner[owner] = pid
    out = {}
    for bid in sorted(builds):
        pid = BUILD_MAKER_ALIASES.get(bid) or by_owner.get(gh_owner((builds[bid] or {}).get("url")) or "")
        if pid in pubs:
            out[bid] = pid
    return out


def builds_of(data, makers, pid):
    """The ids of the builds one publisher makes, in name order."""
    builds = data.get("builds") or {}
    return sorted((bid for bid, m in makers.items() if m == pid),
                  key=lambda x: ((builds[x].get("name") or x).lower(), x))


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
    # A recipe can be measured on our box with checks, not speed: decision
    # models (Clef, Tev1, Laya) answer /v1/systemone and carry quality_index /
    # bench_other; task models (3D-coder, nuextract, the uncensored guards,
    # the Fable A/B run) booked bench_other pass-rates too. None of them has
    # a decode row, which is not "nothing measured" (found 25 Dec: the page
    # said nothing was measured next to a booked Clef-2 75.71 / Clef-Flash
    # checks).
    speed_ids = {s["id"] for s, _ in box_measured}
    scored = []
    for s in mine:
        if s["id"] in speed_ids:
            continue
        r = rep_score(s)
        if r:
            scored.append((s, r))
    measured_any = len(box_measured) + len(scored)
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
    elif scored:
        s, r = max(scored, key=lambda sr: float(sr[1]["value"]))
        n_q = src.measurement(s, r, "/recipes/%s/" % s["id"])
        unit = {"quality_index": "score", "bench_other": "%"}.get(r["metric"], r.get("unit") or "")
        label = ("best measured decision score" if r["metric"] == "quality_index"
                 else "measured on our own machine")
        nums.append(key_number(("%s %s" % (num(r["value"]), unit)).strip(),
                               label, "we", n_q))
    elif c.get("native") is not None:
        nums.append(key_number("%s tokens" % ctx(c["native"]), "native context window", "docs", card))

    # ---- lead: two sentences from data
    kind_word = "mixture-of-experts" if moe else "dense"
    s1 = "%s is a %s model with %sB parameters in total" % (name, kind_word, params(total)) if total is not None \
        else "%s is a %s model" % (name, kind_word)
    if moe and active is not None:
        s1 += ", %sB of them read per word" % params(active)
    machines = {r[0] for s in mine for r in hw_refs(s)}
    if box_measured or scored:
        s2 = ("This wiki records %s for it on %s; %d of them measured on our own machine"
              % (plural(len(mine), "recipe"), plural(len(machines), "machine"), measured_any))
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
    if measured_any:
        good.append("%d of its recipes were measured on our own machine." % measured_any)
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
    elif scored:
        rows = []
        for s, r in sorted(scored, key=lambda sr: -float(sr[1]["value"])):
            refs = hw_refs(s)
            eng = data["engines"].get((s.get("engine") or {}).get("id")) or {}
            n_q = src.measurement(s, r, "/recipes/%s/" % s["id"])
            unit = {"quality_index": "score", "bench_other": "%"}.get(r["metric"], r.get("unit") or "")
            rows.append(
                '<a class="wp-trow" href="/recipes/%s/"><span class="wp-trow-n">%s%s</span>'
                '<span class="wp-trow-m">%s · %s</span>%s<b class="wp-trow-v">%s %s</b></a>'
                % (esc(s["id"], quote=True), esc(s.get("title") or s["id"]), ref(n_q),
                   esc(hw_label(data, refs[0][0], refs[0][1]) if refs else "machine not recorded"),
                   esc(eng.get("name") or (s.get("engine") or {}).get("id") or "engine not recorded"),
                   tag_html("we"), num(r["value"]), unit))
        try_html = ('<section class="wp-sec" id="try"><h2>Try it</h2>'
                    '<p class="wp-note">The recipes we measured for this model. These rows carry '
                    'measured accuracy checks; no single-stream decode row exists for them.</p>%s'
                    '</section>'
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
    elif (r := rep_score(s)):
        unit = {"quality_index": "score", "bench_other": "%"}.get(r["metric"], r.get("unit") or "")
        s2 = ("It was measured on our own machine (%s%s, %s); no single-stream decode row "
              "is recorded for it"
              % (num(r["value"]), (" " + unit) if unit else "",
                 date_word(r.get("date")) or "date not recorded"))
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

    # The router figure belongs to the MoE article only. Every other article
    # ships its words and numbers with no figure — none is invented for them.
    fig_html = ""
    if aid == "moe":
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
    see = [("The local AI wiki", "/"), ("All models", "/models/"),
           ("All recipes", "/recipes/")]
    inf = infobox(title, rows, see)

    body = page("article", aid, "wiki", title, title, len(src.items),
                False, "", esc(a["summary"]), nums,
                fig_html + body_html,
                bullets(a.get("good_for")), bullets(a.get("watch_out")),
                go_html, "", sources_html, hist, suggest, inf)
    return body


# ------------------------------------------------------------- machine page

# Build-record tags are written in the data's own words; map them to the
# site's four source tags (their docs / paper = blue, we tested = green,
# user report = yellow, broke = red).
BUILD_TAG = {"their-docs": "docs", "paper": "docs", "docs": "docs",
             "we-tested": "we", "we": "we", "user-report": "user",
             "user": "user", "broke": "broke"}
KIND_WORD = {"engine": "inference engine", "app": "application", "tool": "tool",
             "community-build": "community build", "guide": "guide", "category": "category of builds"}


def _block_at(fig, cx, base, w, d, h, accent):
    """Place an isometric block centred on screen x=cx with its footprint's
    front (bottom) corner at screen y=base. Same projection as figs.box."""
    yb = base - (w + d) * figs._S
    x = (2 * yb + cx / figs._C) / 2.0
    y = (2 * yb - cx / figs._C) / 2.0
    return box(fig, x, y, 0, w, d, h, accent=accent)


def _machine_fit(data, h, mine):
    """The recipes that fit within 75% of this machine's memory, one row per
    model (its fastest measured single-stream decode). Returns
    (rows, qual_count, untested_qual); rows are (setup, rep, size_gb)."""
    mem = h.get("memory_gb")
    qual, untested = [], 0
    for s in mine:
        size = (s.get("variation") or {}).get("size_gb")
        if size is None or mem is None or float(size) > 0.75 * float(mem):
            continue
        rep = rep_decode(s)
        if not rep or rep.get("value") is None:
            untested += 1
            continue
        qual.append((s, rep, float(size)))
    best = {}
    for s, rep, size in qual:
        mid = s.get("model")
        if mid not in best or float(rep["value"]) > float(best[mid][1]["value"]):
            best[mid] = (s, rep, size)
    rows = sorted(best.values(), key=lambda t: -float(t[1]["value"]))
    return rows, len(qual), untested


def fig_machine_numbers(data, h):
    """Figure A: one block of the machine and the two numbers that decide
    everything -- memory (with the usable share marked) and bandwidth. Each
    bar has its own scale (GB vs GB/s); nothing is drawn to a shared scale."""
    mem = h.get("memory_gb")
    usable = h.get("memory_usable_gb")
    bw = h.get("bandwidth_gbs")
    if mem is None and bw is None:
        return None
    fig = Fig(760, 300, "The two numbers that decide everything: memory and bandwidth")
    _block_at(fig, 100, 210, 64, 64, 120, "green")
    fig.add(text(100, 234, fit(h.get("name") or h["id"], 190, 13, 800),
                 fs=13, weight=800, anchor="middle"))
    sub = " · ".join(x for x in (h.get("chip"), h.get("form_factor")) if x)
    if sub:
        fig.add(text(100, 252, fit(sub, 190, 11.5, 600), fs=11.5, weight=600,
                     anchor="middle", fill=MUTE))
    bx, bw_w = 250, 460
    if mem is not None:
        memory_bar(fig, bx, 64, bw_w, 30, total=float(mem),
                   needs=float(usable) if usable is not None else None,
                   total_label="%s memory" % gb(mem),
                   needs_label=("%s usable" % gb(usable)) if usable is not None else "",
                   verdict=("%s of %s usable" % (gb(usable), gb(mem))) if usable is not None
                   else "usable share not recorded",
                   verdict_kind="derived" if usable is not None else "untested",
                   accent="green")
    if bw is not None:
        by = 200
        fig.add('<rect x="%d" y="%d" width="%d" height="30" rx="6" '
                'style="fill:%s;stroke:%s;stroke-width:2"/>' % (bx, by, bw_w, v("--w-green-tint"), INK))
        fig.add('<rect x="%d" y="%d" width="%d" height="30" rx="6" style="fill:%s"/>'
                % (bx, by, bw_w, v("--w-green")))
        pill(fig, bx, by - 22, "bandwidth", kind="ink", fs=11.5, anchor="start")
        fig.add(text(bx + bw_w, by + 50, "%s GB/s bandwidth" % num(bw, 0),
                     fs=12, weight=700, anchor="end", fill=MUTE))
    cap = ("One block of the machine; the two bars are its memory and its bandwidth. "
           "Each bar has its own scale (GB vs GB/s)")
    if mem is not None and usable is not None:
        cap += "; the memory bar marks the %s usable after the system reserves its share" % gb(usable)
    return fig.render(), cap + "."


def fig_machine_fit(data, h, rows, qual_count, untested):
    """Figure B: what fits within 75% of memory and how fast. One block per
    model sized by its file size, labelled with size, measured tok/s and tag.
    Untested recipes are not drawn as blocks; a pill counts them."""
    if not rows:
        return None
    CAP = 10
    drawn = rows[:CAP]
    more = len(rows) - len(drawn)
    max_size = max(t[2] for t in drawn) or 1.0
    min_size = min(t[2] for t in drawn)
    row_h, y0 = 52, 36
    fig = Fig(720, y0 + len(drawn) * row_h + 70,
              "What fits within 75% of this machine's memory, and how fast")
    for i, (s, rep, size) in enumerate(drawn):
        row_bottom = y0 + (i + 1) * row_h - 10
        hpx = max(9.0, 28.0 * size / max_size)
        _block_at(fig, 40, row_bottom, 20, 20, hpx, "green")
        ly = row_bottom - 16
        rv = s.get("variation") or {}
        mname = (data["models"].get(s.get("model")) or {}).get("name") or s.get("model") or s["id"]
        lab = fit("%s · %s" % (mname, quant_word(rv)), 250, 12.5, 600)
        fig.add('<a href="/recipes/%s/" style="text-decoration:none">%s</a>'
                % (esc(s["id"], quote=True),
                   text(72, ly, lab, fs=12.5, weight=600)))
        fig.add(text(392, ly, gb(size), fs=12.5, weight=800, anchor="end"))
        fig.add(text(478, ly, "%s tok/s" % num(rep["value"]), fs=12.5, weight=800, anchor="end"))
        pill(fig, 560, ly - 4, TAG_WORD.get(PROV_TAG.get(rep.get("provenance"), "docs"), "docs"),
             kind=PROV_TAG.get(rep.get("provenance"), "docs"), fs=10.5)
    sy = y0 + len(drawn) * row_h + 16
    if more:
        pill(fig, 20, sy, "+%d more models fit" % more, kind="ink", fs=11.5, anchor="start")
    if untested:
        pill(fig, 250 if more else 20, sy, "%d qualifying recipes untested" % untested,
             kind="untested", fs=11.5, anchor="start")
    cap = ("One block per model (its fastest measured recipe on this machine), block height is the "
           "model file size; only recipes within 75%% of %s memory are drawn" % gb(h.get("memory_gb")))
    if min_size < 0.1 * max_size:
        cap += " (the smallest blocks have a minimum height: not to scale)"
    cap += ". The %d fastest models are shown" % len(drawn)
    if more:
        cap += " of %d that fit" % len(rows)
    if untested:
        cap += "; %d qualifying recipes have no measured speed yet" % untested
    return fig.render(), cap + "."


def machine_page(data, hid):
    h = data["hardware"][hid]
    name = h.get("name") or hid
    mine = [s for s in data["setups"]
            if any((r if isinstance(r, str) else (r or {}).get("id")) == hid
                   for r in (s.get("hardware") or []))]
    mem, usable, bw = h.get("memory_gb"), h.get("memory_usable_gb"), h.get("bandwidth_gbs")
    src = Sources()
    when = "checked %s" % (date_word(h.get("updated")) or "date not recorded")
    n_spec = src.add(h.get("url") or (REPO_BLOB + "/hardware/%s.json" % hid),
                     "Vendor spec page: %s" % name, "docs", when) if h.get("url") else \
        src.add(REPO_BLOB + "/hardware/%s.json" % hid, "The machine record: %s" % name, "docs", when)
    rows_fit, qual_count, untested_qual = _machine_fit(data, h, mine)
    # qual_count counts qualifying recipes WITH a measured speed; the total
    # that fits within 75% of memory also includes the untested ones.
    total_qual = qual_count + untested_qual
    cite = {}
    for s in mine:
        rep = rep_decode(s)
        if rep and rep.get("value") is not None:
            cite[s["id"]] = src.measurement(s, rep, "/recipes/%s/" % s["id"])
    box_measured = [s for s in mine
                    if any(m.get("provenance") == "box" for m in (s.get("measurements") or []))]
    untested_all = [s for s in mine if not (s.get("measurements") or [])]

    nums = []
    if mem is not None:
        nums.append(key_number(gb(mem), "memory", "docs", n_spec))
    if usable is not None:
        nums.append(key_number(gb(usable), "usable after the system", "docs", n_spec))
    if bw is not None:
        nums.append(key_number("%s GB/s" % num(bw, 0), "memory bandwidth", "docs", n_spec))

    s1 = "%s is a %s machine with %s memory" % (name, h.get("vendor") or "local",
                                               gb(mem) if mem is not None else "an unrecorded amount of")
    if usable is not None:
        s1 += " (%s usable)" % gb(usable)
    if bw is not None:
        s1 += " and %s GB/s of bandwidth" % num(bw, 0)
    s2 = ("This wiki records %s on it; %s fit within 75%% of its memory and %d of those have a measured speed"
          % (plural(len(mine), "recipe"), plural(total_qual, "recipe"), qual_count))
    lead = "%s. %s." % (s1, s2)

    figs_html = []
    fa = fig_machine_numbers(data, h)
    if fa:
        figs_html.append(figure(fa[0], fa[1], "fig-numbers"))
    fb = fig_machine_fit(data, h, rows_fit, qual_count, untested_qual)
    if fb:
        figs_html.append(figure(fb[0], fb[1], "fig-fit"))

    good, watch = [], []
    if h.get("measured_by_us"):
        good.append("We run this machine ourselves; %s were measured here."
                    % plural(len(box_measured), "recipe"))
    if total_qual:
        good.append("%s fit within 75%% of its %s memory." % (plural(total_qual, "recipe"), gb(mem)))
    if h.get("notes"):
        watch.append(esc(sentences(h["notes"][0], 2)))
    if untested_all:
        watch.append("%s of its %s have no measurement yet."
                     % (plural(len(untested_all), "recipe"), plural(len(mine), "recipe")))
    good, watch = good[:2], watch[:2]
    if len(good) + len(watch) > 3:
        watch = watch[:1] if len(good) >= 2 else watch[:2]

    # the recipes on this machine: only the fields a reader needs
    def sort_key(s):
        rep = rep_decode(s)
        return (0, -float(rep["value"])) if rep and rep.get("value") is not None else (1, 0)
    list_rows = []
    for s in sorted(mine, key=sort_key):
        rv = s.get("variation") or {}
        eng = data["engines"].get((s.get("engine") or {}).get("id")) or {}
        rep = rep_decode(s)
        size = rv.get("size_gb")
        meta = "%s · %s · %s" % (quant_word(rv) or "quant not recorded",
                                 eng.get("name") or (s.get("engine") or {}).get("id") or "engine not recorded",
                                 gb(size) if size is not None else "size not recorded")
        if rep and rep.get("value") is not None:
            tag = PROV_TAG.get(rep.get("provenance"), "docs")
            val = "%s tok/s" % num(rep["value"])
            r = ref(cite[s["id"]])
        else:
            tag, val, r = "untested", "untested", ""
        list_rows.append(
            '<a class="wp-trow" href="/recipes/%s/"><span class="wp-trow-n">%s%s</span>'
            '<span class="wp-trow-m">%s</span>%s<b class="wp-trow-v">%s</b></a>'
            % (esc(s["id"], quote=True), esc(s.get("title") or s["id"]), r,
               esc(meta), tag_html(tag), esc(val)))
    try_html = ('<section class="wp-sec" id="try"><h2>Recipes on this machine</h2>'
                '<p class="wp-note">Every recorded recipe that lists this machine, fastest measured first. '
                'Full records live in the recipe pages and in <code>/assets/data.json</code>.</p>%s</section>'
                % "".join(list_rows)) if mine else \
               ('<section class="wp-sec" id="try"><h2>Recipes on this machine</h2>'
                '<p>No recipe in this wiki lists this machine yet.</p></section>')

    rows = [("Type", h.get("form_factor") or "not recorded")]
    if h.get("chip"):
        rows.append(("Chip", h["chip"]))
    if mem is not None:
        rows.append(("Memory", "%s %s" % (gb(mem), h.get("memory_type") or "")))
    if usable is not None:
        rows.append(("Usable", gb(usable)))
    if bw is not None:
        rows.append(("Bandwidth", "%s GB/s" % num(bw, 0)))
    if h.get("vendor"):
        rows.append(("Vendor", h["vendor"]))
    rows.append(("Measured by us", "yes" if h.get("measured_by_us") else "no"))
    rows.append(("Record updated", date_word(h.get("updated")) or "not recorded"))
    rows.append(("Sources", "%d, each with its tag" % len(src.items)))
    see = [("Check against my hardware", "/hardware/"), ("All recipes", "/recipes/"),
           ("The local AI wiki", "/")]
    hist = history_block([
        ("Record last updated", date_word(h.get("updated")) or "not recorded"),
        ("Recipes on record", str(len(mine))),
        ("Models with a measured speed", str(len(rows_fit))),
        ("Measured on our own machine", str(len(box_measured))),
    ])
    sources_html = '<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>' % src.html()
    suggest = suggest_block("directory/data/hardware/%s.json" % hid, "This machine")
    stub = not any(rep_decode(s) for s in mine)
    stub_text = ("No recipe on this machine has a measured speed yet: the parts below are the "
                 "recorded specs and the recipes that list it.")
    return page("machine", hid, "hardware", name, name, len(src.items), stub, stub_text, lead, nums,
                "".join(figs_html), good, watch, try_html, "", sources_html, hist, suggest,
                infobox(name, rows, see))


# --------------------------------------------------------------- build page

def fig_build_what(data, b, mine, machines):
    """The build block (red) joined to the engine it is, and to the machines
    its recipes run on. One idea per shape; the kind is a pill on the block."""
    bid = b["id"]
    kind = b.get("kind") or "build"
    eng_id = b.get("engine_id")
    eng = data["engines"].get(eng_id) if eng_id else None
    CAP = 6
    drawn = machines[:CAP]
    more = len(machines) - len(drawn)
    height = max(230, 70 + len(drawn) * 42 + 56)
    fig = Fig(760, height, "What this build is: the build, the engine it is, and the machines it runs on")
    _block_at(fig, 80, 160, 52, 52, 64, "red")
    fig.add(text(80, 182, fit(b.get("name") or bid, 150, 13, 800), fs=13, weight=800, anchor="middle"))
    pill(fig, 80, 204, KIND_WORD.get(kind, kind), kind="ink", fs=11.5)
    src_cx = 80
    if eng:
        _block_at(fig, 250, 160, 52, 52, 64, "ink")
        fig.add(text(250, 182, fit(eng.get("name") or eng_id, 150, 13, 800), fs=13, weight=800, anchor="middle"))
        fig.add(text(250, 200, "the engine it is", fs=11, weight=600, anchor="middle", fill=MUTE))
        arrow(fig, 130, 110, 200, 110)
        src_cx = 250
    if drawn:
        # the arrow leaves the source block's right screen edge (half the
        # block's screen width is (w+d)*cos30/2 = 52*cos30 for w=d=52)
        sx = src_cx + 52 * figs._C + 8
        for i, hid in enumerate(drawn):
            base_y = 70 + i * 42
            _block_at(fig, 440, base_y, 28, 28, 20, "green")
            fig.add(text(480, base_y - 6, fit(hw_label(data, hid), 230, 12, 600), fs=12, weight=600))
            arrow(fig, sx, 110, 410, base_y - 10)
        if more:
            pill(fig, 440, 70 + len(drawn) * 42 + 16, "+%d more machines" % more, kind="ink", fs=11.5)
    elif not eng:
        pill(fig, 250, 110, "no recipes linked yet", kind="untested", fs=11.5)
    cap = "The build block is %s" % (KIND_WORD.get(kind, kind))
    if eng:
        cap += ", joined to the engine it is (%s)" % (eng.get("name") or eng_id)
    if machines:
        cap += ", and to the %s its recipes run on" % plural(len(machines), "machine")
        if more:
            cap += " (%d shown)" % len(drawn)
    else:
        cap += "; no recipe in this wiki links it to a machine yet"
    return fig.render(), cap + "."


def build_page(data, bid):
    b = data["builds"][bid]
    name = b.get("name") or bid
    kind = b.get("kind") or "build"
    eng_id = b.get("engine_id")
    eng = data["engines"].get(eng_id) if eng_id else None
    mine = [s for s in data["setups"] if (s.get("engine") or {}).get("id") == bid]
    machines = sorted({r[0] for s in mine for r in hw_refs(s)})
    # No build record carries an "ours" block today, so the count of recipes
    # measured on our own machine is derived from the setups themselves: a
    # recipe with a box-provenance measurement was measured on the owner's
    # machine (AGENTS.md law 1). Derived, never typed.
    measured = sum(1 for s in mine
                   if any(m.get("provenance") == "box" for m in (s.get("measurements") or [])))
    checked = "checked %s" % (date_word(b.get("checked")) or "date not recorded")
    src = Sources()
    n_docs = src.add(b["url"], "Build docs: %s" % name, "docs", checked) if b.get("url") else None
    if b.get("summary_source") and b["summary_source"] != b.get("url"):
        src.add(b["summary_source"], "Summary source for %s" % name, "docs", checked)
    n_rec = src.add(REPO_BLOB + "/builds/%s.json" % bid,
                    "The build record and the recipes linked to it in this wiki", "derived", checked)
    fact_n = []
    for f in b.get("facts") or []:
        fact_n.append(src.add(f.get("source") or b.get("url") or (REPO_BLOB + "/builds/%s.json" % bid),
                              "Fact: %s" % f.get("label"), BUILD_TAG.get(f.get("tag"), "docs"),
                              date_word(f.get("date")) or checked))
    pro_n = [src.add(it.get("source") or b.get("url"), "Pro: %s" % it.get("text"),
                     BUILD_TAG.get(it.get("tag"), "docs"), checked) for it in (b.get("pros") or [])]
    con_n = [src.add(it.get("source") or b.get("url"), "Con: %s" % it.get("text"),
                     BUILD_TAG.get(it.get("tag"), "docs"), checked) for it in (b.get("cons") or [])]

    nums = [key_number(str(len(mine)), "recipes in this wiki", "derived", n_rec),
            key_number(str(measured), "measured on our own machine", "derived", n_rec)]
    if machines:
        nums.append(key_number(str(len(machines)), "machines it runs on", "derived", n_rec))

    s1 = sentences(b.get("summary"), 1) or "%s is a %s" % (name, KIND_WORD.get(kind, kind))
    if mine:
        s2 = ("This wiki records %s served by it on %s; %d measured on our own machine"
              % (plural(len(mine), "recipe"), plural(len(machines), "machine"), measured))
    else:
        s2 = "No recipe in this wiki is linked to this build yet"
    lead = "%s. %s." % (s1.rstrip("."), s2)

    figs_html = []
    fw = fig_build_what(data, b, mine, machines)
    if fw:
        figs_html.append(figure(fw[0], fw[1], "fig-what"))

    # facts become tagged pills (label + value + tag)
    fact_rows = []
    for f, n in zip(b.get("facts") or [], fact_n):
        val = f.get("value")
        val = str(val) if val is not None else "not recorded"
        if val == "NOASSERTION":  # GitHub API: licence file it cannot classify
            val = "custom (see its repo)"
        fact_rows.append('<div class="wp-fact"><span class="wp-pill p-ink">%s</span>'
                         '<span class="wp-fact-v">%s</span>%s%s</div>'
                         % (esc(f.get("label") or "fact"), esc(val),
                            tag_html(BUILD_TAG.get(f.get("tag"), "docs")), ref(n)))
    facts_html = ('<section class="wp-sec" id="facts"><h2>What its docs record</h2>%s</section>'
                  % "".join(fact_rows)) if fact_rows else ""

    good = ["%s%s%s" % (esc(it.get("text")), tag_html(BUILD_TAG.get(it.get("tag"), "docs")), ref(n))
            for it, n in zip(b.get("pros") or [], pro_n)]
    watch = ["%s%s%s" % (esc(it.get("text")), tag_html(BUILD_TAG.get(it.get("tag"), "docs")), ref(n))
             for it, n in zip(b.get("cons") or [], con_n)]

    # recipes served by it: only the fields a reader needs
    cite = {}
    for s in mine:
        rep = rep_decode(s)
        if rep and rep.get("value") is not None:
            cite[s["id"]] = src.measurement(s, rep, "/recipes/%s/" % s["id"])

    def sort_key(s):
        rep = rep_decode(s)
        return (0, -float(rep["value"])) if rep and rep.get("value") is not None else (1, 0)
    list_rows = []
    for s in sorted(mine, key=sort_key):
        rv = s.get("variation") or {}
        refs = hw_refs(s)
        rep = rep_decode(s)
        size = rv.get("size_gb")
        meta = "%s · %s · %s" % (hw_label(data, refs[0][0], refs[0][1]) if refs else "machine not recorded",
                                 quant_word(rv) or "quant not recorded",
                                 gb(size) if size is not None else "size not recorded")
        if rep and rep.get("value") is not None:
            tag, val, r = PROV_TAG.get(rep.get("provenance"), "docs"), "%s tok/s" % num(rep["value"]), ref(cite[s["id"]])
        else:
            tag, val, r = "untested", "untested", ""
        list_rows.append(
            '<a class="wp-trow" href="/recipes/%s/"><span class="wp-trow-n">%s%s</span>'
            '<span class="wp-trow-m">%s</span>%s<b class="wp-trow-v">%s</b></a>'
            % (esc(s["id"], quote=True), esc(s.get("title") or s["id"]), r, esc(meta), tag_html(tag), esc(val)))
    recipes_html = ('<section class="wp-sec" id="try"><h2>Recipes served by it</h2>'
                    '<p class="wp-note">Every recorded recipe served by this build, fastest measured first.</p>%s</section>'
                    % "".join(list_rows)) if mine else ""
    try_html = facts_html + recipes_html

    rows = [("Kind", KIND_WORD.get(kind, kind))]
    # The maker: the publisher whose GitHub owner is this build's GitHub
    # owner (tools.wiki_entity.build_makers). Derived at build time, so the
    # row carries the "derived" source tag like every other computed number.
    maker = build_makers(data).get(bid)
    if maker:
        n_made = src.add(REPO_BLOB + "/publishers.json",
                         "The attribution record matched to this build by GitHub owner",
                         "derived", checked)
        pub = data["publishers"][maker]
        rows.append(("Made by", link("/publishers/%s/" % maker, pub.get("name") or maker) + ref(n_made)))
    if eng:
        rows.append(("Engine", link("/builds/%s/" % eng_id, eng.get("name") or eng_id)))
    if b.get("url"):
        rows.append(("Docs", link(b["url"], "its own docs", external=True)))
    rows.append(("Recipes in this wiki", str(len(mine))))
    rows.append(("Measured on our machine", str(measured)))
    lic = next((str(f.get("value")) for f in (b.get("facts") or [])
                if (f.get("label") or "").lower() == "licence"), None)
    if lic:
        # GitHub's API says NOASSERTION when it cannot classify the licence file.
        rows.append(("Licence", "custom (see its repo)" if lic == "NOASSERTION" else lic))
    rows.append(("Docs checked", date_word(b.get("checked")) or "not recorded"))
    rows.append(("Sources", "%d, each with its tag" % len(src.items)))
    see = [("All builds", "/builds/"), ("All recipes", "/recipes/"), ("The local AI wiki", "/")]
    hist = history_block([
        ("Docs checked", date_word(b.get("checked")) or "not recorded"),
        ("Recipes linked in this wiki", str(len(mine))),
        ("Measured on our own machine", str(measured)),
    ])
    sources_html = '<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>' % src.html()
    suggest = suggest_block("directory/data/builds/%s.json" % bid, "This build")
    stub = not mine
    stub_text = ("No recipe in this wiki is linked to this build yet: the parts below are what its "
                 "own docs record.")
    return page("build", bid, "builds", name, name, len(src.items), stub, stub_text, lead, nums,
                "".join(figs_html), good, watch, try_html, "", sources_html, hist, suggest,
                infobox(name, rows, see), watch_kind="watch")


# ----------------------------------------------------- publisher & technique
# SR-629 part 2c/2d: the attribution pages (publisher) and the concept pages
# (technique) in the same short template and the same figure library. Every
# count is derived from directory/data and wears the "derived" tag; every
# technique block label is a verbatim clause of the recorded mechanism.

def wrap_lines(s: str, width: int = 22) -> list:
    """Wrap a label into lines of at most `width` characters at word
    boundaries. A token longer than the width keeps its own line; the figure
    scales to the column, so the line stays inside the viewBox."""
    words = (s or "").split()
    lines, cur = [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w) if cur else w
    if cur:
        lines.append(cur)
    return lines or [""]


def mech_clauses(mechanism: str) -> list:
    """The mechanism split into its clauses (sentence- and semicolon-
    boundaries), verbatim, whitespace normalised."""
    t = re.sub(r"\s+", " ", (mechanism or "")).strip()
    if not t:
        return []
    return [c.strip() for c in re.split(r"(?<=[.;])\s+", t) if c.strip()]


def trim_clause(clause: str, n: int = 60) -> str:
    """At most n characters, cut on a word boundary (the job's figure rule)."""
    if len(clause) <= n:
        return clause
    return clause[:n].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"


def ship_heights(counts: list) -> tuple:
    """Block heights for the publisher flow, proportional to the counts: a
    capped linear scale normally, a log scale when the counts differ by more
    than 10x, a minimum visible height for a zero. Returns (heights, note) so
    the caption always says which scale was drawn."""
    mx = max(counts) if counts else 0
    if mx == 0:
        return [14.0] * len(counts), "no counts are recorded for it yet"
    pos = [c for c in counts if c > 0]
    ratio = mx / min(pos) if pos else 1.0
    if ratio > 10:
        hs = [14.0 + 74.0 * math.log10(1 + c) / math.log10(1 + mx) for c in counts]
        note = "block heights use a log scale (the counts differ by more than 10×)"
    else:
        hs = [max(14.0, 88.0 * c / mx) for c in counts]
        note = "block heights are proportional to the counts"
    if any(c == 0 for c in counts):
        note += "; a zero count keeps a minimum height (not to scale)"
    return hs, note


def fig_publisher_ships(p, pid, n_fam, n_fam_rec, n_art, n_build):
    """Figure: what this publisher ships. A left-to-right flow — publisher
    (kind) -> model families it makes -> recipes recorded for those families —
    with block heights proportional to the counts, plus pills for the
    artifacts it publishes and the recipes it maintains. Every count is
    derived from directory/data; nothing is estimated."""
    kind_word = (p.get("kind") or "publisher").replace("-", " ")
    handle = p.get("name") or pid
    (h_fam, h_rec), scale_note = ship_heights([n_fam, n_fam_rec])
    fig = Fig(760, 268, "What %s ships: the model families it makes, the recipes for them, "
                        "and the artifacts it publishes" % handle)
    base = 176
    half = 52 * figs._C
    # publisher block: kind pill above, public handle below
    _block_at(fig, 118, base, 52, 52, 64, "red")
    pill(fig, 118, base - 52 - 64 - 16, kind_word, kind="ink", fs=11.5)
    fig.add(text(118, base + 24, fit(handle, 160, 12.5, 800), fs=12.5, weight=800, anchor="middle"))
    # model families it makes
    _block_at(fig, 372, base, 52, 52, h_fam, "red")
    fig.add(text(372, base - 52 - h_fam - 10, str(n_fam), fs=18, weight=800, anchor="middle"))
    fig.add(text(372, base + 24, "model families", fs=12.5, weight=800, anchor="middle"))
    fig.add(text(372, base + 40, "it makes", fs=11.5, weight=600, anchor="middle", fill=MUTE))
    # recipes recorded for those families
    _block_at(fig, 626, base, 52, 52, h_rec, "red")
    fig.add(text(626, base - 52 - h_rec - 10, str(n_fam_rec), fs=18, weight=800, anchor="middle"))
    fig.add(text(626, base + 24, "recipes in this wiki", fs=12.5, weight=800, anchor="middle"))
    fig.add(text(626, base + 40, "for those families", fs=11.5, weight=600, anchor="middle", fill=MUTE))
    arrow(fig, 118 + half + 8, base - 82, 372 - half - 8, base - 82)
    arrow(fig, 372 + half + 8, base - 82, 626 - half - 8, base - 82)
    pills = []
    if n_art:
        pills.append(("%d artifacts in this wiki" % n_art, "derived"))
    if n_build:
        pills.append(("%d recipes maintained" % n_build, "derived"))
    if pills:
        widths = [text_w(t, 12) + 22 for t, _ in pills]
        gap = 30.0
        total = sum(widths) + gap * (len(widths) - 1)
        x = 380.0 - total / 2.0
        for (t, kind), w in zip(pills, widths):
            pill(fig, x, 242, t, kind=kind, fs=12, anchor="start")
            x += w + gap
    cap = ("What this publisher ships in this wiki. Top row: the model families it is the maker of, "
           "and the recipes recorded for those families — %s." % scale_note)
    if pills:
        cap += (" Bottom pills: the artifacts it publishes and the recipes it maintains, "
                "counted from the recorded setups.")
    if n_fam == 0:
        cap += " It is not the maker of any model family here; what it ships is in the pills."
    return fig.render(), cap


def fig_technique_flow(t):
    """Figure: how the technique works. Up to three blocks, each labelled with
    a verbatim clause of the recorded mechanism (trimmed to 60 characters at a
    word boundary). Fewer than two clauses: one block labelled with the
    category. No paraphrase, no claim the record does not make."""
    clauses = mech_clauses(t.get("mechanism") or "")
    cat = (t.get("category") or "technique").replace("_", " ")
    if len(clauses) < 2:
        labels = [wrap_lines(cat, 22)]
        centers = [380]
        cap = ("How it works: the record gives a single mechanism clause, so one block is "
               "labelled with its category (%s)." % cat)
    else:
        picked = clauses[:3]
        labels = [wrap_lines(trim_clause(c, 60), 22) for c in picked]
        centers = [130, 380, 630][:len(picked)]
        cap = ("How it works: each block is labelled with a verbatim clause from the recorded "
               "mechanism, trimmed to 60 characters at a word boundary.")
    base = 132
    maxlines = max(len(l) for l in labels)
    start = base + 26
    fig = Fig(760, start + maxlines * 17 + 6,
              "How %s works" % (t.get("name") or "the technique"))
    half = 52 * figs._C
    for cx, lines in zip(centers, labels):
        _block_at(fig, cx, base, 52, 52, 56, "ink")
        for j, ln in enumerate(lines):
            fig.add(text(cx, start + j * 17, ln, fs=12.5 if j == 0 else 11.5,
                         weight=800 if j == 0 else 600, anchor="middle",
                         fill=INK if j == 0 else MUTE))
    for a, b in zip(centers, centers[1:]):
        arrow(fig, a + half + 8, base - 80, b - half - 8, base - 80)
    return fig.render(), cap


def publisher_page(data, pid):
    p = data["publishers"][pid]
    models, setups = data["models"], data["setups"]
    fams = sorted([mid for mid, m in models.items() if m.get("publisher") == pid],
                  key=lambda x: models[x].get("name", ""))
    fam_set = set(fams)
    fam_recs = [s for s in setups if s.get("model") in fam_set]
    as_pub = [s for s in setups if (s.get("variation") or {}).get("publisher") == pid]
    as_build = [s for s in setups if s.get("builder") == pid]
    seen, mine = set(), []
    for s in as_pub + as_build:
        if s["id"] not in seen:
            seen.add(s["id"])
            mine.append(s)
    n_fam, n_fam_rec = len(fams), len(fam_recs)
    n_art, n_build = len(as_pub), len(as_build)
    # The builds this publisher makes: matched from the records by GitHub
    # owner (or the explicit alias table), never typed into the data files.
    my_builds = builds_of(data, build_makers(data), pid)
    stub = not mine

    src = Sources()
    n_rec = src.add(REPO_BLOB + "/publishers.json",
                    "The attribution record and the recipes linked to it in this wiki", "derived", "")
    if p.get("url"):
        src.add(p["url"], "%s — home" % (p.get("name") or pid), "docs", "")
    n_bld = src.add(REPO_BLOB + "/builds",
                    "The build records matched to this publisher by GitHub owner",
                    "derived", "") if my_builds else None

    title = p.get("name") or pid
    kind_word = (p.get("kind") or "publisher").replace("-", " ")
    s1 = sentences(p.get("role") or p.get("note") or "", 1) or \
        "%s is recorded as a %s in the attribution registry" % (title, kind_word)
    if fams:
        s2 = "It is the maker of model families in this wiki"
    elif as_pub:
        s2 = "It publishes model artifacts that the recipes here run"
    elif as_build:
        s2 = "It maintains recipes in this wiki"
    elif my_builds:
        s2 = "It is the maker of %s in this wiki" % plural(len(my_builds), "build")
    else:
        s2 = "Nothing in this wiki is linked to it yet"
    lead = "%s. %s." % (s1.rstrip("."), s2)

    nums = [key_number(str(n_fam), "model families it makes", "derived", n_rec),
            key_number(str(n_art), "artifacts published", "derived", n_rec),
            key_number(str(n_build), "recipes maintained", "derived", n_rec)]
    sv, cap = fig_publisher_ships(p, pid, n_fam, n_fam_rec, n_art, n_build)
    figs_html = [figure(sv, cap, "fig-ships")]

    good = []
    for txt in (p.get("role"), p.get("note")):
        if txt:
            good.append(esc(sentences(txt, 2)) + ref(n_rec))
    good = good[:2]
    watch = [("No artifact, recipe or model family in this wiki is linked to this publisher yet; "
              "the %s it makes %s listed below." % (plural(len(my_builds), "build"),
                                                    "is" if len(my_builds) == 1 else "are"))
             if my_builds else
             "No artifact, recipe or model family in this wiki is linked to this publisher yet."] if stub else []

    # the recorded recipes, as rows (this also registers their measurement sources)
    def rows_for(recs):
        cite = {}
        for s in recs:
            rep = rep_decode(s)
            if rep and rep.get("value") is not None:
                cite[s["id"]] = src.measurement(s, rep, "/recipes/%s/" % s["id"])
        out = []
        for s in sorted(recs, key=lambda x: x.get("title") or ""):
            rv = s.get("variation") or {}
            refs = hw_refs(s)
            rep = rep_decode(s)
            meta = "%s · %s" % (hw_label(data, refs[0][0], refs[0][1]) if refs else "machine not recorded",
                                quant_word(rv) or "quant not recorded")
            if rep and rep.get("value") is not None:
                tag, val, r = PROV_TAG.get(rep.get("provenance"), "docs"), "%s tok/s" % num(rep["value"]), ref(cite[s["id"]])
            else:
                tag, val, r = "untested", "untested", ""
            out.append('<a class="wp-trow" href="/recipes/%s/"><span class="wp-trow-n">%s%s</span>'
                       '<span class="wp-trow-m">%s</span>%s<b class="wp-trow-v">%s</b></a>'
                       % (esc(s["id"], quote=True), esc(s.get("title") or s["id"]), r,
                          esc(meta), tag_html(tag), esc(val)))
        return "".join(out)

    parts = []
    if as_pub:
        parts.append('<section class="wp-sec" id="artifacts"><h2>Artifacts published</h2>'
                     '<p class="wp-note">Recipes that run an artifact this publisher released.</p>%s</section>'
                     % rows_for(as_pub))
    if as_build:
        parts.append('<section class="wp-sec" id="maintained"><h2>Recipes maintained</h2>'
                     '<p class="wp-note">Recipes this publisher maintains as builder.</p>%s</section>'
                     % rows_for(as_build))
    if fams:
        parts.append('<section class="wp-sec" id="families"><h2>Model families it makes</h2>'
                     '<div class="wp-see">%s</div></section>'
                     % "".join('<a class="wp-pill" href="/models/%s/">%s</a>'
                               % (esc(mid, quote=True), esc(models[mid].get("name") or mid)) for mid in fams))
    if my_builds:
        # One row per build: the name links to the build page, the second line
        # carries the one-line summary from the build record.
        b_rows = []
        for bid in my_builds:
            b = data["builds"][bid]
            b_kind = b.get("kind") or "build"
            summary = sentences(b.get("summary"), 1)
            n_b_rec = sum(1 for s in setups if (s.get("engine") or {}).get("id") == bid)
            b_rows.append(
                '<a class="wp-trow" href="/builds/%s/"><span class="wp-trow-n">%s%s</span>'
                '<span class="wp-trow-m">%s</span>%s<b class="wp-trow-v">%s</b>'
                '<span class="wp-trow-s">%s</span></a>'
                % (esc(bid, quote=True), esc(b.get("name") or bid), ref(n_bld),
                   esc(KIND_WORD.get(b_kind, b_kind)), tag_html("derived"),
                   esc(plural(n_b_rec, "recipe")) if n_b_rec else "none yet",
                   esc(summary) if summary else "no summary recorded"))
        parts.append('<section class="wp-sec" id="builds"><h2>Builds</h2>'
                     '<p class="wp-note">Builds in this wiki whose GitHub owner is this publisher\'s '
                     'GitHub owner; each summary is the build record\'s own.</p>%s</section>'
                     % "".join(b_rows))
    try_html = "".join(parts) or ('<section class="wp-sec" id="try"><h2>What it ships</h2>'
                                  '<p>Nothing in this wiki is linked to this publisher yet.</p></section>')
    actions = '<div class="wp-actions">%s</div>' % "".join(
        '<a class="wp-btn%s" href="%s">%s</a>' % (cls, href, lab)
        for cls, href, lab in [("", "/recipes/", "All recipes"), (" ghost", "/models/", "Models"),
                               (" ghost", "/publishers/", "People &amp; publishers")])

    rows = [("Kind", kind_word)]
    if p.get("url"):
        rows.append(("Home", link(p["url"], "home page", external=True)))
    rows += [("Model families", str(n_fam)), ("Artifacts published", str(n_art)),
             ("Recipes maintained", str(n_build))]
    if my_builds:
        rows.append(("Builds", str(len(my_builds))))
    rows.append(("Sources", "%d, each with its tag" % len(src.items)))
    see = [("All recipes", "/recipes/"), ("Models", "/models/"), ("People & publishers", "/publishers/")]
    see += [(models[mid].get("name") or mid, "/models/%s/" % mid) for mid in fams[:4]]
    hist = history_block([])
    sources_html = '<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>' % src.html()
    suggest = suggest_block("directory/data/publishers.json", "This publisher")
    stub_text = ("Nothing in this wiki is linked to this publisher yet: the record carries who they "
                 "are; add an artifact or a recipe that names them and this page grows.") if not my_builds else (
        "No artifact, recipe or model family in this wiki is linked to this publisher yet: the "
        "builds it makes are listed below.")
    return page("publisher", pid, "publishers", title, title, len(src.items), stub, stub_text, lead, nums,
                "".join(figs_html), good, watch, try_html, actions, sources_html, hist, suggest,
                infobox(title, rows, see), watch_kind="watch")


def technique_page(data, tid):
    t = data["techniques"][tid]
    stub = not (t.get("mechanism") or t.get("canonical_description"))
    src = Sources()
    n_rec = src.add(REPO_BLOB + "/techniques/%s.json" % tid,
                    "The technique record (mechanism, constraints, tradeoffs)", "derived",
                    "checked %s" % (date_word(t.get("updated")) or "date not recorded"))
    for cs in (t.get("canonical_sources") or []):
        url = cs.get("url") or (REPO_ROOT + "/" + cs["archive_path"] if cs.get("archive_path") else "")
        if not url:
            continue
        src.add(url, cs.get("note") or cs.get("locator") or "canonical source",
                KIND_TAG.get(cs.get("kind", "other"), "user"), "")

    title = t.get("name") or tid
    cat_word = (t.get("category") or "technique").replace("_", " ")
    s1 = sentences(t.get("canonical_description") or t.get("mechanism") or "", 1)
    s2 = "The record lists its mechanism, constraints, tradeoffs and canonical sources below"
    lead = ("%s. %s." % (s1.rstrip("."), s2)) if s1 else (s2 + ".")

    cons = t.get("constraints") or []
    trades = t.get("tradeoffs") or []
    nums = [key_number(str(len(cons)), "constraints on record", "derived", n_rec),
            key_number(str(len(trades)), "tradeoffs on record", "derived", n_rec),
            key_number(str(len(t.get("canonical_sources") or [])), "canonical sources", "derived", n_rec)]
    sv, cap = fig_technique_flow(t)
    figs_html = [figure(sv, cap, "fig-how")]

    # Good for: what the technique does (a verbatim description sentence).
    # Watch out: the recorded constraints and tradeoffs, verbatim, each cited.
    good = []
    if t.get("canonical_description"):
        good = [esc(sentences(t["canonical_description"], 1)) + ref(n_rec)]
    watch = [esc(sentences(c, 2)) + ref(n_rec) for c in cons[:2]]
    watch += [esc(sentences(x, 2)) + ref(n_rec) for x in trades[:1]]
    good, watch = good[:1], watch[:2]

    mech_list = "".join("<li>%s</li>" % esc(c) for c in mech_clauses(t.get("mechanism") or ""))
    rr_list = "".join("<li>%s</li>" % esc(x) for x in (t.get("re_review_triggers") or []))
    note = '<p class="wp-note">%s</p>' % esc(t["note"]) if t.get("note") else ""
    try_html = ('<section class="wp-sec" id="try"><h2>The mechanism, as recorded</h2>'
                '<ol class="wp-steps">%s</ol>%s'
                '<h2>Re-review when</h2><ul class="wp-steps">%s</ul></section>'
                % (mech_list, note, rr_list))
    actions = '<div class="wp-actions">%s</div>' % "".join(
        '<a class="wp-btn%s" href="%s">%s</a>' % (cls, href, lab)
        for cls, href, lab in [("", "/techniques/", "All techniques"), (" ghost", "/", "The wiki"),
                               (" ghost", "/methodology/", "Methodology")])

    rows = [("Category", cat_word), ("Status", t.get("status") or "not recorded"),
            ("Updated", date_word(t.get("updated")) or "not recorded"),
            ("Canonical sources", str(len(t.get("canonical_sources") or []))),
            ("Sources", "%d, each with its tag" % len(src.items))]
    see = [("All techniques", "/techniques/"), ("The local AI wiki", "/"),
           ("Methodology", "/methodology/"), ("Suggest a technique", "/contribute/")]
    hist = history_block([("Record last updated", date_word(t.get("updated")) or "not recorded")])
    sources_html = '<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>' % src.html()
    suggest = suggest_block("directory/data/techniques/%s.json" % tid, "This technique")
    stub_text = ("This technique record carries little yet: add its mechanism, constraints and "
                 "sources and this page grows.")
    return page("technique", tid, "techniques", title, title, len(src.items), stub, stub_text, lead, nums,
                "".join(figs_html), good, watch, try_html, actions, sources_html, hist, suggest,
                infobox(title, rows, see), watch_kind="watch")
