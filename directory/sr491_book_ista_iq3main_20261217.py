#!/usr/bin/env python3
"""
wl356 booking (handoff gguf-ista-reboot-main-iq3xxs, 17 Dec 23:5x):
APPEND the 2 boots of the CURRENT-MAIN IQ3_XXS file (sha256 6c9edd5e...) to the
EXISTING row qwen4-35b-a3b-ista-gsq-rco-iq3xxs-llamacpp-spark -> row becomes
2 files x n=2 boots. Mark the BASE FILE MOVED caveat SUPERSEDED-in-place,
refresh slug_note + revision_note + quality caveat, recompute +pct vs the
booked control (n=4 mean, computed here, never hand-typed).

Source of numbers: spark:~/lab/queue/results/wl-ista-iq3-main-20261217.json
(local copy: ~/.hermes/state/sr491/evidence/ista1217b/, sha256 89b5f5a7...).
APPLY=0 default; APPLY=1 writes. Env overrides for sandbox negative tests:
  ROW=<path>   row file to edit      RES=<path>  result json to read
"""
import json, os, sys, statistics

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
APPLY = os.environ.get("APPLY", "0") == "1"
SPREAD_BAR = 5.55                     # wl218c no-draft bar
BUILD = "59b7165"
DATE = "2026-12-17"
ROWF = os.environ.get("ROW", os.path.join(DATA, "setups",
        "qwen4-35b-a3b-ista-gsq-rco-iq3xxs-llamacpp-spark.json"))
RESF = os.environ.get("RES", os.path.expanduser(
        "~/.hermes/state/sr491/evidence/ista1217b/wl-ista-iq3-main-20261217.json"))
CTRLF = os.path.join(DATA, "setups",
        "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12.json")

SHA_MAIN = "6c9edd5ee7913f23bb57160408b0f9c7acf9d92354b84dcaba7bdbc0a0e5b033"
SHA_OLD  = "187f5736fdbb6e5a9446ac3b84f3f161a5c031fb29ebd0d413d62b7ed3d5457d"
SHA_NGRAM = "537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e"
SNAP_MAIN = "38e9fe264223145a2c0b52e77d569da0a1161e9f"
SRV = "/home/severus/lab/llama.cpp-qwen4/build/bin/llama-server"
MP = "/home/severus/lab/wl356/iq3main/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf"
PORTS = {1: 8451, 2: 8452}
ID_PREFIX = "box-2026-12-17-wl356iq3main-"

fails = []
def ck(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)

# ------------------------------------------------------------------ guards
print("[G0] inputs exist")
for p in (ROWF, RESF, CTRLF):
    ck(os.path.exists(p), f"exists: {p}")
if fails:
    print("ABORT inputs"); sys.exit(1)
row = json.load(open(ROWF))
res = json.load(open(RESF))

print("[G1] result shape + file identity")
ck(res.get("status") == "ok", f"status ok (got {res.get('status')})")
ck(len(res["boots"]) == 2 and all(b.get("state") == "ok" for b in res["boots"]),
   "exactly 2 boots, both state ok")
ck(res.get("booted_file_sha256") == SHA_MAIN,
   "booted_file_sha256 == current main 6c9edd5e...")
ck(res.get("shard2_ngram_sha256") == SHA_NGRAM, "shard2 ngram hash unchanged 537fac73...")
ck(BUILD in res.get("engine", ""), f"engine build {BUILD}")
ck(res.get("control_ref", "").find("56.19") >= 0, "result names control mean 56.19")
for b in res["boots"]:
    ck(b.get("empty_tail_rows") == 0, f"boot{b['boot']}: 0 empty-tail rows")

print("[G2] boot-to-boot spread (wl218c)")
for t in ("summ_1k", "summ_8k", "code", "essay"):
    a, b2 = (res["boots"][i]["per_task"][t]["decode_tok_s"] for i in (0, 1))
    sp = abs(a - b2) / min(a, b2) * 100
    ck(sp <= SPREAD_BAR, f"{t}: {a}/{b2} spread {sp:.2f} pct <= {SPREAD_BAR}")

print("[G3] n2 means reproduce the boot values")
for t in ("summ_1k", "summ_8k", "code", "essay"):
    mine = statistics.mean(res["boots"][i]["per_task"][t]["decode_tok_s"] for i in (0, 1))
    booked = res["n2"][t]["decode_tok_s_n2_mean"]
    ck(abs(mine - booked) <= 0.01, f"{t}: computed {mine:.4f} == json n2 {booked}")

print("[G4] control row identity (wl229) + mean computed, not hand-typed")
ctrl = json.load(open(CTRLF))
ck(ctrl["engine"]["config"].find(BUILD) >= 0, "control same engine build 59b7165")
ck(ctrl["engine"]["flags"] == row["engine"]["flags"], "control flags identical")
ck(ctrl["hardware"] == row["hardware"], "control hardware identical")
def short_vals(doc, want_ids=None):
    out = []
    for m in doc["measurements"]:
        if m["metric"] != "decode_per_stream" or m.get("concurrency") != 1:
            continue
        if "short prompt" in m["method"]:
            out.append((m["id"], m["value"]))
    return out
cs = short_vals(ctrl)
ck(len(cs) == 4, f"control has 4 decode_per_stream SHORT rows (got {len(cs)})")
vals = [v for _, v in cs]
mean_n4 = statistics.mean(vals)
ck(abs(mean_n4 - 56.1875) <= 0.001, f"control short mean {mean_n4:.4f} == 56.19 booked")
same_day_ids = {i for i, v in cs if True}
same_day = statistics.mean([m["value"] for m in ctrl["measurements"]
    if m["metric"] == "decode_per_stream" and m.get("concurrency") == 1
    and "short prompt" in m["method"] and m["date"] == "2026-12-17"])
new_mean = res["n2"]["summ_1k"]["decode_tok_s_n2_mean"]
old_pair = [m["value"] for m in row["measurements"]
            if m["metric"] == "decode_per_stream" and m.get("concurrency") == 1
            and "short prompt" in m["method"]]
ck(len(old_pair) == 2, f"row has its 2 old-cut short rows to average (got {len(old_pair)})")
old_mean = statistics.mean(old_pair)
pct_new = (new_mean / mean_n4 - 1) * 100
pct_old_sameday = (old_mean / same_day - 1) * 100
print(f"       computed: new {new_mean:.2f} vs n=4 ctrl {mean_n4:.4f} = +{pct_new:.1f} pct; "
      f"old {old_mean:.2f} vs same-day {same_day:.2f} = +{pct_old_sameday:.1f} pct")
ck(abs(pct_new - 22.2) <= 0.15, "+pct matches handoff (+22.2)")
ck(abs(pct_old_sameday - 16.2) <= 0.1, "old +16.2 lineage reproduces")

print("[G5] no clobber / idempotence")
ck(not any(m["id"].startswith(ID_PREFIX) for m in row["measurements"]),
   "row does not already carry wl356 ids")
ck(len(row["measurements"]) == 12, f"row currently has 12 measurements (got {len(row['measurements'])})")
ck(row["variation"]["revision_note"].find(SHA_OLD) >= 0, "old revision_note pins 187f5736")
ck(any(m.startswith("box-2026-12-17-wl350iq3xxs-12") for m, _ in [(x["id"], 0) for x in row["measurements"]]),
   "last existing id is ...-12")
if fails:
    print("ABORT guards failed - nothing written"); sys.exit(1)

# ------------------------------------------------------------------ build
def method_base(i):
    return (f"wl356_ista_iq3main.sh on our DGX Spark (MSI EdgeXpert MS-C931, GB10, "
            f"128 GB unified), boot {i} of 2, llama.cpp side build {BUILD}. Served: "
            f"{SRV} -m {MP} -ngl 99 -fa on -c 32768 -np 1 --jinja --port {PORTS[i]}. "
            "Bench = openai_bench.py streaming /v1/chat/completions, single stream, "
            "one warm-up discarded, fresh nonce per summarise prompt, temperature 0.6 "
            "seed 1, decode = median of the 3 runs of that boot, range = min..max of those 3.")

def add_from(pt):  # placeholder removed; rows built in the loop below
    pass

new_ms = []
seq = 13
for i in (1, 2):
    pt = res["boots"][i-1]["per_task"]
    t1, t8 = pt["summ_1k"], pt["summ_8k"]
    def add(metric, v, unit, n, rng, suffix):
        global seq
        d = {"metric": metric, "value": v, "unit": unit, "provenance": "box",
             "date": DATE, "stat": "median", "n": n, "concurrency": 1,
             "method": method_base(i) + suffix,
             "id": f"{ID_PREFIX}{seq:02d}"}
        if rng: d["range"] = rng
        new_ms.append(d); seq += 1
    add("decode_per_stream", round(t1["decode_tok_s"], 2), "tok/s", 3, t1["range"],
        f"; summarise filler, short prompt ({t1['prompt_tokens']}-token prompt)")
    add("decode_per_stream", round(t8["decode_tok_s"], 2), "tok/s", 3, t8["range"],
        f"; summarise filler, long prompt ({t8['prompt_tokens']}-token prompt)")
    add("decode_code", round(pt["code"]["decode_tok_s"], 2), "tok/s", 3, pt["code"]["range"],
        f"; code task ({pt['code']['prompt_tokens']}-token prompt)")
    add("decode_essay", round(pt["essay"]["decode_tok_s"], 2), "tok/s", 3, pt["essay"]["range"],
        f"; essay task ({pt['essay']['prompt_tokens']}-token prompt)")
    add("ttft_ms", round(t8["ttft_s"] * 1000), "ms", 3, None,
        f"; summarise filler, long prompt ({t8['prompt_tokens']}-token prompt); "
        "time-to-first-token, long prompt (4.7K tokens)")
    add("ttft_ms", round(t1["ttft_s"] * 1000), "ms", 3, None,
        f"; summarise filler, short prompt ({t1['prompt_tokens']}-token prompt); "
        "time-to-first-token, short prompt (0.6K tokens)")
ck(len(new_ms) == 12 and [m["id"] for m in new_ms][0].endswith("13"), "12 new measurement rows built")
ck(all(m["value"] > 0 for m in new_ms), "all new values positive")
ids = [m["id"] for m in row["measurements"]]
ck(not set(ids) & {m["id"] for m in new_ms}, "new ids unique vs existing")

# text updates
row["measurements"].extend(new_ms)
row["slug_note"] = (
    "The faster half of ISTA's 3-bit pack on our DGX Spark: 68.64 tok/s short-prompt "
    "decode (n=2) on the file current HF main serves TODAY (booted bytes sha256 "
    "6c9edd5e, local snapshot 38e9fe26), +22.2 pct over the ggml-org Q4_K_M control "
    "(same build 59b7165, same flags, booked n=4 short-prompt mean 56.19, not "
    "re-booted). The 17 Dec boot of the PREVIOUS re-cut (sha256 187f5736, same path "
    "and size) measured 65.50 (+16.2 pct over the same-day control pair 56.35) - kept "
    "as measurements 01-12. The row is 2 files x n=2 boots. It maps 37.30 GB - "
    "4.4 GB MORE than that control, because the pack carries the Q8_0 n-gram table "
    "itself.")
row["variation"]["revision_note"] += (
    f" UPDATE 2026-12-17 (wl356): measurements -13..-24 booted CURRENT MAIN bytes - "
    f"sha256 {SHA_MAIN} from local snapshot {SNAP_MAIN} (same 15,537,914,144 B shard 1, "
    f"same shard 2 {SHA_NGRAM[:16]}); the row now covers both files, labelled per boot.")
for j, c in enumerate(row["caveats"]):
    if c.startswith("BASE FILE MOVED"):
        row["caveats"][j] = c + (" RESOLVED 2026-12-17 23:5x: the re-boot of 6c9edd5e "
            "finished 22:14 (wl356, rc=0) and is booked as measurements 13-24; the current "
            "download IS measured. Quote -13..-24 for 'the file people download today'.")
    if c.startswith("QUALITY UNPROVEN"):
        row["caveats"][j] = c + (" UPDATE 2026-12-17 (wl356): the current-main file scored "
            "the SAME 6.8889 (battle_v1.1, prompts sha 5e672fa9 identical) - same single S1 "
            "thinking cutoff, mean decode 65.64; quality between the two files is "
            "indistinguishable on this set and still NOT booked as an edge.")
row["caveats"].append(
    "2026-12-17 22:10-22:14 wl356_ista_iq3main.sh (rc=0): 2 boots on ports 8451/8452 of "
    f"the current-HF-main bytes (sha256 {SHA_MAIN[:16]}..., local snapshot 38e9fe26; shard 2 "
    "n-gram 537fac73 unchanged from the old cut). summ_1k 68.83/68.46 -> n=2 mean 68.64; "
    "summ_8k 67.06; code 67.91; essay 67.75; TTFT 380 ms short / ~2025 ms long; "
    "MemAvailable 80.3 GiB at both boot starts. +22.2 pct vs the booked control "
    "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12 (n=4 short mean 56.19). Raw: "
    "spark:~/lab/queue/results/wl-ista-iq3-main-20261217.json (booted_file_sha256 inside), "
    "quiz spark:~/lab/wl356/quiz-iq3main/results/.")
row["caveats"].append(
    "wl356 boot-to-boot agreement (wl218c bar 5.55 pct): summ_1k 0.54 pct, summ_8k 0.37 pct, "
    "code 2.31 pct, essay 2.68 pct; 0 empty-tail rows. Old-cut pair (+16.2 pct vs the "
    "same-day control pair 56.35) stays verbatim as -01..-12 for audit; the headline pct "
    "uses the n=4 control mean, so the two pct lines differ by design.")
row["updated"] = DATE

if fails:
    print("ABORT post-build guards failed - nothing written"); sys.exit(1)

print(f"APPLY={int(APPLY)}: row would carry {len(row['measurements'])} measurements")
if APPLY:
    json.dump(row, open(ROWF, "w"), indent=2, ensure_ascii=False)
    print("WROTE", ROWF)
else:
    print("dry run, nothing written")
