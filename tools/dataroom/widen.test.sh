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

echo "widen: $PASS passed, $FAILS failed"
[ "$FAILS" = 0 ]
