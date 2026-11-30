#!/usr/bin/env python3
"""SR-491/wl197: book the parser-free Kolibri-1.1 retest on the existing negative row.

The as-written card is already status=broken (unknown parser). wl197 dropped those flags and the
run still died - in 15 s, at arch recognition - so the honest verdict is that the vLLM route is
blocked by an upstream transformers arch gap, NOT by the card's flags or our memory pins.

Guards: the row must be the imported negative; the fix failure must not already be recorded
(idempotent); the result file must carry a fail_stage + cause.
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SP = os.path.join(HERE, "data", "setups", "kolibri-1-1-bf16-vllm-aleph-alpha.json")
RF = os.path.expanduser("~/.hermes/state/sr491/wl192/wl192-kolibri11bfix.json")
RUNDATE = "2026-11-30"
FID = "kolibri-1-1-vllm-transformers-unknown-model-type"

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0][:16]

res = json.load(open(RF))
assert res["recipe"] == "wl192-kolibri11bfix", res["recipe"]
assert res.get("fail_stage") and res.get("cause"), "result file has no failure record"
setup = json.load(open(SP))
assert setup["status"] == "broken", f"expected the imported negative, got {setup['status']}"
kf = setup.get("known_failures") or []
assert len(kf) == 1, f"expected exactly the as-written failure, got {len(kf)}"
assert not any(FID in (k.get("id") or "") for k in kf), "ABORT: fix retest already recorded"

kf.append({
    "id": FID,
    "stage": "load",
    "trigger": ("deviation retest, " + RUNDATE + ": the card's '--reasoning-parser kolibri1 "
                "--tool-call-parser kolibri1 --enable-auto-tool-choice' dropped (that was the as-written "
                "failure), keeping only the box memory pins: " + res["served_command"]),
    "effect": res["fail_message"],
    "quote": res["error_tail"][:600],
    "status": "open",
    "observed_date": RUNDATE,
    "date": RUNDATE,
    "source": "spark:~/lab/queue/results/wl192-kolibri11bfix.json",
    "locator": "spark:~/lab/wl192-jobs/kolibri11bfix/boot.log",
    "note": ("vllm/vllm-openai:latest ships transformers 5.22.2, which has no `kolibri1_1` model type, so "
             "ModelConfig validation aborts 15 s after SERVE, before any tensor is read. Retest is cheap: the "
             "72.23 GB checkpoint (31 shards) is already on disk and verified."),
})
setup["known_failures"] = kf
setup["caveats"] = (setup.get("caveats") or []) + [
    ("Retested WITHOUT the invalid parsers on " + RUNDATE + ": vLLM still cannot serve Kolibri-1.1 - "
     "transformers 5.22.2 does not know model type `kolibri1_1`. So as of this date the model is unservable "
     "on our DGX Spark in BOTH engines: llama.cpp build 12035 fails check_tensor_dims while PR "
     "ggml-org/llama.cpp#32891 is open, and vLLM fails the transformers arch registry. Not a weights problem."),
]
setup["updated"] = RUNDATE
print("before", sha(SP), "| failures", len(kf) - 1)
json.dump(setup, open(SP, "w"), indent=2, ensure_ascii=False)
open(SP, "a").write("\n")
print("after ", sha(SP), "| failures", len(kf))
