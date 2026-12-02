#!/usr/bin/env bash
# wl258 selftest: prove each A-guard actually aborts (assert the ABORT TEXT, wl229).
set -uo pipefail
LAB=~/.hermes/state/sr491/repo/directory
SRC=$LAB/wl258_book_ternary25.py
NEGS=$LAB/_wl258_neg.py
SHA=929560ec9d37cf3cadd4b00cc87b51c570082a628dd830b4692dc0b2ed18dbbe
[ -f "$SRC" ] || { echo "FAIL no source"; exit 1; }
[ -f ~/.hermes/state/sr491/wl189/wl189-ternary25ptq1.json ] || { echo "FAIL no result input"; exit 1; }
pass=0; fail=0
run_neg () {  # $1=sed expr  $2=expected abort substring  $3=label
  cp "$SRC" "$NEGS"
  sed -i "$1" "$NEGS"
  OUT=$(python3 "$NEGS" "$SHA" 2>&1); RC=$?
  if [ "$RC" -eq 1 ] && echo "$OUT" | grep -qF "$2"; then
    echo "PASS neg-$3 (rc=1, '$2')"; pass=$((pass+1))
  else
    echo "FAIL neg-$3 rc=$RC expected '$2' got: $(echo "$OUT" | tail -2 | tr '\n' ' ')"; fail=$((fail+1))
  fi
}
run_neg 's|^RESULT = .*|RESULT = "/tmp/nope.json"|'        "result file missing"          a1-missing-result
run_neg 's|^FILE_SHA16 = .*|FILE_SHA16 = "deadbeef12345678"|' "does not carry the proved file SHA16" a2-bad-sha
run_neg 's|^FILE_BYTES = .*|FILE_BYTES = 6_000_000_000|'   "byte-size proofs disagree"    a2-bad-bytes
run_neg 's|if hi > 90:|if hi > 30:|'                       "empty-content/thinking-cutoff" a3-artifact-bar
run_neg 's|> 6.9:|> 0.5:|'                                 "within-boot spread"            a3-spread-bar
run_neg 's|^CHECKPOINT = .*|CHECKPOINT = "someone-else/Nope"|' "result source"            a4-card-mismatch
run_neg 's|^SETUP_ID = .*|SETUP_ID = "bonsai-2-27b-ternary-prism-llamacpp"|' "already exists - this builder only CREATES" a5-overwrite
# a5 model-loop: needs a MODEL_ID whose model PAGE does not exist but whose SETUP does.
# Built by construction with an underscore-prefixed probe setup (invisible to validate.py's
# load_dir, which skips names starting with "_"), then deleted.
PROBE=$LAB/data/setups/_wl258_probe.json
printf '{"id": "_wl258_probe", "model": "zz-wl258-probe"}\n' > "$PROBE"
[ -f "$PROBE" ] || { echo "FAIL probe fixture not written"; fail=$((fail+1)); }
run_neg 's|^MODEL_ID = .*|MODEL_ID = "zz-wl258-probe"|'      "already references model"     a5-model-taken
rm -f "$PROBE"
run_neg 's|len(targ) != 2|len(targ) != 99|'                "expected exactly 2 withdrawn" a7-drift
run_neg 's|"memory_gb": 12,|"memory_gb": 1,|'              "below file x1.1"              a9-shape
run_neg 's|^FORK_SHA = .*|FORK_SHA = "c96baf4"|'           "full 40-char commit sha"      a9-short-sha
run_neg 's|"provenance_tier": "box",|"provenance_tier": "box", "builder": "x.py",|' "builder must be a publisher id" a9-builder-key
run_neg 's|"requires_fork": True,|"requires_fork": True, "bogus_pin": 1,|' "not in ALLOWED_ENGINE_KEYS" a9-engine-key
rm -f "$NEGS"
echo "positive control:"
OUT=$(python3 "$SRC" "$SHA" 2>&1); RC=$?
if [ "$RC" -eq 0 ] && echo "$OUT" | grep -q "A9 PASS"; then echo "PASS pos (rc=0)"; pass=$((pass+1)); else echo "FAIL pos rc=$RC: $(echo "$OUT"|tail -3)"; fail=$((fail+1)); fi
[ -f "$NEGS" ] && { echo "FAIL neg file left behind"; fail=$((fail+1)); }
echo "SELFTEST $pass pass / $fail fail"
git -C ~/.hermes/state/sr491/repo status --short | head
[ "$fail" -eq 0 ] || exit 1
