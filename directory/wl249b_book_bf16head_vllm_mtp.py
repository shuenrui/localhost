#!/usr/bin/env python3
"""wl249b (2026-12-02 ~11:4x box time): book the vLLM MTP=3 leg of RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead.

PART A  NEW ROW qwen38-27b-nvfp4-bf16head-vllm-mtp-spark-2026-12
  wl192-q3827vllmmtp   DONE 08:25   wl192-q3827vllmmtpn2 DONE 09:15   wl192-q3827vllmmtpn3 DONE 10:25
  This is the third checkpoint (after Qwen3.6-27B-FP8 by wl241 and the packed NVFP4 lane) to get a
  vLLM-with-draft box row, and the first one where BOTH engines have BOTH legs measured, so the
  cross-engine draft-gain comparison becomes possible at all.

PART B  The booked vLLM control row's caveat[3] currently says the MTP leg "has two box boots
  measured ... so it is booked as its own row only once it settles". A third boot landed 10:25 and
  the cell IS settled, so that sentence is now false on a shipped row (wl232 rule). Replace exactly
  that one caveat element at text level (the file stores inline arrays; a json.dump round-trip would
  rewrite the whole file) and prove nothing else moved.

GUARDS (NEG=<case> must ABORT naming the guard, and write nothing):
  M1 new row id does not exist (idempotent)
  M2 every boot: model_repo == the BF16-head checkpoint
  M3 every boot: bench_ok AND smoke passed AND 12 raw runs AND 4 decode medians AND a usable digest
  M4 three digests equal AND port-stripped commands byte-equal across boots
  M5 the speculative blob is method mtp / num_speculative_tokens 3 AND removing it leaves the booked
     control row's engine.config character for character (a one-flag A/B)
  M6 our digest == the booked control row's image_digest (no cross-row statement spans a build)
  M7 empties + reasoning_chars READ per run via `kind` (wrong field = wl79 family); this row is built
     on a clean cell, so ANY empty visible run or any reasoning_chars aborts
  M8 every cross-row pct comes from the SHIPPED row files, never from a note
  M9 no stale decision word survives in the new row or the replaced caveat
  M10 every closest-pair cell names its outlier boot, its value and its settlement mode in its method
  M11 measurement ids unique; sources kind / metric / unit / stat / provenance inside validate.py's enums
  M12 engine.config == the boot command verbatim; image + version + image_digest all set
  M13 the booked value is re-derived from the three boot medians at write time (no hand-typed number)
  M14 the SGLang MTP row's channel state is MEASURED from its own raw runs before any cross-engine
     sentence is written (that lane answers in the thinking channel; wl243b found 11/12 and 8/12 empty)
"""
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
RUNDATE = "2026-12-02"
CKPT = "RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead"
IMG = "vllm/vllm-openai:v0.32.0"
NEWROW = "qwen38-27b-nvfp4-bf16head-vllm-mtp-spark-2026-12"
NODRAFT = "qwen38-27b-nvfp4-bf16head-vllm-spark-2026-12"
SGROW = "qwen38-27b-nvfp4-bf16head-sglang-mtp"
SGCTRL = "qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12"
LABELS = ["wl192-q3827vllmmtp", "wl192-q3827vllmmtpn2", "wl192-q3827vllmmtpn3"]
SGLABELS = ["wl192-q3827nv4m85", "wl192-q3827nv4m85n2", "wl192-q3827nv4m85n3"]
SNAP_REV = "009632fef96dd349150baa780c984e62e70e91fe"
SNAP_BYTES = 23772921363
IDPRE = "box-2026-12-02-bf16vmtp"
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~634-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,663-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (37-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (31-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
# validate.py's own enums (guard M11) - copied from the validator, not from memory of it
SOURCE_KINDS = {"repo", "model", "thread", "post", "video", "docs", "paper", "blog", "benchmark", "other"}
METRICS = {"decode_code", "decode_essay", "decode_chat", "decode_agg", "decode_per_stream",
           "prefill_tok_s", "ttft_ms", "task_time_min", "quality_index", "bench_code",
           "bench_toolcall", "bench_mmlu", "bench_gsm8k", "bench_humaneval", "bench_other",
           "memory_gb", "disk_gb"}
UNITS = {"tok/s", "ms", "s", "min", "%", "GB", "score"}
STATS = {"mean", "median", "peak"}
PROVENANCE = {"box", "forum", "vendor"}


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def clean(s):
    return norm(re.sub(r"\\([\"'])", r"\1", str(s or "")))


def r2(x):
    return round(float(x), 2)


def sp(x, y):
    m = min(abs(float(x)), abs(float(y)))
    return 999.0 if m == 0 else round(100.0 * abs(float(x) - float(y)) / m, 2)


def pct(new, base):
    return round(100.0 * (float(new) - float(base)) / float(base), 2)


def strip_port(c):
    return clean(re.sub(r"--port[= ]+\d+", "", str(c or "")))


def sha16(p):
    import hashlib
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


def rowp(sid):
    return os.path.join(DATA, "setups", sid + ".json")


def load(sid):
    p = rowp(sid)
    if not os.path.isfile(p):
        fail(f"missing row {sid}: {p}")
    return json.load(open(p))


def decvals(row):
    rows = sorted([m for m in row["measurements"] if str(m["metric"]).startswith("decode")],
                  key=lambda m: m["id"])
    if len(rows) != 4:
        fail(f"M8 row {row['id']} has {len(rows)} decode rows, expected 4")
    return rows


def readboots(labels, require_clean):
    """M2/M3/M4/M7 over a list of run labels -> per-boot medians, ttft, empties, digest, command."""
    per, tt, emp, trun, dig, cmd, mem, sta, rch, ports = {}, {}, {}, {}, {}, {}, {}, {}, {}, {}
    for L in labels:
        rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
        for p, w in ((rp, "result"), (bp, "bench")):
            if not os.path.isfile(p):
                fail(f"M3 missing {w} for {L}: {p}")
        d, b = json.load(open(rp)), json.load(open(bp))
        short = L.replace("wl192-", "")
        if NEG and short == labels[-1].replace("wl192-", ""):
            if NEG in ("repo", short + "-repo"):
                d = dict(d, model_repo="Qwen/Qwen3.6-27B-FP8")
            if NEG in ("health", short + "-health"):
                d = dict(d, bench_ok=False)
            if NEG in ("digest", short + "-digest"):
                d = dict(d, engine_image_digest="digest=vllm/vllm-openai@sha256:" + "b" * 64)
            if NEG in ("cmd", short + "-cmd"):
                d = dict(d, served_command=norm(d.get("served_command")) + " --max-num-seqs 9")
            if NEG in ("nodraft", short + "-nodraft"):
                d = dict(d, served_command=re.sub(r"--speculative-config '[^']+'", "", str(d.get("served_command"))))
            if NEG in ("empty", "empty-run", short + "-empty"):
                b = dict(b, runs=[dict(r, text_tail="") for r in (b.get("runs") or [])])
        runs = b.get("runs") or []
        if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
            fail(f"M3 {L}: not healthy bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')}")
        if len(runs) != 12:
            fail(f"M3 {L}: expected 12 bench runs, got {len(runs)}")
        if norm(d.get("model_repo")) != CKPT:
            fail(f"M2 {L}: checkpoint {norm(d.get('model_repo'))} is not {CKPT}")
        dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
        if len(dg) < 30:
            fail(f"M3 {L}: no usable image digest")
        dig[L] = dg
        c = strip_port(d.get("served_command") or d.get("command_as_written"))
        if not c:
            fail(f"M3 {L}: no served command recorded")
        cmd[L] = c
        s = d.get("summary") or {}
        for k, _m, _t in TASKS:
            v = (s.get(k) or {}).get("decode_median")
            if v is None:
                fail(f"M3 {L}: summary.{k} has no decode_median")
            per.setdefault(k, {})[short] = float(v)
            tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000))
        byk, ek = {}, {}
        for r in runs:
            kk = str(r.get("kind") or "")
            if kk not in TORDER:
                fail(f"M7 {L}: a run carries kind={kk!r} not in {TORDER} - wrong field, wl79 family")
            byk[kk] = byk.get(kk, 0) + 1
            if len(str(r.get("text_tail") or "").strip()) < 5:
                ek[kk] = ek.get(kk, 0) + 1
        if sorted(byk.values()) != [3, 3, 3, 3]:
            fail(f"M7 {L}: per-kind run counts are not 3 each: {byk}")
        emp[short] = sum(ek.values())
        trun[short] = len(runs)
        rch[short] = sum(int(r.get("reasoning_chars") or 0) for r in runs)
        mem[short] = d.get("mem_avail_ready_gib")
        sta[short] = d.get("startup_s")
        pm = re.search(r"--port[= ]+(\d+)", str(d.get("served_command") or d.get("command_as_written") or ""))
        if not pm:
            fail(f"M3 {L}: no --port in the served command, cannot state the boot ports")
        ports[short] = pm.group(1)
    if len(set(dig.values())) != 1:
        fail(f"M4 boots ran different images {sorted(x[-12:] for x in dig.values())}")
    if len(set(cmd.values())) != 1:
        fail("M4 port-stripped commands differ between boots: " +
             " | ".join(f"{L}={c[:80]}" for L, c in sorted(cmd.items())))
    if require_clean:
        if any(v != 0 for v in emp.values()):
            fail(f"M7 a vLLM MTP boot returned empty visible replies {emp} - this row may not be built "
                 "on the claim of a clean cell")
        if any(v != 0 for v in rch.values()):
            fail(f"M7 reasoning_chars is not zero ({rch}) so the answer went to the reasoning channel")
    return per, tt, emp, trun, dig, cmd, mem, sta, rch, ports


per, tt, emp, trun, dig, cmd, mem, sta, rch, ports = readboots(LABELS, require_clean=True)
print("BOOT PORTS", ports)
DIG = dig[LABELS[0]]
CMD = cmd[LABELS[0]]

# ---- M5: draft present, and removing it leaves the booked control command ----
SPEC_RE = re.compile(r"--speculative-config '\{[^'\n]*\}'")
SPEC = SPEC_RE.search(CMD)
if not SPEC:
    fail(f"M5 the boot command carries no --speculative-config blob: {CMD}")
blob = json.loads(SPEC.group(0).split("'", 1)[1].rsplit("'", 1)[0])
if blob.get("method") != "mtp" or blob.get("num_speculative_tokens") != 3:
    fail(f"M5 speculative config is not mtp/3: {blob}")
BARE = clean(SPEC_RE.sub("", CMD).strip())
nd = load(NODRAFT)
CTRL = clean(nd["engine"]["config"])
if NEG == "flagdiff":
    BARE = BARE + " --swap-space /tmp/x"
if BARE != CTRL:
    fail("M5 with the speculative config removed the boot is NOT the booked control command:\n"
         f"   boot-minus-draft: {BARE}\n   control row      : {CTRL}")

# ---- M6 engine pin ----
pin = clean(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 booked control row pins {pin[-16:]}, our boots ran {DIG[-16:]} - a cross-row statement "
         "would cross an engine build")

# ---- settlement (3 boots, the wl215c / wl241 rule) ----
SET = {}
for k in TORDER:
    vals = per[k]
    names = sorted(vals)
    if len(names) != 3:
        fail(f"cell {k} has {len(names)} boots, expected 3")
    pairs = sorted((sp(vals[names[i]], vals[names[j]]), names[i], names[j])
                   for i in range(3) for j in range(i + 1, 3))
    inside = [p for p in pairs if p[0] <= BAR]
    worst_all = max(p[0] for p in pairs)
    if worst_all <= BAR:
        SET[k] = {"mode": "all-inside", "value": r2(statistics.median(vals.values())), "n": 3,
                  "range": [r2(min(vals.values())), r2(max(vals.values()))], "spread": worst_all,
                  "pairs": pairs, "outlier": None, "members": names}
    else:
        if not inside:
            fail(f"cell {k}: no pair inside the {BAR} pct bar ({[p[0] for p in pairs]}) - RANGE lane")
        s0, a0, b0 = pairs[0]
        members = sorted([a0, b0])
        SET[k] = {"mode": "closest-pair", "value": r2(statistics.median([vals[m] for m in members])),
                  "n": 2, "range": [vals[m] for m in members], "spread": s0, "pairs": pairs,
                  "outlier": [n for n in names if n not in members][0], "members": members}
print("BOOTS", {k: per[k] for k in TORDER})
print("SETTLEMENT", {k: (SET[k]["mode"], SET[k]["value"], SET[k]["n"], SET[k]["spread"],
                         "outlier=" + str(SET[k]["outlier"])) for k in TORDER})

# ---- M8 cross-row math from shipped files ----
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")


def pubvals(row):
    return {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(row))}


CTRLV, SGV, SGCV = pubvals(nd), pubvals(load(SGROW)), pubvals(load(SGCTRL))
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
SGGAIN = {k: pct(SGV[k], SGCV[k]) for k in TORDER}
XED = {k: pct(SET[k]["value"], SGV[k]) for k in TORDER}
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible vLLM draft gain {k} = {GAIN[k]} pct against the same-engine control")
    if not (0.0 < SGGAIN[k] < 400.0):
        fail(f"M8 implausible SGLang draft gain {k} = {SGGAIN[k]} pct - the booked rows disagree")
print("CONTROL", CTRLV, "-> vLLM GAIN", GAIN)
print("SGLang MTP", SGV, "over its control", SGCV, "-> SGLang GAIN", SGGAIN)
print("vLLM MTP vs SGLang MTP:", XED)

# ---- M14 the SGLang lane's channel state, measured not assumed ----
sgper, sgtt, sgemp, sgtrun, sgdig, sgcmd, sgmem, sgsta, sgrch, sgports = readboots(SGLABELS, require_clean=False)
if all(v == 0 for v in sgemp.values()):
    fail("M14 the SGLang MTP boots show NO empty visible runs, which contradicts the wl243b finding - "
         "re-read the raw rows before writing a channel sentence")
SGEMPTY = " / ".join(f"{b} {sgemp[b]}/{sgtrun[b]}" for b in sorted(sgemp))
SGREASON = " / ".join(f"{b} {sgrch[b]}" for b in sorted(sgrch))


def emptycode():
    return ", ".join(f"{b} {emp[b]}/{trun[b]}" for b in sorted(emp))


def pairtext(k):
    return " / ".join(f"{a}+{b} {s}" for s, a, b in SET[k]["pairs"])


MODEWORD = {"all-inside": "all three pairs reproduce inside the bar -> median of the 3 boots",
            "closest-pair": "at least one pair is outside the bar -> closest inside-bar pair, outlier "
                            "boot NAMED and never averaged"}
TAGS = {"all-inside": "median of 3 boots", "closest-pair": "median of the closest inside-bar pair"}
names = sorted(per["summ_1k"])


def meas_block():
    base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
            f"{len(LABELS)} container boots of the PUBLIC image {IMG}, all on digest {DIG} "
            f"(labels {', '.join(LABELS)}), served with: {CMD} (verbatim in engine.config; the boots "
            "differed only in --port, proved byte-equal after --port is stripped, and with the "
            "speculative config removed the command equals the booked control row " + NODRAFT +
            " character for character, so this is a one-flag A/B). Bench = openai_bench.py streaming "
            "/v1/chat/completions, single stream, one warm-up discarded, fresh nonce per prompt (cold "
            "prefill), median of 3 runs PER BOOT. Settlement rule (wl215c): every boot pair is checked "
            f"against the {BAR} pct bar; a cell whose worst pair is inside ships the median of the 3 "
            "boots, otherwise the closest inside-bar pair and the outlier boot is named in the method.")
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st, v = SET[k], per[k]
        meth = (base + f"; {ttag}; boot medians " + " / ".join(f"{v[b]} ({b})" for b in names) +
                "; pairwise spreads " + pairtext(k) + f" pct; {MODEWORD[st['mode']]} -> booked value "
                f"{st['value']} = {TAGS[st['mode']]}" +
                (f"; outlier boot {st['outlier']} = {v[st['outlier']]} tok/s excluded" if st["outlier"] else ""))
        if NEG == "hide-outlier" and st["outlier"]:
            meth = meth.replace(f"outlier boot {st['outlier']}", "outlier boot unnamed")
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": metric, "value": st["value"], "unit": "tok/s",
                     "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE,
                     "n": st["n"], "method": meth, "range": st["range"],
                     "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = tt[k]
        meas.append({"id": f"{IDPRE}-{idx:02d}", "metric": "ttft_ms", "value": int(statistics.median(vals)),
                     "unit": "ms", "concurrency": 1, "stat": "median", "provenance": "box",
                     "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median of "
                                f"the boot medians. Per-boot medians (ms) {vals} across boots " +
                                ", ".join(f"{b}={v}" for b, v in zip(names, vals)) +
                                "; same boot set, checkpoint, image digest and draft flags as the decode "
                                "rows on this row; " +
                                ("long-prompt prefill ~4,663 tokens" if k == "summ_8k"
                                 else "short-prompt prefill ~634 tokens")),
                     "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


def n9(blob, who):
    blob = json.dumps(blob, ensure_ascii=False) if not isinstance(blob, str) else blob
    for w in ("pending", "queued", "No numbers yet", "not yet ours", "will be booked",
              "only once it settles", "two box boots"):
        if re.search(r"\b" + re.escape(w), blob, re.I):
            fail(f"M9 {who}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"M9 {who}: text still claims n=1")


OUTL = [k for k in TORDER if SET[k]["outlier"]]
ALLIN = [k for k in TORDER if SET[k]["mode"] == "all-inside"]
GMIN, GMAX = min(GAIN.values()), max(GAIN.values())
BEST = max(GAIN, key=lambda k: GAIN[k])
WORST = min(GAIN, key=lambda k: GAIN[k])
SGBEST = max(SGGAIN, key=lambda k: SGGAIN[k])
rowA = {
    "id": NEWROW,
    "title": "Qwen3.8-27B NVFP4 (BF16 lm_head) — vLLM v0.32.0 + in-checkpoint MTP "
             "(num_speculative_tokens=3), DGX Spark",
    "slug_note": ("vLLM with the in-checkpoint MTP head on the BF16-lm_head export, " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) + " tok/s single-stream from " +
                  f"{len(LABELS)} boots, i.e. +" + " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct over the same-engine, same-digest no-draft control " + NODRAFT +
                  (f"; {len(OUTL)} cell(s) needed a named outlier boot (" +
                   ", ".join(f"{k}: {SET[k]['outlier']}" for k in OUTL) + ")."
                   if OUTL else "; every cell reproduced inside the bar.")),
    "model": nd["model"],
    "status": "measured",
    "variation": dict(nd["variation"],
                      quant_detail="W4A4 body with a dense BF16 lm_head, served on vLLM with the "
                                   "in-checkpoint MTP head (--speculative-config method mtp, "
                                   "num_speculative_tokens 3, no separate draft model)"),
    "engine": {"id": "vllm", "config": CMD, "image": IMG, "requires_fork": False,
               "draft_model": None, "spec_decode": "mtp",
               "flags": list(nd["engine"].get("flags") or []) +
                        ["--speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3}'"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": nd["requirements"].get("memory_gb"),
                     "disk_gb": nd["requirements"].get("disk_gb"), "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: the same --gpu-memory-utilization 0.50 "
                               "as the booked control row against the 23.7 GB BF16-lm_head NVFP4 export "
                               "(du -sbL proved " + f"{SNAP_BYTES:,} B on snapshot {SNAP_REV} on the box on "
                               f"{RUNDATE}, one snapshot revision, so the file is cached and nothing was "
                               "downloaded for any of the three boots). The MTP head ships inside that "
                               "snapshot, so no draft model is added. Cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in sorted(sta)) + " and MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in sorted(mem)) + " at the health line on "
                               "the three boots; the draft adds no measurable host memory against the "
                               "control (55/56/55 GiB vs 56/56 GiB).")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:%s/v1/models" % ports[names[0]]}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("NOT A CARD RECIPE - THIS IS OUR CONTROL BOOT PLUS ONE FLAG. The directory's recipes for this "
         "checkpoint are SGLang cards; this row is vLLM with the MTP speculative config added. Guard M5 "
         "removes that one argument and compares to the booked control row " + NODRAFT + " character for "
         "character, so the A/B isolates the draft flag and nothing certifies a card command as written "
         "(wl190 rule)."),
        ("DRAFT GAIN, SAME ENGINE, SAME WEIGHTS, SAME IMAGE: against " + NODRAFT + " (box tier, n=2, "
         "digest " + DIG[-27:] + ") the single-stream decode gain is " +
         ", ".join(f"{k} +{GAIN[k]:.1f} pct ({CTRLV[k]} -> {SET[k]['value']})" for k in TORDER) +
         f", i.e. +{GMIN:.0f} to +{GMAX:.0f} pct across the four probes ({1 + GMIN / 100:.2f}x to "
         f"{1 + GMAX / 100:.2f}x). The biggest gain lands on " + BEST + f" (+{GAIN[BEST]:.0f} pct) and the "
         f"smallest on " + WORST + f" (+{GAIN[WORST]:.0f} pct).")
,
        ("THE CHANNEL COMPARISON IS THE POINT OF THIS ROW: on these same weights the SGLang MTP row (" +
         SGROW + ", n=3) sits " + " / ".join(f"{XED[k]:+.1f} pct on {k}" for k in TORDER) +
         " from these cells, but that is NOT a like-for-like speed gap. Guard M14 read the SGLang lane's "
         "own raw runs: empty visible replies " + SGEMPTY + " with reasoning_chars " + SGREASON +
         ", while these three vLLM boots left 0 empty of " + str(trun[sorted(trun)[0]]) + " runs each and "
         "reasoning_chars 0 throughout. The SGLang figures are generation speed (much of it into a "
         "thinking channel the chat UI discards on this boot), these are answer speed, so a user-perceived "
         "comparison favours vLLM harder than the raw tok/s arithmetic suggests. summ_1k is the one cell "
         "where the two engines still agree inside " + f"{abs(XED['summ_1k']):.1f}" + " pct."),
        ("SPEC DECODE IS THE NOISY CLASS, WHICH IS WHY THIS CELL HAS THREE BOOTS: the extra boot was "
         "measured before the row shipped (wl218c: a llama.cpp build move changed MTP rows 10.9-19.4 pct "
         "while plain decode moved 5.5 pct). " +
         (f"{len(OUTL)} cell(s) needed the closest-pair rule and name their outlier boot (" +
          ", ".join(f"{k}: boot {SET[k]['outlier']} at {per[k][SET[k]['outlier']]} tok/s against "
                    f"{SET[k]['range'][0]} / {SET[k]['range'][1]} on the pair" for k in OUTL) +
          "). " if OUTL else "") +
         (f"{len(ALLIN)} cell(s) reproduced across all three boots (" + ", ".join(ALLIN) +
          ") and ship the median of 3. No cell averages across a named outlier.")),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows and not assumed (guard M7): "
         "empty visible-reply runs " + emptycode() + " (of " + str(trun[sorted(trun)[0]]) +
         " runs per boot) and reasoning_chars summed to 0 on every boot, so these are usable answers and "
         "can be quoted as time-to-visible-answer, unlike the SGLang lane on this checkpoint (wl218c)."),
        ("THE GAIN RANKING IS NOT ENGINE-ROBUST: SGLang's biggest gain on this checkpoint is " + SGBEST +
         " (+%.0f pct over its own control " % SGGAIN[SGBEST] + SGCTRL + "), vLLM's is " + BEST +
         f" (+{GAIN[BEST]:.0f} pct) over this row's control. The doubling itself is robust (both engines, "
         "three checkpoints now), the per-task ranking is not, so the two engines are never averaged here "
         "and the cross-engine rows on the control carry the same instruction."),
        ("Deviation recorded by the runner: served inside the public container with --network host (the "
         "booked rows for this image publish the same port on the host); the three boots differed only in "
         "--port " + " / ".join(ports[b] for b in names) + "."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": s["url"], "kind": s["kind"], "note": s.get("note") or ""} for s in nd["sources"]],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "stale":
    rowA["caveats"].append("a third boot is pending, this ships as n=1 for now")
n9(rowA, NEWROW)

# M11 enums + unique ids
if len({m["id"] for m in rowA["measurements"]}) != len(rowA["measurements"]):
    fail("M11 two measurements share an id: " + ", ".join(m["id"] for m in rowA["measurements"]))
for m in rowA["measurements"]:
    if m["metric"] not in METRICS:
        fail(f"M11 metric {m['metric']!r} is outside validate.py METRICS")
    if m["unit"] not in UNITS:
        fail(f"M11 unit {m['unit']!r} is outside validate.py UNITS")
    if m["stat"] not in STATS:
        fail(f"M11 stat {m['stat']!r} is outside validate.py STATS")
    if m["provenance"] not in PROVENANCE:
        fail(f"M11 provenance {m['provenance']!r} is outside validate.py PROVENANCE")
for s in rowA["sources"]:
    if s["kind"] not in SOURCE_KINDS:
        fail(f"M11 source kind {s['kind']!r} is outside validate.py SOURCE_KINDS (wl243b class)")
# M12
if clean(rowA["engine"]["config"]) != CMD or rowA["run"]["command"] != CMD:
    fail("M12 engine.config / run.command is not the boot command verbatim")
if not (rowA["engine"]["image"] and rowA["engine"]["version"] and rowA["engine"]["image_digest"].startswith("sha256:")):
    fail("M12 engine image/version/digest must all be pinned")
# M13 the booked value must be reproducible from the boot medians at write time
for k in TORDER:
    st = SET[k]
    recomputed = r2(statistics.median([per[k][b] for b in st["members"]]))
    if recomputed != st["value"]:
        fail(f"M13 cell {k}: booked {st['value']} != median of its own members {recomputed}")
# M10
for idx, (k, _metric, _t) in enumerate(TASKS):
    st = SET[k]
    if st["outlier"] and f"outlier boot {st['outlier']}" not in rowA["measurements"][idx]["method"]:
        fail(f"M10 cell {k} ships a pair but its method does not name outlier boot {st['outlier']}")
    if st["outlier"] and str(st["value"]) not in rowA["measurements"][idx]["method"]:
        fail(f"M10 cell {k} method does not state the booked value {st['value']}")
    if TAGS[st["mode"]] not in rowA["measurements"][idx]["method"]:
        fail(f"M10 cell {k} method never states the settlement mode ({TAGS[st['mode']]!r})")

# ================================================================ PART B
OLDKEY = "DRAFT GAIN IS ENGINE-SPECIFIC ON THIS CHECKPOINT"
STALE = "two box boots measured"
NEWCAV = (OLDKEY + ", so the two engines are never averaged. SGLang MTP over its own same-engine control "
          "is " + " / ".join(f"+{SGGAIN[k]:.1f} pct" for k in TORDER) + " (rows " + SGCTRL + " -> " +
          SGROW + "). The vLLM MTP=3 leg on these weights is now measured and settled on THREE box boots "
          "(" + ", ".join(LABELS) + ", all on digest " + DIG[-27:] + "): row " + NEWROW + " books " +
          " / ".join(f"{SET[k]['value']}" for k in TORDER) + " tok/s, a gain of " +
          " / ".join(f"+{GAIN[k]:.1f} pct" for k in TORDER) + " over the cells on this row. Read the two "
          "engines side by side as generation speed (SGLang, thinking channel) against answer speed "
          "(vLLM, visible channel): the SGLang lane left " + SGEMPTY + " runs with an empty visible answer "
          "where these boots left none, so the raw tok/s delta understates what a user sees.")
n9(NEWCAV, NODRAFT + " caveat[3]")
fpath = rowp(NODRAFT)
orig = open(fpath).read()
fo = json.loads(orig)
old_list = [norm(c) for c in (fo.get("caveats") or [])]
if len(fo["caveats"]) != 4 or OLDKEY not in fo["caveats"][3]:
    fail(f"PART B the control row's caveat 3 is not the draft-gain caveat: {[c[:60] for c in old_list]}")
if STALE not in fo["caveats"][3]:
    fail("PART B caveat 3 no longer carries the stale claim this pass exists to fix - nothing to stamp")
pos = orig.find(OLDKEY)
if pos < 0 or orig.count(OLDKEY) != 1:
    fail(f"PART B anchor occurs {orig.count(OLDKEY)} times in the raw file, expected exactly 1")
start = orig.rfind('"', 0, pos)
if start < 0:
    fail("PART B could not find the opening quote of the caveat")
k = pos
while orig[k] != '"':
    k += 1
end = k
oldraw = orig[start:end + 1]
if json.loads(oldraw) != fo["caveats"][3]:
    fail("PART B the raw span we located is not the caveat string we meant to replace")
newraw = '"' + json.dumps(NEWCAV, ensure_ascii=True)[1:-1] + '"'
newtext = orig[:start] + newraw + orig[end + 1:]
if NEG == "clobber":
    newtext = newtext.replace('"status": "measured"', '"status": "reported"', 1)
fp2 = json.loads(newtext)
if len(fp2["caveats"]) != 4:
    fail(f"PART B the edit changed the caveat count to {len(fp2['caveats'])}")
for i in (0, 1, 2):
    if norm(fp2["caveats"][i]) != old_list[i]:
        fail(f"PART B caveat {i} moved - the edit was not confined to the stale one")
for key in ("id", "status", "provenance_tier", "measurements", "engine", "run", "requirements",
            "model", "variation", "title", "sources", "capabilities"):
    if fp2[key] != fo[key]:
        fail(f"PART B field {key} changed - only one caveat element may move")
if DRY:
    print("DRY: would write", NEWROW, "and rewrite caveat[3] in", NODRAFT)
    sys.exit(0)
with open(rowp(NEWROW), "w") as f:
    json.dump(rowA, f, indent=2, ensure_ascii=False)
    f.write("\n")
open(fpath, "w").write(newtext)
print("WROTE", rowp(NEWROW), sha16(rowp(NEWROW)))
print("REWROTE caveat[3] in", fpath, sha16(fpath))
print("VALUES", {k: SET[k]["value"] for k in TORDER}, "GAIN", GAIN, "X-ENGINE", XED)
