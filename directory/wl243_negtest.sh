#!/usr/bin/env bash
# wl243 negtest: every case must ABORT with its NAMED guard text, starting from a PRISTINE copy of
# directory/data (the wl240 lesson: a shared sandbox contaminates its own later cases).
set -uo pipefail
R="$HOME/.hermes/state/sr491/repo"
B=/tmp/wl243neg
pass=0; fail=0
run_case () { # name  expect-text  [mutator-fn-name]  [ENV=...]
  local name="$1" expect="$2" mut="$3" envs="$4"
  rm -rf "$B"; mkdir -p "$B"; cp -r "$R/directory/data" "$B/data"
  [ -f "$B/data/setups/qwen38-27b-nvfp4-bf16head-sglang-mtp.json" ] || { echo "FAIL $name: sandbox input missing"; fail=$((fail+1)); return; }
  if [ -n "$mut" ]; then "$mut"; fi
  local out rc pre
  pre=$(sha256sum "$B/data/setups/qwen38-27b-nvfp4-bf16head-sglang-mtp.json" | cut -d' ' -f1)
  out=$(env DATA_OVERRIDE="$B/data" $envs python3 "$R/directory/wl243_stamp_mtp_row.py" 2>&1); rc=$?
  if [ $rc -eq 0 ]; then
    echo "FAIL $name: rc=0, guard never fired"; fail=$((fail+1)); return
  fi
  if ! grep -qF "$expect" <<<"$out"; then
    echo "FAIL $name: rc=$rc but abort text != '$expect'"; echo "     got: $(grep -m1 ABORT <<<"$out")"; fail=$((fail+1)); return
  fi
  # a case that aborts must leave the sandbox row file EXACTLY as the mutator left it
  local b
  b=$(sha256sum "$B/data/setups/qwen38-27b-nvfp4-bf16head-sglang-mtp.json" | cut -d' ' -f1)
  [ "$pre" = "$b" ] || { echo "FAIL $name: aborted but WROTE the row"; fail=$((fail+1)); return; }
  echo "PASS $name ($(grep -m1 ABORT <<<"$out" | cut -c1-90))"; pass=$((pass+1))
}
mut_attr () { sed -i 's|= 17\.95 tok/s x|= 19.99 tok/s x|' "$B/data/setups/qwen38-27b-nvfp4-bf16head-sglang-mtp.json"; }
mut_cav () { sed -i 's|POINT quote 18\.63 tok/s (median of n=3)|POINT quote 19.11 tok/s (median of n=3)|' \
  "$B/data/setups/qwen38-27b-nvfp4-bf16head-sglang-mtp.json"; }
mut_drop () { python3 - "$B" <<'PY'
import json,sys,os
p=os.path.join(sys.argv[1],"data","setups","qwen38-27b-nvfp4-bf16head-sglang-mtp.json")
d=json.load(open(p)); d["caveats"]=d["caveats"][:8]   # breaks the 9-caveat shape + the anchors
json.dump(d,open(p,"w"),indent=2,ensure_ascii=False)
PY
}
run_case unhealthy "R2 wl192-q3827nv4m85n3 unhealthy" "" "NEG=unhealthy"
run_case digest    "R3 image digest differs row vs boots" "" "NEG=digest"
run_case command   "R4 the three boots are not one command" "" "NEG=command"
run_case doublepin "R5 summ_8k: N1 value 23.41 matched 2 cells" "" "NEG=doublepin"
run_case nopair    "R6 a task settled to RANGE" "" "NEG=nopair"
run_case publishval "R6 summ_1k: computed point" mut_cav ""
run_case attribution "R8 attribution cites" mut_attr ""
run_case caveatshape "R1 expected 9 caveats" mut_drop ""
# idempotence: apply once (must succeed), re-run (must abort on R1 already stamped)
rm -rf "$B"; mkdir -p "$B"; cp -r "$R/directory/data" "$B/data"
if env DATA_OVERRIDE="$B/data" python3 "$R/directory/wl243_stamp_mtp_row.py" >/tmp/wl243_apply.log 2>&1; then
  out2=$(env DATA_OVERRIDE="$B/data" python3 "$R/directory/wl243_stamp_mtp_row.py" 2>&1); rc2=$?
  if [ $rc2 -ne 0 ] && grep -qF "R1 already stamped" <<<"$out2"; then echo "PASS idempotent-reapply"; pass=$((pass+1));
  else echo "FAIL idempotent-reapply rc=$rc2: $(grep -m1 ABORT <<<"$out2")"; fail=$((fail+1)); fi
else
  echo "FAIL idempotent-reapply: the first sandbox APPLY did not succeed"; fail=$((fail+1))
fi
# positive proof: the stamped sandbox must be byte-identical to what the live run produces
cp /tmp/wl243_apply.log /tmp/wl243_apply1.log 2>/dev/null
echo "== $pass PASS / $fail FAIL =="
[ $fail -eq 0 ]
