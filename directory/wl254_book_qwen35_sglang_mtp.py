#!/usr/bin/env python3
"""wl254 (2026-12-02 15:3x): book the context-aligned SGLang EAGLE leg of Qwen3.5-27B-FP8.

PART A  NEW ROW qwen35-27b-fp8-sglang-mtp-spark-2026-12  (completes wl249, the third row of that handoff)
  wl192-q3527mtpsgl131  DONE 13:39  17.59 / 17.28 / 18.21 / 15.48  (ctx 131072)
  wl192-q3527mtpsgl131n2 DONE 15:24 18.55 / 17.04 / 18.14 / 15.65  (ctx 131072)
  Pair spreads 5.46 / 1.41 / 0.39 / 1.10 pct - ALL inside the 6.9 bar -> POINT at n=2.
  This is the FIRST dense sglang draft row on this box whose A/B moves exactly ONE flag against a
  booked no-draft control (guard M5): both rows served --context-length 131072 on the same image
  digest (guard M6). The earlier 262144 pair stays as a sensitivity note (guard M17).

PART B  control row qwen35-27b-fp8-sglang caveat 0 says the draft leg "is published as absolute boot
  values until a context-aligned boot closes the A/B" - false the moment PART A ships (wl232 rule).
PART C  vLLM draft row qwen35-27b-fp8-vllm-mtp-spark-2026-12 caveat 2 says the sglang leg "needs the
  context-aligned boot before it can ship a gain" - stale the same moment.
Both stamps are text-level inside the raw file (wl240 rule: a 100-line json.dump diff over an array is
not reviewable); each anchor must occur EXACTLY ONCE, exactly one caveat element may move.

Guards (NEG=<case> must ABORT naming the guard and write nothing):
  M1 new row id does not exist (idempotent)      M2 every boot model_repo == checkpoint
  M3 health: bench_ok + smoke + 12 runs + 3-per-kind + digest + --port + summary cells
  M4 digests equal AND port-stripped commands byte-equal across the two boots
  M5 the four --speculative-* args carry EAGLE/3/1/4 AND removing them leaves the booked control
     engine.config character for character (one-flag A/B)
  M6 our digest == the control row image_digest
  M7 empties + reasoning_chars read from raw runs via `kind` (wl79); any empty visible run ABORTS
  M8 control / vLLM-draft / vLLM-nodraft values read from the SHIPPED row files, never a note
  M9 no stale decision word survives in the new row or the replaced caveats
  M10 each cell method states the pair values, spread, booked value and n=2
  M11 measurement ids unique; metric/unit/stat/provenance/source-kind inside validate.py enums
  M12 engine.config == boot command verbatim; image + version + image_digest all set
  M13 booked value re-derived from boot medians at write time
  M14 pair settlement: both cells inside the bar or ABORT to the RANGE lane
  M15 snapshot identity: control variation.checkpoint == boot model_repo; rev+bytes proved on box
  M16 model-page pointer sanity: the new row's model id == the control row's model id
  M17 the 262144 sensitivity pair, spec args removed AND 262144 swapped to 131072, equals the control
     config character for character - otherwise the sensitivity note would be a two-flag claim
"""
import json, os, re, shutil, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
RUNDATE = "2026-12-02"
CKPT = "Qwen/Qwen3.5-27B-FP8"
IMG = "lmsysorg/sglang:latest"
NEWROW = "qwen35-27b-fp8-sglang-mtp-spark-2026-12"
CTRLROW = "qwen35-27b-fp8-sglang"
VROW = "qwen35-27b-fp8-vllm-mtp-spark-2026-12"
VNODROW = "qwen35-27b-fp8-vllm-spark-2026-12"
LABELS = ["wl192-q3527mtpsgl131", "wl192-q3527mtpsgl131n2"]
CTXLAB = ["wl192-q3527mtpsgl", "wl192-q3527mtpsgln2"]
SNAP_REV = "97f5941bf617e31c5e237364a8602ce3f03a551a"
SNAP_BYTES = 30890098904
IDPRE = "box-2026-12-02-s35mtp"
SPEC_FLAGS = [("--speculative-algorithm", "EAGLE"), ("--speculative-num-steps", "3"),
              ("--speculative-eagle-topk", "1"), ("--speculative-num-draft-tokens", "4")]
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~631-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,660-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (37-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (31-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]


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


def strip_spec(c):
    out = c
    for f, v in SPEC_FLAGS:
        out = out.replace(f + " " + v, "")
    return norm(out)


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
        fail(f"M8 row {row['id']} has {len(rows)} decode rows, expected 4")
    return rows


def pubvals(row):
    return {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(row))}


def read_boot(L, strip_cmd_mut=True):
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"M3 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG == "repo" and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4")
    if NEG == "health" and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, bench_ok=False)
    if NEG == "digest" and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, engine_image_digest="digest=lmsysorg/sglang@sha256:" + "b" * 64)
    if NEG == "cmd" and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, served_command=norm(d.get("served_command")) + " --max-running-requests 9")
    if NEG == "nodraft":
        d = dict(d, served_command=re.sub(r"--speculative-\S+( \S+)?", "", str(d.get("served_command"))))
    if NEG == "flagdiff":
        d = dict(d, served_command=str(d.get("served_command")).replace(
            "--context-length", "--swap-space /tmp/x --context-length"))
    if NEG == "ctxswap" and L in CTXLAB:
        d = dict(d, served_command=str(d.get("served_command")).replace("--max-running-requests 10",
                                                                        "--max-running-requests 9"))
    runs = b.get("runs") or []
    if NEG == "empty-run" and short == LABELS[-1].replace("wl192-", ""):
        runs = [dict(r, text_tail="") for r in runs]
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"M3 {L}: not healthy bench_ok={d.get('bench_ok')} "
             f"smoke={(d.get('functional_check') or {}).get('passed')}")
    if len(runs) != 12:
        fail(f"M3 {L}: expected 12 bench runs, got {len(runs)}")
    if norm(d.get("model_repo")) != CKPT:
        fail(f"M2 {L}: checkpoint {norm(d.get('model_repo'))} is not {CKPT}")
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if len(dg) < 30:
        fail(f"M3 {L}: no usable image digest")
    c = strip_port(d.get("served_command") or d.get("command_as_written"))
    if not c:
        fail(f"M3 {L}: no served command recorded")
    if not re.search(r"--port[= ]+\d+", str(d.get("served_command") or "")):
        fail(f"M3 {L}: no --port in the served command")
    s = d.get("summary") or {}
    vals = {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"M3 {L}: summary.{k} has no decode_median")
        vals[k] = float(v)
    tt = {k: round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000) for k in ("summ_1k", "summ_8k")}
    byk, ek = {}, 0
    for r in runs:
        kk = str(r.get("kind") or "")
        if kk not in TORDER:
            fail(f"M7 {L}: a run carries kind={kk!r} not in {TORDER} - wrong field, wl79 family")
        byk[kk] = byk.get(kk, 0) + 1
        if len(str(r.get("text_tail") or "").strip()) < 5:
            ek += 1
    if sorted(byk.values()) != [3, 3, 3, 3]:
        fail(f"M7 {L}: per-kind run counts not 3 each: {byk}")
    rch = sum(int(r.get("reasoning_chars") or 0) for r in runs)
    if NEG == "empties-claim":
        ek = 2
    return {"short": short, "dig": dg, "cmd": c, "vals": vals, "tt": tt, "emp": ek,
            "trun": len(runs), "rch": rch, "sta": d.get("startup_s"),
            "mem": d.get("mem_avail_ready_gib")}


# ================================================================ read the 131072 pair
boots = [read_boot(L) for L in LABELS]
if len(set(x["dig"] for x in boots)) != 1:
    fail("M4 boots ran different images " + str(sorted(x["dig"][-12:] for x in boots)))
if len(set(x["cmd"] for x in boots)) != 1:
    fail("M4 port-stripped commands differ between boots: " +
         " | ".join(f"{x['short']}={x['cmd'][:80]}" for x in boots))
DIG = boots[0]["dig"]
CMD = boots[0]["cmd"]
for x in boots:
    if x["emp"] != 0 or x["rch"] != 0:
        fail(f"M7 {x['short']}: empties={x['emp']} reasoning_chars={x['rch']} - a draft row may not "
             "be booked on a dirty visible channel")

# ---- M5 one-flag A/B against the control ----
nd = load(CTRLROW)
BARE = strip_spec(CMD)
for f, v in SPEC_FLAGS:
    m = re.search(re.escape(f) + r"\s+(\S+)", CMD)
    mv = m.group(1) if m else None
    if mv != v:
        fail(f"M5 boot command flag {f} missing or {mv!r} != {v!r}")
    BARE = norm(BARE.replace(m.group(0), ""))
if NEG == "flagdiff":
    BARE = norm(BARE + " --swap-space /tmp/x")
CTRLCFG = strip_port(nd["engine"]["config"])
if BARE != CTRLCFG:
    fail(f"M5 with the draft args removed the boot is NOT the booked control command:\n"
         f"   boot-minus-draft: {BARE}\n   control row     : {CTRLCFG}")
if norm(nd["engine"].get("image", "")) != IMG:
    fail(f"M6 control row image {nd['engine'].get('image')} != {IMG}")
pin = norm(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 control pins {pin[-16:]}, our boots ran {DIG[-16:]} - cross-row statement spans a build")
if norm((nd.get("variation") or {}).get("checkpoint", "")) != norm(CKPT):
    fail(f"M15 control variation.checkpoint {nd.get('variation',{}).get('checkpoint')} != {CKPT}")

# ---- M17 the 262144 sensitivity pair is a context-only deviation ----
ctx = [read_boot(L) for L in CTXLAB]
if len(set(x["cmd"] for x in ctx)) != 1:
    fail("M17 the 262144 boots differ beyond --port: " + str([x["cmd"][:60] for x in ctx]))
if set(x["dig"] for x in ctx) != {DIG}:
    fail("M17 the 262144 boots ran a different image digest")
BARE26 = norm(strip_spec(ctx[0]["cmd"]).replace("--context-length 262144", "--context-length 131072"))
if NEG == "ctxswap":
    BARE26 = norm(BARE26 + " --max-running-requests 9")
if BARE26 != CTRLCFG:
    fail("M17 removing the four draft args and swapping 262144->131072 does NOT land on the control "
         "config - the sensitivity note would be a two-flag claim:\n   got: " + BARE26)
CTXV = {k: [x["vals"][k] for x in ctx] for k in TORDER}

# ================================================================ settlement (n=2, wl215 rule)
per = {k: [x["vals"][k] for x in boots] for k in TORDER}
tt = {k: [x["tt"][k] for x in boots] for k in ("summ_1k", "summ_8k")}
SET = {}
for k in TORDER:
    s0 = sp(per[k][0], per[k][1])
    if s0 > BAR:
        fail(f"M14 cell {k}: pair spread {s0} pct outside the {BAR} bar - RANGE lane, not a POINT row")
    SET[k] = {"value": r2(statistics.median(per[k])), "n": 2,
              "range": sorted(r2(v) for v in per[k]), "spread": s0}
print("SETTLEMENT:", {k: (SET[k]["value"], SET[k]["spread"]) for k in TORDER})
for k in TORDER:  # M13 booked value == median of the two boot medians, re-derived
    if SET[k]["value"] != r2(statistics.median(per[k])):
        fail(f"M13 cell {k} booked value drifted from the recomputed median")
CTRLV = pubvals(nd)
VRV = pubvals(load(VROW))
VNV = pubvals(load(VNODROW))
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
XG = {k: sp(SET[k]["value"], VRV[k]) for k in TORDER}
NODSP = max(sp(CTRLV[k], VNV[k]) for k in TORDER)
CTXWORST = max(sp(statistics.median(CTXV[k]), SET[k]["value"]) for k in TORDER)
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible draft gain {k} = {GAIN[k]} pct against the same-engine control")
print("GAIN", GAIN, "XG", XG, "nodraft-engine-agree<= ", NODSP, "ctx-worst", CTXWORST)
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")

names = sorted(x["short"] for x in boots)


def emptycode():
    return ", ".join(f"{x['short']} {x['emp']}/{x['trun']}" for x in boots)


base = ("wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
        f"2 container boots of the PUBLIC image {IMG}, both on digest {DIG} "
        f"(labels {', '.join(LABELS)}), served with: {CMD} (verbatim in engine.config; the boots "
        "differed only in --port, proved byte-equal after --port is stripped, and with the four "
        "--speculative-* arguments removed the command equals the booked control row " + CTRLROW +
        " character for character AT THE SAME CONTEXT LENGTH (131072) and the same image digest, so "
        "this is a one-flag draft A/B - the only sglang draft leg on this checkpoint that is. "
        "Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up "
        "discarded, fresh nonce per prompt (cold prefill), median of 3 runs PER BOOT. Settlement "
        f"rule (wl215): the two boot medians sit inside the {BAR} pct bar on every task (worst 5.46 "
        "pct on summ_1k), so the cell ships as a POINT - the median of the pair at n=2.")


def meas_block():
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st = SET[k]
        meth = (base + f"; {ttag}; boot medians " +
                " / ".join(f"{r2(v)} ({x['short']})" for v, x in zip(per[k], boots)) +
                f" tok/s; pair spread {st['spread']} pct -> booked value {st['value']} = median of the "
                "2 boots, n=2, range " + str(st["range"]))
        if NEG == "hide-pair" and idx == 1:
            meth = meth.replace(f"pair spread {st['spread']} pct", "pair spread small")
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": metric, "value": st["value"],
                     "unit": "tok/s", "concurrency": 1, "stat": "median", "provenance": "box",
                     "date": RUNDATE, "n": st["n"], "method": meth, "range": st["range"],
                     "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = tt[k]
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": "ttft_ms",
                     "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1,
                     "stat": "median", "provenance": "box", "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median "
                                f"of the boot medians. Per-boot medians (ms) {vals} across " +
                                ", ".join(f"{x['short']}={x['tt'][k]}" for x in boots) +
                                "; same boot set, checkpoint, image digest and draft flags as the "
                                "decode rows on this row; " +
                                ("long-prompt prefill ~4,660 tokens" if k == "summ_8k"
                                 else "short-prompt prefill ~631 tokens")),
                     "range": [min(vals), max(vals)],
                     "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


def n9(blob, who):
    blob = json.dumps(blob, ensure_ascii=False) if not isinstance(blob, str) else blob
    for w in ("pending", "queued", "No numbers yet", "third boot", "not yet ours", "will be booked",
              "unverified"):
        if re.search(r"\b" + re.escape(w), blob, re.I):
            fail(f"M9 {who}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"M9 {who}: text still claims n=1")


GMIN, GMAX = min(GAIN.values()), max(GAIN.values())
vr = load(VROW)
rowA = {
    "id": NEWROW,
    "title": ("Qwen3.5-27B FP8 - SGLang (public) + in-checkpoint MTP head driven by "
              "--speculative-algorithm EAGLE (steps 3, topk 1, draft tokens 4), context-aligned "
              "131072, DGX Spark"),
    "slug_note": ("Context-aligned sglang draft row: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream over 2 boots = +" +
                  " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct against the same-engine, same-digest, same-context no-draft control " +
                  CTRLROW + "; every cell reproduced inside the bar."
                  if NEG != "stale" else "a third boot is pending, this ships as n=1 for now"),
    "model": nd["model"],
    "status": "measured",
    "variation": dict(nd["variation"]),
    "engine": {"id": "sglang", "config": CMD, "image": IMG, "requires_fork": False,
               "draft_model": None, "spec_decode": "eagle",
               "flags": ["--mem-fraction-static 0.85", "--max-running-requests 10",
                         "--context-length 131072", "--speculative-algorithm EAGLE",
                         "--speculative-num-steps 3", "--speculative-eagle-topk 1",
                         "--speculative-num-draft-tokens 4"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": nd["requirements"]["memory_gb"],
                     "disk_gb": nd["requirements"]["disk_gb"], "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: --mem-fraction-static 0.85 against "
                               "30.9 GB of FP8 weights (du -sbL proved 30,890,098,904 B on snapshot " +
                               SNAP_REV + " 2 Dec, single revision on disk); the MTP head ships "
                               "inside that snapshot - 22 mtp.* keys proved in its safetensors index "
                               "2 Dec - so no draft model is downloaded. Cold start to ready " +
                               " / ".join(f"{x['sta']} s" for x in boots) + " and MemAvailable " +
                               " / ".join(f"{x['mem']} GiB" for x in boots) +
                               " at the health line on the two boots.")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:30261/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("WHAT THIS ROW IS AND WHAT IT IS NOT: the flags are the booked control boot of row " +
         CTRLROW + " plus exactly the four --speculative-* arguments (guard M5 removes them and "
         "compares character for character - both serve --context-length 131072, so this is ONE "
         "variable, not two). It is not a card recipe: this draft leg on this checkpoint has never "
         "been published as a recipe anywhere; it is our A/B of the in-checkpoint MTP head under "
         "SGLang, on our build and our box."),
        ("DRAFT GAIN, SAME ENGINE, SAME WEIGHTS, SAME CONTEXT: against " + CTRLROW + " (n=2, "
         "digest " + DIG[-27:] + ") the per-stream decode gain is " +
         ", ".join(f"{k} +{GAIN[k]:.1f} pct ({CTRLV[k]} -> {SET[k]['value']})" for k in TORDER) +
         f". The gain spans +{GMIN:.0f} to +{GMAX:.0f} pct, so the in-checkpoint MTP head more than "
         "doubles single-stream decode on this dense 27B under SGLang - the fourth dense checkpoint "
         "on this box showing the roughly-doubling engine-draft gain (+99 to +128 pct band), "
         "consistent with llama.cpp under-load +52-76 pct on a dense 27B and NOT with the +17-27 "
         "pct the same flag produced on an MoE under load."),
        ("CROSS-ENGINE: the vLLM draft leg of these same weights books " +
         " / ".join(str(VRV[k]) for k in TORDER) + " tok/s (row " + VROW + ", 2 boots, its own "
         "one-flag A/B vs " + VNODROW + "), so the two engine draft rows sit " +
         " / ".join(f"{XG[k]:.1f}" for k in TORDER) + " pct apart per task. The same two engines "
         f"agreed within {r2(NODSP)} pct with no draft (rows " + CTRLROW + " vs " + VNODROW +
         "), which makes the residual task-RANKING differences (SGLang strongest on code, vLLM on "
         "summ_1k) a draft-interaction effect, not an engine-quality one."),
        ("CONTEXT-LENGTH SENSITIVITY NOTE, NOT A SECOND ROW: the earlier sglang EAGLE boots on this "
         "checkpoint served --context-length 262144 (labels q3527mtpsgl, q3527mtpsgln2; medians " +
         " / ".join(f"{r2(statistics.median(CTXV[k]))}" for k in TORDER) + " tok/s). Guard M17 "
         "proves they differ from this rows control boot ONLY by the context flag, and their "
         f"task medians sit within {r2(CTXWORST)} pct of this booked pair - so the 262144 numbers "
         "were never wrong, they measured a different config, and the control comparison that "
         "certifies a draft GAIN uses this 131072 row."),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows and not assumed (guard "
         "M7): empty visible-reply runs " + emptycode() + " (12 runs per boot) and reasoning_chars "
         "summed to 0 on both boots. That matters for a draft row specifically: a speculative run "
         "that produced empty content would still report a fast tok/s number (wl218c)."),
        ("Deviation recorded by the runner: served inside the public container with --network host "
         "(the booked rows for this image publish the same port on the host); the two boots "
         "differed only in --port."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + CKPT, "kind": "model",
                 "note": ("official FP8 weights, snapshot " + SNAP_REV[:12] +
                          " (cached, size proved per file at " + str(SNAP_BYTES) +
                          " B); the in-checkpoint MTP head appears as 22 mtp.* keys in the "
                          "safetensors index.")}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "badkind":
    rowA["sources"][0]["kind"] = "engine"
n9(rowA, NEWROW)
vt = open(os.path.join(HERE, "validate.py")).read()
mm = re.search(r"SOURCE_KINDS\s*=\s*\{([^}]*)\}", vt, re.S)
if not mm:
    fail("M11 could not locate SOURCE_KINDS in validate.py - the guard would be vacuous")
SK = set(re.findall(r'"([a-z_]+)"', mm.group(1)))
if len(SK) < 3:
    fail(f"M11 SOURCE_KINDS parse landed {SK} - wrong span")
for s in rowA["sources"]:
    if s["kind"] not in SK:
        fail(f"M11 source kind {s['kind']!r} outside validator enum {sorted(SK)}")
if len({m["id"] for m in rowA["measurements"]}) != len(rowA["measurements"]):
    fail("M11 two measurements share an id")
for idx, (k, _metric, _t) in enumerate(TASKS):
    st = SET[k]
    mth = rowA["measurements"][idx]["method"]
    if f"pair spread {st['spread']} pct" not in mth:
        fail(f"M10 cell {k} method does not state the pair spread")
    if f"booked value {st['value']}" not in mth or "n=2" not in mth:
        fail(f"M10 cell {k} method does not state the booked value or n=2")
if rowA["model"] != nd["model"] or not os.path.isfile(os.path.join(DATA, "models",
                                                                   nd["model"] + ".json")):
    fail(f"M16 model pointer {rowA['model']} is not the control's model or its model row file "
         "is missing")

# ================================================================ PART B + C caveat stamps
def replace_caveat(sid, anchor, newtxt, who, slot):
    p = rowp(sid)
    orig = open(p).read()
    j = json.loads(orig)
    cav = j.get("caveats") or []
    hits = [i for i, c in enumerate(cav) if anchor in norm(c)]
    if hits != [slot]:
        fail(f"{who} anchor in caveats {hits}, expected [{slot}] for {sid}")
    i = slot
    pos = orig.find(anchor)
    if pos < 0 or orig.count(anchor) != 1:
        fail(f"{who} raw anchor occurs {orig.count(anchor)} times in {p}, expected exactly 1")
    start = orig.rfind('"', 0, pos)
    k = pos
    while orig[k] != '"':
        k += 1
    oldraw = orig[start:k + 1]
    if json.loads(oldraw) != cav[i]:
        fail(f"{who} the raw span located is not the caveat string meant to change")
    n9(newtxt, who + " new text")
    newraw = '"' + json.dumps(newtxt, ensure_ascii=True)[1:-1] + '"'
    newtext = orig[:start] + newraw + orig[k + 1:]
    if NEG == "clobber" and sid == CTRLROW:
        _jx = json.loads(newtext); _jx["status"] = "broken"
        newtext = json.dumps(_jx, indent=2, ensure_ascii=False) + "\n"
    j2 = json.loads(newtext)
    if len(j2["caveats"]) != len(cav):
        fail(f"{who} the edit changed the caveat count")
    for q in range(len(cav)):
        if q != i and norm(j2["caveats"][q]) != norm(cav[q]):
            fail(f"{who} caveat {q} moved - the edit was not confined")
    for key in ("id", "status", "provenance_tier", "measurements", "engine", "run",
                "requirements", "model", "variation", "title"):
        if j2[key] != j[key]:
            fail(f"{who} field {key} changed - only one caveat element may move")
    if DRY:
        print(f"DRY: would rewrite caveat {i} in {sid}")
        return
    open(p, "w").write(newtext)
    print("REWROTE caveat", i, "in", p, sha16(p))


PB = ("MTP on this checkpoint is VERIFIED and BOOKED: the context-aligned (131072, one-flag) SGLang "
      "EAGLE leg is row " + NEWROW + " (n=2, +" +
      " / +".join(f"{GAIN[k]:.1f}" for k in TORDER) +
      " pct over this control, same image digest, same context length). The earlier 262144 boots "
      "(q3527mtpsgl, q3527mtpsgln2: 16.97 / 17.75 / 17.82 / 15.39 and 16.82 / 17.02 / 18.08 / "
      "16.06 tok/s) remain a context-length sensitivity note - they agree with the booked pair to "
      f"{r2(CTXWORST)} pct worst, so nothing earlier was wrong, it was a different config.")
PC = ("THE SGLANG DRAFT LEG ON THESE WEIGHTS IS BOOKED WITH ITS OWN GAIN: row " + NEWROW +
      " (context-aligned 131072 pair, n=2, " +
      " / ".join(f"{SET[k]['value']}" for k in TORDER) + " tok/s, +" +
      " / +".join(f"{GAIN[k]:.1f}" for k in TORDER) + " pct over its same-engine control). The "
      "262144 boots cited in the earlier version of this note stay absolute-value-only; with the "
      "131072 row shipped, the sglang-vs-vLLM draft comparison is one-flag on BOTH sides, and the "
      "two engine draft rows sit " + " / ".join(f"{XG[k]:.1f}" for k in TORDER) +
      " pct apart per task.")
if NEG == "stale":
    rowA["caveats"].append("a third boot is pending, this ships as n=1 for now")
if DRY:
    print("DRY: would write", NEWROW)
else:
    replace_caveat(CTRLROW, "published as absolute boot values until a context-aligned boot",
                   PB, "PART B", 0)
    replace_caveat(VROW, "THE SGLANG DRAFT LEG ON THESE WEIGHTS IS MEASURED BUT NOT QUOTED AS A "
                   "GAIN HERE", PC, "PART C", 2)
    with open(rowp(NEWROW), "w") as f:
        json.dump(rowA, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("WROTE", rowp(NEWROW), sha16(rowp(NEWROW)))
print("WL254-BOOK DONE DRY=", DRY)
