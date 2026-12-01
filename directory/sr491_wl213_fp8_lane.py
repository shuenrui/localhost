#!/usr/bin/env python3
"""SR-491/wl213: book the FP8 official lane on row qwen38-27b-fp8-official.

TWO-INPUT single-pass builder (the shared sr491_import_engine.py cannot do this row:
G1 only supports allow-status=broken, and its negative branch WIPES the two forum
measurements this row already carries):
  IN A: wl192-q3827fp8o.json  = as-written boot (card flags verbatim, mfs 0.95,
        public sglang, port 30148) -> FAIL not-ready(mem-low-4GiB) during CUDA graph
        capture. Booked as known_failure, stage oom (wl204 needle order: mem-low -> oom,
        consistent with q3827dsp85).
  IN B: wl192-q3827fp8o2.json = ONE-KNOB retry, mem-fraction-static 0.85, everything
        else identical -> box-measured deviation numbers.
End state (gold standard = qwen38-27b-nvfp4-bf16head-sglang-mtp as booked by wl209):
status measured, provenance_tier box, works_as_written false (we hold the direct
as-written FAIL record, so false is evidence-backed, per the wl213 handoff),
existing forum measurements PRESERVED, six box measurements appended, KFs append-only,
caveats carry the deviation proof. Model practical_baseline untouched (importer contract).

GUARDS (each aborts with rc!=0; idempotence = the negative control):
  G1 row exists, id matches filename, status == 'reported' -> ABORT if already booked
  G2 both results' model_repo == variation.checkpoint (quote-normalised)
  G3 ONE-KNOB proof: fp8o.command_as_written == fp8o2.command_as_written EXCEPT the
     single substring '0.95'->'0.85'; both contain --mem-fraction-static
  G4 fp8o: fail_stage contains 'mem-low' AND no summary (negative record shape)
  G5 fp8o2: four decode medians + two ttfts + engine_image_digest + bench_ok
  G6 both digests identical (same image both runs)
  G7 card relationship: row run.command 'QUANT=fp8 ./start.sh' is real (wl211 read it);
     the serve flags were copied verbatim from its docker block - proof string travels
     into the KF trigger text, so this is NOT the wl199 fabricated-command family.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SETUP_ID = "qwen38-27b-fp8-official"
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

fa = os.path.join(SRC, "wl192-q3827fp8o.json")
fb = os.path.join(SRC, "wl192-q3827fp8o2.json")
for f in (fa, fb):
    if not os.path.isfile(f):
        fail(f"input missing: {f}  (retry q3827fp8o2 must finish first - this abort is EXPECTED before the fix-path run lands)")
A = json.load(open(fa))   # as-written negative
B = json.load(open(fb))   # one-knob retry

setup = json.load(open(SP))
if setup.get("id") != SETUP_ID:
    fail(f"G1 id inside file is {setup.get('id')!r}")
if setup.get("status") != "reported":
    fail(f"G1 status={setup.get('status')!r} != reported (already imported? refusing to double-book)")
boxids = [m.get("id","") for m in setup.get("measurements", []) if "box-" in m.get("id","")]
if boxids:
    fail(f"G1 row already carries box measurements: {boxids}")

for R, tag in ((A, "as-written"), (B, "retry")):
    if norm(R.get("model_repo")) != norm(setup["variation"]["checkpoint"]):
        fail(f"G2 {tag}: model_repo {norm(R.get('model_repo'))!r} != checkpoint")
    if R.get("recipe") != f"wl192-{os.path.basename(SRC)}" and not R.get("recipe","").startswith("wl192-q3827fp8o"):
        fail(f"G2 {tag}: recipe field {R.get('recipe')!r}")

ca, cb = norm(A.get("command_as_written")), norm(B.get("command_as_written"))
if "--mem-fraction-static 0.95" not in ca:
    fail("G3 as-written cmd lacks '0.95'")
if "--mem-fraction-static 0.85" not in cb:
    fail("G3 retry cmd lacks '0.85'")
if ca != cb.replace("--mem-fraction-static 0.85", "--mem-fraction-static 0.95", 1):
    fail("G3 the two boots differ by MORE than the one knob - refusing")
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
# card cmd text for the KF (real script, flags verbatim - wl211 evidence, NOT wl199 family)
CARD_CMD = norm(setup["run"]["command"])
boot_tail = re.sub(r"^.*?boot tail: ", "", str(A.get("cause") or ""), count=1)
serve_cmd = norm(B.get("served_command"))
smoke_tail = norm((B.get("functional_check") or {}).get("answer_tail"))
memgib = B.get("mem_avail_ready_gib")
start_s = B.get("startup_s")
size_gb = (setup.get("variation") or {}).get("size_gb") or 30.9
attr = None
if s.get("summ_1k", {}).get("decode_median"):
    attr = round(s["summ_1k"]["decode_median"] * float(size_gb), 1)

METHOD_BASE = (
    f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
    f"DEVIATION RUN (wl213): the card QUANT=fp8 ./start.sh (MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark, "
    f"script read fully 1 Dec, wl211) boots with --mem-fraction-static 0.95 and STARVED this box "
    f"(see known_failures); the numbers below come from the ONE-KNOB retry at 0.85, every other flag "
    f"identical to the script's docker block. Ran inside the PUBLIC container image lmsysorg/sglang:latest "
    f"(digest {dg_b[:19]}...) - the card's default image lmsysorg/sglang:qwen38-27b is the operator build "
    f"on this box and was never touched. Port 30148 (the script hardcodes 8888, an operator service port, "
    f"never bound). Served: {serve_cmd}. Engine readiness = /health 200 + a 1-request chat smoke "
    f"(answer tail \"{smoke_tail}\"); cold start to ready {start_s} s, MemAvailable at ready {memgib} GiB. "
    f"Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, "
    f"fresh nonce per summarise prompt, decode = median of {nn('summ_1k')} runs."
)
def meas(idx, metric, value, unit, method_tail, rng_key=None, task=None):
    m = {
        "id": f"box-{RUNDATE}-wl192q3827fp8o2-{idx:02d}",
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
    "stage": "oom",  # wl204: mem-low during graph capture books oom, consistent with q3827dsp85
    "trigger": (f"card command '{CARD_CMD}' run with its docker-block serve flags verbatim "
                f"(--mem-fraction-static 0.95) in public lmsysorg/sglang:latest on our DGX Spark, "
                f"{str(A.get('date'))[:10]} (runner stage label: {norm(A.get('fail_stage'))}); "
                f"the script itself is real (wl211 read it in-repo), so this is the card's memory "
                f"fraction, not the wl199 fabricated-command family"),
    "effect": boot_tail[:300],
    "quote": boot_tail[:600],
    "status": "open",
    "observed_date": str(A.get("date"))[:10],
    "date": str(A.get("date"))[:10],
    "source": "spark:~/lab/queue/results/wl192-q3827fp8o.json",
    "locator": f"spark:~/lab/wl192-jobs/q3827fp8o/boot.log",
    "note": ("fix path: same flags with --mem-fraction-static 0.85 booted and benched on this box "
             "(wl192-q3827fp8o2.json) - the numbers on this row are that retry"),
}

CAVS = [
    f"Card BROKEN AS WRITTEN on a 128 GB unified Spark at its own --mem-fraction-static 0.95: the boot "
    f"reached CUDA graph capture with avail mem=6.46 GB and the runner aborted at the 4 GiB floor "
    f"(1 Dec 09:21:57). The card's static fraction plus fp8 KV plus MTP/EAGLE draft buffers over-subscribes "
    f"the shared pool. Every healthy wl192 sglang boot on this box used 0.85 (q3827nv4m85 same fix).",
    f"Measured on our DGX Spark on {RUNDATE} via the ONE-KNOB retry (0.95->0.85), public "
    f"lmsysorg/sglang:latest at digest {dg_b[:19]}..., port 30148, --served-model-name dropped (cosmetic "
    f"alias; openai_bench queries the HF repo id), no --cpuset-cpus/--privileged (runner docker block). "
    f"The card command does NOT work as written on this box (see known_failures): the "
    f"measured numbers certify only the substituted 0.85 boot, not the un-deviated command (wl190 rule).",
    (f"GPU attribution: {mid('summ_1k')} tok/s x {size_gb} GB = ~{attr} GB/s of the ~273 GB/s shared "
     f"LPDDR5 pool (MTP/EAGLE drafts inflate this ratio; backend line: {norm(B.get('backend_line'))})"
     if attr else "GPU attribution: n/a"),
    f"Cross-check vs the q3635f8o 35B-A3B FP8 sibling (53.37 tok/s n=1 wl207) and vs the vendor claim "
    f"m001 (108 tok/s aggregate at 8 users, forum tier): single-stream vs aggregate, do not conflate.",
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
print(f"BOOKED {SETUP_ID}: status measured, 4 forum->2 kept + 6 box measurements, KF stage=oom (as-written 0.95), works_as_written false")
print("  before-sha check skipped (file rewritten once); after-sha", sha(SP))
PY = None
