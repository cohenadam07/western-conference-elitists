#!/bin/bash
# tools/dataroom/publish_e2e.test.sh — every product's real publish step, end to end, Parquet rebuild included, against a
# stand-in for GitHub's releases that holds only versioned names. Nothing here reaches GitHub or the Control Room.
#     bash tools/dataroom/publish_e2e.test.sh          (part of npm run check:dataroom; a few minutes)
#
# Why (Dec 4 2026): the first college football and NFL refreshes after the versioned names (#123) published their JSON
# and then built no Parquet for it. The Parquet builder reads a season through its own stand-in for the release
# (pipeline/dataroom/parquet_sources.mjs), which knew only the plain name. Every piece had passed its own test; none
# had run a product's publish step the way the workflow does. So this runs the very lines each product runs, taken
# from its script or workflow (a step that moves or is renamed fails the test here, not in the cloud):
#
#   college basketball  pipeline/college/cloud_run.sh publish()    NBA          pipeline/basketball/cloud_run.sh
#   international       pipeline/intl/cloud_run.sh publish()       CFB          pipeline/cfb/cloud_run.sh publish()
#   NFL                 football-savant-refresh.yml, commit step   UFC          ufc-savant-refresh.yml, commit step
#
# on a copy of this checkout's tracked files (the cloud has those and what the run builds), with:
#   - an index naming every file by its versioned name, and a release holding only those names (no plain name at all)
#   - each product's season in progress held in an older version, so every table of it is rebuilt and uploaded
#   - the season in progress of each release-hosted table (NBA player-games and shots, NFL plays and player-games, CFB
#     plays) as a new file built on the run's disk, as the cloud's Data Room step leaves it
# and holds every product to: pushed, one commit; no warning; its Data Room light green (dataroom-<sport>); every
# Parquet table's season in progress rebuilt under a new name; the nightly check green for main and the deployment.
# Then the guards (pipeline/dataroom/push.sh): a run on outdated publishing code stops before uploading; an upload
# over a release file with other bytes is refused and fails the run. Last, the control: the Parquet builder's stand-in
# as it was before Dec 4's fix must fail NBA, NFL and CFB (the three that read the release), or this test proves nothing.
set -uo pipefail
SRC=$(cd "$(dirname "$0")/../.." && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/dr-e2e.XXXXXX"); trap 'rm -rf "$T"' EXIT
export FAKE_GH_HOME=$T/gh FAKE_GH_ORIGIN=$T/origin.git RUNNER_TEMP=$T/rt
mkdir -p "$T/gh/files" "$T/bin" "$T/rt/dataroom"
printf '#!/bin/bash\nexec python3 %q "$@"\n' "$SRC/tools/dataroom/fake_gh.py" > "$T/bin/gh"; chmod +x "$T/bin/gh"
export PATH="$T/bin:$PATH" GITHUB_REPOSITORY=test/wce DATAROOM_HOSTED=$T/rt/dataroom
unset GITHUB_ACTIONS GITHUB_REF GITHUB_ENV GITHUB_STEP_SUMMARY DATAROOM_TEST_PUSH_FAIL DATAROOM_STAGED DR_START_MAIN PARQUET_RELEASES \
  DATAROOM_RELEASES DATAROOM_RELEASE_ROOM FAKE_GH_FAIL_UPLOAD DATAROOM_PARENT
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=t@t
PASS=0; FAILS=0
ok() { echo "  ok    $*"; PASS=$((PASS + 1)); }
no() { echo "  FAIL  $*"; FAILS=$((FAILS + 1)); }
is() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1 (got '$2', want '$3')"; fi; }
B=$T/base

# ---- the checkout: this one's tracked files as they are on disk (the code under test), one commit on a local origin ---
echo "setting up: a copy of the tracked files, a local origin, a release of versioned names only"
mkdir -p "$B"; git -C "$B" init -q -b main
echo "$(cd "$SRC" && cd "$(git rev-parse --git-common-dir)" && pwd)/objects" > "$B/.git/objects/info/alternates"   # no copy of the history
( cd "$SRC" && git ls-files -z | tar --null -T - -cf - ) | tar -xf - -C "$B" 2>/dev/null
ln -s "$SRC/node_modules" "$B/node_modules"
printf '#!/bin/bash\necho "$1 $2 $3" >> "${CR_LOG:-/dev/null}"\n' > "$B/.github/scripts/control-room.sh"   # the Control Room, here
CBB_S=$(cd "$B" && python3 -c "import sys;sys.path.insert(0,'pipeline/college');import config;print(config.CURRENT)")
NBA_S=$(cd "$B" && python3 -c "import json;print(json.load(open('public/savant-current.json'))['seasons'][0])")
python3 - "$B" "$T/gh" "$T/rt/dataroom" "$T/current.json" "cbb=$CBB_S nba=$NBA_S cfb=2026 nfl=2026" <<'PY'
import datetime as dt, gzip, hashlib, io, json, os, sys
B, GH, HOSTED, CURRENT, ONLY = sys.argv[1:]
ONLY = dict(x.split('=') for x in ONLY.split())
def rd(p): return json.load(gzip.open(os.path.join(B, p)))
def wr(p, d):
    b = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=b, mtime=0, compresslevel=9) as g: g.write(json.dumps(d, separators=(',', ':')).encode())
    open(os.path.join(B, p), 'wb').write(b.getvalue())
cat, man = rd('public/dataroom/catalog.json.gz'), rd('public/dataroom/parquet.json.gz')
SPORTS = ['cbb', 'nba', 'intl', 'cfb', 'nfl', 'ufc']
files = {}   # (release, name) -> sha256
def older(sha): return hashlib.sha256(b'older ' + (sha or '').encode()).hexdigest()
# every Parquet season under its versioned name; each product's season in progress held as an older version. The season
# in progress is the one parquet_publish.sh writes: the run's season where the table has it, else its newest ("all" for
# a one-file table), over the catalog's seasons where the catalog lists the table
current = {}
for key, t in man['tables'].items():
    sport, table = key.split('.')
    ss = sorted(t.get('seasons', {}))
    have = sorted(((cat['sports'].get(sport) or {}).get(table) or {}).get('seasons') or ss)
    cur = 'all' if (have == ['all'] or table == 'coaching_programs') else ONLY[sport] if ONLY.get(sport) in have else have[-1]
    if sport in SPORTS and cur in t.get('seasons', {}): current[key] = cur
    for s in ss:
        e = t['seasons'][s]
        sha = e.get('file_sha256') or hashlib.sha256(f'{key} {s}'.encode()).hexdigest()
        if current.get(key) == s:
            sha = older(sha); e['sha256'] = older(e.get('sha256'))
        e['file_sha256'] = sha
        e['asset'] = f'{sport}-{table}-{s}.{sha[:12]}.parquet'
        files[(e.get('release') or 'dataroom', e['asset'])] = sha
# every release-hosted JSON season under its versioned name; the season in progress is built on the run's disk below
hosted = []
for sport, tables in cat['sports'].items():
    for table, t in tables.items():
        if t.get('hosting') != 'release': continue
        ss = sorted(t.get('seasons', {}))
        for s in ss:
            e = t['seasons'][s]
            sha = e.get('sha256') or hashlib.sha256(f'{sport}.{table} {s}'.encode()).hexdigest()
            e['sha256'] = sha; e['asset'] = f'{sport}-{table}-{s}.{sha[:12]}.json.gz'
            files[(e.get('release') or 'dataroom', e['asset'])] = sha
        if sport in SPORTS and ss: hosted.append((sport, table, ss[-1]))
wr('public/dataroom/catalog.json.gz', cat); wr('public/dataroom/parquet.json.gz', man)
json.dump(current, open(CURRENT, 'w'))
# the release: those names only, uploaded two days ago (the bytes are a stand-in; GitHub's digest is the index's sha256)
when = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).strftime('%Y-%m-%dT%H:%M:%SZ')
st = {'releases': {}, 'next': 1, 'deployments': [], 'uploads': 0}
for rel in sorted({r for r, _ in files} | {'dataroom', 'dataroom-2'}):
    st['releases'][rel] = {'id': st['next'], 'assets': []}; st['next'] += 1
for (rel, name), sha in sorted(files.items()):
    aid = st['next']; st['next'] += 1
    open(os.path.join(GH, 'files', str(aid)), 'w').write(name)
    st['releases'][rel]['assets'].append({'id': aid, 'name': name, 'size': 1, 'created_at': when, 'state': 'uploaded', 'digest': 'sha256:' + sha})
json.dump(st, open(os.path.join(GH, 'state.json'), 'w'))
# the season in progress of each release-hosted table, as the run's Data Room step leaves it: the stored columns, new rows
for sport, table, s in hosted:
    cols = man['tables'][f'{sport}.{table}']['columns']
    def v(kind, i):
        return {'BIGINT': i + 1, 'DOUBLE': i + 0.5, 'DATE': f'2026-11-{10 + i % 18:02d}', 'VARCHAR': f'v{i}', 'BOOLEAN': i % 2 == 0}.get(kind)
    rows = [[v(k, i) for _, k in cols] for i in range(40)]
    d = os.path.join(HOSTED, sport, table); os.makedirs(d, exist_ok=True)
    b = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=b, mtime=0) as g:
        g.write(json.dumps({'schema': 1, 'sport': sport, 'table': table, 'season': s, 'through': '2026-11-27', 'columns': [c for c, _ in cols], 'rows': rows}, separators=(',', ':')).encode())
    open(os.path.join(d, f'{s}.json.gz'), 'wb').write(b.getvalue())
print(f'  {len(files)} files in the release, all versioned; hosted seasons built on disk: ' + ', '.join(f'{a}.{b} {c}' for a, b, c in hosted))
PY
( cd "$B" && git add -A >/dev/null && git commit -qm "the code under test, on versioned names only" )
git clone -q --bare --shared "$B" "$T/origin.git"
git -C "$B" remote add origin "$T/origin.git"; git -C "$B" fetch -q origin
M0=$(git -C "$T/origin.git" rev-parse main)
python3 - "$FAKE_GH_HOME/state.json" "$M0" <<'PY'
import json, sys, datetime as dt
p, sha = sys.argv[1:]; s = json.load(open(p))
s['deployments'].append({'id': 1, 'sha': sha, 'state': 'success', 'created_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
json.dump(s, open(p, 'w'))
PY
digest() { gh api "repos/test/wce/releases/$(gh api "repos/test/wce/releases/tags/$1" -q .id)/assets" -q ".[] | select(.name == \"$2\") | .digest"; }
uploads() { python3 -c "import json;print(json.load(open('$FAKE_GH_HOME/state.json'))['uploads'])"; }
main_sha() { git -C "$T/origin.git" rev-parse main; }

# ---- each product's publish lines, as its script or workflow has them: from the dr_begin line through dr_finish -------
cat > "$T/extract.py" <<'PY'
import re, sys, textwrap
f, start = sys.argv[1:]
lines = open(f).read().split('\n')
i = next((i for i, l in enumerate(lines) if re.search(start, l) and not l.lstrip().startswith('#')), None)
if i is None: sys.exit(f'{f}: no line matching {start}')
j = next((j for j in range(i, len(lines)) if re.match(r'\s*dr_finish\b', lines[j])), None)
if j is None: sys.exit(f'{f}: no dr_finish after line {i + 1}')
print(textwrap.dedent('\n'.join(lines[i:j + 1])))
PY
# product <name> <file> <regex of its dr_begin line> [VAR=value ...]: runs it in the checkout, from the latest main
# (START=<commit>: from that commit, as a run that started there). Output in $T/<name>.out, status in $RC.
product() {
  local name=$1 file=$2 re=$3; shift 3
  python3 "$T/extract.py" "$B/$file" "$re" > "$T/$name.step" 2>"$T/$name.err" || { no "$name: its publish step is not where this test looks ($(cat "$T/$name.err"))"; RC=9; return; }
  rm -f "$T/$name.reports"
  ( cd "$B" && git fetch -q origin && git reset -q --hard "${START:-origin/main}" && git clean -fdqx -e node_modules >/dev/null
    [ -n "${START:-}" ] && export DR_START_MAIN=$START
    [ -n "${MUTATE:-}" ] && eval "$MUTATE"
    for kv in "$@"; do export "${kv?}"; done
    export CR_LOG=$T/$name.reports
    . pipeline/dataroom/push.sh
    eval "step() {
$(cat "$T/$name.step")
}"
    step ) > "$T/$name.out" 2>&1
  RC=$?
}
light() { grep "^dataroom-$1 " "$T/$2.reports" 2>/dev/null | tail -1 | cut -d' ' -f2; }
# held <sport>: the Parquet tables of <sport> whose season in progress main still names in its older version
held() {
  git -C "$T/origin.git" show main:public/dataroom/parquet.json.gz | gunzip | python3 -c "
import json, sys
m = json.load(sys.stdin); o = json.load(open(sys.argv[2]))
for k, s in json.load(open(sys.argv[3])).items():
    if k.split('.')[0] != sys.argv[1]: continue
    if m['tables'][k]['seasons'][s].get('asset') == o['tables'][k]['seasons'][s].get('asset'): print(k, s)
" "$1" "$T/m0.json" "$T/current.json"
}
git -C "$T/origin.git" show main:public/dataroom/parquet.json.gz | gunzip > "$T/m0.json"
git -C "$T/origin.git" show main:public/dataroom/catalog.json.gz | gunzip > "$T/c0.json"
livecheck() { ( cd "$B" && git fetch -q origin && git reset -q --hard origin/main && python3 pipeline/dataroom/live.py check ) > "$T/live.out" 2>&1; }

echo 2026 > "$T/rt/dataroom-season"; touch "$T/rt/dataroom-built"
run() {   # run <product>: the six, by name
  case $1 in
    cbb)  product cbb  pipeline/college/cloud_run.sh    '^\s*dr_begin "College Basketball Savant' S="$CBB_S" ;;
    nba)  product nba  pipeline/basketball/cloud_run.sh '^\s*dr_begin "\$MSG"' SEASON="$NBA_S" MSG="Basketball Savant: refresh $NBA_S" ;;
    intl) product intl pipeline/intl/cloud_run.sh       '^\s*dr_begin "International Savant' ;;
    cfb)  product cfb  pipeline/cfb/cloud_run.sh        '^\s*dr_begin "College Football Savant' DR_BUILT=1 DR_SEASON=2026 ;;
    nfl)  product nfl  .github/workflows/football-savant-refresh.yml '^\s*dr_begin "Football Savant' SEASON=2026 WEEK=13 ;;
    ufc)  product ufc  .github/workflows/ufc-savant-refresh.yml      '^\s*dr_begin "UFC Savant' ;;
  esac
}

echo "1. a run on outdated publishing code stops before uploading (UFC; main's live.py changed after it started)"
MOLD=$(main_sha); n=$(uploads)
( cd "$T" && rm -rf c && git clone -q --shared "$T/origin.git" c && cd c && echo "# changed after the run started" >> pipeline/dataroom/live.py \
  && git commit -qam "publishing code changed" && git push -q origin HEAD:main )
START=$MOLD run ufc
is "the run fails" "$RC" 1
grep -q "the publishing code on main changed after this run started" "$T/ufc.out" && grep -q "pipeline/dataroom/live.py" "$T/ufc.out" \
  && ok "and says why, naming the file" || no "stale message: $(tail -5 "$T/ufc.out")"
is "nothing was uploaded" "$(uploads)" "$n"
is "nothing was pushed" "$(git -C "$T/origin.git" log --format=%s -1 main)" "publishing code changed"

echo "2. an upload over a release file with other bytes is refused, and the run fails unpushed (NFL plays)"
f=$T/rt/dataroom/nfl/plays/2026.json.gz; name=nfl-plays-2026.$(shasum -a 256 "$f" | cut -c1-12).json.gz
printf 'a file readers already have' > "$T/$name"
for rel in dataroom dataroom-2; do gh release upload "$rel" "$T/$name" -R test/wce; done
D0=$(digest dataroom-2 "$name"); M2=$(main_sha)
run nfl
is "the run fails" "$RC" 1
grep -q "a release file is never replaced" "$T/nfl.out" && ok "and says why" || no "refusal: $(tail -5 "$T/nfl.out")"
is "the release file is untouched" "$(digest dataroom-2 "$name")" "$D0"
is "nothing was pushed" "$(main_sha)" "$M2"
is "the Data Room light is red" "$(light nfl nfl)" failure
for rel in dataroom dataroom-2; do
  id=$(gh api "repos/test/wce/releases/$(gh api "repos/test/wce/releases/tags/$rel" -q .id)/assets" -q ".[] | select(.name == \"$name\") | .id")
  gh api -X DELETE "repos/test/wce/releases/assets/$id"
done

echo "3. each product's publish step, on versioned names only"
for p in cbb nba intl cfb nfl ufc; do
  before=$(main_sha); t0=$SECONDS
  run $p
  echo "  -- $p ($((SECONDS - t0)) s)"
  is "$p: the step succeeds" "$RC" 0
  is "$p: pushed, one commit" "$(git -C "$T/origin.git" rev-list --count "$before..main")" 1
  w=$(grep -E '::warning::|::error::|not rewritten' "$T/$p.out")
  [ -z "$w" ] && ok "$p: no warning" || no "$p: warnings: $(head -3 <<< "$w")"
  is "$p: its Data Room light is green" "$(light "$p" "$p")" success
  h=$(held "$p")
  [ -z "$h" ] && ok "$p: every Parquet table's season in progress is rebuilt under a new name ($(grep -c '^Parquet: uploaded' "$T/$p.out") uploads)" \
    || no "$p: still the older version: $(tr '\n' ';' <<< "$h")"
  livecheck && ok "$p: the nightly check is green" || no "$p: nightly check: $(grep -v '^note' "$T/live.out" | head -4)"
done
for x in nba.player_games nba.shots nfl.plays nfl.player_games cfb.plays; do
  read -r a0 a <<< "$(git -C "$T/origin.git" show main:public/dataroom/catalog.json.gz | gunzip | python3 -c "
import json, sys
s, t = sys.argv[1].split('.'); c = json.load(sys.stdin)['sports'][s][t]['seasons']; c0 = json.load(open(sys.argv[2]))['sports'][s][t]['seasons']
y = sorted(c)[-1]; print(c0[y]['asset'], c[y].get('asset', ''))" "$x" "$T/c0.json")"
  case "$a" in "$a0") no "$x: the catalog still names the older file ($a)" ;;
    *.[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f].json.gz) ok "$x: the catalog names the new file ($a)" ;;
    *) no "$x: catalog asset '$a'" ;; esac
done

echo "4. the control: the Parquet builder's stand-in as it was before Dec 4's fix fails the three that read the release"
OLD='perl -0pi -e '"'"'s/\(\?:\\\.\[0-9a-f\]\{12\}\)\?//'"'"' pipeline/dataroom/parquet_sources.mjs && ! grep -q "(?:" <(grep "HOSTED_ASSET =" pipeline/dataroom/parquet_sources.mjs) && echo MUTATED'
for p in nba nfl cfb; do
  MUTATE=$OLD run $p
  grep -q MUTATED "$T/$p.out" || { no "$p: the old stand-in could not be put back (the pattern moved?)"; continue; }
  grep -q "not rewritten in full" "$T/$p.out" && is "$p: the old stand-in fails its Parquet rebuild, and its light goes red" "$(light "$p" "$p")" failure \
    || no "$p: the old stand-in passed: this test would not have caught Dec 4"
done

echo "5. the end: main and the live deployment name only files the release has, with those bytes"
livecheck && ok "the nightly check is green" || no "nightly check: $(head -5 "$T/live.out")"

echo
echo "publish end to end: $PASS passed, $FAILS failed"
[ "$FAILS" = 0 ]
