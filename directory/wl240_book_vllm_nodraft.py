#!/usr/bin/env python3
"""wl240 (2026-12-02 06:5x): book the vLLM NO-DRAFT leg of Qwen3.6-27B-FP8 as a box row.

PART A  NEW ROW qwen36-27b-fp8-vllm-spark-2026-12
  wl192-q3627vllm   DONE 06:03  7.72 / 7.71 / 7.79 / 7.78   (startup 405 s, mem 55 GiB)
  wl192-q3627vllmn2 DONE 06:27  7.76 / 7.66 / 7.78 / 7.79   (startup 345 s, mem 55 GiB)
  Why it matters: the directory carried a FORUM-reported row for this checkpoint
  (qwen36-27b-fp8-vllm-mtp3-spark, 2026-04-23, thread 367561) claiming 7.8 tok/s bare on exactly
  the code and essay prompts. We reproduce it to 0.1 pct, and we get the checkpoint its first
  same-engine vLLM baseline, so the forum MTP=3 claim becomes testable as an A/B instead of a quote.

PART B  One pointer caveat appended to the reported row (append-only; every other field must stay
  byte-identical) so it stops being the only statement about vLLM on this checkpoint.

Guards (NEG=<case> must ABORT - a guard that cannot fail is a fake pass, wl229):
  N1 new row does not exist (idempotent)
  N2 every boot: model_repo == Qwen/Qwen3.6-27B-FP8
  N3 every boot: bench_ok AND smoke passed AND exactly 12 raw runs AND 4 decode medians AND digest
  N4 within the cell: both digests equal AND port-stripped served commands byte-equal
  N5 the command carries NO --speculative token (this is the plain leg, not a draft boot)
  N6 our image digest == the booked vLLM rows' pin, so cross-row statements do not cross a build
  N7 empty-visible counts READ from the raw runs via the `kind` field (NOT assumed), per boot and
     per task; and reasoning_chars must be 0, i.e. the answer really landed in content
  N8 every cross-row pct is COMPUTED from the shipped row files; a missing row or an implausible
     number aborts
  N9 no stale decision word may survive in the new row OR the appended caveat
  N10 the method text must state the settlement mode, the booked value and the n the row carries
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
NEWROW = "qwen36-27b-fp8-vllm-spark-2026-12"
SGROW = "qwen36-27b-fp8-sglang"
FORUMROW = "qwen36-27b-fp8-vllm-mtp3-spark"
PACKVLLM = "qwen38-27b-nvfp4-packed-vllm-spark"
LABELS = ["wl192-q3627vllm", "wl192-q3627vllmn2"]
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~632-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,660-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (37-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (31-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
MODEWORD = {"pair-inside": "the two boots reproduce inside the bar",
            "range": "the two boots fall OUTSIDE the bar"}
TAGS = {"pair-inside": "median of 2 boots", "range": "RANGE min/max of 2 boots"}


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def r2(x):
    return round(float(x), 2)


def sp(x, y):
    m = min(abs(float(x)), abs(float(y)))
    return 999.0 if m == 0 else round(100.0 * abs(float(x) - float(y)) / m, 2)


def pct(new, base):
    return round(100.0 * (float(new) - float(base)) / float(base), 2)


def strip_port(c):
    return norm(re.sub(r"--port[= ]+\d+", "", str(c or "")))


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
        fail(f"N8 row {row['id']} has {len(rows)} decode rows, expected 4")
    return rows


# ================================================================ read the two boots
per, tt, emp, trun, dig, cmd, mem, sta, smoke, rch = {}, {}, {}, {}, {}, {}, {}, {}, {}, {}
for L in LABELS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"N3 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG in (short + "-repo", "repo"):
        d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead")
    if NEG in (short + "-health", "health"):
        d = dict(d, bench_ok=False)
    if NEG in (short + "-digest", "digest"):
        d = dict(d, engine_image_digest="digest=vllm/vllm-openai@sha256:" + "b" * 64)
    if NEG in (short + "-spec", "spec"):
        d = dict(d, served_command=norm(d.get("served_command")) + " --speculative-config x")
    runs = b.get("runs") or []
    if os.environ.get("BADKIND"):
        runs = [dict(r, kind="k_" + str(r.get("kind"))) for r in runs]
    if NEG == "empty-run" and short == LABELS[1].replace("wl192-", ""):
        runs = [dict(r, text_tail="") for r in runs]
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"N3 {L}: not healthy bench_ok={d.get('bench_ok')} smoke={(d.get('functional_check') or {}).get('passed')}")
    if len(runs) != 12:
        fail(f"N3 {L}: expected 12 bench runs, got {len(runs)}")
    if norm(d.get("model_repo")) != CKPT:
        fail(f"N2 {L}: checkpoint {norm(d.get('model_repo'))} is not {CKPT}")
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if len(dg) < 30:
        fail(f"N3 {L}: no usable image digest")
    dig[L] = dg
    c = strip_port(d.get("served_command") or d.get("command_as_written"))
    if not c:
        fail(f"N3 {L}: no served command recorded")
    if NEG == "cmd-differ" and short == "q3627vllmn2":
        c = c.replace("--max-num-seqs 4", "--max-num-seqs 8")
    cmd[L] = c
    s = d.get("summary") or {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"N3 {L}: summary.{k} has no decode_median")
        per.setdefault(k, {})[short] = float(v)
        tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000))
    # N7: empties READ from raw runs, grouped by the `kind` field (wl239: not label/task)
    byk, ek = {}, {}
    for r in runs:
        kk = str(r.get("kind") or "")
        if kk not in TORDER:
            fail(f"N7 {L}: a run carries kind={kk!r} which is not one of {TORDER} - wrong field, wl79 family")
        byk[kk] = byk.get(kk, 0) + 1
        if len(str(r.get("text_tail") or "").strip()) < 5:
            ek[kk] = ek.get(kk, 0) + 1
    if sorted(byk.values()) != [3, 3, 3, 3]:
        fail(f"N7 {L}: per-kind run counts are not 3 each: {byk}")
    emp[short] = sum(ek.values())
    trun[short] = len(runs)
    rch[short] = sum(int(r.get("reasoning_chars") or 0) for r in runs)
    mem[short] = d.get("mem_avail_ready_gib")
    sta[short] = d.get("startup_s")
    smoke[short] = bool((d.get("functional_check") or {}).get("passed"))
if len(set(dig.values())) != 1:
    fail(f"N4 boots ran different images {sorted(x[-12:] for x in dig.values())}")
DIG = dig[LABELS[0]]
if len(set(cmd.values())) != 1:
    fail("N4 port-stripped commands differ between boots: " +
         " | ".join(f"{L}={c[:70]}" for L, c in sorted(cmd.items())))
CMD = cmd[LABELS[0]]
if "--speculative" in CMD.lower():
    fail("N5 the no-draft boot carries a --speculative flag - it is not a plain leg")
if NEG == "empties-claim":
    for k in emp:
        emp[k] = 3
if any(v != 0 for v in emp.values()):
    fail(f"N7 this vLLM boot returned empty visible replies {emp} - the reasoning-channel caveat from "
         "the sglang lane would have to be carried, and this row was built on the claim of a clean cell")
if any(v != 0 for v in rch.values()):
    fail(f"N7 reasoning_chars is not zero ({rch}) so the answer went to the reasoning channel")

# ================================================================ settlement
SET = {}
for k in TORDER:
    vals = per[k]
    names = sorted(vals)
    if len(names) != 2:
        fail(f"cell {k} has {len(names)} boots")
    spr = sp(vals[names[0]], vals[names[1]])
    if spr > BAR:
        fail(f"N6 two-boot cell {k} spread {spr} pct is OUTSIDE the {BAR} bar - RANGE lane, not this builder")
    SET[k] = {"mode": "pair-inside", "value": r2(statistics.median(vals.values())), "n": 2,
              "range": [r2(min(vals.values())), r2(max(vals.values()))], "spread": spr,
              "pairs": [(spr, names[0], names[1])]}
WORST = max(SET[k]["spread"] for k in TORDER)
print("SETTLEMENT:", {k: (SET[k]["value"], SET[k]["n"], SET[k]["spread"]) for k in TORDER},
      "worst spread", WORST)

# ================================================================ N6 + N8 vs shipped rows
pv = load(PACKVLLM)
pin = norm(pv["engine"].get("image_digest")).replace("digest=", "")
if pin[-16:] != DIG[-16:]:
    fail(f"N6 booked vLLM row pins {pin[-16:]}, our boots ran {DIG[-16:]} - a cross-row statement "
         "would cross an engine build")
sg = load(SGROW)
forum = load(FORUMROW)
if os.path.isfile(rowp(NEWROW)) and not DRY:
    fail(f"N1 new row already exists (idempotent abort): {rowp(NEWROW)}")
if NEG == "exists" and not os.path.isfile(rowp(NEWROW)):
    print("ABORT: N1 negative case 'exists' needs a pre-existing row in the sandbox")
    sys.exit(1)


def pubvals(row):
    return {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(row))}


PUB = {"sglang": pubvals(sg), "vllm_packed": pubvals(pv)}
FO = {}
for m in forum["measurements"]:
    if m.get("provenance") != "forum" or str(m.get("metric")) not in ("decode_code", "decode_essay"):
        continue
    meth = str(m.get("method") or "")
    if "baseline" in meth.lower() or "without MTP" in meth:
        FO[str(m["metric"])] = r2(float(m["value"]))
if sorted(FO) != ["decode_code", "decode_essay"]:
    fail(f"N8 could not isolate the forum BASELINE (no-MTP) cells, got {FO}")
XS = {k: pct(SET[k]["value"], PUB["sglang"][k]) for k in TORDER}
FS = {kk: pct(SET["code" if kk == "decode_code" else "essay"]["value"], v) for kk, v in FO.items()}
for k in TORDER:
    if not (-100.0 <= XS[k] <= 100.0):
        fail(f"N8 implausible cross-engine number {k} = {XS[k]} pct")
SAYSIGN = ("with SGLang faster on every task" if all(v < 0 for v in XS.values())
           else ("with vLLM faster on every task" if all(v > 0 for v in XS.values())
                 else "and the sign is not consistent across tasks"))
for kk, v in FO.items():
    if abs(FS[kk]) > 5.0:
        fail(f"N8 forum reproduction delta {kk} = {FS[kk]} pct is too large to call a reproduction")
print("CROSS-ENGINE vLLM vs sglang (same checkpoint):", XS)
print("FORUM BASELINE vs BOX:", FO, "->", FS)


def emptycode():
    return ", ".join(f"{b} {emp[b]}/{trun[b]}" for b in sorted(emp))


# ================================================================ PART A: the row
def meas_block():
    names = sorted(per["summ_1k"])
    base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
            f"{len(LABELS)} container boot(s) of the PUBLIC image {IMG}, all on digest {DIG} "
            f"(labels {', '.join(LABELS)}), served with the plain no-draft command: {CMD} (verbatim in "
            "engine.config; the boots differed only in --port, proved byte-equal after --port is "
            "stripped). Bench = openai_bench.py streaming /v1/chat/completions, single stream, one "
            "warm-up discarded, fresh nonce per prompt (cold prefill), median of 3 runs PER BOOT; the "
            "booked value is the median of the two boots and 'range' is their min/max, so 'n' counts "
            "the boots behind the number.")
    meas = []
    for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
        st, v = SET[k], per[k]
        meth = (base + f"; {ttag}; boot medians " + " / ".join(f"{v[b]} ({b})" for b in names) +
                " tok/s; pairwise spread " + " / ".join(f"{a}{b2} {s}" for s, a, b2 in st["pairs"]) +
                f" pct; {MODEWORD[st['mode']]} -> booked value {st['value']} = {TAGS[st['mode']]}")
        meas.append({"id": f"box-{RUNDATE}-v36nd-{idx:02d}", "metric": metric,
                     "value": st["value"], "unit": "tok/s", "concurrency": 1, "stat": "median",
                     "provenance": "box", "date": RUNDATE, "n": st["n"], "method": meth,
                     "range": st["range"], "note": "long-prompt run" if k == "summ_8k" else None})
    for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
        vals = tt[k]
        meas.append({"id": f"box-{RUNDATE}-v36nd-{idx:02d}", "metric": "ttft_ms",
                     "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1,
                     "stat": "median", "provenance": "box", "date": RUNDATE, "n": len(vals),
                     "method": ("Time to first token: median of the 3 runs per boot, then the median of "
                                f"the boot medians. Per-boot medians (ms) {vals}; same boot set, checkpoint "
                                "and image digest as the decode rows on this row; " +
                                ("long-prompt prefill ~4,660 tokens" if k == "summ_8k" else
                                 "short-prompt prefill ~632 tokens")),
                     "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


def n9(row_or_text, who):
    blob = json.dumps(row_or_text, ensure_ascii=False) if not isinstance(row_or_text, str) else row_or_text
    for w in ("pending", "queued", "No numbers yet", "third boot"):
        if re.search(r"\b" + w + r"\b", blob, re.I):
            fail(f"N9 {who}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"N9 {who}: text still claims n=1")


rowA = {
    "id": NEWROW,
    "title": "Qwen3.6-27B FP8 — vLLM v0.32.0, NO speculative decode, DGX Spark engine control",
    "slug_note": ("The vLLM baseline this checkpoint never had: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
                  " tok/s single-stream over 2 boots, every task reproducing inside the 6.9 pct bar "
                  f"(worst {WORST} pct). It reproduces the forum-reported bare speed to "
                  f"{max(abs(v) for v in FS.values()):.2f} pct and sits within "
                  f"{max(abs(v) for v in XS.values()):.1f} pct of the SGLang row for the same weights."),
    "model": sg["model"],
    "status": "measured",
    "variation": dict(sg["variation"]),
    "engine": {"id": "vllm", "config": CMD, "image": IMG, "requires_fork": False,
               "draft_model": None, "spec_decode": "none",
               "flags": ["--max-model-len 16384", "--max-num-seqs 4", "--gpu-memory-utilization 0.50"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": 36, "disk_gb": 28, "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: --gpu-memory-utilization 0.50 against "
                               "30.9 GB of FP8 weights (du -sbL proved 30,890,034,217 B on snapshot "
                               f"a56219b8202864dc6d3e565be5ff1eea01f54cb4) left MemAvailable " +
                               " / ".join(f"{mem[b]} GiB" for b in sorted(mem)) +
                               " at the health line; cold start to ready " +
                               " / ".join(f"{sta[b]} s" for b in sorted(sta)) +
                               ". The same flag set the booked packed-Qwen3.8 vLLM row uses, so the two "
                               "vLLM cells differ only in the weights.")},
    "capabilities": dict(sg.get("capabilities") or {}),
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": f"curl http://127.0.0.1:30223/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("NOT A CARD RECIPE - THIS IS A CONTROL. The only vLLM recipe the directory carries for this "
         "checkpoint is the forum thread's MTP=3 command; this row is vLLM with NO speculative flag at "
         "all (guard N5 proves --speculative is absent from both boots). Its job is to be the A side of "
         "that claim, so works_as_written here certifies OUR boot, not the forum command."),
        ("REPLICATION: 2 boots (wl192-q3627vllm DONE 06:03, wl192-q3627vllmn2 DONE 06:27), same image "
         "digest " + DIG[-27:] + ", commands byte-equal after --port is stripped. Worst per-task "
         f"boot-to-boot spread {WORST} pct (" +
         ", ".join(f"{k} {SET[k]['spread']}" for k in TORDER) + "), so each task ships as a POINT at "
         "n=2 and no cell needed a further boot."),
        ("THIS ONE ANSWERS IN THE VISIBLE CHANNEL - computed from the raw run rows, not assumed: empty "
         "visible-reply runs were " + emptycode() + " of 12, and reasoning_chars summed to 0 on both "
         "boots. That is the opposite of the sglang BF16-head lane, where the 512-token code and essay "
         "probes came back empty 8-11 of 12 (wl218c). So these medians measure a usable answer, not "
         "just token generation, and the engine - not the checkpoint - decides that."),
        ("A FORUM NUMBER REPRODUCED: row " + FORUMROW + " (provenance forum, 2026-04-23) "
         "claims " + " / ".join(f"{v} tok/s" for k, v in sorted(FO.items())) + " bare on the code and "
         "essay prompts; our box measures " +
         " / ".join(f"{SET['code' if k == 'decode_code' else 'essay']['value']}" for k, _v in sorted(FO.items())) +
         " tok/s, i.e. " + " / ".join(f"{FS[k]:+.2f}" for k, _v in sorted(FO.items())) +
         " pct. A reported figure reproducing that closely is why its MTP=3 claim (14.5 / 15.8) is worth "
         "booting rather than quoting - that leg is running on this box now as queue label q3627vllmmtp, "
         "and its own row is booked separately once it settles."),
        ("CROSS-ENGINE AGREEMENT WITH NO DRAFT: the same checkpoint under SGLang (row " + SGROW +
         ", " + " / ".join(str(PUB["sglang"][k]) for k in TORDER) + " tok/s) sits " +
         " / ".join(f"{XS[k]:+.1f}" for k in TORDER) + " pct from this vLLM row, so on a Spark the engine "
         "choice moves plain decode of this dense FP8 model by at most "
         f"{max(abs(v) for v in XS.values()):.1f} pct, " + SAYSIGN + ". Any draft "
         "gain quoted against one engine can therefore be read against the other, but the engine is not "
         "a free variable if you are chasing the last percent."),
        ("Deviation recorded by the runner: served inside the public container with --network host (the "
         "card publishes the same port on the host); the boots differed only in --port."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + CKPT, "kind": "model",
                 "note": "official FP8 weights, snapshot a56219b8 (cached, size proved per file)"},
                {"url": "https://huggingface.co/RadixArk/Qwen3.8-27B-NVFP4", "kind": "model",
                 "note": "the other vLLM row this cell shares an image digest with"}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
if NEG == "stale":
    rowA["caveats"].append("a third boot is pending, this ships as n=1 for now")
n9(rowA, NEWROW)

# ================================================================ PART B: caveat on the forum row
CAV = ("OUR BOX REPRODUCES THE BASELINE CELLS OF THIS ROW. Row " + NEWROW +
       " (box tier, 2026-12-02, vLLM " + IMG + " digest " + DIG[-27:] + ", n=2 boots, spread "
       f"{WORST} pct worst) measures the bare no-draft speed this row quotes from a forum post: code " +
       f"{SET['code']['value']} vs the reported {FO['decode_code']} ({FS['decode_code']:+.1f} pct) and "
       "essay " + f"{SET['essay']['value']} vs the reported {FO['decode_essay']} ({FS['decode_essay']:+.1f} pct). "
       "The MTP=3 cells (14.5 code / 15.8 essay) are still forum-only on this box: the forum command "
       "itself is not a canonical recipe, so no boot here certifies it. Read the two rows together: the "
       "baseline is solid, the doubling is not yet ours.")
if NEG == "stale-b":
    CAV += " a third boot is pending"
n9(CAV, FORUMROW + " caveat")

# ---- append-only proof for the forum row ----
# This file stores some arrays as inline objects, so a full json.dump would explode those lines and
# bury the real change in a whole-file diff. Append at TEXT level inside the caveats array instead,
# then PROVE by re-parse that caveats gained exactly this one element and nothing else moved.
fpath = rowp(FORUMROW)
orig = open(fpath).read()
fo = json.loads(orig)
if CAV in [norm(c) for c in (fo.get("caveats") or [])]:
    fail("PART B already appended (idempotent abort)")
ANCHOR = '\n  "caveats": ['
if orig.count(ANCHOR) != 1:
    fail(f"PART B anchor {ANCHOR!r} occurs {orig.count(ANCHOR)} times, expected exactly 1")
head, rest = orig.split(ANCHOR, 1)
depth = 1
i = 0
while i < len(rest):
    ch = rest[i]
    if ch == "[":
        depth += 1
    elif ch == "]":
        depth -= 1
        if depth == 0:
            break
    elif ch == '"':
        j = i + 1
        while j < len(rest):
            if rest[j] == "\\":
                j += 2
                continue
            if rest[j] == '"':
                break
            j += 1
        i = j
    i += 1
if depth != 0:
    fail("PART B could not find the closing bracket of the caveats array")
body = rest[:i]                    # everything inside the array, up to but NOT including ']'
if not body.strip():
    fail("PART B the caveats array is empty - this appender assumes at least one existing element")
mt = re.search(r"\n([ ]*)$", body)
if not mt:
    fail("PART B the caveats closing bracket is not on its own line - appender cannot place the element")
close_indent = mt.group(1)         # indent of ']' itself
eb = re.search(r"\n([ ]*)\"", body)
if not eb:
    fail("PART B could not read the element indent of the caveats array")
elem_indent = eb.group(1)
if len(elem_indent) != len(close_indent) + 2:
    fail(f"PART B unexpected indents close={close_indent!r} elem={elem_indent!r}")
tail = body[len(body.rstrip()):]   # exactly the newline + bracket indent that precedes ']'
newtext = (head + ANCHOR + body.rstrip() + ",\n" + elem_indent +
           json.dumps(CAV, ensure_ascii=False) + tail + rest[i:])
nb = json.loads(newtext)
# positional proof: exactly one modified line (the previous last element gains a comma) + one inserted line
ol, nl = orig.splitlines(), newtext.splitlines()
d0 = next((x for x in range(len(ol)) if x >= len(nl) or ol[x] != nl[x]), None)
if len(ol) + 1 != len(nl):
    fail(f"PART B line count went {len(ol)} -> {len(nl)}, expected +1")
if d0 is None:
    fail("PART B the text is unchanged")
k = d0
if ol[k] + "," != nl[k]:
    fail(f"PART B the changed line is not just a gained comma:\n  old {ol[k][-60:]!r}\n  new {nl[k][-60:]!r}")
if json.loads(nl[k + 1].rstrip().rstrip(",")) != CAV:
    fail("PART B the inserted line is not the new caveat")
if ol[k + 1:] != nl[k + 2:]:
    fail("PART B text after the insertion point is not verbatim")
if [norm(c) for c in nb["caveats"]] != [norm(c) for c in (fo.get("caveats") or [])] + [norm(CAV)]:
    fail("PART B re-parse shows the caveats array is not old-plus-exactly-this-element")
if json.dumps({k: v for k, v in nb.items() if k != "caveats"}, sort_keys=True) != \
        json.dumps({k: v for k, v in fo.items() if k != "caveats"}, sort_keys=True):
    fail("PART B touched something other than caveats")
if len(nb["caveats"]) != len(fo["caveats"]) + 1:
    fail("PART B caveat count did not grow by exactly 1")

print("\nSUMMARY")
print("  vllm no-draft : " + " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
      f" tok/s (n=2, worst spread {WORST} pct)")
print("  forum baseline reproduced: " + " / ".join(f"{k} {FO[k]} -> {FS[k]:+.1f} pct" for k in sorted(FO)))
print("  vs sglang same checkpoint: " + " / ".join(f"{k} {XS[k]:+.1f} pct" for k in TORDER))
print("  empty visible replies: " + emptycode() + " of 12, reasoning_chars " +
      " / ".join(str(rch[b]) for b in sorted(rch)))
ids = [m["id"] for m in rowA["measurements"]]
if len(set(ids)) != len(ids):
    fail("measurement ids collide")
if not rowA["measurements"]:
    fail("N-EMPTY: zero measurements (wl91 family)")
for (k, _m, _t), mm in zip(TASKS, [m for m in rowA["measurements"] if str(m["metric"]).startswith("decode")]):
    if MODEWORD[SET[k]["mode"]] not in mm["method"]:
        fail(f"N10 {k}: method text does not state the settlement mode")
    if f"{SET[k]['value']} = " not in mm["method"]:
        fail(f"N10 {k}: method text does not carry the booked value")
    if mm["n"] != SET[k]["n"]:
        fail(f"N10 {k}: n={mm['n']} disagrees with the settlement n={SET[k]['n']}")

if DRY:
    print(f"DRY would write {rowp(NEWROW)} ({len(json.dumps(rowA))} B) + append 1 caveat to {FORUMROW}")
    sys.exit(0)
json.dump(rowA, open(rowp(NEWROW), "w"), indent=2, ensure_ascii=False)
open(rowp(NEWROW), "a").write("\n")
print(f"WROTE {rowp(NEWROW)} sha16 {sha16(rowp(NEWROW))}")
oldsha = sha16(fpath)
open(fpath, "w").write(newtext)
if sha16(fpath) == oldsha:
    fail("PART B the forum row file did not change")
if json.load(open(fpath))["id"] != FORUMROW:
    fail("PART B the forum row is unreadable after the text append")
print(f"APPENDED-CAVEAT {fpath} sha16 {sha16(fpath)} (was {oldsha}, caveats "
      f"{len(fo['caveats'])} -> {len(json.load(open(fpath))['caveats'])})")
print("OK")
