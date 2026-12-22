#!/usr/bin/env python3
"""Build the Qwen local-run directory into one self-contained HTML file.

Stdlib only, no build step at runtime, no backend. Reads data/*.json,
validates it, and writes site/index.html with the dataset inlined so the page
works from file:// as well as over http and makes no network request at all
after load.

The page source lives in site_src/ so it can be diffed and reviewed:

    site_src/shell.html   skeleton with __CSS__, __DATA__, __QR__ and __APP__ slots
    site_src/app.css      design system, layouts, breakpoints, both themes
    site_src/app.js       router, state, views, filters, compare, hardware
    site_src/qrcode.js    vendored MIT QR generator (see its header), inlined

Usage:
    python3 directory/build.py                 # validate + build
    python3 directory/build.py --skip-validate # build only
    python3 directory/build.py --out /tmp/x.html

Presentation contract (see docs/redesign-2026-09-10/):
  * Models are the homepage; the complete recipe directory remains at #/recipes.
  * A single-stream tok/s number always wins the headline; aggregate results
    are never promoted into that slot and always state their concurrency.
  * No fit verdict exists outside the My Hardware route, and no unconditional
    "fits" verdict exists anywhere.
  * Trust is four independent dimensions, never averaged into one badge.
  * Any string passed through esc() must use literal Unicode, never an HTML
    entity -- esc() escapes the ampersand and the entity would leak to the page.
"""

from __future__ import annotations

import argparse
import base64
import datetime
import html
import json
import os
import subprocess
import sys

import build_pages
from tools import build_tree

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SRC = os.path.join(HERE, "site_src")
DEFAULT_OUT = os.path.join(HERE, "site", "index.html")
# HISTORY: until 2026-12-11 the live site WAS this single file and SR-629 part
# 1b set a hard 2.8 MB shipping budget. The live site is now the MULTI-PAGE
# FOLDER site_pages/ (measured 2026-12-15: `local` is a folder publish, 1272
# files / 29.5 MB, root page 278 KB) and no cron ships this file any more.
# The number stays as a WARN threshold: past it the single file grows toward
# sizes nobody asked for, so the builder says so out loud -- but it must not
# abort: this legacy artifact cannot be allowed to block the folder build
# below it, which IS the live site (the intake crash of 2026-12-15).
# Raised 2.8 -> 4.0 MB on 2026-12-22 (Shuenrui: "cap"); file was 3.26 MB that day.
SINGLE_FILE_WARN_LIMIT = int(4.0 * 1024 * 1024)


def load_dir(rel: str) -> list[dict]:
    d = os.path.join(DATA, rel)
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d)):
        if not name.endswith(".json") or name.startswith("_"):
            continue
        with open(os.path.join(d, name), encoding="utf-8") as fh:
            out.append(json.load(fh))
    return out


def load_json(rel: str):
    with open(os.path.join(DATA, rel), encoding="utf-8") as fh:
        return json.load(fh)


def read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def collect() -> dict:
    publishers = load_json("publishers.json")["publishers"]
    models = {m["id"]: m for m in load_dir("models")}
    hardware = {h["id"]: h for h in load_dir("hardware")}
    engines = {e["id"]: e for e in load_dir("engines")}
    techniques = {t["id"]: t for t in load_dir("techniques")}
    builds = {b["id"]: b for b in load_dir("builds")}
    setups = load_dir("setups")

    # Wiki build pages: the "In this wiki" block is derived here, at build
    # time, from the recorded setups -- never typed into a build fact file.
    # A build without an engine_id has no recipe lane, so ours stays null.
    for b in builds.values():
        eid = b.get("engine_id")
        if not eid:
            b["ours"] = None
            continue
        mine = [s for s in setups if (s.get("engine") or {}).get("id") == eid]
        b["ours"] = {
            "recipes": len(mine),
            "measured": sum(1 for s in mine if s.get("provenance_tier") == "box"),
            "broken": sum(1 for s in mine if s.get("status") == "broken"),
        }

    # Newest generation first, then biggest model, so shelves read top-down.
    def model_sort_key(m: dict):
        try:
            gen_num = float(str(m.get("generation") or "0"))
        except ValueError:
            gen_num = 0.0
        return (-gen_num, -(m.get("architecture", {}).get("params_total_b") or 0))

    ordered = sorted(models.values(), key=model_sort_key)

    # Event result pages (SR-148): one-harness results shown at #/battle, never fed into recipes.
    battle_path = os.path.join(HERE, "lab-results", "battle-2026-11", "results.json")
    battle = None
    if os.path.isfile(battle_path):
        with open(battle_path, encoding="utf-8") as fh:
            battle = json.load(fh)

    # ModelScope hosting checks (tools/modelscope_links.py): per-repo, per-site
    # (modelscope.cn / www.modelscope.ai) status and a URL only where THAT
    # site's weight files were checked to match HuggingFace.
    # Absent file -> null -> the site shows no ModelScope link anywhere.
    modelscope = None
    ms_path = os.path.join(DATA, "modelscope.json")
    if os.path.isfile(ms_path):
        with open(ms_path, encoding="utf-8") as fh:
            modelscope = json.load(fh)

    return {
        "battle": battle,
        "modelscope": modelscope,
        "generated": datetime.date.today().isoformat(),
        "publishers": publishers,
        "models": {m["id"]: m for m in ordered},
        "model_order": [m["id"] for m in ordered],
        "hardware": hardware,
        "engines": engines,
        "techniques": techniques,
        "builds": builds,
        "articles": {a["id"]: a for a in load_dir("articles")},
        "setups": setups,
        "counts": {
            "setups": len(setups),
            "models": len(models),
            "hardware": len(hardware),
            "engines": len(engines),
            "techniques": len(techniques),
            "builds": len(builds),
            "publishers": len(publishers),
            "measured": sum(1 for s in setups if s.get("provenance_tier") == "box"),
        },
    }


def font_faces() -> str:
    """Emit @font-face rules for the System Sheet faces as base64 data URIs.

    site/index.html is a single self-contained file, so the woff2 payloads are
    inlined rather than referenced by path, and hotlinking a CDN is deliberately
    avoided: it would add a third-party runtime dependency and drop the design
    onto OS fallbacks whenever that CDN is blocked or slow. The faces, their
    source URL and their OFL license are recorded in site_src/fonts/manifest.json.
    """
    manifest = json.loads(read(os.path.join(SRC, "fonts", "manifest.json")))
    rules = []
    for face in manifest["faces"]:
        # mp_only faces (the wiki's Inter, SR-629) belong to the multi-page
        # build only; inlining them here would grow the single file for a
        # font it never uses.
        if face.get("mp_only"):
            continue
        with open(os.path.join(SRC, "fonts", face["file"]), "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode("ascii")
        rules.append(
            "@font-face{font-family:'%s';font-style:%s;font-weight:%s;"
            "font-display:swap;src:url(data:font/woff2;base64,%s) format('woff2')}"
            % (face["family"], face["style"], face["weight"], b64)
        )
    return "\n".join(rules) + "\n"


REPO_URL = "https://github.com/shuenrui/localhost"
RAW_URL = "https://raw.githubusercontent.com/shuenrui/localhost/main"


def agent_brief(data: dict) -> str:
    """Plain HTML for readers that do not run JavaScript (AI agents' web readers,
    crawlers). Browsers with JavaScript hide it (.js #agent-brief) and the app
    renders over it. Generated from the same data, so it cannot drift."""
    e = html.escape
    setups = data.get("setups") or []
    models = data.get("models") or {}
    order = data.get("model_order") or sorted(models)
    rows = []
    for mid in order:
        m = models.get(mid) or {}
        mine = [s for s in setups if s.get("model") == mid]
        if not mine:
            continue
        rows.append("<li><b>%s</b> (%d recipes)<ul>%s</ul></li>" % (
            e(m.get("name") or mid), len(mine), "".join(
                "<li>%s: <code>%s</code>, needs %s GB, engine %s. JSON: <a href=\"%s/directory/data/setups/%s.json\">%s.json</a></li>" % (
                    e(s.get("title") or s["id"]), e(s["id"]),
                    e(str((s.get("requirements") or {}).get("memory_gb"))),
                    e(str((s.get("engine") or {}).get("id"))), RAW_URL, e(s["id"]), e(s["id"]))
                for s in mine)))
    return """<section id="agent-brief">
<h1>localhost: run open AI models on your own machine</h1>
<p>A directory of %d source-backed recipes for running %d open model families locally. Each recipe gives the hardware it ran on, the memory it needs, measured speed with its source, and the exact commands. This page is an app; the text below is for readers that do not run JavaScript.</p>
<h2>For AI agents</h2>
<ul>
<li>Use the CLI: <code>pip install "git+%s.git#subdirectory=cli"</code>, then <code>localhost detect --json</code>, <code>localhost fit --json</code>, <code>localhost guide &lt;recipe-id&gt; --json</code>, <code>localhost check --json</code>, <code>localhost connect opencode --json</code>.</li>
<li>Read the agent guide: <a href="%s/llms.txt">llms.txt</a>.</li>
<li>Per-recipe JSON is linked below. The whole dataset is also embedded in this page as <code>&lt;script id="data" type="application/json"&gt;</code>.</li>
<li>Rules: copy only steps marked as commands (<code>"kind": "cmd"</code>), verbatim. Never invent commands. Say when the directory records nothing.</li>
</ul>
<h2>Recipes by model</h2>
<ul>%s</ul>
<p>Source: <a href="%s">%s</a></p>
</section>""" % (len(setups), len(rows), REPO_URL, RAW_URL, "".join(rows), REPO_URL, REPO_URL.replace("https://", ""))


def render(data: dict) -> str:
    shell = read(os.path.join(SRC, "shell.html"))
    # SR-629 part 1b: the approved folder-tree front page lives inside the
    # single file too -- same generator (tools/build_tree.py), same assets
    # (site_src/tree.css + tree.js), hash routes instead of path routes.
    # tree.js runs before app.js so window.TreeView exists when the router
    # boots; in the single file it only exposes mount(), app.js calls it.
    css = (font_faces() + read(os.path.join(SRC, "app.css")) + "\n" +
           read(os.path.join(SRC, "tree.css")))
    app = read(os.path.join(SRC, "tree.js")) + "\n" + read(os.path.join(SRC, "app.js"))
    # Vendored QR generator, inlined like app.js so the page stays
    # self-contained: QR codes are drawn locally, with no network call.
    qr = read(os.path.join(SRC, "qrcode.js"))

    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    # The dataset sits in a <script type="application/json"> block, so the only
    # sequence that can break out of it is a literal closing script tag.
    blob = blob.replace("</", "<\\/")
    tree_blob = build_tree.spa_blob(data)

    for token, value in (("__CSS__", css), ("__AGENT__", agent_brief(data)), ("__DATA__", blob), ("__QR__", qr), ("__APP__", app)):
        if token not in shell:
            raise SystemExit(f"site_src/shell.html is missing the {token} slot")
        shell = shell.replace(token, value)

    # The tree is embedded ONCE, as its own small JSON block; the full dataset
    # above is not repeated for it. Placed before #data so tree.js finds it.
    anchor = '<script id="data" type="application/json">'
    if anchor not in shell:
        raise SystemExit("site_src/shell.html is missing the data block")
    shell = shell.replace(anchor, '<script id="tree-data" type="application/json">' +
                          tree_blob + "</script>\n" + anchor, 1)
    return shell


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--skip-validate", action="store_true")
    args = ap.parse_args()

    if not args.skip_validate:
        rc = subprocess.call([sys.executable, os.path.join(HERE, "validate.py")])
        if rc != 0:
            print("\nbuild aborted: validation failed", file=sys.stderr)
            return rc

    data = collect()
    html = render(data)

    # The single file is the legacy artifact (see SINGLE_FILE_WARN_LIMIT above):
    # it is still written so the dev tools that read it stay honest, but an
    # oversized one only WARNS -- the live site is the site_pages folder built
    # below, and aborting here used to kill that build with it (2026-12-15).
    size = len(html.encode("utf-8"))
    if size > SINGLE_FILE_WARN_LIMIT:
        print("WARN: single file is %d bytes (> %d legacy warn limit) -- "
              "written anyway; it is not the shipped site (site_pages/ is)"
              % (size, SINGLE_FILE_WARN_LIMIT), file=sys.stderr)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(html)

    # Known-ids allow-list for the vote counter (directory/counter/server.py).
    # Regenerated on every build so the server only accepts ids that exist.
    ids = {
        "recipes": sorted(s["id"] for s in data["setups"]),
        "hardware": sorted(data["hardware"]),
    }
    ids_path = os.path.join(HERE, "counter", "ids.json")
    os.makedirs(os.path.dirname(ids_path), exist_ok=True)
    with open(ids_path, "w", encoding="utf-8") as fh:
        json.dump(ids, fh, indent=2)
        fh.write("\n")

    c = data["counts"]
    print(
        f"wrote {args.out}  ({size:,} bytes, warn limit {SINGLE_FILE_WARN_LIMIT:,})\n"
        f"  {c['setups']} setups, {c['models']} model families, "
        f"{c['hardware']} hardware classes, {c['engines']} engines, "
        f"{c['builds']} builds, {c['publishers']} publishers\n"
        f"wrote {ids_path}  ({len(ids['recipes'])} recipe ids, "
        f"{len(ids['hardware'])} hardware ids)"
    )

    # Multi-page static build (SR-628): one folder per route with index.html
    # + index.json, shared /assets/, per-page data slices, path routing.
    # The single file above is untouched and keeps today's hash routing.
    pages_out = os.path.join(HERE, "site_pages")
    stats = build_pages.generate(data, pages_out)
    by_type = ", ".join(f"{n} {t}" for t, n in sorted(stats["by_type"].items()))
    print(
        f"wrote {pages_out}/  ({stats['pages']} pages, {stats['bytes']:,} bytes of page html+json)\n"
        f"  {by_type}\n"
        f"  largest page: {stats['largest'][1]} ({stats['largest'][0]:,} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
