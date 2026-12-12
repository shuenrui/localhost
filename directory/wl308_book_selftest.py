#!/usr/bin/env python3
"""wl308 booking selftest — proves each guard can FAIL (a guard that cannot fail is a fake pass, wl229).

Sandbox: copies directory/data -> DATA_OVERRIDE and the wl308/wl307 state dirs -> SRC/SRC7_OVERRIDE, then
mutates the COPY only. For every case it asserts (a) the override actually landed, (b) the run ABORTS,
(c) the ABORT TEXT names the expected guard (assert text, not just rc != 0).
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.join(HERE, "wl308_book_nodraft.py")
LIVE_DATA = os.path.join(HERE, "data")
LIVE8 = os.path.expanduser("~/.hermes/state/sr491/wl308")
LIVE7 = os.path.expanduser("~/.hermes/state/sr491/wl307")
TMP = os.path.expanduser("~/.hermes/state/sr491/wl308-selftest")
NEW = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12.json"
STAMPED = ["qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark.json",
           "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp.json",
           "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head.json",
           "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes.json"]
fail = 0


def fresh():
    if os.path.exists(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    shutil.copytree(LIVE_DATA, os.path.join(TMP, "data"))
    shutil.copytree(LIVE8, os.path.join(TMP, "src8"))
    shutil.copytree(LIVE7, os.path.join(TMP, "src7"))
    assert not os.path.exists(os.path.join(LIVE_DATA, "setups", NEW)), "LIVE row exists - test would be vacuous"
    return os.path.join(TMP, "data"), os.path.join(TMP, "src8"), os.path.join(TMP, "src7")


def run(data, s8, s7, dry=True, extra_env=None):
    env = {**os.environ, "DATA_OVERRIDE": data, "SRC_OVERRIDE": s8, "SRC7_OVERRIDE": s7}
    if extra_env:
        env.update(extra_env)
    args = [sys.executable, BOOK] + (["--dry"] if dry else [])
    p = subprocess.run(args, env=env, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def check(name, data, s8, s7, expect_text, should_abort=True, dry=True, extra_env=None):
    global fail
    rc, out = run(data, s8, s7, dry=dry, extra_env=extra_env)
    ok = (rc != 0) == should_abort and (expect_text.lower() in out.lower())
    print(f"{'PASS' if ok else 'FAIL'} {name}: rc={rc} out=...{out.strip()[-200:]!r}")
    if not ok:
        fail += 1


def setj(path, fn):
    d = json.load(open(path))
    fn(d)
    with open(path, "w") as f:
        json.dump(d, f, indent=1)


RP = lambda s8: os.path.join(s8, "wl308-nodraft-a13293c9.json")
BP = lambda s8: os.path.join(s8, "wl308-nodraft-a13293c9.json.bench.json")

# 0 positive control: an untouched sandbox must reach DRYRUN ok
d, s8, s7 = fresh()
check("positive-DRYRUN", d, s8, s7, "DRYRUN ok", should_abort=False)

# 1 the wl307v1 bug shape: blob path instead of the split name
d, s8, s7 = fresh()
setj(RP(s8), lambda x: x.__setitem__("command", x["command"].replace(
    "Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf", "b723e9a48a5aa4df661d71c1067aa827cd580bf3")))
check("N1 blob-path", d, s8, s7, "not the split snapshot path")

# 2 a draft flag leaked into the "control" boot -> two-flag comparison, wl252 rule
d, s8, s7 = fresh()
setj(RP(s8), lambda x: x.__setitem__("command", x["command"] + " -md mtp-Qwen4-35B-A3B-Q8_0.gguf"))
check("N2 draft-leak", d, s8, s7, "carries a draft flag")

# 3 artifact median > 90 t/s (wl218c)
d, s8, s7 = fresh()
setj(RP(s8), lambda x: x["summary"]["summ_1k"].__setitem__("decode_median", 94.0))
check("N3 artifact-90", d, s8, s7, "artifact zone")

# 4 bench_ok false
d, s8, s7 = fresh()
setj(RP(s8), lambda x: x.__setitem__("bench_ok", False))
check("N4 bench-not-ok", d, s8, s7, "bench_ok not true")

# 5 short run list
d, s8, s7 = fresh()
setj(BP(s8), lambda x: x.__setitem__("runs", x["runs"][:11]))
check("N5 runs-11", d, s8, s7, "expected 12 bench runs")

# 6 a missing task median
d, s8, s7 = fresh()
setj(RP(s8), lambda x: x["summary"].pop("code"))
check("N6 missing-median", d, s8, s7, "no summary.code")

# 7 idempotency: the row already exists
d, s8, s7 = fresh()
open(os.path.join(d, "setups", NEW), "w").write("{}")
check("N7 idempotent", d, s8, s7, "already exists")

# 8 missing result file
d, s8, s7 = fresh()
os.remove(RP(s8))
check("N8 missing-json", d, s8, s7, "MISSING")

# 9 G5 double oracle: summary and raw rows disagree
d, s8, s7 = fresh()
check("N9 stale-number", d, s8, s7, "double oracle", extra_env={"STALE_NUM": "1"})

# 10 G1 duplicate setup key: a row with the same (model, checkpoint, engine, config, hardware)
d, s8, s7 = fresh()
rc, out = run(d, s8, s7, dry=False)
assert rc == 0 and os.path.exists(os.path.join(d, "setups", NEW)), f"write control failed: {out[-300:]}"
newrow = json.load(open(os.path.join(d, "setups", NEW)))
key = (newrow["model"], newrow["variation"]["checkpoint"], newrow["engine"]["id"],
       newrow["engine"]["config"], tuple(newrow["hardware"]))
d2, s8b, s7b = fresh()
dup = json.loads(json.dumps(newrow))
dup["id"] = "zz-duplicate-control"
dup["measurements"] = []          # key collision is what validate.py checks, not the numbers
assert (dup["model"], dup["variation"]["checkpoint"], dup["engine"]["id"],
        dup["engine"]["config"], tuple(dup["hardware"])) == key, "dup fixture lost the key"
json.dump(dup, open(os.path.join(d2, "setups", "zz-duplicate-control.json"), "w"), indent=1)
check("N10 duplicate-key", d2, s8b, s7b, "duplicate setup key")

# 11 write path: stamps must be append-only (+1 caveat, measurements byte-equal)
d, s8, s7 = fresh()
pre = {f: json.load(open(os.path.join(LIVE_DATA, "setups", f))) for f in STAMPED}
rc, out = run(d, s8, s7, dry=False)
assert rc == 0, f"write run failed: {out[-400:]}"
for f in STAMPED:
    post = json.load(open(os.path.join(d, "setups", f)))
    a, b = pre[f], post
    same_ids = [m["id"] for m in a["measurements"]] == [m["id"] for m in b["measurements"]]
    same_val = [m["value"] for m in a["measurements"]] == [m["value"] for m in b["measurements"]]
    prefix = b["caveats"][:len(a["caveats"])] == a["caveats"]
    plus1 = len(b["caveats"]) == len(a["caveats"]) + 1
    print(f"{'PASS' if (same_ids and same_val and prefix and plus1) else 'FAIL'} stamp-append {f[:52]}: "
          f"caveats {len(a['caveats'])}->{len(b['caveats'])} ids={same_ids} vals={same_val}")
    if not (same_ids and same_val and prefix and plus1):
        fail += 1
# the gains must actually be inside the stamped text, with the recomputed values
q8 = json.load(open(os.path.join(d, "setups", STAMPED[2])))
for needle in ("+18.7 pct", "+31.0 pct"):
    hit = any(needle in c for c in q8["caveats"][-1:])
    print(f"{'PASS' if hit else 'FAIL'} stamp-number {needle} in the q8head stamp")
    if not hit:
        fail += 1

# 12 prove the override landed: no sandbox run may create a live row
assert not os.path.exists(os.path.join(LIVE_DATA, "setups", NEW)), "OVERRIDE DID NOT LAND - sandbox wrote live"
for f in STAMPED:
    assert all(c in json.load(open(os.path.join(LIVE_DATA, "setups", f)))["caveats"] for c in pre[f]["caveats"])
    assert len(json.load(open(os.path.join(LIVE_DATA, "setups", f)))["caveats"]) == len(pre[f]["caveats"]), \
        f"LIVE {f} was stamped by a sandbox run"
print("PASS override-landed: live data/setups untouched by every sandbox run")

print("\nSELFTEST", "ALL PASS" if fail == 0 else f"{fail} FAILURES")
sys.exit(1 if fail else 0)
