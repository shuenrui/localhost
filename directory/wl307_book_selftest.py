#!/usr/bin/env python3
"""wl307 booking selftest — proves each guard can FAIL (a guard that cannot fail is a fake pass, wl229).

Sandbox: copies directory/data -> DATA_OVERRIDE and ~/.hermes/state/sr491/wl307 -> SRC_OVERRIDE, then
mutates the COPY only, and asserts (a) the override actually landed (a temp copy exists AND the live dir
got no new file), (b) the run ABORTS, (c) the ABORT TEXT is the expected guard (assert text, not just rc).
"""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BOOK = os.path.join(HERE, "wl307_book_mtp_heads.py")
LIVE_DATA = os.path.join(HERE, "data")
LIVE_SRC = os.path.expanduser("~/.hermes/state/sr491/wl307")
TMP = os.path.expanduser("~/.hermes/state/sr491/wl307-selftest")
Q8 = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head.json"
PI = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes.json"
fail = 0


def fresh():
    if os.path.exists(TMP):
        shutil.rmtree(TMP)
    os.makedirs(TMP)
    shutil.copytree(LIVE_DATA, os.path.join(TMP, "data"))
    shutil.copytree(LIVE_SRC, os.path.join(TMP, "src"))
    for f in (Q8, PI):
        assert not os.path.exists(os.path.join(LIVE_DATA, "setups", f)), "LIVE row already exists - test would be vacuous"
    return os.path.join(TMP, "data"), os.path.join(TMP, "src")


def run(data, src):
    p = subprocess.run([sys.executable, BOOK, "--dry"], env={**os.environ, "DATA_OVERRIDE": data, "SRC_OVERRIDE": src},
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def check(name, data, src, expect_text, should_abort=True):
    global fail
    rc, out = run(data, src)
    ok = (rc != 0) == should_abort and (expect_text.lower() in out.lower() if expect_text else True)
    print(f"{'PASS' if ok else 'FAIL'} {name}: rc={rc} out=...{out.strip()[-190:]!r}")
    if not ok:
        fail += 1


def setj(path, fn):
    d = json.load(open(path))
    fn(d)
    with open(path, "w") as f:
        json.dump(d, f, indent=1)


# 0 positive control: an untouched sandbox must reach DRYRUN ok
d, s = fresh()
check("positive-DRYRUN", d, s, "DRYRUN ok", should_abort=False)

# 1 two-flag mutation: add a -fa change to one leg -> ONE-FLAG RULE must abort
d, s = fresh()
setj(os.path.join(s, "wl307-official.json"), lambda x: x.__setitem__("command", x["command"].replace("-fa on", "-fa off")))
check("N1 two-flag", d, s, "ONE-FLAG RULE BROKEN")

# 2 wrong base revision in the command -> snapshot pin guard
d, s = fresh()
setj(os.path.join(s, "wl307-pihermes.json"), lambda x: x.__setitem__("command", x["command"].replace("a13293c9b6e09d4a3d767b3f5cad8e0b8491eb11", "139730111990ae9f6dee8c4660d15a3b7a127c95")))
check("N2 wrong-rev", d, s, "does not load the pinned snapshot")

# 3 the wl307v1 bug shape: blob path instead of the split name
d, s = fresh()
setj(os.path.join(s, "wl307-official.json"), lambda x: x.__setitem__("command", x["command"].replace("Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf", "b723e9a48a5aa4df661d71c1067aa827cd580bf3b500d3ceb80a3d68a75682d3")))
check("N3 blob-path", d, s, "not the split snapshot path")

# 4 artifact median > 90 -> wl218c filter
d, s = fresh()
setj(os.path.join(s, "wl307-official.json"), lambda x: x["summary"]["summ_1k"].__setitem__("decode_median", 94.0))
check("N4 artifact-90", d, s, "artifact zone")

# 5 bench_ok false
d, s = fresh()
setj(os.path.join(s, "wl307-pihermes.json"), lambda x: x.__setitem__("bench_ok", False))
check("N5 bench-not-ok", d, s, "bench_ok not true")

# 6 short run list (11 instead of 12)
d, s = fresh()
bp = os.path.join(s, "wl307-official.json.bench.json")
setj(bp, lambda x: x.__setitem__("runs", x["runs"][:11]))
check("N6 runs-11", d, s, "expected 12 bench runs")

# 7 no draft counters in server_timings -> accept-rate guard
d, s = fresh()
def strip_draft(x):
    for r in x["runs"]:
        r["server_timings"].pop("draft_n", None)
        r["server_timings"].pop("draft_n_accepted", None)
setj(os.path.join(s, "wl307-official.json.bench.json"), strip_draft)
check("N7 no-draft-counters", d, s, "no draft counters")

# 8 idempotency: a row file already present -> ABORT
d, s = fresh()
open(os.path.join(d, "setups", PI), "w").write("{}")
check("N8 idempotent", d, s, "already exists")

# 9 missing result file
d, s = fresh()
os.remove(os.path.join(s, "wl307-official.json"))
check("N9 missing-json", d, s, "MISSING")

# 10 prove the override landed: sandbox DRYRUN must not create a live row
d, s = fresh()
rc, out = run(d, s)
assert rc == 0, f"override control run failed: {out[:200]}"
assert not os.path.exists(os.path.join(LIVE_DATA, "setups", Q8)), "OVERRIDE DID NOT LAND - the sandbox wrote live"
print("PASS override-landed: sandbox DRYRUN rc=0 and no live row created")

print("\nSELFTEST", "ALL PASS" if fail == 0 else f"{fail} FAILURES")
sys.exit(1 if fail else 0)
