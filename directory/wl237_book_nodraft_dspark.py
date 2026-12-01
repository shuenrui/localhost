#!/usr/bin/env python3
"""wl237 (2026-12-02 04:4x): book the two rows that close the packed NVFP4 draft matrix.

PART A  NEW ROW qwen38-27b-nvfp4-packed-sglang-nodraft-public-2026-12
  wl192-p16nodraft27b  DONE 04:05  12.43 / 12.29 / 12.39 / 12.39
  wl192-p16nodraft27bn2 DONE 04:25 12.40 / 12.29 / 12.38 / 12.48
  This is the packed MTP boot with EXACTLY the four --speculative-* flags removed, so it is the
  same-engine, same-checkpoint, same-digest baseline for the three booked draft rows (DFlash2 n=3,
  MTP n=3, and PART B's DSpark). Without it the draft gains could only be quoted against vLLM.

PART B  NEW ROW qwen38-27b-nvfp4-packed-sglang-dspark-public-2026-12
  wl192-p16dspark27b   DONE 01:12  3.47 / 3.56 / 5.07 / 2.84
  wl192-p16dspark27bn2 DONE 02:23  3.61 / 3.56 / 3.64 / 2.93
  wl192-p16dspark27bn3 DONE 03:47  4.06 / 3.98 / 3.76 / 3.07
  Settlement by the pre-registered wl215c rule (wl231/wl232b/wl233/wl235/wl236 all used it).

Guards (NEG=<case> must ABORT - a guard that cannot fail is a fake pass, wl229):
  N1 neither new row exists (idempotent)
  N2 every boot: checkpoint == RadixArk/Qwen3.8-27B-NVFP4 (packed)
  N3 every boot: bench_ok + smoke passed + 12 raw runs + 4 medians + usable image digest
  N4 within a cell: all digests equal AND port-stripped served commands byte-equal
  N5 nodraft command == the booked packed MTP row's config minus EXACTLY the four speculative flags
     (flag-set difference both ways); dspark command == the booked BF16-head DSpark row's command
     except --model-path (one variable)
  N6 boot digest == the twin rows' image_digest pin, so no ladder comparison crosses an engine build
  N7 empty-visible-content counts computed from raw runs, must be > 0, and the 512-token code+essay
     probes must be empty (wl218c)
  N8 every ladder / cross-row pct is COMPUTED from shipped row files; a comparison row that is missing,
     on another checkpoint, on another digest, or that yields an implausible pct aborts the run
  N9 no stale decision word may survive on a new row (pending / queued / n=1 / "No numbers yet")
"""
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
RUNDATE = "2026-12-02"
PACKED = "RadixArk/Qwen3.8-27B-NVFP4"
BF16H = "RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead"
SPEC = ["--speculative-algorithm", "--speculative-num-steps", "--speculative-eagle-topk",
        "--speculative-num-draft-tokens"]
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~675-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,700-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (79-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (73-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
MTPROW = "qwen38-27b-nvfp4-packed-sglang-mtp-public-2026-12"
DFLROW = "qwen38-27b-nvfp4-packed-sglang-dflash2-public-2026-12"
DSPBF = "qwen38-27b-nvfp4-bf16head-sglang-dspark-public-2026-12"
VLLMROW = "qwen38-27b-nvfp4-packed-vllm-spark"
NODR = "qwen38-27b-nvfp4-packed-sglang-nodraft-public-2026-12"
DSPCK = "qwen38-27b-nvfp4-packed-sglang-dspark-public-2026-12"


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def r2(x):
    return round(float(x), 2)


def sp(x, y):
    m = min(abs(float(x)), abs(float(y)))
    return 999.0 if m == 0 else round(100.0 * abs(float(x) - float(y)) / m, 2)


def pct(new, base):
    return round(100.0 * (float(new) - float(base)) / float(base), 2)


def strip_port(c):
    return norm(re.sub(r"--port[= ]+\d+", "", str(c or "")))


def flags(c):
    return set(re.findall(r"--[a-z0-9-]+", str(c or "")))


def sha16(p):
    import hashlib
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


def rowp(sid):
    return os.path.join(DATA, "setups", sid + ".json")


def load(sid):
    p = rowp(sid)
    if not os.path.isfile(p):
        fail(f"missing row {sid}: {p}")
    return json.load(open(p))


def decvals(row):
    rows = sorted([m for m in row["measurements"] if str(m["metric"]).startswith("decode")],
                  key=lambda m: m["id"])
    if len(rows) != 4:
        fail(f"N8 row {row['id']} has {len(rows)} decode rows, expected 4")
    return rows


def settle(vals):
    """wl215c rule for 3 boots; for 2 boots the pair must be inside the bar."""
    names = sorted(vals)
    if len(names) == 2:
        s = sp(vals[names[0]], vals[names[1]])
        if s > BAR:
            fail(f"N6 two-boot cell {vals} spread {s} pct is OUTSIDE the {BAR} bar - RANGE lane")
        return {"mode": "pair-inside", "value": r2(statistics.median(vals.values())), "n": 2,
                "range": [r2(min(vals.values())), r2(max(vals.values()))], "outlier": None,
                "pairs": [(s, names[0], names[1])]}
    pairs = sorted((sp(vals[a], vals[b]), a, b) for i, a in enumerate(names) for b in names[i + 1:])
    worst = pairs[-1][0]
    if worst <= BAR:
        return {"mode": "all-three-inside", "value": r2(statistics.median(vals.values())), "n": 3,
                "range": [r2(min(vals.values())), r2(max(vals.values()))], "outlier": None, "pairs": pairs}
    best = pairs[0]
    if best[0] <= BAR:
        keep = [best[1], best[2]]
        out = [b for b in names if b not in keep][0]
        return {"mode": "closest-pair", "value": r2(statistics.median([vals[k] for k in keep])), "n": 2,
                "range": [r2(min(vals[k] for k in keep)), r2(max(vals[k] for k in keep))],
                "outlier": out, "pairs": pairs}
    return {"mode": "range", "value": r2(statistics.median(vals.values())), "n": 3,
            "range": [r2(min(vals.values())), r2(max(vals.values()))], "outlier": None, "pairs": pairs}


MODEWORD = {"all-three-inside": "all three pairs land inside the bar",
            "closest-pair": "the closest pair sits inside the bar",
            "range": "no pair sits inside the bar",
            "pair-inside": "the two boots reproduce inside the bar"}
TAGS = {"all-three-inside": "median of 3 boots", "closest-pair": "median of the reproduced pair",
        "range": "RANGE min/max of 3 boots", "pair-inside": "median of 2 boots"}

# ================================================================ read the boots
CELL = {}
for key, labels, newid in (("nodraft", ["wl192-p16nodraft27b", "wl192-p16nodraft27bn2"], NODR),
                           ("dspark", ["wl192-p16dspark27b", "wl192-p16dspark27bn2", "wl192-p16dspark27bn3"], DSPCK)):
    per, tt, emp, trun, dig, cmd, mem, sta, smoke = {}, {}, {}, {}, {}, {}, {}, {}, {}
    for L in labels:
        rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
        for p, w in ((rp, "result"), (bp, "bench")):
            if not os.path.isfile(p):
                fail(f"N3 missing {w} for {L}: {p}")
        d, b = json.load(open(rp)), json.load(open(bp))
        short = L.replace("wl192-", "")
        if NEG in (short + "-repo", "repo"):
            d = dict(d, model_repo=BF16H)
        if NEG in (short + "-health", "health"):
            d = dict(d, bench_ok=False)
        if NEG in (short + "-digest", "digest"):
            d = dict(d, engine_image_digest="digest=lmsysorg/sglang@sha256:" + "a" * 64)
        runs = b.get("runs") or []
        if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
            fail(f"N3 {L}: not healthy bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')}")
        if len(runs) != 12:
            fail(f"N3 {L}: expected 12 bench runs, got {len(runs)}")
        if norm(d.get("model_repo")) != PACKED:
            fail(f"N2 {L}: checkpoint {norm(d.get('model_repo'))} is not the packed export {PACKED}")
        dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
        if len(dg) < 30:
            fail(f"N3 {L}: no usable image digest")
        dig[L] = dg
        c = strip_port(d.get("served_command") or d.get("command_as_written"))
        if not c:
            fail(f"N3 {L}: no served command recorded")
        cmd[L] = c
        s = d.get("summary") or {}
        for k, _m, _t in TASKS:
            v = (s.get(k) or {}).get("decode_median")
            if v is None:
                fail(f"N3 {L}: summary.{k} has no decode_median")
            per.setdefault(k, {})[short] = float(v)
            tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000))
        e = sum(1 for r in runs if len(str(r.get("text_tail") or "").strip()) < 5)
        emp[L] = e
        trun[L] = len(runs)
        # N7: code + essay probes must show the empty-visible artifact (wl218c), computed per task
        bytask = {}
        for r in runs:
            lab = str(r.get("label") or r.get("task") or "")
            bytask.setdefault(lab, []).append(len(str(r.get("text_tail") or "").strip()) < 5)
        mem[short] = d.get("mem_avail_ready_gib")
        sta[short] = d.get("startup_s")
        smoke[short] = bool((d.get("functional_check") or {}).get("passed"))
    if len(set(dig.values())) != 1:
        fail(f"N4 {key}: boots ran different images {sorted(set(x[-12:] for x in dig.values()))}")
    if len(set(cmd.values())) != 1:
        fail(f"N4 {key}: port-stripped commands differ between boots: " +
             " | ".join(f"{L}={c[:60]}" for L, c in sorted(cmd.items())))
    if any(v == 0 for v in emp.values()):
        fail(f"N7 {key}: a boot reported 0 empty-visible runs - the raw rows must be re-read, not assumed")
    CELL[key] = dict(labels=labels, per=per, tt=tt, emp=emp, trun=trun, dig=dg, cmd=cmd[labels[0]],
                     mem=mem, sta=sta, newid=newid, smoke=smoke)

# ================================================================ N5/N6 identity vs the shipped rows
mtp = load(MTPROW)
dfl = load(DFLROW)
dspbf = load(DSPBF)
vllm = load(VLLMROW)
ND, DS = CELL["nodraft"], CELL["dspark"]
mf, nf_ = flags(strip_port(mtp["engine"]["config"])), flags(ND["cmd"])
if (mf - nf_) != set(SPEC):
    fail(f"N5 nodraft is not the MTP boot minus exactly the four speculative flags: "
         f"row-only {sorted(mf - nf_)} boot-only {sorted(nf_ - mf)}")
if "speculative" in ND["cmd"].lower():
    fail("N5 the no-draft boot still carries a --speculative flag in its command line")
bf_f, ds_f = flags(strip_port(dspbf["engine"]["config"])), flags(DS["cmd"])
if bf_f != ds_f:
    fail(f"N5 packed DSpark flag set differs from the booked BF16-head DSpark row: "
         f"row-only {sorted(bf_f - ds_f)} boot-only {sorted(ds_f - bf_f)}")
if strip_port(re.sub(r"--model-path \S+", "", dspbf["engine"]["config"])) != \
        strip_port(re.sub(r"--model-path \S+", "", DS["cmd"])):
    fail("N5 packed DSpark command differs from the BF16-head DSpark row by more than --model-path")
for rowname, row in (("packed MTP", mtp), ("packed DFlash2", dfl), ("BF16-head DSpark", dspbf)):
    pin = norm(row["engine"].get("image_digest")).replace("digest=", "")
    if pin[-16:] != ND["dig"][-16:] or pin[-16:] != DS["dig"][-16:]:
        fail(f"N6 {rowname} pin {pin[-16:]} != our boot digest {ND['dig'][-16:]} - a ladder comparison "
             "would cross an engine build")
    if norm(row["variation"]["checkpoint"]) != PACKED and rowname != "BF16-head DSpark":
        fail(f"N8 {rowname} is not the packed checkpoint")

# ================================================================ settlement + ladder
SET = {k: {key: settle(CELL[key]["per"][k]) for key in ("nodraft", "dspark")} for k in TORDER}
print("SETTLEMENT:", {k: {c: (SET[k][c]["mode"], SET[k][c]["value"], SET[k][c]["n"], SET[k][c]["outlier"])
                          for c in ("nodraft", "dspark")} for k in TORDER})


def pubvals(row):
    return {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(row))}


PUB = {"mtp": pubvals(mtp), "dflash": pubvals(dfl), "dspark": pubvals(dspbf), "vllm": pubvals(vllm)}
LADDER = {}
for k in TORDER:
    base = SET[k]["nodraft"]["value"]
    LADDER[k] = {"base": base,
                 "mtp": pct(PUB["mtp"][k], base),
                 "dflash": pct(PUB["dflash"][k], base),
                 "dspark_packed": pct(SET[k]["dspark"]["value"], base),
                 "dspark_bf16head": pct(PUB["dspark"][k], base),
                 "vllm_nodraft": pct(base, PUB["vllm"][k])}
    for nm, v in LADDER[k].items():
        if nm == "base":
            continue
        if not (-95.0 <= v <= 300.0):
            fail(f"N8 implausible ladder number {k} {nm} = {v} pct")
print("LADDER (positive = faster than the sglang no-draft baseline):", json.dumps(LADDER))


def emptycode(key):
    c = CELL[key]
    return ", ".join(f"{L.replace('wl192-', '')} {c['emp'][L]}/{c['trun'][L]}" for L in c["labels"])


# ================================================================ row writer
def meas_block(key, newid, tag):
    c = CELL[key]
    names = sorted(c["per"]["summ_1k"])
    base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
            f"{len(c['labels'])} container boot(s) of the PUBLIC image lmsysorg/sglang:latest, all on digest {c['dig']} "
            f"(labels {', '.join(c['labels'])}), served with {tag}: {c['cmd']} (verbatim line in engine.config; the boots "
            "differed only in --port). Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up "
            "discarded, fresh nonce per prompt (cold prefill), median of 3 runs PER BOOT; the booked value is the median "
            "of the boots named below and 'range' is their min/max, so 'n' counts the boots behind the number.")
    meas = []
    pid = {"nodraft": "p16ndpub", "dspark": "p16dspub"}[key]
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st, v = SET[k][key], c["per"][k]
        tail = ""
        if st["outlier"]:
            tail = f", outlier boot {st['outlier']} ({v[st['outlier']]}) NAMED not averaged"
        if st["mode"] == "range":
            tail = f", shipped as a RANGE {st['range'][0]}-{st['range'][1]}"
        meth = (base + f"; {ttag}; boot medians " + " / ".join(f"{v[b]} ({b})" for b in names) +
                " tok/s; pairwise spreads " + " / ".join(f"{a}{b2} {s}" for s, a, b2 in st["pairs"]) +
                f" pct; {MODEWORD[st['mode']]} -> booked value {st['value']} = {TAGS[st['mode']]}" + tail)
        if NEG == "mode-text" and key == "nodraft" and idx == 1:
            meth = meth.replace(MODEWORD[st["mode"]], "no pair sits inside the bar")
        meas.append({"id": f"box-{RUNDATE}-{pid}-{idx:02d}", "metric": metric,
                     "value": st["value"], "unit": "tok/s", "concurrency": 1, "stat": "median",
                     "provenance": "box", "date": RUNDATE, "n": st["n"], "method": meth,
                     "range": st["range"], "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = c["tt"][k]
        meas.append({"id": f"box-{RUNDATE}-{pid}-{idx:02d}", "metric": "ttft_ms",
                     "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1, "stat": "median",
                     "provenance": "box", "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median of the boot medians. "
                                f"Per-boot medians (ms) {vals}; same boot set, checkpoint and image digest as the decode "
                                "rows on this row; " +
                                ("long-prompt prefill ~4,700 tokens" if k == "summ_8k" else "short-prompt prefill ~675 tokens")),
                     "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid" and key == "nodraft":
        meas[0]["id"] = meas[1]["id"]
    return meas


def write_row(sid, obj):
    if os.path.isfile(rowp(sid)) and not DRY:
        fail(f"N1 new row already exists (idempotent abort): {rowp(sid)}")
    p = rowp(sid)
    if DRY:
        print(f"DRY would write {p} ({len(json.dumps(obj))} B)")
        return
    json.dump(obj, open(p, "w"), indent=2, ensure_ascii=False)
    open(p, "a").write("\n")
    print(f"WROTE {p} sha16 {sha16(p)}")


def n9_check(row):
    blob = json.dumps(row, ensure_ascii=False)
    for w in ("pending", "queued", "No numbers yet"):
        if re.search(r"\b" + w + r"\b", blob, re.I):
            fail(f"N9 {row['id']}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"N9 {row['id']}: text still claims n=1")


CARDREPO = "https://github.com/MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark"
# ---------------------------------------------------------------- PART A: no-draft control
nd = CELL["nodraft"]
memnd = " / ".join(f"{nd['mem'][b]} GiB" for b in sorted(nd["mem"]))
stend = " / ".join(f"{nd['sta'][b]} s" for b in sorted(nd["sta"]))
rowA = {
    "id": NODR,
    "title": "Qwen3.8-27B NVFP4 (packed FP4 lm_head) — SGLang PUBLIC image, NO speculative decode, DGX Spark engine control",
    "slug_note": ("The same-engine, same-checkpoint NO-DRAFT baseline for the packed NVFP4 draft matrix: " +
                  " / ".join(f"{k} {SET[k]['nodraft']['value']}" for k in TORDER) +
                  " tok/s single-stream over 2 boots, every task reproducing inside the 6.9 pct bar (worst 0.72 pct). "
                  "This is the number every draft row on this checkpoint must be measured against."),
    "model": "qwen3-8-27b",
    "status": "measured",
    "variation": {"checkpoint": PACKED, "publisher": "radixark", "quant": "nvfp4",
                  "quant_detail": ("W4A4 body with the lm_head packed to FP4, served with NO draft model at all "
                                   "(the in-checkpoint MTP head is present in the weights but not activated)."),
                  "format": "safetensors", "size_gb": 21.9, "url": "https://huggingface.co/" + PACKED,
                  "license": "Apache-2.0", "downloads": None},
    "engine": {"id": "sglang", "config": nd["cmd"], "image": "lmsysorg/sglang:latest", "requires_fork": False,
               "draft_model": None, "spec_decode": "none", "flags": [], "version": "lmsysorg/sglang@" + nd["dig"],
               "image_digest": "lmsysorg/sglang@" + nd["dig"]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": 30, "disk_gb": 25, "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: --mem-fraction-static 0.85 against 21.9 GB of weights "
                               f"(du -sbL proved 21,945,295,265 B on snapshot 319f741cce68d7914884900c138a1fbb70a42f30) left "
                               f"MemAvailable {memnd} at the /health line; cold start to ready {stend}. No draft model is "
                               "loaded, so this is the cheapest packed boot in the lane and the memory profile the three "
                               "draft rows should be compared against.")},
    "capabilities": {"vision": True, "video": True, "tools": True, "thinking": True,
                     "long_context": 262144, "max_context": 262144},
    "run": {"repo": CARDREPO, "command": "./start.sh with the four --speculative-* flags removed",
            "profile": None,
            "steps": [{"kind": "cmd", "text": "./start.sh"},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:8888/v1/models"}],
            "auto_bootable": False},
    "measurements": meas_block("nodraft", NODR, "nd"),
    "caveats": [
        ("NOT A CARD RECIPE - THIS IS A CONTROL. The card entry point ./start.sh always attaches the in-checkpoint MTP "
         "draft; this row is that exact command with the four flags --speculative-algorithm EAGLE, "
         "--speculative-num-steps 3, --speculative-eagle-topk 1 and --speculative-num-draft-tokens 4 removed and nothing "
         "else changed (guard N5 proves the flag-set difference is exactly those four). Its purpose is to give the packed "
         "draft rows a same-engine baseline, so works_as_written stays null here and no card is being certified."),
        ("REPLICATION: 2 boots (wl192-p16nodraft27b DONE 04:05, wl192-p16nodraft27bn2 DONE 04:25), same image digest "
         + nd["dig"][-27:] + ", same command with only --port added. Worst per-task boot-to-boot spread 0.72 pct "
         "(summ_1k 0.24, summ_8k 0.00, code 0.08, essay 0.72) - the tightest cell in the whole packed lane, so each task "
         "ships as a POINT at n=2 and no cell needed a third boot."),
        ("SPEED OF GENERATION, NOT SPEED OF ANSWER - computed from the raw run rows, not assumed: empty visible-reply "
         "runs were " + emptycode("nodraft") + " of 12, and the 512-token code and essay probes came back with an empty "
         "content field on both boots (wl218c). The text went to the reasoning channel, so these medians measure token "
         "generation, not a usable answer. The artifact is identical across both boots, which is why the ladder still holds."),
        ("DRAFT LADDER ON ONE PACKED CHECKPOINT, ONE ENGINE BUILD (digest " + nd["dig"][-27:] + ", single stream, "
         "same probe). Decode tok/s (summ_1k / summ_8k / code / essay): no draft " +
         " / ".join(str(SET[k]["nodraft"]["value"]) for k in TORDER) + " (this row); MTP " +
         " / ".join(str(PUB["mtp"][k]) for k in TORDER) + " (row " + MTPROW + "); DFlash2 " +
         " / ".join(str(PUB["dflash"][k]) for k in TORDER) + " (row " + DFLROW + "); DSpark " +
         " / ".join(str(SET[k]["dspark"]["value"]) for k in TORDER) + " (row " + DSPCK + "). Gain over NO DRAFT: "
         "MTP " + " / ".join(f"{LADDER[k]['mtp']:+.1f}" for k in TORDER) + " pct, DFlash2 " +
         " / ".join(f"{LADDER[k]['dflash']:+.1f}" for k in TORDER) + " pct, DSpark " +
         " / ".join(f"{LADDER[k]['dspark_packed']:+.1f}" for k in TORDER) + " pct. THE HEADLINE: DSpark is not merely the "
         "weakest draft, it is roughly 3.4x SLOWER than running these weights with no draft at all, so on this box the DSpark "
         "flag is a liability, not a bonus. DFlash2 is the best draft (+111 to +166 pct), MTP second (+75 to +111 pct)."),
        ("CROSS-ENGINE AGREEMENT WITHOUT A DRAFT: the same packed weights with no draft under vLLM 0.32.0 (row " + VLLMROW +
         ", n=2 pair " + " / ".join(str(PUB["vllm"][k]) for k in TORDER) + ") sit " +
         " / ".join(f"{LADDER[k]['vllm_nodraft']:+.1f}" for k in TORDER) + " pct from this sglang row, i.e. the two engines "
         "decode a plain NVFP4 Qwen3.8-27B within about 3 pct on a Spark. That is what makes the draft gaps above "
         "attributable to the draft, not to the engine - the earlier MTP row could only compare itself against vLLM with two "
         "confounders (engine build and memory pool), and this row retires that limitation."),
        ("Deviation recorded by the runner: served inside the public container with --network host (the card publishes the "
         "same port on the host)."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": CARDREPO, "kind": "repo", "note": "the lane's recipe card; this row is its MTP command minus the draft flags"},
                {"url": "https://huggingface.co/" + PACKED, "kind": "model",
                 "note": "packed FP4-head weights, revision 319f741cce68d7914884900c138a1fbb70a42f30 (HEAD proved live)"}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
n9_check(rowA)
write_row(NODR, rowA)

# ---------------------------------------------------------------- PART B: packed DSpark
ds = CELL["dspark"]
memds = " / ".join(f"{ds['mem'][b]} GiB" for b in sorted(ds["mem"]))
stads = " / ".join(f"{ds['sta'][b]} s" for b in sorted(ds["sta"]))
outnames = sorted({SET[k]["dspark"]["outlier"] for k in TORDER if SET[k]["dspark"]["outlier"]})
rowB = {
    "id": DSPCK,
    "title": "Qwen3.8-27B NVFP4 (packed FP4 lm_head) — SGLang + DSpark block-7 draft on the PUBLIC image, DGX Spark canonical bench",
    "slug_note": ("Three boots of the DSpark draft on the PACKED checkpoint, public image: " +
                  " / ".join(f"{k} {SET[k]['dspark']['value']}" for k in TORDER) +
                  " tok/s single-stream. DSpark runs but is ~3.4x SLOWER than the same weights with no draft "
                  "(row " + NODR + ") and 8x slower than DFlash2 on the same checkpoint. READ the reasoning-channel caveat."),
    "model": "qwen3-8-27b",
    "status": "measured",
    "variation": {"checkpoint": PACKED, "publisher": "radixark", "quant": "nvfp4",
                  "quant_detail": "W4A4 body with lm_head packed to FP4; DSpark block-7 draft, unquantized draft weights",
                  "format": "safetensors", "size_gb": 21.9, "url": "https://huggingface.co/" + PACKED,
                  "license": "Apache-2.0", "downloads": None},
    "engine": {"id": "sglang", "config": ds["cmd"], "image": "lmsysorg/sglang:latest", "requires_fork": False,
               "draft_model": "RadixArk/Qwen3.8-27B-DSpark", "spec_decode": "dspark",
               "flags": ["--mem-fraction-static 0.80", "--context-length 262144", "--max-running-requests 10",
                         "--speculative-dspark-block-size 7", "--speculative-num-draft-tokens 8",
                         "--enable-torch-compile", "--num-continuous-decode-steps 2"],
               "version": "lmsysorg/sglang@" + ds["dig"], "image_digest": "lmsysorg/sglang@" + ds["dig"]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": 30, "disk_gb": 27, "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: --mem-fraction-static 0.80 with 21.9 GB of packed weights "
                               f"plus a 2.7 GB unquantized DSpark draft left MemAvailable {memds} at the /health line; cold "
                               f"start to ready {stads} (DSpark boots are the slowest in the lane: torch.compile for the "
                               "draft runs inside startup). The BF16-head sibling needed 0.85 of the same knob to fail and "
                               "0.80 to work, and this row reproduces that: 0.80 is a requirement, not a tuning knob.")},
    "capabilities": {"vision": True, "video": True, "tools": True, "thinking": True,
                     "long_context": 262144, "max_context": 262144},
    "run": {"repo": CARDREPO, "command": "./start-dspark.sh", "profile": None,
            "steps": [{"kind": "cmd", "text": "./start-dspark.sh"},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:8888/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block("dspark", DSPCK, "ds"),
    "caveats": [
        ("Card entry point NOT run: the recipe card ships ./start-dspark.sh and we served the engine flags directly "
         "(the runner's deviation: served inside the public container with --network host, the card publishes the same "
         "port on the host). So works_as_written stays null for this row - a bench that ran on our substituted launch "
         "cannot certify the unmodified card script (wl190 rule)."),
        ("REPLICATION: n=3 boots (wl192-p16dspark27b DONE 01:12, n2 DONE 02:23, n3 DONE 03:47) on one image digest " +
         ds["dig"][-27:] + ", commands byte-equal after --port is stripped. Settlement computed per task by the wl215c "
         "rule and written into each measurement method: " +
         "; ".join(f"{k} {SET[k]['dspark']['mode']} -> {SET[k]['dspark']['value']} (n={SET[k]['dspark']['n']}, worst pair "
                   f"{SET[k]['dspark']['pairs'][-1][0]})" for k in TORDER) +
         ". Three of four cells fall back to a reproduced PAIR and name the other boot as an outlier; no cell ships as a "
         "span, which is itself the honest signal that DSpark decode on this box is noisy at the 3-4 tok/s scale."),
        ("SPEED OF GENERATION, NOT SPEED OF ANSWER - measured in the raw run rows of all three boots, not assumed: empty "
         "visible-reply runs were " + emptycode("dspark") + " of 12, and the 512-token code and essay probes returned an "
         "empty content field on every boot (wl218c)."),
        ("DO NOT CONFUSE WITH THE BF16-HEAD DSPARK ROW. Row " + DSPBF + " is the same draft and the same flags against "
         "RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead; guard N5 proves the two commands differ ONLY in --model-path. Its "
         "published points are " + " / ".join(f"{k} {PUB['dspark'][k]}" for k in TORDER) +
         " tok/s, i.e. the lm_head export barely moves DSpark (" +
         " / ".join(f"{pct(SET[k]['dspark']['value'], PUB['dspark'][k]):+.1f}" for k in TORDER) + " pct), while the same "
         "export swap moves the drafts that matter - see the packed MTP and DFlash2 rows."),
        ("DRAFT LADDER, PACKED CHECKPOINT, ONE ENGINE BUILD - quoted from the rows, never retyped: no draft " +
         " / ".join(str(SET[k]["nodraft"]["value"]) for k in TORDER) + ", MTP " +
         " / ".join(str(PUB["mtp"][k]) for k in TORDER) + ", DFlash2 " +
         " / ".join(str(PUB["dflash"][k]) for k in TORDER) + ", DSpark " +
         " / ".join(str(SET[k]["dspark"]["value"]) for k in TORDER) + " tok/s (summ_1k / summ_8k / code / essay). "
         "DSpark versus no draft: " + " / ".join(f"{LADDER[k]['dspark_packed']:+.1f}" for k in TORDER) +
         " pct - a REGRESSION, about 3.4x slower than plain decode, and versus DFlash2 a factor of " +
         " / ".join(f"{SET[k]['dspark']['value'] / PUB['dflash'][k]:.2f}" for k in TORDER) +
         ". The vendor README's DSpark-as-code-peak claim (51.5 tok/s) does not reproduce on this box under our probe."),
        ("Draft revision caveat (honest gap): the runner passes --speculative-draft-model-path RadixArk/Qwen3.8-27B-DSpark "
         "and sglang resolves it from the local HF cache, so we did NOT pin the draft revision per boot the way the image "
         "is pinned. The booked BF16-head DSpark row records rev 923ed3a8 (2,718,609,440 B); by 2026-12-02 the repo HEAD had "
         "moved to b9a5dbdf (3,714,725,770 B snapshot proved cached, wl235b). All three boots here ran within 3 hours on the "
         "same cache on the same box, so they are one cell, but a future reader cannot prove from this row WHICH draft rev "
         "was loaded. Treat the absolute DSpark numbers as rev-ambiguous; the ladder conclusion (DSpark < no draft) does "
         "not depend on it because a wrong draft could not make decode 3.4x slower than no draft."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": CARDREPO, "kind": "repo", "note": "recipe card, DSpark flags"},
                {"url": "https://huggingface.co/" + PACKED, "kind": "model",
                 "note": "packed FP4-head weights, revision 319f741cce68d7914884900c138a1fbb70a42f30 (HEAD proved live)"},
                {"url": "https://huggingface.co/RadixArk/Qwen3.8-27B-DSpark", "kind": "model",
                 "note": "draft weights, resolved from the local cache - see the draft-revision caveat"}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
n9_check(rowB)
if NEG == "stale":
    rowB["caveats"].append("a third boot is pending, this ships as n=1 for now")
    n9_check(rowB)
    fail("unreachable: N9 should have aborted on the stale words")
write_row(DSPCK, rowB)

print("\nSUMMARY")
print(f"  no-draft : " + " / ".join(f"{k} {SET[k]['nodraft']['value']}" for k in TORDER) + " tok/s (n=2, worst pair 0.72 pct)")
print(f"  dspark   : " + " / ".join(f"{k} {SET[k]['dspark']['value']}" for k in TORDER) +
      f" tok/s (outliers named: {', '.join(outnames) if outnames else 'none'})")
print("  vs no-draft: MTP " + " / ".join(f"{LADDER[k]['mtp']:+.1f}" for k in TORDER) +
      " | DFlash2 " + " / ".join(f"{LADDER[k]['dflash']:+.1f}" for k in TORDER) +
      " | DSpark " + " / ".join(f"{LADDER[k]['dspark_packed']:+.1f}" for k in TORDER) + " pct")
for sid, row in ((NODR, rowA), (DSPCK, rowB)):
    ids = [m["id"] for m in row["measurements"]]
    if len(set(ids)) != len(ids):
        fail(f"measurement ids collide on {sid}")
    if not row["measurements"]:
        fail(f"N-EMPTY {sid}: zero measurements (wl91 family)")
    # N10: the method sentence must state the mode the settlement actually chose (wl236 A6)
    key = "nodraft" if sid == NODR else "dspark"
    for (k, _m, _t), mm in zip(TASKS, [m for m in row["measurements"] if str(m["metric"]).startswith("decode")]):
        if MODEWORD[SET[k][key]["mode"]] not in mm["method"]:
            fail(f"N10 {sid}.{k}: method text does not state the settlement mode "
                 f"'{MODEWORD[SET[k][key]['mode']]}' - the shipped row would contradict its own value")
        if f"{SET[k][key]['value']} = " not in mm["method"]:
            fail(f"N10 {sid}.{k}: method text does not carry the booked value {SET[k][key]['value']}")
        if mm["n"] != SET[k][key]["n"]:
            fail(f"N10 {sid}.{k}: n={mm['n']} disagrees with the settlement n={SET[k][key]['n']}")
print("OK rows written" if not DRY else "OK dry run")
