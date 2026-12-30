// Checks for the Dec 8 2026 bug squash, wave 2, on the JavaScript side (B47, B48). Each fails on the bug it
// is named for.
//
//   node --test tools/bug-squash/wave2.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import vm from 'node:vm'
import { DuckDBInstance } from '@duckdb/node-api'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')

function savantWW() {
  const ctx = { globalThis: {} }
  ctx.window = ctx.globalThis
  vm.createContext(ctx)
  vm.runInContext(readFileSync(path.join(ROOT, 'public/savant-ww.js'), 'utf8'), ctx)
  return ctx.globalThis.SavantWW
}

// A team-season of With/Without (public/bcs/ww/<team>-<season>.json.gz, schema 1) with two units: player 0
// and 1 together for 2 seconds and one possession (Wembanyama and Kornet, SAS 2026-27), player 0 without 1
// for 30 minutes.
const BOX = ['pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'ast', 'oreb', 'dreb', 'tov', 'stl', 'blk', 'pf', 'ra_a', 'ra_m', 'pnt_a', 'pnt_m', 'mid_a', 'mid_m']
const ON = ['poss', 'pts', 'fga', 'fgm', 'fg3a', 'fg3m', 'fta', 'ftm', 'oreb', 'dreb', 'tov']
const zero = (n) => Array(n).fill(0)
const line = (o) => ON.map((k) => o[k] || 0)
const mine = (o) => BOX.map((k) => o[k] || 0)
const DOC = {
  schema: 1, season: '2026-27', team: 'SAS', box: BOX, on: ON,
  players: [[1641705, 'Victor Wembanyama'], [1628436, 'Luke Kornet'], [1, 'A'], [2, 'B'], [3, 'C'], [4, 'D'], [5, 'E']],
  units: [
    [[0, 1, 2, 3, 4], 2, line({ poss: 1 }), line({ poss: 1, dreb: 0 }), [mine({ dreb: 1 }), zero(20), zero(20), zero(20), zero(20)]],
    [[0, 2, 3, 4, 5], 1800, line({ poss: 62, pts: 66, fga: 52, fgm: 25 }), line({ poss: 62, pts: 58, fga: 55, fgm: 22 }), [mine({ pts: 18, fga: 13, fgm: 7, dreb: 6 }), zero(20), zero(20), zero(20), zero(20)]],
  ],
  games: [['10-20', 'OKC', [[0, 1802, mine({ pts: 18 }), line({ poss: 63 }), line({ poss: 63 })]]]],
}

test('B47: under a minute together has no rates, not pace 720 and DRB% 100', () => {
  const WW = savantWW()
  const sp = WW.split(DOC, 1641705, [1628436], 'floor')
  assert.equal(sp.with.sec, 2)
  assert.equal(sp.with.never, true)
  for (const k of ['pace', 'drtg', 'net', 'reb75', 'pts75']) assert.equal(sp.rows.find((r) => r.key === k).with, null, k)
  assert.equal(sp.without.never, false)
  assert.ok(sp.rows.find((r) => r.key === 'pts75').without > 0)
})

test('B47: a minute or more together keeps its rates', () => {
  const WW = savantWW()
  const doc = structuredClone(DOC)
  doc.units[0][1] = 60
  const sp = WW.split(doc, 1641705, [1628436], 'floor')
  assert.equal(sp.with.never, false)
  assert.notEqual(sp.rows.find((r) => r.key === 'pace').with, null)
})

// B48: the Data Room health check against Parquet written here. One game, MIN-DEN; the stints add up to the
// final score with five a side, or a planted error does not.
async function parquet(dir, plant) {
  const db = await DuckDBInstance.create(':memory:')
  const con = await db.connect()
  const out = (t) => `'${path.join(dir, `nba-${t}-2026-27.parquet`)}'`
  const five = "'[1,2,3,4,5]'", four = "'[1,2,null,4,5]'"
  await con.run(`COPY (SELECT * FROM (VALUES ('0022600001', 101, 'MIN', 1, 1, 0, 0, 1), ('0022600001', 102, 'MIN', 1, 0, 0, 0, 0), ('0022600001', 201, 'DEN', 1, 1, 0, 0, 0), ('0022600001', 202, 'DEN', 1, 0, 0, 0, 0))
    t(game_id, player_id, team, fga, fgm, pfd, blka, ast)) TO ${out('player_games')} (FORMAT parquet)`)
  await con.run(`COPY (SELECT * FROM (VALUES (1, 1, 1, 1, 'Restricted Area', 'Less Than 8 ft.'), (2, 2, 0, NULL, 'Mid-Range', '8-16 ft.'), (3, 3, 1, 0, 'Restricted Area', 'Less Than 8 ft.'), (4, 4, 0, NULL, 'Mid-Range', '8-16 ft.'))
    t(x, y, made, assisted, area, range)) TO ${out('shots')} (FORMAT parquet)`)
  await con.run(`COPY (SELECT * FROM (VALUES ('0022600001', 'RS', '2026-11-01')) t(game_id, type, date)) TO ${out('games')} (FORMAT parquet)`)
  const minPts = plant === 'points' ? 50 : 51
  await con.run(`COPY (SELECT * FROM (VALUES ('9', 'MIN', 'DEN', 1440.0, ${five}, ${five}, 60, 61), ('9', 'MIN', 'DEN', 0.0, ${five}, ${five}, 1, 0), ('9', 'MIN', 'DEN', 1440.0, ${plant === 'four' ? four : five}, ${five}, ${minPts}, 62))
    t(gid, home, away, seconds, home5, away5, pts_home, pts_away)) TO ${out('coaching_stints')} (FORMAT parquet)`)
  const ok = plant === 'unbuilt' ? 'CAST(NULL AS BOOLEAN)' : 'true'
  await con.run(`COPY (SELECT * FROM (VALUES ('9', DATE '2026-11-01', 'RS', 'MIN', 112, ${ok}), ('9', DATE '2026-11-01', 'RS', 'DEN', 123, ${ok})) t(gid, date, type, team, pts, stints_ok)) TO ${out('coaching_games')} (FORMAT parquet)`)
}

function health(dir) {
  try {
    return { code: 0, out: execFileSync('node', [path.join(ROOT, 'tools/dataroom/health.mjs'), '--dir', dir, '--seasons', '2026-27'], { encoding: 'utf8' }) }
  } catch (e) {
    return { code: e.status, out: e.stdout }
  }
}

for (const [plant, name, want] of [[null, 'clean', /^ok {4}nba 2026-27 {2}stint points equal the final score where stints_ok: 0 of 2/m],
  ['points', 'a stint point short', /^FAIL {2}nba 2026-27 {2}stint points equal the final score where stints_ok: 1 of 2 team-games off/m],
  ['four', 'four named men', /^FAIL {2}nba 2026-27 {2}five named men a side where stints_ok: 1 games/m]]) {
  test(`B48: Data Room health, ${name}`, async () => {
    const dir = mkdtempSync(path.join(os.tmpdir(), 'bug-squash-2-'))
    try {
      await parquet(dir, plant)
      const r = health(dir)
      assert.match(r.out, want, r.out)
      assert.match(r.out, /team-games with stints that add up \(stints_ok\): 2 of 2/)
      if (plant) assert.equal(r.code, 1)
      else assert.doesNotMatch(r.out, /^FAIL .*stint/m)
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  })
}

// The Parquet writer keeps one schema per table, so a season built before stints_ok has the column, all null. It
// keeps the old soft check instead of failing (found by the wave 2 review: "null of 0", "0 of 2634").
test('B48: Data Room health, a season not rebuilt yet (stints_ok all null)', async () => {
  const dir = mkdtempSync(path.join(os.tmpdir(), 'bug-squash-2-'))
  try {
    await parquet(dir, 'unbuilt')
    const r = health(dir)
    assert.match(r.out, /stint points equal the final score: 100% of 2 team-games/, r.out)
    assert.doesNotMatch(r.out, /where stints_ok|\(stints_ok\)/)
    assert.doesNotMatch(r.out, /^FAIL .*stint/m)
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})
