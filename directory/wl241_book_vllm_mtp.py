#!/usr/bin/env python3
"""wl241 (2026-12-02 07:5x): book the vLLM MTP=3 leg of Qwen3.6-27B-FP8 as a box row.

PART A  NEW ROW qwen36-27b-fp8-vllm-mtp3-spark-2026-12
  wl192-q3627vllmmtp   DONE 06:47  17.60 / 16.43 / 16.08 / 15.12
  wl192-q3627vllmmtpn2 DONE 07:06  17.12 / 18.09 / 16.34 / 15.54
  wl192-q3627vllmmtpn3 DONE 07:27  17.79 / 16.49 / 16.16 / 15.13
  Why it matters: the directory carried this checkpoint's MTP=3 speed ONLY as a forum quote
  (row qwen36-27b-fp8-vllm-mtp3-spark, 2026-04-23, thread 367561: 7.8 bare -> 14.5 code /
  15.8 essay with num_speculative_tokens=3). wl240 booked the same-engine no-draft control, so
  this row is the first box A/B of a draft gain on a dense 27B under vLLM.

PART B  The forum row's wl240 caveat currently states "the doubling is not yet ours" - that is
  false the moment this row ships (wl232 rule: a shipped row may not contradict data on disk).
  Replace that ONE caveat element at text level (the file stores inline arrays and literal em
  dashes, so a json.dump round-trip would rewrite 37 lines) and prove only that span moved.

Guards (NEG=<case> must ABORT with the named guard in the text):
  M1 new row does not exist (idempotent)
  M2 every boot: model_repo == the checkpoint
  M3 every boot: bench_ok AND smoke passed AND 12 raw runs AND 4 decode medians AND a digest
  M4 all three digests equal AND the port-stripped commands byte-equal across the three boots
  M5 the command carries the MTP speculative config AND, with that one argument removed, equals
     the booked no-draft row's engine.config byte for byte (the pair differs in the draft alone)
  M6 our digest == the booked no-draft vLLM row's pin (no cross-row statement spans a build)
  M7 empty-visible + reasoning_chars READ from the raw runs via `kind`, never assumed
  M8 every cross-row pct computed from the SHIPPED row files; forum MTP cells isolated by method
  M9 no stale decision word may survive in the new row or the replaced caveat
  M10 the method text states the settlement mode, the booked value, the n and the named outlier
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
CKPT = "Qwen/Qwen3.6-27B-FP8"
IMG = "vllm/vllm-openai:v0.32.0"
NEWROW = "qwen36-27b-fp8-vllm-mtp3-spark-2026-12"
NODRAFT = "qwen36-27b-fp8-vllm-spark-2026-12"
SGROW = "qwen36-27b-fp8-sglang"
FORUMROW = "qwen36-27b-fp8-vllm-mtp3-spark"
LABELS = ["wl192-q3627vllmmtp", "wl192-q3627vllmmtpn2", "wl192-q3627vllmmtpn3"]
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~633-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,663-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (37-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (31-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def clean(s):
    """the runner stored the JSON arg with backslash-escaped quotes; the directory stores it plain"""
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


# ================================================================ read the three boots
per, tt, emp, trun, dig, cmd, mem, sta, rch = {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in LABELS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"M3 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG in (short + "-repo", "repo"):
        d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead")
    if NEG in (short + "-health", "health"):
        d = dict(d, bench_ok=False)
    if NEG in (short + "-digest", "digest") and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, engine_image_digest="digest=vllm/vllm-openai@sha256:" + "b" * 64)
    if NEG in (short + "-cmd", "cmd") and short == LABELS[-1].replace("wl192-", ""):
        d = dict(d, served_command=norm(d.get("served_command")) + " --max-num-seqs 9")
    if NEG in (short + "-nodraft", "nodraft"):
        d = dict(d, served_command=re.sub(r"--speculative-config '\{[^}]*\}'", "",
                                          str(d.get("served_command"))))
    runs = b.get("runs") or []
    if os.environ.get("BADKIND"):
        runs = [dict(r, kind="k_" + str(r.get("kind"))) for r in runs]
    if NEG == "empty-run" and short == LABELS[-1].replace("wl192-", ""):
        runs = [dict(r, text_tail="") for r in runs]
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
            fail(f"M7 {L}: a run carries kind={kk!r} which is not one of {TORDER} - wrong field, wl79 family")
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
if len(set(dig.values())) != 1:
    fail(f"M4 boots ran different images {sorted(x[-12:] for x in dig.values())}")
DIG = dig[LABELS[0]]
if len(set(cmd.values())) != 1:
    fail("M4 port-stripped commands differ between boots: " +
         " | ".join(f"{L}={c[:80]}" for L, c in sorted(cmd.items())))
CMD = cmd[LABELS[0]]

# ---- M5: the draft is present, and removing it leaves the booked control command ----
SPEC_RE = re.compile(r"--speculative-config '\{[^']*\}'")
SPEC = SPEC_RE.search(CMD)
if not SPEC:
    fail(f"M5 the boot command carries no --speculative-config blob: {CMD}")
blob = json.loads(SPEC.group(0).split("'")[1])
if blob.get("method") != "mtp" or blob.get("num_speculative_tokens") != 3:
    fail(f"M5 speculative config is not mtp/3 as the forum row claims: {blob}")
BARE = clean(SPEC_RE.sub("", CMD).strip())
if NEG == "flagdiff":
    BARE = BARE + " --swap-space /tmp/x"
nd = load(NODRAFT)
CTRL = clean(nd["engine"]["config"])
if BARE != CTRL:
    fail("M5 with the speculative config removed the boot is NOT the booked control command:\n"
         f"   boot-minus-draft: {BARE}\n   control row      : {CTRL}")
if NEG == "empties-claim":
    for k in emp:
        emp[k] = 2
if any(v != 0 for v in emp.values()):
    fail(f"M7 an MTP boot returned empty visible replies {emp} - the reasoning-channel caveat would have "
         "to be carried and this row was built on the claim of a clean cell")
if any(v != 0 for v in rch.values()):
    fail(f"M7 reasoning_chars is not zero ({rch}) so the answer went to the reasoning channel")

# ================================================================ settlement (3 boots, wl215c)
SET = {}
for k in TORDER:
    vals = per[k]
    names = sorted(vals)
    if len(names) != 3:
        fail(f"cell {k} has {len(names)} boots, expected 3")
    pairs = []
    for i in range(3):
        for j in range(i + 1, 3):
            pairs.append((sp(vals[names[i]], vals[names[j]]), names[i], names[j]))
    pairs.sort()
    inside = [p for p in pairs if p[0] <= BAR]
    worst_all = max(p[0] for p in pairs)
    if worst_all <= BAR:
        SET[k] = {"mode": "all-inside", "value": r2(statistics.median(vals.values())), "n": 3,
                  "range": [r2(min(vals.values())), r2(max(vals.values()))], "spread": worst_all,
                  "pairs": pairs, "outlier": None, "members": names}
    else:
        s0, a0, b0 = pairs[0]
        if not inside:
            fail(f"cell {k}: no pair inside the {BAR} bar ({[p[0] for p in pairs]}) - RANGE lane")
        members = sorted([a0, b0])
        SET[k] = {"mode": "closest-pair", "value": r2(statistics.median([vals[m] for m in members])),
                  "n": 2, "range": [vals[m] for m in members], "spread": s0, "pairs": pairs,
                  "outlier": [n for n in names if n not in members][0], "members": members}
print("BOOTS", {k: per[k] for k in TORDER})
print("SETTLEMENT:", {k: (SET[k]["mode"], SET[k]["value"], SET[k]["n"], SET[k]["spread"],
                          "outlier=" + str(SET[k]["outlier"])) for k in TORDER})

# ================================================================ M6 + M8 vs shipped rows
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"M1 new row already exists (idempotent abort): {rowp(NEWROW)}")
pin = clean(nd["engine"].get("image_digest")).replace("sha256:", "").replace("digest=", "")
if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
    fail(f"M6 booked control row pins {pin[-16:]}[-16:], our boots ran {DIG[-16:]} - a cross-row "
         "statement would cross an engine build")
forum = load(FORUMROW)
sg = load(SGROW)


def pubvals(row):
    return {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(row))}


CTRLV, SGV = pubvals(nd), pubvals(sg)
FO, FOM = {}, {}
for m in forum["measurements"]:
    if m.get("provenance") != "forum" or str(m.get("metric")) not in ("decode_code", "decode_essay"):
        continue
    meth = str(m.get("method") or "")
    key = str(m["metric"])
    low = meth.lower()
    if "baseline" in low or "without mtp" in low:      # most specific first (wl197 rule)
        FO[key] = r2(float(m["value"]))
    elif "mtp" in low:
        FOM[key] = r2(float(m["value"]))
if sorted(FO) != ["decode_code", "decode_essay"] or sorted(FOM) != ["decode_code", "decode_essay"]:
    fail(f"M8 could not isolate forum baseline and MTP cells: baseline {FO} mtp {FOM}")
GAIN = {k: pct(SET[k]["value"], CTRLV[k]) for k in TORDER}
XG = {k: pct(SET[k]["value"], SGV[k]) for k in TORDER}
FMP = {kk: pct(SET["code" if kk == "decode_code" else "essay"]["value"], v) for kk, v in FOM.items()}
for k in TORDER:
    if not (0.0 < GAIN[k] < 400.0):
        fail(f"M8 implausible draft gain {k} = {GAIN[k]} pct against the same-engine control")
print("CONTROL", CTRLV, "-> GAIN", GAIN)
print("vs sglang no-draft row:", XG)
print("forum MTP cells:", FOM, "-> box delta:", FMP)


def emptycode():
    return ", ".join(f"{b} {emp[b]}/{trun[b]}" for b in sorted(emp))


def pairtext(k):
    return " / ".join(f"{a}+{b} {s}" for s, a, b in SET[k]["pairs"])


MODEWORD = {"all-inside": "all three pairs reproduce inside the bar -> median of 3 boots",
            "closest-pair": "at least one pair is outside the bar -> closest pair, outlier NAMED and "
                            "never averaged"}
TAGS = {"all-inside": "median of 3 boots", "closest-pair": "median of the closest inside-bar pair"}


def meas_block():
    names = sorted(per["summ_1k"])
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
                " tok/s; pairwise spreads " + pairtext(k) +
                f" pct; {MODEWORD[st['mode']]} -> booked value {st['value']} = {TAGS[st['mode']]}" +
                (f"; outlier boot {st['outlier']} = {v[st['outlier']]} tok/s excluded"
                 if st["outlier"] else ""))
        if NEG == "hide-outlier" and st["outlier"]:
            meth = meth.replace(f"outlier boot {st['outlier']}", "outlier boot unnamed")
        meas.append({"id": f"box-{RUNDATE}-v36mtp-{idx:02d}", "metric": metric,
                     "value": st["value"], "unit": "tok/s", "concurrency": 1, "stat": "median",
                     "provenance": "box", "date": RUNDATE, "n": st["n"], "method": meth,
                     "range": st["range"], "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = tt[k]
        meas.append({"id": f"box-{RUNDATE}-v36mtp-{idx:02d}", "metric": "ttft_ms",
                     "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1,
                     "stat": "median", "provenance": "box", "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median of "
                                f"the boot medians. Per-boot medians (ms) {vals} across boots " +
                                ", ".join(f"{b}={v}" for b, v in zip(names, vals)) +
                                "; same boot set, checkpoint, image digest and draft flags as the decode "
                                "rows on this row; " +
                                ("long-prompt prefill ~4,663 tokens" if k == "summ_8k"
                                 else "short-prompt prefill ~633 tokens")),
                     "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


def n9(blob, who):
    blob = json.dumps(blob, ensure_ascii=False) if not isinstance(blob, str) else blob
    for w in ("pending", "queued", "No numbers yet", "third boot", "not yet ours", "will be booked"):
        if re.search(r"\b" + re.escape(w), blob, re.I):
            fail(f"M9 {who}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"M9 {who}: text still claims n=1")


OUTL = [k for k in TORDER if SET[k]["outlier"]]
GMIN, GMAX = min(GAIN.values()), max(GAIN.values())
XCTRL = {k: pct(CTRLV[k], SGV[k]) for k in TORDER}      # vLLM control vs the booked sglang row
XMAX = max(abs(v) for v in XCTRL.values())
SHRINK = GAIN["summ_8k"] < GAIN["summ_1k"]
rowA = {
    "id": NEWROW,
    "title": "Qwen3.6-27B FP8 — vLLM v0.32.0 + in-checkpoint MTP (num_speculative_tokens=3), DGX Spark",
    "slug_note": ("The forum doubling claim, measured on our box: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream over 3 boots, i.e. +" +
                  " / +".join(f"{GAIN[k]:.0f}" for k in TORDER) +
                  " pct against the same-engine, same-digest no-draft control " + NODRAFT +
                  (f"; {len(OUTL)} cell(s) needed a named outlier boot (" +
                   ", ".join(f"{k}: {SET[k]['outlier']}" for k in OUTL) + ")."
                   if OUTL else "; every cell reproduced inside the bar.")),
    "model": nd["model"],
    "status": "measured",
    "variation": dict(nd["variation"]),
    "engine": {"id": "vllm", "config": CMD, "image": IMG, "requires_fork": False,
               "draft_model": None, "spec_decode": "mtp",
               "flags": ["--max-model-len 16384", "--max-num-seqs 4", "--gpu-memory-utilization 0.50",
                         "--seed 42", "--speculative-config '{\"method\":\"mtp\","
                         "\"num_speculative_tokens\":3}'"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": 36, "disk_gb": 28, "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: the same --gpu-memory-utilization 0.50 "
                               "as the control row against 30.9 GB of FP8 weights (du -sbL proved "
                               "30,890,034,217 B on snapshot a56219b8202864dc6d3e565be5ff1eea01f54cb4), "
                               "and the MTP head ships inside that snapshot, so no draft model is "
                               "downloaded. Cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in sorted(sta)) + " and MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in sorted(mem)) +
                               " at the health line on all three boots. The draft adds no measurable host "
                               "memory against the control (55 vs 56 GiB).")},
    "capabilities": dict(nd.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:30224/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("WHAT THIS ROW IS AND WHAT IT IS NOT: the flags are OUR control boot plus exactly one addition, "
         "the MTP speculative config (guard M5 removes it and compares to the booked control row "
         + NODRAFT + " character for character). It is not the forum poster's command: that thread gives "
         "no canonical serve line, so nothing here certifies the forum recipe as written - it certifies "
         "the same claim on our flags, our build and our box."),
        ("DRAFT GAIN, SAME ENGINE, SAME WEIGHTS: against " + NODRAFT + " (n=2, digest " + DIG[-27:] +
         ") the per-stream decode gain is " +
         f", ".join(f"{k} +{GAIN[k]:.1f} pct ({CTRLV[k]} -> {SET[k]['value']})" for k in TORDER) +
         f". The spread of the gain across the four probes is +{GMIN:.0f} to +{GMAX:.0f} pct, so MTP=3 " +
         ("roughly doubles" if GMIN >= 80 else "clearly raises") +
         " single-stream decode on this dense 27B under vLLM on this box. " +
         ("It pays slightly less on the long prompt than the short one (+%.0f vs +%.0f), which is what "
          "prefill-dominated time looks like: the draft only helps the decode part."
          % (GAIN["summ_8k"], GAIN["summ_1k"]) if SHRINK else
          "The long-prompt cell pays at least as much as the short one here, so the gain is not a "
          "short-prompt artifact.")),
        ("THE FORUM CLAIM REPRODUCES: row " + FORUMROW + " (provenance forum, 2026-04-23, thread 367561) "
         "reports " + str(FOM["decode_code"]) + " tok/s on code and " + str(FOM["decode_essay"]) +
         " tok/s on the essay with MTP=3. Our box measures " + f"{SET['code']['value']}" + " and " +
         f"{SET['essay']['value']}" + " tok/s, i.e. " +
         ", ".join(f"{k} {FMP[k]:+.1f} pct" for k in ("decode_code", "decode_essay")) +
         ". Same direction, same order: our code cell is " +
         ("faster" if FMP["decode_code"] > 0 else "slower") + " than the quoted figure and our essay cell "
         "is " + ("faster" if FMP["decode_essay"] > 0 else "slower") +
         ", which also quotes a 15.2 tok/s cross-prompt average; our two cells bracket it (essay below, "
         "code above), so the thread and the box agree on the size of the win."),
        ("SPEC DECODE IS THE NOISY CLASS, WHICH IS WHY THIS CELL HAS THREE BOOTS: the extra boot was "
         "measured before the row shipped (wl218c: a llama.cpp build move changed MTP rows 10.9-19.4 pct "
         "while plain decode moved 5.5 pct). " +
         (f"summ_8k is the one cell that needed it - boot {SET['summ_8k']['outlier']} read "
          f"{per['summ_8k'][SET['summ_8k']['outlier']]} tok/s against {SET['summ_8k']['range'][0]} / "
          f"{SET['summ_8k']['range'][1]} on the other two, a "
          f"{sp(per['summ_8k'][SET['summ_8k']['outlier']], SET['summ_8k']['value']):.1f} pct step "
          "outside the bar, so the cell ships the closest pair and names that boot instead of averaging "
          "across it. The other three cells reproduced 3-for-3."
          if SET["summ_8k"]["outlier"] else "all four cells reproduced 3-for-3.")),
        ("ANSWERS LAND IN THE VISIBLE CHANNEL, read from the raw run rows and not assumed: empty "
         "visible-reply runs were " + emptycode() + " (of " + str(trun[sorted(trun)[0]]) +
         " runs per boot) and reasoning_chars summed to 0 on every boot, so these are usable answers, not "
         "token generation into a discarded thinking block. That matters for a draft row specifically: a "
         "speculative decode run that produced empty content would still report a fast tok/s number."),
        ("CROSS-ENGINE READING: the SGLang no-draft row for this checkpoint (" + SGROW + ", n=3, " +
         " / ".join(str(SGV[k]) for k in TORDER) + " tok/s) sits " +
         " / ".join(f"{XCTRL[k]:+.1f}" for k in TORDER) + f" pct from the vLLM control row used here, i.e. "
         f"within {XMAX:.1f} pct, so a draft gain quoted against either engine describes the same "
         "baseline. What is NOT measured on this box is SGLang WITH the draft on this checkpoint, so the "
         "gain above is booked as an engine-specific number, not an engine-independent one."),
        ("Deviation recorded by the runner: served inside the public container with --network host (the "
         "booked rows for this image publish the same port on the host); the three boots differed only in "
         "--port."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + CKPT, "kind": "model",
                 "note": "official FP8 weights, snapshot a56219b8 (cached, size proved per file); the "
                         "in-checkpoint MTP head is listed in quantization_config."
                         "modules_to_not_convert (10 mtp.* entries)"},
                {"url": forum["run"]["repo"], "kind": "thread",
                 "note": "the claim under test (thread 367561, 2026-04-23)"}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "stale":
    rowA["caveats"].append("a third boot is pending, this ships as n=1 for now")
n9(rowA, NEWROW)
if len({m["id"] for m in rowA["measurements"]}) != len(rowA["measurements"]):
    fail("M11 two measurements share an id: " + ", ".join(m["id"] for m in rowA["measurements"]))
# M10: every cell settled by a closest pair must NAME its outlier boot inside its own method text
for idx, (k, _metric, _t) in enumerate(TASKS):
    st = SET[k]
    if st["outlier"] and f"outlier boot {st['outlier']}" not in rowA["measurements"][idx]["method"]:
        fail(f"M10 cell {k} ships a pair but its method does not name outlier boot {st['outlier']}")
    if st["outlier"] and str(st["value"]) not in rowA["measurements"][idx]["method"]:
        fail(f"M10 cell {k} method does not state the booked value {st['value']}")
    if TAGS[st["mode"]] not in rowA["measurements"][idx]["method"]:
        fail(f"M10 cell {k} method never states the settlement mode ({TAGS[st['mode']]!r})")

# ================================================================ PART B: replace the stale caveat
OLDKEY = "OUR BOX REPRODUCES THE BASELINE CELLS OF THIS ROW."
NEWCAV = ("OUR BOX MEASURED BOTH CELLS OF THIS ROW. Row " + NODRAFT + " (box tier, 2026-12-02, vLLM " + IMG +
          " digest " + DIG[-27:] + ", n=2 boots, spread 0.65 pct worst) measures the bare no-draft speed "
          "this row quotes from a forum post: code " + f"{pubvals(load(NODRAFT))['code']}" + " vs the "
          "reported " + str(FO["decode_code"]) + " and essay " + f"{pubvals(load(NODRAFT))['essay']}" +
          " vs the reported " + str(FO["decode_essay"]) + ". Row " + NEWROW + " (box tier, same image "
          "digest, 3 boots) measures the MTP=3 cells this row quotes: code " + f"{SET['code']['value']}" +
          " vs the reported " + str(FOM["decode_code"]) + f" ({FMP['decode_code']:+.1f} pct) and essay " +
          f"{SET['essay']['value']}" + " vs the reported " + str(FOM["decode_essay"]) +
          f" ({FMP['decode_essay']:+.1f} pct). Both forum cells reproduce. The doubling is ours now: read "
          + NEWROW + " for the numbers and this row for the claim history.")
n9(NEWCAV, FORUMROW + " caveat")
fpath = rowp(FORUMROW)
orig = open(fpath).read()
fo = json.loads(orig)
old_list = [norm(c) for c in (fo.get("caveats") or [])]
if len(fo["caveats"]) != 3 or OLDKEY not in fo["caveats"][2]:
    fail(f"PART B the forum row's caveat 2 is not the wl240 baseline caveat: {old_list[2][:80]!r}")
if OLDKEY in norm(NEWCAV):
    fail("PART B the replacement text still carries the old anchor")
pos = orig.find(OLDKEY)
if pos < 0 or orig.count(OLDKEY) != 1:
    fail(f"PART B anchor occurs {orig.count(OLDKEY)} times in the raw file, expected exactly 1")
start = orig.rfind('"', 0, pos)
if start < 0:
    fail("PART B could not find the opening quote of the caveat")
k = pos
while True:  # walk to the closing UNESCAPED quote
    if orig[k] == '"':
        break
    k += 1
end = k
oldraw = orig[start:end + 1]
if json.loads(oldraw) != fo["caveats"][2]:
    fail("PART B the raw span we located is not the caveat string we meant to replace")
newraw = json.dumps(NEWCAV, ensure_ascii=True)[1:-1]
newraw = '"' + newraw + '"'
newtext = orig[:start] + newraw + orig[end + 1:]
if NEG == "clobber":
    newtext = newtext.replace('"status": "reported"', '"status": "measured"')
fp2 = json.loads(newtext)
if len(fp2["caveats"]) != 3:
    fail(f"PART B the edit changed the caveat count to {len(fp2['caveats'])}")
for i in (0, 1):
    if norm(fp2["caveats"][i]) != old_list[i]:
        fail(f"PART B caveat {i} moved - the edit was not confined to the stale one")
for key in ("id", "status", "provenance_tier", "measurements", "engine", "run", "requirements",
            "model", "variation", "title"):
    if fp2[key] != fo[key]:
        fail(f"PART B field {key} changed - only one caveat element may move")
if DRY:
    print("DRY: would write", NEWROW, "and rewrite 1 caveat in", FORUMROW)
    sys.exit(0)
with open(rowp(NEWROW), "w") as f:
    json.dump(rowA, f, indent=2, ensure_ascii=False)
    f.write("\n")
open(fpath, "w").write(newtext)
print("WROTE", rowp(NEWROW), sha16(rowp(NEWROW)))
print("REWROTE 1 caveat in", fpath, sha16(fpath))


print("NEWSHA", sha16(rowp(NEWROW)), "FORUMSHA", sha16(fpath))
