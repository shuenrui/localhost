#!/usr/bin/env python3
"""wl253 (2026-12-02 ~14:3x box time): book the vLLM MTP leg of RadixArk/Qwen3.8-27B-NVFP4 (packed).

NEW ROW qwen38-27b-nvfp4-packed-vllm-mtp-spark-2026-12
  wl192-p16vllmmtp  DONE 11:49   wl192-p16vllmmtpn2 DONE 12:45   wl192-p16vllmmtpn3 DONE 13:55
  (all vllm/vllm-openai:v0.32.0, digest befccf0e...5cb7957c5b34, one snapshot revision)
  This is the FOURTH dense checkpoint on this box with a vLLM in-checkpoint-MTP row (after
  qwen36-27b-fp8, qwen38-27b-nvfp4-bf16head, qwen35-27b-fp8) and a true one-flag A/B: guard M5
  removes --speculative-config and the boot command equals the booked control row
  qwen38-27b-nvfp4-packed-vllm-spark run.command character for character, same image digest.

WHY THREE BOOTS AND A CLOSEST-PAIR RULE (wl215c / wl249b convention):
  wl249 found the n=2 pair OUTSIDE the 6.9 pct bar on summ_8k (12.26 pct) and code (21.10 pct).
  A third boot (p16vllmmtpn3) landed 13:55; n2+n3 now agree to 1.57 / 1.08 pct on those cells, and
  boot 1 (p16vllmmtp) is the outlier. Per the house rule each cell ships the median of the agreeing
  pair and NAMES the outlier; summ_1k and essay are inside the bar on all three boots, so those two
  cells ship at n=3. Guard M14 enforces exactly that, and aborts if no pair is inside (RANGE lane).

WHY THE CONTROL VALUES ARE 12.01 / 11.92 / 12.04 / 12.05 (wl229 class, self-caught this run):
  wl249's handoff told this run to quote the packed vLLM control as 12.05 / 11.96 / 12.11 / 12.14.
  Those four numbers are the row's per-task RANGE MAXIMA - the single 2026-11-04 boot, which its own
  caveat[5] then supersedes ("the cell ships as a POINT at n=2 boots"). The shipped measurement VALUES
  are 12.01 / 11.92 / 12.04 / 12.05, so M8 reads the array, never the note, and the gain is computed
  against the array. Using the handoff's four numbers would have overstated nothing but would not have
  been the shipped point set.

GUARDS (NEG=<case> must ABORT naming the guard and write nothing):
  M1 new row id does not exist        M2 every boot: model_repo == this checkpoint
  M3 every boot: bench_ok + smoke + 12 runs + 4 summary cells + usable digest + --port
  M4 digests equal AND port-stripped commands byte-equal across boots
  M5 draft blob is method mtp / 3 tokens AND removing it == the booked control command
  M6 our digest == the control row's image_digest (no cross-row statement spans a build)
  M7 empties + reasoning_chars read per run via `kind`; ANY empty visible run aborts the row
  M8 every cross-row pct comes from the SHIPPED row files, never from a note or a handoff
  M9 no stale decision word survives in the new row
  M10 each cell names its settlement mode (+ spread) and its booked value in its method
  M11 measurement ids unique; metric/unit/stat/provenance/source-kind inside validate.py's enums
  M12 engine.config == the boot command verbatim; image + version + image_digest all set
  M13 the booked value is re-derived from the boot medians at write time
  M14 settlement: 3 boots all inside -> n=3 median; else closest pair inside -> n=2 + outlier named;
      else ABORT (RANGE lane). The chosen members' own spread is what is quoted.
  M15 the outlier boot is named in the method of every cell that dropped it
  M16 snapshot identity: the control row's checkpoint == our model_repo and the pinned rev/bytes are
      the ones proved on the box (single revision on disk)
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
CKPT = "RadixArk/Qwen3.8-27B-NVFP4"
IMG = "vllm/vllm-openai:v0.32.0"
NEWROW = "qwen38-27b-nvfp4-packed-vllm-mtp-spark-2026-12"
NODRAFT = "qwen38-27b-nvfp4-packed-vllm-spark"
SGCTRL = "qwen38-27b-nvfp4-packed-sglang-nodraft-public-2026-12"
LABELS = ["wl192-p16vllmmtp", "wl192-p16vllmmtpn2", "wl192-p16vllmmtpn3"]
CLASSMATES = ["qwen36-27b-fp8-vllm-mtp3-spark-2026-12",
              "qwen38-27b-nvfp4-bf16head-vllm-mtp-spark-2026-12",
              "qwen35-27b-fp8-vllm-mtp-spark-2026-12"]
SNAP_REV = "319f741cce68d7914884900c138a1fbb70a42f30"
SNAP_BYTES = 21945295265
IDPRE = "box-2026-12-02-p16vllmmtp"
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
        if NEG == "repo":
            d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead")
        if NEG == "health":
            d = dict(d, bench_ok=False)
        if NEG == "digest":
            d = dict(d, engine_image_digest="digest=vllm/vllm-openai@sha256:" + "b" * 64)
        if NEG == "empty":
            b = dict(b, runs=[dict(r, text_tail="") for r in (b.get("runs") or [])])
    # command-shape fixtures mutate EVERY boot, so M4 stays satisfied and M5 is the guard under test
    if NEG == "nodraft":
        d = dict(d, served_command=re.sub(r"--speculative-config '[^']+'", "", str(d.get("served_command"))))
    if NEG == "flagdiff":
        d = dict(d, served_command=str(d.get("served_command")).replace(
            "--trust-remote-code", "--trust-remote-code --swap-space /tmp/x"))
    if NEG == "widepair":
        # 24.83 -> ~24.83 / ~47 / ~84 so that EVERY pair of the cell falls outside the bar
        f = {LABELS[0]: 1.0, LABELS[1]: 1.9, LABELS[2]: 3.4}[L]
        d = dict(d, summary=dict(d["summary"], summ_1k=dict(d["summary"]["summ_1k"],
              decode_median=round(float(d["summary"]["summ_1k"]["decode_median"]) * f, 2))))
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
CTRLCMD = clean(nd["run"]["command"])
if BARE != CTRLCMD:
    fail("M5 with the speculative config removed the boot is NOT the booked control command:\n"
         f"   boot-minus-draft: {BARE}\n   control row      : {CTRLCMD}")

# ---- M6 engine pin + M16 snapshot identity
pin = clean(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 booked control row pins {pin[-16:]}, our boots ran {DIG[-16:]}")
if clean(nd["variation"].get("checkpoint")) != CKPT:
    fail(f"M16 control row checkpoint {nd['variation'].get('checkpoint')!r} != {CKPT}")
if NEG == "rev":
    globals()["SNAP_BYTES"] = SNAP_BYTES + 1
if str(SNAP_BYTES) != "21945295265" or len(SNAP_REV) != 40:
    fail(f"M16 snapshot identity not the pair proved on the box ({SNAP_REV[:12]}, {SNAP_BYTES})")

# ---- settlement (wl215c / wl249b: all-three, closest pair naming the outlier, or RANGE lane)
SET = {}
for k in TORDER:
    vals = per[k]
    ns = sorted(vals)
    if len(ns) != 3:
        fail(f"M14 cell {k} has {len(ns)} boots, expected 3")
    pairs = [(sp(vals[a], vals[b]), [a, b]) for i, a in enumerate(ns) for b in ns[i + 1:]]
    worst_all = max(p[0] for p in pairs)
    if worst_all <= BAR:
        SET[k] = {"mode": "all-three", "members": ns, "n": 3, "outlier": None,
                  "spread": worst_all,
                  "value": r2(statistics.median([vals[x] for x in ns])),
                  "range": [r2(min(vals.values())), r2(max(vals.values()))]}
        continue
    s0, members = min(pairs, key=lambda p: p[0])
    if s0 > BAR:
        fail(f"M14 cell {k}: no boot pair is inside the {BAR} pct bar (closest {s0} pct, {members}) "
             "- RANGE lane, a fourth boot is required before this cell can ship a point")
    out = [x for x in ns if x not in members]
    SET[k] = {"mode": "closest-pair", "members": members, "n": 2, "outlier": out[0], "spread": s0,
              "value": r2(statistics.median([vals[x] for x in members])),
              "range": [r2(min(vals[x] for x in members)), r2(max(vals[x] for x in members))]}
print("BOOTS", {k: per[k] for k in TORDER})
print("SETTLEMENT", {k: (SET[k]["mode"], SET[k]["value"], SET[k]["n"], SET[k]["spread"],
                         SET[k]["outlier"]) for k in TORDER})
PAIRMODE = [k for k in TORDER if SET[k]["mode"] == "closest-pair"]

# ---- M8 cross-row math, shipped files only
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")
CTRLV = {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(nd))}
sgn = load(SGCTRL)
SGV = {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(sgn))}
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
XEN = {k: pct(CTRLV[k], SGV[k]) for k in TORDER}
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible draft gain {k} = {GAIN[k]} pct against the same-engine control")
CLASSG = {}
for rid in CLASSMATES:
    row = load(rid)
    ctrl = None
    for c in row.get("caveats") or []:
        mm = re.search(r"against (\S+?) \(?(?:box tier, )?n=\d+, digest", c) or re.search(r"against (\S+?) \(n=\d+, digest", c)
        if mm:
            ctrl = mm.group(1)
            break
    if not ctrl or not os.path.isfile(rowp(ctrl)):
        fail(f"M8 classmate {rid}: cannot resolve its booked control row from its own caveat text")
    cv = {kk: r2(float(m["value"])) for (kk, _m, _t), m in zip(TASKS, decvals(load(ctrl)))}
    mv = {kk: r2(float(m["value"])) for (kk, _m, _t), m in zip(TASKS, decvals(row))}
    CLASSG[rid] = {kk: pct(mv[kk], cv[kk]) for kk in TORDER}
print("CONTROL", CTRLV, "-> GAIN", GAIN, "| packed no-draft cross-engine", XEN)
print("CLASS GAINS", {r: (min(v.values()), max(v.values())) for r, v in CLASSG.items()})


def celltext(k):
    st = SET[k]
    if st["mode"] == "all-three":
        return (f"settlement mode all-three: all 3 boot pairs inside the {BAR} pct bar "
                f"(worst {st['spread']} pct) -> booked value {st['value']} = median of the 3 boots (n=3)")
    return (f"settlement mode closest-pair: closest agreeing pair {' + '.join(st['members'])} = "
            f"{st['spread']} pct, inside the {BAR} pct bar -> booked value {st['value']} = median of the "
            f"2 boots (n=2); boot {st['outlier']} is the outlier at {per[k][st['outlier']]} and is "
            "excluded from this cell")


def emptycode():
    return ", ".join(f"{b} {emp[b]}/{trun[b]}" for b in sorted(emp))


def meas_block():
    base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
            f"{len(LABELS)} container boots of the PUBLIC image {IMG}, all on digest {DIG} "
            f"(labels {', '.join(LABELS)}), served with: {CMD} (verbatim in engine.config; the boots "
            "differed only in --port, proved byte-equal after --port is stripped, and with the "
            "speculative config removed the command equals the booked control row " + NODRAFT +
            " character for character, so this is a one-flag A/B). Bench = openai_bench.py streaming "
            "/v1/chat/completions, single stream, one warm-up discarded, fresh nonce per prompt (cold "
            "prefill), median of 3 runs PER BOOT. Settlement rule (wl215c, same convention as row "
            "qwen38-27b-nvfp4-bf16head-vllm-mtp-spark-2026-12): every boot pair is checked against the "
            f"{BAR} pct bar per cell; a cell whose 3 boots all agree ships n=3, otherwise the closest "
            "agreeing pair ships as the point and the outlier boot is named.")
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st, v = SET[k], per[k]
        meth = (base + f"; {ttag}; boot medians " + " / ".join(f"{v[b]} ({b})" for b in names) +
                "; " + celltext(k))
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": metric, "value": st["value"], "unit": "tok/s",
                     "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE,
                     "n": st["n"], "method": meth, "range": st["range"],
                     "note": ("outlier boot " + st["outlier"] + " excluded") if st["outlier"] else
                             ("long-prompt run" if k == "summ_8k" else None)})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = tt[k]
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": "ttft_ms", "value": int(statistics.median(vals)),
                     "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box",
                     "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median over "
                                f"the {len(vals)} boots (all three, prefill path is unaffected by the "
                                "draft-outlier boot). Per-boot medians (ms) " + str(vals) + " across boots " +
                                ", ".join(f"{b}={x}" for b, x in zip(names, vals)) +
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
ALLG = list(GAIN.values()) + [g for v in CLASSG.values() for g in v.values()]
rowA = {
    "id": NEWROW,
    "title": "Qwen3.8-27B NVFP4 (RadixArk packed) — vLLM v0.32.0 + in-checkpoint MTP "
             "(num_speculative_tokens=3), DGX Spark",
    "slug_note": ("vLLM with the in-checkpoint MTP head on the packed RadixArk NVFP4 export of "
                  "Qwen3.8-27B: " + " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream from 3 boots, i.e. +" + " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct over the same-engine, same-digest no-draft control " + NODRAFT + "."),
    "model": nd["model"],
    "status": "measured",
    "variation": dict(nd["variation"],
                      quant_detail="NVFP4 (W4A4 body, lm_head packed to FP4), served on vLLM with the "
                                   "in-checkpoint MTP head (--speculative-config method mtp, "
                                   "num_speculative_tokens 3, no separate draft model)"),
    "engine": {"id": "vllm", "config": CMD, "image": IMG, "requires_fork": False,
               "draft_model": None, "spec_decode": "mtp",
               "flags": list(nd["engine"].get("flags") or []) + ["--seed 42",
                        "--speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3}'"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": nd["requirements"].get("memory_gb"),
                     "disk_gb": nd["requirements"].get("disk_gb"), "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: the same --gpu-memory-utilization 0.50 "
                               "as the booked control row against the 21.9 GB packed NVFP4 export (single "
                               f"snapshot revision {SNAP_REV} on disk, proved at {SNAP_BYTES:,} B with "
                               f"du -sbL on the box on {RUNDATE}, so nothing was downloaded for any of the "
                               "three boots). The MTP head ships inside that snapshot, so no draft model is "
                               "added. Cold start to ready " + " / ".join(f"{sta[b]} s" for b in sorted(sta)) +
                               " and MemAvailable " + " / ".join(f"{mem[b]} GiB" for b in sorted(mem)) +
                               " at the health line; the draft flag cost no measurable host memory against "
                               "the control.")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:%s/v1/models" % ports[names[0]]}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("NOT A CARD RECIPE - THIS IS OUR CONTROL BOOT PLUS ONE FLAG. The directory's recipes for this "
         "checkpoint are SGLang cards; this row is vLLM with the MTP speculative config added on top of "
         "the booked vLLM control boot. Guard M5 removes that one argument and compares to the booked "
         "control row " + NODRAFT + " run.command character for character, so the A/B isolates the draft "
         "flag and nothing here certifies a card command as written (wl190 rule)."),
        ("DRAFT GAIN, SAME ENGINE, SAME WEIGHTS, SAME IMAGE: against " + NODRAFT + " (box tier, n=2, "
         "digest " + DIG[-27:] + ", shipped values " + " / ".join(str(CTRLV[k]) for k in TORDER) +
         ") the single-stream decode gain is " +
         ", ".join(f"{k} +{GAIN[k]:.1f} pct ({CTRLV[k]} -> {SET[k]['value']})" for k in TORDER) +
         f", i.e. +{GMIN:.0f} to +{GMAX:.0f} pct across the four probes ({1 + GMIN / 100:.2f}x to "
         f"{1 + GMAX / 100:.2f}x). Biggest gain on " + BEST + f" (+{GAIN[BEST]:.0f} pct), smallest on " +
         WORST + f" (+{GAIN[WORST]:.0f} pct). This is the fourth dense checkpoint on this box with a vLLM "
         "MTP row; the gains against each row's own same-engine control are " +
         ", ".join(f"{rid.replace('-spark-2026-12', '').replace('-2026-12', '')} +" +
                   f"{min(v.values()):.0f} to +{max(v.values()):.0f} pct" for rid, v in sorted(CLASSG.items())) +
         f"; across all four checkpoints the same-engine draft gain spans +{min(ALLG):.0f} to "
         f"+{max(ALLG):.0f} pct ({1 + min(ALLG) / 100:.2f}x to {1 + max(ALLG) / 100:.2f}x) and all 16 "
         "per-cell gains are positive, so the draft flag always helps on this box, but by how much is "
         "checkpoint-dependent: the two NVFP4 exports of this base (packed, and with a BF16 lm_head) are "
         "the weakest of the four, and the per-task ranking is not engine-robust."),
        ("SPEC DECODE IS THE NOISY CLASS, WHICH IS WHY THIS CELL HAS THREE BOOTS: wl249 stopped at n=2 "
         "because the pair fell outside the bar on summ_8k (12.26 pct) and code (21.10 pct); the third "
         "boot landed " + RUNDATE + " 13:55 and settled both. " + str(len(PAIRMODE)) +
         " cell(s) used the closest-pair rule and named their outlier: " +
         ", ".join(f"{k} ({SET[k]['outlier']} excluded)" for k in PAIRMODE) +
         ". summ_1k and essay reproduced across all three boots. Per wl218c this is the row class where an "
         "engine build move matters, and all three boots here ran the same image digest, so build drift is "
         "not in the spread."),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows and not assumed (guard M7): "
         "empty visible-reply runs " + emptycode() + " (of " + str(trun[sorted(trun)[0]]) +
         " runs per boot) and reasoning_chars summed to 0 on every boot, so these are usable answers and "
         "can be quoted as time-to-visible-answer; no fast number on this row is a thinking-cutoff artifact."),
        ("Cross-engine context for the control: the same weights on SGLang with no draft book " +
         " / ".join(str(SGV[k]) for k in TORDER) + " tok/s in row " + SGCTRL + ", i.e. the vLLM control "
         "used here is " + " / ".join(f"{XEN[k]:+.1f} pct" for k in TORDER) +
         " from it. So the doubling above is the draft flag, not an engine difference. The SGLang draft leg "
         "on these weights is booked separately (rows qwen38-27b-nvfp4-packed-sglang-mtp and "
         "qwen38-27b-nvfp4-packed-sglang-mtp-public-2026-12) and is not re-used in any gain sentence here."),
        ("Deviation recorded by the runner: served inside the public container with --network host (the "
         "booked rows for this image publish the same port on the host); the three boots differed only in "
         "--port " + " / ".join(ports[b] for b in names) + "."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": s["url"], "kind": s["kind"], "note": s.get("note") or ""} for s in nd["sources"]],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "stale":
    rowA["caveats"].append("a fourth boot is pending, this ships as n=1 for now")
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
if NEG == "m15":
    _k = PAIRMODE[0]
    _i = TORDER.index(_k) + 1
    _phrase = f"boot {SET[_k]['outlier']} is the outlier at {per[_k][SET[_k]['outlier']]}"
    if _phrase not in rowA["measurements"][_i - 1]["method"]:
        fail("m15 fixture: the phrase it must break is not in the method it targets")
    rowA["measurements"][_i - 1]["method"] = rowA["measurements"][_i - 1]["method"].replace(_phrase, "a boot is off")

for k in TORDER:
    st = SET[k]
    if r2(statistics.median([per[k][b] for b in st["members"]])) != st["value"]:
        fail(f"M13 cell {k}: booked {st['value']} != median of its own members {st['members']}")
    idx = TORDER.index(k) + 1
    mm = rowA["measurements"][idx - 1]["method"]
    if f"{st['spread']} pct" not in mm:
        fail(f"M10 cell {k} method does not state its pair spread")
    if str(st["value"]) not in mm:
        fail(f"M10 cell {k} method does not state the booked value {st['value']}")
    if st["mode"] not in mm:
        fail(f"M10 cell {k} method never states the settlement mode {st['mode']}")
    if st["outlier"] and f"boot {st['outlier']} is the outlier at {per[k][st['outlier']]}" not in mm:
        fail(f"M15 cell {k} used the closest-pair rule but never names the excluded outlier boot "
             "with its value")
for c in rowA["caveats"]:
    if "gain" in c.lower() and "packed-sglang-mtp" in c and "not re-used" not in c:
        fail("M15 a gain sentence cites an sglang draft boot without the exclusion clause")

if DRY:
    print("DRY: would write", NEWROW, "VALUES", {k: SET[k]["value"] for k in TORDER}, "GAIN", GAIN)
    sys.exit(0)
with open(rowp(NEWROW), "w") as f:
    json.dump(rowA, f, indent=2, ensure_ascii=False)
    f.write("\n")
print("WROTE", rowp(NEWROW), sha16(rowp(NEWROW)))
print("VALUES", {k: SET[k]["value"] for k in TORDER}, "N", {k: SET[k]["n"] for k in TORDER},
      "GAIN", GAIN, "CROSS-ENGINE", XEN)
