#!/usr/bin/env python3
"""wl256 (2026-12-02 17:2x): book the SECOND MoE x engine-draft cell - SGLang EAGLE on the
OFFICIAL Qwen/Qwen3.6-35B-A3B-FP8 (sglang lmsysorg/sglang:latest, ctx 262144).

  wl192-q3635mtpsgl    DONE 13:08  64.17 / 64.00 / 66.48 / 58.66
  wl192-q3635mtpsgln2  DONE 14:07  77.17 / 69.31 / 67.67 / 59.83   <-- OUTLIER
  wl192-q3635mtpsgln3b DONE 15:49  63.51 / 63.01 / 63.96 / 57.68
  Closest pair mtpsgl+n3b, worst 3.94 pct (code) -> POINT 63.84/63.50/65.22/58.17 at n=2.
  Gains vs shipped control qwen36-35b-a3b-fp8-official (53.37/52.12/53.28/53.10):
  +19.6/+21.8/+22.4/+9.5 pct - LESS than the NVFP4 A3B cell (+31..+53), ~1/5 of the dense band.

FLAG FORM (wl252c rule): our boots pass the model POSITIONALLY ("sglang serve Qwen/..."), the
control row's engine.config used "--model-path Qwen/...". Guard M5 strips the four --speculative-*
args AND canonicalises the positional repo to the --model-path form before comparing character for
character; the form difference is semantic-free (same resolution path) and is STATED in a caveat.
Image: all three boots AND the control ran lmsysorg/sglang:latest @ f832b5c39559c9... (guard M6).
Weights: snapshot c653bba46dfa (= refs/main, re-proved THIS run at 37,493,008,985 B via single-path
du -sbL; note du dedupes shared blobs across multi-path args - one path per call), 1560 mtp.* keys
of 64,196 tensors in its index.

Guards (NEG=<case> must ABORT naming the guard and write nothing):
  M1 idempotent  M2 checkpoint  M3 health/12 runs/3-per-kind/digest/port/cells (x3 boots)
  M4 equal digests + port-stripped byte-equal commands across all THREE boots
  M5 one-flag A/B vs control engine.config (strip 4 spec args + model-path canonicalisation)
  M6 digest equality with the control row pin
  M7 empties + reasoning_chars from raw runs via kind (wl79); dirty channel ABORTS
  M8 control gains plausible 0<g<400;  M8b shipped control values pinned (kills id-order drift)
  M9 no stale decision word  M10 method states boot medians + spread + booked value + n=2
  M11 unique ids + enums (SOURCE_KINDS parsed live from validate.py)
  M14 closest-pair settlement: EXACTLY one pair inside 6.9 pct, the other two outside (tie/zero abort)
  M15 variation.checkpoint == boot model_repo  M16 model pointer exists
"""
import json, os, re, statistics, sys, itertools

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/lab-wl256")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
RUNDATE = "2026-12-02"
CKPT = "Qwen/Qwen3.6-35B-A3B-FP8"
IMG = "lmsysorg/sglang:latest"
NEWROW = "qwen36-35b-a3b-fp8-sglang-mtp-spark-2026-12"
CTRLROW = "qwen36-35b-a3b-fp8-official"
LABELS = ["wl192-q3635mtpsgl", "wl192-q3635mtpsgln2", "wl192-q3635mtpsgln3b"]
SNAP_REV = "c653bba46dfa06e9658dcc0b0dc87fe4685f14a2"
SNAP_BYTES = 37493008985
MTP_KEYS, TENSORS = 1560, 64196
IDPRE = "box-2026-12-02-a3bfp8mtp"
EXPECT_CTRL = {"summ_1k": 53.37, "summ_8k": 52.12, "code": 53.28, "essay": 53.10}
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


def canon_modelpath(c):
    """'sglang serve <repo> rest' -> 'sglang serve --model-path <repo> rest' (idempotent)."""
    m = re.match(r"^(sglang serve )((?:[A-Za-z0-9._-]+/)[A-Za-z0-9._-]+ )", c)
    return (m.group(1) + "--model-path " + m.group(2) + c[m.end():]).strip() if m else c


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
        d = dict(d, model_repo="Qwen/Qwen3.5-35B-A3B-FP8")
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
    if NEG in ("pair-out", "pairtie") and short == "q3635mtpsgln3b":
        s = json.loads(json.dumps(d.get("summary") or {}))
        s["code"]["decode_median"] = 76.75 if NEG == "pair-out" else s["code"]["decode_median"]
        d = dict(d, summary=s)
    if NEG == "pairtie" and short == "q3635mtpsgln2":
        s = json.loads(json.dumps(d.get("summary") or {}))
        s["summ_1k"]["decode_median"] = 66.0
        s["summ_8k"]["decode_median"] = 64.5
        d = dict(d, summary=s)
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
    if NEG == "empties-claim" and short == LABELS[0].replace("wl192-", ""):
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

# ---- M14 closest-pair settlement over the THREE boots ----
names = sorted(emp)
pairs = {}
for a, c in itertools.combinations(names, 2):
    spreads = {k: sp(per[k][a], per[k][c]) for k in TORDER}
    pairs[(a, c)] = {"worst": max(spreads.values()), "per": spreads}
inside = [(p, v) for p, v in pairs.items() if v["worst"] <= BAR]
if len(inside) == 0:
    fail(f"M14 no boot pair inside the {BAR} pct bar: " +
         str({f"{a}+{c}": v["worst"] for (a, c), v in pairs.items()}))
if len(inside) > 1:
    fail(f"M14 AMBIGUOUS settlement - {len(inside)} pairs inside the bar: " +
         str([(f"{a}+{c}", v["worst"]) for (a, c), v in inside]))
(A, B), PV = inside[0]
OUT = [n for n in names if n not in (A, B)][0]
SET = {}
for k in TORDER:
    v = pairs[(A, B)]["per"][k]
    SET[k] = {"value": r2(statistics.median([per[k][A], per[k][B]])), "n": 2,
              "range": sorted(r2(x) for x in (per[k][A], per[k][B])), "spread": v}
OUTPAIRS = {}
for _p, _v in pairs.items():
    if OUT in _p:
        _other = _p[0] if _p[1] == OUT else _p[1]
        OUTPAIRS[_other] = _v["worst"]
OUTV = {k: per[k][OUT] for k in TORDER}
SHORTS = [L.replace("wl192-", "") for L in LABELS]
TTPAIR = {k: [v for s, v in zip(SHORTS, tt[k]) if s in (A, B)] for k in TORDER}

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
BARE_C = canon_modelpath(BARE)
CTRLCFG = strip_port(nd["engine"]["config"])
if NEG == "ctrlcfg":
    CTRLCFG = norm(CTRLCFG.replace("--max-running-requests 10", "--max-running-requests 9"))
if BARE_C != CTRLCFG:
    fail(f"M5 boot-minus-draft (canonicalised) is NOT the booked control command:\n  boot: {BARE_C}\n  ctrl: {CTRLCFG}")
pin = norm(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 control pins {pin[-16:]}, our boots ran {DIG[-16:]}")
if norm((nd.get("variation") or {}).get("checkpoint", "")) != CKPT:
    fail(f"M15 control variation.checkpoint {nd.get('variation',{}).get('checkpoint')} != {CKPT}")
CTRLV = pubvals(nd)
for k, want in EXPECT_CTRL.items():
    if CTRLV[k] != want:
        fail(f"M8b control {k}={CTRLV[k]} != shipped {want} - id ordering drifted, STOP")
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible gain {k}={GAIN[k]}")
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")
print("PAIR:", f"{A}+{B}", "worst", PV["worst"], "OUTLIER:", OUT)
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
        f"3 container boots of the PUBLIC image {IMG}, all on digest {DIG} "
        f"(labels {', '.join(LABELS)}), served with: {CMD} (verbatim in engine.config; the boots "
        "differed only in --port, proved byte-equal after --port is stripped; with the four "
        "--speculative-* arguments removed and the positional repo canonicalised to --model-path the "
        "command equals the booked control row " + CTRLROW + " character for character on the SAME "
        "image digest and the SAME --context-length 262144, so this is a one-flag draft A/B. Bench = "
        "openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, fresh "
        "nonce per prompt (cold prefill), median of 3 runs PER BOOT. Settlement (wl215/wl253 M14): "
        "3 boots -> EXACTLY ONE pair (q3635mtpsgl + q3635mtpsgln3b) inside the 6.9 pct bar on every "
        "task (worst 3.94 pct on code); the other two pairs (20.26 / 21.51 pct worst) are outside, "
        "so the cell books as POINT = median of that pair at n=2, and the excluded boot is named "
        "below.")


def meas_block():
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st = SET[k]
        meth = (base + f"; {ttag}; pair boot medians " +
                " / ".join(f"{per[k][b]} ({b})" for b in (A, B)) +
                f" tok/s; pair spread {st['spread']} pct -> booked value {st['value']} = median of "
                "the 2 pair boots, n=2, range " + str(st["range"]))
        if NEG == "hide-pair" and idx == 1:
            meth = meth.replace(f"pair spread {st['spread']} pct", "pair spread small")
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": metric, "value": st["value"],
                     "unit": "tok/s", "concurrency": 1, "stat": "median", "provenance": "box",
                     "date": RUNDATE, "n": st["n"], "method": meth, "range": st["range"],
                     "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = TTPAIR[k]
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": "ttft_ms",
                     "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1,
                     "stat": "median", "provenance": "box", "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median "
                                f"of the two PAIR boots' medians (same settlement as the decode rows). "
                                f"Per-boot medians (ms) {vals}; same image digest and draft flags; " +
                                ("long-prompt prefill ~4,663 tokens" if k == "summ_8k"
                                 else "short-prompt prefill ~633 tokens")),
                     "range": [min(vals), max(vals)],
                     "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


rowA = {
    "id": NEWROW,
    "title": ("Qwen3.6-35B-A3B FP8 (official Qwen export) - SGLang latest + in-checkpoint MTP head "
              "driven by --speculative-algorithm EAGLE (steps 3, topk 1, draft tokens 4), DGX Spark"),
    "slug_note": ("Second MoE x engine-draft cell on this box: closest pair of 3 boots gives " +
                  " / ".join(f"{SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream = +" +
                  " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct against the same-engine no-draft control " + CTRLROW + " - a THINNER gain "
                  "than the NVFP4 A3B cell (+31 to +53) and about one fifth of the +99 to +128 pct "
                  "the dense 27Bs gained on the same path: MoE drafts less than dense under BOTH "
                  "instruments, and less again on the official FP8 export."),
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
                               f"37.5 GB of FP8 weights (snapshot {SNAP_REV} = refs/main, single-path "
                               f"du -sbL proved {SNAP_BYTES} B on 2 Dec; the repo also caches "
                               "95a723d0... from Nov - sglang resolves HEAD, which is c653bba4...; "
                               f"multi-path du -L UNDER-COUNTS by dedupe, one path per call). The MTP "
                               f"head ships inside that snapshot - {MTP_KEYS} mtp.* keys of {TENSORS} "
                               "tensors in its safetensors index, re-opened 2 Dec - so no draft model "
                               "is downloaded. Cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in names) + " and MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in names) + " at the health lines.")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:30269/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("WHAT THIS ROW IS AND WHAT IT IS NOT: the flags are the booked control boot of row " +
         CTRLROW + " plus exactly the four --speculative-* arguments (guard M5 removes them and "
         "compares character for character). NOT a card recipe - it is our one-flag A/B of the "
         "in-checkpoint MTP head under SGLang, on our box."),
        ("FLAG FORM stated per the wl252c rule: our boots pass the model POSITIONALLY "
         "('sglang serve Qwen/Qwen3.6-35B-A3B-FP8 ...'); the control row's config uses "
         "'--model-path Qwen/Qwen3.6-35B-A3B-FP8'. Guard M5 canonicalises the positional form before "
         "comparing, so every OTHER token is identical; the form itself does not change resolution "
         "or speed - it is recorded so nobody re-derives it."),
        ("3 boots, POINT at n=2 via closest-pair settlement (M14): pair " + f"{A} + {B} " +
         "worst 3.94 pct -> POINT. Excluded boot " + OUT + " read " +
         " / ".join(f"{OUTV[k]}" for k in TORDER) + " - its pairwise worst spreads were " +
         " / ".join(f"{v}" for v in sorted(OUTPAIRS.values())) +
         " pct against the other boots, driven mostly by summ_1k (77.17 there). We do NOT average it "
         "in and we do NOT call it broken: same image digest, same command, healthy bench; it is one "
         "of the periodic fast-boot readings this box shows (wl218c family)."),
        ("Image: lmsysorg/sglang:latest (digest f832b5c39559c9...) works for THIS FP8 checkpoint - "
         "unlike the nvidia NVFP4 export where latest crashes on FusedMoE g1_scale_c (wl202) and the "
         "card-cited v0.5.15-cu130 pin is required."),
        ("MATRIX READ: engine single-stream draft gain on the official FP8 MoE export is +9.5 to "
         "+22.4 pct (span here), against +31 to +53 pct on the NVFP4 A3B export and +99 to +128 pct "
         "on four dense 27B checkpoints (wl246/wl249b/wl250/wl254 rows). Both MoE cells sit under the "
         "dense band, so the llama.cpp under-load finding (+17-27 pct MoE vs +52-76 pct dense) is "
         "CONFIRMED by a second instrument and a second MoE checkpoint. Do not average the two "
         "methods - single-stream latency vs per-stream throughput under concurrency are different "
         "quantities."),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows, not assumed (guard M7): "
         "empty visible-reply runs " + emptycode() + " (12 runs per boot, 3 boots) and reasoning_chars "
         "summed to 0 everywhere. A speculative run with empty content still reports fast tok/s "
         "(wl218c), so this check is what makes the 60+ numbers usable."),
        ("Deviation recorded by the runner: served inside the public container with --network host; "
         "the three boots differed only in --port."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + CKPT, "kind": "model",
                 "note": ("official Qwen FP8 export, snapshot " + SNAP_REV[:12] +
                          " (refs/main; size proved per-path at " + str(SNAP_BYTES) + " B on 2 Dec); "
                          "the in-checkpoint MTP head appears as " + str(MTP_KEYS) +
                          " mtp.* keys of " + str(TENSORS) + " tensors in the safetensors index.")}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "badkind":
    rowA["sources"][0]["kind"] = "engine"
if NEG == "stale":
    rowA["slug_note"] += " - a boot is pending, this ships as n=1 for now"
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
print("WL256-BOOK DONE DRY=", DRY)
