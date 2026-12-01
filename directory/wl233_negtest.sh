#!/usr/bin/env bash
# wl233 negative controls for wl233_book_dspark_public.py.
# wl229 rule: a wrapper that cannot fail fabricates its own passes. Assert the ABORT TEXT, not just rc!=0,
# and prove the sandbox input files exist before believing any "abort".
set -u
R=~/.hermes/state/sr491/repo; D=$R/directory; SB=/tmp/wl233sb
rm -rf $SB; mkdir -p $SB
cp -a $D/data $SB/data
[ -f "$SB/data/setups/qwen38-27b-nvfp4-bf16head-sglang-dspark.json" ] || { echo "FAIL sandbox missing fork row"; exit 1; }
[ -f "$SB/data/setups/qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12.json" ] || { echo "FAIL sandbox missing dflash row"; exit 1; }
[ -f "$SB/data/setups/qwen38-27b-nvfp4-bf16head-sglang-mtp.json" ] || { echo "FAIL sandbox missing mtp row"; exit 1; }
for f in wl192-dspark27bm80 wl192-dspark27bm80n2 wl192-dspark27bm80n3; do
  [ -s "$HOME/.hermes/state/sr491/wl192/$f.json" ] || { echo "FAIL src missing $f.json"; exit 1; }
  [ -s "$HOME/.hermes/state/sr491/wl192/$f.json.bench.json" ] || { echo "FAIL src missing $f.bench"; exit 1; }
done
echo "SANDBOX-INPUTS-PROVED"

pass=0; failn=0
one() { # name  NEG  expected-abort-substring  expect_abort(1/0)
  local name=$1 neg=$2 want=$3 expect=$4 out rc
  out=$(cd $D && DATA_OVERRIDE=$SB/data NEG="$neg" python3 wl233_book_dspark_public.py --dry 2>&1); rc=$?
  if [ "$expect" = 1 ]; then
    if [ $rc -ne 0 ] && echo "$out" | grep -qF "$want"; then echo "PASS $name (rc=$rc) $(echo "$out"|grep -m1 -F ABORT|cut -c1-110)"; pass=$((pass+1));
    else echo "FAIL $name rc=$rc want-abort '$want'"; echo "$out" | tail -3; failn=$((failn+1)); fi
  else
    if [ $rc -eq 0 ]; then echo "PASS $name (rc=0 clean) $(echo "$out"|grep -m1 SETTLEMENT|cut -c1-80)"; pass=$((pass+1));
    else echo "FAIL $name should have passed, rc=$rc"; echo "$out"|tail -3; failn=$((failn+1)); fi
  fi
}
one positive "" "x" 0
one neg-health-n3  "dspark27bm80n3-health" "G3 wl192-dspark27bm80n3: not healthy" 1
one neg-checkpoint "checkpoint" "G2 wl192-dspark27bm80n2: checkpoint mismatch" 1
one neg-digest     "digest" "did NOT run the same image" 1
one neg-flags      "flags" "not a replication" 1
one neg-emptyzero  "emptyzero" "empty-content tally is 0" 1
one neg-stale-carry "stale-carry" "G9 new row carries a stale no-data claim" 1
# twin missing: dflash row lacks essay -> G8 must refuse to guess
python3 - "$SB" <<'PY'
import json,sys,os
sb=sys.argv[1]; p=os.path.join(sb,"data","setups","qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12.json")
d=json.load(open(p)); n=len(d["measurements"])
d["measurements"]=[m for m in d["measurements"] if "essay prompt" not in m.get("method","")]
assert len(d["measurements"])<n, "fixture did not remove the essay row"
json.dump(d,open(p,"w"),indent=2,ensure_ascii=False); print("FIXTURE dflash essay removed",n,"->",len(d["measurements"]))
PY
one neg-twinmissing "twinmissing" "do not guess" 1
rm -rf $SB
echo "WL233-NEGBUILD pass=$pass fail=$failn (expect 8/0)"
[ "$failn" = 0 ] && [ "$pass" = 8 ] || exit 1
