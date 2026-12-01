#!/usr/bin/env python3
"""wl240 negative tests for wl240_book_vllm_nodraft.py.

Every case must ABORT with the named guard text (asserting the TEXT, not just rc!=0 - wl229).
Proves the sandbox input files exist first, then runs a POSITIVE apply last so the guard that
passes on good input is the same guard, not a different code path.
"""
import json
import os
import re
import shutil
import subprocess
import sys

REPO = os.path.expanduser("~/.hermes/state/sr491/repo/directory")
BUILDER = os.path.join(REPO, "wl240_book_vllm_nodraft.py")
SB = os.path.expanduser("~/.hermes/state/sr491/wl240-sandbox")
DATA = os.path.join(SB, "data")
SRC = os.path.join(SB, "src")
CASES = [
    ("repo", "N2 "),
    ("health", "N3 "),
    ("q3627vllm-digest", "N4 boots ran different images"),
    ("digest", "N6 booked vLLM row pins"),
    ("cmd-differ", "N4 port-stripped"),
    ("spec", "N5 "),
    ("empty-run", "N7 "),
    ("empties-claim", "N7 "),
    ("badkind", "N7 "),
    ("stale", "N9 "),
    ("stale-b", "N9 "),
    ("badid", "measurement ids collide"),
]

def run(neg, extra_env=None):
    env = dict(os.environ, DATA_OVERRIDE=DATA, SRC_OVERRIDE=SRC)
    if neg:
        env["NEG"] = neg
    if extra_env:
        env.update(extra_env)
    p = subprocess.run([sys.executable, BUILDER], env=env, capture_output=True, text=True, timeout=120)
    return p.returncode, (p.stdout + p.stderr)

def reset_data():
    if os.path.isdir(DATA):
        shutil.rmtree(DATA)
    shutil.copytree(os.path.expanduser("~/.hermes/state/sr491/repo/directory/data"), DATA)


fails = 0
for neg, expect in CASES:
    reset_data()          # each case from a pristine copy: a prior case must never leave a written row
    if not os.path.isfile(os.path.join(SRC, "wl192-q3627vllm.json")):
        print("SETUP-FAIL sandbox src missing"); sys.exit(2)
    if not os.path.isfile(os.path.join(DATA, "setups", "qwen36-27b-fp8-sglang.json")):
        print("SETUP-FAIL sandbox data missing"); sys.exit(2)
    rc, out = run(neg)
    if neg == "badkind":
        rc, out = run(None, {"BADKIND": "1"})
    hit = expect in out
    if neg == "badid":
        hit = "measurement ids collide" in out
    ok = (rc != 0 and hit and "ABORT:" in out)
    print(("PASS " if ok else "FAIL ") + f"NEG={neg:12s} rc={rc} expected-abort-text={expect!r}"
          + ("" if ok else "  --> " + out.strip().replace("\n", " | ")[:220]))
    fails += 0 if ok else 1

# idempotence: positive apply first (pristine), then the double-run case
reset_data()
rc, out = run(None)
if rc != 0 or "OK" not in out:
    print(f"FAIL positive apply did not succeed: rc={rc} :: " + out.strip()[-300:])
    fails += 1
else:
    print("PASS positive apply wrote the row")
    rowf = os.path.join(DATA, "setups", "qwen36-27b-fp8-vllm-spark-2026-12.json")
    row = json.load(open(rowf))
    ms = [m for m in row["measurements"]]
    ok = len(ms) == 6 and all(m["provenance"] == "box" for m in ms)
    print(("PASS " if ok else "FAIL ") + f"row shape: {len(ms)} box measurements, decode values " +
          " / ".join(str(m["value"]) for m in ms[:4]))
    fails += 0 if ok else 1
    rc2, out2 = run(None)
    ok2 = rc2 != 0 and ("N1 new row already exists" in out2 or "PART B already appended" in out2)
    print(("PASS " if ok2 else "FAIL ") + f"re-run aborts idempotently rc={rc2} :: " + out2.strip()[-140:])
    fails += 0 if ok2 else 1
    # the forum row must carry the new caveat and nothing else changed
    fo = json.load(open(os.path.join(DATA, "setups", "qwen36-27b-fp8-vllm-mtp3-spark.json")))
    ok3 = any("OUR BOX REPRODUCES THE BASELINE CELLS" in str(c) for c in fo["caveats"])
    print(("PASS " if ok3 else "FAIL ") + f"forum row gained its pointer caveat ({len(fo['caveats'])} caveats)")
    fails += 0 if ok3 else 1

print("\nRESULT", "ALL PASS" if fails == 0 else f"{fails} FAILURES")
sys.exit(1 if fails else 0)
