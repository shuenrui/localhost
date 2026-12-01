#!/usr/bin/env python3
"""SR-491 / wl224: write the stale-republish caveats into the 9 measured rows the
audit flagged, from the byte-level evidence in intake/wl224-oidpass.json.

Rule being applied (wl224): a row whose checkpoint repo was re-published after
the measurement gets an explicit caveat, never a silent re-run.

Guards:
  - sha256 of every file under data/ frozen BEFORE; only the named rows may differ AFTER.
  - idempotent: skip a row whose caveats already carry the token "wl224 audit"
    (the token is taken from the caveat TEXT, per wl218c rule (c)).
  - format-safe: re-serialize with the file's own indent / ensure_ascii / trailing
    newline, then assert the diff is <= 3 removed lines per row (a whole-file
    reformat aborts the run instead of shipping a 400-line diff).
usage: python3 sr491_wl224_caveats.py [--dry]
"""
import glob, hashlib, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "setups")
OID = os.path.join(HERE, "intake", "wl224-oidpass.json")
TOKEN = "wl224 audit"
DRY = "--dry" in sys.argv

if not os.path.exists(OID):
    sys.exit("ABORT: no oidpass report")
oid = {r["file"]: r for r in json.load(open(OID))["results"]}
if len(oid) != 9:
    sys.exit("ABORT: oidpass has %d rows, expected 9" % len(oid))

# ---- the classified verdicts (oidpass + manual read of the changed path lists) ----
# file-changed = the exact weight file we booted has a different sha256 at head.
FILE_CHANGED = {"qwen38-27b-ggmlorg-gguf-llamacpp-mtp-spark.json": {
    "main": "Qwen3.8-27B-Q4_K_M.gguf", "bytes": "18,973,870,528 -> 19,403,684,480",
    "extra": " Behavioural proof on this box: three boots of the pinned Oct file gave code "
             "24.00 / 24.12 / 24.39 tok/s while two boots of the current-head file gave 27.38 / 27.66 "
             "(+14 pct) on the SAME llama.cpp build 12035, so the 26 Oct vs 1 Dec gap is the weights, "
             "not the engine build (queue/results/wl189-q3827oldf1-2-3.json vs wl189-q3827ggufm2-3.json)."},
    "qwen38-27b-unsloth-gguf-llamacpp.json": {
    "main": "Qwen3.8-27B-UD-Q4_K_M.gguf", "bytes": "16,464,440,224 -> 16,564,259,744",
    "extra": " The size shown in this entry (17.6 GB) was a representative Q4-class figure, not the "
             "booked file size; the booked file itself is 16.46 GB. No behaviour check run on this lineage yet."},
    # ccore: the -m form left the automatic token matcher on the quant label, so the booked
    # file landed in changed_other. Read by hand 1 Dec: it IS the booked file, sha moved.
    "qwen3-5-4b-glb-3d-coder-q4-k-m-llama-cpp-spark.json": {
    "main": "Qwen3.5-4B-GLB-3D-Coder-Q4_K_M.gguf", "bytes": "AUTO",
    "extra": " Also 13 new files were added to the repo after our run. Our 5-of-6 scout score describes "
             "the 4 Nov commit, not today's download."}}
DOC_ONLY = ["gpt-oss-120b-mxfp4-llamacpp.json", "gpt-oss-20b-mxfp4-llamacpp.json",
            "minicpm-v-47-q4gguf-llamacpp-spark.json", "nemotron-3-5-bolt-74b-a9b-24gb-vllm.json",
            "nemotron-3-5-super-vl-nvfp4-vllm-dgx-spark.json"]
UNRESOLVABLE = ["lfm25-24b-a2b-q4gguf-llamacpp-spark.json"]

NAMES = set(FILE_CHANGED) | set(DOC_ONLY) | set(UNRESOLVABLE)
missing = NAMES ^ set(oid)
if missing:
    sys.exit("ABORT: name set does not match the report: %s" % missing)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def caveat(fn, r):
    if fn in FILE_CHANGED:
        c = FILE_CHANGED[fn]
        bytes_txt = ("%s -> %s" % ("{:,}".format(r["size"][0]), "{:,}".format(r["size"][1]))) \
            if c["bytes"] == "AUTO" and r.get("size") else c["bytes"]
        return ("Re-published after measurement (wl224 audit, 2026-12-01): the Hugging Face repo moved "
                "after we booted it and the exact weight file changed underneath us - %s sha256 %s -> %s "
                "(%s bytes). The numbers here describe snapshot %s, NOT what `%s` downloads today; "
                "`repo:QUANT` is not a stable identifier.%s Evidence: directory/intake/wl224-oidpass.json."
                % (c["main"], (r.get("oid") or ["?", "?"])[0], (r.get("oid") or ["?", "?"])[1], bytes_txt,
                   r["booked_rev"], r["repo"], c["extra"]))
    if fn in DOC_ONLY:
        ch = ", ".join(r.get("changed_other") or []) or "non-weight files"
        return ("Repo touched after measurement (wl224 audit, 2026-12-01): only %s differ between the "
                "booked snapshot %s and the current head - the weight file we booted is byte-identical "
                "at head (same LFS sha256), so the recorded numbers still describe a downloadable file. "
                "Evidence: directory/intake/wl224-oidpass.json." % (ch, r["booked_rev"]))
    return ("Booked snapshot %s cannot be resolved from the Hugging Face API any more (HTTP 404 during the "
            "wl224 audit, 2026-12-01) and the repo head moved after our run, so we cannot prove the weight "
            "file we measured is still available unchanged. Treat these numbers as pinned to a commit we can "
            "no longer fetch. Evidence: directory/intake/wl224-oidpass.json." % r["booked_rev"])


before = {p: sha(p) for p in glob.glob(os.path.join(DATA, "*.json"))}
touched, skipped, edits = [], [], []
import difflib
for fn in sorted(NAMES):
    p = os.path.join(DATA, fn)
    raw = open(p, encoding="utf-8").read()
    ends_nl = raw.endswith("\n")
    d = json.loads(raw)
    cav = d.get("caveats") or []
    if any(TOKEN in c for c in cav):
        skipped.append(fn); continue
    text = caveat(fn, oid[fn])
    old_lines = raw.splitlines()
    d["caveats"] = cav + [text]
    d["updated"] = "2026-12-01"
    # the shipped files are inconsistent: some store non-ASCII as \uXXXX escapes.
    # Match whatever the file already does, or the diff is a whole-file re-encode.
    esc = "\\u" in raw
    new = json.dumps(d, indent=2, ensure_ascii=esc) + ("\n" if ends_nl else "")
    # format proof: the edit must be small
    diff = list(difflib.unified_diff(old_lines, new.splitlines(), lineterm=""))
    removed = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
    added = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
    if removed > 4 or added > 8:
        print("DIAG %s diff:" % fn)
        for l in diff[:24]:
            print("   " + l[:170])
        sys.exit("ABORT %s: reformat detected (-%d +%d lines) - nothing was written"
                 % (fn, removed, added))
    edits.append((p, new, fn, removed, added))
    print("PLANNED %-56s diff -%d +%d" % (fn, removed, added))
# PHASE 2: write only after every row passed the shape proof (no partial apply)
for p, new, fn, removed, added in edits:
    if not DRY:
        open(p, "w", encoding="utf-8").write(new)
    touched.append(fn)
    print("CAVEAT %-56s %s" % (fn, "written" if not DRY else "dry"))
print("touched %d | already-caveated %s" % (len(touched), skipped or "none"))

if DRY:
    sys.exit(0)
after = {p: sha(p) for p in glob.glob(os.path.join(DATA, "*.json"))}
bad = [os.path.basename(p) for p in before if after.get(p) != before[p] and os.path.basename(p) not in touched]
if bad:
    sys.exit("ABORT: rows changed that were not named: %s" % bad)
untouched = len(before) - len(touched)
print("GUARD-OK %d other data files byte-identical, %d rows edited" % (untouched, len(touched)))
