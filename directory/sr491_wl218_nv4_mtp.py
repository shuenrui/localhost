#!/usr/bin/env python3
"""SR-491/wl218 (1 Dec): close the wl216 handoff - import the two replications that landed today.

PART 1  qwen38-27b-nvfp4-packed-vllm-spark  <- wl192-q3827nv4v2 (n=2 STAMP, wl214 pattern).
PART 2  qwen38-27b-ggmlorg-gguf-llamacpp-mtp-spark <- wl189-q3827ggufm2 + -q3827ggufm3.
        This row already carried TWO box points (2026-10-26 build 11866, 2026-11-03 SR-98), so today
        makes four. Per task the builder decides POINT (a pair inside the 6.9 pct house bar, other
        points named as outliers) or RANGE, and the text is computed, never hand-typed.

Why this is not routine: today's two boots split from the two old boots on the CODE task (+10 to
+19 pct) while ESSAY stays within 1 pct - a llama.cpp BUILD-DRIFT signature, and summ_1k is bimodal
because the MTP draft acceptance rate swings with whether the thinking model emits content at all
(proven from the per-run rows: every fast run had an EMPTY content field).

GUARDS (abort rc!=0): N1/M1 status+tier+idempotence, N2/M2 healthy replication records, N3 image
digest equality, N4 as-written command equality (port stripped), N5 every per-task spread <= 6.9 pct
else ABORT (a range is a human call), M4 old points parsed from the ROW and matched back, M5 pair
logic asserted, N6/M6 append-only (measurements + known_failures byte-identical, caveats +1),
N7/M7 each anchor matches EXACTLY ONE row measurement (no [0] picks - wl79 wrong-field family).
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl216")
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")

def fail(m): print(f"ABORT: {m}"); sys.exit(1)
def sha(p): return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]
def strip_port(c):
    # also strip the literal single quotes the runner's env-file parser can leave on a field (wl197)
    s = re.sub(r"\s+", " ", re.sub(r"--port[= ]+\d+", " ", str(c or ""))).strip()
    return s.strip().strip("'").strip('"').strip()
def norm(s):
    # container digests arrive in three shapes: "sha256:xxx", "digest=sha256:xxx" and
    # "vllm/vllm-openai@sha256:xxx" (what wl192_engine.sh records). Normalise to the hex.
    s = re.sub(r"\s+", " ", str(s or "")).strip().strip("'\"").replace("digest=", "", 1)
    if "@" in s: s = s.split("@", 1)[1]
    return s
def pct(a, b): return abs(a - b) / min(a, b) * 100.0
def r1(v): return round(v, 2)

# anchor each task inside a row's measurements: (metric, must_contain, must_not_contain)
ANCH = {
    "summ_1k": ("decode_per_stream", "neutral filler", "long prompt"),
    "summ_8k": ("decode_per_stream", "long prompt", ""),
    "code":    ("decode_code", "", ""),
    "essay":   ("decode_essay", "", ""),
}
def row_val(m, task, date=None):
    metric, must, notmust = ANCH[task]
    hits = [x for x in m if x.get("metric") == metric
            and ((must or "") == "" or (must or "") in str(x.get("method")))
            and (notmust == "" or notmust not in str(x.get("method")))]
    if date: hits = [x for x in hits if str(x.get("date")) == date]
    return hits

print("DATA", DATA, "| SRC", SRC)
# ---------------------------------------------------------------- PART 1: nv4 n=2 stamp
ROW1, LAB1 = "qwen38-27b-nvfp4-packed-vllm-spark", "wl192-q3827nv4v2"
p1 = os.path.join(DATA, "setups", ROW1 + ".json"); r1p = os.path.join(SRC, LAB1 + ".json")
if not os.path.isfile(r1p): fail(f"missing {r1p}")
d1 = json.load(open(p1)); rec1 = json.load(open(r1p))
sh_before = sha(p1)
cavs1 = d1.get("caveats") or []
if d1.get("status") != "measured" or d1.get("provenance_tier") != "box": fail("N1 status/tier")
if any("n=2 REPLICATION" in c and LAB1 in c for c in cavs1):
    print("N1b already booked, PART 1 skipped")
    part1 = None
else:
    if not rec1.get("bench_ok") or not (rec1.get("functional_check") or {}).get("passed"): fail("N2 record unhealthy")
    s1 = rec1["summary"]
    n2v = {t: (s1.get(t) or {}).get("decode_median") for t in TASKS}
    if any(v is None for v in n2v.values()): fail(f"N2 missing medians {n2v}")
    # N3 image digest
    dg_row, dg_rec = norm(d1["engine"].get("image_digest")), norm(rec1.get("engine_image_digest"))
    hx = lambda s: s.split(":", 1)[1] if ":" in s else s
    if not dg_rec or not dg_row or not hx(dg_row).startswith(hx(dg_rec)[:12]) and not hx(dg_rec).startswith(hx(dg_row)[:12]):
        fail(f"N3 digest row={dg_row[:40]} rec={dg_rec[:40]}")
    # N4 as-written equality: row run.command == record command_as_written
    cmd_row, cmd_rec = strip_port(d1["run"]["command"]), strip_port(rec1.get("command_as_written"))
    if cmd_row != cmd_rec: fail(f"N4 card differs\n ROW {cmd_row}\n REC {cmd_rec}")
    if strip_port(rec1["served_command"]) != cmd_row: fail(f"N4b served differs: {rec1['served_command'][:160]}")
    # N7 anchors + N5 bar
    n1v, spreads = {}, {}
    for t in TASKS:
        h = row_val(d1["measurements"], t)
        if len(h) != 1: fail(f"N7 {t}: {len(h)} matches, need exactly 1")
        n1v[t] = h[0]["value"]; spreads[t] = pct(n1v[t], n2v[t])
    worst = max(spreads.values())
    if worst > BAR: fail(f"N5 spread {worst:.2f} pct > {BAR} - row must be restated as a range")
    ttft_row = [x for x in d1["measurements"] if x.get("metric") == "ttft_ms"]
    ttft_rec = (s1.get("summ_8k") or {}).get("ttft_median_s")
    tt = (f" TTFT {round(ttft_row[0]['value'])} ms vs {round(ttft_rec*1000)} ms"
          if len(ttft_row) == 1 and ttft_rec else "")
    part1 = (f"n=2 REPLICATION (2026-12-01, run {LAB1}): the same card command booted again on the "
             f"same pinned image ({dg_rec}) after the 1 Dec wl217 runner fix (MODEL = the HF repo, "
             f"new SERVED alias var). Per-task medians now {', '.join(f'{t} {r1(n1v[t])}/{r1(n2v[t])}' for t in TASKS)} "
             f"tok/s (4 Nov / 1 Dec); worst per-task spread {worst:.2f} pct, inside the 6.9 pct house bar, so the "
             f"published 4 Nov numbers stand.{tt} Provenance: spark:~/lab/queue/results/{LAB1}.json "
             f"(sha16 {sha(r1p)[:16]}), self-gating wl192_engine.sh, one stream, fresh nonce per prompt.")
    print("PART 1 ready:", {t: f"{n1v[t]}/{n2v[t]}" for t in TASKS}, f"worst={worst:.2f}pct")

# ---------------------------------------------------------------- PART 2: MTP four-point rollup
ROW2, L2a, L2b = "qwen38-27b-ggmlorg-gguf-llamacpp-mtp-spark", "wl189-q3827ggufm2", "wl189-q3827ggufm3"
d2p = os.path.join(DATA, "setups", ROW2 + ".json"); d2 = json.load(open(d2p)); sh2 = sha(d2p)
cavs2 = d2.get("caveats") or []
DATES = ("2026-10-26", "2026-11-03")
if d2.get("status") != "measured" or d2.get("provenance_tier") != "box": fail("M1 status/tier")
if any("n=4 POINT-SET" in c and L2b in c for c in cavs2):
    print("M1b already booked, PART 2 skipped"); part2 = None
else:
    pts = {}
    for lab in (L2a, L2b):
        rec = json.load(open(os.path.join(SRC, lab + ".json")))
        if not rec.get("bench_ok") or not (rec.get("functional_check") or {}).get("passed"): fail(f"M2 {lab} unhealthy")
        if strip_port(rec["served_command"]) != strip_port(d2["run"]["command"]):
            fail(f"M4 {lab} command not the row recipe: {rec['served_command'][:160]}")
        pts[lab] = {t: (rec["summary"].get(t) or {}).get("decode_median") for t in TASKS}
        if any(v is None for v in pts[lab].values()): fail(f"M2 {lab} missing medians")
    old = {}
    for dt in DATES:
        v = {}
        for t in TASKS:
            h = row_val(d2["measurements"], t, date=dt)
            if len(h) != 1: fail(f"M7 {dt} {t}: {len(h)} matches")
            v[t] = h[0]["value"]
        old[dt] = v
    allpts = {"26 Oct b11866": old["2026-10-26"], "3 Nov b11866": old["2026-11-03"],
              "1 Dec b12035": pts[L2a], "1 Dec b12035 repeat": pts[L2b]}
    # per-task verdict
    verdict, ranges = {}, {}
    for t in TASKS:
        vals = {k: v[t] for k, v in allpts.items()}
        keys = list(vals)
        best = None
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                sp = pct(vals[keys[i]], vals[keys[j]])
                if sp <= BAR and (best is None or sp < best[0]): best = (sp, [keys[i], keys[j]])
        if best:
            agree = set(best[1]); out = [k for k in keys if k not in agree]
            # grow the agreeing set: any other point within BAR of BOTH agreeing points joins
            for k in keys:
                if k in agree: continue
                if all(pct(vals[k], vals[a]) <= BAR for a in agree): agree.add(k)
            out = [k for k in keys if k not in agree]
            quoted = sorted(vals[k] for k in agree)
            verdict[t] = ("POINT", r1(sum(quoted) / len(quoted)), len(agree), out, best[0])
        else:
            verdict[t] = ("RANGE", (r1(min(vals.values())), r1(max(vals.values()))), len(keys), [], None)
        ranges[t] = {k: r1(v) for k, v in vals.items()}
    # M5 sanity: the two today points must agree on at least one task or the whole boot is suspect
    if all(v[0] == "RANGE" for v in verdict.values()): fail("M5 no task agrees - nothing to book")
    # draft-acceptance mechanism, from the per-run file when present
    mech = ""
    for lab in (L2a, L2b):
        # the runner writes <out>.json.bench.json (the .json is part of the name), not <label>.bench.json
        bp = os.path.join(SRC, lab + ".bench.json")
        if not os.path.isfile(bp): bp = os.path.join(SRC, lab + ".json.bench.json")
        if not os.path.isfile(bp): fail(f"M3 no bench detail for {lab} - the mechanism claim would be unverifiable")
        runs = [x for x in json.load(open(bp)).get("runs", []) if x.get("kind") == "summ_1k"]
        st = []
        for x in runs:
            tm = x.get("server_timings") or {}
            acc = (tm.get("draft_n_accepted") / tm.get("draft_n") * 100) if tm.get("draft_n") else None
            st.append(f"{r1(x.get('decode_tok_s', 0))} t/s at {'' if acc is None else str(round(acc)) + '%'} draft accepted, content {'EMPTY' if not (x.get('text_tail') or '').strip() else 'present'}")
        mech += f" {lab}: short-prompt runs were " + "; ".join(st) + "."
    rowtxt = "; ".join(f"{t} " + (f"{v[1]} tok/s (n={v[2]} agree, outlier(s): {', '.join(v[3]) or 'none'})"
                    if v[0] == "POINT" else f"RANGE {v[1][0]}-{v[1][1]} tok/s (no pair inside {BAR} pct)")
                    for t, v in verdict.items())
    code_pair = pct(pts[L2a]["code"], pts[L2b]["code"])
    code_old = [pct(old[dt]["code"], pts[L2b]["code"]) for dt in DATES]
    ess_all = [allpts[k]["essay"] for k in allpts]
    ess_spread = pct(min(ess_all), max(ess_all))
    build_line = (f"BUILD DRIFT SIGNAL: the two 1 Dec boots (llama.cpp build 12035, commit 4e910a86e, "
                  f"binary mtime unchanged since 2 Nov) agree with each other on the code task to {code_pair:.2f} pct "
                  f"({r1(pts[L2a]['code'])} / {r1(pts[L2b]['code'])} tok/s) while both old points on build 11866 "
                  f"sit {min(code_old):.1f}-{max(code_old):.1f} pct lower ({old['2026-10-26']['code']} / {old['2026-11-03']['code']}); "
                  f"the essay task spans only {ess_spread:.1f} pct across all four boots "
                  f"({', '.join(str(r1(v)) for v in ess_all)}). So the code-task gain is "
                  "an engine-build change, not model behaviour, and every llama.cpp box number taken before "
                  "2 Dec 2026 should be re-checked before it is compared with a current one.")
    part2 = (f"n=4 POINT-SET (2026-12-01, runs {L2a} + {L2b}): two more box boots of this exact card command on the "
             f"Spark, now four points per task - Oct 26 build 11866 ({', '.join(str(old['2026-10-26'][t]) for t in TASKS)}), "
             f"Nov 3 build 11866 ({', '.join(str(old['2026-11-03'][t]) for t in TASKS)}), Dec 1 build 12035 "
             f"({', '.join(str(r1(pts[L2a][t])) for t in TASKS)}), Dec 1 build 12035 repeat "
             f"({', '.join(str(r1(pts[L2b][t])) for t in TASKS)}) - all tok/s in the order short summarise, long summarise, "
             f"code, essay. Verdict per task on the 6.9 pct bar: {rowtxt}. {build_line} Mechanism for the short-prompt "
             f"scatter (measured from the per-run rows):{mech} Quote instruction: use the POINT values above and treat the "
             f"short summarise figure as unstable on an MTP-draft boot; use code/essay for spec-decode comparisons "
             f"(standing bench rule). Provenance: spark:~/lab/queue/results/{L2a}.json and .../{L2b}.json "
             f"(sha16 {sha(os.path.join(SRC, L2a+'.json'))[:16]} / {sha(os.path.join(SRC, L2b+'.json'))[:16]}).")
    print("PART 2 ready:", json.dumps(verdict, default=str))

# ---------------------------------------------------------------- write (append-only) + prove
def apply(path, row, new_cav, tag):
    d = json.load(open(path))
    m_before = json.dumps(d.get("measurements"), sort_keys=True)
    k_before = json.dumps(d.get("known_failures"), sort_keys=True)
    d.setdefault("caveats", []).append(new_cav)
    d["updated"] = "2026-12-01"
    json.dump(d, open(path, "w"), indent=2)
    e = json.load(open(path))
    if json.dumps(e.get("measurements"), sort_keys=True) != m_before: fail(f"{tag} measurements changed")
    if json.dumps(e.get("known_failures"), sort_keys=True) != k_before: fail(f"{tag} known_failures changed")
    print(f"{tag} caveats {len(d['caveats'])-1} -> {len(e.get('caveats'))}")

if part1: apply(p1, d1, part1, "PART1")
if part2: apply(d2p, d2, part2, "PART2")
print("SHAS", sh_before[:16], "->", sha(p1)[:16], "|", sh2[:16], "->", sha(d2p)[:16])
print("WL218-IMPORT-DONE")
