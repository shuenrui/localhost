#!/usr/bin/env python3
"""wl239_negtest.py — prove the booking builder's guards actually fire, in a sandbox copy,
before touching the real data (a guard that cannot fail is a fake pass, wl229/wl238 pattern)."""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SB = "/tmp/wl239_sandbox"
DATA = os.path.join(SB, "data")
B = os.path.join(HERE, "wl239_book_bf16head_nodraft.py")
NEWID = "qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12"
DRAFTS = ["qwen38-27b-nvfp4-bf16head-sglang-mtp",
          "qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12",
          "qwen38-27b-nvfp4-bf16head-sglang-dspark-public-2026-12"]
results = []


def run(neg=""):
    env = dict(os.environ, DATA_OVERRIDE=DATA, NEG=neg)
    p = subprocess.run([sys.executable, B], env=env, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr)


def reset():
    if os.path.exists(SB):
        shutil.rmtree(SB)
    os.makedirs(SB)
    shutil.copytree(os.path.join(HERE, "data"), DATA)


# ---- negative cases: each must ABORT with the named guard ----
CASES = [("repo", "N2"), ("health", "N3"), ("digest", "N4"), ("stale", "N9")]
for neg, want in CASES:
    reset()
    rc, out = run(neg)
    ok = rc != 0 and ("ABORT" in out) and (want in out)
    results.append((f"NEG={neg} -> abort {want}", ok, out.strip().splitlines()[-1][:140] if out else ""))

# ---- positive: clean run writes the row + 3 pointers ----
reset()
rc, out = run("")
newp = os.path.join(DATA, "setups", NEWID + ".json")
if rc != 0 or not os.path.isfile(newp):
    print(out[-2000:])
    sys.exit("FAIL positive run did not write the row")
row = json.load(open(newp))
dec = [m for m in row["measurements"] if str(m["metric"]).startswith("decode")]
results.append(("positive: row written with 4 decode + 2 ttft cells",
                len(dec) == 4 and len(row["measurements"]) == 6, f"{len(row['measurements'])} cells"))
results.append(("positive: every decode cell n=2, provenance box, stat median",
                all(m["n"] == 2 and m["provenance"] == "box" and m["stat"] == "median" for m in dec), ""))
after = {sid: json.load(open(os.path.join(DATA, "setups", sid + ".json"))) for sid in DRAFTS}
orig = {sid: json.load(open(os.path.join(HERE, "data", "setups", sid + ".json"))) for sid in DRAFTS}
appendok = True
for sid in DRAFTS:
    if len(after[sid]["caveats"]) != len(orig[sid]["caveats"]) + 1:
        appendok = False
    for c in orig[sid]["caveats"]:
        if c not in after[sid]["caveats"]:
            appendok = False
    for k in orig[sid]:
        if k != "caveats" and json.dumps(orig[sid][k], sort_keys=True) != json.dumps(after[sid][k], sort_keys=True):
            appendok = False
results.append(("positive: the 3 draft rows are append-only (caveat +1, all else identical)", appendok, ""))

# ---- idempotence: a second clean run must ABORT on N1 ----
rc2, out2 = run("")
results.append(("re-run -> ABORT N1 idempotent", rc2 != 0 and "N1" in out2,
                out2.strip().splitlines()[-1][:120] if out2 else ""))

print("\nWL239 NEGTEST")
bad = 0
for name, ok, extra in results:
    print(("  PASS " if ok else "  FAIL ") + name + ((" | " + extra) if extra else ""))
    bad += 0 if ok else 1
print("RESULT:", "ALL PASS" if not bad else f"{bad} FAIL")
sys.exit(1 if bad else 0)
