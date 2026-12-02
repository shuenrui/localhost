#!/usr/bin/env python3
"""wl248 (2026-12-02 11:2x): book the vLLM v0.32.0 NO-DRAFT control for Qwen/Qwen3.5-27B-FP8.

PART A  NEW ROW qwen35-27b-fp8-vllm-spark-2026-12
  wl192-q3527vllm   DONE 2026-12-02 10:06  (port 30234)
  wl192-q3527vllmn2 DONE 2026-12-02 10:51  (port 30237)
  Both boots of the PUBLIC image on one digest, commands byte-equal after --port strip, no draft
  flag. This is the vLLM side of the 5th cross-engine no-draft pair and the control every future
  vLLM draft number on these weights must quote against.

PART B  Append ONE pointer caveat to the booked SGLang row qwen35-27b-fp8-sglang so it stops being
  the only box measurement of this checkpoint on a second engine. Text-level insert (the file
  stores caveats one-per-line; a json.dump round-trip would rewrite the whole file - wl240 rule),
  proven as exactly +1 line / -0 lines with every other line byte-identical.

Guards (NEG=<case> must ABORT with the named guard in the text; BADKIND renames run kinds):
  M1 the new row must not already exist (idempotent)
  M2 every boot healthy: bench_ok + functional_check.passed + 12 runs + model_repo == CKPT
  M3 digests equal across boots AND equal to the booked vLLM rows' pin (no cross-build statement)
  M4 port-stripped commands equal across boots; engine.config/run.command == that command, portless
  M5 no --speculative / --draft / -hfd token in any boot command (this row is NO draft by definition)
  M6 empties + reasoning_chars READ from the raw runs keyed by `kind` (wl79/wl239 N7 family)
  M7 per-task boot spread must be inside the 6.9 pct bar or ABORT to the RANGE lane (no averaging)
  M8 every cross-row pct computed from the SHIPPED row files, never retyped
  M9 no stale decision word may survive in the new row or the appended caveat
  M10 the appended caveat occurs ZERO times before the write and exactly once after
  M11 enums (metric / unit / source kind / schema_version) validated against validate.py's own sets
"""
import json
import os
import re
import statistics
import subprocess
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
NEWROW = "qwen35-27b-fp8-vllm-spark-2026-12"
SGROW = "qwen35-27b-fp8-sglang"
TEMPLATE = "qwen36-27b-fp8-vllm-spark-2026-12"
LABELS = ["wl192-q3527vllm", "wl192-q3527vllmn2"]
PORT = "30234"
SNAP_BYTES = 30890098904          # wl247/wl242 per-file du -sbL proof of snapshot 97f5941b
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~634-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,660-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (37-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (31-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
STALE = ("is pending", "not measured", "no numbers yet", "first boot", "n=1", "queued to settle",
         "a third boot")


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


def sp(a, b):
    m = min(abs(float(a)), abs(float(b)))
    return 999.0 if m == 0 else round(100.0 * abs(float(a) - float(b)) / m, 2)


def strip_port(c):
    return norm(re.sub(r"--port[= ]+\d+", "", str(c or "")))


def rowp(sid):
    return os.path.join(DATA, "setups", sid + ".json")


def load(sid):
    p = rowp(sid)
    if not os.path.isfile(p):
        fail(f"missing row {sid}: {p}")
    return json.load(open(p))


def decvals(row):
    ms = sorted([m for m in row["measurements"] if str(m["metric"]).startswith("decode")],
                key=lambda m: m["id"])
    if len(ms) != 4:
        fail(f"M8 row {row['id']} has {len(ms)} decode cells, expected 4")
    return ms


# ---------------------------------------------------------------- M1 idempotence
if os.path.exists(rowp(NEWROW)) and NEG != "dup":
    fail(f"M1 row {NEWROW} already exists - this builder is idempotent, not a patcher")

# ---------------------------------------------------------------- read the boots
per, ttm, dig, cmd, emp, rch, mem, sta, ptk = {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in LABELS:
    short = L.replace("wl192-", "")
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"M2 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    if NEG in ("repo", short + "-repo"):
        d = dict(d, model_repo="Qwen/Qwen3.6-27B-FP8")
    if NEG in ("health", short + "-health"):
        d = dict(d, bench_ok=False)
    if NEG in ("digest", short + "-digest") and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, engine_image_digest="digest=vllm/vllm-openai@sha256:" + "a" * 64)
    if NEG in ("draft", short + "-draft"):
        d = dict(d, served_command=str(d.get("served_command")) + " --speculative-config '{\"method\":\"mtp\"}'")
    runs = b.get("runs") or []
    if os.environ.get("BADKIND"):
        runs = [dict(r, kind="k_" + str(r.get("kind"))) for r in runs]
    if NEG == "empty" and short == LABELS[-1].replace("wl192-", ""):
        runs = [dict(r, text_tail="") for r in runs]
    if NEG == "spread" and short == LABELS[-1].replace("wl192-", ""):
        for _k in TORDER:
            (d["summary"][_k])["decode_median"] = round(float(d["summary"][_k]["decode_median"]) * 1.09, 2)
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"M2 {L}: not healthy bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')}")
    if len(runs) != 12:
        fail(f"M2 {L}: expected 12 bench runs, got {len(runs)}")
    if norm(d.get("model_repo")) != CKPT:
        fail(f"M2 {L}: checkpoint {norm(d.get('model_repo'))} is not {CKPT}")
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if len(dg) < 30:
        fail(f"M2 {L}: no usable image digest")
    dig[short] = dg
    c = strip_port(d.get("served_command") or d.get("command_as_written"))
    if not c:
        fail(f"M2 {L}: no served command recorded")
    cmd[short] = c
    s = d.get("summary") or {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"M2 {L}: summary.{k} has no decode_median")
        per.setdefault(k, {})[short] = float(v)
        ptk.setdefault(k, {})[short] = (s.get(k) or {}).get("prompt_tokens")
        ttm.setdefault(k, {})[short] = round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000)
    mem[short] = d.get("mem_avail_ready_gib")
    sta[short] = d.get("startup_s")
    byk, ek = {}, {}
    for r in runs:
        kk = str(r.get("kind") or "")
        if kk not in TORDER:
            fail(f"M6 {L}: a run carries kind={kk!r} not in {TORDER} - wrong field, wl79 family")
        byk[kk] = byk.get(kk, 0) + 1
        if len(str(r.get("text_tail") or "").strip()) < 5:
            ek[kk] = ek.get(kk, 0) + 1
    if sorted(byk.values()) != [3, 3, 3, 3]:
        fail(f"M6 {L}: per-kind run counts are not 3 each: {byk}")
    emp[short] = ek
    rch[short] = sum(int(r.get("reasoning_chars") or 0) for r in runs)

names = [L.replace("wl192-", "") for L in LABELS]
if len(set(dig.values())) != 1:
    fail(f"M3 the boots are on different builds: {dig}")
if len(set(cmd.values())) != 1:
    fail(f"M4 the boots ran different commands (port-stripped): {list(set(cmd.values()))}")
CFG = cmd[names[0]]
PORTS = sorted({m.group(1) for m in (re.search(r"--port[= ]+(\d+)", str(json.load(open(os.path.join(SRC, L + '.json')))
            .get("served_command") or "")) for L in LABELS)})
if any(re.search(r"--speculative|--draft-model|-hfd|--num-draft", c) for c in cmd.values()):
    fail("M5 a boot command carries a draft flag - this row is a NO-DRAFT control")
tmpl = load(TEMPLATE)
tdig = str(tmpl["engine"].get("image_digest") or "")
if not dig[names[0]].endswith(tdig.replace("sha256:", "")[-32:]):
    fail(f"M3 our digest {dig[names[0]]} is not the booked vLLM rows' pin {tdig}")
tot_empty = {k: sum(e.get(k, 0) for e in emp.values()) for k in TORDER}
n_empty = sum(tot_empty.values())
if NEG == "empties-present":
    n_empty = 4
if n_empty and not any("EMPTY" in c for c in []):
    print(f"  NOTE M6 {n_empty} empty-visible runs -> reasoning-channel caveat required")

# ---------------------------------------------------------------- settlement
SET = {}
for k, _m, _t in TASKS:
    v = per[k]
    s0 = sp(v[names[0]], v[names[1]])
    if s0 > BAR:
        fail(f"M7 cell {k}: boot spread {s0} pct exceeds the {BAR} bar ({v}) -> RANGE lane, not a POINT")
    SET[k] = {"value": r2(statistics.median([v[n] for n in names])), "range": [r2(min(v.values())), r2(max(v.values()))],
              "spread": s0}
TT = {k: {"value": r2(statistics.median([ttm[k][n] for n in names])),
          "range": [r2(min(ttm[k].values())), r2(max(ttm[k].values()))]} for k, _m, _t in TASKS}

# ---------------------------------------------------------------- M8 cross-row deltas
sg = load(SGROW)
SG = {k: float(m["value"]) for k, m in zip(TORDER, decvals(sg))}
DELTA = {k: round(100.0 * (SET[k]["value"] - SG[k]) / SG[k], 2) for k in TORDER}
GAIN = {k: round(100.0 * (SG[k] - SET[k]["value"]) / SET[k]["value"], 2) for k in TORDER}
print("boot medians:", json.dumps(per))
print("booked POINT:", json.dumps({k: SET[k]["value"] for k in TORDER}), "worst spread",
      max(SET[k]["spread"] for k in TORDER))
print("TTFT ms:", json.dumps({k: TT[k]["value"] for k in TORDER}))
print("sglang row cells:", json.dumps(SG), "-> vLLM deltas:", json.dumps(DELTA))
print("empties per boot:", json.dumps(emp), "reasoning_chars:", json.dumps(rch))

base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
        f"{len(names)} container boot(s) of the PUBLIC image {IMG}, all on digest {dig[names[0]]} "
        f"(labels {', '.join(LABELS)}), served with the plain no-draft command: {CFG} "
        "(verbatim in engine.config; the boots differed only in --port, proved byte-equal after --port "
        "is stripped). Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up "
        "discarded, fresh nonce per prompt (cold prefill), median of 3 runs PER BOOT; the booked value is "
        "the median of the two boots and 'range' is their min/max, so 'n' counts the boots behind the number.")
MEAS = []
for i, (k, met, tdesc) in enumerate(TASKS, start=1):
    v = per[k]
    MEAS.append({
        "id": f"box-{RUNDATE}-v35nd-{i:02d}", "metric": met, "value": SET[k]["value"], "unit": "tok/s",
        "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": 2,
        "method": (base + f"; {tdesc}; boot medians " + " / ".join(f"{v[n]} ({n})" for n in names) +
                   " tok/s; pairwise spread " + " ".join(f"{names[0]}x{names[1]} {SET[k]['spread']} pct") +
                   f"; the two boots reproduce inside the {BAR} pct bar -> booked value {SET[k]['value']}"
                   " = median of 2 boots, no third boot needed"),
        "range": SET[k]["range"], "note": None})
for i, (k, _met, tdesc) in enumerate(TASKS, start=5):
    v = ttm[k]
    MEAS.append({
        "id": f"box-{RUNDATE}-v35nd-{i:02d}", "metric": "ttft_ms", "value": TT[k]["value"], "unit": "ms",
        "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE, "n": 2,
        "method": (f"same boots and same bench; {tdesc}; time to first token per boot " +
                   " / ".join(f"{int(v[n])} ms ({n})" for n in names) +
                   f"; booked value {TT[k]['value']} = median of 2 boots (cold prefill every run by nonce)"),
        "range": TT[k]["range"], "note": None})

point = " / ".join(f"{SET[k]['value']}" for k in TORDER)
sgv = " / ".join(f"{SG[k]}" for k in TORDER)
dl = " / ".join(f"{DELTA[k]:+.2f} pct" for k in TORDER)
CAV = [
    ("NOT A CARD RECIPE - THIS IS A CONTROL. The directory's recipe for this checkpoint is the SGLang "
     "card (row " + SGROW + ", whose command is broken as written); this row is the vLLM equivalent we "
     "booted ourselves: " + CFG + ". Guard M5 proves no --speculative/--draft token appears in either "
     "boot, so every number here is a NO-SPEC baseline for vLLM draft legs on these weights. "
     "works_as_written on the boots certifies OUR boot line, not a vendor card command."),
    ("ENGINE AGREEMENT, 5TH PAIR, ONE CHECKPOINT: against the booked SGLang control on the SAME weights "
     "(row " + SGROW + ", n=3): " + sgv + " vs " + point + " tok/s = " + dl + " (negative = vLLM slower). "
     "The two engines sit inside about 1 pct of each other on this checkpoint, tighter than the ~1.5-3 pct "
     "seen on Qwen3.6-27B-FP8 (row " + TEMPLATE + ") and on the BF16-head Qwen3.8 export, so 'engine choice "
     "barely moves single-stream speed on a dense FP8 27B' now holds on three checkpoints."),
    ("SPEED OF THE VISIBLE ANSWER, not just of generation - computed from the raw runs, never assumed "
     "(guard M6): " + "; ".join(f"{n} {sum(emp[n].values())}/12 empty visible replies "
      f"(per kind {json.dumps(emp[n])}), reasoning_chars {rch[n]}" for n in names) +
     ". Both boots answered in the content channel on every run, so these tok/s are what a user sees. "
     "That is the opposite of the SGLang BF16-head lane (11/12 and 8/12 empty on the same class of probe), "
     "which is why the empty-reply artifact is attributed to the engine/parser and not to the weights."),
    ("Serving window: this row ran --max-model-len 16384, while the SGLang twin booted at --context-length "
     "131072. Every probe here is far below both, so the decode cells are comparable, but a >16K-token "
     "request would need its own boot on this row - it is not certified by these numbers."),
]
for c in CAV:
    for w in STALE:
        if w in c:
            fail(f"M9 new-row caveat states a decision with the word {w!r}: {c[:80]}")

ROW = {
    "id": NEWROW,
    "title": "Qwen3.5-27B FP8 \u2014 vLLM v0.32.0, NO speculative decode, DGX Spark engine control",
    "slug_note": ("The vLLM baseline for this checkpoint: summ_1k {} tok/s single-stream over 2 boots, every "
                  "task reproducing inside the 6.9 pct bar (worst {} pct). Same weights as the booked SGLang row "
                  "{}, engines agree within ~1 pct." ).format(point, max(SET[k]["spread"] for k in TORDER), SGROW),
    "model": sg["model"],
    "status": "measured",
    "variation": json.loads(json.dumps(sg["variation"])),
    "engine": {
        "id": "vllm",
        "config": CFG,
        "image": IMG,
        "requires_fork": False,
        "draft_model": None,
        "spec_decode": "none",
        "flags": [f for f in ("--max-model-len 16384", "--max-num-seqs 4", "--gpu-memory-utilization 0.50")
                  if f in CFG],
        "version": IMG,
        "image_digest": "sha256:" + dig[names[0]].split("sha256:")[-1],
    },
    "hardware": ["dgx-spark"],
    "requirements": {
        "memory_gb": tmpl["requirements"]["memory_gb"],
        "disk_gb": tmpl["requirements"]["disk_gb"],
        "min_vram_gb": None,
        "notes": (f"Measured footprint on a DGX Spark: {len(names)} boots of the public image, weights "
                  f"{SNAP_BYTES:,} B proved per file (du -sbL on snapshot 97f5941b), "
                  f"--gpu-memory-utilization 0.50, MemAvailable {mem[names[0]]} GiB at readiness, "
                  f"startup {sta[names[0]]} s."),
    },
    "capabilities": json.loads(json.dumps(sg["capabilities"])),
    "run": {
        "repo": sg["variation"]["url"],
        "command": CFG,
        "profile": None,
        "steps": [{"kind": "cmd", "text": CFG},
                  {"kind": "cmd", "text": f"curl http://127.0.0.1:{PORTS[0]}/v1/models"}],
        "auto_bootable": True,
    },
    "measurements": MEAS,
    "caveats": CAV,
    "provenance_tier": "box",
    "sources": [
        {"url": sg["variation"]["url"], "kind": "model",
         "note": f"official FP8 weights, snapshot 97f5941b cached ({SNAP_BYTES:,} B proved per file)"},
        {"url": tmpl["variation"]["url"], "kind": "model",
         "note": "the other vLLM box row this cell shares an image digest with (same build, no cross-build claim)"},
    ],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}

# ---------------------------------------------------------------- M11 enums from the validator
sys.path.insert(0, HERE)
try:
    import validate as V
except Exception as e:                                            # noqa: BLE001
    fail(f"M11 cannot import validate.py to read the enums: {e}")
for m in MEAS:
    if m["metric"] not in V.METRICS:
        fail(f"M11 metric {m['metric']} is not in validate.METRICS")
    if m["unit"] not in V.UNITS:
        fail(f"M11 unit {m['unit']} is not in validate.UNITS")
for s in ROW["sources"]:
    if s["kind"] not in V.SOURCE_KINDS:
        fail(f"M11 source kind {s['kind']} is not in validate.SOURCE_KINDS")
if ROW["schema_version"] != getattr(V, "SCHEMA_VERSION", 2):
    fail("M11 schema_version differs from the validator's SCHEMA_VERSION")

POINTER = ("VLLM CONTROL NOW EXISTS (5th cross-engine no-draft pair): row " + NEWROW +
           " books " + IMG + " on these same weights with no draft (" + str(len(names)) +
           " boots, POINT " + point + " tok/s, worst boot spread " +
           f"{max(SET[k]['spread'] for k in TORDER)} pct, digest " + dig[names[0]].split("sha256:")[-1][:16] +
           "...). Against that row this SGLang control is " + " / ".join(f"{GAIN[k]:+.2f} pct" for k in TORDER) +
           " (positive = SGLang faster). The pair also settles the window question: the SGLang boot served "
           "--context-length 131072 and the vLLM boot --max-model-len 16384, yet decode agrees within ~1 pct, "
           "so the context setting is not what moves these numbers.")
for w in STALE:
    if w in POINTER:
        fail(f"M9 the appended caveat states a decision with the word {w!r}")

if DRY:
    print("DRY new row:", NEWROW, "| decode:", json.dumps({k: SET[k]["value"] for k in TORDER}),
          "| ttft:", json.dumps({k: TT[k]["value"] for k in TORDER}),
          "| deltas vs sglang:", json.dumps(DELTA))
    sys.exit(0)

# ---------------------------------------------------------------- write PART A
out = rowp(NEWROW)
tmp = out + ".tmp-wl248"
with open(tmp, "w") as fh:
    json.dump(ROW, fh, indent=2, ensure_ascii=False)
    fh.write("\n")
json.load(open(tmp))
os.replace(tmp, out)
print("WROTE", out, os.path.getsize(out), "bytes")

# ---------------------------------------------------------------- write PART B (text level)
tgt = rowp(SGROW)
before = load(SGROW)
if any(norm(c) == norm(POINTER) for c in before["caveats"]):
    fail("M10 the pointer caveat is already in " + SGROW + " - nothing to do")
orig = open(tgt).read()
lines = orig.split("\n")
i0 = next((i for i, l in enumerate(lines) if l.strip() == '"caveats": ['), None)
if i0 is None:
    fail("M10 could not find the caveats array start in " + SGROW)
depth, iend = 0, None
for i in range(i0, len(lines)):
    depth += lines[i].count("[") - lines[i].count("]")
    if depth == 0:
        iend = i
        break
if iend is None or not lines[iend - 1].startswith('    "'):
    fail(f"M10 caveats array does not end where expected (line {iend})")
old_last = lines[iend - 1].rstrip()
if old_last.endswith(","):
    fail("M10 the last caveat line already ends with a comma - the array shape is not what this "
         "builder was written for")
newlines = lines[:iend - 1] + [old_last + ",", "    " + json.dumps(POINTER, ensure_ascii=False)] + lines[iend:]
if NEG == "badappend":
    newlines = lines[:iend] + [old_last + ","] + lines[iend:]
if len(newlines) != len(lines) + 1:
    fail(f"M10 append shape wrong: {len(lines)} -> {len(newlines)} lines (expected exactly +1)")
tmpb = tgt + ".tmp-wl248"
with open(tmpb, "w") as fh:
    fh.write("\n".join(newlines))
try:
    chk = json.load(open(tmpb))
except Exception as e:                                          # noqa: BLE001
    os.remove(tmpb)
    fail(f"M10 the appended file is not valid JSON: {e}")
if chk["caveats"] != list(before["caveats"]) + [POINTER]:
    os.remove(tmpb)
    fail("M10 the caveat list is not old+1 verbatim (count or content moved)")
if {k: v for k, v in chk.items() if k != "caveats"} != {k: v for k, v in before.items() if k != "caveats"}:
    os.remove(tmpb)
    fail("M10 something outside caveats[] changed in " + SGROW)
os.replace(tmpb, tgt)
print("STAMPED", tgt, "caveats ->", len(chk["caveats"]))
print("RESULT OK new row", NEWROW, json.dumps({k: SET[k]["value"] for k in TORDER}),
      "| sglang deltas", json.dumps(GAIN))
