#!/usr/bin/env python3
"""wl253 selftest: prove wl253_book_packed_vllm_mtp.py's guards actually fire.

Rules carried from the lab's own incidents:
  - assert the ABORT TEXT (the guard name), not just rc != 0 (wl229: a wrapper that only checks rc
    fabricates its own passes).
  - prove the sandbox input files EXIST before believing any "abort" (wl229).
  - reset the DATA sandbox before EVERY case (wl240: a shared sandbox contaminates its own later cases).
  - the positive case must land a real file, and every negative case must leave NO row.
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILDER = os.path.join(HERE, "wl253_book_packed_vllm_mtp.py")
LIVE_DATA = os.path.join(HERE, "data")
SRC = os.path.expanduser("~/.hermes/state/sr491/wl192")
SANDBOX = os.path.join(HERE, ".wl253-sandbox")
NEWROW = "qwen38-27b-nvfp4-packed-vllm-mtp-spark-2026-12"
NEED = [f"wl192-{x}{suf}" for x in ("p16vllmmtp", "p16vllmmtpn2", "p16vllmmtpn3")
        for suf in (".json", ".json.bench.json")]

CASES = [
    ("POS", "", None),
    ("repo", "repo", "M2"),
    ("health", "health", "M3"),
    ("digest", "digest", "M4"),
    ("nodraft", "nodraft", "M5"),
    ("flagdiff", "flagdiff", "M5"),
    ("empty", "empty", "M7"),
    ("widepair", "widepair", "M14"),
    ("badid", "badid", "M11"),
    ("stale", "stale", "M9"),
    ("m15", "m15", "M15"),
    ("rev", "rev", "M16"),
]


def run(neg, dry=False):
    env = dict(os.environ, DATA_OVERRIDE=os.path.join(SANDBOX, "data"), SRC_OVERRIDE=SRC)
    if neg:
        env["NEG"] = neg
    cmd = [sys.executable, BUILDER] + (["--dry"] if dry else [])
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    return r


def reset():
    shutil.rmtree(SANDBOX, ignore_errors=True)
    os.makedirs(SANDBOX, exist_ok=True)
    shutil.copytree(LIVE_DATA, os.path.join(SANDBOX, "data"))
    # inputs must exist or every "abort" below is vacuous
    for f in NEED:
        if not os.path.isfile(os.path.join(SRC, f)):
            print(f"FATAL: sandbox input missing {f} - an abort here would prove nothing")
            sys.exit(2)
    if not os.path.isfile(os.path.join(SANDBOX, "data", "setups", "qwen38-27b-nvfp4-packed-vllm-spark.json")):
        print("FATAL: the control row is not in the sandbox copy")
        sys.exit(2)


rowpath = lambda: os.path.join(SANDBOX, "data", "setups", NEWROW + ".json")
fails = 0
print(f"{'case':10s} {'expect':8s} {'rc':3s} verdict")

# ---------- positive: writes a real, well-formed row
reset()
r = run("")
if r.returncode != 0 or not os.path.isfile(rowpath()):
    print(f"{'POS':10s} {'write':8s} {r.returncode:<3d} FAIL - positive run did not land a row")
    print("   ", (r.stdout + r.stderr)[-600:])
    fails += 1
else:
    row = json.load(open(rowpath()))
    dec = [m for m in row["measurements"] if str(m["metric"]).startswith("decode")]
    good = (len(row["measurements"]) == 6 and len(dec) == 4 and row["schema_version"] == 2
            and row["status"] == "measured" and row["provenance_tier"] == "box"
            and all(m.get("n") in (2, 3) for m in dec) and row["engine"]["image_digest"].startswith("sha256:"))
    print(f"{'POS':10s} {'write':8s} {r.returncode:<3d} {'PASS' if good else 'FAIL - row shape wrong'}")
    fails += 0 if good else 1
    # ---------- M1 idempotence: the same builder must refuse to overwrite its own booking
    r2 = run("")
    if "ABORT: M1" in r2.stdout and r2.returncode != 0:
        print(f"{'idem-2nd':10s} {'M1':8s} {r2.returncode:<3d} PASS (refused to re-write an existing row)")
    else:
        print(f"{'idem-2nd':10s} {'M1':8s} {r2.returncode:<3d} FAIL - guard did not fire: {r2.stdout[-200:]}")
        fails += 1

# ---------- negatives: each must abort with ITS OWN guard name and write nothing
for name, neg, guard in CASES:
    if name == "POS":
        continue
    reset()
    r = run(neg)
    line = [l for l in r.stdout.splitlines() if l.startswith("ABORT:")]
    ok = r.returncode != 0 and line and guard in line[0] and not os.path.isfile(rowpath())
    why = "PASS" if ok else "FAIL"
    print(f"{name:10s} {guard:8s} {r.returncode:<3d} {why}   {line[0][:96] if line else (r.stdout or r.stderr)[-140:]}")
    if not ok:
        fails += 1

# ---------- dry mode must not write
reset()
r = run("", dry=True)
ok = r.returncode == 0 and "DRY: would write" in r.stdout and not os.path.isfile(rowpath())
print(f"{'dry':10s} {'no-write':8s} {r.returncode:<3d} {'PASS' if ok else 'FAIL'}")
fails += 0 if ok else 1

shutil.rmtree(SANDBOX, ignore_errors=True)
print("\nSELFTEST", "ALL PASS" if fails == 0 else f"{fails} FAILURE(S)")
sys.exit(1 if fails else 0)
