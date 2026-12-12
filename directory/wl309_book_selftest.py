#!/usr/bin/env python3
"""wl309 n=2 stamp selftest — every guard must be shown able to FAIL (wl229: a guard that cannot fail is
a fake pass). Sandbox = copy of directory/data + the two state dirs; only the COPY is mutated. Per case:
(a) the override landed (asserted on the fixture itself), (b) the run ABORTS, (c) the ABORT TEXT names the
guard. The write case re-derives the n=2 means from the raw bench files independently of the builder (G5
double oracle at the test level) and proves live data was never touched.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.join(HERE, "wl309_book_n2.py")
LIVE_DATA = os.path.join(HERE, "data")
LIVE9 = os.path.expanduser("~/.hermes/state/sr491/wl309")
LIVE7 = os.path.expanduser("~/.hermes/state/sr491/wl307")
TMP = os.path.expanduser("~/.hermes/state/sr491/wl309-selftest")
CTRL = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12"
ROWS = [CTRL, "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark",
        "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head",
        "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes",
        "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp"]
TASKS = ("summ_1k", "summ_8k", "code", "essay")
fail = 0


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


LIVE_SHA_BEFORE = {r: sha(os.path.join(LIVE_DATA, "setups", r + ".json")) for r in ROWS}


def fresh():
    if os.path.exists(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    shutil.copytree(LIVE_DATA, os.path.join(TMP, "data"))
    shutil.copytree(LIVE9, os.path.join(TMP, "src9"))
    shutil.copytree(LIVE7, os.path.join(TMP, "src7"))
    return os.path.join(TMP, "data"), os.path.join(TMP, "src9"), os.path.join(TMP, "src7")


def run(data, s9, s7, dry=True, extra_env=None):
    env = {**os.environ, "DATA_OVERRIDE": data, "SRC_OVERRIDE": s9, "SRC7_OVERRIDE": s7}
    if extra_env:
        env.update(extra_env)
    p = subprocess.run([sys.executable, BOOK] + (["--dry"] if dry else []), env=env,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def check(name, data, s9, s7, expect, should_abort=True, dry=True, extra_env=None):
    global fail
    rc, out = run(data, s9, s7, dry=dry, extra_env=extra_env)
    ok = (rc != 0) == should_abort and expect.lower() in out.lower()
    print(f"{'PASS' if ok else 'FAIL'} {name}: rc={rc} tail=...{out.strip()[-160:]!r}")
    if not ok:
        fail += 1


def setj(path, fn):
    d = json.load(open(path))
    fn(d)
    with open(path, "w") as f:
        json.dump(d, f, indent=2)


B2R = lambda s9: os.path.join(s9, "wl309-nodraft-a13293c9-boot2.json")
B2P = lambda s9: B2R(s9) + ".bench.json"
B1P = lambda s9: os.path.join(s9, "wl308-nodraft-a13293c9.json.bench.json")

# 0 positive control
d, s9, s7 = fresh()
check("positive-DRYRUN", d, s9, s7, "DRYRUN ok", should_abort=False)

# N1 the two boots differ beyond --port (a different binary = a different setup)
d, s9, s7 = fresh()
setj(B2R(s9), lambda x: x.__setitem__("command", x["command"].replace("llama.cpp-qwen4", "llama.cpp")))
assert "llama.cpp-qwen4" not in json.load(open(B2R(s9)))["command"], "N1 override did not land"
check("N1 boots-differ", d, s9, s7, "differ beyond --port")

# N2 same port claim (would mean one boot, not two)
d, s9, s7 = fresh()
setj(B2R(s9), lambda x: x.__setitem__("command", x["command"].replace("--port 9979", "--port 9978")))
check("N2 same-port", d, s9, s7, "same port")

# N3 a draft flag leaked into the no-draft replication
d, s9, s7 = fresh()
setj(B2R(s9), lambda x: x.__setitem__("command", x["command"] + " -md head.gguf --spec-type draft-mtp"))
check("N3 draft-leak", d, s9, s7, "carries a draft flag")

# N4 blob path instead of the split name (wl307v1)
d, s9, s7 = fresh()
setj(B2R(s9), lambda x: x.__setitem__("command", x["command"].replace(
    "Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf", "b723e9a48a5aa4df661d71c1067aa827cd580bf3")))
check("N4 blob-path", d, s9, s7, "does not load the pinned")

# N5 short run list
d, s9, s7 = fresh()
setj(B2P(s9), lambda x: x.__setitem__("runs", x["runs"][:11]))
check("N5 runs-11", d, s9, s7, "expected 12")

# N6 bench_ok false
d, s9, s7 = fresh()
setj(B2R(s9), lambda x: x.__setitem__("bench_ok", False))
check("N6 bench-not-ok", d, s9, s7, "bench_ok not true")

# N7 double oracle: summary median != raw-run median
d, s9, s7 = fresh()
setj(B2R(s9), lambda x: x["summary"]["essay"].__setitem__("decode_median", 71.0))
check("N7 double-oracle", d, s9, s7, "double oracle")

# N8 the 90 t/s artifact filter (raw runs moved TOO, so G4 stays satisfied and G6 is what fires)
d, s9, s7 = fresh()
setj(B2P(s9), lambda x: [r.__setitem__("decode_tok_s", 94.0 + r["i"]) for r in x["runs"]
                         if r["kind"] == "summ_1k"])
setj(B2R(s9), lambda x: x["summary"]["summ_1k"].__setitem__("decode_median", 96.0))
check("N8 artifact-90", d, s9, s7, "artifact zone")

# N9 spread bar: force the replication to look unstable -> the RANGE lane must refuse this builder
d, s9, s7 = fresh()
check("N9 spread-bar", d, s9, s7, "exceeds the", extra_env={"BAR_OVERRIDE": "0.1"})

# N10 G1 idempotence: a wl309nodraft measurement already in the row (a ttft row, so the decode needle
#      binding still resolves and G1 - not G3 - is what must fire)
d, s9, s7 = fresh()
cp = os.path.join(d, "setups", CTRL + ".json")
setj(cp, lambda x: x["measurements"].append({"id": "box-2026-12-12-wl309nodraft-01",
                                             "metric": "ttft_ms", "value": 366, "unit": "ms",
                                             "provenance": "box", "date": "2026-12-12", "stat": "median",
                                             "n": 3, "concurrency": 1,
                                             "method": "wl309 second boot; summ_1k prompt, cold."}))
check("N10 idempotent", d, s9, s7, "already stamped")

# N11 G8: a number in the stamp that the maths did not produce
d, s9, s7 = fresh()
check("N11 number-crosscheck", d, s9, s7, "is not a recomputed value", extra_env={"NEG": "stale"})

# 12 write path: append-only proofs + an INDEPENDENT recomputation of the n=2 mean
import statistics
d, s9, s7 = fresh()
pre = {r: json.load(open(os.path.join(LIVE_DATA, "setups", r + ".json"))) for r in ROWS}
rc, out = run(d, s9, s7, dry=False)
assert rc == 0, f"write control failed: {out[-500:]}"
post = {r: json.load(open(os.path.join(d, "setups", r + ".json"))) for r in ROWS}
for r in ROWS:
    a, b = pre[r], post[r]
    caveats_ok = (len(b["caveats"]) == len(a["caveats"]) + 1
                  and b["caveats"][:len(a["caveats"])] == a["caveats"])
    meas_ok = (b["measurements"][:len(a["measurements"])] == a["measurements"])
    exp_extra = 6 if r == CTRL else 0
    delta = len(b["measurements"]) - len(a["measurements"])
    ok = caveats_ok and meas_ok and delta == exp_extra
    print(f"{'PASS' if ok else 'FAIL'} append {r[:56]}: caveats {len(a['caveats'])}->{len(b['caveats'])} "
          f"measurements +{delta} (expected +{exp_extra})")
    if not ok:
        fail += 1
# independent mean from the RAW bench rows (never the builder's code path)
raw = {}
for key in TASKS:
    v = []
    for f in (os.path.join(s9, "wl308-nodraft-a13293c9.json.bench.json"), B2P(s9)):
        b = json.load(open(f))
        v.append(statistics.median([r["decode_tok_s"] for r in b["runs"] if r["kind"] == key]))
    raw[key] = sum(v) / 2.0
ctrl = post[CTRL]
for key in TASKS:
    needle = {"summ_1k": "short prompt", "summ_8k": "long prompt", "code": "code prompt",
              "essay": "essay prompt"}[key]
    vals = [float(m["value"]) for m in ctrl["measurements"]
            if m["metric"].startswith("decode") and needle in m.get("method", "")]
    ok = len(vals) == 2 and abs(statistics.mean(vals) - raw[key]) <= 0.01
    print(f"{'PASS' if ok else 'FAIL'} two boots booked {key}: values {vals} vs independent mean {raw[key]:.3f}")
    if not ok:
        fail += 1
# the stamped text must carry the independently recomputed n=2 mean
txt = ctrl["caveats"][-1]
for key in TASKS:
    tok = f"{raw[key]:.2f}"
    ok = tok in txt
    print(f"{'PASS' if ok else 'FAIL'} stamp-number {key} n=2 mean {tok} present in the REPLICATION caveat")
    if not ok:
        fail += 1
# and the corrected gain must appear on the MTP row
q8 = post[ROWS[2]]["caveats"][-1]
old_mtp = json.load(open(os.path.join(s7, "wl307-official.json")))
g = {k: (float(old_mtp["summary"][k]["decode_median"]) - raw[k]) / raw[k] * 100 for k in TASKS}
for key in TASKS:
    tok = f"{g[key]:+.1f} pct {key}"
    ok = tok in q8
    print(f"{'PASS' if ok else 'FAIL'} gain-crosscheck '{tok}' in the q8head stamp")
    if not ok:
        fail += 1

# 13 live data untouched by every sandbox run
for r in ROWS:
    assert sha(os.path.join(LIVE_DATA, "setups", r + ".json")) == LIVE_SHA_BEFORE[r], \
        f"LIVE {r} was modified by a sandbox run"
print("PASS override-landed: all 5 live rows byte-identical after 13 sandbox runs")

print("\nSELFTEST", "ALL PASS" if fail == 0 else f"{fail} FAILURES")
sys.exit(1 if fail else 0)
