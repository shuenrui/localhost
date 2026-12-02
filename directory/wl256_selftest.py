#!/usr/bin/env python3
"""wl256 selftest: every NEG case must ABORT naming its guard and write no row; POS-dry passes."""
import os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "wl256_book_a3b_fp8_sglang_mtp.py")
NEWROW = "qwen36-35b-a3b-fp8-sglang-mtp-spark-2026-12"
SANDBOX = "/tmp/wl256-selftest-data"
if os.path.exists(SANDBOX):
    shutil.rmtree(SANDBOX)
shutil.copytree(os.path.join(HERE, "data"), SANDBOX)
CASES = {"repo": "M2", "health": "M3", "digest": "M4", "cmd": "M4", "nodraft": "M5",
         "flagdiff": "M5", "ctrlcfg": "M5", "empty-run": "M7", "empties-claim": "M7",
         "pair-out": "M14", "pairtie": "M14", "badid": "M11", "badkind": "M11",
         "hide-pair": "M10", "stale": "M9"}
fails = 0
for neg, guard in CASES.items():
    env = dict(os.environ, DATA_OVERRIDE=SANDBOX, NEG=neg)
    r = subprocess.run([sys.executable, B], env=env, capture_output=True, text=True)
    out = r.stdout + r.stderr
    ok = r.returncode == 1 and guard in out and not os.path.isfile(
        os.path.join(SANDBOX, "setups", NEWROW + ".json"))
    print(("PASS" if ok else "FAIL"), "NEG=" + neg, "want", guard, "| rc", r.returncode, "|",
          out.strip().splitlines()[-1][:110] if out.strip() else "")
    fails += 0 if ok else 1
env = dict(os.environ, DATA_OVERRIDE=SANDBOX)
r = subprocess.run([sys.executable, B, "--dry"], env=env, capture_output=True, text=True)
ok = r.returncode == 0 and "WL256-BOOK DONE" in r.stdout and "PAIR: q3635mtpsgl+q3635mtpsgln3b" in r.stdout
print(("PASS" if ok else "FAIL"), "POS-dry", "| rc", r.returncode, "|",
      (r.stdout.strip().splitlines() or [""])[-1][:110])
fails += 0 if ok else 1
shutil.rmtree(SANDBOX)
print("WL256SELF PASS" if fails == 0 else f"WL256SELF FAIL ({fails} bad)")
sys.exit(0 if fails == 0 else 1)
