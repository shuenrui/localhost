#!/usr/bin/env python3
"""wl254 selftest: every NEG case must ABORT with its own guard name and write NO row;
the POS DRY must pass. Runs against a copied data/ tree (sandbox), real SRC result files."""
import json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "wl254_book_qwen35_sglang_mtp.py")
NEWROW = "qwen35-27b-fp8-sglang-mtp-spark-2026-12"
SANDBOX = "/tmp/wl254-selftest-data"
if os.path.exists(SANDBOX):
    shutil.rmtree(SANDBOX)
shutil.copytree(os.path.join(HERE, "data"), SANDBOX)
CASES = {
    "repo": "M2", "health": "M3", "digest": "M4", "cmd": "M4",
    "nodraft": "M5", "flagdiff": "M5", "empty-run": "M7", "empties-claim": "M7",
    "ctxswap": "M17", "badid": "M11", "badkind": "M11", "hide-pair": "M10",
    "stale": "M9",
}
fails = 0
for neg, guard in CASES.items():
    env = dict(os.environ, DATA_OVERRIDE=SANDBOX, NEG=neg)
    r = subprocess.run([sys.executable, B], env=env, capture_output=True, text=True)
    rowfile = os.path.join(SANDBOX, "setups", NEWROW + ".json")
    out = r.stdout + r.stderr
    ok = r.returncode == 1 and guard in out and not os.path.isfile(rowfile)
    # nodraft mutates served_command for BOTH boots, so M4 stays satisfied (commands still equal)
    # and M5 - the guard under test - is the honest abort name
    print(("PASS" if ok else "FAIL"), "NEG=" + neg, "want", guard, "| rc", r.returncode,
          "|", out.strip().splitlines()[-1][:110] if out.strip() else "")
    fails += 0 if ok else 1
# clobber: PART B field-clobber guard must fire and NOT touch rows
env = dict(os.environ, DATA_OVERRIDE=SANDBOX, NEG="clobber")
r = subprocess.run([sys.executable, B], env=env, capture_output=True, text=True)
out = r.stdout + r.stderr
ok = r.returncode == 1 and "PART B" in out and "field status changed" in out
print(("PASS" if ok else "FAIL"), "NEG=clobber", "| rc", r.returncode, "|",
      out.strip().splitlines()[-1][:110] if out.strip() else "")
fails += 0 if ok else 1
# POS dry must succeed
env = dict(os.environ, DATA_OVERRIDE=SANDBOX)
r = subprocess.run([sys.executable, B, "--dry"], env=env, capture_output=True, text=True)
ok = r.returncode == 0 and "WL254-BOOK DONE" in r.stdout
print(("PASS" if ok else "FAIL"), "POS-dry", "| rc", r.returncode, "|",
      r.stdout.strip().splitlines()[-1][:110] if r.stdout.strip() else r.stderr[-200:])
fails += 0 if ok else 1
shutil.rmtree(SANDBOX)
print("WL254SELF PASS" if fails == 0 else f"WL254SELF FAIL ({fails} bad)")
sys.exit(0 if fails == 0 else 1)
