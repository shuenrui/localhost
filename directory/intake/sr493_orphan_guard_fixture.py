#!/usr/bin/env python3
"""SR-493 fixture: the radar intake must never leave a model page with no setup.

Root cause (2 Dec): the 16:01 intake wrote data/models/inkling-2-mini-tweet-v5.json with ZERO setups
(card records no run command), and the in-run drop only guards THIS run's bookkeeping — an orphan that
arrives through a crash window or a second writer survives. Live proof: at intake time ~/repos/localhost
also carried two untracked orphan pages (cellgemma-e4b, inkling-2-mini-3d-coder) written AFTER the
e3d20b1 commit (mtimes 16:01:17/16:01:20 vs commit 16:01:15).

Fix, two layers in radar_intake.py apply():
  1. deferred page write: a new model page is held in new_pages{} and jsave'd only when the model's
     FIRST setup is saved — an orphan can no longer exist on disk mid-run at all;
  2. end-of-run invariant sweep: every model page WITHOUT a setup on disk (read from disk, not ctx, so
     files restored/created by other steps count) is withdrawn to intake/removed.json as
     rule R5-orphan-model-page.

Cases (all must pass):
  C1 pre-intake state + today's candidate list -> tweet-v5 page NOT written, occ-4b page IS written
     (it got setups), zero orphans remain;
  C2 shipped (bad) state, apply([]) -> sweep withdraws tweet-v5 and logs the ledger entry;
  C3 negative control -> a page whose setups exist ONLY on disk (not in the ctx dict) survives the sweep.

Run: python3 sr493_orphan_guard_fixture.py   (read-only against the repo; writes only to /tmp)
"""
import importlib.util, json, os, glob, shutil, subprocess, sys

SCRIPT = os.path.expanduser("~/.hermes/scripts/radar_intake.py")
REPO = os.path.expanduser("~/.hermes/state/sr491/repo")
CANDS = os.path.expanduser("~/.hermes/state/radar_intake/2026-12-02-candidates.json")
TW = "data/models/inkling-2-mini-tweet-v5.json"


def mod():
    spec = importlib.util.spec_from_file_location("ri", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def sandbox(tag, ref):
    sb = f"/tmp/sr493-orphan-fixture/{tag}"
    shutil.rmtree(sb, ignore_errors=True)
    os.makedirs(sb + "/repo")
    subprocess.run(f"git archive {ref} directory | tar -x -C {sb}/repo", shell=True, cwd=REPO, check=True)
    return sb + "/repo"


def run_apply(sb, cands):
    m = mod()
    m.REPO = sb; m.D = sb + "/directory"; m.STATE = sb + "/state"
    m.TESTQ = sb + "/state/test_queue.json"; m.LEDGER = sb + "/state/ledger.json"
    ctx = m.load_dir()
    return m.apply(cands, ctx, 50) + (m,)


def orphans(sb):
    D = sb + "/directory"
    refs = {json.load(open(f)).get("model") for f in glob.glob(D + "/data/setups/*.json")}
    return [os.path.basename(p)[:-5] for p in glob.glob(D + "/data/models/*.json")
            if os.path.basename(p)[:-5] not in refs]


def main():
    cands = json.load(open(CANDS))
    adds = [c for c in cands if c.get("decision") == "add"]
    fails = []

    sb1 = sandbox("c1", "e3d20b1^")
    run_apply(sb1, adds)
    c1 = (not os.path.exists(f"{sb1}/directory/{TW}")
          and os.path.exists(sb1 + "/directory/data/models/occ-4b.json")
          and not orphans(sb1))
    print("C1 today's list writes no orphan, keeps occ-4b:", "PASS" if c1 else "FAIL")
    fails += [] if c1 else ["C1"]

    sb2 = sandbox("c2", "e3d20b1")
    run_apply(sb2, [])
    led = json.load(open(sb2 + "/directory/intake/removed.json"))
    c2 = (not os.path.exists(f"{sb2}/directory/{TW}")
          and [e["id"] for e in led if e.get("rule") == "R5-orphan-model-page"] == ["inkling-2-mini-tweet-v5"]
          and os.path.exists(sb2 + "/directory/data/models/occ-4b.json"))
    print("C2 sweep withdraws the shipped orphan:", "PASS" if c2 else "FAIL")
    fails += [] if c2 else ["C2"]

    sb3 = sandbox("c3", "e3d20b1^")
    m3 = mod()
    m3.REPO = sb3; m3.D = sb3 + "/directory"; m3.STATE = sb3 + "/state"
    m3.TESTQ = sb3 + "/state/test_queue.json"; m3.LEDGER = sb3 + "/ledger.json"
    ctx3 = m3.load_dir()
    sb3d = sb3 + "/directory"
    # simulate a page+setup that landed on disk AFTER ctx was loaded (restore path / concurrent writer):
    # if `referenced` were read from the stale ctx, the sweep would wrongly withdraw ghost-m.
    json.dump({"id": "ghost-m", "name": "Ghost", "family": "Ghost"}, open(sb3d + "/data/models/ghost-m.json", "w"))
    json.dump({"id": "ghost-m-s", "model": "ghost-m", "status": "untested",
               "variation": {"checkpoint": "x/y", "publisher": "x", "quant": "q4", "quant_detail": "q4",
                              "format": "gguf", "size_gb": 1, "url": None},
               "engine": {"id": "llama-cpp", "config": "-hf x/y:q4", "image": None, "requires_fork": False,
                           "draft_model": None, "spec_decode": "none", "flags": []},
               "hardware": ["dgx-spark"], "requirements": {}, "capabilities": {},
               "run": {"command": "llama-server -hf x/y:Q4_K_M --port 9999", "steps": []},
               "measurements": [], "caveats": [], "provenance_tier": "reported", "sources": [],
               "updated": "2026-12-02", "builder": "test"}, open(sb3d + "/data/setups/ghost-m-s.json", "w"))
    m3.apply([], ctx3, 50)
    c3 = os.path.exists(sb3d + "/data/models/ghost-m.json") and os.path.exists(sb3d + "/data/setups/ghost-m-s.json")
    print("C3 disk-only-referenced page survives the sweep:", "PASS" if c3 else "FAIL")
    fails += [] if c3 else ["C3"]

    print("FIXTURE", "ALL PASS" if not fails else f"FAILED {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
