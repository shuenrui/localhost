#!/usr/bin/env python3
"""SR-491/wl192: record the Inkling-2-Mini-Prime llama.cpp run as a NEGATIVE result.
Facts from the Spark, 2026-11-30 (WL189 inklingprime, serve.log + recipes.log):
  15:36:54 SERVE llama-server -m models/Inkling-2-Mini-Prime-Q4_K_M.gguf --mmproj models/mmproj-Inkling-2-Mini-Q8_0.gguf --jinja -c 32768 -ngl 99 --temp 0.6 --port 9975
  15:37:04 FAIL server-died; serve.log: unknown model architecture: 'inkling2_loop' + mtmd Failed to load CLIP model.
Files existed (17,782,517,280 B gguf via v1.1 symlink; 345,910,944 B mmproj) -> engine gap, not a model fail.
Builder asserts: setup file must NOT already exist; model page baseline must be not_verified."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SP = os.path.join(HERE, "data", "setups", "inkling-2-mini-prime-q4-k-m-llama-cpp-nokeepai.json")
MP = os.path.join(HERE, "data", "models", "inkling-2-mini-prime.json")
assert not os.path.exists(SP), "ABORT: setup already exists (idempotent guard)"
model = json.load(open(MP))
assert model["id"] == "inkling-2-mini-prime"
assert model["practical_baseline"]["status"] == "not_verified", "baseline moved, re-read the run"

setup = {
 "id": "inkling-2-mini-prime-q4-k-m-llama-cpp-nokeepai",
 "title": "Inkling-2-Mini-Prime Q4_K_M on llama.cpp (nokeepai)",
 "slug_note": "16.6 GiB GGUF from nokeepai/Inkling-2-Mini-Prime-GGUF (v1.1 filename; the card points at the safetensors repo, which has no .gguf files). BROKEN on llama.cpp build 12035 - unknown architecture inkling2_loop.",
 "model": "inkling-2-mini-prime",
 "status": "broken",
 "variation": {
  "license": "other", "downloads": None,
  "checkpoint": "nokeepai/Inkling-2-Mini-Prime-GGUF", "publisher": "nokeepai",
  "quant": "gguf-q4", "quant_detail": "Inkling-2-Mini-Prime-v1.1-Q4_K_M.gguf (17,782,517,280 bytes on disk)",
  "format": "gguf", "size_gb": 17.78,
  "url": "https://huggingface.co/nokeepai/Inkling-2-Mini-Prime-GGUF",
  "revision": None, "revision_note": "resolved 2026-11-30 via hf download; card's repo has no GGUFs"},
 "engine": {"id": "llama-cpp", "config": "as written on the model card", "image": None,
  "requires_fork": False, "draft_model": None, "spec_decode": "none", "flags": ["--jinja"],
  "version": "version: 0.8.0-dev (build 12035, commit 4e910a86e)"},
 "hardware": ["dgx-spark"],
 "requirements": {"memory_gb": 21, "disk_gb": 17.78, "min_vram_gb": None,
  "notes": "Weights fetched fine (34 MB/s with HF_XET_HIGH_PERFORMANCE=1); the failure is at model load."},
 "run": {"repo": "https://huggingface.co/nokeepai/Inkling-2-Mini-Prime",
  "command": "llama-server -m models/Inkling-2-Mini-Prime-Q4_K_M.gguf --mmproj models/mmproj-Inkling-2-Mini-Q8_0.gguf --jinja -c 32768 -ngl 99 --temp 0.6",
  "steps": [{"kind": "do", "text": "Download Inkling-2-Mini-Prime-v1.1-Q4_K_M.gguf + mmproj-Inkling-2-Mini-Q8_0.gguf from nokeepai/Inkling-2-Mini-Prime-GGUF (the card's repo path has no .gguf files)."},
            {"kind": "do", "text": "Symlink/copy them to the card's model names and run the serve command."}]},
 "measurements": [],
 "caveats": [
  "No performance data: the server dies at load, so no tok/s could be measured on our DGX Spark.",
  "The mmproj (vision) load also fails (`Failed to load CLIP model`), so the image-input path is unsupported too on this build."],
 "provenance_tier": None,
 "sources": [{"url": "https://huggingface.co/nokeepai/Inkling-2-Mini-Prime", "kind": "model", "note": "card command + file names"},
             {"url": "https://huggingface.co/nokeepai/Inkling-2-Mini-Prime-GGUF", "kind": "model", "note": "repo actually holding the GGUFs"}],
 "updated": "2026-11-30", "schema_version": 2,
 "known_failures": [{
   "id": "inkling2-loop-unknown-arch-build-12035",
   "stage": "load",
   "trigger": "card serve command as written on llama.cpp build 12035 (commit 4e910a86e), DGX Spark, 2026-11-30 15:37, ~83 GiB available",
   "effect": "model never loads: `llama_model_load: error loading model: unknown model architecture: 'inkling2_loop'` plus `mtmd_get_memory_usage: error: Failed to load CLIP model from models/mmproj-Inkling-2-Mini-Q8_0.gguf`, then `exiting due to model loading error` (rc-seen-at-1). Not a model defect and not our flags: the arch is newer than this build.",
   "status": "open",
   "observed_date": "2026-11-30", "date": "2026-11-30",
   "source": "spark:~/lab/wl189-jobs/inklingprime/serve.log",
   "locator": "spark:~/lab/logs/recipes.log line `2026-11-30 15:37:04 WL189 inklingprime FAIL server-died rc-seen-at-1`",
   "note": "retest when the Spark's llama.cpp build updates; also fix the card path - weights live in the -GGUF repo as ...-v1.1-Q4_K_M.gguf"}]}

os.makedirs(os.path.dirname(SP), exist_ok=True)
json.dump(setup, open(SP, "w"), indent=2, ensure_ascii=False); open(SP, "a").write("\n")

model["practical_baseline"]["reason"] = (
 "llama.cpp build 12035 cannot load this arch (`unknown model architecture: 'inkling2_loop'`, our Spark run 2026-11-30), "
 "and no other engine run is recorded yet. Re-check after a llama.cpp update.")
model["practical_baseline"]["reviewed"] = "2026-11-30"
json.dump(model, open(MP, "w"), indent=2, ensure_ascii=False); open(MP, "a").write("\n")

TR = os.path.join(HERE, "intake", "negatives_wl192.json")
json.dump([{"kind": "setup-negative", "id": setup["id"], "date": "2026-11-30",
            "evidence": "spark:~/lab/wl189-jobs/inklingprime/serve.log",
            "summary": "Inkling-2-Mini-Prime llama.cpp card recorded as BROKEN (engine gap: inkling2_loop unknown to build 12035), kept visible per AGENTS law 3"}],
           open(TR, "w"), indent=2, ensure_ascii=False)
print("OK wrote", SP, "and", TR, "; model page updated")
