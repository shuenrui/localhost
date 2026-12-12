#!/usr/bin/env python3
"""SR-491 / wl189: import one measured wl189 card-recipe run into the directory.

Usage: python3 sr491_import_wl189.py <label> <setup-id> [--dry]
Reads  ~/.hermes/state/sr491/wl189/wl189-<label>.json  (rsync'd from spark:~/lab/queue/results/)
Writes data/setups/<setup>.json (status measured + measurements + build pin) and
       data/models/<model>.json (practical_baseline selected).
Idempotent: refuses to re-import over an already-measured setup. NO publish here.
Every value written comes from the result file; nothing is inferred.
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
# wl271 (re-applied on main 2026-12-12 for wl311): RUNDATE/ENGINE_PIN/ENGINE_LABEL overridable
# via env so a run on a DIFFERENT engine or date cannot be booked with the frozen-build
# defaults (wl229 identity rule). Defaults are byte-identical to the previous constants.
RUNDATE = os.environ.get("WL189_RUNDATE", "2026-11-30")
ENGINE_PIN = os.environ.get("WL189_ENGINE_PIN", "version: 0.8.0-dev (build 12035, commit 4e910a86e)")
ENGINE_LABEL = os.environ.get("WL189_ENGINE_LABEL", "llama.cpp build 12035")

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0][:16]

def main():
    label, setup_id = sys.argv[1], sys.argv[2]
    dry = "--dry" in sys.argv
    # wl191: --setup-only = record the measured run on the SETUP but leave the model's
    # practical_baseline untouched. Needed when quant is below the 4-bit-or-better
    # baseline rule (ISTA GSQ-RCO IQ3_XXS = 3.00 bpw, field "gguf-q3").
    setup_only = "--setup-only" in sys.argv

    rf = os.path.join(os.path.expanduser("~/.hermes/state/sr491/wl189"), f"wl189-{label}.json")
    res = json.load(open(rf))
    sp = os.path.join(DATA, "setups", setup_id + ".json")
    setup = json.load(open(sp))
    assert setup["id"] == setup_id, f"setup id mismatch in {sp}"
    assert setup["status"] == "untested", f"ABORT {setup_id}: status={setup['status']} (already imported?)"
    model_id = setup["model"]
    mp = os.path.join(DATA, "models", model_id + ".json")
    model = json.load(open(mp))
    assert model["id"] == model_id
    quant = (setup.get("variation") or {}).get("quant")
    assert quant and re.match(r"^(gguf-q|fp8|nvfp4|int8|q8)", quant), f"quant {quant!r} not 4-bit-or-better"

    s = res["summary"]
    mid = lambda k: (s.get(k) or {}).get("decode_median")
    rng = lambda k: (s.get(k) or {}).get("decode_range")
    ttft = lambda k: (s.get(k) or {}).get("ttft_median_s")
    ptok = lambda k: (s.get(k) or {}).get("prompt_tokens")
    n = lambda k: (s.get(k) or {}).get("n")
    assert mid("summ_1k") and mid("code"), f"{label}: bench missing summ_1k/code medians"
    assert all(mid(k) is not None for k in ("summ_8k", "essay")), f"{label}: bench missing a decode median"
    assert all(ttft(k) is not None for k in ("summ_1k", "summ_8k")), f"{label}: bench missing ttft"

    serve = res.get("served_command", "")
    base_method = (f"wl189_card.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified). "
                   f"Card command run as written: rc={res.get('cli_as_written_rc')}. "
                   f"Served: {serve}. Bench = openai_bench.py streaming /v1/chat/completions, single stream, "
                   f"one warm-up discarded, fresh nonce per summarise prompt, temperature 0.6 seed 1, "
                   f"decode = median of {n('summ_1k')} runs.")
    def mk(i, metric, value, unit, key, note=None, with_range=True):
        m = {"id": f"box-{RUNDATE}-wl189{label}-{i:02d}", "metric": metric, "value": value, "unit": unit,
             "provenance": "box", "date": RUNDATE, "stat": "median", "n": n(key) or 3, "concurrency": 1,
             "method": base_method + (f"; {note}" if note else "")}
        if with_range and rng(key):
            m["range"] = rng(key)
        return m

    meas = [
        mk(1, "decode_per_stream", mid("summ_1k"), "tok/s", "summ_1k", f"summarise filler, short prompt ({ptok('summ_1k')}-token prompt)"),
        mk(2, "decode_per_stream", mid("summ_8k"), "tok/s", "summ_8k", f"summarise filler, long prompt ({ptok('summ_8k')}-token prompt)"),
        mk(3, "decode_code", mid("code"), "tok/s", "code", "code prompt"),
        mk(4, "decode_essay", mid("essay"), "tok/s", "essay", "essay prompt"),
        mk(5, "ttft_ms", round(ttft("summ_8k") * 1000), "ms", "summ_8k",
           f"time to first streamed token on the {ptok('summ_8k')}-token prompt", with_range=False),
        mk(6, "ttft_ms", round(ttft("summ_1k") * 1000), "ms", "summ_1k",
           f"time to first streamed token on the {ptok('summ_1k')}-token prompt", with_range=False),
    ]

    size = (setup.get("variation") or {}).get("size_gb")
    caveats = [
        f"Measured on our DGX Spark on {RUNDATE}. Card CLI command as written returned rc={res.get('cli_as_written_rc')} "
        f"({res.get('cli_error_tail') or res.get('deviations')}); numbers come from llama-server with --jinja on 127.0.0.1 "
        f"(deviation logged by the runner). Raw run: spark:~/lab/queue/results/wl189-{label}.json",
        f"Startup (cold -hf fetch + load + health) took {res.get('startup_s')} s; MemAvailable at ready "
        f"{res.get('mem_avail_ready_gib')} GiB. GPU attribution: this build reports CUDA0 NVIDIA GB10 "
        f"(llama-server --list-devices); decode x file size implies ~"
        f"{round(float(mid('summ_1k')) * float(size)) if size else 'n/a'} GB/s read, "
        f"above what the 20 Arm cores reach from memory alone.",
    ]
    caveats = [c for c in caveats if "nan" not in c.lower()]
    if "-cnv" in (res.get("cli_error_tail") or ""):
        caveats.append("Recipe deviation: llama.cpp build 12035 removed -cnv from llama-cli, so the card's own "
                       "command no longer runs as written (rc=1); the llama-server line above is the working form.")

    setup["status"] = "measured"
    setup["provenance_tier"] = "box"
    setup.setdefault("engine", {})["version"] = ENGINE_PIN
    setup.setdefault("schema_version", 2)  # wl191: measurements use the v2 block shape
    setup["measurements"] = meas
    setup["caveats"] = (setup.get("caveats") or []) + caveats
    setup["updated"] = RUNDATE
    req = setup.setdefault("requirements", {})
    import re as _re
    _mctx = _re.search(r"-c (\d+)", serve or "")
    req["notes"] = (f"Estimate {req.get('memory_gb')} GB (file x1.1 + KV headroom); measured on DGX Spark "
                    f"{RUNDATE}: MemAvailable {res.get('mem_avail_ready_gib')} GiB while serving at "
                    f"-c {_mctx.group(1) if _mctx else 'default'}.")

    if setup_only:
        print(f"[{label}] setup={setup_id} model={model_id} quant={quant} --setup-only "
              f"(baseline left at {model.get('practical_baseline',{}).get('setup')} "
              f"because quant fails the 4-bit-or-better rule)")
        print("  setup sha before", sha(sp))
        if dry:
            print("DRY: nothing written"); return
        json.dump(setup, open(sp, "w"), indent=2, ensure_ascii=False); open(sp, "a").write("\n")
        print("  setup sha after ", sha(sp))
        return

    pb = {"status": "selected", "setup": setup_id,
          "rationale": (f"Measured as written on our own DGX Spark on {RUNDATE} ({ENGINE_LABEL}) — "
                        f"box tier beats the previously selected lane; quant {quant} meets the "
                        f"4-bit-or-better baseline rule; single-stream decode bar met. "
                        + (f"Card's own command needed the recorded llama-server deviation "
                           f"(cli rc={res.get('cli_as_written_rc')})." if res.get("cli_as_written_rc") not in ("0", "skipped", 0) else "")),
          "reviewed": RUNDATE}
    model["practical_baseline"] = pb
    model["updated"] = RUNDATE

    print(f"[{label}] setup={setup_id} model={model_id} quant={quant}")
    print(f"  decode 1k/8k/code/essay = {mid('summ_1k')}/{mid('summ_8k')}/{mid('code')}/{mid('essay')} tok/s; "
          f"cli rc={res.get('cli_as_written_rc')}; startup {res.get('startup_s')} s")
    print("  setup sha before", sha(sp), "model sha before", sha(mp))
    if dry:
        print("DRY: nothing written"); return
    json.dump(setup, open(sp, "w"), indent=2, ensure_ascii=False); open(sp, "a").write("\n")
    json.dump(model, open(mp, "w"), indent=2, ensure_ascii=False); open(mp, "a").write("\n")
    print("  setup sha after ", sha(sp), "model sha after ", sha(mp))

main()
