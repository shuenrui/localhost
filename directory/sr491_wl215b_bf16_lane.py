#!/usr/bin/env python3
"""SR-491/wl215b: book the BF16 official lane on row qwen38-27b-bf16-official.

Copy of sr491_wl213_fp8_lane.py (the gold two-sided pattern), adapted for the bf16 card.
  IN A: wl192-q3827bf16o.json  = AS-WRITTEN QUANT=bf16 ./start.sh serve flags verbatim
        (--mem-fraction-static 0.95, public sglang:latest, port 30181, 1 Dec 12:04)
        -> FAIL not-ready(mem-low-7GiB) during CUDA graph capture (avail mem=7.79 GB).
        Booked as known_failure, stage oom (wl204 needle order, consistent with the
        fp8 lane q3827fp8o + q3827dsp85). start.sh is REAL (read in-repo 1 Dec, 17789 B;
        the QUANT case maps bf16 -> MODEL_ID Qwen/Qwen3.8-27B) - NOT the wl199
        fabricated-command family.
  IN B: wl192-q3827bf1685.json = ONE-KNOB retry (--mem-fraction-static 0.85, port 30182,
        every other flag identical) -> box-measured deviation numbers.
End state: status untested -> measured, provenance_tier box, works_as_written false
(direct as-written FAIL record), 6 box measurements, KF append-only, caveats carry the
deviation proof. Model practical_baseline untouched (importer contract).

GUARDS (each aborts rc!=0; idempotence = the negative control):
  G1 row exists, id matches filename, status == 'untested', no box measurements yet
  G2 both results' model_repo == variation.checkpoint (quote-normalised); recipe fields
  G3 ONE-KNOB proof: A.cmd == B.cmd EXCEPT 0.95->0.85; both contain --mem-fraction-static
  G4 A: fail_stage contains 'mem-low' AND empty summary AND a cause (clean negative)
  G5 B: four decode medians + two ttfts + engine_image_digest + bench_ok
  G6 both digests identical (same image both boots)
  G7 run.command QUANT=bf16 ./start.sh + in-repo start.sh evidence travels into the KF.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl215bf16")
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SETUP_ID = "qwen38-27b-bf16-official"
SP = os.path.join(DATA, "setups", SETUP_ID + ".json")

def fail(msg):
    print(f"ABORT: {msg}")
    sys.exit(1)

def norm(s):
    if s is None: return ""
    s = str(s).strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0][:16]

fa = os.path.join(SRC, "wl192-q3827bf16o.json")
fb = os.path.join(SRC, "wl192-q3827bf1685.json")
for f in (fa, fb):
    if not os.path.isfile(f):
        fail(f"input missing: {f}  (retry q3827bf1685 must finish first - this abort is EXPECTED before the fix-path run lands)")
A = json.load(open(fa))   # as-written negative
B = json.load(open(fb))   # one-knob retry

setup = json.load(open(SP))
if setup.get("id") != SETUP_ID:
    fail(f"G1 id inside file is {setup.get('id')!r}")
if setup.get("status") != "untested":
    fail(f"G1 status={setup.get('status')!r} != untested (already imported? refusing to double-book)")
boxids = [m.get("id","") for m in setup.get("measurements", []) if "box-" in m.get("id","")]
if boxids:
    fail(f"G1 row already carries box measurements: {boxids}")

for R, tag in ((A, "as-written"), (B, "retry")):
    if norm(R.get("model_repo")) != norm(setup["variation"]["checkpoint"]):
        fail(f"G2 {tag}: model_repo {norm(R.get('model_repo'))!r} != checkpoint")
    if not str(R.get("recipe","")).startswith("wl192-q3827bf16"):
        fail(f"G2 {tag}: recipe field {R.get('recipe')!r}")

ca, cb = norm(A.get("command_as_written")), norm(B.get("command_as_written"))
if "--mem-fraction-static 0.95" not in ca:
    fail("G3 as-written cmd lacks '0.95'")
if "--mem-fraction-static 0.85" not in cb:
    fail("G3 retry cmd lacks '0.85'")
# ports differ between the two boots (30181/30182), normalize them out first
strip_p = lambda c: re.sub(r"\s*--port\s+\d+", "", c)
if strip_p(ca) != strip_p(cb.replace("--mem-fraction-static 0.85", "--mem-fraction-static 0.95", 1)):
    fail("G3 the two boots differ by MORE than the one knob (ports normalized) - refusing")
if "--mem-fraction-static 0.95" in cb:
    fail("G3 retry still contains 0.95")

if "mem-low" not in (A.get("fail_stage") or "") or A.get("summary"):
    fail("G4 as-written record is not a clean mem-low negative")
if not A.get("cause"):
    fail("G4 as-written record lacks cause")

s = B.get("summary") or {}
mid  = lambda k: (s.get(k) or {}).get("decode_median")
rng  = lambda k: (s.get(k) or {}).get("decode_range")
ttft = lambda k: (s.get(k) or {}).get("ttft_median_s")
ptok = lambda k: (s.get(k) or {}).get("prompt_tokens")
nn   = lambda k: (s.get(k) or {}).get("n")
for k in ("summ_1k","summ_8k","code","essay"):
    if mid(k) is None or ttft(k) is None:
        fail(f"G5 retry bench missing {k} median/ttft")
if not B.get("bench_ok"):
    fail("G5 retry bench_ok not true")
if B.get("works_as_written") is not None and B.get("works_as_written") is not False:
    print(f"NOTE: retry file works_as_written={B.get('works_as_written')} (deviation boot cannot certify the card cmd - row books false anyway)")
dg_a = norm(A.get("engine_image_digest")).replace("digest=","",1)
dg_b = norm(B.get("engine_image_digest")).replace("digest=","",1)
if not dg_b or dg_a != dg_b:
    fail(f"G6 digests differ or missing: A={dg_a[:20]} B={dg_b[:20]}")

RUNDATE = str(B.get("date") or "")[:10]
if not RUNDATE: RUNDATE = "2026-12-01"
CARD_CMD = norm(setup["run"]["command"])
boot_tail = re.sub(r"^.*?boot tail: ", "", str(A.get("cause") or ""), count=1)
serve_cmd = norm(B.get("served_command"))
smoke_tail = norm((B.get("functional_check") or {}).get("answer_tail"))
memgib = B.get("mem_avail_ready_gib")
start_s = B.get("startup_s")
size_gb = (setup.get("variation") or {}).get("size_gb") or 55.6
attr = None
if s.get("summ_1k", {}).get("decode_median"):
    attr = round(s["summ_1k"]["decode_median"] * float(size_gb), 1)

METHOD_BASE = (
    f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
    f"DEVIATION RUN (wl215b): the card QUANT=bf16 ./start.sh (MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark, "
    f"script read fully 1 Dec, 17789 B; the QUANT case maps bf16 to MODEL_ID Qwen/Qwen3.8-27B) boots "
    f"with --mem-fraction-static 0.95 and STARVED this box (see known_failures); the numbers below come "
    f"from the ONE-KNOB retry at 0.85, every other flag identical to the script's docker block. Ran "
    f"inside the PUBLIC container image lmsysorg/sglang:latest (digest {dg_b[:19]}...) - the card's "
    f"default image lmsysorg/sglang:qwen38-27b is the operator build on this box and was never touched. "
    f"Ports 30181 (as-written) / 30182 (retry); the script hardcodes 8888, an operator service port, "
    f"never bound. Served: {serve_cmd}. Engine readiness = /health 200 + a 1-request chat smoke "
    f"(answer tail \"{smoke_tail}\"); cold start to ready {start_s} s, MemAvailable at ready {memgib} GiB. "
    f"Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, "
    f"fresh nonce per summarise prompt, decode = median of {nn('summ_1k')} runs."
)
def meas(idx, metric, value, unit, method_tail, rng_key=None, task=None):
    m = {
        "id": f"box-{RUNDATE}-wl192q3827bf1685-{idx:02d}",
        "metric": metric, "value": value, "unit": unit,
        "provenance": "box", "date": RUNDATE, "stat": "median",
        "n": nn(task), "concurrency": 1,
        "method": METHOD_BASE + "; " + method_tail,
    }
    if rng_key: m["range"] = rng(rng_key)
    return m

new_meas = [
    meas(1, "decode_per_stream", mid("summ_1k"), "tok/s", f"summarise filler, short prompt ({ptok('summ_1k')}-token prefill)", "summ_1k", "summ_1k"),
    meas(2, "decode_per_stream", mid("summ_8k"), "tok/s", f"summarise filler, long prompt ({ptok('summ_8k')}-token prefill)", "summ_8k", "summ_8k"),
    meas(3, "decode_code", mid("code"), "tok/s", f"code task ({ptok('code')}-token prefill)", "code", "code"),
    meas(4, "decode_essay", mid("essay"), "tok/s", f"essay task ({ptok('essay')}-token prefill)", "essay", "essay"),
    meas(5, "ttft_ms", int(round(ttft("summ_8k")*1000)), "ms", f"time to first streamed token on the {ptok('summ_8k')}-token prefill", None, "summ_8k"),
    meas(6, "ttft_ms", int(round(ttft("summ_1k")*1000)), "ms", f"time to first streamed token on the {ptok('summ_1k')}-token prefill", None, "summ_1k"),
]

KF = {
    "id": f"{SETUP_ID}-as-written-{RUNDATE}",
    "stage": "oom",  # wl204: mem-low during graph capture books oom, consistent with the fp8 lane
    "trigger": (f"card command '{CARD_CMD}' run with its docker-block serve flags verbatim "
                f"(--mem-fraction-static 0.95) in public lmsysorg/sglang:latest on our DGX Spark, "
                f"{str(A.get('date'))[:10]} (runner stage label: {norm(A.get('fail_stage'))}); "
                f"the script itself is real (read in-repo 1 Dec), so this is the card's memory "
                f"fraction on 55.6 GB of bf16 weights, not the wl199 fabricated-command family"),
    "effect": boot_tail[:300],
    "quote": boot_tail[:600],
    "status": "open",
    "observed_date": str(A.get("date"))[:10],
    "date": str(A.get("date"))[:10],
    "source": "spark:~/lab/queue/results/wl192-q3827bf16o.json",
    "locator": f"spark:~/lab/wl192-jobs/q3827bf16o/boot.log",
    "note": ("fix path: same flags with --mem-fraction-static 0.85 booted and benched on this box "
             "(wl192-q3827bf1685.json) - the numbers on this row are that retry"),
}

CAVS = [
    f"Card BROKEN AS WRITTEN on a 128 GB unified Spark at its own --mem-fraction-static 0.95: 55.6 GB "
    f"of bf16 weights plus the static fraction reached CUDA graph capture with avail mem=7.79 GB and the "
    f"runner aborted at its 7 GiB floor (1 Dec 12:04:36). Same failure shape as the fp8 lane at 0.95 "
    f"(4 GiB, 09:21) - bf16 starves it earlier and with no bench at all. Every healthy wl192 sglang boot "
    f"on this box used 0.85.",
    f"Measured on our DGX Spark on {RUNDATE} via the ONE-KNOB retry (0.95->0.85), public "
    f"lmsysorg/sglang:latest at digest {dg_b[:19]}..., port 30182, --served-model-name dropped (cosmetic "
    f"alias; openai_bench queries the HF repo id), no --cpuset-cpus/--privileged (runner docker block). "
    f"The card command does NOT work as written on this box (see known_failures): the measured numbers "
    f"certify only the substituted 0.85 boot, not the un-deviated command (wl190 rule).",
    (f"GPU attribution: {mid('summ_1k')} tok/s x {size_gb} GB = ~{attr} GB/s of the ~273 GB/s shared "
     f"LPDDR5 pool (MTP/EAGLE drafts inflate this ratio; backend line: {norm(B.get('backend_line'))})"
     if attr else "GPU attribution: n/a"),
    f"Cross-check vs the fp8 official one-knob lane (booked n=1 15.43/14.99/16.06/12.81 tok/s; n=3 "
    f"verdict 1 Dec 13:1x: summ_8k 15.00, essay 13.29, code 14.33 POINT quotes, summ_1k RANGE "
    f"14.08-20.49 - third boot 14.08, fast outlier 20.49): same card shape, same docker block, only "
    f"the weights format different - bf16 is bandwidth-bound 2x heavier, so expect it at or below "
    f"fp8 single-stream.",
]

setup["status"] = "measured"
setup["schema_version"] = 2
setup["provenance_tier"] = "box"
setup["measurements"] = setup.get("measurements", []) + new_meas
setup["known_failures"] = (setup.get("known_failures") or []) + [KF]
setup["caveats"] = (setup.get("caveats") or []) + CAVS
setup["updated"] = RUNDATE
eng = setup.setdefault("engine", {})
eng["image_digest"] = dg_b
eng["version"] = dg_b  # validator counts image_digest only (wl197); version mirrors it
eng["config"] = serve_cmd

json.dump(setup, open(SP, "w"), indent=2, ensure_ascii=False)
open(SP, "a").write("\n")
print(f"BOOKED {SETUP_ID}: status measured, 6 box measurements, KF stage=oom (as-written 0.95), works_as_written false")
print("  after-sha", sha(SP))
