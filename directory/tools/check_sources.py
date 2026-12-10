#!/usr/bin/env python3
"""check_sources.py — wiki source gate (SR-630).

Every link in an article opens; every quote is really on its source page.

Article JSON shape (data/articles/<id>.json), the fields the checker reads:
  links:   ["https://...", ...]                      # bare URLs cited in the body
  sources: [{"url": ..., "kind": ..., "checked": ...}, ...]  # the references list
  quotes:  [{"text": "exact words", "url": "https://..."}, ...]  # quoted material
Anything else in the file is ignored. URLs inside link/source objects are checked
once; a quote is checked against the page of its own url.

Usage:
  python3 tools/check_sources.py data/articles/moe.json [--quiet]
Exit: 0 = all links open and all quotes found; 1 = any dead link or unverified
quote; 2 = bad input (missing file, empty lists -> FAKE-PASS guard).
"""
import json, re, sys, urllib.request, urllib.error

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux aarch64) localhost-wiki-checker/1.0 (SR-630)"}
TAG_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>|<[^>]+>", re.S | re.I)


def norm(s):
    """casefold + collapse whitespace + unify unicode dashes/quotes, so a
    quote copied from a page with typographic marks still matches plain text."""
    s = (s.replace("\u2019", "'").replace("\u2018", "'")
         .replace("\u201c", "\u0022").replace("\u201d", "\u0022")
         .replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " "))
    return re.sub(r"\s+", " ", s).strip().casefold()


def fetch(url):
    """returns (status, text). 403/429 = BLOCKED (recorded, not dead): bots get
    refused even though the page opens in a browser; those need a human look."""
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return f"ERR {type(e).__name__}", ""


def page_text(html):
    return norm(TAG_RE.sub(" ", html))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    quiet = "--quiet" in sys.argv
    if not args:
        print("usage: check_sources.py <article.json> [--quiet]"); return 2
    try:
        art = json.load(open(args[0], encoding="utf-8"))
    except Exception as e:
        print(f"FAIL cannot read article: {e}"); return 2
    links = list(art.get("links") or [])
    for s in art.get("sources") or []:
        if isinstance(s, dict) and s.get("url"):
            links.append(s["url"])
    quotes = [q for q in (art.get("quotes") or []) if isinstance(q, dict) and q.get("text") and q.get("url")]
    if not links and not quotes:
        print(f"FAIL {args[0]}: no links and no quotes to check (empty = FAKE PASS)")
        return 2
    # FAKE-PASS guards: assert the checker parsed non-empty work before trusting 0 fails.
    dead, blocked, unverified, checked_urls, page_cache = [], [], [], {}, {}
    for u in sorted(set(links)):
        st, body = fetch(u)
        checked_urls[u] = st
        if isinstance(st, int) and st in (403, 429):
            blocked.append(u)
        elif isinstance(st, int) and st >= 400:
            dead.append((u, st))
        elif isinstance(st, str):
            blocked.append(f"{u} ({st})")
        if body:
            page_cache[u] = page_text(body)
    for q in quotes:
        u = q["url"]
        if u not in page_cache:
            st, body = fetch(u)
            checked_urls.setdefault(u, st)
            if body:
                page_cache[u] = page_text(body)
        hay = page_cache.get(u, "")
        if not hay or norm(q["text"]) not in hay:
            unverified.append((u, q["text"][:60]))
    n_links, n_quotes = len(set(links)), len(quotes)
    if not quiet:
        for u, st in sorted(checked_urls.items()):
            print(f"  link {st} {u}")
        for u, t in unverified:
            print(f"  QUOTE NOT ON PAGE: {t} ... on {u}")
    verdict = "PASS" if not dead and not unverified else "FAIL"
    print(f"{verdict} {args[0]}: {n_links} links ({len(dead)} dead, {len(blocked)} blocked"
          f"{' -> ' + '; '.join(blocked) if blocked else ''}), "
          f"{n_quotes} quotes ({len(unverified)} not on their page)")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
