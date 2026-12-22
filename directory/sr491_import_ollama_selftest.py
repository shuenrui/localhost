#!/usr/bin/env python3
"""Self-test for sr491_import_ollama.py — wl229/wl240 discipline:
   * assert the ABORT TEXT, not just rc != 0 (a wrapper that aborts for the wrong reason passes)
   * prove the fixture files exist before believing any abort (an abort on a missing file is vacuous)
   * one POSITIVE case that must actually write, with the written shape checked against the
     validator's own enums (imported from validate.py, not re-typed)
   * prove the LIVE tree is untouched (sha before == sha after)
Sandbox via SR491_DATA, so no live data file is ever in the write path.
"""
import json, os, shutil, subprocess, sys, tempfile, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.join(HERE, "data")
IMP = os.path.join(HERE, "sr491_import_ollama.py")
RES = os.path.expanduser("~/.hermes/state/sr491/ollama/wl192-nb3bq6kollama.json")
BENCH = os.path.expanduser("~/.hermes/state/sr491/ollama/wl192-nb3bq6kollama.json.bench.json")
SID = "nanbeige4-3-3b-q4-k-m-llama-cpp-nanbeige"
MID = "nanbeige4-3-3b"

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

# import the validator's own enums so the positive test cannot disagree with the shipped gate
sys.path.insert(0, HERE)
import validate as V  # noqa: E402

fails = []

def run(env_extra, args):
    env = dict(os.environ); env.update(env_extra)
    r = subprocess.run([sys.executable, IMP] + args, capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr

def neg(name, mutate, expect, args=("--baseline-reason", "x")):
    sb = tempfile.mkdtemp(prefix="olio-neg-")
    shutil.copytree(os.path.join(LIVE, "setups"), os.path.join(sb, "setups"))
    shutil.copytree(os.path.join(LIVE, "models"), os.path.join(sb, "models"))
    sp = os.path.join(sb, "setups", SID + ".json"); mp = os.path.join(sb, "models", MID + ".json")
    # wl240: prove the fixture inputs exist BEFORE believing an abort
    if not (os.path.isfile(sp) and os.path.getsize(sp) > 200 and os.path.isfile(RES)):
        fails.append(f"{name}: FIXTURE MISSING — abort would be vacuous"); return
    rf = os.path.join(sb, "res.json"); res = json.load(open(RES))
    mutate(res, sp, mp)
    json.dump(res, open(rf, "w"))
    rc, out = run({"SR491_DATA": sb}, [rf, SID, "--dry"] + list(args))
    ok = (rc != 0) and (expect in out)
    print(("  PASS " if ok else "  FAIL ") + f"{name} rc={rc} expect~{expect!r}")
    if not ok:
        fails.append(f"{name}: rc={rc} out={out[:300]}")
    shutil.rmtree(sb, ignore_errors=True)

def keep(res, sp, mp):   # no-op mutator
    pass

def set_setup(field, val):
    def f(res, sp, mp):
        d = json.load(open(sp)); d[field] = val; json.dump(d, open(sp, "w"))
    return f

def patch_setup(path_key, val):
    def f(res, sp, mp):
        d = json.load(open(sp))
        cur = d
        for k in path_key[:-1]:
            cur = cur[k]
        cur[path_key[-1]] = val
        json.dump(d, open(sp, "w"))
    return f

def patch_res(path_key, val):
    def f(res, sp, mp):
        cur = res
        for k in path_key[:-1]:
            cur = cur[k]
        cur[path_key[-1]] = val
    return f

print("negative controls:")
neg("N1 already-measured", set_setup("status", "measured"), "G4")
neg("N2 engine not ollama", patch_setup(("engine", "id"), "llama-cpp"), "G4")
neg("N3 different command", patch_res(("command_as_written",), "ollama run other:Q4_K_M"), "G3")
neg("N4 works false", patch_res(("works_as_written",), False), "G2")
neg("N5 bench not ok", patch_res(("bench_ok",), False), "G2")
neg("N6 spread blow-up", patch_res(("summary", "summ_1k", "decode_range"), [20.0, 50.0]), "G5",
    args=())
neg("N7 no engine version", patch_res(("engine_version",), "ollama version is unknown"), "G6")
neg("N8 rows already booked", patch_setup(("measurements",), [{"metric": "decode_per_stream"}]), "G4")
neg("N9 missing median", patch_res(("summary", "code", "decode_median"), None), "G5", args=())
neg("N10 swap anchor absent", keep, "G8",
    args=("--summary-swap", "this string is not in the summary|||whatever"))
def select_baseline(res, sp, mp):
    d = json.load(open(mp))
    d["practical_baseline"] = {"status": "selected", "setup": "other-row",
                               "rationale": "x", "reviewed": "2026-12-01"}
    json.dump(d, open(mp, "w"))
neg("N11 baseline-reason on a selected model", select_baseline,
    "baseline-reason given but model status is")

# N12: --baseline-select on a model whose row quant fails the rule (fixture: swap quant to q2)
sb = tempfile.mkdtemp(prefix="olio-neg12-")
shutil.copytree(os.path.join(LIVE, "setups"), os.path.join(sb, "setups"))
shutil.copytree(os.path.join(LIVE, "models"), os.path.join(sb, "models"))
sp = os.path.join(sb, "setups", SID + ".json")
d = json.load(open(sp)); d["variation"]["quant"] = "gguf-q2"; json.dump(d, open(sp, "w"))
rf = os.path.join(sb, "res.json"); shutil.copy(RES, rf)
rc, out = run({"SR491_DATA": sb}, [rf, SID, "--dry", "--baseline-select"])
ok = rc != 0 and "G7" in out
print(("  PASS " if ok else "  FAIL ") + f"N12 select-with-bad-quant rc={rc}")
if not ok:
    fails.append(f"N12: rc={rc} out={out[:300]}")
shutil.rmtree(sb, ignore_errors=True)

# N13: --bench points at a file that does not exist. N14: bench rows DO have visible content,
# so the thinking-cutoff caveat and the prefill row must NOT be invented.
for nm, mk_bench, expect in (
        ("N13 bench file missing", None, "bench file missing"),
        ("N14 content present -> no fabricated cutoff caveat",
         lambda b: b["runs"].__setitem__(slice(None), [dict(r, text_tail="an answer") for r in b["runs"]]),
         "note: 12/12 runs have visible content")):
    sb = tempfile.mkdtemp(prefix="olio-neg13-")
    shutil.copytree(os.path.join(LIVE, "setups"), os.path.join(sb, "setups"))
    shutil.copytree(os.path.join(LIVE, "models"), os.path.join(sb, "models"))
    rf = os.path.join(sb, "res.json"); shutil.copy(RES, rf)
    bp = os.path.join(sb, "bench.json")
    if mk_bench:
        b = json.load(open(BENCH)); mk_bench(b); json.dump(b, open(bp, "w"))
    else:
        bp = os.path.join(sb, "nope.json")
    rc, out = run({"SR491_DATA": sb}, [rf, SID, "--dry", "--bench", bp])
    ok = (expect in out) if nm.startswith("N14") else (rc != 0 and expect in out)
    if nm.startswith("N14"):
        ok = ok and "Speed only" not in out
    print(("  PASS " if ok else "  FAIL ") + f"{nm} rc={rc}")
    if not ok:
        fails.append(f"{nm}: rc={rc} out={out[-300:]}")
    shutil.rmtree(sb, ignore_errors=True)

def dup_caveat(res, sp, mp):
    d = json.load(open(sp))
    d["caveats"] = list(d["caveats"]) + [d["caveats"][0]]
    json.dump(d, open(sp, "w"))
neg("N15 stale anchor appears twice", dup_caveat, "stale-caveat anchor count = 2", args=())

print("positive control (sandbox write):")
live_before = (sha(os.path.join(LIVE, "setups", SID + ".json")), sha(os.path.join(LIVE, "models", MID + ".json")))
sb = tempfile.mkdtemp(prefix="olio-pos-")
shutil.copytree(os.path.join(LIVE, "setups"), os.path.join(sb, "setups"))
shutil.copytree(os.path.join(LIVE, "models"), os.path.join(sb, "models"))
rf = os.path.join(sb, "res.json"); shutil.copy(RES, rf)
rc, out = run({"SR491_DATA": sb}, [rf, SID, "--bench", BENCH,
                                   "--baseline-reason", "test reason text",
                                   "--summary-swap", "nothing measured on our hardware yet|||measured on our DGX Spark"])
print(out)
if rc != 0 or "IMPORT-OK" not in out:
    fails.append(f"POSITIVE did not complete: rc={rc}")
else:
    d = json.load(open(os.path.join(sb, "setups", SID + ".json")))
    m = json.load(open(os.path.join(sb, "models", MID + ".json")))
    if d["status"] != "measured" or d["provenance_tier"] != "box":
        fails.append("POSITIVE: status/tier not booked")
    if len(d["measurements"]) != 9:
        fails.append(f"POSITIVE: expected 9 measurements (4 decode + 2 ttft + mem + cold + prefill), got {len(d['measurements'])}")
    if not any(c.startswith("Speed only") for c in d["caveats"]):
        fails.append("POSITIVE: the thinking-cutoff caveat is missing — read of the raw bench rows")
    if any("Nothing on this page is measured yet." in c for c in d["caveats"]):
        fails.append("POSITIVE: stale 'nothing measured' caveat survived next to real numbers (wl232 rule)")
    if not any(c.startswith("Previously untested: ") for c in d["caveats"]):
        fails.append("POSITIVE: the radar provenance caveat lost its Untested prefix marker")
    if sum(1 for x in d["measurements"] if x["metric"] == "prefill_tok_s") != 1:
        fails.append("POSITIVE: prefill row not booked")
    for mm in d["measurements"]:
        if mm["metric"] not in V.METRICS:
            fails.append(f"POSITIVE: metric {mm['metric']} not in validator enum")
        if mm["unit"] not in V.UNITS:
            fails.append(f"POSITIVE: unit {mm['unit']} not in validator enum")
        if mm.get("provenance") != "box" or not mm.get("date") or not mm.get("n") or not mm.get("method"):
            fails.append(f"POSITIVE: box row incomplete {mm.get('id')}")
    if "untested" in (d.get("slug_note") or "").lower():
        fails.append("POSITIVE: slug_note still says untested (wl232 decision-field rule)")
    if m["practical_baseline"]["status"] != "not_verified" or m["practical_baseline"]["setup"] is not None:
        fails.append("POSITIVE: baseline shape broken")
    if "nothing measured on our hardware yet" in m["summary"]:
        fails.append("POSITIVE: summary swap did not land")
    print("  positive measurement ids:", [x["id"] for x in d["measurements"]])
sb2 = tempfile.mkdtemp(prefix="olio-pos2-")
shutil.copytree(os.path.join(LIVE, "setups"), os.path.join(sb2, "setups"))
shutil.copytree(os.path.join(LIVE, "models"), os.path.join(sb2, "models"))
rf2 = os.path.join(sb2, "res.json"); shutil.copy(RES, rf2)
rc, out = run({"SR491_DATA": sb2}, [rf2, SID, "--baseline-select"])
d2 = json.load(open(os.path.join(sb2, "setups", SID + ".json")))
m2 = json.load(open(os.path.join(sb2, "models", MID + ".json")))
ok = (rc == 0 and m2["practical_baseline"]["status"] == "selected"
      and m2["practical_baseline"]["setup"] == SID
      and m2["practical_baseline"].get("rationale"))
print(("  PASS " if ok else "  FAIL ") + f"POS2 --baseline-select on gguf-q6 rc={rc} -> {m2['practical_baseline']['status']}")
if not ok:
    fails.append(f"POS2: rc={rc} out={out[-200:]} baseline={m2['practical_baseline']}")
shutil.rmtree(sb2, ignore_errors=True)

live_after = (sha(os.path.join(LIVE, "setups", SID + ".json")), sha(os.path.join(LIVE, "models", MID + ".json")))
if live_before != live_after:
    fails.append("LIVE TREE TOUCHED BY SELFTEST")
print("live tree untouched:", live_before == live_after)
shutil.rmtree(sb, ignore_errors=True)

print()
if fails:
    print("SELFTEST FAIL")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("SELFTEST ALL PASS")
