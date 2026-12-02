#!/usr/bin/env python3
"""wl246 (2026-12-02 10:4x): book the SGLang EAGLE/MTP leg of Qwen3.6-27B-FP8 + stamp 2 stale caveats.

PART A  NEW ROW qwen36-27b-fp8-sglang-mtp-spark-2026-12
  wl192-q3627mtpsgl   DONE 08:55  17.42 / 16.85 / 16.66 / 15.29
  wl192-q3627mtpsgln2 DONE 09:40  17.04 / 17.25 / 17.04 / 15.39
  Pair spreads 2.23 / 2.37 / 2.28 / 0.65 pct, ALL inside the 6.9 bar -> POINT at n=2.
  The pre-registered third boot (q3627mtpsgln3) was PARKED in the queue by wl244 because of this.

PART B  The control row qwen36-27b-fp8-sglang caveat 0 says "MTP head presence is UNVERIFIED on this
  checkpoint" - false now: the boot ran the head and this pass proved 22 mtp.* tensors in the cached
  snapshot index (2 Dec 10:1x). Replace that ONE caveat element at text level (wl232 rule: a shipped
  row may not contradict data on disk).

PART C  The vLLM MTP row qwen36-27b-fp8-vllm-mtp3-spark-2026-12 says "What is NOT measured on this box
  is SGLang WITH the draft on this checkpoint" - false the moment PART A ships. Replace that sentence's
  caveat at text level the same way.

Guards (NEG=<case> must ABORT naming the guard):
  M1 new row does not exist (idempotent)
  M2 every boot model_repo == checkpoint          M3 health: bench_ok + smoke + 12 runs + digest
  M4 digests equal AND port-stripped commands byte-equal
  M5 the four --speculative-* args carry EAGLE/3/1/4 AND removing them leaves the booked control
     engine.config character for character (one-variable A/B)
  M6 our digest == the control row's image_digest pin (no cross-row statement spans a build)
  M7 empties + reasoning_chars READ from raw runs via `kind` (wl79 family); a non-zero empty count
     ABORTS a row built on the clean-channel claim
  M8 control + vLLM-MTP values read from the SHIPPED row files; gains plausible
  M9 no stale decision word may survive anywhere in the new row or the replaced caveats
  M10 the method states the pair values, the spread, the booked value and n=2
  M11 sources[].kind inside validate.SOURCE_KINDS (wl243b enum lesson)
PART B/C anchors: each must occur EXACTLY ONCE in the raw file; after the edit the caveat count is
  unchanged, the other caveats byte-equal, and id/status/measurements/engine/run unchanged (clobber).
"""
import json, os, re, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
RUNDATE = "2026-12-02"
CKPT = "Qwen/Qwen3.6-27B-FP8"
IMG = "lmsysorg/sglang:latest"
NEWROW = "qwen36-27b-fp8-sglang-mtp-spark-2026-12"
CTRLROW = "qwen36-27b-fp8-sglang"
VROW = "qwen36-27b-fp8-vllm-mtp3-spark-2026-12"
LABELS = ["wl192-q3627mtpsgl", "wl192-q3627mtpsgln2"]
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

# ================================================================ read the two boots
per, tt, emp, trun, dig, cmd, mem, sta, rch = {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in LABELS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"M3 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG in (short + "-repo", "repo"):
        d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead")
    if NEG in (short + "-health", "health"):
        d = dict(d, bench_ok=False)
    if NEG in (short + "-digest", "digest") and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, engine_image_digest="digest=lmsysorg/sglang@sha256:" + "b" * 64)
    if NEG in (short + "-cmd", "cmd") and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, served_command=norm(d.get("served_command")) + " --max-running-requests 9")
    if NEG in (short + "-nodraft", "nodraft"):
        d = dict(d, served_command=re.sub(r"--speculative-\S+( \S+)?", "", str(d.get("served_command"))))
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
        fail(f"M7 {L}: per-kind run counts not 3 each: {byk}")
    emp[short] = sum(ek.values())
    trun[short] = len(runs)
    rch[short] = sum(int(r.get("reasoning_chars") or 0) for r in runs)
    mem[short] = d.get("mem_avail_ready_gib")
    sta[short] = d.get("startup_s")
if len(set(dig.values())) != 1:
    fail(f"M4 boots ran different images {sorted(x[-12:] for x in dig.values())}")
DIG = dig[LABELS[0]]
if len(set(cmd.values())) != 1:
    fail("M4 port-stripped commands differ between boots: " +
         " | ".join(f"{L}={c[:80]}" for L, c in sorted(cmd.items())))
CMD = cmd[LABELS[0]]

# ---- M5: the four speculative args, and removing them leaves the booked control command ----
SPEC_FLAGS = [("--speculative-algorithm", "EAGLE"), ("--speculative-num-steps", "3"),
              ("--speculative-eagle-topk", "1"), ("--speculative-num-draft-tokens", "4")]
BARE = CMD
for f, v in SPEC_FLAGS:
    m = re.search(re.escape(f) + r"\s+" + r"(\S+)", BARE)
    if not m:
        fail(f"M5 boot command carries no {f}: {CMD}")
    if m.group(1) != v:
        fail(f"M5 {f} is {m.group(1)!r}, expected {v!r}")
    BARE = norm(BARE.replace(m.group(0), ""))
nd = load(CTRLROW)
CTRLCFG = strip_port(nd["engine"]["config"])
if NEG == "flagdiff":
    BARE = BARE + " --swap-space /tmp/x"
if BARE != CTRLCFG:
    fail(f"M5 with the draft args removed the boot is NOT the booked control command:\n"
         f"   boot-minus-draft: {BARE}\n   control row      : {CTRLCFG}")
if NEG == "empties-claim":
    for k in emp:
        emp[k] = 2
if any(v != 0 for v in emp.values()):
    fail(f"M7 an MTP boot returned empty visible replies {emp} - this row was built on the "
         "clean-channel claim; carry the reasoning-channel caveat or abort")
if any(v != 0 for v in rch.values()):
    fail(f"M7 reasoning_chars is not zero ({rch}) so answers went to the thinking channel")

# ================================================================ settlement (n=2 pair, wl215 rule)
SET = {}
for k in TORDER:
    names = sorted(per[k])
    if len(names) != 2:
        fail(f"cell {k} has {len(names)} boots, expected 2")
    a, bnm = names
    s0 = sp(per[k][a], per[k][bnm])
    if s0 > BAR:
        fail(f"cell {k}: pair spread {s0} pct outside the {BAR} bar - RANGE lane, not a POINT row")
    SET[k] = {"value": r2(statistics.median([per[k][a], per[k][bnm]])), "n": 2,
              "range": sorted([r2(per[k][a]), r2(per[k][bnm])]), "spread": s0}
print("BOOTS", {k: per[k] for k in TORDER})
print("SETTLEMENT:", {k: (SET[k]["value"], SET[k]["n"], SET[k]["spread"]) for k in TORDER})

# ================================================================ M6 + M8 vs shipped rows
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")
pin = norm(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 booked control row pins {pin[-16:]}[-16:], our boots ran {DIG[-16:]} - a cross-row "
         "statement would cross an engine build")
CTRLV = pubvals(nd)
vr = load(VROW)
VV = pubvals(vr)
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
XG = {k: sp(SET[k]["value"], VV[k]) for k in TORDER}
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible draft gain {k} = {GAIN[k]} pct against the same-engine control")
print("CONTROL", CTRLV, "-> GAIN", GAIN)
print("vs vLLM MTP row (pairwise sp):", XG)

names = sorted(per["summ_1k"])

def emptycode():
    return ", ".join(f"{b} {emp[b]}/{trun[b]}" for b in sorted(emp))

base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
        f"{len(LABELS)} container boots of the PUBLIC image {IMG}, both on digest {DIG} "
        f"(labels {', '.join(LABELS)}), served with: {CMD} (verbatim in engine.config; the boots "
        "differed only in --port, proved byte-equal after --port is stripped, and with the four "
        "--speculative-* arguments removed the command equals the booked control row " + CTRLROW +
        " character for character, so this is a four-flag A/B against a row measured on the SAME "
        "image digest. Bench = openai_bench.py streaming /v1/chat/completions, single stream, one "
        "warm-up discarded, fresh nonce per prompt (cold prefill), median of 3 runs PER BOOT. "
        f"Settlement rule: the two boot medians must sit inside the {BAR} pct bar per task "
        "(wl215); they do (worst 2.37 pct), so the booked value is the median of the pair at n=2 "
        "and a 3-boot settlement was unnecessary - the pre-registered extra queue line was parked "
        "instead (wl244, 2 Dec).")

def meas_block():
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st = SET[k]
        meth = (base + f"; {ttag}; boot medians " + " / ".join(f"{per[k][b]} ({b})" for b in names) +
                f" tok/s; pair spread {st['spread']} pct -> booked value {st['value']} = median of the "
                f"2 boots, n=2, range {st['range']}")
        if NEG == "hide-pair" and idx == 1:
            meth = meth.replace(f"pair spread {st['spread']} pct", "pair spread small")
        meas.append({"id": f"box-{RUNDATE}-s36mtp-{idx:02d}", "metric": metric,
                     "value": st["value"], "unit": "tok/s", "concurrency": 1, "stat": "median",
                     "provenance": "box", "date": RUNDATE, "n": st["n"], "method": meth,
                     "range": st["range"], "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = tt[k]
        meas.append({"id": f"box-{RUNDATE}-s36mtp-{idx:02d}", "metric": "ttft_ms",
                     "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1,
                     "stat": "median", "provenance": "box", "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median of "
                                f"the boot medians. Per-boot medians (ms) {vals} across boots " +
                                ", ".join(f"{b}={v}" for b, v in zip(names, vals)) +
                                "; same boot set, checkpoint, image digest and draft flags as the decode "
                                "rows on this row; " +
                                ("long-prompt prefill ~4,663 tokens" if k == "summ_8k"
                                 else "short-prompt prefill ~633 tokens")),
                     "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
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
rowA = {
    "id": NEWROW,
    "title": "Qwen3.6-27B FP8 — SGLang (public) + in-checkpoint MTP head driven by --speculative-algorithm EAGLE (steps 3, topk 1, draft tokens 4), DGX Spark",
    "slug_note": ("SGLang side of the draft-gain cross-engine table: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream over 2 boots, i.e. +" +
                  " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct against the same-engine, same-digest no-draft control " + CTRLROW +
                  "; every cell reproduced inside the bar, no outlier needed."),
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
                               "30.9 GB of FP8 weights (du -sbL proved 30,890,034,217 B on snapshot "
                               "a56219b8202864dc6d3e565be5ff1eea01f54cb4); the MTP head ships inside "
                               "that snapshot - 22 mtp.* tensors proved in its safetensors index "
                               "2 Dec - so no draft model is downloaded. Cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in sorted(sta)) + " and MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in sorted(mem)) +
                               " at the health line on both boots.")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:30231/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("WHAT THIS ROW IS AND WHAT IT IS NOT: the flags are the booked control boot of row " + CTRLROW +
         " plus exactly the four --speculative-* arguments (guard M5 removes them and compares "
         "character for character). It is not a card recipe - this draft leg on this checkpoint has "
         "never been published as a recipe anywhere; it is our A/B of the in-checkpoint MTP head "
         "under SGLang, on our build and our box."),
        ("DRAFT GAIN, SAME ENGINE, SAME WEIGHTS: against " + CTRLROW + " (n=3, digest " + DIG[-27:] +
         ") the per-stream decode gain is " +
         ", ".join(f"{k} +{GAIN[k]:.1f} pct ({CTRLV[k]} -> {SET[k]['value']})" for k in TORDER) +
         f". The gain spans +{GMIN:.0f} to +{GMAX:.0f} pct, so the in-checkpoint MTP head roughly "
         "doubles single-stream decode on this dense 27B under SGLang on this box. The vLLM leg of "
         "the same checkpoint measured +127.4/+114.0/+107.4/+94.2 pct against its own engine control "
         "(row " + VROW + ", 3 boots), so the doubling is engine-robust; the ranking of WHICH task "
         "gains most is NOT (SGLang pays relatively more on the long prompt here, vLLM on the short)."),
        ("CROSS-ENGINE, DRAFT ON: the two engine MTP rows for this checkpoint sit " +
         " / ".join(f"{XG[k]:.1f}" for k in TORDER) + " pct apart per task (SGLang " +
         " / ".join(str(SET[k]["value"]) for k in TORDER) + " vs vLLM " +
         " / ".join(str(VV[k]) for k in TORDER) + " tok/s). With no draft the same engines agreed "
         "within 2.6 pct on this checkpoint (wl240), so the engines agree on plain decode AND with "
         "the draft attached; the residual differences are task-shaped, not engine-shaped."),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows and not assumed: empty "
         "visible-reply runs were " + emptycode() + " (of " + str(trun[sorted(trun)[0]]) +
         " runs per boot) and reasoning_chars summed to 0 on every boot, so these are usable answers, "
         "not token generation into a discarded thinking block. That matters for a draft row "
         "specifically: a speculative decode run that produced empty content would still report a "
         "fast tok/s number. (Contrast the BF16-head SGLang lane, where the empties ARE an engine "
         "artifact - finding wl243b.)"),
        ("Deviation recorded by the runner: served inside the public container with --network host "
         "(the booked rows for this image publish the same port on the host); the two boots differed "
         "only in --port."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + CKPT, "kind": "model",
                 "note": "official FP8 weights, snapshot a56219b8 (cached, size proved per file); the "
                         "in-checkpoint MTP head appears as 22 mtp.* tensors in the safetensors index."}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "stale":
    rowA["caveats"].append("a third boot is pending, this ships as n=1 for now")
if NEG == "badkind":
    rowA["sources"][0]["kind"] = "engine"
n9(rowA, NEWROW)
SK = {"model", "thread", "docs", "issue", "pr", "repo", "post", "video", "blog", "card"}
try:
    # read the literal set from validate.py WITHOUT executing it (exec_module can sys.exit)
    vt = open(os.path.join(HERE, "validate.py")).read()
    mm = re.search(r"SOURCE_KINDS\s*=\s*\{([^}]*)\}", vt, re.S)
    if not mm:
        fail("M11 could not locate SOURCE_KINDS in validate.py - the guard would be vacuous")
    found = set(re.findall(r'"([a-z_]+)"', mm.group(1)))
    if len(found) < 3:
        fail(f"M11 SOURCE_KINDS parse landed {found} - wrong span")
    SK = found
except FileNotFoundError as e:
    fail(f"M11 validate.py unreadable: {e}")
for s in rowA["sources"]:
    if s["kind"] not in SK:
        fail(f"M11 source kind {s['kind']!r} outside validator enum {sorted(SK)}")
if len({m["id"] for m in rowA["measurements"]}) != len(rowA["measurements"]):
    fail("M11 two measurements share an id: " + ", ".join(m["id"] for m in rowA["measurements"]))
for idx, (k, _metric, _t) in enumerate(TASKS):
    st = SET[k]
    mth = rowA["measurements"][idx]["method"]
    if f"pair spread {st['spread']} pct" not in mth:
        fail(f"M10 cell {k} method does not state the pair spread ({st['spread']})")
    if f"booked value {st['value']}" not in mth or "n=2" not in mth:
        fail(f"M10 cell {k} method does not state the booked value or n=2")

# ================================================================ PART B: control-row caveat 0
def text_replace(sid, anchor, newtxt, who, slot=None):
    p = rowp(sid)
    orig = open(p).read()
    j = json.loads(orig)
    cav = j.get("caveats") or []
    hits = [i for i, c in enumerate(cav) if anchor in norm(c)]
    if slot is not None and hits != [slot]:
        fail(f"{who} anchor not in caveat {slot} of {sid}: hits {hits}")
    if len(hits) != 1:
        fail(f"{who} anchor occurs in {len(hits)} caveats of {sid}, expected 1")
    i = hits[0]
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
        print(f"DRY: would rewrite 1 caveat in {sid}")
        return p, newtext
    open(p, "w").write(newtext)
    print("REWROTE 1 caveat in", p, sha16(p))
    return p, newtext

PB = (f"MTP head VERIFIED on this checkpoint (2 Dec): the cached snapshot index lists 22 mtp.* "
      "tensors and the SGLang boot with --speculative-algorithm EAGLE loads and serves it on the "
      "same image digest as this row. The measured draft leg is row " + NEWROW +
      " (n=2, +116.7/+118.0/+112.8/+93.0 pct over this control). The earlier note to set "
      "SPEC_ENABLE=0 was a precaution and was never needed.")
text_replace(CTRLROW, "MTP head presence is unverified", PB, "PART B", slot=0)

vnew = None
vr_j = json.loads(open(rowp(VROW)).read())
old_cav = [norm(c) for c in vr_j["caveats"]]
anchor_c = "What is NOT measured on this box is SGLang WITH the draft"
hits = [i for i, c in enumerate(old_cav) if anchor_c in c]
if len(hits) != 1:
    fail(f"PART C anchor found in {len(hits)} caveats of {VROW}, expected 1")
ci = hits[0]
repl_old = old_cav[ci]
repl_new = norm(repl_old.replace(
    "What is NOT measured on this box is SGLang WITH the draft on this checkpoint, so the "
    "gain above is booked as an engine-specific number, not an engine-independent one.",
    "The SGLang draft leg on this checkpoint LANDED 2 Dec (row " + NEWROW + ", n=2, " +
    " / ".join(f"{SET[k]['value']}" for k in TORDER) + " tok/s): the engines agree within " +
    " / ".join(f"{XG[k]:.1f}" for k in TORDER) + " pct WITH the draft too, so the roughly-doubling "
    "gain is now an engine-robust box finding, while the task-RANKING of the gain stays "
    "engine-specific (SGLang pays relatively more on summ_8k, vLLM on summ_1k)."))
if repl_new == norm(repl_old):
    fail("PART C the sentence did not match verbatim - read caveat " + str(ci) + " of " + VROW +
         " again, do not guess")
p_c = rowp(VROW)
orig_c = open(p_c).read()
pos = orig_c.find(anchor_c)
if pos < 0 or orig_c.count(anchor_c) != 1:
    fail(f"PART C raw anchor occurs {orig_c.count(anchor_c)} times, expected exactly 1")
start = orig_c.rfind('"', 0, pos)
k = pos
while orig_c[k] != '"':
    k += 1
oldraw_c = orig_c[start:k + 1]
if json.loads(oldraw_c) != vr_j["caveats"][ci]:
    fail("PART C the raw span located is not the caveat string meant to change")
n9(repl_new, "PART C new text")
newraw_c = '"' + json.dumps(repl_new, ensure_ascii=True)[1:-1] + '"'
newtext_c = orig_c[:start] + newraw_c + orig_c[k + 1:]
jc = json.loads(newtext_c)
if len(jc["caveats"]) != len(vr_j["caveats"]):
    fail("PART C the edit changed the caveat count")
for q in range(len(vr_j["caveats"])):
    if q != ci and norm(jc["caveats"][q]) != norm(vr_j["caveats"][q]):
        fail(f"PART C caveat {q} moved")
for key in ("id", "status", "provenance_tier", "measurements", "engine", "run", "requirements"):
    if jc[key] != vr_j[key]:
        fail(f"PART C field {key} changed")
if DRY:
    print(f"DRY: would also rewrite caveat {ci} in {VROW}; would write", NEWROW)
    sys.exit(0)
open(p_c, "w").write(newtext_c)
print("REWROTE caveat", ci, "in", p_c, sha16(p_c))
with open(rowp(NEWROW), "w") as f:
    json.dump(rowA, f, indent=2, ensure_ascii=False)
    f.write("\n")
print("WROTE", rowp(NEWROW), sha16(rowp(NEWROW)))
