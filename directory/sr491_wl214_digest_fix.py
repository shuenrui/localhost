#!/usr/bin/env python3
"""SR-491/wl214: repair TRUNCATED container-image pins on three box-measured rows.

Found while the wl214 replication stamper compared digests: rows imported from a pre-wl202
runner record carry an 80-char `engine.image_digest` because the old runner piped
`docker image inspect | cut -c1-80` (wl201 note, fixed in wl192_engine.sh on 1 Dec). The
published row therefore claims an EXACT runtime pin (validate.py counts image_digest as the
exact pin) that is not a pullable digest - it is missing its last 8 hex chars.

Proof, not a guess: our own n=2 boot of the SAME public tag pulled the full digest, and the
row's value is a strict prefix of it. So the image identity is established by our runs:
  vllm/vllm-openai:latest     -> wl192-thinklite27bn2.json   (30 Nov n=1 == 1 Dec n=2 prefix)
  lmsysorg/sglang:latest      -> wl192-q3635f8n2.json        (same tag, digest f832b5c3...2f1f)

GUARDS:
  P1 row exists, status measured, tier box
  P2 current pin is a STRICT PREFIX of the full digest from the named proof record (else ABORT -
     never overwrite a pin we cannot tie to one of our own boots)
  P3 the proof record must itself carry a 64-hex digest (a truncated proof proves nothing)
  P4 only engine.image_digest / engine.version are touched; measurements and known_failures
     byte-identical; exactly one caveat appended per row
  P5 idempotent: a row already at 64 hex is skipped, and a final loop proves all rows end pinned
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("DATA_OVERRIDE") or os.path.join(HERE, "data")
SRC = os.environ.get("SRC_OVERRIDE") or os.path.expanduser("~/.hermes/state/sr491/wl214")
FULL = {  # image tag -> (proof record, full digest)
    "vllm/vllm-openai:latest": ("wl192-thinklite27bn2.json",
        "vllm/vllm-openai@sha256:20fdb089454afbb324efa4110a2c025ff7b27cc1a086e07aa580b18df8ad1ce1"),
    "lmsysorg/sglang:latest": ("wl192-q3635f8n2.json",
        "lmsysorg/sglang@sha256:f832b5c39559c9caa900b22ad37c76fcce66470676855c42052102c537812f1f"),
}
ROWS = ["thinklite-27b-bf16-vllm-sparset",
        "thinkingcap-nvidia-nemotron-3-5-lightning-30b-a3b-bf16-vllm-bottlecapai",
        "qwen35-9b-bf16-sglang"]

def fail(m):
    print(f"ABORT: {m}"); sys.exit(1)

def hex64(s):
    mt = re.search(r"sha256:([0-9a-f]{64})$", str(s or ""))
    return mt.group(1) if mt else None

# P3 on the proof records themselves
for tag, (rec, full) in FULL.items():
    p = os.path.join(SRC, rec)
    if not os.path.isfile(p): fail(f"P3 proof record missing: {p}")
    r = json.load(open(p))
    cur = re.sub(r"^digest=", "", str(r.get("engine_image_digest") or ""))
    if not hex64(cur): fail(f"P3 {rec}: proof digest itself not 64 hex: {cur[:70]}")
    if cur != full: fail(f"P3 {rec}: proof digest {cur[-12:]} != hardcoded full {full[-12:]}")
    if str(r.get("engine_image")) != tag: fail(f"P3 {rec}: image {r.get('engine_image')} != {tag}")

nfix = nskip = 0
for rid in ROWS:
    sp = os.path.join(DATA, "setups", rid + ".json")
    if not os.path.isfile(sp): fail(f"P1 missing {sp}")
    d = json.load(open(sp))
    if d.get("status") != "measured" or d.get("provenance_tier") != "box":
        fail(f"P1 {rid}: status={d.get('status')} tier={d.get('provenance_tier')}")
    before = (json.dumps(d.get("measurements"), sort_keys=True),
              json.dumps(d.get("known_failures"), sort_keys=True))
    eng = d.get("engine") or {}
    tag = str(eng.get("image") or "")
    if tag not in FULL: fail(f"P2 {rid}: image {tag!r} has no proof record here")
    rec, full = FULL[tag]
    cur = re.sub(r"^digest=", "", str(eng.get("image_digest") or ""))
    if hex64(cur):
        print(f"SKIP {rid}: pin already exact ({cur[-12:]})"); nskip += 1; continue
    if not full.startswith(cur) or len(cur) >= len(full):
        fail(f"P2 {rid}: current pin is not a strict prefix of the proven digest\n   cur  {cur}\n   full {full}")
    d.setdefault("engine", {})["image_digest"] = full
    if hex64(eng.get("version")) or (str(eng.get("version") or "").startswith(tag.split(":")[0])):
        d["engine"]["version"] = full
    d.setdefault("caveats", []).append(
        f"Runtime pin repaired {os.environ.get('FIXDATE','2026-12-01')}: the row carried the 80-character digest "
        f"'{cur}...' left by the pre-wl202 runner (its `docker image inspect | cut -c1-80`). The full digest is "
        f"proven by our own boot of the same public tag {tag} (spark:~/lab/queue/results/{rec}), of which this "
        f"value is a strict prefix, so the image identity is unchanged and the pin is now pullable exactly.")
    json.dump(d, open(sp, "w"), indent=2, ensure_ascii=False)
    open(sp, "a").write("\n")
    a = json.load(open(sp))
    if (json.dumps(a.get("measurements"), sort_keys=True),
            json.dumps(a.get("known_failures"), sort_keys=True)) != before:
        fail(f"P4 {rid}: measurements/known_failures were not byte-identical")
    h = hex64(a["engine"]["image_digest"])
    if not h: fail(f"P4 {rid}: pin still not exact after write")
    print(f"FIXED {rid}: {cur[-8:]}... -> ...{h[-12:]} (proof {rec})")
    nfix += 1

for rid in ROWS:  # P5 final proof
    e = json.load(open(os.path.join(DATA, "setups", rid + ".json"))).get("engine") or {}
    if not hex64(e.get("image_digest")): fail(f"P5 {rid}: ends unpinned")
print(f"DONE fixed={nfix} skipped={nskip} of {len(ROWS)} rows; every targeted pin is now 64-hex")
