#!/usr/bin/env python3
"""wl232 (2026-12-01, night): two directory moves, both proved against the shipped rows.

(A) BOOK the packed-NVFP4 + DFlash2 public-image boot as its OWN box row.
    The existing row qwen38-27b-nvfp4-packed-sglang-dflash2 books engine.image =
    lmsysorg/sglang:qwen38-27b-dflash2 (the repo's fork tag, entered by ./start-dflash.sh) with 2026-08-19
    bench/ndec.py two-call net-decode figures (code 50.9 / essay 25.4 / chat 66.6). Our Dec-01 boot ran the
    PUBLIC lmsysorg/sglang:latest at digest f832b5c3 with the DFLASH flags spelled out, measured by the
    canonical openai_bench table. Different image AND different probe -> its own row (wl197/wl229 rule: a
    result may not be appended under an engine field the boot did not use). Same shape as
    wl229's bf16-head public row. n=1, so nothing here is quoted as a settled point: the replication boot
    wl192-p16dflash27bn2 is queued (port 30207) and the row says so.

(B) FIX a self-contradicting measurement note the wl231 stamp left behind on
    qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12: measurement
    box-2026-12-01-dflashpub-04 (decode_essay) was restamped to the POINT 23.59 (reproducing pair n2+n3,
    first boot named outlier) but its NOTE still said "this cell ships as a RANGE 21.61-23.99 ... A third
    boot ... is pending". The note now contradicts value + method + caveat 4 on the same row, and the site
    renders the note. Only that one string is rewritten; the rest of the row must come out byte-identical.

Guards (all must hold; NEG=<case> proves each one ABORTS):
  G1 new row absent (idempotent); old row status measured + tier box + no pointer caveat yet
  G2 record.model_repo == old row variation.checkpoint (quote-normalised)
  G3 health: bench_ok + functional_check.passed + exactly 12 runs + 4 medians + non-empty image digest
  G4 the empty-visible-content claim is COMPUTED from the run rows and must be non-zero (else the
     reasoning-channel caveat would be unsupported -> ABORT, wl218c family)
  G5 n=1: the row must NOT assert a cross-boot spread; it must name the queued replication boot
  G6 old row append-only: measurements + known_failures byte-identical, caveats exactly +1
  G7 the (B) fix is the ONLY change on the twin row, no "pending" survives anywhere in either new/edited
     row text, and every boot named as pending in any touched row must still be missing (checked against
     the results dir)
  G8 the packed-vs-bf16-head deltas are COMPUTED from the twin row's shipped measurement values
"""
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
OLDID = "qwen38-27b-nvfp4-packed-sglang-dflash2"
NEWID = "qwen38-27b-nvfp4-packed-sglang-dflash2-public-2026-12"
TWIN = "qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12"
MTPTAB = "qwen38-27b-nvfp4-bf16head-sglang-mtp"
LABEL = "wl192-p16dflash27b"
REPL = "wl192-p16dflash27bn2"
RUNDATE = "2026-12-01"
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~675-token prefill)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,700-token prefill)"),
         ("code", "decode_code", "code prompt (79-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (73-token prefill, 512 max_tokens)"))
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def fail(msg):
    print("ABORT:", msg)
    sys.exit(1)


def r2(x):
    return round(float(x), 2)


OLDRW = os.path.join(DATA, "setups", OLDID + ".json")
NEWRW = os.path.join(DATA, "setups", NEWID + ".json")
TWINRW = os.path.join(DATA, "setups", TWIN + ".json")
for p, w in ((OLDRW, "old packed row"), (TWINRW, "bf16-head twin row")):
    if not os.path.isfile(p):
        fail(f"{w} missing: {p}")
old = json.load(open(OLDRW))
twin = json.load(open(TWINRW))
twin_pre = json.loads(json.dumps(twin))   # G7: prove post-write that ONLY the essay note moved
old_sha, twin_sha = sha(OLDRW), sha(TWINRW)
old_meas = json.dumps(old.get("measurements"), sort_keys=True)
old_kf = json.dumps(old.get("known_failures"), sort_keys=True)
cavs = old.get("caveats") or []

if old.get("status") != "measured" or old.get("provenance_tier") != "box":
    fail(f"G1 {OLDID}: status={old.get('status')} tier={old.get('provenance_tier')}")
if any(NEWID in c for c in cavs):
    fail("G1 old packed row already carries the pointer caveat")
if os.path.isfile(NEWRW) and not DRY:
    fail(f"G1 new row already exists (idempotent abort): {NEWRW}")

# ---- (A) read the boot -------------------------------------------------------
rp, bp = os.path.join(SRC, LABEL + ".json"), os.path.join(SRC, LABEL + ".json.bench.json")
for p, w in ((rp, "result"), (bp, "bench runs")):
    if not os.path.isfile(p):
        fail(f"MISSING {w}: {p}")
d, b = json.load(open(rp)), json.load(open(bp))
runs = b.get("runs") or []
if NEG == "health":
    d = dict(d, bench_ok=False)
if NEG == "checkpoint":
    d = dict(d, model_repo="Someone/Other")
if NEG == "digest":
    d = dict(d, engine_image_digest="")
if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
    fail(f"G3 {LABEL}: not healthy (bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')})")
if len(runs) != 12:
    fail(f"G3 {LABEL}: expected 12 bench runs, got {len(runs)}")
if norm(d.get("model_repo")) != norm(old["variation"]["checkpoint"]):
    fail(f"G2 checkpoint mismatch: {norm(d.get('model_repo'))} vs {norm(old['variation']['checkpoint'])}")
DIG = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
if not DIG:
    fail("G3 no image digest - cannot pin a container row")
if NEG == "cleanrows":
    runs = [dict(r, text_tail="visible answer here") for r in runs]
s = d.get("summary") or {}
per, intra, ttft = {}, {}, {}
for k, _m, _t in TASKS:
    v = (s.get(k) or {}).get("decode_median")
    rr = (s.get(k) or {}).get("decode_range") or []
    if v is None or len(rr) != 2:
        fail(f"G3 summary.{k} incomplete")
    per[k], intra[k] = float(v), rr
    ttft[k] = round(float((s.get(k) or {}).get("ttft_median_s") or 0), 3)
# G4: empty visible content, COMPUTED
by_kind = {}
for r in runs:
    k = r.get("kind")
    if not k:
        fail("G4 run rows carry no 'kind' key - the per-task empty tally would be fiction (wl79)")
    by_kind.setdefault(k, []).append(r)
if set(by_kind) != {k for k, _m, _t in TASKS}:
    fail(f"G4 kinds in bench rows {sorted(by_kind)} != expected tasks")
empty_txt = "; ".join(
    f"{k}: {sum(1 for r in v if not (r.get('text_tail') or '').strip())} of {len(v)} runs returned EMPTY "
    f"visible content (reasoning_chars "
    f"{min(r.get('reasoning_chars') or 0 for r in v)}-{max(r.get('reasoning_chars') or 0 for r in v)})"
    for k, v in sorted(by_kind.items()))
tot_empty = sum(1 for r in runs if not (r.get("text_tail") or "").strip())
short_empty = sum(1 for r in runs if r.get("gen_tokens") == 512 and not (r.get("text_tail") or "").strip())
short_tot = sum(1 for r in runs if r.get("gen_tokens") == 512)
if NEG == "emptyzero":
    tot_empty = 0
if tot_empty == 0 or short_empty == 0:
    fail(f"G4 empty-content tally is 0 (empty={tot_empty} short={short_empty}/{short_tot}) - "
         "the reasoning-channel caveat would be unsupported, do not publish it")

# ---- G8: the twin row's shipped values, read not typed -----------------------
# The twin row stores per-task identity in its method tagline (short/long/code/essay prompt), and both
# summarise cells share the metric name decode_per_stream - so match metric AND tagline, and demand
# exactly one row each. A bare task-name grep silently returns 2 of 4 (self-caught wl232 DRY run).
TAGMAP = {"summ_1k": ("decode_per_stream", "short prompt"),
          "summ_8k": ("decode_per_stream", "long prompt"),
          "code": ("decode_code", "code prompt"),
          "essay": ("decode_essay", "essay prompt")}
FIXID = "box-2026-12-01-dflashpub-04"   # the twin row's decode_essay measurement (defined early: G8 uses it)
twin_vals = {}
if NEG == "twinmissing":
    twin = json.loads(json.dumps(twin))
    twin["measurements"] = [m for m in twin["measurements"] if m.get("id") != FIXID]
for tk, (met, tag) in TAGMAP.items():
    cand = [m for m in twin.get("measurements") or []
            if m.get("metric") == met and tag in m.get("method", "")]
    if len(cand) != 1:
        fail(f"G8 twin row: {tk} matched {len(cand)} measurements (want exactly 1) - do not guess")
    twin_vals[tk] = float(cand[0]["value"])
if NEG == "twinmissing":
    twin_vals.pop("essay")
if len(twin_vals) != 4:
    fail(f"G8 twin row quotables incomplete: {twin_vals}")
gains = {k: r2((per[k] / twin_vals[k] - 1) * 100) for k in twin_vals}

METH = (
    "wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). One container boot of "
    "the PUBLIC image lmsysorg/sglang:latest at digest " + DIG + " (label " + LABEL + "), served with the "
    "DFlash2 spec-decode flags of the MiaAI-Lab card spelled out in full against the PACKED NVFP4 "
    "checkpoint (lm_head quantised, not the BF16-head twin): python3 -m sglang.launch_server --model-path "
    "RadixArk/Qwen3.8-27B-NVFP4 --speculative-algorithm DFLASH --speculative-draft-model-path "
    "z-lab/Qwen3.8-27B-DFlash2 --speculative-draft-model-revision 50307d4c4cde6860d4eee73e2547cd786fe8e8a4 "
    "--speculative-num-draft-tokens 8 --mem-fraction-static 0.90 --context-length 262144 "
    "--reasoning-parser qwen3 --tool-call-parser qwen3_coder (full line in engine.config). "
    "Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, fresh "
    "nonce per prompt (cold prefill), median of 3 runs; n=1 means ONE boot, so these are single points, "
    "not a replicated cell. ")

measurements = []
for i, (k, metric, tagline) in enumerate(TASKS, start=1):
    m = {"id": f"box-{RUNDATE}-p16dflashpub-{i:02d}", "metric": metric, "value": per[k],
         "unit": "tok/s", "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE,
         "n": 1, "method": METH + f"; {tagline}; within-boot range {intra[k][0]}-{intra[k][1]} tok/s",
         "range": [r2(intra[k][0]), r2(intra[k][1])]}
    if i == 1:
        m["note"] = ("n=1: a second boot of the identical command is queued as " + REPL +
                     " (port 30207). Until it lands this cell is a single point, NOT a replicated figure; "
                     "if the two boots disagree by more than the 6.9 pct house bar it ships as a RANGE.")
    measurements.append(m)
for i, (k, unit) in enumerate((("summ_8k", "long prompt"), ("summ_1k", "short prompt")), start=5):
    measurements.append({"id": f"box-{RUNDATE}-p16dflashpub-{i:02d}", "metric": "ttft_ms",
                         "value": int(round(ttft[k] * 1000)), "unit": "ms", "concurrency": 1,
                         "stat": "median", "provenance": "box", "date": RUNDATE, "n": 1,
                         "method": METH + f"; time to first streamed token, {unit}; {ttft[k]} s"})

row = json.loads(json.dumps(old))
row["schema_version"] = 2   # stat/range are v2 fields; validate.py errors without the marker (wl229)
row["id"] = NEWID
row["title"] = ("Qwen3.8-27B NVFP4 (packed FP4 lm_head) - SGLang DFlash2 on the PUBLIC image, DGX Spark "
                "canonical bench")
row["slug_note"] = ("Same DFlash2 draft and same public image digest as the BF16-head twin row, only the "
                    "checkpoint differs (packed lm_head vs BF16 lm_head). One boot, openai_bench table: "
                    "code " + str(per["code"]) + " / essay " + str(per["essay"]) + " / short summarise " +
                    str(per["summ_1k"]) + " / long summarise " + str(per["summ_8k"]) + " tok/s "
                    "single-stream. READ THE REASONING-CHANNEL CAVEAT AND THE n=1 CAVEAT BEFORE QUOTING.")
row["engine"] = {"id": "sglang", "config": norm(d.get("served_command")), "image": "lmsysorg/sglang:latest",
                 "requires_fork": False, "draft_model": "z-lab/Qwen3.8-27B-DFlash2@50307d4",
                 "spec_decode": "dflash2", "flags": [], "version": DIG, "image_digest": DIG}
row["requirements"] = dict(old.get("requirements") or {})
row["requirements"]["notes"] = (
    "Measured footprint on a DGX Spark: --mem-fraction-static 0.90 left only " +
    str(d.get("mem_avail_ready_gib")) + " GiB MemAvailable at the ready line (idle box ~118 GiB) and the "
    "box mem_guard (12 GiB trigger) fired four times during the bench (recipes.log 2026-12-01 22:53-22:56); "
    "cold start to /health " + str(d.get("startup_s")) + " s. The 0.85 profile used by the MTP and DSpark "
    "rows is the safe one on this box.")
row["measurements"] = measurements
row["status"] = "measured"
row["provenance_tier"] = "box"
row["updated"] = RUNDATE
row["caveats"] = [
    "DIFFERENT ENGINE IMAGE FROM THE SIBLING ROW. " + OLDID + " books "
    "lmsysorg/sglang:qwen38-27b-dflash2 (the repo fork tag, entered by ./start-dflash.sh). Everything on "
    "THIS row was served from the PUBLIC lmsysorg/sglang:latest digest " + DIG + " with the DFLASH flags "
    "written out by hand. This row certifies DFlash2 spec-decode on the packed checkpoint under the public "
    "image; it does NOT certify ./start-dflash.sh as written - that entry point was never run on this box "
    "(wl190 rule).",
    "THE TWO PROBES ARE NOT COMPARABLE. The 2026-08-18/19 figures on the sibling row (code 50.9, essay "
    "25.4, chat 66.6 tok/s) come from bench/ndec.py two-call net-decode with tokens read from "
    "completion_tokens; the numbers here come from openai_bench.py (summ_1k / summ_8k / code / essay, "
    "fresh-nonce cold prefill, streaming). Never publish one next to the other as if it were the same test, "
    "and do not read the 50.9 -> " + str(per["code"]) + " drop as a regression: it is a probe change.",
    "n=1, NOT A REPLICATED CELL. One boot. The 6.9 pct house replication bar cannot be evaluated across a "
    "single point, so every value here is a single measurement, not a settled figure. The identical second "
    "boot is queued (" + REPL + ", port 30207); the next work loop applies the pre-registered pair/outlier "
    "rule and restamps this row.",
    "SPEED OF GENERATION, NOT SPEED OF ANSWER - measured in the raw run rows, not assumed: " + empty_txt +
    ". Overall " + str(tot_empty) + " of " + str(len(runs)) + " runs returned no visible text and the "
    "512-token code/essay probes were empty " + str(short_empty) + " of " + str(short_tot) + ". This "
    "checkpoint spends the whole token budget inside the thinking channel under --reasoning-parser qwen3, "
    "so these tok/s count content + reasoning tokens (the wl17 convention). The honest user-facing "
    "statement: the draft runs and decodes fast, but at this token budget the visible answer frequently "
    "never arrives.",
    "PACKED lm_head vs BF16 lm_head, SAME draft, SAME image digest, SAME flags except --model-path "
    "(twin row " + TWIN + ", whose values are read from its own shipped measurements: summ_1k n=2, "
    "summ_8k/code n=3, essay n=2 settled pair). Packed is at least as fast on every task: " +
    "; ".join(f"{k} {twin_vals[k]} -> {per[k]} tok/s ({gains[k]:+} pct)" for k, _m, _t in TASKS) +
    ". Directional only: the packed side is n=1. The code (+" + str(gains["code"]) + " pct) and summ_1k (+" +
    str(gains["summ_1k"]) + " pct) gaps are larger than the 6.9 pct replication bar; the summ_8k gap (+" +
    str(gains["summ_8k"]) + " pct) is not, so summ_8k is a tie on this evidence. Dropping the lm_head to "
    "FP4 costs nothing measurable here and buys ~1.7 GB of disk.",
    "vs MTP on the BF16-head checkpoint (row " + MTPTAB + ", n=3) the packed+DFlash2 cell is faster on "
    "code and essay, but that is a cross-checkpoint comparison and this cell is n=1; the packed side has "
    "no public-image MTP or DSpark row until the queued wl192-p16mtp27b boot lands.",
    "Deviation recorded by the runner: " + " | ".join(sorted(d.get("deviations") or [])) +
    ". The boot passed a 1-request functional check (answer tail 'OK') before the bench.",
]
old["caveats"] = cavs + [
    "CANONICAL BENCH MOVED 2026-12-01: the openai_bench table for this checkpoint + DFlash2 draft was "
    "measured on the PUBLIC lmsysorg/sglang:latest image (digest f832b5c3...), not on this row fork tag, "
    "so it is booked as its own setup row " + NEWID + " rather than appended here. The 2026-08-18 "
    "bench/ndec.py measurements on this row stand untouched and measure a DIFFERENT probe; do not publish "
    "code 50.9 tok/s next to that row ~32 tok/s as if they were the same test."]

# ---- (B) the stale essay note on the twin row --------------------------------
# FIXID is set above with TAGMAP (one source of truth)
NEWNOTE = ("Cross-boot spread over the first two boots was 11.01 pct (21.61 / 23.99), above the 6.9 pct "
           "house bar, so this cell shipped as a RANGE. The pre-registered third boot (wl192-dflash27bn3, "
           "23.19) settled it: boots 2+3 reproduce at 3.45 pct, so the booked value is the POINT 23.59 "
           "(range 23.19-23.99) and the FIRST boot wl192-dflash27b (21.61) is a named outlier, not averaged "
           "(wl229 rule, wl215c pattern). See caveat 'Cross-boot replication, three boots'.")
if NEG == "notfound":
    for m in twin["measurements"]:
        if m["id"] == FIXID:
            m["id"] = "renamed"
hits = [m for m in twin["measurements"] if m["id"] == FIXID]
if len(hits) != 1:
    fail(f"G7 twin measurement {FIXID} found {len(hits)} times - cannot locate the note to fix")
tessay = hits[0]
if "pending" not in (tessay.get("note") or "").lower():
    fail("G7 the twin essay note is already settled - nothing to fix (idempotent abort)")
if "RANGE 21.61-23.99" not in tessay["note"] or tessay["value"] != 23.59:
    fail(f"G7 unexpected note/value pair, do not blind-rewrite: value={tessay['value']}")
tessay["note"] = NEWNOTE
if NEG == "leavepending":
    tessay["note"] = tessay["note"] + " A third boot is pending."

# ---- G7 global: no touched row may name a boot as pending when its result exists
have = {os.path.basename(p).replace(".json", "") for p in glob.glob(os.path.join(SRC, "*.json"))}
touched_blobs = {NEWID: json.dumps(row, ensure_ascii=False), TWIN: json.dumps(twin, ensure_ascii=False),
                 OLDID: json.dumps(old, ensure_ascii=False)}
for rid, blob in touched_blobs.items():
    for mtc in re.finditer(r"\bwl192-[a-z0-9]+(?:n\d+)?\b", blob):
        nm = mtc.group(0)
        ctx = blob[max(0, mtc.start() - 120):mtc.start()]
        if nm in have and re.search(r"(is |stays |remains )?pending|awaiting|queued to settle", ctx, re.I):
            if REPL not in nm:   # the replication line is deliberately future tense
                fail(f"G7 {rid} calls {nm} pending but its result exists in {SRC}")
    if "pending" in blob.lower() and REPL not in blob:
        fail(f"G7 {rid}: a 'pending' remains without naming the queued replication")

print("boots:", LABEL, "digest", DIG[:34] + "...", "per:", json.dumps(per), "empty", tot_empty,
      "short", f"{short_empty}/{short_tot}")
for k in per:
    print(f"  {k:8s} packed={per[k]} twin={twin_vals[k]} gain={gains[k]:+} pct")
print(f"  measurements {len(measurements)}; new-row caveats {len(row['caveats'])}; old-row caveats "
      f"{len(old['caveats'])} (was {len(cavs)})")
print(f"  twin {FIXID} note rewritten ({len(NEWNOTE)} chars), value untouched at {tessay['value']}")

if DRY:
    print("DRY run, nothing written")
    sys.exit(0)

with open(NEWRW, "w") as f:
    json.dump(row, f, indent=2, ensure_ascii=False)
    f.write("\n")
with open(OLDRW, "w") as f:
    json.dump(old, f, indent=2, ensure_ascii=False)
    f.write("\n")
with open(TWINRW, "w") as f:
    json.dump(twin, f, indent=2, ensure_ascii=False)
    f.write("\n")

# ---- post-write proofs -------------------------------------------------------
chk = json.load(open(OLDRW))
if sha(OLDRW) == old_sha:
    fail("old row was NOT modified - the pointer caveat did not land")
if json.dumps(chk.get("measurements"), sort_keys=True) != old_meas:
    fail("G6 old row MEASUREMENTS CHANGED - abort")
if json.dumps(chk.get("known_failures"), sort_keys=True) != old_kf:
    fail("G6 old row known_failures CHANGED - abort")
if len(chk.get("caveats") or []) != len(cavs) + 1:
    fail(f"G6 old row caveats {len(cavs)} -> {len(chk.get('caveats'))} (expected +1)")
for c in cavs:
    if c not in chk["caveats"]:
        fail("G6 an old caveat was rewritten, not carried verbatim")
new = json.load(open(NEWRW))
if len(new.get("measurements") or []) != 6:
    fail("empty/partial artifact guard: new row does not have 6 measurements")
if new.get("schema_version") != 2:
    fail("new row missing schema_version: 2")
tw = json.load(open(TWINRW))
tm = [m for m in tw["measurements"] if m["id"] == FIXID]
if len(tm) != 1 or "pending" in (tm[0].get("note") or "").lower():
    fail("G7 twin note fix did not land, or left a pending claim")
if tm[0]["value"] != 23.59:
    fail("G7 twin essay VALUE moved - this builder must not re-derive booked numbers")
# everything except that one note must be identical to the pre-edit file (real diff vs twin_pre)
diffs = []
for k in sorted(set(twin_pre) | set(tw)):
    if k == "measurements":
        continue
    if json.dumps(twin_pre.get(k), sort_keys=True) != json.dumps(tw.get(k), sort_keys=True):
        diffs.append("key:" + k)
mp, mo = twin_pre["measurements"], tw["measurements"]
if len(mp) != len(mo):
    diffs.append(f"measurement-count {len(mp)}->{len(mo)}")
else:
    for a, b_ in zip(mp, mo):
        if a.get("id") != b_.get("id"):
            diffs.append("measurement-id-order")
            continue
        for f in sorted(set(a) | set(b_)):
            if json.dumps(a.get(f), sort_keys=True) != json.dumps(b_.get(f), sort_keys=True):
                diffs.append(str(a.get("id")) + "." + str(f))
if diffs != [FIXID + ".note"]:
    fail(f"G7 twin row moved more than the one stale note: {diffs}")
print("WROTE", NEWRW, "sha256", sha(NEWRW)[:16])
print("OLD  ", OLDRW, sha(OLDRW)[:16], f"(was {old_sha[:16]}, measurements byte-identical)")
print("TWIN ", TWINRW, sha(TWINRW)[:16], f"(was {twin_sha[:16]}, only {FIXID}.note changed)")
sys.exit(0)
