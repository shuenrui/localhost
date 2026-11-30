#!/usr/bin/env python3
"""SR-491 step 1: restore Kolibri 1.1 + DaisyRose-27B as NEGATIVE results (site law 3: negatives stay).
Records come verbatim out of intake/removed.json; every failure claim below is a line read from the Spark
in this run (queue/results/<id>.json + a surviving server log), never from memory."""
import json, os, shutil, sys

D = os.path.dirname(os.path.abspath(__file__))
SETUPS, MODELS, INTAKE = f"{D}/data/setups", f"{D}/data/models", f"{D}/intake"
TODAY = "2026-11-30"
BUILD = "version: 0.8.0-dev (build 12035, commit 4e910a86e)"
LOG = "spark:~/lab/logs/recipes.log"

FAILURES = {
    "kolibri-1-1-q4-k-m-llama-cpp-aleph-alpha": {
        "kf": {
            "id": "kolibri-does-not-load-build-12035",
            "stage": "load",
            "trigger": "card command as written (`llama-server --temp 1.0 --top-p 0.99 --top-k 128 -hf Aleph-Alpha/Kolibri-1.1-GGUF:Q4_K_M`) on llama.cpp build 12035, DGX Spark, 118.4 GiB available before the run",
            "effect": "model never loads: `failed to load model ... Kolibri-1.1-Q4_K_M.gguf` then `exiting due to model loading error` (startup DIED). This is an engine gap, not a bad model: the Kolibri-1.1 arch is unsupported until ggml-org/llama.cpp#32891 merges.",
            "status": "open",
            "observed_date": "2026-11-27",
            "date": "2026-11-27",
            "source": "spark:~/lab/queue/results/kolibri-1-1-q4-k-m-llama-cpp-aleph-alpha-spark.json",
            "locator": LOG + " line 2026-11-27 22:20:26 Q FAIL",
            "note": "retest when the Spark's llama.cpp build changes; PR #32891 verified open on 2026-11-30",
        },
        "extra_source": {"url": "https://github.com/ggml-org/llama.cpp/pull/32891",
                          "kind": "other",
                          "note": "llama.cpp PR 'model : add Kolibri-1.1 support' — the retest gate; verified open (merged=false) on 2026-11-30"},
    },
    "daisyrose-27b-q4-k-m-llama-cpp-bartowski": {
        "kf": {
            "id": "daisyrose-does-not-load-build-12035",
            "stage": "load",
            "trigger": "card command as written (`llama-server -hf bartowski/RadixArk_DaisyRose-27B-GGUF:Q4_K_M`) on llama.cpp build 12035, DGX Spark, 118.8 GiB available before the run",
            "effect": "model never loads: `error loading model: check_tensor_dims: tensor 'blk.0.ssm_beta.weight' not found` then `exiting due to model loading error` (startup DIED). The SSM/hybrid tensors are not in this build's arch support, so the card's command does not run as written.",
            "status": "open",
            "observed_date": "2026-11-20",
            "date": "2026-11-20",
            "source": "spark:~/lab/queue/results/daisyrose-27b-q4-k-m-llama-cpp-bartowski-spark.json",
            "locator": "spark:~/lab/logs (surviving server log, line 0.01.444.036 error loading model: check_tensor_dims)",
            "note": "retest when the Spark's llama.cpp build changes",
        },
    },
}

removed = json.load(open(f"{INTAKE}/removed.json"))
restore_items, keep = [], []
for it in removed:
    if it.get("id") in FAILURES or (it.get("kind") == "model" and it.get("id") == "daisyrose-27b"):
        restore_items.append(it)
    else:
        keep.append(it)
print("items to restore:", [(i['kind'], i['id']) for i in restore_items],
      "| removed.json", len(removed), "->", len(keep))
assert len(restore_items) == 3, f"expected 3 items, got {len(restore_items)}"

restored_log = []
for it in restore_items:
    rec = it["record"]
    rid = rec["id"]
    if it["kind"] == "setup":
        spec = FAILURES[rid]
        rec["status"] = "broken"
        rec["updated"] = TODAY
        rec["engine"] = dict(rec.get("engine") or {})
        rec["engine"].setdefault("version", BUILD)
        kf = list(rec.get("known_failures") or [])
        assert not any(k.get("id") == spec["kf"]["id"] for k in kf), "failure already recorded"
        kf.append(spec["kf"])
        rec["known_failures"] = kf
        cav = list(rec.get("caveats") or [])
        line = (f"KEPT AS A NEGATIVE RESULT (site law 3): we ran the card command on our DGX Spark on "
                f"{spec['kf']['observed_date']} and it did not load ({BUILD.split('(')[1].rstrip(')')}). "
                f"Do not read this page as a working recipe.")
        if line not in cav:
            cav.append(line)
        rec["caveats"] = cav
        if spec.get("extra_source"):
            srcs = list(rec.get("sources") or [])
            if not any(s.get("url") == spec["extra_source"]["url"] for s in srcs):
                srcs.append(spec["extra_source"])
            rec["sources"] = srcs
        out = f"{SETUPS}/{rid}.json"
        assert not os.path.exists(out), f"{out} already live — nothing to restore"
        json.dump(rec, open(out, "w"), ensure_ascii=False, indent=2)
        print("WROTE", out, "status=", rec["status"], "caveats", len(rec["caveats"]))
    else:
        pb = dict(rec.get("practical_baseline") or {})
        pb["status"] = "not_verified"
        pb["setup"] = None
        pb["reason"] = ("Added from the Radar; no working run on our hardware. We ran the card's llama.cpp "
                        "command on our DGX Spark on 2026-11-20 and the model did not load "
                        "(check_tensor_dims: tensor 'blk.0.ssm_beta.weight' not found, build 12035) — "
                        "kept as a negative result, not a speed number.")
        pb["reviewed"] = TODAY
        rec["practical_baseline"] = pb
        rec["updated"] = TODAY
        out = f"{MODELS}/{rid}.json"
        assert not os.path.exists(out), f"{out} already live"
        json.dump(rec, open(out, "w"), ensure_ascii=False, indent=2)
        print("WROTE", out, "| baseline:", pb["status"])
    restored_log.append({"kind": it["kind"], "id": rid, "was_removed": it.get("rule"),
                         "restored": TODAY, "restored_as": "negative result (status=broken)"
                         if it["kind"] == "setup" else "model page for the negative recipe",
                         "record": rec})

os.makedirs(f"{INTAKE}/archive", exist_ok=True)
json.dump(keep, open(f"{INTAKE}/removed.json", "w"), ensure_ascii=False, indent=2)
json.dump(restored_log, open(f"{INTAKE}/restored_negative.json", "w"), ensure_ascii=False, indent=2)
print("removed.json now", len(json.load(open(f'{INTAKE}/removed.json'))), "items;",
      "restored_negative.json", len(restored_log), "items")
