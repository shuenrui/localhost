#!/usr/bin/env python3
"""The three landing pages (SR-629 part 2c, job B2a), in the wiki look.

    /start/     mockup A -- the scroll explainer: file -> memory -> speed ->
                engines -> recipes, an interactive memory check and a
                dense-vs-MoE token race.
    /hardware/  mockup C -- machines -> engines ribbons; click a machine for
                its counts and a link to its machine page.
    /builds/    mockup B -- the isometric skyline of builds by GitHub stars,
                plus the roster of publishers grouped by kind.

Every number is computed from directory/data at build time and carries a
source (we.Sources); nothing is typed by hand. The figures are inline SVG built
with the shared diagram library (tools/figs.py): ink outlines, hatched shade
sides, pill labels, isometric blocks, section colours as --w-* tokens so the
dark toggle restyles them without a rebuild. The whole end state -- headings,
counts, verdicts, race values -- is in the static HTML, so the pages read with
JavaScript off; landing.js only adds the motion and the click-for-counts, and
prefers-reduced-motion jumps straight to the end state.

The page shell (masthead, tabs, infobox, sources, history, suggest) is
wiki_entity.page(), the same one the entity pages use.
"""
import json
import math
import re

from tools import figs
from tools import wiki_entity as we
from tools.wiki_entity import CONTRIBUTE, REPO_BLOB, REPO_ROOT, date_word

esc = we.esc
num = we.num

# The two setups the token race compares (the approved mockup's pair): one
# dense 27B and one 35B MoE, both measured on the same DGX Spark, same Q4
# class, same engine, single stream. Pinned by id; every number is read from
# the records, never typed.
RACE_MOE = "qwen-qwen3-6-35b-a3b-ud-q4-k-xl-llama-cpp-unsloth-spark"
RACE_DENSE = "arete-27b-q4-k-m-llama-cpp-bartowski-spark"
# The machines the memory check offers as chips (the mockup's four).
MEM_CHIPS = ["gpu-8gb", "gpu-24gb", "mac-64gb", "dgx-spark"]
MEM_DEFAULT = "dgx-spark"

# Build facts wear the source-tag vocabulary; the registry records them as
# "their-docs", which maps to the "docs" tag colour.
FACT_TAG = {"their-docs": "docs", "we-tested": "we", "user-report": "user"}

BUILD_KIND_WORDS = {"engine": "Engine", "app": "App", "tool": "Tool",
                    "community-build": "Community build", "guide": "Guide", "category": "Category"}
BUILD_KIND_COLOR = {"engine": "red", "app": "blue", "tool": "green",
                    "community-build": "yellow", "guide": "blue", "category": "ink"}
PUB_KIND_WORDS = {"lab": "Labs", "quant-shop": "Quantizers", "individual": "People",
                  "builder": "Builders", "community-org": "Communities", "vendor": "Vendors"}
PUB_KIND_ORDER = ["lab", "quant-shop", "individual", "builder", "community-org", "vendor"]

STATUS_WORDS = {"measured": "Measured on our box", "reported": "Community reported",
                "untested": "Not tested yet", "broken": "Broke", "claimed": "Vendor claim"}
STATUS_COLOR = {"measured": "green", "reported": "yellow", "untested": "ink",
                "broken": "red", "claimed": "blue"}


# ------------------------------------------------------------- shared maths
def setup_by_id(data, sid):
    for s in data["setups"]:
        if s["id"] == sid:
            return s
    raise SystemExit("wiki_landing: setup %r is not in directory/data/setups — "
                     "pick a new measured pair for the token race" % sid)


def stars_of(build):
    for f in build.get("facts", []):
        if f.get("label") == "GitHub stars":
            return f
    return None


def usable_gb(hw):
    u = hw.get("usable_memory_gb")
    if u is not None:
        return float(u)
    m = hw.get("memory_gb") or 0
    return round(m * (2 / 3 if hw.get("gpu") else 0.75), 1)


def hw_group(hw):
    if hw.get("kind") == "desk-ai":
        return "Desk AI boxes"
    if hw.get("vendor") == "Apple":
        return "Macs"
    if not hw.get("gpu"):
        return "No GPU"
    return "NVIDIA cards"


def hw_ids(s):
    """A setup's hardware refs may be id strings or {id: ...} objects."""
    return [h if isinstance(h, str) else h.get("id") for h in (s.get("hardware") or [])]


def hw_stats(data):
    """Per machine: recipes, measured, broke, distinct models, per-engine counts."""
    stats = {hid: {"recipes": 0, "measured": 0, "broke": 0, "models": set(), "engines": {}}
             for hid in data["hardware"]}
    for s in data["setups"]:
        eid = (s.get("engine") or {}).get("id")
        for hid in hw_ids(s):
            st = stats.get(hid)
            if st is None:
                continue
            st["recipes"] += 1
            if s.get("status") == "measured":
                st["measured"] += 1
            if s.get("status") == "broken":
                st["broke"] += 1
            if s.get("model"):
                st["models"].add(s["model"])
            if eid:
                st["engines"][eid] = st["engines"].get(eid, 0) + 1
    return stats


def engine_stats(data):
    eng = {}
    for s in data["setups"]:
        eid = (s.get("engine") or {}).get("id")
        if eid:
            eng[eid] = eng.get(eid, 0) + 1
    return eng


def status_counts(data):
    sc = {}
    for s in data["setups"]:
        k = s.get("status") or "untested"
        sc[k] = sc.get(k, 0) + 1
    return sc


def pub_recipe_counts(data):
    counts = {}
    for s in data["setups"]:
        pid = (s.get("publisher") or {}).get("id")
        if pid:
            counts[pid] = counts.get(pid, 0) + 1
    return counts


def stars_label(n):
    """189533 -> '189.5k'; computed, never typed."""
    if n >= 1000:
        return num(n / 1000.0, 1) + "k"
    return str(n)


# ------------------------------------------------------- figure primitives
# Small raw-SVG helpers in the shared library's tokens, for the parts figs'
# composites do not cover (race lanes, ribbons, the memory track). Isometric
# blocks and pills use figs.box / figs.pill so the hatch patterns are shared.
def txt(x, y, s, fs=13.0, anchor="start", fill=None, weight=700, maxw=None):
    if maxw:
        s = figs.fit(s, maxw, fs, weight)
    return figs.text(x, y, s, fs=fs, weight=weight, fill=fill or figs.INK, anchor=anchor)


def rect(x, y, w, h, fill, sw=2.0, stroke=None, rx=0, dash=None):
    st = "fill:%s;stroke:%s;stroke-width:%s" % (fill, stroke or figs.INK, sw)
    if dash:
        st += ";stroke-dasharray:%s" % dash
    return '<rect x="%g" y="%g" width="%g" height="%g" rx="%g" style="%s"/>' % (x, y, w, h, rx, st)


def line(x1, y1, x2, y2, sw=2.0, stroke=None, dash=None):
    st = "stroke:%s;stroke-width:%s;stroke-linecap:round" % (stroke or figs.INK, sw)
    if dash:
        st += ";stroke-dasharray:%s" % dash
    return '<line x1="%g" y1="%g" x2="%g" y2="%g" style="%s"/>' % (x1, y1, x2, y2, st)


def iso(f, cx, base, w, d, h, accent):
    """An isometric block whose footprint centre lands at screen (cx, base)."""
    X3 = (cx / figs._C + 2 * base) / 2
    Y3 = (2 * base - cx / figs._C) / 2
    return figs.box(f, X3 - w / 2, Y3 - d / 2, 0, w, d, h, accent=accent)


def pill_svg(x, y, text, kind="ink", fs=12.5):
    """A standalone pill (for raw-SVG figures). Paint lives in landing.css
    (.ld-pill): the ink variant, plus .u for the neutral 'untested' tag.
    Any other kind falls back to ink, exactly as figs.TAG.get did.
    `fs` is the label size in SVG user units, so the rect is sized from the
    same number the paint rule uses: .ld-pill text for the default 12.5 and
    .ld-sky .ld-pill text for the skyline's own, larger size."""
    cls = "ld-pill u" if kind == "untested" else "ld-pill"
    w = figs.text_w(text, fs, 800) + 24
    return ('<g class="%s"><rect x="%g" y="%g" width="%g" height="24" rx="12"/>'
            '<text x="%g" y="%g" text-anchor="middle">%s</text></g>'
            % (cls, x, y, w, x + w / 2, y + 12 + fs * 0.36, esc(text)))


def island(payload):
    return ('<script type="application/json" id="landing-data">%s</script>'
            % json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))


def landing_script():
    return '<script src="/assets/landing.js"></script>'


# ------------------------------------------------------------- start page
def _memory_fig(data, src, moe):
    """The interactive memory check. Static end state = the default machine."""
    weights = moe["variation"]["size_gb"]
    need = (moe.get("requirements") or {}).get("memory_gb")
    if need is None:
        mm = [m for m in moe.get("measurements", []) if m.get("metric") == "memory_gb"]
        need = mm[0]["value"] if mm else weights
    overhead = round(need - weights, 2)
    chips = [data["hardware"][h] for h in MEM_CHIPS if h in data["hardware"]]
    maxu = max(usable_gb(h) for h in chips)
    default = data["hardware"][MEM_DEFAULT]
    du = usable_gb(default)
    W, x0, bw = 660, 40, 560
    wx = bw * weights / maxu
    ox = bw * overhead / maxu
    capx = x0 + bw * du / maxu
    n_card = src.add(moe["variation"]["url"], "Model card: %s, %s GB" % (
        moe["variation"]["checkpoint"], num(weights, 2)), "docs", "checked %s" % date_word(data["generated"]))
    mneed = next((m for m in moe.get("measurements", []) if m.get("metric") == "memory_gb"), None)
    n_need = src.measurement(moe, mneed, "/recipes/%s/" % moe["id"]) if mneed else n_card
    n_hw = None
    for h in chips:
        ds = (h.get("device") or {}).get("sources") or []
        url = (ds[0].get("url") if ds else None) or h.get("url")
        if url:
            nn = src.add(url, "%s: %s GB usable memory" % (h["name"], num(usable_gb(h), 1)),
                         "docs", "checked %s" % date_word(data["generated"]))
            if h["id"] == MEM_DEFAULT:
                n_hw = nn
    verdict = _verdict(default["name"], du, need)
    f = figs.Fig(W, 200, "Memory check: this model needs %s GB; %s has %s GB usable."
                 % (num(need, 1), default["name"], num(du, 1)))
    f.add(txt(x0, 30, "Weights + KV cache + runtime vs one machine's usable memory", 13, fill=figs.MUTE))
    f.add(rect(x0, 60, bw, 36, figs.HATCHBG, 2))
    f.add('<rect id="mem-weights" x="%g" y="60" width="%g" height="36" style="fill:%s;stroke:%s;stroke-width:2"/>'
          % (x0, wx, figs.v(figs.ROLE["blue"][0]), figs.INK))
    f.add('<rect id="mem-over" x="%g" y="60" width="%g" height="36" style="fill:%s;stroke:%s;stroke-width:2"/>'
          % (x0 + wx, ox, figs.v("--w-ink-tint"), figs.INK))
    f.add('<line id="mem-cap" x1="%g" y1="48" x2="%g" y2="108" style="stroke:%s;stroke-width:3"/>'
          % (capx, capx, figs.v(figs.ROLE["green"][0])))
    f.add('<text id="mem-cap-l" x="%g" y="42" style="font-size:12px;font-weight:800;fill:%s" text-anchor="middle">usable %s GB</text>'
          % (capx, figs.v(figs.ROLE["green"][4]), num(du, 1)))
    f.add(txt(x0, 128, "weights %s GB" % num(weights, 2), 12.5, fill=figs.v(figs.ROLE["blue"][4])))
    f.add(txt(x0 + wx + ox + 8, 128, "+ %s GB KV & runtime" % num(overhead, 2), 12.5, fill=figs.MUTE, weight=600))
    f.add(txt(x0, 158, "needs %s GB total" % num(need, 1), 14, weight=800))
    chips_html = "".join(
        '<button type="button" class="wp-btn ld-chip" data-h="%s" aria-pressed="%s">%s</button>'
        % (esc(h["id"]), "true" if h["id"] == MEM_DEFAULT else "false", esc(h["name"]))
        for h in chips)
    fig = ('<div class="ld-mem">%s<div class="ld-chips" role="group" aria-label="Pick a machine">%s</div>'
           '<p class="ld-verdict" id="mem-verdict" aria-live="polite">%s</p></div>'
           % (f.render(), chips_html, esc(verdict)))
    cap = ("The file is %s GB [%d]; this setup needs %s GB in total [%d]. The extra %s GB is KV cache "
           "and runtime (derived). Usable memory is the machine's own spec [%s]."
           % (num(weights, 2), n_card, num(need, 1), n_need, num(overhead, 2), n_hw or n_card))
    payload = {"need": need, "weights": weights, "overhead": overhead, "maxu": maxu,
               "default": MEM_DEFAULT,
               "machines": [{"id": h["id"], "name": h["name"], "usable": usable_gb(h)} for h in chips]}
    return we.figure(fig, cap, "fig-memory"), payload


def _verdict(name, usable, need):
    if need <= usable:
        return "Fits on %s — %s GB to spare." % (name, num(usable - need, 1))
    return "Too big for %s — short by %s GB." % (name, num(need - usable, 1))


def _race_fig(data, src, moe, dense):
    rm = we.rep_decode(moe)
    rd = we.rep_decode(dense)
    if not rm or not rd:
        raise SystemExit("wiki_landing: the race pair needs a single-stream decode measurement")
    ratio = rm["value"] / rd["value"]
    mname = data["models"].get(moe["model"], {}).get("name", moe["model"])
    dname = data["models"].get(dense["model"], {}).get("name", dense["model"])
    mlabel = "%s · %s" % (mname, we.quant_word(moe["variation"]))
    dlabel = "%s · %s" % (dname, we.quant_word(dense["variation"]))
    n_moe = src.measurement(moe, rm, "/recipes/%s/" % moe["id"])
    n_dense = src.measurement(dense, rd, "/recipes/%s/" % dense["id"])
    # The caption claims one box and one engine: prove it from the records
    # instead of typing it. A pair that stops sharing them fails the build.
    boxes = set(hw_ids(moe)) & set(hw_ids(dense))
    eids = {(moe.get("engine") or {}).get("id"), (dense.get("engine") or {}).get("id")}
    if len(boxes) != 1 or len(eids) != 1 or None in eids:
        raise SystemExit("wiki_landing: the token-race pair must share one machine and one engine "
                         "-- pick a new pair in RACE_MOE / RACE_DENSE")
    hid, eid = next(iter(boxes)), next(iter(eids))
    box = data["hardware"][hid]["name"]
    engine = data["engines"].get(eid, {}).get("name", eid)
    arch = data["models"].get(moe["model"], {}).get("architecture") or {}
    W, x0, bw = 660, 210, 380
    mx = bw
    dx = bw * rd["value"] / rm["value"]
    f = figs.Fig(W, 250, "Token race: %s does %s tokens per second, %s does %s, on one %s."
                 % (dlabel, num(rd["value"], 2), mlabel, num(rm["value"], 2), box))
    for i, (label, rate, wid, color) in enumerate([
            (dlabel, rd["value"], dx, "yellow"), (mlabel, rm["value"], mx, "green")]):
        y = 56 + i * 96
        f.add(txt(20, y + 4, label, 13, maxw=x0 - 30))
        f.add(rect(x0, y - 16, bw, 30, figs.HATCHBG, 1.5, figs.HATCH, 8))
        f.add('<rect class="race-bar" data-i="%d" x="%g" y="%g" width="%g" height="30" rx="8" '
              'style="fill:%s;stroke:%s;stroke-width:2"/>'
              % (i, x0, y - 16, wid, figs.v(figs.ROLE[color][0]), figs.INK))
        f.add('<text class="race-val" data-i="%d" x="%g" y="%g" style="font-size:14px;font-weight:800;fill:%s">%s tok/s</text>'
              % (i, x0 + wid + 10, y + 4, figs.INK, num(rate, 2)))
    f.add(pill_svg(x0, 210, "%s× the dense speed" % num(ratio, 1), "good"))
    fig = ('<div class="ld-race">%s<button type="button" class="wp-btn ld-replay" id="race-replay">'
           'Replay the race</button></div>' % f.render())
    cap = ("Single-stream decode on one %s, same engine (%s): %s tok/s [%d] vs "
           "%s tok/s [%d]. The MoE reads %sB of its %sB parameters per token, so it moves fewer "
           "bytes. Ratio %s× (derived)."
           % (box, engine, num(rd["value"], 2), n_dense, num(rm["value"], 2), n_moe,
              num(arch.get("params_active_b", 0)), num(arch.get("params_total_b", 0)),
              num(ratio, 1)))
    payload = {"dense": {"label": dlabel, "rate": rd["value"]},
               "moe": {"label": mlabel, "rate": rm["value"]}, "ratio": ratio}
    return we.figure(fig, cap, "fig-race"), payload


def _mini_skyline(data, src, top=8):
    builds = []
    for bid, b in data["builds"].items():
        f = stars_of(b)
        if f:
            builds.append((bid, b, f))
    builds.sort(key=lambda t: -t[2]["value"])
    topb = builds[:top]
    maxs = max(t[2]["value"] for t in topb)
    W, gap, w = 660, 78, 46
    ground = 250
    f = figs.Fig(W, 300, "The most-starred builds; tower height is GitHub stars on a log scale.")
    f.add(line(20, ground, W - 20, ground, 2))
    for i, (bid, b, fact) in enumerate(topb):
        stars = fact["value"]
        h = 22 + 150 * math.log10(max(stars, 1)) / math.log10(maxs)
        x = 34 + i * gap + w / 2
        color = BUILD_KIND_COLOR.get(b.get("kind"), "ink")
        f.add('<a href="/builds/%s/">' % esc(bid))
        iso(f, x, ground, w, w, h, color)   # figs.box already adds itself
        f.add(pill_svg(x - 24, ground - h - 40, stars_label(stars), "ink"))
        f.add(txt(x, ground + (w + w) / 4 + 16, b.get("name") or bid, 9.5, "middle", maxw=w + 18))
        f.add("</a>")
        src.add(fact["source"], "%s: %s GitHub stars" % (b.get("name") or bid, num(stars)),
                FACT_TAG.get(fact.get("tag"), "docs"), "checked %s" % date_word(fact["date"]))
    cap = ("Tower height = GitHub stars (log scale), their docs, checked %s. The %d most-starred "
           "builds; all %d are on Builds & people."
           % (date_word(topb[0][2]["date"]), len(topb), len(data["builds"])))
    return we.figure(f.render(), cap, "fig-mini-skyline")


def _status_stack(data, src):
    sc = status_counts(data)
    total = len(data["setups"])
    order = ["measured", "reported", "untested", "broken", "claimed"]
    W, x0, bw = 660, 210, 360
    f = figs.Fig(W, 270, "Recipe counts by status: %s"
                 % ", ".join("%s %d" % (k, sc.get(k, 0)) for k in order))
    for i, k in enumerate(order):
        n = sc.get(k, 0)
        y = 40 + i * 46
        wid = bw * n / total
        f.add(txt(20, y + 4, STATUS_WORDS[k], 13, maxw=x0 - 30))
        f.add(rect(x0, y - 14, bw, 26, figs.HATCHBG, 1.5, figs.HATCH, 7))
        f.add(rect(x0, y - 14, max(wid, 2), 26, figs.v(figs.ROLE[STATUS_COLOR[k]][0]), 2, figs.INK, 7))
        f.add(txt(x0 + bw + 12, y + 4, str(n), 15, weight=800))
    n_src = src.add(REPO_BLOB + "/setups", "The directory's own setup records, counted at build time",
                    "derived", "generated %s" % date_word(data["generated"]))
    cap = ('%d recipes in the directory [%d]. "Not tested yet" is a real status, not a gap; '
           'negative results stay. Browse all recipes.' % (total, n_src))
    return we.figure(f.render(), cap, "fig-status")


def _ladder(data):
    c = data["counts"]
    measured = c["measured"]
    n_art = len(data.get("articles") or {})
    rungs = [
        ("Basics", "What is local AI?", "/", "%d article%s" % (n_art, "" if n_art == 1 else "s")),
        ("Machine", "What can I run it on?", "/hardware/", "%d machines" % c["hardware"]),
        ("Tool", "Which app runs it?", "/builds/", "%d builds" % c["builds"]),
        ("Model", "Which model?", "/models/", "%d models" % c["models"]),
        ("Command", "The exact command", "/recipes/", "%d recipes" % c["setups"]),
        ("Evidence", "What did we measure?", "/recipes/?evid=box", "%d measured" % measured),
    ]
    lis = []
    for i, (word, q, href, count) in enumerate(rungs):
        lis.append('<li class="ld-rung"><span class="ld-rung-n">%d</span>'
                   '<span class="ld-rung-b"><b>%s</b><span>%s</span></span>'
                   '<a class="wp-pill" href="%s">%s</a></li>'
                   % (i + 1, esc(word), esc(q), esc(href), esc(count)))
    return ('<section class="wp-sec ld-ladder-sec"><h2>The ladder</h2>'
            '<p class="wp-note">%d rungs from "what is this" to a measured command. '
            'Each one is a real page in this wiki.</p><ol class="ld-ladder">%s</ol></section>'
            % (len(rungs), "".join(lis)))


def _articles(data):
    """Every article in directory/data/articles: its title, the first sentence
    of its recorded summary, and the link to its page. Computed at build time
    from the files, never typed; a new article file appears here on rebuild."""
    articles = data.get("articles") or {}
    rows = []
    for aid, a in sorted(articles.items(), key=lambda kv: (kv[1].get("title") or kv[0]).lower()):
        rows.append('<a class="ld-art" href="/wiki/%s/"><b>%s</b><span>%s</span></a>'
                    % (esc(aid), esc(a.get("title") or aid),
                       esc(we.sentences(a.get("summary"), 1))))
    return ('<section class="wp-sec" id="ld-articles"><h2>The articles</h2>'
            '<p class="wp-note">Every article this wiki has today. Each one carries its sources; '
            'a number without a source is not printed.</p>'
            '<div class="ld-arts">%s</div>'
            '<p class="ld-artcount">%d articles</p></section>'
            % ("".join(rows), len(articles)))


def _file_plate(data, src, moe, model):
    weights = moe["variation"]["size_gb"]
    qw = we.quant_word(moe["variation"])
    n_card = src.add(moe["variation"]["url"], "Model card: %s" % moe["variation"]["checkpoint"],
                     "docs", "checked %s" % date_word(data["generated"]))
    # Height 320, not 240: same clip as the hero — the footprints bottom out
    # at 275 / 270 and the label lines run to 307.
    f = figs.Fig(660, 320, "A model is a file: %s, %s GB, loaded into a machine's memory."
                 % (model.get("name", moe["model"]), num(weights, 2)))
    iso(f, 160, 200, 180, 120, 70, "blue")
    f.add(txt(160, 200 + (180 + 120) / 4 + 16, model.get("name", moe["model"]), 13, "middle", maxw=200))
    f.add(txt(160, 200 + (180 + 120) / 4 + 32, "%s · %s GB" % (qw, num(weights, 2)), 11, "middle", fill=figs.MUTE))
    figs.arrow(f, 300, 130, 380, 130)   # figs.arrow already adds itself
    f.add(txt(340, 118, "load", 12, "middle", fill=figs.MUTE))
    iso(f, 470, 200, 170, 110, 70, "green")
    f.add(txt(470, 200 + (170 + 110) / 4 + 16, "Your machine", 13, "middle"))
    f.add(txt(470, 200 + (170 + 110) / 4 + 32, "memory", 11, "middle", fill=figs.MUTE))
    arch = model.get("architecture") or {}
    cap = ("One checkpoint of %s: %s, %s GB [%d]. A %sB mixture-of-experts that activates %sB "
           "parameters per token (their docs)."
           % (model.get("name", ""), qw, num(weights, 2), n_card,
              num(arch.get("params_total_b", 0)), num(arch.get("params_active_b", 0))))
    return we.figure(f.render(), cap, "fig-file")


def start_page(data):
    src = we.Sources()
    moe = setup_by_id(data, RACE_MOE)
    dense = setup_by_id(data, RACE_DENSE)
    model = data["models"].get(moe["model"], {})
    c = data["counts"]

    mem_fig, mem_payload = _memory_fig(data, src, moe)
    race_fig, race_payload = _race_fig(data, src, moe, dense)
    skyline = _mini_skyline(data, src)
    stack = _status_stack(data, src)
    file_fig = _file_plate(data, src, moe, model)
    weights = moe["variation"]["size_gb"]
    qw = we.quant_word(moe["variation"])

    steps = [
        ("It starts with a file",
         "A model is not an app or a service. It is a file of weights you download and keep. "
         "This one is %s GB of %s numbers." % (num(weights, 2), esc(qw)),
         file_fig),
        ("It has to fit in memory",
         "The whole file loads into memory, plus room for the conversation (the KV cache) and the "
         "runtime. Pick a machine to see whether this model fits.",
         mem_fig),
        ("Speed is bandwidth, not size",
         "A dense model reads every parameter for each token; a mixture-of-experts reads only the "
         "active ones. On the same box and the same engine, the MoE is far faster. Watch the race.",
         race_fig),
        ("An engine runs the file",
         "An engine is the program that loads the weights and serves tokens. These are the builds "
         "people use, sized by their GitHub stars.",
         skyline),
        ("A recipe is the exact command",
         "A recipe pins one checkpoint, one engine configuration and one machine, with the command "
         "and the evidence. This is how many the directory holds, by status.",
         stack),
    ]
    step_html = []
    for i, (h, t, fig) in enumerate(steps):
        step_html.append('<section class="ld-step" id="step-%d" data-step="%d">'
                         '<h2><span class="ld-step-n">%d</span>%s</h2><p>%s</p>'
                         '<div class="ld-fig">%s</div></section>'
                         % (i, i, i + 1, esc(h), t, fig))
    stepper = ('<nav class="ld-stepper" aria-label="Explainer steps">%s</nav>'
               % "".join('<a href="#step-%d" data-step="%d">%d</a>' % (i, i, i + 1) for i in range(len(steps))))
    # The sticky stage is the second grid column: with JavaScript on, landing.js
    # moves each step's figure into it and the step scrolls past; with
    # JavaScript off (or on a phone) it stays display:none and the figures stay
    # where the HTML put them, inside their steps.
    scrolly = ('<div class="ld-scrolly"><div class="ld-steps">%s%s</div>'
               '<div class="ld-stage"></div></div>' % (stepper, "".join(step_html)))

    # Height 280, not 200: the iso footprints bottom out at base + (w+d)/4
    # = 232.5 and the two label lines sit at 248.5 / 264.5 — a 200-unit
    # viewBox clipped the blocks' bottoms and both labels.
    hero = figs.Fig(660, 280, "A model file loaded into your own machine.")
    iso(hero, 135, 170, 150, 100, 56, "blue")
    hero.add(txt(135, 170 + (150 + 100) / 4 + 16, "the file", 13, "middle"))
    hero.add(txt(135, 170 + (150 + 100) / 4 + 32, "%s GB" % num(weights, 2), 11, "middle", fill=figs.MUTE))
    figs.arrow(hero, 250, 110, 330, 110)   # figs.arrow already adds itself
    iso(hero, 435, 170, 150, 100, 56, "green")
    hero.add(txt(435, 170 + (150 + 100) / 4 + 16, "your machine", 13, "middle"))
    hero.add(txt(435, 170 + (150 + 100) / 4 + 32, "runs it", 11, "middle", fill=figs.MUTE))
    hero_fig = we.figure(hero.render(), "No cloud, no per-token bill: the weights live on hardware you own.",
                         "fig-hero")

    n_rec = src.add(REPO_BLOB + "/setups", "The directory's own records, counted at build time",
                    "derived", "generated %s" % date_word(data["generated"]))
    nums = [we.key_number(str(c["models"]), "models in the directory", "derived", n_rec),
            we.key_number(str(c["setups"]), "runnable recipes", "derived", n_rec),
            we.key_number(str(c["measured"]), "measured on our box", "derived", n_rec)]
    actions = ('<a class="wp-btn" href="/models/">Pick a model</a>'
               '<a class="wp-btn" href="/hardware/check/">Check my hardware</a>'
               '<a class="wp-btn" href="/recipes/">Browse recipes</a>')
    infobox = we.infobox("The directory", [
        ("Models", str(c["models"])), ("Recipes", str(c["setups"])), ("Machines", str(c["hardware"])),
        ("Builds", str(c["builds"])), ("Publishers", str(c["publishers"])), ("Measured", str(c["measured"]))],
        [("Start ladder", "/"), ("All recipes", "/recipes/"),
         ("Check my hardware", "/hardware/check/"), ("Methodology", "/methodology/")])
    hist = we.history_block([
        ("Generated", date_word(data["generated"])),
        ("Speeds measured", "%s and %s" % (date_word(we.rep_decode(moe)["date"]), date_word(we.rep_decode(dense)["date"]))),
        ("Records", "%d models · %d recipes · %d machines" % (c["models"], c["setups"], c["hardware"]))])
    suggest = we.suggest_block("directory/data/setups", "The numbers on this page")
    payload = {"page": "start", "mem": mem_payload, "race": race_payload, "steps": len(steps)}
    body = we.page("landing", "start", "wiki", "Start here",
                   "Run AI on your own machine.", len(src.items), False, "",
                   "A model is a file. Put it in memory, run it with an engine, and follow a "
                   "recipe that someone actually measured. This page walks the whole path.",
                   nums, hero_fig + scrolly + _ladder(data) + _articles(data),
                   [], [], "", actions, src.html(), hist, suggest, infobox)
    return body + island(payload) + landing_script()


# ------------------------------------------------------------- machines page
def _machines_map(data, stats, eng):
    groups = {}
    for hid, hw in data["hardware"].items():
        groups.setdefault(hw_group(hw), []).append(hid)
    order = ["Desk AI boxes", "NVIDIA cards", "Macs", "No GPU"]
    order += sorted(g for g in groups if g not in order)
    order = [g for g in order if g in groups]
    for g in groups:
        groups[g].sort(key=lambda h: -(data["hardware"][h].get("memory_gb") or 0))
    engines = sorted(eng, key=lambda e: -eng[e])
    maxc = max((stats[h]["recipes"] for h in stats), default=1) or 1
    # The viewBox is 700 units wide, not 1000: in the side-panel layout the
    # figure renders ~444px at a 1440 viewport, so 18-unit labels land at
    # ~11.4px on screen (the review floor is 11px). Box fills and ribbon
    # strokes live in landing.css, not inline: an inline style would beat the
    # .sel / :hover state rules and the green selection could never show.
    LX, LW, LH, LG = 20, 256, 38, 8
    RX, RW = 456, 224
    left_y, pos = 60, {}
    heads = []
    for g in order:
        heads.append((g, left_y))
        left_y += 26
        for hid in groups[g]:
            pos[hid] = left_y
            left_y += LH + LG
        left_y += 12
    right_y = 60
    epos = {}
    for eid in engines:
        epos[eid] = right_y
        right_y += LH + 10
    H = max(left_y, right_y) + 30
    f = figs.Fig(700, H, "Map of machines to the engines run on them; line thickness is the number of recipes.",
                 cls="ld-map")
    span = RX - (LX + LW)
    c1, c2 = LX + LW + span * 0.4, RX - span * 0.4
    for hid in pos:
        for eid, n in stats[hid]["engines"].items():
            if eid not in epos:
                continue
            y1 = pos[hid] + LH / 2
            y2 = epos[eid] + LH / 2
            sw = 1.5 + 8 * n / maxc
            f.add('<path class="ld-ribbon" data-hw="%s" data-eng="%s" d="M%d %g C %g %g %g %g %d %g" '
                  'fill="none" style="stroke-width:%g" opacity="0.5"/>'
                  % (esc(hid), esc(eid), LX + LW, y1, c1, y1, c2, y2, RX, y2, sw))
    for g, gy in heads:
        f.add(txt(LX, gy, g.upper(), 18, fill=figs.MUTE, weight=800))
    for hid, y in pos.items():
        hw = data["hardware"][hid]
        n = stats[hid]["recipes"]
        f.add('<a href="/hardware/%s/" class="ld-node" data-hw="%s">' % (esc(hid), esc(hid)))
        f.add('<rect x="%g" y="%g" width="%g" height="%g" rx="9"/>' % (LX, y, LW, LH))
        f.add(txt(LX + 12, y + 24, hw["name"], 18, maxw=LW - 64))
        f.add(txt(LX + LW - 12, y + 24, str(n), 18, "end", fill=figs.v(figs.ROLE["green"][4]), weight=800))
        f.add("</a>")
    f.add(txt(RX, 40, "ENGINES", 18, fill=figs.MUTE, weight=800))
    for eid in engines:
        y = epos[eid]
        name = data["engines"].get(eid, {}).get("name", eid)
        f.add('<a href="/recipes/?engine=%s" class="ld-eng">' % esc(eid))
        f.add('<rect x="%g" y="%g" width="%g" height="%g" rx="9"/>' % (RX, y, RW, LH))
        f.add(txt(RX + 12, y + 24, name, 18, maxw=RW - 56))
        f.add(txt(RX + RW - 12, y + 24, str(eng[eid]), 18, "end", fill=figs.MUTE, weight=800))
        f.add("</a>")
    return f.render()


def _machine_panel(hw, st, eng):
    top = sorted(st["engines"].items(), key=lambda kv: -kv[1])[:5]
    maxe = max((n for _, n in top), default=1) or 1
    bars = "".join('<div class="ld-bar"><span class="ld-bar-n">%s</span>'
                   '<span class="ld-bar-t"><span style="width:%g%%"></span></span>'
                   '<span class="ld-bar-v">%d</span></div>'
                   % (esc(eng.get(e, e)), 100 * n / maxe, n) for e, n in top)
    # The two links landing.js rewrites when another machine is picked; the
    # static HTML carries the default machine's own values.
    return ('<h2 id="ld-panel-name">%s</h2>'
            '<div class="ld-pstats">'
            '<div><b id="ld-p-recipes">%d</b><span>recipes</span></div>'
            '<div><b id="ld-p-measured">%d</b><span>measured</span></div>'
            '<div><b id="ld-p-broke">%d</b><span>broke</span></div>'
            '<div><b id="ld-p-models">%d</b><span>models</span></div></div>'
            '<div class="ld-bars" id="ld-p-engines">%s</div>'
            '<div class="ld-panel-links">'
            '<a class="wp-btn" id="ld-p-recipes-link" href="/recipes/?hw=%s">Open %d recipes</a>'
            '<a class="wp-btn" id="ld-p-link" href="/hardware/%s/">Open the machine page</a></div>'
            % (esc(hw["name"]), st["recipes"], st["measured"], st["broke"], len(st["models"]), bars,
               esc(hw["id"]), st["recipes"], esc(hw["id"])))


def machines_page(data):
    src = we.Sources()
    stats = hw_stats(data)
    eng = engine_stats(data)
    c = data["counts"]
    map_svg = _machines_map(data, stats, eng)
    default = data["hardware"]["dgx-spark"]
    panel = _machine_panel(default, stats["dgx-spark"],
                           {e: data["engines"].get(e, {}).get("name", e) for e in eng})
    n_rec = src.add(REPO_BLOB + "/setups", "Recipe counts per machine and engine, computed from the "
                    "directory's setup records at build time", "derived",
                    "generated %s" % date_word(data["generated"]))
    for hid, hw in data["hardware"].items():
        ds = (hw.get("device") or {}).get("sources") or []
        url = (ds[0].get("url") if ds else None) or hw.get("url")
        if url:
            src.add(url, "%s: device spec" % hw["name"], "docs", "checked %s" % date_word(data["generated"]))
    fig = we.figure(map_svg, "Every machine in the directory and the engines run on it. Line thickness "
                    "is the number of recipes [%d]; click a machine for its counts." % n_rec, "fig-map")
    nums = [we.key_number(str(c["hardware"]), "machines recorded", "derived", n_rec),
            we.key_number(str(c["setups"]), "recipes across them", "derived", n_rec),
            we.key_number(str(c["measured"]), "measured on our box", "derived", n_rec)]
    actions = ('<a class="wp-btn" href="/hardware/check/">Check against my hardware</a>'
               '<a class="wp-btn" href="/recipes/">All recipes</a>'
               '<a class="wp-btn" href="/models/">Models</a>')
    infobox = we.infobox("Machines", [
        ("Machines", str(c["hardware"])), ("Recipes", str(c["setups"])),
        ("Engines", str(len(eng))), ("Measured", str(c["measured"]))],
        [("Check my hardware", "/hardware/check/"), ("All recipes", "/recipes/"),
         ("Builds & people", "/builds/"), ("Methodology", "/methodology/")])
    hist = we.history_block([
        ("Generated", date_word(data["generated"])),
        ("Machines", "%d recorded" % c["hardware"]),
        ("Recipes", "%d, %d measured" % (c["setups"], c["measured"]))])
    suggest = we.suggest_block("directory/data/hardware", "The machine list")
    payload = {"page": "machines", "default": "dgx-spark",
               "machines": {hid: {"name": data["hardware"][hid]["name"],
                                  "recipes": st["recipes"], "measured": st["measured"],
                                  "broke": st["broke"], "models": len(st["models"]),
                                  "engines": st["engines"]} for hid, st in stats.items()},
               "engines": {e: data["engines"].get(e, {}).get("name", e) for e in eng}}
    body = ('<div class="ld-mapwrap"><div class="ld-mapfig">%s</div>'
            '<aside class="ld-panel" id="ld-panel" aria-live="polite">%s</aside></div>' % (fig, panel))
    body = we.page("landing", "hardware", "hardware", "Machines", "The local AI map.",
                   len(src.items), False, "",
                   "Every machine people run open models on, and the engines they use. Pick a "
                   "machine for its recipe counts, then check your own hardware.",
                   nums, body, [], [], "", actions, src.html(), hist, suggest, infobox,
                   watch_kind="good")
    return body + island(payload) + landing_script()


# ------------------------------------------------------------- builds page
def _builds_by_stars(data):
    """Every build, most-starred first; a build with no stars fact sorts last
    and is drawn flat rather than given a made-up height."""
    builds = [(bid, b, stars_of(b)) for bid, b in data["builds"].items()]
    builds.sort(key=lambda t: -(t[2]["value"] if t[2] else -1))
    return builds


def _build_panel(bid, b, fact):
    """The tower detail panel, exactly what landing.js re-renders on a click:
    name, kind, the stars fact with its own tag and date, the summary, and the
    two links. Static HTML carries the default build's values."""
    kind = b.get("kind") or "category"
    kind = BUILD_KIND_WORDS.get(kind, kind)
    if fact:
        tag = FACT_TAG.get(fact.get("tag"), "docs")
        stars = ('<b class="ld-stars">%s</b> %s <span class="ld-meta">GitHub stars · checked %s</span>'
                 % ("{:,}".format(int(fact["value"])), we.tag_html(tag),
                    esc(date_word(fact["date"]) or "date not recorded")))
    else:
        stars = '<span class="ld-meta">No GitHub star count recorded.</span>'
    repo = ('<a class="wp-btn" href="%s" rel="noopener">Repository</a>' % esc(b["url"], quote=True)) \
        if b.get("url") else ""
    return ('<h2 id="ld-b-name">%s</h2>'
            '<p class="ld-kind"><span class="wp-pill p-ink">%s</span></p>'
            '<p class="ld-b-stars">%s</p>'
            '<p class="ld-summary">%s</p>'
            '<div class="ld-panel-links">%s'
            '<a class="wp-btn" id="ld-b-link" href="/builds/%s/">Build page</a></div>'
            % (esc(b.get("name") or bid), esc(kind), stars, esc(b.get("summary") or ""), repo, esc(bid)))


def _name_lines(name, avail, fs, min_fs, floor_fs=None):
    """[(line, font_size)] for a tower name, wrapped to `avail` px. Words stay
    whole; an over-wide word splits at its separators (- _ . /) and the pieces
    rejoin greedily without added spaces; a line that still cannot fit shrinks
    (never below min_fs); a single unbreakable word that cannot fit even there
    shrinks once more, to floor_fs, before it is hard split, so a long one-word
    name stays on one line rather than breaking mid-word. Nothing is ellipsised,
    so no label is ever clipped."""
    def fits(s, size):
        return figs.text_w(s, size, 800) <= avail

    lines, cur = [], ""

    def push(word, join=" "):
        nonlocal cur
        trial = (cur + join + word) if cur else word
        if cur and not fits(trial, fs):
            lines.append(cur)
            cur = word
        else:
            cur = trial

    for word in name.split():
        if fits(word, fs):
            push(word)
            continue
        parts = [p for p in re.split(r"(?<=[-_./])", word) if p]
        if len(parts) > 1:
            for j, p in enumerate(parts):
                push(p, join="" if j else " ")
        else:
            push(word)
    if cur:
        lines.append(cur)

    out = []
    for ln in lines:
        if fits(ln, fs):
            out.append((ln, fs))
            continue
        size = fs
        while size > min_fs and not fits(ln, size):
            size -= 0.5
        if floor_fs:
            while size > floor_fs and not fits(ln, size):
                size -= 0.5
        if fits(ln, size):
            out.append((ln, size))
        else:
            step = max(1, int(avail / figs.text_w("n", size, 800)))
            for i in range(0, len(ln), step):
                out.append((ln[i:i + step], size))
    return out


# Compact tower paint: the skyline repeats the same face fills and strokes on
# every tower (59 builds x 2 SVGs). _compact_sky moves them into landing.css
# classes keyed by the anchor's data-kind; only the per-figure hatch pattern
# id stays inline. The token->class map is built from figs.ROLE so the paint
# cannot drift from the library, and the regexes match only the exact
# fragments figs.box / figs.text emit (pattern defs in <defs> are untouched).
_FACE_CLS = {}
for _c in ("red", "blue", "green", "yellow", "ink"):
    _FACE_CLS[figs.v(figs.ROLE[_c][1])] = "f-r"
    _FACE_CLS[figs.v(figs.ROLE[_c][2])] = "f-t"
_POLY_RE = re.compile(
    r'<polygon points="([^"]*)" style="fill:([^;"]*);stroke:var\(--w-ink\);'
    r'stroke-width:2\.0;stroke-linejoin:round"/>')
_TNAME_RE = re.compile(
    r'(<text x="[^"]*" y="[^"]*" text-anchor="middle") '
    r'style="font-family:var\(--font-wiki\);font-size:([0-9.]+)px;'
    r'font-weight:800;fill:var\(--w-ink\);">')


def _compact_sky(svg):
    def poly(m):
        cls = _FACE_CLS.get(m.group(2))
        if cls:
            return '<polygon points="%s" class="%s"/>' % (m.group(1), cls)
        return '<polygon points="%s" style="fill:%s"/>' % (m.group(1), m.group(2))
    svg = _POLY_RE.sub(poly, svg)
    return _TNAME_RE.sub(r'\1 class="ld-tname" style="font-size:\2px">', svg)


def _skyline_rows(builds, maxs, per_row, W, margin, w, maxh, name_fs, min_fs, cls, pill_fs=12.5,
                  floor_fs=None):
    """One static skyline SVG: towers wrapped into rows of `per_row`, tallest
    first, row-major, so 60-70 builds never run off the viewBox. Every tower
    keeps its anchor (class ld-tower) for the panel and the no-JS links.
    Geometry is sized from the real labels: the gap clears the widest pill,
    the margin clears half the widest label line, so nothing overlaps or
    clips at either viewport."""
    d = w
    gap = (W - 2 * margin) / per_row
    avail = gap - 6
    nrows = (len(builds) + per_row - 1) // per_row
    labels = {}
    maxlines = 1
    for bid, b, _fact in builds:
        lines = _name_lines(b.get("name") or bid, avail, name_fs, min_fs, floor_fs)
        labels[bid] = lines
        maxlines = max(maxlines, len(lines))
    line_h = name_fs * 1.35            # Inter's text box is ~1.21x fs; 1.35 keeps
                                       # adjacent lines' boxes from touching
    foot = (w + d) / 4                 # iso footprint bottom below the base point
    headroom = 40                      # star pill above the tallest tower
    below = foot + 16 + (maxlines - 1) * line_h + 6
    pitch = maxh + headroom + below + 18
    top = 46
    H = int(top + maxh + (nrows - 1) * pitch + below + 12)
    f = figs.Fig(W, H, "Isometric skyline of builds; tower height is GitHub stars on a log scale.",
                 cls=cls)
    for row in range(nrows):
        base = top + maxh + row * pitch
        f.add(line(margin - 10, base, W - margin + 10, base, 2))
    flat_i = 0
    for i, (bid, b, fact) in enumerate(builds):
        row, col = divmod(i, per_row)
        base = top + maxh + row * pitch
        x = margin + col * gap + w / 2
        color = BUILD_KIND_COLOR.get(b.get("kind"), "ink")
        if fact:
            stars = fact["value"]
            h = 20 + (maxh - 20) * math.log10(max(stars, 1)) / math.log10(maxs)
            label = stars_label(stars)
        else:
            h = 18
            label = "no stars"
        f.add('<a href="/builds/%s/" class="ld-tower" data-build="%s" data-kind="%s">'
              % (esc(bid), esc(bid), esc(b.get("kind") or "category")))
        iso(f, x, base, w, d, h, color)   # figs.box already adds itself
        # Centre each pill on its tower, keep it inside the frame, and stack the
        # flat towers' pills in two rows so neighbours never overlap.
        pw = figs.text_w(label, pill_fs, 800) + 24
        px = min(max(x - pw / 2, 4), W - pw - 4)
        py = base - h - 40
        if not fact:
            py -= 30 * (flat_i % 2)
            flat_i += 1
        f.add(pill_svg(px, py, label, "ink" if fact else "untested", fs=pill_fs))
        for li, (ln, size) in enumerate(labels[bid]):
            f.add(txt(x, base + foot + 16 + li * line_h, ln, size, "middle", weight=800))
        f.add("</a>")
    return _compact_sky(f.render())


def _skyline(data, src):
    builds = _builds_by_stars(data)
    maxs = max(f["value"] for _bid, _b, f in builds if f)
    for bid, b, fact in builds:
        if fact:
            src.add(fact["source"], "%s: %s GitHub stars" % (b.get("name") or bid, num(fact["value"])),
                    FACT_TAG.get(fact.get("tag"), "docs"), "checked %s" % date_word(fact["date"]))
    # ONE static skyline, sized so the same SVG reads at both viewports. The
    # figure column is 444px wide at desktop (page TOC 320px + panel 320px,
    # .wp-fig padding) and 330px at 390 (panel stacks below, 12px padding), so
    # a 444-unit viewBox renders 1:1 on desktop and at 0.743 on the phone.
    # Label and pill sizes are therefore set in units that stay readable after
    # that 0.743 shrink: 14.5/13.0 names render 10.8/9.7px on the phone and
    # 14.5/13px on desktop, 14-unit pills render 10.4px and 14px. The 11.0
    # floor is only reached by the two longest one-word names, which would
    # otherwise break mid-word; they then sit on one line exactly as they did
    # at the old desktop size. Two SVGs (a 4-per-row desktop one and a 3-per-row
    # phone one) used to cost 144 KB of the 200 KB page budget for the same 103
    # towers; one figure keeps every tower, its anchor and its label for half
    # the bytes.
    sky = _skyline_rows(builds, maxs, per_row=4, W=444, margin=30, w=48,
                        maxh=170, name_fs=14.5, min_fs=13.0, cls="ld-sky", pill_fs=14.0,
                        floor_fs=11.0)
    cap = ("Tower height = GitHub stars (log scale), their docs. Builds without a stars fact are "
           "drawn flat and labelled, never given a made-up height. All %d builds." % len(builds))
    return we.figure(sky, cap, "fig-skyline")


def _roster(data, counts):
    groups = {}
    for pid, p in data["publishers"].items():
        groups.setdefault(p.get("kind") or "individual", []).append(pid)
    order = [k for k in PUB_KIND_ORDER if k in groups]
    order += sorted(k for k in groups if k not in order)
    secs = []
    for kind in order:
        pids = sorted(groups[kind], key=lambda p: (-counts.get(p, 0), data["publishers"][p].get("name", p).lower()))
        cards = []
        for pid in pids:
            p = data["publishers"][pid]
            n = counts.get(pid, 0)
            handle = p.get("handle") or p.get("name") or pid
            cards.append('<li class="ld-person"><a href="/publishers/%s/"><b>%s</b>'
                         '<span class="ld-handle">%s</span></a>'
                         '<span class="ld-pcount">%s</span></li>'
                         % (esc(pid), esc(p.get("name") or pid), esc(handle),
                            ("%d recipe%s" % (n, "" if n == 1 else "s")) if n else "no recipes yet"))
        secs.append('<section class="ld-kind"><h3><span class="wp-pill p-red">%s</span>'
                    '<span class="ld-kind-n">%d</span></h3><ul class="ld-people">%s</ul></section>'
                    % (esc(PUB_KIND_WORDS.get(kind, kind)), len(pids), "".join(cards)))
    return ('<section class="wp-sec ld-roster-sec"><h2>The people</h2>'
            '<p class="wp-note">Publishers grouped by role, each linking to their page. People appear '
            'by public handle only, from public posts or repos; no photos, no personal details. '
            '<a href="/publishers/">The full people index</a> lists all %d.</p>'
            '<div class="ld-roster">%s</div></section>'
            % (len(data["publishers"]), "".join(secs)))


def builds_page(data):
    src = we.Sources()
    counts = pub_recipe_counts(data)
    c = data["counts"]
    skyline = _skyline(data, src)
    roster = _roster(data, counts)
    ordered = _builds_by_stars(data)
    default_id, default_b, default_fact = ordered[0]
    panel = _build_panel(default_id, default_b, default_fact)
    n_rec = src.add(REPO_BLOB + "/builds", "The directory's build records and publisher registry, "
                    "counted at build time", "derived", "generated %s" % date_word(data["generated"]))
    nums = [we.key_number(str(c["builds"]), "builds and tools", "derived", n_rec),
            we.key_number(str(c["publishers"]), "publishers", "derived", n_rec),
            we.key_number(str(c["setups"]), "recipes they pin", "derived", n_rec)]
    actions = ('<a class="wp-btn" href="/publishers/">Full people index</a>'
               '<a class="wp-btn" href="/recipes/">All recipes</a>'
               '<a class="wp-btn" href="/hardware/">Machines</a>')
    infobox = we.infobox("Builds & people", [
        ("Builds", str(c["builds"])), ("Publishers", str(c["publishers"])),
        ("Recipes", str(c["setups"])), ("Measured", str(c["measured"]))],
        [("Full people index", "/publishers/"), ("All recipes", "/recipes/"),
         ("Machines", "/hardware/"), ("Methodology", "/methodology/")])
    hist = we.history_block([
        ("Generated", date_word(data["generated"])),
        ("Builds", "%d recorded" % c["builds"]),
        ("Publishers", "%d, by public handle" % c["publishers"])])
    suggest = we.suggest_block("directory/data/builds", "The build and publisher records")
    # Every field the panel shows, straight from the record: the stars fact
    # with its own source tag and date, never retyped.
    def entry(bid, b, fact):
        kind = b.get("kind") or "category"
        return {"name": b.get("name") or bid,
                "kind": BUILD_KIND_WORDS.get(kind, kind),
                "stars": fact["value"] if fact else None,
                "tag": FACT_TAG.get(fact.get("tag"), "docs") if fact else "docs",
                "date": (date_word(fact["date"]) or "date not recorded") if fact else "date not recorded",
                "url": b.get("url"),
                "summary": b.get("summary") or ""}

    payload = {"page": "builds", "default": default_id,
               "builds": {bid: entry(bid, b, f) for bid, b, f in ordered}}
    sky = ('<div class="ld-skywrap"><div class="ld-skyfig">%s</div>'
           '<aside class="ld-panel" id="ld-bpanel" aria-live="polite">%s</aside></div>' % (skyline, panel))
    body = we.page("landing", "builds", "builds", "Builds & people", "Who builds local AI.",
                   len(src.items), False, "",
                   "The engines, apps, tools, community builds and guides people use to run open "
                   "models, sized by their "
                   "GitHub stars, and the publishers behind them — labs, quantizers, builders and "
                   "people, by public handle.",
                   nums, sky + roster, [], [], "", actions, src.html(), hist, suggest, infobox,
                   watch_kind="good")
    return body + island(payload) + landing_script()