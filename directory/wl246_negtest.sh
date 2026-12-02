#!/bin/bash
# wl246_negtest.sh — every guard must FIRE on a broken input (a validator that cannot fail is a fake pass)
set -u
REPO=/home/orangepi/.hermes/state/sr491/repo
SB=/home/orangepi/.hermes/cache/scratch/wl246_sb
NEWROW="$SB/directory/data/setups/qwen36-27b-fp8-sglang-mtp-spark-2026-12.json"
PASS=0; FAILC=0
declare -A WANT=(
  [repo]="M2"
  [health]="M3"
  [digest]="M4 boots ran different images"
  [cmd]="M4 port-stripped commands differ"
  [nodraft]="M5 boot command carries no"
  [flagdiff]="M5 with the draft args removed"
  [empty-run]="M7 an MTP boot returned empty visible replies"
  [empties-claim]="M7 an MTP boot returned empty visible replies"
  [stale]="M9"
  [badid]="M11 two measurements share an id"
  [hide-pair]="M10 cell"
  [clobber]="field status changed"
  [badkind]="M11 source kind"
)
for CASE in "${!WANT[@]}"; do
  rm -rf "$SB"
  mkdir -p "$SB"
  cp -r "$REPO/directory" "$SB/directory" 2>/dev/null || { echo "SETUP-FAIL copy"; exit 1; }
  OUT=$(NEG="$CASE" python3 "$SB/directory/wl246_book_sglang_mtp.py" 2>&1); RC=$?
  EXPECT="${WANT[$CASE]}"
  if [ $RC -ne 0 ] && grep -qF "ABORT:" <<<"$OUT" && grep -qF "$EXPECT" <<<"$OUT" && [ ! -f "$NEWROW" ]; then
    echo "PASS neg/$CASE -> $(grep -m1 'ABORT:' <<<"$OUT" | cut -c1-80)"
    PASS=$((PASS+1))
  else
    echo "FAIL neg/$CASE rc=$RC want='$EXPECT' newrow_exists=$([ -f "$NEWROW" ] && echo yes || echo no)"
    grep -m2 -E "ABORT:|Traceback" <<<"$OUT"
    FAILC=$((FAILC+1))
  fi
done
rm -rf "$SB"
mkdir -p "$SB"
cp -r "$REPO/directory" "$SB/directory"
if python3 "$SB/directory/wl246_book_sglang_mtp.py" >/tmp/wl246_pos.log 2>&1 && [ -f "$NEWROW" ]; then
  echo "PASS positive sandbox -> $(sha256sum "$NEWROW" | cut -c1-16)"
  PASS=$((PASS+1))
else
  echo "FAIL positive sandbox"; tail -4 /tmp/wl246_pos.log; FAILC=$((FAILC+1))
fi
echo "NEGTEST RESULT: PASS=$PASS FAIL=$FAILC"
[ $FAILC -eq 0 ]
