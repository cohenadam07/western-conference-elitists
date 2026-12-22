#!/bin/bash
# tools/dataroom/widen.test.sh — a schema change (parquet.mjs --widen) on a release-hosted table, as the cloud meets it: only
# the season in progress is on the run's disk, and it carries a column the other seasons never filled.
#     bash tools/dataroom/widen.test.sh          (part of npm run check:dataroom; under a minute)
#
# Why (Dec 9 2026, the merge sitting's trial merge): from the bug squash merge on, the NBA cloud's 2026-27 shots carry
# `assisted`, which every older season holds empty. --widen then rewrites every season, and the runner held none of them:
# "nba-shots-1996-97.json.gz: HTTP 404", so the 2026-27 Parquet would never have been refreshed again. Now a season the run
# did not build is fetched under the catalog's name and checked against the catalog's sha256 (parquet_sources.mjs), and
# the seasons the change adds must come out as they went in (parquet.mjs holdWidened), or nothing is written.
#
# On a sandbox of three seasons (2023-24 and 2024-25 published, 2025-26 the season in progress) and a stand-in for the
# release (fake_gh.py), through the Parquet step the workflow runs (pipeline/dataroom/parquet_publish.sh):
#   1. the fix: every season rewritten, the two old ones fetched and checked, the same rows and the same values in the
#      columns they had, uploaded under new names; a second run touches only the season in progress
#   2. a corrupt download (the release's bytes are not the catalog's): the step stops, nothing uploaded, manifest as it was
#   3. a rewrite that would change a season's row count: the same
#   4. a rewrite that would change a value in a column the season had: the same
#   5. a schema change that would store a column that had a type under another (BIGINT to DOUBLE): the same
#   6. a column its source states is text (cfb.plays' 18-digit play ids, B397), stored until now as rounded decimals: while
#      the published seasons still hold numbers nothing is written; published again as text (cfb.py retype), one publish
#      step stores every season's ids as text, every digit, and nothing else in them changes
# One published season sits under a versioned name in a second release (as a season published since Dec 4 does).
set -uo pipefail
SRC=$(cd "$(dirname "$0")/../.." && pwd)
T=$(mktemp -d "${TMPDIR:-/tmp}/dr-widen.XXXXXX"); trap 'rm -rf "$T"' EXIT
PASS=0; FAILS=0
ok() { echo "  ok    $*"; PASS=$((PASS + 1)); }
no() { echo "  FAIL  $*"; FAILS=$((FAILS + 1)); }
is() { if [ "$2" = "$3" ]; then ok "$1"; else no "$1 (got '$2', want '$3')"; fi; }
has() { if grep -q -- "$2" "$3"; then ok "$1"; else no "$1 (no '$2' in $(basename "$3"))"; tail -5 "$3" | sed 's/^/        /'; fi; }

# ---- the sandbox: the Data Room's code, the connector it reads through, a stand-in gh -------------------------------
B=$T/repo
mkdir -p "$B/pipeline" "$B/public/dataroom" "$B/tools/dataroom" "$B/.github/scripts" "$T/bin"
cp -R "$SRC/pipeline/dataroom" "$B/pipeline/"
cp -R "$SRC/api" "$B/"
cp "$SRC/public/savant-cbb.js" "$B/public/"
cp "$SRC/public/dataroom/dictionary.json.gz" "$B/public/dataroom/"
cp "$SRC/tools/dataroom/fake_gh.py" "$B/tools/dataroom/"
NM=$SRC; while [ ! -d "$NM/node_modules/@duckdb/node-api" ] && [ "$NM" != / ]; do NM=$(dirname "$NM"); done   # a worktree reads its parent's
ln -s "$NM/node_modules" "$B/node_modules"
printf '#!/bin/bash\nexit 0\n' > "$B/.github/scripts/control-room.sh"
printf '#!/bin/bash\nexec python3 %q "$@"\n' "$B/tools/dataroom/fake_gh.py" > "$T/bin/gh"; chmod +x "$T/bin/gh"
export PATH="$T/bin:$PATH" GITHUB_REPOSITORY=test/wce FAKE_GH_DOWNLOADS=$T/downloads
unset GITHUB_ACTIONS GITHUB_REF GITHUB_ENV DATAROOM_PARENT DATAROOM_STAGED PARQUET_RELEASES DATAROOM_RELEASES PARQUET_RELEASE \
  DATAROOM_RELEASE_ROOM FAKE_GH_FAIL_UPLOAD DATAROOM_TEST_PUSH_FAIL PARQUET_DRY_RUN
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=t@t
cd "$B" || exit 1

# Three seasons of shots, `assisted` empty in all; the season in progress again with it filled, as the cloud builds it.
python3 - "$T" <<'PY'
import gzip, hashlib, json, os, random, sys
T = sys.argv[1]
cols = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'home', 'period', 'clock', 'seconds_left', 'event_id', 'made',
        'value', 'action', 'zone', 'area', 'range', 'distance', 'x', 'y', 'assisted']
def season(s, n, filled=False):
    random.seed(s)
    y = int(s[:4])
    rows = []
    for i in range(n):
        made = random.random() < .46
        rows.append([f'00{y % 100:02d}0{i // 20:04d}', f'{y + 1}-0{1 + i % 3}-{10 + i % 18:02d}', 200 + i % 9, f'P{i % 9}', ['BOS', 'NYK'][i % 2],
                     ['NYK', 'BOS'][i % 2], i % 2, 1 + i % 4, f'{i % 12}:{i % 60:02d}', 700 - i % 700, i, int(made), 3 if i % 3 == 0 else 2,
                     'Jump Shot', 'Mid-Range', 'Center(C)', '16-24 ft.', 5 + i % 25, (-1) ** i * (i % 240), 40 + i % 200,
                     (1 if i % 2 else 0) if (filled and made) else None])
    return {'schema': 1, 'columns': cols, 'rows': rows, 'through': max(r[1] for r in rows)}
def write(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, 'wt') as f:
        json.dump(doc, f)
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()
cat = {'schema': 1, 'sports': {'nba': {'shots': {'row': 'shot', 'first_season': '2023-24', 'hosting': 'release', 'page': '/nba-savant',
       'note': 'test shots', 'seasons': {}}}}}
for s, n in (('2023-24', 300), ('2024-25', 280), ('2025-26', 120)):
    d = season(s, n)
    sha = write(f'{T}/h0/nba/shots/{s}.json.gz', d)
    e = {'rows': n, 'through': d['through'], 'bytes': os.path.getsize(f'{T}/h0/nba/shots/{s}.json.gz'), 'sha256': sha}
    if s in ('2023-24', '2025-26'):
        e['asset'] = f'nba-shots-{s}.{sha[:12]}.json.gz'   # a season published since Dec 4 has its versioned name
    if s == '2023-24':
        e['release'] = 'dataroom-2'                         # and may sit in the second release
    cat['sports']['nba']['shots']['seasons'][s] = e
write(f'{T}/h1/nba/shots/2025-26.json.gz', season('2025-26', 120, filled=True))
k = season('2025-26', 120, filled=True); k['rows'][5][17] = 23.5; write(f'{T}/h2/nba/shots/2025-26.json.gz', k)   # case 5
# the corrupt and the changed copies of the published seasons, for cases 2-4
c = season('2023-24', 300); c['rows'][7][3] = 'Not the published bytes'; write(f'{T}/bad/corrupt-2023-24.json.gz', c)
r = season('2024-25', 280); r['rows'] = r['rows'][:-1]; write(f'{T}/bad/rows-2024-25.json.gz', r)
v = season('2024-25', 280); v['rows'][3][17] = 99; write(f'{T}/bad/value-2024-25.json.gz', v)
with gzip.open(f'{T}/catalog0.json.gz', 'wt') as f:
    json.dump(cat, f)
PY
cp "$T/catalog0.json.gz" public/dataroom/catalog.json.gz

# The manifest as the cloud found it: every season written once from the published files, `assisted` never filled.
DATAROOM_HOSTED=$T/h0 node pipeline/dataroom/parquet.mjs nba shots --all --out "$T/pq0" > "$T/setup.log" 2>&1 || { echo "setup failed"; cat "$T/setup.log"; exit 1; }
cp public/dataroom/parquet.json.gz "$T/manifest0.json.gz"
kind() { node --input-type=module -e "import { readManifest } from './pipeline/dataroom/parquet.mjs'; console.log(String(Object.fromEntries(readManifest().tables['nba.shots'].columns).assisted))"; }
is "setup: assisted is untyped in the stored schema (never filled)" "$(kind)" "null"

# release <case>: a fresh stand-in release holding the published seasons under the catalog's names
release() {
  export FAKE_GH_HOME=$T/gh-$1; rm -rf "$FAKE_GH_HOME"; mkdir -p "$FAKE_GH_HOME/files" "$T/up-$1"; : > "$T/downloads"
  gh release create dataroom -R test/wce >/dev/null; gh release create dataroom-2 -R test/wce >/dev/null
  for s in 2023-24 2024-25 2025-26; do
    read -r rel name <<< "$(where_is $s)"
    src=$T/h0/nba/shots/$s.json.gz; [ -n "${2:-}" ] && [ "$s" = "$2" ] && src=$3
    cp "$src" "$T/up-$1/$name"; gh release upload "$rel" "$T/up-$1/$name" -R test/wce >/dev/null
  done
}
# where_is <season>: the release and the name the catalog gives its published file
where_is() { python3 -c "import gzip,json,sys;e=json.load(gzip.open('public/dataroom/catalog.json.gz'))['sports']['nba']['shots']['seasons'][sys.argv[1]];print(e.get('release') or 'dataroom', e.get('asset') or f'nba-shots-{sys.argv[1]}.json.gz')" "$1"; }
parquet_assets() { python3 -c "import json;s=json.load(open('$FAKE_GH_HOME/state.json'));print(sum(a['name'].endswith('.parquet') for r in s['releases'].values() for a in r['assets']))"; }
# publish <case>: the Parquet step as the NBA workflow runs it after its JSON step, with only the season in progress on disk
publish() { DATAROOM_HOSTED=$T/${2:-h1} bash pipeline/dataroom/parquet_publish.sh nba 2025-26 > "$T/$1.log" 2>&1; }
reset() { cp "$T/catalog0.json.gz" public/dataroom/catalog.json.gz; cp "$T/manifest0.json.gz" public/dataroom/parquet.json.gz; }
# set_sha <season> <file>: the catalog names that file for the season (a republished JSON the Parquet did not follow)
set_sha() { python3 - "$1" "$2" <<'PY'
import gzip, hashlib, json, os, sys
p = 'public/dataroom/catalog.json.gz'
c = json.load(gzip.open(p))
e = c['sports']['nba']['shots']['seasons'][sys.argv[1]]
e['sha256'] = hashlib.sha256(open(sys.argv[2], 'rb').read()).hexdigest(); e['bytes'] = os.path.getsize(sys.argv[2])
with gzip.open(p, 'wt') as f:
    json.dump(c, f)
PY
}

echo "1. the fix: the season in progress fills assisted; the published seasons are fetched, checked and rewritten unchanged"
reset; release fix
publish fix
has "the schema change rewrites every season" "every season is written again" "$T/fix.log"
has "the two seasons it adds keep their rows and values" "2 seasons the schema change adds hold the same rows and values" "$T/fix.log"
is "both published seasons were fetched, by the catalog's releases and names (one versioned, in dataroom-2)" "$(sort "$T/downloads" | tr '\n' ' ')" "$( (where_is 2023-24; where_is 2024-25) | sort | tr '\n' ' ')"
is "three Parquet files uploaded, each under a new name" "$(parquet_assets)" "3"
is "assisted is typed now" "$(kind)" "BIGINT"
if grep -q '::warning::' "$T/fix.log"; then no "no warning"; grep '::warning::' "$T/fix.log" | head -3; else ok "no warning"; fi
# the old seasons' columns, as stored before and after: the checksum over them, read from both Parquet files
node --input-type=module - "$T/pq0" "$T/manifest0.json.gz" "$FAKE_GH_HOME" > "$T/compare.log" 2>&1 <<'JS'
import { DuckDBInstance } from '@duckdb/node-api'
import { readFileSync } from 'node:fs'
import { checksum, readManifest } from './pipeline/dataroom/parquet.mjs'
const [pq0, man0, gh] = process.argv.slice(2)
const before = readManifest(man0).tables['nba.shots'], after = readManifest().tables['nba.shots']
const state = JSON.parse(readFileSync(`${gh}/state.json`, 'utf8'))
const asset = (n) => Object.values(state.releases).flatMap((r) => r.assets).find((a) => a.name === n)
const con = await (await DuckDBInstance.create(':memory:')).connect()
const names = before.columns.map(([c]) => c), k = ['VARCHAR', ...names.map((c) => Object.fromEntries(before.columns)[c])]
for (const s of ['2023-24', '2024-25']) {
  const sel = ['season', ...names].map((c) => `"${c}"`).join(', ')
  const read = async (f) => (await con.runAndReadAll(`SELECT ${sel} FROM read_parquet('${f}')`)).getRows().map((r) => r.map((v) => (v && typeof v === 'object' ? v.toString() : v)))
  const a = await read(`${pq0}/nba-shots-${s}.parquet`), b = await read(`${gh}/files/${asset(after.seasons[s].asset).id}`)
  console.log(s, a.length, b.length, checksum(k, a) === checksum(k, b) && checksum(k, a) === before.seasons[s].sha256 ? 'same' : 'DIFFERENT')
}
JS
is "2023-24 and 2024-25: same rows, same checksum over the columns they had, before and after" "$(tr '\n' ' ' < "$T/compare.log")" "2023-24 300 300 same 2024-25 280 280 same "
cp public/dataroom/parquet.json.gz "$T/manifest1.json.gz"; : > "$T/downloads"
publish again
if grep -q "every season is written again" "$T/again.log"; then no "the next run touches only the season in progress"; else ok "the next run touches only the season in progress"; fi
is "the next run fetches nothing" "$(wc -l < "$T/downloads" | tr -d ' ')" "0"

echo "2. a corrupt download: the release's 2023-24 is not the file the catalog names"
reset; release corrupt 2023-24 "$T/bad/corrupt-2023-24.json.gz"
publish corrupt
has "the step says the download did not check out" "could not be fetched and checked against the catalog" "$T/corrupt.log"
is "nothing uploaded" "$(parquet_assets)" "0"
cmp -s public/dataroom/parquet.json.gz "$T/manifest0.json.gz" && ok "the manifest is as it was" || no "the manifest is as it was"

echo "3. a rewrite that would change a season's row count: the published 2024-25 has one row fewer than its Parquet"
reset; set_sha 2024-25 "$T/bad/rows-2024-25.json.gz"; release rows 2024-25 "$T/bad/rows-2024-25.json.gz"
publish rows
has "the step names the row count" "would be rewritten with 279 rows, and it has 280" "$T/rows.log"
is "nothing uploaded" "$(parquet_assets)" "0"
cmp -s public/dataroom/parquet.json.gz "$T/manifest0.json.gz" && ok "the manifest is as it was" || no "the manifest is as it was"

echo "4. a rewrite that would change a value in a column the season had: the published 2024-25 has another distance"
reset; set_sha 2024-25 "$T/bad/value-2024-25.json.gz"; release value 2024-25 "$T/bad/value-2024-25.json.gz"
publish value
has "the step names the changed values" "its values in the columns it had would change" "$T/value.log"
is "nothing uploaded" "$(parquet_assets)" "0"
cmp -s public/dataroom/parquet.json.gz "$T/manifest0.json.gz" && ok "the manifest is as it was" || no "the manifest is as it was"

echo "5. a schema change that would store a column under another type: the season in progress has a distance of 23.5"
reset; release kind
publish kind h2
has "the step names the column and both types" "would store distance from BIGINT to DOUBLE" "$T/kind.log"
is "nothing uploaded" "$(parquet_assets)" "0"
cmp -s public/dataroom/parquet.json.gz "$T/manifest0.json.gz" && ok "the manifest is as it was" || no "the manifest is as it was"

echo "6. play ids stored as decimals become text: refused until the published seasons hold text, then every season at once"
# Three seasons of made-up plays as published until Dec 2026: ids of 18 digits, in the JSON as numbers (all digits there),
# in the manifest as DOUBLE (rounded). The season in progress is built with this checkout's writer: text.
python3 - "$T" <<'PY'
import gzip, hashlib, json, os, sys
T = sys.argv[1]; sys.path.insert(0, 'pipeline/dataroom')
from common import write_table
cols = ['game_id', 'play_id', 'date', 'offense_id', 'offense', 'yards', 'epa']
def rows(y, n, text):
    out = []
    for i in range(n):
        g = 401000000 + int(y) * 1000 + i // 40
        pid = g * 10 ** 9 + 101800001 + i % 40 if i % 40 else g * 10 + 1      # 18 digits, neighbours one apart; one short id a game
        out.append([g, str(pid) if text else pid, f'{y}-09-{10 + i // 40:02d}', 1 + i % 2, ['AAA', 'BBB'][i % 2], i % 30 - 5, (i % 17) / 8])
    return sorted(out, key=lambda r: (r[2], r[0], int(r[1])))
def published(y, n, at):
    os.makedirs(os.path.dirname(at), exist_ok=True)
    doc = {'schema': 1, 'sport': 'cfb', 'table': 'plays', 'season': y, 'through': f'{y}-09-1{n // 40 - 1}', 'columns': cols, 'rows': rows(y, n, False), 'charted_from': 'x'}
    with gzip.open(at, 'wt') as f: json.dump(doc, f)
    return doc, hashlib.sha256(open(at, 'rb').read()).hexdigest()
cat = json.load(gzip.open(f'{T}/catalog0.json.gz'))
cat['sports']['cfb'] = {'plays': {'row': 'play', 'first_season': '2024', 'hosting': 'release', 'page': '/cfb-savant', 'note': 'test plays', 'seasons': {}}}
for y, n in (('2024', 160), ('2025', 200), ('2026', 120)):
    doc, sha = published(y, n, f'{T}/c0/{y}.json.gz')
    cat['sports']['cfb']['plays']['seasons'][y] = {'rows': n, 'through': doc['through'], 'bytes': os.path.getsize(f'{T}/c0/{y}.json.gz'), 'sha256': sha, 'asset': f'cfb-plays-{y}.{sha[:12]}.json.gz'}
with gzip.open(f'{T}/catalog-cfb.json.gz', 'wt') as f: json.dump(cat, f)
write_table(f'{T}/hc/cfb/plays/2026.json.gz', 'cfb', 'plays', '2026', cols, rows('2026', 120, True), '2026-09-12', {'charted_from': 'x'})
PY
cp "$T/catalog-cfb.json.gz" public/dataroom/catalog.json.gz
node --input-type=module - "$T" > "$T/cfb-setup.log" 2>&1 <<'JS' || { no "setup"; cat "$T/cfb-setup.log"; }
import { readFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import { checksum, inferKinds, readManifest, storedKinds, storedRows, writeManifest } from './pipeline/dataroom/parquet.mjs'
const T = process.argv[2], m = readManifest(`${T}/manifest0.json.gz`)
const docs = Object.fromEntries(['2024', '2025', '2026'].map((y) => [y, JSON.parse(gunzipSync(readFileSync(`${T}/c0/${y}.json.gz`)))]))
const kinds = {}
for (const d of Object.values(docs)) inferKinds(d.columns, d.rows, kinds)
const e = { columns: docs[2026].columns.map((c) => [c, kinds[c]]), own_season: false, sort: ['date', 'offense_id', 'game_id', 'play_id'], seasons: {} }
for (const [y, d] of Object.entries(docs)) e.seasons[y] = { rows: d.rows.length, bytes: 1, sha256: checksum(storedKinds(e), storedRows(e, y, d)), file_sha256: 'as-before', through: d.through, col_bytes: {} }
m.tables['cfb.plays'] = e
writeManifest(m, `${T}/manifest-cfb.json.gz`)
console.log(kinds.play_id)
JS
is "setup: play_id is stored as a decimal, as it was published" "$(tail -1 "$T/cfb-setup.log")" "DOUBLE"
cp "$T/manifest-cfb.json.gz" public/dataroom/parquet.json.gz
export FAKE_GH_HOME=$T/gh-cfb; mkdir -p "$FAKE_GH_HOME/files" "$T/up-cfb"
gh release create dataroom -R test/wce >/dev/null
for y in 2024 2025 2026; do
  a=$(python3 -c "import gzip,json,sys;print(json.load(gzip.open('public/dataroom/catalog.json.gz'))['sports']['cfb']['plays']['seasons'][sys.argv[1]]['asset'])" $y)
  cp "$T/c0/$y.json.gz" "$T/up-cfb/$a"; gh release upload dataroom "$T/up-cfb/$a" -R test/wce >/dev/null
done
DATAROOM_HOSTED=$T/hc bash pipeline/dataroom/parquet_publish.sh cfb 2026 > "$T/cfb-early.log" 2>&1
has "a refresh before the past seasons are published as text stops, naming the column" "The first: cfb.plays 2024: column play_id holds a whole number over 2^53" "$T/cfb-early.log"
is "nothing uploaded" "$(parquet_assets)" "0"
cmp -s public/dataroom/parquet.json.gz "$T/manifest-cfb.json.gz" && ok "the manifest is as it was" || no "the manifest is as it was"
# the republish, as DATA-ROOM.md ("Publishing the college football play ids as text") gives it, from a checkout of main
printf 'node_modules\n__pycache__\n' > .gitignore
git init -q -b main . && git add -A && git commit -qm "main" && git clone -q --bare . "$T/origin.git" && git remote add origin "$T/origin.git" && git fetch -q origin
export FAKE_GH_ORIGIN=$T/origin.git
python3 - "$FAKE_GH_HOME/state.json" "$(git rev-parse HEAD)" <<'PY'
import datetime as dt, json, sys
p, sha = sys.argv[1:]; s = json.load(open(p))
s['deployments'].append({'id': 1, 'sha': sha, 'state': 'success', 'created_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
json.dump(s, open(p, 'w'))
PY
SEASONS=2024-2026 W=$T/republish bash > "$T/cfb.log" 2>&1 <<'STEPS'
set -e
python3 pipeline/dataroom/fetch.py cfb plays "$W/in"
export DATAROOM_HOSTED=$W/out
python3 pipeline/dataroom/cfb.py retype "$SEASONS" "$W/in"
. pipeline/dataroom/push.sh
dr_begin "College Football Savant: Data Room play ids as text [deploy]"
bash pipeline/dataroom/publish.sh cfb
dr_finish public/dataroom
STEPS
is "the republish runs to its end" "$?" "0"
is "it is one commit on main, the two index files only" "$(git -C "$T/origin.git" log --format=%s -1 main) $(git -C "$T/origin.git" show --name-only --format= main | tr '\n' ' ')" \
  "College Football Savant: Data Room play ids as text [deploy] public/dataroom/catalog.json.gz public/dataroom/parquet.json.gz "
if grep -q '::warning::' "$T/cfb.log"; then no "the republish: no warning"; grep '::warning::' "$T/cfb.log" | head -3; else ok "the republish: no warning"; fi
has "the past seasons hold the same rows and values in every column" "2 seasons the schema change adds hold the same rows and values" "$T/cfb.log"
is "three JSON files and three Parquet files uploaded" "$(grep -c '^Data Room: uploaded' "$T/cfb.log") $(parquet_assets)" "3 3"
node --input-type=module - "$T" "$FAKE_GH_HOME" > "$T/cfb-after.log" 2>&1 <<'JS'
import { DuckDBInstance } from '@duckdb/node-api'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { readManifest } from './pipeline/dataroom/parquet.mjs'
const [T, gh] = process.argv.slice(2), t = readManifest().tables['cfb.plays']
const state = JSON.parse(readFileSync(`${gh}/state.json`, 'utf8'))
const file = (n) => `${gh}/files/${Object.values(state.releases).flatMap((r) => r.assets).find((a) => a.name === n).id}`
const con = await (await DuckDBInstance.create(':memory:')).connect()
for (const y of ['2024', '2025', '2026']) {
  const got = (await con.runAndReadAll(`SELECT play_id, offense_id, game_id FROM read_parquet('${file(t.seasons[y].asset)}')`)).getRows()
  const want = JSON.parse(execFileSync('python3', ['-c', 'import gzip,json,sys;d=json.load(gzip.open(sys.argv[1]));print(json.dumps(sorted(str(r[1]) for r in d["rows"])))', `${T}/c0/${y}.json.gz`], { encoding: 'utf8' }))
  const ids = got.map((r) => r[0])
  const order = got.every((r, i) => !i || String(got[i - 1][1]) !== String(r[1]) || String(got[i - 1][2]) !== String(r[2]) || BigInt(got[i - 1][0]) < BigInt(r[0]))
  console.log(y, Object.fromEntries(t.columns).play_id, JSON.stringify(ids.slice().sort()) === JSON.stringify(want) ? 'every digit' : 'LOST', new Set(ids).size === ids.length ? 'one id a play' : 'SHARED', order ? 'in order' : 'OUT OF ORDER')
}
JS
is "every season: ids as text, every digit of the published file, one a play, a game's plays in order" "$(tr '\n' ';' < "$T/cfb-after.log")" \
  "2024 VARCHAR every digit one id a play in order;2025 VARCHAR every digit one id a play in order;2026 VARCHAR every digit one id a play in order;"
DATAROOM_HOSTED=$T/hc bash pipeline/dataroom/publish.sh cfb 2026 > "$T/cfb-next.log" 2>&1
if grep -qE 'every season is written again|::warning::' "$T/cfb-next.log"; then no "the next refresh touches only the season in progress"; grep -E '::warning::' "$T/cfb-next.log" | head -3; else ok "the next refresh touches only the season in progress"; fi

echo "widen: $PASS passed, $FAILS failed"
[ "$FAILS" = 0 ]
