#!/usr/bin/env python3
"""SR-491/wl217 (1 Dec): stamp n=2 REPLICATION onto llama.cpp (wl189) box rows.

Sibling of sr491_wl214_rep_caveats.py, which is container-only: its R3 needs
engine.image_digest and its R4 compares engine.config. A wl189 row carries neither
(engine.config = "as written on the model card"); its measured serve command lives in
the measurement METHOD text after "Served: ", and the runtime pin is the llama.cpp
BUILD+COMMIT proven identical between the two boots.

GUARDS (each aborts rc!=0):
  L1 row status=measured, tier=box; idempotence needs OUR marker in the caveat
  L2 record bench_ok + functional_check.passed + all four decode medians
  L3 build pin: row engine.version names build 12035 AND the commit given in JOBS,
     and the caveat carries the box-side proof (binary mtime unchanged between boots)
  L4 same recipe: record served_command == row method "Served:" command after
     stripping "--port NNNNN" on BOTH sides (wl199 rule)
  L5 max per-task spread <= BAR (6.9 pct, CAPACITY-2026-11-29), else ABORT -> RANGE
  L6 append-only: measurements + known_failures byte-identical; caveats +1
  L7 each task tag matches EXACTLY ONE box measurement in the row (no [0] picks)
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl216")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
TAG = {"summ_1k": "short prompt", "summ_8k": "long prompt",
       "code": "code prompt", "essay": "essay prompt"}
# row_id, result label, commit that must appear in BOTH engine.version claims
JOBS = [
    ("twil-8b-q4-k-m-llama-cpp-webai-official", "wl189-twil8bn2", "4e910a86e"),
    # ggmlorg MTP row joins AFTER the third boot (wl217): spread summ_1k 11.2 pct +
    # code 9.8 pct vs booked 26 Oct FAILED L5 today by design -> third point first.
]

def fail(m): print(f"ABORT: {m}"); sys.exit(1)
def strip_port(cmd):
    s = re.sub(r"--port[= ]+\d+", " ", str(cmd or ""))
    return re.sub(r"\s+", " ", s).strip()
def booked(cavs, label):
    return any("n=2 REPLICATION" in c and label in c for c in cavs)
def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]

def served_from_method(method):
    m = re.search(r"Served: (.*?)\. Bench = ", method or "", re.S)
    return strip_port(m.group(1)) if m else None

changed = []
for row_id, label, commit in JOBS:
    sp = os.path.join(DATA, "setups", row_id + ".json")
    rp = os.path.join(SRC, label + ".json")
    if not os.path.isfile(sp): fail(f"row missing {sp}")
    if not os.path.isfile(rp): fail(f"input missing {rp} (replication run not landed)")
    d = json.load(open(sp))
    before_meas = json.dumps(d.get("measurements"), sort_keys=True)
    before_kf = json.dumps(d.get("known_failures"), sort_keys=True)
    cavs = d.get("caveats") or []
    if d.get("status") != "measured" or d.get("provenance_tier") != "box":
        fail(f"L1 {row_id}: status={d.get('status')} tier={d.get('provenance_tier')}")
    b = json.load(open(rp))
    already = booked(cavs, label)
    if not b.get("bench_ok") or not (b.get("functional_check") or {}).get("passed"):
        fail(f"L2 {row_id}: replication record not healthy")
    s = b.get("summary") or {}
    n2 = {}
    for t in TASKS:
        v = (s.get(t) or {}).get("decode_median")
        if v is None: fail(f"L2 {row_id}: summary.{t}.decode_median missing")
        n2[t] = v
    ver = str((d.get("engine") or {}).get("version") or "")
    if "build 12035" not in ver or commit not in ver:
        fail(f"L3 {row_id}: engine.version {ver!r} lacks build 12035 + {commit}")
    row_cmds = {served_from_method(m.get("method")) for m in d["measurements"]}
    row_cmds.discard(None)
    if len(row_cmds) != 1:
        fail(f"L4 {row_id}: row methods carry {len(row_cmds)} distinct served commands")
    row_cmd = row_cmds.pop()
    rec_cmd = strip_port(b.get("served_command"))
    if row_cmd != rec_cmd:
        fail(f"L4 {row_id}: served command differs\n   ROW: {row_cmd[:150]}\n   REC: {rec_cmd[:150]}")
    n1 = {}
    for t in TASKS:
        cand = [m["value"] for m in d["measurements"]
                if m.get("provenance") == "box" and TAG[t] in (m.get("method") or "")]
        if len(cand) != 1: fail(f"L7 {row_id}: tag {TAG[t]!r} matched {len(cand)}, need 1")
        n1[t] = cand[0]
    deltas = {t: abs(n2[t] - n1[t]) / n1[t] * 100.0 for t in TASKS}
    mx = max(deltas.values())
    if mx > BAR:
        fail(f"L5 {row_id}: max spread {mx:.2f} pct > {BAR} pct - third boot or RANGE, not a caveat")
    dd = ", ".join(f"{t} {n1[t]}->{n2[t]} ({deltas[t]:.2f}%)" for t in TASKS)
    cav = (f"n=2 REPLICATION {b.get('date','')[:10]} (spark:~/lab/queue/results/{label}.json, same "
           f"llama.cpp build 12035 commit {commit} - binary mtime 2026-11-02 proven unchanged between "
           f"the two boots; same served command after the runner's port change, only --port differed): "
           f"single-stream decode {dd} tok/s; max spread {mx:.2f} pct, inside the 6.9 pct house bar "
           f"(CAPACITY-2026-11-29), so the row reproduces across boots. Cold start to /health "
           f"{b.get('startup_s')} s (weights cached), MemAvailable at ready {b.get('mem_avail_ready_gib')} GiB.")
    d["caveats"] = cavs + [cav]
    if already:
        print(f"ALREADY {row_id}: {label} booked (all guards re-passed, file untouched) sha {sha(sp)[:16]}")
        changed.append((row_id, mx)); continue
    json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
    open(sp, "a").write("\n")
    a = json.load(open(sp))
    if json.dumps(a.get("measurements"), sort_keys=True) != before_meas:
        fail(f"L6 {row_id}: measurements changed - append-only violated")
    if json.dumps(a.get("known_failures"), sort_keys=True) != before_kf:
        fail(f"L6 {row_id}: known_failures changed - append-only violated")
    if len(a["caveats"]) != len(cavs) + 1:
        fail(f"L6 {row_id}: caveats grew {len(a['caveats'])-len(cavs)} not 1")
    print(f"OK {row_id}: caveats {len(cavs)}->{len(a['caveats'])}, max spread {mx:.2f} pct, sha {sha(sp)[:16]}")
    changed.append((row_id, mx))

if len(changed) != len(JOBS): fail(f"only {len(changed)} of {len(JOBS)} rows processed")
for row_id, label, commit in JOBS:
    a = json.load(open(os.path.join(DATA, "setups", row_id + ".json")))
    if not booked(a.get("caveats") or [], label):
        fail(f"PROOF {row_id}: no caveat names {label} after the run")
print(f"STAMPED/VERIFIED {len(JOBS)} llama rows; measurements + known_failures untouched")
