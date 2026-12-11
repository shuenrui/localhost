#!/usr/bin/env python3
"""The six section pages in the wiki look (models, recipes, publishers,
techniques, methodology, contribute).

They used to render through app.js (site_src/app.js) on the old stylesheet:
the body shipped as a bare #agent-brief fallback and the app drew the view.
Now each one ships its whole body in the HTML, built with the same helpers the
entity pages use (tools/wiki_entity.py: crumb, page shell, wp-sec sections,
tag_html, key_number, infobox, sources), so the pages read with JavaScript off
and app.js only enhances them (route() calls enhanceWikiPage() when a
#wiki-page body is present).

Nothing here is typed by hand: every count comes from directory/data, every
speed wears the provenance tag of its own measurement, and the prose of
/methodology/ and /contribute/ is the text app.js rendered before, moved
verbatim. The lists, the groupings, the counts and the links are the ones the
old views showed.
"""

from __future__ import annotations

import functools
import re
import unicodedata
import urllib.parse

from tools.wiki_entity import (PROV_TAG, REPO_BLOB, REPO_ROOT, Sources, crumb, date_word, esc, gb,
                               ctx, history_block, hw_label, hw_refs, infobox, key_number, num,
                               page, params, plural, quant_word, ref, rep_decode, sentences, speeds,
                               suggest_block, tag_html)

# ------------------------------------------------------------------ labels
# Mirrors of app.js's series helpers (genLabel / dataLine / genRank /
# seriesStart / genCompare), so the groups and their order are the old ones.
MODALITY_CAP = {"image": "vision", "video": "video", "audio": "audio"}
SERIES_NAMED = {"4": "Gemma 4", "lfm2.5": "Liquid LFM2.5", "nemotron3.5": "NVIDIA Nemotron 3.5",
                "gpt-oss": "OpenAI gpt-oss", "flint": "Recursive Flint",
                "kolibri": "Aleph Alpha Kolibri", "derived": "Built on other models",
                "decision": "Decision models (Jev-style)"}
OTHER_LINES = {"4", "lfm2.5", "nemotron3.5", "gpt-oss", "flint", "kolibri"}
# The model lines the Scope paragraph of /methodology/ already names; anything
# else in the data is listed after it (app.js scopeExtra()).
SCOPE_KNOWN = {"4", "lfm2.5", "nemotron3.5", "gpt-oss", "flint", "kolibri", "derived", "decision"}

PUB_KIND_WORDS = {"lab": "Labs", "quant-shop": "Quantizers", "individual": "People",
                  "builder": "Builders", "community-org": "Communities", "vendor": "Vendors"}
PUB_KIND_ORDER = ["lab", "quant-shop", "individual", "builder", "community-org", "vendor"]


def data_line(data: dict, g: str) -> str:
    ids = [mid for mid in data["model_order"]
           if str(data["models"][mid].get("generation") or "") == g]
    if not ids:
        return ""
    m = data["models"][ids[0]]
    p = data["publishers"].get(m.get("publisher")) or {}
    who = str(p.get("name") or m.get("publisher") or "").split(" (")[0]
    line = str(m.get("line") or m.get("family") or g)
    return line if line.lower().startswith(who.lower()) else (who + " " + line).strip()


def gen_label(data: dict, g) -> str:
    g = str(g or "")
    if g in SERIES_NAMED:
        return SERIES_NAMED[g]
    if g and not g[0].isdigit():
        dl = data_line(data, g)
        if dl:
            return dl
    return "Qwen" + g


def gen_rank(g) -> int:
    g = str(g or "")
    if g == "decision":
        return 3
    if g == "derived":
        return 2
    return 1 if (g in OTHER_LINES or (g and not g[0].isdigit())) else 0


def series_start(data: dict, g) -> str:
    k = str(g or "")
    months = [str(data["models"][mid].get("released") or "")[:7]
              for mid in data["model_order"]
              if str(data["models"][mid].get("generation") or "") == k]
    months = [m for m in months if m]
    return min(months) if months else ""


def gen_compare(data: dict, a, b) -> int:
    """app.js genCompare: newest series first (by the month its earliest
    release was recorded), then model lines before derived before decision,
    then the higher numeric generation first."""
    sa, sb = series_start(data, a), series_start(data, b)
    if sa != sb:
        return 1 if sb > sa else -1
    r = gen_rank(a) - gen_rank(b)
    if r:
        return r
    fa = float(a) if re.match(r"^-?\d", str(a)) else 0.0
    fb = float(b) if re.match(r"^-?\d", str(b)) else 0.0
    return -1 if fb > fa else (1 if fb < fa else 0)


def series_of(data: dict, ids: list) -> list:
    """[(generation, [model ids])] newest series first; inside a series the
    newest release first, families without a date last (app.js seriesOf)."""
    groups: dict[str, list] = {}
    for mid in ids:
        groups.setdefault(str(data["models"][mid].get("generation") or ""), []).append(mid)
    order = sorted(groups, key=lambda g: _Cmp(data, g))
    out = []
    for g in order:
        out.append((g, sorted(groups[g], key=functools.cmp_to_key(
            lambda a, b: _model_cmp(data, a, b)))))
    return out


# A stand-in for ICU's root collation on the characters these titles use. JS
# String.localeCompare ranks whitespace < punctuation < symbols < digits <
# letters, and inside punctuation it puts the dashes before the brackets --
# plain codepoint order puts "B" before "—" and "(" before "—", which is why
# rows sharing a date came out in a different order than app.js's.
_WS_RANK = {ch: i for i, ch in enumerate(" \t\n\r ")}
_PUNCT_RANK = {ch: i for i, ch in enumerate("_-‐‑–—―,;:!?'\"()[]{}@*/\\&#%`^")}
_SYM_RANK = {ch: i for i, ch in enumerate("+<=>|~$")}


def locale_key(text) -> tuple:
    """A sort key that stands in for JS String.localeCompare on these strings."""
    out = []
    for ch in str(text or ""):
        cat = unicodedata.category(ch)
        if ch.isspace():
            out.append((0, _WS_RANK.get(ch, 99)))
        elif cat.startswith("P"):
            out.append((1, _PUNCT_RANK.get(ch, 99)))
        elif cat.startswith("S"):
            out.append((2, _SYM_RANK.get(ch, 99)))
        elif cat.startswith("N"):
            out.append((3, ch))
        else:
            out.append((4, ch.lower()))
    return tuple(out)


def _date_cmp(ra: str, rb: str) -> int:
    """app.js's "newest first, no date last" comparison of two ISO dates."""
    if ra == rb:
        return 0
    if not ra:
        return 1
    if not rb:
        return -1
    return -1 if ra > rb else 1


def _model_cmp(data: dict, a: str, b: str) -> int:
    ma, mb = data["models"][a], data["models"][b]
    c = _date_cmp(str(ma.get("released") or ""), str(mb.get("released") or ""))
    if c:
        return c
    ka, kb = locale_key(ma.get("name")), locale_key(mb.get("name"))
    return -1 if ka < kb else (1 if ka > kb else 0)


class _Cmp:
    """Sort key wrapper for gen_compare (newest series first)."""

    def __init__(self, data: dict, g: str):
        self.data, self.g = data, g

    def __lt__(self, other):
        return gen_compare(self.data, self.g, other.g) < 0


def series_range(data: dict, ids: list):
    ds = sorted(str(data["models"][m].get("released") or "") for m in ids
                if data["models"][m].get("released"))
    if not ds:
        return None
    return ds[0] if ds[0] == ds[-1] else ds[0] + " → " + ds[-1]


def type_word(m: dict) -> str:
    a = m.get("architecture") or {}
    w = "Mixture-of-experts" if a.get("kind") == "moe" else (
        "Dense" if a.get("kind") == "dense" else (a.get("kind") or "architecture not recorded"))
    mods = []
    for x in m.get("modalities") or []:
        cap = MODALITY_CAP.get(x)
        if cap and cap not in mods:
            mods.append(cap)
    return w + " · " + " · ".join(mods) if mods else w


def params_word(a: dict) -> str:
    t, act = a.get("params_total_b"), a.get("params_active_b")
    if t is None:
        return "params not recorded"
    out = "%sB total" % params(t)
    if act is not None:
        out += " · %sB active" % params(act)
    elif a.get("kind") == "dense":
        out += " · all active"
    else:
        out += " · active not recorded"
    return out


def short_hw(data: dict, s: dict) -> str:
    refs = hw_refs(s)
    if not refs:
        return "machine not recorded"
    name = (data["hardware"].get(refs[0][0]) or {}).get("name") or refs[0][0]
    name = str(name).split(",")[0]
    return ("%d× " % refs[0][1] + name) if refs[0][1] > 1 else name


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "x"


# -------------------------------------------------------------------- rows

def row_link(href: str, name: str, meta: str, tag: str, value: str) -> str:
    """A .wp-trow whose whole row is the link (the recipe rows)."""
    return ('<a class="wp-trow" href="%s"><span class="wp-trow-n">%s</span>'
            '<span class="wp-trow-m">%s</span>%s<b class="wp-trow-v">%s</b></a>'
            % (esc(href, quote=True), esc(name), esc(meta), tag_html(tag), esc(value)))


def row_block(name_html: str, meta: str, tag: str, value: str, sub: str = "") -> str:
    """A .wp-trow that carries its own links: the name links to the record, and
    an optional second line spans the row."""
    return ('<div class="wp-trow"><span class="wp-trow-n">%s</span>'
            '<span class="wp-trow-m">%s</span>%s<b class="wp-trow-v">%s</b>%s</div>'
            % (name_html, esc(meta), tag_html(tag), esc(value), sub))


def sources_html(src: Sources) -> str:
    return '<section class="wp-sec" id="sources"><h2>Sources</h2>%s</section>' % src.html()


def pill_links(links: list) -> str:
    return "".join('<a class="wp-pill" href="%s">%s</a>' % (esc(h, quote=True), esc(label))
                   for label, h in links)


# ------------------------------------------------------------- models index

def models_index_page(data: dict) -> str:
    src = Sources()
    n_rec = src.add(REPO_BLOB + "/models",
                    "The model records and the recipes linked to them, counted at build time",
                    "derived", "generated %s" % date_word(data["generated"]))
    models, setups, order = data["models"], data["setups"], data["model_order"]
    rec_count: dict = {}
    for s in setups:
        rec_count[s.get("model")] = rec_count.get(s.get("model"), 0) + 1
    by_id = {s["id"]: s for s in setups}
    groups = series_of(data, order)
    n_series = len(groups)

    nums = [key_number(str(len(order)), "model families", "derived", n_rec),
            key_number(str(n_series), "released series", "derived", n_rec),
            key_number(str(len(setups)), "recipes", "derived", n_rec)]

    lead = ("Every model family you can run on your own machine: %d model families · %d released "
            "series · %d recipes. Open a family for its recipes, its figures and its sources."
            % (len(order), n_series, len(setups)))

    # --- jump list (the old Generation filter, as plain anchors)
    jump = ('<section class="wp-sec" id="jump"><h2>Jump to a series</h2>'
            '<p class="wp-note">The index is grouped by released series, newest first. '
            'Every family below links to its own page.</p>'
            '<div class="wp-see"><h3>Series</h3>%s</div></section>'
            % pill_links([(gen_label(data, g), "#series-%s" % slug(g)) for g, _ in groups]))

    # --- one section per series, one row per family
    secs = []
    for g, ids in groups:
        recipes = sum(rec_count.get(mid, 0) for mid in ids)
        rng = series_range(data, ids)
        rows = []
        for mid in ids:
            m = models[mid]
            a = m.get("architecture") or {}
            c = m.get("context") or {}
            bits = [type_word(m), params_word(a)]
            bits.append("%s native context" % ctx(c["native"]) if c.get("native") is not None
                        else "native context not stated")
            bits.append("released %s" % m["released"] if m.get("released")
                        else "launch date not recorded")
            n = rec_count.get(mid, 0)
            value = plural(n, "recipe") if n else "none yet"
            sub = ""
            b = m.get("practical_baseline") or {}
            sid = str(b.get("setup") or "")
            if b.get("status") == "selected" and sid in by_id:
                s = by_id[sid]
                rep = rep_decode(s)
                sub = ('<span class="wp-trow-s">Practical minimum: <a href="/recipes/%s/">its '
                       'recipe</a> on %s%s%s.</span>'
                       % (esc(sid, quote=True), esc(short_hw(data, s)),
                          (" · %s tok/s" % num(rep["value"])) if rep else "",
                          tag_html(PROV_TAG.get(rep.get("provenance"), "docs")) if rep else ""))
            rows.append(row_block('<a href="/models/%s/">%s</a>' % (esc(mid, quote=True),
                                                                  esc(m.get("name") or mid)),
                                  " · ".join(bits), "derived", value, sub))
        secs.append('<section class="wp-sec" id="series-%s"><h2>%s</h2>'
                    '<p class="wp-note">%s · %s%s</p>%s</section>'
                    % (slug(g), esc(gen_label(data, g)),
                       plural(len(ids), "family", "families"), plural(recipes, "recipe"),
                       (" · %s" % esc(rng)) if rng else "", "".join(rows)))

    reading = ('<section class="wp-sec" id="reading"><h2>Reading this index</h2>'
               '<p>Release dates, parameter counts and context windows come from publishers. '
               'Evidence tiers stay separate. “None yet” is a gap in this directory, not a '
               'statement that the model does not run; whether a recipe runs on your machine is '
               'answered only in <a href="/hardware/check/">Check my hardware</a>. The family '
               'page carries the recipes, the figures and every source.</p></section>')

    rows_ib = [("Model families", str(len(order))), ("Released series", str(n_series)),
               ("Recipes", str(len(setups))),
               ("With a practical minimum", str(sum(
                   1 for mid in order
                   if (models[mid].get("practical_baseline") or {}).get("status") == "selected"))),
               ("Record updated", date_word(max(
                   [str(models[mid].get("updated")) for mid in order
                    if models[mid].get("updated")] or [""]) or None) or "not recorded")]
    see = [("All recipes", "/recipes/"), ("Check my hardware", "/hardware/check/"),
           ("Machines", "/hardware/"), ("Builds & people", "/builds/")]
    hist = history_block([
        ("Generated", date_word(data["generated"])),
        ("Model families", str(len(order))),
        ("Recipes", str(len(setups)))])
    suggest = suggest_block("directory/data/models", "The model records")
    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/recipes/">All recipes</a>'
               '<a class="wp-btn ghost" href="/hardware/check/">Check my hardware</a>'
               '<a class="wp-btn ghost" href="/methodology/">Methodology</a></div>')
    body = page("index", "models-index", "models", "Models", "Models", len(src.items),
                   False, "", esc(lead), nums, "", [], [],
                   jump + reading + "".join(secs), actions, sources_html(src), hist, suggest,
                   infobox("Models", rows_ib, see))
    return body


# ------------------------------------------------------------ recipes index

def _recipe_cmp(a: dict, b: dict) -> int:
    """app.js sorted() with the default "Recently updated" sort: newest first,
    a record without a date last, ties by title."""
    c = _date_cmp(str(a.get("updated") or ""), str(b.get("updated") or ""))
    if c:
        return c
    ka, kb = locale_key(a.get("title")), locale_key(b.get("title"))
    return -1 if ka < kb else (1 if ka > kb else 0)


def recipes_index_page(data: dict) -> str:
    src = Sources()
    n_rec = src.add(REPO_BLOB + "/setups",
                    "The directory's own setup records, counted at build time",
                    "derived", "generated %s" % date_word(data["generated"]))
    models, setups, order = data["models"], data["setups"], data["model_order"]
    by_model: dict = {}
    for s in setups:
        by_model.setdefault(s.get("model"), []).append(s)
    n_box = sum(1 for s in setups if s.get("provenance_tier") == "box")
    n_forum = sum(1 for s in setups if s.get("provenance_tier") == "forum")
    n_nospeed = sum(1 for s in setups if not speeds(s))

    nums = [key_number(str(len(setups)), "recipes on record", "derived", n_rec),
            key_number(str(len(order)), "model families", "derived", n_rec),
            key_number(str(n_box), "measured on our own machine", "derived", n_rec)]

    lead = ("The complete advanced index — %d recipes across %d model families, each number "
            "carrying its source." % (len(setups), len(order)))

    count_line = ('<p class="wp-note"><b>%d</b> recipes · <b>%d</b> model families · '
                  '<b>%d</b> owner-measured · <b>%d</b> community-reported · <b>%d</b> with no '
                  'speed measurement. Every speed wears the tag of its own measurement; the '
                  'measurement’s source is on the recipe page.</p>'
                  % (len(setups), len(order), n_box, n_forum, n_nospeed))

    fam_links = [(models[mid].get("name") or mid, "#fam-%s" % slug(mid))
                 for mid in order if by_model.get(mid)]
    machines = sorted({r[0] for s in setups for r in hw_refs(s)},
                      key=lambda h: str((data["hardware"].get(h) or {}).get("name") or h).lower())
    engines = sorted({(s.get("engine") or {}).get("id") for s in setups if (s.get("engine") or {}).get("id")},
                     key=lambda e: str((data["engines"].get(e) or {}).get("name") or e).lower())
    jump = ('<section class="wp-sec" id="jump"><h2>Find a recipe</h2>'
            '<p class="wp-note">The old search and facet bar is not on this page: every recipe is '
            'listed below, grouped by model family, newest update first. To narrow it down, open a '
            'machine page or an engine page — each one lists the recipes recorded for it.</p>'
            '<div class="wp-see"><h3>Model families</h3>%s</div>'
            '<div class="wp-see"><h3>Machines</h3>%s</div>'
            '<div class="wp-see"><h3>Engines</h3>%s</div></section>'
            % (pill_links(fam_links),
               pill_links([((data["hardware"].get(h) or {}).get("name") or h, "/hardware/%s/" % h)
                           for h in machines]),
               pill_links([((data["engines"].get(e) or {}).get("name") or e, "/builds/%s/" % e)
                           for e in engines])))

    secs = []
    for mid in order:
        mine = by_model.get(mid) or []
        if not mine:
            continue
        m = models[mid]
        a = m.get("architecture") or {}
        c = m.get("context") or {}
        measured = sum(1 for s in mine if speeds(s))
        upd = max([str(s.get("updated")) for s in mine if s.get("updated")] or [""])
        bits = ["Generation %s" % gen_label(data, m.get("generation")),
                "MoE" if a.get("kind") == "moe" else (a.get("kind") or "architecture not recorded"),
                params_word(a),
                ("%s native context" % ctx(c["native"])) if c.get("native") is not None
                else "native context not stated"]
        if c.get("max") is not None and c.get("max") != c.get("native"):
            bits.append("%s max context" % ctx(c["max"]))
        bits.append(" · ".join(m.get("modalities") or []) or "modalities not recorded")
        bits.append(m.get("license") or "license not recorded")
        if m.get("based_on"):
            base = data["models"].get((m.get("based_on") or {}).get("model")) or {}
            bits.append("based on %s" % (base.get("name") or (m.get("based_on") or {}).get("model")))
        head = ('<section class="wp-sec" id="fam-%s"><h2><a href="/models/%s/">%s</a></h2>'
                '<p class="wp-note">%s · %d measured · updated %s · %s</p>'
                % (slug(mid), esc(mid, quote=True), esc(m.get("name") or mid),
                   plural(len(mine), "recipe"), measured, esc(upd or "date not recorded"),
                   esc(" · ".join(bits))))
        regr = m.get("known_regressions") or []
        if regr:
            head += ('<p class="wp-note">▲ %s in this family: %s</p>'
                     % (plural(len(regr), "known regression"), esc("; ".join(regr))))
        rows = []
        for s in sorted(mine, key=functools.cmp_to_key(_recipe_cmp)):
            rv = s.get("variation") or {}
            eng = data["engines"].get((s.get("engine") or {}).get("id")) or {}
            meta = " · ".join([eng.get("name") or (s.get("engine") or {}).get("id") or "engine not recorded",
                               quant_word(rv) or "quant not recorded",
                               gb(rv.get("size_gb")) or "size not recorded",
                               short_hw(data, s)])
            rep = rep_decode(s)
            if rep and rep.get("value") is not None:
                tag, val = PROV_TAG.get(rep.get("provenance"), "docs"), "%s tok/s" % num(rep["value"])
            elif s.get("status") == "broken":
                tag, val = "broke", "broke"
            else:
                tag, val = "untested", "untested"
            rows.append(row_link("/recipes/%s/" % s["id"], s.get("title") or s["id"], meta, tag, val))
        secs.append(head + "".join(rows) + "</section>")

    rows_ib = [("Recipes", str(len(setups))), ("Model families", str(len(order))),
               ("Owner-measured", str(n_box)), ("Community-reported", str(n_forum)),
               ("No speed measurement", str(n_nospeed)),
               ("Generated", date_word(data["generated"]))]
    see = [("Models", "/models/"), ("Check my hardware", "/hardware/check/"),
           ("Machines", "/hardware/"), ("Methodology", "/methodology/")]
    hist = history_block([
        ("Generated", date_word(data["generated"])),
        ("Recipes", str(len(setups))),
        ("Measured on our own machine", str(n_box))])
    suggest = suggest_block("directory/data/setups", "The recipe records")
    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/hardware/check/">Check my hardware</a>'
               '<a class="wp-btn ghost" href="/models/">Models</a>'
               '<a class="wp-btn ghost" href="/compare/">Compare recipes</a></div>')
    return page("index", "recipes-index", "recipes", "All recipes",
                   "Every recorded recipe for running open models on hardware you own",
                   len(src.items), False, "", esc(lead), nums, "", [], [],
                   count_line + jump + "".join(secs), actions, sources_html(src), hist, suggest,
                   infobox("All recipes", rows_ib, see))


# --------------------------------------------------------- publishers index

def publishers_index_page(data: dict) -> str:
    src = Sources()
    n_rec = src.add(REPO_BLOB + "/publishers.json",
                    "The attribution registry and the recipes linked to it, counted at build time",
                    "derived", "generated %s" % date_word(data["generated"]))
    pubs, models, setups = data["publishers"], data["models"], data["setups"]
    fams: dict = {}
    for mid, m in models.items():
        fams.setdefault(m.get("publisher"), []).append(mid)
    art: dict = {}
    for s in setups:
        pid = (s.get("variation") or {}).get("publisher")
        if pid:
            art[pid] = art.get(pid, 0) + 1
    built: dict = {}
    for s in setups:
        if s.get("builder"):
            built[s["builder"]] = built.get(s["builder"], 0) + 1

    groups: dict = {}
    for pid, p in pubs.items():
        groups.setdefault(p.get("kind") or "individual", []).append(pid)
    kinds = [k for k in PUB_KIND_ORDER if k in groups] + sorted(k for k in groups if k not in PUB_KIND_ORDER)

    nums = [key_number(str(len(pubs)), "publishers on record", "derived", n_rec),
            key_number(str(len(kinds)), "kinds of publisher", "derived", n_rec),
            key_number(str(sum(art.values())), "recipes running a published artifact",
                       "derived", n_rec)]

    lead = ("%d in the attribution registry, grouped by kind. Individuals are listed by public "
            "handle only — no photos, no personal details." % len(pubs))
    note = ('<p class="wp-note">The counts are computed from the recorded recipes: an artifact is '
            'a recipe that runs a checkpoint this publisher released; a recipe is one it '
            'maintains as builder.</p>')

    secs = []
    for k in kinds:
        ids = sorted(groups[k], key=lambda p: locale_key(pubs[p].get("name") or p))
        rows = []
        for pid in ids:
            p = pubs[pid]
            nf = len(fams.get(pid) or [])
            na, nb = art.get(pid, 0), built.get(pid, 0)
            # The value cell is nowrap, so it stays short: the two counts that
            # are about recipes. The families it makes go on the second line.
            value = " · ".join(x for x in (plural(na, "artifact") if na else "",
                                           plural(nb, "recipe") if nb else "") if x)
            if not value:
                value = plural(nf, "family", "families") if nf else "nothing linked yet"
            sub = ('<span class="wp-trow-s">%s</span>'
                   % esc("Maker of %s in this wiki." % plural(nf, "model family", "model families"))) \
                if nf else ""
            role = sentences(p.get("role") or p.get("note") or "", 1, 110)
            rows.append(row_block('<a href="/publishers/%s/">%s</a>' % (esc(pid, quote=True),
                                                                        esc(p.get("name") or pid)),
                                  role or (p.get("kind") or "publisher").replace("-", " "),
                                  "derived", value, sub))
        secs.append('<section class="wp-sec" id="kind-%s"><h2>%s</h2>'
                    '<p class="wp-note">%s</p>%s</section>'
                    % (slug(k), esc(PUB_KIND_WORDS.get(k, k)), plural(len(ids), "entry", "entries"),
                       "".join(rows)))

    rows_ib = [("Publishers", str(len(pubs))), ("Kinds", str(len(kinds))),
               ("Artifacts published", str(sum(art.values()))),
               ("Recipes maintained", str(sum(built.values()))),
               ("Generated", date_word(data["generated"]))]
    see = [("Builds & people", "/builds/"), ("All recipes", "/recipes/"), ("Models", "/models/")]
    hist = history_block([("Generated", date_word(data["generated"])),
                             ("Publishers", str(len(pubs)))])
    suggest = suggest_block("directory/data/publishers.json", "The attribution registry")
    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/builds/">Builds &amp; people</a>'
               '<a class="wp-btn ghost" href="/recipes/">All recipes</a>'
               '<a class="wp-btn ghost" href="/models/">Models</a></div>')
    return page("index", "publishers-index", "publishers", "People & publishers",
                   "People & publishers", len(src.items), False, "", esc(lead), nums, "", [], [],
                   note + "".join(secs), actions, sources_html(src), hist, suggest,
                   infobox("People & publishers", rows_ib, see))


# --------------------------------------------------------- techniques index

def techniques_index_page(data: dict) -> str:
    src = Sources()
    n_rec = src.add(REPO_BLOB + "/techniques",
                    "The technique records (mechanism, constraints, tradeoffs, canonical sources)",
                    "derived", "generated %s" % date_word(data["generated"]))
    techs = data["techniques"]
    ids = sorted(techs, key=lambda t: locale_key(techs[t].get("name") or t))
    n_cons = sum(len(techs[t].get("constraints") or []) for t in ids)
    n_trade = sum(len(techs[t].get("tradeoffs") or []) for t in ids)
    n_srcs = sum(len(techs[t].get("canonical_sources") or []) for t in ids)

    nums = [key_number(str(len(ids)), "techniques on record", "derived", n_rec),
            key_number(str(n_cons), "constraints on record", "derived", n_rec),
            key_number(str(n_srcs), "canonical sources", "derived", n_rec)]

    lead = ("%d techniques explained: the canonical identity of each concept the recipes name."
            % len(ids))

    rows = []
    for tid in ids:
        t = techs[tid]
        cons, trades = len(t.get("constraints") or []), len(t.get("tradeoffs") or [])
        sub = sentences(t.get("canonical_description") or t.get("mechanism") or "", 1, 200)
        sub_html = ('<span class="wp-trow-s">%s</span>' % esc(sub)) if sub else ""
        rows.append(row_block('<a href="/techniques/%s/">%s</a>' % (esc(tid, quote=True),
                                                                   esc(t.get("name") or tid)),
                              (t.get("category") or "category not recorded").replace("_", " "),
                              "derived",
                              "%d constraints · %d tradeoffs" % (cons, trades), sub_html))
    sec = ('<section class="wp-sec" id="techniques"><h2>Every technique</h2>'
           '<p class="wp-note">Sorted by name. Each page carries the recorded mechanism, its '
           'constraints, its tradeoffs and its canonical sources.</p>%s</section>' % "".join(rows))

    rows_ib = [("Techniques", str(len(ids))), ("Constraints", str(n_cons)),
               ("Tradeoffs", str(n_trade)), ("Canonical sources", str(n_srcs)),
               ("Generated", date_word(data["generated"]))]
    see = [("Methodology", "/methodology/"), ("All recipes", "/recipes/"),
           ("The local AI wiki", "/")]
    hist = history_block([("Generated", date_word(data["generated"])),
                             ("Techniques", str(len(ids)))])
    suggest = suggest_block("directory/data/techniques", "The technique records")
    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/methodology/">Methodology</a>'
               '<a class="wp-btn ghost" href="/recipes/">All recipes</a>'
               '<a class="wp-btn ghost" href="/">The local AI wiki</a></div>')
    return page("index", "techniques-index", "techniques", "Techniques", "Techniques",
                   len(src.items), False, "", esc(lead), nums, "", [], [],
                   sec, actions, sources_html(src), hist, suggest,
                   infobox("Techniques", rows_ib, see))


# -------------------------------------------------------------- methodology

def scope_extra(data: dict) -> str:
    seen, extra = set(), []
    for mid in data["model_order"]:
        g = str(data["models"][mid].get("generation") or "")
        if not g or g[0].isdigit() or g in SCOPE_KNOWN or g in seen:
            continue
        seen.add(g)
        extra.append(gen_label(data, g))
    if not extra:
        return ""
    return (" Lines added since from the Local Hosting Radar, untested until measured: %s."
            % ", ".join(extra))


def methodology_page(data: dict) -> str:
    """app.js viewMethodology(), word for word, in the wiki page shell. The
    counts are the ones that view computed from the same records."""
    src = Sources()
    n_rec = src.add(REPO_BLOB + "/setups",
                    "The directory's own records, counted at build time", "derived",
                    "generated %s" % date_word(data["generated"]))
    setups, models = data["setups"], data["models"]
    tiers = {"box": 0, "forum": 0, "vendor": 0, "none": 0}
    for s in setups:
        tiers[s.get("provenance_tier") or "none"] += 1
    no_speed = sum(1 for s in setups if not speeds(s))
    no_cmd = sum(1 for s in setups if not (s.get("run") or {}).get("command"))
    kv_known = sum(1 for m in models.values() if m.get("kv_bytes_per_token") is not None)

    nums = [key_number(str(len(setups)), "runnable recipes", "derived", n_rec),
            key_number(str(tiers["box"]), "measured on our own machine", "derived", n_rec),
            key_number(str(tiers["none"]), "with no measurement", "derived", n_rec)]

    def sec(h, body):
        return '<section class="wp-sec"><h2>%s</h2>%s</section>' % (esc(h), body)

    def p(text):
        return "<p>%s</p>" % esc(text)

    lead = ("This directory would rather show a slow number with its source than a fast number "
            "without one. Everything below states where a value comes from, and what it does not "
            "mean.")

    tiers_sec = sec("Evidence tiers, never blended",
                    '<dl class="wp-dl">'
                    + "<dt>box</dt><dd>%s</dd>" % esc(
                        "Measured on the owner's own hardware, with a date, a sample count and a "
                        "stated method. %d recipes." % tiers["box"])
                    + "<dt>forum</dt><dd>%s</dd>" % esc(
                        "Reported by a community builder, with a resolving source URL. %d recipes."
                        % tiers["forum"])
                    + "<dt>vendor</dt><dd>%s</dd>" % esc(
                        "Claimed by the publisher of the artifact. %d recipes." % tiers["vendor"])
                    + "<dt>no measurement</dt><dd>%s</dd>" % esc(
                        "A sourced runnable lane that nobody has measured. %d recipes — nearly "
                        "half the directory, and it is shown as such rather than hidden."
                        % tiers["none"])
                    + "</dl>"
                    + p("A number with no source is deleted, never downgraded and never kept. "
                        "Tiers are never averaged or mixed inside one figure."))

    defs = [("Recipe confidence", "can I install this?",
             ["Clean-install tested", "Complete community recipe", "Incomplete recipe"]),
            ("Compatibility confidence", "will it run on my hardware?",
             ["Exact-device evidence", "Similar-device evidence", "Estimated", "Unknown",
              "Unsupported"]),
            ("Performance confidence", "is the number real?",
             ["Controlled repeated measurement", "Repeated community measurement",
              "Single community report", "Vendor claim", "Unknown"]),
            ("Capability confidence", "does this recipe actually do vision or tools?",
             ["Tested through this recipe", "Runtime-declared", "Model-declared", "Partial",
              "Unsupported", "Unknown"])]
    conf_sec = sec("Four confidence dimensions",
                   p("One badge cannot answer four different questions. A recipe may have strong "
                     "installation evidence and no performance evidence at all; the strip shows "
                     "that shape instead of averaging it away. The order is always recipe, "
                     "compatibility, performance, capability.")
                   + "".join("<h3>%s <span class=\"wp-note\">— %s</span></h3><p>%s</p>"
                             % (esc(d[0]), esc(d[1]), esc(" · ".join(d[2]))) for d in defs)
                   + p("An owner-measured figure from a single boot lands at “repeated community "
                       "measurement”, not at the top level — the records' own caveats call those "
                       "runs indicative rather than a guarantee, and the interface agrees with the "
                       "caveat rather than with the tier label."))

    decode_sec = sec("How the headline decode figure is chosen",
                     p("Single-stream metrics only, in the order chat, code, essay, per-stream, "
                       "preferring a non-peak statistic where both exist. Aggregate throughput is "
                       "never promoted into that slot: it is a different quantity, and on this "
                       "dataset it runs up to 17× the single-stream figure for the same recipe.")
                     + p("Where a recipe records both, the expanded row shows them together — "
                         "total across N streams, and what each stream actually gets at that load. "
                         "No number is ever rendered without its metric, its concurrency condition "
                         "and its provenance."))

    quality_sec = sec("No quality leaderboard",
                      p("Quality canaries come from different harnesses with different prompts and "
                        "scoring. Ranking across them would be false precision, so they are "
                        "recorded per recipe and never aggregated into a score. No recipe is "
                        "labelled best for coding, or best for anything.")
                      + p("Sorting by decode speed is a discovery aid and carries a disclosure that "
                          "cannot be dismissed. Model capability belongs to the model family, "
                          "runtime support belongs to the recipe, and task quality needs comparable "
                          "benchmark evidence — the three are never conflated."))

    derived_sec = sec("Derived values",
                      p("Three things on this site are computed rather than recorded, and are "
                        "labelled as derived wherever they appear.")
                      + "<h3>Setup complexity</h3>"
                      + p("Engine base — ollama 1, lm-studio 1, llama.cpp 2, mlx-lm 2, vLLM 3, "
                          "SGLang 3, custom fork 4 — plus 1 if the recipe needs an engine fork, "
                          "plus 1 if it has more than four steps, plus 1 if it needs a draft model. "
                          "1–2 is “one command”, 3–4 “moderate setup”, 5 and above "
                          "“involved build”.")
                      + "<h3>Readiness</h3>"
                      + p("A copyable command makes a recipe runnable; two or more ordered steps "
                          "make it a recipe; anything less is a lead. %d of %d recipes carry no "
                          "single copyable command." % (no_cmd, len(setups)))
                      + "<h3>Operating system</h3>"
                      + p("Implied from the tested hardware class's architecture string, because "
                          "the dataset has no OS field. It is labelled implied everywhere it "
                          "appears."))

    anchor_sec = sec("Reading-speed anchor",
                     p("Roughly 5 tok/s is comfortable adult reading speed, assuming about 250 "
                       "words per minute and about 0.75 words per token. The constant is stated "
                       "here so the multiplier is auditable rather than folded silently into a "
                       "claim."))

    coverage = [("Runnable recipes", len(setups)), ("Model families", len(models)),
                ("Hardware classes", len(data["hardware"])), ("Engines", len(data["engines"])),
                ("Publishers and builders", len(data["publishers"])),
                ("With a speed measurement", len(setups) - no_speed)]
    coverage_sec = sec("Coverage",
                       '<dl class="wp-dl">%s</dl>'
                       % "".join("<dt>%s</dt><dd>%d</dd>" % (esc(k), v) for k, v in coverage))

    missing = [
        "Bytes per token of KV cache on %d of %d model families. Without it, a KV-cache allowance "
        "cannot be computed, and it is never estimated from parameter count."
        % (len(models) - kv_known, len(models)),
        "Engine version — recorded for pilots where sourced, and absent for legacy records; "
        "missing versions remain visible as “not recorded”.",
        "Operating system as a recorded fact, rather than implied from hardware.",
        "Structured known failures — recorded for pilots and absent for legacy records; legacy "
        "failure information may remain only in caveat prose, so missing structured records "
        "remain visible.",
        "Clean-install verification, so the strongest level of recipe confidence is currently "
        "unreachable by any entry.",
        "Reddit-sourced numbers. The collection environment is hard-blocked by the platform, so "
        "no Reddit-sourced figure is recorded anywhere rather than being recorded unverified.",
    ]
    missing_sec = sec("What this dataset does not record",
                      "<ul>%s</ul>" % "".join("<li>%s</li>" % esc(x) for x in missing))

    scope_sec = sec("Scope",
                    p("The directory now covers seven model lines: Qwen (the 3.0, 3.5, 3.6 and 3.8 "
                      "text, vision and omni branches), Gemma 4 (Google DeepMind, "
                      "E2B/E4B/12B/26B-A4B/31B), Liquid LFM2.5 (24B-A2B), NVIDIA Nemotron 3.5 "
                      "(Bolt 74B-A9B, Super VL 120B-A12B), OpenAI gpt-oss (20b, 120b), Recursive "
                      "Flint (40B-A2.5B) and Aleph Alpha Kolibri (78B-A3.46B). Deliberately "
                      "excluded: cluster-scale models with no single-box lane, sub-2B edge models "
                      "below the smallest hardware class recorded here, and the embedding, "
                      "reranker, ASR and TTS families, which are not text-generation serving.")
                    + scope_extra(data))

    note = ('<p class="wp-note">Every count on this page is computed from the directory’s own '
            'records at build time%s.</p>' % ref(n_rec))

    rows_ib = [("Recipes", str(len(setups))), ("Model families", str(len(models))),
               ("Hardware classes", str(len(data["hardware"]))), ("Engines", str(len(data["engines"]))),
               ("Publishers and builders", str(len(data["publishers"]))),
               ("Generated", date_word(data["generated"]))]
    see = [("All recipes", "/recipes/"), ("Contribute", "/contribute/"), ("Techniques", "/techniques/")]
    hist = history_block([("Generated", date_word(data["generated"])),
                             ("Recipes", str(len(setups))),
                             ("Owner-measured", str(tiers["box"]))])
    suggest = suggest_block("directory/data", "The records behind these numbers")
    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/recipes/">All recipes</a>'
               '<a class="wp-btn ghost" href="/contribute/">Contribute</a>'
               '<a class="wp-btn ghost" href="/techniques/">Techniques</a></div>')
    return page("index", "methodology", "wiki", "Methodology", "Methodology", len(src.items),
                   False, "", esc(lead), nums, "", [], [],
                   note + tiers_sec + conf_sec + decode_sec + quality_sec + derived_sec
                   + anchor_sec + coverage_sec + missing_sec + scope_sec,
                   actions, sources_html(src), hist, suggest,
                   infobox("Methodology", rows_ib, see))


# --------------------------------------------------------------- contribute

def contribute_page(data: dict) -> str:
    """app.js viewContribute(), word for word, in the wiki page shell."""
    src = Sources()
    n_rec = src.add(REPO_BLOB + "/setups",
                    "The directory's own records, counted at build time", "derived",
                    "generated %s" % date_word(data["generated"]))
    src.add(REPO_ROOT, "The repository, the schema and the agent brief", "docs",
            "checked %s" % date_word(data["generated"]))
    c = data["counts"]

    nums = [key_number(str(c["setups"]), "recipes on record", "derived", n_rec),
            key_number(str(c["models"]), "model families", "derived", n_rec),
            key_number(str(c["measured"]), "measured on our own machine", "derived", n_rec)]

    def sec(h, body):
        return '<section class="wp-sec"><h2>%s</h2>%s</section>' % (esc(h), body)

    def p(text):
        return "<p>%s</p>" % esc(text)

    lead = ("The unit of an entry is one runnable setup: one checkpoint, one engine configuration, "
            "one hardware class. A model with eight checkpoints across three engines is "
            "twenty-four entries, not one row — because that is the thing that actually gets run "
            "and actually gets measured.")

    needs = ["A checkpoint with a resolving URL, its publisher, its quantization and its format.",
             "An engine, its configuration string, and whether it needs a fork of that engine.",
             "The hardware class it was run on.",
             "A resident memory requirement, and a disk figure where you know it.",
             "Run instructions: a copyable command, or ordered steps marked as commands or as "
             "prose actions. Prose is never dressed up as a command.",
             "At least one source URL that resolves."]
    body = (sec("What an entry needs", "<ul>%s</ul>" % "".join("<li>%s</li>" % esc(x) for x in needs))
            + sec("What a measurement needs",
                  p("A metric from the enum, a value and unit, and a provenance tier. "
                    "Owner-measured figures need a date, a sample count and a method. Community "
                    "and vendor figures need a source URL. Record concurrency when the source "
                    "states it, and never derive it from request counts, prompt counts or config "
                    "names. Say which statistic it is — mean, median or peak — when the source "
                    "distinguishes them.")
                  + p("A number with no source is deleted. That is the rule, and the fix is never "
                      "to downgrade the rule."))
            + sec("Negative results are wanted",
                  p("A slow figure with a method, a quantization that turned out worse than its "
                    "label suggests, a speculative-decoding path that silently corrupts output — "
                    "these are among the most valuable rows here. They stay in the dataset, they "
                    "stay visible in the interface, and they are promoted rather than buried."))
            + sec("The gate",
                  p("Every change runs directory/check.sh, which validates the data, re-fetches "
                    "every cited URL, rebuilds the site and exercises the real interface in a "
                    "headless browser at several widths. Every stage must pass before anything is "
                    "published. The generated page is never edited by hand.")
                  + '<p><a href="%s" target="_blank" rel="noopener">%s</a></p>'
                  % (esc(REPO_ROOT, quote=True),
                     esc("The repository, the schema and the agent brief"))))

    rows_ib = [("Recipes", str(c["setups"])), ("Model families", str(c["models"])),
               ("Machines", str(c["hardware"])), ("Builds", str(c["builds"])),
               ("Publishers", str(c["publishers"])), ("Generated", date_word(data["generated"]))]
    see = [("Methodology", "/methodology/"), ("All recipes", "/recipes/"), ("Models", "/models/")]
    hist = history_block([("Generated", date_word(data["generated"])),
                             ("Recipes", str(c["setups"]))])
    suggest = suggest_block("directory/data/setups", "A recipe record")
    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/methodology/">Methodology</a>'
               '<a class="wp-btn ghost" href="/recipes/">All recipes</a></div>')
    return page("index", "contribute", "wiki", "Contribute", "Contribute a recipe",
                   len(src.items), False, "", esc(lead), nums, "", [], [],
                   body, actions, sources_html(src), hist, suggest,
                   infobox("Contribute", rows_ib, see))


# --------------------------------------------------- the three tool pages
# /compare/, /hardware/check/ and /battle/ used to be drawn by app.js on the
# old stylesheet, with nothing but a bare #agent-brief in the HTML. Each now
# ships a wiki-look frame built here: the crumb, the h1, the intro, the help
# text and a no-JS list that is useful on its own.
#
# The two interactive pages keep their widget: app.js renders it into the
# frame's #wiki-mount (route() -> viewCompare() / viewHardware(), via
# mountWidget()), and a scoped block in wiki.css re-points the widget's old
# tokens at the wiki palette. /battle/ has no interaction at all -- it was a
# pure render of D.battle -- so its whole body is built here, exactly as part
# A did for /methodology/ and /contribute/.
#
# Nothing here is typed: every count comes from directory/data, and every
# battle figure is the lab results' own, with the run file it came from
# linked next to it.

BATTLE_RAW = ("https://github.com/shuenrui/localhost/blob/main/directory/"
              "lab-results/battle-2026-11/runs/")


def tool_frame(kind, ident, section, here, title, lead, help_html, mount_html, fallback_html):
    """A wiki page with no infobox and no tabs: the frame of a tool page.
    #wiki-mount is where app.js draws the widget; #wiki-fallback is what a
    reader without JavaScript gets instead (wiki.css hides it once .js is on,
    so the two never show at once)."""
    return (
        '<div class="wp" id="wiki-page" data-wiki="%s" data-id="%s" data-stub="0">'
        "%s"
        '<header class="wp-head"><h1>%s</h1></header>'
        '<div class="wp-tool">'
        '<p class="wp-lead">%s</p>'
        "%s%s%s"
        "</div></div>"
        % (kind, esc(ident, quote=True),
           crumb(section, here, "/" if section == "wiki" else "/%s/" % section),
           esc(title), lead, help_html, mount_html, fallback_html))


def compare_page(data: dict) -> str:
    """The frame of /compare/. The side-by-side table itself stays the app's
    (app.js viewCompare()); the no-JS list is the same ranking its empty state
    used to compute -- the families with the most recipes to weigh up."""
    setups, models = data["setups"], data["models"]
    counts: dict = {}
    for s in setups:
        counts[s.get("model")] = counts.get(s.get("model"), 0) + 1
    # app.js: sort by recipe count, descending, stable -- take the first four.
    top = sorted(data["model_order"], key=lambda mid: -counts.get(mid, 0))[:4]
    rows = "".join(
        row_block('<a href="/models/%s/">%s</a>' % (esc(mid, quote=True),
                                                    esc(models[mid].get("name") or mid)),
                  "the family page lists every recipe, with its measurements and sources",
                  "derived", plural(counts.get(mid, 0), "recipe"))
        for mid in top)

    lead = ("Put two to four recipes side by side. Every axis on which their measurements are "
            "not comparable is named. No winner is declared.")
    help_html = (
        '<section class="wp-sec" id="how"><h2>How to pick what to compare</h2>'
        "<p>Tick the compare box on any recipe row — in <a href=\"/recipes/\">All recipes</a>, on "
        "a model-family page, on a recipe page, or in a result of "
        "<a href=\"/hardware/check/\">Check my hardware</a> — and a selection rail appears at the "
        "bottom of the screen. Two to four recipes can be held at once, and the rail’s Compare "
        "button opens this page with them. A selection also travels as a link: "
        "<code>/compare/?sel=&lt;recipe id&gt;,&lt;recipe id&gt;</code>.</p>"
        "<p>Comparable rows get a quiet reading tint; no row is ranked and no overall winner is "
        "declared. The banner above the table names every axis on which the measurements do not "
        "line up — engine, hardware class, metric, statistic, concurrency, provenance or method — "
        "and each flagged row says so.</p></section>")
    fallback = (
        '<section class="wp-sec" id="wiki-fallback"><h2>Good places to start</h2>'
        '<p class="wp-note">Without JavaScript the side-by-side table cannot be drawn. These are '
        "the families with the most alternatives to weigh up; every family page lists its recipes, "
        "and every recipe page carries its own measurements and sources.</p>"
        + rows +
        '<div class="wp-actions"><a class="wp-btn" href="/recipes/">All recipes</a>'
        '<a class="wp-btn ghost" href="/hardware/check/">Check my hardware</a></div></section>')
    return tool_frame("index", "compare", "recipes", "Compare", "Read the differences",
                      esc(lead), help_html, '<div id="wiki-mount" class="wp-mount"></div>',
                      fallback)


def hardware_check_page(data: dict) -> str:
    """The frame of /hardware/check/. The checker itself stays the app's
    (app.js viewHardware()); the no-JS list is every recorded machine with the
    number of recipes recorded on it, each linking to its own page."""
    hw = data["hardware"]
    per_hw: dict = {}
    for s in data["setups"]:
        for hid, _n in hw_refs(s):
            per_hw[hid] = per_hw.get(hid, 0) + 1
    rows = []
    for hid in sorted(hw, key=lambda k: (hw[k].get("name") or k).lower()):
        h = hw[hid]
        bits = [gb(h["memory_gb"]) if h.get("memory_gb") is not None else "memory not recorded",
                h.get("arch") or "architecture not recorded"]
        rows.append(row_block(
            '<a href="/hardware/%s/">%s</a>' % (esc(hid, quote=True), esc(h.get("name") or hid)),
            " · ".join(bits), "derived", plural(per_hw.get(hid, 0), "recipe")))

    lead = ("Check the directory against one machine. Nothing here narrows the Directory, and no "
            "unconditional “fits” verdict is ever shown.")
    groups = [
        ("Verified on this exact machine",
         "A measurement on this record was taken on the device this profile names."),
        ("Verified on similar hardware",
         "Recorded on a hardware class you belong to, not on your exact device."),
        ("Estimated to fit",
         "No evidence on this hardware. The recipe’s own recorded requirement fits your memory."),
        ("Uncertain",
         "Something the calculation needs is not recorded, or the engine path is not recorded on "
         "your architecture."),
        ("Will not fit as recorded",
         "The recorded resident requirement exceeds what is available. Often the most useful "
         "group: it says what a bigger machine buys you."),
    ]
    help_html = (
        '<section class="wp-sec" id="how"><h2>How to read the result</h2>'
        "<p>Describe your machine — pick one of the recorded device classes, or type your own — and "
        "every recorded recipe is sorted into five groups. The groups keep measured evidence, memory "
        "arithmetic and uncertainty apart, so a recipe is never given a bare “fits”.</p>"
        '<dl class="wp-dl">%s</dl>'
        "<p>Whatever you enter stays in this browser: the page reads one cached data file and makes "
        "no other network request, and profiles are stored in this browser only. Detection reads just "
        "what the browser exposes — the user agent, the core count, device memory, the WebGPU adapter "
        "description and the WebGL renderer string.</p></section>"
        % "".join("<dt>%s</dt><dd>%s</dd>" % (esc(k), esc(v)) for k, v in groups))
    fallback = (
        '<section class="wp-sec" id="wiki-fallback"><h2>Every recorded machine</h2>'
        '<p class="wp-note">Without JavaScript the checker cannot run. Each machine page lists the '
        "recipes recorded on it, with their measurements and sources, and the "
        '<a href="/hardware/">machines map</a> shows which engines they run.</p>'
        + "".join(rows) +
        '<div class="wp-actions"><a class="wp-btn" href="/hardware/">Machines map</a>'
        '<a class="wp-btn ghost" href="/recipes/">All recipes</a></div></section>')
    return tool_frame("index", "hardware-check", "hardware", "Check my hardware",
                      "Check against my machine", esc(lead), help_html,
                      '<div id="wiki-mount" class="wp-mount"></div>', fallback)


def battle_page(data: dict) -> str:
    """app.js viewBattle(), word for word, in the wiki page shell. The view had
    no interaction at all -- it rendered D.battle -- so the whole body is built
    here and app.js only enhances the page (route() -> enhanceWikiPage()).
    Every figure is the lab results' own; each row links the run files it came
    from."""
    b = data.get("battle") or {}
    tiers = b.get("tiers") or []
    items = b.get("items") or []
    names = b.get("item_names") or {}
    p = (b.get("prompts") or [{}])[0]
    max_score = b.get("max_score")
    max_tok = max([float(t.get("tok_s_mean") or 0) for t in tiers] or [1]) or 1

    def f(x, d):
        """app.js: null -> an em dash, otherwise a fixed-decimal number."""
        return "\u2014" if x is None else ("%." + str(d) + "f") % float(x)

    lead = ("%d setups · %s runs · question set %s · scored by fixed rules, no AI judge · max %s"
            % (len(tiers), b.get("n_files"), p.get("version") or "", max_score))

    notes_sec = ('<section class="wp-sec" id="notes"><h2>What this is</h2>'
                 '<ul class="wp-list">%s</ul></section>'
                 % "".join("<li>%s</li>" % esc(n) for n in (b.get("notes") or [])))

    rows = []
    for i, t in enumerate(tiers):
        reps = " / ".join(f(x, 2) for x in (t.get("score_reps") or []))
        rng = ""
        if (t.get("reps") or 0) > 1 and t.get("tok_s_min") is not None:
            rng = " (%s\u2013%s)" % (f(t.get("tok_s_min"), 1), f(t.get("tok_s_max"), 1))
        cells = []
        for k in items:
            v = (t.get("items") or {}).get(k)
            mark = ("\u2713" if v is not None and v >= 0.999
                    else "\u2717" if v is not None and v <= 0.001 else f(v, 2))
            cells.append('<span title="%s">%s %s</span>'
                         % (esc("%s \u2014 %s: %s" % (k, names.get(k, ""), f(v, 2)), quote=True),
                            esc(k), esc(mark)))
        price = ("\u2014" if t.get("price_usd") is None
                 else "US$" + format(float(t["price_usd"]), ",.0f"))
        rows.append(
            '<tr><th scope="row">%d. %s<span class="wp-sub">%s%s</span></th>'
            '<td><b>%s</b> / %s%s</td>'
            "<td><b>%s</b> tok/s%s<span class=\"wp-bar\"><i style=\"width:%.1f%%\"></i></span></td>"
            "<td>%s</td><td>%s</td><td>%s</td></tr>"
            % (i + 1, esc(t.get("model") or ""),
               esc(t.get("hardware") or ""),
               (" · " + esc(t["note"])) if t.get("note") else "",
               f(t.get("score_mean"), 2), esc(str(max_score)),
               ('<span class="wp-mono">%s</span>' % esc(reps)) if reps else "",
               f(t.get("tok_s_mean"), 1), esc(rng),
               100 * float(t.get("tok_s_mean") or 0) / max_tok,
               esc(str(t.get("reps"))), " · ".join(cells), esc(price)))
    results_sec = (
        '<section class="wp-sec" id="results"><h2>Results</h2>'
        '<div class="wp-tablewrap"><table class="wp-table">'
        "<caption>Battle results</caption>"
        "<thead><tr><th>Model · box</th><th>Score</th><th>Speed (decode)</th><th>Runs</th>"
        "<th>Per question</th><th>Box price</th></tr></thead>"
        "<tbody>%s</tbody></table></div>"
        '<p class="wp-note">The fastest row sets the length of the speed bar; the bar is a '
        "reading aid, not a ranking. Scores and speeds are never fed into the recipes.</p>"
        "</section>" % "".join(rows))

    questions_sec = ('<section class="wp-sec" id="questions"><h2>Questions</h2>'
                     '<dl class="wp-dl">%s</dl></section>'
                     % "".join("<dt>%s</dt><dd>%s</dd>" % (esc(k), esc(names.get(k) or ""))
                               for k in items))

    prov = ['<p>Question set sha256 <code>%s</code>. Same %d questions, temperature 0, fixed seed, '
            "for every setup. Score = mean of runs. Speed = mean server-side decode tokens/s "
            "across runs.</p>" % (esc(p.get("sha256") or ""), len(items))]
    for t in tiers:
        files = "".join(
            '<a href="%s%s" rel="noopener">%s</a> <span class="wp-mono">sha256 %s…</span><br>'
            % (BATTLE_RAW, urllib.parse.quote(str(x.get("file") or ""), safe=""),
               esc(x.get("file") or ""), esc(str(x.get("sha256"))[:16]))
            for x in (t.get("files") or []))
        prov.append('<p><b>%s</b> — %s<br>%s</p>'
                    % (esc(t.get("model") or ""), esc(t.get("engine") or ""), files))
    prov.append('<p><a href="%s" rel="noopener">All run files, the frozen questions and the scorer</a></p>'
                % BATTLE_RAW.rsplit("runs/", 1)[0])
    prov_sec = ('<section class="wp-sec" id="sources"><h2>Where every number comes from</h2>%s</section>'
                % "".join(prov))

    actions = ('<div class="wp-actions">'
               '<a class="wp-btn" href="/methodology/">Methodology</a>'
               '<a class="wp-btn ghost" href="/recipes/">All recipes</a></div>')
    return tool_frame("index", "battle", "wiki", "Model battle results",
                      b.get("title") or "Model battle results", esc(lead),
                      notes_sec + results_sec + questions_sec + prov_sec + actions, "", "")
