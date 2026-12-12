#!/usr/bin/env python3
"""wl313 / plan-20261212-02: create the -spark twin row for the Inkling-2-Mini
UD-IQ2_XXS card (the untested gpu-12gb dogukanurker row), so sr491_import_wl189.py
can book the 2026-12-12 wl311 run on it.

Guards (fail loud, write nothing on abort):
- original row is status=untested and its run.command equals the result's
  command_as_written (quote-stripped, wl288c rule)
- twin file does not exist yet (idempotent)
- result says works_as_written AND bench_ok AND rev 8078d149 in the note
Then write the twin (status untested - the importer flips it).
Run the importer afterwards:
  WL189_RUNDATE=2026-12-12 WL189_ENGINE_PIN=... WL189_ENGINE_LABEL=... \
  python3 sr491_import_wl189.py inkl2miq2xxs inkling-2-mini-ud-iq2-xxs-llama-cpp-dogukanurker-spark --setup-only
"""
import json, os, sys

ROOT = os.path.expanduser("~/.hermes/state/sr491/repo/directory/data")
SRC_ROW = os.path.join(ROOT, "setups/inkling-2-mini-ud-iq2-xxs-llama-cpp-gpu-12gb-dogukanurker.json")
TWIN_ID = "inkling-2-mini-ud-iq2-xxs-llama-cpp-dogukanurker-spark"
TWIN = os.path.join(ROOT, "setups", TWIN_ID + ".json")
RES = os.path.expanduser("~/.hermes/state/sr491/wl189/wl189-inkl2miq2xxs.json")
REV = "8078d149286eec7193795413b9e0643da6d11fa1"

src = json.load(open(SRC_ROW))
res = json.load(open(RES))

assert src["status"] == "untested", f"ABORT: original row status={src['status']}"
assert not os.path.exists(TWIN), "ABORT: twin already exists (already booked?)"
cmd_row = src["run"]["command"].strip().strip("'")
cmd_res = res["command_as_written"].strip().strip("'")
assert cmd_row == cmd_res, f"ABORT: command mismatch\nrow: {cmd_row}\nres: {cmd_res}"
assert res.get("works_as_written") is True and res.get("bench_ok") is True, "ABORT: result not clean"
assert REV in res.get("note", "") or REV[:8] in res.get("note", ""), "ABORT: rev pin not in result note"
s = res["summary"]
assert s["summ_1k"]["decode_median"] == 54.12 and s["code"]["decode_median"] == 53.13, "ABORT: unexpected medians (file changed?)"

twin = {
    "id": TWIN_ID,
    "title": "Inkling-2-Mini UD-IQ2_XXS on llama.cpp — our DGX Spark (card by @DogukanUrker, llama.cpp-inkling side build)",
    "slug_note": ("Same run.command as the untested gpu-12gb row "
                  "(inkling-2-mini-ud-iq2-xxs-llama-cpp-gpu-12gb-dogukanurker), measured on our box 2026-12-12. "
                  "We never ran it on a 12 GB consumer GPU; that row stays untested."),
    "model": "inkling-2-mini",
    "status": "untested",
    "variation": dict(src["variation"], **{
        "revision": REV,
        "revision_note": ("PREP fetched this exact filename by resolve/ URL at this pinned snapshot "
                          "spark-side (the tree-API glob 429s our IP, wl304 finding), asserted > 8.4 GB, "
                          "du 8.0G at 12:31 2026-12-12."),
    }),
    "engine": {
        "id": "llama-cpp",
        "config": ("llama.cpp SIDE BUILD spark:~/lab/llama.cpp-inkling commit 3fcb10c0699 (same build "
                   "as wl271's UD-Q4_K_XL row), NOT the frozen exam build 4e910a86e — that one logs "
                   "'unknown model architecture: inkling2_loop' (engine gap booked separately, wl269 3 Dec). "
                   "Served the card's flags unchanged; the runner appended only --port 9997 (127.0.0.1)."),
        "image": None,
        "requires_fork": False,
        "draft_model": None,
        "spec_decode": "none",
        "flags": [],
    },
    "hardware": ["dgx-spark"],
    "requirements": {
        "memory_gb": 14,
        "disk_gb": 8.49,
        "min_vram_gb": None,
        "notes": ("Estimate 14 GB (file x1.25 + KV headroom at -c 262144 with q4_0 KV cache); measured on "
                  "DGX Spark 2026-12-12: MemAvailable 105 GiB at serve-ready, box otherwise idle."),
    },
    "run": src["run"],
    "measurements": [],
    "provenance_tier": None,
    "caveats": [
        ("Twin of the gpu-12gb dogukanurker row, added 2026-12-12 because our box is a DGX Spark (GB10, "
         "128 GB unified), not a 12 GB GPU — same-command twins get their own id per hardware (wl192 "
         "dedupe rule). The original row keeps status untested: we have not run it on 12 GB."),
        ("Engine deviation stated up front: ran on the llama.cpp-inkling side build 3fcb10c, because the "
         "frozen build 12035 cannot load this architecture. The card command is itself a server command, "
         "so the cli-as-written step is recorded as skipped rc=0 and numbers come from llama-server with "
         "the card's flags verbatim on 127.0.0.1:9997."),
    ],
    "sources": src["sources"],
    "evidence": src["evidence"],
    "updated": "2026-12-12",
    "schema_version": 2,
}

tmp = TWIN + ".wl313"
with open(tmp, "w") as f:
    json.dump(twin, f, indent=2, ensure_ascii=False)
    f.write("\n")
os.replace(tmp, TWIN)
print("CREATED twin:", TWIN)
print("command identity proven; status left 'untested' for the importer to flip.")
