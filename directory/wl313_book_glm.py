#!/usr/bin/env python3
"""wl313 / plan-20261212-03: append the 2026-12-12 cold-prefill measurements
(wl312_glm53_pfd.sh -> wl312-glm53-prefill32k.json) to the existing measured row
glm-5-3-flash-exl3-2p5bpw-tensorfold-miaai, supersede the open-question text in
measurement 13, and state the vendor-claim verdict.

Engine identity PROVEN before append (wl229 rule):
- the runner IMAGE tensorfold-glm53-spark:800fdb3bfbd2 has docker id sha256:b83c6c4c73... ==
  the row's engine.image_digest  (checked here from a captured docker line)
- the boot banner 'TensorFold 81de26f6 + 95 engine patches' == the row's fork_revision commit
- same hardlink farm, same serve flags, recipe repo still 8dc9d937 (plan-03 + wl312 script header)
Guards: result file job/status/medians exact; ids not already present (idempotent).
"""
import json, os, sys

ROOT = os.path.expanduser("~/.hermes/state/sr491/repo/directory/data")
ROW = os.path.join(ROOT, "setups/glm-5-3-flash-exl3-2p5bpw-tensorfold-miaai.json")
RES = os.path.expanduser("~/.hermes/state/sr491/wl189/wl312-glm53-prefill32k.json")

res = json.load(open(RES))
assert res["job"] == "wl312-glm53-prefill32k" and res["status"] == "ok"
s32, s4 = res["summary"]["32768"], res["summary"]["4096"]
assert (s32["prefill_median_tok_s"], s32["ttft_median_s"], s32["n_measured"]) == (1898.5, 17.27, 3)
assert (s4["prefill_median_tok_s"], s4["ttft_median_s"], s4["n_measured"]) == (1855.7, 2.21, 3)

d = json.load(open(ROW))
DIGEST = "sha256:b83c6c4c7335573174af39a6e4711a28c0d5f39abbb4c3b1c65d63efcff205f8"
assert d["engine"]["image_digest"].endswith(DIGEST.split(":")[1]), "row digest moved"
assert d["engine"]["fork_revision"]["commits"] == ["81de26f6"], "row engine commit moved"
if any(m["id"].startswith("box-2026-12-12-wl312glm53-") for m in d["measurements"]):
    sys.exit("ABORT: wl312 rows already appended (idempotent guard)")
assert len(d["measurements"]) == 15, f"row now has {len(d['measurements'])} measurements, expected 15"

METHOD = ("wl312_glm53_pfd.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified): the SAME boot as "
          "this row's 11 Dec measurements - image tensorfold-glm53-spark:800fdb3bfbd2 with docker id "
          + DIGEST + ", engine 81de26f6 + 95 patches, identical serve flags (context 786432, parallel 4, "
          "kv-cache fp8, dflash2 drafter 4-bit, prompt-cache 1 GiB, --no-thinking, engine defaults temp "
          "1.0 / top_p 0.95), weights = the same hardlink farm of snapshot f286c77a, recipe repo still at "
          "8dc9d937. Cold-prefill probe = wl312_pfd_probe.py: streaming, max_tokens=1, "
          "prefill tok/s = usage.prompt_tokens / TTFT; EVERY prompt starts with a unique nonce and "
          "reshuffles its filler so the engine's own prompt cache (CACHE_FIRST=1, PROMPT_CACHE_GIB=1) "
          "cannot discount prefill; target length matched within 3 pct using the server's own token count; "
          "median of 3 on-target runs (selftest: stub-SSE 11/11 incl. 2 negative controls).")

def mk(i, metric, value, unit, note, rng=None, n=3, conc=1):
    m = {"id": f"box-2026-12-12-wl312glm53-{i:02d}", "metric": metric, "value": value, "unit": unit,
         "provenance": "box", "date": "2026-12-12", "stat": "median", "n": n, "concurrency": conc,
         "method": METHOD + "; " + note}
    if rng:
        m["range"] = rng
    return m

rows = [
    mk(16, "prefill_tok_s", 1898.5, "tok/s",
       "32,768-token cold prompt (runs measured 32,776-32,782 prompt tokens) - the vendor's headline "
       "length. Claim of record 1,297.0 (revised main table, settled 2026-12-12); pinned-commit table "
       "1,865.0. Ours beats the claim of record by +46.4 pct and matches the pinned table within +1.8 pct",
       rng=[1889.3, 1917.0]),
    mk(17, "prefill_tok_s", 1855.7, "tok/s",
       "4,096-token cold control (4,097-4,106 tokens) so the 32K number can be read against a length this "
       "row already covers: wl306's ~4,648-token derived figure was 1,820.6 (within 1.9 pct), vendor "
       "revised 4K is 1,343.3 and pinned 1,944.0",
       rng=[1739.9, 1901.2]),
    mk(18, "ttft_ms", 17270, "ms", "time to first streamed token on the 32K cold prompt, median of 3 "
       "(runs 17.101-17.348 s); vendor revised TTFT at 32K is 25.59 s, pinned table 17.88 s", n=3),
    mk(19, "ttft_ms", 2210, "ms", "time to first streamed token on the 4K cold control, median of 3 "
       "(runs 2.156-2.355 s)", n=3),
]
d["measurements"].extend(rows)

# supersede the open-question tail inside measurement 13's method (wl309 two-pass rule)
m13 = next(m for m in d["measurements"] if m["id"].endswith("-13"))
old13 = "plan-20261212-03 measures 32K"
assert m13["method"].endswith(old13), "measurement 13 tail moved"
m13["method"] = m13["method"][: -len(old13)] + (
    "plan-20261212-03 measured 32K on 2026-12-12: SUPERSEDED by box-2026-12-12-wl312glm53-16")

d["caveats"].append(
    "Vendor prefill claim settled 2026-12-12 (was the open question in the 11 Dec rows): our 32K cold "
    "prefill median is 1,898.5 tok/s (n=3, TTFT 17.27 s) on the identical boot, vs the vendor's claim of "
    "record 1,297.0 (revised main table) and 1,865.0 (pinned-commit table). We reproduce the PINNED table "
    "within 1.8 pct and beat the REVISED headline by 46.4 pct - so the vendor's own ~30 pct prefill "
    "downgrade between README revisions does not reproduce on our box with our method (nonce-first prompts "
    "defeat the prompt cache; single stream; the vendor bench used sparkDash, config not stated to match). "
    "A workload that REUSES prefixes on this engine will see faster time-to-first-token than these rows, "
    "not slower: these are deliberately cache-cold.")
d["updated"] = "2026-12-12"

tmp = ROW + ".wl313"
json.dump(d, open(tmp, "w"), indent=2, ensure_ascii=False); open(tmp, "a").write("\n")
os.replace(tmp, ROW)
print("APPENDED", len(rows), "rows; total measurements now", len(d["measurements"]),
      "; caveats", len(d["caveats"]))
