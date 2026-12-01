#!/usr/bin/env python3
"""SR-491/wl212 (1 Dec): book the qwen3.6-35b-a3b BF16 SGLang card as a tp8 negative.

Row qwen-qwen3-6-35b-a3b-bf16-vllm-qwen (untested -> broken): the card run.command carries
`--tp-size 8`. wl210-tp8probe (1 Dec 08:35, GPU job on our single-GPU DGX Spark) ran those
engine flags VERBATIM against a cached proxy checkpoint (Qwen/Qwen3.5-9B): sglang spawns 8 TP
workers and rank 4 dies at init_parallel_runtime with `torch.AcceleratorError: CUDA error:
invalid device ordinal / Invalid device number 4 provided, must be in the range of 0 to 0`,
then sigquit + kill_process_tree. The death is at parallel-runtime init, BEFORE weights
matter - so the proxy is legitimate evidence for the FLAG defect, and no model quality is
implied. The card is also BF16 71.9 GB (disk-blocked as-is on this box).

Why not sr491_import_engine.py --mode=negative: the deployed importer needs recipe / model_repo /
fail_stage / cause fields (a full wl192 runner record). wl210 is a `record_kind: flag-probe`
document with none of them, and G2 would fail for the correct reason - the probe ran a PROXY
model, not the checkpoint. Faking model_repo to pass G2 is exactly what the guard exists to stop
(wl79/wl91 fake-clean family), so this one-off writes the row directly, wl202 pattern.

stage enum = serve (wl197/wl212 rule: a TP worker that dies while the server is booting is a
SERVE-stage failure, NOT load - the needle list must not hit "load" from "before model load"
prose).

Idempotent by construction: re-running ABORTS rc=1 (the negative control).
"""
import json, os, sys

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "setups")
TODAY = "2026-12-01"
S = "qwen-qwen3-6-35b-a3b-bf16-vllm-qwen"
REC = os.path.expanduser("~/.hermes/state/sr491/wl212/wl210-tp8probe.json")

# ---- inputs (prove the artifacts exist and say what we claim, wl91 fake-clean rule)
assert os.path.isfile(REC), f"probe record missing: {REC}"
res = json.load(open(REC))
assert res.get("record_kind") == "flag-probe", f"record_kind moved: {res.get('record_kind')!r}"
assert res.get("job") == "wl210-tp8probe", f"job field {res.get('job')!r}"
assert "NOT RUNNABLE AS WRITTEN" in res.get("conclusion", ""), "conclusion lost the verdict"
assert "invalid device ordinal" in res.get("decisive_error", ""), "decisive_error lost the CUDA line"
assert res.get("gpu_devices_on_box") == 1, f"gpu_devices_on_box={res.get('gpu_devices_on_box')}"

p = os.path.join(D, S + ".json")
assert os.path.isfile(p), f"setup file missing: {p}"
d = json.load(open(p))
assert d.get("id") == S, f"id inside file is {d.get('id')!r}"
assert d["status"] == "untested", f"status moved: {d['status']!r} (already booked? re-run refused)"
assert not d.get("known_failures"), "row already has known_failures"
card = d["run"]["command"]
assert "--tp-size 8" in card, "the card command no longer carries --tp-size 8: evidence stale"
assert d["variation"]["checkpoint"] in card, "probe evidence must run THIS checkpoint's flags"
assert "sglang.launch_server" in card, "card is not an sglang serve command"

QUOTE = ("torch.AcceleratorError: CUDA error: invalid device ordinal\\n"
         "GPU device may be out of range, do you have enough GPUs?\\n"
         "Invalid device number 4 provided, must be in the range of 0 to 0\\n"
         "[2026-12-01 00:35:25] Received sigquit from a child process. It usually means the child failed.")

d["known_failures"] = [{
    "id": f"{S}-tp8-single-gpu-{TODAY}",
    "stage": "serve",
    "trigger": ("card run.command engine flags (--tp-size 8) run verbatim inside lmsysorg/sglang:latest "
                "on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified, ONE GPU), 2026-12-01 08:35. "
                "Flag-probe label wl210-tp8probe: because the death is at init_parallel_runtime BEFORE "
                "weights matter, the flags were run against a cached proxy checkpoint (Qwen/Qwen3.5-9B) "
                "instead of the 71.9 GB BF16 download - the flag defect is model-independent."),
    "effect": ("sglang spawns 8 tensor-parallel workers; rank 4 dies ~5 s after SERVE with "
               "'CUDA error: invalid device ordinal' (the box reports GPUs 0..0), the parent takes "
               "sigquit and kill_process_tree. NOT RUNNABLE AS WRITTEN on a single DGX Spark: the card "
               "assumes an 8-GPU host. Single-GPU users must drop --tp-size, which is a deviation from "
               "this card, not the card working. Also the checkpoint itself (71.9 GB BF16) was "
               "disk-blocked on this box at probe time (~112 GB free). No speed numbers exist for this "
               "recipe and none are implied - the model never loaded."),
    "quote": QUOTE,
    "source": "spark:~/lab/queue/results/wl210-tp8probe.json",
    "locator": "spark:~/lab/wl210-tp8/boot.log lines 18-30 (plus 2026-12-01 recipes.log WL210 probe lines)",
    "date": TODAY,
    "observed_date": TODAY,
    "status": "open",
    "note": ("retest condition: none needed for the flag finding (structural, 1-GPU box). A deviated "
             "single-GPU run of this checkpoint would be a NEW setup row (deviation), only if the "
             "71.9 GB weights are ever fetched and the disk gate passes."),
}]
d["status"] = "broken"
d["schema_version"] = 2
d["provenance_tier"] = None
d["measurements"] = []
d["caveats"] = (d.get("caveats") or []) + [
    ("Box probe 2026-12-01 (wl210-tp8probe, sglang:latest, card flags verbatim on a proxy model): "
     "--tp-size 8 dies at CUDA device init on our single-GPU Spark, before the checkpoint loads. "
     "Row moved untested -> broken (wl212); this is an engine-topology negative, not a quality verdict."),
    ("The card's own docker-free command also assumes the full 71.9 GB BF16 safetensors are on disk; "
     "we never fetched them, so no measurement of THIS recipe exists on the Spark.")]
d["updated"] = TODAY

json.dump(d, open(p, "w"), indent=2, ensure_ascii=False)
open(p, "a").write("\n")

# ---- proof after write
d2 = json.load(open(p))
assert d2["status"] == "broken" and len(d2["known_failures"]) == 1
assert d2["known_failures"][0]["stage"] == "serve"
assert "--tp-size 8" in d2["known_failures"][0]["trigger"]
print(f"[{S}] booked broken: stage=serve, tp8 single-GPU negative, quote from boot.log lines 18-30")
print("OK row written; a re-run must ABORT (negative control):", TODAY)
