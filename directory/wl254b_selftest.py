#!/usr/bin/env python3
"""wl254b selftest: NEG cases abort with their own guard, no row written; POS-dry passes."""
import os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, "wl254b_book_a3b_nvfp4_sglang_mtp.py")
NEWROW = "qwen36-35b-a3b-nvidia-nvfp4-sglang-mtp-spark-2026-12"
SANDBOX = "/tmp/wl254b-selftest-data"
if os.path.exists(SANDBOX):
    shutil.rmtree(SANDBOX)
shutil.copytree(os.path.join(HERE, "data"), SANDBOX)
CASES = {"repo": "M2", "health": "M3", "digest": "M4", "cmd": "M4", "nodraft": "M5",
         "flagdiff": "M5", "empty-run": "M7", "empties-claim": "M7", "badid": "M11",
         "badkind": "M11", "hide-pair": "M10", "stale": "M9"}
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
ok = r.returncode == 0 and "WL254B-BOOK DONE" in r.stdout
print(("PASS" if ok else "FAIL"), "POS-dry", "| rc", r.returncode, "|",
      (r.stdout.strip().splitlines() or [""])[-1][:110])
fails += 0 if ok else 1
shutil.rmtree(SANDBOX)
print("WL254BSELF PASS" if fails == 0 else f"WL254BSELF FAIL ({fails} bad)")
sys.exit(0 if fails == 0 else 1)
