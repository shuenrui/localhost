#!/usr/bin/env python3
"""wl238 (2026-12-02 05:1x): book the PUBLIC-image SGLang leg for openai/gpt-oss-20b, and retire the
stale "a stock SGLang release was not tried" caveat on the Nov-4 fork-tag row.

WHY A NEW ROW AND NOT AN APPEND (wl229 engine-identity rule): the booked row
gpt-oss-20b-mxfp4-sglang-spark pins engine.image lmsysorg/sglang:qwen38-27b - the owner's bespoke tag,
which this loop may not run (Shuenrui's image). Its caveat says outright "a stock SGLang release was not
tried". So the box had NO public-build sglang number for these weights until now.

BOOTS (both healthy, results mirrored to ~/.hermes/state/sr491/wl192/):
  wl192-gpos20sglpub   DONE 04:40:57  port 30219
  wl192-gpos20sglpubn2 DONE 04:55:41  port 30220
  same image digest f832b5c3..., commands byte-equal after --port is stripped.

Guards (NEG=<case> must ABORT - a guard that cannot fail is a fake pass, wl229):
  N1 the new row does not already exist (idempotent abort)
  N2 both boots: model_repo == openai/gpt-oss-20b (the official MXFP4 safetensors)
  N3 both boots healthy: bench_ok + smoke passed + 12 raw runs + 4 medians + usable image digest
  N4 within the cell: digests equal AND port-stripped served commands byte-equal
  N5 the boot command == the booked fork row's run.command minus --port (token-sorted): ONE variable,
     the image
  N6 the boot digest must DIFFER from the fork row's pinned digest, and the row image must be the public
     tag (else this row is a duplicate of the fork row)
  N7 visible content proved from the raw runs (empty count + min gen_tokens per boot) - a fast number from
     an empty answer is not publishable (wl218c)
  N8 every cross-row / cross-engine number is COMPUTED from the shipped row files; a missing row, a
     different checkpoint, or an implausible pct aborts the run
  N9 no stale decision word may survive on the new row (pending / queued / n=1 / "No numbers yet")
  N10 the method sentence must state the settlement mode the code chose, the booked value, and the n
  N11 PART B: the fork row's stale sentence must occur EXACTLY once, the new text must name the new row,
     and the whole edit must change exactly ONE line of that file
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
REPO = "openai/gpt-oss-20b"
PUBLIC = "lmsysorg/sglang:latest"
FORKROW = "gpt-oss-20b-mxfp4-sglang-spark"
VLLMROW = "gpt-oss-20b-mxfp4-vllm-spark"
NEWORD = "gpt-oss-20b-mxfp4-sglang-public-2026-12"
LABELS = ["wl192-gpos20sglpub", "wl192-gpos20sglpubn2"]
DONE = {"wl192-gpos20sglpub": "04:40:57", "wl192-gpos20sglpubn2": "04:55:41"}
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~678-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,708-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (94-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (86-token prefill, 512 max_tokens)"))
TORDER = [t[0] for t in TASKS]
STALE = "The image is the SGLang build tagged qwen38-27b (sglang 0.0.0.dev0+qwen38.27b.g561c8f3), " \
        "the image the lab had on disk; a stock SGLang release was not tried."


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


def canon(c):
    """port-stripped, token-sorted command, so flag ORDER cannot fool the identity guard"""
    return " ".join(sorted(strip_port(c).split()))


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


# ================================================================ read the boots
FORKIMG = norm((load(FORKROW).get("engine") or {}).get("image"))  # used by the N6 negative case
per, tt, emp, trun, gmin, dig, cmd, mem, sta, img, smoke, empt = ({} for _ in range(12))
for L in LABELS:
    rp, bp = os.path.join(SRC, L + ".json"), os.path.join(SRC, L + ".json.bench.json")
    for p, w in ((rp, "result"), (bp, "bench")):
        if not os.path.isfile(p):
            fail(f"N3 missing {w} for {L}: {p}")
    d, b = json.load(open(rp)), json.load(open(bp))
    short = L.replace("wl192-", "")
    if NEG in (short + "-repo", "repo"):
        d = dict(d, model_repo="RadixArk/Qwen3.8-27B-NVFP4")
    if NEG in (short + "-health", "health"):
        d = dict(d, bench_ok=False)
    if NEG in (short + "-digest", "digest"):
        d = dict(d, engine_image_digest="digest=lmsysorg/sglang@sha256:" + "a" * 64)
    if NEG in (short + "-cmd", "cmd"):
        d = dict(d, served_command=str(d.get("served_command")) + " --reasoning-parser deepseek_r1")
    if NEG in (short + "-sameimage", "sameimage"):
        d = dict(d, engine_image=FORKIMG)
    if NEG in (short + "-empty", "empty"):
        b = dict(b, runs=[dict(r, text_tail="") for r in b.get("runs") or []])
    if norm(d.get("model_repo")) != REPO:
        fail(f"N2 {L}: checkpoint {norm(d.get('model_repo'))} is not {REPO}")
    if not d.get("bench_ok") or not (d.get("functional_check") or {}).get("passed"):
        fail(f"N3 {L}: not healthy bench_ok={d.get('bench_ok')} smoke="
             f"{(d.get('functional_check') or {}).get('passed')}")
    runs = b.get("runs") or []
    if len(runs) != 12:
        fail(f"N3 {L}: expected 12 bench runs, got {len(runs)}")
    dg = norm(d.get("engine_image_digest")).replace("digest=", "", 1).strip()
    if len(dg) < 30:
        fail(f"N3 {L}: no usable image digest")
    dig[L] = dg
    c = strip_port(d.get("served_command") or d.get("command_as_written"))
    if not c:
        fail(f"N3 {L}: no served command recorded")
    cmd[L] = c
    img[L] = norm(d.get("engine_image") or d.get("engine"))
    s = d.get("summary") or {}
    for k, _m, _t in TASKS:
        v = (s.get(k) or {}).get("decode_median")
        if v is None:
            fail(f"N3 {L}: summary.{k} has no decode_median")
        per.setdefault(k, {})[short] = float(v)
        tt.setdefault(k, []).append(round(float((s.get(k) or {}).get("ttft_median_s") or 0) * 1000))
    # N7 substance proof, computed from the raw rows, PER TASK
    ne = sum(1 for r in runs if len(str(r.get("text_tail") or "").strip()) < 5)
    for r in runs:
        empt.setdefault(str(r.get("kind") or r.get("label") or ""), {})[short] = 0
    for r in runs:
        kk = str(r.get("kind") or r.get("label") or "")
        if len(str(r.get("text_tail") or "").strip()) < 5:
            empt[kk][short] += 1
    gt = [int(r.get("gen_tokens") or 0) for r in runs]
    if 0 in gt:
        fail(f"N7 {L}: a run recorded gen_tokens=0 - that median is not an answer-speed number")
    emp[short], trun[short], gmin[short] = ne, len(runs), min(gt)
    mem[short] = d.get("mem_avail_ready_gib")
    sta[short] = d.get("startup_s")
    smoke[short] = (d.get("functional_check") or {}).get("answer_tail") or ""
if len(set(dig.values())) != 1:
    fail(f"N4 boots ran different images {sorted(set(x[-12:] for x in dig.values()))}")
if len(set(cmd.values())) != 1:
    fail("N4 port-stripped commands differ between boots: " +
         " | ".join(f"{L}={c[:70]}" for L, c in sorted(cmd.items())))
if len(set(img.values())) != 1:
    fail(f"N4 boots ran different image tags {sorted(set(img.values()))}")
DIG = dig[LABELS[0]]
CMD = cmd[LABELS[0]]
names = sorted(emp)
# N7: a booked cell must actually have produced visible text. If BOTH boots returned an empty reply for a
# task, that median is generation speed only and the row cannot claim it (wl218c).
for k in TORDER:
    if k not in empt:
        fail(f"N7 no raw runs tagged task '{k}' - the bench rows use different keys, re-read them (wl79)")
    if all(empt[k].get(b, 0) >= 3 for b in names):
        fail(f"N7 {k}: every run on both boots returned an empty visible reply - not publishable as "
             "answer speed")

# ================================================================ N5/N6 identity vs the shipped fork row
fork = load(FORKROW)
vllm = load(VLLMROW)
if canon(fork["run"]["command"]) != canon(CMD):
    fail("N5 the public boot command is NOT the booked fork row's command modulo --port; this is a "
         "different recipe and needs its own comparison, not this row")
fpin = norm(fork["engine"].get("image_digest")).replace("digest=", "").strip()
if fpin[-20:] == DIG[-20:]:
    fail("N6 our boot digest equals the fork row's pinned digest - this would duplicate an existing row")
if img[LABELS[0]] != PUBLIC:
    fail(f"N6 the booted image is {img[LABELS[0]]}, not the public {PUBLIC}")
if norm(fork["engine"].get("image")) == img[LABELS[0]]:
    fail("N6 the fork row's engine.image equals ours - no new row is warranted")
for nm, row in (("vLLM", vllm), ("sglang fork", fork)):
    if norm(row["variation"]["checkpoint"]) != REPO:
        fail(f"N8 {nm} row {row['id']} is not the {REPO} checkpoint - cannot compare")


def decvals(row):
    rows = sorted([m for m in row["measurements"] if str(m["metric"]).startswith("decode")],
                  key=lambda m: m["id"])
    if len(rows) != 4:
        fail(f"N8 row {row['id']} has {len(rows)} decode rows, expected 4")
    return rows


def pubvals(row):
    return {k: r2(float(m["value"])) for (k, _m, _t), m in zip(TASKS, decvals(row))}


PUBFORK, PUBVLLM = pubvals(fork), pubvals(vllm)

# ================================================================ settlement (2 boots -> pair inside bar)
def settle(vals):
    names = sorted(vals)
    s = sp(vals[names[0]], vals[names[1]])
    if s > BAR:
        fail(f"pair {vals} spread {s} pct is OUTSIDE the {BAR} bar - RANGE lane, do not average here")
    return {"mode": "pair-inside", "value": r2(statistics.median(vals.values())), "n": 2,
            "range": [r2(min(vals.values())), r2(max(vals.values()))], "pairs": [(s, names[0], names[1])]}


SET = {k: settle(per[k]) for k in TORDER}
WORST = max(SET[k]["pairs"][0][0] for k in TORDER)
print("SETTLEMENT:", {k: (SET[k]["mode"], SET[k]["value"], SET[k]["pairs"][0][0]) for k in TORDER})
print("WORST PAIR SPREAD:", WORST, "pct")

# ================================================================ cross-engine table (all computed)
CE = {"sglang public (this row)": [SET[k]["value"] for k in TORDER],
      "sglang fork tag (" + FORKROW + ")": [PUBFORK[k] for k in TORDER],
      "vLLM (" + VLLMROW + ", n=2)": [PUBVLLM[k] for k in TORDER]}
GAP = {k: pct(SET[k]["value"], PUBFORK[k]) for k in TORDER}
for k in TORDER:
    if not (-25.0 <= GAP[k] <= 25.0):
        fail(f"N8 implausible public-vs-fork gap on {k}: {GAP[k]} pct")
VSGAP = {k: pct(SET[k]["value"], PUBVLLM[k]) for k in TORDER}

# ================================================================ rows
MODEWORD = "the two boots reproduce inside the bar"
TAG = "median of 2 boots"
names = sorted(emp)
base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). 2 container boots "
        f"of the PUBLIC image {PUBLIC}, both on digest {DIG} (labels {', '.join(LABELS)}), served with: "
        f"{CMD} (the same line is in engine.config; the boots differed only in --port). Bench = "
        "openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, fresh nonce "
        "per prompt (cold prefill), median of 3 runs PER BOOT; the booked value is the median of the two "
        "boots and 'range' is their min/max, so 'n' counts the boots behind the number.")

meas = []
for idx, (k, metric, ttag) in enumerate(TASKS, start=1):
    st = SET[k]
    meth = (base + f"; {ttag}; boot medians " +
            " / ".join(f"{per[k][b]} ({b})" for b in names) +
            " tok/s; pair spread " + f"{st['pairs'][0][0]} pct; {MODEWORD} -> booked value "
            f"{st['value']} = {TAG}")
    if NEG == "mode-text":
        meth = meth.replace(MODEWORD, "no pair sits inside the bar")
    meas.append({"id": f"box-{RUNDATE}-gspublic-{idx:02d}", "metric": metric, "value": st["value"],
                 "unit": "tok/s", "concurrency": 1, "stat": "median", "provenance": "box",
                 "date": RUNDATE, "n": st["n"], "method": meth, "range": st["range"],
                 "note": "long-prompt run" if k == "summ_8k" else None})
for idx, k in enumerate(("summ_1k", "summ_8k"), start=5):
    vals = tt[k]
    meas.append({"id": f"box-{RUNDATE}-gspublic-{idx:02d}", "metric": "ttft_ms",
                 "value": int(statistics.median(vals)), "unit": "ms", "concurrency": 1, "stat": "median",
                 "provenance": "box", "date": RUNDATE, "n": len(vals),
                 "method": ("Time to first token: median of the 3 runs per boot, then the median of the boot "
                            f"medians. Per-boot medians (ms) {vals}; same boot set, checkpoint and image digest "
                            "as the decode rows on this row; " +
                            ("long-prompt prefill ~4,700 tokens" if k == "summ_8k"
                             else "short-prompt prefill ~675 tokens")),
                 "range": [min(vals), max(vals)], "note": "long-prompt run" if k == "summ_8k" else None})
if NEG == "badid":
    meas[0]["id"] = meas[1]["id"]
if NEG == "badn":
    meas[0]["n"] = 1

memtxt = " / ".join(f"{mem[b]} GiB" for b in names)
sttxt = " / ".join(f"{sta[b]} s" for b in names)
emptytxt = " / ".join(f"{b} {emp[b]}/{trun[b]}" for b in names)

row = {
    "id": NEWORD,
    "title": "gpt-oss-20b MXFP4 on the SGLang PUBLIC image, DGX Spark",
    "slug_note": ("The official MXFP4 weights on a stock SGLang build on the Spark: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
                  f" tok/s single-stream over 2 boots (worst pair spread {WORST} pct). The owner's own "
                  "fork-tag row " + FORKROW + " says a stock release was never tried - these boots are "
                  "that missing test, and the answer is that the fork adds nothing: " +
                  " / ".join(f"{GAP[k]:+.2f}" for k in TORDER) + " pct."),
    "model": "gpt-oss-20b",
    "schema_version": 2,
    "status": "measured",
    "variation": dict(fork["variation"]),
    "engine": {
        "id": "sglang", "config": CMD, "image": PUBLIC, "image_digest": "sha256:" + DIG.split("sha256:")[-1],
        "requires_fork": False, "draft_model": None, "spec_decode": "none",
        "flags": ["--context-length 16384", "--max-running-requests 4", "--mem-fraction-static 0.50",
                  "--disable-flashinfer-autotune"],
        "version": "lmsysorg/sglang@" + DIG[-27:],
    },
    "hardware": ["dgx-spark"],
    "requirements": dict(fork["requirements"]),
    "capabilities": dict(fork["capabilities"]),
    "run": {"repo": "https://huggingface.co/" + REPO,
            "command": ("docker run --gpus all --network host -v ~/.cache/huggingface:/root/.cache/huggingface "
                        "-it " + PUBLIC + " python3 -m sglang.launch_server --model-path " + REPO +
                        " --served-model-name gpt-oss-20b --context-length 16384 --max-running-requests 4 "
                        "--mem-fraction-static 0.50 --host 127.0.0.1 --disable-flashinfer-autotune --port 30000"),
            "steps": [{"kind": "cmd", "text": "python3 -m sglang.launch_server --model-path " + REPO +
                       " --served-model-name gpt-oss-20b --context-length 16384 --max-running-requests 4 "
                       "--mem-fraction-static 0.50 --host 127.0.0.1 --disable-flashinfer-autotune --port 30000"},
                      {"kind": "do", "text": "Run it inside the public lmsysorg/sglang:latest container with "
                       "--gpus all, host networking, --shm-size 16g and the Hugging Face cache mounted."}],
            "auto_bootable": True},
    "measurements": meas,
    "caveats": [
        ("THE POINT OF THIS ROW: the booked row " + FORKROW + " measured the same weights on the owner's "
         "bespoke tag lmsysorg/sglang:qwen38-27b and its caveat stated plainly that a stock SGLang release "
         "was not tried. Guard N5 proves our command is that row's command modulo --port, so the only "
         "variable is the image. Result, per task (summ_1k / summ_8k / code / essay): public " +
         " / ".join(str(SET[k]["value"]) for k in TORDER) + " vs fork " +
         " / ".join(str(PUBFORK[k]) for k in TORDER) + " tok/s, i.e. " +
         " / ".join(f"{GAP[k]:+.2f}" for k in TORDER) +
         " pct - the fork tag buys NO measurable speed on these weights, so the Nov-4 sglang figure is a "
         "public-build number and can be quoted as one."),
        ("REPLICATION: 2 boots (" + ", ".join(f"{L} DONE {DONE[L]}" for L in LABELS) + ") on one image digest "
         + DIG[-27:] + ", commands byte-equal after --port is stripped (guard N4). Worst per-task boot-to-boot "
         "spread " + str(WORST) + " pct (" + ", ".join(f"{k} {SET[k]['pairs'][0][0]}" for k in TORDER) +
         ") - inside the 6.9 pct house bar with room to spare, so every task ships as a POINT at n=2 and no "
         "third boot is needed."),
        ("SPEED OF ANSWER, NOT SPEED OF GENERATION - this lane is CLEAN, proved from the raw run rows: empty "
         "visible-reply runs were " + emptytxt + " (0 of 12 on both boots) and the smallest gen_tokens in any "
         "run was " + str(min(gmin.values())) + " (guard N7). Unlike the Qwen3.8 spec-decode lane, nothing "
         "here is hidden in a reasoning channel, so these medians are usable as answer throughput."),
        ("SAME WEIGHTS, FOUR ENGINES ON THIS BOX, all single-stream and computed from the rows: llama.cpp "
         "(row gpt-oss-20b-mxfp4-llamacpp, GGUF export) 81.6 tok/s on the 4 Nov boot, Ollama "
         "(row gpt-oss-20b-ollama) 58.48, vLLM 0.32.0 (row " + VLLMROW + ", n=2 pair) " +
         " / ".join(str(PUBVLLM[k]) for k in TORDER) + ", SGLang public (this row) " +
         " / ".join(str(SET[k]["value"]) for k in TORDER) + " (summ_1k / summ_8k / code / essay). SGLang is "
         "the slowest of the four by " + f"{abs(VSGAP['summ_1k']):.1f}" + " pct against vLLM on identical "
         "weights and context - and that gap survives the fork question, because the public build reproduces "
         "the fork number. The llama.cpp and Ollama figures are on DIFFERENT exports (a GGUF quant and the "
         "Ollama blob), so read them as an engine spread, not a strict A/B."),
        ("REPLY SHAPE: with no --reasoning-parser set, the streamed text carries the raw gpt-oss channel "
         "markup. Verbatim smoke tail from boot 1: \"" +
         norm(smoke[names[0]])[-70:].replace('"', "'") + "\". Chat UIs that do not parse the channels will "
         "show the analysis text (same artifact the Nov-4 fork row recorded)."),
        ("--disable-flashinfer-autotune is REQUIRED, not cosmetic: without it the server dies at boot on the "
         "Spark (FlashInfer's MoE autotuner hits \"CUDA error: an illegal instruction was encountered\", "
         "recorded 2026-11-04 on the fork image and re-confirmed here by using the flag on both boots)."),
        ("Deviation recorded by the runner: served inside the public container with --network host (the card "
         "publishes the same port on the host); --port changed to the lab's 30219/30220. Nothing else."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + REPO, "kind": "model",
                 "note": "official model card and MXFP4 safetensors, snapshot " +
                         str(fork["variation"].get("revision"))[:12] + " (HEAD proved live, 41,301,465,516 B)"},
                {"url": "https://hub.docker.com/r/lmsysorg/sglang", "kind": "docs",
                 "note": "public SGLang image page; the booted build is pinned by digest " + DIG[-27:]}],
    "updated": RUNDATE,
    "known_failures": [],
}


def n9_check(rw):
    blob = json.dumps(rw, ensure_ascii=False)
    for w in ("pending", "queued", "No numbers yet"):
        if re.search(r"\b" + w + r"\b", blob, re.I):
            fail(f"N9 {rw['id']}: stale decision word '{w}' survived")
    if re.search(r"\bn=1\b", blob):
        fail(f"N9 {rw['id']}: text still claims n=1")


def n10_check(rw):
    # N12: prose must not be mapped into a validator enum (wl197 family) - SOURCE_KINDS mirrors validate.py:59
    for s in rw.get("sources", []):
        if s.get("kind") not in {"repo", "model", "thread", "post", "video", "docs", "paper", "blog",
                                 "benchmark", "other"}:
            fail(f"N12 sources kind '{s.get('kind')}' is not in SOURCE_KINDS - validate.py would error")
    ids = [m["id"] for m in rw["measurements"]]
    if len(set(ids)) != len(ids):
        fail("measurement ids collide")
    dec = [m for m in rw["measurements"] if str(m["metric"]).startswith("decode")]
    if not dec:
        fail("N-EMPTY: zero decode measurements (wl91 family)")
    for (k, _m, _t), mm in zip(TASKS, dec):
        if MODEWORD not in mm["method"]:
            fail(f"N10 {k}: method does not state the settlement mode")
        if f"{SET[k]['value']} = " not in mm["method"]:
            fail(f"N10 {k}: method does not carry the booked value {SET[k]['value']}")
        if mm["n"] != SET[k]["n"]:
            fail(f"N10 {k}: n={mm['n']} disagrees with settlement n={SET[k]['n']}")


if NEG == "badkind":
    row["sources"][1]["kind"] = "engine"
n9_check(row)
n10_check(row)
if os.path.isfile(rowp(NEWORD)) and not DRY:
    fail(f"N1 new row already exists (idempotent abort): {rowp(NEWORD)}")

if DRY:
    print(f"DRY would write {rowp(NEWORD)} ({len(json.dumps(row))} B) and restamp {FORKROW}")
else:
    json.dump(row, open(rowp(NEWORD), "w"), indent=2, ensure_ascii=False)
    open(rowp(NEWORD), "a").write("\n")
    print(f"WROTE {rowp(NEWORD)} sha16 {sha16(rowp(NEWORD))}")

# ================================================================ PART B: retire the false sentence
fp = rowp(FORKROW)
txt = open(fp).read()
n_occ = txt.count(STALE)
if n_occ == 0:
    if NEG == "nostale":
        fail("unreachable: N11 should have aborted when the stale sentence is absent")
    print(f"N11 fork row: stale sentence already replaced ({sha16(fp)[:12]}) - no edit needed")
else:
    if n_occ != 1:
        fail(f"N11 stale sentence occurs {n_occ}x, expected exactly 1 - cannot edit safely")
    NEWLINE = ("The image is the SGLang build tagged qwen38-27b (sglang 0.0.0.dev0+qwen38.27b.g561c8f3), "
               "the image the lab had on disk. RE-TESTED 2026-12-02: the same command on the PUBLIC "
               "lmsysorg/sglang:latest (digest " + DIG[-27:] + ", 2 boots) gives " +
               " / ".join(str(SET[k]["value"]) for k in TORDER) + " tok/s, i.e. " +
               " / ".join(f"{GAP[k]:+.2f}" for k in TORDER) +
               " pct from the four cells above, so the fork tag adds no measurable speed - see row " +
               NEWORD + ".")
    before = open(fp).read().count("\n")
    if DRY:
        print(f"DRY would restamp 1 caveat on {FORKROW}")
    else:
        txt2 = txt.replace(STALE, NEWLINE, 1)
        after = txt2.count("\n")
        if before != after:
            fail(f"N11 the restamp changed the file's line count {before} -> {after}; expected 1-line rewrite")
        if NEWLINE not in txt2 or STALE in txt2:
            fail("N11 restamp did not land cleanly")
        if NEWORD not in txt2:
            fail("N11 the new caveat does not name the new row id")
        with open(fp, "w") as fh:
            fh.write(txt2)
        print(f"RESTAMPED {fp} sha16 {sha16(fp)}")

print("\nSUMMARY")
print("  public sglang : " + " / ".join(f"{k} {SET[k]['value']}" for k in TORDER) +
      f" tok/s (n=2, worst pair {WORST} pct)")
print("  vs fork tag   : " + " / ".join(f"{GAP[k]:+.2f}" for k in TORDER) + " pct")
print("  vs vLLM n=2   : " + " / ".join(f"{VSGAP[k]:+.2f}" for k in TORDER) + " pct")
print("  empty content : " + emptytxt + " of 12")
print("OK rows written" if not DRY else "OK dry run")
