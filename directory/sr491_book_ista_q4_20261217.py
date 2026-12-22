#!/usr/bin/env python3
"""
Book the 2026-12-17 ISTA GSQ-RCO result on Qwen4-35B-A3B into the directory.

Three effects, all guarded:
  A. NEW setup row  qwen4-35b-a3b-ista-gsq-rco-q3-k-llamacpp-spark
  B. NEW setup row  qwen4-35b-a3b-ista-gsq-rco-iq3xxs-llamacpp-spark
  C. APPEND 12 measurements (2 boots) to the EXISTING same-revision control
     qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12 -> it becomes n=3 boots.

Every number comes from spark:~/lab/queue/results/wl-ista-q3k-plan20261217-03-*.json
(local copy: ~/.hermes/cache/scratch/ista1217/). File identity comes from wl355 hashes
(spark:~/lab/logs/wl355-hash.txt) + the HF ?blobs=true lfs.sha256, measured 17 Dec.
APPLY=0 is the default; APPLY=1 writes.
"""
import json, os, sys, glob

D = os.environ.get("IDIR", os.path.expanduser("~/.hermes/cache/scratch/ista1217"))
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
APPLY = os.environ.get("APPLY", "0") == "1"
SPREAD_BAR = 5.55          # wl218c: no-draft rows must agree within this
BUILD = "59b7165"
DATE = "2026-12-17"

# ---- measured file identity (wl355 sha256 of the bytes actually booted) ----
FILE = {
    "q3k": {
        "name": "Qwen4-35B-A3B-GSQ-RCO-Q3_K-00001-of-00002.gguf",
        "sha": "9dfb9b4696d471f16497e8053fd209550858f3dd64ebee7e2572a6e76cfc54f5",
        "hf_main_sha": "9dfb9b4696d471f16497e8053fd209550858f3dd64ebee7e2572a6e76cfc54f5",
        "local_snap": "38e9fe264223145a2c0b52e77d569da0a1161e9f",
        "shard1_gb": 16.614736160, "shard2_gb": 21.760487616, "total_gb": 38.38,
    },
    "iq3xxs": {
        "name": "Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf",
        "sha": "187f5736fdbb6e5a9446ac3b84f3f161a5c031fb29ebd0d413d62b7ed3d5457d",
        "hf_main_sha": "6c9edd5ee7913f23bb57160408b0f9c7acf9d92354b84dcaba7bdbc0a0e5b033",
        "local_snap": "59927ab1c064e8e822557d052bc92023ec7e26c3",
        "shard1_gb": 15.537914144, "shard2_gb": 21.760487616, "total_gb": 37.30,
    },
    "q4km": {
        "name": "Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf",
        "sha": None, "hf_main_sha": None,
        "local_snap": "a13293c9b6e09d4a3d767b3f5cad8e0b8491eb11",
        "total_gb": 32.90,
    },
}
LOW = {"q3k": 77, "iq3xxs": 78, "q4km": 79}
NGRAM_SHA = "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e"
QUANT_NAME = {"q3k": "Q3_K", "iq3xxs": "IQ3_XXS", "q4km": "Q4_K_M"}
SRV = "/home/severus/lab/llama.cpp-qwen4/build/bin/llama-server"
FLAGS = ["-ngl 99", "-fa on", "-c 32768", "-np 1", "--jinja"]

fails = []
def ck(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)

# ---------------------------------------------------------------- load + guard
res = {}
for lbl in ("q3k", "iq3xxs", "q4km"):
    p = os.path.join(D, f"wl-ista-q3k-plan20261217-03-{lbl}.json")
    ck(os.path.exists(p), f"result file exists: {os.path.basename(p)}")
    res[lbl] = json.load(open(p))

print("[G0] load + shape")
for lbl, r in res.items():
    ck(len(r["boots"]) == 2, f"{lbl}: exactly 2 boots (got {len(r['boots'])})")
    for b in r["boots"]:
        ck(b.get("state") == "ok", f"{lbl} boot{b['boot']}: state ok")
        for t in ("summ_1k", "summ_8k", "code", "essay"):
            v = b["per_task"][t]
            ck(isinstance(v["decode_tok_s"], (int, float)) and v["decode_tok_s"] > 0,
               f"{lbl} boot{b['boot']} {t}: decode present")
            ck(isinstance(v.get("range"), list) and len(v["range"]) == 2,
               f"{lbl} boot{b['boot']} {t}: range present")
    # wl218c: boot-to-boot spread must be inside the no-drift bar
    for t in ("summ_1k", "summ_8k", "code", "essay"):
        a = r["boots"][0]["per_task"][t]["decode_tok_s"]
        b2 = r["boots"][1]["per_task"][t]["decode_tok_s"]
        sp = abs(a - b2) / min(a, b2) * 100
        ck(sp <= SPREAD_BAR, f"{lbl} {t}: boot spread {sp:.2f} pct <= {SPREAD_BAR}")
    ck(BUILD in r["engine"], f"{lbl}: engine build == {BUILD} ({r['engine']})")

print("[G1] file identity vs HF (proves what bytes we ran)")
for lbl in ("q3k", "iq3xxs"):
    f = FILE[lbl]
    same = f["sha"] == f["hf_main_sha"]
    print(f"  {lbl}: ours={f['sha'][:16]}.. hf_main={f['hf_main_sha'][:16]}.. identical={same}")
    if lbl == "q3k":
        ck(same, "q3k bytes == current HF main file (so the row may claim current main)")
    else:
        ck(not same, "iq3xxs bytes DIFFER from current HF main (same size, re-published) "
                     "-> row must be hash-pinned + carry the unmeasured-current-file caveat")

print("[G2] control row identity (wl229: never append across a moved base file)")
CTRL = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12"
cpath = os.path.join(DATA, "setups", CTRL + ".json")
ctrl = json.load(open(cpath))
ck(ctrl["variation"]["revision"] == FILE["q4km"]["local_snap"],
   f"control row revision == the snapshot we booted ({FILE['q4km']['local_snap'][:8]})")
ck(ctrl["engine"]["version"].count(BUILD) > 0, "control row engine build == 59b7165")
ck(ctrl["engine"]["flags"] == FLAGS, "control row flags == today's flags")
ck(ctrl["hardware"] == ["dgx-spark"], "control row hardware == dgx-spark")
old_ids = {m["id"] for m in ctrl["measurements"]}
ck(len(old_ids) == len(ctrl["measurements"]), "control row ids already unique")

print("[G3] no clobber of the two new rows")
NEW = {"q3k": "qwen4-35b-a3b-ista-gsq-rco-q3-k-llamacpp-spark",
       "iq3xxs": "qwen4-35b-a3b-ista-gsq-rco-iq3xxs-llamacpp-spark"}
for lbl, sid in NEW.items():
    ck(not os.path.exists(os.path.join(DATA, "setups", sid + ".json")), f"{sid} does not exist yet")
if fails:
    print(f"\nABORT: {len(fails)} guard(s) failed before any write"); sys.exit(1)

# ---------------------------------------------------------------- build rows
# ports taken from spark:~/lab/logs/recipes.log WL350 BOOT lines (17 Dec 13:35-13:47)
PORTS = {("q3k", 1): 8441, ("q3k", 2): 8442,
         ("iq3xxs", 1): 8443, ("iq3xxs", 2): 8444,
         ("q4km", 1): 8445, ("q4km", 2): 8446}

def served(lbl, port, path=None):
    return f'{SRV} -m {path or res[lbl]["model_path"]} {" ".join(FLAGS)} --port {port}'

def method(lbl, boot, task):
    # model_path is read out of the result JSON (ground truth), never retyped
    ck(res[lbl]["model_path"].endswith(FILE[lbl]["name"]),
       f"{lbl}: result model_path ends with the booked file name")
    b = [x for x in res[lbl]["boots"] if x["boot"] == boot][0]
    pt = b["per_task"][task]
    tag = {"summ_1k": "summarise filler, short prompt",
           "summ_8k": "summarise filler, long prompt",
           "code": "code task", "essay": "essay task"}[task]
    return (f"wl350_ista_q3k.sh on our DGX Spark (MSI EdgeXpert MS-C931, GB10, 128 GB unified), "
            f"boot {boot} of 2, llama.cpp side build {BUILD}. Served: {served(lbl, PORTS[(lbl,boot)])}. "
            f"Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, "
            f"fresh nonce per summarise prompt, temperature 0.6 seed 1, decode = median of the 3 runs of that "
            f"boot, range = min..max of those 3.; {tag} ({pt['prompt_tokens']}-token prompt)")

def meas(lbl, sidtag, per_task_key, metric):
    out = []
    for b in res[lbl]["boots"]:
        pt = b["per_task"][per_task_key]
        out.append({"__order": (b["boot"], _SEQ[metric]),
                    "metric": metric, "value": pt["decode_tok_s"], "unit": "tok/s",
                    "provenance": "box", "date": DATE, "stat": "median", "n": 3,
                    "concurrency": 1, "method": method(lbl, b["boot"], per_task_key),
                    "range": pt["range"]})
    return out

def ttft(lbl, sidtag):
    out = []
    for b in res[lbl]["boots"]:
        for key, note in (("summ_8k", "long prompt (4.7K tokens)"),
                          ("summ_1k", "short prompt (0.6K tokens)")):
            pt = b["per_task"][key]
            out.append({"__order": (b["boot"], _SEQ["ttft_ms"]),
                        "metric": "ttft_ms", "value": round(pt["ttft_s"] * 1000), "unit": "ms",
                        "provenance": "box", "date": DATE, "stat": "median", "n": 3,
                        "concurrency": 1,
                        "method": method(lbl, b["boot"], key) + f"; time-to-first-token, {note}"})
    return out

_SEQ = {"decode_per_stream": 0, "decode_code": 1, "decode_essay": 2, "ttft_ms": 3}

def finalize(rows, stag):
    """boot-major order (per boot: 2x decode_per_stream, code, essay, 2x ttft) and
    sequential house-style ids. The id scheme is what the duplicate-id guard exists
    to police, so prove uniqueness + count here or nothing else catches it."""
    rows = sorted(rows, key=lambda r: r["__order"])
    for i, r in enumerate(rows, 1):
        r.pop("__order")
        r["id"] = f"box-{DATE}-{stag}-{i:02d}"
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), f"{stag}: duplicate measurement ids {ids}"
    assert len(rows) == 12, f"{stag}: expected 12 measurements, got {len(rows)}"
    return rows

BASE_ENG_TMPL = {
    "id": "llama-cpp",
    "config": (f"side build {BUILD} (llama.cpp master 4 Dec, incl. PR #33626 qwen4 pre-tokenizer) "
               f"- frozen 12035 cannot load this arch; context pinned on purpose (a zero-flag boot "
               f"collapses GB10 unified memory, wl277); GSQ-RCO {{QUANT}} 2-shard pack "
               f"(main weights + Q8_0 n-gram table), no draft head"),
    "image": None, "requires_fork": False, "draft_model": None,
    "spec_decode": "none", "flags": FLAGS,
    "version": (f"version: side build {BUILD} (llama.cpp master 2026-12-04, incl. PR #33626 "
                f"qwen4 pre-tokenizer; frozen 12035 cannot load this arch)"),
}

def row(lbl, quant_detail, title, slug_note, extra_caveats):
    f = FILE[lbl]
    sid = NEW[lbl]
    port1, port2 = (8441, 8442) if lbl == "q3k" else (8443, 8444)
    return {
        "id": sid,
        "title": title,
        "slug_note": slug_note,
        "model": "qwen4-35b-a3b",
        "status": "measured",
        "sources": [
            {"url": "https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF", "kind": "model",
             "note": "ISTA DASLab GSQ-RCO quant pack (2-shard: main weights + the Q8_0 n-gram table)"},
            {"url": "https://huggingface.co/Qwen/Qwen4-35B-A3B", "kind": "model", "note": "base model card"},
        ],
        "variation": {
            "license": "Apache-2.0", "downloads": 5044120,
            "checkpoint": "ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF",
            "publisher": "ista-daslab", "quant": "gguf-q3",
            "quant_detail": quant_detail, "format": "gguf", "size_gb": f["total_gb"],
            "url": "https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF",
            "revision": f["local_snap"],
            "revision_note": (f"Booted file sha256 {f['sha']} ({f['shard1_gb']:.2f} GB shard 1 + "
                              f"{f['shard2_gb']:.2f} GB Q8_0 n-gram shard 2 = {f['total_gb']} GB mapped), "
                              f"hashed on the box 2026-12-17 (wl355). HF main ({FILE['q3k']['hf_main_sha'][:8]} "
                              f"repo sha 38e9fe26) claims lfs.sha256 {f['hf_main_sha']} for this path."),
        },
        "engine": dict(BASE_ENG_TMPL, config=BASE_ENG_TMPL["config"].replace("{QUANT}", QUANT_NAME[lbl])),
        "hardware": ["dgx-spark"],
        "requirements": {
            "memory_gb": 56, "disk_gb": f["total_gb"], "min_vram_gb": None,
            "notes": (f"Estimate 56 GB (pack x1.1 + KV headroom at -c 32768); measured on DGX Spark "
                      f"{DATE}: {lbl} boots left MemAvailable at a {LOW[lbl]} GiB low-water of 117 GiB at rest, "
                      f"128 GB unified, so the pack fits with room to spare."),
        },
        "run": {
            "repo": "https://huggingface.co/ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF",
            "command": served(lbl, port1).replace(f" --port {port1}", ""),
            "steps": [
                {"kind": "do", "text": ("Build llama.cpp master >= 4 Dec (needs PR #33626 qwen4 pre-tokenizer). "
                                        "Download BOTH shards and keep the -00001-of-00002.gguf name: llama.cpp "
                                        "derives shard 2 from the file name, so a symlink-resolved blob path fails "
                                        "with 'invalid split file name' (wl307v1).")},
                {"kind": "cmd", "text": f"hf download ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF {f['name']} --local-dir ."},
                {"kind": "cmd", "text": served(lbl, port1).replace(f"/home/severus/lab/wl350/{lbl}/{f['name']}", f["name"])},
            ],
        },
        "provenance_tier": "box",
        "schema_version": 2,
        "measurements": finalize(
            meas(lbl, f"wl350{lbl}", "summ_1k", "decode_per_stream")
            + meas(lbl, f"wl350{lbl}", "summ_8k", "decode_per_stream")
            + meas(lbl, f"wl350{lbl}", "code", "decode_code")
            + meas(lbl, f"wl350{lbl}", "essay", "decode_essay")
            + ttft(lbl, f"wl350{lbl}"), f"wl350{lbl}"),
        "caveats": extra_caveats,
        "updated": DATE,
    }

Q3K = row(
    "q3k",
    ("GSQ-RCO Q3_K: shard 1 = 16,614,736,160 B of ~3-bit main weights (imatrix-calibrated), shard 2 = "
     "21,760,487,616 B Q8_0 n-gram (PLE) table; 38.38 GB mapped in total. The pack also ships "
     "Q3_K_XL / Q3_K_XXS / IQ3_S / IQ2_S / Q2_K_XL / Q4_K_S variants."),
    "Qwen4-35B-A3B GSQ-RCO Q3_K on llama.cpp (ISTA DASLab, DGX Spark)",
    ("ISTA's mixed-precision 3-bit pack of Qwen4-35B-A3B, booted as written on our DGX Spark on 2026-12-17 "
     "(2 boots, n=3 runs each). Decodes 59.39 tok/s on a short prompt against 56.35 for the ggml-org Q4_K_M "
     "control on the SAME build and day - but it maps 38.38 GB, MORE RAM than the 32.90 GB 4-bit control, "
     "because the Q8_0 n-gram shard is carried inside the pack."),
    [
        f"Measured on our DGX Spark on {DATE} by wl350_ista_q3k.sh (rc=0, 2 boots on ports {8441}/{8442}, "
        f"boot-to-healthy 12 s / 13 s). Raw run: spark:~/lab/queue/results/wl-ista-q3k-plan20261217-03-q3k.json "
        f"(+ wl350-q3k-b1/b2.bench.json, 12 runs each); boot commands in spark:~/lab/logs/wl350-serve-8441/8442.log.",
        "BOOTED FILE IS CURRENT HF MAIN, PROVEN BY HASH: the loaded shard 1 sha256 == the lfs.sha256 HF reports "
        "for this path at repo sha 38e9fe26 (wl355, 17 Dec). So unlike its IQ3_XXS sibling this row describes "
        "the file a download gets today.",
        "NOT A HARDWARE RESULT: this row and qwen4-35b-a3b-ista-gsq-rco-iq3xxs-llamacpp-spark were measured "
        "against qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12 on one machine, one build, one harness, "
        "one afternoon. The +5.4 pct Q3_K vs Q4_K_M gap is a FILE (bits-per-weight) effect. A widely shared "
        "'$350 RTX 3060 beats a $6,950 DGX Spark' post compared a 3-bit file on a 3060 against our published "
        "4-bit Spark row - two variables at once; we did not test the 3060 and this row does not speak to it.",
        "RAM COST GOES UP, NOT DOWN: 38.38 GB mapped (16.61 + 21.76) against 32.90 GB for the 4-bit control, "
        "because GSQ-RCO ships the 20B n-gram (PLE) table as a Q8_0 shard inside the pack. Only ~16.6 GB is the "
        "3-bit backbone; the table is lookups, not per-token streaming, which is why the smaller main weights "
        "still win on bandwidth-bound GB10 decode.",
        "QUALITY UNPROVEN BY THIS RUN - no quality number is booked. The locked battle_v1.1 8-question set "
        "(prompts sha 5e672fa9, scorer sha 92287415, temp 0, thinking ON) scored 6.3333 here vs 6.3333 for the "
        "Q4_K_M control and 6.8889 for IQ3_XXS, but reading the rows kills the difference: A1-E1 and J1 = 1.0 on "
        "all three files; F1 (max_tokens 96) = 0.0 with EMPTY content on all three (a cap artifact); the entire "
        "gap is item S1 (max_tokens 320), where q3k and q4km spent all 320 tokens inside the thinking block and "
        "iq3xxs stopped at 282. Same family as the wl218 'a fast number is a thinking-cutoff artifact' rule.",
        "Boot-to-boot agreement (wl218c bar 5.55 pct): summ_1k 58.30 / 60.48 (3.74 pct), summ_8k 56.78 / 58.89 "
        "(3.72 pct), code 58.11 / 59.77 (2.86 pct), essay 57.93 / 59.65 (2.97 pct) - all inside the bar, so the "
        "two boots are averaged as n=2.",
    ])

IQ3 = row(
    "iq3xxs",
    ("GSQ-RCO IQ3_XXS: shard 1 = 15,537,914,144 B of ~3-bit main weights (imatrix-calibrated), shard 2 = "
     "21,760,487,616 B Q8_0 n-gram (PLE) table; 37.30 GB mapped in total."),
    "Qwen4-35B-A3B GSQ-RCO IQ3_XXS on llama.cpp (ISTA DASLab, DGX Spark)",
    ("The faster half of ISTA's 3-bit pack on our DGX Spark, 2026-12-17: 65.50 tok/s short-prompt decode, "
     "+16.2 pct over the ggml-org Q4_K_M control measured on the same build the same afternoon, and it maps "
     "37.30 GB - 4.4 GB MORE than that control, because the pack carries the Q8_0 n-gram table itself. "
     "CAUTION: we booted an older byte-for-byte file than current HF main (see caveats)."),
    [
        f"Measured on our DGX Spark on {DATE} by wl350_ista_q3k.sh (rc=0, 2 boots on ports {8443}/{8444}, "
        f"boot-to-healthy 23 s / 13 s). Raw run: spark:~/lab/queue/results/wl-ista-q3k-plan20261217-03-iq3xxs.json "
        f"(+ wl350-iq3xxs-b1/b2.bench.json, 12 runs each).",
        "BASE FILE MOVED - THIS ROW IS PINNED TO A HASH, NOT TO main: the shard 1 we booted is sha256 "
        "187f5736fdbb6e5a9446ac3b84f3f161a5c031fb29ebd0d413d62b7ed3d5457d (15,537,914,144 B) from local snapshot "
        "59927ab1. Current HF main (repo sha 38e9fe26, lastModified 2026-12-16T10:00Z) publishes the SAME PATH at "
        "the SAME SIZE but a different sha256 (6c9edd5ee7913f23bb57160408b0f9c7acf9d92354b84dcaba7bdbc0a0e5b033) - "
        "ISTA re-cut the file. So these numbers describe the bytes we hashed, and the current download is UNMEASURED. "
        "A re-boot of 6c9edd5e is queued as the follow-up; quote this row only as the old file.",
        "Same-file-size/different-bytes is exactly why the identity is proved by hashing the loaded file rather than "
        "by the repo revision string: the HF hub blob FILENAME in our cache (d7b5f698..) is not the content sha256 "
        "either, so a blob-name comparison would have produced a false verdict both ways (wl338 marker family).",
        "NOT A HARDWARE RESULT: +16.2 pct over qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12 on one machine, "
        "one build, one harness, one afternoon is a FILE effect (~3-bit main weights vs ~4.8-bit on a "
        "bandwidth-bound GB10). It does not support the shared '$350 RTX 3060 beats a $6,950 DGX Spark' claim, which "
        "changed the file AND the hardware at once; we never tested the 3060.",
        "QUALITY UNPROVEN BY THIS RUN - no quality number is booked. Its 6.8889 on the locked battle_v1.1 set is "
        "ONE truncation above the 6.3333 of both other files (item S1 at a 320-token cap; it stopped at 282 tokens "
        "while the others ran out of thinking budget), not a measured quality edge. See the Q3_K row's quality caveat.",
        "Boot-to-boot agreement (wl218c bar 5.55 pct): summ_1k 67.18 / 63.81 (5.28 pct), summ_8k 64.43 / 64.14 "
        "(0.45 pct), code 64.87 / 66.01 (1.76 pct), essay 66.39 / 65.98 (0.62 pct) - summ_1k is the loosest pair "
        "in this experiment and still inside the bar.",
    ])

# ------------------------------------------------------------- control append
stag = "wl350q4km"
ctrl_meas = finalize(
    meas("q4km", stag, "summ_1k", "decode_per_stream")
    + meas("q4km", stag, "summ_8k", "decode_per_stream")
    + meas("q4km", stag, "code", "decode_code")
    + meas("q4km", stag, "essay", "decode_essay")
    + ttft("q4km", stag), stag)
for m in ctrl_meas:
    m["method"] = m["method"].replace("wl350_ista_q3k.sh on our DGX Spark",
                                      "wl350_ista_q3k.sh Q4_K_M control leg on our DGX Spark")
new_ids = [m["id"] for m in ctrl_meas]
ck(len(new_ids) == len(set(new_ids)), "control append ids unique within the batch")
ck(not (set(new_ids) & old_ids), "control append ids do not collide with booked ones")

# 4-boot means + agreement, COMPUTED from the row's own booked numbers (never hand-typed)
TASKS = ("summ_1k", "summ_8k", "code", "essay")
def chunk(rows):
    """existing box rows come in boot groups of 6: 4 decode then 2 ttft"""
    dec = [r for r in rows if r["metric"].startswith("decode_")]
    ck(len(dec) % 4 == 0, "existing decode rows chunk into groups of 4")
    out = {}
    for i in range(0, len(dec), 4):
        g = dec[i:i+4]
        ck([x["metric"] for x in g] == ["decode_per_stream", "decode_per_stream", "decode_code", "decode_essay"],
           f"existing boot group {i//4} has the expected metric order")
        for t, x in zip(TASKS, g):
            out.setdefault(t, []).append(x["value"])
    return out
prev = chunk(ctrl["measurements"])
today = {t: [b["per_task"][t]["decode_tok_s"] for b in res["q4km"]["boots"]] for t in TASKS}
mean4, agree = {}, []
for t in TASKS:
    ck(len(prev[t]) == 2, f"control row has exactly 2 booked boots for {t}")
    ck(len(today[t]) == 2, f"today gives 2 boots for {t}")
    allv = prev[t] + today[t]
    mean4[t] = round(sum(allv) / len(allv), 2)
    p2 = sum(prev[t]) / 2
    n2 = sum(today[t]) / 2
    agree.append(abs(n2 - p2) / p2 * 100)
maxag = max(agree)
ck(maxag <= 5.55, f"today's control mean reproduces the 12-12 mean (worst {maxag:.2f} pct)")
ctrl_caveat = (
    f"REPLICATION (n=4 BOOTS, {DATE}): the same command was booted a third and fourth time on {DATE} by job "
    f"wl350 (ports 8445/8446, boot-to-healthy 40 s / 10 s, MemAvailable 84 -> 79/82 GiB) as the control leg of "
    f"the ISTA GSQ-RCO file comparison. Four-boot means now {mean4['summ_1k']} summ_1k / {mean4['summ_8k']} "
    f"summ_8k / {mean4['code']} code / {mean4['essay']} essay tok/s. Today's 2-boot mean sits within "
    f"{maxag:.2f} pct of the 2026-12-12 2-boot mean on every task (worst case), inside the 5.55 pct wl218c "
    f"no-draft bar, so the control stands and nothing previously booked on this row moves. "
    f"Raw: spark:~/lab/queue/results/wl-ista-q3k-plan20261217-03-q4km.json.")
print(f"  computed 4-boot means: {mean4} | worst agreement {maxag:.2f} pct")

# ----------------------------------------------------------------------- apply
print(f"\n[WRITE] APPLY={int(APPLY)}")
if not APPLY:
    print("  q3k    ->", Q3K["id"], len(Q3K["measurements"]), "measurements")
    print("  iq3xxs ->", IQ3["id"], len(IQ3["measurements"]), "measurements")
    print("  control append ->", CTRL, "+", len(ctrl_meas), "measurements", len(ctrl["measurements"]), "->", len(ctrl["measurements"]) + len(ctrl_meas))
    print("DRYRUN-only: control row ids collide?",
          bool({m["id"] for m in ctrl_meas} & old_ids))
    sys.exit(0)

for lbl, r in (("q3k", Q3K), ("iq3xxs", IQ3)):
    ids = [m["id"] for m in r["measurements"]]
    ck(len(ids) == len(set(ids)), f"{lbl}: measurement ids unique")
    ck(len(ids) == 12, f"{lbl}: 12 measurements (2 boots x 6)")
    if fails: print("ABORT pre-write guards"); sys.exit(1)
    out = os.path.join(DATA, "setups", r["id"] + ".json")
    json.dump(r, open(out, "w"), indent=2, ensure_ascii=False)
    open(out, "a").write("\n")
    print(f"  wrote {out}")

ck(all(m["id"] not in old_ids for m in ctrl_meas), "control append ids still free at write time")
ck(len(ctrl["measurements"]) == 12, "control row still has its 12 booked rows before append")
if fails: print("ABORT before control write"); sys.exit(1)
ctrl["measurements"] += ctrl_meas
ctrl["caveats"].append(ctrl_caveat)
ctrl["updated"] = DATE
out = cpath
json.dump(ctrl, open(out, "w"), indent=2, ensure_ascii=False)
open(out, "a").write("\n")
print(f"  appended to {out}: {len(ctrl['measurements'])} measurements, {len(ctrl['caveats'])} caveats")

# ------------------------------------------------------------------ post-verify
print("\n[POST] re-read from disk")
for sid in list(NEW.values()) + [CTRL]:
    d = json.load(open(os.path.join(DATA, "setups", sid + ".json")))
    ms = d["measurements"]
    box = [m for m in ms if m.get("provenance") == "box"]
    ck(all(m["metric"] in ("decode_per_stream", "decode_code", "decode_essay", "ttft_ms") for m in ms),
       f"{sid}: every metric in the METRICS enum")
    ck(all(m.get("date") for m in ms), f"{sid}: every measurement dated ({len(ms)} box rows)")
    ck(len(ms) == len({m['id'] for m in ms}), f"{sid}: ids unique on disk")
print("\nRESULT:", "CLEAN" if not fails else f"{len(fails)} FAILURES")
sys.exit(1 if fails else 0)
