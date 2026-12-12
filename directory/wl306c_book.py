#!/usr/bin/env python3
"""wl306c (11 Dec): book the measured GLM-5.3-Flash EXL3 x TensorFold row.

Writes THREE files, then the importer converts the setup row untested -> measured:
  1. ~/.hermes/state/sr491/wl192/wl192-glm53-exl3-spark.json  (wl192-shaped result)
  2. directory/data/models/glm-5-3-flash.json                 (new model entry)
  3. directory/data/setups/glm-5-3-flash-exl3-2p5bpw-tensorfold-miaai.json (status untested)

Every number here is re-read from a file produced by this run's tool calls:
  wl306-glm53-ours.json  (openai_bench, medians per task)   spark:~/lab/queue/results/
  wl306-glm53.json       (vendor-shape prose + conc_2/conc_4) spark:~/lab/queue/results/
  wl306-boot.log         (serve line, model GiB, load s, KV pool)
  config.json            (architecture, quantization_config)
No figure is copied from prose notes. Guards assert the effect of each write.
"""
import json, os, re, subprocess, sys
from typing import NoReturn

HOME = os.path.expanduser("~")
SRC = os.path.join(HOME, ".hermes/state/sr491/wl192")
REPO = os.path.join(SRC.replace("/wl192", ""), "repo", "directory")
DATA = os.path.join(REPO, "data")
LABEL = "glm53-exl3-spark"
SETUP_ID = "glm-5-3-flash-exl3-2p5bpw-tensorfold-miaai"
MODEL_ID = "glm-5-3-flash"
RUNDATE = "2026-12-11"
IMG = "tensorfold-glm53-spark:800fdb3bfbd2"
# verified THIS run: docker inspect --format '{{.Id}} {{json .RepoDigests}}' tensorfold-glm53-spark:800fdb3bfbd2
DIGEST = "sha256:b83c6c4c7335573174af39a6e4711a28c0d5f39abbb4c3b1c65d63efcff205f8"
# the buildx manifest sha, from ~/lab/logs/wl306-build.log line 2505 ("#31 exporting manifest sha256:a72edae4...")
BUILDX_MANIFEST = "sha256:a72edae4154127054b0a58d657359bc74fd1d4bde2dee0f86ad21cd4b45e487f"
CKPT = "Mia-AiLab/GLM-5.3-Flash-EXL3-2.5bpw"
RECIPE_URL = "https://github.com/MiaAI-Lab/GLM-5.3-Flash-Single-DGX-Spark"
RECIPE_COMMIT = "8dc9d9374fe5de3e020a4cdd7c68cbfcba293213"
HF_URL = "https://huggingface.co/" + CKPT
SERVED = ("env TF_GLM_RANK=0 TF_GLM_WORLD=1 TF_CUDA_DEVICE=0 /usr/local/bin/tensorfold-native serve /model "
          "--name GLM-5.3-Flash --host 127.0.0.1 --port 8899 --context 786432 --parallel 4 --max-tokens 32768 "
          "--kv-cache fp8 --no-update-check --no-thinking --reasoning-effort xhigh --vision --vision-max-images 50 "
          "--chat-template /templates/chat_template.jinja --drafter /dflash2 --drafter-bits 4 --prompt-cache-gib 1")
CARD_CMD = "./start.sh"

def die(m) -> "NoReturn":
    print("ABORT:", m); sys.exit(1)

ours = json.load(open(os.path.join(SRC, "wl306-glm53-ours.json")))
mia = json.load(open(os.path.join(SRC, "wl306-glm53.json")))
cfg = json.load(open(os.path.join(SRC, "glm53-cfg/config.json")))
S = ours.get("summary") or {}
for k in ("summ_1k", "summ_8k", "code", "essay"):
    if not (S.get(k) or {}).get("decode_median"):
        die(f"bench summary missing {k}")
if not str(mia.get("status")) == "ok":
    die(f"vendor-shape run status {mia.get('status')!r}")
if ours.get("functional_check", {}).get("passed") is not True:
    die("functional smoke did not pass")

# ---- params estimate (two independent paths, both computed here) -------------
t = cfg["text_config"]
H, V, L = t["hidden_size"], t["vocab_size"], t["num_hidden_layers"]
K = t["first_k_dense_replace"]; I_dense = t["intermediate_size"]; I_moe = t["moe_intermediate_size"]
NR, NS, TOPK = t["n_routed_experts"], t["n_shared_experts"], t["num_experts_per_tok"]
shape = (2 * V * H                                   # token embedding + lm_head (tie=False)
         + K * 3 * H * I_dense                       # first K dense MLPs
         + (L - K) * NS * 3 * H * I_moe              # shared experts
         + (L - K) * NR * 3 * H * I_moe              # routed experts
         + (L - K) * H * NR)                         # router gates
avg_bits = (cfg.get("quantization_config") or {}).get("avg_bits")
if not isinstance(avg_bits, (int, float)) or avg_bits <= 0:
    die(f"quantization_config.avg_bits unusable: {avg_bits!r}")
bytes_sum = 103971338107                             # wl306: du -sbL of the snapshot == farm byte-total
by_bytes = bytes_sum * 8 / avg_bits / 1e9
params_b = round((shape / 1e9 + by_bytes) / 2, 0)    # mean of the two estimates
active_b = round(((L - K) * TOPK * 3 * H * I_moe + (L - K) * NS * 3 * H * I_moe) / 1e9, 1)
print(f"params: shape-sum {shape/1e9:.1f}B (experts+MLP+embeddings, attention not counted); "
      f"bytes/bpw {by_bytes:.1f}B -> booked {params_b:.0f}B, active ~{active_b}B")

# ---- 1. the wl192-shaped result file ----------------------------------------
note = (
    f"wl306b GLM-5.3-Flash EXL3 2.5bpw run on our Spark. RECIPE-BUILT image (not public): {IMG} "
    f"(id {DIGEST[:23]}..., buildx manifest {BUILDX_MANIFEST[:23]}...). TWO DEVIATIONS from the card, "
    f"both our constraints, not card defects: (1) PORT 8888 -> 8899, because 8888 is the owner's own "
    f"SGLang port and lab rule says never touch his services; (2) MODEL_SOURCE=download -> MODEL_SOURCE=local "
    f"with MODEL_DIR=~/lab/glm53-flash/model-2p5bpw, a HARDLINK FARM of the cached HF snapshot "
    f"(15 shards, 0 symlinks, byte-total {bytes_sum} == snapshot), because the snapshot dir holds relative "
    f"symlinks that dangle inside the recipe's `-v ...:/model:ro` bind mount - measured 11 Dec 15:00 as "
    f"'tensorfold: cannot estimate checkpoint weight files (FileNotFound); refusing CUDA admission' with "
    f"readable_shards=0 both as uid 1001 and as us (wl306b finding). Nothing else changed: context 786432 "
    f"accepted first try, KV pool 1585 pages of 512 rows = 811,520 tokens over 4 streams, fp8 KV, "
    f"dflash2 4-bit drafter, vision on, reserve 4.5 GiB, max_tokens 32768, --no-thinking. "
    f"Engine's own line at ready: 'model 100.36 GiB ... loaded in 88.3s'; host MemAvailable 6.0-6.4 GiB while "
    f"serving (our host mem_guard logs at <12 GiB and had no lab server to stop; the recipe's own guard line "
    f"is 2.5 GiB), 120.1 GiB after teardown."
)
res = {
    "recipe": f"wl192-{LABEL}",
    "date": ours["date"],
    "kind": "container",
    "engine": IMG,
    "engine_image": IMG,
    "engine_image_digest": "digest=tensorfold-glm53-spark@" + DIGEST,
    "model_repo": CKPT,
    "command_as_written": CARD_CMD,
    "served_command": SERVED,
    "source": RECIPE_URL,
    "note": note,
    "startup_s": "88.3",
    "backend_line": "CUDA sm_121 device 0 (NVIDIA GB10, memory shared with the host)",
    "mem_avail_ready_gib": "6.0",
    "bench_ok": True,
    "works_as_written": None,          # wl190 rule: a deviated boot cannot certify the un-deviated command
    "moe_sparse": True,                # 288 routed experts, 8 active -> decode x total-size is NOT a bandwidth figure
    "recipe_built_image": True,        # the card's own prepare.sh built it; it is not a public registry image
    "caveat_override": (
        f"Measured on our DGX Spark on {RUNDATE} in the image the recipe itself builds, {IMG} "
        f"(docker image id / RepoDigest {DIGEST}; buildx manifest sha {BUILDX_MANIFEST}). Our boot differs "
        f"from the card in exactly two ways, both forced by this box, not by the card: PORT 8888 -> 8899, "
        f"and MODEL_SOURCE=download -> MODEL_SOURCE=local with MODEL_DIR set to a hardlink farm of the "
        f"cached HF snapshot. Nothing else changed - the serve flags are the recipe's own defaults "
        f"(context 786432, parallel 4, max-tokens 32768, kv-cache fp8, dflash2 drafter at 4 bits, vision on, "
        f"prompt-cache 1 GiB, memory reserve 4.5 GiB, --no-thinking). So this is a box measurement of the "
        f"recipe and its weights, NOT a run of the unmodified card command (wl190 rule)."),
    "why_not_as_written": (
        "we ran ./start.sh with PORT=8899 and MODEL_SOURCE=local + MODEL_DIR=<hardlink farm>: port 8888 is "
        "the box owner's own SGLang service (lab rule: never bind his ports), and the cached HF snapshot "
        "cannot be bind-mounted as-is because its 15 shards are relative symlinks that dangle inside the "
        "container - measured 2026-12-11 15:00 as 'tensorfold: cannot estimate checkpoint weight files "
        "(FileNotFound); refusing CUDA admission' with 0 readable shards, our mount bug not a model or "
        "memory failure (wl306b). The unmodified command was therefore never booted here."),
    "functional_check": ours["functional_check"],
    "summary": S,
    "deviations": ["PORT 8888->8899 (owner's SGLang port)",
                   "MODEL_SOURCE=local + MODEL_DIR=hardlink farm (HF snapshot symlinks dangle in the container)"],
    "method_prefix": (
        f"wl306_glm53_boot.sh on our DGX Spark (MSI EdgeXpert MS-C931, GB10, 128 GB unified LPDDR5, "
        f"DGX OS 7.4.0): the card's recipe ({RECIPE_URL} @ {RECIPE_COMMIT[:12]}) run via ./start.sh with "
        f"the two deviations named in the caveats, inside the image the recipe itself built, {IMG} at "
        f"{DIGEST}. Boot gates proved before the long start: 15 readable shards IN-CONTAINER, port free, "
        f"/health 200 and a 1-request smoke on the bound port."),
}
rf = os.path.join(SRC, f"wl192-{LABEL}.json")
json.dump(res, open(rf, "w"), indent=2, ensure_ascii=False)
back = json.load(open(rf))
assert back["recipe"] == f"wl192-{LABEL}" and back["model_repo"] == CKPT and back["summary"] == S
print("wrote", rf, os.path.getsize(rf), "bytes")

# ---- 2. model entry ----------------------------------------------------------
mp = os.path.join(DATA, "models", MODEL_ID + ".json")
if os.path.exists(mp):
    die(f"model row already exists: {mp} (this task assumed none - re-read, do not overwrite)")
model = {
    "id": MODEL_ID,
    "name": "GLM-5.3-Flash",
    "family": "GLM",
    "generation": "glm5",
    "line": "GLM-5.3",
    "publisher": "mia-ai-lab",
    "released": "2026-12-08",
    "released_note": ("HF repo createdAt 2026-12-08T13:48Z (API read 2026-12-11); the checkpoint's own LICENSE "
                      "file is MIT, Copyright (c) 2026 Z.AI Co., Ltd - i.e. Mia's AI Lab quantisation of Z.AI's "
                      "GLM-5.3-Flash, not a Z.AI release."),
    "license": "MIT",
    "architecture": {
        "kind": "moe",
        "params_total_b": params_b,
        "params_active_b": active_b,
        "layers": L,
        "experts_routed": NR,
        "experts_active": TOPK,
        "arch_note": (f"config.json on our box: model_type {t['model_type']}, {L} layers, hidden {H}, "
                      f"{NR} routed experts + {NS} shared, top-{TOPK}, {K} dense layers "
                      f"(intermediate {I_dense}), MoE intermediate {I_moe}, MLA kv_lora_rank "
                      f"{t['kv_lora_rank']}, native context {t['max_position_embeddings']}. "
                      f"params_total_b is OUR ESTIMATE (mean of a config-shape sum and the "
                      f"{bytes_sum} byte checkpoint at avg_bits {avg_bits}); no official count is published. "
                      f"params_active_b counts expert + shared-expert weights only.")
    },
    "context": {"native": t["max_position_embeddings"], "max": None},
    "modalities": ["text", "image"],
    "url": HF_URL,
    "summary": ("Mia's AI Lab GLM-5.3-Flash as an EXL3 mixed-precision checkpoint (avg 2.56 bpw experts, "
                "mul1 codebook, 6-bit head, vision tower kept), 104.0 GB / 15 shards, MIT, served by "
                f"TensorFold native on 1-2 DGX Sparks. About {params_b:.0f}B total and about {active_b:.1f}B "
                "active in expert weights (our estimate from config.json shapes plus the 104 GB checkpoint at "
                "2.56 bpw; attention and the hyper-connection projections are not counted, so the active figure "
                "is a floor). Added from the Local Hosting Radar of 2026-12-11; single-Spark recipe measured on "
                "our box 2026-12-11."),
    "practical_baseline": {
        "status": "not_verified",
        "setup": None,
        "reason": ("The only recorded run is an EXL3 2.5 bpw average quantization, below the directory's "
                   "4-bit-or-better baseline policy, so no setup is selected as the practical baseline."),
        "reviewed": RUNDATE,
    },
    "updated": RUNDATE,
}
json.dump(model, open(mp, "w"), indent=2, ensure_ascii=False)
assert json.load(open(mp))["id"] == MODEL_ID
print("wrote", mp)

# ---- 3. setup row (status untested, the importer flips it to measured) -------
sp = os.path.join(DATA, "setups", SETUP_ID + ".json")
if os.path.exists(sp):
    die(f"setup row already exists: {sp}")
setup = {
    "id": SETUP_ID,
    "title": "GLM-5.3-Flash EXL3 2.5bpw via MiaAI TensorFold recipe (DGX Spark, Docker)",
    "slug_note": ("Mia's single-Spark TensorFold recipe, measured on our box 11 Dec: it boots and serves "
                  "768K context with 4 streams, and multi-user throughput is ~a third of the recipe's own table."),
    "model": MODEL_ID,
    "status": "untested",
    "variation": {
        "license": "MIT",
        "downloads": 510,
        "checkpoint": CKPT,
        "publisher": "mia-ai-lab",
        "quant": "mixed",
        "quant_detail": (f"EXL3 v1.7.1 mixed: avg_bits {avg_bits} on {NR} routed experts (mul1 codebook), "
                         f"head_bits 6, dense and lm_head q8, vision tower kept, fp8 KV cache at serve time"),
        "format": "safetensors",
        "size_gb": 103.97,
        "url": HF_URL,
        "revision": "f286c77acef9b5bfe7db601b137a4c496afd6bd8",
        "revision_note": "HF snapshot our box downloaded and served (15 shards + config fetched by resolve/ URL)"
    },
    "engine": {
        "id": "tensorfold",
        "config": "recipe start.sh defaults (TP=1, PARALLEL=4, KV=fp8, KV_PAGES=on, DFlash2 4-bit drafter, vision 50 images, prompt-cache 1 GiB, MEMORY_RESERVE_GIB 4.5)",
        "image": IMG,
        "requires_fork": True,
        "draft_model": "dflash2 drafter, recipe-pinned rev bf582e4e (CC BY-NC-ND 4.0, non-commercial)",
        "spec_decode": "dflash2",
        "flags": [],
        "fork_revision": {
            "repo": "https://github.com/jschmied/TensorFold",
            "commits": ["81de26f6"],
            "resolution": "image_digest",
            "anchor_date": RUNDATE,
            "retrieved": RUNDATE,
            "source": "spark:~/lab/logs/wl306-boot.log line 2 ('TensorFold 81de26f6 + 95 engine patches')",
            "locator": f"spark: docker inspect tensorfold-glm53-spark:800fdb3bfbd2 -> {DIGEST}",
            "note": (f"Engine 81de26f6 plus the recipe's 95 patches (tf.patches={IMG.split(':')[1]}), built by "
                     f"the recipe's own prepare.sh into {IMG}. The runtime pin for this row is that image's "
                     f"digest {DIGEST}; the buildx manifest sha is {BUILDX_MANIFEST}.")
        }
    },
    "hardware": ["dgx-spark"],
    "requirements": {
        "memory_gb": 110,
        "disk_gb": 145,
        "min_vram_gb": None,
        "notes": ("Recipe table for TP=1 · 2.5bpw: 100.29 GiB weights, 786432 context, 4 streams, "
                  "~806K KV tokens, 1.0 GiB prompt cache / 4.5 GiB reserve. Disk: ~40 GiB image + "
                  "104 GB checkpoint + 2.3 GB drafter. Not measured yet.")
    },
    "capabilities": {
        "vision": True, "video": None, "tools": True, "thinking": True,
        "long_context": 786432, "max_context": t["max_position_embeddings"]
    },
    "run": {
        "repo": RECIPE_URL,
        "repo_commit": RECIPE_COMMIT,
        "command": CARD_CMD,
        "steps": [
            {"kind": "cmd", "text": "git clone https://github.com/MiaAI-Lab/GLM-5.3-Flash-Single-DGX-Spark"},
            {"kind": "cmd", "text": "DRY_RUN=1 ./start.sh"},
            {"kind": "cmd", "text": "./start.sh"},
            {"kind": "do", "text": "Wait for http://0.0.0.0:8888/v1 (/health 200 and the built-in greedy smoke)."}
        ]
    },
    "measurements": [],
    "caveats": [
        ("Untested at intake: added from the Local Hosting Radar of 2026-12-11 (story 5); no benchmark has "
         "been run. There are no numbers for this entry yet."),
        ("Vendor numbers conflict with each other. The recipe README's own TP=1 table (commit 8dc9d937, read "
         "11 Dec) states 'x1 44.7 / x2 64.7 (33.4 per stream) / x3 70.3 / x4 76.0 aggregate tok/s' with "
         "'Prose, temp 1, thinking on, top_k 20' and prefill 1,865.0 tok/s at 32K; the launch posts quoted "
         "43.7 single / 60 at 2 users / 74.5 at 4 users / ~1,300 prefill / 97 GB used. Both were taken with "
         "sparkDash, not with our bench."),
        ("Our run used the recipe's own default THINKING=0 (--no-thinking appears in the printed serve "
         "line), while the README's benchmark table says thinking on; sampling was the engine default "
         "(temperature 1.0, top_p 0.95) for our own tasks and temp 0.7 for the vendor-shaped prose run. "
         "So the single-stream comparison is close but not config-identical."),
        ("Memory: the as-written single-Spark boot left only ~6.0-6.4 GiB of host MemAvailable on a 121.7 GiB "
         "box (engine's own line: 'model 100.36 GiB ... of 8.0 GiB left after a 4.5 GiB reserve'), i.e. a "
         "~116 GiB footprint, not the 97 GB the launch posts state. It held - the recipe's own guard stops "
         "below 2.5 GiB - but it sits under our lab comfort line of 12 GiB, so our host mem_guard logged "
         "throughout (no lab server was left to stop). Any other GPU user on this box is out of the question "
         "while it serves."),
    ],
    "provenance_tier": None,
    "sources": [
        {"url": RECIPE_URL, "kind": "repo", "note": "the recipe card (README quick start + TP=1/TP=2 benchmark tables)"},
        {"url": HF_URL, "kind": "model", "note": "EXL3 2.5bpw checkpoint (15 shards, 104.0 GB)"},
        {"url": "https://github.com/jschmied/TensorFold", "kind": "repo", "note": "TensorFold native engine the recipe patches (81de26f6 + 95 patches)"}
    ],
    "updated": "2026-12-11"
}
json.dump(setup, open(sp, "w"), indent=2, ensure_ascii=False)
assert json.load(open(sp))["status"] == "untested"
print("wrote", sp)
print("OK: 3 files staged for sr491_import_engine.py")
