#!/usr/bin/env python3
"""wl238 selftest: every guard in wl238_book_gpos_sglang_public.py must FAIL on a broken input.
A guard that cannot fail is a fake pass (wl229). Each case runs in its own DATA_OVERRIDE sandbox, so the
live tree is never touched; the case list names the EXPECTED ABORT TEXT, not just rc != 0."""
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUILDER = os.path.join(HERE, "wl238_book_gpos_sglang_public.py")
REALDATA = os.path.join(HERE, "data")
REALSRC = os.path.expanduser("~/.hermes/state/sr491/wl192")
NEWORD = "gpt-oss-20b-mxfp4-sglang-public-2026-12"
FORKROW = "gpt-oss-20b-mxfp4-sglang-spark"
LAB = ["wl192-gpos20sglpub", "wl192-gpos20sglpubn2"]

# prove the sandbox INPUTS exist first, or every "abort" below could be a missing-file artifact (wl229)
for L in LAB:
    for suf in (".json", ".json.bench.json"):
        p = os.path.join(REALSRC, L + suf)
        if not os.path.isfile(p) or os.path.getsize(p) < 500:
            print(f"FAIL inputs: {p} missing or tiny"); sys.exit(1)
if not os.path.isfile(os.path.join(REALDATA, "setups", FORKROW + ".json")):
    print("FAIL inputs: live fork row missing"); sys.exit(1)


SB = os.path.expanduser("~/.hermes/cache/scratch/wl238-sb")


def sandbox(tag):
    d = os.path.join(SB, tag)
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(REALDATA, d, symlinks=False)
    s = os.path.join(SB, tag + "-src")
    shutil.rmtree(s, ignore_errors=True)
    os.makedirs(s)
    for L in LAB:
        for suf in (".json", ".json.bench.json"):
            shutil.copy(os.path.join(REALSRC, L + suf), os.path.join(s, L + suf))
    return d, s


def run(tag, d, s, neg=""):
    env = dict(os.environ, DATA_OVERRIDE=d, SRC_OVERRIDE=s, NEG=neg)
    p = subprocess.run([sys.executable, BUILDER], capture_output=True, text=True, env=env, timeout=180)
    return p.returncode, (p.stdout + p.stderr)


CASES = [
    ("repo", "N2"), ("health", "N3"), ("gpos20sglpub-digest", "N4"), ("cmd", "N5"), ("sameimage", "N6"),
    ("empty", "N7"), ("badid", "measurement ids collide"), ("badn", "N10"), ("mode-text", "N10"),
    ("badkind", "N12"),
]
fails = 0
for neg, expect in CASES:
    tag = "neg-" + neg
    d, s = sandbox(tag)
    rc, out = run(tag, d, s, neg=neg)
    ok = rc != 0 and "ABORT:" in out and expect in out
    print(("PASS " if ok else "FAIL ") + f"{neg:10s} rc={rc} expected '{expect}' :: " +
          (out.strip().splitlines() or ["<no output>"])[-1][:110])
    fails += 0 if ok else 1
    shutil.rmtree(d, ignore_errors=True); shutil.rmtree(s, ignore_errors=True)

# N11 duplicate stale sentence -> must abort on the count, not silently rewrite
d, s = sandbox("dupstale")
fp = os.path.join(d, "setups", FORKROW + ".json")
row = json.load(open(fp))
row["caveats"].append(row["caveats"][3])  # second copy of the same sentence
json.dump(row, open(fp, "w"), indent=2, ensure_ascii=False)
rc, out = run("dupstale", d, s, neg="")
ok = rc != 0 and "N11" in out and "occurs 2x" in out
print(("PASS " if ok else "FAIL ") + f"{'dupstale':10s} rc={rc} expected 'N11 ... occurs 2x' :: " +
      (out.strip().splitlines() or ["<no output>"])[-1][:110])
fails += 0 if ok else 1
shutil.rmtree(d, ignore_errors=True); shutil.rmtree(s, ignore_errors=True)

# N1 idempotent: a sandbox where the new row ALREADY exists must abort
d, s = sandbox("idem")
json.dump({"id": NEWORD}, open(os.path.join(d, "setups", NEWORD + ".json"), "w"))
rc, out = run("idem", d, s, neg="")
ok = rc != 0 and "N1" in out and "already exists" in out
print(("PASS " if ok else "FAIL ") + f"{'idem':10s} rc={rc} expected 'N1 ... already exists' :: " +
      (out.strip().splitlines() or ["<no output>"])[-1][:110])
fails += 0 if ok else 1
shutil.rmtree(d, ignore_errors=True); shutil.rmtree(s, ignore_errors=True)

# POSITIVE: a clean sandbox must WRITE both artifacts (proves the negatives are not blanket failures)
d, s = sandbox("pos")
rc, out = run("pos", d, s, neg="")
wrote = os.path.isfile(os.path.join(d, "setups", NEWORD + ".json"))
restamp = "RESTAMPED" in out
ok = rc == 0 and wrote and restamp and "OK rows written" in out
print(("PASS " if ok else "FAIL ") + f"{'POSITIVE':10s} rc={rc} wrote={wrote} restamp={restamp}")
if ok:
    new = json.load(open(os.path.join(d, "setups", NEWORD + ".json")))
    dec = [m for m in new["measurements"] if str(m["metric"]).startswith("decode")]
    print(f"         positive check: {len(new['measurements'])} measurements, {len(dec)} decode cells, "
          f"values {[m['value'] for m in dec]}, n {[m['n'] for m in dec]}")
    if len(dec) != 4 or any(m["n"] != 2 for m in dec):
        print("FAIL positive: decode cells wrong shape"); fails += 1
shutil.rmtree(d, ignore_errors=True); shutil.rmtree(s, ignore_errors=True)

print(f"\nSELFTEST {'ALL PASS' if fails == 0 else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
