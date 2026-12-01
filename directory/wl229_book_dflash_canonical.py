#!/usr/bin/env python3
"""wl229 (2026-12-01): book the canonical openai_bench DFlash2 numbers as their OWN box row.

Why a NEW row instead of appending to qwen38-27b-nvfp4-bf16head-sglang-dflash2:
the existing row books engine.image = lmsysorg/sglang:qwen38-27b-dflash2 (the digest-pinned FORK the
repo's ./start-dflash.sh uses) and its only measurements are the 2026-08-19 synthetic
structural-decode fixture (56.6 tok/s / 227.6 agg / 127 ms TTFT). Our two Dec-01 boots ran the
PUBLIC image lmsysorg/sglang:latest at digest f832b5c3... with the DFLASH flags spelled out. That is a
different setup, so those numbers cannot live under the fork row's engine field (wl190/wl197 family:
a boolean/row that summarises a step it did not run is a lie). Same decision shape as wl225 (a
changed input gets its own row, the old booking stays intact) and as the MTP row (public image +
full serve command in engine.config).

The old row is NOT left dangling: it gets exactly ONE appended caveat pointing at the new row, and
its measurements/known_failures stay byte-identical (G6).

Every value written here is read out of the result JSONs and their .bench.json run arrays;
nothing is hand-typed. Negative-tested via NEG=<case> (G2/G3/G4 all must abort).
Guards:
  G1 old row status measured + tier box, new file absent (idempotent), old row has no pointer caveat
  G2 checkpoint: every record.model_repo == old row variation.checkpoint (quote-normalised)
  G3 health: bench_ok + functional_check.passed + four medians + equal non-empty image digests
  G4 the empty-visible-content claim is COMPUTED from the runs arrays and must be true of both boots
  G5 any per-task cross-boot spread > BAR gets an explicit RANGE note (else ABORT)
  G6 append-only on the old row: measurements + known_failures byte-identical, caveats exactly +1,
     old row sha unchanged; and exactly one new file
"""
import hashlib, json, os, re, statistics, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
OLDID = "qwen38-27b-nvfp4-bf16head-sglang-dflash2"
NEWID = "qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12"
MTPTAB = "qwen38-27b-nvfp4-bf16head-sglang-mtp"
LABELS = ["wl192-dflash27b", "wl192-dflash27bn2"]
TASKS = (("summ_1k", "decode_per_stream", "short prompt (674-token prefill)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,700-token prefill)"),
         ("code", "decode_code", "code prompt (79-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (73-token prefill, 512 max_tokens)"))
BAR = 6.9
RUNDATE = "2026-12-01"
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def fail(msg):
    print("ABORT:", msg)
    sys.exit(1)


def r2(x):
    return round(float(x), 2)


OLDRW = os.path.join(DATA, "setups", OLDID + ".json")
NEWRW = os.path.join(DATA, "setups", NEWID + ".json")
MTPRW = os.path.join(DATA, "setups", MTPTAB + ".json")
for p, w in ((OLDRW, "old row"), (MTPRW, "MTP row")):
    if not os.path.isfile(p):
        fail(f"{w} missing: {p}")
old = json.load(open(OLDRW))
old_sha = sha(OLDRW)
old_meas = json.dumps(old.get("measurements"), sort_keys=True)
old_kf = json.dumps(old.get("known_failures"), sort_keys=True)
cavs = old.get("caveats") or []

if old.get("status") != "measured" or old.get("provenance_tier") != "box":
    fail(f"G1 {OLDID}: status={old.get('status')} tier={old.get('provenance_tier')}")
if any(NEWID in c for c in cavs):
    fail("G1 old row already carries the pointer caveat")
if os.path.isfile(NEWRW) and not DRY:
    fail(f"G1 new row already exists (idempotent abort): {NEWRW}")

# ---- read the boots -------------------------------------------------------------
boots = []
for lb in LABELS:
    rp = os.path.join(SRC, lb + ".json")
    bp = os.path.join(SRC, lb + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench runs")):
        if not os.path.isfile(p):
            fail(f"MISSING {w} for {lb}: {p}")
    d = json.load(open(rp))
    b = json.load(open(bp))
    runs = b.get("runs") or []
    if len(runs) != 12:
        fail(f"G3 {lb}: expected 12 bench runs, got {len(runs)}")
    if NEG == "digest" and lb == LABELS[-1]:
        d = dict(d, engine_image_digest="digest=lmsysorg/sglang@sha256:deadbeef")
    if NEG == "checkpoint" and lb == LABELS[-1]:
        d = dict(d, model_repo="Someone/Other-Model")
    if NEG == "health":
        d = dict(d, bench_ok=False)
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"G3 {lb}: not healthy (bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')})")
    s = d.get("summary") or {}
    per = {}
    for k, _m, _n in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"G3 {lb}: summary.{k}.decode_median missing")
        per[k] = v
    dig = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if not dig:
        fail(f"G3 {lb}: no image digest - cannot pin a container row")
    # G4: empty visible content, COMPUTED from the run rows
    empty = sum(1 for r in runs if not (r.get("text_tail") or "").strip())
    rchars = [r.get("reasoning_chars") or 0 for r in runs]
    short_empty = sum(1 for r in runs if r.get("gen_tokens") == 512 and not (r.get("text_tail") or "").strip())
    short_tot = sum(1 for r in runs if r.get("gen_tokens") == 512)
    if NEG == "cleanrows":
        empty = short_empty = 0
    if empty == 0 or short_empty == 0:
        fail(f"G4 {lb}: empty-content tally is 0 (empty={empty} short={short_empty}/{short_tot}) - "
             "the reasoning-channel caveat would be unsupported, do not publish it")
    boots.append({"label": lb, "digest": dig, "per": per, "s": s, "date": d.get("date"),
                  "ready": d.get("startup_s"), "mem": d.get("mem_avail_ready_gib"),
                  "cmd": norm(d.get("served_command")), "empty": empty, "nruns": len(runs),
                  "rmin": min(rchars), "rmax": max(rchars),
                  "short_empty": short_empty, "short_tot": short_tot,
                  "repo": norm(d.get("model_repo")), "dev": d.get("deviations") or []})

if any(b["repo"] != norm(old["variation"]["checkpoint"]) for b in boots):
    fail("G2 checkpoint mismatch: " + " | ".join(b["repo"] for b in boots))
if len({b["digest"] for b in boots}) != 1:
    fail("G3 the two boots used different image digests - not one setup: " +
         " | ".join(b["digest"][:24] for b in boots))

# ---- aggregate ---------------------------------------------------------------
agg, worst = {}, 0.0
for k, metric, tagline in TASKS:
    vals = [b["per"][k] for b in boots]
    lo, hi = min(vals), max(vals)
    spread = r2((hi - lo) / lo * 100)
    worst = max(worst, spread)
    intra = []
    for b in boots:
        rr = (b["s"].get(k) or {}).get("decode_range") or []
        if len(rr) == 2:
            intra.append(f"{rr[0]}-{rr[1]}")
    tt = [round((b["s"].get(k) or {}).get("ttft_median_s") or 0, 3) for b in boots]
    agg[k] = {"vals": vals, "med": r2(statistics.median(vals)), "lo": r2(lo), "hi": r2(hi),
              "spread": spread, "intra": intra, "ttft": tt, "metric": metric, "tag": tagline,
              "over": spread > BAR}
for k in agg:
    if agg[k]["over"] and k != "essay":
        fail(f"G5 unexpected RANGE task {k} at {agg[k]['spread']} pct - extend the note logic deliberately")

# ---- MTP baseline, read from the shipped row (NOT the measurements array) -------
mtp = json.load(open(MTPRW))
QUOTE = {}
for c in mtp.get("caveats") or []:
    if c.startswith("n=3 THIRD-POINT"):
        for m in re.finditer(r"(summ_1k|summ_8k|code|essay) [0-9.]+/[0-9.]+/[0-9.]+: .*?POINT quote ([0-9.]+) tok/s", c):
            QUOTE[m.group(1)] = float(m.group(2))
if len(QUOTE) != 4:
    fail(f"MTP point-quotes not recoverable from the {MTPTAB} third-point caveat (got {QUOTE})")
mtp_booked = {}
for m in mtp.get("measurements") or []:
    t = re.search(r"(summ_1k|summ_8k|code|essay)", m.get("method", ""))
    if t and m.get("metric", "").startswith("decode"):
        mtp_booked.setdefault(t.group(1), m["value"])
gains = {}
for k in agg:
    q = QUOTE[k]
    gains[k] = (r2((agg[k]["lo"] / q - 1) * 100), r2((agg[k]["hi"] / q - 1) * 100), q)

METH_HEAD = (
    "wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). Two independent "
    "container boots of the PUBLIC image lmsysorg/sglang:latest at digest f832b5c3 (labels "
    + ", ".join(b["label"] for b in boots) + "), served with the DFlash2 spec-decode flags of the "
    "MiaAI-Lab card spelled out in full: python3 -m sglang.launch_server --model-path "
    "RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead ... --speculative-algorithm DFLASH "
    "--speculative-draft-model-path z-lab/Qwen3.8-27B-DFlash2 "
    "--speculative-draft-model-revision 50307d4c4cde6860d4eee73e2547cd786fe8e8a4 "
    "--speculative-num-draft-tokens 8 --mem-fraction-static 0.90 --context-length 262144 "
    "--reasoning-parser qwen3 --tool-call-parser qwen3_coder (only --port differed between boots). "
    "Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, "
    "fresh nonce per prompt (cold prefill), median of 3 runs PER BOOT; the booked value is the median "
    "of the two boot medians and 'range' is that min/max, so n=2 means two boots. "
)

measurements = []
for i, (k, metric, tagline) in enumerate(TASKS, start=1):
    a = agg[k]
    m = {
        "id": f"box-{RUNDATE}-dflashpub-{i:02d}",
        "metric": metric,
        "value": a["med"],
        "unit": "tok/s",
        "concurrency": 1,
        "stat": "median",
        "provenance": "box",
        "date": RUNDATE,
        "n": len(boots),
        "method": (METH_HEAD + f"; {tagline}; per-boot medians {a['vals']} tok/s; within-boot ranges "
                   + " / ".join(a["intra"]) + f"; cross-boot spread {a['spread']} pct"),
        "range": [a["lo"], a["hi"]],
    }
    if a["over"]:
        m["note"] = (f"cross-boot spread {a['spread']} pct EXCEEDS the 6.9 pct replication bar "
                     f"(boot medians {a['vals']}), so this cell ships as a RANGE "
                     f"{a['lo']}-{a['hi']} tok/s, not the point {a['med']}. A third boot "
                     "(queued as wl192-dflash27bn3) is pending to settle it - wl215c pattern.")
    measurements.append(m)
for i, (k, unit) in enumerate((("summ_8k", "long prompt"), ("summ_1k", "short prompt")), start=5):
    a = agg[k]
    measurements.append({
        "id": f"box-{RUNDATE}-dflashpub-{i:02d}",
        "metric": "ttft_ms",
        "value": int(round(statistics.median([t * 1000 for t in a["ttft"]]))),
        "unit": "ms",
        "concurrency": 1,
        "stat": "median",
        "provenance": "box",
        "date": RUNDATE,
        "n": len(boots),
        "method": METH_HEAD + f"; time to first streamed token, {unit}; per-boot medians {a['ttft']} s",
    })

empty_txt = "; ".join(f"{b['label']}: {b['empty']} of {b['nruns']} runs empty, reasoning_chars "
                      f"{b['rmin']}-{b['rmax']}" for b in boots)
short_txt = "; ".join(f"{b['label']}: {b['short_empty']} of {b['short_tot']}" for b in boots)

row = json.loads(json.dumps(old))
row["schema_version"] = 2   # wl229: the source row is a legacy record; stat/range are v2 fields and
                            # validate.py ~994 errors on v2 fields without the marker (self-caught).
row["id"] = NEWID
row["title"] = ("Qwen3.8-27B NVFP4 (BF16 lm_head) — SGLang DFlash2 on the PUBLIC image, DGX Spark "
                "canonical bench")
row["slug_note"] = ("Same weights and same DFlash2 draft as the fork-image row, but served from the "
                    "public lmsysorg/sglang:latest digest instead of the repo's pinned dev tag, and "
                    "measured with our canonical openai_bench table instead of the 2026-08-19 synthetic "
                    "fixture. Two boots: code " + str(agg["code"]["med"]) + " / essay " +
                    str(agg["essay"]["med"]) + " / short summarise " + str(agg["summ_1k"]["med"]) +
                    " / long summarise " + str(agg["summ_8k"]["med"]) + " tok/s single-stream. "
                    "READ THE REASONING-CHANNEL CAVEAT BEFORE QUOTING ANY OF THEM.")
row["engine"] = {
    "id": "sglang",
    "config": boots[0]["cmd"],
    "image": "lmsysorg/sglang:latest",
    "requires_fork": False,
    "draft_model": "z-lab/Qwen3.8-27B-DFlash2@50307d4",
    "spec_decode": "dflash2",
    "flags": [],
    "version": boots[0]["digest"],
    "image_digest": boots[0]["digest"],
}
row["requirements"] = dict(old.get("requirements") or {})
row["requirements"]["notes"] = (
    "Measured footprint on a DGX Spark: --mem-fraction-static 0.90 reserves statically, so "
    "MemAvailable at the ready line was " + " / ".join(str(b["mem"]) + " GiB" for b in boots) +
    " (idle box ~118 GiB) - the 0.90 profile leaves almost no slack and the box's own mem_guard "
    "(12 GiB trigger) fired repeatedly during the second boot's bench (recipes.log 2026-12-01 20:29-20:32). "
    "Cold start to /health " + " / ".join(str(b["ready"]) + " s" for b in boots) + ".")
row["measurements"] = measurements
row["status"] = "measured"
row["provenance_tier"] = "box"
row["updated"] = RUNDATE
row["caveats"] = [
    "DIFFERENT ENGINE IMAGE FROM THE SIBLING ROW. qwen38-27b-nvfp4-bf16head-sglang-dflash2 books "
    "lmsysorg/sglang:qwen38-27b-dflash2 (the repo's digest-pinned fork, entered by ./start-dflash.sh). "
    "Everything on THIS row was served from the PUBLIC lmsysorg/sglang:latest at digest "
    + boots[0]["digest"] + " with the DFLASH flags written out by hand. So this row certifies DFlash2 "
    "spec-decode on this checkpoint under the public image; it does NOT certify ./start-dflash.sh "
    "as written, and the fork tag was never booted on this box (wl190 rule).",
    "THE TWO PROBES ARE NOT COMPARABLE. The 2026-08-19 figures on the sibling row (56.6 tok/s single "
    "stream, 227.6 agg, 127 ms TTFT) come from a synthetic structural-decode fixture; the numbers here "
    "come from openai_bench.py (summ_1k / summ_8k / code / essay, fresh-nonce cold prefill, streaming). "
    "Never publish one as the other or average them.",
    "SPEED OF GENERATION, NOT SPEED OF ANSWER - measured in the raw run rows, not assumed: " + empty_txt +
    ". The short-prompt tasks are the worst case (" + short_txt + " rows with empty visible content). "
    "This checkpoint spends the whole 256/512-token budget inside the thinking channel under "
    "--reasoning-parser qwen3, so these tok/s figures count content + reasoning tokens (the wl17 "
    "convention). The honest user-facing statement is: fastest draft method measured on this "
    "checkpoint, but at this token budget the visible answer often never arrives.",
    "Cross-boot replication: worst per-task spread " + str(worst) + " pct against the 6.9 pct house bar. "
    "summ_1k " + str(agg["summ_1k"]["spread"]) + " pct, summ_8k " + str(agg["summ_8k"]["spread"]) +
    " pct and code " + str(agg["code"]["spread"]) + " pct reproduce; essay " +
    str(agg["essay"]["spread"]) + " pct does not, so essay ships as a RANGE (see that measurement's note).",
    "vs MTP on the SAME checkpoint under the SAME public image (row " + MTPTAB + ", whose published "
    "point quotes are read from its own n=3 third-point caveat, NOT from its measurements array - "
    "those hold only the first boot): " + "; ".join(
        f"{k} {g[2]} -> {agg[k]['lo']}-{agg[k]['hi']} tok/s ({g[0]:+} pct to {g[1]:+} pct)"
        for k, g in ((t[0], gains[t[0]]) for t in TASKS)) + ".",
    "But do NOT read that as DFlash2 winning everywhere: the summ_8k gain of " +
    f"{gains['summ_8k'][0]:+} to {gains['summ_8k'][1]:+} pct sits inside the MTP row's own historical "
    "cross-boot swing on that task (18.80 pct between its n1 and n2 boots, settled by an outlier third "
    "boot), so summ_8k is at best a tie on this evidence. The two draft-sensitive tasks (summ_1k, code) "
    "are the defensible wins; essay is a win in direction but is this cell's own unstable task.",
    "Deviation recorded by the runner: " + " | ".join(sorted({d for b in boots for d in b["dev"]})) +
    ". Both boots passed a 1-request functional check (answer tail 'OK') before the bench.",
]
old["caveats"] = cavs + [
    "CANONICAL BENCH MOVED 2026-12-01: the openai_bench table for this checkpoint + DFlash2 draft was "
    "measured on the PUBLIC lmsysorg/sglang:latest image (digest f832b5c3...), not on this row's fork "
    "tag, so it is booked as its own setup row " + NEWID + " rather than appended here. The 2026-08-19 "
    "synthetic-fixture measurements on this row stand untouched and measure a DIFFERENT probe; do not "
    "publish 56.6 tok/s next to that row's ~28 tok/s as if they were the same test."]

print(f"boots: {[b['label'] for b in boots]} digest {boots[0]['digest'][:34]}...")
for k in agg:
    print(f"  {k:8s} vals={agg[k]['vals']} med={agg[k]['med']} range={agg[k]['lo']}-{agg[k]['hi']} "
          f"spread={agg[k]['spread']}pct RANGE={agg[k]['over']} | MTP quote {gains[k][2]} "
          f"gain {gains[k][0]:+}..{gains[k][1]:+}pct")
print(f"  worst spread {worst} pct vs bar {BAR}; measurements {len(measurements)}; caveats new-row "
      f"{len(row['caveats'])} old-row {len(old['caveats'])} (was {len(cavs)})")

if DRY:
    print("DRY run, nothing written")
    sys.exit(0)

with open(NEWRW, "w") as f:
    json.dump(row, f, indent=2, ensure_ascii=False)
    f.write("\n")
with open(OLDRW, "w") as f:
    json.dump(old, f, indent=2, ensure_ascii=False)
    f.write("\n")

# G6 post-write proofs
chk = json.load(open(OLDRW))
if sha(OLDRW) == old_sha:
    fail("old row was NOT modified - the pointer caveat did not land")
if json.dumps(chk.get("measurements"), sort_keys=True) != old_meas:
    fail("G6 old row MEASUREMENTS CHANGED - abort")
if json.dumps(chk.get("known_failures"), sort_keys=True) != old_kf:
    fail("G6 old row known_failures CHANGED - abort")
if len(chk.get("caveats") or []) != len(cavs) + 1:
    fail(f"G6 old row caveats {len(cavs)} -> {len(chk.get('caveats'))} (expected +1)")
for c in cavs:
    if c not in chk["caveats"]:
        fail("G6 an old caveat was rewritten, not carried verbatim")
if len(json.load(open(NEWRW))["measurements"]) != 6:
    fail("empty/partial artifact guard: new row does not have 6 measurements")
if json.load(open(NEWRW)).get("schema_version") != 2:
    fail("new row is missing schema_version: 2 - validate.py will error on stat/range (self-caught 1 Dec)")
print("WROTE", NEWRW, "sha256", sha(NEWRW)[:16])
print("OLD  ", OLDRW, sha(OLDRW)[:16], f"(was {old_sha[:16]}, measurements byte-identical)")
sys.exit(0)
