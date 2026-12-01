#!/usr/bin/env python3
"""SR-491 / wl224 file pass: for every row the republish audit flagged
stale-republish, decide whether OUR booked FILE actually changed, or only the
repo. `lastModified` is repo-level, so a README edit or a new quant upload would
look identical to a re-quantization.

Method: for each flagged row, list the CURRENT head tree with sizes
(/api/models/<repo>?blobs=true), pick the sibling that matches the booked quant
token, and compare its size with variation.size_gb recorded at booking.
  size-moved    |cur - booked| > 0.5 pct  -> the file itself changed (hard caveat)
  size-match    within 0.5 pct            -> repo moved, our file probably intact
  file-unknown  no sibling matched        -> cannot tell (caveat anyway)

Read-only over data/. Writes intake/wl224-filepass.json.
"""
import json, os, re, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
INTAKE = os.path.join(HERE, "intake")
AUDIT = os.path.join(INTAKE, "wl224-republish-audit.json")
DATA = os.path.join(HERE, "data", "setups")
OUT = os.path.join(INTAKE, "wl224-filepass.json")

if not os.path.exists(AUDIT):
    sys.exit("ABORT: run sr491_republish_audit.py first (no audit report)")
rep = json.load(open(AUDIT))
stale = rep.get("stale_republish") or []
if not stale:
    sys.exit("ABORT: 0 stale rows in the audit - nothing to file-check (fake-clean guard)")
print("flagged rows:", len(stale))

QUANT_TOKEN = {"q4-k-m": "Q4_K_M", "q4_k_m": "Q4_K_M", "gguf-q4": "Q4_K_M", "iq3-s": "IQ3_S",
               "iq1-s": "IQ1_S", "mxfp4": "MXFP4", "q2-k-xl": "Q2_K_XL", "q4-k-xl": "Q4_K_XL",
               "q4_0": "Q4_0", "bf16": "BF16", "q4-k-s": "Q4_K_S", "q8-0": "Q8_0"}

results = []
for row in stale:
    repo = row["repo"]
    d = json.load(open(os.path.join(DATA, row["file"])))
    v = d.get("variation") or {}
    q = (v.get("quant") or "").lower()
    token = QUANT_TOKEN.get(q) or q.replace("-", "_").upper()
    url = "https://huggingface.co/api/models/%s?blobs=true" % repo
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "sr491-directory-audit"})
        api = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    except Exception as e:
        results.append({"file": row["file"], "repo": repo, "verdict": "api-fail", "err": str(e)[:120]})
        time.sleep(3); continue
    sibs = [s for s in (api.get("siblings") or [])]
    cands = [s for s in sibs if token and token in (s.get("rfilename") or "").upper()
             and (s.get("size") or 0) > 1e9]
    booked_gb = v.get("size_gb")
    rec = {"file": row["file"], "repo": repo, "booked_rev": (row.get("revision") or "")[:8],
           "head": (api.get("sha") or "")[:8], "lastModified": (api.get("lastModified") or "")[:10],
           "quant_token": token, "booked_gb": booked_gb,
           "candidates": [(s["rfilename"], s.get("size")) for s in cands][:6]}
    if not cands:
        rec["verdict"] = "file-unknown"
    else:
        # the biggest matching sibling is the main weight file
        c = max(cands, key=lambda s: s.get("size") or 0)
        cur_gb = round((c.get("size") or 0) / 1e9, 2)
        rec["picked"] = c["rfilename"]; rec["current_gb"] = cur_gb
        if booked_gb:
            delta = abs(cur_gb - booked_gb) / booked_gb * 100.0
            rec["delta_pct"] = round(delta, 2)
            rec["verdict"] = "size-moved" if delta > 0.5 else "size-match"
        else:
            rec["verdict"] = "no-booked-size"
    results.append(rec)
    print("%-58s %-13s booked %s GB -> head %s GB %s" % (
        row["file"], rec["verdict"], booked_gb, rec.get("current_gb", "?"),
        ("(%s pct)" % rec["delta_pct"]) if "delta_pct" in rec else ""))
    time.sleep(3)

json.dump({"tool": "sr491_republish_filepass.py", "run": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "n": len(results), "results": results}, open(OUT, "w"), indent=1)
tally = {}
for r in results:
    tally[r["verdict"]] = tally.get(r["verdict"], 0) + 1
print("TALLY:", json.dumps(tally))
print("report ->", os.path.relpath(OUT, HERE))
