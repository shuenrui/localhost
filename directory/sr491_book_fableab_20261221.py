#!/usr/bin/env python3
"""Book the 2026-12-21 Fable-5 coding distill A/B as two box-tier rows.

Evidence: spark:~/lab/queue/results/fableab-q6k.json
          (local copy ~/.hermes/state/sr491/evidence-fableab-q6k.json)
Exam frozen 2026-12-18: prompts.json sha256
2702f216b0b6b4182f91691919a356c3cf9c05e682c4cf8bad91643e33e9172d (re-proven on the
box 2026-12-21 20:23 +08), expected.tsv sha256 09103dd3e93eeb7b...
Verdict: CEILING - both arms 20/20, delta 0 (bar 2). No quality row may claim a
distill gain.

Guards (wl229/wl105 family):
  - abort on ANY target file already existing (idempotent re-apply);
  - abort if the evidence JSON fails the value checks (empty rows / length cuts /
    pass counts / verdict keyword);
  - abort if the publisher key already exists or a required key is missing;
  - touch NOTHING outside the three new files + publishers.json.
"""
import json, os, sys

D = os.path.expanduser("~/.hermes/state/sr491/repo/directory/data")
EV = os.path.expanduser("~/.hermes/state/sr491/evidence-fableab-q6k.json")
EXAM_SHA = "2702f216b0b6b4182f91691919a356c3cf9c05e682c4cf8bad91643e33e9172d"
EXP_SHA16 = "09103dd3e93eeb7b"
RUN_SHA16 = "0cf6d19693190355"

def abort(msg):
    print(f"FABLEAB-BOOK ABORT: {msg}")
    sys.exit(1)

ev = json.load(open(EV))
if ev.get("label") != "fableab-q6k":
    abort(f"wrong evidence file: label={ev.get('label')!r}")
if not str(ev.get("verdict", "")).startswith("CEILING"):
    abort(f"verdict not CEILING: {ev.get('verdict')!r}")
for arm in ("plain", "distill"):
    a = ev.get(arm) or {}
    if a.get("pass") != 20 or a.get("n") != 20:
        abort(f"{arm} not 20/20: {a.get('pass')}/{a.get('n')}")
    if a.get("empty_rows") != 0 or a.get("length_cuts") != 0:
        abort(f"{arm} has artifact rows: empty={a.get('empty_rows')} cuts={a.get('length_cuts')}")
if ev.get("flip_distill_only") or ev.get("flip_plain_only"):
    abort("unexpected flips present - this booker only books a clean tie")

NEW = [
    f"{D}/models/qwen4-35b-a3b-fable-5-coding-distilled.json",
    f"{D}/setups/qwen4-35b-a3b-fable-5-coding-distill-q6-k-llama-cpp-banyohavlusu23-spark.json",
    f"{D}/setups/qwen4-35b-a3b-ud-q6-k-llama-cpp-unsloth-spark.json",
]
for f in NEW:
    if os.path.exists(f):
        abort(f"target file already exists: {f}")

PUBF = f"{D}/publishers.json"
pub = json.load(open(PUBF))
if "banyohavlusu23" in pub["publishers"]:
    abort("publisher banyohavlusu23 already registered - publisher step must not re-run")

# ---------- shared strings ----------
SNAP_U = "3260a77d6f04ad2a5b227b1915b6a1d148140fad"
SNAP_B = "bc7cb792152134294667bfa476e4144360b59ab1"
HFU = "/home/severus/.cache/huggingface/hub/models--unsloth--Qwen4-35B-A3B-GGUF/snapshots/" + SNAP_U
HFB = "/home/severus/.cache/huggingface/hub/models--banyohavlusu23--Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF/snapshots/" + SNAP_B
PLE = HFU + "/UD-Q6_K/Qwen4-35B-A3B-UD-Q6_K-00002-of-00002.gguf"
SRV = "/home/severus/lab/llama.cpp-qwen4/build/bin/llama-server"
FLAGS = ["-ngl 99", "-fa on", "-c 32768", "-np 1", "--jinja", "--n-cpu-moe 20",
         "--ple <the 21.76 GB UD-Q6_K table file>"]

METHOD = (
    "fableab A/B on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified), 2026-12-21, run "
    "fableab-q6k (runner sha16 " + RUN_SHA16 + "). Exam fableab-20-coding-v1 frozen 2026-12-18: "
    "20 run-the-code Python tasks, prompts.json sha256 " + EXAM_SHA + ", expected.tsv sha256 "
    + EXP_SHA16 + "... The model writes code (unique nonce per task, temperature 0.8, top_p 1.0, "
    "seed 42, max_tokens 2048, thinking OFF); the checker EXECUTES each answer in docker "
    "--network none and compares RESULT_* markers to the frozen expectation. Checker selftest on "
    "the deployed scout check.py: reference sheet 20/20, shifted sheet 0/20, no-code sheet 0/20. "
    "Raw rows + result: spark:~/lab/queue/results/fableab-q6k.json"
)
SPEED_NOTE = (
    "Median decode across the 20 exam answers on ONE boot with thinking OFF - a single-point "
    "artifact of the quality run, NOT a speed claim and NOT comparable with the openai_bench "
    "decode rows on this site (different prompt mix, n=1 boot)."
)

# ---------- publisher ----------
pub["publishers"]["banyohavlusu23"] = {
    "name": "banyohavlusu23",
    "kind": "individual",
    "role": "Distills frontier-model coding traces into Qwen4 / DeepSeek-V4.1 / Kimi-K3 / GLM-5.2 "
            "GGUFs (merged-adapter quants; the Qwen4 quants ship without the n-gram table).",
    "url": "https://huggingface.co/banyohavlusu23",
}

# ---------- model ----------
model = {
    "id": "qwen4-35b-a3b-fable-5-coding-distilled",
    "name": "Qwen4-35B-A3B Fable-5 Coding Distilled",
    "family": "Qwen4",
    "generation": "qwen4",
    "line": "Qwen4",
    "publisher": "banyohavlusu23",
    "released": "2026-12-14",
    "released_note": "HF lastModified 2026-12-14 (API measured 2026-12-18); 448 likes, 285,698 "
                     "downloads at prep time. Seven GGUF quants + a BF16 adapter.",
    "license": "Apache-2.0",
    "architecture": {
        "kind": "moe",
        "params_total_b": 56.82,
        "params_active_b": 3,
        "hybrid": True,
        "mtp_head": False,
    },
    "context": {"native": 1048576, "max": 1048576, "extension": None},
    "modalities": ["text"],
    "url": "https://huggingface.co/banyohavlusu23/Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF",
    "summary": (
        "Qwen4-35B-A3B fine-tuned on DSFFGFG456/fable-5-coding-and-debugging-traces (1-epoch "
        "native BF16 LoRA merged FP32->BF16, exported to GGUF). Q8_0/Q6_K/IQ2_XS/IQ2_XXS were "
        "merged into Unsloth's matching UD backbone, so the 220 LoRA tensors are F16 and every "
        "other tensor is byte-identical to Unsloth's - the cleanest matched A/B pair in this "
        "family. Our DGX Spark run (2026-12-21): a 20-task run-the-code exam, 20/20 on the Q6_K - "
        "identical to the matched Unsloth UD-Q6_K control, so no measurable coding gain from the "
        "distill at this difficulty (CEILING verdict, delta bar 2 tasks, 0 flips). The card's own "
        "quality evidence is a private 276-task tool-choice set; no independent run-the-code A/B "
        "was published before ours."
    ),
    "practical_baseline": {
        "status": "selected",
        "setup": "qwen4-35b-a3b-fable-5-coding-distill-q6-k-llama-cpp-banyohavlusu23-spark",
        "rationale": "Measured on our own DGX Spark 2026-12-21 (box tier): boots with pinned flags, "
                     "20/20 on the frozen run-the-code exam. Quant gguf-q6 meets the 4-bit-or-better "
                     "baseline rule. Booked alongside its byte-matched Unsloth UD-Q6_K control, which "
                     "also scored 20/20 - the baseline records the tie, not an advantage.",
        "reviewed": "2026-12-21",
    },
    "updated": "2026-12-21",
    "notes": [
        "The GGUF omits the 20.5B-value per-layer n-gram (engram/PLE) table: llama-server needs "
        "--ple <table> from a sibling repo (banyohavlusu23 PLE-Q8_0 21.76 GB or unsloth UD-Q6_K "
        "shard 2). Without it the repo cannot serve at all.",
        "Needs a llama.cpp build with the qwen4 arch AND --ple: our side build 59b7165 boots it; "
        "the frozen 12035 exam build has no --ple (strings on libllama-common.so, proven 2026-12-18).",
        "Provenance note: the training traces are distilled from Claude Fable 5 outputs; the repo "
        "itself is labelled Apache-2.0 as a quant. Treat upstream trace licensing as unverified.",
        "Q4_K_M (the author's headline quant) is NOT a matched build - it is re-quantized from the "
        "merged BF16, so a Q4_K_M A/B mixes in a quantizer difference. Q6_K is the matched rung.",
        "No MTP/draft head was exported or tested on this quant (base model has one; mtp_head here "
        "describes our measured artifact, not the BF16 base).",
    ],
}

# ---------- setup A: distill ----------
setup_distill = {
    "id": "qwen4-35b-a3b-fable-5-coding-distill-q6-k-llama-cpp-banyohavlusu23-spark",
    "title": "Qwen4-35B-A3B Fable-5 Coding Distill Q6_K on llama.cpp (DGX Spark)",
    "slug_note": (
        "30.504 GB single-file Q6_K from banyohavlusu23, booted WITH Unsloth's 21.76 GB UD-Q6_K "
        "n-gram table (--ple). Measured 2026-12-21 as the distill arm of the matched Fable-5 A/B "
        "(exam 20/20, tie with the byte-matched Unsloth control). Total disk for the pair: ~52.3 GB."
    ),
    "model": "qwen4-35b-a3b-fable-5-coding-distilled",
    "status": "measured",
    "sources": [
        {"url": "https://huggingface.co/banyohavlusu23/Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF",
         "kind": "model", "note": "distill GGUF repo (7 quants + adapter; card build notes)"},
        {"url": "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF",
         "kind": "model", "note": "supplies the --ple n-gram table this repo omits (UD-Q6_K shard 2)"},
        {"url": "https://huggingface.co/Qwen/Qwen4-35B-A3B", "kind": "model", "note": "base model card"},
    ],
    "variation": {
        "license": "Apache-2.0",
        "downloads": 285698,
        "checkpoint": "banyohavlusu23/Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF",
        "publisher": "banyohavlusu23",
        "quant": "gguf-q6",
        "quant_detail": "Q6_K, 30.504 GB single file; 220 LoRA tensors F16, all other tensors "
                        "byte-identical to unsloth UD-Q6_K (card build note, matched route)",
        "format": "gguf",
        "size_gb": 30.504,
        "url": "https://huggingface.co/banyohavlusu23/Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF",
        "revision": SNAP_B,
        "revision_note": "snapshot loaded by the 2026-12-21 run (BOOT line, spark:~/lab/logs/recipes.log)",
    },
    "engine": {
        "id": "llama-cpp",
        "config": "side build 59b7165 (master 4 Dec): qwen4 arch + --ple (frozen 12035 lacks --ple). "
                  "Context pinned deliberately: a zero-flag boot of this class collapses GB10 "
                  "unified memory (wl277). The n-gram table is a DIFFERENT repo's file - see run.",
        "image": None,
        "requires_fork": False,
        "draft_model": None,
        "spec_decode": "none",
        "flags": FLAGS,
        "version": "version: side build 59b7165 (llama.cpp master 2026-12-04, qwen4 pre-tokenizer + --ple)",
    },
    "hardware": ["dgx-spark"],
    "requirements": {
        "memory_gb": 64,
        "disk_gb": 52.27,
        "min_vram_gb": None,
        "notes": "Weights 30.5 GB + 21.76 GB n-gram table resident; MemAvailable 66.4 GiB mid-boot "
                 "observed 2026-12-21 on the 128 GB box at -c 32768.",
    },
    "run": {
        "repo": "https://huggingface.co/banyohavlusu23/Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF",
        "command": SRV + " -m " + HFB + "/Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF-Q6_K.gguf "
                   "-ngl 99 -fa on -c 32768 -np 1 --jinja --n-cpu-moe 20 --ple " + PLE,
        "steps": [
            {"kind": "do", "text": "Build llama.cpp master >= 4 Dec (qwen4 arch + --ple). Download the "
                                   "Q6_K gguf from the distill repo AND the UD-Q6_K folder from "
                                   "unsloth/Qwen4-35B-A3B-GGUF (shard 2 = the n-gram table, 21.76 GB)."},
            {"kind": "cmd", "text": "llama-server -m Qwen4-35B-A3B-Fable-5-Coding-Distilled-GGUF-Q6_K.gguf "
                                    "-ngl 99 -fa on -c 32768 -np 1 --jinja --n-cpu-moe 20 "
                                    "--ple Qwen4-35B-A3B-UD-Q6_K-00002-of-00002.gguf"},
        ],
    },
    "provenance_tier": "box",
    "schema_version": 2,
    "measurements": [
        {"id": "box-2026-12-21-fableab-distill-01", "metric": "bench_code",
         "value": 100, "unit": "score", "provenance": "box", "date": "2026-12-21", "n": 20,
         "method": METHOD,
         "note": "20/20 run-the-code tasks pass (checker executed the code). TIE with the matched "
                 "Unsloth UD-Q6_K control - no measurable distill gain at this difficulty."},
        {"id": "box-2026-12-21-fableab-distill-02", "metric": "bench_other",
         "value": round(ev["distill"]["tps_median"], 2), "unit": "tok/s", "provenance": "box",
         "date": "2026-12-21", "stat": "median", "n": 1, "concurrency": 1,
         "method": "median of the 20 per-answer decode rates logged in fableab-q6k.json rows; " + SPEED_NOTE,
         "note": SPEED_NOTE},
    ],
    "caveats": [
        "A/B verdict is CEILING (both arms 20/20, delta 0 vs a 2-task bar, no flips) - the exam did "
        "not separate the distill from its own backbone. Do not quote this row as a coding gain; the "
        "merge script's no-more-seeds rule applies.",
        "Matched pair: distill Q6_K vs qwen4-35b-a3b-ud-q6-k-llama-cpp-unsloth-spark share the same "
        "n-gram table file and every non-LoRA tensor byte-for-byte (card build note). Q4_K_M from the "
        "same repo is NOT matched (re-quantized).",
        "Runtime LoRA was deliberately not used (wl301: llama.cpp runtime LoRA never applies) - this "
        "is a merged quant, booted from the repo's own file as published.",
        "The distill repo cannot boot alone: the --ple table lives in the unsloth repo (cross-repo "
        "dependency of ~21.76 GB).",
    ],
    "updated": "2026-12-21",
}

# ---------- setup B: control ----------
setup_plain = {
    "id": "qwen4-35b-a3b-ud-q6-k-llama-cpp-unsloth-spark",
    "title": "Qwen4-35B-A3B UD-Q6_K on llama.cpp (Unsloth Dynamic GGUF, DGX Spark)",
    "slug_note": (
        "Unsloth UD-Q6_K: shard 1 = 29.19 GB weights, shard 2 = the 21.76 GB Q8_0 per-layer n-gram "
        "(PLE) table. llama-server needs both: -m shard1 --ple shard2. Measured 2026-12-21 as the "
        "byte-matched control of the Fable-5 coding-distill A/B: 20/20 on the frozen run-the-code exam."
    ),
    "model": "qwen4-35b-a3b",
    "status": "measured",
    "sources": [
        {"url": "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF",
         "kind": "model", "note": "Unsloth Dynamic GGUF repo (UD quants; table shipped as shard 2)"},
        {"url": "https://huggingface.co/Qwen/Qwen4-35B-A3B", "kind": "model", "note": "base model card"},
    ],
    "variation": {
        "license": "Apache-2.0",
        "downloads": 0,
        "checkpoint": "unsloth/Qwen4-35B-A3B-GGUF",
        "publisher": "unsloth",
        "quant": "gguf-q6",
        "quant_detail": "UD-Q6_K 29.19 GB (shard 1) + 21.76 GB Q8_0 n-gram table (shard 2); table "
                        "supplied to llama-server via --ple",
        "format": "gguf",
        "size_gb": 29.19,
        "url": "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF",
        "revision": SNAP_U,
        "revision_note": "snapshot loaded by the 2026-12-21 run (BOOT line, spark:~/lab/logs/recipes.log)",
    },
    "engine": {
        "id": "llama-cpp",
        "config": "side build 59b7165 (master 4 Dec) - same engine as the distill arm so the A/B "
                  "changes exactly one thing (the LoRA tensors). Context pinned (wl277 rule).",
        "image": None,
        "requires_fork": False,
        "draft_model": None,
        "spec_decode": "none",
        "flags": FLAGS,
        "version": "version: side build 59b7165 (llama.cpp master 2026-12-04, qwen4 pre-tokenizer + --ple)",
    },
    "hardware": ["dgx-spark"],
    "requirements": {
        "memory_gb": 64,
        "disk_gb": 50.95,
        "min_vram_gb": None,
        "notes": "Weights 29.19 GB + 21.76 GB n-gram table resident; MemAvailable 66.4 GiB mid-boot "
                 "observed 2026-12-21 on the 128 GB box at -c 32768.",
    },
    "run": {
        "repo": "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF",
        "command": SRV + " -m " + HFU + "/UD-Q6_K/Qwen4-35B-A3B-UD-Q6_K-00001-of-00002.gguf "
                   "-ngl 99 -fa on -c 32768 -np 1 --jinja --n-cpu-moe 20 --ple " + PLE,
        "steps": [
            {"kind": "do", "text": "Build llama.cpp master >= 4 Dec (qwen4 arch + --ple). Download "
                                   "the UD-Q6_K folder from unsloth/Qwen4-35B-A3B-GGUF (both shards - "
                                   "shard 2 is the n-gram table)."},
            {"kind": "cmd", "text": "llama-server -m Qwen4-35B-A3B-UD-Q6_K-00001-of-00002.gguf "
                                    "-ngl 99 -fa on -c 32768 -np 1 --jinja --n-cpu-moe 20 "
                                    "--ple Qwen4-35B-A3B-UD-Q6_K-00002-of-00002.gguf"},
        ],
    },
    "provenance_tier": "box",
    "schema_version": 2,
    "measurements": [
        {"id": "box-2026-12-21-fableab-plain-01", "metric": "bench_code",
         "value": 100, "unit": "score", "provenance": "box", "date": "2026-12-21", "n": 20,
         "method": METHOD,
         "note": "20/20 run-the-code tasks pass (checker executed the code). Control arm of the "
                 "Fable-5 distill A/B - the plain backbone is already at the exam's ceiling."},
        {"id": "box-2026-12-21-fableab-plain-02", "metric": "bench_other",
         "value": round(ev["plain"]["tps_median"], 2), "unit": "tok/s", "provenance": "box",
         "date": "2026-12-21", "stat": "median", "n": 1, "concurrency": 1,
         "method": "median of the 20 per-answer decode rates logged in fableab-q6k.json rows; " + SPEED_NOTE,
         "note": SPEED_NOTE},
    ],
    "caveats": [
        "Control arm of the 2026-12-21 Fable-5 coding A/B (spark:~/lab/queue/results/fableab-q6k.json); "
        "its quality row is the headline, the tok/s row is a single-boot artifact, not a speed claim.",
        "The --ple n-gram table is REQUIRED to boot (the weight shard omits the 20.5B-value table); "
        "the card states llama.cpp will not start without it - our runs always passed --ple, so the "
        "without-case is card-reported, not measured by us.",
    ],
    "updated": "2026-12-21",
}

with open(NEW[0], "w") as f: json.dump(model, f, indent=2, ensure_ascii=False); f.write("\n")
with open(NEW[1], "w") as f: json.dump(setup_distill, f, indent=2, ensure_ascii=False); f.write("\n")
with open(NEW[2], "w") as f: json.dump(setup_plain, f, indent=2, ensure_ascii=False); f.write("\n")
with open(PUBF, "w") as f: json.dump(pub, f, indent=2, ensure_ascii=False); f.write("\n")

for f in NEW:
    if not os.path.isfile(f) or os.path.getsize(f) < 500:
        abort(f"post-write check failed: {f}")
print("FABLEAB-BOOK OK: 3 new rows + publisher banyohavlusu23")
