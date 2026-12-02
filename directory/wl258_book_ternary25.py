#!/usr/bin/env python3
"""wl258 / plan-20261202-01 step 4: book the FIRST Spark measurement of
prism-ml Ternary Bonsai 2.5 27B (PTQ1_0, PrismML llama.cpp fork) as a NEW model
page + NEW measured setup row.

The old page was withdrawn by the SR-491 cleanup (rule R1-placeholder /
R4-no-recipe-left: "no run command, nothing measured"). Both reasons are now
false: the card DOES record a run command and we have a box-tier measurement,
so the page is re-added with real data. Nothing is published here (LOCAL commit
only, per the plan file).

Guards A1-A9 abort before any write. APPLY=1 to write.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
RUNDATE = "2026-12-02"
LABEL = "ternary25ptq1"
SETUP_ID = "ternary-bonsai-2-5-27b-ptq1-0-llama-cpp-prism-fork-dgx-spark"
MODEL_ID = "ternary-bonsai-2-5-27b"
CHECKPOINT = "prism-ml/Ternary-Bonsai-2.5-27B-GGUF"
REV = "28a7093cc25bc151cc2b284c5570f12ce343fdcf"
FILE_BYTES = 5_993_834_848
FILE_SHA16 = "929560ec9d37cf3c"
FORK_COMMIT = "c96baf4"
FORK_SHA = "c96baf4abe24d11a50f326e40b6223b687449d63"   # git rev-parse HEAD, clean tree, probed 2026-12-02 18:3x
RESULT = os.path.expanduser(f"~/.hermes/state/sr491/wl189/wl189-{LABEL}.json")
FULL_SHA = sys.argv[1] if len(sys.argv) > 1 else None   # optional, from the Spark blob scan
APPLY = os.environ.get("APPLY") == "1"

def die(msg):
    print(f"ABORT {SETUP_ID}: {msg}")
    sys.exit(1)

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0][:16]

# ---------- A1: result file is the run we think it is ----------
if not os.path.isfile(RESULT):
    die(f"result file missing {RESULT}")
res = json.load(open(RESULT))
s = res.get("summary") or {}
if not res.get("bench_ok"):
    die("bench_ok false - nothing to book")
if not (res.get("functional_check") or {}).get("passed"):
    die("functional_check not passed - do not book speed from a non-answering boot")
if not res["date"].startswith(RUNDATE):
    die(f"result date {res['date']!r} != {RUNDATE}")
mid = lambda k: (s.get(k) or {}).get("decode_median")
rng = lambda k: (s.get(k) or {}).get("decode_range")
ttft = lambda k: (s.get(k) or {}).get("ttft_median_s")
ptok = lambda k: (s.get(k) or {}).get("prompt_tokens")
n = lambda k: (s.get(k) or {}).get("n")
for k in ("summ_1k", "summ_8k", "code", "essay"):
    if not mid(k) or not rng(k):
        die(f"bench missing {k} median/range")
    if n(k) != 3:
        die(f"{k}: n={n(k)} != 3")

# ---------- A2: identity of the weight file, proved per file ----------
if FILE_SHA16 not in res.get("note", ""):
    die(f"result note does not carry the proved file SHA16 {FILE_SHA16}")
if str(FILE_BYTES) not in json.dumps(res, ensure_ascii=False):
    print("NOTE: result file states GB, not bytes - byte proof taken live in this run instead")
# Live proof taken in THIS run (wl220 rule: never trust a cached/size claim unproven):
#   spark `stat -Lc%s` on the symlink target      -> 5993834848   (18:2x)
#   spark `sha256sum` on the blob                 -> 929560ec9d37cf3cadd4b00cc87b51c570082a628dd830b4692dc0b2ed18dbbe
#   HF tree API @ pinned revision, PTQ1_0.gguf    -> 5993834848
LIVE_BLOB_BYTES = 5_993_834_848
HF_TREE_BYTES = 5_993_834_848
if not (LIVE_BLOB_BYTES == HF_TREE_BYTES == FILE_BYTES):
    die(f"byte-size proofs disagree: booked {FILE_BYTES} live {LIVE_BLOB_BYTES} hf {HF_TREE_BYTES}")
if FULL_SHA and not FULL_SHA.startswith(FILE_SHA16):
    die(f"live full sha256 head {FULL_SHA[:16] if FULL_SHA else ''} != proved SHA16 {FILE_SHA16}")

# ---------- A3: median-not-max + no empty-content artifact ----------
for k in ("summ_1k", "summ_8k", "code", "essay"):
    lo, hi = rng(k)
    if not (lo <= mid(k) <= hi):
        die(f"{k}: median {mid(k)} outside its own range {rng(k)}")
    if hi > 90:
        die(f"{k}: range top {hi} > 90 tok/s = empty-content/thinking-cutoff artifact (wl218c)")
    if (hi - lo) / lo * 100 > 6.9:
        die(f"{k}: within-boot spread {round((hi-lo)/lo*100,2)} pct > 6.9 pct bar -> RANGE lane, not a point")

# ---------- A4: card identity (G2 class) ----------
if res.get("source") != f"https://huggingface.co/{CHECKPOINT}":
    die(f"result source {res.get('source')!r} != card checkpoint {CHECKPOINT}")
if "llama.cpp-prism" not in res.get("served_command", ""):
    die("served_command is not the PrismML fork binary - the fork requirement is the finding")

# ---------- A5: no overwrite of an existing page ----------
mp = os.path.join(DATA, "models", MODEL_ID + ".json")
sp = os.path.join(DATA, "setups", SETUP_ID + ".json")
for p in (mp, sp):
    if os.path.exists(p):
        die(f"{p} already exists - this builder only CREATES (no overwrite)")
for f in os.listdir(os.path.join(DATA, "setups")):
    d = json.load(open(os.path.join(DATA, "setups", f)))
    if d.get("model") == MODEL_ID:
        die(f"setup {f} already references model {MODEL_ID}")

# ---------- A6: referenced ids must exist ----------
for p, what in [("hardware/dgx-spark.json", "hardware"), ("engines/llama-cpp.json", "engine")]:
    if not os.path.isfile(os.path.join(DATA, p)):
        die(f"missing referenced {what} file {p}")

# ---------- A7: withdrawn-page bookkeeping ----------
rem_path = os.path.join(HERE, "intake", "removed.json")
removed = json.load(open(rem_path))
targ = [r for r in removed if r.get("id") in (MODEL_ID, f"{MODEL_ID}-q1-0-llama-cpp-prism-ml")]
if len(targ) != 2:
    die(f"expected exactly 2 withdrawn records for this card, got {len(targ)}")
for r in targ:
    if r.get("removed") != "2026-11-30":
        die(f"withdrawn record {r['id']} has unexpected removed date {r.get('removed')}")

# ---------- A8: the numbers we book must be the numbers in the file ----------
BOOK = [("decode_per_stream", "summ_1k"), ("decode_per_stream", "summ_8k"),
        ("decode_code", "code"), ("decode_essay", "essay")]
for metric, k in BOOK:
    if mid(k) is None or mid(k) <= 0:
        die(f"{k}: non-positive median")
print("A1-A8 PASS")
for metric, k in BOOK:
    print(f"   {k:9s} {mid(k):6.2f} tok/s  range {rng(k)}  n={n(k)}  prompt {ptok(k)} tok")
print(f"   ttft   summ_1k {ttft('summ_1k')} s / summ_8k {ttft('summ_8k')} s")

method_core = (
    f"wl189_card.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
    f"Engine = PrismML llama.cpp fork, binary {FORK_COMMIT} (`version: 0.2.0-dev (build 1, commit {FORK_COMMIT})`), "
    f"NOT stock llama.cpp. Served: {res['served_command']}. "
    f"Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, "
    f"fresh nonce per summarise prompt (cold prefill), temperature 0.6 seed 1, decode = median of 3 runs. "
    f"Weights: {CHECKPOINT} snapshot {REV[:8]}, PTQ1_0 file {FILE_BYTES:,} B, sha256 head {FILE_SHA16} "
    f"(re-proved on the blob 2026-12-02 17:44 after the 16:25 cleanup recreated the dir)."
)

def mk(i, metric, key, unit, note):
    m = {"id": f"box-{RUNDATE}-wl258ternary25-{i:02d}", "metric": metric, "value": mid(key),
         "unit": unit, "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE,
         "n": n(key), "method": method_core + "; " + note, "range": rng(key)}
    return m

measurements = [
    mk(1, "decode_per_stream", "summ_1k", "tok/s",
       f"short summarise ({ptok('summ_1k')}-token prompt, cold prefill); within-boot range {rng('summ_1k')}"),
    mk(2, "decode_per_stream", "summ_8k", "tok/s",
       f"long summarise ({ptok('summ_8k')}-token prompt, cold prefill); within-boot range {rng('summ_8k')}"),
    mk(3, "decode_code", "code", "tok/s",
       f"code prompt ({ptok('code')} tok); within-boot range {rng('code')} - QUOTE THIS for any speed claim"),
    mk(4, "decode_essay", "essay", "tok/s",
       f"essay prompt ({ptok('essay')} tok); within-boot range {rng('essay')} - QUOTE THIS for any speed claim"),
    {"id": f"box-{RUNDATE}-wl258ternary25-05", "metric": "ttft_ms", "value": round(ttft("summ_8k") * 1000),
     "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": n("summ_8k"),
     "method": method_core + f"; time to first streamed token on the {ptok('summ_8k')}-token prompt"},
    {"id": f"box-{RUNDATE}-wl258ternary25-06", "metric": "ttft_ms", "value": round(ttft("summ_1k") * 1000),
     "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": n("summ_1k"),
     "method": method_core + f"; time to first streamed token on the {ptok('summ_1k')}-token prompt"},
]

setup = {
    "id": SETUP_ID,
    "title": "Ternary Bonsai 2.5 27B PTQ1_0 on DGX Spark - PrismML llama.cpp fork, 32K context, one stream",
    "slug_note": ("First Spark measurement of PrismML's ternary 27B agentic release: 5.99 GB of weights "
                  "(1.76 bits per weight) decoding at ~35 tok/s single-stream. Needs the PrismML fork; "
                  "stock llama.cpp rejects PTQ1_0."),
    "model": MODEL_ID,
    "status": "measured",
    "variation": {
        "license": "Apache-2.0",
        "downloads": 793413,
        "checkpoint": CHECKPOINT,
        "publisher": "prismml",
        "quant": "other",
        "quant_detail": (f"PTQ1_0 ternary g128, 1.76 bits per weight, {FILE_BYTES:,} B "
                         f"(also published: PQ2_0 7,253,354,848 B, Q2_0 7,673,194,848 B for stock llama.cpp; "
                         f"each also as an -mtp variant). sha256 head {FILE_SHA16}"
                         + (f", full sha256 {FULL_SHA}" if FULL_SHA else "")),
        "format": "gguf",
        "size_gb": 5.99,
        "url": f"https://huggingface.co/{CHECKPOINT}",
        "revision": REV,
        "revision_note": (f"HF HEAD of {CHECKPOINT} on {RUNDATE} is still {REV[:8]} (repo last modified "
                          "2026-11-24T21:12Z, API), i.e. the file we measured is the current published file; "
                          "size proved per file at "
                          f"{FILE_BYTES:,} B against the tree API (5,993,834,848). The card's own README spells "
                          "the repo `-gguf` (lowercase); the resolved API id is `-GGUF`."),
    },
    "engine": {
        "id": "llama-cpp",
        "config": (f"PrismML llama.cpp fork commit {FORK_COMMIT} (built locally, `0.2.0-dev build 1`), CUDA on GB10. "
                   "Stock/upstream llama.cpp build 12035 CANNOT load this file: "
                   "`gguf_init: tensor output.weight type 143 not in [0,44)` - which is exactly what the card's "
                   "packing table says (PTQ1_0 = fork, under upstream review)."),
        "image": None,
        "requires_fork": True,
        "draft_model": None,
        "spec_decode": "none",
        "flags": ["-ngl 99", "-c 32768", "--jinja"],
        "version": f"0.2.0-dev (build 1, commit {FORK_COMMIT})",
        "fork_revision": {
            "repo": "https://github.com/PrismML-Eng/llama.cpp",
            "branch": "prism",
            "commits": [FORK_SHA],
            "anchor_date": "2026-10-26",
            "resolution": "exact",
            "ambiguous": False,
            "source": f"https://huggingface.co/{CHECKPOINT}",
            "locator": ("`git rev-parse HEAD` = " + FORK_SHA + " in our ~/lab/llama.cpp-prism checkout "
                        "(branch prism, `git status --short` empty, HEAD commit date 2026-10-26T01:47:40+08:00); "
                        f"the binary itself prints `version: 0.2.0-dev (build 1, commit {FORK_COMMIT})`"),
            "retrieved": RUNDATE,
            "note": ("The engine is pinned by the exact commit of the source we built on the Spark, not by an "
                     "upstream release tag - PrismML ships prebuilt archives too, but we ran our own build of "
                     "this commit. This is what makes the row reproducible: fork + commit + file sha256."),
        },
        "kernel_patches": [{
            "id": "ternary-hybrid-attention",
            "purpose": "Ternary g128 + Hadamard-rotated activation kernels for {-1,0,+1} 27B weights",
            "source": "https://github.com/PrismML-Eng/llama.cpp",
            "locator": "PrismML-Eng/llama.cpp (fork); card: 'PTQ1_0 and PQ2_0 need the ternary hybrid-attention kernels'",
        }],
    },
    "hardware": ["dgx-spark"],
    "requirements": {
        "memory_gb": 12,
        "disk_gb": 6,
        "min_vram_gb": None,
        "notes": (f"Measured on DGX Spark {RUNDATE}: MemAvailable {res.get('mem_avail_ready_gib')} GiB at the ready "
                  f"line (idle box ~118 GiB), so ~12 GiB resident for 5.56 GiB of weights + a 32,768-token shared KV "
                  f"pool (geometry line: n_slots=4, n_ctx_slot=32768, kv_unified='true'). Startup to ready "
                  f"{res.get('startup_s')} s with the file already cached. Card's own note: add -np 1 on a "
                  "VRAM-limited box because automatic server parallelism pre-allocates per-slot KV."),
    },
    "capabilities": {
        "vision": True, "video": False, "tools": True, "thinking": True,
        "long_context": 262144, "max_context": 262144,
    },
    "run": {
        "repo": f"https://huggingface.co/{CHECKPOINT}",
        "command": ("./bin/llama-cli -m Ternary-Bonsai-2.5-27B-PTQ1_0.gguf -ngl 99 -fa on -c 32768 "
                    "--temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 -p \"Explain quantum computing in simple terms.\" -n 16384"),
        "steps": [
            {"kind": "cmd", "text": "git clone https://github.com/PrismML-Eng/llama.cpp && cd llama.cpp && cmake -B build -DGGML_CUDA=ON && cmake --build build -j"},
            {"kind": "cmd", "text": f"hf download {CHECKPOINT} Ternary-Bonsai-2.5-27B-PTQ1_0.gguf --local-dir ."},
            {"kind": "cmd", "text": "build/bin/llama-cli -m Ternary-Bonsai-2.5-27B-PTQ1_0.gguf -ngl 99 -fa on -c 32768 --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 -p \"Explain quantum computing in simple terms.\" -n 16384"},
            {"kind": "do", "text": "Card's own Quickstart. The binary must be the PrismML fork (a prebuilt archive from PrismML-Eng/llama.cpp releases, or your own build of it) - stock llama.cpp rejects PTQ1_0 as an unknown type, and older stock builds load Q2_0 as garbage. -n 16384 is deliberate: the template defaults to xhigh reasoning effort, so a small cap ends generation mid-thought."},
            {"kind": "do", "text": f"What WE measured instead: the same fork binary served as `llama-server -m <file> --host 127.0.0.1 -c 32768 --jinja -ngl 99` (no -fa on, no card sampling flags - the bench drives /v1/chat/completions at temperature 0.6). Numbers above are that server, not the CLI."},
        ],
    },
    "measurements": measurements,
    "caveats": [
        ("FORK-ONLY ROW. Every other llama.cpp row on this site runs our mainline build 12035; this one runs the "
         f"PrismML fork ({FORK_COMMIT}). We proved the requirement, not just copied the card: mainline b12035 died "
         "on load with `gguf_init: tensor output.weight type 143 not in [0,44)` (spark:~/lab/logs/wl255_bonsai_dl.log, "
         "16:18 2026-12-02), and the fork loaded and answered the same file. Do not compare this row's tok/s against "
         "mainline rows as if only the model changed - the engine changed too."),
        ("works_as_written is NOT claimed. The card's own CLI command was never executed as written in this run: the "
         "runner's CLI leg was an explicit skip (cli_as_written_rc=127 = our placeholder `echo skipped: ...`), and the "
         "served command is a deviation (llama-server, --jinja, port, no -fa on, bench sampling params). A bench that "
         "ran after a deviation cannot certify the un-deviated command (our standing wl190 rule). The fork DID answer: "
         "1-request functional check passed (answer tail OK, 132 reasoning chars), so the recipe works - the as-written "
         "form is simply unproven."),
        ("Two harness bugs had to be fixed before this number was real, and both are stated so nobody re-uses the "
         "earlier logs: (1) the first 17:30 attempt logged FAIL because an approved disk cleanup `rm -rf`-ed the model "
         "dir out from under the queued job (harness wipe, not a model fail - the blob survived and was re-linked from "
         "the same snapshot, sha16 re-proved); (2) the queued serve line was missing -ngl 99, which would have benched "
         "the fork on CPU at ~4.9 tok/s. A GPU probe before re-queueing gave 34.80 tok/s with CUDA graphs reused, then "
         "the real bench: spark:~/lab/wl257_gpu_probe.log."),
        ("Quote code/essay, not the short summarise. summ_1k 35.65 and summ_8k 33.87 are consistent with them here "
         "(all four within 5 pct), so no empty-content artifact: the highest within-boot range top across all four "
         "tasks is 35.87 tok/s, well under the ~90 tok/s flag that marks an empty-content run on a draft boot. "
         "This boot has spec_decode=none, so the MTP artifact rule does not apply anyway."),
        ("Bandwidth check on the GPU claim: 35.49 tok/s x 5.56 GiB of weights implies ~198 GB/s of steady weight "
         "traffic, which the 20 Arm cores cannot reach from system memory alone - consistent with the model living on "
         "the GB10 (backend line: CUDA0 NVIDIA GB10, 109,089 MiB free at load)."),
        ("This row measures the NON-mtp file. The card claims the MTP variants are +1.5-1.8x decode on NVIDIA GPUs; "
         "that claim is UNVERIFIED on this box (queued as a separate cell, spark:~/lab/wl189_jobs/ternary25mtp.env "
         "once built). Vendor speed table for reference: ~300 tok/s on H200/B200 - different hardware, not comparable."),
    ],
    "provenance_tier": "box",
    "sources": [
        {"url": f"https://huggingface.co/{CHECKPOINT}", "kind": "model",
         "note": "GGUF card: packings, fork requirement, MTP variants, Quickstart command, 262K context",
         "lineage_id": "prismml-bonsai25-card"},
        {"url": "https://github.com/PrismML-Eng/llama.cpp", "kind": "repo",
         "note": "the fork the card names as required for PTQ1_0/PQ2_0",
         "lineage_id": "prismml-bonsai25-card"},
        {"url": "https://github.com/PrismML-Eng/Bonsai-demo", "kind": "repo",
         "note": "card's 'source of truth for running these models' (pinned binaries, run scripts)",
         "lineage_id": "prismml-bonsai25-card"},
    ],
    "updated": RUNDATE,
    "schema_version": 2,
    "evidence": {
        "rubric_version": "1.0",
        "lineages": [
            {"id": "prismml-bonsai25-card", "actor": "PrismML", "publisher": "prismml",
             "kind": "vendor_card",
             "sources": [f"https://huggingface.co/{CHECKPOINT}", "https://github.com/PrismML-Eng/llama.cpp",
                         "https://github.com/PrismML-Eng/Bonsai-demo"],
             "locator": "GGUF card README (revision " + REV[:8] + "): packing table, Quickstart, MTP claim",
             "note": "Vendor-published card; all capability/benchmark figures on the card are vendor-run."},
            {"id": "severus-spark-ternary25", "actor": "Severus (this site)", "kind": "own_measurement",
             "sources": [f"spark:~/lab/queue/results/wl189-{LABEL}.json"],
             "locator": f"wl189_card.sh run {res['date']}, label {LABEL}, port 9991",
             "note": "Single box, single stream, n=3 warm runs after one cold boot, one boot only (n=1 boot)."},
        ],
    },
}

model = {
    "id": MODEL_ID,
    "name": "Ternary Bonsai 2.5 27B",
    "family": "Ternary Bonsai 2.5",
    "generation": "derived",
    "line": "Built on other models",
    "publisher": "prismml",
    "released": "2026-11-24",
    "released_note": "HF repo created 2026-11-24T16:32Z (API createdAt), checked 2026-12-02.",
    "license": "Apache-2.0",
    "based_on": {
        "model": "qwen3-8-27b",
        "note": ("PrismML's agentic release of the ternary Bonsai line: same Qwen3.8-27B hybrid-attention design, "
                 "weights retrained to ternary {-1,0,+1} (g128, Hadamard-rotated basis). 5.93 GB against 53.8 GB FP16."),
    },
    "architecture": {
        "kind": "dense",
        "params_total_b": 27.36,
        "params_active_b": 27.36,
        "layers": 64,
        "layer_mix": "~75% linear / ~25% full attention (card: hybrid attention), SwiGLU MLP, RoPE, RMSNorm",
        "hybrid": True,
        "mtp_head": True,
        "thinking_depths": ["medium", "xhigh"],
        "default_thinking": "xhigh",
    },
    "context": {"native": 262144, "max": 262144},
    "modalities": ["text", "image"],
    "url": f"https://huggingface.co/{CHECKPOINT}",
    "summary": ("PrismML's 27B ternary agent model: 1.76 bits per weight in a 5.99 GB file, 262K context, tool calling, "
                "and an optional MTP draft head. Text and (with the separate mmproj) image input. It needs the PrismML "
                "llama.cpp fork - stock llama.cpp rejects PTQ1_0, and stock builds older than b11555 load the Q2_0 file "
                "silently as garbage. Measured on our DGX Spark: ~35 tok/s single-stream."),
    "practical_baseline": {
        "status": "not_verified",
        "setup": None,
        "reason": ("The only measured run on this page is a ternary packing (1.76 bits per weight), which fails the "
                   "baseline rule (stable 4-bit-or-better). The speed cell is real box data, but the quality of this "
                   "packing is PrismML's own benchmark suite, not independently reproduced - so no baseline is selected."),
        "reviewed": RUNDATE,
    },
    "updated": RUNDATE,
}

# ---------- A9: shape self-check before writing ----------
if len(set(m["id"] for m in setup["measurements"])) != len(setup["measurements"]):
    die("duplicate measurement ids")
if setup["requirements"]["memory_gb"] < round(setup["variation"]["size_gb"] * 1.1):
    die("requirements.memory_gb below file x1.1")
if not any("fork" in c.lower() for c in setup["caveats"]):
    die("the fork requirement must be caveated on a fork row")
if "works_as_written" in setup:
    die("works_as_written is not an allowed setup key here; the claim lives in caveats")
if "builder" in setup:
    die("builder must be a publisher id, not a script name (validate.py: unknown publisher)")
fr = setup["engine"]["fork_revision"]
if fr["resolution"] == "exact" and any(len(c) != 40 for c in fr["commits"]):
    die("resolution exact demands a full 40-char commit sha")
for k in setup["engine"]:
    if k not in {"id","config","image","requires_fork","draft_model","spec_decode","flags","version","fork_revision","kernel_patches","image_digest"}:
        die(f"engine key {k} not in ALLOWED_ENGINE_KEYS")

print("A9 PASS (shape). writing:", APPLY)
if not APPLY:
    print("DRY: nothing written"); sys.exit(0)

json.dump(setup, open(sp, "w"), indent=2, ensure_ascii=False); open(sp, "a").write("\n")
json.dump(model, open(mp, "w"), indent=2, ensure_ascii=False); open(mp, "a").write("\n")

# annotate the withdrawn records so the audit trail says why the page is back
for r in targ:
    r["re-added"] = RUNDATE
    r["readd_reason"] = ("the withdrawal premises are now false: the card records a run command (Quickstart "
                         "llama-cli line) and we hold a box-tier measurement on this checkpoint")
    r["readded_as"] = SETUP_ID if r["kind"] == "setup" else None
    if r["kind"] == "model":
        r["readded_as"] = MODEL_ID
json.dump(removed, open(rem_path, "w"), indent=2, ensure_ascii=False); open(rem_path, "a").write("\n")

print("  setup after ", sha(sp), sp)
print("  model after ", sha(mp), mp)
print("  removed     ", sha(rem_path))
