#!/usr/bin/env python3
"""Folder-tree table of contents for the wiki front page (SR-629 part 1).

Ported from the owner-approved reference ~/work/wiki-ui-mockups/tree.py
(approved 2026-12-09, "yeah this is great"; see DESIGN.md). Same eight
chapters, same order, same names, same counts logic — built from THIS
repo's directory/data via build.collect(), not the mockup's snapshot of
the old repo. HIDDEN_CHAPTERS (below) is the owner's switch for the ones
that must stay off the front pages for now. Differences from the reference:

  * leaf links are the multi-page path routes (/recipes/<id>/, /models/<id>/,
    /builds/<id>/, /techniques/<id>/, /publishers/<id>/, /hardware/,
    /methodology/, /contribute/, /, /llms.txt) — never "#/",
  * the tree ships as one small JSON blob in site_pages/index.html together
    with a static nested-<ul> fallback for no-JS readers; the page must stay
    <= 350 KB (the full dataset lives in /assets/data.json, not here),
  * the slide itself is drawn by site_src/tree.js + tree.css.

Called from build_pages.generate(); never writes site/index.html.
"""

from __future__ import annotations

import collections
import html
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # directory/
SITE_ORIGIN = "https://local.innstance.app"
HOME_LIMIT = 400 * 1024  # bytes, excluding the shared font/asset files (raised 350->400 KB 27 Dec: plan-20261227-01)

esc = html.escape

# The duplicate Qwen record was merged on branch wiki-v3 (SR-628 step 0);
# keep the shim so an unmerged snapshot can never resurrect the old id.
DUP = {"qwen-qwen3-6-35b-a3b": "qwen3-6-35b-a3b"}

HWS = {"mac-8gb": "Mac 8 GB", "gpu-8gb": "Laptop GPU 8 GB", "mac-16gb": "Mac 16 GB",
       "pc-cpu-16gb": "PC, no GPU, 16 GB", "gpu-12gb": "RTX 3060 class 12 GB",
       "gpu-24gb": "RTX 3090/4090 24 GB", "mac-24gb": "Mac 24 GB", "rtx-5090": "RTX 5090 32 GB",
       "mac-64gb": "Mac 32-64 GB", "gpu-multigpu-72gb": "Multi-GPU 72 GB",
       "rtx-pro-6000": "RTX PRO 6000 96 GB", "mac-128gb": "Mac 128 GB",
       "dgx-spark": "NVIDIA DGX Spark", "thinkstation-pgx": "ThinkStation PGX",
       "strix-halo": "AMD Strix Halo", "mac-256gb": "Mac Studio 256 GB"}
ENG = {"llama-cpp": "llama.cpp", "vllm": "vLLM", "sglang": "SGLang", "ollama": "Ollama",
       "mlx-lm": "MLX", "lm-studio": "LM Studio"}
# Source tags keep their meaning; "untested" is NOT "planned": an untested
# recipe exists, it just has no measurement (SR-629 honesty fix).
TAG = {"measured": "we", "reported": "user", "untested": "untested", "broken": "broke",
       "claimed": "docs"}

# The source-tag legend shown in "Trust & contribute" — one entry per source
# tag the tree actually uses (TAG above + the words tree.js renders), so the
# legend cannot drift from the tags. The chapter count is its length.
SOURCE_LEGEND = [
    ("we tested", "our own run", "we"),
    ("their docs", "maker's claim", "docs"),
    ("user report", "forum or post", "user"),
    ("untested", "exists, no measurement", "untested"),
    ("broke", "ran it, did not work", "broke"),
]

# Chapters the owner asked to keep OFF the front pages for now. Owner call,
# 2026-12-10: "For results and what broke, i think we can avoid that for now.
# just focus on what we have for the facts." Nothing is deleted: the chapter's
# code below and its data (intake/removed.json, the broken recipes) stay in the
# repo, and removing a name from this set brings the chapter back on both front
# pages. Everything else about the tree is unchanged -- recipe pages keep their
# status tags, broken recipes stay listed under Recipes, and "Where numbers
# come from" stays under Trust & contribute.
HIDDEN_CHAPTERS = {"Results & what broke"}

# Build kinds in tree order, with the readable folder name each kind gets.
# Every build lands in exactly one kind folder; an unknown kind (never in a
# validated registry) still gets a folder, so no build is silently dropped.
BUILD_KIND_GROUPS = [
    ("engine", "Engines"),
    ("app", "Apps"),
    ("tool", "Tools"),
    ("community-build", "Community builds"),
    ("guide", "Guides"),
    ("category", "Categories"),
]

# The ladder's six leaves and the page that answers each. A leaf is only a
# link when its target page is built: /recipes/ always is; /wiki/<id>/ is
# built exactly when directory/data/articles/<id>.json exists (build_pages).
LADDER = [
    ("L0 What is local AI", "/wiki/what-is-local-ai/"),
    ("L1 Which machine", "/wiki/memory-fit/"),
    ("L2 Which build", "/wiki/which-engine/"),
    ("L3 Which model", "/wiki/quantization/"),
    ("L4 Exact command", "/recipes/"),
    ("L5 Speed and what broke", "/wiki/tokens-and-speed/"),
]

# The article plan approved with the tree reference (2026-12-09): 30 articles
# by 31 Dec. What exists is computed from directory/data/articles/*.json at
# build time (build.collect() loads them into data["articles"]) — every file
# is a "live" leaf linked to /wiki/<id>/. The planned titles below that have
# no file yet stay "planned" leaves and are never links.
ARTICLE_GOAL = 30
PLANNED_ARTICLES = [
    ("moe", "Mixture of experts"),
    ("what-is-local-ai", "What is local AI"),
    ("memory-fit", "Will it fit? Memory"),
    ("tokens-and-speed", "Tokens and speed"),
    ("quantization", "Quantization"),
    ("context-length", "Context length"),
    ("dense-vs-moe", "Dense vs MoE"),
    ("running-offline", "Running offline"),
]


def article_plan(data: dict) -> list:
    """(title, status, url) leaves for the Articles folder: every article file
    is live and linked to its page; a planned title with no file stays planned
    and unlinked. Computed from the data, never typed."""
    articles = data.get("articles") or {}
    plan = [(a.get("title") or aid, "live", "/wiki/%s/" % aid)
            for aid, a in sorted(articles.items(),
                                 key=lambda kv: (kv[1].get("title") or kv[0]).lower())]
    plan += [(t, "planned", None) for aid, t in PLANNED_ARTICLES if aid not in articles]
    return plan


def _leaf(name, status, url):
    """A tree leaf carrying its status word; a link only when the target page
    is built (spa_url() later strips links the single file cannot open)."""
    d = node(name, meta=status, tag=status)
    if url:
        d["url"] = url
    return d


def tok(s):
    """Single-stream box decode only — the one number the tree may show."""
    for m in s.get("measurements", []):
        if (m.get("metric") == "decode_per_stream" and m.get("provenance") == "box"
                and m.get("concurrency", 1) == 1):
            return float(m["value"])
    return None


def node(name, children=None, **kw):
    return dict(name=name, children=children or [], **kw)


# ------------------------------------------------------ front-page trim (hometrim)
# plan-20261228-05, measured 28 Dec: the front page carried EVERY leaf TWICE
# (the <script id="tree-data"> blob 185,437 B + the no-JS fallback 173,992 B =
# 96 % of its 363,038 B), and each new recipe grew it ~6.4 KB/day, so the 11:30
# intake hits the 400 KB build gate roughly weekly.
#
# The cap is ONE constant, applied by ONE function, and it bites ONLY on recipe
# leaves (url "/recipes/..."), which is what grows daily and what is already
# sorted most-useful-first (every recipe list sorts by -tok: the fastest
# measured runs survive). Every non-recipe row stays: all 99 models, all 16
# machines, all builds, all publishers, all articles, techniques and legend
# rows. A folder that is cut carries `more = {n, url}` and the renderer turns
# that into a LINK to the index page that holds the whole list.
#
# Nothing is deleted from the build: index.json (/index.json, agent-readable)
# still carries the COMPLETE tree, /assets/data.json carries every record, and
# the full list of any chapter is one tap away at /models/, /recipes/,
# /hardware/ or /builds/. So "0 models lost" is true by construction, and the
# front page stops growing every time a recipe is added to a full folder.
HOME_LEAF_CAP = 4


def home_root(root: dict) -> dict:
    """Copy of the tree with each recipe-leaf list capped to HOME_LEAF_CAP.

    `url` for the overflow link = the folder's own page, else the nearest
    ancestor url (a chapter index), else None (the row stays plain text -- it
    is never rendered as a dead link).
    """
    def walk(n, up_url):
        out = {k: v for k, v in n.items() if k != "children"}
        url = n.get("url") or up_url
        kids = n.get("children") or []
        if not kids:
            return out
        cuttable = [c for c in kids
                    if not (c.get("children") or [])
                    and str(c.get("url") or "").startswith("/recipes/")]
        if len(cuttable) > HOME_LEAF_CAP:
            # Only the EXCESS recipe leaves go. A folder that mixes recipe
            # leaves with other rows (a model list, a folder) loses nothing
            # else -- that would be a silent delete, not a trim.
            drop = set(id(c) for c in cuttable[HOME_LEAF_CAP:])
            out["children"] = [walk(c, url) for c in kids if id(c) not in drop]
            out["more"] = {"n": len(cuttable) - HOME_LEAF_CAP, "url": url}
        else:
            out["children"] = [walk(c, url) for c in kids]
        return out

    return walk(root, None)


def build_tree(data: dict) -> dict:
    models = dict(data["models"])
    setups = [dict(s) for s in data["setups"]]
    for s in setups:
        s["model"] = DUP.get(s["model"], s["model"])
    for d in DUP:
        models.pop(d, None)
    hw = data["hardware"]
    builds = data["builds"]
    techs = list(data["techniques"].values())
    pubs = data["publishers"]
    with open(os.path.join(HERE, "intake", "removed.json"), encoding="utf-8") as fh:
        removed = json.load(fh)

    def mname(mid):
        return models.get(mid, {}).get("name", mid)

    def rleaf(s, with_model=False):
        eid = (s.get("engine") or {}).get("id") or ""
        e = ENG.get(eid, eid or "?")
        q = ((s.get("variation") or {}).get("quant") or "").replace("gguf-", "").upper()
        t = tok(s)
        name = (mname(s["model"]) + " · " if with_model else "") + f"{e} {q}".strip()
        return dict(name=name, meta=f"{t:.0f} tok/s" if t else None,
                    tag=TAG.get(s["status"]), url="/recipes/" + s["id"] + "/")

    by_model = collections.defaultdict(list)
    for s in setups:
        by_model[s["model"]].append(s)
    st = collections.Counter(s["status"] for s in setups)
    chapters = []

    # 01 Start here — the count states what exists: live articles are the
    # files in directory/data/articles, computed at build time, never typed.
    plan = article_plan(data)
    live = sum(1 for _t, s, _u in plan if s == "live")
    planned = max(ARTICLE_GOAL - live, 0)
    built_targets = {"/recipes/"} | {"/wiki/%s/" % aid for aid in (data.get("articles") or {})}
    chapters.append(node("Start here", color="ink", level="L0", url="/start/",
        count="the ladder · %d live article%s · %d planned" % (live, "" if live == 1 else "s", planned),
        children=[
        node("The ladder", url="/", meta="live", tag="live", children=[
            _leaf(n, "live", u if u in built_targets else None) for n, u in LADDER]),
        node("Articles", meta="goal: %d by 31 Dec" % ARTICLE_GOAL,
             children=[_leaf(t, s, u) for t, s, u in plan])]))

    # 02 Machines: tier > machine > its fastest recipes
    tiers = [("8-16 GB laptops", 0, 16), ("24-32 GB gaming GPUs", 17, 32),
             ("64-96 GB big desks", 33, 96), ("128 GB+ AI boxes", 97, 9999)]

    def hw_recipes(hid):
        rs = [s for s in setups
              if hid in [h if isinstance(h, str) else h.get("id") for h in s.get("hardware") or []]
              and s["status"] not in ("broken", "claimed")]
        return sorted(rs, key=lambda s: -(tok(s) or 0))

    chapters.append(node("Machines", color="green", level="L1", count=f"{len(hw)} classes", url="/hardware/", children=[
        node(t, children=[node(HWS.get(h["id"], h["name"][:24]), meta=f"{len(hw_recipes(h['id']))} recipes",
             url="/hardware/", children=[rleaf(s, True) for s in hw_recipes(h["id"])])
             for h in sorted(hw.values(), key=lambda h: h.get("memory_gb") or 0)
             if lo <= (h.get("memory_gb") or 0) <= hi]) for t, lo, hi in tiers]))

    # 03 Builds & people: kind > build > recipes on that engine; makers > models
    eng_recipes = collections.defaultdict(list)
    for s in setups:
        eng_recipes[(s.get("engine") or {}).get("id")].append(s)
    kinds = collections.defaultdict(list)
    for b in builds.values():
        kinds[b.get("kind") or "category"].append(b)
    pub_models = collections.defaultdict(list)
    for m in models.values():
        pub_models[m.get("publisher")].append(m)
    # One folder per kind, in BUILD_KIND_GROUPS order, with readable names.
    # An unknown kind still gets a folder, so no build is silently dropped.
    groups = [(k, n) for k, n in BUILD_KIND_GROUPS if kinds.get(k)]
    groups += [(k, k.replace("-", " ").capitalize()) for k in sorted(kinds)
               if k not in dict(BUILD_KIND_GROUPS)]
    chapters.append(node("Builds & people", color="red", level="L2", url="/builds/",
        count=f"{len(builds)} builds · {len(pubs)} publishers", children=[
        node(gname, children=[node(b["name"][:26],
             meta=f"{len(eng_recipes.get(b['id'], []))} recipes" if eng_recipes.get(b["id"])
             else (b.get("kind") or "").replace("-", " "),
             url="/builds/" + b["id"] + "/",
             children=[rleaf(s, True) for s in sorted(eng_recipes.get(b["id"], []), key=lambda s: -(tok(s) or 0))])
             for b in sorted(kinds[kind], key=lambda b: (-len(eng_recipes.get(b["id"], [])),
                                                         (b.get("name") or b["id"]).lower()))])
         for kind, gname in groups] + [
        node("Model makers", meta=f"{len(pubs)} publishers", children=[
            node((p or "?").title(), meta=f"{len(ms)} models", url="/publishers/" + (p or "") + "/",
                 children=[dict(name=m["name"], meta=f"{len(by_model[m['id']])} recipes",
                                url="/models/" + m["id"] + "/") for m in ms])
            for p, ms in sorted(pub_models.items(), key=lambda kv: -len(kv[1]))])]))

    # 04 Models: maker > model > recipes
    chapters.append(node("Models", color="blue", level="L3", count=f"{len(models)} models", url="/models/", children=[
        node((p or "?").title(), meta=f"{len(ms)} models", url="/publishers/" + (p or "") + "/", children=[
            node(m["name"], meta=f"{len(by_model[m['id']])} recipes · {(m.get('architecture') or {}).get('kind', '')}",
                 url="/models/" + m["id"] + "/",
                 children=[rleaf(s) for s in sorted(by_model[m["id"]], key=lambda s: -(tok(s) or 0))])
            for m in sorted(ms, key=lambda m: -len(by_model[m["id"]]))])
        for p, ms in sorted(pub_models.items(), key=lambda kv: -len(kv[1]))]))

    # 05 Recipes: status > engine > recipes
    # Ties on recipe count are broken by engine id: the dict below is built
    # from a set, whose iteration order changes with Python's per-process
    # string hashing, so without the second key the engine folders reshuffled
    # between builds (seen 2026-12-10 when the single-file front page was
    # added). Same folders, same counts -- a stable order.
    chapters.append(node("Recipes", color="yellow", level="L4", count=f"{len(setups)} commands", url="/recipes/", children=[
        node(k, meta=f"{st[k]} recipes", tag=TAG[k], children=[
            node(ENG.get(e, e or "?"), meta=f"{len(v)} recipes",
                 children=[rleaf(s, True) for s in sorted(v, key=lambda s: -(tok(s) or 0))])
            for e, v in sorted({e: [s for s in setups if s["status"] == k and ((s.get("engine") or {}).get("id") or "") == e]
                                for e in {((s.get("engine") or {}).get("id") or "") for s in setups if s["status"] == k}}.items(),
                               key=lambda kv: (-len(kv[1]), kv[0]))])
        for k in ("measured", "reported", "untested", "broken", "claimed")]))

    # 06 Results & what broke
    why = collections.defaultdict(list)
    for r in removed:
        w = r.get("why", "")
        k = ("No command you can run" if "no run command" in w or "nothing to run" in w
             else "Model left with no recipe" if "no recipe" in w or "no setup" in w
             else "Ran it, did not work" if "did not work" in w or "cannot be run" in w
             else "Replaced by a better one" if "replaced" in w else "Other")
        why[k].append(r)
    fast = sorted([s for s in setups if s["status"] == "measured" and tok(s)], key=lambda s: -tok(s))
    chapters.append(node("Results & what broke", color="ink", level="L5",
        count=f"{st['measured']} measured · {st['broken']} broke", url="/methodology/", children=[
        node("Fastest, one user", meta="DGX Spark", tag="we", children=[rleaf(s, True) for s in fast[:20]]),
        node("Broke as written", meta=f"{st['broken']} recipes", tag="broke",
             children=[rleaf(s, True) for s in setups if s["status"] == "broken"]),
        node("Removed before publishing", meta=f"{len(removed)} records", children=[
            node(k, meta=f"{len(v)} records", children=[
                dict(name=(r.get("id") or "?")[:34], meta=(r.get("kind") or "")) for r in v])
            for k, v in sorted(why.items(), key=lambda kv: -len(kv[1]))])]))

    # 07 Techniques
    tk = collections.defaultdict(list)
    for t in techs:
        tk[(t.get("kind") or "other").replace("_", " ").capitalize()].append(t)
    chapters.append(node("Techniques", color="ink", level="Deep", count=f"{len(techs)} explained", children=[
        node(k, meta=f"{len(v)}", children=[
            dict(name=t["name"][:34], url="/techniques/" + t["id"] + "/") for t in v])
        for k, v in sorted(tk.items())]))

    # 08 Trust & contribute
    chapters.append(node("Trust & contribute", color="ink", level="You",
        count="%d source tags" % len(SOURCE_LEGEND), url="/contribute/", children=[
        node("Where numbers come from", url="/methodology/", children=[
            dict(name=n, meta=m, tag=t) for n, m, t in SOURCE_LEGEND] + [
            dict(name="Freshness", meta="fresh · aging · stale")]),
        node("Add yours", url="/contribute/", children=[
            dict(name="Suggest an edit", meta="every page"),
            dict(name="Contribute a recipe", meta="command + result"),
            dict(name="Worked / didn't", meta="ModelScope login"),
            dict(name="Agents: llms.txt", meta="same data as JSON", url="/llms.txt")])]))

    # The owner's switch (HIDDEN_CHAPTERS above): a hidden chapter is built and
    # then left off the front pages. Delete the name from the set to bring it
    # back; the code that builds it is untouched.
    chapters = [c for c in chapters if c["name"] not in HIDDEN_CHAPTERS]

    return node("localhost wiki", children=chapters,
                meta=f"{len(models)} models · {len(setups)} recipes · {len(hw)} machines · {len(builds)} builds")


def count_nodes(n: dict) -> int:
    return 1 + sum(count_nodes(c) for c in n.get("children", []))


# ------------------------------------------------------- single-file build
# SR-629 part 1b: the SAME tree inside directory/site/index.html, whose "#/"
# is the front page. That host serves exactly one HTML file (measured
# 2026-12-10: `innstance publish <folder>` answers 503), so a leaf may only
# link to a hash route the single-file router already serves (site_src/app.js
# route()). A route the single file does not have is dropped, never guessed:
# a leaf that cannot open a real view must not ship as a link.

# Bare routes the single-file router serves (route(): p[0] with no id).
SPA_BARE = {"wiki", "hardware", "recipes", "models", "methodology", "contribute"}
# Routes that take one id. /builds/, /publishers/ and /techniques/ WITHOUT an
# id are multi-page index pages only -- the single file has no such route.
SPA_ID = {"recipes", "models", "builds", "techniques", "publishers", "hardware"}


def spa_url(u: str) -> str | None:
    """Path route -> single-file hash route, or None when the single-file
    router has no such route ("/llms.txt" is a second file; the bare
    /builds/, /publishers/ and /techniques/ indexes are multi-page only)."""
    parts = [p for p in u.split("/") if p]
    if len(parts) == 1 and parts[0] in SPA_BARE:
        return "#/" + parts[0]
    if len(parts) == 2 and parts[0] in SPA_ID:
        return "#/" + parts[0] + "/" + parts[1]
    return None


def spa_tree(data: dict) -> dict:
    """build_tree() with every url rewritten to the single-file hash routes.
    Ids are checked against directory/data, so a leaf can never point at a
    record this build does not carry (that would land on the notFound view)."""
    root = home_root(build_tree(data))
    ids = {
        "recipes": {s["id"] for s in data["setups"]},
        "models": set(data["models"]),
        "builds": set(data["builds"]),
        "techniques": set(data["techniques"]),
        "publishers": set(data["publishers"]),
        "hardware": set(data["hardware"]),
    }

    def conv(n: dict) -> dict:
        out = {k: v for k, v in n.items() if k != "children"}
        # hometrim: the overflow link must be a route the single file serves.
        # No route -> url None, and tree.js renders the row as text, never a
        # dead link (same rule as a leaf url above).
        mo = out.get("more")
        if mo:
            out["more"] = {"n": mo["n"], "url": spa_url(mo.get("url") or "")}
        # Keep the reference's shape: recipe/record leaves carry no children
        # key at all, so the single-file blob stays the same size as the
        # multi-page one instead of growing an empty array per leaf.
        if "children" in n:
            out["children"] = [conv(c) for c in (n.get("children") or [])]
        u = n.get("url")
        if not u:
            return out
        parts = [p for p in u.split("/") if p]
        h = spa_url(u)
        if h is None:
            del out["url"]          # no single-file route: the row is not a link
            return out
        if len(parts) == 2 and parts[1] not in ids.get(parts[0], ()):
            raise SystemExit("tree row %r points at %s, which is not in directory/data"
                             % (n["name"], u))
        out["url"] = h
        return out

    return conv(root)


def spa_blob(data: dict) -> str:
    """The tree as the single <script id="tree-data"> blob. One copy of the
    tree; the full dataset is NOT repeated for it."""
    return json.dumps({"generated": data["generated"], "tree": spa_tree(data)},
                      ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def fallback_html(root: dict) -> str:
    """Static no-JS table of contents: chapters -> level-2 folders -> items,
    every node that has a page becomes a link. Same data as the JSON blob,
    so it cannot drift."""
    def li(n):
        label = esc(n["name"])
        if n.get("meta"):
            label += " <small>(%s)</small>" % esc(n["meta"])
        if n.get("url"):
            label = '<a href="%s">%s</a>' % (esc(n["url"]), label)
        kids = n.get("children") or []
        mo = n.get("more") or {}
        tail = ""
        if mo.get("n"):
            txt = "+ %d more recipes" % mo["n"]
            tail = ('<p class="toctree-more">%s &mdash; <a href="%s">see the full list</a></p>'
                    % (esc(txt), esc(mo["url"]))) if mo.get("url") else \
                   ('<p class="toctree-more">%s</p>' % esc(txt))
        return ("<li>%s%s%s</li>"
                % (label,
                   "<ul>%s</ul>" % "".join(li(c) for c in kids) if kids else "",
                   tail))

    return (
        '<section id="agent-brief">\n'
        "<h1>localhost wiki</h1>\n"
        "<p>%s · local.innstance.app</p>\n"
        "<p>Table of contents: %d chapters, every folder opens into the pages inside it. "
        'The interactive tree needs JavaScript; this list is the same contents. '
        'Machine-readable page data: <a href="index.json">index.json</a>.</p>\n'
        "<ul>%s</ul>\n"
        "</section>" % (esc(root["meta"]), len(root["children"]),
                        "".join(li(c) for c in root["children"]))
    )


def write_home(data: dict, out: str, shell: str) -> int:
    """Render site_pages/index.html (the tree front page) + index.json.
    Returns the HTML byte size. The full dataset is NOT embedded here."""
    import build_pages as bp  # lazy: build_pages imports this module

    full = build_tree(data)
    root = home_root(full)
    desc = ("localhost wiki: a folder-tree table of contents for running open AI models on "
            "hardware you own — machines, builds, models, recipes, results and techniques, "
            "every number with its source.")
    blob = json.dumps({"generated": data["generated"], "tree": root},
                      ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    s = shell
    pairs = [
        ('<html lang="en" class="no-js">', '<html lang="en" class="no-js" data-mp="1">'),
        (bp.SHELL_TITLE, "<title>localhost wiki · localhost</title>"),
        (bp.SHELL_DESC, '<meta name="description" content="%s">' % esc(desc)),
        (bp.SHELL_OG_TITLE, '<meta property="og:title" content="localhost wiki · localhost">'),
        (bp.SHELL_OG_DESC, '<meta property="og:description" content="%s">' % esc(desc)),
        (bp.SHELL_STYLE,
         '<link rel="stylesheet" href="/assets/app.css">\n'
         '<link rel="stylesheet" href="/assets/tree.css">\n'
         "<style>.js #agent-brief{display:none}\n"
         "#agent-brief{max-width:72ch;padding:24px;font:15px/1.6 system-ui,sans-serif}</style>"),
        ("__AGENT__", fallback_html(root)),
        (bp.SHELL_SCRIPTS, '<script src="/assets/tree.js"></script>'),
        ('<script id="data" type="application/json">__DATA__</script>',
         '<script id="tree-data" type="application/json">' + blob + "</script>"),
    ]
    for old, new in pairs:
        if old not in s:
            raise SystemExit("site_src/shell.html changed: missing %r" % old[:60])
        s = s.replace(old, new)
    s = s.replace("<body>", '<body class="tree-home">')
    s = s.replace('<meta name="description"',
                  '<link rel="canonical" href="%s/">\n<meta name="description"' % SITE_ORIGIN, 1)
    for old, new in bp.MAST_LINKS:
        s = s.replace(old, new)
    # The models index moved off "/" (the tree lives there now).
    s = s.replace('<a class="tab" data-route="models-home" href="/">',
                  '<a class="tab" data-route="models-home" href="/models/">')
    size = len(s.encode("utf-8"))
    if size > HOME_LIMIT:
        raise SystemExit("home index.html is %d bytes (> %d limit)" % (size, HOME_LIMIT))
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(s)
    doc = {"title": "localhost wiki", "path": "/", "route": "home",
           "canonical": SITE_ORIGIN + "/", "generated": data["generated"], "tree": full}
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, separators=(",", ":")))
    return size