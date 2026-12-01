#!/usr/bin/env python3
"""wl241_negtest: prove every guard in wl241_book_vllm_mtp.py can actually fail (wl229 rule).

Each case runs the builder against a FRESH copy of data/ (wl240: a shared sandbox gets contaminated
by its own positive apply) and asserts BOTH the exit code and the ABORT TEXT naming the intended
guard. A case whose abort comes from a different guard is a FAIL, not a pass.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BUILDER = os.path.join(HERE, "wl241_book_vllm_mtp.py")
REAL = os.path.join(HERE, "data")
NEWROW = "qwen36-27b-fp8-vllm-mtp3-spark-2026-12"
FORUMROW = "qwen36-27b-fp8-vllm-mtp3-spark"

# (name, env, expect_rc, expect_substring)
CASES = [
    ("positive", {}, 0, None),
    ("M1-idempotent", {"_PRE": "apply"}, 1, "M1 new row already exists"),
    ("M2-repo", {"NEG": "repo"}, 1, "M2 "),
    ("M3-health", {"NEG": "health"}, 1, "M3 "),
    ("M4-digest", {"NEG": "digest"}, 1, "M4 boots ran different images"),
    ("M4-cmd", {"NEG": "cmd"}, 1, "M4 port-stripped commands differ"),
    ("M5-nodraft", {"NEG": "nodraft"}, 1, "M5 the boot command carries no"),
    ("M5-flagdiff", {"NEG": "flagdiff"}, 1, "M5 with the speculative config removed"),
    ("M7-badkind", {"BADKIND": "1"}, 1, "M7 "),
    ("M7-emptyrun", {"NEG": "empty-run"}, 1, "M7 an MTP boot returned empty visible"),
    ("M7-emptclaim", {"NEG": "empties-claim"}, 1, "M7 an MTP boot returned empty visible"),
    ("M9-stale", {"NEG": "stale"}, 1, "M9 "),
    ("M10-hideout", {"NEG": "hide-outlier"}, 1, "M10 cell summ_8k ships a pair"),
    ("M11-badid", {"NEG": "badid"}, 1, "M11 two measurements share an id"),
    ("PARTB-clobber", {"NEG": "clobber"}, 1, "PART B field status"),
    ("PARTB-idempotent", {"_PRE": "apply", "_RMROW": NEWROW}, 1, "PART B the forum row"),
]

fails = []
root = tempfile.mkdtemp(prefix="wl241-neg-")
for name, env, wrc, wsub in CASES:
    data = os.path.join(root, name, "data")
    shutil.copytree(REAL, data)
    pre = env.pop("_PRE", None)
    rm = env.pop("_RMROW", None)
    e = dict(os.environ, DATA_OVERRIDE=data)
    e.update(env)
    if pre == "apply":  # build once for real, then mutate so the second run must abort on the guard
        pr = subprocess.run([sys.executable, BUILDER], env=e, capture_output=True, text=True)
        if pr.returncode != 0:
            fails.append((name, "pre-apply must succeed before the case can be tested",
                          (pr.stdout + pr.stderr)[-200:]))
        p0 = os.path.join(data, "setups", NEWROW + ".json")
        if os.path.isfile(p0):
            os.remove(p0) if rm == NEWROW else None
    if rm:
        p = os.path.join(data, "setups", rm + ".json")
        if os.path.isfile(p):
            os.remove(p)
    for f in (os.path.join(data, "setups", NEWROW + ".json"),):
        if name == "M1-idempotent" and not os.path.isfile(f):
            fails.append((name, "sandbox input missing: the positive apply never landed",
                          os.path.exists(f)))
    r = subprocess.run([sys.executable, BUILDER], env=e, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    ok = (r.returncode == wrc)
    if wsub and wsub not in out:
        ok = False
    if wrc == 0:
        rp = os.path.join(data, "setups", NEWROW + ".json")
        if not os.path.isfile(rp):
            ok = False
            out += " ROW-NOT-WRITTEN"
        else:
            d = json.load(open(rp))
            cells = {m["metric"]: m for m in d["measurements"]}
            if len(d["measurements"]) != 6 or d["status"] != "measured":
                ok = False
                out += f" ROW-SHAPE {len(d['measurements'])} {d['status']}"
            if not all(2 <= m["n"] <= 3 for m in d["measurements"] if m["metric"].startswith("decode")):
                ok = False
                out += " BAD-N"
            print("  positive cells:",
                  [(m["id"], m["metric"], m["value"], m["n"]) for m in d["measurements"]])
    if name == "M1-idempotent":
        forum = json.load(open(os.path.join(data, "setups", FORUMROW + ".json")))
        if not any("OUR BOX MEASURED BOTH CELLS" in c for c in forum["caveats"]):
            fails.append((name, "the apply pass did not rewrite the forum caveat", ""))
    print(("PASS " if ok else "FAIL ") + name + " rc=" + str(r.returncode) +
          (" | want " + repr(wsub) if wsub else "") +
          ("" if ok else " | got: " + out.strip().replace("\n", " / ")[-260:]))
    if not ok:
        fails.append((name, wsub, out.strip()[-200:]))

print("\nSANDBOX", root)
print("NEGTEST", "ALL PASS" if not fails else f"{len(fails)} FAILURES: {fails}")
sys.exit(1 if fails else 0)
