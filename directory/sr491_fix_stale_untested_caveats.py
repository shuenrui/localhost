#!/usr/bin/env python3
"""19 Dec: the intake caveat "Nothing on this page is measured yet." was left standing on 8 rows that
are now measured/reported — the shipped page shows real numbers next to a sentence that says there are
none (wl232 family: a field that STATES the decision must be re-derived when the decision changes).

Rewrites ONE sentence in place, per row, from the row's own data. Never touches a still-untested row.
APPLY=0 (default) prints the plan; APPLY=1 writes. Every anchor is asserted to occur exactly once.
"""
import json, glob, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
ANCHOR = "Nothing on this page is measured yet."
APPLY = os.environ.get("APPLY") == "1"

changed, skipped = [], []
for f in sorted(glob.glob(os.path.join(DATA, "setups", "*.json"))):
    d = json.load(open(f))
    st = d.get("status")
    meas = d.get("measurements") or []
    cav = d.get("caveats") or []
    hits = [i for i, c in enumerate(cav) if ANCHOR in c]
    if not hits:
        continue
    if st == "untested" or not meas:
        # correct text: nothing measured yet -> leave it alone (and prove the guard bites)
        skipped.append((d["id"], st, len(meas), len(hits)))
        continue
    if len(hits) != 1:
        sys.exit(f"ABORT {d['id']}: anchor appears {len(hits)} times")
    prov = {m.get("provenance") for m in meas}
    boxrows = [m for m in meas if m.get("provenance") == "box"]
    boxdates = sorted({m.get("date") for m in boxrows if m.get("date")})
    if "box" in prov and boxdates:
        # use the measurement's OWN date, not setup.updated (an append later would move the claim)
        new = (f"Measured on our DGX Spark on {boxdates[-1]} "
               f"({len(boxrows)} box-tier measurement rows below).")
    elif "box" in prov:
        new = f"Measured on our DGX Spark ({len(boxrows)} box-tier rows below)."
    else:
        new = (f"Recorded {d.get('updated')}: {len(meas)} measurement rows below "
               f"(community/reported run, not our own box).")
    c = cav[hits[0]]
    if c.startswith("Untested: "):
        c = "Previously untested: " + c[len("Untested: "):]
    cav[hits[0]] = c.replace(ANCHOR, new)
    changed.append((d["id"], st, sorted(prov), len(meas)))
    print(("APPLY " if APPLY else "PLAN  ") + f"{d['id']} [{st}] -> {new[:80]}")
    if APPLY:
        d["caveats"] = cav
        json.dump(d, open(f, "w"), indent=2, ensure_ascii=False)
        open(f, "a").write("\n")

print(f"\nrows with the anchor: {len(changed) + len(skipped)}")
print(f"to fix: {len(changed)}   left alone (still untested/no rows): {len(skipped)}")
for s in skipped:
    print("  kept:", s)
if not APPLY:
    # the DRY run is where the count is asserted (it must match the 19 Dec scan); an APPLY run
    # re-run later must find 0 and exit clean, or this script could never be re-verified.
    assert len(changed) == int(os.environ.get("EXPECT", "8")), \
        f"expected {os.environ.get('EXPECT','8')} stale rows, got {len(changed)} — re-run the scan before trusting this"
print("SWEEP-OK" if APPLY else "SWEEP-DRY")
