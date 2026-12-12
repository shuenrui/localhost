#!/usr/bin/env python3
"""wl288: book three vLLM engine-gap rows (MiniCPM5 / inkling2_loop archs) as zero-run negatives.

Why a bespoke script instead of sr491_import_engine.py --mode=negative: that importer reads a
wl192 runner sidecar (spark:~/lab/queue/results/wl192-<label>.json) that does not exist for these
three — no boot was ever attempted, and fabricating a runner artifact would fake provenance.
The inkling-2-mini-prime rows (30 Nov) are the precedent for hand-booked engine-gap negatives.

Guards (fail loud, wl79/wl91 fake-clean family):
  A1 setup file exists, internal id == filename, status == "untested" (idempotent re-run refuses)
  A2 variation.checkpoint matches the expected repo EXACTLY (quote/whitespace-normalised)
  A3 quant == bf16 for all three (they came from the bf16-vllm intake batch)
  A4 every KF text names "vLLM 0.34.0" + "registry" (the handoff's DONE-WHEN contract)
  A5 after write: re-read the file, assert status broken + KF present + measurements empty
"""
import json, os, re, sys

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "setups")
DATE = "2026-12-07"
DRY = "--dry" in sys.argv

IMG = "vllm/vllm-openai:latest"
DIGEST = "sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1"
EV = "directory/evidence/wl288-vllm0340-registry.txt"

def fail(m):
    print("ABORT:", m); sys.exit(1)

ROWS = {
    "minicpm5-15b-a2-5b-bf16-vllm-openbmb": {
        "repo": "openbmb/MiniCPM5-15B-A2.5B",
        "arch": "MiniCPM5MoEForCausalLM", "mtype": "minicpm5_moe",
        "kf_id": "minicpm5-vllm-0340-arch-gap",
        "extra": ("Registered MiniCPM archs in this image are only MiniCPMForCausalLM, "
                  "MiniCPM3ForCausalLM, MiniCPMOcrForConditionalGeneration (plus MiniCPMO/MiniCPMV/"
                  "MiniCPMV4 multimodal entries in other registry blocks); grep -c of both "
                  "MiniCPM5MoEForCausalLM and minicpm5 in registry.py = 0."),
        "parser_note": "Card command carries no parser flags, so the arch gap is the single blocker.",
    },
    "caveling-2-mini-bf16-vllm-caveman-so": {
        "repo": "caveman-so/caveling-2-mini",
        "arch": "Inkling2LoopForConditionalGeneration", "mtype": "inkling2_loop",
        "kf_id": "caveling2-vllm-0340-arch-gap",
        "extra": ("Registered Inkling archs in this image are only InklingForCausalLM, "
                  "InklingForConditionalGeneration, InklingMTP; grep -c of "
                  "Inkling2LoopForConditionalGeneration in registry.py = 0."),
        "parser_note": ("The card's parser flags themselves are valid in this image "
                        "(inkling is in both the reasoning-parser names and tool_parsers/__init__.py), "
                        "so the arch gap is the single blocker."),
    },
    "verre-26b-a3b-preview-1203-bf16-vllm-moeru-ai": {
        "repo": "moeru-ai/Verre-26B-A3B-Preview-1203",
        "arch": "Inkling2LoopForConditionalGeneration", "mtype": "inkling2_loop",
        "kf_id": "verre26b-vllm-0340-arch-and-parser-gap",
        "extra": ("Same arch gap as caveling-2-mini (grep -c = 0). SECOND blocker: the card names "
                  "--reasoning-parser inkling2 --tool-call-parser inkling2, but no Python file in the "
                  "image contains inkling2 — registered reasoning-parser names include only inkling "
                  "(not inkling2) — so even a build with the arch registered would exit at serve start "
                  "with an invalid-parser KeyError (the wl197 kolibri1 family). The card also passes "
                  "--trust-remote-code, which does not rescue an unregistered arch on the V1 engine."),
        "parser_note": "Both blockers would have to be fixed upstream before this row can boot.",
    },
}

def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)

touched = []
for sid, g in ROWS.items():
    p = os.path.join(BASE, sid + ".json")
    if not os.path.isfile(p): fail(f"A1 {sid}: file missing")
    d = json.load(open(p))
    if d.get("id") != sid: fail(f"A1 {sid}: internal id {d.get('id')!r}")
    if d.get("status") != "untested": fail(f"A1 {sid}: status={d.get('status')!r} (already booked?)")
    if norm(d.get("variation", {}).get("checkpoint")) != g["repo"]:
        fail(f"A2 {sid}: checkpoint {d.get('variation',{}).get('checkpoint')!r} != {g['repo']!r}")
    if norm(d.get("variation", {}).get("quant")).lower() != "bf16": fail(f"A3 {sid}: quant not bf16")
    cmd = norm((d.get("run") or {}).get("command"))

    trigger = (f"vLLM model-registry check inside {IMG} (vLLM 0.34.0, image {DIGEST[:19]}..., local "
               f"copy re-grepped {DATE} 20:11 +08): the checkpoint {g['repo']} publishes "
               f"architectures ['{g['arch']}'] / model_type {g['mtype']} (HF raw config.json, {DATE}).")
    effect = (f"{g['arch']} is NOT in vllm/model_executor/models/registry.py in vLLM 0.34.0, so the "
              f"card command ({cmd.split('--port')[0].strip()}...) cannot load this checkpoint on "
              f"this engine.")
    quote = (f"grep -o of the registry file lists no {g['arch']}; model_type {g['mtype']} "
             f"grep count 0. {g['extra']}")
    kf = {
        "id": f"{g['kf_id']}-{DATE}",
        "stage": "load",
        "trigger": trigger,
        "effect": effect,
        "quote": quote[:600],
        "status": "open",
        "observed_date": DATE,
        "date": DATE,
        "source": f"spark:~/lab/wl288-registry-evidence.txt ({DATE})",
        "locator": EV,
        "note": (g["parser_note"] + " No download was attempted and no boot was run for this row "
                 "(zero-run evidence, not a failed run)."),
    }
    caveat = (f"Engine gap proven on {DATE} WITHOUT running the card: vLLM 0.34.0 "
              f"(image digest {DIGEST.split(':')[1][:16]}) does not register {g['arch']}, so this "
              f"recipe cannot serve {g['repo']} on our DGX Spark with this image. No box numbers are "
              f"claimed. Retry when an image registers the arch (grep registry.py in the new image "
              f"first, wl197 rule). Evidence: {EV}.")
    for t, lbl in ((kf["trigger"], "trigger"), (kf["effect"], "effect"), (caveat, "caveat")):
        if "0.34.0" not in t or "registr" not in t.lower():
            fail(f"A4 {sid}: {lbl} lacks vLLM 0.34.0 + registry wording")

    d["status"] = "broken"
    d["schema_version"] = 2
    d["provenance_tier"] = None
    d["measurements"] = []
    d["known_failures"] = (d.get("known_failures") or []) + [kf]
    d["caveats"] = (d.get("caveats") or []) + [caveat]
    d["updated"] = DATE
    print(f"[{sid}] BOOKED broken stage=load arch={g['arch']}")
    touched.append((sid, p, d))

if DRY:
    print("DRY: nothing written"); sys.exit(0)
for sid, p, d in touched:
    json.dump(d, open(p, "w"), indent=2, ensure_ascii=False)
    open(p, "a").write("\n")
# A5: re-read proof
for sid, p, d in touched:
    rr = json.load(open(p))
    assert rr["status"] == "broken", sid
    assert (rr.get("known_failures") or []), sid
    assert rr["measurements"] == [], sid
    assert "0.34.0" in json.dumps(rr), sid
print("A5 re-read proof OK for", len(touched), "rows")
