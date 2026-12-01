#!/usr/bin/env python3
"""SR-491/wl220 (1 Dec): the two remaining non-draft October replications land, and the
build-drift CONTROL stops being a single row.

wl218c booked gpt-oss-20b (n=3) as the control that scoped the MTP drift claim. Today two MORE
non-draft llama.cpp rows booted the same card on build 12035 against their 27 Oct 11866 point:
  A) qwen35-35b-a3b-bartowski-gguf-llamacpp  n=2, worst spread 5.07 pct
  B) qwen3-0-coder-next-q4km-gguf-llamacpp-mac64  n=2, worst spread 5.13 pct (also a memory re-check)
  C) the MTP row gets a CONTROL-EXTENDED caveat: the no-drift control is now THREE independent
     non-draft lineages (a 12 GB MXFP4 dense, a 21 GB MoE, a 46 GB 4-shard MoE at 64K ctx),
     worst 5.55 pct, so the draft-specific scoping stands on more than one row.
Guards mirror wl214/wl217/wl218c: status+tier, healthy record, medians present, as-written command
equality after port-strip, exactly-one anchor match per task/date, spread bar 6.9, prompt-token
drift <= 25, append-only (measurements + known_failures byte-identical, caveats +1), and an
idempotence guard on a token the caveat TEXT actually carries (the run label, not the row id).
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.path.expanduser("~/.hermes/state/sr491/wl220")
BAR = 6.9
PTOL = 25
TASKS = ("summ_1k", "summ_8k", "code", "essay")
ANCH = {"summ_1k": ("decode_per_stream", "neutral filler", "long prompt"),
        "summ_8k": ("decode_per_stream", "neutral filler", "long prompt"),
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
    want_long = (task == "summ_8k")
    h = []
    for x in ms:
        if x.get("metric") != metric or str(x.get("date")) != date:
            continue
        meth = str(x.get("method"))
        if must and must not in meth: continue
        if notm:                                  # empty needle = no exclusion (wl218c trap 2)
            if want_long and notm not in meth: continue
            if (not want_long) and notm in meth: continue
        h.append(x)
    return h

def apply(path, cav, tag):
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
    if len(e.get("caveats")) != n0 + 1: fail(f"{tag} caveat count != +1")
    print(f"{tag} caveats {n0} -> {len(e.get('caveats'))}")

WORST = {}

def book(row, label, dates, memnote):
    p = os.path.join(DATA, "setups", row + ".json"); rp = os.path.join(SRC, label + ".json")
    for q in (p, rp):
        if not os.path.isfile(q): fail(f"missing {q}")
    d = json.load(open(p)); rec = json.load(open(rp))
    if d.get("status") != "measured" or d.get("provenance_tier") != "box": fail(f"{row} status/tier")
    if any("POINT-SET" in c and label in c for c in (d.get("caveats") or [])):
        print(f"{row} already booked - skip"); return None
    if not rec.get("bench_ok") or not (rec.get("functional_check") or {}).get("passed"):
        fail(f"{row} record unhealthy")
    new = {t: (rec["summary"].get(t) or {}).get("decode_median") for t in TASKS}
    if any(v is None for v in new.values()): fail(f"{row} missing medians {new}")
    # as-written proof: the row card must equal the record's card text after port-strip
    if sp(d["run"]["command"]) != sp(rec.get("command_as_written")):
        fail(f"{row} card text differs\n ROW {sp(d['run']['command'])}\n REC {sp(rec.get('command_as_written'))}")
    if sp(rec["served_command"]) != sp(rec["command_as_written"]):
        fail(f"{row} served adds more than the port: {sp(rec['served_command'])}")
    vals = {}
    for t in TASKS:
        v = {}
        for dt in dates:
            h = row_val(d["measurements"], t, dt)
            if len(h) != 1: fail(f"{row} {t} {dt}: {len(h)} matches, need exactly 1")
            v[dt] = h[0]["value"]
        v["2026-12-01"] = new[t]
        vals[t] = v
    task_sp = {t: pct(min(v.values()), max(v.values())) for t, v in vals.items()}
    worst = max(task_sp.values()); wt = max(task_sp, key=lambda t: task_sp[t])
    WORST[row] = worst
    if worst > BAR: fail(f"{row} spread {worst:.2f} pct on {wt} > {BAR} - RANGE lane, not a point")
    # the bench really ran the same prompt shapes
    pt = {t: (rec["summary"].get(t) or {}).get("prompt_tokens") for t in ("summ_1k", "summ_8k")}
    for t, ref in (("summ_1k", 634), ("summ_8k", 4660)):
        if pt[t] is None: fail(f"{row} {t} prompt_tokens missing")
        if abs(int(pt[t]) - ref) > PTOL: fail(f"{row} {t} prompt_tokens {pt[t]} vs {ref}")
    tt = {}
    for dt in dates:
        h = [x for x in d["measurements"] if x.get("metric") == "ttft_ms" and str(x.get("date")) == dt]
        if len(h) != 1: fail(f"{row} ttft {dt}: {len(h)} matches")
        tt[dt] = int(h[0]["value"])
    tt_new = int(round(((rec["summary"].get("summ_8k") or {}).get("ttft_median_s") or 0) * 1000))
    mem = [x for x in d["measurements"] if x.get("metric") == "memory_gb"]
    memold = mem[0]["value"] if mem else None
    cav = (f"n=2 POINT-SET (2026-12-01, run {label}): a second boot of this exact card on the Spark, on llama.cpp "
           f"build 12035 (commit 4e910a86e), against the {' and '.join(dates)} 11866 point(s). Per task "
           f"(short summarise / long summarise / code / essay, tok/s): "
           + ", ".join(f"{t} {' / '.join(str(vals[t][x]) for x in dates)} / {r1(new[t])}" for t in TASKS)
           + f". Every task stays inside the 6.9 pct house bar (worst {worst:.2f} pct on {wt}; per-task "
           + ", ".join(f"{t} {task_sp[t]:.2f}" for t in TASKS)
           + f"), so the engine build change did NOT move this row - a llama.cpp row WITHOUT speculative "
             f"decoding is stable across 11866 -> 12035. This is the second and third evidence line for the control "
             f"that scopes the MTP drift note (first was gpt-oss-20b n=3, worst 5.55 pct). TTFT on the cold long "
             f"prompt: {' / '.join(str(tt[x]) for x in dates)} ms (11866) vs {tt_new} ms (12035). Prompt shape proven "
             f"the same: {pt['summ_1k']} and {pt['summ_8k']} prompt tokens this boot vs 634 / 4660 booked. "
             f"{memnote}Provenance: spark:~/lab/queue/results/{label}.json (sha16 {sha(rp)[:16]}).")
    print(f"BOOK {row}: worst {worst:.2f} pct on {wt}")
    if os.environ.get("DRY") == "1":
        print(cav); return cav
    apply(p, cav, row.split("-")[0].upper())
    return cav

book("qwen35-35b-a3b-bartowski-gguf-llamacpp", "wl189-q3535bm1", ["2026-10-27"],
     "Memory re-check: 27.9 GB booked, this boot 90 GiB MemAvailable at ready. ")
book("qwen3-0-coder-next-q4km-gguf-llamacpp-mac64", "wl189-qcodernm1", ["2026-10-27"],
     "Memory re-check on the biggest cached GGUF here: 48.5 GiB booked, this boot 70 GiB MemAvailable at ready. ")

# ---- C) the MTP row: the control is no longer one row
ROWM = "qwen38-27b-ggmlorg-gguf-llamacpp-mtp-spark"
pm = os.path.join(DATA, "setups", ROWM + ".json"); dm = json.load(open(pm))
LABS = "wl189-q3535bm1 / wl189-qcodernm1"
if any("CONTROL-EXTENDED" in c and "qcodernm1" in c for c in (dm.get("caveats") or [])):
    print("MTP row already extended")
else:
    if len(WORST) != 2: fail(f"both rows must book before C runs (got {list(WORST)})")
    w2 = max(WORST.values())
    cav = (f"CONTROL-EXTENDED (2026-12-01): the same-day control for the build-drift scope note on this row is no "
           f"longer a single row. Two MORE llama.cpp rows WITHOUT spec decode booted their exact card on build "
           f"12035 against their 27 Oct 11866 point: bartowski Qwen_Qwen3.5-35B-A3B Q4_K_M ({LABS.split(' / ')[0]}, "
           f"worst {WORST['qwen35-35b-a3b-bartowski-gguf-llamacpp']:.2f} pct) and Qwen3-Coder-Next Q4_K_M at 64K ctx "
           f"({LABS.split(' / ')[1]}, worst {WORST['qwen3-0-coder-next-q4km-gguf-llamacpp-mac64']:.2f} pct). Together "
           f"with gpt-oss-20b n=3 (worst 5.55 pct) that is THREE independent non-draft lineages - a 12 GB dense "
           f"MXFP4, a 21 GB MoE and a 46 GB 4-shard MoE - all inside the 6.9 pct bar (worst overall {max(5.55, w2):.2f} "
           f"pct). The 10.9-19.4 pct code-task split on THIS row therefore stays a draft-mtp-specific effect, not a "
           f"backend regression. Two caveats from the same run: the fourth planned control (unsloth Qwen3.8-Flash-Next "
           f"UD-IQ1_S) was ABORTED before it produced a number - it had been queued as weights-cached but was in fact "
           f"still downloading (the cached repo dir holds other quants), so it was stopped to protect the 98 pct-full "
           f"volume; it contributes no data and changes none of the counts above. Provenance: spark:~/lab/queue/results/"
           f"wl189-q3535bm1.json, wl189-qcodernm1.json, and "
           f"queue/results/wl189-qflashiq1s.json.aborted-wl220 (sha16 {sha(os.path.join(SRC,'wl189-q3535bm1.json'))[:16]} / "
           f"{sha(os.path.join(SRC,'wl189-qcodernm1.json'))[:16]}).")
    if os.environ.get("DRY") == "1":
        print(cav)
    else:
        apply(pm, cav, "MTP-CONTROL-EXTENDED")
print("SHAS", sha(pm)[:16])
print("WL220-DONE")
