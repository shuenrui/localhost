#!/bin/bash
# wl232b negtest: prove the bf16 third-boot stamp aborts on each broken input, writes correctly in a
# sandbox, and is idempotent. Live data untouched.
set -uo pipefail
cd /home/orangepi/.hermes/state/sr491/repo/directory
SB=$(mktemp -d /tmp/wl232bneg.XXXX)
cp -r data "$SB/data"
pass=0; failn=0

check () { # name, expected-substring
  local name="$1" want="$2" out rc
  out=$(DATA_OVERRIDE="$SB/data" NEG="$name" python3 wl232b_stamp_bf16_n3.py 2>&1); rc=$?
  if [ $rc -ne 0 ] && echo "$out" | grep -qF "$want"; then
    echo "PASS neg:$name -> ABORT ($want)"; pass=$((pass+1))
  else
    echo "FAIL neg:$name rc=$rc out=$(echo "$out" | tail -2)"; failn=$((failn+1))
  fi
}

check unhealthy "R2 wl192-q3827bf1685n3: not healthy"
check digest "R3 image differs"
check command "R4 the three boots are not one command"
check doublepin "R5 summ_8k: value"
check leaveduplicate "R7 the settle caveat must not claim anything is pending"

if diff -rq data "$SB/data" >/dev/null 2>&1; then
  echo "PASS negatives-left-sandbox-untouched"; pass=$((pass+1))
else
  echo "FAIL negatives wrote into the sandbox:"; diff -rq data "$SB/data" | head -5; failn=$((failn+1))
fi

echo "=== sandbox full write ==="
out=$(DATA_OVERRIDE="$SB/data" python3 wl232b_stamp_bf16_n3.py 2>&1); rc=$?
echo "$out" | tail -8
if [ $rc -eq 0 ] && echo "$out" | grep -qF "STAMPED qwen38-27b-bf16-official"; then
  echo "PASS sandbox-write"; pass=$((pass+1))
else
  echo "FAIL sandbox-write rc=$rc"; failn=$((failn+1))
fi
echo "=== prove the written row: only 4 decode cells moved, values match the rule ==="
python3 - "$SB" <<'PY'
import json, sys, subprocess
sb = sys.argv[1]
live = json.load(open("data/setups/qwen38-27b-bf16-official.json"))
new = json.load(open(sb + "/data/setups/qwen38-27b-bf16-official.json"))
want = {"box-2026-12-01-wl192q3827bf1685-01": 9.86, "box-2026-12-01-wl192q3827bf1685-02": 8.92,
        "box-2026-12-01-wl192q3827bf1685-03": 9.9, "box-2026-12-01-wl192q3827bf1685-04": 8.27}
bad = []
for a, b in zip(live["measurements"], new["measurements"]):
    if a["id"] != b["id"]:
        bad.append("order"); continue
    if b["value"] != want.get(b["id"], a["value"]):
        bad.append(f"{b['id']} value {a['value']}->{b['value']}")
    if b.get("metric") == "ttft_ms" and b != a:
        bad.append(f"{b['id']} ttft moved")
if len(new["caveats"]) != len(live["caveats"]) + 1:
    bad.append("caveat count")
for c in live["caveats"]:
    if c not in new["caveats"]:
        bad.append("lost caveat " + c[:40])
print("SANDBOX-ROW:", "OK" if not bad else bad)
sys.exit(0 if not bad else 1)
PY
if [ $? -eq 0 ]; then echo "PASS row-proof"; pass=$((pass+1)); else echo "FAIL row-proof"; failn=$((failn+1)); fi

echo "=== idempotent re-run must abort on R1 ==="
out=$(DATA_OVERRIDE="$SB/data" python3 wl232b_stamp_bf16_n3.py 2>&1); rc=$?
if [ $rc -ne 0 ] && echo "$out" | grep -qF "R1 already stamped"; then
  echo "PASS idempotent-abort"; pass=$((pass+1))
else
  echo "FAIL idempotent rc=$rc $(echo "$out" | tail -2)"; failn=$((failn+1))
fi

echo "=== validate the sandbox build ==="
python3 validate.py "$SB/data" 2>&1 | tail -3
echo "SANDBOX=$SB  PASS=$pass FAIL=$failn"
[ $failn -eq 0 ]
