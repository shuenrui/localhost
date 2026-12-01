#!/bin/bash
# wl232 negtest: prove the builder ABORTS on each broken input, then WRITE once in a sandbox,
# then prove the idempotent re-run aborts. Live data is never touched here.
set -uo pipefail
cd /home/orangepi/.hermes/state/sr491/repo/directory
SB=$(mktemp -d /tmp/wl232neg.XXXX)
cp -r data "$SB/data"
pass=0; failn=0

check () { # name, expected-substring
  local name="$1" want="$2" out rc
  out=$(DATA_OVERRIDE="$SB/data" NEG="$name" python3 wl232_book_packed_dflash.py 2>&1); rc=$?
  if [ $rc -ne 0 ] && echo "$out" | grep -qF "$want"; then
    echo "PASS neg:$name -> ABORT ($want)"; pass=$((pass+1))
  else
    echo "FAIL neg:$name rc=$rc out=$(echo "$out" | tail -2)"; failn=$((failn+1))
  fi
}

check health "G3 wl192-p16dflash27b: not healthy"
check checkpoint "G2 checkpoint mismatch"
check digest "G3 no image digest"
check cleanrows "G4 empty-content tally is 0"
check twinmissing "G8 twin row: essay matched 0 measurements"
check notfound "G7 twin measurement"
check leavepending "G7"

# negative runs must not have written anything
if diff -rq data "$SB/data" >/dev/null 2>&1; then
  echo "PASS negatives-left-sandbox-untouched"; pass=$((pass+1))
else
  echo "FAIL negatives wrote into the sandbox:"; diff -rq data "$SB/data" | head -5; failn=$((failn+1))
fi

echo "=== sandbox full write ==="
out=$(DATA_OVERRIDE="$SB/data" python3 wl232_book_packed_dflash.py 2>&1); rc=$?
echo "$out" | tail -4
if [ $rc -eq 0 ] && [ -f "$SB/data/setups/qwen38-27b-nvfp4-packed-sglang-dflash2-public-2026-12.json" ]; then
  echo "PASS sandbox-write"; pass=$((pass+1))
else
  echo "FAIL sandbox-write rc=$rc"; failn=$((failn+1))
fi

echo "=== idempotent re-run must abort on G1 ==="
out=$(DATA_OVERRIDE="$SB/data" python3 wl232_book_packed_dflash.py 2>&1); rc=$?
if [ $rc -ne 0 ] && echo "$out" | grep -qF "G1"; then
  echo "PASS idempotent-abort ($(echo "$out" | head -1))"; pass=$((pass+1))
else
  echo "FAIL idempotent rc=$rc $(echo "$out" | tail -2)"; failn=$((failn+1))
fi

echo "=== validate the sandbox build ==="
python3 validate.py "$SB/data" 2>&1 | tail -3
echo "SANDBOX=$SB  PASS=$pass FAIL=$failn"
[ $failn -eq 0 ]
