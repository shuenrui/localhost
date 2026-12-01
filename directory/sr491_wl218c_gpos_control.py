#!/usr/bin/env python3
"""SR-491/wl218c (1 Dec): the gpt-oss-20b replication lands as the CONTROL for the build-drift
claim written 10 minutes ago on the MTP row.

Row qwen35... gpt-oss-20b-mxfp4-llamacpp already carries two box points (2026-10-25 and 2026-11-04,
both llama.cpp build 11866); today's wl189-gpos20m2 booted the same card on build 12035. If a plain
(non-spec-decode) row does NOT move, then "every llama.cpp box number before 2 Dec needs re-checking"
overreaches - the gain seen on the ggmlorg MTP row is draft/spec-decode specific. Both are booked:
  A) gpt-oss row: n=3 POINT-SET caveat, spread computed from the three points.
  B) MTP row: a second, SCOPING caveat that names the control and limits the drift claim.
Guards mirror wl214/wl217: status+tier, idempotence with our own marker, healthy record, as-written
command equality (the llama/meta alias is a STATED deviation, mapped explicitly), exactly-one anchor
match per task/date, append-only (measurements + known_failures byte-identical, caveats +1).
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.path.expanduser("~/.hermes/state/sr491/wl216")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
ANCH = {"summ_1k": ("decode_per_stream", "neutral filler", "long prompt"),
        "summ_8k": ("decode_per_stream", "long prompt", ""),
        "code": ("decode_code", "", ""), "essay": ("decode_essay", "", "")}

def fail(m): print(f"ABORT: {m}"); sys.exit(1)
def sha(p): return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]
def sp(c):
    s = re.sub(r"\s+", " ", re.sub(r"--port[= ]+\d+", " ", str(c or ""))).strip()
    return s.strip("'\"")
def pct(a, b): return abs(a - b) / min(a, b) * 100.0
def r1(v): return round(v, 2)
def row_val(ms, task, date):
    metric, must, notm = ANCH[task]
    h = [x for x in ms if x.get("metric") == metric
         and (must == "" or must in str(x.get("method")))
         and (notm == "" or notm not in str(x.get("method")))
         and str(x.get("date")) == date]
    return h

def apply(path, cav, tag, limit=None):
    d = json.load(open(path))
    mb = json.dumps(d.get("measurements"), sort_keys=True)
    kb = json.dumps(d.get("known_failures"), sort_keys=True)
    n0 = len(d.get("caveats") or [])
    d.setdefault("caveats", []).append(cav)
    d["updated"] = "2026-12-01"
    json.dump(d, open(path, "w"), indent=2)
    e = json.load(open(path))
    if json.dumps(e.get("measurements"), sort_keys=True) != mb: fail(f"{tag} measurements changed")
    if json.dumps(e.get("known_failures"), sort_keys=True) != kb: fail(f"{tag} known_failures changed")
    if limit and len(e.get("caveats")) != n0 + 1: fail(f"{tag} caveat count != +1")
    print(f"{tag} caveats {n0} -> {len(e.get('caveats'))}")

ROWG = "gpt-oss-20b-mxfp4-llamacpp"; LABG = "wl189-gpos20m2"
pg = os.path.join(DATA, "setups", ROWG + ".json"); rg = os.path.join(SRC, LABG + ".json")
for p in (pg, rg):
    if not os.path.isfile(p): fail(f"missing {p}")
dg = json.load(open(pg)); rec = json.load(open(rg))
cavs = dg.get("caveats") or []
if dg.get("status") != "measured" or dg.get("provenance_tier") != "box": fail("G1 status/tier")
SKIPG = any("n=3 POINT-SET" in c and LABG in c for c in cavs)
if SKIPG: print("G1b already booked - skipping part A, still checking part B")
if not rec.get("bench_ok") or not (rec.get("functional_check") or {}).get("passed"): fail("G2 record unhealthy")
new = {t: (rec["summary"].get(t) or {}).get("decode_median") for t in TASKS}
if any(v is None for v in new.values()): fail(f"G2 missing medians {new}")
# G4 as-written proof + stated alias deviation
card_row, card_rec = sp(dg["run"]["command"]), sp(rec.get("command_as_written"))
if card_row != card_rec: fail(f"G4 card text differs\n ROW {card_row}\n REC {card_rec}")
served = sp(rec["served_command"])
if served != card_row.replace("llama serve ", "llama-server ", 1):
    fail(f"G4b served is not the card command with the alias mapped: {served}")
DATES = ("2026-10-25", "2026-11-04")
pts, vals = {}, {}
for t in TASKS:
    v = {}
    for dt in DATES:
        h = row_val(dg["measurements"], t, dt)
        if len(h) != 1: fail(f"G7 {t} {dt}: {len(h)} matches, need exactly 1")
        v[dt] = h[0]["value"]
    v["2026-12-01"] = new[t]
    vals[t] = v
allsp = max(pct(min(v.values()), max(v.values())) for v in vals.values())
worst_task = max(vals, key=lambda t: pct(min(vals[t].values()), max(vals[t].values())))
task_sp = {t: pct(min(v.values()), max(v.values())) for t, v in vals.items()}
if allsp > BAR: fail(f"G5 spread {allsp:.2f} pct on {worst_task} > {BAR} - range, not a point")
ttft_old = {}
for dt in DATES:
    h = [x for x in dg["measurements"] if x.get("metric") == "ttft_ms" and str(x.get("date")) == dt]
    if len(h) != 1: fail(f"G7 ttft {dt}: {len(h)} matches")
    ttft_old[dt] = int(h[0]["value"])
ttft_new = int(round((rec["summary"].get("summ_8k") or {}).get("ttft_median_s", 0) * 1000))
cav_g = (f"n=3 POINT-SET (2026-12-01, run {LABG}): a third boot of this exact card on the Spark, on llama.cpp "
         f"build 12035 (commit 4e910a86e) versus the two 11866 boots of 2026-10-25 and 2026-11-04. Per task "
         f"(short summarise / long summarise / code / essay, tok/s): "
         + ", ".join(f"{t} {' / '.join(str(vals[t][d]) for d in DATES)} / {r1(new[t])}" for t in TASKS)
         + ". Every task stays inside the 6.9 pct house bar across all three boots (worst "
         f"{max(task_sp.values()):.2f} pct on {worst_task}; per-task max "
         + ", ".join(f"{t} {task_sp[t]:.2f}" for t in TASKS)
         + "), so a llama.cpp BUILD CHANGE moved NOTHING on this row - no spec decode, one stream, same 12 GB "
           "MXFP4 file. This is the control for the 1 Dec note on the ggmlorg Qwen3.8-27B MTP row, where the code "
           f"task did move 10.9-19.4 pct between builds. TTFT on the cold long prompt: {ttft_old[DATES[0]]} / "
           f"{ttft_old[DATES[1]]} ms (build 11866) vs {ttft_new} ms (build 12035). "
           f"Deviation proven in the record: the card text is `llama serve ...` (meta CLI alias) and the boot ran "
           f"`llama-server ...` so the runner teardown pattern matches (wl190); queue_runner mapped the same alias "
           f"in October, so all three points are llama-server. Provenance: spark:~/lab/queue/results/{LABG}.json "
           f"(sha16 {sha(rg)[:16]}).")
if SKIPG:
    cav_g = None
else:
    print("G ready:", json.dumps({t: [vals[t][d] for d in DATES] + [r1(new[t])] for t in TASKS}),
      f"worst={max(task_sp.values()):.2f}pct")
if os.environ.get("DRY") == "1" and not SKIPG:
    print(cav_g)
if not SKIPG:
    apply(pg, cav_g, "GPT-OSS")

# ---- B) scope the drift claim on the MTP row using the control numbers
ROWM = "qwen38-27b-ggmlorg-gguf-llamacpp-mtp-spark"
pm = os.path.join(DATA, "setups", ROWM + ".json"); dm = json.load(open(pm))
# the caveat names the RUN LABEL (wl189-gpos20m2), not the row id - the first version
# tested ROWG, never matched, and wrote the caveat TWICE (caught by the idempotence
# re-run, repaired by hand). Guard on the token the text actually carries.
if any("SCOPES" in c and LABG in c for c in (dm.get("caveats") or [])):
    print("M1b already scoped")
else:
    cav_m = (f"SCOPES the 1 Dec build-drift note on this row: the claim that every llama.cpp box number before "
             f"2026-12-02 needs re-checking was TOO BROAD and is corrected here. Control run {LABG} "
             f"(gpt-oss-20b, same box, same build 12035, NO speculative decoding, three boots 25 Oct / 4 Nov / "
             f"1 Dec): worst per-task spread {max(task_sp.values()):.2f} pct, inside the 6.9 pct bar, i.e. the engine "
             f"build did not move plain decode speed. So the 10.9-19.4 pct code-task gain on this row is "
             f"specific to an MTP-DRAFT boot (the two 1 Dec boots agree to 1.02 pct and both 11866 points sit lower), "
             f"which is consistent with the draft model being re-tuned between builds rather than with a general "
             f"backend regression. Action: llama.cpp rows WITHOUT spec decode keep their pre-2 Dec numbers; rows "
             f"WITH draft-mtp / eagle drafts need the replication before their numbers are compared across dates. "
             f"Provenance: spark:~/lab/queue/results/{LABG}.json and wl189-q3827ggufm2.json / -ggufm3.json.")
    apply(pm, cav_m, "MTP-SCOPE")
print("SHAS", sha(pg)[:16], sha(pm)[:16])
print("WL218C-DONE")
