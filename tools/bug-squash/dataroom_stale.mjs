// B127 (Dec 2026): a past season's Parquet copy is held to its source, and one that no longer holds it is written again.
//     node --test tools/bug-squash/dataroom_stale.mjs          (part of npm run check:bug-squash)
//
// Until Dec 18 2026 a past season of a table without a file checksum of its own (NBA Savant's player_stats and
// player_seasons, nba.games, CBB Savant's and International Savant's tables) was written to Parquet once and never
// again. NBA Savant 2.12.0 moved every season to four positions; the Data Room's finished seasons kept the old three
// and the position percentiles that went with them (savant_sql: Dirk Nowitzki 2015-16 a Wing, 68th in true shooting
// among wings; the page: a Forward, 56th), and nba.games kept no spread or total before 2026-27. Measured that night:
// 47 of 48 NBA seasons in both tables, 24 of nba.games, 2 of cbb.player_stats, 26 of intl.player_stats.
//
// The plan (pipeline/dataroom/parquet_publish.sh) now reads each such past season from its source and holds its rows
// to the manifest's checksum (parquet.mjs sourceChanged). These hold that on a copy of the manifest where one season
// of nba.player_seasons and one of nba.games are planted stale and every other one is made current, so the result
// does not depend on what the published manifest holds today.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const P = await import('../../pipeline/dataroom/parquet.mjs')
const S = await import('../../pipeline/dataroom/parquet_sources.mjs')

// The rows a season holds now and their checksum, worked out here (not with storedRows) as the writer stores them.
async function now(key, entry, season, change) {
  const [sport, table] = key.split('.')
  const t = await S.sourceFor(sport, table).read(season)
  const names = entry.columns.map(([c]) => c)
  const rows = t.rows.map((r) => [season, ...names.map((c) => { const v = r[t.columns.indexOf(c)]; return v === undefined ? null : v })])
  if (change) change(rows, names)
  const kinds = ['VARCHAR', ...entry.columns.map(([, k]) => k)]
  return { rows: rows.length, sha256: P.checksum(kinds, rows) }
}

test('sourceChanged: a season holding its source is unchanged; another value or row count is not', async () => {
  const man = P.readManifest(), key = 'nba.player_seasons', entry = man.tables[key]
  const s = '1999-00'
  const fresh = await now(key, entry, s)
  const at = (held) => ({ ...entry, seasons: { ...entry.seasons, [s]: { ...entry.seasons[s], ...held } } })
  assert.equal(await P.sourceChanged('nba', 'player_seasons', s, at(fresh)), null)
  const pi = entry.columns.findIndex(([c]) => c === 'pos') + 1
  const old = await now(key, entry, s, (rows) => { rows[0][pi] = rows[0][pi] === 'Wing' ? 'Guard' : 'Wing' })
  assert.equal(await P.sourceChanged('nba', 'player_seasons', s, at(old)), 'its values differ from its source')
  assert.match(await P.sourceChanged('nba', 'player_seasons', s, at({ ...fresh, rows: fresh.rows + 1 })), /^\d+ rows held, \d+ in its source$/)
  assert.equal(await P.sourceChanged('nba', 'player_seasons', s, at({ sha256: undefined })), null, 'no checksum held: nothing to hold it to')
})

test('the plan writes again the past season that no longer holds its source, and only that one', async () => {
  const man = P.readManifest()
  const plant = { 'nba.player_seasons': '1999-00', 'nba.games': '2010-11' }
  const cur = {}
  for (const [key, s0] of Object.entries(plant)) {
    const entry = man.tables[key], held = Object.keys(entry.seasons).sort()
    cur[key] = held[held.length - 1]
    for (const s of held.slice(0, -1)) Object.assign(entry.seasons[s], await now(key, entry, s))   // every past season current
    if (key === 'nba.player_seasons') {
      const pi = entry.columns.findIndex(([c]) => c === 'pos') + 1
      Object.assign(entry.seasons[s0], await now(key, entry, s0, (rows) => { rows[0][pi] = rows[0][pi] === 'Wing' ? 'Guard' : 'Wing' }))
    } else entry.seasons[s0].rows += 1
  }
  const dir = mkdtempSync(path.join(os.tmpdir(), 'b127-'))
  try {
    const file = path.join(dir, 'parquet.json.gz')
    P.writeManifest(man, file)
    const out = execFileSync('bash', ['pipeline/dataroom/parquet_publish.sh', 'nba'], { cwd: ROOT, encoding: 'utf8', timeout: 600000,
      env: { ...process.env, PARQUET_DRY_RUN: '1', PARQUET_PLAN_MANIFEST: file } })
    for (const [key, s0] of Object.entries(plant)) {
      const line = out.split('\n').find((l) => l.startsWith(`  ${key}: `))
      assert.ok(line, `${key} is planned:\n${out}`)
      assert.deepEqual(line.slice(key.length + 4).trim().split(' '), [s0, cur[key]].sort(), `${key}: the planted season and the season in progress, nothing else`)
    }
    assert.match(out, /nba\.player_seasons: 1 \(1999-00\), first: its values differ from its source/)
    assert.match(out, /nba\.games: 1 \(2010-11\), first: \d+ rows held, \d+ in its source/)
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

// Not run for real: on code without the guard that would be a real publish. The guard is the first thing after
// DRY_RUN is set, before the check-in trap, the install and the plan.
test('the plan refuses another manifest outside the dry run, before it does anything', async () => {
  const { readFileSync } = await import('node:fs')
  const sh = readFileSync(path.join(ROOT, 'pipeline/dataroom/parquet_publish.sh'), 'utf8')
  const guard = sh.indexOf('if [ -n "${PARQUET_PLAN_MANIFEST:-}" ] && [ "$DRY_RUN" != 1 ]; then')
  assert.ok(guard > 0 && guard > sh.indexOf('DRY_RUN="${PARQUET_DRY_RUN:-}"'), 'the guard follows DRY_RUN')
  for (const later of ['trap finish EXIT', 'npm ci', 'PLAN=$(']) assert.ok(guard < sh.indexOf(later), `the guard comes before ${later}`)
})
