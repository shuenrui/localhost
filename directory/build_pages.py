#!/usr/bin/env python3
"""Generate directory/site_pages/ — the multi-page static build (SR-628).

Called from build.py after the single-file build. Same data, same app;
the differences are structural:

  * one folder per route with index.html + index.json (agent-readable),
  * shared assets under /assets/ (css, js, the vendored QR lib, OFL woff2
    fonts) referenced by path instead of inlined per page,
  * per-page data slices instead of the whole dataset blob; the views that
    scan everything (models index, recipe directory, fit tool, compare,
    methodology) load ONE cached /assets/data.json instead of embedding it
    (SR-629), so each HTML page stays small,
  * a real <title>, <meta name="description">, <link rel="canonical"> and a
    static h1 per page, so the page reads without JavaScript,
  * data-mp="1" on <html> switches app.js to path routing and turns old #/
    links (bookmarks, the DevCon QR code) into redirects to their real path,
  * 404.html.

The single-file site/index.html is produced by build.py itself and is not
touched by this module. The catalogue bodies keep today's look; the front
page and the masthead carry the approved wiki palette (SR-629 part 1).

Page inventory comes from the app.js router (route() / currentView()):
  /                     home — the folder-tree table of contents (tools/build_tree.py)
  /models/              models-home (the old #/ view; single-file keeps it at #/)
  /recipes/             directory
  /recipes/<id>/        recipe
  /models/<id>/         model family
  /hardware/            hardware — the machines -> engines map (SR-629 part 2c)
  /hardware/check/      hardware-check (the fit tool; loads /assets/data.json)
  /hardware/<id>/       machine (one recorded hardware class)
  /start/               start — the scroll explainer landing page (SR-629 part 2c)
  /builds/              builds & people — skyline + roster (SR-629 part 2c)
  /builds/<id>/         build
  /techniques/          techniques index (SR-629 part 1)
  /techniques/<id>/     technique
  /publishers/          people & publishers index (SR-629 part 1)
  /publishers/<id>/     publisher
  /compare/             compare
  /methodology/         methodology
  /contribute/          contribute
  /battle/              battle (only when lab results are in the build)
  /wiki/                redirect to / (retired ladder; articles: /wiki/<id>/)
  /404.html             not found
"""

from __future__ import annotations

import html
import json
import os
import shutil

from tools import build_tree
from tools import wiki_entity
from tools import wiki_index
from tools import wiki_landing

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "site_src")
SITE_ORIGIN = "https://local.innstance.app"

esc = html.escape


def read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def font_faces_paths(only=None) -> str:
    """Same faces as build.font_faces(), but referenced by path: the woff2
    files are emitted once under /assets/fonts/ and shared by every page.
    only=<families> keeps just those faces (the wiki pages ship Inter and the
    mono face only, so a serif face is not even declared there and the browser
    has nothing to preload)."""
    manifest = json.loads(read(os.path.join(SRC, "fonts", "manifest.json")))
    rules = []
    for face in manifest["faces"]:
        if only is not None and face["family"] not in only:
            continue
        rules.append(
            "@font-face{font-family:'%s';font-style:%s;font-weight:%s;"
            "font-display:swap;src:url(/assets/fonts/%s) format('woff2')}"
            % (face["family"], face["style"], face["weight"], face["file"])
        )
    return "\n".join(rules) + "\n"


# The faces a wiki page may declare: Inter (the page type) and IBM Plex Mono
# (the masthead route line and the command block). Cormorant Garamond, Lora and
# Alegreya Sans belong to the old System Sheet look and are not shipped there.
WIKI_FONT_FAMILIES = {"Inter", "IBM Plex Mono"}


def clip(text: str, n: int = 155) -> str:
    """Meta-description helper: one line, cut on a word boundary."""
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0]
    return cut + "…"


# ---------------------------------------------------------------- data slices

def base_blob(data: dict) -> dict:
    """The shape app.js expects, emptied. Counts stay global: they describe
    the directory, not the slice, and are derived from the same data."""
    return {
        "battle": None,
        "modelscope": None,
        "generated": data["generated"],
        "publishers": {},
        "models": {},
        "model_order": data["model_order"],
        "hardware": {},
        "engines": {},
        "techniques": {},
        "builds": {},
        "setups": [],
        "counts": data["counts"],
    }


def full_blob(data: dict) -> dict:
    """Whole dataset for the views that scan everything: models-home, the
    recipe directory, the fit tool, compare (its empty state ranks every
    family by recipe count) and methodology (its coverage stats)."""
    b = base_blob(data)
    b.update({
        "publishers": data["publishers"],
        "models": data["models"],
        "hardware": data["hardware"],
        "engines": data["engines"],
        "setups": data["setups"],
        "modelscope": data["modelscope"],
    })
    return b


def ms_slice(data: dict, checkpoints: set) -> dict | None:
    ms = data.get("modelscope")
    if not ms:
        return None
    repos = {k: v for k, v in (ms.get("repos") or {}).items() if k in checkpoints}
    return {"checked": ms.get("checked", ""), "repos": repos}


def setup_refs(setups: list, data: dict):
    """Every record the given setups render against: their model (plus the
    based_on chain, which modelDetails links), engine, hardware classes,
    publisher/builder, and the ModelScope entries for their checkpoints."""
    models, engines, hardware, publishers = {}, {}, {}, {}
    checkpoints = set()
    for s in setups:
        mid = s.get("model")
        if mid in data["models"]:
            models[mid] = data["models"][mid]
            seen = {mid}
            cur = data["models"][mid]
            while True:
                bid = (cur.get("based_on") or {}).get("model")
                if not bid or bid in seen or bid not in data["models"]:
                    break
                seen.add(bid)
                models[bid] = data["models"][bid]
                cur = models[bid]
        eid = (s.get("engine") or {}).get("id")
        if eid in data["engines"]:
            engines[eid] = data["engines"][eid]
        for h in s.get("hardware") or []:
            hid = h if isinstance(h, str) else (h or {}).get("id")
            if hid in data["hardware"]:
                hardware[hid] = data["hardware"][hid]
        for pid in [(s.get("variation") or {}).get("publisher"), s.get("builder")]:
            if pid and pid in data["publishers"]:
                publishers[pid] = data["publishers"][pid]
        cp = (s.get("variation") or {}).get("checkpoint")
        if cp:
            checkpoints.add(cp)
    return models, engines, hardware, publishers, checkpoints


def slice_blob(setups: list, data: dict, extra_models=(), extra_hw=(), extra_pub=()) -> dict:
    b = base_blob(data)
    ms_, es, hs, ps, cps = setup_refs(setups, data)
    for mid in extra_models:
        if mid in data["models"]:
            ms_[mid] = data["models"][mid]
    for hid in extra_hw:
        if hid in data["hardware"]:
            hs[hid] = data["hardware"][hid]
    for pid in extra_pub:
        if pid in data["publishers"]:
            ps[pid] = data["publishers"][pid]
    b["setups"] = setups
    b["models"], b["engines"], b["hardware"], b["publishers"] = ms_, es, hs, ps
    b["modelscope"] = ms_slice(data, cps)
    return b


# ---------------------------------------------------------------- page specs

def page_specs(data: dict) -> list:
    specs = []

    def add(path, route, h1, doc_title, desc, blob, ident=None, fallback_links=(), data_src=None,
            fallback=None, body=None, html_blob=None, landing=False):
        url_path = "/" + (path + "/" if path else "")
        specs.append({
            "path": path,
            "url_path": url_path,
            "route": route,
            "id": ident,
            "h1": h1,
            "doc_title": doc_title + " · localhost",
            "desc": desc,
            "canonical": SITE_ORIGIN + url_path,
            "blob": blob,
            "fallback_links": list(fallback_links),
            # SR-629: views that scan the whole dataset load it from ONE
            # cached shared file instead of embedding 1.4 MB per page.
            "data_src": data_src,
            # Optional full no-JS body (section indexes list every record).
            "fallback": fallback,
            # SR-629 part 2a: the wiki pages ship their whole body in the HTML
            # (model and recipe pages). html_blob, when given, is what the page
            # embeds for app.js; index.json always keeps the full blob.
            "body": body,
            "html_blob": html_blob,
            # SR-629 part 2c: the three landing pages also load landing.css.
            "landing": landing,
        })

    DATA_SRC = "/assets/data.json"
    home_desc = ("localhost: pick an open model, see its practical hardware floor, then follow "
                 "a source-backed recipe to run it on your own machine. Agent-friendly CLI and JSON data.")
    # The front page "/" is the folder-tree table of contents (build_tree.py);
    # the model-family index moved to /models/ (single-file keeps it at #/).
    add("models", "models-home", "Models", "Models", home_desc, base_blob(data),
        fallback_links=[("All recipes", "/recipes/"), ("Check my hardware", "/hardware/"), ("Wiki", "/")],
        data_src=DATA_SRC, body=wiki_index.models_index_page(data))

    add("recipes", "directory",
        "Every recorded recipe for running open models on hardware you own", "All recipes",
        "Every recorded recipe for running open models on hardware you own, with sources, "
        "evidence and exact launch commands.", base_blob(data),
        fallback_links=[("Models", "/models/"), ("Check my hardware", "/hardware/")],
        data_src=DATA_SRC, body=wiki_index.recipes_index_page(data))

    # SR-629 part 2c (job B2a): /hardware/ is the machines -> engines map
    # (mockup C), a static wiki body. The "Check against my hardware" fit tool
    # moved to /hardware/check/ (it still loads /assets/data.json) and is linked
    # from the map, so the verdict tool stays one click away.
    add("hardware", "hardware", "The local AI map.", "Machines",
        "Every machine people run open models on, and the engines they use. Pick a machine "
        "for its recipe counts, then check your own hardware.",
        base_blob(data),
        fallback_links=[("Check my hardware", "/hardware/check/"), ("All recipes", "/recipes/"), ("Wiki", "/")],
        body=wiki_landing.machines_page(data), html_blob=slice_blob([], data), landing=True)

    add("hardware/check", "hardware-check", "Check against my machine", "Check my hardware",
        "Check which recorded recipes fit your machine. Fit verdicts are conditional on "
        "recorded memory and context, never unconditional.", base_blob(data),
        fallback_links=[("All recipes", "/recipes/"), ("Machines map", "/hardware/"), ("Wiki", "/")],
        data_src=DATA_SRC, body=wiki_index.hardware_check_page(data))

    # SR-629 part 2c (job B2a): /start/ is the scroll explainer (mockup A), the
    # "Start here" landing page. Every number is computed from the data.
    add("start", "start", "Run AI on your own machine.", "Start here",
        "Start here: a model is a file, it has to fit in memory, an engine runs it, and a "
        "recipe is the exact command someone measured. The whole path, with sources.",
        base_blob(data),
        fallback_links=[("Models", "/models/"), ("All recipes", "/recipes/"), ("Check my hardware", "/hardware/check/")],
        body=wiki_landing.start_page(data), html_blob=slice_blob([], data), landing=True)

    add("compare", "compare", "Read the differences", "Compare recipes",
        "Read up to four recorded recipes side by side. Comparable rows only; no ranking "
        "and no overall winner.", base_blob(data),
        fallback_links=[("All recipes", "/recipes/")],
        data_src=DATA_SRC, body=wiki_index.compare_page(data))

    add("methodology", "methodology", "Methodology", "Methodology",
        "How this directory records evidence: provenance tiers, four confidence dimensions, "
        "and what is not measured.", base_blob(data),
        fallback_links=[("All recipes", "/recipes/"), ("Contribute", "/contribute/")],
        data_src=DATA_SRC, body=wiki_index.methodology_page(data))

    add("contribute", "contribute", "Contribute a recipe", "Contribute",
        "Contribute a recipe: what an entry needs, what a measurement needs, and why a "
        "number without a source is deleted.", base_blob(data),
        fallback_links=[("Methodology", "/methodology/"), ("All recipes", "/recipes/")],
        body=wiki_index.contribute_page(data))

    # SR-629 part 2b: wiki articles from data/articles/*.json. Served under
    # /wiki/<id>/ so the router's existing "wiki" route owns them; the whole
    # body ships static like the model and recipe pages.
    for aid, art in sorted((data.get("articles") or {}).items()):
        add("wiki/" + aid, "wiki", art["title"], art["title"],
            clip(art["summary"]), dict(base_blob(data), article=art), ident=aid,
            fallback_links=[("Wiki", "/"), ("All recipes", "/recipes/")],
            body=wiki_entity.article_page(data, aid),
            html_blob=slice_blob([], data))

    # SR-629 part 1: section index pages. Without an index.html a local server
    # shows a raw directory listing and the live host 404s. Same header/nav and
    # page chrome as /models/ (the wiki body restyle is a later job); the no-JS
    # fallback lists every record so crawlers get the full index too.
    add("builds", "builds-index", "Who builds local AI.", "Builds & people",
        "The tools that run models and the people and labs behind the weights: a skyline of "
        "builds by GitHub stars and a roster of publishers by role, every fact sourced.",
        dict(base_blob(data), builds=data["builds"]),
        fallback_links=[("Full people index", "/publishers/"), ("All recipes", "/recipes/"), ("Wiki", "/")],
        body=wiki_landing.builds_page(data),
        # The skyline panel fills from the page's own compact #landing-data
        # island; app.js's enhanceWikiPage() never reads D.builds here. Embed
        # the empty slice (like /start/ and /hardware/), not all 59 full
        # records -- that duplication pushed the HTML past the 200 KB limit.
        # index.json above keeps the full records for agents.
        html_blob=slice_blob([], data), landing=True)
    add("publishers", "publishers-index", "People & publishers", "People & publishers",
        "The attribution registry: who publishes the weights and who builds the recipes, grouped by kind. "
        "Individuals are listed by public handle only.",
        dict(base_blob(data), publishers=data["publishers"]),
        fallback_links=[("All recipes", "/recipes/"), ("Models", "/models/")],
        body=wiki_index.publishers_index_page(data),
        # The whole registry is in index.json (and in /assets/data.json); the
        # HTML embeds only the shell slice, like the publisher pages do.
        html_blob=slice_blob([], data))
    add("techniques", "techniques-index", "Techniques", "Techniques",
        "The techniques the recipes keep naming, one page each: the canonical identity of every recorded concept.",
        dict(base_blob(data), techniques=data["techniques"]),
        fallback_links=[("Wiki", "/"), ("Methodology", "/methodology/")],
        body=wiki_index.techniques_index_page(data),
        html_blob=slice_blob([], data))

    if data.get("battle"):
        b = data["battle"]
        # The battle view had no interaction -- it rendered D.battle -- so the
        # whole body is built in the wiki look (part B) and app.js only enhances
        # the page. The blob keeps the records, as before.
        add("battle", "battle", b.get("title") or "Model battle results", "Model battle results",
            clip(b.get("title") or "Model battle results") + " Measured results, shown by tier; "
            "never fed into the recipes.", dict(base_blob(data), battle=b),
            fallback_links=[("Methodology", "/methodology/"), ("All recipes", "/recipes/")],
            body=wiki_index.battle_page(data))

    for s in data["setups"]:
        sid = s["id"]
        m = data["models"].get(s.get("model")) or {}
        desc = clip(s.get("slug_note") or
                    (s.get("title", sid) + " — a recorded recipe: checkpoint, engine, hardware class, "
                     "sources and the exact command."))
        links = [("All recipes", "/recipes/")]
        if s.get("model"):
            links.append((m.get("name") or s["model"], "/models/%s/" % s["model"]))
        links.append(("Check my hardware", "/hardware/"))
        add("recipes/" + sid, "recipe", s.get("title") or sid, s.get("title") or sid,
            desc, slice_blob([s], data), ident=sid, fallback_links=links,
            body=wiki_entity.recipe_page(data, sid))

    for mid in data["model_order"]:
        m = data["models"][mid]
        mine = [s for s in data["setups"] if s.get("model") == mid]
        # The page body is static, so the HTML only needs what app.js still
        # reads there (the masthead, the theme, the compare rail): the model
        # slice without the recipe records, which are 400 KB on the biggest
        # family. index.json keeps the full slice, and the compare selection
        # travels in sessionStorage (app.js boot restores it from there).
        html_blob = slice_blob([], data, extra_models=[mid])
        add("models/" + mid, "model", m.get("name") or mid,
            (m.get("name") or mid) + " — recipes",
            clip(m.get("summary") or (m.get("name") or mid) + " — recorded recipes for running it locally."),
            slice_blob(mine, data, extra_models=[mid]), ident=mid,
            fallback_links=[("All recipes", "/recipes/"), ("Check my hardware", "/hardware/")],
            body=wiki_entity.model_page(data, mid), html_blob=html_blob)

    for hid, hw in data["hardware"].items():
        mine = [s for s in data["setups"]
                if any((r if isinstance(r, str) else (r or {}).get("id")) == hid
                       for r in (s.get("hardware") or []))]
        name = hw.get("name") or hid
        # SR-629 part 2b: the machine page ships its whole body static, like
        # the model pages. The HTML embeds only the shell slice (the recipe
        # list is already in the body); index.json keeps the full records.
        add("hardware/" + hid, "machine", name, name + " — machine",
            clip(name + ": recorded specs and every recipe run on it. " +
                 " ".join(str(hw.get(k)) for k in ("vendor", "chip") if hw.get(k))),
            slice_blob(mine, data, extra_hw=[hid]), ident=hid,
            fallback_links=[("Check my hardware", "/hardware/"), ("Wiki", "/"), ("All recipes", "/recipes/")],
            body=wiki_entity.machine_page(data, hid),
            html_blob=slice_blob([], data, extra_hw=[hid]))

    for bid, b in data["builds"].items():
        name = b.get("name") or bid
        mine = [s for s in data["setups"] if (s.get("engine") or {}).get("id") == bid]
        # SR-629 part 2b: same static body as the machine pages. index.json
        # keeps the same keys as before, with the recipes the page lists;
        # the HTML embeds only the build record and the shell slice.
        add("builds/" + bid, "build", name, name + " — build",
            clip(b.get("summary") or name + " — what it is, according to its own docs."),
            dict(base_blob(data), builds={bid: b}, setups=mine), ident=bid,
            fallback_links=[("Wiki", "/"), ("All recipes", "/recipes/")],
            body=wiki_entity.build_page(data, bid),
            html_blob=dict(base_blob(data), builds={bid: b}))

    for tid, t in data["techniques"].items():
        name = t.get("name") or tid
        # SR-629 part 2c/2d: the technique page ships its whole body static,
        # like the build pages. index.json keeps the record; the HTML embeds
        # only the technique record and the shell slice.
        add("techniques/" + tid, "technique", name, name + " — concept",
            clip(t.get("canonical_description") or name + " — a recorded concept."),
            dict(base_blob(data), techniques={tid: t}), ident=tid,
            fallback_links=[("Wiki", "/"), ("Methodology", "/methodology/")],
            body=wiki_entity.technique_page(data, tid),
            html_blob=dict(base_blob(data), techniques={tid: t}))

    for pid, p in data["publishers"].items():
        name = p.get("name") or pid
        mine = [s for s in data["setups"]
                if (s.get("variation") or {}).get("publisher") == pid or s.get("builder") == pid]
        # SR-629 part 2c/2d: the publisher page ships its whole body static.
        # index.json keeps the full slice (the recipes it lists); the HTML
        # embeds only the publisher record and the shell slice, so even the
        # busiest publisher stays well under the 150 KB HTML ceiling.
        add("publishers/" + pid, "publisher", name, name,
            clip(name + ": recorded artifacts and the recipes that use them."),
            slice_blob(mine, data, extra_pub=[pid]), ident=pid,
            fallback_links=[("All recipes", "/recipes/"), ("Models", "/models/")],
            body=wiki_entity.publisher_page(data, pid),
            html_blob=slice_blob([], data, extra_pub=[pid]))

    return specs


# ---------------------------------------------------------------- rendering

SHELL_TITLE = "<title>localhost: run open AI models on your own machine</title>"
SHELL_DESC = ('<meta name="description" content="localhost: pick an open model, see its practical '
              'hardware floor, then follow a source-backed recipe to run it on your own machine. '
              'Agent-friendly CLI and JSON data.">')
SHELL_OG_URL = '<meta property="og:url" content="https://local.innstance.app/">'
SHELL_OG_TITLE = '<meta property="og:title" content="localhost: run open AI models on your own machine">'
SHELL_OG_DESC = ('<meta property="og:description" content="Pick a model, see what hardware it needs, '
                 'and copy a source-backed recipe to run it locally. Agents can use the localhost CLI.">')
SHELL_STYLE = ("<style>\n__CSS__\n.js #agent-brief{display:none}\n"
               "#agent-brief{max-width:72ch;padding:24px;font:15px/1.6 system-ui,sans-serif}\n</style>")
SHELL_SCRIPTS = "<script>\n__QR__\n__APP__\n</script>"
MAST_LINKS = [
    # The Models tab points at "#/models" in the single file (its "#/" is the
    # tree front page, SR-629 part 1b). Rewrite it before the generic "#/"
    # rule, which would otherwise leave "/models" without its trailing slash.
    ('href="#/models"', 'href="/models/"'),
    ('href="#/"', 'href="/"'),
    ('href="#/recipes"', 'href="/recipes/"'),
    ('href="#/hardware"', 'href="/hardware/"'),
    ('href="#/compare"', 'href="/compare/"'),
    # No "#/wiki" rule: the Wiki tab points at "#/" (the tree front page),
    # which the generic rule above already maps to "/".
    ('href="#/methodology"', 'href="/methodology/"'),
    ('href="#/contribute"', 'href="/contribute/"'),
]


def fallback_html(spec: dict) -> str:
    """Static, no-JS content: the page's own h1, its description and a few
    path links. Browsers with JS hide it (.js #agent-brief) and the app
    renders over it; the h1 text is the same string the app renders."""
    links = "".join('<li><a href="%s">%s</a></li>' % (esc(href), esc(label))
                    for label, href in spec["fallback_links"])
    return (
        '<section id="agent-brief">\n'
        "<h1>%s</h1>\n<p>%s</p>\n<ul>%s</ul>\n"
        '<p><a href="index.json">Machine-readable page data (JSON)</a></p>\n'
        "</section>" % (esc(spec["h1"]), esc(spec["desc"]), links)
    )


# ------------------------------------------------ section indexes (SR-629)
# Same grouping and order as app.js viewPublishersIndex; counts are computed
# from the registry, never typed. Individuals: public handle (the name field)
# only, no photos, no personal details.

PUB_KINDS = ["lab", "quant-shop", "builder", "individual", "community-org", "vendor"]
PUB_KIND_WORDS = {"lab": "Labs", "quant-shop": "Quant shops", "builder": "Builders",
                  "individual": "Individuals", "community-org": "Community orgs", "vendor": "Vendors"}


def index_fallback(h1: str, desc: str, body: str, links=()) -> str:
    """Full no-JS index: h1 + description + every record, then the usual links."""
    lis = "".join('<li><a href="%s">%s</a></li>' % (esc(href), esc(label))
                  for label, href in links)
    return (
        '<section id="agent-brief">\n'
        "<h1>%s</h1>\n<p>%s</p>\n%s\n<ul>%s</ul>\n"
        '<p><a href="index.json">Machine-readable page data (JSON)</a></p>\n'
        "</section>" % (esc(h1), esc(desc), body, lis)
    )


def builds_index_body(data: dict) -> str:
    rows = []
    for bid, b in sorted(data["builds"].items(),
                         key=lambda kv: (kv[1].get("name") or kv[0]).lower()):
        repo = (' <a href="%s" rel="noopener">repo</a>' % esc(b["url"])) if b.get("url") else ""
        rows.append('<li><a href="/builds/%s/">%s</a>%s%s</li>'
                    % (esc(bid), esc(b.get("name") or bid),
                       (" — " + esc(b["summary"])) if b.get("summary") else "", repo))
    return "<ul>%s</ul>" % "".join(rows)


def publishers_index_body(data: dict) -> str:
    groups = {}
    for pid, p in data["publishers"].items():
        groups.setdefault(p.get("kind") or "other", []).append((pid, p))
    kinds = [k for k in PUB_KINDS if k in groups] + sorted(k for k in groups if k not in PUB_KINDS)
    out = []
    for k in kinds:
        items = sorted(groups[k], key=lambda kv: (kv[1].get("name") or kv[0]).lower())
        out.append("<h2>%s (%d)</h2>" % (esc(PUB_KIND_WORDS.get(k, k)), len(items)))
        out.append("<ul>%s</ul>" % "".join(
            '<li><a href="/publishers/%s/">%s</a></li>' % (esc(pid), esc(p.get("name") or pid))
            for pid, p in items))
    return "".join(out)


def techniques_index_body(data: dict) -> str:
    items = sorted(data["techniques"].items(),
                   key=lambda kv: (kv[1].get("name") or kv[0]).lower())
    return "<ul>%s</ul>" % "".join(
        '<li><a href="/techniques/%s/">%s</a></li>' % (esc(tid), esc(t.get("name") or tid))
        for tid, t in items)


def render_page(spec: dict, shell: str) -> str:
    s = shell
    # SR-629 part 2a: a wiki page (model, recipe) ships its whole body in the
    # HTML and never uses the #agent-brief fallback, so it loads the wiki
    # stylesheet instead of the fallback's inline style.
    if spec.get("body"):
        style = ('<link rel="stylesheet" href="/assets/wiki-app.css">\n'
                 '<link rel="stylesheet" href="/assets/wiki.css">')
        if spec.get("landing"):
            style += '\n<link rel="stylesheet" href="/assets/landing.css">'
        agent = spec["body"]
    else:
        style = ('<link rel="stylesheet" href="/assets/app.css">\n'
                 "<style>.js #agent-brief{display:none}\n"
                 "#agent-brief{max-width:72ch;padding:24px;font:15px/1.6 system-ui,sans-serif}</style>")
        agent = spec.get("fallback") or fallback_html(spec)
    pairs = [
        ('<html lang="en" class="no-js">', '<html lang="en" class="no-js" data-mp="1">'),
        (SHELL_TITLE, "<title>%s</title>" % esc(spec["doc_title"])),
        (SHELL_DESC, '<meta name="description" content="%s">' % esc(spec["desc"])),
        (SHELL_OG_TITLE, '<meta property="og:title" content="%s">' % esc(spec["doc_title"])),
        (SHELL_OG_DESC, '<meta property="og:description" content="%s">' % esc(spec["desc"])),
        (SHELL_STYLE, style),
        ("__AGENT__", agent),
        (SHELL_SCRIPTS,
         '<script src="/assets/qrcode.js"></script>\n<script src="/assets/app.js"></script>'),
    ]
    if spec["route"] == "404":
        pairs.append((SHELL_OG_URL, '<meta property="og:url" content="%s/">' % SITE_ORIGIN))
    else:
        pairs.append((SHELL_OG_URL, '<meta property="og:url" content="%s">' % esc(spec["canonical"])))
    for old, new in pairs:
        if old not in s:
            raise SystemExit("site_src/shell.html changed: missing %r" % old[:60])
        s = s.replace(old, new)
    if spec["route"] != "404":
        s = s.replace('<meta name="description"',
                      '<link rel="canonical" href="%s">\n<meta name="description"' % esc(spec["canonical"]), 1)
    for old, new in MAST_LINKS:
        s = s.replace(old, new)
    # The model-family index lives at /models/ in the multi-page build; "/"
    # is the folder-tree front page. The brand keeps pointing at "/".
    s = s.replace('<a class="tab" data-route="models-home" href="/">',
                  '<a class="tab" data-route="models-home" href="/models/">')
    if spec.get("body"):
        s = s.replace("<body>", '<body class="wiki-entity">', 1)
    blob = json.dumps(spec.get("html_blob") or spec["blob"], ensure_ascii=False,
                      separators=(",", ":")).replace("</", "<\\/")
    if spec.get("data_src"):
        # SR-629: the full dataset lives in ONE cached shared file; the page
        # carries only its base slice plus a pointer app.js fetches at boot.
        old = '<script id="data" type="application/json">__DATA__</script>'
        if old not in s:
            raise SystemExit("site_src/shell.html is missing the __DATA__ slot")
        s = s.replace(old, '<script id="data" type="application/json" data-src="%s">%s</script>'
                      % (spec["data_src"], blob))
    else:
        if "__DATA__" not in s:
            raise SystemExit("site_src/shell.html is missing the __DATA__ slot")
        s = s.replace("__DATA__", blob)
    return s


def not_found_spec(data: dict) -> dict:
    return {
        "path": "404.html", "url_path": "/404.html", "route": "404", "id": None,
        "h1": "Not found", "doc_title": "Page not found · localhost",
        "desc": "This route does not exist in the directory.",
        "canonical": None,
        "blob": base_blob(data),
        "fallback_links": [("Models", "/models/"), ("All recipes", "/recipes/"), ("Wiki", "/")],
    }


def write_assets(data: dict, out: str) -> None:
    os.makedirs(os.path.join(out, "assets", "fonts"), exist_ok=True)
    app_css = read(os.path.join(SRC, "app.css"))
    with open(os.path.join(out, "assets", "app.css"), "w", encoding="utf-8") as fh:
        fh.write(font_faces_paths() + app_css)
    # The same stylesheet for the wiki pages, with the serif faces left out:
    # nothing on a model or recipe page uses them, and a face that is not
    # declared is never fetched (not even preloaded from the browser cache).
    with open(os.path.join(out, "assets", "wiki-app.css"), "w", encoding="utf-8") as fh:
        fh.write(font_faces_paths(only=WIKI_FONT_FAMILIES) + app_css)
    for name in ("app.js", "qrcode.js", "tree.js", "tree.css", "wiki.css",
                 "landing.js", "landing.css"):
        shutil.copyfile(os.path.join(SRC, name), os.path.join(out, "assets", name))
    # SR-629: ONE cached copy of the full dataset, fetched by the pages whose
    # views scan everything (models index, recipe directory, fit tool,
    # compare, methodology) instead of embedding 1.4 MB in each HTML page.
    with open(os.path.join(out, "assets", "data.json"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(full_blob(data), ensure_ascii=False, separators=(",", ":")))
    manifest = json.loads(read(os.path.join(SRC, "fonts", "manifest.json")))
    for face in manifest["faces"]:
        shutil.copyfile(os.path.join(SRC, "fonts", face["file"]),
                        os.path.join(out, "assets", "fonts", face["file"]))
    # The tree's "Agents: llms.txt" leaf points at the repo's agent brief.
    llms = os.path.join(HERE, "..", "llms.txt")
    if os.path.isfile(llms):
        shutil.copyfile(llms, os.path.join(out, "llms.txt"))


# SR-628 step 0 merged the duplicate Qwen record into qwen3-6-35b-a3b; old
# links (bookmarks, #/ hashes) must land on the surviving page, not a 404.
# An empty destination means the tree front page "/": the old /wiki/ ladder
# page was retired when the Wiki tab started opening the tree (2026-12-11).
# Article pages /wiki/<id>/ are unaffected.
REDIRECTS = {"models/qwen-qwen3-6-35b-a3b": "models/qwen3-6-35b-a3b",
             # 25 Dec 2026: the recipe was relabelled to the file its command really
             # loads (TQ1_G, 7.6 GB), which changed its id.
             "recipes/loyal-puli-1-5-30b-q4-k-m-llama-cpp-loyalai":
                 "recipes/loyal-puli-1-5-30b-tq1-g-llama-cpp-loyalai",
             "wiki": ""}


def redirect_page(src: str, dst: str, name: str) -> tuple:
    target = "/" + dst + "/" if dst else "/"
    title = "Moved: " + name
    doc = {"title": title, "path": "/" + src + "/", "route": "redirect", "redirect": target}
    page = (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>%s · localhost</title>\n"
        '<link rel="canonical" href="%s%s">\n'
        '<meta http-equiv="refresh" content="0; url=%s">\n'
        "</head>\n<body>\n"
        "<p>This page moved to <a href=\"%s\">%s</a>.</p>\n"
        "<script>location.replace(%s);</script>\n"
        "</body>\n</html>\n"
        % (esc(title), SITE_ORIGIN, target, target, target, esc(name),
           json.dumps(target))
    )
    return page, json.dumps(doc, ensure_ascii=False, separators=(",", ":"))


def generate(data: dict, out: str) -> dict:
    """Write the whole multi-page site. Generated output: rebuilt from
    scratch each time so pages for deleted records cannot linger. The
    _review/ screenshot folder is kept across rebuilds (and excluded from
    publishing)."""
    review = os.path.join(out, "_review")
    saved_review = None
    if os.path.isdir(out):
        if os.path.isdir(review):
            saved_review = out + ".review-tmp"
            if os.path.exists(saved_review):
                shutil.rmtree(saved_review)
            shutil.move(review, saved_review)
        shutil.rmtree(out)
    os.makedirs(out)
    write_assets(data, out)
    shell = read(os.path.join(SRC, "shell.html"))

    specs = page_specs(data) + [not_found_spec(data)]
    by_type = {}
    total = 0
    largest = (0, "")
    for spec in specs:
        page_html = render_page(spec, shell)
        doc = {"title": spec["h1"], "path": spec["url_path"], "route": spec["route"]}
        if spec["id"]:
            doc["id"] = spec["id"]
        if spec["canonical"]:
            doc["canonical"] = spec["canonical"]
        doc.update(spec["blob"])
        if spec.get("data_src"):
            doc["data"] = spec["data_src"]
        page_json = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
        if spec["route"] == "404":
            rel = "404.html"
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, rel), "w", encoding="utf-8") as fh:
                fh.write(page_html)
        else:
            rel = (spec["path"] + "/" if spec["path"] else "") + "index.html"
            d = os.path.join(out, spec["path"]) if spec["path"] else out
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
                fh.write(page_html)
            with open(os.path.join(d, "index.json"), "w", encoding="utf-8") as fh:
                fh.write(page_json)
        by_type[spec["route"]] = by_type.get(spec["route"], 0) + 1
        size = len(page_html.encode("utf-8")) + len(page_json.encode("utf-8"))
        total += size
        if size > largest[0]:
            largest = (size, spec["url_path"])

    # SR-629: the front page is the approved folder-tree table of contents.
    home_size = build_tree.write_home(data, out, shell)
    by_type["home"] = 1
    total += home_size
    if home_size > largest[0]:
        largest = (home_size, "/")

    # Redirects for merged/removed ids and retired addresses (see REDIRECTS).
    for src, dst in REDIRECTS.items():
        if dst:
            dst_id = dst.rsplit("/", 1)[-1]
            kind = dst.split("/", 1)[0]
            rec = (next((x for x in data["setups"] if x["id"] == dst_id), None)
                   if kind == "recipes" else data["models"].get(dst_id))
            if not rec:
                continue
            name = rec.get("title") or rec.get("name") or dst_id
        else:
            # Empty destination: the tree front page. The retired /wiki/
            # ladder page redirects there; the Wiki tab opens it directly.
            name = "The local AI wiki"
        page_html, page_json = redirect_page(src, dst, name)
        d = os.path.join(out, src)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page_html)
        with open(os.path.join(d, "index.json"), "w", encoding="utf-8") as fh:
            fh.write(page_json)
        by_type["redirect"] = by_type.get("redirect", 0) + 1
        total += len(page_html.encode("utf-8")) + len(page_json.encode("utf-8"))

    if saved_review:
        shutil.move(saved_review, review)
    return {"pages": len(specs) + 1 + by_type.get("redirect", 0),
            "by_type": by_type, "bytes": total, "largest": largest}