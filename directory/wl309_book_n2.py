#!/usr/bin/env python3
"""wl309 (2026-12-12): stamp the SECOND no-draft boot of the Qwen4-35B-A3B control (n=2).

WHY
  The control row qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12 (booked by wl308 from ONE
  llama-server boot) is the denominator of two published claims: (a) the re-published base file is
  "slower with no draft" (-6.6 to -9.0 pct vs the 4 Dec row) and (b) the same-revision MTP gain
  (+18.7 / +30.9 / +31.0 / +29.3 pct official head). Claim (a) crosses dates AND boots, and wl218c
  measured up to 5.55 pct per-task spread on no-draft rows across boots - so a single boot could not
  carry it. Job wl309 re-booted the identical command on the identical snapshot.

WHAT THE SECOND BOOT DECIDED (everything below is recomputed from the four result/bench files)
  * per-task boot spread: the two boots agree inside the 5.55 pct wl218c bar -> n=2-MEAN branch.
  * the n=2 means are the quotable no-draft figures; boot 1's summ_1k (57.20 vs 54.85) was the outlier.
  * the drift and both MTP gains are re-derived against the n=2 mean and shipped as new caveats that
    explicitly SUPERSEDE the single-boot pcts (wl232: no stale decision text may stay standing).

SHAPE: append-only. Boot 2's medians become 6 new measurements; every touched row gets exactly +1
  caveat; the control row's slug_note is extended by a suffix (never rewritten). No booked measurement
  value and no existing caveat is altered (wl215c / wl308 house pattern).

GUARDS (NEG=<case> must ABORT with the stated text - a guard that cannot fail is a fake pass, wl229):
  G1 idempotence: no wl309nodraft measurement id and no REPLICATION caveat already present.
  G2 boot identity: the two boots' commands are equal after stripping --port, both are no-draft
     (no -md / --spec-type, spec_decode == "none", draft_head null), both load BASE_REV's
     -00001-of-00003 split path, and the flags match the row's engine.flags.
  G3 completeness: 12 raw bench runs per boot, 4 medians each n=3, ttft present, bench_ok true.
  G4 double oracle: every median used in the maths is re-derived with statistics.median from the raw
     runs (both boots AND both wl307 MTP legs); a mismatch aborts. NEG=oracle.
  G5 spread bar: every per-task |b2-b1|/b1 <= BAR (5.55, wl218c). If a task exceeds it the RANGE lane
     is required and this builder must NOT run -> abort. NEG=spread (BAR_OVERRIDE=0.1).
  G6 artifact filter (wl218c): no summ median above 90 t/s; empty-visible-content counted from the raw
     rows per boot and stated in the text.
  G7 append-only proof: untouched measurements byte-equal, exactly +6 on the control row, each touched
     row exactly +1 caveat with the old caveats verbatim as a prefix, slug_note new startswith old.
  G8 number cross-check: every "<n> pct" / tok/s token written into a stamp must be one of the
     recomputed values. NEG=stale (drops a value from the allowed set).
  G9 stale decision words on the touched prose: no "pending"/"queued"/"first boot"/"n=1"/"RANGE",
     and the control row must now say "n=2".
NEG cases (all exercised by wl309_book_selftest.py against a sandbox COPY of data/ + the state dirs):
  BAR_OVERRIDE=<small> -> G5 | NEG=oracle -> G4 | NEG=stale -> G8 | plus command/bench fixtures for
  G1/G2/G3. No forced-abort shortcut: every abort is produced by mutating the input data.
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
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl309")
SRC7 = os.environ.get("SRC7_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl307")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
RUNDATE = "2026-12-12"
BASE_REV = "a13293c9b6e09d4a3d767b3f5cad8e0b8491eb11"
OLD_REV = "139730111990ae9f6dee8c4660d15a3b7a127c95"
BAR = float(os.environ.get("BAR_OVERRIDE") or "5.55")          # wl218c no-draft boot spread
BAR_SOURCE = "wl218c"
CTRL_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12"
DEC4_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark"
Q8_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head"
PI_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes"
OLD_MTP = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp"
# task -> (metric, method note, row-method needle)
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~645-648-token prefill, 256-token probe)", "short prompt"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,673-token prefill, 256-token probe)", "long prompt"),
         ("code", "decode_code", "code prompt (49-token prefill, 512 max_tokens)", "code prompt"),
         ("essay", "decode_essay", "essay prompt (43-token prefill, 512 max_tokens)", "essay prompt"))


def fail(msg):
    print(f"ABORT: {msg}")
    sys.exit(1)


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


def strip_port(cmd):
    return re.sub(r"\s+", " ", re.sub(r"\s*--port\s+\d+", "", str(cmd or ""))).strip()


def load_boot(res_name):
    """One no-draft boot: result + raw bench -> per-task median (double-oracled), ttft, empties."""
    rp = os.path.join(SRC, res_name)
    bp = rp + ".bench.json"
    for p in (rp, bp):
        if not os.path.isfile(p):
            fail(f"G3 MISSING {p}")
    res, bench = jload(rp), jload(bp)
    assert res.get("leg") == "nodraft", f"{res_name}: leg != nodraft"
    assert res.get("bench_ok") is True, f"{res_name}: bench_ok not true"
    assert res.get("spec_decode") == "none", f"{res_name}: spec_decode={res.get('spec_decode')}"
    assert res.get("draft_head") in (None, ""), f"{res_name}: draft_head present"
    runs = bench.get("runs") or []
    if len(runs) != 12:
        fail(f"G3 {res_name}: {len(runs)} bench runs, expected 12")
    summ, raw, empty = {}, {}, {}
    for key, _, _, _ in TASKS:
        d = res["summary"].get(key) or {}
        if d.get("n") != 3 or d.get("decode_median") is None:
            fail(f"G3 {res_name}: summary.{key} is not n=3")
        summ[key] = float(d["decode_median"])
        vals = [r["decode_tok_s"] for r in runs if r["kind"] == key]
        if len(vals) != 3:
            fail(f"G3 {res_name}: {key} has {len(vals)} raw runs")
        raw[key] = float(statistics.median(vals))
        if NEG == "oracle" and key == "code":
            summ[key] = round(summ[key] + 9.0, 2)          # break one side only
        if abs(summ[key] - raw[key]) > 0.05:
            fail(f"G4 double oracle ({res_name}): {key} summary={summ[key]} raw-median={raw[key]}")
        empty[key] = sum(1 for r in runs if r["kind"] == key and not (r.get("text_tail") or ""))
    for key in ("summ_1k", "summ_8k"):
        if summ[key] > 90.0:
            fail(f"G6 {res_name}: {key} {summ[key]} is in the wl218c empty-content artifact zone")
    ttft = {k: int(round(res["summary"][k]["ttft_median_s"] * 1000)) for k in ("summ_1k", "summ_8k")}
    ptok = {k: res["summary"][k]["prompt_tokens"] for k in ("summ_1k", "summ_8k")}
    return dict(res=res, runs=runs, summ=summ, empty=empty, ttft=ttft, ptok=ptok,
                cmd=res["command"], startup=res["startup_s"], mem=res["mem_avail_ready_gib"],
                mem_start=res["mem_avail_start_gib"], date=res["date"], port=re.findall(r"--port\s+(\d+)", res["command"])[0])


def load_leg(name):
    rp = os.path.join(SRC7, f"wl307-{name}.json")
    bp = rp + ".bench.json"
    for p in (rp, bp):
        if not os.path.isfile(p):
            fail(f"G3 MISSING {p}")
    res, bench = jload(rp), jload(bp)
    assert res.get("bench_ok") is True, f"{name}: bench_ok not true"
    if "-md" not in res["command"] or "--spec-type" not in res["command"]:
        fail(f"G2 {name}: the MTP leg carries no draft flags")
    out = {}
    for key, _, _, _ in TASKS:
        v = float(res["summary"][key]["decode_median"])
        rv = float(statistics.median([r["decode_tok_s"] for r in bench["runs"] if r["kind"] == key]))
        if abs(v - rv) > 0.05:
            fail(f"G4 double oracle ({name}): {key} {v} vs raw {rv}")
        out[key] = v
    return out


def row_medians(rid):
    row = jload(setup_path(rid))
    dec = [m for m in row["measurements"] if m["metric"].startswith("decode")]
    out = {}
    for task, _, _, needle in TASKS:
        hits = [m for m in dec if needle in m.get("method", "")]
        if len(hits) != 1:
            fail(f"G3 {rid}: '{needle}' matched {len(hits)} decode rows, expected exactly 1")
        out[task] = float(hits[0]["value"])
    return row, out


def gtxt(g):
    return (f"{g['summ_1k']:+.1f} pct summ_1k / {g['summ_8k']:+.1f} pct summ_8k / "
            f"{g['code']:+.1f} pct code / {g['essay']:+.1f} pct essay")


def main():
    for rid in (CTRL_ID, DEC4_ID, Q8_ID, PI_ID, OLD_MTP):
        if not os.path.isfile(setup_path(rid)):
            fail(f"G3 MISSING row {rid}")

    B1 = load_boot("wl308-nodraft-a13293c9.json")
    B2 = load_boot("wl309-nodraft-a13293c9-boot2.json")
    old_mtp = load_leg("official")
    pi_mtp = load_leg("pihermes")

    # ---- G1 idempotence -------------------------------------------------------
    ctrl, _ = row_medians(CTRL_ID)
    if any(m["id"].startswith(f"box-{RUNDATE}-wl309nodraft-") for m in ctrl["measurements"]):
        fail("G1 already stamped: a wl309nodraft measurement exists in the control row")
    if any(str(c).startswith("REPLICATION (n=2 BOOTS)") for c in ctrl["caveats"]):
        fail("G1 already stamped: a REPLICATION caveat exists in the control row")

    # ---- G2 boot identity -----------------------------------------------------
    # per-boot validity FIRST, so a fixture that breaks the no-draft rule or the pinned file reports
    # that (the real defect) rather than the cross-boot difference
    for B, nm in ((B1, "wl308"), (B2, "wl309")):
        if BASE_REV not in B["cmd"] or "-00001-of-00003.gguf" not in B["cmd"]:
            fail(f"G2 {nm}: does not load the pinned {BASE_REV[:8]} split path")
        if " -md " in B["cmd"] or "--spec-type" in B["cmd"]:
            fail(f"G2 {nm}: the 'no-draft' boot carries a draft flag")
    if strip_port(B1["cmd"]) != strip_port(B2["cmd"]):
        fail(f"G2 the two boots differ beyond --port:\n  b1={strip_port(B1['cmd'])}\n  b2={strip_port(B2['cmd'])}")
    for flag in ctrl["engine"]["flags"]:
        if flag not in B2["cmd"]:
            fail(f"G2 the row's engine flag '{flag}' is not in the boot-2 command")
    if B1["port"] == B2["port"]:
        fail("G2 both boots claim the same port")

    # ---- G5 spread bar --------------------------------------------------------
    spread = {k: abs(B2["summ"][k] - B1["summ"][k]) / B1["summ"][k] * 100.0 for k in B1["summ"]}
    worst = max(spread.values())
    if worst > BAR:
        fail(f"G5 boot spread {worst:.2f} pct exceeds the {BAR} pct {BAR_SOURCE} bar - "
             f"this belongs in the RANGE lane (wl215), not an n=2 mean")
    means = {k: (B1["summ"][k] + B2["summ"][k]) / 2.0 for k in B1["summ"]}

    # ---- the maths, all recomputed -------------------------------------------
    dec4_row, dec4 = row_medians(DEC4_ID)
    oldmtp_row, oldmtp = row_medians(OLD_MTP)
    drift_new = {k: pct(dec4[k], means[k]) for k in means}
    drift_old = {k: pct(dec4[k], B1["summ"][k]) for k in B1["summ"]}
    gain_q8 = {k: pct(means[k], old_mtp[k]) for k in means}
    gain_pi = {k: pct(means[k], pi_mtp[k]) for k in means}
    gain_q8_b1 = {k: pct(B1["summ"][k], old_mtp[k]) for k in B1["summ"]}
    old_band = {k: pct(dec4[k], oldmtp[k]) for k in dec4}
    for nm, g in (("gain_q8", gain_q8), ("gain_pi", gain_pi)):
        for k, v in g.items():
            if not (5.0 < v < 60.0):
                fail(f"G8 sanity: {nm} {k} gain {v:.1f} pct outside a believable band")
    for k in means:
        if not (drift_new[k] < 0):
            fail(f"G8 sanity: expected the new base to be SLOWER on {k}, got {drift_new[k]:+.1f} pct")
    if max(old_band.values()) >= min(gain_q8.values()):
        fail("G8 sanity: the 4 Dec band is no longer the smaller one - re-read the pairing")

    # ---- texts ----------------------------------------------------------------
    per_task_spread = " / ".join(f"{k} {spread[k]:.2f} pct" for k, _, _, _ in TASKS)
    boots_pair = " / ".join(f"{k} {B1['summ'][k]:.2f} vs {B2['summ'][k]:.2f}" for k, _, _, _ in TASKS)
    mean_txt = " / ".join(f"{means[k]:.2f} {k}" for k, _, _, _ in TASKS)
    rch = sorted(r["reasoning_chars"] for B in (B1, B2) for r in B["runs"]
                 if r["kind"] in ("code", "essay"))
    empt = (f"code EMPTY content on {B1['empty']['code']}/3 (boot 1) and {B2['empty']['code']}/3 (boot 2), "
            f"essay {B1['empty']['essay']}/3 and {B2['empty']['essay']}/3 (the 512-token budget is spent "
            f"inside a {rch[0] / 1000:.1f}-{rch[-1] / 1000:.1f} k-char reasoning block on both boots); "
            f"every summ row carried visible content on both boots")

    ctrl_caveat = (
        f"REPLICATION (n=2 BOOTS): job wl309 booted the identical command on the identical snapshot "
        f"{BASE_REV[:8]} a second time on {RUNDATE} (port {B2['port']}, startup {B2['startup']} s, "
        f"MemAvailable {B2['mem_start']} -> {B2['mem']} GiB, rc=0, 12 runs; raw "
        f"spark:~/lab/queue/results/wl309-nodraft-a13293c9-boot2.json (+ .bench.json) and "
        f"OPi:~/.hermes/state/sr491/wl309/). Per-task boot-to-boot spread: {per_task_spread} - worst "
        f"{worst:.2f} pct, UNDER the {BAR} pct no-draft spread {BAR_SOURCE} measured across boots, so the "
        f"two boots agree and this row is booked as an n=2 measurement. Boot medians (boot 1 vs boot 2): "
        f"{boots_pair}. QUOTABLE FIGURES = the n=2 means: {mean_txt} tok/s (each mean of 2 boots x 3 runs, "
        f"n=6); boot 1's summ_1k was the outlier, so no single-boot value may be quoted alone. Recomputed on "
        f"the n=2 mean, the re-published base file is {gtxt(drift_new)} versus the 4 Dec row {DEC4_ID} "
        f"(single-boot was {gtxt(drift_old)}), and the same-revision MTP gain becomes official Q8_0 head "
        f"{gtxt(gain_q8)} and retrained Pi-Hermes head {gtxt(gain_pi)} - these SUPERSEDE the single-boot "
        f"pcts in the PAIRING, BASE FILE MOVED and GAIN STORY caveats above (the summ_1k shift is the "
        f"control's own boot spread, not a change to the MTP legs). Artifact check (wl218c): {empt}.")

    dec4_caveat = (
        f"2026-12-12 CONTROL IS NOW n=2: the same-revision no-draft control {CTRL_ID} was booted twice "
        f"(jobs wl308 and wl309, worst per-task boot spread {worst:.2f} pct, under the {BAR} pct {BAR_SOURCE} "
        f"bar). On the n=2 mean ({mean_txt} tok/s) the re-published base is {gtxt(drift_new)} versus this "
        f"row - SUPERSEDES the single-boot pcts in my 2026-12-12 BASE FILE MOVED caveat above "
        f"(boot 1's summ_1k {B1['summ']['summ_1k']} was the outlier boot). Nothing else in this row changes "
        f"and its own numbers stay bound to {OLD_REV}.")

    q8_caveat = (
        f"2026-12-12 CONTROL n=2: the paired no-draft control {CTRL_ID} now carries two boots "
        f"(jobs wl308 + wl309, worst per-task spread {worst:.2f} pct, under the {BAR} pct {BAR_SOURCE} bar). "
        f"Against the n=2 mean this official Q8_0 head's same-revision MTP gain is {gtxt(gain_q8)} - "
        f"SUPERSEDES the single-boot figures in my SAME-REVISION CONTROL ADDED caveat above "
        f"(boot 1 alone gave {gtxt(gain_q8_b1)}). This row's own values are untouched; the shift is the "
        f"control's boot spread, which is why the control was replicated rather than averaged.")

    pi_caveat = (
        f"2026-12-12 CONTROL n=2: the paired no-draft control {CTRL_ID} now carries two boots "
        f"(jobs wl308 + wl309, worst per-task spread {worst:.2f} pct, under the {BAR} pct {BAR_SOURCE} bar). "
        f"Against the n=2 mean this retrained Pi-Hermes Q8_0 head's same-revision MTP gain is "
        f"{gtxt(gain_pi)} - statistically the same band as the official head row {Q8_ID} ({gtxt(gain_q8)}), "
        f"which is the point: both Q8_0 heads buy the same speed-up over no-draft. SUPERSEDES the "
        f"single-boot figures in my SAME-REVISION CONTROL ADDED caveat above.")

    mtp_caveat = (
        f"2026-12-12 GAIN STORY RE-STAMPED (n=2 control): the current-file control {CTRL_ID} gained a "
        f"second boot (jobs wl308 + wl309, worst per-task spread {worst:.2f} pct, under the {BAR} pct "
        f"{BAR_SOURCE} bar), so on the n=2 mean the current-file official Q8_0 gain quoted in my GAIN STORY "
        f"SCOPED caveat above is {gtxt(gain_q8)} (rows {Q8_ID} / {PI_ID}). This row's own 4 Dec "
        f"same-revision pair is unaffected: {gtxt(old_band)} on base {OLD_REV[:8]} + Q4_K_M head, and the "
        f"two bands still must not be averaged.")

    stamps = {CTRL_ID: ctrl_caveat, DEC4_ID: dec4_caveat, Q8_ID: q8_caveat,
              PI_ID: pi_caveat, OLD_MTP: mtp_caveat}

    # ---- G8 number cross-check: no written number that is not recomputed -------
    allowed = set()
    for g in (drift_new, drift_old, gain_q8, gain_pi, gain_q8_b1, old_band):
        for v in g.values():
            allowed.add(f"{v:+.1f}")
            allowed.add(f"{abs(v):.1f}")
    for v in means.values():
        allowed.add(f"{v:.2f}")
        allowed.add(f"{r2(v)}")
    for B in (B1, B2):
        for v in B["summ"].values():
            allowed.add(f"{r2(v)}")
            allowed.add(f"{v:.2f}")
    for v in spread.values():
        allowed.add(f"{v:.2f}")
    allowed.add(f"{worst:.2f}")
    allowed.add(f"{BAR:.2f}")
    if NEG == "stale":
        allowed.discard(f"{gain_q8['summ_1k']:+.1f}")   # force the cross-check to catch a stray number
    for rid, text in stamps.items():
        for tok in re.findall(r"([-+]\d+\.\d) pct", text):
            if tok not in allowed:
                fail(f"G8 {rid}: pct '{tok}' is not a recomputed value")
        for tok in re.findall(r"(?<![\d.])\d+\.\d\d(?![\d])", text):
            if tok not in allowed:
                fail(f"G8 {rid}: number '{tok}' is not a recomputed value")

    # ---- G9 stale decision words ---------------------------------------------
    for rid, text in stamps.items():
        for w in ("pending", "queued", "first boot", "n=1", "RANGE"):
            if re.search(rf"\b{re.escape(w)}\b", text, re.I):
                fail(f"G9 {rid}: stale decision word '{w}' (wl232 rule)")
    if "n=2" not in ctrl_caveat:
        fail("G9 the control stamp does not say n=2")

    # ---- pre-state snapshot --------------------------------------------------
    pre = {}
    for rid in stamps:
        row = jload(setup_path(rid))
        pre[rid] = dict(path=setup_path(rid), row=row,
                        m_ids=[m["id"] for m in row["measurements"]],
                        m_blob=json.dumps(row["measurements"], sort_keys=True),
                        ncav=len(row["caveats"]),
                        slug=row.get("slug_note", ""))
    # ---- boot 2 measurements -------------------------------------------------
    meth_head = (f"wl309 second no-draft boot on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified) - the "
                 f"replication of job wl308 on the same snapshot {BASE_REV[:8]} split path verbatim, "
                 f"no -md / no --spec-type; flags -ngl 99 -fa on -c 32768 -np 1 --jinja on "
                 f"127.0.0.1:{B2['port']}. Bench = openai_bench.py streaming /v1/chat/completions, single "
                 f"stream, one warm-up discarded, fresh nonce per summarise prompt, temperature 0.6 seed 1, "
                 f"decode = median of 3 runs")
    meas2 = []
    n = 0
    for key, metric, note, _needle in TASKS:
        n += 1
        d = B2["res"]["summary"][key]
        m = {"id": f"box-{RUNDATE}-wl309nodraft-{n:02d}", "metric": metric, "value": r2(B2["summ"][key]),
             "unit": "tok/s", "provenance": "box", "date": RUNDATE, "stat": "median", "n": d["n"],
             "concurrency": 1, "method": f"{meth_head}; {note}."}
        rng = d.get("decode_range")
        if rng and len(rng) == 2 and rng[0] != rng[1]:
            m["range"] = [r2(rng[0]), r2(rng[1])]
        meas2.append(m)
    for key, idx in (("summ_8k", 5), ("summ_1k", 6)):
        d = B2["res"]["summary"][key]
        meas2.append({"id": f"box-{RUNDATE}-wl309nodraft-{idx:02d}", "metric": "ttft_ms",
                      "value": B2["ttft"][key], "unit": "ms", "provenance": "box", "date": RUNDATE,
                      "stat": "median", "n": d["n"], "concurrency": 1,
                      "method": (f"wl309 second boot on our DGX Spark, same boot as the decode rows; "
                                 f"openai_bench.py time-to-first-token, median of {d['n']} runs; {key} prompt "
                                 f"({B2['ptok'][key]}-token prefill, cold).")})
    if len(meas2) != 6:
        fail(f"G3 built {len(meas2)} boot-2 measurements, expected 6")

    suffix = (f" Two no-draft boots back this row (jobs wl308 and wl309, n=2; worst per-task boot spread "
              f"{worst:.2f} pct, under the {BAR} pct {BAR_SOURCE} bar), and the n=2 means "
              f"{mean_txt} tok/s are the quotable no-draft figures.")

    if DRY:
        print(f"DRYRUN ok: worst spread {worst:.2f} pct <= {BAR}; n=2 means {mean_txt}; "
              f"drift {gtxt(drift_new)}; gains q8 {gtxt(gain_q8)} / pi {gtxt(gain_pi)}; nothing written")
        return 0

    # ---- write ---------------------------------------------------------------
    cur = jload(setup_path(CTRL_ID))
    cur["measurements"] = list(pre[CTRL_ID]["row"]["measurements"]) + meas2
    cur["slug_note"] = pre[CTRL_ID]["slug"] + suffix
    cur["caveats"] = list(pre[CTRL_ID]["row"]["caveats"]) + [ctrl_caveat]
    cur["updated"] = RUNDATE
    jdump(setup_path(CTRL_ID), cur)
    print("STAMPED", CTRL_ID, "+6 measurements +1 caveat")
    for rid in (DEC4_ID, Q8_ID, PI_ID, OLD_MTP):
        row = jload(setup_path(rid))
        row["caveats"] = list(pre[rid]["row"]["caveats"]) + [stamps[rid]]
        row["updated"] = RUNDATE
        jdump(setup_path(rid), row)
        print("STAMPED", rid, "+1 caveat")

    # ---- G7 post-write proof -------------------------------------------------
    after = jload(setup_path(CTRL_ID))
    assert len(after["measurements"]) == len(pre[CTRL_ID]["m_ids"]) + 6, "G7 +6 measurements not met"
    assert json.dumps(after["measurements"][:len(pre[CTRL_ID]["m_ids"])], sort_keys=True) == pre[CTRL_ID]["m_blob"], \
        "G7 the booked measurements were not byte-equal (append-only broken)"
    assert [m["id"] for m in after["measurements"][-6:]] == [m["id"] for m in meas2], "G7 boot-2 ids moved"
    assert after["slug_note"].startswith(pre[CTRL_ID]["slug"]), "G7 slug_note was rewritten, not extended"
    assert len(after["caveats"]) == pre[CTRL_ID]["ncav"] + 1, "G7 control row caveat count not +1"
    assert after["caveats"][:pre[CTRL_ID]["ncav"]] == pre[CTRL_ID]["row"]["caveats"], "G7 caveats not a verbatim prefix"
    for rid in (DEC4_ID, Q8_ID, PI_ID, OLD_MTP):
        a = jload(setup_path(rid))
        assert a["measurements"] == pre[rid]["row"]["measurements"], f"G7 {rid}: measurements moved"
        assert len(a["caveats"]) == pre[rid]["ncav"] + 1, f"G7 {rid}: not exactly +1 caveat"
        assert a["caveats"][:pre[rid]["ncav"]] == pre[rid]["row"]["caveats"], f"G7 {rid}: caveats not verbatim prefix"
        assert a["caveats"][-1] == stamps[rid], f"G7 {rid}: stamped text != what the builder computed"
    # G5 double-check the shipped row reproduces the mean from its own measurements
    for task, _metric, _note, needle in TASKS:
        vals = [float(m["value"]) for m in after["measurements"]
                if m["metric"].startswith("decode") and needle in m.get("method", "")]
        if len(vals) != 2:
            fail(f"G7 {task}: {len(vals)} boots booked, expected 2")
        if abs(statistics.mean(vals) - means[task]) > 0.01:
            fail(f"G7 {task}: shipped mean {statistics.mean(vals):.3f} != recomputed {means[task]:.3f}")
    print(f"DONE wl309 n=2 stamp: worst spread {worst:.2f} pct, means {mean_txt}, "
          f"drift {gtxt(drift_new)}, gains q8 {gtxt(gain_q8)} pi {gtxt(gain_pi)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
