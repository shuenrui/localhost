#!/bin/bash
# wl249b_negtest.sh - prove every guard in wl249b_book_bf16head_vllm_mtp.py actually FIRES,
# in a pristine sandbox copy of data/ per case (wl240: a shared sandbox contaminates later cases),
# and that an aborted pass writes NOTHING and never touches the live repo.
set -uo pipefail
DIR=~/.hermes/state/sr491/repo/directory
NEWROW=qwen38-27b-nvfp4-bf16head-vllm-mtp-spark-2026-12
MASTER=/tmp/wl249b-master
SB=/tmp/wl249b-sb
rm -rf "$MASTER"; mkdir -p "$MASTER"; cp -a "$DIR/data" "$MASTER/data"
LIVE_SHA_BEFORE=$(sha256sum "$DIR/data/setups/qwen38-27b-nvfp4-bf16head-vllm-spark-2026-12.json" | cut -c1-16)
declare -A WANT=(
  [repo]=M2 [health]=M3 [digest]=M4 [cmd]=M4 [nodraft]=M4
  [flagdiff]=M5 [empty]=M7 [badid]=M11 [stale]=M9 [hide-outlier]=M10 [clobber]="PART B"
)
pass=0; fail=0
for NEG in repo health digest cmd nodraft flagdiff empty badid stale hide-outlier clobber; do
  rm -rf "$SB"; mkdir -p "$SB"; cp -a "$MASTER/data" "$SB/data"
  OUT=$(cd "$DIR" && NEG=$NEG DATA_OVERRIDE=$SB/data python3 wl249b_book_bf16head_vllm_mtp.py 2>&1 | tail -4)
  RC=$?
  want=${WANT[$NEG]}
  wrote=0
  [ -f "$SB/data/setups/$NEWROW.json" ] && wrote=1
  if echo "$OUT" | grep -q "ABORT" && echo "$OUT" | grep -q "$want"; then
    if [ "$wrote" = "1" ]; then
      echo "FAIL $NEG: aborted but STILL wrote the row file"; fail=$((fail+1))
    else
      echo "PASS $NEG -> $want fired, nothing written"; pass=$((pass+1))
    fi
  else
    echo "FAIL $NEG: guard $want did NOT fire (rc=$RC)"; echo "       out: $(echo "$OUT" | tail -1 | cut -c1-120)"; fail=$((fail+1))
  fi
done
LIVE_SHA_AFTER=$(sha256sum "$DIR/data/setups/qwen38-27b-nvfp4-bf16head-vllm-spark-2026-12.json" | cut -c1-16)
[ -f "$DIR/data/setups/$NEWROW.json" ] && { echo "FAIL live repo polluted by the negative pass"; fail=$((fail+1)); }
if [ "$LIVE_SHA_BEFORE" = "$LIVE_SHA_AFTER" ]; then
  echo "PASS live control row sha unchanged ($LIVE_SHA_AFTER)"
else
  echo "FAIL live control row changed ($LIVE_SHA_BEFORE -> $LIVE_SHA_AFTER)"; fail=$((fail+1))
fi
# POSITIVE control: the unmutated builder must SUCCEED in the sandbox and write the row
rm -rf "$SB"; mkdir -p "$SB"; cp -a "$MASTER/data" "$SB/data"
if (cd "$DIR" && DATA_OVERRIDE=$SB/data python3 wl249b_book_bf16head_vllm_mtp.py >/tmp/wl249b-pos.log 2>&1) &&
   [ -f "$SB/data/setups/$NEWROW.json" ]; then
  echo "PASS positive control wrote the row in the sandbox ($(sha256sum "$SB/data/setups/$NEWROW.json" | cut -c1-16))"
  pass=$((pass+1))
else
  echo "FAIL positive control did not produce the row"; tail -3 /tmp/wl249b-pos.log; fail=$((fail+1))
fi
# IDEMPOTENCE: a second apply over the same sandbox must abort on M1
IDEM=$(cd "$DIR" && DATA_OVERRIDE=$SB/data python3 wl249b_book_bf16head_vllm_mtp.py 2>&1 | tail -1)
echo "       idem output: $(echo "$IDEM" | cut -c1-110)"
if echo "$IDEM" | grep -q "ABORT: M1 "; then
  echo "PASS idempotence: second apply aborted on M1"; pass=$((pass+1))
else
  echo "FAIL idempotence: second apply did not abort on M1"; fail=$((fail+1))
fi
rm -rf "$SB"
echo "WL249B NEGTEST: $pass PASS / $fail FAIL"
[ "$fail" = "0" ] || exit 1
