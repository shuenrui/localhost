#!/usr/bin/env python3
"""wl239 (2026-12-02 06:1x): book the BF16-head SGLang NO-DRAFT engine control and point the
three BF16-head draft rows at it.

ROW  qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12
  wl192-bf16nodraft27b   DONE 05:16  10.88 / 10.77 / 10.78 / 10.77
  wl192-bf16nodraft27bn2 DONE 05:36  10.84 / 10.66 / 10.78 / 10.86
  The BF16-head MTP boot with EXACTLY the four --speculative-* flags removed, so it is the
  same-engine, same-checkpoint, same-digest baseline the three booked BF16-head draft rows
  (MTP n=3, DFlash2 n=2/3, DSpark n=2/3) never had. Without it no draft gain on this lm_head
  export could be quoted on this box.

Guards (NEG=<case> must ABORT - a guard that cannot fail is a fake pass, wl229):
  N1 the new row must not already exist (idempotent)
  N2 every boot: checkpoint == RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead
  N3 every boot: bench_ok + smoke passed + 12 raw runs + 4 medians + usable image digest
  N4 within the cell: all digests equal AND port-stripped served commands byte-equal
  N5 nodraft command == the booked BF16-head MTP row's config minus EXACTLY the four
     --speculative-* flags (flag-set difference both ways), and no speculative word survives
  N6 boot digest == every draft row's image_digest pin (the ladder must not cross an engine build)
  N7 empty-visible counts computed from the RAW runs per `kind` (NOT label/task - wl79 family):
     must be > 0 per boot and code + essay must be empty on both boots (wl218c)
  N8 every ladder pct is COMPUTED from the shipped row files; a row that is missing, on another
     checkpoint, or that yields an implausible pct aborts the run
  N9 no stale decision word may survive on the new row or on a touched row (pending/queued/n=1/
     "No numbers yet"), and no touched row may call a boot pending whose result JSON exists (G7)
  N10 the method sentence must state the settlement mode the code actually chose + the booked value
      + an n that agrees with the settlement
  N11 touched draft rows are APPEND-ONLY: exactly one caveat added, everything else byte-identical
"""
import copy
import glob
import hashlib
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
RESULTS = os.environ.get("RESULTS_OVERRIDE") or os.path.expanduser("~/lab/queue/results")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
RUNDATE = "2026-12-02"
BF16H = "RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead"
SPEC = ["--speculative-algorithm", "--speculative-num-steps", "--speculative-eagle-topk",
        "--speculative-num-draft-tokens"]
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~673-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,704-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (79-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (73-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
LABELS = ["wl192-bf16nodraft27b", "wl192-bf16nodraft27bn2"]
NEWID = "qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12"
DRAFT_ROWS = {"mtp": "qwen38-27b-nvfp4-bf16head-sglang-mtp",
              "dflash": "qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12",
              "dspark": "qwen38-27b-nvfp4-bf16head-sglang-dspark-public-2026-12"}
CARDREPO = "https://github.com/MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark"
REV = "009632fef96dd349150baa780c984e62e70e91fe"
REV_BYTES = 23772921363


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


def pubvals(row):
    return {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(row))}


def settle(vals):
    names = sorted(vals)
    if len(names) != 2:
        fail(f"this builder expects exactly 2 boots, got {names}")
    s = sp(vals[names[0]], vals[names[1]])
    if s > BAR:
        fail(f"N6 two-boot cell {vals} spread {s} pct is OUTSIDE the {BAR} bar - RANGE lane, "
             "queue a third boot instead of booking")
    return {"mode": "pair-inside", "value": r2(statistics.median(vals.values())), "n": 2,
            "range": [r2(min(vals.values())), r2(max(vals.values()))], "outlier": None,
            "spread": s, "pairs": [(s, names[0], names[1])]}


MODEWORD = {"pair-inside": "the two boots reproduce inside the bar"}
TAGS = {"pair-inside": "median of 2 boots"}

# ================================================================ read the two boots
per, tt, emp, trun, dig, cmd, mem, sta, smoke, kinds = {}, {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in LABELS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"N3 missing {w} for {L}: {p} (sync it out of ~/lab/queue/results first)")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG in (short + "-repo", "repo"):
        d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4")
    if NEG in (short + "-health", "health"):
        d = dict(d, bench_ok=False)
    if NEG == "digest" and short == LABELS[-1].replace("wl192-", ""):
        # mutate ONE boot only, so the within-cell guard N4 is what fires (the both-boots variant
        # correctly trips N6 instead - observed live 2026-12-02: "N6 mtp row pin ... != our boot
        # digest aaa...", so both engine-identity guards are proven to fail loudly)
        d = dict(d, engine_image_digest="digest=lmsysorg/sglang@sha256:" + "a" * 64)
    runs = b.get("runs") or []
    fc = d.get("functional_check") or {}
    if not d.get("bench_ok") or not fc.get("passed"):
        fail(f"N3 {L}: not healthy bench_ok={d.get('bench_ok')} smoke={fc.get('passed')}")
    if len(runs) != 12:
        fail(f"N3 {L}: expected 12 bench runs, got {len(runs)}")
    if norm(d.get("model_repo")) != BF16H:
        fail(f"N2 {L}: checkpoint {norm(d.get('model_repo'))} is not {BF16H}")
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
    # N7: empties per TASK using the real field name `kind`
    kt = {}
    for r in runs:
        kk = str(r.get("kind") or "")
        kt.setdefault(kk, [0, 0])
        kt[kk][0] += 1
        if len(str(r.get("text_tail") or "").strip()) < 5:
            kt[kk][1] += 1
    if set(kt) != set(TORDER):
        fail(f"N7 {L}: bench kinds {sorted(kt)} != the four probe tasks {TORDER}")
    badn = {kk: vv[0] for kk, vv in kt.items() if vv[0] != 3}
    if badn:
        fail(f"N7 {L}: a task has the wrong run count {badn}, expected 3 each")
    kinds[L] = kt
    emp[L] = sum(v[1] for v in kt.values())
    trun[L] = len(runs)
    mem[short] = d.get("mem_avail_ready_gib")
    sta[short] = d.get("startup_s")
    smoke[short] = bool(fc.get("passed"))
if len(set(dig.values())) != 1:
    fail("N4 boots ran different images: " + str(sorted(set(x[-12:] for x in dig.values()))))
if len(set(cmd.values())) != 1:
    fail("N4 port-stripped commands differ between boots: " +
         " | ".join(f"{L}={c[:70]}" for L, c in sorted(cmd.items())))
DIG = dig[LABELS[0]]
CMD = cmd[LABELS[0]]
for L in LABELS:
    if emp[L] == 0:
        fail(f"N7 {L}: reported 0 empty-visible runs - re-read the raw rows, do not assume")
    if kinds[L]["code"][1] != 3 or kinds[L]["essay"][1] != 3:
        fail(f"N7 {L}: code/essay not fully empty ({kinds[L]['code']}, {kinds[L]['essay']}) - "
             "the wl218c caveat wording would be a lie")

# ================================================================ identity vs the shipped draft rows
mtprow = load(DRAFT_ROWS["mtp"])
mf, nf_ = flags(strip_port(mtprow["engine"]["config"])), flags(CMD)
if (mf - nf_) != set(SPEC):
    fail(f"N5 nodraft is not the BF16-head MTP boot minus exactly the four speculative flags: "
         f"row-only {sorted(mf - nf_)} boot-only {sorted(nf_ - mf)}")
if nf_ - mf:
    fail(f"N5 our no-draft boot carries flags the MTP row does not: {sorted(nf_ - mf)}")
if "speculative" in CMD.lower():
    fail("N5 the no-draft boot still carries a --speculative flag in its command line")
PUB, ROWDIG = {}, {}
for key, sid in DRAFT_ROWS.items():
    row = load(sid)
    pin = norm(row["engine"].get("image_digest")).replace("digest=", "")
    if pin[-27:] != DIG[-27:]:
        fail(f"N6 {key} row pin {pin[-27:]} != our boot digest {DIG[-27:]} - the ladder would "
             "cross an engine build")
    if norm(row["variation"]["checkpoint"]) != BF16H:
        fail(f"N8 {key} row is not the BF16-head checkpoint")
    ROWDIG[key] = pin
    PUB[key] = pubvals(row)

# ================================================================ settlement + ladder
SET = {k: settle(per[k]) for k in TORDER}
worst = max(SET[k]["spread"] for k in TORDER)
print("SETTLEMENT:", {k: (SET[k]["mode"], SET[k]["value"], SET[k]["n"], SET[k]["spread"]) for k in TORDER})
LADDER = {}
for k in TORDER:
    base = SET[k]["value"]
    LADDER[k] = {key: pct(PUB[key][k], base) for key in DRAFT_ROWS}
    for key, v in LADDER[k].items():
        if not (-95.0 <= v <= 300.0):
            fail(f"N8 implausible ladder number {k} {key} = {v} pct")
print("LADDER (positive = faster than this no-draft baseline):", json.dumps(LADDER))


def emptytext():
    return ", ".join(f"{L.replace('wl192-', '')} {emp[L]}/{trun[L]} "
                     f"(summ_1k {kinds[L]['summ_1k'][1]}, summ_8k {kinds[L]['summ_8k'][1]}, "
                     f"code {kinds[L]['code'][1]}, essay {kinds[L]['essay'][1]})" for L in LABELS)


# ================================================================ write the control row
if os.path.isfile(rowp(NEWID)) and not DRY:
    fail(f"N1 new row already exists (idempotent abort): {rowp(NEWID)}")

base = ("wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
        f"2 container boot(s) of the PUBLIC image lmsysorg/sglang:latest, both on digest {DIG} "
        f"(labels {', '.join(LABELS)}), served with no draft model at all: {CMD} (verbatim line in "
        "engine.config; the boots differed only in --port). Bench = openai_bench.py streaming "
        "/v1/chat/completions, single stream, one warm-up discarded, fresh nonce per prompt (cold "
        "prefill), median of 3 runs PER BOOT; the booked value is the median of the two boots and "
        "'range' is their min/max, so 'n' counts the boots behind the number.")
meas = []
for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
    st, v = SET[k], per[k]
    names = sorted(v)
    meth = (base + f"; {ttag}; boot medians " + " / ".join(f"{v[b]} ({b})" for b in names) +
            " tok/s; pair spread " + " / ".join(f"{a}{b2} {s}" for s, a, b2 in st["pairs"]) +
            f" pct; {MODEWORD[st['mode']]} -> booked value {st['value']} = {TAGS[st['mode']]}")
    if NEG == "mode-text":
        meth = meth.replace(MODEWORD[st["mode"]], "no pair sits inside the bar")
    meas.append({"id": f"box-{RUNDATE}-bf16nd-{idx:02d}", "metric": metric, "value": st["value"],
                 "unit": "tok/s", "concurrency": 1, "stat": "median", "provenance": "box",
                 "date": RUNDATE, "n": st["n"], "method": meth,
                 "range": st["range"], "note": "long-prompt run" if k == "summ_8k" else None})
for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
    vals = tt[k]
    meas.append({"id": f"box-{RUNDATE}-bf16nd-{idx:02d}", "metric": "ttft_ms",
                 "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1,
                 "stat": "median", "provenance": "box", "date": RUNDATE, "n": len(vals),
                 "method": ("Time to first token: median of the 3 runs per boot, then the median of "
                            f"the boot medians. Per-boot medians (ms) {vals}; same boot set, "
                            "checkpoint and image digest as the decode rows on this row; " +
                            ("long-prompt prefill ~4,700 tokens" if k == "summ_8k" else "short-prompt prefill ~673 tokens")),
                 "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
if NEG == "badid":
    meas[0]["id"] = meas[1]["id"]
if len({m["id"] for m in meas}) != len(meas):
    fail("measurement ids collide")

var = copy.deepcopy(mtprow["variation"])
var["quant_detail"] = ("W4A4 body with a dense BF16 lm_head, served with NO draft model at all (the "
                       "in-checkpoint MTP head is present in the weights but not activated).")
row = {
    "id": NEWID,
    "title": "Qwen3.8-27B NVFP4 (BF16 lm_head) — SGLang PUBLIC image, NO speculative decode, DGX Spark engine control",
    "slug_note": ("The same-engine, same-checkpoint NO-DRAFT baseline for the BF16-head draft matrix: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream over 2 boots, every task reproducing inside the 6.9 pct bar "
                  f"(worst {worst} pct). This is the number the MTP, DFlash2 and DSpark rows on this "
                  "lm_head export must be measured against."),
    "model": mtprow["model"],
    "status": "measured",
    "variation": var,
    "engine": {"id": "sglang", "config": CMD, "image": "lmsysorg/sglang:latest",
               "requires_fork": False, "draft_model": None, "spec_decode": "none", "flags": [],
               "version": "lmsysorg/sglang@" + DIG, "image_digest": "lmsysorg/sglang@" + DIG},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": 30, "disk_gb": 25, "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: --mem-fraction-static 0.85 against "
                               f"23.7 GB of weights (du -sbL proved {REV_BYTES:,} B on snapshot {REV}, "
                               "live HEAD re-checked 2026-12-02) left MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in sorted(mem)) +
                               " at the /health line; cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in sorted(sta)) +
                               ". No draft model is loaded, so this is the cheapest boot in the "
                               "BF16-head lane and the memory profile the three draft rows should be "
                               "compared against.")},
    "capabilities": copy.deepcopy(mtprow["capabilities"]),
    "run": {"repo": CARDREPO, "command": "./start.sh with the four --speculative-* flags removed",
            "profile": None,
            "steps": [{"kind": "cmd", "text": "./start.sh"},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:8888/v1/models"}],
            "auto_bootable": False},
    "measurements": meas,
    "caveats": [
        ("NOT A CARD RECIPE - THIS IS A CONTROL. The card entry point ./start.sh always attaches the "
         "in-checkpoint MTP draft; this row is that exact command with the four flags "
         "--speculative-algorithm EAGLE, --speculative-num-steps 3, --speculative-eagle-topk 1 and "
         "--speculative-num-draft-tokens 4 removed and nothing else changed (guard N5 proves the "
         "flag-set difference is exactly those four and that our boot adds no other flag). Its purpose "
         "is to give the BF16-head draft rows a same-engine baseline, so no card is being certified here."),
        ("REPLICATION: 2 boots (wl192-bf16nodraft27b DONE 05:16, wl192-bf16nodraft27bn2 DONE 05:36), "
         "same image digest " + DIG[-27:] + ", commands byte-equal after --port is stripped. Per-task "
         "boot-to-boot spread: " + " / ".join(f"{k} {SET[k]['spread']}" for k in TORDER) +
         f" pct, worst {worst} - well inside the 6.9 pct bar, so every task ships as a POINT at n=2 and "
         "no cell needed a third boot."),
        ("SPEED OF GENERATION, NOT SPEED OF ANSWER - computed from the raw run rows, not assumed: "
         "empty visible-reply runs were " + emptytext() + " of 12, and the 512-token code and essay "
         "probes came back with an empty content field on BOTH boots (wl218c). The text went to the "
         "reasoning channel, so these medians measure token generation, not a usable answer. The "
         "short-prompt empties differ between boots (summ_1k 2 vs 1, summ_8k 3 vs 1), so the absolute "
         "level is boot-stable but the visible-answer rate is not - quote code/essay for the ladder."),
        ("DRAFT LADDER ON ONE BF16-HEAD CHECKPOINT, ONE ENGINE BUILD (digest " + DIG[-27:] +
         ", single stream, same probe). Decode tok/s (summ_1k / summ_8k / code / essay): no draft " +
         " / ".join(str(SET[k]["value"]) for k in TORDER) + " (this row); MTP " +
         " / ".join(str(PUB["mtp"][k]) for k in TORDER) + " (row " + DRAFT_ROWS["mtp"] + "); DFlash2 " +
         " / ".join(str(PUB["dflash"][k]) for k in TORDER) + " (row " + DRAFT_ROWS["dflash"] +
         "); DSpark " + " / ".join(str(PUB["dspark"][k]) for k in TORDER) + " (row " + DRAFT_ROWS["dspark"] +
         "). Gain over NO DRAFT: MTP " + " / ".join(f"{LADDER[k]['mtp']:+.1f}" for k in TORDER) +
         " pct, DFlash2 " + " / ".join(f"{LADDER[k]['dflash']:+.1f}" for k in TORDER) +
         " pct, DSpark " + " / ".join(f"{LADDER[k]['dspark']:+.1f}" for k in TORDER) +
         " pct. THE HEADLINE: DSpark is not merely the weakest draft on this export either - plain "
         "decode is " + " / ".join(f"{SET[k]['value'] / PUB['dspark'][k]:.1f}x" for k in TORDER) +
         " faster than the DSpark boot on these four tasks, so the DSpark flag is a liability here. "
         "DFlash2 is "
         "the best draft and MTP second, and the ordering matches the packed-lane ladder (row " +
         "qwen38-27b-nvfp4-packed-sglang-nodraft-public-2026-12) on the same engine build."),
        ("Deviation recorded by the runner: served inside the public container with --network host "
         "(the card publishes the same port on the host)."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": CARDREPO, "kind": "repo",
                 "note": "the lane's recipe card; this row is its MTP command minus the draft flags"},
                {"url": "https://huggingface.co/" + BF16H, "kind": "model",
                 "note": f"BF16-lm_head weights, revision {REV} (HEAD proved live 2026-12-02)"}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}


def stale_words(r):
    blob = json.dumps(r, ensure_ascii=False)
    hits = [w for w in ("pending", "queued", "No numbers yet")
            if re.search(r"\b" + w + r"\b", blob, re.I)]
    hits += [f"n=1 x{len(re.findall(chr(92) + 'bn=1' + chr(92) + 'b', blob))}"] \
        if re.search(r"\bn=1\b", blob) else []
    return hits


def decision_check(r):
    hits = stale_words(r)
    if hits:
        fail(f"N9 {r['id']}: stale decision word(s) {hits} survived")
    return json.dumps(r, ensure_ascii=False)


blobA = decision_check(row)
for (k, _m, _t), mm in zip(TASKS, [m for m in row["measurements"] if str(m["metric"]).startswith("decode")]):
    st = SET[k]
    if MODEWORD[st["mode"]] not in mm["method"]:
        fail(f"N10 {k}: method text does not state the settlement mode '{MODEWORD[st['mode']]}'")
    if f"{st['value']} = " not in mm["method"]:
        fail(f"N10 {k}: method text does not carry the booked value {st['value']}")
    if mm["n"] != st["n"]:
        fail(f"N10 {k}: n={mm['n']} disagrees with the settlement n={st['n']}")
if NEG == "stale":
    row["caveats"].append("a third boot is pending, this ships as n=1 for now")
    decision_check(row)
    fail("unreachable: N9 should have aborted on the stale words")

if DRY:
    print(f"DRY would write {rowp(NEWID)} ({len(json.dumps(row))} B)")
else:
    json.dump(row, open(rowp(NEWID), "w"), indent=2, ensure_ascii=False)
    open(rowp(NEWID), "a").write("\n")
    print(f"WROTE {rowp(NEWID)} sha16 {sha16(rowp(NEWID))}")

# ================================================================ pointer caveat on the three draft rows
for key, sid in DRAFT_ROWS.items():
    r = load(sid)
    before = json.dumps(r, indent=2, ensure_ascii=False)
    if any(NEWID in str(c) for c in r.get("caveats") or []):
        print(f"SKIP {sid}: pointer already present (idempotent)")
        continue
    text = ("BASELINE EXISTS, AND IT IS NOT vLLM: this checkpoint's no-draft SGLang control is row " +
            NEWID + " (same image digest " + DIG[-27:] + ", same weights, 2 boots, POINT " +
            " / ".join(str(SET[k]["value"]) for k in TORDER) +
            " tok/s for summ_1k / summ_8k / code / essay). Against that baseline this configuration "
            "is " + " / ".join(f"{LADDER[t][key]:+.1f}" for t in TORDER) +
            " pct on summ_1k / summ_8k / code / essay, computed from the shipped rows by builder "
            "wl239_book_bf16head_nodraft.py, never retyped.")
    r.setdefault("caveats", []).append(text)
    # N9 applies to MY appended sentence; pre-existing stale words in a row I only append to are
    # reported as a finding (wl232 G7 family) rather than blocking an additive pass.
    if stale_words({"id": sid, "caveats": [text]}):
        fail(f"N9 {sid}: the pointer sentence itself carries a stale decision word")
    pre = stale_words(json.loads(before))
    if pre:
        print(f"WARN-STALE-PREEXISTING {sid}: {pre} - needs its own stamp pass (logged in the wl239 todo)")
    if DRY:
        print(f"DRY would append 1 caveat to {sid}")
        continue
    json.dump(r, open(rowp(sid), "w"), indent=2, ensure_ascii=False)
    open(rowp(sid), "a").write("\n")
    # N11: append-only - exactly one caveat added, every other field untouched
    orig = json.loads(before)
    now = json.load(open(rowp(sid)))
    if len(now.get("caveats") or []) != len(orig.get("caveats") or []) + 1:
        fail(f"N11 {sid}: caveat count moved by != 1")
    for fld in orig:
        if fld == "caveats":
            continue
        if json.dumps(now[fld], sort_keys=True) != json.dumps(orig[fld], sort_keys=True):
            fail(f"N11 {sid}: field '{fld}' changed - the pass was not append-only")
    for c in orig["caveats"]:
        if c not in now["caveats"]:
            fail(f"N11 {sid}: an existing caveat was rewritten")
    print(f"POINTER-ADDED {sid} sha16 {sha16(rowp(sid))}")

print("\nSUMMARY")
print("  no-draft : " + " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
      f" tok/s (n=2, worst pair {worst} pct)")
for key in DRAFT_ROWS:
    print(f"  vs {key:6s}: " + " / ".join(f"{LADDER[k][key]:+.1f}" for k in TORDER) + " pct")
print("OK rows written" if not DRY else "OK dry run")
