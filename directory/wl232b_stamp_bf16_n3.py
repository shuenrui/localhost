#!/usr/bin/env python3
"""SR-491/wl232b: settle qwen38-27b-bf16-official with the THIRD bf16 boot (wl230b).

wl230 booked the n=2 replication as a caveat and wrote that the code cell (8.21 pct across boots 1-2)
"must be quoted as a RANGE ... until the third boot settles it". The third boot
(wl192-q3827bf1685n3, DONE 23:22) is in, so the pre-registered wl215c/wl229 rule is applied here,
COMPUTED from the three result JSONs - nothing hand-typed:

  all three pairwise spreads <= 6.9 pct  -> booked = median of THREE, range = min/max of three
  exactly ONE pair <= 6.9 pct            -> booked = median of that PAIR, the third boot is NAMED as
                                            the outlier and is NOT averaged
  no pair <= 6.9 pct                     -> keep a RANGE min/max of three (no point invented)

Measured outcome: summ_8k and essay agree across all three boots; summ_1k reproduces on boots 1+2
(boot 3 low) and code reproduces on boots 1+3 (boot 2 low). TTFT cells stay as booked (they were
never replicated) and the new caveat states their three boot values without changing them.

Guards (each aborts rc!=0):
  R1 row measured + box, and no "THIRD-BOOT SETTLE" caveat naming N3 yet (idempotent on the TEXT token,
     not the row id - wl218c family)
  R2 all three records healthy: bench_ok + functional_check.passed + 12 bench runs + 4 decode medians
  R3 image digest row == all three records (digest=/quotes stripped)
  R4 served_command identical across all three after --port strip AND == the row method-text anchor
  R5 the row's four decode values equal the N1 record medians, exactly one measurement each
     (this is what pins summ_1k vs summ_8k, which share the metric name decode_per_stream)
  R6 the booked numbers written are the rule output for the COMPUTED pair set (re-derived at write time)
  R7 append-only: known_failures byte-identical, caveats exactly +1, all old caveats verbatim, the two
     ttft measurements byte-identical, and the four decode measurements change ONLY value/range/method
Sandbox: DATA_OVERRIDE / SRC_OVERRIDE. --dry writes nothing. NEG=<case> drives the negative tests.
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
ROW_ID = "qwen38-27b-bf16-official"
N1, N2, N3 = "wl192-q3827bf1685", "wl192-q3827bf1685n2", "wl192-q3827bf1685n3"
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
METRIC = {"summ_1k": "decode_per_stream", "summ_8k": "decode_per_stream",
          "code": "decode_code", "essay": "decode_essay"}
PAIRNAMES = {("n1", "n2"): (N1, N2), ("n1", "n3"): (N1, N3), ("n2", "n3"): (N2, N3)}
DRY = "--dry" in sys.argv
NEG = os.environ.get("NEG", "")


def fail(msg):
    print("ABORT:", msg)
    sys.exit(1)


def norm(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = s.replace("digest=", "", 1)
    return s.strip("'").strip('"')


def strip_port(cmd):
    s = re.sub(r"--port[= ]+\d+", " ", str(cmd or ""))
    return re.sub(r"\s+", " ", s).strip()


def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]


def r2(x):
    return round(float(x), 2)


sp = os.path.join(DATA, "setups", ROW_ID + ".json")
if not os.path.isfile(sp):
    fail(f"row missing: {sp}")
recs, sides = {}, {}
for lb in (N1, N2, N3):
    rp = os.path.join(SRC, lb + ".json")
    bp = rp + ".bench.json"
    for p, w in ((rp, "record"), (bp, "bench sidecar")):
        if not os.path.isfile(p):
            fail(f"{w} missing for {lb}: {p}")
    recs[lb] = json.load(open(rp))
    sides[lb] = json.load(open(bp))

d = json.load(open(sp))
before_full = sha(sp)
before_meas = json.loads(json.dumps(d.get("measurements")))
before_kf = json.dumps(d.get("known_failures"), sort_keys=True)
cavs = d.get("caveats") or []

if d.get("status") != "measured" or d.get("provenance_tier") != "box":
    fail(f"R1 {ROW_ID}: status={d.get('status')} tier={d.get('provenance_tier')}")
if any("THIRD-BOOT SETTLE" in c and N3 in c for c in cavs):
    fail(f"R1 already stamped: a THIRD-BOOT SETTLE caveat naming {N3} exists")

# ---- R2/R3/R4 -----------------------------------------------------------------
for lb in (N1, N2, N3):
    r = recs[lb]
    if NEG == "unhealthy" and lb == N3:
        r = dict(r, bench_ok=False)
        recs[lb] = r
    if not r.get("bench_ok") or not (r.get("functional_check") or {}).get("passed"):
        fail(f"R2 {lb}: not healthy (bench_ok={r.get('bench_ok')} smoke={(r.get('functional_check') or {}).get('passed')})")
    if len(sides[lb].get("runs") or []) != 12:
        fail(f"R2 {lb}: bench sidecar has {len(sides[lb].get('runs') or [])} runs, expected 12")
    if NEG == "digest" and lb == N3:
        r["engine_image_digest"] = "digest=lmsysorg/sglang@sha256:deadbeef"
dg_row = norm((d.get("engine") or {}).get("image_digest"))
dgs = {lb: norm(recs[lb].get("engine_image_digest")) for lb in (N1, N2, N3)}
if not dg_row or any(v != dg_row for v in dgs.values()):
    fail(f"R3 image differs row={dg_row[:22]} recs=" + " ".join(v[:22] for v in dgs.values()))
cmds = {lb: strip_port(recs[lb].get("served_command")) for lb in (N1, N2, N3)}
if NEG == "command" and N3 in cmds:
    cmds[N3] = cmds[N3] + " --extra-knob 1"
if len(set(cmds.values())) != 1:
    fail("R4 the three boots are not one command (after --port strip): "
         + " | ".join(sorted({c[:90] for c in cmds.values()})))
anch = re.compile(r"Served: (.+?)\. Engine readiness", re.S)
found = {strip_port(m.group(1)) for m in (anch.search(x.get("method") or "") for x in d["measurements"]) if m}
if len(found) != 1:
    fail(f"R4 method-text Served: anchor matched {len(found)} distinct commands, need exactly 1")
if found.pop() != cmds[N1]:
    fail("R4 row method-text command != the boots' served_command (after port strip)")

# ---- per-task boot values + empty-content proof ------------------------------
val, rng, ttft, empt = {}, {}, {}, {}
for lb in (N1, N2, N3):
    s = recs[lb].get("summary") or {}
    val[lb] = {}
    for t in TASKS:
        v = (s.get(t) or {}).get("decode_median")
        rr = (s.get(t) or {}).get("decode_range") or []
        if v is None or len(rr) != 2:
            fail(f"R2 {lb}: summary.{t} incomplete")
        val[lb][t] = float(v)
        rng[lb] = rng.get(lb, {})
        rng[lb][t] = (float(rr[0]), float(rr[1]))
        ttft.setdefault(t, {})[lb] = round(float((s.get(t) or {}).get("ttft_median_s") or 0), 3)
    runs = sides[lb].get("runs") or []
    empt[lb] = (sum(1 for r in runs if not (r.get("text_tail") or "").strip()), len(runs))

# ---- R5: pin the row measurements to the N1 medians --------------------------
rows = {}
for t in TASKS:
    cand = [m for m in d["measurements"]
            if m.get("provenance") == "box" and m.get("metric") == METRIC[t]
            and abs(float(m["value"]) - val[N1][t]) < 1e-9]
    if NEG == "doublepin" and t == "summ_8k":
        cand = cand + cand
    if len(cand) != 1:
        fail(f"R5 {t}: value {val[N1][t]} matched {len(cand)} box measurements, need exactly 1")
    rows[t] = cand[0]
for m in d["measurements"]:
    if m not in rows.values() and m.get("metric", "").startswith("decode"):
        fail(f"R5 an unclaimed decode measurement is on this row: {m['id']}={m['value']}")

# ---- the pre-registered rule --------------------------------------------------
book, decisions = {}, {}
for t in TASKS:
    pairs = {}
    for (a, b_), labs in PAIRNAMES.items():
        x, y = val[labs[0]][t], val[labs[1]][t]
        pairs[(a, b_)] = round(abs(x - y) / min(x, y) * 100, 2)
    inside = [k for k, v in pairs.items() if v <= BAR]
    spread_txt = "; ".join(f"{k[0]}{k[1][1]} {v:.2f} pct" for k, v in pairs.items())
    if len(inside) == 3:
        vals = [val[lb][t] for lb in (N1, N2, N3)]
        book[t] = {"value": r2(statistics.median(vals)), "lo": r2(min(vals)), "hi": r2(max(vals)),
                   "kind": "n3-median", "outlier": None, "pair": None, "pairs": pairs,
                   "spread_txt": spread_txt, "boots": [lb for lb in (N1, N2, N3)]}
    elif len(inside) == 1:
        k = inside[0]
        labs = PAIRNAMES[k]
        vals = [val[lb][t] for lb in labs]
        out = [lb for lb in (N1, N2, N3) if lb not in labs][0]
        book[t] = {"value": r2(statistics.median(vals)), "lo": r2(min(vals)), "hi": r2(max(vals)),
                   "kind": "pair-point", "outlier": out, "pair": k, "pairs": pairs,
                   "spread_txt": spread_txt, "boots": list(labs)}
    else:
        vals = [val[lb][t] for lb in (N1, N2, N3)]
        book[t] = {"value": None, "lo": r2(min(vals)), "hi": r2(max(vals)), "kind": "range",
                   "outlier": None, "pair": None, "pairs": pairs, "spread_txt": spread_txt,
                   "boots": [lb for lb in (N1, N2, N3)]}
    if NEG == "forcerange" and t == "code":
        book[t] = dict(book[t], kind="range", value=None)
if NEG == "allrange":
    for t in TASKS:
        book[t] = dict(book[t], kind="range", value=None)
    book["summ_1k"] = dict(book["summ_1k"], value=None, lo=9.85, hi=9.86, kind="range")

for t in TASKS:
    b_ = book[t]
    if b_["kind"] == "range":
        if b_["value"] is not None:
            fail(f"R6 {t}: a RANGE decision carries a point value")
    else:
        exp = r2(statistics.median([val[lb][t] for lb in b_["boots"]]))
        if abs(b_["value"] - exp) > 1e-9:
            fail(f"R6 {t}: booked {b_['value']} != re-derived {exp} from boots {b_['boots']}")
        if b_["kind"] == "pair-point" and not b_["outlier"]:
            fail(f"R6 {t}: pair point without a named outlier")

# ---- write the method text + new values --------------------------------------
for t in TASKS:
    b_ = book[t]
    boot_txt = ", ".join(f"{val[lb][t]} ({lb})" for lb in (N1, N2, N3))
    inwb = " / ".join(f"{rng[lb][t][0]}-{rng[lb][t][1]}" for lb in (N1, N2, N3))
    if b_["kind"] == "n3-median":
        dec = (f"all three pairwise spreads are inside the {BAR} pct house bar ({b_['spread_txt']}) "
               f"-> booked value = median of THREE = {b_['value']} tok/s, range = min/max of three")
    elif b_["kind"] == "pair-point":
        pk = b_["pair"]
        dec = (f"EXACTLY ONE pair reproduces (boots {pk[0]} + {pk[1]}, spread {b_['pairs'][pk]:.2f} pct) "
               f"-> booked value = pair median {b_['value']} tok/s; OUTLIER BOOT {b_['outlier']} "
               f"({val[b_['outlier']][t]} tok/s) named and NOT averaged (wl229 rule, wl215c pattern)")
    else:
        dec = (f"no pair is inside the {BAR} pct bar ({b_['spread_txt']}), so this cell stays a RANGE "
               f"{b_['lo']}-{b_['hi']} tok/s and no point is invented")
    rows[t]["method"] = (rows[t]["method"].rstrip().rstrip(".") +
                         f". THREE BOOT REPLICATION (wl232b): boot medians [{boot_txt}] tok/s; "
                         f"within-boot ranges {inwb}; {dec}.")
    if b_["kind"] == "range":
        rows[t]["note"] = (f"cross-boot: no pair inside the {BAR} pct bar ({b_['spread_txt']}); quoted as "
                           f"RANGE {b_['lo']}-{b_['hi']} tok/s, not a point.")
    else:
        rows[t]["value"] = b_["value"]
        rows[t]["range"] = [b_["lo"], b_["hi"]]
        if b_["kind"] == "pair-point":
            pk = book[t]["pair"]
            rows[t]["note"] = (f"settled by the third boot {b_['outlier']}: quoted pair is "
                               f"{b_['value']} tok/s from boots {pk[0]} + {pk[1]} "
                               f"(spread {book[t]['pairs'][pk]:.2f} pct); "
                               f"{b_['outlier']} ({val[b_['outlier']][t]} tok/s) is a named outlier, not averaged. "
                               f"Supersedes the wl230 'quote code as a RANGE until the third boot' instruction.")
        else:
            rows[t]["note"] = (f"n=3 boots, all pairwise spreads inside the {BAR} pct bar; value = median of "
                               f"three, range = min/max of the three boot medians.")

ttft_txt = "; ".join(f"{t} " + "/".join(f"{ttft[t][lb]*1000:.0f}" for lb in (N1, N2, N3)) + " ms"
                     for t in ("summ_1k", "summ_8k"))
empty_txt = "; ".join(f"{lb}: {empt[lb][0]} of {empt[lb][1]}" for lb in (N1, N2, N3))
summary_line = "; ".join(f"{t} " + "/".join(f"{val[lb][t]}" for lb in (N1, N2, N3)) +
                         f" -> " + (f"{book[t]['value']} ({book[t]['kind']})" if book[t]["value"]
                                    else f"RANGE {book[t]['lo']}-{book[t]['hi']} (range)")
                         for t in TASKS)
cav = ("THIRD-BOOT SETTLE " + N3 + " (DONE 2026-12-01 23:22, spark:~/lab/queue/results/" + N3 +
       ".json): " + ROW_ID + " now has three independent boots of the same public-image digest " +
       dg_row[:19] + "... on the same substituted serve command (only --port differed), so the wl230 "
       "instruction to quote code as a RANGE until a third boot lands is discharged. Boot medians "
       "(tok/s, n1/n2/n3): " + summary_line + ". Rule applied as pre-registered on the wl215c/wl229 "
       "pattern: all pairs inside the 6.9 pct bar -> median of three; exactly one pair inside -> that "
       "pair becomes the point and the third boot is named as an outlier, never averaged; no pair inside "
       "-> RANGE min/max of three. Moved cells: code 9.62 -> " + str(book["code"]["value"]) +
       " (boots 1+3 reproduce at " + str(book["code"]["pairs"][("n1", "n3")]) + " pct, boot 2 is the named "
       "outlier) and essay 8.17 -> " + str(book["essay"]["value"]) + " (median of three, all pairs inside). "
       "Unmoved: summ_1k stays " + str(book["summ_1k"]["value"]) + " (boots 1+2 at " +
       str(book["summ_1k"]["pairs"][("n1", "n2")]) + " pct; boot 3 " + str(val[N3]["summ_1k"]) + " is the named "
       "outlier) and summ_8k stays " + str(book["summ_8k"]["value"]) + " (already the median of three). "
       "TTFT cells were never replicated and stay as booked; for the record the three boot TTFT medians are " +
       ttft_txt + ". Reasoning-channel artifact holds across all three boots (" + empty_txt + " runs with "
       "EMPTY visible text_tail), so these are throughput figures only - no quality read is possible from "
       "visible text (wl218c). All three boots are the wl215b deviation boot at mem-fraction-static 0.85: the "
       "card's QUANT=bf16 ./start.sh starves this box as written, so no boot certifies the card command (wl190).")
if NEG == "leaveduplicate":
    cav = cav + " A third boot is pending."
if "pending" in cav.lower():
    fail("R7 the settle caveat must not claim anything is pending once the boot has landed")

print("boot medians:")
for t in TASKS:
    print(f"  {t:8s} " + "/".join(f"{val[lb][t]}" for lb in (N1, N2, N3)) +
          f"  pairs {book[t]['spread_txt']}  -> {book[t]['kind']} "
          f"{book[t]['value'] if book[t]['value'] else 'RANGE ' + str(book[t]['lo']) + '-' + str(book[t]['hi'])}"
          f"  outlier={book[t]['outlier']}")
print("empty visible runs:", empty_txt)
print("old values:", {t: before_meas[[i for i, m in enumerate(before_meas) if m['id'] == rows[t]['id']][0]]['value'] for t in TASKS})

if DRY:
    print("DRY run, nothing written")
    sys.exit(0)

d["caveats"] = cavs + [cav]
json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
open(sp, "a").write("\n")

# ---- R7 post-write proofs -----------------------------------------------------
a = json.load(open(sp))
if json.dumps(a.get("known_failures"), sort_keys=True) != before_kf:
    fail("R7 known_failures changed")
if len(a["caveats"]) != len(cavs) + 1:
    fail(f"R7 caveats {len(cavs)} -> {len(a['caveats'])}, expected +1")
for c in cavs:
    if c not in a["caveats"]:
        fail("R7 an existing caveat was rewritten, not carried verbatim")
after = a["measurements"]
if len(after) != len(before_meas):
    fail("R7 measurement count changed")
changed = {}
for old_m, new_m in zip(before_meas, after):
    if old_m["id"] != new_m["id"]:
        fail("R7 measurement order changed")
    for f in sorted(set(old_m) | set(new_m)):
        if json.dumps(old_m.get(f), sort_keys=True) != json.dumps(new_m.get(f), sort_keys=True):
            changed.setdefault(old_m["id"], set()).add(f)
allowed = {rows[t]["id"] for t in TASKS}
if set(changed) - allowed:
    fail(f"R7 untouchable measurements changed: {sorted(set(changed) - allowed)}")
for mid, fs in changed.items():
    if not fs <= {"value", "range", "method", "note"}:
        fail(f"R7 {mid} changed outside value/range/method/note: {sorted(fs)}")
ttft_ids = [m["id"] for m in after if m.get("metric") == "ttft_ms"]
if any(i in changed for i in ttft_ids):
    fail("R7 a TTFT measurement moved - this builder must leave them as booked")
for t in TASKS:
    m = [x for x in after if x["id"] == rows[t]["id"]][0]
    if book[t]["kind"] != "range":
        if abs(float(m["value"]) - book[t]["value"]) > 1e-9:
            fail(f"R6 {t} written value does not match the rule output")
        if m.get("range") != [book[t]["lo"], book[t]["hi"]]:
            fail(f"R6 {t} written range does not match the rule output")
print(f"STAMPED {ROW_ID}: {len(changed)} measurements moved + 1 caveat")
for mid in sorted(changed, key=lambda x: [m['id'] for m in after].index(x)):
    print("   ", mid, sorted(changed[mid]))
print(f"sha before {before_full[:16]} after {sha(sp)[:16]}")
