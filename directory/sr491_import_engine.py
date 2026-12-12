#!/usr/bin/env python3
"""SR-491/wl197: import one wl192 CONTAINER-engine run (sglang / vLLM) into the directory.

Usage: python3 sr491_import_engine.py <label> <setup-id> [--mode measured|negative|deviation] [--dry]
--mode deviation (wl201, 1 Dec): for the start-model.sh / fabricated-card-command family (wl199).
  The measured numbers are booked like --mode measured, but the card command's ABSENCE is booked as
  a known_failure and works_as_written is forced false: the result-file flag certifies only the
  substituted serve command (wl190 rule - a bench that succeeds after a deviation cannot certify the
  un-deviated command).
Reads  ~/.hermes/state/sr491/wl192/wl192-<label>.json
       (rsync'd from spark:~/lab/queue/results/, runner = ~/lab/wl192_engine.sh)
Writes data/setups/<setup>.json only. It NEVER edits a model's practical_baseline.

Why not sr491_import_wl189.py: that importer pins llama.cpp build 12035 and quotes the
llama-server CLI rc. A container run pins an IMAGE DIGEST instead (validator: engine.image_digest
is the only resolution=exact runtime pin for a container, validate.py ~1065), carries a memory-pin
deviation the card never names, and its weights are often bf16 - which fails the directory's
4-bit-or-better baseline rule, so such a row must stay setup-only.

wl208 (1 Dec) RECOVERY: a row already booked BROKEN can be re-imported from a fix-path run
without losing the as-written negative. --allow-status=broken + --mode=deviation + --proof=TEXT
where TEXT contains "REMEDY BOOTS" (or "BROKEN AS WRITTEN"). Existing known_failures are
PRESERVED (append-only), the proof travels into the row's caveats, and no second as-written KF
is invented (the fabricated-command KF text is only true for the wl199 family). Default stays
--allow-status=untested so G1 still refuses every double-import.

Guards (each one proved to fire by the selftest, wl74/wl79 family rule):
  G1 setup exists, setup.id matches the filename, status == "untested" (or ALLOW_STATUS for a
     wl208 broken-row recovery, which additionally needs --mode=deviation + --proof)
  G2 result model_repo == setup.variation.checkpoint after quote/whitespace normalisation
     (the runner env-file parser leaves literal single quotes on some fields - wl192 tess26b proved it)
  G3 result command_as_written == setup.run.command after the same normalisation, so a result can
     never be booked onto a different card's row
  G4 quant in {bf16,fp16,f32} => --mode measured requires --setup-only semantics (baseline untouched,
     and the caveat says the row is a weight-precision record, not a recommended way to run it)
  G5 mode measured: all four bench medians + both ttft present, and an image digest present
  G6 mode negative: fail_stage + cause present, and no measurements are invented
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SRC_DIR = os.path.expanduser("~/.hermes/state/sr491/wl192")
RUNDATE = ""  # derived from the result file's date once RES is loaded (wl201: rows land on 1 Dec+)
BASELINE_OK_QUANT = re.compile(r"^(gguf-q|fp8|nvfp4|int8|q8)")


def sha(p):
    return subprocess.run(["sha256sum", p], capture_output=True, text=True).stdout.split()[0][:16]


def norm(s):
    """Strip the literal shell quotes the runner's env-file parser can leave on a field."""
    if s is None:
        return ""
    s = str(s).strip()
    while len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1].strip()
    return re.sub(r"\s+", " ", s)


def fail(msg):
    print(f"ABORT: {msg}")
    sys.exit(1)


def flag_list(cmd):
    """The flags the RUNNER added on top of the card command (the recorded deviation).
    wl288c (7 Dec): the reference is the INTERSECTION of command_as_written and the card command.
    Recovery rows (wl208) set AS_WRITTEN to the PINNED command, so served-minus-aswritten returned
    [] and booked engine.flags=none while the whole point of the row was the pin. For every normal
    row asw == card, so this changes nothing; for recovery rows the pin (absent from card) now
    lands in PINS exactly once."""
    aswset = set(norm(RES.get("command_as_written")).split()) & set(norm(cardcmd).split())
    extra = [t for t in norm(RES.get("served_command")).split() if t not in aswset]
    out, i = [], 0
    while i < len(extra):
        if extra[i].startswith("--"):
            pair = [extra[i]]
            if i + 1 < len(extra) and not extra[i + 1].startswith("--"):
                pair.append(extra[i + 1])
                i += 1
            out.append(" ".join(pair))
        i += 1
    return out


args = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(args) != 2:
    fail("usage: sr491_import_engine.py <label> <setup-id> [--mode measured|negative|deviation] "
         "[--allow-status=broken] [--proof=TEXT] [--dry]  (flags use = not a space, wl207)")
LABEL, SETUP_ID = args
DRY = "--dry" in sys.argv
MODE = "measured"
ALLOW_STATUS = "untested"  # wl208
PROOF = ""                 # wl208
for a in sys.argv:
    if a.startswith("--mode="):
        MODE = a.split("=", 1)[1]
    elif a.startswith("--allow-status="):
        ALLOW_STATUS = a.split("=", 1)[1]
    elif a.startswith("--proof="):
        PROOF = a.split("=", 1)[1]
if MODE not in ("measured", "negative", "deviation"):
    fail(f"unknown --mode {MODE!r}")
RECOVER = False
if ALLOW_STATUS != "untested":
    # wl208: recovery is ONLY for a row booked broken by its own as-written run, re-imported from a
    # fix-path measurement. Anything else must go through the normal status=untested path.
    if ALLOW_STATUS != "broken":
        fail(f"--allow-status={ALLOW_STATUS!r} refused; wl208 supports only 'broken' recovery")
    if MODE != "deviation":
        fail("recovery refused: wl208 requires --mode=deviation (the remedy IS the deviation)")
    if not PROOF:
        fail("recovery refused: --proof=TEXT required (wl208); it must contain 'REMEDY BOOTS' "
             "(or 'BROKEN AS WRITTEN'), so the evidence travels with the row instead of a silent flip")
    if "REMEDY BOOTS" not in PROOF and "BROKEN AS WRITTEN" not in PROOF:
        fail("recovery refused: --proof must contain 'REMEDY BOOTS' (or 'BROKEN AS WRITTEN') (wl208)")
    RECOVER = True

rf = os.path.join(SRC_DIR, f"wl192-{LABEL}.json")
if not os.path.isfile(rf):
    fail(f"result file missing: {rf}")
RES = json.load(open(rf))
assert norm(RES["recipe"]) == f"wl192-{LABEL}", f"recipe field {RES['recipe']!r} != wl192-{LABEL}"
RUNDATE = str(RES.get("date") or "")[:10] or "2026-11-30"  # per-result run date (wl201)

SP = os.path.join(DATA, "setups", SETUP_ID + ".json")
if not os.path.isfile(SP):
    fail(f"G1 setup file missing: {SP}")
setup = json.load(open(SP))
if setup.get("id") != SETUP_ID:
    fail(f"G1 setup id inside file is {setup.get('id')!r}, filename says {SETUP_ID!r}")
if setup.get("status") != ALLOW_STATUS:
    fail(f"G1 {SETUP_ID}: status={setup.get('status')!r} != --allow-status={ALLOW_STATUS!r} "
         f"(already imported? recovering a broken row needs --allow-status=broken, wl208)")

# G2 / G3 - the result must be the run of THIS card
ckpt, mrepo = norm(setup["variation"]["checkpoint"]), norm(RES.get("model_repo"))
if ckpt != mrepo:
    fail(f"G2 {SETUP_ID}: checkpoint {ckpt!r} != result model_repo {mrepo!r}")
cardcmd, asw = norm(setup.get("run", {}).get("command")), norm(RES.get("command_as_written"))
# wl204: negative mode on the fabricated-command family (start-model.sh, wl199) has a DIFFERENT
# command_as_written by construction - the substitution is the experiment. Allow it exactly like
# deviation mode: only with the BROKEN AS WRITTEN proof in the result note (DEVNEG below).
if cardcmd != asw and MODE not in ("deviation", "negative"):
    fail(f"G3 {SETUP_ID}: card run.command and the command we actually ran as written differ:\n"
         f"    card:   {cardcmd}\n    as-writ:{asw}")
DEVNEG = MODE == "negative" and cardcmd != asw
if DEVNEG:
    # wl209 (1 Dec): accept the proof in --proof too, mirroring the deviation branch below.
    # The q3827dsp DSpark fail-sidecar is honest evidence whose NOTE (written by the runner env
    # before this gate existed) lacks the literal phrase; the evidence must travel with the row
    # via PROOF rather than forcing an edit to a shipped result file.
    if "BROKEN AS WRITTEN" not in f"{RES.get('note') or ''} {PROOF}":
        fail("negative refused: card command differs from the command we ran and the result note "
             "carries no 'BROKEN AS WRITTEN' proof (wl204 rule)")
if MODE == "deviation":
    # wl201: deviation rows exist precisely because the card command is broken (wl199 fabricated
    # start-model.sh family). Refuse the mode when it is NOT needed, and require the result note to
    # carry the defect proof, so a mismatched pair can never be quietly booked.
    if cardcmd == asw:
        fail(f"deviation refused: card command IS what we ran as written - use --mode measured")
    _prv = f"{RES.get('note') or ''} {PROOF}"
    if "BROKEN AS WRITTEN" not in _prv and "REMEDY BOOTS" not in _prv:
        fail("deviation refused: the result note (or --proof=, wl208) must contain "
             "'BROKEN AS WRITTEN' or 'REMEDY BOOTS' with the proof (wl199 family), so the "
             "card-command defect travels with the row")

QUANT = norm((setup.get("variation") or {}).get("quant")).lower()
MODEL_ID = setup["model"]
MP = os.path.join(DATA, "models", MODEL_ID + ".json")
model = json.load(open(MP))
BASELINE = (model.get("practical_baseline") or {}).get("status")
SIZE = (setup.get("variation") or {}).get("size_gb")
DOWNGRADE = QUANT and not BASELINE_OK_QUANT.match(QUANT)

# ---------------------------------------------------------------- negative mode
# wl204: "not-ready(mem-low-6GiB)" (host-starved during graph capture) is an OOM-family fail and
# "not-ready(container-exited)" (sglang raised at config derive / boot) is serve-stage. Neither
# matched the old needles and both would have booked stage=other (wl197 enum family). Order:
# mem-low BEFORE container-exited - the mem-low label contains neither word otherwise.
STAGE_MAP = (("mem-low", "oom"), ("container-exited", "serve"),
             ("download", "download"), ("oom", "oom"), ("memory", "oom"),
             ("prefill", "prefill"), ("decode", "decode"),
             ("argparse", "serve"), ("serve", "serve"), ("boot", "serve"),
             ("load", "load"), ("crash", "crash"))
# ORDER MATTERS: a runner label like "serve-boot (sglang argparse exit before model load, ~30 s)"
# contains the word "load" but the failure happens BEFORE the load - match serve first, else this
# row silently books a serve-stage failure as a load-stage one (wl79 wrong-field family).


def map_stage(raw):
    r = str(raw or "").lower()
    for needle, stage in STAGE_MAP:
        if needle in r:
            return stage
    return "other"


if MODE == "negative":
    if not RES.get("fail_stage") or not RES.get("cause"):
        fail("G6 negative import needs fail_stage + cause in the result file")
    if RES.get("summary"):
        fail("G6 negative import refused: the result file has bench numbers, treat it as measured")
    # wl204: the runner's fail sidecars carry the boot tail inside `cause` ("...; boot tail: <err>")
    # and leave fail_message/error_tail/fix_option empty for container-exited deaths.
    boot_tail = re.sub(r"^.*?boot tail: ", "", str(RES.get("cause") or ""), count=1)
    rc_txt = f", rc={RES['fail_rc']}" if RES.get("fail_rc") is not None else ""
    caveat = (
        f"Card run on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified) on {RUNDATE}: it did not "
        f"serve as written. Stage {RES['fail_stage']}{rc_txt}. Cause: {RES['cause']}",
        f"Raw run: spark:~/lab/queue/results/wl192-{LABEL}.json; boot log "
        f"spark:~/lab/wl192-jobs/{LABEL}/boot.log; recipes.log line "
        f"'{RES['date'][:10]} WL192 {LABEL} FAIL'.",
    )
    known = [{
        "id": f"{SETUP_ID}-as-written-{RUNDATE}",
        "stage": map_stage(RES["fail_stage"]),
        "trigger": ((f"card engine flags run as a direct serve in " if DEVNEG else f"card command run verbatim in ")
                    + f"{norm(RES.get('engine_image') or RES.get('engine'))} "
                    + f"on our DGX Spark, {RUNDATE} (runner stage label: {norm(RES['fail_stage'])})"
                    + ("; the card's own run.command does not exist in the cited repo (wl199 audit)" if DEVNEG else "")),
        "effect": norm(RES.get("fail_message")) or norm(RES.get("error_tail")) or boot_tail[:300],
        "quote": (norm(RES.get("error_tail")) or boot_tail)[:600],
        "status": "open",
        "observed_date": RUNDATE,
        "date": RUNDATE,
        "source": f"spark:~/lab/queue/results/wl192-{LABEL}.json",
        "locator": f"spark:~/lab/wl192-jobs/{LABEL}/boot.log",
        "note": norm(RES.get("fix_option")) or "",
    }]
    setup["status"] = "broken"
    setup["schema_version"] = 2  # wl204: known_failures is a v2 block; the negative branch exits
    # before the measured path's setdefault, so a negative row written without it fails validate.py
    setup["provenance_tier"] = None
    setup["measurements"] = []
    setup["known_failures"] = (setup.get("known_failures") or []) + known
    setup["caveats"] = (setup.get("caveats") or []) + list(caveat)
    setup["updated"] = RUNDATE
    print(f"[{LABEL}] NEGATIVE setup={SETUP_ID} model={MODEL_ID} quant={QUANT} status=broken")
    print("  setup sha before", sha(SP))
    if DRY:
        print("DRY: nothing written")
        sys.exit(0)
    json.dump(setup, open(SP, "w"), indent=2, ensure_ascii=False)
    open(SP, "a").write("\n")
    print("  setup sha after ", sha(SP))
    sys.exit(0)

# ---------------------------------------------------------------- measured mode
s = RES.get("summary") or {}
mid = lambda k: (s.get(k) or {}).get("decode_median")
rng = lambda k: (s.get(k) or {}).get("decode_range")
ttft = lambda k: (s.get(k) or {}).get("ttft_median_s")
ptok = lambda k: (s.get(k) or {}).get("prompt_tokens")
n = lambda k: (s.get(k) or {}).get("n")
M1, M8 = mid("summ_1k"), mid("summ_8k")
MC, ME = mid("code"), mid("essay")
if M1 is None or M8 is None or MC is None or ME is None:
    fail(f"G5 {LABEL}: bench missing a decode median "
         f"(1k={M1} 8k={M8} code={MC} essay={ME})")
T1, T8 = ttft("summ_1k"), ttft("summ_8k")
if T1 is None or T8 is None:
    fail(f"G5 {LABEL}: bench missing a ttft median")
D1, T1, T8 = float(M1), float(T1), float(T8)
DIGEST = norm(RES.get("engine_image_digest")).replace("digest=", "")
if not DIGEST or "sha256:" not in DIGEST:
    fail(f"G5 {LABEL}: no usable image digest ({RES.get('engine_image_digest')!r}) - a box/measured "
         "container row is not exact-pinnable without it")
if RES.get("bench_ok") is not True:
    fail(f"G5 {LABEL}: bench_ok is {RES.get('bench_ok')!r}, not True")

IMAGE = norm(RES.get("engine_image") or RES.get("engine"))
SERVED = norm(RES.get("served_command"))
PINS = flag_list(SERVED)
# wl306c (11 Dec): the old one-liner labelled every non-vllm image "sglang", which silently
# mis-books a TensorFold / custom-engine boot (the print is what a human reads as the engine).
# Order matters: most specific first, then fall back to the row's own declared engine.id.
_match = next((k for k in ("vllm", "sglang", "tensorfold") if k in IMAGE.lower()), None)
ENGINE_KIND = _match or (norm((setup.get("engine") or {}).get("id")) or "sglang").lower()
bandwidth = (round(D1 * float(SIZE), 1) if (SIZE and not RES.get("moe_sparse")) else None)
# wl306c: decode x TOTAL weight size is a bandwidth attribution only for a DENSE model that reads
# every weight every token. A 288-expert / top-8 MoE reads ~3% of it, so the result file can opt out.

RUNWHAT = ("Card command run verbatim" if MODE == "measured"
           else "DEVIATION RUN (wl199/wl201): the published card command is broken as written; the substituted serve command below ran")
_head = (norm(RES.get("method_prefix")) if RES.get("method_prefix") else
         (f"wl192_engine.sh on our DGX Spark (MSI EdgeXpert, GB10, 128 GB unified LPDDR5). "
          f"{RUNWHAT} inside the public container image {IMAGE} "
          f"(docker run --gpus all --network host)"))
method = (_head.rstrip(". ") + f". Served: {SERVED}. "
          f"Engine readiness = /health 200 + a 1-request chat smoke "
          f"(answer tail {json.dumps((RES.get('functional_check') or {}).get('answer_tail'))[:60]}); "
          f"cold start to ready {RES.get('startup_s')} s, MemAvailable at ready "
          f"{RES.get('mem_avail_ready_gib')} GiB. Bench = openai_bench.py streaming "
          f"/v1/chat/completions, single stream, one warm-up discarded, fresh nonce per summarise "
          f"prompt, decode = median of {n('summ_1k') or 3} runs.")

def mk(i, metric, value, unit, key, note, with_range=True):
    m = {"id": f"box-{RUNDATE}-wl192{LABEL}-{i:02d}", "metric": metric, "value": value, "unit": unit,
         "provenance": "box", "date": RUNDATE, "stat": "median", "n": n(key) or 3, "concurrency": 1,
         "method": method + (f"; {note}" if note else "")}
    if with_range and rng(key):
        m["range"] = rng(key)
    return m

meas = [
    mk(1, "decode_per_stream", mid("summ_1k"), "tok/s", "summ_1k",
       f"summarise filler, short prompt ({ptok('summ_1k')}-token prefill)"),
    mk(2, "decode_per_stream", mid("summ_8k"), "tok/s", "summ_8k",
       f"summarise filler, long prompt ({ptok('summ_8k')}-token prefill)"),
    mk(3, "decode_code", mid("code"), "tok/s", "code", "code prompt"),
    mk(4, "decode_essay", mid("essay"), "tok/s", "essay", "essay prompt"),
    mk(5, "ttft_ms", round(T8 * 1000), "ms", "summ_8k",
       f"time to first streamed token on the {ptok('summ_8k')}-token prefill", with_range=False),
    mk(6, "ttft_ms", round(T1 * 1000), "ms", "summ_1k",
       f"time to first streamed token on the {ptok('summ_1k')}-token prefill", with_range=False),
]

caveats = [
    RES.get("caveat_override") or (
        f"Measured on our DGX Spark on {RUNDATE} in the "
        f"{'recipe-built' if RES.get('recipe_built_image') else 'public'} container {IMAGE} at digest "
        f"{DIGEST.split(':')[-1][:16]}. The card's own context/request settings were overridden by the "
        f"box's memory pins ({', '.join(PINS) if PINS else 'none'}), so this is a box measurement of the "
        f"engine + weights, NOT a run of the unmodified card command."),
]
if RES.get("works_as_written") is None:
    if RES.get("why_not_as_written"):
        caveats.append("works_as_written is null: " + norm(RES.get("why_not_as_written")) +
                       " The runner's own flag was reset to null for exactly this reason (wl190 rule: a "
                       "bench that succeeds after a deviation cannot certify the un-deviated command).")
    else:
        caveats.append("works_as_written is unknown: the card command as published was never booted on "
                       "this box (SR-75 rule - an unpinned boot drove MemAvailable to 0 during CUDA-graph "
                       "capture on GB10), so this row records the pinned configuration only. The runner's "
                       "own flag was reset to null for exactly this reason (wl190 rule: a bench that "
                       "succeeds after a deviation cannot certify the un-deviated command).")
if bandwidth:
    caveats.append(f"GPU attribution: decode x weight size = {mid('summ_1k')} tok/s x {SIZE} GB = "
                   f"~{bandwidth} GB/s of the ~273 GB/s shared LPDDR5 pool, which only a GPU-resident "
                   f"read reaches on this box (backend line: {norm(RES.get('backend_line'))}).")
if DOWNGRADE:
    caveats.append(f"Weight precision {QUANT.upper()} is above the directory's 4-bit-or-better rule for a "
                   f"model's practical baseline, so this row is recorded on the setup only and "
                   f"practical_baseline stays '{BASELINE}'.")
    if RES.get("note"):
        caveats.append(f"Runner note: {norm(RES.get('note'))}")

if MODE == "deviation":
    caveats.insert(0, (
        f"Card command BROKEN AS WRITTEN: '{cardcmd}' cannot run "
        f"(see runner note and known_failures). The numbers on this row come from the substituted "
        f"serve command with the card's own engine flags kept verbatim. wl190 rule: a bench that "
        f"succeeds after a deviation cannot certify the un-deviated command, so works_as_written is "
        f"recorded false even though the result file's flag says true (that flag certifies only the "
        f"substituted run)."))
    if RECOVER:
        # wl208: the row already carries the as-written known_failure from the earlier negative
        # import - PRESERVE it (never drop, never duplicate) and book the remedy evidence as a
        # caveat instead of inventing a second KF with the fabricated-command text (wl199 wording
        # would be FALSE for the ctx-refusal family: the command exists, it just refuses to boot).
        caveats.append(f"wl208 RECOVERY PROOF (broken -> measured, as-written KF preserved): {norm(PROOF)}")
    else:
        setup["known_failures"] = (setup.get("known_failures") or []) + [{
            "id": f"{SETUP_ID}-aswritten-missing-{RUNDATE}",
            "stage": "other",
            "trigger": f"card run.command '{cardcmd}' from {norm((setup.get('run') or {}).get('repo'))}",
            "effect": norm(RES.get("note"))[:400],
            "quote": norm(RES.get("note"))[:600],
            "status": "open",
            "observed_date": RUNDATE,
            "date": RUNDATE,
            "source": f"spark:~/lab/queue/results/wl192-{LABEL}.json",
            "locator": f"spark:~/lab/wl192-jobs/{LABEL}/cmd_as_written.txt",
            "note": "command proven absent from the repo by GitHub tree API (wl199, 30 Nov)",
        }]

setup["status"] = "measured"
setup["provenance_tier"] = "box"
eng = setup.setdefault("engine", {})
eng["version"] = DIGEST
eng["image_digest"] = DIGEST
eng["image"] = IMAGE
eng["config"] = SERVED
# wl205 (1 Dec): engine.spec_decode must describe the boot we MEASURED, not the card's claim.
# The wl192 deviation runs drop the draft/EAGLE flag (no draft path was ever resolved), so a row
# that inherited spec_decode="eagle" while its served command has no --speculative flag silently
# mis-books a no-spec baseline as a spec-decode result (q3535bf8, q3635v15 - same class as wl197's
# enum mis-book). Only correct when the served command provably carries no spec flag at all.
_served_l = SERVED.lower()
if "--speculative" not in _served_l and "--draft" not in _served_l:
    if eng.get("spec_decode") not in (None, "none"):
        caveats.append(
            f"engine.spec_decode corrected '{eng.get('spec_decode')}' -> 'none': the measured serve "
            f"command carries no --speculative/--draft flag, so every number on this row is a "
            f"NO-SPEC baseline. The card's speculative-decoding claim is untested here (wl192 runs "
            f"resolve no draft path; SR-75 class note).")
        eng["spec_decode"] = "none"
eng["flags"] = (eng.get("flags") or []) + [f for f in PINS if f not in (eng.get("flags") or [])]
# wl205: an engine-image failure we hit BEFORE the working boot is its own known_failure, not a
# sentence inside the as-written KF (the two facts have different stages and different fixes).
_crash = norm(RES.get("latest_image_crash"))
if _crash:
    setup.setdefault("known_failures", [])
    setup["known_failures"] = (setup["known_failures"] or []) + [{
        "id": f"{SETUP_ID}-image-crash-{RUNDATE}",
        "stage": "load",
        "trigger": _crash[:200],
        "effect": "Server dies during weight load on that image; the row was measured on the "
                  "card-cited fallback image instead, so the primary image is not usable here.",
        "quote": _crash[:600],
        "status": "workaround",  # validate.py enum: fixed|intermittent|open|workaround
        "observed_date": RUNDATE,
        "date": RUNDATE,
        "source": f"spark:~/lab/queue/results/wl192-{LABEL}.json",
        "locator": f"spark:~/lab/queue/results/wl192-{LABEL.replace('_v15', 'bnv4')}.json",
        "note": "Workaround: use the image named on this row (engine.image / image_digest).",
    }]
setup.setdefault("schema_version", 2)
setup["measurements"] = meas
setup["caveats"] = (setup.get("caveats") or []) + caveats
if MODE in ("measured", "deviation"):
    # wl203 (1 Dec): the untested row's pre-measurement caveat "no benchmark has been run.
    # There are no numbers for this entry yet." must NOT survive onto a row that now HAS
    # box measurements - it read as a self-contradiction on the site. Measured rows only;
    # negative rows legitimately keep "no numbers".
    _stale = [c for c in setup["caveats"] if "no benchmark has been run" in c]
    if _stale:
        setup["caveats"] = [c for c in setup["caveats"] if c not in _stale]
        print(f"  dropped {len(_stale)} stale pre-measurement caveat(s)")
setup["updated"] = RUNDATE
req = setup.setdefault("requirements", {})
req["notes"] = (f"Estimate {req.get('memory_gb')} GB (file x1.1 + KV headroom); measured on DGX Spark "
                f"{RUNDATE} in-container at ctx {next((p.split()[-1] for p in PINS if 'ctx' in p or 'model-len' in p or 'context' in p), 'default')}: "
                f"MemAvailable {RES.get('mem_avail_ready_gib')} GiB while serving, weights "
                f"{SIZE} GB.")

print(f"[{LABEL}] setup={SETUP_ID} model={MODEL_ID} quant={QUANT} engine={ENGINE_KIND} "
      f"setup-only={bool(DOWNGRADE)}")
print(f"  decode 1k/8k/code/essay = {mid('summ_1k')}/{mid('summ_8k')}/{mid('code')}/{mid('essay')} tok/s; "
      f"startup {RES.get('startup_s')} s; digest ...{DIGEST.split(':')[-1][:12]}")
print(f"  model practical_baseline left at '{BASELINE}' (this importer never writes it)")
print("  setup sha before", sha(SP))
if DRY:
    print("DRY: nothing written")
    sys.exit(0)
json.dump(setup, open(SP, "w"), indent=2, ensure_ascii=False)
open(SP, "a").write("\n")
print("  setup sha after ", sha(SP))
