#!/usr/bin/env python3
"""SR-491 / wl192: import one measured OLLAMA (`ollama run ...`) Spark result into the directory.

Why a third importer (the other two cannot describe an ollama row):
  sr491_import_wl189.py  hardcodes llama.cpp build 12035 + the llama-cli rc + a `-c` grep.
  sr491_import_engine.py hardcodes a container `image_digest` (only thing the validator counts
                         as resolution=exact for docker rows).
An ollama run has neither: no image digest, no llama-cli, no `-c` flag (Ollama picks the context).
A user-space build cannot carry an image digest, so the expected validate WARN is
"non-exact runtime pin" — same class as our llama.cpp source builds. Do not "fix" it.

Usage:
  python3 sr491_import_ollama.py <result.json> <setup-id> [--dry]
      [--baseline-select] [--baseline-reason TEXT] [--summary-swap OLD|||NEW]
      [--spread-bar PCT]

Guards (all ABORT, exit 2, nothing written):
  G1 result file exists, parses, kind/engine == ollama
  G2 exit_code == 0 and bench_ok true and works_as_written true
  G3 the result's command_as_written == the setup's run.command  (wl197 rule: a different
     command is a different setup, never an append)
  G4 setup.status == "untested" and setup.engine.id == "ollama" and measurements empty
  G5 bench has all 4 medians + all 4 TTFTs, n >= 1 each, and every decode spread <= --spread-bar
  G6 engine version parsed out of the result's own `ollama version` line (never hardcoded)
  G7 quant passes the 4-bit-or-better rule before --baseline-select can be honoured
  G8 --summary-swap anchor occurs EXACTLY ONCE in the model summary
Data root = $SR491_DATA (default ./data) so the self-tests can run in a sandbox.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("SR491_DATA") or os.path.join(HERE, "data")
RUNDATE = os.environ.get("OLLAMA_RUNDATE", "2026-12-19")
SPREAD_BAR_DEFAULT = 5.0  # pct; (max-min)/median per prompt kind

def die(msg):
    print(f"ABORT: {msg}")
    sys.exit(2)

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0][:16]

def argval(flag, default=None):
    for i, a in enumerate(sys.argv):
        if a == flag and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith(flag + "="):
            return a.split("=", 1)[1]
    return default

def main():
    pos = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(pos) < 2:
        die("usage: sr491_import_ollama.py <result.json> <setup-id> [--dry]")
    rf, setup_id = pos[0], pos[1]
    dry = "--dry" in sys.argv
    select = "--baseline-select" in sys.argv
    spread_bar = float(argval("--spread-bar", SPREAD_BAR_DEFAULT))

    # ---- G1 result file
    if not os.path.isfile(rf) or os.path.getsize(rf) < 200:
        die(f"G1 result file missing or trivially small: {rf}")
    res = json.load(open(rf))
    if res.get("kind") != "ollama" or res.get("engine") != "ollama":
        die(f"G1 result is not an ollama run (kind={res.get('kind')!r} engine={res.get('engine')!r})")

    # ---- G2 the run itself passed
    if res.get("exit_code") != 0:
        die(f"G2 exit_code={res.get('exit_code')!r}")
    if not res.get("bench_ok"):
        die("G2 bench_ok is not true")
    if res.get("works_as_written") is not True:
        die(f"G2 works_as_written={res.get('works_as_written')!r} (re-derive from real signals first, wl190 rule)")

    # ---- G6 engine version from the result's own line
    ev = str(res.get("engine_version") or "")
    mver = re.search(r"(\d+\.\d+\.\d+)", ev)
    if not mver:
        die(f"G6 cannot parse an engine version from engine_version={ev!r}")
    oversion = mver.group(1)

    # ---- setup row
    sp = os.path.join(DATA, "setups", setup_id + ".json")
    if not os.path.isfile(sp):
        die(f"G4 setup file does not exist: {sp}")
    setup = json.load(open(sp))
    if setup.get("id") != setup_id:
        die(f"G4 id mismatch inside {sp}: {setup.get('id')!r}")
    if setup.get("status") != "untested":
        die(f"G4 {setup_id}: status={setup.get('status')!r} (already imported?)")
    if (setup.get("engine") or {}).get("id") != "ollama":
        die(f"G4 {setup_id}: engine.id={(setup.get('engine') or {}).get('id')!r} != ollama")
    if setup.get("measurements"):
        die(f"G4 {setup_id}: measurements already present ({len(setup['measurements'])} rows)")

    # ---- G3 command identity (strip the literal quotes the runner env parser can leave on)
    got = re.sub(r"^['\"]|['\"]$", "", str(res.get("command_as_written") or "")).strip()
    want = re.sub(r"^['\"]|['\"]$", "", str((setup.get("run") or {}).get("command") or "")).strip()
    if not got or got != want:
        die(f"G3 command mismatch — different setup, not an append.\n   result: {got!r}\n   row:    {want!r}")

    # ---- G5 bench completeness + spread
    s = res.get("summary") or {}
    for k in ("summ_1k", "summ_8k", "code", "essay"):
        b = s.get(k) or {}
        if not isinstance(b.get("decode_median"), (int, float)) or b.get("decode_median") <= 0:
            die(f"G5 {k}: no decode_median")
        if not isinstance(b.get("ttft_median_s"), (int, float)):
            die(f"G5 {k}: no ttft_median_s")
        if not (isinstance(b.get("n"), int) and b["n"] >= 1):
            die(f"G5 {k}: n missing")
        rng = b.get("decode_range") or []
        if len(rng) == 2 and rng[0] > 0:
            spread = (rng[1] - rng[0]) / b["decode_median"] * 100.0
            if spread > spread_bar:
                die(f"G5 {k}: spread {spread:.2f} pct > bar {spread_bar}")

    mid = lambda k: s[k]["decode_median"]
    rng = lambda k: s[k].get("decode_range")
    ttft = lambda k: s[k]["ttft_median_s"]
    ptok = lambda k: s[k].get("prompt_tokens")
    nn = lambda k: s[k]["n"]

    method = (f"wl192 ollama card-recipe run on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified, "
              f"Ollama {oversion} user-space build, OLLAMA_MODELS under ~/lab). "
              f"Card command run as written: `{got}` (rc=0, load proof). "
              f"Bench = openai_bench.py streaming /v1/chat/completions on the same served tag, single stream, "
              f"one warm-up discarded, fresh nonce per summarise prompt (cold prefill), temperature 0.6, "
              f"decode = median of {nn('summ_1k')} runs.")

    def mk(i, metric, value, unit, key, note, with_range=True, n=None):
        m = {"metric": metric, "value": value, "unit": unit, "concurrency": 1, "stat": "median",
             "provenance": "box", "date": RUNDATE, "n": n or nn(key),
             "method": method + "; " + note,
             "id": f"box-{RUNDATE}-wl192{setup_id.split('-')[0]}-{i:02d}"}
        if with_range and rng(key) and len(rng(key)) == 2:
            m["range"] = [round(float(x), 2) for x in rng(key)]
        return m

    meas = [
        mk(1, "decode_per_stream", mid("summ_1k"), "tok/s", "summ_1k",
           f"summarise filler, short prompt ({ptok('summ_1k')}-token prompt)"),
        mk(2, "decode_per_stream", mid("summ_8k"), "tok/s", "summ_8k",
           f"summarise filler, long prompt ({ptok('summ_8k')}-token prompt)"),
        mk(3, "decode_code", mid("code"), "tok/s", "code", "write-an-LRU-cache code prompt ({0}-token prompt)".format(ptok("code"))),
        mk(4, "decode_essay", mid("essay"), "tok/s", "essay", "write-a-400-word-essay prompt ({0}-token prompt)".format(ptok("essay"))),
        mk(5, "ttft_ms", round(ttft("summ_8k") * 1000), "ms", "summ_8k",
           f"time to first streamed token on the {ptok('summ_8k')}-token prompt", with_range=False),
        mk(6, "ttft_ms", round(ttft("summ_1k") * 1000), "ms", "summ_1k",
           f"time to first streamed token on the {ptok('summ_1k')}-token prompt", with_range=False),
    ]
    ctx = str(res.get("default_context") or "")
    if res.get("mem_taken_gib"):
        meas.append({"metric": "memory_gb", "value": float(res["mem_taken_gib"]), "unit": "GB",
                     "provenance": "box", "date": RUNDATE, "n": 1,
                     "method": (f"ollama ps while serving this tag (not nvidia-smi): {res.get('ollama_ps','').strip()} "
                                f"— Ollama reports {res.get('mem_taken_gib')} GiB taken at its own default "
                                f"context ({ctx or 'unknown'}), weights {res.get('model_repo','')}"),
                     "id": f"box-{RUNDATE}-wl192{setup_id.split('-')[0]}-07"})
    if res.get("cold_start_to_answer_s"):
        meas.append({"metric": "task_time_min", "value": round(float(res["cold_start_to_answer_s"]) / 60.0, 2),
                     "unit": "min", "provenance": "box", "date": RUNDATE, "n": 1,
                     "method": (f"cold start-to-first-answer {res['cold_start_to_answer_s']} s: OS page cache dropped first, "
                                f"then the whole card command incl. the model pull and load — a cold pull figure, "
                                f"network-dependent, not a load-only latency"),
                     "id": f"box-{RUNDATE}-wl192{setup_id.split('-')[0]}-08"})

    size = (setup.get("variation") or {}).get("size_gb")
    # ---- optional raw bench file: proves what the bench actually DELIVERED, not just its speed.
    # A row whose visible text is empty while gen_tokens == the request cap is a thinking-cutoff
    # artifact (wl218 / SR-222 family): the tok/s is still the engine's own decode rate, but the
    # reader must know no answer came out. Never book such a row without saying so.
    benchp = argval("--bench")
    thinking_only = False
    thinking_caveat = None
    prefill_med = None
    if benchp:
        if not os.path.isfile(benchp):
            die(f"bench file missing: {benchp}")
        runs = (json.load(open(benchp)) or {}).get("runs") or []
        if not runs:
            die(f"--bench file has no 'runs' array: {benchp}")
        empty = [r for r in runs if not (r.get("text_tail") or "").strip()]
        caps = sorted({r.get("gen_tokens") for r in runs})
        rmax = max((r.get("reasoning_chars") or 0) for r in runs)
        if len(empty) == len(runs):
            thinking_only = True
        else:
            print(f"note: {len(runs)-len(empty)}/{len(runs)} runs have visible content")
        p8 = sorted(r.get("prefill_tok_s_approx") for r in runs
                    if r.get("kind") == "summ_8k" and r.get("prefill_tok_s_approx"))
        if len(empty) == len(runs) and len(p8) >= 3:
            prefill_med = round(p8[len(p8) // 2], 1)
            meas.append({"metric": "prefill_tok_s", "value": prefill_med, "unit": "tok/s",
                         "concurrency": 1, "stat": "median", "provenance": "box", "date": RUNDATE,
                         "n": len(p8),
                         "method": (method + f"; long-prompt prefill rate for the {ptok('summ_8k')}-token "
                                    "prompt, taken from the SERVER's own timings (prompt_per_second), "
                                    f"spread {[round(x,1) for x in p8]}. Not booked for the short prompts: "
                                    "a 56-61 token prefill is timing noise."),
                         "id": f"box-{RUNDATE}-wl192{setup_id.split('-')[0]}-09"})
        if thinking_only:
            thinking_caveat = (
                f"Speed only, no delivered answer: on all {len(runs)} bench runs the visible text was EMPTY — "
                f"the model spent the whole generation budget inside its thinking block (up to {rmax:,} thinking "
                f"chars; the bench caps were {caps} tokens) and was cut off before answering. The tok/s rows are "
                f"still the engine's own decode rate (server timings agree with the measured rate), but they "
                f"measure THINKING tokens, and a chat UI on these caps shows a blank reply. Raise the max-token "
                f"cap or disable thinking before quoting an end-to-end answer time.")

    caveats = [
        (f"Measured on our DGX Spark on {RUNDATE}. The card's command passes no prompt, so `ollama run` was run as "
         f"written against /dev/null: it is a LOAD proof (pull + manifest + boot), not an answer. Speed numbers come "
         f"from openai_bench.py against the same served tag on 127.0.0.1:11434. Raw run: "
         f"spark:~/lab/queue/results/{os.path.basename(rf)}"),
        (f"The {res.get('mem_taken_gib')} GiB shown here is Ollama's own default context "
         f"({ctx} tokens) on a 128 GB box, not what this {size or '?'} GB model needs. Do not read it as "
         f"\"a 3B needs {res.get('mem_taken_gib')} GB\" — set num_ctx lower and the footprint drops with it."),
        (f"Setup id says llama-cpp but this row IS the Ollama recipe (`{got}`) — the id is kept because other rows "
         f"link it; engine.id is ollama. The 2026-12-10 run under the same id used `llama-server -hf "
         f"Nanbeige/Nanbeige4.3-3B-GGUF:Q4_K_M`, a different command and quant, and its numbers are NOT merged here."),
    ]

    setup["status"] = "measured"
    setup["provenance_tier"] = "box"
    e = setup.setdefault("engine", {})
    e["version"] = oversion
    e["config"] = (f"Ollama {oversion} default tag; no num_ctx set, so Ollama's own default context "
                   f"({ctx}) applied")
    e["flags"] = ["OLLAMA_MODELS=~/lab/ollama-models (user-space build ~/lab/bin/ollama/bin/ollama)",
                  f"served on 127.0.0.1:11434, default context {ctx}"]
    setup["schema_version"] = setup.get("schema_version") or 2
    setup["measurements"] = meas
    if thinking_caveat:
        caveats.insert(0, thinking_caveat)
    # wl232 rule (19 Dec, self-caught): the row's intake caveat says "Nothing on this page is measured
    # yet." Once this row is measured that sentence is a lie next to real numbers — 8 other rows on this
    # tree carry exactly that contradiction. Rewrite it IN PLACE (keep the radar provenance), never drop it.
    stale = [i for i, c in enumerate(setup.get("caveats") or []) if "Nothing on this page is measured yet." in c]
    if len(stale) != 1:
        die(f"stale-caveat anchor count = {len(stale)} (expected exactly 1) in {setup_id}")
    i = stale[0]
    c = setup["caveats"][i]
    if c.startswith("Untested: "):
        c = "Previously untested: " + c[len("Untested: "):]
    setup["caveats"][i] = c.replace("Nothing on this page is measured yet.",
                                    f"Measured on our DGX Spark on {RUNDATE} (see the measurements below).")
    setup["caveats"] = setup["caveats"] + caveats
    setup["updated"] = RUNDATE
    req = setup.setdefault("requirements", {})
    req["notes"] = (f"Estimate {req.get('memory_gb')} GB (file x1.1 + KV headroom); measured on DGX Spark "
                    f"{RUNDATE}: {res.get('mem_taken_gib')} GiB taken per `ollama ps` at Ollama's default "
                    f"context {ctx} (MemAvailable {res.get('mem_avail_start_gib')} GiB at start).")

    # slug_note still says "untested" — that is a decision-stating field (wl232 rule)
    slug = setup.get("slug_note") or ""
    if "untested" in slug.lower():
        setup["slug_note"] = slug.replace("untested.", f"measured on our DGX Spark {RUNDATE}.")

    mp = os.path.join(DATA, "models", setup["model"] + ".json")
    if not os.path.isfile(mp):
        die(f"model file missing: {mp}")
    model = json.load(open(mp))
    assert model.get("id") == setup["model"], f"model id mismatch in {mp}"

    quant = (setup.get("variation") or {}).get("quant")
    if select:
        # NOTE (self-test N12, 19 Dec): the wl189 importer's rule `re.match("^(gguf-q|...)")` is a
        # PREFIX test, so it happily accepts gguf-q2 / gguf-q3 — both exist in data/setups (6 + 5 rows)
        # and BOTH are below the 4-bit-or-better policy. Use the validator's own enum instead.
        sys.path.insert(0, HERE)
        allowed = None
        try:
            import validate as _V
            allowed = _V.PRACTICAL_QUANTS
        except Exception as exc:  # never guess the policy: refuse to book a baseline we cannot check
            die(f"G7 cannot load PRACTICAL_QUANTS from validate.py ({exc}); refusing to guess")
        if quant not in allowed:
            die(f"G7 quant {quant!r} fails the 4-bit-or-better baseline rule; use --baseline-reason instead")
        model["practical_baseline"] = {
            "status": "selected", "setup": setup_id,
            "rationale": (argval("--rationale") or
                          f"Measured as written on our own DGX Spark on {RUNDATE} (Ollama {oversion}); "
                          f"quant {quant} meets the 4-bit-or-better rule."),
            "reviewed": RUNDATE}
    else:
        reason = argval("--baseline-reason")
        if reason:
            pb = model.get("practical_baseline") or {}
            if pb.get("status") != "not_verified":
                die(f"baseline-reason given but model status is {pb.get('status')!r}")
            if pb.get("setup") is not None:
                die("not_verified baseline must carry setup null (validator rule)")
            pb["reason"] = reason
            pb["reviewed"] = RUNDATE
            model["practical_baseline"] = pb
        swap = argval("--summary-swap")
        if swap:
            if "|||" not in swap:
                die("--summary-swap needs OLD|||NEW")
            old, new = swap.split("|||", 1)
            n = (model.get("summary") or "").count(old)
            if n != 1:
                die(f"G8 summary anchor occurs {n} times (need exactly 1): {old!r}")
            model["summary"] = model["summary"].replace(old, new)
            model["updated"] = RUNDATE

    print(f"[ollama] setup={setup_id} model={model['id']} engine=ollama {oversion} quant={quant}")
    print(f"  decode 1k/8k/code/essay = {mid('summ_1k')}/{mid('summ_8k')}/{mid('code')}/{mid('essay')} tok/s; "
          f"ttft8k {round(ttft('summ_8k')*1000)} ms; mem {res.get('mem_taken_gib')} GiB; "
          f"cold {res.get('cold_start_to_answer_s')} s")
    for k in ("summ_1k", "summ_8k", "code", "essay"):
        r = rng(k) or []
        if len(r) == 2:
            print(f"  spread {k}: {(r[1]-r[0])/mid(k)*100:.2f} pct  {r}")
    print(f"  measurements: {len(meas)} rows; setup sha before {sha(sp)}")
    if dry:
        print("DRY: nothing written")
        return
    for path, obj in ((sp, setup), (mp, model)):
        json.dump(obj, open(path, "w"), indent=2, ensure_ascii=False)
        open(path, "a").write("\n")
    print(f"  setup sha after  {sha(sp)}; model sha after {sha(mp)}")
    print("IMPORT-OK")

main()
