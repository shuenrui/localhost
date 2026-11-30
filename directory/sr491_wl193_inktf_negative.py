#!/usr/bin/env python3
"""SR-491/wl193: record Mia's Inkling-2-Mini DGX-Spark TensorFold recipe v3 as a NEGATIVE result.
Facts from the Spark, 2026-11-30 (INKTF + INKTF2/3 probes, all in ~/lab/):
  17:16:51 INKTF FAIL boot-A262 rc=1 - as-written boot died in 5 s:
    "tensorfold: the checkpoint's 18.2 GiB of weights do not fit the 10.3 GiB the CUDA memory
     budget grants (19.3 GiB free less a 9.0 GiB reserve)"
  Knob probes: RESERVE=0 rejected ("a number of GiB from 2 to the memory's size");
    LIMIT=100 made it WORSE ("2.9 GiB ... 11.9 GiB free, under TENSORFOLD_CUDA_MEMORY_LIMIT_GB");
    RESERVE=2 -> "8.7 GiB ... 10.7 GiB free" < 18.2 GiB weights. No combination boots.
  Machine cause (proven this wake, same instant): containers see free 17.6-19.3 GiB of a
    121.7 GiB total while the host has 117.8 GiB MemAvailable and NO compute apps.
    Identical in tensorfold-inkling2:c4-dc2ca8a, lmsysorg/sglang:dev-cu13, vllm/vllm-openai:v0.32.0.
    Kernel driver 580.178.04 (open module) + NGC forward-compat userland 610.43.02.
    Engines sizing from TOTAL (sglang, vllm) are unaffected - our wl192 sglang/vllm jobs run fine.
    The README's own Spark math ("prompt cache = 18.5 GiB left after the 9 GiB reserve") only
    works where the free report is honest, i.e. NOT on this box as it stands.
Consequence: the "ZERO QUALITY LOSE" A/B cannot be measured on this Spark until the host
CUDA container stack is fixed (DGX OS / driver update = Shuenrui's call).
Builder asserts: setup + engine files must NOT already exist; model baseline must be not_verified."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SP = os.path.join(HERE, "data", "setups", "inkling-2-mini-tensorfold-v3-miaai.json")
EP = os.path.join(HERE, "data", "engines", "tensorfold.json")
MP = os.path.join(HERE, "data", "models", "inkling-2-mini.json")
IP = os.path.join(HERE, "intake", "inktf_negative.json")
assert not os.path.exists(SP), "ABORT: setup already exists (idempotent guard)"
assert not os.path.exists(EP), "ABORT: engine already exists"
model = json.load(open(MP))
assert model["id"] == "inkling-2-mini"
assert model["practical_baseline"]["status"] == "not_verified", "baseline moved, re-read the run"

engine = {
  "id": "tensorfold",
  "name": "TensorFold (tensorfold-native)",
  "kind": "server",
  "url": "https://github.com/jschmied/TensorFold",
  "api": ["openai"],
  "spec_decode": ["dflash2"],
  "features": ["fp8-kv", "fp8-attn-projections", "fp4-mxfp8-prefill", "cuda-graphs", "vision", "mtp-drafts"],
  "gotchas": [
    "SIZES WEIGHT BUDGET FROM cudaMemGetInfo FREE, not total. On a DGX Spark whose host driver "
    "under-reports container-side free memory (ours: 17.6-19.3 GiB of 121.7 GiB while the host has "
    "117 GiB MemAvailable, kernel 580.178.04 + NGC forward-compat userland 610.43.02, 2026-11-30), "
    "an 18.2 GiB checkpoint never boots. TENSORFOLD_CUDA_MEMORY_LIMIT_GB CAPS the budget, it cannot "
    "raise it; TENSORFOLD_MEMORY_RESERVE_GIB must be >= 2.",
    "The three default lossy flags (TF_INKLING2_ATTN_FP8, TF_PREFILL_TC, TF_ATTN_FP8_TC) plus fp8 KV "
    "are NOT exact per the recipe README; 'zero quality loss' in the marketing refers to the patch "
    "series adding no new loss.",
  ],
  "arm64": True,
  "updated": "2026-11-30",
}

setup = {
  "id": "inkling-2-mini-tensorfold-v3-miaai",
  "title": "Inkling-2-Mini via MiaAI TensorFold recipe v3 (DGX Spark, Docker)",
  "slug_note": "Radar story 1 (30 Nov): recipe claims 'ZERO QUALITY LOSE'. BROKEN as written on OUR "
               "Spark: the engine sizes its memory budget from container-reported CUDA free, which on "
               "this box never exceeds ~19.3 GiB of 121.7 while the host sits at 117 GiB available.",
  "model": "inkling-2-mini",
  "status": "broken",
  "variation": {
    "license": "other",
    "downloads": None,
    "checkpoint": "thinkingmachines/Inkling-2-Mini",
    "publisher": "mia-ai-lab",
    "quant": "bf16",
    "quant_detail": "recipe default upstream checkpoint (18.2 GiB target weights per the loader's own error)",
    "format": "safetensors",
    "size_gb": 18.2,
    "url": "https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold",
    "revision": "df1a5abc8a58aaab749863baf3e8b9f501d58936",
    "revision_note": "recipe v3 (patches 0001-0049) pinned at intake; engine jschmied/TensorFold @ dc2ca8a1, image built locally (36.8 GB)",
  },
  "engine": {
    "id": "tensorfold",
    "config": "recipe start.sh defaults as written: CONTEXT 262144, PARALLEL 8, fp8 KV, DFlash2 drafts, TF_INKLING2_ATTN_FP8=1, PREFILL_TC=1, ATTN_FP8_TC=1",
    "image": "tensorfold-inkling2:c4-dc2ca8a (built by recipe prepare.sh)",
    "requires_fork": True,
    "fork_revision": {"repo": "https://github.com/jschmied/TensorFold", "branch": "main",
     "commits": ["dc2ca8a1"], "resolution": "page_retrieval", "anchor_date": "2026-11-30",
     "source": "spark:~/lab/inkling_tf/PLAN.md", "retrieved": "2026-11-30",
     "note": "pinned via the recipe build (image tensorfold-inkling2:c4-dc2ca8a)"},
    "draft_model": None,
    "spec_decode": "dflash2",
    "flags": [],
    "version": "recipe df1a5abc + engine dc2ca8a1",
  },
  "hardware": ["dgx-spark"],
  "requirements": {
    "memory_gb": 60,
    "disk_gb": 61,
    "min_vram_gb": None,
    "notes": "README's own Spark budget: ~19.9 GiB weights + 36.7 GiB active KV + prompt-cache pool; ~40 GB image + ~20 GB checkpoint on disk. Our runs had 117+ GiB host memory free and still failed.",
  },
  "run": {
    "repo": "https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold",
    "repo_commit": "df1a5abc8a58aaab749863baf3e8b9f501d58936",
    "command": "HOST=127.0.0.1 ./start.sh restart",
    "steps": [
      {"kind": "do", "text": "Clone the recipe repo at v3 (df1a5abc) and run ./prepare.sh once (builds the image, fetches the checkpoint; took our box 1904 s)."},
      {"kind": "cmd", "text": "HOST=127.0.0.1 ./start.sh restart"},
    ],
  },
  "measurements": [],
  "caveats": [
    "No performance or quality data: the server never boots on our Spark, so the 'ZERO QUALITY LOSE' A/B could not be run (2026-11-30).",
    "Not a model defect and not our flags: the failure is the engine's free-memory gate reading container-reported cudaMemGetInfo free (10-19 GiB) on a box whose host has 117 GiB available; identical mis-report proven in three unrelated images at the same instant.",
    "KEPT AS A NEGATIVE RESULT (site law 3): retest after the Spark's DGX OS / NVIDIA driver update, or on a Spark whose container CUDA reports honest free memory.",
  ],
  "provenance_tier": None,
  "sources": [
    {"url": "https://github.com/MiaAI-Lab/Inkling-2-Mini-DGX-Spark-TensorFold", "kind": "repo", "note": "recipe v3 + README Spark memory math"},
    {"url": "https://github.com/jschmied/TensorFold", "kind": "repo", "note": "engine repo (dc2ca8a1)"},
  ],
  "updated": "2026-11-30",
  "schema_version": 2,
  "known_failures": [
    {
      "id": "tensorfold-free-budget-never-met-on-spark-580",
      "stage": "load",
      "trigger": "recipe start.sh defaults as written on our DGX Spark (kernel driver 580.178.04, nvidia-container-toolkit 1.20.1), 2026-11-30 17:16, host MemAvailable 117+ GiB, no other GPU users",
      "effect": "server exits within seconds: `tensorfold: the checkpoint's 18.2 GiB of weights do not fit the 10.3 GiB the CUDA memory budget grants (19.3 GiB free less a 9.0 GiB reserve)`; `TENSORFOLD_MEMORY_RESERVE_GIB=0` is rejected (valid range 2..size), `=2` still fails (`10.7 GiB free`), `TENSORFOLD_CUDA_MEMORY_LIMIT_GB=100` LOWERS the reported free (`11.9 GiB free, under TENSORFOLD_CUDA_MEMORY_LIMIT_GB`) -> no knob combination boots. Container-reported CUDA free is 17.6-19.3 GiB of a correct 121.7 GiB total across three unrelated images while the host holds 117.8 GiB available at the same instant: the engine trusts that number, sglang/vllm (which size from total) do not.",
      "status": "open",
      "observed_date": "2026-11-30",
      "date": "2026-11-30",
      "source": "spark:~/lab/inkling_tf/boot-A262.log + ~/lab/inkling_tf/knob-c{3-lim100,4-res2}.log",
      "locator": "spark:~/lab/logs/recipes.log lines `2026-11-30 17:16:51 INKTF FAIL boot-A262` and `INKTF3 PROBE c3-lim100/c4-res2`",
      "note": "quality A/B arms (lossy-default vs exact) remain unmeasured on this box; retest after a host driver/DGX OS update"
    }
  ]
}

intake = {
  "date": "2026-11-30",
  "story": "Radar 2026-11-30 story 1: Mia's Inkling-2-Mini DGX Spark TensorFold v3 claims ZERO QUALITY LOSE",
  "decision": "kept as negative: recipe does not boot as written on our Spark; engine gate trusts an under-reported container CUDA free (machine-level driver finding, proven this wake)",
  "evidence": [
    "spark:~/lab/inkling_tf/boot-A262.log",
    "spark:~/lab/inkling_tf/knob-c3-lim110.log".replace("c3-lim110", "c3-lim100"),
    "spark:~/lab/inkling_tf/knob-c4-res2.log",
    "spark:~/lab/queue/results/inktf-container-memview.json",
    "spark:~/lab/logs/recipes.log INKTF/INKTF2/INKTF3 lines",
  ],
  "followup": "retest after DGX OS / NVIDIA container driver update (Shuenrui's call); PLAN.md rules bd8b8d2b stay frozen",
}

json.dump(engine, open(EP, "w"), indent=2)
json.dump(setup, open(SP, "w"), indent=2)
os.makedirs(os.path.dirname(IP), exist_ok=True)
json.dump(intake, open(IP, "w"), indent=2)
print("WROTE", EP, SP, IP)
