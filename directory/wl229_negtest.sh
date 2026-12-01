#!/bin/bash
# wl229 negative suite: every case MUST abort for its OWN reason; clean run must write.
set -uo pipefail
SB=/tmp/wl229sb
cd ~/.hermes/state/sr491/repo/directory
rm -rf $SB; mkdir -p $SB
cp -a ./data $SB/data && cp -a ~/.hermes/state/sr491/wl192 $SB/wl192
[ -f $SB/data/setups/qwen38-27b-nvfp4-bf16head-sglang-dflash2.json ] || { echo "SETUP FAIL: no sandbox row"; exit 1; }

export DATA_OVERRIDE=$SB/data SRC_OVERRIDE=$SB/wl192
fails=0
chk () { # $1 name  $2 expect(rc)  $3 needle  4.. env
  local name="$1" want="$2" needle="$3"; shift 3
  local out rc
  out=$(env "$@" python3 wl229_book_dflash_canonical.py 2>&1); rc=$?
  if [ "$rc" = "$want" ] && echo "$out" | grep -qF "$needle"; then
    echo "PASS  $name (rc=$rc) :: $(echo "$out" | grep -F "$needle" | head -1 | cut -c1-110)"
  else
    echo "FAIL  $name rc=$rc want=$want needle='$needle'"; echo "$out" | tail -2 | sed 's/^/        /'; fails=$((fails+1))
  fi
}
chk "G3 image-digest mismatch" 1 "G3 the two boots used different image digests" NEG=digest
chk "G2 checkpoint mismatch"   1 "G2 checkpoint mismatch"                       NEG=checkpoint
chk "G3 unhealthy record"      1 "not healthy (bench_ok"                        NEG=health
chk "G4 empty-content proof"   1 "G4 "                                         NEG=cleanrows
chk "clean sandbox writes"     0 "WROTE "                                 NEG=none
chk "idempotent re-run aborts" 1 "already"                 NEG=none

echo "--- artifacts ---"
ls $SB/data/setups/ | grep "dflash2-public" || { echo "FAIL no new row file"; fails=$((fails+1)); }
n=$(grep -c 'CANONICAL BENCH MOVED' $SB/data/setups/qwen38-27b-nvfp4-bf16head-sglang-dflash2.json)
echo "pointer caveat occurrences: $n (want 1)"; [ "$n" = 1 ] || fails=$((fails+1))
python3 - "$SB" <<'PY'
import json,sys,hashlib
sb=sys.argv[1]
new=json.load(open(f"{sb}/data/setups/qwen38-27b-nvfp4-bf16head-sglang-dflash2-public-2026-12.json"))
old=json.load(open(f"{sb}/data/setups/qwen38-27b-nvfp4-bf16head-sglang-dflash2.json"))
live=json.load(open("data/setups/qwen38-27b-nvfp4-bf16head-sglang-dflash2.json"))
print("new meas:",[(m['id'][-2:],m['metric'],m['value'],m.get('range')) for m in new['measurements']])
print("new status/tier:",new['status'],new['provenance_tier'],"| engine.image",new['engine']['image'],"fork",new['engine']['requires_fork'])
print("old meas count unchanged in sandbox:",len(old['measurements']))
print("LIVE old row untouched by sandbox run:",hashlib.sha256(open("data/setups/qwen38-27b-nvfp4-bf16head-sglang-dflash2.json","rb").read()).hexdigest()[:12])
rng=[m for m in new['measurements'] if m.get('note') and 'RANGE' in m['note']]
print("RANGE-noted cells:",[m['metric'] for m in rng],"-> expect the essay decode row")
assert rng, "no RANGE note"
assert len(new['measurements'])==6 and len(new['caveats'])==7
print("shape asserts OK")
PY
echo "TOTAL FAILURES: $fails"
exit $fails
