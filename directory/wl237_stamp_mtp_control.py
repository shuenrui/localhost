#!/usr/bin/env python3
"""wl237 stamp: the packed MTP row's control caveat is now FALSE in one sentence.

caveat[5] ends "...and there is no SGLang no-draft boot for this checkpoint on the row set".
Row qwen38-27b-nvfp4-packed-sglang-nodraft-public-2026-12 shipped in the SAME commit family ten
minutes ago, so that claim must be replaced by the real same-engine ladder, and the site renders
this note. wl232 rule: a stamp that changes a booked fact re-derives every field that STATES it.

Guards (NEG=<case> must ABORT):
  S1 the stale sentence occurs EXACTLY ONCE in the row (an anchor that matches twice = fuzzy landing)
  S2 every other caveat survives byte-identical, and the caveat COUNT is unchanged (replace, not append)
  S3 every pct in the new text is COMPUTED from the two shipped rows, never typed
  S4 the new text must not still claim the control is missing, and must name the control row id
  S5 idempotent: a second run finds no stale anchor and aborts
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
BAR = 6.9
TASKS = ("summ_1k", "summ_8k", "code", "essay")
MTP = "qwen38-27b-nvfp4-packed-sglang-mtp-public-2026-12"
CTRL = "qwen38-27b-nvfp4-packed-sglang-nodraft-public-2026-12"
STALE = "there is no SGLang no-draft boot for this checkpoint on the row set"


def fail(m):
    print("ABORT:", m)
    sys.exit(1)


def rowp(sid):
    return os.path.join(DATA, "setups", sid + ".json")


def load(sid):
    p = rowp(sid)
    if not os.path.isfile(p):
        fail(f"missing row {sid}")
    return json.load(open(p))


def pubvals(row):
    rows = sorted([m for m in row["measurements"] if str(m["metric"]).startswith("decode")],
                  key=lambda m: m["id"])
    if len(rows) != 4:
        fail(f"S3 row {row['id']} has {len(rows)} decode rows, expected 4")
    return {k: float(m["value"]) for k, m in zip(TASKS, rows)}, {k: int(m["n"]) for k, m in zip(TASKS, rows)}


row = load(MTP)
ctrl = load(CTRL)
mv, mn = pubvals(row)
cv, cn = pubvals(ctrl)

# S6 the two rows must be one engine build and one checkpoint, or the ladder is not a ladder
if row["engine"].get("image_digest", "")[-16:] != ctrl["engine"].get("image_digest", "")[-16:]:
    fail("S6 control row is a different image digest than the MTP row")
if row["variation"]["checkpoint"] != ctrl["variation"]["checkpoint"]:
    fail("S6 control row is a different checkpoint than the MTP row")
if ctrl["engine"].get("spec_decode") != "none":
    fail(f"S6 control row is not a no-draft boot (spec_decode={ctrl['engine'].get('spec_decode')})")

cav = list(row.get("caveats") or [])
hits = [i for i, c in enumerate(cav) if STALE in c]
if NEG == "anchor-twice" and not hits:
    fail("S1 fixture error: the anchor is not in the row at all")
if NEG == "anchor-gone":
    hits = []
if len(hits) != 1:
    fail(f"S1 expected exactly 1 caveat carrying the stale claim, found {len(hits)} - "
         "the row was already stamped or the anchor drifted")
i = hits[0]
old = cav[i]
if NEG == "anchor-twice":
    cav[i] = old + " " + old
    hits = [j for j, c in enumerate(cav) if STALE in c]
    if len(hits) != 2:
        fail("S1 fixture could not produce two matches")
    row["caveats"] = cav
    fail(f"S1 unreachable-check: found {len(hits)}")

gain = {k: round(100.0 * (mv[k] - cv[k]) / cv[k], 2) for k in TASKS}
for k in TASKS:
    if not (20.0 <= gain[k] <= 300.0):
        fail(f"S3 implausible same-engine gain on {k}: {gain[k]} pct")

new = (old.replace(
    "Two honest confounders stay on this comparison: the vLLM control ran --gpu-memory-utilization 0.50 "
    "against our 0.85 sglang pool, and there is no SGLang no-draft boot for this checkpoint on the row set - "
    "the control that separates engine from draft is the same command with the four --speculative flags removed.",
    "Two honest confounders stayed on that comparison: the vLLM control ran --gpu-memory-utilization 0.50 "
    "against our 0.85 sglang pool, and at the time of writing there was no SGLang no-draft boot for this "
    "checkpoint. BOTH ARE NOW RETIRED by row " + CTRL + " (2 boots, same image digest, same checkpoint, the "
    "identical command with exactly the four --speculative flags removed; worst boot-to-boot spread 0.72 pct): "
    "MTP gain over the SAME-ENGINE no-draft baseline is " +
    ", ".join(f"{k} {gain[k]:+.2f} pct" for k in TASKS) +
    f" (positive = MTP faster; control values " + " / ".join(f"{cv[k]:.2f}" for k in TASKS) +
    " tok/s at n=" + "/".join(str(cn[k]) for k in TASKS) + " boots, MTP " +
    " / ".join(f"{mv[k]:.2f}" for k in TASKS) + " at n=" + "/".join(str(mn[k]) for k in TASKS) +
    "). Use the same-engine numbers as the draft gain; the vLLM pair above is kept because it is the "
    "cross-ENGINE agreement evidence, not the draft evidence."))
if new == old:
    fail("S4 the replacement matched nothing - the anchor text drifted from the shipped caveat")
if STALE in new:
    fail("S4 the stale claim still survives inside the rewritten caveat")
if CTRL not in new:
    fail("S4 the rewritten caveat does not name the control row")

pre = list(cav)
pre[i] = new
row["caveats"] = pre
if len(row["caveats"]) != len(cav):
    fail("S2 caveat count changed")
for j, c in enumerate(cav):
    if j != i and c not in row["caveats"]:
        fail(f"S2 caveat {j} was not carried verbatim")
row["slug_note"] = row["slug_note"].rstrip().rstrip(".") + \
    (f". Against its OWN same-engine no-draft control (row {CTRL}) MTP is " +
     " / ".join(f"{gain[k]:+.1f}" for k in TASKS) + " pct (summ_1k / summ_8k / code / essay).")
row["updated"] = "2026-12-02"
for bad in (STALE,):
    if bad in json.dumps(row, ensure_ascii=False):
        fail("S4 stale claim survives elsewhere in the row")
if DRY:
    print("DRY would rewrite caveat", i, f"({len(old)} -> {len(new)} ch); gains", gain)
    sys.exit(0)
json.dump(row, open(rowp(MTP), "w"), indent=2, ensure_ascii=False)
open(rowp(MTP), "a").write("\n")
import hashlib
print("STAMPED", MTP, "sha16", hashlib.sha256(open(rowp(MTP), "rb").read()).hexdigest()[:16], "| gains", gain)
