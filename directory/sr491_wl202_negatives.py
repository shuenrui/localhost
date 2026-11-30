#!/usr/bin/env python3
"""SR-491/wl202 (1 Dec): book the two settled container negatives.

Row 1 tess-4-5-26b-a3b-bf16-vllm-migtissera (already broken): append KF#2 from the
  tess26bfix retry - the blocker is NOT just the card's bad --tool-call-parser inkling2
  flag; sglang:latest's transformers does not recognize `inkling2_loop` at all, agreeing
  with our llama.cpp 12035 unknown-arch finding (43ff2df). Three engines now closed on
  this arch.
Row 2 clef-sglang-docker (untested -> broken): clef27bfix booted fine on the Spark
  (435 s, GB10) but /v1/chat/completions returns 400 "This checkpoint answers schema
  decisions, send them to /v1/systemone" - a schema-DECISION model, not chat-servable.
  No numbers exist and openai_bench will never produce them.

qwen36-35b-a3b-nvidia-nvfp4-sglang is DELIBERATELY NOT booked: the g1_scale_c crash on
sglang:latest may be answered by the card's own fallback image (v0.5.15-cu130), queued
as q3635v15. Book that result (measured or broken) on the next wake instead.

Idempotent by construction: re-running ABORTS rc=1 (the negative control).
"""
import json, os, sys

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "setups")
TODAY = "2026-12-01"

def load(sid):
    return json.load(open(os.path.join(D, sid + ".json")))

def save(sid, d):
    json.dump(d, open(os.path.join(D, sid + ".json"), "w"), indent=2, ensure_ascii=False)
    open(os.path.join(D, sid + ".json"), "a").write("\n")

def kf(setup_id, kind, stage, trigger, effect, quote, src, locator, note):
    return {"id": f"{setup_id}-{kind}-{TODAY}", "stage": stage, "trigger": trigger,
            "effect": effect, "quote": quote, "source": src, "locator": locator,
            "date": TODAY, "observed_date": TODAY, "note": note, "status": "open"}

# ---------------- row 1: tess
T = "tess-4-5-26b-a3b-bf16-vllm-migtissera"
d = load(T)
assert d["status"] == "broken", f"tess status moved: {d['status']}"
assert len(d["known_failures"]) == 1, f"tess KF count {len(d['known_failures'])} (already booked?)"
assert not any("inkling2_loop" in json.dumps(k, ensure_ascii=False) for k in d["known_failures"]), "already has arch KF"
d["known_failures"].append(kf(
    T, "fixrun-arch", "load",
    "deviation retry (label tess26bfix, 2026-11-30 23:20): the two inkling2 parser flags dropped from the card command, everything else verbatim, public lmsysorg/sglang:latest on our DGX Spark (GB10, 128 GB unified)",
    "container exited ~30 s after SERVE: the checkpoint's model type `inkling2_loop` is not recognized by the Transformers release inside the current public sglang image. So the real blocker runs deeper than the card's invalid --tool-call-parser value (KF#1): as of 2026-12-01 this checkpoint cannot be served by llama.cpp (build 12035 unknown arch, see the Inkling-2-Mini-Prime row) NOR by sglang:latest. NOT a quality verdict - it never booted.",
    "ValueError: The checkpoint you are trying to load has model type `inkling2_loop` but Transformers does not recognize this architecture.",
    "spark:~/lab/queue/results/wl192-tess26bfix.json",
    "spark:~/lab/wl192-jobs/tess26bfix/boot.log",
    "resolves the retest promised in KF#1 (note field). Worth re-testing when an engine ships inkling2_loop support."))
cav = "Box runs 2026-11-30 (labels tess26b + tess26bfix): as written the card dies on its own parser flag; after dropping that flag it dies on an unrecognized architecture. No speed numbers exist for this model on the Spark."
if cav not in d.get("caveats", []):
    d.setdefault("caveats", []).append(cav)
save(T, d)
print("[tess] KF#2 appended, stage=load, status stays broken")

# ---------------- row 2: clef
C = "clef-sglang-docker"
d = load(C)
assert d["status"] == "untested", f"clef status moved: {d['status']}"
assert not d.get("known_failures"), "clef already has known_failures"
d["status"] = "broken"
d["known_failures"] = [kf(
    C, "chat-refused", "serve",
    "deviation run (label clef27bfix, 2026-11-30 23:30): inner 'sglang serve --model-path Cloudflare/clef' inside the PUBLIC lmsysorg/sglang:latest (port 30010, mem-fraction-static 0.65, context 16384). The card's own docker command pins the unpinned dev-clef dev tag, so it was not run verbatim; the boot result is transferable because the failure comes from the CHECKPOINT, not the image.",
    "the server itself boots on the Spark (ready 435 s, torch cu130, NVIDIA GB10, MemAvailable 39 GiB, /v1/models lists Cloudflare/clef max_model_len 16384) but /v1/chat/completions answers HTTP 400: this checkpoint is a schema-DECISION model, its interface is POST /v1/systemone, not chat. A chat UI (OpenWebUI/OpenCode) cannot use it, and our openai_bench harness cannot score it. No chat numbers exist for this recipe on the Spark - by the model's design, not a boot failure.",
    '{"object":"error","message":"This checkpoint answers schema decisions, send them to /v1/systemone","type":"BadRequestError","param":null,"code":400}',
    "spark:~/lab/queue/results/wl192-clef27bfix.json",
    "spark:~/lab/logs/recipes.log line '2026-11-30 23:37:32 WL192 clef27bfix FAIL smoke http=400'",
    "same family as the vllm-sr / pplx decision fine-tunes: decision heads, not chat. Do not re-queue a clef chat bench.")]
cav = "Box run 2026-11-30 (wl192 clef27bfix, public sglang:latest): boots in 435 s on the Spark, then refuses chat - it answers schema decisions on /v1/systemone. Row moved untested -> broken on 2026-12-01 (wl202); the /v1/systemone interface itself was NOT benchmarked."
d.setdefault("caveats", []).append(cav)
save(C, d)
print("[clef] booked broken, stage=serve, KF=chat-refused")

# ---------------- proof
d1 = load(T); d2 = load(C)
assert len(d1["known_failures"]) == 2 and d2["status"] == "broken" and len(d2["known_failures"]) == 1
print("OK both rows written; a re-run must ABORT (negative control):", TODAY)
