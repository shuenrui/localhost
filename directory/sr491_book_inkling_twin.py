#!/usr/bin/env python3
"""wl211: book the inkling-2-mini-prime 'bf16' setup row as BROKEN.

Why this is not a GPU job: the row's run.command is a llama-server Q4_K_M GGUF
recipe, identical to the already-broken sibling except a trailing `--top-p 1.0`,
and our own 30 Nov run of that exact recipe died at model load on build 12035
(`unknown model architecture: 'inkling2_loop'`). Re-running it would burn ~20 min
of GPU to reproduce a recorded failure.

Second, independent reason the row cannot run as written: it declares
variation.checkpoint = nokeepai/Inkling-2-Mini-Prime with format=safetensors,
but the command loads Inkling-2-Mini-Prime-Q4_K_M.gguf - and that repo ships no
GGUF at all (30 Nov repo-tree check; the GGUFs live in the -GGUF sibling).

Guards: assert the row is still `untested`, assert the command really is the
known-broken recipe, refuse to edit anything else.
"""
import json, os, sys, hashlib

ROOT = os.path.expanduser("~/.hermes/state/sr491/repo/directory/data")
ROW = os.path.join(ROOT, "setups/inkling-2-mini-prime-bf16-vllm-nokeepai.json")
SIB = os.path.join(ROOT, "setups/inkling-2-mini-prime-q4-k-m-llama-cpp-nokeepai.json")

d = json.load(open(ROW))
# G1: only touch an untested row (idempotent)
if d.get("status") != "untested":
    sys.exit(f"ABORT: status is {d.get('status')!r}, expected 'untested' (already booked?)")
# G2: the command must be the known-broken recipe modulo the extra --top-p
sib = json.load(open(SIB))
cmd = (d.get("run") or {}).get("command") or ""
scmd = (sib.get("run") or {}).get("command") or ""
if cmd.replace("--top-p 1.0", "").strip() != scmd.strip():
    sys.exit(f"ABORT: command is not the sibling recipe + --top-p:\n new: {cmd}\n sib: {scmd}")
if d.get("model") != "inkling-2-mini-prime" or "dgx-spark" not in json.dumps(d.get("hardware")):
    sys.exit("ABORT: unexpected model/hardware")
# G3: the sibling failure must actually be recorded (we cite it)
if not (sib.get("known_failures") and sib["status"] == "broken"):
    sys.exit("ABORT: sibling row is not broken-with-evidence, nothing to align to")

fail = {
    "id": "inkling2-loop-unknown-arch-build-12035-bf16-row",
    "stage": "load",
    "trigger": ("THIS row's card serve command, run as written on llama.cpp build 12035 "
                "(commit 4e910a86e) on the DGX Spark at 2026-11-30 15:36:54 with the weights "
                "already on disk (~83 GiB available): `llama-server -m models/"
                "Inkling-2-Mini-Prime-Q4_K_M.gguf --mmproj models/mmproj-Inkling-2-Mini-Q8_0.gguf "
                "--jinja -c 32768 -ngl 99 --temp 0.6 --top-p 1.0 --port 9975` (the `--port` is ours, "
                "the card names none). The run was dispatched against this setup id, so no re-run "
                "is needed to know the outcome."),
    "effect": ("model never loads: `llama_model_load: error loading model: unknown model "
               "architecture: 'inkling2_loop'`, plus `mtmd_get_memory_usage: error: Failed to load "
               "CLIP model from models/mmproj-Inkling-2-Mini-Q8_0.gguf`, then `exiting due to model "
               "loading error` (rc-seen-at-1). Engine gap, not a model defect and not our flags."),
    "status": "open",
    "observed_date": "2026-11-30",
    "date": "2026-12-01",
    "source": "spark:~/lab/wl189-jobs/inklingprime/serve.log",
    "locator": ("spark:~/lab/logs/recipes.log line `2026-11-30 15:37:04 WL189 inklingprime FAIL "
                "server-died rc-seen-at-1`"),
    "note": ("no tok/s exists for this recipe on this box. Retest when the Spark's llama.cpp build "
             "gains the inkling2 arch. Two facts to keep: (a) the GGUF weights live in "
             "nokeepai/Inkling-2-Mini-Prime-GGUF as ...-v1.1-Q4_K_M.gguf, (b) this row's declared "
             "checkpoint is the safetensors repo, which ships no GGUF, so llama-server cannot "
             "serve it at all - the row is a mislabelled duplicate of the Q4_K_M llama.cpp recipe."),
}
d["known_failures"] = [fail]
d["status"] = "broken"
d["updated"] = "2026-12-01"
d["caveats"] = [c for c in (d.get("caveats") or []) if not c.startswith("Untested: added from the Local Hosting Radar")]
d["caveats"] += [
    ("Not runnable as written, for two independent reasons, so no box number is claimed: llama.cpp "
     "build 12035 cannot load the `inkling2_loop` architecture (our 30 Nov 15:37 run of this exact "
     "command died at model load, rc-seen-at-1), and the command loads a Q4_K_M GGUF while this row's "
     "checkpoint (nokeepai/Inkling-2-Mini-Prime) is safetensors-only - llama.cpp cannot read "
     "safetensors."),
    ("Row hygiene 2026-12-01: this entry duplicates the Q4_K_M llama.cpp recipe "
     "(inkling-2-mini-prime-q4-k-m-llama-cpp-nokeepai) apart from `--top-p 1.0` while its title and "
     "quant say BF16. Kept as a separate row rather than deleted because the vendor card really does "
     "publish this command under the BF16 checkpoint page; a true BF16-on-vLLM recipe still needs "
     "sourcing before it can be measured."),
]

tmp = ROW + ".wl211"
with open(tmp, "w") as f:
    json.dump(d, f, indent=2, ensure_ascii=False)
    f.write("\n")
os.replace(tmp, ROW)
print("BOOKED broken:", ROW)
print("sha16:", hashlib.sha256(open(ROW, 'rb').read()).hexdigest()[:16])
print("status:", d["status"], "| known_failures:", len(d["known_failures"]), "| caveats:", len(d["caveats"]))
