#!/usr/bin/env python3
"""wl306c step 2: append the box measurements the engine importer does not model
(concurrency, prefill, memory footprint, vendor-shaped prose run).

Values are re-computed from the two result JSONs copied off the Spark in this run,
never from the handoff prose. Guards: unique ids, decode_agg must carry concurrency > 1
(SCHEMA.md), every appended row is provenance=box, and the row stays status=measured/tier=box.
"""
import json, os, statistics as st, sys

D = os.path.expanduser("~/.hermes/state/sr491")
SID = "glm-5-3-flash-exl3-2p5bpw-tensorfold-miaai"
RP = os.path.join(D, "repo/directory/data/setups", SID + ".json")
ours = json.load(open(os.path.join(D, "wl192/wl306-glm53-ours.json")))
mia = json.load(open(os.path.join(D, "wl192/wl306-glm53.json")))
row = json.load(open(RP))
if row["status"] != "measured":
    sys.exit("ABORT: row is not measured yet - run sr491_import_engine.py first")
if not row["engine"].get("image_digest"):
    sys.exit("ABORT: no digest pin on the row")

M = {m["metric"]: m for m in row["measurements"]}
base_method = row["measurements"][0]["method"]
if "wl192_engine.sh" in base_method:
    sys.exit("ABORT: unexpected method text (expected the wl306 prefix)")
RUNDATE = "2026-12-11"
c2, c4, ms = mia["conc_2"], mia["conc_4"], mia["mia_shape"]
if not c2["all_ge_10"]:
    sys.exit("ABORT: conc_2 all_ge_10 is false, the shipped claim text needs revising")
for k, want in (("conc_2", 2), ("conc_4", 4)):
    got = mia[k]["streams"]
    if len(got) != want:
        sys.exit(f"ABORT: {k} has {len(got)} streams, expected {want}")
    if abs(st.median([s["decode_tok_s"] for s in got]) - mia[k]["per_stream_median"]) > 1e-6:
        sys.exit(f"ABORT: {k} per_stream_median does not reproduce from the raw streams")
runs = ours["runs"]
pf = lambda kind: [r for r in runs if r["kind"] == kind]

def mk(i, metric, value, unit, conc, note, stat="median", n=3, rng=None):
    m = {"id": f"box-{RUNDATE}-wl192glm53exl3spark-{i:02d}", "metric": metric, "value": value,
         "unit": unit, "provenance": "box", "date": RUNDATE, "stat": stat, "n": n,
         "concurrency": conc, "method": base_method + "; " + note}
    if rng:
        m["range"] = rng
    return m

extra = [
    mk(7, "decode_per_stream", ms["median_decode"], "tok/s", 1,
       f"vendor-shaped prose run (their 43.7 single-stream claim), temp 0.7, n={len(ms['runs'])}, "
       f"TTFT {min(r['ttft_s'] for r in ms['runs'])}-{max(r['ttft_s'] for r in ms['runs'])} s",
       n=len(ms["runs"]), rng=[min(r["decode_tok_s"] for r in ms["runs"]), max(r["decode_tok_s"] for r in ms["runs"])]),
    mk(8, "decode_per_stream", c2["per_stream_median"], "tok/s", 2,
       "2 simultaneous streams, per-stream median of the two (their claim: 60 aggregate at 2 users)",
       n=len(c2["streams"])),
    mk(9, "decode_agg", c2["aggregate_tok_s"], "tok/s", 2,
       "2 simultaneous streams, summed tokens / summed wall", n=len(c2["streams"])),
    mk(10, "decode_per_stream", c4["per_stream_median"], "tok/s", 4,
       "4 simultaneous streams, per-stream median (their claim: 74.5 aggregate at 4 users)",
       n=len(c4["streams"])),
    mk(11, "decode_agg", c4["aggregate_tok_s"], "tok/s", 4,
       "4 simultaneous streams, summed tokens / summed wall", n=len(c4["streams"])),
    mk(12, "ttft_ms", int(round(st.median([s["ttft_s"] for s in c4["streams"]]) * 1000)), "ms", 4,
       f"time to first token at 4 streams, median of {len(c4['streams'])} "
       f"(range {min(s['ttft_s'] for s in c4['streams'])}-{max(s['ttft_s'] for s in c4['streams'])} s); "
       "the same effect is visible at 2 streams",
       n=len(c4["streams"])),
    mk(13, "prefill_tok_s", st.median([r["prefill_tok_s_approx"] for r in pf("summ_1k")]), "tok/s", 1,
       f"approximate, = prompt_tokens / ttft on a ~{pf('summ_1k')[0]['prompt_tokens']}-token prompt. "
       f"The vendor figure is 1,865 tok/s at a 32,794-token prompt, which we never sent, so this row is "
       f"NOT a pass/fail on their prefill claim", n=len(pf("summ_1k"))),
    mk(14, "prefill_tok_s", st.median([r["prefill_tok_s_approx"] for r in pf("summ_8k")]), "tok/s", 1,
       f"approximate, = prompt_tokens / ttft on a ~{pf('summ_8k')[0]['prompt_tokens']}-token prompt "
       f"(short of the vendor's 32K prompt length)", n=len(pf("summ_8k"))),
    mk(15, "memory_gb", round(121.7 - ours["mem_avail_start_gib"], 1), "GB", 1,
       f"resident footprint = box 121.7 GiB minus host MemAvailable {ours['mem_avail_start_gib']} GiB while "
       f"serving (engine's own line: 'model 100.36 GiB ... of 8.0 GiB left after a 4.5 GiB reserve'); "
       f"host MemAvailable measured 6.0 then 6.2-6.4 GiB across the run, and back to 120.1 GiB after "
       f"teardown. Single observation.", stat="median", n=1),
]
have = {m["id"] for m in row["measurements"]}
for m in extra:
    if m["id"] in have:
        sys.exit(f"ABORT: duplicate measurement id {m['id']}")
    if m["metric"] == "decode_agg" and (m["concurrency"] or 1) <= 1:
        sys.exit(f"ABORT: decode_agg row {m['id']} needs concurrency > 1 (SCHEMA.md)")
    have.add(m["id"])
row["measurements"] = row["measurements"] + extra
row["provenance_tier"] = "box"
row["updated"] = RUNDATE
json.dump(row, open(RP, "w"), indent=2, ensure_ascii=False)
open(RP, "a").write("\n")
back = json.load(open(RP))
assert len(back["measurements"]) == len(extra) + 6, f"expected 15 rows, got {len(back['measurements'])}"
assert {m["provenance"] for m in back["measurements"]} == {"box"}
print(f"appended {len(extra)} box rows -> {len(back['measurements'])} total")
for m in back["measurements"][6:]:
    print(" ", m["metric"], m["value"], m["unit"], "conc", m["concurrency"])
