// tools/dataroom/health_slate.mjs — the Data Room's nightly check, run while games are still on.
//
//   node --test tools/dataroom/health_slate.mjs        (npm run check:dataroom, and the Bug checks workflow)
//
// The NBA stints table goes up once a night, after the last game; the games table after every pass. On Dec 27 2026 the
// check ran between the two and failed on a game that was only waiting. Runs health.mjs itself on small files.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import os from 'node:os'
import path from 'node:path'
import { DuckDBInstance } from '@duckdb/node-api'

const HERE = path.dirname(new URL(import.meta.url).pathname)
const manifest = JSON.parse(gunzipSync(readFileSync(path.join(HERE, '../../public/dataroom/parquet.json.gz'))))
const LIVE = Object.keys(manifest.tables['nba.player_games'].seasons).sort().pop()
const FIVE = "'[\"1\",\"2\",\"3\",\"4\",\"5\"]'"

// games: [gid, date]; stints: { gid: points each side }. Every final is 100 to 90.
async function stintCheck(games, stints, season = LIVE) {
  const dir = mkdtempSync(path.join(os.tmpdir(), 'health-slate-'))
  try {
    const con = await (await DuckDBInstance.create(':memory:', { threads: '1' })).connect()
    const put = (table, sql) => con.run(`COPY (${sql}) TO '${dir}/nba-${table}-${season}.parquet' (FORMAT parquet)`)
    const teams = games.flatMap(([gid, date]) => [[gid, date, 'AAA', 100], [gid, date, 'BBB', 90]])
    await put('player_games', teams.map(([g, , t]) => `SELECT '${g}' AS game_id, '${t}' AS player_id, '${t}' AS team, 1 AS fga, 1 AS pfd, 1 AS blka`).join(' UNION ALL '))
    await put('coaching_games', teams.map(([g, d, t, p]) => `SELECT '${g}' AS gid, DATE '${d}' AS date, '${t}' AS team, ${p} AS pts, 'RS' AS type, true AS stints_ok`).join(' UNION ALL '))
    await put('coaching_stints', Object.entries(stints).map(([g, [h, a]]) => `SELECT '${g}' AS gid, 'AAA' AS home, 'BBB' AS away, 2880 AS seconds, ${h} AS pts_home, ${a} AS pts_away, ${FIVE} AS home5, ${FIVE} AS away5`).join(' UNION ALL '))
    const r = spawnSync('node', [path.join(HERE, 'health.mjs'), '--dir', dir, '--seasons', season, '--out', path.join(dir, 'out.json')], { encoding: 'utf8' })
    const out = JSON.parse(readFileSync(path.join(dir, 'out.json'), 'utf8'))
    const row = (Array.isArray(out) ? out : out.results || out.checks).find((x) => x.name === 'stint points equal the final score where stints_ok')
    assert.ok(row, r.stdout + r.stderr)
    return row
  } finally { rmSync(dir, { recursive: true, force: true }) }
}
const DAYS = [['1', '2026-12-25'], ['2', '2026-12-26'], ['3', '2026-12-27']]

test('a finished game of the newest day with no stints yet is waiting, and the message says so', async () => {
  const r = await stintCheck(DAYS, { 1: [100, 90], 2: [100, 90] })
  assert.equal(r.ok, true)
  assert.equal(r.value, "0 of 4 team-games off (worst 0); 2 from the newest day wait for the night's stints")
})

test('planted: stints missing from an older day fail', async () => {
  const r = await stintCheck(DAYS, { 1: [100, 90], 3: [100, 90] })
  assert.equal(r.ok, false)
  assert.match(r.value, /^2 of 6 team-games off \(worst 100\)$/)
})

test('planted: a stint short on the newest day fails', async () => {
  assert.equal((await stintCheck(DAYS, { 1: [100, 90], 2: [100, 90], 3: [98, 90] })).ok, false)
})

test('planted: a finished season has nothing to wait for', async () => {
  assert.equal((await stintCheck(DAYS, { 1: [100, 90], 2: [100, 90] }, '2025-26')).ok, false)
})
