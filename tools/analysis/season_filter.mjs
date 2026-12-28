// tools/analysis/season_filter.mjs — B06: a season filter that savant_sql silently ignored (api/_sql.js,
// DISABLED_OPTIMIZERS). Runs in check:savant.
//
//   node --test tools/analysis/season_filter.mjs                 # offline: three small season files
//   SQL_LIVE=1 node --test tools/analysis/season_filter.mjs      # also every Data Room table, off the release
//
// Offline, the engine's own view (viewSql) and setting run over three hive-partitioned files made here: the
// question from the B06 report must count one season, and the same question with the setting left out must
// not (the planted error). If a DuckDB upgrade ever fixes the bug, that second check says so instead of
// failing, and the setting can go.
//
// Live (SQL_LIVE=1, or out/parquet present for the local stand-in), through runSql: the B06 report's own
// query must give a player his 2026-27 shots and no others; and every table with more than one season,
// asked the shape that lost the filter about its newest and its oldest season, must come back with one
// season and the catalog's row count for it.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, mkdirSync, rmSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { DuckDBInstance } from '@duckdb/node-api'
import { engineSettings, viewSql } from '../../api/_sql.js'
import { ROOT, hasParquet, start } from './serve.mjs'

const num = (v) => (typeof v === 'bigint' ? Number(v) : v)

// The shape that lost the filter, for any table: a CTE over one season; another grouped over it (by any
// column) with a DISTINCT aggregate; a third read with ORDER BY ... LIMIT while scalar subqueries read the
// others. Without the DISTINCT aggregate, or the ORDER BY ... LIMIT, DuckDB kept the filter (measured).
export const shape = (rel, season, key) => `WITH x AS (SELECT CAST("${key}" AS VARCHAR) AS k, season FROM ${rel} WHERE season = '${season}'),
  w AS (SELECT k, count(*) AS n, string_agg(DISTINCT season, '/') AS s FROM x GROUP BY k),
  m AS (SELECT k, n FROM w)
SELECT (SELECT sum(n) FROM w) AS n_rows, (SELECT count(DISTINCT season) FROM x) AS n_seasons FROM m ORDER BY n DESC LIMIT 1`

// The B06 report's query (~/.wce-orch/savant-sql-season-filter-bug.md), word for word, with its check column.
export const reportFor = (player) => `WITH d AS (SELECT MAX(CAST(date AS DATE)) - INTERVAL 14 DAY AS cut FROM nba.shots WHERE season='2026-27'),
x AS (
  SELECT player_id, player, team, CAST(date AS DATE) > (SELECT cut FROM d) AS r,
    (zone='Restricted Area')::INT rim, (value=3)::INT three, (zone IN ('Mid-Range','In The Paint (Non-RA)'))::INT mid,
    (action ILIKE '%pull%' OR action ILIKE '%step back%' OR action ILIKE '%driving%')::INT selfc
  FROM nba.shots WHERE season='2026-27'
), w AS (
  SELECT player_id, any_value(player) player, string_agg(DISTINCT team,'/') team,
    COUNT(*) FILTER (WHERE r) n_r, COUNT(*) FILTER (WHERE NOT r) n_e,
    AVG(rim) FILTER (WHERE r) rim_r, AVG(rim) FILTER (WHERE NOT r) rim_e,
    AVG(three) FILTER (WHERE r) th_r, AVG(three) FILTER (WHERE NOT r) th_e,
    AVG(mid) FILTER (WHERE r) mid_r, AVG(mid) FILTER (WHERE NOT r) mid_e,
    AVG(selfc) FILTER (WHERE r) self_r, AVG(selfc) FILTER (WHERE NOT r) self_e
  FROM x GROUP BY player_id HAVING COUNT(*) FILTER (WHERE r) >= 60 AND COUNT(*) FILTER (WHERE NOT r) >= 120
), m AS (
  SELECT player, team, n_r, n_e, met, 100*(cur-prev) AS d,
    (cur-prev)/sqrt(((cur*n_r+prev*n_e)/(n_r+n_e))*(1-(cur*n_r+prev*n_e)/(n_r+n_e))*(1.0/n_r+1.0/n_e)) AS z
  FROM w, LATERAL (VALUES ('rim',rim_r,rim_e),('three',th_r,th_e),('mid',mid_r,mid_e),('self',self_r,self_e)) v(met,cur,prev)
  WHERE (cur*n_r+prev*n_e) > 0 AND (cur*n_r+prev*n_e) < (n_r+n_e)
)
SELECT player, team, met, n_r AS shots_last14, n_e AS shots_before, ROUND(d,1) AS diff_pts, ROUND(z,2) AS z, (SELECT COUNT(*) FROM m) AS tests,
  (SELECT n_r || '/' || n_e FROM w WHERE player='${player.replaceAll("'", "''")}') AS brooks_check
FROM m ORDER BY abs(z) DESC LIMIT 3`
export const REPORT = reportFor('Dillon Brooks')

// Whose shots the live run counts. The report lists a player only with 60 shots in the last 14 days and 120 before
// them, so Brooks dropped out when he missed ten days (Dec 26 2026) and the test crashed on an empty cell. This picks,
// by a plain query that never lost the filter, the player with the most shots who is in the report today, has shots in
// an earlier season too (or a lost filter would not show) and shares his name with nobody.
export const PICK = `SELECT any_value(player) AS player, count(*) AS n FROM nba.shots
WHERE season = '2026-27' AND player_id IN (SELECT player_id FROM nba.shots WHERE season < '2026-27')
  AND player IN (SELECT player FROM nba.shots GROUP BY player HAVING count(DISTINCT player_id) = 1)
GROUP BY player_id
HAVING count(*) FILTER (WHERE CAST(date AS DATE) > (SELECT max(CAST(date AS DATE)) - INTERVAL 14 DAY FROM nba.shots WHERE season = '2026-27')) >= 60
  AND count(*) FILTER (WHERE CAST(date AS DATE) <= (SELECT max(CAST(date AS DATE)) - INTERVAL 14 DAY FROM nba.shots WHERE season = '2026-27')) >= 120
ORDER BY n DESC, player LIMIT 1`

// What is wrong with the report's count of him, or null. An empty cell is a problem, never a pass.
export const countProblem = (player, cell, shots) => {
  const [nr, ne] = String(cell ?? '').split('/').map(Number)
  if (cell && nr + ne === shots) return null
  return `the report's count for ${player} is ${cell ?? 'empty'}, his 2026-27 shots ${shots}`
}

async function offline(withSetting) {
  const dir = mkdtempSync(path.join(tmpdir(), 'b06-'))
  try {
    const db = await DuckDBInstance.create(':memory:', { threads: '2' })
    const con = await db.connect()
    const seasons = ['2024-25', '2025-26', '2026-27']
    const files = []
    for (const [i, s] of seasons.entries()) {
      mkdirSync(path.join(dir, `season=${s}`))
      const f = path.join(dir, `season=${s}`, 'shots.parquet')
      files.push(f)
      // Three players; Brooks on a different team each season; more shots each season, so a lost filter shows.
      await con.run(`COPY (SELECT (r % 3) AS player_id, ['Dillon Brooks', 'A', 'B'][(r % 3) + 1] AS player,
          CASE WHEN r % 3 = 0 THEN ['MEM', 'HOU', 'PHX'][${i + 1}] ELSE 'X' END AS team,
          (DATE '${2024 + i}-10-20' + INTERVAL (r % 50) DAY)::DATE::VARCHAR AS date,
          ['Restricted Area', 'Mid-Range', 'Above the Break 3', 'Above the Break 3'][(r % 4) + 1] AS zone,
          CASE WHEN r % 4 >= 2 THEN 3 ELSE 2 END AS value, CASE r % 5 WHEN 0 THEN 'Pullup Jump Shot' ELSE 'Jump Shot' END AS action
        FROM range(${3000 + 1000 * i}) t(r)) TO '${f}' (FORMAT parquet, ROW_GROUP_SIZE 500)`)
    }
    // The engine's own planner settings, from the list api/_sql.js runs (not a copy): the ones that
    // need neither the network nor the lock. Deleting the setting there fails this test (reviewer, Dec 8).
    if (withSetting) {
      for (const st of engineSettings({ profile: path.join(dir, 'profile.json') })) {
        if (/http|profiling|allowed_paths|external_access|lock_configuration/.test(st)) continue
        await con.run(st)
      }
    }
    await con.run('CREATE SCHEMA nba')
    await con.run(viewSql('nba', 'shots', files.slice().reverse(), false))
    const rows = async (q) => (await con.runAndReadAll(q)).getRows().map((r) => r.map(num))
    const [[brooks]] = await rows("SELECT count(*) FROM nba.shots WHERE season = '2026-27' AND player = 'Dillon Brooks'")
    const report = (await rows(REPORT))[0]
    const [[nRows, nSeasons]] = await rows(shape('nba.shots', '2026-27', 'player_id'))
    const [[plain]] = await rows("SELECT count(*) FROM nba.shots WHERE season = '2026-27'")
    return { brooks, report, nRows, nSeasons, plain }
  } finally { rmSync(dir, { recursive: true, force: true }) }
}

test('B06 offline: the report\'s question counts one season, and so does the shape that lost the filter', async () => {
  const r = await offline(true)
  const [nr, ne] = r.report[8].split('/').map(Number)
  assert.equal(nr + ne, r.brooks, `Brooks's shots in the report's query (${r.report[8]}) are his 2026-27 shots (${r.brooks})`)
  assert.equal(r.nSeasons, 1)
  assert.equal(r.nRows, r.plain)
})

test('B06 offline, planted: without the setting DuckDB still loses the filter (or the setting can go)', async (t) => {
  const r = await offline(false)
  const [nr, ne] = r.report[8].split('/').map(Number)
  if (nr + ne === r.brooks && r.nSeasons === 1) {
    t.diagnostic('this DuckDB no longer drops the season filter: the disabled_optimizers setting in api/_sql.js can be retired')
    return
  }
  // The check above would have caught it: the same assertions fail on the engine as it was.
  assert.notEqual(nr + ne, r.brooks)
  assert.notEqual(r.nRows, r.plain)
})

test('the live run\'s player: one who is in the report today, and an empty count is a failure', async () => {
  const db = await DuckDBInstance.create(':memory:', { threads: '2' })
  const con = await db.connect()
  const rows = async (q) => (await con.runAndReadAll(q)).getRows().map((r) => r.map(num))
  await con.run('CREATE SCHEMA nba')
  // [id, name, season, days before the last day, shots]
  const has = [[1, 'Dillon Brooks', '2025-26', 300, 50], [1, 'Dillon Brooks', '2026-27', 20, 400], [1, 'Dillon Brooks', '2026-27', 9, 40],     // hurt: 40 in 14 days
    [2, "De'Aaron Fox", '2025-26', 300, 50], [2, "De'Aaron Fox", '2026-27', 20, 200], [2, "De'Aaron Fox", '2026-27', 0, 70],
    [3, 'A Rookie', '2026-27', 20, 300], [3, 'A Rookie', '2026-27', 0, 90]]                                                                 // no earlier season
  await con.run(`CREATE TABLE nba.shots AS ${has.map(([id, p, s, ago, n]) => `SELECT ${id} AS player_id, '${p.replaceAll("'", "''")}' AS player, 'X' AS team, '${s}' AS season,
    (DATE '2026-12-27' - ${ago})::VARCHAR AS date, CASE WHEN r % 3 = 0 THEN 'Restricted Area' ELSE 'Mid-Range' END AS zone, 2 AS value, 'Jump Shot' AS action FROM range(${n}) t(r)`).join(' UNION ALL ')}`)
  const [pick] = await rows(PICK)
  assert.deepEqual(pick, ["De'Aaron Fox", 270])
  assert.equal((await rows(reportFor(pick[0])))[0][8], '70/200')
  assert.equal(countProblem(pick[0], '70/200', 270), null)
  assert.equal((await rows(REPORT))[0][8], null)                                     // Brooks, as on Dec 26 2026
  assert.match(countProblem('Dillon Brooks', null, 440), /is empty/)
  assert.match(countProblem(pick[0], '70/250', 270), /70\/250/)                       // another season's shots in it
})

const LIVE = process.env.SQL_LIVE === '1' || hasParquet()
test('B06 live: every table, newest and oldest season, one season and the catalog\'s rows; the report\'s count of one player', { skip: LIVE ? false : 'set SQL_LIVE=1 (reads the release) or build out/parquet' }, async (t) => {
  const srv = process.env.SQL_LIVE === '1' ? null : await start()
  const S = await import('../../api/_sql.js')
  S.resetEngine()
  try {
    const [pick] = (await S.runSql(PICK, { wallMs: 60000 })).rows
    // The manifest the engine itself reads (the deployed one when live): the repo's copy runs ahead of the
    // deployment between a refresh and the next deploy batch, and its row counts with it.
    const m = process.env.SQL_LIVE === '1' ? await S.manifest() : JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public/dataroom/parquet.json.gz'))))
    const bad = []
    if (pick) {
      const report = await S.runSql(reportFor(pick[0]), { wallMs: 60000 })
      const p = countProblem(pick[0], report.rows[0]?.[8], Number(pick[1]))
      if (p) bad.push(p)
      t.diagnostic(`the report counted for ${pick[0]}: ${report.rows[0]?.[8]}`)
    } else t.diagnostic('nobody has 60 shots in the last 14 days and 120 before them yet: the report has no rows to count')
    let n = 0
    for (const [key, t] of Object.entries(m.tables)) {
      const seasons = Object.keys(t.seasons).sort()
      if (t.own_season || seasons.length < 2) continue
      for (const s of new Set([seasons[0], seasons[seasons.length - 1]])) {
        const r = await S.runSql(shape(key, s, t.columns[0][0]), { wallMs: 60000 })
        const [rows, ns] = r.rows[0] || [0, 0]
        n++
        if (Number(ns) !== 1 || Number(rows) !== t.seasons[s].rows) bad.push(`${key} ${s}: ${rows} rows over ${ns} seasons, catalog ${t.seasons[s].rows}`)
      }
    }
    t.diagnostic(`${n} table-seasons asked`)
    assert.deepEqual(bad, [], `${bad.length} problems over ${n} table-seasons and the report`)
  } finally { S.resetEngine(); await srv?.close() }
})
