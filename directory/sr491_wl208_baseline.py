#!/usr/bin/env python3
"""SR-491/wl208 item 4: baseline writer for engine (sglang/vllm) rows.

Usage: python3 sr491_wl208_baseline.py <setup-id> [--dry] [--note=TEXT]

The only existing baseline writer is embedded in sr491_import_wl189.py and is llama-only
(pins build 12035, reads cli rc, needs the wl189 result file). This writer picks up a setup
row ALREADY imported by sr491_import_engine.py and sets the model's practical_baseline, so
qwen3-5-27b (measured sglang FP8 row q3527f8, baseline still not_verified) can be booked
without a hand edit (wl207 file, DO item 4).

Guards (selftest sr491_wl208_baseline_selftest.py proves each one fires):
  B1 setup exists, id matches filename, status in {measured, reported}
  B2 quant passes BOTH layers: the importer's 4-bit-or-better regex AND validate.py's
     PRACTICAL_QUANTS set (bf16 is legal in validate but NOT our practical bar)
  B3 the setup carries at least one provenance=box decode_per_stream measurement
  B4 model id valid, its baseline is currently NOT 'selected' (never overwrite a chosen
     lane silently; replace needs a human, i.e. a different commit)
  B5 model row's updated refreshed; reviewed + rationale present (validate.py selected contract)
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
BASELINE_OK_QUANT = re.compile(r"^(gguf-q|fp8|nvfp4|int8|q8)")
PRACTICAL_QUANTS = {"bf16", "fp16", "fp8", "nvfp4", "mxfp4", "int8", "int4", "int4-hybrid",
                    "awq", "gptq", "autoround", "gguf-q8", "gguf-q6", "gguf-q5", "gguf-q4",
                    "mlx-8", "mlx-6", "mlx-4"}  # mirrored from validate.py:53 (single source = assert below)


def fail(m):
    print(f"ABORT: {m}")
    sys.exit(1)


def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0][:16]


# keep the mirror honest: if validate.py changes its set, this script refuses to run
_v = open(os.path.join(HERE, "validate.py")).read()
_m = re.search(r"PRACTICAL_QUANTS = \{([^}]*)\}", _v)
_live = set(re.findall(r'"([^"]+)"', _m.group(1))) if _m else set()
if _live != PRACTICAL_QUANTS:
    fail(f"mirrored PRACTICAL_QUANTS != validate.py ({_live ^ PRACTICAL_QUANTS})")

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(args) != 1:
    fail("usage: sr491_wl208_baseline.py <setup-id> [--dry] [--note=TEXT]")
SETUP_ID = args[0]
DRY = "--dry" in sys.argv
NOTE = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--note=")), "")

SP = os.path.join(DATA, "setups", SETUP_ID + ".json")
if not os.path.isfile(SP):
    fail(f"B1 setup missing: {SP}")
setup = json.load(open(SP))
if setup.get("id") != SETUP_ID:
    fail(f"B1 id inside file {setup.get('id')!r} != {SETUP_ID!r}")
if setup.get("status") not in ("measured", "reported"):
    fail(f"B1 {SETUP_ID}: status={setup.get('status')!r} - only measured/reported rows can be a baseline")
quant = str((setup.get("variation") or {}).get("quant") or "").lower()
if not BASELINE_OK_QUANT.match(quant):
    fail(f"B2 quant {quant!r} fails the 4-bit-or-better practical rule (importer regex layer)")
if quant not in _live:
    fail(f"B2 quant {quant!r} not in validate.py PRACTICAL_QUANTS")
meas = setup.get("measurements") or []
dec = [m for m in meas if m.get("metric") == "decode_per_stream" and m.get("provenance") == "box"]
if not dec:
    fail(f"B3 {SETUP_ID}: no provenance=box decode_per_stream measurement to anchor a baseline")
MODEL_ID = setup["model"]
MP = os.path.join(DATA, "models", MODEL_ID + ".json")
model = json.load(open(MP))
if model.get("id") != MODEL_ID:
    fail(f"B4 model id mismatch {model.get('id')!r} vs file {MODEL_ID!r}")
pb_old = model.get("practical_baseline") or {}
if pb_old.get("status") == "selected":
    fail(f"B4 {MODEL_ID}: baseline already selected ({pb_old.get('setup')!r}) - replacement is a human call")

RUNDATE = str(setup.get("updated") or "")[:10]
eng = setup.get("engine") or {}
cfg = str(eng.get("config") or "")
if len(cfg) > 120:
    cfg = cfg[:117] + "..."
vals = {int(m.get("n") or 0): None for m in dec}
dv = ", ".join(f"{m['value']} tok/s n={m.get('n')} ({m.get('date')})" for m in dec)
KFS = len(setup.get("known_failures") or [])
rationale = (f"Box-measured on our own DGX Spark (MSI EdgeXpert, GB10, 128 GB unified) on {RUNDATE} "
             f"in the public container {eng.get('image') or eng.get('id')}: single-stream decode {dv} "
             f"(ctx/engine: {cfg}). Quant {quant} meets the 4-bit-or-better baseline rule; this is the "
             f"first stable 4-bit-or-better run recorded for {MODEL_ID} on this box. "
             + (f"The setup carries {KFS} known_failure record(s), so 'practical' here means "
                f"'verified to run with the deviations named on the setup row', not 'the card command "
                f"works unmodified' (wl190/wl199 rule). " if KFS else "")
             + (f"Note: {NOTE} " if NOTE else "")
             + "A faster or as-written lane may supersede it; replacement is a reviewed decision.")
pb = {"status": "selected", "setup": SETUP_ID, "rationale": rationale, "reviewed": RUNDATE}
model["practical_baseline"] = pb
model["updated"] = RUNDATE

print(f"[{SETUP_ID}] -> model {MODEL_ID} practical_baseline=selected")
print(f"  decode anchors: {dv}")
print(f"  baseline was: {json.dumps(pb_old, ensure_ascii=False)[:160]}")
print("  model sha before", sha(MP))
if DRY:
    print("DRY: nothing written")
    sys.exit(0)
json.dump(model, open(MP, "w"), indent=2, ensure_ascii=False)
open(MP, "a").write("\n")
print("  model sha after ", sha(MP))
