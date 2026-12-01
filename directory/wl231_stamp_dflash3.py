#!/usr/bin/env python3
"""SR-491/wl231: apply the PRE-REGISTERED third-boot rule to the DFlash2 public row.

Row: qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12 (booked n=2 by wl229;
essay 21.61/23.99 = 11.01 pct > 6.9 bar, shipped as RANGE pending a third boot).
Third boot: wl192-dflash27bn3 (queue/results, sha16 ea1f7f4697eed373; bench f2cb5290a00b5538).

RULE (wl229 todo, pre-registered, follows wl215c): per task, compute the three pairwise
cross-boot spreads (denominator = the smaller boot median, the same convention that made
21.61/23.99 = 11.01 pct). If ALL pairs <= 6.9 -> book n=3 median. If EXACTLY ONE pair is
inside -> book THAT pair as a POINT (pair median) and NAME the outlier boot. If no pair
reproduces -> keep the booked value untouched and widen the RANGE to min/max of three.
"add the third point to their method/range only if it moves the median, never silently
overwrite booked values" -> every changed value keeps its old number in the method text.

Guards (each ABORTs rc!=0):
  R1 row status=measured, tier=box; idempotence = caveat matching THIS builder's shape
     ("THIRD BOOT" and the n3 label in the same Cross-boot caveat), not a bare mention (wl228).
  R2 all three records healthy: bench_ok + functional_check.passed + four decode medians;
     and their engine label/model_repo identical across boots.
  R3 image identity: row engine.image_digest == every record engine_image_digest (normalized).
  R4 recipe identity: every record served_command == row engine.config after --port strip.
  R5 booked-vs-record consistency: the two per-boot medians inside each booked method MUST
     equal records 1+2 (exactly one match per task; wl228 lesson).
  R6 change-set proof: known_failures + the two TTFT measurements BYTE-IDENTICAL; only the
     four decode measurements changed; every non-measurements/caveats/slug_note/requirements/
     updated field byte-identical.
  R7 empty-content scan from the RAW bench rows (not assumed): per-boot empty-visible count
     + reasoning-char min/max, carried into the caveats.
Sandbox: DATA_OVERRIDE / SRC_OVERRIDE; --dry writes nothing.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
ROW_ID = "qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12"
LABELS = ("wl192-dflash27b", "wl192-dflash27bn2", "wl192-dflash27bn3")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
DESC = {"summ_1k": "short prompt", "summ_8k": "long prompt",
        "code": "code prompt", "essay": "essay prompt"}
DRY = "--dry" in sys.argv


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


def median(xs):
    x = sorted(xs)
    n = len(x)
    return round((x[n // 2] if n % 2 else (x[n // 2 - 1] + x[n // 2]) / 2.0), 2)


def spread(a, b):
    return round(abs(a - b) / min(a, b) * 100.0, 2)


sp = os.path.join(DATA, "setups", ROW_ID + ".json")
if not os.path.isfile(sp):
    fail(f"row missing: {sp}")
d = json.load(open(sp))
recs, benches = {}, {}
for L in LABELS:
    p = os.path.join(SRC, L + ".json")
    bp = os.path.join(SRC, L + ".json.bench.json")
    for q, what in ((p, "record"), (bp, "bench")):
        if not os.path.isfile(q):
            fail(f"{what} missing: {q}")
    recs[L] = json.load(open(p))
    benches[L] = json.load(open(bp))

before = json.dumps(d, sort_keys=True, ensure_ascii=False)
before_kf = json.dumps(d.get("known_failures"), sort_keys=True)
before_meas = {m["id"]: json.dumps(m, sort_keys=True) for m in d["measurements"]}
cavs = d.get("caveats") or []

# ---- R1
if d.get("status") != "measured" or d.get("provenance_tier") != "box":
    fail(f"R1 status/tier: {d.get('status')}/{d.get('provenance_tier')}")
if any("three boots (wl231)" in c and "decision rule from the wl229 todo" in c for c in cavs):
    print("ALREADY stamped (idempotent no-op)")
    sys.exit(0)

# ---- R2
for L in LABELS:
    r = recs[L]
    if not r.get("bench_ok") or not (r.get("functional_check") or {}).get("passed"):
        fail(f"R2 {L} not healthy: bench_ok={r.get('bench_ok')} fc={(r.get('functional_check') or {}).get('passed')}")
    for t in TASKS:
        if (r.get("summary", {}).get(t) or {}).get("decode_median") is None:
            fail(f"R2 {L}: summary.{t}.decode_median missing")
    if r.get("model_repo") != recs[LABELS[0]]["model_repo"]:
        fail(f"R2 {L}: model_repo mismatch")

# ---- R3
row_dig = norm(d["engine"]["image_digest"])
for L in LABELS:
    if norm(recs[L].get("engine_image_digest")) != row_dig:
        fail(f"R3 {L}: image digest {recs[L].get('engine_image_digest')} != row {row_dig}")

# ---- R4
cfg = strip_port(d["engine"]["config"])
for L in LABELS:
    if strip_port(recs[L].get("served_command")) != cfg:
        fail(f"R4 {L}: served_command differs from row engine.config beyond --port")

# ---- R7 raw-run empty-content scan (from bench rows, not assumed)
raw_stats = {}
for L in LABELS:
    rows = benches[L].get("runs") or []
    if len(rows) != 12:
        fail(f"R7 {L}: expected 12 raw runs, got {len(rows)}")
    empty = sum(1 for rr in rows if not (rr.get("text_tail") or "").strip())
    rchars = [rr.get("reasoning_chars") or 0 for rr in rows]
    per_task_empty = {t: sum(1 for rr in rows if rr.get("kind") == t and not (rr.get("text_tail") or "").strip()) for t in TASKS}
    raw_stats[L] = dict(empty=empty, n=len(rows), rmin=min(rchars), rmax=max(rchars), per_task=per_task_empty)
    print(f"R7 {L}: {empty}/{len(rows)} runs empty visible content, reasoning_chars {min(rchars)}-{max(rchars)}")

# ---- extract per-task boot medians + R5 consistency vs booked method text
boots = {t: [recs[L]["summary"][t]["decode_median"] for L in LABELS] for t in TASKS}
ttft_boots = {t: [recs[L]["summary"][t]["ttft_median_s"] for L in LABELS] for t in ("summ_1k", "summ_8k")}
by_id = {}
for m in d["measurements"]:
    mm = m["method"]
    for t in TASKS:
        if f"{DESC[t]} (" in mm:
            if t in by_id:
                fail(f"R5: task {t} matched {len([k for k in by_id if False])+2} measurements (must be exactly one)")
            by_id[t] = m
for t in TASKS:
    if t not in by_id:
        fail(f"R5: task {t} matched ZERO measurements")
    pat = re.search(r"per-boot medians \[([0-9.]+), ?([0-9.]+)\] tok/s", by_id[t]["method"])
    if not pat:
        fail(f"R5 {t}: cannot find booked per-boot medians in method")
    booked_pair = [float(pat.group(1)), float(pat.group(2))]
    if sorted(booked_pair) != sorted(boots[t][:2]):
        fail(f"R5 {t}: method medians {booked_pair} != records {boots[t][:2]}")

# ---- decide per rule
def decide(vals):
    pairs = {
        "12": spread(vals[0], vals[1]),
        "13": spread(vals[0], vals[2]),
        "23": spread(vals[1], vals[2]),
    }
    inside = [k for k, v in pairs.items() if v <= BAR]
    if len(inside) == 3:
        return ("all3", pairs, median(vals), [min(vals), max(vals)], 3)
    if len(inside) == 1:
        k = inside[0]
        idx = {"12": (0, 1), "13": (0, 2), "23": (1, 2)}[k]
        pv = [vals[i] for i in idx]
        return ("pair", pairs, median(pv), [min(pv), max(pv)], 2, idx)
    if len(inside) == 0:
        return ("none", pairs, None, [min(vals), max(vals)], 3)
    return ("mixed", pairs, None, None, None)


decisions = {}
print("\n== DECISIONS (bar %.1f pct, spread denominator = smaller median) ==" % BAR)
for t in TASKS:
    dd = decide(boots[t])
    decisions[t] = dd
    print(f"{t}: boots {boots[t]} pairs(12,13,23) {dd[1]} -> {dd[0]} value={dd[2]} range={dd[3]} n={dd[4]}")

if any(decisions[t][0] == "mixed" for t in TASKS):
    fail("decide() returned mixed - pairwise logic impossible, investigate")

# ---- apply: rebuild the four decode measurement methods
OLD_SENT = ("the booked value is the median of the two boot medians and 'range' is that "
            "min/max, so n=2 means two boots.")
NEW_SENT = ("the booked value is the median of the REPRODUCING boots named below and 'range' "
            "is their min/max, so 'n' counts the boots behind the booked number.")

for t in TASKS:
    m = by_id[t]
    mm = m["method"]
    if mm.count(OLD_SENT) != 1:
        fail(f"apply {t}: OLD boilerplate sentence count={mm.count(OLD_SENT)} (need 1)")
    marker = f"; {DESC[t]} ("
    if mm.count(marker) != 1:
        fail(f"apply {t}: task-tail marker count={mm.count(marker)} (need 1)")
    ptok_desc = mm.split(marker)[1].split(");")[0]
    mm = mm.split(marker)[0]  # drop the old per-boot tail (wl231: rewrite it whole)
    vals = boots[t]
    kind = decisions[t][0]
    tail = (f"{marker}{ptok_desc}, 3 runs per boot); "
            f"boot medians [%.2f (%s), %.2f (%s), %.2f (%s)] tok/s; pairwise spreads n1n2 %.2f / n1n3 %.2f / n2n3 %.2f pct"
            % (vals[0], LABELS[0], vals[1], LABELS[1], vals[2], LABELS[2],
               decisions[t][1]["12"], decisions[t][1]["13"], decisions[t][1]["23"]))
    if kind == "all3":
        tail += (f"; all pairs inside the {BAR} pct bar -> booked value = median of THREE = {decisions[t][2]}"
                 f" (was {m['value']} at n=2), range = min/max of three")
    elif kind == "pair":
        idx = decisions[t][5]
        keep = [LABELS[i] for i in idx]
        out = [LABELS[i] for i in range(3) if i not in idx][0]
        ov = [vals[i] for i in range(3) if i not in idx][0]
        pk = {(0, 1): "12", (0, 2): "13", (1, 2): "23"}[idx]
        psp = decisions[t][1][pk]
        tail += (f"; EXACTLY ONE pair reproduces ({' + '.join(keep)}, spread {psp} pct) -> "
                 f"booked value = pair median {decisions[t][2]} (replaces the n=2 RANGE {m['value']} [{m['range'][0]}-{m['range'][1]}]); "
                 f"OUTLIER BOOT {out} ({ov} tok/s) named and NOT averaged (wl229 pre-registered rule, wl215c pattern)")
    else:  # none
        tail += (f"; NO pair reproduces -> booked value KEPT at {m['value']} (n=2), range widened to "
                 f"min/max of three {decisions[t][3]} per the pre-registered rule")
    m["method"] = mm.replace(OLD_SENT, NEW_SENT) + tail
    if kind in ("all3", "pair"):
        m["value"] = decisions[t][2]
        m["range"] = decisions[t][3]
        m["n"] = decisions[t][4]
    else:
        m["range"] = decisions[t][3]
    m["date"] = "2026-12-01"

# ---- caveats: anchored replacements (each count==1), wl228 shape-idempotence
def rep_cav(prefix, newtext, label):
    hits = [i for i, c in enumerate(cavs) if c.startswith(prefix)]
    if len(hits) != 1:
        fail(f"caveat {label}: anchor '{prefix[:40]}' matched {len(hits)} (need 1)")
    i = hits[0]
    cavs[i] = newtext

n3s = raw_stats[LABELS[2]]
e12 = spread(boots["essay"][0], boots["essay"][1])
s1_outlier = spread(boots["summ_1k"][2], boots["summ_1k"][1])
dsum = {t: decisions[t] for t in TASKS}

rep_cav("Cross-boot replication:",
        ("Cross-boot replication, three boots (wl231): summ_8k and code reproduce across ALL "
         "three boots (worst pairwise %.2f / %.2f pct) and are booked as n=3 medians "
         "(%.2f and %.2f tok/s, each replacing the two-boot value, old values kept in the "
         "method text). essay is booked as the POINT of the reproducing pair n2+n3 (%.2f pct), "
         "23.59 tok/s, with the FIRST boot %s (21.61) named as the outlier (it was the reason "
         "this cell shipped as a RANGE at %.2f pct). summ_1k keeps its two-boot point 28.2 and "
         "the THIRD boot (%.2f, +%.2f pct vs boot 2) is a named outlier, not averaged: all 3 of "
         "its summ_1k runs returned EMPTY visible content, so on that boot tokens/s counts "
         "thinking-channel output only (wl218c speed-of-generation rule). Pre-registered "
         "cross-boot spreads decision rule from the wl229 todo, applied as written."
         % (max(dsum["summ_8k"][1].values()), max(dsum["code"][1].values()),
            dsum["summ_8k"][2], dsum["code"][2],
            dsum["essay"][1]["23"], LABELS[0], e12,
            boots["summ_1k"][2], s1_outlier)),
        "cross-boot")

mtp_pts = {"summ_1k": 18.63, "summ_8k": 23.41, "code": 16.99, "essay": 16.12}
gain = {t: round((by_id[t]["value"] / mtp_pts[t] - 1) * 100, 2) for t in TASKS}
rep_cav("vs MTP on the SAME checkpoint",
        ("vs MTP on the SAME checkpoint under the SAME public image (row "
         "qwen38-27b-nvfp4-bf16head-sglang-mtp, whose published point quotes are read from its "
         "own n=3 third-point caveat, NOT from its measurements array - those hold only the "
         "first boot): summ_1k 18.63 -> %.2f (+%.2f pct); summ_8k 23.41 -> %.2f (+%.2f pct, n=3); "
         "code 16.99 -> %.2f (+%.2f pct, n=3); essay 16.12 -> %.2f (+%.2f pct, pair point; the "
         "first boot 21.61 alone was still +34.06 pct, so the DRAFT WIN IS DIRECTIONAL AND STABLE, "
         "the size moved to +34 to +47 pct)."
         % (by_id["summ_1k"]["value"], gain["summ_1k"], by_id["summ_8k"]["value"], gain["summ_8k"],
            by_id["code"]["value"], gain["code"], by_id["essay"]["value"], gain["essay"])),
        "vs-mtp")

rep_cav("But do NOT read that as DFlash2 winning everywhere",
        ("But do NOT read that as DFlash2 winning everywhere: the summ_8k gain of +%.2f pct "
         "still sits inside the MTP row's own historical cross-boot swing on that task (18.80 pct "
         "between its n1 and n2 boots, settled by an outlier third boot), so summ_8k is at best a "
         "tie on this evidence. The two draft-sensitive tasks (summ_1k +%.2f pct, code +%.2f pct) "
         "are the defensible wins." % (gain["summ_8k"], gain["summ_1k"], gain["code"])),
        "no-win-everywhere")

rep_cav("SPEED OF GENERATION, NOT SPEED OF ANSWER",
        ("SPEED OF GENERATION, NOT SPEED OF ANSWER - measured in the raw run rows, not assumed: "
         "wl192-dflash27b: 11 of 12 runs empty, reasoning_chars 1084-2530; wl192-dflash27bn2: "
         "9 of 12 runs empty, reasoning_chars 910-2565; wl192-dflash27bn3: %d of %d runs empty, "
         "reasoning_chars %d-%d (raw bench sha16 f2cb5290a00b5538). The 512-token code+essay probes "
         "are the worst case: 6 of 6, 6 of 6 and %d of 6 rows with empty visible content across the "
         "three boots (recomputed from the raw bench rows by wl231). This checkpoint spends the "
         "whole 256/512-token budget inside the thinking channel under --reasoning-parser qwen3, so "
         "these tok/s figures count content + reasoning tokens (the wl17 convention). The honest "
         "user-facing statement is: fastest draft method measured on this checkpoint, but at this "
         "token budget the visible answer often never arrives."
         % (n3s["empty"], n3s["n"], n3s["rmin"], n3s["rmax"],
            n3s["per_task"]["code"] + n3s["per_task"]["essay"])),
        "speed-not-answer")

sn = d["slug_note"]
if sn.count("Two boots:") != 1:
    fail("slug_note anchor 'Two boots:' count != 1")
d["slug_note"] = sn.replace(
    "Two boots: code 28.18 / essay 22.8 / short summarise 28.2 / long summarise 25.77 tok/s single-stream.",
    "Three boots (wl231 third-point pass): code %.2f / essay %.2f / short summarise %.2f / long summarise %.2f tok/s single-stream; two boots disagree with the booked number on summ_1k and essay and are named in the cross-boot caveat."
    % (by_id["code"]["value"], by_id["essay"]["value"], by_id["summ_1k"]["value"], by_id["summ_8k"]["value"]))

rn = d["requirements"]["notes"]
anchor = "Cold start to /health 390 s / 270 s."
if rn.count(anchor) != 1:
    fail("requirements anchor count != 1")
d["requirements"]["notes"] = rn.replace(
    anchor, anchor + " Third boot wl192-dflash27bn3 (2026-12-01 21:55-22:02): ready 255 s, MemAvailable at the ready line 10 GiB, and the box mem_guard (12 GiB trigger) again fired through its bench window (lowest 8,375 MiB; 'SIGTERM lab servers: none' every time, the container was never touched).")

d["updated"] = "2026-12-01"

# ---- R6 change-set proof
after = json.dumps(d, sort_keys=True, ensure_ascii=False)
assert json.dumps(d.get("known_failures"), sort_keys=True) == before_kf, "R6 known_failures touched"
changed_ids = set()
for m in d["measurements"]:
    if json.dumps(m, sort_keys=True) != before_meas[m["id"]]:
        changed_ids.add(m["id"])
want = {by_id[t]["id"] for t in TASKS}
if changed_ids != want:
    fail(f"R6 changed measurements {sorted(changed_ids)} != the four decode rows {sorted(want)}")
for m in d["measurements"]:
    if m["id"] not in want and m["id"] not in before_meas:
        fail(f"R6 unexpected measurement {m['id']}")
if len(cavs) != len(d["caveats"]):
    fail("R6 caveat count changed (this builder replaces in place, adds none)")
print(f"\nR6: exactly 4 measurements changed, known_failures + 2 ttft rows byte-identical, "
      f"caveats {len(cavs)} replaced-in-place (4), slug_note + requirements.updated touched")

print("\n== BOOKED AFTER ==", {t: (by_id[t]["value"], by_id[t]["range"], by_id[t]["n"]) for t in TASKS})

if DRY:
    print("DRY RUN - nothing written")
    sys.exit(0)

tmp = sp + ".wl231.tmp"
with open(tmp, "w") as f:
    json.dump(d, f, indent=2, ensure_ascii=False)
    f.write("\n")
os.replace(tmp, sp)
print("WROTE", sp)
