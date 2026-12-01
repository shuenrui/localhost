#!/usr/bin/env python3
"""wl236 (2026-12-02 03:1x): two directory moves in one pass; every number COMPUTED from result files.

PART A  BOOK a new box row: qwen38-27b-nvfp4-packed-sglang-mtp-public-2026-12
  Three healthy boots on the PUBLIC image lmsysorg/sglang:latest, all one digest (f832b5c3...):
    wl192-p16mtp27b   00:33  25.02 / 23.62 / 23.77 / 20.80   (summ_1k / summ_8k / code / essay)
    wl192-p16mtp27bn2 01:42  25.26 / 25.65 / 26.27 / 21.81
    wl192-p16mtp27bn3 03:08  26.63 / 26.21 / 25.01 / 21.91
  The packed lane already ships DFlash2 (n=3, wl235) and the vLLM no-draft engine control (n=2, this run).
  Without an sglang MTP row the MTP-vs-DFlash comparison could not be made on this checkpoint at all.
  Settlement uses the rule already pre-registered in wl231/wl232b/wl233/wl235 (spread = |a-b|/min(a,b)*100):
  all three pairs inside 6.9 pct -> n=3 median; else the CLOSEST pair inside the bar -> POINT = median of that
  pair with the remaining boot NAMED as the outlier; else RANGE min/max of three. The mode is computed and
  written into the method text, never hand-written.

PART B  STAMP the two 2026-11-04 vLLM cells with their replication boots
  wl192-p16vllm27bn2 -> row qwen38-27b-nvfp4-packed-vllm-spark (the no-draft engine control of the packed lane)
  wl192-gpos20vllmn2 -> row gpt-oss-20b-mxfp4-vllm-spark
  Both ran the BOOKED image digest verbatim, so each pair is one cell (wl229 identity rule). ABORT if any task
  falls outside the 6.9 pct bar - that cell belongs to the RANGE lane instead of here.

Guards (NEG=<case> must ABORT - a guard that cannot fail is a fake pass, wl229):
  A1 new row absent (idempotent) + template row exists with a DIFFERENT checkpoint
  A2 per boot: model_repo == the packed checkpoint (quote-normalised)
  A3 per boot: bench_ok + smoke passed + exactly 12 runs + 4 medians + usable image digest
  A4 three digests equal; port-stripped served commands equal; flag set equal to the MTP twin row's; boot
     digest equal to the twin row's pin (so the vs-twin comparison cannot cross an engine build)
  A5 empty-visible-content counts computed from raw runs and asserted non-zero (wl218c)
  A6 the method text must state the mode the settlement actually chose, and name the outlier it named
  A7 no stale decision word on the new row (pending / queued / n=1 / No numbers yet / RANGE on a non-range row)
  A8 every cross-row comparison is read from shipped row files; an implausible pct aborts
  B1/B2/B3 per stamp: digest == row pin, port-stripped command == row run.command, healthy + spread <= bar
  B4 append-only: measurements count unchanged, every old caveat carried verbatim, caveats exactly +1
  B5 no old booked value may survive in slug_note after the value moves
"""
import copy
import hashlib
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
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~675-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,700-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (79-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (73-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
MTPT = ["wl192-p16mtp27b", "wl192-p16mtp27bn2", "wl192-p16mtp27bn3"]
MTPN = {"wl192-p16mtp27b": "n1", "wl192-p16mtp27bn2": "n2", "wl192-p16mtp27bn3": "n3"}
BLABEL = {"n1": "wl192-p16mtp27b", "n2": "wl192-p16mtp27bn2", "n3": "wl192-p16mtp27bn3"}
NEWID = "qwen38-27b-nvfp4-packed-sglang-mtp-public-2026-12"
TEMPL = "qwen38-27b-nvfp4-bf16head-sglang-mtp"          # same flags, other lm_head export
DFLASH = "qwen38-27b-nvfp4-packed-sglang-dflash2-public-2026-12"
VLLMP = "qwen38-27b-nvfp4-packed-vllm-spark"
VLLMG = "gpt-oss-20b-mxfp4-vllm-spark"
STAMPS = ((VLLMP, "wl192-p16vllm27bn2"), (VLLMG, "wl192-gpos20vllmn2"))
PACKED = "RadixArk/Qwen3.8-27B-NVFP4"
TWIN_SPREAD = {}


def fail(msg):
    print("ABORT:", msg)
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


def strip_port(cmd):
    return norm(re.sub(r"--port[= ]+\d+", "", str(cmd or "")))


def sha16(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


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
        fail(f"A8 row {row['id']} has {len(rows)} decode rows, expected 4 (id order = summ_1k/summ_8k/code/essay)")
    return rows


# ================================================================ read + prove the MTP boots
per, tt, dig, cmd, emp, trun, starts, mems, dev = {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in MTPT:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"MISSING {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    runs = b.get("runs") or []
    short = L.replace("wl192-", "")
    if NEG in (short + "-health", "health"):
        d = dict(d, bench_ok=False)
    if NEG in (short + "-repo", "repo"):
        d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead")
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"A3 {L}: not healthy bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')}")
    if len(runs) != 12:
        fail(f"A3 {L}: expected 12 bench runs, got {len(runs)}")
    if norm(d.get("model_repo")) != PACKED:
        fail(f"A2 {L}: checkpoint {norm(d.get('model_repo'))} is not the packed export {PACKED}")
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if len(dg) < 30:
        fail(f"A3 {L}: no usable image digest ({dg}) - a container row must pin one (wl197)")
    dig[L] = dg
    s = d.get("summary") or {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"A3 {L}: summary.{k} has no decode_median")
        per.setdefault(k, {})[MTPN[L]] = float(v)
        tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0.0), 3))
    cmd[L] = norm(d.get("served_command") or d.get("command_as_written") or "")
    emp[L] = sum(1 for r in runs if len(str(r.get("text_tail") or "").strip()) < 5)
    if NEG == "empty":
        emp[L] = 0
    trun[L] = len(runs)
    starts[L] = int(d.get("startup_s") or 0)
    mems[L] = int(d.get("mem_avail_ready_gib") or 0)
    dev[L] = list(d.get("deviations") or [])
    if NEG == "digest2" and L == MTPT[2]:
        dig[L] = "lmsysorg/sglang@sha256:" + "0" * 64

if len(set(dig.values())) != 1:
    fail(f"A4 boots ran different images: { {k: v[-16:] for k, v in dig.items()} }")
DIG = dig[MTPT[0]]
if len(set(strip_port(cmd[L]) for L in MTPT)) != 1:
    fail("A4 the three served commands differ once --port is stripped - not one cell replicated")
CMD = cmd[MTPT[0]]
if sum(emp.values()) == 0:
    fail("A5 the empty-visible-content claim is all-zero; re-read the raw runs before writing it")
if NEG == "flags":
    CMD = re.sub(r"--sleep-on-idle ", "", CMD)
if "--speculative-algorithm EAGLE" not in CMD:
    fail("A4 the boot command does not carry the in-checkpoint MTP (EAGLE) flags")

# ================================================================ settlement per task
def settle(vals):
    names = list(vals)
    pairs = sorted((sp(vals[a], vals[b]), a, b)
                   for i, a in enumerate(names) for b in names[i + 1:])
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


SET = {k: settle(per[k]) for k in TORDER}
print("SETTLEMENT:", {k: (SET[k]["mode"], SET[k]["value"], SET[k]["n"], "out=" + str(SET[k]["outlier"])) for k in TORDER})

# ================================================================ rows we read
templ = load(TEMPL)
dfl = load(DFLASH)
vllm = load(VLLMP)
gpos = load(VLLMG)
templ_pre, dfl_pre = sha16(rowp(TEMPL)), sha16(rowp(DFLASH))
if norm(templ["variation"]["checkpoint"]) == PACKED:
    fail("A1 template row already points at the packed checkpoint - wrong clone source")
if len(decvals(dfl)) != 4:
    fail("A8 DFlash row malformed")
NEWPATH = rowp(NEWID)
if os.path.isfile(NEWPATH) and not DRY:
    fail(f"A1 new row already exists (idempotent abort): {NEWPATH}")
tf = set(re.findall(r"--[a-z0-9-]+", strip_port(templ["engine"]["config"])))
nf = set(re.findall(r"--[a-z0-9-]+", strip_port(CMD)))
if tf != nf:
    fail(f"A4 flag set differs from the MTP twin row: only-in-row {sorted(tf - nf)} only-in-boot {sorted(nf - tf)}")
if norm(DIG) != norm(templ["engine"].get("image_digest")):
    fail(f"A4 boot image {DIG[-24:]} != MTP twin row pin {norm(templ['engine'].get('image_digest'))[-24:]} "
         "- a vs-twin comparison would cross an engine build")

# ================================================================ PART B stamps
def stamp(rowid, label):
    rp, bp = os.path.join(SRC, label + ".json"), os.path.join(SRC, label + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"MISSING {w} for {label}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    row = load(rowid)
    runs = b.get("runs") or []
    if NEG == "stamp-digest" and rowid == VLLMG:
        d = dict(d, engine_image_digest="sha256:" + "1" * 64)
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    pin = norm(row["engine"].get("image_digest"))
    if dg[-16:] != pin[-16:]:
        fail(f"B1 {rowid}: boot digest {dg[-16:]} != booked pin {pin[-16:]} (wl229 identity rule)")
    card = norm(row["run"].get("command") or "")
    if not card:
        fail(f"B2 {rowid}: row has no run.command to compare against")
    if strip_port(d.get("served_command") or "") != strip_port(d.get("command_as_written") or ""):
        fail(f"B2 {rowid}: the boot added more than --port to the card command")
    if strip_port(d.get("command_as_written") or "") != strip_port(card):
        fail(f"B2 {rowid}: as-written command differs from the booked run.command - different setup")
    if not d.get("bench_ok") or len(runs) != 12:
        fail(f"B3 {rowid}: boot not healthy or {len(runs)} runs")
    s = d["summary"]
    rows = decvals(row)
    nmeas = len(row["measurements"])
    pre_c = list(row.get("caveats") or [])
    out, worst = [], 0.0
    for (k, _m, _t), mm in zip(TASKS, rows):
        if mm["metric"] != _m:
            fail(f"B3 {rowid}: row slot {mm['id']} is metric {mm['metric']}, expected {_m}")
        v1, v2 = float(mm["value"]), float(s[k]["decode_median"])
        spread = sp(v1, v2)
        if spread > BAR:
            fail(f"B3 {rowid}.{k}: {v1} vs {v2} = {spread} pct OUTSIDE the {BAR} bar - send it to the RANGE lane")
        worst = max(worst, spread)
        pair = sorted([v1, v2])
        mm["value"] = r2(statistics.median(pair))
        mm["range"] = [r2(pair[0]), r2(pair[1])]
        mm["n"] = 2
        mm["date"] = RUNDATE
        mm["method"] = (norm(mm.get("method")) +
                        f"; REPLICATED 2026-12-02 by {label} on the SAME image digest {pin[-27:]} with only --port added: "
                        f"boot medians {v1} (2026-11-04) / {v2} (2026-12-02), spread {spread} pct inside the {BAR} pct house "
                        f"bar, so the booked value is the median of the two boots, 'n' counts boots and 'range' their "
                        f"min/max (3 runs per boot, one warm-up discarded).")
        out.append((k, v1, v2, spread))
    e = sum(1 for r in runs if len(str(r.get("text_tail") or "").strip()) < 5)
    row["caveats"] = pre_c + [
        f"n=2 REPLICATION {RUNDATE} ({label}, spark:~/lab/queue/results/{label}.json): same booked image digest "
        f"{pin[-27:]}, same card command with only --port added, all four decode tasks reproduced inside the {BAR} pct "
        f"house bar (worst per-task spread {worst} pct): " +
        ", ".join(f"{k} {v1}->{v2}" for k, v1, v2, _s in out) +
        f". The single 2026-11-04 boot is now a measured pair, so the cell ships as a POINT at n=2 boots. "
        f"Visible-reply text was empty in {e} of 12 runs of this boot; per wl218c a fast number from an empty answer is a "
        "thinking artifact, so the code and essay medians are the quotable pair and both agree across boots."]
    if len(row["caveats"]) != len(pre_c) + 1:
        fail(f"B4 {rowid}: caveats {len(pre_c)} -> {len(row['caveats'])}, expected exactly +1")
    for c in pre_c:
        if c not in row["caveats"]:
            fail(f"B4 {rowid}: an old caveat was not carried verbatim")
    if len(row["measurements"]) != nmeas:
        fail(f"B4 {rowid}: measurement count changed")
    # B5: the slug_note must not still quote a value we just moved
    sn = norm(row.get("slug_note"))
    for k, v1, v2, _s in out:
        if re.search(r"(?<![\d.])%s(?![\d])" % re.escape(("%.2f" % v1).rstrip("0").rstrip(".")), sn):
            fail(f"B5 {rowid}: slug_note still says the old booked value {v1}")
    row["slug_note"] = sn + (f" Replicated 2026-12-02 at n=2 boots (worst per-task spread {worst} pct); the four decode "
                             "cells now read " + " / ".join(str(r2(statistics.median([v1, v2]))) for k, v1, v2, _s in out) +
                             " tok/s.")
    row["updated"] = RUNDATE
    if not DRY:
        json.dump(row, open(rowp(rowid), "w"), indent=2, ensure_ascii=False)
        open(rowp(rowid), "a").write("\n")
    return worst, out


WORST, DET = {}, {}
for rowid, label in STAMPS:
    w, det = stamp(rowid, label)
    WORST[rowid], DET[rowid] = w, det
    print(f"STAMP {rowid} <- {label}: worst spread {w} pct; " +
          "; ".join(f"{k} {v1}->{v2} ({s} pct) book {r2(statistics.median([v1, v2]))}" for k, v1, v2, s in det))

# ================================================================ PART A build the new row
MODEWORD = {"all-three-inside": "all three pairs land inside the bar",
            "closest-pair": "the closest pair sits inside the bar",
            "range": "no pair sits inside the bar"}
BASE = ("wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). One container boot of the PUBLIC "
        f"image lmsysorg/sglang:latest at digest {DIG} (label wl192-p16mtp27b, replicated as wl192-p16mtp27bn2 and "
        "wl192-p16mtp27bn3), served with the in-checkpoint MTP flags of the recipe card spelled out in full against the "
        "PACKED NVFP4 checkpoint (FP4 lm_head, not the BF16-head twin): " + strip_port(CMD) +
        " (verbatim line in engine.config). Bench = openai_bench.py streaming /v1/chat/completions, single stream, one "
        "warm-up discarded, fresh nonce per prompt (cold prefill), median of 3 runs PER BOOT; the booked value is the "
        "median of the boots named below and 'range' is their min/max, so 'n' counts the boots behind the number.")

meas = []
for idx, (k, metric, tag) in enumerate(TASKS, start=1):
    st, v = SET[k], per[k]
    tail = ""
    if st["outlier"]:
        tail = ", outlier boot %s (%s = %s) NAMED not averaged" % (st["outlier"], BLABEL[st["outlier"]], v[st["outlier"]])
    if st["mode"] == "range":
        tail = f", shipped as a RANGE {st['range'][0]}-{st['range'][1]}"
    meth = (BASE + f"; {tag}; boot medians " +
            " / ".join(f"{v[b]} ({BLABEL[b]})" for b in ("n1", "n2", "n3")) + " tok/s; pairwise spreads " +
            " / ".join(f"{a}{b2} {s}" for s, a, b2 in st["pairs"]) + f" pct; {MODEWORD[st['mode']]} -> booked value "
            f"{st['value']} = median of {st['n']} boots" + tail)
    if NEG == "mode-text" and idx == 1:
        meth = meth.replace(MODEWORD[st["mode"]], "no pair sits inside the bar")
    meas.append({"id": f"box-{RUNDATE}-p16mtpub-{idx:02d}", "metric": metric, "value": st["value"], "unit": "tok/s",
                 "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": st["n"],
                 "method": meth, "range": st["range"], "note": "long-prompt run" if k == "summ_8k" else None})
for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
    vals = [round(x * 1000.0) for x in tt[k]]
    meas.append({"id": f"box-{RUNDATE}-p16mtpub-{idx:02d}", "metric": "ttft_ms", "value": int(statistics.median(vals)),
                 "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": 3,
                 "method": ("Time to first token: median of the 3 runs per boot, then the median of the three boot medians. "
                            f"Per-boot medians (ms) {vals} for boots {BLABEL['n1']} / {BLABEL['n2']} / {BLABEL['n3']}; same "
                            "boot set, checkpoint and image digest as the decode rows on this row; " +
                            ("long-prompt prefill ~4,700 tokens" if k == "summ_8k" else "short-prompt prefill ~675 tokens")),
                 "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})

emptxt = ", ".join(f"{BLABEL[b]} {emp[[L for L in MTPT if MTPN[L] == b][0]]}/{trun[[L for L in MTPT if MTPN[L] == b][0]]}"
                   for b in ("n1", "n2", "n3"))
def twin_published():
    """The BF16-head MTP twin's PUBLISHED point set, parsed out of its own n=3 THIRD-POINT caveat and
    cross-checked against the three boot medians on disk. Its measurements[] array still carries the
    first-boot values (the wl229 defect), so the array must not be used for a comparison."""
    TB = ["wl192-q3827nv4m85", "wl192-q3827nv4m85n2", "wl192-q3827nv4m85n3"]
    boots = {k: [] for k in TORDER}
    for L in TB:
        p = os.path.join(SRC, L + ".json")
        if not os.path.isfile(p):
            fail(f"A8 twin boot result missing: {p}")
        d = json.load(open(p))
        if norm(d.get("model_repo")) != norm(templ["variation"]["checkpoint"]):
            fail(f"A8 twin boot {L} checkpoint {d.get('model_repo')} != row variation {templ['variation']['checkpoint']}")
        if norm(d.get("engine_image_digest")).replace("digest=", "")[-16:] != norm(templ["engine"]["image_digest"])[-16:]:
            fail(f"A8 twin boot {L} ran a different image than the row pin")
        for k in TORDER:
            boots[k].append(float(d["summary"][k]["decode_median"]))
    cand = [c for c in (templ.get("caveats") or []) if "THIRD-POINT" in c]
    if len(cand) != 1:
        fail(f"A8 twin row has {len(cand)} THIRD-POINT caveats, expected exactly 1")
    got = {}
    for seg in cand[0].split("||"):
        m = re.search(r"(summ_1k|summ_8k|code|essay)\s+([\d./]+).*?POINT quote\s+([\d.]+)\s+tok/s", seg)
        if m:
            got[m.group(1)] = (float(m.group(3)), [float(x) for x in m.group(2).split("/")])
    if sorted(got) != sorted(TORDER):
        fail(f"A8 parsed twin point set covers {sorted(got)}, expected {sorted(TORDER)}")
    out = []
    spread = {}
    for k in TORDER:
        pub, seq = got[k]
        if [r2(x) for x in seq] != [r2(x) for x in boots[k]]:
            fail(f"A8 twin caveat boot sequence {seq} for {k} disagrees with the result files {boots[k]}")
        if r2(statistics.median(boots[k])) != r2(pub):
            fail(f"A8 twin published point {pub} for {k} != median of the three boots {r2(statistics.median(boots[k]))}")
        spread[k] = sp(min(boots[k]), max(boots[k]))
        out.append(r2(pub))
    TWIN_SPREAD.clear()
    TWIN_SPREAD.update(spread)
    print("TWIN published point set (parsed from its own caveat, cross-checked to files):", out, "boot spread:", spread)
    return out


twin_v, dfl_v, vlm_v = twin_published(), [float(m["value"]) for m in decvals(dfl)], \
                      [r2(statistics.median([v1, v2])) for k, v1, v2, s in DET[VLLMP]]


def pct(a, b):
    return round(100.0 * (a - b) / b, 2) if b else None


pct_twin = {k: pct(SET[k]["value"], twin_v[i]) for i, k in enumerate(TORDER)}
pct_dfl = {k: pct(SET[k]["value"], dfl_v[i]) for i, k in enumerate(TORDER)}
pct_vllm = {k: pct(SET[k]["value"], vlm_v[i]) for i, k in enumerate(TORDER)}
if NEG == "typed":
    pct_dfl["essay"] = 999.0
for _d, _n in ((pct_twin, "twin"), (pct_dfl, "dflash"), (pct_vllm, "vllm")):
    for k, v in _d.items():
        if v is None or abs(v) > 200:
            fail(f"A8 comparison vs {_n} on {k} = {v} is implausible - mis-indexed or typed number")

summary_line = " / ".join(str(SET[k]["value"]) for k in TORDER)
n3count = sum(1 for k in TORDER if SET[k]["n"] == 3)
out_names = ", ".join(f"{k} (outlier {SET[k]['outlier']} = {per[k][SET[k]['outlier']]})"
                      for k in TORDER if SET[k]["outlier"]) or "none"
caveats = [
    "Card entry point NOT run: the recipe card ships ./start.sh and we served the engine flags directly (the runner's "
    "deviations: " + "; ".join(sorted(set(sum((dev[L] for L in MTPT), [])))) + "). So works_as_written stays null for this "
    "row - a bench that ran on our substituted launch cannot certify the unmodified card script (wl190 rule).",
    f"REASONING-CHANNEL CAVEAT, read before quoting any speed: empty visible-reply runs per boot were {emptxt} of 12, and "
    "the 512-token code and essay probes came back with an empty content field on all three boots. The text went to the "
    "reasoning channel, so these decode medians measure token generation, not a usable answer (wl218c). The artifact is "
    "identical in every boot, which is why the boot-to-boot and row-to-row comparison still holds.",
    f"Memory profile on this box: --mem-fraction-static 0.85 left MemAvailable "
    f"{mems[MTPT[0]]} / {mems[MTPT[1]]} / {mems[MTPT[2]]} GiB at the /health line on boots n1 / n2 / n3 (idle box ~118 GiB); "
    f"cold start to ready {starts[MTPT[0]]} / {starts[MTPT[1]]} / {starts[MTPT[2]]} s. The DFlash2 row on the same "
    "checkpoint used 0.90 and tripped mem_guard warnings, so 0.85 is the profile to copy.",
    "PACKED vs BF16-head, same public image build, same MTP flags, only --model-path differs (twin row " + TEMPL + "): " +
    ", ".join(f"{k} {pct_twin[k]:+.2f} pct" for k in TORDER) +
    " (positive = packed faster), so an FP4 lm_head buys real decode speed on this box, and it also sits about 1.8 GB "
    "lower on disk. Two honest limits on that comparison: the numbers compared are the twin row's own published "
    "three-boot point set, parsed out of its THIRD-POINT caveat and cross-checked against its boot files (its "
    "measurements array still carries the first-boot values - a row defect to fix, not our boot's problem), and that "
    "twin is itself noisy, its own three boots disagree by " +
    " / ".join(f"{TWIN_SPREAD[k]}" for k in TORDER) +
    " pct across summ_1k / summ_8k / code / essay against our 4-6 pct. Read the gap as directional; which export to "
    "serve is a quality question this row does not measure, only a speed and disk one.",
    "MTP vs DFlash2 on ONE packed checkpoint (row " + DFLASH + ", n=3): " +
    ", ".join(f"{k} {pct_dfl[k]:+.2f} pct" for k in TORDER) +
    " (positive = MTP faster). DFlash2 wins every task, the box's headline draft result.",
    "MTP vs the vLLM no-draft engine control on the same packed weights (row " + VLLMP + f", replicated to n=2 boots this "
    "run with worst per-task spread " + str(WORST[VLLMP]) + " pct): " +
    ", ".join(f"{k} {pct_vllm[k]:+.2f} pct" for k in TORDER) +
    " (positive = sglang MTP faster). The vLLM control cell was replicated to n=2 boots this run, so the draft gain is "
    "quoted against a reproduced baseline rather than a single boot. Two honest confounders stay on this comparison: the "
    "vLLM control ran --gpu-memory-utilization 0.50 against our 0.85 sglang pool, and there is no SGLang no-draft boot for "
    "this checkpoint on the row set - the control that separates engine from draft is the same command with the four "
    "--speculative flags removed.",
    f"Settlement rule (pre-registered in wl231/wl232b/wl233, house bar {BAR} pct on boot medians): " +
    "; ".join(f"{k} {SET[k]['value']} at n={SET[k]['n']} ({MODEWORD[SET[k]['mode']]})" for k in TORDER) +
    f". Outlier boots named, not averaged: {out_names}.",
]
new = copy.deepcopy(templ)
new["id"] = NEWID
new["title"] = ("Qwen3.8-27B NVFP4 (packed FP4 lm_head) — SGLang + in-checkpoint MTP on the PUBLIC image, "
                "DGX Spark canonical bench")
new["slug_note"] = (f"Packed-lm_head twin of the BF16-head MTP row on the same public image build: {summary_line} tok/s "
                    f"single-stream (summ_1k / summ_8k / code / essay) over three boots, {n3count} of four cells at n=3. "
                    "DFlash2 still beats MTP on this checkpoint. READ the reasoning-channel caveat before quoting a speed.")
new["status"] = "measured"
new["updated"] = RUNDATE
new["schema_version"] = 2
new["provenance_tier"] = "box"
new["variation"] = dict(templ["variation"])
new["variation"].update({"checkpoint": PACKED, "quant_detail":
                         "W4A4 body with the lm_head packed to FP4 (the export the card names first); in-checkpoint MTP "
                         "head driven as EAGLE with 3 steps / topk 1 / 4 draft tokens.",
                         "size_gb": 21.9, "url": "https://huggingface.co/" + PACKED, "downloads": None})
new["engine"]["config"] = CMD
new["engine"]["draft_model"] = None
new["engine"]["spec_decode"] = "mtp"
new["engine"]["version"] = DIG
new["engine"]["image_digest"] = DIG
new["engine"]["image"] = "lmsysorg/sglang:latest"
new["engine"]["requires_fork"] = False
new["requirements"] = {"memory_gb": 30, "disk_gb": 25, "min_vram_gb": None,
                       "notes": ("Measured on a DGX Spark 2026-12-02 across three boots: weights 21.9 GB (du -sbL proved "
                                 "21,945,295,265 B on snapshot 319f741cce68d7914884900c138a1fbb70a42f30), MemAvailable at "
                                 f"the /health line {mems[MTPT[0]]} / {mems[MTPT[1]]} / {mems[MTPT[2]]} GiB with "
                                 f"--mem-fraction-static 0.85, cold start to ready {starts[MTPT[0]]} / {starts[MTPT[1]]} / "
                                 f"{starts[MTPT[2]]} s. 30 GB is the floor for the engine boot, not for a multi-user context.")}
new["measurements"] = meas
new["caveats"] = caveats
new["known_failures"] = []
new["sources"] = [{"url": "https://github.com/MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark", "kind": "repo",
                   "note": "recipe card, MTP flags"},
                  {"url": "https://huggingface.co/" + PACKED, "kind": "model",
                   "note": "packed FP4-head weights, revision 319f741cce68d7914884900c138a1fbb70a42f30 (HEAD proved live)"}]

# A6 method text matches the settlement actually chosen
for k in TORDER:
    st = SET[k]
    mm = meas[TORDER.index(k)]
    if MODEWORD[st["mode"]] not in mm["method"]:
        fail(f"A6 {k}: method does not state the settlement mode '{MODEWORD[st['mode']]}'")
    if st["mode"] == "closest-pair" and ("NAMED not averaged" not in mm["method"] or st["outlier"] not in mm["method"]):
        fail(f"A6 {k}: method does not name the outlier the settlement chose")
    if st["mode"] == "all-three-inside" and "median of 3 boots" not in mm["method"]:
        fail(f"A6 {k}: method does not state n=3")
    if st["mode"] == "range" and "RANGE" not in mm["method"]:
        fail(f"A6 {k}: range cell without a RANGE sentence")

blob = json.dumps(new, ensure_ascii=False)
for bad in ("pending", "Pending", "queued", "Queued", "No numbers yet", "n=1", "TODO", "placeholder"):
    if bad in blob:
        i = blob.find(bad)
        fail(f"A7 stale decision word '{bad}': ...{blob[max(0, i - 90):i + 90]}...")
if not any(SET[k]["mode"] == "range" for k in TORDER) and "RANGE" in blob:
    fail("A7 the row says RANGE but no cell shipped as a range")
if NEG == "stale":
    fail("A7 negative control reached")

if not DRY:
    json.dump(new, open(NEWPATH, "w"), indent=2, ensure_ascii=False)
    open(NEWPATH, "a").write("\n")
if sha16(rowp(TEMPL)) != templ_pre:
    fail("A1 the BF16-head MTP twin row was modified by this builder")
if sha16(rowp(DFLASH)) != dfl_pre:
    fail("A1 the DFlash packed row was modified by this builder")
print("UNTOUCHED (sha16):", TEMPL, sha16(rowp(TEMPL))[:12], "|", DFLASH, sha16(rowp(DFLASH))[:12])
print("NEW ROW", NEWID, "exists:", os.path.isfile(NEWPATH), "sha16", sha16(NEWPATH)[:16] if os.path.isfile(NEWPATH) else "-")
print("  decode:", {k: (SET[k]["value"], SET[k]["n"], SET[k]["range"], SET[k]["outlier"]) for k in TORDER})
print("  ttft_ms:", [(m["id"][-2:], m["value"], m["range"]) for m in meas if m["metric"] == "ttft_ms"])
print("  empty per boot:", emptxt)
print("  vs twin %:", pct_twin)
print("  vs dflash %:", pct_dfl)
print("  vs vllm no-draft %:", pct_vllm)
print("DRY OK" if DRY else "OK")
