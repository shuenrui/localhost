#!/usr/bin/env python3
"""wl199 / SR-491: the seed dataset's `PROFILE=profiles/X.env ./start-model.sh` family.

FINDING (verified twice this run, 30 Nov):
  - cited repo github.com/MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark @ main has 18 tree entries:
    start.sh, start-dflash.sh, start-dspark.sh, stop.sh, .env.sample, bench/, docs/, README, CHANGELOG, LICENSE
    -> NO start-model.sh, NO profiles/ dir.
  - `commits?path=start-dflash.sh` shows that script's real history (19379440 .. 9fb18edf).
  - GitHub code search for "start-model.sh" (30 hits) and for filename:qwen3.5-9b.env (5 hits)
    returns no repo pairing that script with these profile files.
  So the command is OUR transcription error from seed commit 19821b1 (6 Sep), not vendor breakage.

ACTION: 3 rows whose real entry point exists in the cited repo get that command back;
the 10 rows whose cited repo cannot serve that model get an explicit caveat + auto_bootable=false.
Statuses and every measurement are left untouched.
"""
import json, os, sys, datetime

BASE = os.path.dirname(os.path.abspath(__file__))
SET = os.path.join(BASE, "data", "setups")
EVID = ("MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark tree at main has 18 entries (start.sh, start-dflash.sh, "
        "start-dspark.sh, stop.sh, .env.sample, bench/, docs/) and no start-model.sh or profiles/ dir; "
        "checked via the GitHub trees API 2026-11-30, and a repo-wide code search for 'start-model.sh' "
        "plus 'qwen3.5-9b.env' found no repo shipping that script with these profile files")

FAKE = "PROFILE=profiles/"  # marker of the fabricated family

# rows we can repair: the cited repo really does ship this script for this recipe
CORRECT = {
    "qwen38-27b-nvfp4-bf16head-sglang-dflash2": (
        "./start-dflash.sh",
        "start-dflash.sh is the repo's DFlash2 entry point (digest-pinned official "
        "lmsysorg/sglang:dev-qwen38-27b-dflash2 image, default target RadixArk/Qwen3.8-27B-NVFP4-BF16-LMHead, "
        "--mem-fraction-static 0.90), which matches the recorded method text 'first post-fix boot at the "
        "0.90/16 profile'."),
    "qwen38-27b-nvfp4-bf16head-sglang-dspark": (
        "./start-dspark.sh",
        "start-dspark.sh is the repo's DSpark wrapper (EXTRA_ARGS -> start.sh)."),
    "qwen38-27b-nvfp4-bf16head-sglang-mtp": (
        "./start.sh",
        "start.sh is the repo's EAGLE/MTP entry point; its inline default QUANT=nvfp4 is exactly the "
        "BF16-lm_head export this row names."),
}
# rows the cited repo cannot serve at all (it only knows the Qwen3.8-27B checkpoints)
UNRESOLVED = [
    "qwen30-30b-a3b-fp8-sglang", "qwen30-32b-fp8-sglang", "qwen35-27b-fp8-sglang",
    "qwen35-35b-a3b-fp8-sglang", "qwen35-9b-bf16-sglang", "qwen36-27b-fp8-sglang",
    "qwen36-35b-a3b-fp8-official", "qwen36-35b-a3b-nvidia-nvfp4-sglang",
    "qwen36-35b-a3b-unsloth-nvfp4-vllm", "qwen38-27b-redhatai-nvfp4-sglang",
]
PORT_NOTE = ("start.sh hardcodes PORT=\"8888\" (line 238, not env-overridable) - on this Spark that is the "
             "operator's own SGLang port, so never boot these scripts here without editing the port.")

def load(i):
    return json.load(open(os.path.join(SET, i + ".json")))

def save(d):
    p = os.path.join(SET, d["id"] + ".json")
    json.dump(d, open(p, "w"), indent=2, ensure_ascii=False)
    open(p, "a").write("\n")

def main():
    today = "2026-11-30"
    touched = []
    # ---- pre-flight: every listed id must exist and carry the fabricated command ----
    for i in list(CORRECT) + UNRESOLVED:
        d = load(i)
        c = (d.get("run") or {}).get("command") or ""
        assert FAKE in c and "./start-model.sh" in c, f"{i}: expected the fabricated command, got {c!r}"
        assert d["status"] in {"measured", "untested", "reported"}, f"{i}: unexpected status {d['status']}"
        if d["status"] == "measured":
            assert d.get("measurements"), f"{i}: measured row lost its measurements"
    print("PREFLIGHT ok: 13 rows carry the fabricated command")

    # ---- group A: repair the command ----
    for i, (cmd, why) in CORRECT.items():
        d = load(i)
        run = d["run"]
        old = run["command"]
        run["command"] = cmd
        run["steps"] = [{"kind": "cmd", "text": cmd}] + [
            s for s in run.get("steps") or [] if isinstance(s, dict) and FAKE not in s.get("text", "")]
        if "profile" in run:
            run["profile"] = None
        run["auto_bootable"] = True
        cav = d.setdefault("caveats", [])
        note = (f"Command corrected {today}: this row shipped '{old}', but {EVID}. The repo's real entry "
                f"point for this recipe is '{cmd}' - {why} Status, measurements and provenance are unchanged; "
                f"only the command text was fixed. {PORT_NOTE}")
        assert not any("Command corrected" in c for c in cav), f"{i}: already corrected"
        cav[:] = [c for c in cav if "start-model.sh" not in c]
        cav.append(note)
        d["updated"] = today
        save(d)
        touched.append((i, "corrected", cmd))

    # ---- group B: honest caveat, no vendor verdict, not advertised as bootable ----
    for i in UNRESOLVED:
        d = load(i)
        run = d["run"]
        old = run["command"]
        if "profile" in run:
            run["profile"] = None
        run["auto_bootable"] = False
        cav = d.setdefault("caveats", [])
        note = (f"Command unverified {today}: this row publishes '{old}', but {EVID}. The cited repo only "
                f"serves the Qwen3.8-27B checkpoints, so there is no recipe here for this model. The command "
                f"comes from our own seed import (commit 19821b1), not from the vendor, so this row is flagged "
                f"as NOT runnable-as-written rather than as a failed test - no box run was performed, and no "
                f"speed is claimed. Needs re-sourcing from a real recipe before it can be measured.")
        assert not any("Command unverified" in c for c in cav), f"{i}: already flagged"
        cav[:] = [c for c in cav if "start-model.sh" not in c]
        cav.append(note)
        d["updated"] = today
        save(d)
        touched.append((i, "flagged-unresolved", old))

    # ---- evidence doc into the intake audit trail ----
    doc = {"date": today, "kind": "seed_command_audit", "task": "SR-491/wl199",
           "family": "PROFILE=profiles/<x>.env ./start-model.sh",
           "rows_found": 13, "rows_corrected": len(CORRECT), "rows_flagged_unresolved": len(UNRESOLVED),
           "cited_repo": "https://github.com/MiaAI-Lab/Qwen3.8-27B-SGLang-DGX-Spark",
           "evidence": EVID,
           "history_check": "commits?path=start-model.sh and ?path=profiles returned empty; "
                           "start-dflash.sh history exists from 19379440 (2026-08-19) to 9fb18edf (2026-09-09)",
           "seed_commit": "19821b1 (2026-09-06) 'Qwen Local-Run Directory: dataset of runnable setups'",
           "rows": {i: {"action": a, "command": c} for i, a, c in touched},
           "recommendation": "intake must prove every script path in run.command exists in run.repo "
                             "(trees API) before a row is created; add it to the intake cron"}
    out = os.path.join(BASE, "intake", "seed_command_audit_wl199.json")
    json.dump(doc, open(out, "w"), indent=2, ensure_ascii=False)
    print("WROTE", out)
    for t in touched:
        print("  ", t[0], "->", t[1])
    return 0

if __name__ == "__main__":
    sys.exit(main())
