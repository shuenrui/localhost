#!/usr/bin/env python3
"""SR-491/wl216 DO3 v2: book the two seed-fabricated start-model.sh rows as box negatives.

v1 (this morning) nulled the commands but kept status=untested - validate.py
then flagged exactly what it is supposed to flag: "placeholder recipe:
untested, no run command and nothing measured". The house answer for a recipe
that fails on our Spark is the wl188 pattern (Kolibri / DaisyRose): status
BROKEN + known_failures citing OUR OWN run.

We now have that run (CPU-only, 2026-12-01 13:05, evidence
spark:~/lab/wl216-neg.json, local copy ~/.hermes/state/sr491/wl216-neg.json):
in our clone of MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark at origin/main
9fb18edf8cfb3364e8aa89258e6d5ab1fe1fd11a, BOTH published commands die with
bash rc=127 './start-model.sh: No such file or directory'; the repo tree at
that sha has start.sh / start-dflash.sh / start-dspark.sh / stop.sh, no
start-model.sh and no profiles/ dir.

Shape (identical for both rows):
  status -> broken; run.command -> null (the text is a seed fabrication, not a
  card recipe - it stays quoted in the Command-unverified caveat + the KF);
  known_failures += 1 entry (stage serve, our rc127 run); status was untested
  with zero measurements - measurements stay untouched.
  unsloth row additionally: engine block contradiction cleared (image null,
  flags [], spec_decode "none" - NOT null, the validator enum rejects None),
  config rewritten, variation.url + model source raised to the verified repo
  id (HF API 200 on 2026-12-01).
Guards F1-F6 + ALREADY idempotence; negative tested by re-pointing EXPECT at a
wrong sha / already-shaped row.
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
EV = os.environ.get("EV_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl216-neg.json")
REPO_SHA = "9fb18edf8cfb3364e8aa89258e6d5ab1fe1fd11a"
EXPECT = {
    "qwen36-35b-a3b-unsloth-nvfp4-vllm":
        "PROFILE=profiles/qwen36-35b-a3b-unsloth-nvfp4-vllm.env ./start-model.sh",
    "qwen38-27b-redhatai-nvfp4-sglang":
        "PROFILE=profiles/qwen3.8-27b-redhat-nvfp4.env ./start-model.sh",
}
CKPT_URL = {
    "qwen36-35b-a3b-unsloth-nvfp4-vllm": "https://huggingface.co/unsloth/Qwen3.6-35B-A3B-NVFP4",
    "qwen38-27b-redhatai-nvfp4-sglang": "https://huggingface.co/RedHatAI/Qwen3.8-27B-NVFP4",
}
NO_CMD_STEP = ("Recipe dead as seeded: no start-model.sh and no profiles/ dir exists in the cited "
               "repo at origin/main 9fb18ed (rc127 run 2026-12-01, see known_failures). The repo's "
               "real entry point is ./start.sh (sibling row qwen38-27b-nvfp4-bf16head-sglang-mtp); "
               "adapting it to this checkpoint would be a NEW measured deviation, not this recipe.")

def fail(m):
    print(f"ABORT: {m}"); sys.exit(1)

def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0]

if not os.path.isfile(EV): fail(f"evidence missing {EV} (run wl216-neg on the Spark first)")
ev = json.load(open(EV))
if ev.get("origin_main_sha") != REPO_SHA: fail(f"F0 evidence sha {ev.get('origin_main_sha')} != expected {REPO_SHA}")
if ev.get("start_model_sh_exists") is not False or ev.get("profiles_dir_exists") is not False:
    fail("F0 evidence says the script or profiles/ EXISTS - the fabrication claim would be wrong")
if ev.get("raw_log", "").count("rc=127") != 2: fail("F0 raw_log does not show two rc=127 deaths")

for row_id, fake_cmd in EXPECT.items():
    sp = os.path.join(DATA, "setups", row_id + ".json")
    if not os.path.isfile(sp): fail(f"row missing {sp}")
    d = json.load(open(sp))
    cavs = d.get("caveats") or []
    kfs = d.get("known_failures") or []
    kid = row_id + "-startmodel-rc127"
    if any(k.get("id") == kid for k in kfs) and any("wl216 SHAPE DECISION" in c for c in cavs):
        print(f"ALREADY {row_id}: KF+caveat present (file untouched) sha {sha(sp)[:16]}")
        continue
    before_meas = json.dumps(d.get("measurements"), sort_keys=True)
    run = d.get("run") or {}
    if d.get("status") == "broken":
        fail(f"F1 {row_id}: already broken but KF {kid} missing - state inconsistent")
    if d.get("status") != "untested": fail(f"F1 {row_id}: status={d.get('status')} expected untested")
    if not any("Command unverified 2026-11-30" in c for c in cavs):
        fail(f"F1 {row_id}: no 'Command unverified 2026-11-30' caveat - not an audited fabricated row")
    if run.get("command") != fake_cmd: fail(f"F2 {row_id}: command is not the audited fabricated string")
    if run.get("auto_bootable") is not False: fail(f"F2 {row_id}: auto_bootable is not false")
    if d.get("measurements"): fail(f"F2 {row_id}: has measurements - not a data-less placeholder")

    run["command"] = None
    run["steps"] = [{"kind": "do", "text": NO_CMD_STEP}]
    d["run"] = run
    d["status"] = "broken"
    d["schema_version"] = 2  # wl188 precedent: the broken+known_failures rows carry v2 (validate.py)
    extra = ""
    if row_id == "qwen36-35b-a3b-unsloth-nvfp4-vllm":
        e = d.get("engine") or {}
        e["config"] = ("Card claims vLLM (unsloth 'Fast' NVFP4); the seed left the engine block from "
                       "the SGLang card family - image lmsysorg/sglang:qwen38-27b, sglang flags, spec "
                       "mtp - none of it verifiable for a vllm recipe (wl199 audit + rc127 run 2026-12-01). "
                       "Image/flags cleared, spec_decode none; no image published until a real vllm "
                       "command exists.")
        e["image"] = None
        e["flags"] = []
        e["spec_decode"] = "none"
        d["engine"] = e
        var = d.get("variation") or {}
        var["url"] = CKPT_URL[row_id]
        d["variation"] = var
        for s in d.get("sources") or []:
            if s.get("url") == "https://huggingface.co/unsloth":
                s["url"] = CKPT_URL[row_id]
                s["note"] = "weights (repo id verified via HF API 200 on 2026-12-01)"
        extra = (" Additionally the vllm/sglang engine-block contradiction was cleared (image/flags null, "
                 "spec_decode none, config rewritten) and variation.url raised from the bare org page to "
                 "the verified repo id.")
    d["known_failures"] = kfs + [{
        "id": kid, "stage": "serve",
        "trigger": f"'{fake_cmd}' run VERBATIM in a clone of MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark at "
                   f"origin/main {REPO_SHA} on our DGX Spark, 2026-12-01 13:05",
        "effect": "bash: ./start-model.sh: No such file or directory, rc=127 - the script and the whole "
                  "profiles/ dir do not exist in the cited repo (tree: start.sh, start-dflash.sh, "
                  "start-dspark.sh, stop.sh, .env.sample, bench/, docs/, README, LICENSE, CHANGELOG). "
                  "The command is a seed fabrication, so nothing about the checkpoint's bootability is "
                  "disproved by this: it only disproves the recipe text.",
        "status": "open", "observed_date": "2026-12-01", "date": "2026-12-01",
        "source": "spark:~/lab/wl216-neg.json (local copy ~/.hermes/state/sr491/wl216-neg.json)",
        "locator": "spark:~/lab/wl216-neg.log",
        "note": "re-book from a real run if Mia ships start-model.sh/profiles/ later, or from an adapted "
                "./start.sh deviation; the checkpoint itself is live on HF (200 2026-12-01)."}]
    cav = ("wl216 SHAPE DECISION 2026-12-01: the start-model.sh command is a seed fabrication, and we now "
           "hold OUR OWN negative - the command run verbatim against origin/main "
           f"{REPO_SHA} of the cited repo dies rc=127 (No such file or directory, spark:~/lab/wl216-neg.json). "
           "So the row is booked status broken with that known_failure instead of an untested placeholder "
           "(an untested row with no command and no measurement is exactly what the SR-491 hygiene rule "
           "rejects). run.command is null - the fake text is not a recipe; it stays quoted in the "
           "Command-unverified caveat and the KF for provenance. auto_bootable false unchanged; no GPU run "
           "was or will be queued against the fake command. The checkpoint itself is live and verified: "
           + CKPT_URL[row_id] + " returned HTTP 200 from the HF API on 2026-12-01." + extra)
    d["caveats"] = cavs + [cav]
    json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
    open(sp, "a").write("\n")
    a = json.load(open(sp))
    if json.dumps(a.get("measurements"), sort_keys=True) != before_meas: fail(f"F4 {row_id}: measurements changed")
    if a.get("status") != "broken": fail(f"F5 {row_id}: status not broken after write")
    if a.get("schema_version") != 2: fail(f"F5 {row_id}: schema_version != 2 after write")
    if (a.get("run") or {}).get("command") is not None: fail(f"F5 {row_id}: command not null")
    if not any(k.get("id") == kid for k in a.get("known_failures") or []): fail(f"F5 {row_id}: KF missing")
    if fake_cmd not in json.dumps(a): fail(f"F5 {row_id}: fabricated text lost")
    print(f"OK {row_id}: untested->broken, KF {kid} added, caveats {len(cavs)}->{len(a['caveats'])}, after-sha {sha(sp)[:16]}")

print("SHAPE-APPLIED", len(EXPECT), "rows")
