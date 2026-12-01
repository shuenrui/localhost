#!/usr/bin/env python3
"""SR-491/wl235: restamp the PACKED NVFP4 + DFlash2 public row n=1 -> three boots, ONE pass.

Row: qwen38-27b-nvfp4-packed-sglang-dflash2-public-2026-12 (booked n=1 by wl232 at
values 32.65 / 27.22 / 32.23 / 26.31; every cell's method says "n=1 means ONE boot").
Boots: wl192-p16dflash27b (2026-12-01 22:57) / n2 (2026-12-02 00:17) / n3 (2026-12-02 01:27).

RULE (pre-registered, wl215c as applied by wl231/wl232b/wl233): per task compute the three
pairwise cross-boot spreads (denominator = smaller median). ALL pairs <= 6.9 -> n=3 median.
EXACTLY ONE pair inside -> book THAT pair as a POINT (pair median), NAME the outlier boot.
No pair inside -> ABORT (the row plan proved every cell settles; a none-case means the
data changed under me - stop rather than guess).

wl232 RULE HONESTLY APPLIED: every free-text field that STATES the n=1 decision is re-derived
in the same pass (slug_note, the n=1 caveat, both comparison caveats, the deviation caveat,
all six method sentences, the n=1 measurement note), then G7 greps stale present-tense claims.

Guards:
  R1 status/tier + idempotence on THIS builder's caveat shape.
  R2 all three records healthy (bench_ok + functional_check.passed + 4 decode medians + model_repo equal).
  R3 image identity: row engine.image_digest == every record digest (normalized).
  R4 recipe identity: every served_command == row engine.config after --port strip.
  R5 booked-vs-record: booked decode value == boot-1 median AND method within-boot range == record-1
     decode_range AND booked TTFT == round(boot-1 ttft*1000). Exactly one measurement per task tag.
  R6 change-set: only the 6 measurement rows + 6 caveats + slug_note + requirements.notes + updated
     change; known_failures untouched; caveat count unchanged.
  R7 empty-content counts recomputed from the RAW bench rows (never copied from notes).
  R8 twin + MTP comparison values READ from files, never hardcoded.
  G7 no present-tense n=1/RANGE/queued-stale phrase survives (historical "replaces the n=1 27.22"
     phrasing is allowed only via the exact allowed substrings).
Sandbox: DATA_OVERRIDE / SRC_OVERRIDE; --dry writes nothing.
"""
import json, os, re, sys
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
ROW_ID = "qwen38-27b-nvfp4-packed-sglang-dflash2-public-2026-12"
TWIN_ID = "qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12"
LABELS = ("wl192-p16dflash27b", "wl192-p16dflash27bn2", "wl192-p16dflash27bn3")
MTP_LABELS = ("wl192-p16mtp27b", "wl192-p16mtp27bn2")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
DESC = {"summ_1k": "short prompt", "summ_8k": "long prompt",
        "code": "code prompt", "essay": "essay prompt"}
TTFT_TAG = {"summ_1k": "short prompt", "summ_8k": "long prompt"}
DRY = "--dry" in sys.argv


def fail(msg):
    print("ABORT:", msg)
    sys.exit(1)


def norm(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s.replace("digest=", "", 1).strip("'").strip('"')


def strip_port(cmd):
    s = re.sub(r"--port[= ]+\d+", " ", str(cmd or ""))
    return re.sub(r"\s+", " ", s).strip()


def r2(x):
    return float(Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def median(xs):
    x = sorted(xs)
    n = len(x)
    return r2(x[n // 2] if n % 2 else (x[n // 2 - 1] + x[n // 2]) / 2.0)


def spread(a, b):
    return round(abs(a - b) / min(a, b) * 100.0, 2)


sp = os.path.join(DATA, "setups", ROW_ID + ".json")
if not os.path.isfile(sp):
    fail(f"row missing: {sp}")
d = json.load(open(sp))
recs, benches = {}, {}
for L in LABELS:
    p, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for q, w in ((p, "record"), (bp, "bench")):
        if not os.path.isfile(q):
            fail(f"{w} missing: {q}")
    recs[L], benches[L] = json.load(open(p)), json.load(open(bp))
for L in MTP_LABELS:
    q = os.path.join(SRC, L + ".json")
    if not os.path.isfile(q):
        fail(f"record missing: {q}")
mtp = {L: json.load(open(os.path.join(SRC, L + ".json"))) for L in MTP_LABELS}
twin = json.load(open(os.path.join(DATA, "setups", TWIN_ID + ".json")))

before_kf = json.dumps(d.get("known_failures"), sort_keys=True)
before_meas = {m["id"]: json.dumps(m, sort_keys=True) for m in d["measurements"]}
cavs = d.get("caveats") or []
ncav0 = len(cavs)

# ---- R1
if d.get("status") != "measured" or d.get("provenance_tier") != "box":
    fail(f"R1 status/tier: {d.get('status')}/{d.get('provenance_tier')}")
if any(c.startswith("REPLICATED, THREE BOOTS (wl235") for c in cavs):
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
        fail(f"R3 {L}: image digest mismatch {recs[L].get('engine_image_digest')}")

# ---- R4
cfg = strip_port(d["engine"]["config"])
for L in LABELS:
    if strip_port(recs[L].get("served_command")) != cfg:
        fail(f"R4 {L}: served_command differs from row engine.config beyond --port")

# ---- R7 raw empty-content scan
raw_stats = {}
for L in LABELS:
    rows = benches[L].get("runs") or []
    if len(rows) != 12:
        fail(f"R7 {L}: expected 12 raw runs, got {len(rows)}")
    empty = sum(1 for rr in rows if not (rr.get("text_tail") or "").strip())
    rc = [rr.get("reasoning_chars") or 0 for rr in rows]
    pe = {t: sum(1 for rr in rows if rr.get("kind") == t and not (rr.get("text_tail") or "").strip()) for t in TASKS}
    raw_stats[L] = dict(empty=empty, rmin=min(rc), rmax=max(rc), ce=pe["code"] + pe["essay"])
    print(f"R7 {L}: {empty}/12 empty, reasoning_chars {min(rc)}-{max(rc)}, code+essay {pe['code']+pe['essay']}/6 empty")

# ---- boot medians + decisions
boots = {t: [recs[L]["summary"][t]["decode_median"] for L in LABELS] for t in TASKS}
tt = {t: [recs[L]["summary"][t]["ttft_median_s"] for L in LABELS] for t in ("summ_1k", "summ_8k")}


def decide(vals):
    pairs = {"12": spread(vals[0], vals[1]), "13": spread(vals[0], vals[2]), "23": spread(vals[1], vals[2])}
    inside = [k for k, v in pairs.items() if v <= BAR]
    if len(inside) == 3:
        return ("all3", pairs, median(vals), [r2(min(vals)), r2(max(vals))], 3, None)
    if len(inside) == 1:
        idx = {"12": (0, 1), "13": (0, 2), "23": (1, 2)}[inside[0]]
        pv = [vals[i] for i in idx]
        out = [i for i in range(3) if i not in idx][0]
        return ("pair", pairs, median(pv), [r2(min(pv)), r2(max(pv))], 2,
                (LABELS[out], vals[out], {"12": "n1+n2", "13": "n1+n3", "23": "n2+n3"}[inside[0]],
                 spread(pv[0], pv[1])))
    return ("none", pairs, None, [r2(min(vals)), r2(max(vals))], 3, None)


dec = {t: decide(boots[t]) for t in TASKS}
for t in TASKS:
    if dec[t][0] == "none":
        fail(f"{t}: NO pair inside the bar - the pre-registered plan expected settlement; "
             "refusing to invent a RANGE rule mid-run")
print("\n== DECISIONS (bar %.1f) ==" % BAR)
for t in TASKS:
    print(t, boots[t], "->", dec[t][0], "value", dec[t][2], "range", dec[t][3], "n", dec[t][4])
# the caveat prose below is written for the OBSERVED settlement shape
if (dec["summ_1k"][0], dec["essay"][0], dec["summ_8k"][0], dec["code"][0]) != ("all3", "all3", "pair", "pair"):
    fail("decision shape != observed (summ_1k/essay all3, summ_8k/code pair) - hand-written "
         "caveats would be wrong; do not auto-rewrite prose, re-plan the stamp")
if dec["summ_8k"][5][0] != LABELS[2] or dec["code"][5][0] != LABELS[1]:
    fail("outlier identity moved (expected n3 for summ_8k, n2 for code) - re-read before stamping")

# ---- task measurement lookup + R5 booked-vs-record proof
by_id, tt_by = {}, {}
for m in d["measurements"]:
    for t in TASKS:
        if f"; {DESC[t]} (" in m["method"]:
            if t in by_id:
                fail(f"R5 task {t} matched >1 measurement")
            by_id[t] = m
    if m["metric"] == "ttft_ms":
        for t, tag in TTFT_TAG.items():
            if f"streamed token, {tag};" in m["method"]:
                if t in tt_by:
                    fail(f"R5 ttft {t} matched >1 measurement")
                tt_by[t] = m
for t in TASKS:
    if t not in by_id:
        fail(f"R5 task {t} matched ZERO measurements")
    m = by_id[t]
    if abs(m["value"] - boots[t][0]) > 1e-9:
        fail(f"R5 {t}: booked value {m['value']} != boot1 median {boots[t][0]}")
    mm = re.search(r"within-boot range ([0-9.]+)-([0-9.]+) tok/s", m["method"])
    if not mm:
        fail(f"R5 {t}: no within-boot range in method")
    rng1 = recs[LABELS[0]]["summary"][t]["decode_range"]
    if [float(mm.group(1)), float(mm.group(2))] != [rng1[0], rng1[1]]:
        fail(f"R5 {t}: method within-boot range {mm.groups()} != record {rng1}")
for t in ("summ_1k", "summ_8k"):
    if t not in tt_by:
        fail(f"R5 ttft {t} matched zero measurements")
    want = round(tt[t][0] * 1000)
    if int(tt_by[t]["value"]) != want:
        fail(f"R5 ttft {t}: booked {tt_by[t]['value']} != boot1 {want}")

orig_val = {t: by_id[t]["value"] for t in TASKS}
orig_rng = {t: list(by_id[t]["range"]) for t in TASKS}

# ---- apply: 6 method sentences
OLD_SENT = ("median of 3 runs; n=1 means ONE boot, so these are single points, "
            "not a replicated cell. ")
NEW_SENT = ("median of 3 runs PER BOOT; the booked value is the median of the REPRODUCING boots "
            "named in this method and 'range' is the min/max of the booked boot medians, so 'n' "
            "counts the boots behind the booked number. ")
OLD_LBL = "(label wl192-p16dflash27b)"
NEW_LBL = "(label wl192-p16dflash27b, replicated as wl192-p16dflash27bn2 and wl192-p16dflash27bn3)"


def sentence_fix(m):
    mm = m["method"]
    if mm.count(OLD_SENT) != 1:
        fail(f"apply: n=1 sentence count={mm.count(OLD_SENT)} (need 1)")
    if mm.count(OLD_LBL) != 1:
        fail("apply: label anchor count != 1")
    return mm.replace(OLD_SENT, NEW_SENT).replace(OLD_LBL, NEW_LBL)


for t in TASKS:
    m = by_id[t]
    mm = sentence_fix(m)
    marker = f"; {DESC[t]} ("
    if mm.count(marker) != 1:
        fail(f"apply {t}: task marker count={mm.count(marker)}")
    ptok_desc = mm.split(marker)[1].split(");")[0]
    head = mm.split(marker)[0]
    kind, pairs, val, rng, n, extra = dec[t]
    tail = (f"{marker}{ptok_desc}, 3 runs per boot); "
            f"boot medians [{boots[t][0]:.2f} ({LABELS[0]}), {boots[t][1]:.2f} ({LABELS[1]}), "
            f"{boots[t][2]:.2f} ({LABELS[2]})] tok/s; "
            f"pairwise spreads n1n2 {pairs['12']:.2f} / n1n3 {pairs['13']:.2f} / n2n3 {pairs['23']:.2f} pct")
    if kind == "all3":
        tail += (f"; all pairs inside the {BAR} pct bar -> booked value = median of THREE = {val}"
                 f" (was {orig_val[t]} at one boot), range now the min/max of the three boot medians")
        m["note"] = None
    else:
        out_lbl, out_val, pair_tag, pair_sp = extra
        tail += (f"; EXACTLY ONE pair reproduces ({pair_tag}, spread {pair_sp} pct) -> booked value = "
                 f"pair median {val} (replaces the single point {orig_val[t]}, range {orig_rng[t][0]}-"
                 f"{orig_rng[t][1]}); OUTLIER BOOT {out_lbl} ({out_val} tok/s) named and NOT averaged "
                 f"(wl229 pre-registered rule, wl215c pattern as applied by wl231)")
        m["note"] = (f"Settled by the pre-registered third boot (wl235): the reproducing pair {pair_tag} "
                     f"agrees at {pair_sp} pct; {out_lbl} ({out_val} tok/s) is the named outlier and is "
                     f"NOT averaged into the booked {val}.")
    m["method"] = head + tail
    m["value"], m["range"], m["n"] = val, rng, n
    m["date"] = "2026-12-02"

for t in ("summ_1k", "summ_8k"):
    m = tt_by[t]
    mm = sentence_fix(m)
    tag = TTFT_TAG[t]
    anchor = f"; time to first streamed token, {tag}; {tt[t][0]:.3f} s"
    if mm.count(anchor) != 1:
        fail(f"apply ttft {t}: anchor count != 1 ({anchor!r})")
    newv = int(round(sorted(tt[t])[1] * 1000))
    mm = mm.replace(anchor, f"; time to first streamed token, {tag}; per-boot medians "
                            f"[{tt[t][0]:.3f}, {tt[t][1]:.3f}, {tt[t][2]:.3f}] s -> booked = median of three boots")
    m["method"], m["value"], m["n"], m["date"] = mm, newv, 3, "2026-12-02"
    m["note"] = None
    print(f"ttft {t}: {tt[t]} -> {newv} ms n=3")

# ---- caveats (anchored, count==1 each)
def rep_cav(prefix, newtext, label):
    hits = [i for i, c in enumerate(cavs) if c.startswith(prefix)]
    if len(hits) != 1:
        fail(f"caveat {label}: anchor '{prefix[:44]}' matched {len(hits)} (need 1)")
    cavs[hits[0]] = newtext


rep_cav(
    "n=1, NOT A REPLICATED CELL",
    ("REPLICATED, THREE BOOTS (wl235, settled 2026-12-02 from boots DONE 2026-12-01 22:57, "
     "2026-12-02 00:17 and 2026-12-02 01:27): summ_1k and essay reproduce across ALL three boots "
     "(worst pairwise %.2f / %.2f pct) and are booked n=3 medians %.2f and %.2f tok/s. summ_8k "
     "reproduces only as boots n1+n2 (%.2f pct): booked pair point %.2f (replaces the single point "
     "%.2f), OUTLIER boot wl192-p16dflash27bn3 (%.2f) named, not averaged. code is the cell the "
     "third boot was queued for: boots 1+2 disagreed by %.2f pct - over the bar, the RANGE trigger "
     "- but the pre-registered third boot paired with boot 1 at %.2f pct, so code is booked as the "
     "POINT %.2f (replaces %.2f) with wl192-p16dflash27bn2 (%.2f) as the named outlier. Every task "
     "on this row is now a POINT booking; the ranges above are min/max of boot medians, not "
     "unresolved spans. Rule applied verbatim from the wl229 "
     "todo (wl215c pattern).")
    % (max(dec["summ_1k"][1].values()), max(dec["essay"][1].values()),
       dec["summ_1k"][2], dec["essay"][2],
       dec["summ_8k"][1]["12"], dec["summ_8k"][2], orig_val["summ_8k"], dec["summ_8k"][5][1],
       dec["code"][1]["12"], dec["code"][5][3], dec["code"][2], orig_val["code"], dec["code"][5][1]),
    "n1-caveat")

s1, s2, s3 = raw_stats[LABELS[0]], raw_stats[LABELS[1]], raw_stats[LABELS[2]]
rep_cav(
    "SPEED OF GENERATION, NOT SPEED OF ANSWER",
    ("SPEED OF GENERATION, NOT SPEED OF ANSWER - measured in the raw run rows of all three boots, "
     "not assumed: wl192-p16dflash27b %d of 12 runs empty (reasoning_chars %d-%d); "
     "wl192-p16dflash27bn2 %d of 12 (%d-%d); wl192-p16dflash27bn3 %d of 12 (%d-%d). The 512-token "
     "code+essay probes are %d of 6 empty on boot 1, %d of 6 on boot 2 and %d of 6 on boot 3. This "
     "checkpoint spends the whole token budget inside the thinking channel under --reasoning-parser "
     "qwen3, so these tok/s count content + reasoning tokens (the wl17 convention). The honest "
     "user-facing statement: the draft runs and decodes fast, but at this token budget the visible "
     "answer frequently never arrives.")
    % (s1["empty"], s1["rmin"], s1["rmax"], s2["empty"], s2["rmin"], s2["rmax"],
       s3["empty"], s3["rmin"], s3["rmax"], s1["ce"], s2["ce"], s3["ce"]),
    "speed-caveat")

# R8: twin values READ from the twin row, never retyped
twin_v = {}
for m in twin["measurements"]:
    for t in TASKS:
        if f"; {DESC[t]} (" in m["method"]:
            twin_v[t] = m["value"]
if len(twin_v) != 4:
    fail(f"R8 twin row decode cells matched {len(twin_v)} != 4")
gain = {t: round((by_id[t]["value"] / twin_v[t] - 1) * 100, 2) for t in TASKS}
rep_cav(
    "PACKED lm_head vs BF16 lm_head",
    ("PACKED lm_head vs BF16 lm_head, SAME draft, SAME image digest, SAME flags except --model-path "
     "(twin row %s; its booked values %s are READ from its own shipped measurements, not retyped). "
     "With BOTH sides replicated the packed checkpoint is faster on every task: summ_1k +%.2f pct, "
     "code +%.2f pct and essay +%.2f pct exceed the 6.9 pct replication bar = real wins; summ_8k "
     "+%.2f pct is inside it = a tie on this evidence. Dropping the lm_head to FP4 costs nothing "
     "measurable here and buys ~1.7 GB of disk.")
    % (TWIN_ID, ", ".join(f"{t} {twin_v[t]}" for t in TASKS),
       gain["summ_1k"], gain["code"], gain["essay"], gain["summ_8k"]),
    "packed-vs-bf16")

mg = {t: round((by_id[t]["value"] / mtp[MTP_LABELS[0]]["summary"][t]["decode_median"] - 1) * 100, 2)
      for t in TASKS}
m1v = ", ".join(f"{mtp[MTP_LABELS[0]]['summary'][t]['decode_median']}" for t in TASKS)
m2v = ", ".join(f"{mtp[MTP_LABELS[1]]['summary'][t]['decode_median']}" for t in TASKS)
mspr = {t: spread(mtp[MTP_LABELS[0]]["summary"][t]["decode_median"],
                  mtp[MTP_LABELS[1]]["summary"][t]["decode_median"]) for t in TASKS}
rep_cav(
    "vs MTP on the BF16-head checkpoint",
    ("vs the PACKED MTP boots on the SAME checkpoint and image (wl192-p16mtp27b DONE 2026-12-02 "
     "00:33: %s tok/s summ_1k/summ_8k/code/essay; replication wl192-p16mtp27bn2 DONE 2026-12-02 "
     "01:42: %s). Against boot 1 this packed+DFlash2 cell is faster on all four tasks: +%.2f / "
     "+%.2f / +%.2f / +%.2f pct. NO packed+MTP row is booked yet: two of its own tasks exceed the "
     "6.9 pct bar across its two boots (summ_8k %.2f, code %.2f pct), so the pre-registered third "
     "boot runs as wl192-p16mtp27bn3 (port 30215); when it lands, book that row and RE-READ this "
     "caveat (wl232 stale-claim rule). The BF16-head comparison lives on the twin rows.")
    % (m1v, m2v, mg["summ_1k"], mg["summ_8k"], mg["code"], mg["essay"], mspr["summ_8k"], mspr["code"]),
    "vs-mtp")

rep_cav("Deviation recorded by the runner",
        ("Deviation recorded by the runner: served inside the public container with --network host "
         "(card publishes the same port on the host). All three boots passed a 1-request functional "
         "check (answer tail 'OK') before their bench."),
        "deviation")

sn = d["slug_note"]
anchor_sn = ("One boot, openai_bench table: code 32.23 / essay 26.31 / short summarise 32.65 / "
             "long summarise 27.22 tok/s single-stream. READ THE REASONING-CHANNEL CAVEAT AND THE "
             "n=1 CAVEAT BEFORE QUOTING.")
if sn.count(anchor_sn) != 1:
    fail("slug_note anchor count != 1")
d["slug_note"] = sn.replace(
    anchor_sn,
    "Three boots settled (wl235): code %.2f / essay %.2f / short summarise %.2f / long summarise "
    "%.2f tok/s single-stream - every task a POINT, two cells name an outlier boot. READ THE "
    "REASONING-CHANNEL CAVEAT BEFORE QUOTING."
    % (by_id["code"]["value"], by_id["essay"]["value"], by_id["summ_1k"]["value"], by_id["summ_8k"]["value"]))

rn = d["requirements"]["notes"]
anchor_rn = "cold start to /health 255 s."
if rn.count(anchor_rn) != 1:
    fail("requirements anchor count != 1")
d["requirements"]["notes"] = rn.replace(
    anchor_rn, anchor_rn + (" Replica boots (wl235): n2 ready 240 s with MemAvailable 8 GiB at the "
                            "ready line, n3 ready 240 s with 9 GiB; the box mem_guard logged low-memory "
                            "warnings through both bench windows (lowest 8,144 MiB) but 'SIGTERM lab "
                            "servers: none' every time, and every server was reaped with its port "
                            "proven closed (SERVER-REAPED 30204 / 30207 / 30211)."))

d["updated"] = "2026-12-02"
if len(cavs) != ncav0:
    fail(f"R6 caveat count changed {ncav0} -> {len(cavs)} (this builder replaces in place)")

# ---- G7 stale-claim grep: present-tense n=1 / RANGE / queue language must not survive
ship = json.dumps(d, ensure_ascii=False)
STALE = ["n=1 means ONE boot", "single points, not a replicated cell", "NOT A REPLICATED CELL",
         "One boot, openai_bench", "ships as a RANGE", "a second boot of the identical command is queued",
         "the identical second boot is queued", "until the queued wl192-p16mtp27b boot lands",
         "this cell is n=1", "n=1, NOT A REPLICATED", "booked n=1"]
for w in STALE:
    if w in ship:
        i = ship.find(w)
        fail(f"G7: stale present-tense claim survives: {w!r} ...{ship[max(0,i-140):i+len(w)+60]}...")
for i, c in enumerate(cavs):
    if "queued" in c and "wl192-p16mtp27bn3" not in c and "wl192" not in c:
        fail(f"G7: caveat {i} says queued without naming the boot")

# ---- R6 change-set proof
assert json.dumps(d.get("known_failures"), sort_keys=True) == before_kf, "R6 known_failures touched"
changed = {m["id"] for m in d["measurements"] if json.dumps(m, sort_keys=True) != before_meas[m["id"]]}
want = {by_id[t]["id"] for t in TASKS} | {tt_by[t]["id"] for t in ("summ_1k", "summ_8k")}
if changed != want:
    fail(f"R6 changed measurements {sorted(changed)} != the 6 booked rows {sorted(want)}")
if len(d["measurements"]) != len(before_meas):
    fail("R6 measurement count changed")

print("\n== BOOKED AFTER ==", {t: (by_id[t]["value"], by_id[t]["range"], by_id[t]["n"]) for t in TASKS})
print("ttft ms:", {t: tt_by[t]["value"] for t in ("summ_1k", "summ_8k")})
print(f"G7 clean; R6: 6/6 measurements changed, {ncav0} caveats replaced in place, known_failures untouched")
if DRY:
    print("DRY RUN - nothing written")
    sys.exit(0)
tmp = sp + ".wl235.tmp"
with open(tmp, "w") as f:
    json.dump(d, f, indent=2, ensure_ascii=False)
    f.write("\n")
os.replace(tmp, sp)
print("WROTE", sp)
