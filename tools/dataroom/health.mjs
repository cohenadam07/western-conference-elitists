#!/usr/bin/env node
// tools/dataroom/health.mjs — does the Data Room still add up (basketball, and college football's play ids)?
//
//   node tools/dataroom/health.mjs                       the two newest seasons, files from the release
//   node tools/dataroom/health.mjs --seasons 2010-11     any seasons
//   node tools/dataroom/health.mjs --dir out/parquet     files already on disk (nothing downloaded)
//   node tools/dataroom/health.mjs --out health.json     the results as JSON too
//
// Freshness (tools/savant-mcp/freshness.mjs) asks "is the newest row new enough". This asks the other
// question: are the rows right. Each check is one a person ran by hand on Nov 24, 2026 through
// savant_sql and found either clean or broken; here they run every day so a break is caught the
// morning after, not when an analysis comes out wrong.
//
//   hard  must hold, or the job fails (GitHub emails it): shots add up to the box score's attempts,
//         no player-game twice, two teams a game, every game id once and the same games as the box
//         scores (B10), assisted flags where built cover the made shots and add up to the assists (B51),
//         college football's play ids are text and no two plays share one (B397),
//         stints add up to the final score with five a side wherever the build says so (B48), college box
//         points add up to the score
//   soft  a ::warning:: with the number: known gaps we want to watch (blank columns in the season in
//         progress, games without stints, stint points in seasons built before stints_ok, college lineups)
//
// The files are the Parquet copies savant_sql reads (the "dataroom" release); the seasons come from
// public/dataroom/parquet.json.gz in the checkout. DuckDB only reads local files here.

import { execFileSync } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { DuckDBInstance } from '@duckdb/node-api'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const REPO = process.env.GITHUB_REPOSITORY || 'cohenadam07/western-conference-elitists'
const argv = process.argv.slice(2)
const flag = (n) => { const i = argv.indexOf(n); return i < 0 ? null : argv[i + 1] }
const dirGiven = flag('--dir')
const dir = dirGiven ? path.resolve(dirGiven) : mkdtempSync(path.join(os.tmpdir(), 'dataroom-health-'))
const manifest = JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public/dataroom/parquet.json.gz'))).toString('utf8'))

const TABLES = { nba: ['player_games', 'shots', 'coaching_stints', 'coaching_games', 'games'], cbb: ['games', 'player_games'] }
const seasonsOf = (key) => Object.keys((manifest.tables[key] || {}).seasons || {}).sort()
const want = flag('--seasons') ? flag('--seasons').split(',') : null
const pick = (sport) => want || seasonsOf(`${sport}.player_games`).slice(-2)

function file(sport, table, season) {
  const name = `${sport}-${table}-${season}.parquet`
  const f = path.join(dir, name)
  if (existsSync(f)) return f
  if (dirGiven || !seasonsOf(`${sport}.${table}`).includes(season)) return null
  const e = manifest.tables[`${sport}.${table}`].seasons[season]   // names its file (asset) since Dec 4 2026
  try { execFileSync('curl', ['-sSfL', '--retry', '3', '-m', '180', '-o', f, `https://github.com/${REPO}/releases/download/${e.release || 'dataroom'}/${e.asset || name}`], { stdio: 'pipe' }); return f } catch { return null }
}

const db = await DuckDBInstance.create(':memory:', { threads: '2', memory_limit: '2GB' })
const con = await db.connect()
const one = async (sql) => { const r = (await con.runAndReadAll(sql)).getRows()[0] || []; return r.map((v) => (typeof v === 'bigint' ? Number(v) : v)) }
const results = []
const add = (sport, season, name, kind, ok, value, limit, note = null) => results.push({ sport, season, name, kind, ok: !!ok, value, limit, ...(note ? { note } : {}) })
const pct = (a, b) => (b ? Math.round((1000 * a) / b) / 10 : null)
const q = (f) => `'${f.replace(/'/g, "''")}'`

for (const season of pick('nba')) {
  const [pg, sh, st, cg, gm] = TABLES.nba.map((t) => file('nba', t, season))
  const live = season === seasonsOf('nba.player_games').slice(-1)[0]
  if (!pg) { add('nba', season, 'player_games file', 'hard', false, 'missing', 'present'); continue }
  const [rows, dups, fga, nullPfd, nullBlka, games, lopsided] = await one(`SELECT count(*), count(*) - count(DISTINCT game_id || '|' || player_id), sum(fga), sum((pfd IS NULL)::INT), sum((blka IS NULL)::INT), count(DISTINCT game_id), (SELECT count(*) FROM (SELECT game_id FROM ${q(pg)} GROUP BY 1 HAVING count(DISTINCT team) <> 2)) FROM ${q(pg)}`)
  add('nba', season, 'no player-game twice', 'hard', dups === 0, dups, 0)
  add('nba', season, 'two teams in every game', 'hard', lopsided === 0, lopsided, 0)
  add('nba', season, 'fouls drawn filled', 'soft', nullPfd === 0, `${pct(rows - nullPfd, rows)}%`, '100%', live ? 'the season in progress is built from ESPN, whose box score has no fouls drawn' : null)
  add('nba', season, 'shots blocked-against filled', 'soft', nullBlka === 0, `${pct(rows - nullBlka, rows)}%`, '100%')
  if (sh) {
    const [shots, nullXy, nullAst, made, flagged, nullArea] = await one(`SELECT count(*), sum((x IS NULL OR y IS NULL)::INT), sum((assisted IS NULL AND made = 1)::INT), sum(made), sum(TRY_CAST(assisted AS INTEGER)), sum((area IS NULL OR range IS NULL)::INT) FROM ${q(sh)}`)
    const off = Math.abs(shots - fga)
    add('nba', season, 'shots add up to box-score attempts', 'hard', live ? off <= Math.max(25, 0.001 * fga) : off === 0, `${shots} shots, ${fga} attempts`, live ? 'within 0.1%' : 'equal')
    add('nba', season, 'shot locations filled', 'soft', nullXy <= 0.001 * shots, `${pct(shots - nullXy, shots)}%`, '99.9%')
    // B51 (Dec 2026): assisted comes from ESPN's play-by-play (pipeline/dataroom/nba_assisted.py, 2003-04 on), and from
    // ESPN directly in the season in progress. Where a season has been built with it (and always in the season in
    // progress), the flags must cover the made shots and add up to the box score's assists. A finished season
    // with none is only flagged soft: it has not been rebuilt yet, and nba_assisted.py refuses to build one
    // without them (no ESPN copy, or under 98% matched), so a rebuild can't drop them silently.
    if (season >= '2003-04' && (live || made - nullAst > 0)) {
      const [ast] = await one(`SELECT sum(ast) FROM ${q(pg)}`)
      add('nba', season, 'assisted flag on made shots', 'hard', made - nullAst >= 0.98 * made, `${pct(made - nullAst, made)}%`, '98%')
      add('nba', season, 'assisted flags add up to the box score\'s assists', 'hard', Math.abs(flagged - ast) <= 0.02 * ast, `${flagged} flags, ${ast} assists`, 'within 2%')
    } else add('nba', season, 'assisted flag on made shots', 'soft', nullAst === 0, `${pct(made - nullAst, made)}%`, '100%', season < '2003-04' ? 'none before 2003-04 (ESPN\'s 2002-03 play-by-play is incomplete)' : 'not rebuilt with the play-by-play join yet')
    // Hard (reviewer, Dec 8 2026): the NBA labels its own seasons (finished seasons at most 0.09% unlabelled, 2016-17),
    // and the season in progress is placed from ESPN's x, y by shot_areas.py.
    add('nba', season, 'shot area and range filled', 'hard', nullArea <= 0.001 * shots, `${pct(shots - nullArea, shots)}%`, '99.9%')
  } else add('nba', season, 'shots file', 'hard', false, 'missing', 'present')
  // B10 (Dec 2026): two games between the same teams on consecutive nights were joined to one ESPN id, so one
  // game id stood for both and nba.games lost a game. Every regular-season game id once, on one date, and the
  // same set of games as the box scores.
  if (gm) {
    // Anti-joins, not NOT IN: one NULL id in a NOT IN list makes every comparison unknown and hides every
    // missing game (reviewer, Dec 8 2026). A game with no id is its own failure.
    const [gGames, dupIds, onlyG, onlyP, noId] = await one(`WITH g AS (SELECT CAST(game_id AS VARCHAR) id, count(*) n, count(DISTINCT date) d FROM ${q(gm)} WHERE type = 'RS' AND game_id IS NOT NULL GROUP BY 1),
      p AS (SELECT DISTINCT CAST(game_id AS VARCHAR) id FROM ${q(pg)} WHERE game_id IS NOT NULL)
      SELECT (SELECT count(*) FROM g), (SELECT count(*) FROM g WHERE n > 1 OR d > 1),
        (SELECT count(*) FROM g WHERE NOT EXISTS (SELECT 1 FROM p WHERE p.id = g.id)), (SELECT count(*) FROM p WHERE NOT EXISTS (SELECT 1 FROM g WHERE g.id = p.id)),
        (SELECT count(*) FROM ${q(gm)} WHERE type = 'RS' AND game_id IS NULL)`)
    add('nba', season, 'every game has an id', 'hard', noId === 0, noId, 0)
    add('nba', season, 'every game id once, on one date', 'hard', dupIds === 0, dupIds, 0)
    add('nba', season, 'games equal the box scores\' games', 'hard', onlyG === 0 && onlyP === 0, `${gGames} games; ${onlyG} with no box score, ${onlyP} box-score games missing`, 'equal')
  } else add('nba', season, 'games file', 'hard', false, 'missing', 'present')
  if (st && cg) {
    const [rs, withStints] = await one(`SELECT count(DISTINCT g.gid), count(DISTINCT s.gid) FROM (SELECT DISTINCT gid FROM ${q(cg)} WHERE type = 'RS' AND gid IS NOT NULL AND pts > 0) g LEFT JOIN (SELECT DISTINCT gid FROM ${q(st)}) s USING (gid)`)
    add('nba', season, 'regular-season games with stints', 'soft', withStints >= 0.97 * rs, `${withStints} of ${rs}`, '97%')
    // B48 (Dec 2026): a team's on-court plus-minus (nba.player_game_onoff) is five times its margin only if its stints
    // add up to the final score with five named men a side. The build says which games do (coaching_games.stints_ok,
    // from Dec 2026): here, from the published files, every one of them must, and the season must not lose many
    // games to the flag.
    // A season built before stints_ok existed keeps the old soft count until it is rebuilt. That is decided by the
    // values, not the column: the Parquet writer keeps one schema per table, so once any season has stints_ok every
    // season has the column, all null where its build predates it (found by the wave 2 review: the check read
    // "null of 0" and "0 of 2634" on a season not yet rebuilt, which would have failed every day until a full rebuild).
    const [hasCol] = await one(`SELECT count(*) FROM (DESCRIBE SELECT * FROM ${q(cg)}) WHERE column_name = 'stints_ok'`)
    const [hasOk] = hasCol ? await one(`SELECT count(stints_ok) FROM ${q(cg)}`) : [0]
    if (hasOk) {
      // The stints go up once a night, after the last game (cloud_run.sh), the games table after every pass. So in the
      // season in progress a game of the newest day with no stints at all is waiting for that upload: counted in the
      // message, not held to its score yet. Any older day, or any stint that is there, still is (Dec 27 2026).
      const waits = live ? `(g.date = (SELECT max(date) FROM ${q(cg)}) AND s.pts IS NULL)` : 'false'
      const [whole, miss, worst, waiting, notFive, withStints] = await one(`WITH s AS (SELECT gid, home AS team, sum(pts_home) pts FROM ${q(st)} GROUP BY 1, 2 UNION ALL SELECT gid, away, sum(pts_away) FROM ${q(st)} GROUP BY 1, 2),
        g AS (SELECT gid, team, pts, date FROM ${q(cg)} WHERE stints_ok AND gid IS NOT NULL)
        SELECT count(*) FILTER (WHERE NOT ${waits}), count(*) FILTER (WHERE coalesce(s.pts, 0) <> g.pts AND NOT ${waits}),
          max(abs(g.pts - coalesce(s.pts, 0))) FILTER (WHERE NOT ${waits}), count(*) FILTER (WHERE ${waits}),
          (SELECT count(DISTINCT st.gid) FROM ${q(st)} st WHERE st.seconds > 0 AND st.gid IN (SELECT gid FROM g)
             AND (coalesce(list_aggregate(from_json(CAST(st.home5 AS VARCHAR), '["VARCHAR"]'), 'count'), 0) <> 5
               OR coalesce(list_aggregate(from_json(CAST(st.away5 AS VARCHAR), '["VARCHAR"]'), 'count'), 0) <> 5)),
          (SELECT count(*) FROM ${q(cg)} WHERE gid IN (SELECT DISTINCT gid FROM ${q(st)}))
        FROM g LEFT JOIN s USING (gid, team)`)
      add('nba', season, 'stint points equal the final score where stints_ok', 'hard', miss === 0, `${miss} of ${whole} team-games off (worst ${worst ?? 0})${waiting ? `; ${waiting} from the newest day wait for the night's stints` : ''}`, '0')
      add('nba', season, 'five named men a side where stints_ok', 'hard', notFive === 0, `${notFive} games`, '0')
      // measured Dec 2026: 98.9% of 2026-27's first games, 99.8% of 2025-26, 98.6% of 2016-17, 85.4% of 2004-05 (ESPN's
      // older play-by-play drops baskets); hard where ESPN's feed is good enough that a low share means our parser broke
      add('nba', season, 'team-games with stints that add up (stints_ok)', season >= '2016-17' ? 'hard' : 'soft', whole >= 0.95 * withStints, `${whole} of ${withStints}`, '95%', 'the rest have play-by-play ESPN left incomplete; they are labelled, not counted')
    } else {
      const [teamGames, exact, worst] = await one(`WITH s AS (SELECT gid, home AS team, sum(pts_home) pts FROM ${q(st)} GROUP BY 1, 2 UNION ALL SELECT gid, away, sum(pts_away) FROM ${q(st)} GROUP BY 1, 2) SELECT count(*), sum((s.pts = g.pts)::INT), max(abs(g.pts - s.pts)) FROM s JOIN ${q(cg)} g ON g.gid = s.gid AND g.team = s.team`)
      add('nba', season, 'stint points equal the final score', 'soft', exact >= 0.8 * teamGames, `${pct(exact, teamGames)}% of ${teamGames} team-games (worst miss ${worst})`, '80%', 'built before stints_ok (Dec 2026); the rest are short, usually by one point')
    }
  }
}

for (const season of pick('cbb')) {
  const [g, pg] = TABLES.cbb.map((t) => file('cbb', t, season))
  if (!g || !pg) { add('cbb', season, 'games and player_games files', 'hard', false, 'missing', 'present'); continue }
  const full = +season.slice(0, 4) >= 2025     // ESPN logs substitutions from Feb 2025
  const [games, box, pbp, lineup, d1] = await one(`SELECT count(*), sum(box_ok), sum(pbp_ok), sum(lineup_ok), sum((non_d1 = 0)::INT) FROM ${q(g)}`)
  add('cbb', season, 'box scores passing', 'soft', box >= 0.98 * games, `${pct(box, games)}%`, '98%')
  if (full) add('cbb', season, 'play-by-play passing', 'soft', pbp >= 0.95 * games, `${pct(pbp, games)}%`, '95%')
  if (full) add('cbb', season, 'lineups passing', 'soft', lineup >= 0.85 * games, `${pct(lineup, games)}%`, '85%')
  const [dups] = await one(`SELECT count(*) - count(DISTINCT gid || '|' || team_id || '|' || player_id) FROM ${q(pg)}`)
  add('cbb', season, 'no player-game twice', 'hard', dups === 0, dups, 0)
  const [teamGames, adds] = await one(`SELECT count(*), sum((pts = team_pts)::INT) FROM (SELECT gid, team_id, sum(pts) pts, max(team_pts) team_pts FROM ${q(pg)} GROUP BY 1, 2)`)
  add('cbb', season, 'box points add up to the score', 'hard', adds >= 0.99 * teamGames, `${pct(adds, teamGames)}% of ${teamGames} team-games`, '99%')
  const [both] = await one(`SELECT count(*) FROM ${q(g)} g WHERE non_d1 = 0 AND box_ok = 1 AND (SELECT count(DISTINCT team_id) FROM ${q(pg)} p WHERE p.gid = g.gid) = 2`)
  const [need] = await one(`SELECT count(*) FROM ${q(g)} WHERE non_d1 = 0 AND box_ok = 1`)
  add('cbb', season, 'both teams\' box score in D1 games', 'hard', both >= 0.99 * need, `${both} of ${need}`, '99%')
  void d1
}

// College football plays (B397, Dec 2026): ESPN's 18-digit play ids were stored as decimals, which rounds them, so two to
// four plays of a game shared one id and nothing here looked. Every id is text, and no play is there twice.
const cfbSeasons = seasonsOf('cfb.plays')
for (const season of want ? cfbSeasons.filter((s) => want.includes(s)) : cfbSeasons.slice(-2)) {
  const f = file('cfb', 'plays', season)
  if (!f) { add('cfb', season, 'plays file', 'hard', false, 'missing', 'present'); continue }
  const [rows, ids, type] = await one(`SELECT count(*), (SELECT count(*) FROM (SELECT DISTINCT game_id, play_id FROM ${q(f)})), (SELECT any_value(typeof(play_id)) FROM ${q(f)}) FROM ${q(f)}`)
  add('cfb', season, 'every play has its own id', 'hard', rows === ids, `${rows} plays, ${ids} ids`, 'equal')
  add('cfb', season, 'play ids are text', 'hard', type === 'VARCHAR', type, 'VARCHAR')
}

const hard = results.filter((r) => r.kind === 'hard' && !r.ok), soft = results.filter((r) => r.kind === 'soft' && !r.ok)
for (const r of results) console.log(`${r.ok ? 'ok  ' : r.kind === 'hard' ? 'FAIL' : 'warn'}  ${r.sport} ${r.season}  ${r.name}: ${r.value} (wants ${r.limit})${r.note ? ` — ${r.note}` : ''}`)
for (const r of soft) console.log(`::warning::Data Room health: ${r.sport} ${r.season} ${r.name}: ${r.value} (wants ${r.limit})`)
for (const r of hard) console.log(`::error::Data Room health: ${r.sport} ${r.season} ${r.name}: ${r.value} (wants ${r.limit})`)
console.log(`${results.length} checks: ${results.length - hard.length - soft.length} ok, ${soft.length} to watch, ${hard.length} failed`)
if (flag('--out')) writeFileSync(flag('--out'), JSON.stringify({ generated: new Date().toISOString(), results }, null, 1))
process.exit(hard.length ? 1 : 0)
