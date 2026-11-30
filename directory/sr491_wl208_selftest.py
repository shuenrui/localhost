#!/usr/bin/env python3
"""SR-491/wl208 selftest for the sr491_import_engine.py RECOVERY extension.

Every guard must FIRE on a bad input (negative control) and the good path must
land the row. Runs against a THROWAWAY COPY of data/ (sandbox dir) so the real
repo is provably untouched: sha256 of every touched real file is captured before
and after and compared at the end.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
IMP = os.path.join(HERE, "sr491_import_engine.py")
REPO_DATA = os.path.join(HERE, "data")
LABEL = "q3030bf8o"
SETUP = "qwen30-30b-a3b-fp8-sglang"
PROOF_OK = ("REMEDY BOOTS - q3030bf8o 1 Dec: card flags + "
            "SGLANG_ALLOW_OVERWRITE_LONGER_CONTEXT_LEN=1 served, health+smoke ok, "
            "54.46/49.61/54.62/54.65 tok/s. Card command BROKEN AS WRITTEN "
            "(sglang refuses ctx 131072 vs derived 40960).")
REAL_ROW = os.path.join(REPO_DATA, "setups", SETUP + ".json")

results = []


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def run(sb, extra):
    p = subprocess.run([sys.executable, os.path.join(sb, "sr491_import_engine.py"),
                        LABEL, SETUP] + extra, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  [{detail[:200]}]"))


def main():
    orig_row_sha = sha(REAL_ROW)
    sb = tempfile.mkdtemp(prefix="wl208sb")
    shutil.copy(IMP, sb)
    shutil.copytree(REPO_DATA, os.path.join(sb, "data"))
    row_path = os.path.join(sb, "data", "setups", SETUP + ".json")
    kf_before = json.load(open(row_path))["known_failures"]

    # T1 negative control: DEFAULT status gate must still refuse a broken row (double-import guard)
    rc, out = run(sb, ["--mode=deviation"])
    check("T1 default-refuses-broken-row", rc != 0 and "G1" in out, out)

    # T2 recovery without --proof must abort
    rc, out = run(sb, ["--allow-status=broken", "--mode=deviation"])
    check("T2 recovery-needs-proof", rc != 0 and "proof" in out.lower(), out)

    # T3 proof without a magic string must abort
    rc, out = run(sb, ["--allow-status=broken", "--mode=deviation", "--proof=looks fine to me"])
    check("T3-proof-string-enforced", rc != 0 and "REMEDY BOOTS" in out, out)

    # T4 recovery must demand --mode=deviation
    rc, out = run(sb, ["--allow-status=broken", "--mode=measured", f"--proof={PROOF_OK}"])
    check("T4 recovery-needs-deviation", rc != 0 and "deviation" in out, out)

    # T5 valid recovery, --dry: rc=0 and file NOT written
    rc, out = run(sb, ["--allow-status=broken", "--mode=deviation",
                       f"--proof={PROOF_OK}", "--dry"])
    check("T5-dry-rc0", rc == 0 and "DRY" in out, out)
    check("T5-dry-no-write", sha(row_path) == sha(REAL_ROW), "dry modified the row")

    # T6 the real write in the sandbox
    rc, out = run(sb, ["--allow-status=broken", "--mode=deviation", f"--proof={PROOF_OK}"])
    check("T6-write-rc0", rc == 0, out)
    new = json.load(open(row_path))
    kf_after = new.get("known_failures") or []
    check("T6-status-measured", new["status"] == "measured", new["status"])
    check("T6-KF-preserved-exact",
          json.dumps(kf_after[:len(kf_before)], ensure_ascii=False)
          == json.dumps(kf_before, ensure_ascii=False), "existing KFs mutated")
    check("T6-measurements-6", len(new.get("measurements") or []) == 6,
          str(len(new.get("measurements") or [])))
    check("T6-proof-in-caveats", any("REMEDY BOOTS" in c for c in new.get("caveats") or []), "")
    check("T6-no-duplicate-KF", len(kf_after) == len(kf_before), f"KFs {len(kf_before)}->{len(kf_after)}")
    check("T6-waw-not-true", new.get("works_as_written") is not True, "row certifies as-written")

    # T7 idempotence AFTER recovery: same command again must abort (status is now measured)
    rc, out = run(sb, ["--allow-status=broken", "--mode=deviation", f"--proof={PROOF_OK}"])
    check("T7-post-recovery-refused", rc != 0 and "G1" in out, out)

    # T8 regression: the ORIGINAL untested-row path still works, and it still APPENDS
    # its own as-written KF (non-recovery branch untouched)
    json.dump({**new, "status": "untested"}, open(row_path, "w"), ensure_ascii=False)
    rc, out = run(sb, ["--mode=deviation", "--proof=BROKEN AS WRITTEN - regression probe"])
    check("T8-untested-path-regression", rc == 0, out)
    n8 = json.load(open(row_path))
    check("T8-kf-appended", len(n8.get("known_failures") or []) > len(kf_before), "")
    check("T8-kf-probe-id", any("aswritten-missing" in k["id"] for k in n8["known_failures"]), "")

    # FINAL untouched-file guard (wl89 pattern: prove, don't assume, the real repo is clean)
    check("Z real-row-untouched", sha(REAL_ROW) == orig_row_sha, "SELFTEST MODIFIED LIVE DATA")

    shutil.rmtree(sb)
    nfail = sum(1 for _, ok in results if not ok)
    print(f"WL208 SELFTEST: {len(results) - nfail}/{len(results)} PASS")
    sys.exit(1 if nfail else 0)


if __name__ == "__main__":
    main()
