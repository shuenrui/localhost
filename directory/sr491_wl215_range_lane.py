#!/usr/bin/env python3
"""SR-491/wl215: restate the two engine rows whose n=2 boot EXCEEDS the 6.9 pct
reproduction bar as RANGES (the human-call branch the wl214 builder defers).

Rows: qwen38-27b-fp8-official (q3827fp8n2: summ_1k 15.43->20.49, 24.69 pct)
      qwen38-27b-nvfp4-bf16head-sglang-mtp (q3827nv4m85n2: summ_8k 23.41->19.01, 18.8 pct)

Same guards as sr491_wl214_rep_caveats (R1/R1b/R2/R3/R4/R6/R7 + final proof) EXCEPT R5,
which is INVERTED: if the max spread is INSIDE the bar the run belongs to the replication
builder, so this one aborts. That inversion is the negative control (proven 1 Dec by
feeding a synthetic record with medians equal to n=1: ABORT as expected).
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl215/all")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
TAG = {"summ_1k": "short prompt", "summ_8k": "long prompt", "code": "code prompt", "essay": "essay prompt"}
# wl215: the method wording is NOT uniform across rows - the fp8-official row (wl213 import)
# wrote "; code task (79-token prefill)". R7 caught it 0-match; the tag is now per-row.
TASKWORD = {"qwen38-27b-fp8-official": {"code": "code task", "essay": "essay task"}}
JOBS = [
    ("qwen38-27b-fp8-official",              "wl192-q3827fp8n2"),
    ("qwen38-27b-nvfp4-bf16head-sglang-mtp", "wl192-q3827nv4m85n2"),
]
NEXTBOOT = {"qwen38-27b-fp8-official": "q3827fp8n3",
            "qwen38-27b-nvfp4-bf16head-sglang-mtp": "q3827nv4m85n3"}

def booked(cavs, label):
    return any("n=2 REPLICATION-RANGE" in c and label in c for c in cavs)

def fail(m):
    print(f"ABORT: {m}"); sys.exit(1)

def strip_port(cmd):
    s = re.sub(r"--port[= ]+\d+", " ", str(cmd or ""))
    return re.sub(r"\s+", " ", s).strip()

def norm(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = s.replace("digest=", "", 1)
    return s.strip("'\"")

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]

done = []
for row_id, label in JOBS:
    sp = os.path.join(DATA, "setups", row_id + ".json")
    rp = os.path.join(SRC, label + ".json")
    if not os.path.isfile(sp): fail(f"row missing {sp}")
    if not os.path.isfile(rp): fail(f"input missing {rp} (replication run has not landed)")
    before_meas = json.dumps(json.load(open(sp)).get("measurements"), sort_keys=True)
    before_kf = json.dumps(json.load(open(sp)).get("known_failures"), sort_keys=True)
    d = json.load(open(sp))
    cavs = d.get("caveats") or []
    if d.get("status") != "measured" or d.get("provenance_tier") != "box":
        fail(f"R1 {row_id}: status={d.get('status')} tier={d.get('provenance_tier')}")
    b = json.load(open(rp))
    already = booked(cavs, label)
    if not b.get("bench_ok") or not (b.get("functional_check") or {}).get("passed"):
        fail(f"R2 {row_id}: replication record not healthy")
    s = b.get("summary") or {}
    n2 = {}
    for t in TASKS:
        v = (s.get(t) or {}).get("decode_median")
        if v is None: fail(f"R2 {row_id}: summary.{t}.decode_median missing")
        n2[t] = v
    dg_row = norm((d.get("engine") or {}).get("image_digest"))
    dg_rec = norm(b.get("engine_image_digest"))
    if not dg_row or dg_row != dg_rec:
        fail(f"R3 {row_id}: image differs row={dg_row[:24]} rec={dg_rec[:24]} - not a replication")
    c_row, c_rec = strip_port((d.get("engine") or {}).get("config")), strip_port(b.get("served_command"))
    if c_row != c_rec:
        fail(f"R4 {row_id}: command not byte-identical after port strip\n   ROW: {c_row[:160]}\n   REC: {c_rec[:160]}")
    n1 = {}
    tag = dict(TAG); tag.update(TASKWORD.get(row_id, {}))
    for t in TASKS:
        cand = [m["value"] for m in d.get("measurements", [])
                if m.get("provenance") == "box" and tag[t] in (m.get("method") or "")]
        if len(cand) != 1:
            fail(f"R7 {row_id}: task tag {tag[t]!r} matched {len(cand)} box measurements, need exactly 1")
        n1[t] = cand[0]
    deltas = {t: abs(n2[t] - n1[t]) / n1[t] * 100.0 for t in TASKS}
    mx = max(deltas.values())
    if mx <= BAR:
        fail(f"R5-inverted {row_id}: max spread {mx:.2f} pct is INSIDE the {BAR} pct bar - "
             f"this row reproduces and belongs to sr491_wl214_rep_caveats.py, not the range builder")
    over = [t for t in TASKS if deltas[t] > BAR]
    ok = [t for t in TASKS if deltas[t] <= BAR]
    rng = "; ".join(f"{t} quote {min(n1[t],n2[t]):.2f}-{max(n1[t],n2[t]):.2f} tok/s" for t in over)
    dd = ", ".join(f"{t} {n1[t]}->{n2[t]} ({deltas[t]:.2f}%)" for t in TASKS)
    cav = (f"n=2 REPLICATION-RANGE {b.get('date','')[:10]} (spark:~/lab/queue/results/{label}.json, same public "
           f"image digest {dg_rec[:19]}..., same command, only the port differed): single-stream decode {dd} tok/s; "
           f"max spread {mx:.2f} pct EXCEEDS the 6.9 pct house bar (CAPACITY-2026-11-29), so this row must be "
           f"quoted as a RANGE on the unstable task(s), not a point: {rng}. Reproducing inside the bar: "
           + (", ".join(f"{t} ({deltas[t]:.2f}%)" for t in ok) if ok else "none")
           + f". Intra-boot noise corroborates it: the replication run's own summ_1k range was "
             f"{(s.get('summ_1k') or {}).get('decode_range')}. A third boot "
             f"(queue label {NEXTBOOT.get(row_id,'TBD')}, 1 Dec) is queued to settle which boot is the outlier. "
             f"Cold start to /health {b.get('startup_s')} s, MemAvailable at ready {b.get('mem_avail_ready_gib')} GiB.")
    d["caveats"] = cavs + [cav]
    if already:
        print(f"ALREADY {row_id}: {label} booked (all guards re-passed, file untouched) sha {sha(sp)[:16]}")
        done.append((row_id, mx))
        continue
    json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
    open(sp, "a").write("\n")
    a = json.load(open(sp))
    if json.dumps(a.get("measurements"), sort_keys=True) != before_meas:
        fail(f"R6 {row_id}: measurements changed - append-only on caveats")
    if json.dumps(a.get("known_failures"), sort_keys=True) != before_kf:
        fail(f"R6 {row_id}: known_failures changed")
    if len(a["caveats"]) != len(cavs) + 1:
        fail(f"R6 {row_id}: caveats grew by {len(a['caveats'])-len(cavs)} not 1")
    done.append((row_id, mx))
    print(f"OK {row_id}: caveats {len(cavs)}->{len(a['caveats'])}, max spread {mx:.2f} pct -> RANGE, after-sha {sha(sp)[:16]}")

for row_id, label in JOBS:
    a = json.load(open(os.path.join(DATA, "setups", row_id + ".json")))
    if not booked(a.get("caveats") or [], label):
        fail(f"PROOF {row_id}: no 'n=2 REPLICATION-RANGE' caveat names {label} after the run")
print(f"RANGE-STAMPED/VERIFIED {len(JOBS)} rows; measurements and known_failures untouched")
