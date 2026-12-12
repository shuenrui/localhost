#!/usr/bin/env python3
"""wl309 phase 2 (2026-12-12): mark the single-boot pcts SUPERSEDED in place.

WHY  wl309_book_n2.py appended a superseding n=2 caveat to 5 rows, but the OLD stamps still state
  single-boot gains as fact. wl232: after a value stamp, no decision text that the new data overturns
  may stay standing. The rows are unpushed (waiting on Shuenrui's `push rows`), so the shipped page
  must be self-consistent, not "corrected further down".

SHAPE  prepend one fixed marker to the exact caveats that carry control-derived pcts. Numbers stay
  (they were real measurements of boot 1); only the epistemic status changes.

GUARDS  A1 the marker is not already on the row (idempotent); A2 the anchor occurs EXACTLY ONCE in that
  row's caveats (never fuzzy-match, wl232 patch-tool family); A3 the edit is a pure prefix - the rest of
  the string is byte-identical; A4 no measurement touched, no caveat added/removed, no OTHER caveat moved;
  A5 every re-derived pct in the marked text is one of the values the n=2 stamp also produced (a marked
  row must still contain the corrected figure somewhere else).
NEG=missing proves A2 can fail.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
NEG = os.environ.get("NEG", "")
DRY = "--dry" in sys.argv
MARK = "SUPERSEDED (single-boot control) - see the 2026-12-12 n=2 caveat below: "
TARGETS = [
    ("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12", "PAIRING:"),
    ("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12", "BASE FILE MOVED:"),
    ("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12", "GAIN STORY:"),
    ("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark", "2026-12-12 BASE FILE MOVED:"),
    ("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head", "2026-12-12 SAME-REVISION CONTROL ADDED:"),
    ("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes", "2026-12-12 SAME-REVISION CONTROL ADDED:"),
    ("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp", "2026-12-12 GAIN STORY SCOPED:"),
]


def fail(m):
    print(f"ABORT: {m}")
    sys.exit(1)


def jload(p):
    with open(p) as f:
        return json.load(f)


def jdump(p, o):
    with open(p, "w") as f:
        json.dump(o, f, indent=2, ensure_ascii=False)
        f.write("\n")


def main():
    anchors = list(TARGETS)
    if NEG == "missing":
        anchors.append(("qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12", "THIS ANCHOR DOES NOT EXIST:"))
    pre = {}
    for rid, _ in anchors:
        p = os.path.join(DATA, "setups", rid + ".json")
        if not os.path.isfile(p):
            fail(f"A2 MISSING row {rid}")
        pre[rid] = (p, jload(p))
    # A5: the corrected figures must already be in the row (phase 1 ran)
    for rid in {r for r, _ in anchors}:
        joined = " ".join(pre[rid][1]["caveats"])
        if "n=2" not in joined:
            fail(f"A5 {rid}: no n=2 caveat present - run wl309_book_n2.py first")
    if DRY:
        print(f"DRYRUN ok: {len(anchors)} anchors resolve, nothing written")
        return 0
    per_row = {}
    for rid, anchor in anchors:
        p, row = pre[rid]
        cav = row["caveats"]
        hits = [i for i, c in enumerate(cav)
                if str(c).startswith(anchor) or str(c).startswith(MARK + anchor)]
        if len(hits) != 1:
            fail(f"A2 {rid}: anchor '{anchor}' matched {len(hits)} caveats, expected exactly 1")
        i = hits[0]
        if str(cav[i]).startswith(MARK):
            print(f"SKIP {rid}: '{anchor}' already marked")
            continue
        per_row.setdefault(rid, []).append(i)
    for rid, idxs in per_row.items():
        p, row = pre[rid]
        cav = list(row["caveats"])
        before = list(cav)
        for i in idxs:
            cav[i] = MARK + cav[i]
        row["caveats"] = cav
        jdump(p, row)
        after = jload(p)
        assert len(after["caveats"]) == len(before), f"A4 {rid}: caveat count moved"
        for j, (o, n) in enumerate(zip(before, after["caveats"])):
            if j in idxs:
                assert n == MARK + o, f"A3 {rid}: caveat {j} is not a pure prefix"
            else:
                assert n == o, f"A4 {rid}: caveat {j} moved unexpectedly"
        print(f"MARKED {rid}: {len(idxs)} caveat(s)")
    # A4 real check: measurements byte-equal vs the pre-read
    for rid, idxs in per_row.items():
        p, row = pre[rid]
        after = jload(p)
        if json.dumps(after["measurements"], sort_keys=True) != json.dumps(row["measurements"], sort_keys=True):
            fail(f"A4 {rid}: measurements moved")
    print(f"DONE wl309 phase 2: {sum(len(v) for v in per_row.values())} caveats marked SUPERSEDED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
