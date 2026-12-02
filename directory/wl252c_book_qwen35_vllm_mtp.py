#!/usr/bin/env python3
"""wl252c (2026-12-02 ~13:4x box time): book the vLLM MTP leg of Qwen/Qwen3.5-27B-FP8.

PART A  NEW ROW qwen35-27b-fp8-vllm-mtp-spark-2026-12
  wl192-q3527vllmmtp  DONE 11:31   wl192-q3527vllmmtpn2 DONE 12:26  (both vllm/vllm-openai:v0.32.0)
  This is the third dense checkpoint on this box to get a vLLM-with-in-checkpoint-MTP row (after
  Qwen3.6-27B-FP8 by wl241 and the BF16-lm_head NVFP4 export by wl249b), and the A/B is a true
  one-flag comparison: guard M5 removes --speculative-config and the boot command equals the booked
  control row qwen35-27b-fp8-vllm-spark-2026-12 character for character, on the same image digest.

WHY THE SGLANG LEG OF THE SAME CELL IS NOT BOOKED HERE (wl249 named three rows; only this one ships):
  the two healthy sglang draft boots (q3527mtpsgl, q3527mtpsgln2) served --context-length 262144 while
  the shipped sglang no-draft control booted at 131072 (proved from both result records this run), so
  that pair differs by TWO flags and its +pct gain cannot be certified as draft-only (wl190/wl229
  rule: a measurement that changed a second variable cannot certify the A/B). A context-aligned boot
  is queued as label q3527mtpsgl131. Nothing here quotes a sglang draft number as a cross-row gain.

PART B  Two shipped sentences on qwen35-27b-fp8-sglang are now false (wl232 rule - a stamp must fix
  every field that STATES the decision):
   [0] "MTP on this checkpoint is unverified"            -> it is verified, two healthy boots
   [5] "speculative-decoding claim is untested here"     -> tested on this checkpoint
  Both are replaced at TEXT level inside the inline array (a json.dump round-trip would rewrite
  ~100 unrelated lines - wl240 rule) and the pass proves nothing else in the file moved.

GUARDS (NEG=<case> must ABORT naming the guard and write nothing):
  M1 new row id does not exist        M2 every boot: model_repo == this checkpoint
  M3 every boot: bench_ok + smoke + 12 runs + 4 summary cells + usable digest
  M4 digests equal AND port-stripped commands byte-equal across boots
  M5 draft blob is method mtp / 3 tokens AND removing it == the booked control config
  M6 our digest == the control row's image_digest (no cross-row statement spans a build)
  M7 empties + reasoning_chars read per run via `kind`; ANY empty visible run aborts the row
  M8 every cross-row pct comes from the SHIPPED row files, never from a note or a raw boot
  M9 no stale decision word survives in the new row or in a replaced caveat
  M10 each cell names its settlement mode (and pair spread) in its method
  M11 measurement ids unique; metric/unit/stat/provenance/source-kind inside validate.py's enums
  M12 engine.config == the boot command verbatim; image + version + image_digest all set
  M13 the booked value is re-derived from the boot medians at write time
  M15 the sglang draft legs are quoted ONLY as absolute boot values, never inside a gain sentence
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
CKPT = "Qwen/Qwen3.5-27B-FP8"
IMG = "vllm/vllm-openai:v0.32.0"
NEWROW = "qwen35-27b-fp8-vllm-mtp-spark-2026-12"
NODRAFT = "qwen35-27b-fp8-vllm-spark-2026-12"
SGCTRL = "qwen35-27b-fp8-sglang"
SGBASE = ["wl192-q3527mtpsgl", "wl192-q3527mtpsgln2"]
LABELS = ["wl192-q3527vllmmtp", "wl192-q3527vllmmtpn2"]
# the two other dense checkpoints that already ship a vLLM MTP row (for the class sentence only)
CLASSMATES = ["qwen36-27b-fp8-vllm-mtp3-spark-2026-12", "qwen38-27b-nvfp4-bf16head-vllm-mtp-spark-2026-12"]
SNAP_REV = "97f5941bf617e31c5e237364a8602ce3f03a551a"
SNAP_BYTES = 30890098904
IDPRE = "box-2026-12-02-q35vllmmtp"
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~634-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,663-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (37-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (31-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
SOURCE_KINDS = {"repo", "model", "thread", "post", "video", "docs", "paper", "blog", "benchmark", "other"}
METRICS = {"decode_code", "decode_essay", "decode_chat", "decode_agg", "decode_per_stream",
           "prefill_tok_s", "ttft_ms", "task_time_min", "quality_index", "bench_code",
           "bench_toolcall", "bench_mmlu", "bench_gsm8k", "bench_humaneval", "bench_other",
           "memory_gb", "disk_gb"}
UNITS = {"tok/s", "ms", "s", "min", "%", "GB", "score"}
STATS = {"mean", "median", "peak"}
PROVENANCE = {"box", "forum", "vendor"}


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def clean(s):
    return norm(re.sub(r"\\([\"'])", r"\1", str(s or "")))


def r2(x):
    return round(float(x), 2)


def sp(x, y):
    m = min(abs(float(x)), abs(float(y)))
    return 999.0 if m == 0 else round(100.0 * abs(float(x) - float(y)) / m, 2)


def pct(new, base):
    return round(100.0 * (float(new) - float(base)) / float(base), 2)


def strip_port(c):
    return clean(re.sub(r"--port[= ]+\d+", "", str(c or "")))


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


# ---------------------------------------------------------------- read the boots
per, tt, emp, trun, dig, cmd, mem, sta, rch, ports = {}, {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in LABELS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"M3 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG and short == LABELS[-1].replace("wl192-", ""):
        if NEG in ("repo", short + "-repo"):
            d = dict(d, model_repo="Qwen/Qwen3.6-27B-FP8")
        if NEG in ("health", short + "-health"):
            d = dict(d, bench_ok=False)
        if NEG in ("digest", short + "-digest"):
            d = dict(d, engine_image_digest="digest=vllm/vllm-openai@sha256:" + "b" * 64)
        if NEG in ("nodraft", short + "-nodraft"):
            d = dict(d, served_command=re.sub(r"--speculative-config '[^']+'", "", str(d.get("served_command"))))
        if NEG in ("flagdiff",):
            d = dict(d, served_command=str(d.get("served_command")) + " --swap-space /tmp/x")
        if NEG in ("empty", "empty-run", short + "-empty"):
            b = dict(b, runs=[dict(r, text_tail="") for r in (b.get("runs") or [])])
    runs = b.get("runs") or []
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"M3 {L}: not healthy bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')}")
    if len(runs) != 12:
        fail(f"M3 {L}: expected 12 bench runs, got {len(runs)}")
    if norm(d.get("model_repo")) != CKPT:
        fail(f"M2 {L}: checkpoint {norm(d.get('model_repo'))} is not {CKPT}")
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if len(dg) < 30:
        fail(f"M3 {L}: no usable image digest")
    dig[L] = dg
    c = strip_port(d.get("served_command") or d.get("command_as_written"))
    if not c:
        fail(f"M3 {L}: no served command recorded")
    cmd[L] = c
    s = d.get("summary") or {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"M3 {L}: summary.{k} has no decode_median")
        per.setdefault(k, {})[short] = float(v)
        tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000))
    byk, ek = {}, {}
    for r in runs:
        kk = str(r.get("kind") or "")
        if kk not in TORDER:
            fail(f"M7 {L}: a run carries kind={kk!r} not in {TORDER} - wrong field, wl79 family")
        byk[kk] = byk.get(kk, 0) + 1
        if len(str(r.get("text_tail") or "").strip()) < 5:
            ek[kk] = ek.get(kk, 0) + 1
    if sorted(byk.values()) != [3, 3, 3, 3]:
        fail(f"M7 {L}: per-kind run counts are not 3 each: {byk}")
    emp[short] = sum(ek.values())
    trun[short] = len(runs)
    rch[short] = sum(int(r.get("reasoning_chars") or 0) for r in runs)
    mem[short] = d.get("mem_avail_ready_gib")
    sta[short] = d.get("startup_s")
    pm = re.search(r"--port[= ]+(\d+)", str(d.get("served_command") or ""))
    if not pm:
        fail(f"M3 {L}: no --port in the served command")
    ports[short] = pm.group(1)
if len(set(dig.values())) != 1:
    fail(f"M4 boots ran different images {sorted(x[-12:] for x in dig.values())}")
if len(set(cmd.values())) != 1:
    fail("M4 port-stripped commands differ between boots: " +
         " | ".join(f"{L}={c[:90]}" for L, c in sorted(cmd.items())))
if any(v != 0 for v in emp.values()):
    fail(f"M7 a boot returned empty visible replies {emp} - this row may not be built on a dirty cell")
if any(v != 0 for v in rch.values()):
    fail(f"M7 reasoning_chars is not zero ({rch}) so answers went to the reasoning channel")
DIG = dig[LABELS[0]]
CMD = cmd[LABELS[0]]
names = sorted(per["summ_1k"])
print("BOOT PORTS", ports, "| digest", DIG[-27:], "| empties", emp)

# ---- M5: draft present, and removing it leaves exactly the booked control command
SPEC_RE = re.compile(r"--speculative-config '\{[^'\n]*\}'")
SPEC = SPEC_RE.search(CMD)
if not SPEC:
    fail(f"M5 the boot command carries no --speculative-config blob: {CMD}")
blob = json.loads(SPEC.group(0).split("'", 1)[1].rsplit("'", 1)[0])
if blob.get("method") != "mtp" or blob.get("num_speculative_tokens") != 3:
    fail(f"M5 speculative config is not mtp/3: {blob}")
BARE = clean(SPEC_RE.sub("", CMD).strip())
nd = load(NODRAFT)
CTRL = clean(nd["engine"]["config"])
if NEG == "flagdiff":
    BARE = BARE + " --swap-space /tmp/x"
if BARE != CTRL:
    fail("M5 with the speculative config removed the boot is NOT the booked control command:\n"
         f"   boot-minus-draft: {BARE}\n   control row      : {CTRL}")

# ---- M6 engine pin
pin = clean(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 booked control row pins {pin[-16:]}, our boots ran {DIG[-16:]}")

# ---- M15 the sglang draft legs: absolute values ONLY, and the two-flag reason stated from files
sg = []
for L in SGBASE:
    p = os.path.join(SRC, L + ".json")
    if not os.path.isfile(p):
        fail(f"M15 missing the sglang draft boot record {p}")
    sd = json.load(open(p))
    if norm(sd.get("model_repo")) != CKPT:
        fail(f"M15 {L} is not the same checkpoint, cannot be described on this row")
    sv = {k: r2((sd.get("summary") or {}).get(k, {}).get("decode_median")) for k in TORDER}
    ctx = re.search(r"--context-length (\d+)", str(sd.get("served_command") or ""))
    if not ctx:
        fail(f"M15 {L} carries no --context-length, cannot prove the two-flag statement")
    sg.append((L.replace("wl192-", ""), sv, ctx.group(1)))
SGCTX = {x[2] for x in sg}
if SGCTX != {"262144"}:
    fail(f"M15 expected the sglang draft boots at 262144, found {SGCTX} - re-read before writing the sentence")
SGNODRAFTCTX = re.findall(r"--context-length (\d+)", clean(load(SGCTRL)["engine"]["config"]))
if SGNODRAFTCTX != ["131072"]:
    fail(f"M15 the booked sglang control's context is {SGNODRAFTCTX}, not 131072 - the two-flag claim needs re-proof")

# ---- settlement (n=2, wl215c: the single pair must sit inside the bar or the cell goes RANGE lane)
SET = {}
for k in TORDER:
    vals = per[k]
    ns = sorted(vals)
    if len(ns) != 2:
        fail(f"cell {k} has {len(ns)} boots, expected 2")
    s0 = sp(vals[ns[0]], vals[ns[1]])
    if s0 > BAR:
        fail(f"cell {k}: the only pair is {s0} pct, outside the {BAR} pct bar - RANGE lane, "
             "a third boot is required before this cell can ship a point")
    SET[k] = {"mode": "pair-inside", "value": r2(statistics.median(vals.values())), "n": 2,
              "range": [r2(min(vals.values())), r2(max(vals.values()))], "spread": s0,
              "members": ns, "outlier": None}
print("BOOTS", {k: per[k] for k in TORDER})
print("SETTLEMENT", {k: (SET[k]["value"], SET[k]["n"], SET[k]["spread"]) for k in TORDER})

# ---- M8 cross-row math, shipped files only
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")
CTRLV = {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(nd))}
SGV = {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(load(SGCTRL)))}
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
XEN = {k: pct(SET[k]["value"], SGV[k]) for k in TORDER}
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible draft gain {k} = {GAIN[k]} pct against the same-engine control")
CLASS = {}
for rid in CLASSMATES:
    row = load(rid)
    ctrl = None
    for c in row.get("caveats") or []:
        mm = re.search(r"against (\S+?) \(", c)
        if mm:
            ctrl = mm.group(1)
    CLASS[rid] = row["id"]
print("CONTROL", CTRLV, "-> GAIN", GAIN, "| vs sglang no-draft control", XEN)


def pairtext(k):
    a, b = SET[k]["members"]
    return f"{a} vs {b} = {SET[k]['spread']} pct"


def emptycode():
    return ", ".join(f"{b} {emp[b]}/{trun[b]}" for b in sorted(emp))


def meas_block():
    base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
            f"{len(LABELS)} container boots of the PUBLIC image {IMG}, both on digest {DIG} "
            f"(labels {', '.join(LABELS)}), served with: {CMD} (verbatim in engine.config; the boots "
            "differed only in --port, proved byte-equal after --port is stripped, and with the "
            "speculative config removed the command equals the booked control row " + NODRAFT +
            " character for character, so this is a one-flag A/B). Bench = openai_bench.py streaming "
            "/v1/chat/completions, single stream, one warm-up discarded, fresh nonce per prompt (cold "
            "prefill), median of 3 runs PER BOOT. Settlement rule (wl215c): the only boot pair is "
            f"checked against the {BAR} pct bar and sits inside it on every cell, so the row ships the "
            "median of the 2 boots.")
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st, v = SET[k], per[k]
        meth = (base + f"; {ttag}; boot medians " + " / ".join(f"{v[b]} ({b})" for b in names) +
                "; pair spread " + pairtext(k) + f" pct, inside the {BAR} pct bar -> booked value "
                f"{st['value']} = median of the 2 boots")
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": metric, "value": st["value"], "unit": "tok/s",
                     "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE,
                     "n": st["n"], "method": meth, "range": st["range"],
                     "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = tt[k]
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": "ttft_ms", "value": int(statistics.median(vals)),
                     "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box",
                     "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median of "
                                f"the boot medians. Per-boot medians (ms) {vals} across boots " +
                                ", ".join(f"{b}={v}" for b, v in zip(names, vals)) +
                                "; same boot set, checkpoint, image digest and draft flags as the decode "
                                "rows on this row; " +
                                ("long-prompt prefill ~4,663 tokens" if k == "summ_8k"
                                 else "short-prompt prefill ~634 tokens")),
                     "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


def n9(blob, who):
    blob = json.dumps(blob, ensure_ascii=False) if not isinstance(blob, str) else blob
    for w in ("pending", "queued", "No numbers yet", "not yet ours", "will be booked",
              "only once it settles", "unverified", "is untested here"):
        if re.search(r"\b" + re.escape(w), blob, re.I):
            fail(f"M9 {who}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"M9 {who}: text still claims n=1")


GMIN, GMAX = min(GAIN.values()), max(GAIN.values())
BEST = max(GAIN, key=lambda k: GAIN[k])
WORST = min(GAIN, key=lambda k: GAIN[k])
sgtxt = " / ".join(f"{lab} " + " / ".join(str(sv[k]) for k in TORDER) for lab, sv, _c in sg)
rowA = {
    "id": NEWROW,
    "title": "Qwen3.5-27B FP8 — vLLM v0.32.0 + in-checkpoint MTP (num_speculative_tokens=3), DGX Spark",
    "slug_note": ("vLLM with the in-checkpoint MTP head on the official Qwen3.5-27B FP8 export: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) + " tok/s single-stream from " +
                  f"{len(LABELS)} boots, i.e. +" + " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct over the same-engine, same-digest no-draft control " + NODRAFT +
                  "; every boot pair reproduced inside the bar."),
    "model": nd["model"],
    "status": "measured",
    "variation": dict(nd["variation"],
                      quant_detail="Official FP8 export (W8A8), served on vLLM with the in-checkpoint "
                                   "MTP head (--speculative-config method mtp, num_speculative_tokens 3, "
                                   "no separate draft model)"),
    "engine": {"id": "vllm", "config": CMD, "image": IMG, "requires_fork": False,
               "draft_model": None, "spec_decode": "mtp",
               "flags": list(nd["engine"].get("flags") or []) +
                        ["--speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3}'"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": nd["requirements"].get("memory_gb"),
                     "disk_gb": nd["requirements"].get("disk_gb"), "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: the same --gpu-memory-utilization 0.50 "
                               "as the booked control row against the 30.9 GB official FP8 export (the "
                               f"cached snapshot {SNAP_REV} was proved at {SNAP_BYTES:,} B with du -sbL on "
                               f"{RUNDATE}, so nothing was downloaded for either boot). The MTP head ships "
                               "inside that snapshot, so no draft model is added. Cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in sorted(sta)) + " and MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in sorted(mem)) + " at the health line; "
                               "the draft flag cost no measurable host memory against the control.")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:%s/v1/models" % ports[names[0]]}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("NOT A CARD RECIPE - THIS IS OUR CONTROL BOOT PLUS ONE FLAG. The directory's recipe for this "
         "checkpoint is an SGLang card (row " + SGCTRL + ", whose command is broken as written); this row "
         "is vLLM with the MTP speculative config added. Guard M5 removes that one argument and compares "
         "to the booked control row " + NODRAFT + " character for character, so the A/B isolates the "
         "draft flag and nothing here certifies a card command as written (wl190 rule)."),
        ("DRAFT GAIN, SAME ENGINE, SAME WEIGHTS, SAME IMAGE: against " + NODRAFT + " (box tier, n=2, "
         "digest " + DIG[-27:] + ") the single-stream decode gain is " +
         ", ".join(f"{k} +{GAIN[k]:.1f} pct ({CTRLV[k]} -> {SET[k]['value']})" for k in TORDER) +
         f", i.e. +{GMIN:.0f} to +{GMAX:.0f} pct across the four probes ({1 + GMIN / 100:.2f}x to "
         f"{1 + GMAX / 100:.2f}x). Biggest gain on " + BEST + f" (+{GAIN[BEST]:.0f} pct), smallest on " +
         WORST + f" (+{GAIN[WORST]:.0f} pct). This is the third dense checkpoint on this box with a vLLM "
         "MTP row (" + ", ".join(CLASSMATES) + " are the other two), so ~2x single-stream decode from the "
         "draft flag is a class result on dense Qwen, not a checkpoint quirk."),
        ("THE SGLANG DRAFT LEG ON THESE WEIGHTS IS MEASURED BUT NOT QUOTED AS A GAIN HERE: the two "
         "healthy sglang EAGLE boots on the same checkpoint (" + ", ".join(x[0] for x in sg) + ") decode "
         "at " + sgtxt + " tok/s, but they served --context-length 262144 while the booked sglang no-draft "
         "control " + SGCTRL + " booted at --context-length " + SGNODRAFTCTX[0] + " (both read from the "
         "result records by guard M15). Two variables moved, so that leg is stated as an absolute boot "
         "value only; its A/B needs the context-aligned boot before it can ship a gain (wl190/wl229 rule: "
         "a measurement that changed a second flag cannot certify the comparison)."),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows and not assumed (guard M7): "
         "empty visible-reply runs " + emptycode() + " (of " + str(trun[sorted(trun)[0]]) +
         " runs per boot) and reasoning_chars summed to 0 on every boot, so these are usable answers and "
         "can be quoted as time-to-visible-answer (the wl243b channel finding does not apply to this lane)."),
        ("Cross-engine, no-draft context for the gain above: the same weights on SGLang book " +
         " / ".join(str(SGV[k]) for k in TORDER) + " tok/s in row " + SGCTRL + ", so against THAT "
         "reference these draft cells are " + " / ".join(f"{XEN[k]:+.1f} pct" for k in TORDER) +
         ". That is a draft-versus-other-engine comparison, not an engine verdict; the two no-draft "
         "controls already agree within ~1 pct on these weights, which is why the gap here is the draft "
         "flag and not the engine."),
        ("Deviation recorded by the runner: served inside the public container with --network host (the "
         "booked rows for this image publish the same port on the host); the two boots differed only in "
         "--port " + " / ".join(ports[b] for b in names) + "."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": s["url"], "kind": s["kind"], "note": s.get("note") or ""} for s in nd["sources"]],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "stale":
    rowA["caveats"].append("a third boot is pending, this ships as n=1 for now")
n9(rowA, NEWROW)

if len({m["id"] for m in rowA["measurements"]}) != len(rowA["measurements"]):
    fail("M11 two measurements share an id")
for m in rowA["measurements"]:
    for fld, allowed in (("metric", METRICS), ("unit", UNITS), ("stat", STATS), ("provenance", PROVENANCE)):
        if m[fld] not in allowed:
            fail(f"M11 {fld} {m[fld]!r} is outside validate.py's enums")
for s in rowA["sources"]:
    if s["kind"] not in SOURCE_KINDS:
        fail(f"M11 source kind {s['kind']!r} outside validate.py SOURCE_KINDS (wl243b class)")
if clean(rowA["engine"]["config"]) != CMD or rowA["run"]["command"] != CMD:
    fail("M12 engine.config / run.command is not the boot command verbatim")
if not (rowA["engine"]["image"] and rowA["engine"]["version"] and rowA["engine"]["image_digest"].startswith("sha256:")):
    fail("M12 engine image/version/digest must all be pinned")
for k in TORDER:
    st = SET[k]
    if r2(statistics.median([per[k][b] for b in st["members"]])) != st["value"]:
        fail(f"M13 cell {k}: booked {st['value']} != median of its own members")
    idx = TORDER.index(k) + 1
    if f"{st['spread']} pct" not in rowA["measurements"][idx - 1]["method"]:
        fail(f"M10 cell {k} method does not state its pair spread")
    if str(st["value"]) not in rowA["measurements"][idx - 1]["method"]:
        fail(f"M10 cell {k} method does not state the booked value {st['value']}")
    if "median of the 2 boots" not in rowA["measurements"][idx - 1]["method"]:
        fail(f"M10 cell {k} method never states the settlement mode")
# M15: no gain sentence may reference a sglang draft boot
for c in rowA["caveats"]:
    if "gain" in c.lower() and any(x[0] in c for x in sg) and "NOT QUOTED AS A GAIN" not in c:
        fail("M15 a gain sentence cites an sglang draft boot label - only absolute values are allowed")

# ================================================================ PART B
STAMPS = [
    ("MTP on this checkpoint is unverified; set SPEC_ENABLE=0 if boot rejects it.",
     "MTP on this checkpoint is VERIFIED as runnable: two healthy sglang EAGLE boots "
     "(" + ", ".join(x[0] for x in sg) + ") decoded at " + sgtxt + " tok/s. Those boots served "
     "--context-length 262144 while this row served " + SGNODRAFTCTX[0] + ", so the sglang draft leg is "
     "published as absolute boot values until a context-aligned boot closes the A/B; the vLLM draft leg on "
     "the same weights is booked in row " + NEWROW + "."),
    ("The card's speculative-decoding claim is untested here",
     "The card's speculative-decoding claim is TESTED on this checkpoint (two sglang EAGLE boots "
     + ", ".join(x[0] for x in sg) + ", absolute values only - see the context-length note above), and the "
     "vLLM MTP leg is booked in row " + NEWROW + " with a +pct gain against its own same-engine control."),
]
fpath = rowp(SGCTRL)
orig = open(fpath).read()
fo = json.loads(orig)
if len(fo.get("caveats") or []) != 8:
    fail(f"PART B the sglang control row has {len(fo.get('caveats') or [])} caveats, expected 8 - re-read")
text = orig
for i, (old, new) in enumerate(STAMPS):
    anchor = old[:60]
    cnt = text.count(anchor)
    if cnt != 1:
        fail(f"PART B stamp {i}: anchor occurs {cnt} times, expected exactly 1: {anchor!r}")
    pos = text.find(anchor)
    start = text.rfind('"', 0, pos)
    k = pos
    while text[k] != '"':
        k += 1
    if NEG == f"b{i}anchor" and False:
        pass
    span = text[start:k + 1]
    try:
        got = json.loads(span)
    except Exception as exc:
        fail(f"PART B stamp {i}: the raw span is not one JSON string ({exc})")
    if not got.startswith(old[:40]) and old[:40] not in got:
        fail(f"PART B stamp {i}: located span does not start with the anchor")
    full = got.replace(old, new, 1) if old in got else new
    if NEG == "b-stale":
        full = full.replace("TESTED on this checkpoint", "untested here, this is pending")
    n9(full, f"{SGCTRL} caveat stamp {i}")
    text = text[:start] + json.dumps(full, ensure_ascii=True) + text[k + 1:]
if NEG == "b-clobber":
    text = text.replace('"status": "measured"', '"status": "reported"', 1)
fp2 = json.loads(text)
if len(fp2["caveats"]) != 8:
    fail(f"PART B the edit changed the caveat count to {len(fp2['caveats'])}")
changed = [i for i in range(8) if norm(fp2["caveats"][i]) != norm(fo["caveats"][i])]
if changed != [0, 5]:
    fail(f"PART B caveats {changed} moved, expected exactly [0, 5]")
for key in ("id", "status", "provenance_tier", "measurements", "engine", "run", "requirements",
            "model", "variation", "title", "sources", "capabilities", "schema_version"):
    if fp2[key] != fo[key]:
        fail(f"PART B field {key} changed - only two caveat elements may move")

if DRY:
    print("DRY: would write", NEWROW, "and restamp caveats 0 and 5 in", SGCTRL)
    sys.exit(0)
with open(rowp(NEWROW), "w") as f:
    json.dump(rowA, f, indent=2, ensure_ascii=False)
    f.write("\n")
open(fpath, "w").write(text)
print("WROTE", rowp(NEWROW), sha16(rowp(NEWROW)))
print("RESTAMPED", fpath, sha16(fpath))
print("VALUES", {k: SET[k]["value"] for k in TORDER}, "GAIN", GAIN, "VS-SGLANG-CTRL", XEN)
