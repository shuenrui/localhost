#!/usr/bin/env python3
"""SR-491/wl214: stamp the n=2 REPLICATION proof onto the two engine rows whose second
boot has now landed (wl213 q3635f8n2, wl212 q3535bf8n2).

Why (house rule, CAPACITY-2026-11-29): a published box number needs n=2 independent boots.
Every wl192 sglang/vllm row shipped at n=1; the replications were queued precisely to close
that gap. This builder does NOT invent numbers: it reads the n=1 medians from the DEPLOYED ROW
and the n=2 medians from the runner-written result JSON, proves the two boots are the same
recipe, and writes one caveat that carries the max spread.

GUARDS (each aborts rc!=0; idempotence is the negative control):
  R1 row exists, status measured, tier box, and no caveat already names the replication run
  R2 the n=2 record has bench_ok + functional_check.passed + four decode medians
  R3 same image: row engine.image_digest == record engine_image_digest (digest= prefix stripped)
  R4 same recipe: record served_command == row engine.config after stripping '--port NNNNN'
  R5 reproduction: every per-task delta <= 6.9 pct, else ABORT (the row must be restated as a
     range, which is a human call, not something a caveat should paper over)
  R6 append-only: measurements / known_failures byte-identical before and after; caveats +1
  R7 the n=1 median for each task is found by its method-text task tag, exactly one match
  R1b a row whose caveat already names the replication run is re-validated then SKIPPED
      (no double caveat), and a final loop proves every row in JOBS ends up booked - so a
      re-run is a safe no-op, never a silent partial apply.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl214")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
# a box measurement is identified by the TASK WORDS IN ITS METHOD TEXT, never by metric alone:
# two rows share metric=decode_per_stream (short vs long prompt), and taking cand[0] silently
# compares summ_8k against summ_1k (wl79/wl116c wrong-field family, caught in the sandbox:
# it reported 2.66 pct where the true per-task delta was 0.33 pct).
TAG = {"summ_1k": "short prompt", "summ_8k": "long prompt", "code": "code prompt", "essay": "essay prompt"}
JOBS = [
    ("qwen36-35b-a3b-fp8-official",     "wl192-q3635f8n2"),
    ("qwen35-35b-a3b-fp8-sglang",       "wl192-q3535bf8n2"),
    ("thinklite-27b-bf16-vllm-sparset", "wl192-thinklite27bn2"),
    # wl215 (1 Dec): the pairs discover.py found for the remaining unstamped engine rows.
    # q3635bnv4n2 (latest) is NOT the NVFP4 replication - the booked row ran on v0.5.15,
    # whose own n=2 is q3635v15n2 (max spread 1.31 pct). q3627m85n2 not q3627bf8n2: the
    # row's measured command is the mfs-0.85 boot (0.9 as-written never booted, 3 FAILs).
    ("qwen30-30b-a3b-fp8-sglang",       "wl192-q3030bf8o2"),
    ("qwen35-27b-fp8-sglang",           "wl192-q3527f8n2"),
    ("qwen35-9b-bf16-sglang",           "wl192-q359bsgln2"),
    ("qwen36-27b-fp8-sglang",           "wl192-q3627m85n2"),
    ("qwen36-35b-a3b-nvidia-nvfp4-sglang", "wl192-q3635v15n2"),
]

def booked(cavs, label):
    # a plain substring test on the label is NOT enough: the wl214 digest-repair caveat also
    # names the proof record, and it silently satisfied the idempotence guard (caught by hand
    # read - the replication caveat had not been written). Require our own marker too.
    return any("n=2 REPLICATION" in c and label in c for c in cavs)

def fail(m):
    print(f"ABORT: {m}"); sys.exit(1)

def strip_port(cmd):
    # the port is a harness detail (wl199 rule: card port wins, else the runner appends one),
    # and a vllm row's engine.config may carry none at all (thinklite27b). Drop the token on
    # BOTH sides so R4 compares the recipe, not the port.
    s = re.sub(r"--port[= ]+\d+", " ", str(cmd or ""))
    return re.sub(r"\s+", " ", s).strip()

def norm(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    s = s.replace("digest=", "", 1)
    return s.strip("'\"")

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]

changed = []
for row_id, label in JOBS:
    sp = os.path.join(DATA, "setups", row_id + ".json")
    rp = os.path.join(SRC, label + ".json")
    if not os.path.isfile(sp): fail(f"row missing {sp}")
    if not os.path.isfile(rp): fail(f"input missing {rp}  (the replication run has not landed)")
    before_meas = json.dumps(json.load(open(sp)).get("measurements"), sort_keys=True)
    d = json.load(open(sp))
    cavs = d.get("caveats") or []
    # R1
    if d.get("status") != "measured" or d.get("provenance_tier") != "box":
        fail(f"R1 {row_id}: status={d.get('status')} tier={d.get('provenance_tier')}")
    b = json.load(open(rp))
    already = booked(cavs, label)   # R1b: validated no-op (see the final proof loop)
    # R2
    if not b.get("bench_ok") or not (b.get("functional_check") or {}).get("passed"):
        fail(f"R2 {row_id}: replication record not healthy")
    s = b.get("summary") or {}
    n2 = {}
    for t in TASKS:
        v = (s.get(t) or {}).get("decode_median")
        if v is None: fail(f"R2 {row_id}: summary.{t}.decode_median missing")
        n2[t] = v
    # R3
    dg_row = norm((d.get("engine") or {}).get("image_digest"))
    dg_rec = norm(b.get("engine_image_digest"))
    if not dg_row or dg_row != dg_rec:
        fail(f"R3 {row_id}: image differs row={dg_row[:24]} rec={dg_rec[:24]} - not a replication")
    # R4
    c_row, c_rec = strip_port((d.get("engine") or {}).get("config")), strip_port(b.get("served_command"))
    if c_row != c_rec:
        fail(f"R4 {row_id}: command not byte-identical after port strip\n   ROW: {c_row[:160]}\n   REC: {c_rec[:160]}")
    # n=1 medians come from the DEPLOYED ROW (never from my notes), keyed on the task words
    # in the method text. Exactly one match per task, or ABORT - a silent [0] is the wrong-row bug.
    n1 = {}
    for t in TASKS:
        cand = [m["value"] for m in d.get("measurements", [])
                if m.get("provenance") == "box" and TAG[t] in (m.get("method") or "")]
        if len(cand) != 1:
            fail(f"R7 {row_id}: task tag {TAG[t]!r} matched {len(cand)} box measurements, need exactly 1")
        n1[t] = cand[0]
    deltas = {t: abs(n2[t] - n1[t]) / n1[t] * 100.0 for t in TASKS}
    mx = max(deltas.values())
    # R5
    if mx > BAR:
        fail(f"R5 {row_id}: max spread {mx:.2f} pct > {BAR} pct bar - restate the row as a RANGE (human call), not a caveat")
    dd = ", ".join(f"{t} {n1[t]}->{n2[t]} ({deltas[t]:.2f}%)" for t in TASKS)
    cav = (f"n=2 REPLICATION {b.get('date','')[:10]} (spark:~/lab/queue/results/{label}.json, same public "
           f"image digest {dg_rec[:19]}..., same command, only the port differed): single-stream decode "
           f"{dd} tok/s; max spread {mx:.2f} pct, inside the 6.9 pct house bar (CAPACITY-2026-11-29), so the "
           f"row reproduces across boots. Cold start to /health {b.get('startup_s')} s, "
           f"MemAvailable at ready {b.get('mem_avail_ready_gib')} GiB.")
    d["caveats"] = cavs + [cav]
    if already:
        print(f"ALREADY {row_id}: {label} booked (all guards re-passed, file untouched) sha {sha(sp)[:16]}")
        changed.append((row_id, mx, sha(sp)))
        continue
    json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
    open(sp, "a").write("\n")
    a = json.load(open(sp))
    # R6
    if json.dumps(a.get("measurements"), sort_keys=True) != before_meas:
        fail(f"R6 {row_id}: measurements changed - this builder must be append-only on caveats")
    if len(a["caveats"]) != len(cavs) + 1:
        fail(f"R6 {row_id}: caveats grew by {len(a['caveats'])-len(cavs)} not 1")
    changed.append((row_id, mx, sha(sp)))
    print(f"OK {row_id}: caveats {len(cavs)}->{len(a['caveats'])}, max spread {mx:.2f} pct, after-sha {sha(sp)[:16]}")

if len(changed) != len(JOBS):
    fail(f"only {len(changed)} of {len(JOBS)} rows stamped")
# FINAL PROOF: every row in JOBS must now carry a caveat naming its replication run.
# A re-run reaching here with 0 writes still has to pass this, so a partial apply can never
# look like success (wl91 empty-deliverable family).
for row_id, label in JOBS:
    a = json.load(open(os.path.join(DATA, "setups", row_id + ".json")))
    if not booked(a.get("caveats") or [], label):
        fail(f"PROOF {row_id}: no 'n=2 REPLICATION' caveat names {label} after the run")
print(f"STAMPED/VERIFIED {len(JOBS)} rows; measurements and known_failures untouched")
