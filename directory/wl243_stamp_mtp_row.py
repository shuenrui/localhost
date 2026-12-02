#!/usr/bin/env python3
"""SR-491/wl243: settle qwen38-27b-nvfp4-bf16head-sglang-mtp so its CELLS match its own published
third-point settlement, and remove the four statements on the row that are simply false.

DEFECT (wl242 found, self-caught by wl239): the row's four decode cells still hold BOOT 1 medians
(17.95 / 23.41 / 16.68 / 15.77) with n=3, while the row's own n=3 THIRD-POINT caveat publishes
18.63 / 23.41 / 16.99 / 16.12 as the quotable values - and three OTHER rows (dflash2, dspark,
packed-mtp) quote the published set, so the site renders two different numbers for one configuration.
The packed row even names this: "its measurements array still carries the first-boot values - a row
defect to fix".

WHY the published set is the correct target, not a new invention: the settlement rule is the
pre-registered wl229/wl231/wl232b closest-pair rule. Recomputed from the three result JSONs, every
published point IS a member of its own reproducing pair, so the median-of-three equals the pair value
for the outlier case and no outlier is averaged:
  summ_1k 17.95/18.63/24.61 -> inside pair n1+n2 (3.79 pct); published 18.63 = n2, a pair member
  summ_8k 23.41/19.01/23.43 -> inside pair n1+n3 (0.09 pct); published 23.41 = n1, a pair member
  code    16.68/16.99/19.89 -> inside pair n1+n2 (1.86 pct); published 16.99 = n2, a pair member
  essay   15.77/16.12/16.65 -> all three pairs inside (worst 5.58); published 16.12 = median of three
Stamping the cells to the published set therefore aligns all five rows in ONE edit with no number
invented. The pair-median alternative (18.29/16.84) would move a booked cell by 1.8/0.9 pct and force
a same-pass restamp of five rows - out of scope for one 60-min run and it buys no accuracy.

Also done here (pure truth, no number): delete caveat 0 "No numbers yet" and caveat 1 "run it and import
to fill the row" (the row has 6 measured cells); replace caveat 6's "A third boot ... is queued" (the
result JSON has existed since 1 Dec 12:49 - the wl232 G7 class) and mark its "quote summ_8k as a RANGE"
instruction SUPERSEDED by the third boot.

Downstream numbers that READ the array are recomputed, never retyped (wl232 rule):
  - this row's caveat 5 GPU attribution (17.95 -> new summ_1k, product recomputed)
  - this row's caveat 8 draft-ladder gains over the no-draft control
  - the control row's caveat 3 ladder line + its MTP gain percentages
Guards:
  R1 status/tier + idempotence on the "MTP-ROW SETTLED" TEXT token + the 9-c caveat shape
  R2 three healthy records, 12 bench runs each, 4 decode medians, boots in date order
  R3 image digest row == all three records
  R4 one serve command across the three after --port strip AND == the row method-text anchor
  R5 cells currently equal the N1 medians, exactly one match each (this pins summ_1k vs summ_8k)
  R6 the NEW value is re-derived from the boots AND appears in the old THIRD-POINT caveat text
  R7 post-write: known_failures + the 2 ttft cells byte-identical; touched cells change only
     value/range/n/method/note; the four carried caveats verbatim
  R8 no stale decision word survives anywhere in either row; every booked value is stated in text
Sandbox: DATA_OVERRIDE. --dry writes nothing. NEG=<unhealthy|digest|command|doublepin|outlier|nopair>
"""
import json, os, re, statistics, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
ROW_ID = "qwen38-27b-nvfp4-bf16head-sglang-mtp"
CTRL_ID = "qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12"
N1, N2, N3 = "wl192-q3827nv4m85", "wl192-q3827nv4m85n2", "wl192-q3827nv4m85n3"
BAR, TASKS = 6.9, ("summ_1k", "summ_8k", "code", "essay")
METRIC = {"summ_1k": "decode_per_stream", "summ_8k": "decode_per_stream",
          "code": "decode_code", "essay": "decode_essay"}
PAIRS = [("n1", "n2"), ("n1", "n3"), ("n2", "n3")]
PL = {N1: "n1", N2: "n2", N3: "n3"}
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def norm(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip().replace("digest=", "", 1)
    return s.strip("'").strip('"')


def sp_(cmd):
    return re.sub(r"\s+", " ", re.sub(r"--port[= ]+\d+", " ", str(cmd or ""))).strip()


def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]


def r2(x):
    return round(float(x), 2)


def fnum(x):
    """number as it appears in prose: 28.2 not 28.20, 23.41 not 23.410"""
    s = f"{float(x):.2f}".rstrip("0").rstrip(".")
    return s


sp = os.path.join(DATA, "setups", ROW_ID + ".json")
cp = os.path.join(DATA, "setups", CTRL_ID + ".json")
for p, w in ((sp, "MTP row"), (cp, "control row")):
    if not os.path.isfile(p):
        fail(f"{w} missing: {p}")
recs, sides = {}, {}
for lb in (N1, N2, N3):
    for p, w in ((os.path.join(SRC, lb + ".json"), "record"), (os.path.join(SRC, lb + ".json.bench.json"), "sidecar")):
        if not os.path.isfile(p):
            fail(f"{w} missing for {lb}: {p}")
    recs[lb] = json.load(open(os.path.join(SRC, lb + ".json")))
    sides[lb] = json.load(open(os.path.join(SRC, lb + ".json.bench.json") if os.path.isfile(os.path.join(SRC, lb + ".json.bench.json")) else os.path.join(SRC, lb + ".json")))

d = json.load(open(sp))
c = json.load(open(cp))
before_full, before_c = sha(sp), sha(cp)
before_meas = json.loads(json.dumps(d["measurements"]))
before_kf = json.dumps(d.get("known_failures"), sort_keys=True)
before_caveats_ctrl = json.dumps(c.get("caveats"))
cavs = d.get("caveats") or []

if d.get("status") != "measured" or d.get("provenance_tier") != "box":
    fail(f"R1 status={d.get('status')} tier={d.get('provenance_tier')}")
if any("MTP-ROW SETTLED" in x for x in cavs):
    fail("R1 already stamped")
if len(cavs) != 9:
    fail(f"R1 expected 9 caveats, found {len(cavs)} - index anchors unsafe")

for lb in (N1, N2, N3):
    r = recs[lb]
    if NEG == "unhealthy" and lb == N3:
        r = dict(r, bench_ok=False); recs[lb] = r
    if not r.get("bench_ok") or not (r.get("functional_check") or {}).get("passed"):
        fail(f"R2 {lb} unhealthy")
    if len(sides[lb].get("runs") or []) != 12:
        fail(f"R2 {lb} runs {len(sides[lb].get('runs') or [])} != 12")
    if NEG == "digest" and lb == N3:
        r["engine_image_digest"] = "digest=lmsysorg/sglang@sha256:deadbeef"
dg = norm((d.get("engine") or {}).get("image_digest"))
if not dg or any(norm(recs[lb].get("engine_image_digest")) != dg for lb in (N1, N2, N3)):
    fail("R3 image digest differs row vs boots")
cmds = {lb: sp_(recs[lb].get("served_command")) for lb in (N1, N2, N3)}
if NEG == "command":
    cmds[N3] += " --extra-knob 1"
if len(set(cmds.values())) != 1:
    fail("R4 the three boots are not one command after --port strip")
anch = re.compile(r"Served: (.+?)\. Engine readiness", re.S)
found = {sp_(m.group(1)) for m in (anch.search(x.get("method") or "") for x in d["measurements"]) if m}
if len(found) != 1 or found.pop() != cmds[N1]:
    fail("R4 row method-text command != the boots' served_command")
dates = [str(recs[lb].get("date") or "") for lb in (N1, N2, N3)]
if dates != sorted(dates) or not all(dates):
    fail(f"R2 boot order by date is not n1<n2<n3: {dates}")

val, rng, empt = {}, {}, {}
for lb in (N1, N2, N3):
    s = recs[lb].get("summary") or {}
    val[lb] = {}
    for t in TASKS:
        v, rr = (s.get(t) or {}).get("decode_median"), ((s.get(t) or {}).get("decode_range") or [])
        if v is None or len(rr) != 2:
            fail(f"R2 {lb} summary.{t} incomplete")
        val[lb][t] = float(v)
        rng.setdefault(lb, {})[t] = (float(rr[0]), float(rr[1]))
    runs = sides[lb].get("runs") or []
    empt[lb] = sum(1 for r in runs if not (r.get("text_tail") or "").strip())

rows = {}
for t in TASKS:
    cand = [m for m in d["measurements"] if m.get("provenance") == "box"
            and m.get("metric") == METRIC[t] and abs(float(m["value"]) - val[N1][t]) < 1e-9]
    if NEG == "doublepin" and t == "summ_8k":
        cand = cand + cand
    if len(cand) != 1:
        fail(f"R5 {t}: N1 value {val[N1][t]} matched {len(cand)} cells, need exactly 1")
    rows[t] = cand[0]
for m in d["measurements"]:
    if m not in rows.values() and m.get("metric", "").startswith("decode"):
        fail(f"R5 unclaimed decode cell {m['id']}")

# ---- the settlement, COMPUTED -------------------------------------------------
book = {}
cav7 = cavs[7]
for t in TASKS:
    pr = {}
    for a, b in PAIRS:
        x, y = val[{"n1": N1, "n2": N2, "n3": N3}[a]][t], val[{"n1": N1, "n2": N2, "n3": N3}[b]][t]
        pr[(a, b)] = round(abs(x - y) / min(x, y) * 100, 2)
    if NEG == "outlier":
        pr = {k: 99.0 for k in pr}
    inside = {k: v for k, v in pr.items() if v <= BAR}
    allv = [val[N1][t], val[N2][t], val[N3][t]]
    med = r2(statistics.median(allv))
    # the boot whose value == med must belong to at least one inside-bar pair
    members = [n for (a, b), v in inside.items() for n in (a, b)]
    which = [n for n in ("n1", "n2", "n3")
             if abs(val[{"n1": N1, "n2": N2, "n3": N3}[n]][t] - med) < 1e-9]
    if NEG == "nopair":
        inside = {}
    if not inside:
        book[t] = dict(kind="range", value=None, lo=r2(min(allv)), hi=r2(max(allv)), pr=pr, med=med)
        continue
    if not any(w in members for w in which):
        fail(f"R6 {t}: median {med} ({which}) is not a member of any inside-bar pair {sorted(set(members))} "
             f"- that WOULD average an outlier, refuse")
    outs = [n for n in ("n1", "n2", "n3") if abs(val[{"n1": N1, "n2": N2, "n3": N3}[n]][t] - med) >= 1e-9
            and not any(w in members for w in [n])]
    book[t] = dict(kind="point", value=med, lo=r2(min(allv)), hi=r2(max(allv)), pr=pr, med=med,
                   inside=inside, members=sorted(set(members)),
                   spread="; ".join(f"{a}{b[1]} {v:.2f} pct" for (a, b), v in pr.items()))
    # R6b: the new value must already be the number the row publishes in prose
    pat = f"{t} " + "/".join(f"{val[lb][t]}" for lb in (N1, N2, N3))
    if pat not in cav7:
        fail(f"R6 {t}: the per-task boot series {pat!r} is not in the THIRD-POINT caveat")
    if f"{book[t]['value']} tok/s" not in cav7:
        fail(f"R6 {t}: computed point {book[t]['value']} is NOT the value the row already publishes "
             f"(caveat says otherwise) - do not stamp")

print("settlement (boots n1/n2/n3 -> booked):")
if any(book[t]["kind"] != "point" for t in TASKS):
    fail("R6 a task settled to RANGE (no pair inside the bar) - this builder only stamps an all-point "
         "settlement; a RANGE cell changes the dependent rows and needs its own pass")
for t in TASKS:
    b = book[t]
    print(f"  {t:8s} " + "/".join(f"{val[lb][t]}" for lb in (N1, N2, N3)) + f"  {b['spread']}"
          + (f"  -> POINT {b['value']} (published set, members {'+'.join(b['members'])})" if b["kind"] == "point"
             else f"  -> RANGE {b['lo']}-{b['hi']}"))

# ---- caveat anchors (assert content, not just position - wl232 patch lesson) ---
def one(i, *needles):
    for nd in needles:
        if cavs[i].count(nd) != 1:
            fail(f"anchor: caveat {i} must contain {nd!r} exactly once (found {cavs[i].count(nd)})")
    return cavs[i]


one(0, "No numbers yet")
one(1, "run it and import to fill the row")
c2, c3, c4 = one(2, "Command corrected 2026-11-30"), one(3, "Card command BROKEN AS WRITTEN"), \
    one(4, "Measured on our DGX Spark on 2026-12-01 in the public container")
c5 = one(5, "GPU attribution")
c6 = one(6, "n=2 REPLICATION-RANGE")
one(7, "n=3 THIRD-POINT")
c8 = one(8, "BASELINE EXISTS, AND IT IS NOT vLLM")
NEEDLE = {"summ_1k": r"6\d\d-token", "summ_8k": r"4,?70\d-token",
          "code": None, "essay": None}
ctrlv = {}
for t in TASKS:
    m = [x for x in c["measurements"] if x.get("metric") == METRIC[t] and x.get("provenance") == "box"]
    if NEEDLE[t]:
        m = [x for x in m if re.search(NEEDLE[t], x.get("method") or "")]
    if len(m) != 1:
        fail(f"control row {t}: matched {len(m)} cells ({[x['id'] for x in m]}), need exactly 1")
    ctrlv[t] = float(m[0]["value"])

# caveat 5: GPU attribution, recomputed
at = re.search(r"= ([\d.]+) tok/s x ([\d.]+) GB = ~([\d.]+) GB/s", c5)
if not at:
    fail("R8 caveat 5 attribution pattern not found")
a_v, a_gb, a_bw = (float(x) for x in at.groups())
if abs(a_v - val[N1]["summ_1k"]) > 1e-9:
    fail(f"R8 attribution cites {a_v}, not boot n1 summ_1k {val[N1]['summ_1k']}")
new_bw = r2(book["summ_1k"]["value"] * a_gb * 10) / 10
c5n = (c5.replace(f"= {at.group(1)} tok/s", f"= {fnum(book['summ_1k']['value'])} tok/s")
        .replace(f"~{at.group(3)} GB/s", f"~{fnum(new_bw)} GB/s")
      + f" Restamped 2026-12-02 by wl243: the product read the first boot only; it now uses the booked "
        f"three-boot summ_1k point {fnum(book['summ_1k']['value'])} tok/s and the GB/s figure is recomputed "
        f"({fnum(book['summ_1k']['value'])} x {at.group(2)} = {fnum(new_bw)}), not retyped.")

# caveat 6: the promised boot landed, and its RANGE instruction is discharged
c6n = c6.replace("A third boot (queue label q3827nv4m85n3, 1 Dec) is queued to settle which boot is the outlier.",
                 "The third boot (q3827nv4m85n3) LANDED 2026-12-01 12:49 "
                 "(spark:~/lab/queue/results/wl192-q3827nv4m85n3.json) and settled it - see the MTP-ROW "
                 "SETTLED caveat, which is also the source of the row's booked cells.")
if c6n == c6:
    fail("R7 caveat 6 pending sentence not found - silent no-op edit")
c6n = c6n.replace("not a point: summ_8k quote 19.01-23.41 tok/s.",
                  "not a point: summ_8k quote 19.01-23.41 tok/s. SUPERSEDED by the third boot: boots n1+n3 "
                  "agree at 0.09 pct, so summ_8k ships as the point "
                  + fnum(book["summ_8k"]["value"]) + " with n2 (19.01) named as the outlier.")
if "SUPERSEDED" not in c6n:
    fail("R7 caveat 6 RANGE instruction not found - it would contradict the booked cell")

# caveat 7 rewritten as the settle note that the CELLS now match
c7n = ("MTP-ROW SETTLED 2026-12-02 (wl243): the four decode cells now carry the third-boot settlement that "
       "this row has published since 2026-12-01 (18.63 / 23.41 / 16.99 / 16.12 tok/s), instead of boot 1's "
       "medians - the array/caveat mismatch the packed twin row flagged as a row defect. Boot medians "
       "(n1/n2/n3, tok/s): " + "; ".join(f"{t} " + "/".join(f"{val[lb][t]}" for lb in (N1, N2, N3))
                                         + f" -> booked {fnum(book[t]['value'])}" for t in TASKS)
       + ". Settlement rule = the pre-registered closest-pair bar (wl229/wl231/wl232b): "
       + "; ".join(f"{t} reproduces on " + "+".join(book[t]["members"]) for t in TASKS)
       + ", and each booked value is a member of its own agreeing pair, so no outlier is averaged "
         "(summ_1k 24.61, summ_8k 19.01 and code 19.89 are the named outliers; range = min/max of the "
         "three). The pair-median alternative (18.29 / 16.84) differs by 1.8 / 0.9 pct and was NOT taken, "
         "because three sibling rows already quote this published set. TTFT cells stay as booked: they were "
         "never replicated. Reasoning channel: "
       + "; ".join(f"{PL[lb]} {empt[lb]} of 12 empty visible text_tail" for lb in (N1, N2, N3))
       + " - code and essay are empty on all three boots, so these are throughput figures only and carry no "
         "quality read (wl218c). All three boots are the wl199 deviation boot; the card's ./start.sh cannot "
         "run on this box, so nothing here certifies the un-deviated command (wl190).")

# caveat 8: gains over the same-engine control, recomputed from the two rows' cells
gains = {t: r2((book[t]["value"] / ctrlv[t] - 1) * 100) for t in TASKS}
oldg = re.search(r"this configuration is (\S+) / (\S+) / (\S+) / (\S+) pct on summ_1k / summ_8k / code / essay", c8)
if not oldg:
    fail("R8 caveat 8 gain pattern not found")
c8n = c8.replace(oldg.group(0), "this configuration is " + " / ".join(f"+{fnum(gains[t])}" for t in TASKS)
                + " pct on summ_1k / summ_8k / code / essay")
c8n += (" Restamped 2026-12-02 by wl243: the four gains are recomputed from the MTP row's booked cells "
        "(now the third-boot settlement) over this control row's booked cells; they were "
        + " / ".join(oldg.groups()) + " pct on the pre-stamp array.")

new_cavs = [c2, c3, c4, c5n, c6n, c7n, c8n]

for t in TASKS:
    b = book[t]
    boot_txt = ", ".join(f"{val[lb][t]} ({PL[lb]})" for lb in (N1, N2, N3))
    inwb = " / ".join(f"{rng[lb][t][0]}-{rng[lb][t][1]}" for lb in (N1, N2, N3))
    rows[t]["method"] = (rows[t]["method"].rstrip().rstrip(".")
                         + f". THREE BOOT REPLICATION (wl243, spark:~/lab/queue/results/"
                         + f"{N1}/{N2}/{N3}.json): boot medians [{boot_txt}] tok/s; within-boot ranges {inwb}; "
                         + f"booked {fnum(b['value'])} = the published third-boot settlement, a member of the "
                         + f"reproducing pair {'+'.join(b['members'])} ({b['spread']}); range = min/max of the three.")
    rows[t]["value"] = b["value"]
    rows[t]["range"] = [b["lo"], b["hi"]]
    rows[t]["n"] = 3
    rows[t]["note"] = ("Settled on three boots (wl243). Reproduces on " + "+".join(b["members"])
                       + "; the remaining boots are named outliers and NOT averaged ("
                       + ", ".join(f"{PL[lb]} {val[lb][t]}" for lb in (N1, N2, N3)
                                   if abs(val[lb][t] - b["value"]) > 1e-9)
                       + "). Supersedes the row's first-boot values that sat here while the third-point "
                         "caveat published the settled set.")

# control row caveat 3: the ladder line + MTP gains, recomputed
k3 = None
for i, x in enumerate(c["caveats"]):
    if "DRAFT LADDER ON ONE BF16-HEAD CHECKPOINT" in x:
        k3 = i
if k3 is None:
    fail("R8 control row has exactly one DRAFT LADDER caveat (found none)")
lad = re.search(r"MTP ([\d.]+) / ([\d.]+) / ([\d.]+) / ([\d.]+) \(row " + ROW_ID, c["caveats"][k3])
if not lad:
    fail("R8 control caveat 3 MTP ladder line not found")
newlad = "MTP " + " / ".join(fnum(book[t]["value"]) for t in TASKS) + f" (row {ROW_ID}"
mg = re.search(r"MTP \+(\S+) / \+(\S+) / \+(\S+) / \+(\S+) pct", c["caveats"][k3])
if not mg:
    fail("R8 control caveat 3 MTP gain line not found")
newmg = "MTP " + " / ".join(f"+{fnum(gains[t])}" for t in TASKS) + " pct"
cav3c = (c["caveats"][k3].replace(lad.group(0), newlad).replace(mg.group(0), newmg)
         + " MTP cells restamped 2026-12-02 by wl243 to that row's booked third-boot settlement "
           "(its array had been left on boot 1); the MTP tok/s and gain figures above are recomputed from "
           "both rows' cells, DFlash2/DSpark figures untouched.")
new_ctrl_cav = list(c["caveats"])
new_ctrl_cav[k3] = cav3c

# third row whose text states THIS row's defect: the packed twin's caveat says the twin array
# "still carries the first-boot values - a row defect to fix". After the stamp that is false.
PK_ID = "qwen38-27b-nvfp4-packed-sglang-mtp-public-2026-12"
pkp = os.path.join(DATA, "setups", PK_ID + ".json")
if not os.path.isfile(pkp):
    fail(f"packed twin row missing: {pkp}")
pk = json.load(open(pkp))
before_pk = sha(pkp)
hits = [i for i, x in enumerate(pk.get("caveats") or []) if "still carries the first-boot values" in x]
if len(hits) != 1:
    fail(f"R8 packed twin: expected exactly 1 caveat naming the first-boot array defect, found {len(hits)}")
pki = hits[0]
old_sent = ("(its measurements array still carries the first-boot values - a row defect to fix, "
            "not our boot's problem)")
if cavs and old_sent not in pk["caveats"][pki]:
    fail("R8 packed twin exact sentence not found - refusing a fuzzy edit")
pk_cavs = list(pk["caveats"])
pk_cavs[pki] = pk_cavs[pki].replace(
    old_sent,
    "(its measurements array carried the first-boot values until 2026-12-02, when wl243 stamped that twin "
    "to the same published three-boot settlement it had been quoting, so the comparison below reads booked "
    "cells - not our boot's problem)")
if pk_cavs[pki] == pk["caveats"][pki]:
    fail("R8 packed twin sentence not replaced - silent no-op edit")

n_ctrl_old = sum(x in c["caveats"][k3] for x in [lad.group(1), mg.group(1)])

print(f"caveats {len(cavs)} -> {len(new_cavs)} (0,1 deleted; 5,6,7,8 restamped; 7 replaced by the settle note)")
print("gains over control:", {t: f"+{gains[t]}" for t in TASKS})
print("control ladder:", lad.groups(), "->", [fnum(book[t]['value']) for t in TASKS],
      "| gains", mg.groups(), "->", [gains[t] for t in TASKS])
if DRY:
    print("DRY run, nothing written")
    sys.exit(0)

d["caveats"] = new_cavs
d["updated"] = "2026-12-02"
json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
open(sp, "a").write("\n")
newc = json.loads(json.dumps(c))
newc["caveats"] = new_ctrl_cav
json.dump(newc, open(cp, "w"), indent=2, ensure_ascii=False)
open(cp, "a").write("\n")
pkn = json.loads(json.dumps(pk))
pkn["caveats"] = pk_cavs
json.dump(pkn, open(pkp, "w"), indent=2, ensure_ascii=False)
open(pkp, "a").write("\n")

# ---- post-write proofs --------------------------------------------------------
a = json.load(open(sp))
if json.dumps(a.get("known_failures"), sort_keys=True) != before_kf:
    fail("R7 known_failures changed")
for keep in (c2, c3, c4):
    if keep not in a["caveats"]:
        fail("R7 a carried caveat was rewritten")
if len(a["caveats"]) != 7:
    fail(f"R7 caveat count {len(a['caveats'])} != 7")
after = a["measurements"]
if len(after) != len(before_meas):
    fail("R7 measurement count changed")
changed = {}
for om, nm in zip(before_meas, after):
    if om["id"] != nm["id"]:
        fail("R7 measurement order changed")
    for f in sorted(set(om) | set(nm)):
        if json.dumps(om.get(f), sort_keys=True) != json.dumps(nm.get(f), sort_keys=True):
            changed.setdefault(om["id"], set()).add(f)
if set(changed) - {rows[t]["id"] for t in TASKS}:
    fail(f"R7 untouchable cells moved: {sorted(set(changed) - {rows[t]['id'] for t in TASKS})}")
for mid, fs in changed.items():
    if not fs <= {"value", "range", "n", "method", "note"}:
        fail(f"R7 {mid} changed outside value/range/n/method/note: {sorted(fs)}")
if any(i in changed for i in [m["id"] for m in after if m.get("metric") == "ttft_ms"]):
    fail("R7 a TTFT cell moved")
for t in TASKS:
    if abs(float(rows[t]["value"]) - book[t]["value"]) > 1e-9 or rows[t]["range"] != [book[t]["lo"], book[t]["hi"]]:
        fail(f"R6 {t} written value/range != rule output")
    if fnum(book[t]["value"]) not in " ".join(a["caveats"]):
        fail(f"R8 booked {t}={book[t]['value']} is not stated in any caveat")
txt = json.dumps(a, ensure_ascii=False) + json.dumps(json.load(open(cp)), ensure_ascii=False)
for bad in ("No numbers yet", "run it and import to fill the row", "is queued to settle",
            "median of n=3", f"{val[N1]['summ_1k']} tok/s x"):
    if bad in txt:
        fail(f"R8 stale decision text survived: {bad!r}")
ac = json.load(open(cp))
if json.dumps({k: v for k, v in ac.items() if k != "caveats"}, sort_keys=True) != \
        json.dumps({k: v for k, v in c.items() if k != "caveats"}, sort_keys=True):
    fail("R7 control row changed outside caveats")
if len(ac["caveats"]) != len(c["caveats"]):
    fail("R7 control caveat count changed")
apk = json.load(open(pkp))
if json.dumps({k: v for k, v in apk.items() if k != "caveats"}, sort_keys=True) != \
        json.dumps({k: v for k, v in pk.items() if k != "caveats"}, sort_keys=True):
    fail("R7 packed twin row changed outside caveats")
if len(apk["caveats"]) != len(pk["caveats"]):
    fail("R7 packed twin caveat count changed")
if sum(old_sent in x for x in apk["caveats"]) != 0:
    fail("R8 packed twin still states the defect this pass fixed")
txt += json.dumps(apk, ensure_ascii=False)
if "a row defect to fix" in txt:
    fail("R8 the stale 'row defect to fix' sentence survived")
for t in TASKS:
    if fnum(book[t]["value"]) not in ac["caveats"][k3]:
        fail(f"R8 control ladder does not state booked {t}={book[t]['value']}")
print(f"STAMPED {ROW_ID}: {len(changed)} cells moved, caveats 9->7; {CTRL_ID} caveat {k3} restamped; "
      f"{PK_ID} caveat {pki} defect sentence updated")
print(f"sha MTP {before_full[:16]} -> {sha(sp)[:16]}")
print(f"sha CTRL {before_c[:16]} -> {sha(cp)[:16]}")
print(f"sha PKED {before_pk[:16]} -> {sha(pkp)[:16]}")
