#!/usr/bin/env python3
"""SR-491 / wl224: audit every status:measured box row whose checkpoint repo was
re-published AFTER we measured it.

Why: on 1 Dec the ggml-org/Qwen3.8-27B-GGUF row showed code 24.94 (26 Oct) vs
27.5 (1 Dec) on the SAME card command. Three pinned boots of the OLD snapshot
(blob 18,973,870,528 B) reproduced 24.0 / 24.12 / 24.39 on build 12035, so the
move is the MODEL FILE (repo head moved 26 Oct a316ea52 -> 12 Nov c1869413,
+430 MB re-quant), not the llama.cpp build. A `repo:QUANT` string is NOT a
stable identifier: a repo owner can swap the weights under a booked row.

This script is READ-ONLY over data/. It calls the HF API once per distinct
checkpoint repo (cached to intake/hf_repo_index.json), sleeps 3 s between calls
(unauthenticated 429 risk), classifies each row, and writes one report:

    intake/wl224-republish-audit.json

Verdicts per row:
    pinned-current   booked revision == current head sha
    stale-republish  booked revision != head sha AND repo lastModified > booking date
    moved-early      head moved but lastModified is NOT after the booking date (ambiguous)
    unbooked-rev     no revision recorded -> lastModified vs booking date only
    not-hf           checkpoint is an ollama tag / URL / non-HF id (no API check)
    api-unknown      API call failed

Guards (wl89 / wl91 family):
  - sha256 list of every data/ file frozen BEFORE the run; verified UNCHANGED after.
  - the report path is excluded from the guard list (our own output).
  - --selftest must PASS a positive (fake lastModified after booking -> flagged)
    and a negative (lastModified before booking -> NOT flagged), and must fail on
    an empty input; the script exits nonzero if any fixture misbehaves.
  - a total of 0 audited rows is an error, never a clean pass.

usage:
    python3 sr491_republish_audit.py            # real audit (network)
    python3 sr491_republish_audit.py --selftest # offline fixtures only
    python3 sr491_republish_audit.py --offline  # classify with cached index only
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "setups")
INTAKE = os.path.join(HERE, "intake")
INDEX = os.path.join(INTAKE, "hf_repo_index.json")
REPORT = os.path.join(INTAKE, "wl224-republish-audit.json")
SLEEP = 3.0
HF_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")


def die(msg, code=1):
    print("ABORT: " + msg)
    sys.exit(code)


def sha_list():
    """sha256 of every file under data/ (our untouched-file guard)."""
    out = subprocess.run("cd %s && find data -type f -name '*.json' -print0 | sort -z | xargs -0 sha256sum"
                         % HERE, shell=True, capture_output=True, text=True)
    if out.returncode != 0:
        die("sha guard list failed: " + out.stderr[:200])
    return out.stdout


def rows():
    files = sorted(os.listdir(DATA))
    res = []
    for fn in files:
        if not fn.endswith(".json"):
            continue
        d = json.load(open(os.path.join(DATA, fn)))
        if d.get("status") != "measured":
            continue
        v = d.get("variation") or {}
        dates = sorted({str(m.get("date")) for m in (d.get("measurements") or [])
                        if m.get("provenance") == "box" and m.get("date")})
        res.append({
            "file": fn,
            "id": d.get("id"),
            "repo": v.get("checkpoint"),
            "revision": v.get("revision"),
            "size_gb": v.get("size_gb"),
            "quant": v.get("quant"),
            "format": v.get("format"),
            "booked_first": dates[0] if dates else None,
            "booked_last": dates[-1] if dates else None,
            "engine": (d.get("engine") or {}).get("id"),
            "n_box": len(dates),
        })
    return res


def fetch_repo(repo, cache):
    if repo in cache:
        return cache[repo]
    url = "https://huggingface.co/api/models/" + repo
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sr491-directory-audit"})
            with urllib.request.urlopen(req, timeout=25) as r:
                d = json.loads(r.read().decode())
            cache[repo] = {"ok": True, "sha": d.get("sha"), "lastModified": d.get("lastModified"),
                           "family": d.get("family"), "n_siblings": len(d.get("siblings") or [])}
            return cache[repo]
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            code = getattr(e, "code", None)
            if code == 401 or code == 404:
                cache[repo] = {"ok": False, "err": "http-%s" % code}
                return cache[repo]
            time.sleep(5 * (attempt + 1))
    cache[repo] = {"ok": False, "err": "network"}
    return cache[repo]


def classify(row, info):
    """Pure function - this is what the selftest pins down."""
    repo = row.get("repo") or ""
    if not HF_RE.match(repo):
        return "not-hf", "checkpoint is not an HF repo id"
    if info is None:
        return "offline", "no cached index entry"
    if not info.get("ok"):
        return "api-unknown", str(info.get("err"))
    head = info.get("sha") or ""
    booked = row.get("revision") or ""
    lm = (info.get("lastModified") or "")[:10]
    bk = row.get("booked_last") or row.get("booked_first") or ""
    touched_after = bool(lm and bk and lm > bk)
    if booked and head and (booked == head or (len(booked) >= 8 and head.startswith(booked))):
        return "pinned-current", "booked revision is still head"
    if not bk:
        return "no-booking-date", "row carries no box measurement date; booked %s -> head %s" % (
            booked[:8] or "?", head[:8] or "?")
    if booked and head and booked != head:
        return ("stale-republish" if touched_after else "moved-early"), \
               "booked %s -> head %s, lastModified %s vs booked %s" % (booked[:8], head[:8], lm, bk)
    return "unbooked-rev", "no revision recorded; lastModified %s vs booked %s -> %s" % (
        lm, bk, "moved after booking" if touched_after else "no later touch")


def selftest():
    """Fixtures built from a REAL row shape. Must fail on a broken classifier."""
    base = {"repo": "acme/Foo-GGUF", "revision": "a" * 40, "booked_last": "2026-10-26"}
    pos = dict(base)                                     # head moved AFTER booking -> stale
    info_pos = {"ok": True, "sha": "b" * 40, "lastModified": "2026-11-12T11:11:44.000Z"}
    neg = dict(base)                                     # head moved but BEFORE booking -> not stale
    info_neg = {"ok": True, "sha": "b" * 40, "lastModified": "2026-10-01T00:00:00.000Z"}
    same = dict(base)                                    # booking before a later head? revision==head
    info_same = {"ok": True, "sha": "a" * 40, "lastModified": "2026-11-12T11:11:44.000Z"}
    nohf = {"repo": "ollama:gpt-oss:20b", "revision": "x", "booked_last": "2026-10-25"}
    norev = {"repo": "acme/Foo-GGUF", "revision": None, "booked_last": "2026-11-30"}
    cases = [
        (pos, info_pos, "stale-republish"),
        (neg, info_neg, "moved-early"),
        (same, info_same, "pinned-current"),
        (nohf, None, "not-hf"),
        (norev, info_pos, "unbooked-rev"),
    ]
    fails = 0
    for row, info, want in cases:
        got, note = classify(row, info)
        ok = got == want
        print(("PASS " if ok else "FAIL ") + "fixture -> %s (want %s) | %s" % (got, want, note))
        fails += 0 if ok else 1
    # negative control on the harness itself: an empty audit must be caught
    if len(rows()) == 0:
        print("FAIL empty-rows-not-caught")
        fails += 1
    # prove the flag really turns on a fake lastModified: same row, two dates
    late = dict(base); late["booked_last"] = "2026-01-01"
    if classify(late, info_pos)[0] != "stale-republish":
        print("FAIL fake-lastModified-not-flagged")
        fails += 1
    if fails:
        die("SELFTEST FAILED (%d)" % fails, 2)
    print("SELFTEST OK (%d fixtures + 1 negative control)" % len(cases))
    return 0


def main():
    offline = "--offline" in sys.argv
    if "--selftest" in sys.argv:
        return selftest()
    os.makedirs(INTAKE, exist_ok=True)
    frozen = sha_list()
    cache = json.load(open(INDEX)) if os.path.exists(INDEX) else {}
    R = rows()
    if not R:
        die("0 measured rows read - a header-only audit is a FAKE PASS")
    hf = sorted({r["repo"] for r in R if r["repo"] and HF_RE.match(r["repo"])})
    print("rows %d | distinct HF repos %d | %.0f s of sleeps" % (len(R), len(hf), SLEEP * len(hf)))
    for i, repo in enumerate(hf):
        if repo in cache and cache[repo].get("ok"):
            continue
        if offline:
            continue
        fetch_repo(repo, cache)
        if i < len(hf) - 1:
            time.sleep(SLEEP)
    json.dump(cache, open(INDEX, "w"), indent=1, sort_keys=True)
    out = []
    for r in R:
        info = cache.get(r["repo"]) if r["repo"] and HF_RE.match(r["repo"]) else None
        verdict, note = classify(r, info)
        out.append(dict(r, verdict=verdict, note=note, head=(info or {}).get("sha"),
                        last_modified=(info or {}).get("lastModified")))
    tally = {}
    for o in out:
        tally[o["verdict"]] = tally.get(o["verdict"], 0) + 1
    stale = [o for o in out if o["verdict"] == "stale-republish"]
    report = {"tool": "sr491_republish_audit.py", "run": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "n_rows": len(out), "tally": tally, "stale_republish": stale, "rows": out}
    json.dump(report, open(REPORT, "w"), indent=1)
    print("TALLY: " + json.dumps(tally))
    print("STALE ROWS (%d):" % len(stale))
    for o in stale:
        print("  %-58s booked %s rev %s -> head %s (%s)" % (
            o["file"], o["booked_last"], (o["revision"] or "?")[:8], (o["head"] or "?")[:8], o["last_modified"][:10]))
    if sha_list() != frozen:
        die("data/ changed during a READ-ONLY audit", 3)
    print("GUARD-OK data/ untouched; report -> " + os.path.relpath(REPORT, HERE))
    if len(stale) == 0:
        print("NOTE: zero stale rows - verify at least one known-stale row is present "
              "(ggml-org/Qwen3.8-27B-GGUF must be stale) before believing this.")
        if not any("ggmlorg" in o["file"] for o in out):
            die("expected ggmlorg row missing")
        gv = [o for o in out if "ggmlorg" in o["file"]]
        if not any(o["verdict"] == "stale-republish" for o in gv):
            die("ggml-org row is NOT flagged stale - the classifier is broken for the known case", 4)
    return 0


if __name__ == "__main__":
    sys.exit(main())
