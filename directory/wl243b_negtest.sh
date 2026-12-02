#!/usr/bin/env bash
# wl243b negtest: each NEG case must abort with its named guard text and must NOT leave the new row on disk.
set -uo pipefail
R="$HOME/.hermes/state/sr491/repo"
B=/tmp/wl243bsb
NEW="$B/data/setups/qwen38-27b-nvfp4-bf16head-vllm-spark-2026-12.json"
pass=0; fail=0
fresh () { rm -rf "$B"; mkdir -p "$B"; cp -r "$R/directory/data" "$B/data"; }
chk () { # name expect NEG
  local name="$1" expect="$2" neg="$3" out rc
  fresh
  out=$(cd "$R" && DATA_OVERRIDE="$B/data" NEG="$neg" python3 directory/wl243b_book_vllm_bf16head.py --apply 2>&1); rc=$?
  if [ $rc -eq 0 ]; then echo "FAIL $name: rc=0, guard never fired"; fail=$((fail+1)); return; fi
  if ! grep -qF "$expect" <<<"$out"; then echo "FAIL $name: text != '$expect' (got: $(grep -m1 ABORT <<<"$out"))"; fail=$((fail+1)); return; fi
  if [ -f "$NEW" ]; then echo "FAIL $name: aborted but WROTE the row"; fail=$((fail+1)); return; fi
  echo "PASS $name ($(grep -m1 ABORT <<<"$out" | cut -c1-88))"; pass=$((pass+1))
}
chk repo       "N2 wl192-q3827vllmn2: model_repo"                  repo
chk unhealthy  "N3 wl192-q3827vllmn2 unhealthy"                   unhealthy
chk digest     "N4 the two boots ran different digests"            digest
chk command    "N4 the two boots are not one command"              command
chk spec       "N5 the control command carries a speculative flag" spec
chk badid      "N10 duplicate measurement id"                      badid
chk badkind    "N11 sources[1] kind"                       badkind
# positive apply, then re-apply must abort on N1 (idempotent)
fresh
if (cd "$R" && DATA_OVERRIDE="$B/data" python3 directory/wl243b_book_vllm_bf16head.py --apply >/tmp/wl243b_apply.log 2>&1); then
  [ -f "$NEW" ] && echo "PASS positive-apply (row written, $(python3 -c "import json;d=json.load(open('$NEW'));print(len(d['measurements']),'cells /',len(d['caveats']),'caveats')"))" && pass=$((pass+1))
  out2=$(cd "$R" && DATA_OVERRIDE="$B/data" python3 directory/wl243b_book_vllm_bf16head.py --apply 2>&1); rc2=$?
  if [ $rc2 -ne 0 ] && grep -qF "N1 new row already exists" <<<"$out2"; then echo "PASS idempotent"; pass=$((pass+1)); else echo "FAIL idempotent rc=$rc2"; fail=$((fail+1)); fi
else
  echo "FAIL positive-apply: $(grep -m1 ABORT /tmp/wl243b_apply.log)"; fail=$((fail+1))
fi
# the SGLang control must be APPEND-only (caveat count +1, old caveats verbatim)
python3 - "$B" <<'PY'
import json,sys,os
b=sys.argv[1]; live=os.path.expanduser("~/.hermes/state/sr491/repo/directory/data/setups")
a=json.load(open(os.path.join(b,"data","setups","qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12.json")))
c=json.load(open(os.path.join(live,"qwen38-27b-nvfp4-bf16head-sglang-nodraft-public-2026-12.json")))
ok = len(a["caveats"])==len(c["caveats"])+1 and all(x in a["caveats"] for x in c["caveats"])
print(("PASS" if ok else "FAIL"), "append-only on the control row:", len(c["caveats"]),"->",len(a["caveats"]))
sys.exit(0 if ok else 1)
PY
[ $? -eq 0 ] || fail=$((fail+1)); pass=$((pass+0))
echo "== $pass PASS / $fail FAIL =="
[ $fail -eq 0 ]
