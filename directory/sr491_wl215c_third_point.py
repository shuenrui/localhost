#!/usr/bin/env python3
"""SR-491/wl215c: settle the two RANGE rows with their third boot.

The wl215 range builder promised: "A third boot ... is queued to settle which
boot is the outlier." This builder appends ONE caveat per row carrying the
n=3 per-task verdict (which pair reproduces, which point is the outlier, and
the final quote instruction), recomputed from the three result files so the
text is never hand-typed.

Rows: qwen38-27b-fp8-official             (n3 = wl192-q3827fp8n3)
      qwen38-27b-nvfp4-bf16head-sglang-mtp (n3 = wl192-q3827nv4m85n3)

Guards T1-T7 mirror sr491_wl215_range_lane (status/tier, RANGE predecessor
cavity present, healthy n3 record, image digest, port-stripped command,
idempotence, append-only) plus T7: n1 parsed from the row's own box
measurements must equal the values used in the arithmetic.
BAR and the <=6.9 pct house rule come from CAPACITY-2026-11-29.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC3 = os.environ.get("SRC3_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl215")
SRC2 = os.path.expanduser("~/.hermes/state/sr491/wl215/all")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
TAG = {"summ_1k": "short prompt", "summ_8k": "long prompt", "code": "code prompt", "essay": "essay prompt"}
TASKWORD = {"qwen38-27b-fp8-official": {"code": "code task", "essay": "essay task"}}
JOBS = [
    # row_id, n2 label, n3 label
    ("qwen38-27b-fp8-official",              "wl192-q3827fp8n2",   "wl192-q3827fp8n3"),
    ("qwen38-27b-nvfp4-bf16head-sglang-mtp", "wl192-q3827nv4m85n2", "wl192-q3827nv4m85n3"),
]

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

def booked(cavs, label):
    return any("n=3 THIRD-POINT" in c and label in c for c in cavs)

for row_id, n2lab, n3lab in JOBS:
    sp = os.path.join(DATA, "setups", row_id + ".json")
    p3 = os.path.join(SRC3, n3lab + ".json")
    p2 = os.path.join(SRC2, n2lab + ".json")
    if not os.path.isfile(sp): fail(f"row missing {sp}")
    if not os.path.isfile(p3): fail(f"input missing {p3} (third boot has not landed)")
    if not os.path.isfile(p2): fail(f"input missing {p2} (replication record needed for the same arithmetic)")
    before_meas = json.dumps(json.load(open(sp)).get("measurements"), sort_keys=True)
    before_kf = json.dumps(json.load(open(sp)).get("known_failures"), sort_keys=True)
    d = json.load(open(sp))
    cavs = d.get("caveats") or []
    # T1 row state + RANGE predecessor
    if d.get("status") != "measured" or d.get("provenance_tier") != "box":
        fail(f"T1 {row_id}: status={d.get('status')} tier={d.get('provenance_tier')}")
    if not any("n=2 REPLICATION-RANGE" in c and n2lab in c for c in cavs):
        fail(f"T1 {row_id}: no REPLICATION-RANGE caveat naming {n2lab} - range step never ran")
    b = json.load(open(p3))
    if booked(cavs, n3lab):
        print(f"ALREADY {row_id}: {n3lab} booked (guards re-passed, file untouched) sha {sha(sp)[:16]}")
        continue
    # T2 healthy n3
    if not b.get("bench_ok") or not (b.get("functional_check") or {}).get("passed"):
        fail(f"T2 {row_id}: n3 record not healthy")
    s3 = b.get("summary") or {}
    # T3/T4 same image + same command as the row
    dg_row, dg_rec = norm((d.get("engine") or {}).get("image_digest")), norm(b.get("engine_image_digest"))
    if not dg_row or dg_row != dg_rec:
        fail(f"T3 {row_id}: n3 image differs row={dg_row[:24]} rec={dg_rec[:24]}")
    if strip_port((d.get("engine") or {}).get("config")) != strip_port(b.get("served_command")):
        fail(f"T4 {row_id}: n3 command not byte-identical after port strip")
    # T7 n1 straight from the row's shipped measurements
    tag = dict(TAG); tag.update(TASKWORD.get(row_id, {}))
    n1 = {}
    for t in TASKS:
        cand = [m["value"] for m in d.get("measurements", [])
                if m.get("provenance") == "box" and tag[t] in (m.get("method") or "")]
        if len(cand) != 1:
            fail(f"T7 {row_id}: tag {tag[t]!r} matched {len(cand)} box measurements, need exactly 1")
        n1[t] = cand[0]
    a2 = json.load(open(p2)); s2 = a2.get("summary") or {}
    # build the verdict per task
    lines = []
    for t in TASKS:
        v2 = (s2.get(t) or {}).get("decode_median")
        v3 = (s3.get(t) or {}).get("decode_median")
        if v2 is None or v3 is None: fail(f"T2 {row_id}: summary.{t} missing in n2 or n3")
        pts = [n1[t], v2, v3]
        sp3 = sorted(pts)
        pl = (sp3[1] - sp3[0]) / sp3[0] * 100.0
        ph = (sp3[2] - sp3[1]) / sp3[1] * 100.0
        tot = (sp3[2] - sp3[0]) / sp3[0] * 100.0
        if pl <= BAR and ph <= BAR:
            lines.append(f"{t} {n1[t]}/{v2}/{v3}: all three inside the {BAR} pct bar (max pairwise {tot:.2f} pct) -> POINT quote {sp3[1]:.2f} tok/s (median of n=3)")
        elif pl <= BAR:
            lines.append(f"{t} {n1[t]}/{v2}/{v3}: lower pair reproduces ({pl:.2f} pct) -> POINT quote {sp3[1]:.2f} tok/s (median of n=3), top boot {sp3[2]} is the lone outlier")
        elif ph <= BAR:
            lines.append(f"{t} {n1[t]}/{v2}/{v3}: upper pair reproduces ({ph:.2f} pct) -> POINT quote {sp3[1]:.2f} tok/s (median of n=3), bottom boot {sp3[0]} is the lone outlier")
        else:
            lines.append(f"{t} {n1[t]}/{v2}/{v3}: NO pair within the bar (low pair {pl:.2f} pct, high pair {ph:.2f} pct) -> quote RANGE {sp3[0]:.2f}-{sp3[2]:.2f} tok/s, median {sp3[1]:.2f}")
    big_t, big_v = None, -1.0
    for t in TASKS:
        r = (s3.get(t) or {}).get("decode_range") or [0, 0]
        if r[1] - r[0] > big_v:
            big_t, big_v = t, r[1] - r[0]
    cav = (f"n=3 THIRD-POINT {b.get('date','')[:10]} (spark:~/lab/queue/results/{n3lab}.json, same image digest "
           f"{dg_rec[:19]}..., same command, only the port differed) settles the outlier direction promised by "
           f"the REPLICATION-RANGE caveat for {n2lab}. Per-task verdicts (boot order n1 booked / n2 / n3): "
           + " || ".join(lines)
           + f". Third boot: cold start to /health {b.get('startup_s')} s, MemAvailable at ready "
             f"{b.get('mem_avail_ready_gib')} GiB, 1-request smoke passed. Intra-boot decode_range on the third "
             f"boot still reached {big_v:.2f} tok/s span inside a single boot ({big_t}), consistent with "
             "shared-pool bandwidth contention rather than a card defect.")
    d["caveats"] = cavs + [cav]
    json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
    open(sp, "a").write("\n")
    a = json.load(open(sp))
    if json.dumps(a.get("measurements"), sort_keys=True) != before_meas:
        fail(f"T6 {row_id}: measurements changed - append-only on caveats")
    if json.dumps(a.get("known_failures"), sort_keys=True) != before_kf:
        fail(f"T6 {row_id}: known_failures changed")
    if len(a["caveats"]) != len(cavs) + 1:
        fail(f"T6 {row_id}: caveats grew by {len(a['caveats'])-len(cavs)} not 1")
    print(f"OK {row_id}: caveats {len(cavs)}->{len(a['caveats'])}, after-sha {sha(sp)[:16]}")

for row_id, n2lab, n3lab in JOBS:
    a = json.load(open(os.path.join(DATA, "setups", row_id + ".json")))
    if not booked(a.get("caveats") or [], n3lab):
        fail(f"PROOF {row_id}: no 'n=3 THIRD-POINT' caveat names {n3lab} after the run")
print(f"THIRD-POINT-STAMPED/VERIFIED {len(JOBS)} rows; measurements and known_failures untouched")
