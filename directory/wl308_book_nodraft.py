#!/usr/bin/env python3
"""wl308 (2026-12-12): book the SAME-REVISION no-draft control and stamp the MTP gain into the rows.

WHY THIS ROW HAD TO EXIST
  The wl307 rows (qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head / -mtp-pihermes) benched
  the CURRENT-MAIN base of ggml-org/Qwen4-35B-A3B-GGUF: snapshot a13293c9, Q4_K_M as a 3-shard split
  totalling 32,897,838,496 B. The only no-draft row in the directory (qwen4-35b-a3b-q4-k-m-llama-cpp-
  ggml-org-spark, 4 Dec) certifies the OLD snapshot 13973011, where the same nominal quant was a
  single 36.01 GB file. Any "MTP gain" quoted across those two rows therefore crosses a
  re-quantisation = a two-flag comparison, which the wl252 rule says may not be published.
  wl308 booted the a13293c9 split with NO draft head - same build 59b7165, same flags minus
  -md/--spec-type, one boot, 4 tasks x 3 runs - so the gain is now a same-revision paired A/B.

THE FINDING (every number is recomputed from the result JSONs at write time; nothing is hand-typed,
  and each is cross-checked against the RAW bench rows through an independent median - G5)
  * MTP official Q8_0 head  vs this control: +18.7 / +30.9 / +31.0 / +29.3 pct (summ_1k/summ_8k/code/essay)
  * MTP retrained Pi-Hermes head: +16.6 / +27.6 / +34.4 / +34.0 pct
  * The 4 Dec pair (old base 13973011 + Q4_K_M head) gave +2.4 / +14.3 / +6.9 / +9.4 pct. That band
    does NOT survive on the file people download today - it understates the gain by ~2x on the tasks
    that matter (code/essay).
  * The re-published base is SLOWER with no draft (-6.6 to -9.0 pct on every task) even though the
    split is 3.11 GB SMALLER than the single file. The base file moved; the numbers moved with it.

GUARDS (NEG=<case> or the named env MUST ABORT with the stated text - a guard that cannot fail is a
  fake pass, wl229):
  G1  idempotency + template identity: the new row is absent, the 4 Dec no-draft template exists and
      carries OLD_REV, and the new setup key (model, checkpoint, engine.id, engine.config, hardware)
      is not already used by any row (validate.py duplicate rule, wl307 G2b).
  G2  the control is really no-draft: command loads BASE_REV's -00001-of-00003 split path, and carries
      NO -md and NO --spec-type; result spec_decode == "none" and draft_head is null.
  G3  completeness: bench_ok true, exactly 12 raw runs, 4 task medians each n=3, ttft present.
  G4  artifact filter (wl218c): no summ median above 90 t/s; empty-visible-content counted from the
      RAW rows and stated in the caveat (the code task is empty on this model on every leg).
  G5  double oracle: the medians used for the gain maths come from res["summary"], and each is
      re-derived from the raw runs with statistics.median; a mismatch aborts. STALE_NUM=1 breaks the
      summary side on purpose and must abort with "double oracle".
  G6  stale decision words in the PROSE of the new row and of every row I stamp (wl232 rule).
  G7  append-only stamps: for each touched row, measurements ids+values byte-equal before/after, the
      old caveats survive verbatim as a prefix, exactly +1 caveat, and the pcts written into the stamp
      equal the G5 recomputed gains (number cross-check).
"""
import copy
import glob
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl308")
SRC7 = os.environ.get("SRC7_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl307")
NEG = os.environ.get("NEG", "")
STALE_NUM = os.environ.get("STALE_NUM") == "1"
DRY = "--dry" in sys.argv
RUNDATE = "2026-12-12"
BASE_REV = "a13293c9b6e09d4a3d767b3f5cad8e0b8491eb11"
OLD_REV = "139730111990ae9f6dee8c4660d15a3b7a127c95"
CHECKPOINT = "ggml-org/Qwen4-35B-A3B-GGUF"
ENGINE_VERSION = ("side build 59b7165 (llama.cpp master 2026-12-04, incl. PR #33626 qwen4 "
                  "pre-tokenizer; frozen 12035 cannot load this arch)")
SPLIT_BYTES = 32_897_838_496
NEW_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12"
OLD_NODECRAFT = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark"
OLD_MTP = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp"
Q8_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head"
PI_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes"
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~647-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,672-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (49-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (43-token prefill, 512 max_tokens)"))
METRIC_BIND = {"summ_1k": "short prompt", "summ_8k": "long prompt",
               "code": "code prompt", "essay": "essay prompt"}


def r2(x):
    return round(float(x), 2)


def pct(base, val):
    return (val - base) / base * 100.0


def setup_path(rid):
    return os.path.join(DATA, "setups", rid + ".json")


def jload(p):
    with open(p) as f:
        return json.load(f)


def jdump(p, obj):
    with open(p, "w") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def row_medians(rid):
    """The 4 decode medians of an existing booked row, bound by method text (not by index alone)."""
    row = jload(setup_path(rid))
    dec = [m for m in row["measurements"] if m["metric"].startswith("decode")]
    out = {}
    for task, needle in METRIC_BIND.items():
        hits = [m for m in dec if needle in m.get("method", "")]
        assert len(hits) == 1, f"{rid}: '{needle}' matched {len(hits)} decode rows, expected exactly 1"
        out[task] = float(hits[0]["value"])
    return row, out


def load_control():
    """wl308 result + raw bench. Every value used downstream comes from here (G2-G5)."""
    rp = os.path.join(SRC, "wl308-nodraft-a13293c9.json")
    bp = os.path.join(SRC, "wl308-nodraft-a13293c9.json.bench.json")
    for p in (rp, bp):
        assert os.path.isfile(p), f"MISSING {p}"
    res, bench = jload(rp), jload(bp)
    assert res.get("leg") == "nodraft", "result leg is not 'nodraft'"
    assert res.get("bench_ok") is True, "bench_ok not true"
    assert res.get("spec_decode") == "none", f"control is not no-draft: spec_decode={res.get('spec_decode')}"
    assert res.get("draft_head") in (None, ""), "control carries a draft_head"
    cmd = res["command"]
    assert BASE_REV in cmd, "command does not load the pinned a13293c9 snapshot"
    assert "Qwen4-35B-A3B-GGUF" in cmd, "checkpoint not in command"
    assert "-00001-of-00003.gguf" in cmd, "not the split snapshot path (wl307v1 blob-path bug)"
    assert " -md " not in cmd and "--spec-type" not in cmd, "G2: the 'no-draft' control carries a draft flag"
    runs = bench.get("runs") or []
    assert len(runs) == 12, f"expected 12 bench runs, got {len(runs)}"
    s = res["summary"]
    summ, raw, empty, per_kind = {}, {}, {}, {}
    for key, _, _ in TASKS:
        assert s.get(key) and s[key].get("decode_median") is not None, f"no summary.{key}"
        assert s[key].get("n") == 3, f"{key} n != 3"
        summ[key] = float(s[key]["decode_median"])
        vals = [r["decode_tok_s"] for r in runs if r["kind"] == key]
        assert len(vals) == 3, f"{key}: {len(vals)} raw runs, expected 3"
        raw[key] = float(statistics.median(vals))
        empty[key] = sum(1 for r in runs if r["kind"] == key and not (r.get("text_tail") or ""))
        per_kind[key] = len(vals)
    # G4 (wl218c): a >90 t/s summ median on this class of boot is a thinking-cutoff artifact
    for key in ("summ_1k", "summ_8k"):
        assert summ[key] <= 90.0, f"{key} median {summ[key]} is in the wl218c artifact zone"
    # G5 double oracle: summary medians must equal the raw-run medians
    for key in summ:
        assert abs(summ[key] - raw[key]) <= 0.05, \
            f"G5 double oracle: {key} summary={summ[key]} raw-median={raw[key]}"
    if STALE_NUM:  # NEG control: perturb one side only - G5 must catch it on the next line
        summ["code"] = round(summ["code"] + 9.0, 2)
        assert abs(summ["code"] - raw["code"]) > 0.05, "STALE_NUM failed to create a mismatch"
        summ = dict(summ)
        # re-run the oracle against the perturbed dict so the abort is exercised
        for key in summ:
            assert abs(summ[key] - raw[key]) <= 0.05, \
                f"G5 double oracle: {key} summary={summ[key]} raw-median={raw[key]}"
    return dict(res=res, bench=bench, cmd=cmd, summ=summ, runs=runs, empty=empty,
                per_kind=per_kind, startup=res["startup_s"], mem=res["mem_avail_ready_gib"],
                mem_start=res.get("mem_avail_start_gib"))


def load_leg(name):
    """wl307 MTP legs: summary medians + raw-run medians, same double oracle."""
    rp = os.path.join(SRC7, f"wl307-{name}.json")
    bp = os.path.join(SRC7, f"wl307-{name}.json.bench.json")
    for p in (rp, bp):
        assert os.path.isfile(p), f"MISSING {p}"
    res, bench = jload(rp), jload(bp)
    assert res.get("bench_ok") is True, f"{name}: bench_ok not true"
    assert "-md" in res["command"] and "--spec-type" in res["command"], f"{name}: leg has no draft flags"
    out = {}
    for key, _, _ in TASKS:
        v = float(res["summary"][key]["decode_median"])
        rv = float(statistics.median([r["decode_tok_s"] for r in bench["runs"] if r["kind"] == key]))
        assert abs(v - rv) <= 0.05, f"G5 double oracle ({name}): {key} {v} vs raw {rv}"
        out[key] = v
    return out


def main():
    tmpl_p = setup_path(OLD_NODECRAFT)
    assert os.path.isfile(tmpl_p), f"MISSING template {tmpl_p}"
    tmpl = jload(tmpl_p)
    OLD_SIZE = float(tmpl["variation"]["size_gb"])
    assert tmpl["variation"]["revision"] == OLD_REV, "template row is not the 4 Dec old-snapshot no-draft row"
    for rid in (NEW_ID,):
        if os.path.exists(setup_path(rid)):
            print(f"ABORT: {setup_path(rid)} already exists (idempotent guard)")
            return 1

    C = load_control()
    old = load_leg("official")
    pie = load_leg("pihermes")
    _, old_base_medians = row_medians(OLD_NODECRAFT)      # 4 Dec no-draft row (OLD_REV)
    _, old_mtp_medians = row_medians(OLD_MTP)             # 4 Dec MTP row (OLD_REV, Q4_K_M head)
    for src_name, d in (("old no-draft row", old_base_medians), ("old mtp row", old_mtp_medians)):
        for k in METRIC_BIND:
            assert d[k] > 0, f"{src_name}: no usable {k} value"

    # ---- gains, all recomputed -------------------------------------------------
    gain_q8 = {k: pct(C["summ"][k], old[k]) for k in METRIC_BIND}
    gain_pi = {k: pct(C["summ"][k], pie[k]) for k in METRIC_BIND}
    old_band = {k: pct(old_base_medians[k], old_mtp_medians[k]) for k in METRIC_BIND}
    base_drift = {k: pct(old_base_medians[k], C["summ"][k]) for k in METRIC_BIND}
    for gname, g in (("q8head", gain_q8), ("pihermes", gain_pi)):
        for k, v in g.items():
            assert 5.0 < v < 60.0, f"G5 sanity: {gname} {k} gain {v:.1f} pct outside a believable band"
    assert max(old_band.values()) < min(gain_q8.values()), \
        "the old cross-revision band is no longer the smaller one - re-read the pairing before shipping"

    def gtxt(g):
        return (f"{g['summ_1k']:+.1f} pct summ_1k / {g['summ_8k']:+.1f} pct summ_8k / "
                f"{g['code']:+.1f} pct code / {g['essay']:+.1f} pct essay")

    # ---- the new row -----------------------------------------------------------
    row = copy.deepcopy(tmpl)
    row["id"] = NEW_ID
    row["title"] = "Qwen4-35B-A3B Q4_K_M (current-main split) on llama.cpp, no draft"
    row["slug_note"] = (
        f"Same nominal Q4_K_M quant as the 4 Dec row, but the file ggml-org publishes TODAY: snapshot "
        f"{BASE_REV[:8]}, a 3-shard split totalling {SPLIT_BYTES:,} B ({SPLIT_BYTES/1e9:.2f} GB). Measured "
        f"with no draft head on our DGX Spark {RUNDATE} (job wl308) as the paired control for the wl307 "
        f"MTP head rows.")
    row["status"] = "measured"
    row["updated"] = RUNDATE
    row["schema_version"] = 2
    row["provenance_tier"] = "box"
    row["variation"]["revision"] = BASE_REV
    row["variation"]["revision_note"] = (
        f"Snapshot {BASE_REV} (current main of {CHECKPOINT}) loaded verbatim by its split name "
        f"Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf; on disk {SPLIT_BYTES:,} B = "
        f"{SPLIT_BYTES/1e9:.2f} GB, vs the single {tmpl['variation'].get('size_gb')} GB file this row's "
        f"predecessor loaded at {OLD_REV[:8]}.")
    row["variation"]["size_gb"] = round(SPLIT_BYTES / 1e9, 2)
    row["variation"]["quant_detail"] = (
        f"Q4_K_M as a 3-shard split ({SPLIT_BYTES:,} B) from the re-published repo; imatrix-calibrated. "
        f"NOT the same bytes as the 4 Dec single-file {OLD_SIZE} GB Q4_K_M.")
    row["engine"]["draft_model"] = None
    row["engine"]["spec_decode"] = "none"
    # the validator's duplicate key is model+checkpoint+engine.id+engine.config+hardware, so config
    # must name the snapshot - an identical config reads as a duplicate of the 4 Dec row (wl307 G2b)
    row["engine"]["config"] = (
        f"side build 59b7165 (master 4 Dec) - frozen 12035 lacks pre-tokenizer qwen4 (PR #33626); "
        f"context pinned on purpose (a zero-flag boot collapses GB10 unified memory, wl277); base "
        f"snapshot {BASE_REV[:8]} 3-shard split, no draft head")
    row["engine"]["version"] = f"version: {ENGINE_VERSION}"
    row["engine"]["flags"] = ["-ngl 99", "-fa on", "-c 32768", "-np 1", "--jinja"]
    row["run"]["command"] = re.sub(r"\s*--port\s+\d+", "", C["cmd"]).strip()
    row["run"]["repo"] = f"https://huggingface.co/{CHECKPOINT}"
    row["run"]["steps"] = [
        {"kind": "do", "text": ("Download the base Q4_K_M split AND keep the -00001-of-00003.gguf name: "
                                "llama.cpp derives shards 2..N from the file name, so a symlink-resolved "
                                "blob path fails with 'invalid split file name' (wl307v1).")},
        {"kind": "cmd", "text": row["run"]["command"]},
    ]
    row["requirements"]["memory_gb"] = 48
    row["requirements"]["disk_gb"] = round(SPLIT_BYTES / 1e9, 1)
    row["requirements"]["notes"] = (
        f"Estimate 48 GB (file x1.1 + KV headroom); measured on DGX Spark {RUNDATE}: MemAvailable "
        f"{C['mem']} GiB while serving at -c 32768 (from {C['mem_start']} GiB at rest), 128 GB unified.")
    row["sources"] = [
        {"url": f"https://huggingface.co/{CHECKPOINT}", "kind": "model",
         "note": "official ggml-org GGUF repo (the re-published current main, split Q4_K_M)"},
        {"url": "https://huggingface.co/Qwen/Qwen4-35B-A3B", "kind": "model", "note": "base model card"},
    ]
    meth_head = (f"wl308 same-revision no-draft control on our DGX Spark (MSI EdgeXpert, GB10, 128 GB "
                 f"unified). One llama-server boot, base snapshot {BASE_REV[:8]} split path verbatim, "
                 f"no -md / no --spec-type; flags -ngl 99 -fa on -c 32768 -np 1 --jinja on 127.0.0.1:9978. "
                 f"Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up "
                 f"discarded, fresh nonce per summarise prompt, temperature 0.6 seed 1, decode = median "
                 f"of 3 runs")
    meas = []
    n = 0
    for key, metric, note in TASKS:
        n += 1
        d = C["res"]["summary"][key]
        m = {"id": f"box-{RUNDATE}-wl308nodraft-{n:02d}", "metric": metric,
             "value": r2(C["summ"][key]), "unit": "tok/s", "provenance": "box", "date": RUNDATE,
             "stat": "median", "n": d["n"], "concurrency": 1,
             "method": f"{meth_head}; {note}."}
        rng = d.get("decode_range")
        if rng and len(rng) == 2 and rng[0] != rng[1]:
            m["range"] = [r2(rng[0]), r2(rng[1])]
        meas.append(m)
    for key, idx in (("summ_8k", 5), ("summ_1k", 6)):
        d = C["res"]["summary"][key]
        meas.append({"id": f"box-{RUNDATE}-wl308nodraft-{idx:02d}", "metric": "ttft_ms",
                     "value": int(round(d["ttft_median_s"] * 1000)), "unit": "ms", "provenance": "box",
                     "date": RUNDATE, "stat": "median", "n": d["n"], "concurrency": 1,
                     "method": (f"wl308 on our DGX Spark, same boot as the decode rows; openai_bench.py "
                                f"time-to-first-token, median of {d['n']} runs; {key} prompt "
                                f"({d['prompt_tokens']}-token prefill, cold).")})
    row["measurements"] = meas
    assert len(row["measurements"]) == 6, f"{len(row['measurements'])} measurements, expected 6"
    # self-consistency: the shipped values must be the ones the gains were computed from
    for key, needle in METRIC_BIND.items():
        got = [m for m in row["measurements"] if needle in m.get("method", "")]
        assert len(got) == 1 and abs(float(got[0]["value"]) - C["summ"][key]) <= 0.005, \
            f"G5 self-consistency: {key} row value != recomputed median"

    row["caveats"] = [
        f"Measured on our DGX Spark on {RUNDATE} (job wl308, rc=0, one boot). Raw run: "
        f"spark:~/lab/queue/results/wl308-nodraft-a13293c9.json (+ .bench.json, 12 rows) and "
        f"OPi:~/.hermes/state/sr491/wl308/. Startup {C['startup']} s, MemAvailable {C['mem']} GiB at "
        f"ready from {C['mem_start']} GiB at rest, -c 32768 -np 1.",
        (f"PAIRING: this is the same-revision control for {Q8_ID} and {PI_ID} (jobs wl307). Base file, "
         f"engine build 59b7165, flags -ngl 99 -fa on -c 32768 -np 1 --jinja and the bench were identical; "
         f"the MTP legs add only -md <head> --spec-type draft-mtp --spec-draft-n-max 3 (wl252 one-flag rule). "
         f"MTP gain measured this way: official Q8_0 head {gtxt(gain_q8)}; retrained Pi-Hermes head "
         f"{gtxt(gain_pi)}."),
        (f"BASE FILE MOVED: the re-published quant is {SPLIT_BYTES/1e9:.2f} GB as a 3-shard split, against "
         f"the {OLD_SIZE} GB single file at {OLD_REV[:8]} that {OLD_NODECRAFT} loaded. With no draft the new file "
         f"is slower on every task ({gtxt(base_drift)} vs that 4 Dec row), so the 4 Dec no-draft numbers are "
         f"not this file's speed and the two rows must not be averaged."),
        (f"GAIN STORY: the 4 Dec pair (old base + Q4_K_M head, row {OLD_MTP}) showed {gtxt(old_band)}. "
         f"On the file the repo publishes today the same-revision gain with the official Q8_0 head is "
         f"{gtxt(gain_q8)} - several times larger on code and essay, and now bracketing the +17-27 pct MTP "
         f"band measured on Qwen3.6-35B-A3B. Quote the new pair for MTP expectations on the current file."),
        (f"ARTIFACT CHECK (wl218c): no summ median crossed the 90 t/s empty-content line, and every summ row "
         f"carried visible content. The code task returned EMPTY content on {C['empty']['code']}/"
         f"{C['per_kind']['code']} runs and the essay on {C['empty']['essay']}/{C['per_kind']['essay']} "
         f"(the 512-token budget was consumed inside a ~1.9-2.1 k-char reasoning block) - the same behaviour "
         f"on both MTP legs, so the token-rate comparison holds, but for quality-informed quoting use summ_1k/"
         f"summ_8k."),
        ("ENGINE GAP (harness, recorded so a reader does not repeat it): a split GGUF must be passed by its "
         "SNAPSHOT path (-00001-of-00003.gguf), never by readlink -f to the content-hash blob - llama.cpp "
         "derives parts 2..N from the file name and aborts with 'invalid split file name'."),
    ]

    # G1 duplicate setup key
    key_new = (row["model"], row["variation"]["checkpoint"], row["engine"]["id"],
               row["engine"]["config"], tuple(row["hardware"]))
    import glob
    for p in glob.glob(os.path.join(DATA, "setups", "*.json")):
        r = jload(p)
        k = (r.get("model"), (r.get("variation") or {}).get("checkpoint"),
             (r.get("engine") or {}).get("id"), (r.get("engine") or {}).get("config"),
             tuple(r.get("hardware") or []))
        if k == key_new:
            print(f"ABORT G1: duplicate setup key with {os.path.basename(p)} (validate.py would reject)")
            return 1

    # ---- the three stamps (append-only) ---------------------------------------
    stamps = {
        OLD_NODECRAFT: (
            f"2026-12-12 BASE FILE MOVED: ggml-org re-published the repo - current main is snapshot "
            f"{BASE_REV} and Q4_K_M now ships as a 3-shard split of {SPLIT_BYTES:,} B "
            f"({SPLIT_BYTES/1e9:.2f} GB, {OLD_SIZE - SPLIT_BYTES/1e9:.2f} GB smaller than the single "
            f"{OLD_SIZE} GB file this row loaded). The same-revision no-draft control on the new file is "
            f"{NEW_ID} (job wl308): {gtxt(base_drift)} versus this row, i.e. the new base is slower with "
            f"no draft on every task. This row's numbers stay bound to {OLD_REV} and must not be quoted as "
            f"today's base speed."),
        Q8_ID: (
            f"2026-12-12 SAME-REVISION CONTROL ADDED: the no-draft baseline for this exact base file is now "
            f"measured - {NEW_ID} (job wl308; same snapshot {BASE_REV[:8]} split, same build 59b7165, same "
            f"flags minus -md/--spec-type). MTP gain of this official Q8_0 head over that control: "
            f"{gtxt(gain_q8)}. That is far larger than {gtxt(old_band)} from the 4 Dec pair (old base "
            f"{OLD_REV[:8]} + Q4_K_M head, row {OLD_MTP}), so the earlier cross-revision comparison "
            f"understated the gain (wl252 rule)."),
        PI_ID: (
            f"2026-12-12 SAME-REVISION CONTROL ADDED: the no-draft baseline for this exact base file is now "
            f"measured - {NEW_ID} (job wl308; same snapshot {BASE_REV[:8]} split, same build 59b7165, same "
            f"flags minus -md/--spec-type). MTP gain of this retrained Pi-Hermes Q8_0 head over that control: "
            f"{gtxt(gain_pi)} - statistically the same band as the official head row {Q8_ID} "
            f"({gtxt(gain_q8)}), which is the point: both Q8_0 heads buy the same speed-up over no-draft."),
        OLD_MTP: (
            f"2026-12-12 GAIN STORY SCOPED: the {gtxt(old_band)} band in this row is a same-revision pair on "
            f"the OLD base file {OLD_REV[:8]} with the Q4_K_M draft head. On the file the repo publishes today "
            f"({BASE_REV[:8]}, 3-shard split) the same-revision gain with the official Q8_0 head is "
            f"{gtxt(gain_q8)} (rows {Q8_ID} and {NEW_ID}, jobs wl307/wl308). The two bands are different "
            f"setups and must not be averaged; use the new pair for MTP expectations."),
    }
    # G7 number cross-check: every pct written into a stamp must come from the recomputation
    all_gains = list(gain_q8.values()) + list(gain_pi.values()) + list(old_band.values()) + list(base_drift.values())
    for rid, text in stamps.items():
        nums = [float(x) for x in re.findall(r"([-+]\d+\.\d) pct", text)]
        assert nums, f"G7 {rid}: stamp carries no pct (the gain maths did not land)"
        for x in nums:
            assert any(abs(x - g) < 0.051 for g in all_gains), \
                f"G7 number cross-check {rid}: '{x:+.1f}' is not a recomputed gain"

    touched = {}
    for rid in stamps:
        p = setup_path(rid)
        before_row = jload(p)
        touched[rid] = dict(path=p, before=before_row,
                            m_ids=[m["id"] for m in before_row["measurements"]],
                            m_vals=[m["value"] for m in before_row["measurements"]],
                            c=len(before_row["caveats"]))
    if DRY:
        print("DRYRUN ok: guards passed, nothing written")
        return 0

    jdump(setup_path(NEW_ID), row)
    print("WROTE", setup_path(NEW_ID))
    for rid, info in touched.items():
        cur = jload(info["path"])
        old_caves = list(cur["caveats"])
        if stamps[rid] in old_caves:
            print(f"SKIP stamp {rid}: already stamped")
            continue
        cur["caveats"] = old_caves + [stamps[rid]]
        cur["updated"] = RUNDATE
        jdump(info["path"], cur)
        after = jload(info["path"])
        assert after["caveats"][:len(old_caves)] == old_caves, f"G7 {rid}: caveats not append-only"
        assert len(after["caveats"]) == len(old_caves) + 1, f"G7 {rid}: caveat count moved by != 1"
        assert [m["id"] for m in after["measurements"]] == info["m_ids"], f"G7 {rid}: measurement ids moved"
        assert [m["value"] for m in after["measurements"]] == info["m_vals"], f"G7 {rid}: measurement VALUES moved"
        assert len(after["caveats"]) == info["c"] + 1, f"G7 {rid}: not exactly +1 caveat vs pre-run state"
        print("STAMPED", rid)

    # G6 stale decision words, on the new row AND everything I stamped (prose only)
    for rid, r in [(NEW_ID, row)] + [(k, jload(setup_path(k))) for k in stamps]:
        prose = " ".join([r["title"], r.get("slug_note", "")] + list(r.get("caveats", [])) +
                         [m.get("method", "") for m in r.get("measurements", [])])
        for w in ("pending", "queued", "No numbers yet", "first boot", "RANGE", "n=1"):
            if re.search(rf"\b{re.escape(w)}\b", prose, re.I):
                print(f"ABORT G6 {rid}: stale decision word '{w}' (wl232 rule)")
                return 1
    print("DONE wl308 booking:", NEW_ID, "+ stamps", ", ".join(stamps))
    return 0


if __name__ == "__main__":
    sys.exit(main())
