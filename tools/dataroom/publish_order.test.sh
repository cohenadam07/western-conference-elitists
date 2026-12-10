#!/bin/bash
# tools/dataroom/publish_order.test.sh — the Data Room publish order (pipeline/dataroom/push.sh), end to end, against a
# local bare origin and a stand-in for GitHub's releases and deployments (tools/dataroom/fake_gh.py). Nothing here
# reaches GitHub.     npm run check:dataroom-publish
#
# What must hold (Dec 4 2026, Adam): a refresh whose push fails leaves main, the site and the live Data Room exactly
# as they were; new files only ever go up under new names; the site's files and the index naming the new files land
# in one commit; a concurrent change to the index is rebuilt, not failed; old versions go only once nothing can
# still read them; and the nightly check sees any live file that is not the one main names.
set -uo pipefail
SRC=$(cd "$(dirname "$0")/../.." && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/dr-publish-test.XXXXXX"); trap 'rm -rf "$T"' EXIT
export FAKE_GH_HOME=$T/gh FAKE_GH_ORIGIN=$T/origin.git
mkdir -p "$T/gh" "$T/bin"
printf '#!/bin/bash\nexec python3 %q "$@"\n' "$SRC/tools/dataroom/fake_gh.py" > "$T/bin/gh"; chmod +x "$T/bin/gh"
export PATH="$T/bin:$PATH" GITHUB_REPOSITORY=test/wce DATAROOM_RELEASES="dataroom dataroom-2" DATAROOM_KEEP_HOURS=24 DATAROOM_MIN_AGE_MIN=30
unset GITHUB_ACTIONS GITHUB_REF DATAROOM_TEST_PUSH_FAIL DATAROOM_STAGED PARQUET_RELEASES DATAROOM_RELEASE_ROOM FAKE_GH_FAIL_UPLOAD
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=t@t
PASS=0; FAILS=0
ok() { echo "  ok    $*"; PASS=$((PASS + 1)); }
no() { echo "  FAIL  $*"; FAILS=$((FAILS + 1)); }
is() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1 (got '$2', want '$3')"; fi; }

# idx <file> get <key> <season> <field> | set <key> <season> <json> | del <key> <season>: one entry of an index
# (parquet.json.gz: tables.<key>.seasons; catalog.json.gz: sports.<sport>.<table>.seasons)
cat > "$T/idx.py" <<'PY'
import gzip, io, json, sys
f, op, key, season = sys.argv[1:5]
d = json.load(gzip.open(f))
def node(create=False):
    if 'tables' in d or f.endswith('parquet.json.gz'):
        t = d.setdefault('tables', {}).setdefault(key, {'seasons': {}}) if create else (d.get('tables') or {}).get(key, {})
    else:
        sp, tb = key.split('.')
        t = d['sports'].setdefault(sp, {}).setdefault(tb, {'hosting': 'public' if op == 'setsite' else 'release', 'seasons': {}}) if create else d['sports'].get(sp, {}).get(tb, {})
    return t.setdefault('seasons', {}) if create else t.get('seasons', {})
if op == 'get':
    print((node().get(season) or {}).get(sys.argv[5], ''))
    sys.exit(0)
if op in ('set', 'setsite'):
    node(True)[season] = json.loads(sys.argv[5])
elif op == 'del':
    node(True).pop(season, None)
b = io.BytesIO()
with gzip.GzipFile(filename='', mode='wb', fileobj=b, mtime=0, compresslevel=9) as g:
    g.write(json.dumps(d, separators=(',', ':')).encode())
open(f, 'wb').write(b.getvalue())
PY
idx() { python3 "$T/idx.py" "$@"; }
sha() { shasum -a 256 "$1" | cut -d' ' -f1; }
# digest <release> <name>: the stand-in's sha256 digest of one release file ('' if none); count <release> <name-regex>
digest() { gh api "repos/test/wce/releases/tags/$1" -q .id >/dev/null 2>&1 || return 0; gh api "repos/test/wce/releases/$(gh api "repos/test/wce/releases/tags/$1" -q .id)/assets" -q ".[] | select(.name == \"$2\") | .digest"; }
count() { gh api "repos/test/wce/releases/$(gh api "repos/test/wce/releases/tags/$1" -q .id)/assets" -q ".[] | select(.name | test(\"$2\")) | .name" | grep -c .; }
main_sha() { git -C "$T/origin.git" rev-parse main; }
deploy() {   # deploy <sha>: Production now serves that commit
  python3 - "$FAKE_GH_HOME/state.json" "$1" <<'PY'
import json, sys, datetime as dt
p, sha = sys.argv[1:]; s = json.load(open(p))
s['deployments'].append({'id': len(s['deployments']) + 1, 'sha': sha, 'state': 'success', 'created_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
json.dump(s, open(p, 'w'))
PY
}

# ---- the origin: main with a site file, the two indexes, and one legacy (pre-Dec 4) file of each kind -------------
git init -q --bare -b main "$T/origin.git"
git clone -q "$T/origin.git" "$T/seed" 2>/dev/null
cd "$T/seed"
mkdir -p pipeline/dataroom public/dataroom public/cbb .github/scripts
cp "$SRC"/pipeline/dataroom/{push.sh,merge3.py,live.py,publish.sh,report.sh,catalog.py,common.py} pipeline/dataroom/
printf '#!/bin/bash\nexit 0\n' > pipeline/dataroom/parquet_publish.sh      # the Parquet half is the cloud test's
printf '#!/bin/bash\nexit 0\n' > .github/scripts/control-room.sh
cp "$SRC/public/dataroom/dictionary.json.gz" public/dataroom/
echo '{"v":1}' > public/cbb/site.json
printf 'legacy parquet 2026-27' > "$T/legacy.parquet"; printf 'legacy json 2025' > "$T/legacy.json.gz"
python3 - "$(sha "$T/legacy.parquet")" "$(sha "$T/legacy.json.gz")" <<'PY'
import gzip, io, json, sys
pq, js = sys.argv[1:]
def w(p, d):
    b = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=b, mtime=0, compresslevel=9) as g:
        g.write(json.dumps(d, separators=(',', ':')).encode())
    open(p, 'wb').write(b.getvalue())
w('public/dataroom/parquet.json.gz', {'schema': 1, 'note': 'test', 'tables': {'cbb.games': {'seasons': {'2026-27': {'rows': 1, 'bytes': 22, 'file_sha256': pq}}}}})
w('public/dataroom/catalog.json.gz', {'schema': 1, 'assets': 'x', 'sports': {'nfl': {'plays': {'hosting': 'release', 'seasons': {'2025': {'rows': 1, 'bytes': 16, 'sha256': js}}}}}})
PY
git add -A && git commit -qm seed && git push -q origin HEAD:main
gh release create dataroom -R test/wce >/dev/null
cp "$T/legacy.parquet" "$T/cbb-games-2026-27.parquet"; gh release upload dataroom "$T/cbb-games-2026-27.parquet" -R test/wce
cp "$T/legacy.json.gz" "$T/nfl-plays-2025.json.gz"; gh release upload dataroom "$T/nfl-plays-2025.json.gz" -R test/wce
M0=$(main_sha); deploy "$M0"
LEGACY_DIGEST=$(digest dataroom cbb-games-2026-27.parquet)
git clone -q "$T/origin.git" "$T/run"; git clone -q "$T/origin.git" "$T/bot"

# publish <season> <parquet bytes> <site text>: college basketball's publish() in small (pipeline/college/cloud_run.sh):
# commit the site's files on the latest main, upload the new Parquet under its own name, name it in the manifest,
# one commit, push. $BETWEEN, if set, runs between the upload and the push (another refresh landing meanwhile).
publish() {
  ( cd "$T/run" && . pipeline/dataroom/push.sh
    echo "$3" > public/cbb/site.json
    dr_begin "CBB: refresh" public/cbb || exit 1
    printf '%s' "$2" > "$T/new.parquet"
    local s rel name; s=$(dr_sha "$T/new.parquet"); rel=$(dr_pick_release 1); name=$(dr_versioned cbb games "$1" "$s" parquet)
    dr_put "$T/new.parquet" "$rel" "$name" || exit 1
    dr_stage parquet cbb games "$1" "$s" "$name" "$rel"
    idx public/dataroom/parquet.json.gz set cbb.games "$1" "{\"rows\":2,\"bytes\":${#2},\"file_sha256\":\"$s\",\"asset\":\"$name\"}"
    [ -n "${BETWEEN:-}" ] && eval "$BETWEEN"
    dr_finish public/dataroom/parquet.json.gz )
}
# bot <file> <op...>: another refresh changes one index (or a site file) and pushes first
bot() { ( cd "$T/bot" && git pull -q --rebase origin main && "$@" && git add -A && git commit -qm "other bot" && git push -q origin HEAD:main ); }
bot_site() { echo "$1" > public/cbb/site.json; }
v() { printf 'cbb-games-2026-27.%s.parquet' "$(printf '%s' "$1" | shasum -a 256 | cut -c1-12)"; }

echo "1. a forced push failure (DATAROOM_TEST_PUSH_FAIL=all) leaves main and the live Data Room as they were"
out=$(DATAROOM_TEST_PUSH_FAIL=all publish 2026-27 'parquet v2' '{"v":2}' 2>&1); rc=$?
is "the run reports it was not pushed" "$rc" 1
is "main has not moved" "$(main_sha)" "$M0"
is "the checkout is back on main" "$(git -C "$T/run" rev-parse HEAD)" "$M0"
is "the live file main names has the same bytes" "$(digest dataroom cbb-games-2026-27.parquet)" "$LEGACY_DIGEST"
git -C "$T/origin.git" show main:public/dataroom/parquet.json.gz > "$T/m.gz"
is "main's manifest still names the legacy file" "$(idx "$T/m.gz" get cbb.games 2026-27 asset)" ""
is "the new version is up, under its own name" "$(digest dataroom "$(v 'parquet v2')")" "sha256:$(printf 'parquet v2' | shasum -a 256 | cut -d' ' -f1)"
(cd "$T/run" && python3 pipeline/dataroom/live.py check >/dev/null 2>&1); is "the nightly check: every live file matches main" "$?" 0
grep -q 'not pushed (' <<< "$out" && ok "the log says what was not pushed" || no "the log says what was not pushed: $out"

echo "2. a push GitHub refuses (a pre-receive hook), five times: the same"
printf '#!/bin/sh\necho "refused by test" >&2\nexit 1\n' > "$T/origin.git/hooks/pre-receive"; chmod +x "$T/origin.git/hooks/pre-receive"
out=$(publish 2026-27 'parquet v2' '{"v":2}' 2>&1); rc=$?
rm "$T/origin.git/hooks/pre-receive"
is "not pushed" "$rc" 1
is "main has not moved" "$(main_sha)" "$M0"
is "the live file is untouched" "$(digest dataroom cbb-games-2026-27.parquet)" "$LEGACY_DIGEST"
is "the retry reused the file already up (one copy)" "$(count dataroom "$(v 'parquet v2')")" 1

echo "3. the next run pushes: one commit, the site's files and the manifest naming the new file"
out=$(publish 2026-27 'parquet v2' '{"v":2}' 2>&1); rc=$?
is "pushed" "$rc" 0
M1=$(main_sha)
is "one commit on top of main" "$(git -C "$T/origin.git" rev-list --count "$M0..$M1")" 1
is "it carries the site file and the manifest" "$(git -C "$T/origin.git" show --name-only --format= "$M1" | sort | tr '\n' ' ')" "public/cbb/site.json public/dataroom/parquet.json.gz "
git -C "$T/origin.git" show "$M1:public/dataroom/parquet.json.gz" > "$T/m.gz"
is "main's manifest names the new file" "$(idx "$T/m.gz" get cbb.games 2026-27 asset)" "$(v 'parquet v2')"
is "the legacy file stays: the live deployment still names it" "$(digest dataroom cbb-games-2026-27.parquet)" "$LEGACY_DIGEST"
(cd "$T/run" && git pull -q origin main && python3 pipeline/dataroom/live.py check >/dev/null 2>&1); is "the nightly check passes" "$?" 0

echo "4. clean-up: an old version goes once neither main, the live deployment nor the last day's index names it"
deploy "$M1"
out=$(DATAROOM_KEEP_HOURS=0 DATAROOM_MIN_AGE_MIN=0 publish 2026-27 'parquet v3' '{"v":3}' 2>&1); rc=$?
is "pushed" "$rc" 0
is "the legacy file is deleted (nothing names it now)" "$(digest dataroom cbb-games-2026-27.parquet)" ""
is "v2 is kept: the live deployment names it" "$(count dataroom "$(v 'parquet v2')")" 1
is "v3 is up" "$(count dataroom "$(v 'parquet v3')")" 1
is "nfl's file is not touched (not this run's table)" "$(count dataroom 'nfl-plays-2025')" 1
deploy "$(main_sha)"
out=$(DATAROOM_KEEP_HOURS=0 DATAROOM_MIN_AGE_MIN=0 publish 2026-27 'parquet v4' '{"v":4}' 2>&1)
is "v2 goes once the deployment moves on" "$(count dataroom "$(v 'parquet v2')")" 0
is "v3 stays (the live deployment)" "$(count dataroom "$(v 'parquet v3')")" 1
out=$(DATAROOM_MIN_AGE_MIN=0 publish 2026-27 'parquet v5' '{"v":5}' 2>&1)
is "within the 24 hours, nothing named by a recent index goes" "$(count dataroom "$(v 'parquet v4')")" 1

echo "5. another refresh changes the manifest meanwhile: rebuilt from both, pushed"
BETWEEN='bot idx public/dataroom/parquet.json.gz set nba.player_games 2026-27 "{\"rows\":9,\"bytes\":9,\"file_sha256\":\"ab\"}"'
out=$(publish 2026-27 'parquet v6' '{"v":6}' 2>&1); rc=$?; unset BETWEEN
is "pushed" "$rc" 0
git -C "$T/origin.git" show "main:public/dataroom/parquet.json.gz" > "$T/m.gz"
is "main keeps the other refresh's row" "$(idx "$T/m.gz" get nba.player_games 2026-27 rows)" 9
is "and this run's" "$(idx "$T/m.gz" get cbb.games 2026-27 asset)" "$(v 'parquet v6')"
grep -q 'rebuilt public/dataroom/parquet.json.gz' <<< "$out" && ok "the log says the manifest was rebuilt" || no "rebuilt message: $out"

echo "6. both changed the same season: nothing is guessed, not pushed, main as the other left it"
BETWEEN='bot idx public/dataroom/parquet.json.gz set cbb.games 2026-27 "{\"rows\":7,\"bytes\":7,\"file_sha256\":\"cd\"}"'
out=$(publish 2026-27 'parquet v7' '{"v":7}' 2>&1); rc=$?; unset BETWEEN
M6=$(main_sha)
is "not pushed" "$rc" 1
git -C "$T/origin.git" show "main:public/dataroom/parquet.json.gz" > "$T/m.gz"
is "main has the other refresh's entry" "$(idx "$T/m.gz" get cbb.games 2026-27 rows)" 7
is "the checkout is back on main" "$(git -C "$T/run" rev-parse HEAD)" "$M6"

echo "7. the site's own files conflict with main: stopped before anything is uploaded"
bot idx public/dataroom/parquet.json.gz del nba.player_games 2026-27        # (the made-up rows of 5 and 6 go)
bot idx public/dataroom/parquet.json.gz set cbb.games 2026-27 "{\"rows\":2,\"bytes\":10,\"file_sha256\":\"$(printf 'parquet v6' | shasum -a 256 | cut -d' ' -f1)\",\"asset\":\"$(v 'parquet v6')\"}"
( cd "$T/run" && git fetch -q origin main && git reset -q --hard FETCH_HEAD~3 )      # a run that checked out main a while ago
bot bot_site '{"v":"bot"}'
n=$(gh api repos/test/wce/releases/1/assets -q 'length')
out=$(publish 2026-27 'parquet v8' '{"v":8}' 2>&1); rc=$?
is "stopped" "$rc" 1
is "no file was uploaded" "$(gh api repos/test/wce/releases/1/assets -q 'length')" "$n"
is "main keeps the other refresh's site file" "$(git -C "$T/origin.git" show main:public/cbb/site.json)" '{"v":"bot"}'

echo "8. a run of a branch (a test of its code in the cloud) never pushes to main"
M8=$(main_sha)
( cd "$T/run" && git reset -q --hard "$M8" )
out=$(GITHUB_ACTIONS=true GITHUB_REF=refs/heads/try-me publish 2026-27 'parquet v9' '{"v":9}' 2>&1); rc=$?
is "not pushed" "$rc" 1
is "main has not moved" "$(main_sha)" "$M8"
grep -q "push refused: this run's code is from try-me" <<< "$out" && ok "the log says why" || no "branch message: $out"

echo "9. an upload that broke off"
( cd "$T/run" && git reset -q --hard "$M8" )
out=$(FAKE_GH_FAIL_UPLOAD=999999 bash -c 'cd '"$T/run"' && . pipeline/dataroom/push.sh && printf "pq v10" > '"$T"'/p && dr_put '"$T"'/p dataroom x-y-2026.000000000000.parquet' 2>&1); rc=$?
is "the bytes landed though the upload said not: the same file, it stands" "$rc" 0
# an upload GitHub never finished: it keeps the name in state "starter", unreadable and named by nothing. Cleared.
printf 'half' > "$T/x-z-2026.111111111111.parquet"; gh release upload dataroom "$T/x-z-2026.111111111111.parquet" -R test/wce
python3 -c "import json,sys;p=sys.argv[1];s=json.load(open(p));[a.update(state='starter',digest=None) for r in s['releases'].values() for a in r['assets'] if a['name']=='x-z-2026.111111111111.parquet'];json.dump(s,open(p,'w'))" "$FAKE_GH_HOME/state.json"
out=$(bash -c 'cd '"$T/run"' && . pipeline/dataroom/push.sh && printf "the whole file" > '"$T"'/p && dr_put '"$T"'/p dataroom x-z-2026.111111111111.parquet' 2>&1); rc=$?
is "an upload that never finished is cleared and the file goes up" "$rc:$(digest dataroom x-z-2026.111111111111.parquet)" "0:sha256:$(printf 'the whole file' | shasum -a 256 | cut -d' ' -f1)"

echo "9b. never overwrite: a release file with other bytes under the name is never replaced, and the run fails unpushed"
printf 'what readers have' > "$T/x-w-2026.222222222222.parquet"; gh release upload dataroom "$T/x-w-2026.222222222222.parquet" -R test/wce
W0=$(digest dataroom x-w-2026.222222222222.parquet)
out=$(bash -c 'cd '"$T/run"' && . pipeline/dataroom/push.sh && printf "other bytes" > '"$T"'/p && dr_put '"$T"'/p dataroom x-w-2026.222222222222.parquet' 2>&1); rc=$?
is "the upload is refused" "$rc" 2
is "the release file is untouched" "$(digest dataroom x-w-2026.222222222222.parquet)" "$W0"
grep -q "a release file is never replaced" <<< "$out" && ok "the log says why" || no "refusal message: $out"
M9=$(main_sha)
out=$( ( cd "$T/run" && git reset -q --hard "$M9" && . pipeline/dataroom/push.sh
  echo '{"v":"9b"}' > public/cbb/site.json
  dr_begin "CBB: refresh" public/cbb || exit 1
  printf 'other bytes' > "$T/p"; dr_put "$T/p" dataroom x-w-2026.222222222222.parquet
  dr_finish public/dataroom/parquet.json.gz; echo "dr_finish returned" ) 2>&1 ); rc=$?
is "the run fails" "$rc" 1
grep -q "dr_finish returned" <<< "$out" && no "the run went on after dr_finish" || ok "the run stops at dr_finish"
is "nothing is pushed" "$(main_sha)" "$M9"
is "the release file is still untouched" "$(digest dataroom x-w-2026.222222222222.parquet)" "$W0"

echo "9c. stale code: a run whose publishing code main has changed since it started stops before uploading"
( cd "$T/run" && git reset -q --hard "$(main_sha)" )
n=$(gh api repos/test/wce/releases/1/assets -q 'length')
bot sh -c 'echo "# a change to the publishing code" >> pipeline/dataroom/push.sh'
out=$( ( cd "$T/run" && export DR_START_MAIN=$(git rev-parse HEAD) && git pull -q origin main && . pipeline/dataroom/push.sh
  echo '{"v":"9c"}' > public/cbb/site.json
  dr_begin "CBB: refresh" public/cbb || exit 1
  echo "dr_begin let it through"; printf 'stale' > "$T/p"; dr_put "$T/p" dataroom x-v-2026.333333333333.parquet
  dr_finish public/dataroom/parquet.json.gz ) 2>&1 ); rc=$?
is "the run fails" "$rc" 1
grep -q "dr_begin let it through" <<< "$out" && no "dr_begin did not stop it" || ok "it stops in dr_begin"
grep -q "the publishing code on main changed after this run started" <<< "$out" && grep -q "pipeline/dataroom/push.sh" <<< "$out" && ok "the log names the changed file" || no "stale message: $out"
is "nothing was uploaded" "$(gh api repos/test/wce/releases/1/assets -q 'length')" "$n"
M9C=$(main_sha)
out=$( ( cd "$T/run" && git reset -q --hard "$M9C" && unset DR_START_MAIN && . pipeline/dataroom/push.sh
  echo '{"v":"9c2"}' > public/cbb/site.json
  dr_begin "CBB: refresh" public/cbb && dr_finish public/dataroom/parquet.json.gz ) 2>&1 ); rc=$?
is "a run started on the new code publishes" "$rc:$(git -C "$T/origin.git" show main:public/cbb/site.json)" '0:{"v":"9c2"}'

echo "10. the JSON half (publish.sh): a hosted season goes up under a new name and the catalog names it"
( cd "$T/run" && git reset -q --hard "$(main_sha)" && . pipeline/dataroom/push.sh
  dr_begin "NFL: refresh" public/cbb >/dev/null
  mkdir -p out/dataroom/nfl/plays
  python3 -c "import gzip,json;open('out/dataroom/nfl/plays/2026.json.gz','wb').write(gzip.compress(json.dumps({'season':'2026','columns':['a'],'rows':[[1],[2]],'through':'2026-11-30'}).encode(),mtime=0))"
  bash pipeline/dataroom/publish.sh nfl 2026 >"$T/pub.out" 2>&1
  bot idx public/dataroom/catalog.json.gz setsite ufc.fights 2026 '{"rows":5}'      # UFC's refresh lands meanwhile
  dr_finish public/dataroom >>"$T/pub.out" 2>&1 ) ; rc=$?
is "pushed" "$rc" 0
git -C "$T/origin.git" show main:public/dataroom/catalog.json.gz > "$T/c.gz"
J=$(idx "$T/c.gz" get nfl.plays 2026 asset)
case "$J" in nfl-plays-2026.[0-9a-f]*.json.gz) ok "the catalog names nfl.plays 2026's new file ($J)";; *) no "catalog asset: '$J' $(cat "$T/pub.out")";; esac
is "the file is up with the bytes the catalog names" "$(digest dataroom "$J")" "sha256:$(idx "$T/c.gz" get nfl.plays 2026 sha256)"
is "2025 still names its legacy file" "$(idx "$T/c.gz" get nfl.plays 2025 asset)" ""
is "the catalog conflict was rebuilt: UFC's row is kept too" "$(idx "$T/c.gz" get ufc.fights 2026 rows)" 5
out=$(cd "$T/run" && bash pipeline/dataroom/publish.sh nfl 2026 2>&1)
grep -q 'no hosted nfl file changed' <<< "$out" && ok "a second run with the same bytes uploads nothing" || no "second run: $out"

echo "11. the nightly check catches a live file that is not the one main names"
( cd "$T/run" && git pull -q origin main )
printf 'tampered' > "$T/tamper"; cp "$T/tamper" "$T/run/$J"; gh release upload dataroom "$T/run/$J" -R test/wce --clobber; rm "$T/run/$J"
out=$(cd "$T/run" && python3 pipeline/dataroom/live.py check 2>&1); rc=$?
is "it fails" "$rc" 1
grep -q "nfl.plays 2026 (JSON): dataroom/$J is not the file main names" <<< "$out" && ok "and names the file" || no "check output: $out"
id=$(gh api repos/test/wce/releases/1/assets -q ".[] | select(.name == \"$J\") | .id"); gh api -X DELETE "repos/test/wce/releases/assets/$id"
out=$(cd "$T/run" && python3 pipeline/dataroom/live.py check 2>&1)
grep -q "is not in the release" <<< "$out" && ok "a missing file too" || no "missing: $out"

echo
echo "publish order: $PASS passed, $FAILS failed"
[ "$FAILS" = 0 ]
