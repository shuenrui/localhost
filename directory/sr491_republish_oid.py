#!/usr/bin/env python3
"""SR-491 / wl224 OID PASS - byte-level proof of whether the booked file changed.

Why this exists: the republish audit flags a row when the repo head moved after
the booking date, but `lastModified` is REPO-level: a README edit or a new quant
upload looks the same as a re-quantization. The first follow-up (size vs
variation.size_gb) was itself weak, because size_gb is sometimes a REPRESENTATIVE
number ("Dynamic UD quants; size shown is the Q4-class representative"), not the
booked file size - it would have mis-called unsloth/Qwen3.8-27B-GGUF.

So compare the real thing: HF's tree API returns, per file, `size` and the LFS
`oid` (sha256). Diff the booked revision against the current head and name the
files that actually changed.

    GET https://huggingface.co/api/models/<repo>/tree/<rev>

Positive control (built in): ggml-org/Qwen3.8-27B-GGUF must come out
file-changed for Qwen3.8-27B-Q4_K_M.gguf with oid c600de03... -> d15d4b6d...,
because that is what we proved on disk and by behaviour (3 pinned boots, code
24.0/24.12/24.39 vs 27.38/27.66 on the head file). If the script cannot
reproduce that, the script is broken and it exits nonzero.

Read-only over data/. Writes intake/wl224-oidpass.json.
"""
import json, os, re, sys, time, urllib.request, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
INTAKE = os.path.join(HERE, "intake")
AUDIT = os.path.join(INTAKE, "wl224-republish-audit.json")
DATA = os.path.join(HERE, "data", "setups")
OUT = os.path.join(INTAKE, "wl224-oidpass.json")
SLEEP = 3.0
KNOWN_OID = ("c600de03", "d15d4b6d")   # booked -> head, proved on disk 1 Dec

if not os.path.exists(AUDIT):
    sys.exit("ABORT: no audit report; run sr491_republish_audit.py")
stale = (json.load(open(AUDIT)).get("stale_republish") or [])
if len(stale) != 9:
    print("NOTE: stale rows = %d (this run expected 9; the audit is the source of truth)" % len(stale))
if not stale:
    sys.exit("ABORT: 0 stale rows - nothing to check (fake-clean guard)")

tree_cache = {}


def api(url):
    req = urllib.request.Request(url, headers={"User-Agent": "sr491-directory-audit"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read().decode())


def tree(repo, rev):
    key = repo + "@" + (rev or "HEAD")
    if key in tree_cache:
        return tree_cache[key]
    for attempt in range(3):
        try:
            out = {}
            cursor = ""
            for _page in range(8):   # 8 x 1000 files is far above any repo here
                u = "https://huggingface.co/api/models/%s/tree/%s" % (repo, rev or "main")
                if cursor:
                    u += "?cursor=" + urllib.parse.quote(cursor)
                d = api(u)
                for e in d:
                    if e.get("type") != "file":
                        continue
                    out[e["path"]] = (e.get("size") or 0, ((e.get("lfs") or {}).get("oid") or e.get("oid") or ""))
                nx = None
                # link-header pagination is not exposed by the JSON body; a non-list/short page ends it
                if not isinstance(d, list) or len(d) < 1000:
                    nx = "end"
                if nx:
                    break
            tree_cache[key] = out
            time.sleep(SLEEP)
            return out
        except Exception as e:
            err = str(e)
            if attempt == 2:
                tree_cache[key] = None
                print("  tree FAIL %s@%s %s" % (repo, (rev or "")[:8], err[:80]))
            time.sleep(5)
    return None


results = []
only = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--only=")), None)
if only:
    stale = [r for r in stale if only in r["file"]]
    print("ONLY mode: %d row(s) selected" % len(stale))
for row in stale:
    d = json.load(open(os.path.join(DATA, row["file"])))
    v = d.get("variation") or {}
    repo = row["repo"]
    booked = row["revision"] or ""
    cmd = str((d.get("run") or {}).get("command") or "")
    head = row["head"] or "main"
    m = re.search(r"(?:-hf|--model)\s+(\S+)", cmd)
    arg = m.group(1) if m else ""
    if ":" in arg:
        raw = arg.split(":")[-1].upper()
    else:
        # a `-m path/Model-Q4_K_M.gguf` recipe names the FILE, not a repo:QUANT pair.
        mm = re.search(r"-m\s+(\S+\.gguf)", cmd)
        if mm:
            base = os.path.basename(mm.group(1)).upper().replace("-", "_")
            q = re.search(r"((?:UD|IQ|Q)\d[A-Z0-9_]*)\.GGUF$", base)
            raw = q.group(1) if q else (v.get("quant") or "").upper()
        else:
            raw = (v.get("quant") or "").upper()
    qtok = raw.replace("-", "_")   # HF filenames use hyphens inside the quant token
    A = tree(repo, booked)
    B = tree(repo, head)
    rec = {"file": row["file"], "repo": repo, "booked_rev": booked[:10], "head": head[:10],
           "quant_hint": qtok}
    if not A or not B:
        rec["verdict"] = "tree-api-fail"
        results.append(rec); print("%-58s %s" % (row["file"], rec["verdict"])); continue
    changed, added, removed = [], [], []
    for p in sorted(set(A) | set(B)):
        if p in A and p in B:
            if A[p][1] != B[p][1] or A[p][0] != B[p][0]:
                changed.append((p, A[p], B[p]))
        elif p in A:
            removed.append(p)
        else:
            added.append(p)
    tok = qtok.upper()
    # the MAIN weight file, not a draft / vision projector
    def is_main(p):
        b = os.path.basename(p).upper().replace("-", "_")
        return tok in b and not re.match(r"^(MTP|DFLASH|MMPROJ|EAGLE|DRAFT)", b) and "MMPROJ" not in b
    hit = [c for c in changed if is_main(c[0])]
    shardA = sum(s for p, (s, _) in A.items() if p.endswith(".safetensors"))
    shardB = sum(s for p, (s, _) in B.items() if p.endswith(".safetensors"))
    rec.update({"n_changed": len(changed), "n_added": len(added), "n_removed": len(removed),
                "changed_main": [c[0] for c in hit],
                "changed_other": [c[0] for c in changed if c[0] not in hit][:8],
                "safetensors_gb": [round(shardA / 1e9, 2), round(shardB / 1e9, 2)]})
    if hit:
        rec["verdict"] = "file-changed"
        c = hit[0]
        rec["oid"] = [c[1][1][:12], c[2][1][:12]]
        rec["size"] = [c[1][0], c[2][0]]
    elif changed:
        rec["verdict"] = "other-files-changed"
    elif added or removed:
        rec["verdict"] = "files-added-or-removed"
    else:
        rec["verdict"] = "file-same"
    results.append(rec)
    print("%-58s %-22s changed=%d main=%s %s" % (row["file"], rec["verdict"], len(changed),
          (rec.get("changed_main") or ["-"])[0], rec.get("oid", "")))

merged = results
if only and os.path.exists(OUT):
    prev = json.load(open(OUT)).get("results") or []
    sel = {r["file"] for r in results}
    merged = [r for r in prev if r["file"] not in sel] + results
    print("MERGED into existing report: replaced %d, kept %d" % (len(sel), len(merged) - len(sel)))
tally = {}
for r in merged:
    tally[r["verdict"]] = tally.get(r["verdict"], 0) + 1
json.dump({"tool": "sr491_republish_oid.py", "run": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "tally": tally, "results": merged}, open(OUT, "w"), indent=1)
print("TALLY:", json.dumps(tally))

# ---- positive control: the known truth must be reproduced ----
g = [r for r in results if "ggmlorg" in r["file"]]
if only:
    print("CONTROL-SKIPPED (only-mode rerun of %s; the full-run control passed 1 Dec 17:5x)" % only)
    print("report ->", os.path.relpath(OUT, HERE))
    sys.exit(0)
if not g:
    sys.exit("CONTROL FAIL: ggml-org row absent from the audit")
ok = g[0].get("verdict") == "file-changed" and g[0].get("changed_main") == ["Qwen3.8-27B-Q4_K_M.gguf"] \
    and g[0]["oid"][0].startswith(KNOWN_OID[0]) and g[0]["oid"][1].startswith(KNOWN_OID[1])
print(("CONTROL-OK " if ok else "CONTROL-FAIL ") + "ggml-org booked %s -> head %s (want %s -> %s)"
      % (g[0].get("oid", ["?", "?"])[0], g[0].get("oid", ["?", "?"])[1], KNOWN_OID[0], KNOWN_OID[1]))
if not ok:
    sys.exit(4)
print("report ->", os.path.relpath(OUT, HERE))
