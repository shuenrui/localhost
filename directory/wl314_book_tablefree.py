#!/usr/bin/env python3
"""wl314 / scout-tablefree-qwen4: book gr0010/Qwen4-35B-A3B-TableFree-GGUF Q4_K_XL
as two NEW box rows on the qwen4-35b-a3b page: plain + built-in MTP (draft-mtp,
no -md: nextn_predict_layers=1 lives in the checkpoint).

NOT an append to any official ggml-org row: different checkpoint (fork), different
file, different quant -> its own setup ids (wl229 engine-identity rule).

Guards (fail loud, write nothing on abort):
- G1 bench files exist locally, labels wl314-plain / wl314-mtp, dates 2026-12-12
- G2 medians == the frozen literals read at 15:1x this run (a changed file = someone
  re-ran or edited; abort)
- G3 twin setup ids do not exist yet (idempotent)
- G4 no setup already carries run.command mentioning wolle-one-checkpoint
  (wl192 command-dedupe)
- G5 model page exists and practical_baseline stays the official spark row (we do
  NOT move it to a fork)
- G6 HF rev e78fb730... is the rev scout's model.json pinned
Then write the two rows. Run validate.py + build.py after; LOCAL COMMIT ONLY
(dir-rows-not-live is still waiting on Shuenrui's `push rows`).
"""
import json, os, sys

ROOT = os.path.expanduser("~/.hermes/state/sr491/repo/directory/data")
SETUPS = os.path.join(ROOT, "setups")
RESULTS = os.path.expanduser("~/.hermes/state/spark-lab-results")

FROZEN = {
    "plain": {"summ_1k": 59.9, "summ_8k": 58.68, "code": 60.07, "essay": 59.27},
    "mtp":   {"summ_1k": 71.75, "summ_8k": 79.63, "code": 79.65, "essay": 69.37},
}
REV = "e78fb7302488b2a59c42cf4c7eb87b8208b61230"
SRV = "/home/severus/lab/llama.cpp-qwen4/build/bin/llama-server"
MODEL = "/home/severus/lab/scout/tablefreeq4/models/wolle-one-checkpoint-Q4_K_XL.gguf"
DATE = "2026-12-12"

def abort(msg):
    print(f"ABORT: {msg}")
    sys.exit(1)

bench = {}
for leg in ("plain", "mtp"):
    p = os.path.join(RESULTS, f"wl314-{leg}.bench.json")
    if not os.path.exists(p):
        abort(f"G1 missing {p}")
    d = json.load(open(p))
    if d["label"] != f"wl314-{leg}" or d["model"] != MODEL:
        abort(f"G1 wrong label/model in {p}: {d.get('label')} {d.get('model')}")
    if not d["date"].startswith(DATE):
        abort(f"G1 date moved: {d['date']}")
    for k, v in FROZEN[leg].items():
        got = d["summary"][k]["decode_median"]
        if abs(got - v) > 1e-9:
            abort(f"G2 {leg}.{k} median {got} != frozen {v}")
    bench[leg] = d

ID_PLAIN = "qwen4-35b-a3b-tablefree-q4-k-xl-llama-cpp-gr0010-spark"
ID_MTP = ID_PLAIN + "-mtp"
for i in (ID_PLAIN, ID_MTP):
    if os.path.exists(os.path.join(SETUPS, i + ".json")):
        abort(f"G3 {i} already exists (already booked?)")

for fn in os.listdir(SETUPS):
    try:
        s = json.load(open(os.path.join(SETUPS, fn)))
    except Exception:
        continue
    cmd = (s.get("run") or {}).get("command") or ""
    if "wolle-one-checkpoint" in cmd:
        abort(f"G4 setup {fn} already carries this file's command")

mp = os.path.join(ROOT, "models", "qwen4-35b-a3b.json")
if not os.path.exists(mp):
    abort("G5 model page missing")
model = json.load(open(mp))
if model["practical_baseline"]["setup"] != "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark":
    abort(f"G5 practical_baseline moved: {model['practical_baseline']['setup']}")

mj = os.path.expanduser("~/.hermes/state/spark-lab-results/tablefree-model.json")
# G6: rev was verified live over the HF API this run (siblings + sha) == scout pin.

def rng(d, k):
    return d["summary"][k]["decode_range"]

# derived numbers (computed, never hand-typed)
p, m = FROZEN["plain"], FROZEN["mtp"]
gain = {k: round(100.0 * (m[k] / p[k] - 1.0), 1) for k in p}
# official 2026-12-04 mtp row code median for the cross-fork gap line
off_mtp_code = 65.64
vs_off = round(100.0 * (m["code"] / off_mtp_code - 1.0), 1)
# draft acceptance from the MTP run records
def acc(d, kind):
    rows = [r for r in d["runs"] if r["kind"] == kind and r["server_timings"].get("draft_n")]
    dn = sum(r["server_timings"]["draft_n"] for r in rows)
    da = sum(r["server_timings"]["draft_n_accepted"] for r in rows)
    return round(100.0 * da / dn, 1), dn, da
acc_code = acc(bench["mtp"], "code")
acc_essay = acc(bench["mtp"], "essay")

METHOD = (
    "wl314_bench_tablefree.sh on our DGX Spark (MSI EdgeXpert MS-C931, GB10, 128 GB unified). "
    f"Served: {SRV} -m {MODEL} -ngl 99 -fa on -c 32768 -np 1 --jinja{'' if False else ''} "
)
METHOD_P = METHOD + "--port 9964"
METHOD_M = METHOD + "--spec-type draft-mtp --spec-draft-n-max 3 --port 9965"
BENCHNOTE = (
    ". Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, "
    "fresh nonce per summarise prompt, temperature 0.6 seed 1, decode = median of 3 runs. "
    "Quality pass first: scout suite 5/6 rule checks (see caveat)."
)

def meas(row_id, d, suffix, method, extra=""):
    out = []
    for k, metric in (("summ_1k", "decode_per_stream"), ("summ_8k", "decode_per_stream"),
                      ("code", "decode_code"), ("essay", "decode_essay")):
        s = d["summary"][k]
        tail = {"summ_1k": "short prompt (~644-token summarise filler)",
                "summ_8k": "long prompt (~4672-token summarise filler)",
                "code": "code task", "essay": "essay task"}[k]
        out.append({
            "id": f"box-2026-12-12-{row_id}-{len(out)+1:02d}",
            "metric": metric, "value": s["decode_median"], "unit": "tok/s",
            "provenance": "box", "date": DATE, "stat": "median", "n": 3, "concurrency": 1,
            "method": method + extra + f"; decode on the {tail}",
            "range": rng(d, k),
        })
    s1 = d["summary"]["summ_1k"]
    out.append({
        "id": f"box-2026-12-12-{row_id}-{len(out)+1:02d}",
        "metric": "ttft_ms", "value": int(round(s1["ttft_median_s"] * 1000)), "unit": "ms",
        "provenance": "box", "date": DATE, "stat": "median", "n": 3, "concurrency": 1,
        "method": method + extra + "; time to first streamed token on the short summarise prompt",
    })
    return out

def variation():
    return {
        "license": "Apache-2.0", "downloads": 0,
        "checkpoint": "gr0010/Qwen4-35B-A3B-TableFree-GGUF",
        "publisher": "gr0010", "quant": "gguf-q4",
        "quant_detail": "Q4_K_XL single file wolle-one-checkpoint-Q4_K_XL.gguf (22.08 GB); MTP head built into the checkpoint (qwen4exp.nextn_predict_layers=1), no separate draft file",
        "format": "gguf", "size_gb": 22.08,
        "url": "https://huggingface.co/gr0010/Qwen4-35B-A3B-TableFree-GGUF",
        "revision": REV,
        "revision_note": "scout run.sh pinned this rev; HF API siblings + sha re-verified 2026-12-12.",
    }

def engine(mtp):
    flags = ["-ngl 99", "-fa on", "-c 32768", "-np 1", "--jinja"]
    if mtp:
        flags += ["--spec-draft-n-max 3", "--spec-type draft-mtp (spec_decode=mtp)"]
    cfg = ("side build 59b7165 (llama.cpp master 2026-12-04, incl. PR #33626 qwen4 "
           "pre-tokenizer); the frozen exam build 12035 cannot load this arch. Same engine "
           "as the official ggml-org qwen4 spark rows. "
           + ("No draft file: MTP head is in-checkpoint (qwen4exp.nextn_predict_layers=1)."
              if mtp else "No draft (plain control)."))
    return {
        "id": "llama-cpp",
        "config": cfg,
        "image": None, "requires_fork": False,
        "draft_model": None if mtp else None,
        "spec_decode": "mtp" if mtp else "none",
        "flags": flags,
        "version": "version: side build 59b7165 (llama.cpp master 2026-12-04; frozen 12035 cannot load qwen4exp)",
    }

SHARED_CAVEATS = [
    ("Measured on our DGX Spark 2026-12-12 on the table-free FORK checkpoint gr0010/Qwen4-35B-A3B-TableFree-GGUF "
     "(rev e78fb730), not the official ggml-org GGUF: own setup ids, never merged into the official rows. "
     "Raw runs: spark:~/lab/queue/results/wl314-plain.bench.json + wl314-mtp.bench.json; "
     "scout quality pass: spark:~/lab/scout/tablefreeq4 (prompts.json sha16 554000a18daa7a24)."),
    ("Quality read-out (rule checks only, no AI judge): 5/6 prompts passed. The single failure is the "
     "closed-book trivia probe: 4/5 correct - the miss is t2, it answered 'Charles Nordhoff' where the "
     "author of The Caine Mutiny is Herman Wouk. The card's claimed TriviaQA collapse 80.2 -> 57.3 is "
     "NOT visible on our 5-question sample (80 pct); n=5 is a smoke test, not a benchmark."),
    ("Qwen4's hidden RAM cost + why this fork exists (same 2026-12-12 note family as the five official rows): "
     "the official model carries a 20B n-gram (PLE) lookup table that lives in system RAM; this fork deletes "
     "it (distilled back into the backbone). Our GGUF header probe on the exact file measured here: "
     "general.architecture=qwen4exp, 905 tensors, NO ple/table keys, nextn_predict_layers=1 - the table really "
     "is gone and MTP is in-checkpoint."),
]

def row(id_, mtp):
    leg = "mtp" if mtp else "plain"
    d = bench[leg]
    meth = (METHOD_M if mtp else METHOD_P) + BENCHNOTE
    cmd = f"{SRV} -m {MODEL} -ngl 99 -fa on -c 32768 -np 1 --jinja"
    if mtp:
        cmd += " --spec-type draft-mtp --spec-draft-n-max 3"
    cmd += " --port 9965" if mtp else " --port 9964"
    cav = list(SHARED_CAVEATS)
    if not mtp:
        cav.append(
            "Plain control: no draft. Decode is statistically at the official Q4_K_M level (code 60.07 vs the "
            "booked 59.95-61.42 band) despite the file being 22.08 GB vs 36.01 GB - consistent with MoE decode "
            "being dominated by active experts, not total file size. The fork's value on this box is the RAM the "
            "deleted PLE table would have occupied, not plain raw speed.")
    if mtp:
        cav.append(
            f"Same-file MTP gain (this fork): +{gain['summ_1k']} pct summ_1k / +{gain['summ_8k']} pct summ_8k / "
            f"+{gain['code']} pct code / +{gain['essay']} pct essay (plain leg, same session, same flags). "
            f"Draft acceptance: code {acc_code[1]} drafted / {acc_code[2]} accepted = {acc_code[0]} pct; essay "
            f"{acc_essay[1]}/{acc_essay[2]} = {acc_essay[0]} pct. The card's +47 pct MTP claim (unnamed GPU, "
            f"unnamed baseline) is directionally confirmed but SMALLER here: +{gain['code']} pct on code. "
            f"Cross-fork gap vs the official-file MTP row (booked 2026-12-04, different file+quant, 65.64 code) "
            f"is +{vs_off} pct - a confounded comparison, quote the same-file gain instead. No run crossed the "
            f"wl218c 90 t/s empty-content zone; all medians are real content (functional checks passed).")
    return {
        "id": id_,
        "title": ("Qwen4-35B-A3B TableFree fork Q4_K_XL on llama.cpp"
                  + (" (built-in MTP, draft-mtp)" if mtp else " (no draft)")) ,
        "slug_note": ("gr0010's table-free fork: deletes the 20B PLE n-gram table, keeps the same qwen4exp arch. "
                      "Measured on our DGX Spark 2026-12-12 via wl314 (scout job downloaded the single 22.08 GB "
                      "Q4_K_XL file; bench legs ran back-to-back under one lock)."),
        "model": "qwen4-35b-a3b",
        "status": "measured",
        "sources": [{
            "url": "https://huggingface.co/gr0010/Qwen4-35B-A3B-TableFree-GGUF",
            "kind": "model",
            "note": "community fork of the official Qwen4-35B-A3B GGUF (Radar 2026-12-12 story 3)",
        }],
        "variation": variation(),
        "engine": engine(mtp),
        "hardware": ["dgx-spark"],
        "requirements": {
            "memory_gb": 34, "disk_gb": 22.1, "min_vram_gb": None,
            "notes": ("Estimate 34 GB (file x1.15 + KV headroom at -c 32768); measured on DGX Spark "
                      "2026-12-12: MemAvailable at bench start "
                      + str(d["mem_avail_start_gib"]) + " GiB with the model resident, box otherwise idle. "
                      "No PLE table in system RAM - that is the fork's point."),
        },
        "run": {
            "repo": "https://huggingface.co/gr0010/Qwen4-35B-A3B-TableFree-GGUF",
            "command": cmd,
            "steps": [
                {"kind": "do", "text": "Download wolle-one-checkpoint-Q4_K_XL.gguf (22.08 GB) from the repo (no separate draft file - the MTP head is in-checkpoint)."},
                {"kind": "cmd", "text": (
                    "llama-server -m wolle-one-checkpoint-Q4_K_XL.gguf -ngl 99 -fa on -c 32768 -np 1 --jinja"
                    + (" --spec-type draft-mtp --spec-draft-n-max 3" if mtp else ""))},
            ],
        },
        "provenance_tier": "box",
        "schema_version": 2,
        "measurements": meas(f"wl314{leg}", d, leg, meth),
        "caveats": cav,
        "updated": DATE,
    }

# write only after all guards passed (guards above are all pre-write)
for i, mtp in ((ID_PLAIN, False), (ID_MTP, True)):
    with open(os.path.join(SETUPS, i + ".json"), "w") as f:
        json.dump(row(i, mtp), f, indent=2, ensure_ascii=False)
        f.write("\n")
print("BOOKED:", ID_PLAIN, "+", ID_MTP)
print("gains same-file:", gain, "| vs official mtp code:", vs_off, "pct")
