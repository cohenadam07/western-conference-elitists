// tools/dataroom/analysis_tables.mjs — the analysis-only tables added Nov 2026
// (pipeline/dataroom/analysis_tables.mjs): nba.games, nba.player_game_onoff, nba.player_stats,
// cbb.player_seasons, cbb.player_stats, cbb.pro_links. Each is read the way parquet.mjs reads it and
// held to the files it is made from, so a table can't drift from what the pages and the connector show.
//
//   node --test tools/dataroom/analysis_tables.mjs

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { DuckDBInstance } from '@duckdb/node-api'
import { EXTRA } from '../../pipeline/dataroom/parquet_sources.mjs'
import { savantApiDir } from '../../pipeline/dataroom/analysis_tables.mjs'
import { inferKinds, writeSeason } from '../../pipeline/dataroom/parquet.mjs'
import { missingSeasons } from '../../api/_dataroom.js'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const gz = (rel) => JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public', rel))).toString('utf8'))
const objs = (t) => t.rows.map((r) => Object.fromEntries(t.columns.map((c, i) => [c, r[i]])))
const uniq = (rows, key) => new Set(rows.map(key)).size === rows.length
// the newest finished season the stints cover
const stintSeasons = await EXTRA['nba.player_game_onoff'].seasons()
const DONE = stintSeasons[stintSeasons.length - 2]
const LIVE = stintSeasons[stintSeasons.length - 1]

test('every new table is analysis-only, with a row, a note and definitions', () => {
  for (const k of ['nba.games', 'nba.player_game_onoff', 'nba.player_stats', 'cbb.player_seasons', 'cbb.player_stats', 'cbb.pro_links']) {
    const e = EXTRA[k]
    assert.ok(e && e.row && e.note && e.dictionary && typeof e.read === 'function', k)
    for (const [c, d] of Object.entries(e.dictionary)) assert.ok(d.definition && d.unit && d.source && d.first_season, `${k}.${c}`)
  }
})

test('nba.games: one row a game, both ids, the type, and the id the box-score tables use', async () => {
  const rows = objs(await EXTRA['nba.games'].read(DONE))
  assert.ok(uniq(rows, (r) => r.gid || r.nba_gid))
  const rs = rows.filter((r) => r.type === 'RS')
  assert.ok(rs.length >= 990 && rs.length <= 1230, `${rs.length} regular-season games`)
  assert.ok(rs.every((r) => r.game_id && r.game_id === r.nba_gid), 'a finished season joins on the NBA id')
  assert.ok(rows.filter((r) => r.type !== 'RS').every((r) => r.game_id === null), 'no box-score id for playoffs and the play-in')
  assert.ok(rows.some((r) => r.type === 'PO'))
  assert.ok(rows.every((r) => r.home && r.away && r.home !== r.away && r.home_pts > 0 && r.away_pts > 0))
  const live = objs(await EXTRA['nba.games'].read(LIVE))
  assert.ok(live.filter((r) => r.type === 'RS').every((r) => r.game_id === r.gid), 'the season in progress joins on ESPN\'s id')
  // a game on the schedule that was never played is not a game (2012-13 Celtics-Pacers)
  assert.equal(objs(await EXTRA['nba.games'].read('2012-13')).filter((r) => r.type === 'RS').length, 1229)
})

test('nba.player_game_onoff: the stints, summed; five on the floor; never more points than the final score', async () => {
  const rows = objs(await EXTRA['nba.player_game_onoff'].read(DONE))
  const games = new Map(objs(await EXTRA['nba.games'].read(DONE)).map((g) => [g.gid, g]))
  const st = gz(`bcs/data/stints/${DONE}.json.gz`)
  const ix = Object.fromEntries(st.columns.map((c, i) => [c, i]))
  assert.equal(new Set(rows.map((r) => r.gid)).size, new Set(st.rows.map((r) => r[ix.gid])).size, 'every stint game')
  const tg = new Map()
  for (const r of rows) { const k = `${r.gid}|${r.team}`; const t = tg.get(k) || { sec: 0, game: r.game_sec, pts: r.team_pts, team: r.team, gid: r.gid }; t.sec += r.sec_on; tg.set(k, t) }
  const five = [...tg.values()].filter((t) => Math.abs(t.sec - 5 * t.game) < 1).length
  assert.ok(five >= 0.99 * tg.size, `${five} of ${tg.size} team-games with exactly five on the floor`)
  let known = 0, over = 0
  for (const t of tg.values()) { const g = games.get(t.gid); if (!g) continue; known++; if (t.pts > (t.team === g.home ? g.home_pts : g.away_pts)) over++ }
  assert.ok(known >= 0.99 * tg.size, 'the stint games are in nba.games')
  assert.ok(over <= 0.002 * known, `${over} team-games with more stint points than the final score`)
  // one stint by hand: its points and possessions land on its ten players
  const s0 = st.rows[0], gid = s0[ix.gid], p = s0[ix.home5][0]
  const mine = st.rows.filter((r) => r[ix.gid] === gid && r[ix.home5].includes(p))
  const row = rows.find((r) => r.gid === gid && r.player_id === p)
  assert.equal(row.pts_for_on, mine.reduce((n, r) => n + r[ix.pts_home], 0))
  assert.equal(row.poss_def_on, mine.reduce((n, r) => n + r[ix.poss_away], 0))
  assert.equal(row.stints, mine.length)
  assert.equal(row.plus_minus_on, row.pts_for_on - row.pts_against_on)
})

test('nba.player_stats: every value and both percentiles are the season file\'s', async () => {
  const t = await EXTRA['nba.player_stats'].read(DONE)
  const rows = objs(t)
  assert.ok(uniq(rows, (r) => `${r.player_id}|${r.stat}`), 'one row per player and stat')
  const dist = await savantApiDir()
  const f = path.join(dist, `savant-api/basketball/v1/seasons/${DONE}.json`)
  const file = existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')) : JSON.parse(gunzipSync(readFileSync(`${f}.gz`)))
  const by = new Map(rows.map((r) => [`${r.player_id}|${r.stat}`, r]))
  let n = 0
  for (const p of file.players) {
    for (const [k, v] of Object.entries(p.m || {})) {
      if (v[0] == null) continue
      const r = by.get(`${p.id}|${k}`)
      assert.ok(r, `${p.name} ${k}`)
      assert.deepEqual([r.value, r.pct_league, r.pct_position], [v[0], v[1] ?? null, v[2] ?? null], `${p.name} ${k}`)
      assert.equal(r.low_sample, (p.low || []).includes(k), `${p.name} ${k} low sample`)
      n++
    }
  }
  assert.ok(n > 20000, `${n} cells compared`)
  assert.ok(rows.every((r) => r.pct_league === null || (r.pct_league >= 1 && r.pct_league <= 99)))
  // a pre-1996 player the NBA's index lacks keeps his own id, not a blank
  const old = objs(await EXTRA['nba.player_stats'].read('1995-96'))
  assert.ok(old.every((r) => r.player_id && r.player_id !== 'NaN') && uniq(old, (r) => `${r.player_id}|${r.stat}`))
})

test('cbb.player_seasons and cbb.player_stats: the season file, row for row', async () => {
  const seasons = await EXTRA['cbb.player_seasons'].seasons()
  const s = seasons[seasons.length - 2]
  const d = gz(`cbb/s/${s}.json.gz`)
  const C = Object.fromEntries(d.cols.map((c, i) => [c, i]))
  const ps = objs(await EXTRA['cbb.player_seasons'].read(s))
  assert.equal(ps.length, d.players.length)
  assert.ok(uniq(ps, (r) => r.player_id))
  assert.equal(ps.filter((r) => r.qualified).length, d.players.filter((p) => p[C.qual] === 1).length)
  assert.ok(ps.every((r) => r.team), 'every team has a name')
  // T-Rank's made-up ages (October 15, so .30 past a birthday) are not ages: null, and every other age is the file's
  const filed = new Map(d.players.map((p) => [String(p[C.id]), p[C.age] ?? null])), made = (a) => a !== null && Math.round(100 * a) % 100 === 30
  for (const r of ps) assert.equal(r.age, made(filed.get(r.player_id)) ? null : filed.get(r.player_id), `${r.player}'s age`)
  assert.ok(ps.filter((r) => made(filed.get(r.player_id))).length > 1000 && ps.filter((r) => r.age !== null).length > 800, `${s}: both kinds are there`)
  const stats = objs(await EXTRA['cbb.player_stats'].read(s))
  assert.ok(uniq(stats, (r) => `${r.player_id}|${r.stat}`))
  // Savant value is worked out from the file, which still holds the older one (public/savant-cbb.js withSeasonValue): held to the arithmetic here
  const older = d.values.value.r, val = stats.filter((r) => r.stat === 'value')
  d.values.value = { r: globalThis.SavantCBB.seasonValue(d).map((x) => x && x.total) }
  assert.ok(val.length > 3000 && val.filter((r) => r.raw !== older[d.players.findIndex((p) => String(p[C.id]) === r.player_id)]).length > 0.9 * val.length, 'the older number is gone')
  assert.ok(val.every((r) => r.adjusted === null && r.label === 'Savant value'))
  const at = new Map(d.players.map((p, i) => [String(p[C.id]), i]))
  for (const r of val.filter((_, i) => i % 37 === 0)) {
    const i = at.get(r.player_id), rate = Math.round(100 * (d.values.prtg.r[i] - (d.rparts.recruiting[i] || 0))) / 100
    assert.ok(Math.abs(r.raw - rate * (d.samples.poss_g || d.samples.poss)[i] / 100) < Math.max(6, Math.abs(r.raw) * 0.35), `${r.player}: ${r.raw} is not near his rate times his possessions`)
  }
  for (const r of stats.filter((_, i) => i % 97 === 0)) {
    const v = d.values[r.stat], i = at.get(r.player_id)
    assert.equal(r.raw, v.r[i] ?? null, `${r.player} ${r.stat} raw`)
    assert.equal(r.adjusted, (v.a || [])[i] ?? null, `${r.player} ${r.stat} adjusted`)
  }
  assert.deepEqual(new Set(stats.map((r) => r.stat)), new Set(Object.keys(d.values).filter((k) => d.values[k].r.some((x) => x != null) || (d.values[k].a || []).some((x) => x != null))))
})

// B398 (Dec 2026): unassisted makes are tracked from 2022-23 on, and the table gave every player of the eleven seasons
// before it a row reading 0.0. Every season: no row before the stat's first season, and no stat that is 0 for everyone.
test('cbb.player_stats: "not tracked" is no row, never a zero, in every season', async () => {
  const start = Object.fromEntries(gz('cbb/registry.json.gz').stats.map((s) => [s.key, s.start]))
  const seasons = await EXTRA['cbb.player_stats'].seasons()
  assert.ok(seasons.some((s) => s < '2022-23'), 'the seasons before play-by-play are covered')
  const early = [], zeros = []
  for (const s of seasons) {
    const n = {}, real = new Set()
    for (const r of objs(await EXTRA['cbb.player_stats'].read(s))) { n[r.stat] = (n[r.stat] || 0) + 1; if (r.raw || r.adjusted) real.add(r.stat) }
    for (const k of Object.keys(n)) {
      if (start[k] && s < start[k]) early.push(`${s} ${k}: ${n[k]} rows, tracked from ${start[k]}`)
      if (!real.has(k)) zeros.push(`${s} ${k}: ${n[k]} rows, all 0`)
    }
  }
  assert.deepEqual(early, [], 'no row before a stat\'s first season')
  assert.deepEqual(zeros, [], 'no stat that is 0 for every player')
  const first = objs(await EXTRA['cbb.player_stats'].read('2022-23')).filter((r) => r.stat === 'uast70')
  assert.ok(first.length > 4000 && first.some((r) => r.raw > 0), 'its first season still has it')
})

test('cbb.pro_links: one college player, one NBA player; the site\'s links all there; the match graded', async () => {
  const rows = objs(await EXTRA['cbb.pro_links'].read('all'))
  assert.ok(uniq(rows, (r) => r.cbb_player_id) && uniq(rows, (r) => r.nba_player_id))
  const site = gz('cbb/links.json.gz').nba
  for (const [c, n] of Object.entries(site)) assert.equal(rows.find((r) => r.cbb_player_id === c)?.nba_player_id, Number(n))
  const m = gz('dataroom/pro_links.json.gz')
  assert.equal(m.test.site_links_agree, m.test.site_links_found, 'every match that has a site link agrees with it')
  assert.ok(m.test.site_links_found >= 0.98 * m.test.site_links_in_reach, 'and nearly all of the site\'s links are found')
  assert.equal(rows.filter((r) => r.method === 'matched').length, Object.keys(m.links).length)
})

test('a season writes to Parquet and reads back the same', async () => {
  const t = await EXTRA['nba.games'].read(DONE)
  const con = await (await DuckDBInstance.create(':memory:')).connect()
  const out = path.join(mkdtempSync(path.join(os.tmpdir(), 'analysis-tables-')), 'g.parquet')
  const r = await writeSeason(con, { sport: 'nba', table: 'games', season: DONE, columns: t.columns, rows: t.rows, kinds: inferKinds(t.columns, t.rows), out, sort: EXTRA['nba.games'].sort })
  assert.equal(r.rows, t.rows.length)
})

test('a table\'s seasons say what is missing between the first and the last', () => {
  assert.equal(missingSeasons(['2009-10', '2010-11', '2013-14']), ' (not 2011-12, 2012-13)')
  assert.equal(missingSeasons(['2024', '2025', '2026']), '')
  assert.equal(missingSeasons(['all']), '')
})

// ---- International Savant (pipeline/dataroom/intl_tables.mjs): intl.games, player_games, player_seasons,
// player_stats, units, movers, each held to the public/intl/ files it is read from. Leagues and seasons come from
// the index, as the tables' own readers take them; the newest season any league lists is the one checked.
const INTL_KEYS = ['intl.games', 'intl.player_games', 'intl.player_seasons', 'intl.player_stats', 'intl.units', 'intl.movers']
const intlGz = (rel) => gz(`intl/${rel}.json.gz`)
const intlIndex = existsSync(path.join(ROOT, 'public/intl/index.json.gz')) ? intlGz('index') : null
const intlSeason = intlIndex ? (await EXTRA['intl.player_seasons'].seasons()).slice(-1)[0] : null
const intlLeagues = intlIndex ? intlIndex.leagues.filter((L) => (L.seasons || []).some((s) => s.season === intlSeason) && existsSync(path.join(ROOT, `public/intl/${L.key}/${intlSeason}/players.json.gz`))) : []
const skipIntl = !intlSeason && 'public/intl has no league-season yet'

test('intl: six analysis-only tables, every column defined (what, unit, source, first season), typed where a type could drift', { skip: skipIntl }, async () => {
  for (const k of INTL_KEYS) {
    const e = EXTRA[k]
    assert.ok(e && e.row && e.note && e.types && typeof e.read === 'function', k)
    const ss = await e.seasons()
    if (!ss.length) continue                                   // intl.units before any team file has lineups
    const t = await e.read(ss[ss.length - 1])
    for (const c of t.columns) {
      const d = e.dictionary[c]
      assert.ok(d && d.definition && d.unit && d.source && d.first_season, `${k}.${c} has no full definition`)
    }
    // the page's privacy line: no birthdate, no image, no coordinates, no raw event rows
    assert.ok(!t.columns.some((c) => /birth|bdate|dob|img|image|photo|^x$|^y$|event|play_id|shot_id/i.test(c)), `${k}: ${t.columns.join(', ')}`)
  }
})

test('intl.games: one row a game, every league\'s games file, both clubs named', { skip: skipIntl }, async () => {
  const rows = objs(await EXTRA['intl.games'].read(intlSeason))
  assert.ok(uniq(rows, (r) => `${r.league}|${r.game_id}`))
  for (const L of intlLeagues) {
    const g = intlGz(`${L.key}/${intlSeason}/games`)
    assert.equal(rows.filter((r) => r.league === L.key).length, g.games.length, L.key)
  }
  assert.ok(rows.every((r) => r.home && r.away && r.home !== r.away && r.home_name && r.away_name && r.date))
})

test('intl.player_games: every team\'s points add up to the final score; every game is in intl.games; games played match', { skip: skipIntl }, async () => {
  const pg = objs(await EXTRA['intl.player_games'].read(intlSeason))
  const games = objs(await EXTRA['intl.games'].read(intlSeason))
  assert.ok(uniq(pg, (r) => `${r.league}|${r.game_id}|${r.player_id}`), 'one row a player-game')
  const sum = new Map()
  for (const r of pg) { const k = `${r.league}|${r.game_id}|${r.team}`; sum.set(k, (sum.get(k) || 0) + r.pts) }
  let n = 0
  for (const g of games) for (const [t, p] of [[g.home, g.home_pts], [g.away, g.away_pts]]) { if (sum.has(`${g.league}|${g.game_id}|${t}`)) { n++; assert.equal(sum.get(`${g.league}|${g.game_id}|${t}`), p, `${g.league} ${g.game_id} ${t}`) } }
  assert.ok(n >= 0.99 * 2 * games.length, `${n} of ${2 * games.length} team-games have box lines`)
  const ids = new Set(games.map((g) => `${g.league}|${g.game_id}`))
  assert.ok(pg.every((r) => ids.has(`${r.league}|${r.game_id}`)))
  const ps = objs(await EXTRA['intl.player_seasons'].read(intlSeason))
  const gp = new Map()
  for (const r of pg) gp.set(`${r.league}|${r.player_id}`, (gp.get(`${r.league}|${r.player_id}`) || 0) + 1)
  assert.ok(ps.filter((p) => gp.get(`${p.league}|${p.player_id}`) === p.gp).length >= 0.99 * ps.length, 'games played equal the log rows')
})

test('intl.player_seasons and intl.player_stats: the players file, row for row and cell for cell', { skip: skipIntl }, async () => {
  const ps = objs(await EXTRA['intl.player_seasons'].read(intlSeason))
  const st = objs(await EXTRA['intl.player_stats'].read(intlSeason))
  assert.ok(uniq(ps, (r) => `${r.league}|${r.player_id}`))
  assert.ok(uniq(st, (r) => `${r.league}|${r.player_id}|${r.stat}`))
  const by = new Map(st.map((r) => [`${r.league}|${r.player_id}|${r.stat}`, r]))
  let cells = 0
  for (const L of intlLeagues) {
    const d = intlGz(`${L.key}/${intlSeason}/players`)
    const mine = ps.filter((r) => r.league === L.key)
    assert.equal(mine.length, d.players.length, L.key)
    const row = L.seasons.find((s) => s.season === intlSeason)
    if (row.qualified != null) assert.equal(mine.filter((r) => r.qualified).length, row.qualified, `${L.key} qualified`)
    for (const p of d.players.filter((_, i) => i % 7 === 0)) {
      d.stats.forEach((k, i) => {
        const r = by.get(`${L.key}|${p.id}|${k}`)
        const v = (a) => (typeof a?.[i] === 'number' ? a[i] : null)
        if (d.tracked[k] === false || (v(p.raw) === null && v(p.adj) === null && v(p.gt) === null)) return assert.equal(r, undefined, `${p.name} ${k}: no row when not tracked or empty`)
        assert.deepEqual([r.raw, r.adjusted, r.with_garbage, r.sample, r.pct_pos, r.pct_all], [v(p.raw), v(p.adj), v(p.gt), v(p.n), v(p.pc.pos), v(p.pc.all)], `${p.name} ${k}`)
        cells++
      })
    }
  }
  assert.ok(cells > 1000, `${cells} cells compared`)
  assert.ok(st.every((r) => r.pct_pos === null || (r.pct_pos >= 0 && r.pct_pos <= 100)))
  assert.ok(st.every((r) => r.pct_pos === null || r.pct_pos_pool), 'every position percentile names its pool')
  assert.ok(ps.every((r) => r.age === null || (r.age > 10 && r.age < 50)), 'ages, never birthdates')
})

test('intl.units: ids in the players file\'s form, one row a unit, sizes right; bare ids from the lineup build are mapped', { skip: skipIntl }, async () => {
  const ss = await EXTRA['intl.units'].seasons()
  if (ss.includes(intlSeason)) {
    const rows = objs(await EXTRA['intl.units'].read(intlSeason))
    const known = new Set(objs(await EXTRA['intl.player_seasons'].read(intlSeason)).map((p) => p.player_id))
    assert.ok(uniq(rows, (r) => `${r.league}|${r.team}|${r.unit_id}`))
    const unknown = new Map()
    let slots = 0
    for (const r of rows) {
      const ids = [r.p1, r.p2, r.p3, r.p4, r.p5].filter(Boolean)
      assert.equal(ids.length, r.size)
      assert.ok(ids.every((x) => /^[a-z]+/.test(x)), `${r.league} ${r.team} ${r.unit_id}: every id in the players file's form`)
      for (const x of ids) { slots++; if (!known.has(x)) unknown.set(`${r.league} ${r.team} ${x}`, (unknown.get(`${r.league} ${r.team} ${x}`) || 0) + 1) }
    }
    // A man the lineup build saw on the floor but the box never credited (2026-27 EuroCup BOS 015182, Dec 2026) is
    // the build's to explain, not this table's: named here, held to a sliver of the slots.
    if (unknown.size) console.log(`  intl.units ${intlSeason}: ids with no player-season row: ${[...unknown].map(([k, n]) => `${k} (${n} units)`).join('; ')}`)
    assert.ok([...unknown.values()].reduce((a, b) => a + b, 0) <= 0.005 * slots, `${unknown.size} unknown ids in ${slots} unit slots`)
  }
  // a fixture: one team file whose lineups carry bare EuroLeague codes, as pipeline/intl/lineups.py writes them
  const L = intlLeagues[0]
  const dir = mkdtempSync(path.join(os.tmpdir(), 'intl-units-'))
  const { mkdirSync, writeFileSync } = await import('node:fs')
  const { gzipSync } = await import('node:zlib')
  const put = (rel, obj) => { mkdirSync(path.dirname(path.join(dir, rel)), { recursive: true }); writeFileSync(path.join(dir, `${rel}.json.gz`), gzipSync(JSON.stringify(obj))) }
  const players = intlGz(`${L.key}/${intlSeason}/players`)
  const team = players.players[0].team
  const five = players.players.filter((p) => p.team === team).slice(0, 5).map((p) => p.id)
  put('index', { ...intlIndex, leagues: [L] })
  put(`${L.key}/${intlSeason}/players`, players)
  put(`${L.key}/${intlSeason}/teams`, intlGz(`${L.key}/${intlSeason}/teams`))
  put(`${L.key}/${intlSeason}/team/${team}`, { team, lineups: { cols: ['ids', 'poss', 'oposs', 'min', 'gp', 'ortg', 'drtg', 'net', 'adj', 'est'], k: { 5: 843, 2: 1221 }, lineups: { 5: [[five.map((x) => x.replace(/^[a-z]+/, '')), 50, 51, 30.5, 4, 110, 100, 10, 8.5, 2.1]], 2: [[five.slice(0, 2), 200, 199, 100, 9, 112.5, 104, 8.5, 7, 3.3]] } } })
  const was = process.env.INTL_PUBLIC
  process.env.INTL_PUBLIC = dir
  try {
    assert.deepEqual(await EXTRA['intl.units'].seasons(), [intlSeason])
    const u = objs(await EXTRA['intl.units'].read(intlSeason))
    assert.equal(u.length, 2)
    const f = u.find((r) => r.size === 5)
    assert.deepEqual([f.p1, f.p2, f.p3, f.p4, f.p5], five.slice().sort())
    assert.deepEqual([f.poss, f.opp_poss, f.net_luck_adj, f.net_est, f.k], [50, 51, 8.5, 2.1, 843])
  } finally { if (was === undefined) delete process.env.INTL_PUBLIC; else process.env.INTL_PUBLIC = was }
})

test('intl.movers: one row a side-season, the movers file\'s every side', { skip: skipIntl || (!existsSync(path.join(ROOT, 'public/intl/movers.json.gz')) && 'no movers file') }, async () => {
  const m = intlGz('movers')
  const rows = objs(await EXTRA['intl.movers'].read('all'))
  assert.equal(rows.length, m.players.reduce((n, p) => n + Object.values(p.sides).reduce((a, s) => a + s.length, 0), 0))
  assert.ok(uniq(rows, (r) => `${r.player_id}|${r.league}|${r.season}|${r.team}`))
  assert.ok(rows.every((r) => r.season && r.league))
})

test('intl: a season writes to Parquet with its stated types and reads back the same', { skip: skipIntl }, async () => {
  const con = await (await DuckDBInstance.create(':memory:')).connect()
  for (const k of ['intl.player_games', 'intl.player_stats']) {
    const e = EXTRA[k]
    const t = await e.read(intlSeason)
    const kinds = { ...inferKinds(t.columns, t.rows), ...e.types }
    const out = path.join(mkdtempSync(path.join(os.tmpdir(), 'intl-parquet-')), 't.parquet')
    const r = await writeSeason(con, { sport: 'intl', table: k.split('.')[1], season: intlSeason, columns: t.columns, rows: t.rows, kinds, out, sort: e.sort })
    assert.equal(r.rows, t.rows.length)
  }
})
