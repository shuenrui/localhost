#!/usr/bin/env python3
"""SR-491 hygiene audit: every container-image PIN field in the directory must be a full
sha256 digest (64 hex). Prose fields are deliberately NOT scanned - a digest quoted inside a
method string is commentary, not a pin (this version replaced a first pass that flagged 28
"offenders", 24 of them prose)."""
import glob, json, re, sys
bad = []
for f in sorted(glob.glob("data/setups/*.json")):
    d = json.load(open(f))
    e = d.get("engine") or {}
    for k in ("image_digest", "version"):
        v = str(e.get(k) or "")
        m = re.search(r"sha256:([0-9a-f]+)$", v)
        if m and len(m.group(1)) != 64:
            bad.append((f, k, len(m.group(1)), v[-16:]))
for b in bad:
    print("TRUNCATED-PIN", b[0], b[1], "hex-len", b[2], b[3])
print(f"scanned {len(glob.glob('data/setups/*.json'))} setup rows, offenders {len(bad)}")
sys.exit(1 if bad else 0)
