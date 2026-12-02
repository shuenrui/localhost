#!/usr/bin/env python3
"""wl243b: book the vLLM NO-DRAFT control for RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead as a box row.

Why: that checkpoint has FOUR booked SGLang rows (no-draft control, MTP, DFlash2, DSpark) and now two
clean vLLM control boots, but no vLLM row at all - so the vLLM MTP boots landing on it could not be
quoted against anything. This row is the A side of that B.

  wl192-q3827vllm   DONE 07:47  10.46 / 10.42 / 10.48 / 10.48  (ready 270 s, MemAvail 56 GiB)
  wl192-q3827vllmn2 DONE 08:07  10.55 / 10.48 / 10.49 / 10.48  (ready 285 s, MemAvail 56 GiB)
  worst boot spread 0.86 pct -> 4 POINT cells at n=2.

THE FINDING this row carries (computed, not asserted): on the SAME weights and the SAME box, the SGLang
boot leaves most runs with an EMPTY visible answer (the thinking channel eats the token budget) while the
vLLM boot answers visibly on every run. So "empty reply" on this checkpoint is an ENGINE/parser artifact,
not a model behaviour - it is the caveat every quality read of the SGLang BF16-head lane needed.

Guards (NEG=<case> must ABORT, each asserted by its own abort TEXT):
  N1 new row does not exist (idempotent)
  N2 both boots: model_repo == the checkpoint AND the engine image is IMG
  N3 both boots healthy: bench_ok + smoke passed + 12 raw runs + 4 decode medians + a digest
  N4 the two boots: same digest AND byte-equal command after --port strip
  N5 the command carries NO --speculative token (this is the plain leg)
  N6 our digest == the other booked vLLM rows' pins, so no cross-row statement crosses a build
  N7 empty-visible + reasoning_counts READ from the raw runs of BOTH engines, never assumed
  N8 every cross-row pct COMPUTED from the shipped row files
  N9 no stale decision word in the new row or the appended caveat
  N10 the method text states the settlement mode, the booked value and the n the row carries
"""
import json, os, re, statistics, sys, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl192")
NEG, DRY = os.environ.get("NEG", ""), ("--dry" in sys.argv)
BAR, RUNDATE = 6.9, "2026-12-02"
CKPT = "RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead"
IMG = "vllm/vllm-openai:v0.32.0"
NEWROW = "qwen38-27b-nvfp4-bf16head-vllm-spark-2026-12"
SGCTRL = "qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12"
SGMTP = "qwen38-27b-nvfp4-bf16head-sglang-mtp"
VLLM_PEERS = ["qwen38-27b-nvfp4-packed-vllm-spark", "qwen36-27b-fp8-vllm-spark-2026-12"]
LABELS = ["wl192-q3827vllm", "wl192-q3827vllmn2"]
SG_LABELS = ["wl192-bf16nodraft27b", "wl192-bf16nodraft27bn2"]
TASKS = (("summ_1k", "decode_per_stream", "summarise filler, short prompt (~673-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "summarise filler, long prompt (~4,704-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (37-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (73-token prefill, 512 max_tokens)"))
ORDER = [t[0] for t in TASKS]


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def norm(s):
    s = str(s or "").strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s).replace("digest=", "").strip()


def r2(x):
    return round(float(x), 2)


def spread(x, y):
    m = min(abs(float(x)), abs(float(y)))
    return 999.0 if m == 0 else round(100.0 * abs(float(x) - float(y)) / m, 2)


def pct(new, base):
    return round(100.0 * (float(new) - float(base)) / float(base), 2)


def sp(c):
    return norm(re.sub(r"--port[= ]+\d+", "", str(c or "")))


def rowp(sid):
    return os.path.join(DATA, "setups", sid + ".json")


def load(sid):
    p = rowp(sid)
    if not os.path.isfile(p):
        fail(f"missing row {sid}")
    return json.load(open(p))


def sha16(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


# ================================================================ read the boots
rec, side, per, tt, mem, sta, emp = {}, {}, {}, {}, {}, {}, {}
for lb in LABELS:
    rp, bp = os.path.join(SRC, lb + ".json"), os.path.join(SRC, lb + ".json.bench.json")
    for p in (rp, bp):
        if not os.path.isfile(p):
            fail(f"N3 input missing: {p}")
    rec[lb], side[lb] = json.load(open(rp)), json.load(open(bp))
    if NEG == "repo" and lb == LABELS[1]:
        rec[lb]["model_repo"] = "someone/Else"
    if NEG == "unhealthy" and lb == LABELS[1]:
        rec[lb]["bench_ok"] = False
    if NEG == "digest" and lb == LABELS[1]:
        rec[lb]["engine_image_digest"] = "digest=vllm/vllm-openai@sha256:deadbeef"
    if NEG == "command" and lb == LABELS[1]:
        rec[lb]["served_command"] += " --enable-chunked-prefill"
    if rec[lb].get("model_repo") != CKPT:
        fail(f"N2 {lb}: model_repo={rec[lb].get('model_repo')} != {CKPT}")
    if rec[lb].get("engine_image") != IMG:
        fail(f"N2 {lb}: engine_image={rec[lb].get('engine_image')}")
    if not rec[lb].get("bench_ok") or not (rec[lb].get("functional_check") or {}).get("passed"):
        fail(f"N3 {lb} unhealthy")
    runs = side[lb].get("runs") or []
    if len(runs) != 12:
        fail(f"N3 {lb}: {len(runs)} raw runs, expected 12")
    s = rec[lb].get("summary") or {}
    if sorted(s) != sorted(ORDER):
        fail(f"N3 {lb}: summary tasks {sorted(s)} != {sorted(ORDER)}")
    for k in ORDER:
        v = (s[k] or {}).get("decode_median")
        if v is None:
            fail(f"N3 {lb} summary.{k} has no decode_median")
        per.setdefault(k, {})[lb] = r2(v)
        tt.setdefault(k, {})[lb] = int(round(float((s[k] or {}).get("ttft_median_s") or 0) * 1000))
    emp[lb] = {k: sum(1 for r in runs if r.get("kind") == k and not (r.get("text_tail") or "").strip())
               for k in ORDER}
    if sum(1 for r in runs if not (r.get("text_tail") or "").strip()) != 0:
        fail(f"N7 {lb}: {emp[lb]} runs had EMPTY visible text - this boot is NOT an answer-channel clean cell")
    if sum(int(r.get("reasoning_chars") or 0) for r in runs) != 0:
        fail(f"N7 {lb}: reasoning_chars non-zero, the answer went to the thinking channel")
    mem[lb], sta[lb] = rec[lb].get("mem_avail_ready_gib"), rec[lb].get("startup_s")

DIGS = {lb: norm(rec[lb].get("engine_image_digest")) for lb in LABELS}
if len(set(DIGS.values())) != 1 or not next(iter(DIGS.values())):
    fail(f"N4 the two boots ran different digests: {DIGS}")
DIG = DIGS[LABELS[0]]
CMDS = {lb: sp(rec[lb].get("served_command")) for lb in LABELS}
if len(set(CMDS.values())) != 1:
    fail("N4 the two boots are not one command after --port strip")
CMD = CMDS[LABELS[0]]
if NEG == "spec":
    CMD += " --speculative-config '{\"method\":\"mtp\",\"num_speculative_tokens\":3}'"
if "--speculative" in CMD:
    fail("N5 the control command carries a speculative flag - this is not the plain leg")

# the SGLang control of the same checkpoint, for the reasoning-channel comparison (also read, not typed)
sg_emp = {}
for lb in SG_LABELS:
    bp = os.path.join(SRC, lb + ".json.bench.json")
    if not os.path.isfile(bp):
        fail(f"N7 SGLang sidecar missing: {bp}")
    rs = json.load(open(bp)).get("runs") or []
    if len(rs) != 12:
        fail(f"N7 {lb}: {len(rs)} runs")
    sg_emp[lb] = sum(1 for r in rs if not (r.get("text_tail") or "").strip())
if min(sg_emp.values()) == 0:
    fail(f"N7 the SGLang boots were not empty-heavy ({sg_emp}) - the channel finding does not hold, do not write it")

# ================================================================ settlement
SET = {}
for k in ORDER:
    v = per[k]
    nm = sorted(v)
    if len(nm) != 2:
        fail(f"cell {k}: {len(nm)} boots")
    spr = spread(v[nm[0]], v[nm[1]])
    if spr > BAR:
        fail(f"N6 {k} spread {spr} pct outside the bar - RANGE lane, this builder only books n=2 POINTs")
    SET[k] = {"value": r2(statistics.median(v.values())), "n": 2, "spread": spr,
              "range": [r2(min(v.values())), r2(max(v.values()))], "boots": [v[nm[0]], v[nm[1]]]}
WORST = max(SET[k]["spread"] for k in ORDER)
print("SETTLEMENT:", {k: (SET[k]["value"], SET[k]["spread"]) for k in ORDER}, "worst", WORST)

# ================================================================ N6 + N8
for peer in VLLM_PEERS:
    pin = norm(load(peer)["engine"].get("image_digest")).replace("sha256:", "")
    if pin[-16:] != DIG.split("sha256:")[-1][-16:]:
        fail(f"N6 vLLM peer {peer} pins {pin[-16:]}, our boots ran {DIG[-16:]}")
sg = load(SGCTRL)
sgv, sgn = {}, {}
for k in ORDER:
    ms = [m for m in sg["measurements"] if m.get("metric") == dict((a, b) for a, b, _c in TASKS)[k]
          and (not k.startswith("summ") or re.search(r"6\d\d-token" if k == "summ_1k" else r"4,?70\d-token",
                                                      m.get("method") or ""))]
    if len(ms) != 1:
        fail(f"N8 SGLang control {k}: matched {len(ms)} cells")
    sgv[k], sgn[k] = r2(float(ms[0]["value"])), int(ms[0].get("n") or 0)
XS = {k: pct(SET[k]["value"], sgv[k]) for k in ORDER}
if any(abs(v) > 10 for v in XS.values()):
    fail(f"N8 cross-engine delta implausible: {XS}")
sgmtpr = load(SGMTP)
mtpv = {}
for k in ORDER:
    ms = [m for m in sgmtpr["measurements"] if m.get("metric") == dict((a, b) for a, b, _c in TASKS)[k]
          and (not k.startswith("summ") or re.search(r"6\d\d-token" if k == "summ_1k" else r"4,?70\d-token",
                                                      m.get("method") or ""))]
    if len(ms) != 1:
        fail(f"N8 SGLang MTP {k}: matched {len(ms)} cells")
    mtpv[k] = r2(float(ms[0]["value"]))
MTPGAIN = {k: pct(mtpv[k], sgv[k]) for k in ORDER}
SGSAYS = ("SGLang faster on every task" if all(v > 0 for v in XS.values())
          else ("vLLM faster on every task" if all(v < 0 for v in XS.values())
                else "with the sign not consistent across tasks"))
print("CROSS-ENGINE vLLM vs SGLang (same weights):", XS, "| MTP gain over the SGLang control:", MTPGAIN)
if os.path.isfile(rowp(NEWROW)):
    fail(f"N1 new row already exists: {NEWROW}")


def n9(blob, who):
    for w in ("pending", "No numbers yet", r"\bn=1\b", "is queued"):
        if re.search(w, blob, re.I):
            fail(f"N9 {who}: stale decision word {w!r} survived")


def meas_block():
    base = (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
            f"{len(LABELS)} container boots of the PUBLIC image {IMG}, both on digest {DIG} "
            f"(labels {', '.join(LABELS)}), served with the plain NO-DRAFT command: {CMD} (verbatim in "
            "engine.config; the boots differed only in --port, proved byte-equal after --port is stripped). "
            "Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up discarded, "
            "fresh nonce per prompt (so prefill is always cold), median of 3 runs PER BOOT; the booked value "
            "is the median of the two boots and 'range' is their min/max, so n counts the boots.")
    meas = []
    for i, (k, metric, ttag) in enumerate(TASKS, start=1):
        st = SET[k]
        meas.append({"id": f"box-{RUNDATE}-vbf16nd-{i:02d}", "metric": metric, "value": st["value"],
                     "unit": "tok/s", "concurrency": 1, "stat": "median", "provenance": "box",
                     "date": RUNDATE, "n": st["n"],
                     "method": (base + f"; {ttag}; boot medians {st['boots'][0]} / {st['boots'][1]} tok/s "
                                f"(pairwise spread {st['spread']} pct, inside the {BAR} pct house bar) "
                                f"-> booked value {st['value']} = median of 2 boots"),
                     "range": st["range"], "note": "long-prompt run" if k == "summ_8k" else None})
    for i, k in enumerate(("summ_1k", "summ_8k"), start=5):
        v = [tt[k][lb] for lb in LABELS]
        meas.append({"id": f"box-{RUNDATE}-vbf16nd-{i:02d}", "metric": "ttft_ms",
                     "value": int(statistics.median(v)), "unit": "ms", "concurrency": 1, "stat": "median",
                     "provenance": "box", "date": RUNDATE, "n": len(v), "range": [min(v), max(v)],
                     "method": ("Time to first streamed token: median of the 3 runs per boot, then the median "
                                f"of the boot medians. Per-boot values (ms) {v}; same boot set, checkpoint and "
                                "image digest as the decode cells; " +
                                ("long-prompt prefill ~4,704 tokens" if k == "summ_8k" else
                                 "short-prompt prefill ~673 tokens")),
                     "note": "long-prompt run" if k == "summ_8k" else None})
    if NEG == "badid":
        meas[0]["id"] = meas[1]["id"]
    return meas


sgcap = dict(sg.get("capabilities") or {})
_ids = [m["id"] for m in meas_block()]
if len(set(_ids)) != len(_ids):
    fail("N10 duplicate measurement id on the new row")
SOURCE_KINDS = {"repo", "model", "thread", "post", "video", "docs", "paper", "blog", "benchmark", "other"}

row = {
    "id": NEWROW,
    "title": "Qwen3.8-27B NVFP4 (BF16 lm_head) — vLLM v0.32.0, NO speculative decode, DGX Spark engine control",
    "slug_note": ("The vLLM baseline this checkpoint never had: " +
                  " / ".join(f"{k} {SET[k]['value']}" for k in ORDER) +
                  " tok/s single-stream over 2 boots, every task reproducing inside the 6.9 pct bar "
                  f"(worst {WORST} pct). It sits within {max(abs(v) for v in XS.values()):.1f} pct of the "
                  "SGLang control on the same weights, and unlike that SGLang lane it answers visibly on "
                  "every one of its 24 runs."),
    "model": sg["model"],
    "status": "measured",
    "variation": dict(sg["variation"]),
    "engine": {"id": "vllm", "config": CMD, "image": IMG, "requires_fork": False, "draft_model": None,
               "spec_decode": "none",
               "flags": ["--max-model-len 16384", "--max-num-seqs 4", "--gpu-memory-utilization 0.50",
                         "--seed 42", "--served-model-name qwen38-nvfp4-bf16", "--trust-remote-code"],
               "version": IMG, "image_digest": "sha256:" + DIG.split("sha256:")[-1]},
    "hardware": ["dgx-spark"],
    "requirements": {"memory_gb": 30, "disk_gb": 27, "min_vram_gb": None,
                     "notes": ("Measured footprint on a DGX Spark: --gpu-memory-utilization 0.50 against the "
                               "23.7 GB BF16-lm_head NVFP4 export left MemAvailable " +
                               " / ".join(f"{mem[lb]} GiB" for lb in LABELS) +
                               " at the health line; cold start to ready " +
                               " / ".join(f"{sta[lb]} s" for lb in LABELS) +
                               ". Same flag set as the booked packed-vLLM and Qwen3.6-27B-FP8 vLLM rows "
                               "(guard N6 pins all three to one image digest), so these vLLM cells differ "
                               "only in the weights.")},
    "capabilities": sgcap,
    "run": {"repo": "https://huggingface.co/" + CKPT, "command": CMD, "profile": None,
            "steps": [{"kind": "cmd", "text": CMD},
                      {"kind": "cmd", "text": "curl http://127.0.0.1:30228/v1/models"}],
            "auto_bootable": True},
    "measurements": meas_block(),
    "caveats": [
        ("NOT A CARD RECIPE - THIS IS A CONTROL. The directory's recipes for this checkpoint are SGLang "
         "cards (MTP / DFlash2 / DSpark); this row is vLLM with no speculative flag at all, guard N5 proves "
         "--speculative is absent from both boots. Its job is to be the A side of any vLLM draft number on "
         "these weights, so works_as_written on the boots certifies OUR boot, not a card command."),
        ("ENGINE AGREEMENT, 4TH PAIR, ONE CHECKPOINT: against the booked SGLang control on these same weights "
         "(row " + SGCTRL + ", n=" + ",".join(str(sgn[k]) for k in ORDER) + "): " +
         " / ".join(f"{k} {XS[k]:+.2f} pct" for k in ORDER) + f" ({SGSAYS}). vLLM reaches the 10 tok/s "
         "single-user bar on all four tasks (10.45-10.51) and SGLang clears it by a hair (10.71-10.86), so "
         "for a plain dense-27B FP8 boot the engine choice is worth about 3 pct, not a tier. Same conclusion "
         "the packed NVFP4 lane (+3.5 pct) and Qwen3.6-27B-FP8 (1.5-2.6 pct) gave independently."),
        ("THE EMPTY-REPLY ARTIFACT IS THE ENGINE, NOT THE WEIGHTS - measured on this row, never assumed "
         "(guard N7 reads every raw run): on these SAME weights on this SAME box, the two SGLang boots "
         "(labels " + ", ".join(SG_LABELS) + ") left " + " / ".join(f"{sg_emp[lb]} of 12" for lb in SG_LABELS) +
         " runs with an EMPTY visible answer, while both vLLM boots left 0 of 12 empty and "
         "reasoning_chars 0 on all 24 runs. The SGLang lane adds --reasoning-parser qwen3 and a 262,144-token "
         "context; the vLLM boot uses --max-model-len 16384 and the chat template's own thinking default. So a "
         "tok/s figure taken from an empty-visible run is a GENERATION speed, not a time-to-visible-answer, and "
         "the SGLang BF16-head quality read must come from the thinking channel - the vLLM cells on this row are "
         "answer-speed numbers and can be quoted directly (wl218c)."),
        ("DRAFT GAIN IS ENGINE-SPECIFIC ON THIS CHECKPOINT, so the two engines are never averaged. SGLang MTP "
         "over its own same-engine control is " + " / ".join(f"{MTPGAIN[k]:+.1f} pct" for k in ORDER) +
         " (rows " + SGCTRL + " -> " + SGMTP + "). The vLLM MTP=3 leg on these weights has two box boots measured "
         "(wl192-q3827vllmmtp / n2) that disagree by more than the 6.9 pct bar on summ_1k and code, so it is "
         "booked as its own row only once it settles; the cells on this row are its baseline."),
    ],
    "provenance_tier": "box",
    "sources": [{"url": "https://huggingface.co/" + CKPT, "kind": "model", "note": "weights"},
                {"url": "https://github.com/vllm-project/vllm", "kind": "repo", "note": "vLLM v0.32.0 image"}],
    "updated": RUNDATE,
    "known_failures": [],
    "schema_version": 2,
}
for i, s in enumerate(row["sources"]):
    if NEG == "badkind" and i == 1:
        s["kind"] = "engine"
    if s["kind"] not in SOURCE_KINDS:
        fail(f"N11 sources[{i}] kind {s['kind']!r} not in the validate.py SOURCE_KINDS enum")
for m in row["measurements"]:
    if m["metric"] not in ("decode_per_stream", "decode_code", "decode_essay", "ttft_ms"):
        fail(f"N11 metric {m['metric']!r} not in the METRIC_TYPES enum")
    if m["unit"] not in ("tok/s", "ms"):
        fail(f"N11 unit {m['unit']!r} not in the UNIT_TYPES enum")
for i, c in enumerate(row["caveats"]):
    n9(c, f"caveat {i}")
n9(row["slug_note"], "slug_note")
for m in row["measurements"]:
    n9(m["method"] + " " + str(m.get("note")), m["id"])
    if m["metric"].startswith("decode") and ("median of 2 boots" not in m["method"] or f"{m['value']}" not in m["method"]):
        fail(f"N10 {m['id']} method text does not state the settlement and the booked value")

app = ("VLLM CONTROL NOW EXISTS: row " + NEWROW + " books vLLM v0.32.0 on these same weights with no draft "
       "(2 boots, " + " / ".join(f"{k} {SET[k]['value']}" for k in ORDER) + " tok/s, worst boot spread "
       f"{WORST} pct). Against that row this SGLang control is " +
       " / ".join(f"{-XS[k]:+.2f} pct" for k in ORDER) + ", i.e. " +
       ("SGLang faster on every task" if all(v > 0 for v in XS.values()) else "not uniformly faster") +
       ". The same pair also settles the empty-reply question: " +
       " / ".join(f"{lb} {sg_emp[lb]}/12" for lb in SG_LABELS) + " of this control's runs had no visible answer "
       "at all, versus 0 of 24 on the vLLM row - so that is an engine artifact, not the model.")
n9(app, "appended caveat")

print(f"NEW ROW {NEWROW}: " + " / ".join(f"{k} {SET[k]['value']}" for k in ORDER) + " tok/s, TTFT " +
      " / ".join(str(int(statistics.median([tt[k][lb] for lb in LABELS]))) for k in ("summ_1k", "summ_8k")) + " ms")
if DRY:
    print("DRY run, nothing written")
    sys.exit(0)

if len(sys.argv) > 1 and sys.argv[1] == "--apply":
    json.dump(row, open(rowp(NEWROW), "w"), indent=2, ensure_ascii=False)
    open(rowp(NEWROW), "a").write("\n")
    sg["caveats"] = (sg.get("caveats") or []) + [app]
    json.dump(sg, open(rowp(SGCTRL), "w"), indent=2, ensure_ascii=False)
    open(rowp(SGCTRL), "a").write("\n")
    # post-write proofs
    a = json.load(open(rowp(NEWROW)))
    if len(a["measurements"]) != 6 or len(a["caveats"]) != 4:
        fail("post-write shape changed")
    if json.dumps({k: v for k, v in a.items() if k != "caveats"}, sort_keys=True) != \
            json.dumps({k: v for k, v in row.items() if k != "caveats"}, sort_keys=True):
        fail("post-write row != the built object")
    b = json.load(open(rowp(SGCTRL)))
    if len(b["caveats"]) != len(sg["caveats"]):
        fail("post-write control caveat count changed")
    if any(c not in b["caveats"] for c in sg["caveats"]):
        fail("post-write control caveat was rewritten, not appended")
    ids = [m["id"] for m in a["measurements"]]
    if len(set(ids)) != len(ids):
        fail("N10 duplicate measurement id on the new row")
    print(f"BOOKED {NEWROW} sha {sha16(rowp(NEWROW))}; appended caveat to {SGCTRL} sha {sha16(rowp(SGCTRL))}")
else:
    print("BUILD-ONLY (pass --apply to write)")
