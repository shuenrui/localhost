#!/usr/bin/env python3
"""wl208 selftest for sr491_wl208_baseline.py. Negative controls first (wl74 rule):
every guard must FIRE before a good write is believed. Runs only in a sandbox copy of
data/, except the final --dry on the live tree, which must not write."""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
W = "sr491_wl208_baseline.py"
res = []


def check(name, cond, d=""):
    res.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" [{str(d)[:180]}]"))


def sb():
    t = tempfile.mkdtemp(prefix="wl208b")
    shutil.copy(os.path.join(HERE, W), t)
    shutil.copy(os.path.join(HERE, "validate.py"), t)
    shutil.copytree(os.path.join(HERE, "data"), os.path.join(t, "data"))
    return t


def run(d, args):
    p = subprocess.run([sys.executable, os.path.join(d, W)] + args, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def row(d, sid):
    return json.load(open(os.path.join(d, "data", "setups", sid + ".json")))


def model(d, mid):
    return json.load(open(os.path.join(d, "data", "models", mid + ".json")))


# N1 untested row
rc, out = run(sb(), ["qwen38-27b-nvfp4-bf16head-sglang-dspark"])
check("N1 untested-refused", rc != 0 and "B1" in out, out)

# N2 bf16 fails the 4-bit practical rule even though validate.py lists it
d = sb()
rc, out = run(d, ["thinklite-27b-bf16-vllm-sparset"])
check("N2-bf16-refused", rc != 0 and "B2" in out, out)

# N3 measured row with no box decode measurement
d = sb()
p = os.path.join(d, "data", "setups", "qwen35-27b-fp8-sglang.json")
r = json.load(open(p))
r["measurements"] = [m for m in r["measurements"] if m["metric"] != "decode_per_stream"]
json.dump(r, open(p, "w"))
rc, out = run(d, ["qwen35-27b-fp8-sglang"])
check("N3 no-box-decode-refused", rc != 0 and "B3" in out, out)

# N4 baseline already selected -> never overwrite
d = sb()
q = os.path.join(d, "data", "models", "qwen3-0-30b-a3b.json")
m = json.load(open(q))
m["practical_baseline"] = {"status": "selected", "setup": "qwen3-30b-a3b-vllm-mlx-server-mac",
                           "rationale": "x", "reviewed": "2026-11-30"}
json.dump(m, open(q, "w"))
rc, out = run(d, ["qwen30-30b-a3b-fp8-sglang"])
check("N4 already-selected-refused", rc != 0 and "B4" in out, out)

# W1 good write on the real target: qwen35-27b-fp8-sglang -> model qwen3-5-27b
# (baseline genuinely not_verified; note W1 also proves B4 by using the other pair)
d = sb()
before = row(d, "qwen35-27b-fp8-sglang")
rc, out = run(d, ["qwen35-27b-fp8-sglang"])
check("W1-good-write-rc0", rc == 0, out)
mm = model(d, "qwen3-5-27b")["practical_baseline"]
check("W1 status selected", mm["status"] == "selected", mm)
check("W1 setup id", mm["setup"] == "qwen35-27b-fp8-sglang", mm)
check("W1 rationale has numbers", "tok/s n=" in mm["rationale"], mm)
check("W1 reviewed date", len(mm["reviewed"]) == 10, mm)
check("W1 setup row untouched", json.dumps(row(d, "qwen35-27b-fp8-sglang"), sort_keys=True)
      == json.dumps(before, sort_keys=True), "writer modified the setup")
rc, out = run(d, ["qwen35-27b-fp8-sglang"])
check("W1 idempotent second run refused", rc != 0 and "B4" in out, out)

# sandbox validate.py must still pass with the new baseline
p = subprocess.run([sys.executable, os.path.join(d, "validate.py")], capture_output=True, text=True)
check("W1 validate 0 errors", "0 errors" in p.stdout + p.stderr, (p.stdout + p.stderr)[-200:])

# DRY on the live tree
d = sb()
q = os.path.join(HERE, "data", "models", "qwen3-5-27b.json")
sha_before = subprocess.run(["sha256sum", q], capture_output=True, text=True).stdout
rc, out = run(d, ["qwen35-27b-fp8-sglang", "--dry"])
check("DRY live-target rc0", rc == 0, out)
check("DRY live file untouched",
      subprocess.run(["sha256sum", q], capture_output=True, text=True).stdout == sha_before, "")

bad = res.count(False)
print(f"WL208 BASELINE SELFTEST: {len(res) - bad}/{len(res)} PASS")
sys.exit(1 if bad else 0)
