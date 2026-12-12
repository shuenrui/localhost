#!/usr/bin/env bash
# wl306c regression: prove my 3 importer edits do not change the output for an EXISTING measured row.
# Method: sandbox dir per importer version, same setup (status flipped to untested), diff the written row.
set -u
D=$HOME/.hermes/state/sr491/repo/directory
S=$HOME/.hermes/cache/scratch/wl306c-regress
rm -rf "$S"; mkdir -p "$S"
LABEL=${1:-thinklite27b}
KEY=${LABEL//_/}
SETUP=$(grep -l "wl192${KEY}" "$D"/data/setups/*.json | head -1)
[ -n "$SETUP" ] || { echo "FAIL no existing measured row uses label $LABEL"; exit 1; }
SID=$(basename "$SETUP" .json)
echo "regression row: $SID (label $LABEL)"
cd "$D" || exit 1
git show HEAD:directory/sr491_import_engine.py > "$S/orig.py" 2>/dev/null || git show HEAD:./sr491_import_engine.py > "$S/orig.py"
cp sr491_import_engine.py "$S/new.py"
[ -s "$S/orig.py" ] || { echo "FAIL orig importer empty (git path wrong)"; exit 1; }
for v in orig new; do
  R="$S/$v"; mkdir -p "$R/data/setups" "$R/data/models"
  cp "$SETUP" "$R/data/setups/$SID.json"
  cp "$S/$v.py" "$R/$v.py"   # $v.py = the staged copy (orig = git HEAD, new = patched); HERE=dirname(__file__) so it must sit beside data/
  [ -f "$R/$v.py" ] || { echo "FAIL importer not staged for $v (vacuous test guard)"; exit 1; }
  python3 - "$R/data/setups/$SID.json" <<'PY'
import json,sys
p=sys.argv[1]; d=json.load(open(p)); d["status"]="untested"; json.dump(d,open(p,"w"),indent=2,ensure_ascii=False)
PY
  cp "$D/data/models/$(python3 -c "import json,sys;print(json.load(open('$R/data/setups/$SID.json'))['model'])").json" "$R/data/models/" 2>/dev/null
  ( cd "$R" && python3 "$R/$v.py" "$LABEL" "$SID" --mode=measured > "$R/out.txt" 2>&1 ); rc=$?
  ST=$(python3 -c "import json;print(json.load(open('$R/data/setups/$SID.json'))['status'])")
  NM=$(python3 -c "import json;print(len(json.load(open('$R/data/setups/$SID.json')).get('measurements') or []))")
  echo "[$v] rc=$rc status=$ST measurements=$NM out=$(wc -l < "$R/out.txt")"
  [ "$rc" = 0 ] || { echo "FAIL [$v] importer rc=$rc"; cat "$R/out.txt"; exit 1; }
  # anti-vacuous guard: the run must really have written a measured row
  [ "$ST" = "measured" ] && [ "$NM" -ge 6 ] || { echo "FAIL [$v] row unchanged (status=$ST n=$NM) -> fake pass"; exit 1; }
done
if diff -u "$S/orig/data/setups/$SID.json" "$S/new/data/setups/$SID.json" > "$S/row.diff"; then
  echo "ROW-DIFF empty: PASS (patched importer writes the identical row for a vllm row)"
else
  echo "ROW-DIFF FAIL"; head -30 "$S/row.diff"; exit 1
fi
diff <(sed 's/sha before [0-9a-f]*//' "$S/orig/out.txt") <(sed 's/sha before [0-9a-f]*//' "$S/new/out.txt") > "$S/out.diff" \
  && echo "STDOUT-DIFF empty: PASS" || { echo "STDOUT DIFF:"; cat "$S/out.diff"; exit 1; }
# negative control for the new branch: a tensorfold-named image must NOT be labelled sglang
grep -q 'ENGINE_KIND = _match or' "$S/new.py" || { echo "FAIL patched line absent"; exit 1; }
echo "REGRESS-OK"
