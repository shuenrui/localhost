#!/usr/bin/env python3
"""SR-491/wl230: stamp the n=2 REPLICATION proof onto qwen38-27b-bf16-official.

Adapted from wl228_stamp_q3032b40.py for THIS row's shapes:
 - the row has no per-task METHOD tags (two decode_per_stream rows = summ_1k then summ_8k);
   R7 therefore anchors n1 task values to the MIRRORED n1 record summaries (9.86/8.92/9.62/8.17)
   and requires the row's values to equal them per metric, so no order assumption is needed.
 - R5 does NOT abort on a >6.9 pct spread: this stamp is the RANGE-lane move. code 8.21 pct
   ships as a stated range; the n3 boot (wl230b, queued) decides point-vs-range later (wl215c).

Guards (each aborts rc!=0):
  R1 row exists, status measured, tier box, no "n=2 REPLICATION"+LABEL caveat yet (shape token)
  R2 replication record healthy: bench_ok + functional_check.passed + four decode medians
  R3 same image digest row == record (digest= and quotes stripped)
  R4 method-text "Served:" == record served_command after --port strip, exactly one anchor
  R7 row per-task n1 values == mirrored n1 record medians (pins summ_1k/summ_8k to order)
  R6 append-only: measurements + known_failures byte-identical, caveats exactly +1, all kept
Sandbox: DATA_OVERRIDE / SRC_OVERRIDE. --dry writes nothing.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
ROW_ID = "qwen38-27b-bf16-official"
LABEL = "wl192-q3827bf1685n2"
N1_LABEL = "wl192-q3827bf1685"
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
METRIC = {"summ_1k": "decode_per_stream", "summ_8k": "decode_per_stream",
          "code": "decode_code", "essay": "decode_essay"}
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


def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]


sp = os.path.join(DATA, "setups", ROW_ID + ".json")
rp = os.path.join(SRC, LABEL + ".json")
n1p = os.path.join(SRC, N1_LABEL + ".json")
for p, what in ((sp, "row"), (rp, "replication record"), (n1p, "n1 record mirror")):
    if not os.path.isfile(p):
        fail(f"{what} missing: {p}")

d = json.load(open(sp))
b = json.load(open(rp))
n1rec = json.load(open(n1p))
before_full = sha(sp)
before_meas = json.dumps(d.get("measurements"), sort_keys=True)
before_kf = json.dumps(d.get("known_failures"), sort_keys=True)
cavs = d.get("caveats") or []

if d.get("status") != "measured" or d.get("provenance_tier") != "box":
    fail(f"R1 {ROW_ID}: status={d.get('status')} tier={d.get('provenance_tier')}")
already = any("n=2 REPLICATION" in c and LABEL in c for c in cavs)

s = b.get("summary") or {}
n2 = {}
for t in TASKS:
    v = (s.get(t) or {}).get("decode_median")
    if v is None:
        fail(f"R2 {ROW_ID}: summary.{t}.decode_median missing")
    n2[t] = v
if not b.get("bench_ok") or not (b.get("functional_check") or {}).get("passed"):
    fail(f"R2 {ROW_ID}: replication record not healthy (bench_ok or smoke)")
side_p = rp + ".bench.json"
if not os.path.isfile(side_p):
    fail(f"R2 {ROW_ID}: bench sidecar missing {side_p}")
side = json.load(open(side_p))
n_runs = len(side.get("runs") or [])
n_empty = sum(1 for r in (side.get("runs") or []) if not (r.get("text_tail") or "").strip())

dg_row = norm((d.get("engine") or {}).get("image_digest"))
dg_rec = norm(b.get("engine_image_digest"))
if not dg_row or dg_row != dg_rec:
    fail(f"R3 {ROW_ID}: image differs row={dg_row[:24]} rec={dg_rec[:24]} - not a replication")

cmd_re = re.compile(r"Served: (.+?)\. Engine readiness", re.S)
found = {strip_port(m.group(1)) for m in (cmd_re.search(x.get("method") or "") for x in d["measurements"]) if m}
if len(found) != 1:
    fail(f"R4 {ROW_ID}: method-text Served: anchor matched {len(found)} distinct commands, need exactly 1")
c_row = found.pop()
c_rec = strip_port(b.get("served_command"))
if c_row != c_rec:
    fail(f"R4 {ROW_ID}: command not identical after port strip\n   ROW: {c_row[:170]}\n   REC: {c_rec[:170]}")

n1m = {}
for t in TASKS:
    v = (n1rec.get("summary") or {}).get(t, {}).get("decode_median")
    if v is None:
        fail(f"R7 {ROW_ID}: n1 mirror record lacks summary.{t}")
    cand = [m["value"] for m in d["measurements"]
            if m.get("provenance") == "box" and m.get("metric") == METRIC[t] and abs(m["value"] - v) < 1e-9]
    if len(cand) != 1:
        fail(f"R7 {ROW_ID}: metric {METRIC[t]} value {v} matched {len(cand)} box measurements, need exactly 1")
    n1m[t] = cand[0]

deltas = {t: abs(n2[t] - n1m[t]) / n1m[t] * 100.0 for t in TASKS}
mx = max(deltas.values())
inside = [t for t in TASKS if deltas[t] <= BAR]
wide = [t for t in TASKS if deltas[t] > BAR]

dd = ", ".join(f"{t} {n1m[t]}->{n2[t]} ({deltas[t]:.2f}%)" for t in TASKS)
verdict = (f"all four tasks reproduce inside the {BAR} pct house bar"
           if not wide else
           f"{'/'.join(inside)} reproduce inside the {BAR} pct house bar but code is {deltas['code']:.2f} pct "
           f"(boots {min(n1m['code'], n2['code'])}-{max(n1m['code'], n2['code'])} tok/s), so until the third boot "
           f"settles it the code task must be quoted as a RANGE, not the {n1m['code']} point")
cav = (f"n=2 REPLICATION {b.get('date','')[:10]} (spark:~/lab/queue/results/{LABEL}.json, same public image "
       f"digest {dg_rec[:19]}..., same substituted serve command, only the port differed: single-stream decode "
       f"{dd} tok/s; worst spread {mx:.2f} pct; {verdict}. Third boot {N1_LABEL}n3 queued (wl230b, port 30205) "
       f"on the wl215c pattern. Both boots are wl215b deviation boots at mem-fraction-static 0.85: the card "
       f"QUANT=bf16 ./start.sh starves this box as written, so neither boot certifies the card command (wl190). "
       f"Artifact caveat: {n_empty} of {n_runs} bench run rows carried EMPTY visible text_tail on boot 2 "
       f"- answers land in the reasoning channel; decode medians stay valid throughput "
       f"but a downstream quality read of these boots is not possible from visible text. Cold start to /health "
       f"{b.get('startup_s')} s, MemAvailable at ready {b.get('mem_avail_ready_gib')} GiB.")

if already:
    print(f"ALREADY {ROW_ID}: {LABEL} booked (all guards re-passed, file untouched) sha {before_full[:16]}")
    sys.exit(0)
if DRY:
    print(f"DRY {ROW_ID}: would append 1 caveat; worst {mx:.2f} pct; wide={wide}; deltas {dd}")
    sys.exit(0)

d["caveats"] = cavs + [cav]
json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
open(sp, "a").write("\n")
a = json.load(open(sp))
if json.dumps(a.get("measurements"), sort_keys=True) != before_meas:
    fail("R6 measurements changed")
if json.dumps(a.get("known_failures"), sort_keys=True) != before_kf:
    fail("R6 known_failures changed")
if len(a["caveats"]) != len(cavs) + 1:
    fail(f"R6 caveats {len(cavs)} -> {len(a['caveats'])}, expected +1")
if all(c not in a["caveats"] for c in cavs):
    fail("R6 an existing caveat was dropped")
print(f"STAMPED {ROW_ID} worst {mx:.2f} pct wide={wide} | deltas {dd}")
print(f"sha before {before_full[:16]} after {sha(sp)[:16]}")
