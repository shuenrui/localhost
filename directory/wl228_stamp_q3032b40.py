#!/usr/bin/env python3
"""SR-491/wl228: stamp the n=2 REPLICATION proof onto qwen30-32b-fp8-sglang.

Adapted from sr491_wl214_rep_caveats.py for a row written by
sr491_import_engine.py --mode=deviation: on such a row engine.config is PROSE, and the
command that actually ran lives inside each measurement's METHOD text
("Served: <cmd>. Engine readiness = ..."). R4 therefore compares method-extract vs the
replication record's served_command - both port-stripped. Everything else is the wl214 chain.

Guards (each aborts rc!=0):
  R1 row exists, status measured, tier box, no caveat already names the replication label
  R2 replication record healthy: bench_ok + functional_check.passed + four decode medians
  R3 same image: row engine.image_digest == record engine_image_digest (digest= stripped)
  R4 same recipe: method-text "Served:" command == record served_command after --port strip
  R5 reproduction: every per-task delta <= 6.9 pct, else ABORT (a RANGE is a human call)
  R6 append-only: measurements + known_failures byte-identical, caveats exactly +1
  R7 each task tag matches EXACTLY ONE box measurement in the row (no silent [0])
Sandbox: DATA_OVERRIDE / SRC_OVERRIDE, same as wl214. --dry writes nothing.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
ROW_ID = "qwen30-32b-fp8-sglang"
LABEL = "wl192-q3032b40n2"
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
TAG = {"summ_1k": "short prompt", "summ_8k": "long prompt",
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


def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]


sp = os.path.join(DATA, "setups", ROW_ID + ".json")
rp = os.path.join(SRC, LABEL + ".json")
for p, what in ((sp, "row"), (rp, "replication record")):
    if not os.path.isfile(p):
        fail(f"{what} missing: {p}")

d = json.load(open(sp))
b = json.load(open(rp))
before_full = sha(sp)
before_meas = json.dumps(d.get("measurements"), sort_keys=True)
before_kf = json.dumps(d.get("known_failures"), sort_keys=True)
cavs = d.get("caveats") or []

if d.get("status") != "measured" or d.get("provenance_tier") != "box":
    fail(f"R1 {ROW_ID}: status={d.get('status')} tier={d.get('provenance_tier')}")
# wl228 idempotence token: the row's existing recovery caveat MENTIONS "wl192-q3032b40n2"
# (it says the replication is booted and will stamp later), so a bare `LABEL in c` test reads
# ALREADY and silently skips the real stamp - the wl218c "guard must test a token the caveat
# TEXT carries" family. Match the caveat shape this builder writes, not any mention.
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

n1 = {}
for t in TASKS:
    cand = [m["value"] for m in d["measurements"]
            if m.get("provenance") == "box" and TAG[t] in (m.get("method") or "")]
    if len(cand) != 1:
        fail(f"R7 {ROW_ID}: tag {TAG[t]!r} matched {len(cand)} box measurements, need exactly 1")
    n1[t] = cand[0]

deltas = {t: abs(n2[t] - n1[t]) / n1[t] * 100.0 for t in TASKS}
mx = max(deltas.values())
if mx > BAR:
    fail(f"R5 {ROW_ID}: max spread {mx:.2f} pct > {BAR} pct bar - restate the row as a RANGE (human call)")

dd = ", ".join(f"{t} {n1[t]}->{n2[t]} ({deltas[t]:.2f}%)" for t in TASKS)
cav = (f"n=2 REPLICATION {b.get('date','')[:10]} (spark:~/lab/queue/results/{LABEL}.json, same public image "
       f"digest {dg_rec[:19]}..., same substituted serve command, only the port differed): single-stream decode "
       f"{dd} tok/s; max spread {mx:.2f} pct, inside the 6.9 pct house bar (CAPACITY-2026-11-29), so the "
       f"verdict reproduces across boots: dense 32B FP8 under SGLang on one DGX Spark is a single-user box "
       f"(every task under the 10 tok/s readability bar). Cold start to /health {b.get('startup_s')} s, "
       f"MemAvailable at ready {b.get('mem_avail_ready_gib')} GiB. Both boots are wl208 deviation boots: the "
       f"card's own start-model.sh command does not exist (as-written KF preserved above), so neither boot "
       f"certifies the card command (wl190).")

if already:
    print(f"ALREADY {ROW_ID}: {LABEL} booked (all guards re-passed, file untouched) sha {before_full[:16]}")
    sys.exit(0)
if DRY:
    print(f"DRY {ROW_ID}: would append 1 caveat, max spread {mx:.2f} pct, deltas {dd}")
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
print(f"STAMPED {ROW_ID} max spread {mx:.2f} pct | deltas {dd}")
print(f"sha before {before_full[:16]} after {sha(sp)[:16]}")
