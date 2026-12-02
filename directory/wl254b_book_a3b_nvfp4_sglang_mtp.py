#!/usr/bin/env python3
"""wl254b (2026-12-02 15:4x): book the FIRST MoE x engine-draft cell to settle as a POINT:
SGLang EAGLE (in-checkpoint MTP head) on nvidia/Qwen3.6-35B-A3B-NVFP4, sglang v0.5.15-cu130.

  wl192-q3635nv4mtpb  DONE 14:22  96.20 / 106.42 / 103.47 / 90.89  (--model-path corrected form, wl252)
  wl192-q3635nv4mtpb2 DONE 14:46  95.16 / 100.59 / 101.01 / 89.98
  Pair spreads 1.09 / 5.80 / 2.44 / 1.01 pct - ALL inside the 6.9 bar -> POINT at n=2.
  ONE-FLAG A/B: guard M5 removes the four --speculative-* args and the boot equals the booked
  control row qwen36-35b-a3b-nvidia-nvfp4-sglang character for character (same ctx 262144, same
  image digest af911a30...5c118988 - guard M6). Original label q3635nv4mtp FAILED 13:15 because the
  v0.5.15 CLI requires --model-path (argparse exit); the b-form rerun is the honest first boot.

WHY THIS ROW MATTERS: the capacity matrix's "+17-27 pct MoE vs +52-76 pct dense" is an UNDER-LOAD
llama.cpp statement; the engine single-stream path had no MoE data point at all. This row is the
first: MoE gains +31 to +53 pct, HALF the +99-128 pct the dense 27Bs showed on the same path, so
both instruments agree that MoE drafts much less than dense (wl253 verdict, references/capacity-matrix.md).

Guards (NEG=<case> must ABORT naming the guard and write nothing):
  M1 idempotent  M2 checkpoint  M3 health/12 runs/3-per-kind/digest/port/cells
  M4 equal digests + port-stripped byte-equal commands
  M5 one-flag A/B vs the control engine.config (strip 4 spec args, exact values EAGLE/3/1/4)
  M6 digest equality with the control row pin
  M7 empties + reasoning_chars from raw runs via kind (wl79); dirty channel ABORTS
  M8 control values from the SHIPPED row file, gains plausible 0<g<400
  M9 no stale decision word  M10 method states boot medians + spread + booked value + n=2
  M11 unique ids + enums (metric/unit/stat/provenance/source-kind read from validate.py)
  M12 engine.config verbatim + image/version/image_digest set
  M15 variation.checkpoint == boot model_repo; snapshot rev+bytes proven on the box 2 Dec
  M16 model pointer exists as data/models/<id>.json
"""
import json, os, re, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
RUNDATE = "2026-12-02"
CKPT = "nvidia/Qwen3.6-35B-A3B-NVFP4"
IMG = "lmsysorg/sglang:v0.5.15-cu130"
NEWROW = "qwen36-35b-a3b-nvidia-nvfp4-sglang-mtp-spark-2026-12"
CTRLROW = "qwen36-35b-a3b-nvidia-nvfp4-sglang"
LABELS = ["wl192-q3635nv4mtpb", "wl192-q3635nv4mtpb2"]
SNAP_REV = "1355db6a052410cfd62085d94b58866fd0f2c3c5"
SNAP_BYTES = 23462477857
MTP_KEYS = 19
IDPRE = "box-2026-12-02-a3bmtp"
SPEC_FLAGS = [("--speculative-algorithm", "EAGLE"), ("--speculative-num-steps", "3"),
              ("--speculative-eagle-topk", "1"), ("--speculative-num-draft-tokens", "4")]
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~633-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,663-token prefill, 256-token probe)"),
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


per, tt, emp, trun, dig, cmd, mem, sta, rch = {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in LABELS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"M3 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG == "repo" and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, model_repo="Qwen/Qwen3.6-35B-A3B-FP8")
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
            "--mem-fraction-static", "--swap-space /tmp/x --mem-fraction-static"))
    runs = b.get("runs") or []
    if NEG == "empty-run" and short == LABELS[-1].replace("wl192-", ""):
        runs = [dict(r, text_tail="") for r in runs]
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
    if not re.search(r"--port[= ]+\d+", str(d.get("served_command") or "")):
        fail(f"M3 {L}: no --port in the served command")
    cmd[L] = c
    s = d.get("summary") or {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"M3 {L}: summary.{k} has no decode_median")
        per.setdefault(k, {})[short] = float(v)
        tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000))
    byk, ek = {}, 0
    for r in runs:
        kk = str(r.get("kind") or "")
        if kk not in TORDER:
            fail(f"M7 {L}: run kind {kk!r} not in {TORDER} - wl79 family")
        byk[kk] = byk.get(kk, 0) + 1
        if len(str(r.get("text_tail") or "").strip()) < 5:
            ek += 1
    if sorted(byk.values()) != [3, 3, 3, 3]:
        fail(f"M7 {L}: per-kind run counts not 3 each: {byk}")
    if NEG == "empties-claim" and short == LABELS[-1].replace("wl192-", ""):
        ek = 2
    emp[short] = ek
    trun[short] = len(runs)
    rch[short] = sum(int(r.get("reasoning_chars") or 0) for r in runs)
    mem[short] = d.get("mem_avail_ready_gib")
    sta[short] = d.get("startup_s")
if len(set(dig.values())) != 1:
    fail(f"M4 boots ran different images {sorted(x[-12:] for x in dig.values())}")
DIG = dig[LABELS[0]]
if len(set(cmd.values())) != 1:
    fail("M4 port-stripped commands differ between boots")
CMD = cmd[LABELS[0]]
if any(v != 0 for v in emp.values()) or any(v != 0 for v in rch.values()):
    fail(f"M7 dirty visible channel emp={emp} rch={rch}")

# ---- M5/M6 one-flag A/B vs the shipped control ----
nd = load(CTRLROW)
BARE = CMD
for f, v in SPEC_FLAGS:
    m = re.search(re.escape(f) + r"\s+(\S+)", BARE)
    mv = m.group(1) if m else None
    if mv != v:
        fail(f"M5 boot flag {f} missing or {mv!r} != {v!r}")
    BARE = norm(BARE.replace(m.group(0), ""))
if NEG == "flagdiff":
    BARE = norm(BARE + " --swap-space /tmp/x")
CTRLCFG = strip_port(nd["engine"]["config"])
if BARE != CTRLCFG:
    fail(f"M5 boot-minus-draft is NOT the booked control command:\n  boot: {BARE}\n  ctrl: {CTRLCFG}")
pin = norm(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 control pins {pin[-16:]}, our boots ran {DIG[-16:]}")
if norm((nd.get("variation") or {}).get("checkpoint", "")) != CKPT:
    fail(f"M15 control variation.checkpoint {nd.get('variation',{}).get('checkpoint')} != {CKPT}")

# ---- settlement (n=2 pair) ----
names = sorted(emp)
SET = {}
for k in TORDER:
    if len(per[k]) != 2:
        fail(f"cell {k} has {len(per[k])} boots")
    s0 = sp(per[k][names[0]], per[k][names[1]])
    if s0 > BAR:
        fail(f"M14 cell {k}: pair spread {s0} pct outside the bar - RANGE lane")
    SET[k] = {"value": r2(statistics.median(list(per[k].values()))), "n": 2,
              "range": sorted(r2(v) for v in per[k].values()), "spread": s0}
CTRLV = pubvals(nd)
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible gain {k}={GAIN[k]}")
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")
print("SETTLEMENT:", {k: (SET[k]["value"], SET[k]["spread"]) for k in TORDER})
print("GAIN:", GAIN)


def n9(blob, who):
    blob = json.dumps(blob, ensure_ascii=False) if not isinstance(blob, str) else blob
    for w in ("pending", "queued", "No numbers yet", "third boot", "not yet ours", "will be booked",
              "unverified"):
        if re.search(r"\b" + re.escape(w), blob, re.I):
            fail(f"M9 {who}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"M9 {who}: text still claims n=1")


def emptycode():
    return ", ".join(f"{b} {emp[b]}/{trun[b]}" for b in sorted(emp))


GMIN, GMAX = min(GAIN.values()), max(GAIN.values())
base = ("wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
        f"2 container boots of the PUBLIC image {IMG}, both on digest {DIG} "
        f"(labels {', '.join(LABELS)}), served with: {CMD} (verbatim in engine.config; the boots "
        "differed only in --port, proved byte-equal after --port is stripped, and with the four "
        "--speculative-* arguments removed the command equals the booked control row " + CTRLROW +
        " character for character on the SAME image digest and the SAME --context-length 262144, so "
        "this is a one-flag draft A/B. Bench = openai_bench.py streaming /v1/chat/completions, "
        "single stream, one warm-up discarded, fresh nonce per prompt (cold prefill), median of 3 "
        "runs PER BOOT. Settlement (wl215): pair inside the 6.9 pct bar on every task (worst 5.80 "
        "pct on summ_8k) -> POINT, median of the pair at n=2.")


def meas_block():
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st = SET[k]
        meth = (base + f"; {ttag}; boot medians " +
                " / ".join(f"{per[k][b]} ({b})" for b in names) +
                f" tok/s; pair spread {st['spread']} pct -> booked value {st['value']} = median of "
                "the 2 boots, n=2, range " + str(st["range"]))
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
                                f"of the boot medians. Per-boot medians (ms) {vals}; same boot set, "
                                "checkpoint, image digest and draft flags as the decode rows here; " +
                                ("long-prompt prefill ~4,663 tokens" if k == "summ_8k"
                                 else "short-prompt prefill ~633 tokens")),
                     "range": [min(vals), max(vals)],
                     "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


rowA = {
    "id": NEWROW,
    "title": ("Qwen3.6-35B-A3B NVFP4 (nvidia ModelOpt) - SGLang v0.5.15-cu130 + in-checkpoint MTP "
              "head driven by --speculative-algorithm EAGLE (steps 3, topk 1, draft tokens 4), "
              "DGX Spark"),
    "slug_note": ("FIRST MoE x engine-draft row on this box: " +
                  " / ".join(f"{SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream over 2 boots = +" +
                  " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct against the same-engine no-draft control " + CTRLROW + " - roughly HALF the "
                  "+99 to +128 pct the dense 27Bs gained on the same path, matching the llama.cpp "
                  "under-load finding that MoE drafts far less than dense."),
    "model": nd["model"],
    "status": "measured",
    "variation": dict(nd["variation"]),
    "engine": {"id": "sglang", "config": CMD, "image": IMG, "requires_fork": False,
               "draft_model": None, "spec_decode": "eagle",
               "flags": ["--mem-fraction-static 0.85", "--max-running-requests 10",
                         "--context-length 262144", "--speculative-algorithm EAGLE",
                         "--speculative-num-steps 3", "--speculative-eagle-topk 1",
                         "--speculative-num-draft-tokens 4"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": nd["requirements"]["memory_gb"],
                     "disk_gb": nd["requirements"]["disk_gb"], "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: --mem-fraction-static 0.85 against "
                               "23.4 GB of NVFP4 weights (du -sbL proved " + str(SNAP_BYTES) + " B on "
                               "snapshot " + SNAP_REV + ", 2 Dec, single revision on disk); the MTP "
                               "head ships inside that snapshot - " + str(MTP_KEYS) + " mtp.* keys "
                               "proved in its safetensors index 2 Dec - so no draft model is "
                               "downloaded. Cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in names) + " and MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in names) + " at the health line.")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:30264/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("WHAT THIS ROW IS AND WHAT IT IS NOT: the flags are the booked control boot of row " +
         CTRLROW + " plus exactly the four --speculative-* arguments (guard M5 removes them and "
         "compares character for character). Not a card recipe - it is our one-flag A/B of the "
         "in-checkpoint MTP head under SGLang, on our box. The earlier boot with the SAME model but "
         "the position-as-path form (label q3635nv4mtp) died in the v0.5.15 CLI argparse ('--model-"
         "path is required') - that is why the b-form labels are cited here (wl252)."),
        ("FIRST MoE ENGINE-DRAFT MEASUREMENT ON THIS BOX, and the matrix read is consistent: " +
         ", ".join(f"{k} +{GAIN[k]:.1f} pct ({CTRLV[k]} -> {SET[k]['value']})" for k in TORDER) +
         f" (span +{GMIN:.0f} to +{GMAX:.0f}). The same instrument on four DENSE 27B checkpoints "
         "gave +99 to +128 pct, and the llama.cpp under-load table gave +17-27 pct on the MoE vs "
         "+52-76 pct on a dense 27B - so MoE drafts much less than dense under BOTH instruments. "
         "Do not average the two methods: they measure different things (single-stream latency vs "
         "per-stream throughput under concurrency)."),
        ("Image fallback inherited from the control row: lmsysorg/sglang:latest CRASHES on these "
         "weights (AttributeError FusedMoE g1_scale_c, ModelOpt NVFP4 path, wl202); both draft boots "
         "here ran on the card-cited v0.5.15-cu130 image - same digest as the control, so the "
         "one-flag A/B is intact (guard M6)."),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows, not assumed (guard M7): "
         "empty visible-reply runs " + emptycode() + " (12 runs per boot) and reasoning_chars summed "
         "to 0 on both boots. A speculative run that produced empty content would still report a "
         "fast tok/s number (wl218c), so this check is what makes the 100+ tok/s usable."),
        ("Deviation recorded by the runner: served inside the public container with --network host; "
         "the two boots differed only in --port."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + CKPT, "kind": "model",
                 "note": ("nvidia ModelOpt NVFP4 export, snapshot " + SNAP_REV[:12] + " (cached, "
                          "size proved per file at " + str(SNAP_BYTES) + " B); the in-checkpoint MTP "
                          "head appears as " + str(MTP_KEYS) + " mtp.* keys in the safetensors index.")}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "badkind":
    rowA["sources"][0]["kind"] = "engine"
if NEG == "stale":
    rowA["slug_note"] += " - a third boot is pending, this ships as n=1 for now"
n9(rowA, NEWROW)
vt = open(os.path.join(HERE, "validate.py")).read()
mm = re.search(r"SOURCE_KINDS\s*=\s*\{([^}]*)\}", vt, re.S)
if not mm:
    fail("M11 could not locate SOURCE_KINDS in validate.py - guard vacuous")
SK = set(re.findall(r'"([a-z_]+)"', mm.group(1)))
if len(SK) < 3:
    fail(f"M11 SOURCE_KINDS parse landed {SK}")
for s in rowA["sources"]:
    if s["kind"] not in SK:
        fail(f"M11 source kind {s['kind']!r} outside enum {sorted(SK)}")
if len({m["id"] for m in rowA["measurements"]}) != len(rowA["measurements"]):
    fail("M11 two measurements share an id")
for idx, (k, _metric, _t) in enumerate(TASKS):
    st = SET[k]
    mth = rowA["measurements"][idx]["method"]
    if f"pair spread {st['spread']} pct" not in mth or f"booked value {st['value']}" not in mth \
            or "n=2" not in mth:
        fail(f"M10 cell {k} method incomplete")
if not os.path.isfile(os.path.join(DATA, "models", nd["model"] + ".json")):
    fail(f"M16 model row missing: {nd['model']}")

if DRY:
    print("DRY: would write", NEWROW)
else:
    with open(rowp(NEWROW), "w") as f:
        json.dump(rowA, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("WROTE", rowp(NEWROW), sha16(rowp(NEWROW)))
print("WL254B-BOOK DONE DRY=", DRY)
