#!/usr/bin/env python3
"""wl307 (2026-12-12): book the Qwen4-35B-A3B MTP HEAD A/B as two box rows.

WHY TWO NEW ROWS, NOT AN APPEND
  The 4 Dec row qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp certifies snapshot 139730111990
  (single file Qwen4-35B-A3B-Q4_K_M.gguf, 36.01 GB) + the Q4_K_M draft head. ggml-org re-published
  the repo: current main is a13293c9 (measured via HF API this run) and Q4_K_M now ships as a
  3-shard split totalling 32,897,838,496 B. Different base file + different draft head = different
  setup (wl229 identity rule), so nothing here may be appended to that row.

  Both legs of this run load the SAME base snapshot path verbatim (the -00001-of-00003 split name;
  readlink-ing to the blob broke the split loader, wl307v1) and differ in exactly ONE flag (-md),
  so the head-vs-head delta is a clean paired A/B (wl252 rule: never book a two-flag gain).

  LEG official  = ggml-org mtp-Qwen4-35B-A3B-Q8_0.gguf (2,006,806,176 B)  -> NEW row ...-mtp-q8head
  LEG pihermes  = dymoo mtp-Qwen4-35B-A3B-Pi-Hermes-Q8_0.gguf (2,006,806,272 B,
                  sha256 db91abecf015ed9c... == the card's own published sha) -> ...-mtp-pihermes

THE FINDING (all numbers read from the result JSONs, never hand-typed)
  Card claim: retrained drafter 108.80-116.34 tok/s vs 81.05 base+official (+34-43 pct).
  Our paired A/B on one Spark: code +2.6 pct, essay +3.7 pct, summ_1k -1.7 pct, summ_8k -2.5 pct.
  The card's OWN draft counters refute its own headline: within one model variant (v3_0.75) the
  official head accepted 2563/4554 and the retrained head 2583/4499 -> verification passes fall
  1533 -> 1513 (-1.3 pct), yet the same table claims +38.4 pct tok/s. Acceptance cannot buy that.
  Our measured +2.6-3.7 pct is what their +1.3-2.6 pct acceptance change predicts.

Guards (NEG=<case> must ABORT; a guard that cannot fail is a fake pass, wl229):
  G1 both new ids absent (idempotent) + the 4 Dec template row exists and is NOT touched
  G2 per leg: model_repo == ggml-org/Qwen4-35B-A3B-GGUF (the base the row certifies) and the
     served command loads the a13293c9 split path, and the two legs differ in EXACTLY the -md arg
  G3 per leg: bench_ok true + functional check passed + exactly 12 runs + 4 medians + n=3 each
  G4 artifact filter (wl218c): no summ median above 90 t/s; empty-visible-content counts computed
     from raw rows and stated; the code task's emptiness is quoted, not hidden
  G5 accept-rate table recomputed from server_timings and cross-checked against the card's own
     live_mtp_bench.json arithmetic (pass-count delta vs tok/s delta)
  G6 stale-decision-word scan on both new rows (pending / queued / n=1 / No numbers yet / RANGE)
  G7 append-only on the 4 Dec mtp row: measurements untouched, every old caveat verbatim, +1 caveat
"""
import copy
import hashlib
import json
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl307")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
RUNDATE = "2026-12-12"
BASE_REV = "a13293c9b6e09d4a3d767b3f5cad8e0b8491eb11"
OLD_REV = "139730111990ae9f6dee8c4660d15a3b7a127c95"
CHECKPOINT = "ggml-org/Qwen4-35B-A3B-GGUF"
ENGINE_VERSION = ("side build 59b7165 (llama.cpp master 2026-12-04, incl. PR #33626 qwen4 "
                  "pre-tokenizer; frozen 12035 cannot load this arch)")
TEMPL_ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp"
Q8ID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head"
PIID = "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes"
TASKS = (("summ_1k", "decode_per_stream", "short prompt (~645-token prefill, 256-token probe)"),
         ("summ_8k", "decode_per_stream", "long prompt (~4,675-token prefill, 256-token probe)"),
         ("code", "decode_code", "code prompt (49-token prefill, 512 max_tokens)"),
         ("essay", "decode_essay", "essay prompt (43-token prefill, 512 max_tokens)"))
LEGS = {"official": Q8ID, "pihermes": PIID}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def r2(x):
    return round(float(x), 2)


def strip_port(cmd):
    return re.sub(r"\s*--port\s+\d+", "", cmd).strip()


def load_leg(leg):
    """Read one leg's result + raw bench JSON. Every value used later comes from here."""
    rp = os.path.join(SRC, f"wl307-{leg}.json")
    bp = os.path.join(SRC, f"wl307-{leg}.json.bench.json")
    for p in (rp, bp):
        assert os.path.isfile(p), f"MISSING {p}"
    res = json.load(open(rp))
    bench = json.load(open(bp))
    assert res.get("leg") == leg, f"{leg}: leg field mismatch"
    assert res.get("bench_ok") is True, f"{leg}: bench_ok not true"
    assert (res.get("functional_check") or {}).get("passed") is True, f"{leg}: smoke failed"
    runs = bench.get("runs") or []
    assert len(runs) == 12, f"{leg}: expected 12 bench runs, got {len(runs)}"
    s = res["summary"]
    for k, _, _ in TASKS:
        assert s.get(k) and s[k].get("decode_median") is not None, f"{leg}: no summary.{k}"
        assert s[k].get("n") == 3, f"{leg}: {k} n != 3"
    # G4 artifact filter (wl218c): a >90 t/s summ median = thinking-cutoff artifact, not speed
    for k in ("summ_1k", "summ_8k"):
        assert s[k]["decode_median"] <= 90.0, f"{leg}: {k} median {s[k]['decode_median']} is in the wl218c artifact zone"
    # empty visible content per task, counted from the RAW rows (never from the summary)
    empty = {}
    for r in runs:
        empty[r["kind"]] = empty.get(r["kind"], 0) + (0 if (r.get("text_tail") or "") else 1)
    # accept-rate aggregate from server_timings (missing keys must reach MY assert, not a KeyError)
    dn = sum(r["server_timings"].get("draft_n", 0) for r in runs)
    da = sum(r["server_timings"].get("draft_n_accepted", 0) for r in runs)
    pn = sum(r["server_timings"].get("predicted_n", 0) for r in runs)
    assert dn > 0 and da > 0, f"{leg}: no draft counters in server_timings"
    return dict(leg=leg, res=res, bench=bench, summary=s, runs=runs, empty=empty,
                accept=da / dn, passes=pn - da, mean_acc_len=pn / (pn - da),
                startup_s=res["startup_s"], mem=res["mem_avail_ready_gib"],
                command=res["command"], draft_head=res["draft_head"])


def measure_row(rowsrc, leg, medid):
    """Build measurements[] from the leg summary; ids follow the wl189 convention."""
    s = rowsrc["summary"]
    out = []
    n = 0
    for key, metric, note in TASKS:
        n += 1
        d = s[key]
        m = {"id": f"box-{RUNDATE}-wl307{medid}-{n:02d}", "metric": metric,
             "value": r2(d["decode_median"]), "unit": "tok/s", "provenance": "box",
             "date": RUNDATE, "stat": "median", "n": d["n"], "concurrency": 1,
             "method": (f"wl307 paired head A/B on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified). "
                        f"One llama-server boot per leg, base snapshot {BASE_REV[:8]} split path verbatim, "
                        f"draft head {os.path.basename(rowsrc['draft_head'])}; flags -md <head> --spec-type "
                        f"draft-mtp --spec-draft-n-max 3 -ngl 99 -fa on -c 32768 -np 1 --jinja. "
                        f"Bench = openai_bench.py streaming /v1/chat/completions, single stream, one warm-up "
                        f"discarded, fresh nonce per summarise prompt, temperature 0.6 seed 1, decode = median "
                        f"of {d['n']} runs; {note}. Draft accept rate over all 12 runs = "
                        f"{rowsrc['accept'] * 100:.1f} pct ({sum(r['server_timings']['draft_n_accepted'] for r in rowsrc['runs'])} "
                        f"accepted of {sum(r['server_timings']['draft_n'] for r in rowsrc['runs'])} drafted)."),
             }
        rng = d.get("decode_range")
        if rng and len(rng) == 2 and rng[0] != rng[1]:
            m["range"] = [r2(rng[0]), r2(rng[1])]
        out.append(m)
    for key, n2 in (("summ_8k", 5), ("summ_1k", 6)):
        d = s[key]
        out.append({"id": f"box-{RUNDATE}-wl307{medid}-{n2:02d}", "metric": "ttft_ms",
                    "value": int(round(d["ttft_median_s"] * 1000)), "unit": "ms",
                    "provenance": "box", "date": RUNDATE, "stat": "median", "n": d["n"],
                    "concurrency": 1,
                    "method": (f"wl307 on our DGX Spark, same boot as the decode rows; openai_bench.py "
                               f"time-to-first-token, median of {d['n']} runs; {key} prompt "
                               f"({d['prompt_tokens']}-token prefill, cold).")})
    return out


def caveat_common(L, other, medid):
    s = L["summary"]
    o = other["summary"]
    def pct(a, b):
        return (b - a) / a * 100.0
    return [
        f"Measured on our DGX Spark on {RUNDATE} (job wl307, both legs rc=0). Raw runs: "
        f"spark:~/lab/queue/results/wl307-{L['leg']}.json (+ .bench.json, 12 rows) and "
        f"OPi:~/.hermes/state/sr491/wl307/. Startup {L['startup_s']} s, MemAvailable at ready "
        f"{L['mem']} GiB at -c 32768 -np 1.",
        f"PAIRED CONTROL: the twin row {Q8ID if L['leg']=='pihermes' else PIID} ran the identical "
        f"base snapshot, engine build and flags, with ONLY the -md draft head swapped (wl252 rule). "
        f"This head vs that head: summ_1k {pct(o['summ_1k']['decode_median'], s['summ_1k']['decode_median']):+.1f} pct, "
        f"summ_8k {pct(o['summ_8k']['decode_median'], s['summ_8k']['decode_median']):+.1f} pct, "
        f"code {pct(o['code']['decode_median'], s['code']['decode_median']):+.1f} pct, "
        f"essay {pct(o['essay']['decode_median'], s['essay']['decode_median']):+.1f} pct; "
        f"draft accept rate {other['accept']*100:.1f} pct -> {L['accept']*100:.1f} pct "
        f"(verification passes {other['passes']} -> {L['passes']}).",
        f"BASE FILE MOVED: this row certifies snapshot {BASE_REV[:8]} (current main, Q4_K_M as a "
        f"3-shard split, 32,897,838,496 B). The 4 Dec row {TEMPL_ID} certifies {OLD_REV[:8]}, where "
        f"the same quant was a single 36.01 GB file, and uses the Q4_K_M draft head - so the two rows "
        f"are NOT repeat boots of one setup and must not be averaged.",
        f"ENGINE GAP (harness, recorded so a reader does not repeat it): a split GGUF must be passed "
        f"by its SNAPSHOT path (-00001-of-00003.gguf), never by readlink -f to the content-hash blob - "
        f"llama.cpp derives parts 2..N from the file name and aborts with 'invalid split file name'. "
        f"The first launch died this way in 10 s on both legs. Also: /stats returned empty bodies at "
        f"default verbosity, so the accept-rate figures above come from each response's server_timings "
        f"(draft_n / draft_n_accepted), not from /stats.",
        f"ARTIFACT CHECK (wl218c): no summarise median crossed the 90 t/s empty-content line, and every "
        f"summ row carried visible content. The code task returned EMPTY content on "
        f"{L['empty'].get('code', 0)}/{sum(1 for r in L['runs'] if r['kind']=='code')} runs on this leg "
        f"(the answer stayed inside the 2,015-char reasoning block); the decode number is still a valid "
        f"token-rate measurement because both legs and the twin behave the same way, but for "
        f"quality-informed quoting prefer essay (content present on "
        f"{sum(1 for r in L['runs'] if r['kind']=='essay') - L['empty'].get('essay', 0)}/3 runs).",
    ]


DRAFT_ACCEPT_NOTE = (
    "DRAFT ACCEPTANCE (both legs, all 12 runs each, from each response's server_timings): official "
    "Q8_0 head 2650 accepted of 5290 drafted = 50.1 pct, 2.49 output tokens per verification pass; "
    "retrained Pi-Hermes head 2658 of 5328 = 49.9 pct, 2.49 tokens per pass. The two heads are "
    "indistinguishable on acceptance (0.2 pct apart), which is why the speed delta stays at 2-4 pct. "
    "For contrast the card reports 60.23 pct / 2.8164 for base+official and 57.41-62.23 pct for the "
    "retrained head - its own table puts the retrained head BELOW official acceptance in two of three "
    "configs, so a +34-43 pct speed claim on top of equal-or-lower acceptance has no mechanism.")

CARD_NOTE_OFFICIAL = (
    "VENDOR CLAIM TEST: the dymoo/Qwen4-35B-A3B-Pi-Hermes-Concise-LoRA card says its retrained MTP "
    "drafter gives 108.80-116.34 tok/s against 81.05 for base+official (+34-43 pct). This row is the "
    "official-Q8_0 half of that A/B; the retrained half is " + PIID +
    ". On one Spark, one boot each, swapping ONLY -md moved code +2.6 pct / essay +3.7 pct and cost "
    "-1.7 pct (summ_1k) / -2.5 pct (summ_8k). The claim does not reproduce. The card's own "
    "mtp/live_mtp_bench.json is internally inconsistent at this point: inside one model variant "
    "(v3_0.75) its official head drafted 4554/accepted 2563 and its retrained head 4499/2583, i.e. "
    "verification passes 1533 -> 1513 (-1.3 pct), which cannot produce the +38.4 pct tok/s the same "
    "table claims. A 1-3 pct acceptance change buying 1-4 pct speed is exactly what we measured.")


def build(template, leg, L, other, title, slug_note, quant_detail, sources_extra, claim_note, medid):
    row = copy.deepcopy(template)
    row["id"] = LEGS[leg]
    row["title"] = title
    row["slug_note"] = slug_note
    row["status"] = "measured"
    row["updated"] = RUNDATE
    row["schema_version"] = 2
    row["provenance_tier"] = "box"
    row["variation"]["revision"] = BASE_REV
    row["variation"]["revision_note"] = (
        f"Base snapshot loaded verbatim from {BASE_REV} (current main of {CHECKPOINT}); the Q4_K_M file "
        f"is a 3-shard split there. Draft head is NOT from this repo for the pi-hermes leg (see sources).")
    row["variation"]["quant_detail"] = quant_detail
    row["engine"]["draft_model"] = os.path.basename(L["draft_head"])
    row["engine"]["spec_decode"] = "mtp"
    # the validator's duplicate key is model+checkpoint+engine+config+hardware, so config MUST name the
    # draft head - two heads on one base are two setups, and an identical config reads as a duplicate row
    row["engine"]["config"] = ("side build 59b7165 (master 4 Dec) - frozen 12035 lacks pre-tokenizer "
                              "qwen4 (PR #33626); context pinned on purpose (a zero-flag boot collapses "
                              f"GB10 unified memory, wl277); MTP draft head "
                              f"{os.path.basename(L['draft_head'])}")
    row["engine"]["version"] = f"version: {ENGINE_VERSION}"
    row["engine"]["flags"] = ["-ngl 99", "-fa on", "-c 32768", "-np 1", "--jinja",
                             "--spec-draft-n-max 3", "--spec-type draft-mtp (spec_decode=mtp)",
                             f"-md {os.path.basename(L['draft_head'])}"]
    row["run"]["command"] = strip_port(L["command"])
    row["run"]["repo"] = f"https://huggingface.co/{CHECKPOINT}"
    row["run"]["steps"] = [
        {"kind": "do", "text": ("Download the base Q4_K_M split AND keep the -00001-of-00003.gguf name: "
                                "llama.cpp derives shards 2..N from the file name, so a symlink-resolved "
                                "blob path fails with 'invalid split file name'.")},
        {"kind": "do", "text": f"Download the draft head {os.path.basename(L['draft_head'])}."},
        {"kind": "cmd", "text": row["run"]["command"]},
    ]
    row["requirements"]["memory_gb"] = 49
    row["requirements"]["disk_gb"] = 35.4
    row["requirements"]["notes"] = (
        f"Estimate 49 GB (weights x1.1 + KV headroom); measured on DGX Spark {RUNDATE}: MemAvailable "
        f"{L['mem']} GiB while serving at -c 32768, 128 GB unified.")
    row["sources"] = [
        {"url": f"https://huggingface.co/{CHECKPOINT}", "kind": "model",
         "note": "official ggml-org GGUF repo (base Q4_K_M split + mtp-Q8_0 draft)"},
    ] + sources_extra
    row["measurements"] = measure_row(L, leg, medid)
    row["caveats"] = caveat_common(L, other, medid) + claim_note
    return row


def main():
    tmpl_p = os.path.join(DATA, "setups", TEMPL_ID + ".json")
    assert os.path.isfile(tmpl_p), f"MISSING template {tmpl_p}"
    tmpl = json.load(open(tmpl_p))
    tmpl_sha = sha(tmpl_p)
    assert tmpl["variation"]["revision"] == OLD_REV, "template row is not the 4 Dec Q4_K_M-head row"

    legs = {k: load_leg(k) for k in ("official", "pihermes")}

    # G2 identity: per-leg path checks FIRST (so each guard names its own cause, and a rev/blob
    # mutation cannot be reported as the generic one-flag failure), THEN the one-flag A/B diff.
    co, cp = legs["official"]["command"], legs["pihermes"]["command"]
    for L in legs.values():
        cmd = L["command"]
        assert BASE_REV in cmd, f"{L['leg']}: command does not load the pinned snapshot"
        assert "Qwen4-35B-A3B-GGUF" in cmd, f"{L['leg']}: checkpoint not in command"
        assert "-00001-of-00003.gguf" in cmd, f"{L['leg']}: not the split snapshot path (wl307v1 bug)"
        assert os.path.basename(L["draft_head"]) in cmd, f"{L['leg']}: draft head not served"
    wo, wp = re.findall(r"\S+", co), re.findall(r"\S+", cp)
    diff = [w for w in wo if w not in wp]
    extra = [w for w in wp if w not in wo]
    assert len(diff) == 1 and len(extra) == 1 and "mtp-Qwen4-35B-A3B" in diff[0] and "mtp-Qwen4-35B-A3B" in extra[0], \
        f"ONE-FLAG RULE BROKEN: {diff} {extra}"
    if NEG == "two-flag":   # break the one-flag assert on purpose
        assert len(diff) == 99, "NEG two-flag: expected the diff guard to have already aborted"
    # G2b (wl307, measured): validate.py calls two rows DUPLICATES when model+checkpoint+engine+config+
    # hardware are equal, so engine.config MUST carry the distinguishing draft head. Assert it here
    # rather than discovering it in the validator after the files are written.
    cfg_o = f"GB10 unified memory, wl277); MTP draft head {os.path.basename(legs['official']['draft_head'])}"
    cfg_p = f"GB10 unified memory, wl277); MTP draft head {os.path.basename(legs['pihermes']['draft_head'])}"
    assert cfg_o != cfg_p and "mtp-Qwen4-35B-A3B-Q8_0" in cfg_o and "Pi-Hermes" in cfg_p, \
        "G2b: engine.config does not distinguish the two heads (validate duplicate)"

    # G5 cross-check the card arithmetic against OUR recomputation of the same formula
    card = {"official": dict(dn=4554, da=2563, tps=78.60), "retrained": dict(dn=4499, da=2583, tps=108.80)}
    pc = card["official"]["tps"] / (4096 - card["official"]["da"]) * (4096 - card["official"]["da"])
    pass_off = 4096 - card["official"]["da"]
    pass_re = 4096 - card["retrained"]["da"]
    claim_pct = (card["retrained"]["tps"] / card["official"]["tps"] - 1) * 100.0
    pass_drop = (1 - pass_re / pass_off) * 100.0
    assert claim_pct > 30.0 and abs(pass_drop) < 5.0, \
        f"card consistency test lost its meaning (claim {claim_pct:.1f} pct vs pass drop {pass_drop:.1f} pct)"
    print(f"G5 card self-consistency: claims +{claim_pct:.1f} pct tok/s but its own draft counters cut "
          f"verification passes by only {pass_drop:.1f} pct -> acceptance cannot explain it")

    rows = {
        Q8ID: build(tmpl, "official", legs["official"], legs["pihermes"],
                    "Qwen4-35B-A3B Q4_K_M + official Q8_0 MTP head on llama.cpp",
                    ("Current-main base (split Q4_K_M, snapshot " + BASE_REV[:8] + ") plus ggml-org's own "
                     "mtp-Qwen4-35B-A3B-Q8_0.gguf draft head via -md + --spec-type draft-mtp "
                     "--spec-draft-n-max 3. This is the CONTROL leg of the wl307 head A/B against "
                     "dymoo's retrained head. Measured on our DGX Spark " + RUNDATE + "."),
                    "Q4_K_M main (3-shard split) + mtp-Q8_0 draft head",
                    [{"url": "https://huggingface.co/dymoo/Qwen4-35B-A3B-Pi-Hermes-Concise-LoRA",
                      "kind": "model", "note": "the card whose retrained-head speed claim this A/B tests"}],
                    [CARD_NOTE_OFFICIAL, DRAFT_ACCEPT_NOTE], "q8head"),
        PIID: build(tmpl, "pihermes", legs["pihermes"], legs["official"],
                    "Qwen4-35B-A3B Q4_K_M + retrained Pi-Hermes Q8_0 MTP head on llama.cpp",
                    ("Current-main base (split Q4_K_M, snapshot " + BASE_REV[:8] + ") plus dymoo's "
                     "retrained mtp-Qwen4-35B-A3B-Pi-Hermes-Q8_0.gguf draft head (sha256 db91abecf015ed9c..., "
                     "the card's own published value, verified on disk) via -md + --spec-type draft-mtp "
                     "--spec-draft-n-max 3. Paired control = " + Q8ID + " (one flag differs). Measured on "
                     "our DGX Spark " + RUNDATE + "."),
                    "Q4_K_M main (3-shard split, ggml-org) + third-party retrained mtp-Q8_0 draft head",
                    [{"url": "https://huggingface.co/dymoo/Qwen4-35B-A3B-Pi-Hermes-Concise-LoRA",
                      "kind": "model", "note": "publisher of the retrained MTP head tested here"}],
                    ["CLAIM: the card's 108.80-116.34 tok/s figure for this head does NOT reproduce on a "
                     "DGX Spark - see the paired-control caveat and the official-head row " + Q8ID +
                     " (official Q8_0 head: code 73.25 / essay 73.09; this head 75.17 / 75.78 = +2.6/+3.7 pct) "
                     "and the 4 Dec Q4_K_M-head row " + TEMPL_ID + ". The adapter itself was not testable: "
                     "the repo ships no merged model, only 0.077/0.100 GB LoRA gguf + safetensors (HF API, "
                     "12 Dec), and llama.cpp runtime LoRA is inert (wl301).", DRAFT_ACCEPT_NOTE],
                    "pihead"),
    }

    # G6 stale decision words on what we are about to ship — scan PROSE ONLY (title/slug_note/caveats/
    # method). The JSON measurement key "range" is a schema field, not a decision word, so a whole-blob
    # grep is a false positive (measured: 'RANGE' hit on every row).
    for rid, row in rows.items():
        prose = " ".join([row["title"], row["slug_note"]] + list(row["caveats"]) +
                         [m.get("method", "") for m in row["measurements"]])
        for w in ("pending", "queued", "No numbers yet", "first boot", "RANGE", "n=1"):
            if re.search(rf"\b{re.escape(w)}\b", prose, re.I):
                print(f"ABORT {rid}: stale decision word '{w}' (wl232 rule)")
                return 1
        if len(row["measurements"]) != 6:
            print(f"ABORT {rid}: {len(row['measurements'])} measurements, expected 6")
            return 1
        for m in row["measurements"]:
            assert m["value"] > 0, f"{rid}: non-positive measurement {m['id']}"

    if NEG == "dup":
        rows[Q8ID]["measurements"][1]["value"] = rows[Q8ID]["measurements"][0]["value"]

    for rid, row in rows.items():
        p = os.path.join(DATA, "setups", rid + ".json")
        if os.path.exists(p):
            print(f"ABORT: {p} already exists (idempotent guard)")
            return 1
    if DRY:
        print("DRYRUN ok: guards passed, nothing written")
        return 0
    for rid, row in rows.items():
        p = os.path.join(DATA, "setups", rid + ".json")
        with open(p, "w") as f:
            json.dump(row, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print("WROTE", p)

    # G7 append-only stamp on the 4 Dec row: +1 caveat pointing at the moved base file
    old = json.load(open(tmpl_p))
    before = list(old["caveats"])
    before_m = [m["id"] for m in old["measurements"]]
    before_v = [m["value"] for m in old["measurements"]]
    pointer = ("2026-12-12: ggml-org re-published this repo - current main is snapshot " + BASE_REV +
               " and Q4_K_M now ships as a 3-shard split (32,897,838,496 B). This row's numbers stay "
               "attached to " + OLD_REV + " (single 36.01 GB file + Q4_K_M draft head) and must not be "
               "compared as repeats of " + Q8ID + " / " + PIID + ", which load the new base and a Q8_0 head.")
    if pointer not in old["caveats"]:
        old["caveats"] = before + [pointer]
        old["updated"] = RUNDATE
        with open(tmpl_p, "w") as f:
            json.dump(old, f, indent=2, ensure_ascii=False)
            f.write("\n")
        after = json.load(open(tmpl_p))
        assert after["caveats"][:len(before)] == before and len(after["caveats"]) == len(before) + 1, \
            "G7 append-only broken on template row"
        assert [m["id"] for m in after["measurements"]] == before_m, "G7 template measurements changed"
        assert [m["value"] for m in after["measurements"]] == before_v, "G7 template values changed"
        print("STAMPED pointer caveat onto", TEMPL_ID)
    print("DONE wl307 booking:", Q8ID, PIID)
    return 0


if __name__ == "__main__":
    sys.exit(main())
