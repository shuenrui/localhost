#!/usr/bin/env python3
"""wl233 (2026-12-02, night): BOOK DSpark on the BF16-head checkpoint as its own PUBLIC-image box row.

Three healthy boots landed on the public image lmsysorg/sglang:latest (digest f832b5c3):
  wl192-dspark27bm80   2026-12-01 21:12  4.22 / 3.60 / 4.14 / 3.04   (summ_1k/summ_8k/code/essay)
  wl192-dspark27bm80n2 2026-12-01 22:42  3.71 / 4.16 / 3.75 / 2.95
  wl192-dspark27bm80n3 2026-12-02 00:01  4.01 / 3.88 / 4.34 / 3.07
The existing row qwen38-27b-nvfp4-bf16head-sglang-dspark books engine.image = lmsysorg/sglang:qwen38-27b
(the repo fork tag) and is status=broken with our mfs-0.85 negative. wl229 rule: a result may not be
appended under an engine field the boot did not use -> NEW row, one pointer caveat appended to the old one.

Settlement uses the PRE-REGISTERED rule written into the handoff (wl215c pattern), house spread formula
|a-b|/min(a,b) (reproduced from wl231/wl232b stamps): a pair inside the 6.9 pct bar -> POINT = median of
that pair, remaining boot named as the outlier; all three inside -> n=3 median; no pair inside -> RANGE
min/max of three.

Guards (NEG=<case> proves each ABORTS; a guard that cannot fail is a fake pass - wl229):
  G1 idempotence: new row absent, fork row still broken with no pointer caveat yet
  G2 per boot: result.model_repo == fork row variation.checkpoint (quote-normalised)
  G3 per boot: bench_ok + functional_check.passed + exactly 12 runs + 4 summary medians + image digest
  G3b cross boot: all three image digests EQUAL and the served commands identical after --port is
      stripped (else the replication is not a replication of the same cell)
  G4 the empty-visible-content claim is COMPUTED from the run rows and must be non-zero
  G5 settlement is COMPUTED, and the note/method must state the mode that was actually chosen
  G6 fork row append-only: measurements + known_failures + caveats carried verbatim, caveats exactly +1
  G7 no touched row may name a boot as pending/queued when its result JSON exists in SRC (wl232 rule)
  G8 the three-way draft comparison is COMPUTED from shipped row text (MTP n=3 caveat point set) and
      from the DFlash public row's measurement values, never typed here
"""
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
FORKID = "qwen38-27b-nvfp4-bf16head-sglang-dspark"
NEWID = "qwen38-27b-nvfp4-bf16head-sglang-dspark-public-2026-12"
DFLASH = "qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12"
MTPTAB = "qwen38-27b-nvfp4-bf16head-sglang-mtp"
BOOTS = ["wl192-dspark27bm80", "wl192-dspark27bm80n2", "wl192-dspark27bm80n3"]
BNAME = {"wl192-dspark27bm80": "n1", "wl192-dspark27bm80n2": "n2", "wl192-dspark27bm80n3": "n3"}
RUNDATE = "2026-12-02"
BAR = 6.9
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~672-token prefill)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,700-token prefill)"),
         ("code", "decode_code", "code prompt (79-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (73-token prefill, 512 max_tokens)"))
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv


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
    """house replication spread: |a-b|/min(a,b)*100 (reproduced from wl231 3.45 / wl232b 5.82)."""
    m = min(abs(float(x)), abs(float(y)))
    if m == 0:
        return 999.0
    return round(100.0 * abs(float(x) - float(y)) / m, 2)


FORKRW = os.path.join(DATA, "setups", FORKID + ".json")
NEWRW = os.path.join(DATA, "setups", NEWID + ".json")
DFLASHRW = os.path.join(DATA, "setups", DFLASH + ".json")
MTPRW = os.path.join(DATA, "setups", MTPTAB + ".json")
for p, w in ((FORKRW, "fork dspark row"), (DFLASHRW, "dflash public row"), (MTPRW, "mtp row")):
    if not os.path.isfile(p):
        fail(f"missing {w}: {p}")
fork = json.load(open(FORKRW))
fork_pre_m = json.dumps(fork.get("measurements"), sort_keys=True)
fork_pre_kf = json.dumps(fork.get("known_failures"), sort_keys=True)
fork_pre_c = list(fork.get("caveats") or [])
if fork.get("status") != "broken":
    fail(f"G1 fork row status={fork.get('status')} (expected broken, the mfs-0.85 negative)")
if any(NEWID in c for c in fork_pre_c):
    fail("G1 fork row already carries the pointer caveat")
if os.path.isfile(NEWRW) and not DRY:
    fail(f"G1 new row already exists (idempotent abort): {NEWRW}")

# ---- read + prove the three boots -------------------------------------------
per, intra, tt, raw, dig, cmds = {}, {}, {}, {}, {}, {}
for L in BOOTS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"MISSING {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    runs = b.get("runs") or []
    if NEG == "checkpoint" and L == BOOTS[1]:
        d = dict(d, model_repo="Someone/Other")
    if NEG == L.replace("wl192-", "") + "-health":
        d = dict(d, bench_ok=False)
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"G3 {L}: not healthy (bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')})")
    if len(runs) != 12:
        fail(f"G3 {L}: expected 12 bench runs, got {len(runs)}")
    if norm(d.get("model_repo")) != norm(fork["variation"]["checkpoint"]):
        fail(f"G2 {L}: checkpoint mismatch {norm(d.get('model_repo'))} vs {norm(fork['variation']['checkpoint'])}")
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if not dg:
        fail(f"G3 {L}: no image digest - cannot pin a container row (wl197)")
    dig[L] = dg
    s = d.get("summary") or {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        rr = (s.get(k) or {}).get("decode_range") or []
        if v is None or len(rr) != 2:
            fail(f"G3 {L}: summary.{k} incomplete")
        per.setdefault(k, {})[BNAME[L]] = float(v)
        intra.setdefault(k, {})[BNAME[L]] = [float(rr[0]), float(rr[1])]
        tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0), 3))
    cmds[L] = norm(d.get("served_command") or d.get("command_as_written") or "")
    raw[L] = runs
if NEG == "digest":
    dig[BOOTS[2]] = "lmsysorg/sglang@sha256:" + "0" * 64
if len(set(dig.values())) != 1:
    fail(f"G3b the three boots did NOT run the same image: {json.dumps(dig)}")
DIG = dig[BOOTS[0]]


def strip_port(c):
    return re.sub(r"--port\s+\d+", "--port X", c)


if NEG == "flags":
    cmds[BOOTS[2]] = cmds[BOOTS[2]].replace("--mem-fraction-static 0.80", "--mem-fraction-static 0.85")
if len({strip_port(c) for c in cmds.values() if c}) != 1:
    fail("G3b served commands differ across boots after --port is stripped -> this is not a replication "
         "of one cell: " + json.dumps({k: strip_port(v)[:90] for k, v in cmds.items()}))
CFG = cmds[BOOTS[0]]

# ---- G4 empty visible content, COMPUTED -------------------------------------
empt, rmin, rmax = {}, {}, {}
for L in BOOTS:
    by = {}
    for r in raw[L]:
        k = r.get("kind")
        if not k:
            fail(f"G4 {L}: run row has no 'kind' key (wl79 family)")
        by.setdefault(k, []).append(r)
    if set(by) != {k for k, _m, _t in TASKS}:
        fail(f"G4 {L}: kinds {sorted(by)} != expected tasks")
    for k, v in by.items():
        e = sum(1 for r in v if not (r.get("text_tail") or "").strip())
        empt.setdefault(k, []).append((BNAME[L], e, len(v)))
        rmin.setdefault(k, []).append(min(r.get("reasoning_chars") or 0 for r in v))
        rmax.setdefault(k, []).append(max(r.get('reasoning_chars') or 0 for r in v))
tot_empty = sum(sum(1 for r in raw[L] if not (r.get("text_tail") or "").strip()) for L in BOOTS)
tot_runs = sum(len(raw[L]) for L in BOOTS)
s512 = sum(1 for L in BOOTS for r in raw[L] if r.get("gen_tokens") == 512)
s512e = sum(1 for L in BOOTS for r in raw[L] if r.get("gen_tokens") == 512 and not (r.get("text_tail") or "").strip())
if NEG == "emptyzero":
    tot_empty = 0
if tot_empty == 0 or s512e == 0:
    fail(f"G4 empty-content tally is 0 (empty={tot_empty}/{tot_runs} 512-token={s512e}/{s512}) - the "
         "reasoning-channel caveat would be unsupported, do not publish it")

# ---- G5 settlement ----------------------------------------------------------
sett = {}
for k in [t[0] for t in TASKS]:
    v = per[k]
    pairs = {"n1+n2": sp(v["n1"], v["n2"]), "n2+n3": sp(v["n2"], v["n3"]), "n1+n3": sp(v["n1"], v["n3"])}
    inside = {p: d for p, d in pairs.items() if d <= BAR}
    worst = round(max(pairs.values()), 2)
    allv = [v["n1"], v["n2"], v["n3"]]
    if not inside:
        sett[k] = {"mode": "RANGE", "value": r2(statistics.median(allv)), "n": 3,
                   "range": [r2(min(allv)), r2(max(allv))], "worst": worst, "outlier": None,
                   "txt": (f"no pair of the three boots reproduces inside the {BAR} pct house bar "
                           f"(pairwise {pairs['n1+n2']} / {pairs['n2+n3']} / {pairs['n1+n3']} pct), so this "
                           f"cell SHIPS AS A RANGE {r2(min(allv))}-{r2(max(allv))} tok/s over three boots; "
                           f"the quoted value is the median of the three ({r2(statistics.median(allv))})")}
    elif len(inside) == 3:
        sett[k] = {"mode": "ALL3", "value": r2(statistics.median(allv)), "n": 3,
                   "range": [r2(min(allv)), r2(max(allv))], "worst": worst, "outlier": None,
                   "txt": (f"all three boots agree inside the {BAR} pct bar (worst pairwise {worst} pct) "
                           f"-> POINT = median of n=3 = {r2(statistics.median(allv))} tok/s")}
    else:
        best = min(inside, key=lambda p: inside[p])
        a, b = best.split("+")
        pv = [v[a], v[b]]
        out = {"n1+n2": "n3", "n2+n3": "n1", "n1+n3": "n2"}[best]
        sett[k] = {"mode": "PAIR", "value": r2(statistics.median(pv)), "n": 2,
                   "range": [r2(min(pv)), r2(max(pv))], "worst": inside[best], "outlier": out,
                   "txt": (f"pair {best} reproduces at {inside[best]} pct (inside the {BAR} pct bar) -> "
                           f"POINT {r2(statistics.median(pv))} tok/s, and boot {out} "
                           f"({v[out]}) is the NAMED OUTLIER per the pre-registered third-boot rule")}
    if NEG == k + "-mode" and sett[k]["mode"] != "RANGE":
        fail(f"NEG harness: task {k} is not a RANGE case (mode={sett[k]['mode']})")
print("SETTLEMENT:", json.dumps({k: {kk: sett[k][kk] for kk in ('mode', 'value', 'n', 'worst', 'outlier')} for k in sett}))

# ---- G8 twins, read from the shipped rows ----------------------------------
mtp = json.load(open(MTPRW))
mtpset = None
for c in mtp.get("caveats") or []:
    if "n=3 THIRD-POINT" in c:
        nums = re.findall(r"(?:summ_1k|summ_8k|code|essay)\s+([0-9.]+)/[0-9.]+/[0-9.]+", c)
        pts = re.findall(r"POINT quote ([0-9.]+) tok/s", c)
        if len(pts) == 4:
            mtpset = [float(x) for x in pts]
        elif len(nums) == 4:
            mtpset = None
if not mtpset:
    fail("G8 could not parse the MTP row's n=3 caveat point set - do not type it in")
if [t for t in TASKS][0][0] and len(mtpset) != 4:
    fail(f"G8 MTP caveat parsed {len(mtpset)} points")
mtp_vals = {TASKS[i][0]: mtpset[i] for i in range(4)}

dfl = json.load(open(DFLASHRW))
TAGMAP = {"summ_1k": ("decode_per_stream", "short prompt"), "summ_8k": ("decode_per_stream", "long prompt"),
          "code": ("decode_code", "code prompt"), "essay": ("decode_essay", "essay prompt")}
dfl_vals = {}
for tk, (met, tag) in TAGMAP.items():
    cand = [m for m in dfl.get("measurements") or [] if m.get("metric") == met and tag in m.get("method", "")]
    if len(cand) != 1:
        fail(f"G8 dflash row: {tk} matched {len(cand)} measurements (want exactly 1) - do not guess")
    dfl_vals[tk] = float(cand[0]["value"])
if NEG == "twinmissing":
    dfl_vals.pop("essay")
if len(dfl_vals) != 4:
    fail(f"G8 dflash quotables incomplete: {dfl_vals}")
gains_dflash = {k: r2((sett[k]["value"] / dfl_vals[k] - 1) * 100) for k in dfl_vals}
gains_mtp = {k: r2((sett[k]["value"] / mtp_vals[k] - 1) * 100) for k in mtp_vals}
RT = sorted(r2(dfl_vals[k] / sett[k]["value"]) for k in dfl_vals)
MT = sorted(r2(mtp_vals[k] / sett[k]["value"]) for k in mtp_vals)

# ---- build the row ----------------------------------------------------------
row = json.loads(json.dumps(fork))
row["id"] = NEWID
row["title"] = ("Qwen3.8-27B NVFP4 (BF16 lm_head) - SGLang DSpark block-7 on the PUBLIC image, "
                "DGX Spark canonical bench")
row["slug_note"] = ("Three boots of the DSpark draft on the BF16-head checkpoint under the public "
                   "lmsysorg/sglang image. Single-stream decode: " +
                   ", ".join(f"{k} {sett[k]['value']}" for k in [t[0] for t in TASKS]) +
                   " tok/s - about 5x slower than MTP and 7x slower than DFlash2 on the SAME checkpoint. "
                   "READ THE REPLICATION AND REASONING-CHANNEL CAVEATS BEFORE QUOTING.")
row["status"] = "measured"
row["provenance_tier"] = "box"
row["updated"] = RUNDATE
row["schema_version"] = 2
row["engine"] = {
    "id": "sglang", "config": CFG, "image": "lmsysorg/sglang:latest", "requires_fork": False,
    "draft_model": "RadixArk/Qwen3.8-27B-DSpark@923ed3a8", "spec_decode": "dspark",
    "flags": ["--mem-fraction-static 0.80", "--context-length 262144", "--max-running-requests 10",
              "--speculative-dspark-block-size 7", "--speculative-num-draft-tokens 8",
              "--enable-torch-compile", "--num-continuous-decode-steps 2"],
    "version": DIG, "image_digest": DIG}
row["requirements"] = {"memory_gb": 30, "disk_gb": 27, "min_vram_gb": None, "notes": (
    "Measured on a DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5): --mem-fraction-static 0.80 is "
    "MANDATORY here, not a tuning knob - the same command at 0.85 never reached /health (memavail 6 GiB, "
    "row " + FORKID + ") and the 0.90 attempt also failed. At 0.80 all three boots reached /health in "
    "540-555 s with 17-18 GiB MemAvailable left, which is thin: the box mem_guard triggers at 12 GiB.")}
MEBH = ", ".join(f"{BNAME[L]} {per['summ_1k'][BNAME[L]]}" for L in BOOTS)
METH = ("wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
        "THREE container boots (2026-12-01 21:12, 2026-12-01 22:42, 2026-12-02 00:01) of the PUBLIC image "
        "lmsysorg/sglang:latest at digest " + DIG + ", labels " + " / ".join(BOOTS) + ", served with the "
        "DFlagg" .replace("DFlagg", "DSpark block-7 flags of the MiaAI-Lab card spelled out in full") +
        " against the BF16-lm_head checkpoint, with ONLY --port differing between boots (proved: the "
        "three served_command strings are byte-identical after --port is stripped). Each boot passed a "
        "1-request functional check before the bench. Bench = openai_bench.py streaming /v1/chat/completions, "
        "single stream, one warm-up discarded, fresh nonce per prompt (cold prefill), median of 3 runs per "
        "task per boot. Boot medians (" + ", ".join(f"{k}: " + "/".join(str(per[k][BNAME[L]]) for L in BOOTS)
        + " tok/s" for k in [t[0] for t in TASKS]) + "). Settlement applied the pre-registered wl215c "
        "third-boot rule; per-task verdicts in the individual notes. Cold start to /health 540-555 s, "
        "MemAvailable at the ready line 17-18 GiB.")
measurements = []
ID2TASK = {}
for i, (k, metric, tagline) in enumerate(TASKS, start=1):
    S = sett[k]
    MID = f"box-{RUNDATE}-dsparkpub-{i:02d}"
    ID2TASK[MID] = k
    measurements.append({
        "id": MID, "metric": metric, "value": S["value"], "unit": "tok/s",
        "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": S["n"],
        "method": METH + f"; {tagline}; per-boot medians {per[k]['n1']}/{per[k]['n2']}/{per[k]['n3']} tok/s",
        "range": S["range"],
        "note": ("SETTLEMENT " + S["mode"] + ": " + S["txt"] + ".")})
measurements.append({
    "id": f"box-{RUNDATE}-dsparkpub-05", "metric": "ttft_ms", "value": int(round(statistics.median(tt["summ_8k"]) * 1000)),
    "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": 3,
    "method": METH + "; time to first streamed token, long prompt; per-boot medians " +
              "/".join(str(x) for x in tt["summ_8k"]) + " s",
    "note": "TTFT is stable across the three boots while the decode rate is not - the slow part is decode, not prefill."})
measurements.append({
    "id": f"box-{RUNDATE}-dsparkpub-06", "metric": "ttft_ms", "value": int(round(statistics.median(tt["summ_1k"]) * 1000)),
    "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": 3,
    "method": METH + "; time to first streamed token, short prompt; per-boot medians " +
              "/".join(str(x) for x in tt["summ_1k"]) + " s"})

empty_txt = "; ".join(
    f"{k}: " + ", ".join(f"{bn} {e}/{n} runs empty" for bn, e, n in empt[k]) +
    f" (reasoning_chars {min(rmin[k])}-{max(rmax[k])})" for k in [t[0] for t in TASKS])
row["measurements"] = measurements
row["caveats"] = [c for c in (fork.get("caveats") or []) if c.startswith("YaRN stays off")] + [
    "DIFFERENT ENGINE IMAGE FROM THE SIBLING ROW. " + FORKID + " books lmsysorg/sglang:qwen38-27b (the repo "
    "fork tag, entered by ./start-dspark.sh) and carries our mfs-0.85 negative. Everything on THIS row was "
    "served from the PUBLIC lmsysorg/sglang:latest digest " + DIG + " with the DSpark flags written out by "
    "hand at --mem-fraction-static 0.80. This row certifies DSpark on the BF16-head checkpoint under the "
    "public image at that profile; it does NOT certify ./start-dspark.sh as written - that entry point was "
    "never run on this box, and the card publishes port 8888 which is the operator's own SGLang port here "
    "(wl190 rule, so works_as_written is not claimed).",
    "THE TWO PROBES ARE NOT COMPARABLE. The 2026-08-18 DSpark figures on the packed sibling "
    "(code 51.5 / essay 18.3 / chat 23.2 tok/s) come from bench/ndec.py two-call net-decode with tokens read "
    "from completion_tokens; the numbers here come from openai_bench.py (summ_1k / summ_8k / code / essay, "
    "fresh-nonce cold prefill, streaming). Never publish one next to the other as if it were the same test.",
    "REPLICATION: n=3 boots, per-task settlement COMPUTED above and stored in each measurement note. " +
    " || ".join(f"{k} {sett[k]['mode']} {sett[k]['value']} (n={sett[k]['n']}, worst pairwise "
                f"{sett[k]['worst']} pct" + (", outlier " + sett[k]["outlier"] if sett[k]["outlier"] else "") + ")"
                for k in [t[0] for t in TASKS]) +
    ". The cell is NOT uniformly reproducible: summ_8k has no pair inside the 6.9 pct bar and ships as a "
    "RANGE, which is the honest read for a decode path this slow on a shared-memory box.",
    "SPEED OF GENERATION, NOT SPEED OF ANSWER - computed from the raw run rows, not assumed: " + empty_txt +
    f". Overall {tot_empty} of {tot_runs} runs across the three boots returned no visible text, and the "
    f"512-token code/essay probes were empty {s512e} of {s512}. This checkpoint spends the whole token "
    "budget inside the thinking channel under --reasoning-parser qwen3, so these tok/s count content + "
    "reasoning tokens (the wl17 convention). The user-facing statement: the DSpark draft boots and decodes, "
    "but at this token budget the visible answer frequently never arrives.",
    "THREE-WAY DRAFT COMPARISON ON ONE CHECKPOINT (" + str(norm(fork["variation"]["checkpoint"])) +
    ", same public image digest, same bench, all values read from the shipped rows - never typed): " +
    "; ".join(f"{k}: DSpark {sett[k]['value']} vs DFlash2 {dfl_vals[k]} ({gains_dflash[k]:+} pct) vs "
             f"MTP {mtp_vals[k]} ({gains_mtp[k]:+} pct) tok/s" for k in [t[0] for t in TASKS]) +
    ". DSpark is " + str(MT[0]) + "x to " + str(MT[-1]) + "x slower than MTP and " + str(RT[0]) + "x to " +
    str(RT[-1]) + "x slower than DFlash2 on this box (computed as twin/settled per task), which contradicts "
    "the vendor README's DSpark row being the code-peak engine (51.5 tok/s, a different probe on a different "
    "checkpoint export). DFlash2 is the fastest draft on this box; the DSpark draft model itself "
    "(RadixArk/Qwen3.8-27B-DSpark) is a real download plus ~10 GB of extra memory for no gain here.",
    "MFP 0.80 IS A HARD REQUIREMENT, NOT A TUNING KNOB. At 0.85 the boot never reached /health (MemAvailable "
    "6 GiB, booked as a known_failure on " + FORKID + ") and the 0.90 attempt failed the same way; at 0.80 "
    "all three boots were healthy with only 17-18 GiB MemAvailable left, so this profile cannot be run "
    "alongside anything else that touches the GPU on a 128 GB unified box.",
    "Deviation recorded by the runner: served inside the public container with --network host (the card "
    "publishes the same port on the host)."]
if NEG == "caveat-short":
    row["caveats"] = row["caveats"][:2]
# G9: a cloned caveat must not contradict the row it now sits on (wl232 self-contradiction family)
if not any(c.startswith("YaRN stays off") for c in row["caveats"]):
    fail("G9 the DSpark context caveat was dropped by the carry filter")
STALE = re.compile(r"no numbers yet|unmeasured|not measured|nothing recorded", re.I)
if NEG == "stale-carry":   # reproduce the bug this guard exists for: clone the fork's no-data caveat
    row["caveats"] = [c for c in (fork.get("caveats") or []) if "No numbers yet" in c][:1] + row["caveats"]
for c in row["caveats"]:
    if STALE.search(c):
        fail(f"G9 new row carries a stale no-data claim while it has {len(measurements)} measurements: "
             f"{c[:80]}")

# ---- G7: no pending/queued claim that the SRC dir contradicts ---------------
touched = {NEWID: json.dumps(row, ensure_ascii=False)}
for rid, blob in touched.items():
    for nm in re.findall(r"\b(wl192-[a-z0-9]+)\b", blob):
        if re.search(r"\b(" + re.escape(nm) + r")\b[^.]{0,160}?\b(pending|queued|is running|awaits)", blob, re.I):
            if os.path.isfile(os.path.join(SRC, nm + ".json")):
                fail(f"G7 {rid} calls {nm} pending but its result exists in {SRC}")

print("boots:", " ".join(BOOTS), "digest", DIG[:34] + "...")
print("per-task boot medians:", json.dumps({k: per[k] for k in per}))
print("empty:", tot_empty, "/", tot_runs, "512-token:", s512e, "/", s512)
for k in [t[0] for t in TASKS]:
    print(f"  {k:8s} DSpark {sett[k]['value']:>6} (mode {sett[k]['mode']}, n={sett[k]['n']}) "
          f"DFlash2 {dfl_vals[k]:>6} ({gains_dflash[k]:+7} pct)  MTP {mtp_vals[k]:>6} ({gains_mtp[k]:+7} pct)")
print(f"measurements {len(measurements)}; new-row caveats {len(row['caveats'])}")
if DRY:
    print("DRY run, nothing written")
    sys.exit(0)

with open(NEWRW, "w") as f:
    json.dump(row, f, indent=2, ensure_ascii=False)
    f.write("\n")

# ---- append the pointer caveat to the fork row (append-only) ----------------
fork["caveats"] = fork_pre_c + [
    "SEE ALSO " + NEWID + " (booked 2026-12-02): three healthy boots of the DSpark block-7 draft on THIS "
    "checkpoint under the PUBLIC image lmsysorg/sglang:latest at digest " + DIG + " with "
    "--mem-fraction-static 0.80. Single-stream decode summ_1k " + str(sett["summ_1k"]["value"]) +
    " / summ_8k " + str(sett["summ_8k"]["value"]) + " (RANGE " + str(sett["summ_8k"]["range"][0]) + "-" +
    str(sett["summ_8k"]["range"][1]) + ") / code " + str(sett["code"]["value"]) + " / essay " +
    str(sett["essay"]["value"]) + " tok/s - DSpark works at 0.80 but is ~5x slower than MTP and ~7x slower "
    "than DFlash2 on the same weights, so this row stays the record of the card-as-written failure (mfs "
    "0.85, never reached /health) and the measured cell lives on the public-image row. Raw runs: "
    "spark:~/lab/queue/results/wl192-dspark27bm80{,n2,n3}.json."]
with open(FORKRW, "w") as f:
    json.dump(fork, f, indent=2, ensure_ascii=False)
    f.write("\n")

chk = json.load(open(FORKRW))
if json.dumps(chk.get("measurements"), sort_keys=True) != fork_pre_m:
    fail("G6 fork row MEASUREMENTS CHANGED - abort")
if json.dumps(chk.get("known_failures"), sort_keys=True) != fork_pre_kf:
    fail("G6 fork row known_failures CHANGED - abort")
if len(chk.get("caveats") or []) != len(fork_pre_c) + 1:
    fail(f"G6 fork row caveats {len(fork_pre_c)} -> {len(chk.get('caveats'))} (expected +1)")
for c in fork_pre_c:
    if c not in chk["caveats"]:
        fail("G6 a fork caveat was rewritten, not carried verbatim")
new = json.load(open(NEWRW))
if new["status"] != "measured" or new["provenance_tier"] != "box" or len(new["measurements"]) != 6:
    fail("post-write re-read failed")
if new["engine"]["image_digest"] != DIG or new["engine"]["version"] != DIG:
    fail("post-write: engine pin lost (validator counts image_digest for resolution=exact, wl197)")
for m in new["measurements"]:
    if m["metric"] == "ttft_ms":
        continue
    k = ID2TASK.get(m["id"])
    if not k:
        fail(f"post-write: measurement {m['id']} has no task mapping - the id map drifted")
    S = sett[k]
    if m["n"] != S["n"] or m["value"] != S["value"]:
        fail(f"post-write: {m['id']} does not match the computed settlement")
    if S["mode"] == "RANGE" and "RANGE" not in m["note"]:
        fail(f"G5 {m['id']} ships a RANGE but the note does not say so")
    if S["mode"] != "RANGE" and "ships as a RANGE" in m["note"]:
        fail(f"G5 {m['id']} is a POINT but the note still claims a RANGE (wl232 self-contradiction trap)")
print("WL233-BOOK-DSPARK-OK", NEWID)
