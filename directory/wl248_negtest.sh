#!/usr/bin/env bash
# wl248_negtest.sh — negative + positive control for wl248_book_vllm_qwen35.py.
# Every case gets a PRISTINE copy of data/ (wl240 rule: a shared sandbox contaminates its own later cases).
set -uo pipefail
D=$HOME/.hermes/state/sr491/repo/directory
B=$D/wl248_book_vllm_qwen35.py
SB=/tmp/wl248-sb
PASS=0; FAILN=0
fresh() { rm -rf "$SB"; mkdir -p "$SB"; cp -a "$D/data" "$SB/data"; }
expect_abort() {           # $1 = case name, $2 = env assignment, $3 = text that must appear, $4 = "write" to run the write path
  fresh
  if [ "$1" = "dup" ]; then
    python3 - "$SB/data/setups/qwen35-27b-fp8-vllm-spark-2026-12.json" <<'PY'
import json,sys
r=json.load(open("/home/orangepi/.hermes/state/sr491/repo/directory/data/setups/qwen36-27b-fp8-vllm-spark-2026-12.json"))
r["id"]="qwen35-27b-fp8-vllm-spark-2026-12"
json.dump(r,open(sys.argv[1],"w"),indent=2)
PY
  fi
  if [ "$1" = "dupcav" ]; then
    python3 - "$SB/data/setups/qwen35-27b-fp8-sglang.json" <<'PY'
import json,sys
p=sys.argv[1]; j=json.load(open(p))
j["caveats"].append("VLLM CONTROL NOW EXISTS (5th cross-engine no-draft pair): row qwen35-27b-fp8-vllm-spark-2026-12 books vLLM v0.32.0 on these same weights with no draft (2 boots, POINT 7.82 / 7.75 / 7.85 / 7.82 tok/s, worst boot spread 1.43 pct, digest befccf0e7e4089aa...). Against that row this SGLang control is +0.38 / +0.39 / +0.76 / +1.15 pct (positive = SGLang faster). The pair also settles the window question: the SGLang boot served --context-length 131072 and the vLLM boot --max-model-len 16384, yet decode agrees within ~1 pct, so the context setting is not what moves these numbers.")
json.dump(j,open(p,"w"),indent=2,ensure_ascii=False); open(p,"a").write("\n")
PY
  fi
  DRYARG="--dry"; [ "${4:-}" = "write" ] && DRYARG=""
  OUT=$(DATA_OVERRIDE="$SB/data" env $2 python3 "$B" $DRYARG 2>&1)
  RC=$?
  if [ $RC -ne 0 ] && echo "$OUT" | grep -qF -- "$3"; then
    echo "  OK   $1 aborted with the named guard ($3)"; PASS=$((PASS+1))
  else
    echo "  FAIL $1 rc=$RC out=$(echo "$OUT" | tail -2 | tr '\n' ' ')"; FAILN=$((FAILN+1))
  fi
}
expect_abort "repo"        "NEG=repo"       "M2"
expect_abort "health"      "NEG=health"     "M2"
expect_abort "digest"      "NEG=digest"     "M3"
expect_abort "draft"       "NEG=draft"      "M5"
expect_abort "kind"        "BADKIND=1"      "M6"
expect_abort "spread"      "NEG=spread"     "M7"
expect_abort "dup"         ""               "M1"
expect_abort "badappend"   "NEG=badappend"  "M10" write
# M10 idempotence: apply once in a sandbox, delete only the NEW row, re-apply must refuse on the caveat
fresh
if DATA_OVERRIDE="$SB/data" python3 $B >/dev/null 2>&1; then
  rm -f "$SB/data/setups/qwen35-27b-fp8-vllm-spark-2026-12.json"
  OUT=$(DATA_OVERRIDE="$SB/data" python3 $B 2>&1); RC=$?
  if [ $RC -ne 0 ] && echo "$OUT" | grep -qF "M10"; then
    echo "  OK   dupcav: re-apply refused on the existing pointer caveat"; PASS=$((PASS+1))
  else
    echo "  FAIL dupcav rc=$RC out=$(echo "$OUT" | tail -2 | tr '\n' ' ')"; FAILN=$((FAILN+1))
  fi
else
  echo "  FAIL dupcav setup run"; FAILN=$((FAILN+1))
fi
# positive: pristine sandbox must WRITE both files and be idempotent-aborting on a second run
fresh
if DATA_OVERRIDE="$SB/data" python3 $B >"$SB/pos.log" 2>&1; then
  R1=$(grep -c '"id": "qwen35-27b-fp8-vllm-spark-2026-12"' "$SB/data/setups/qwen35-27b-fp8-vllm-spark-2026-12.json")
  C1=$(python3 -c "import json;print(len(json.load(open('$SB/data/setups/qwen35-27b-fp8-sglang.json'))['caveats']))")
  DATA_OVERRIDE="$SB/data" python3 $B >/dev/null 2>&1; RC2=$?
  if [ "$R1" = "1" ] && [ "$C1" = "8" ] && [ $RC2 -ne 0 ]; then
    echo "  OK   positive apply wrote the row + 1 caveat (8 total) and re-run aborts M1"; PASS=$((PASS+1))
  else
    echo "  FAIL positive R1=$R1 C1=$C1 rc2=$RC2"; FAILN=$((FAILN+1))
  fi
else
  echo "  FAIL positive run rc!=0"; tail -5 "$SB/pos.log"; FAILN=$((FAILN+1))
fi
# live files must be untouched by the whole test pass
sha256sum "$D/data/setups/qwen35-27b-fp8-sglang.json" "$D/data/setups/qwen36-27b-fp8-vllm-spark-2026-12.json"
echo "PASS=$PASS FAIL=$FAILN"
rm -rf "$SB"
[ $FAILN -eq 0 ]
