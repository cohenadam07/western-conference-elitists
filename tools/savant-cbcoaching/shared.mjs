// CBB Coaching Savant against CBB Savant: every stat the two pages share.
//
//   node --test tools/savant-cbcoaching/shared.mjs        (npm run check:savant-cbcoaching-shared)
//
// A coach page and a College Savant team page can show the same team-season. Where they show a stat under
// the same name it must be the same number; where the two sites measure different things the Coaching
// page must use a different name and say, in the stat's explainer, how it differs. Oklahoma 2025-26 is
// why this exists (Nov 6 2026): after-timeout offense 1.16 against 1.171 and clutch net -20.8 against
// -18.5, both under one name. Later that day Adam chose one after-timeout count for both pages (the team's
// own timeouts, first action a shot or a turnover) under one name, After own timeouts.
//
// Compared: every team-season one head coach ran from start to finish (an interim's games are not the
// team's), in every completed season both sites publish: every figure must match. The season in progress is
// compared team by team where both sites hold the same games, and fails only on broad disagreement (its test
// says why).
//
// A season whose coach list leaves games with no coach is neither: one card, and not the team's whole season. Only the
// ones pinned in PART_COACHED are let through, and there the record is still checked: his games and the games with no
// coach must add up to College Savant's. Any other such season fails.
//
// No network, no keys. Reads public/cbcs/ and public/cbb/ as published.

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const gz = (p) => (existsSync(p) ? JSON.parse(gunzipSync(readFileSync(p)).toString('utf8')) : null)
const CB = (rel) => gz(path.join(ROOT, 'public', 'cbcs', rel + '.gz'))
const CS = (rel) => gz(path.join(ROOT, 'public', 'cbb', rel + '.gz'))

const index = CB('index.json')
const stats = new Map(index.stats.map((s) => [s.key, s]))
const through = index.meta.through

// (season, team) -> the coach rows for it
const rows = new Map()
for (const c of index.coaches) {
  const p = CB(`c/${c.id}.json`)
  if (!p) continue
  for (const s of p.seasons) {
    const k = `${s.season}|${s.team}`
    if (!rows.has(k)) rows.set(k, [])
    rows.get(k).push({ coach: c.id, row: s })
  }
}

const ppp = (x) => (x && x[0] ? x[1] / x[0] : null)
// Coaching key -> College Savant's figure for the team-season, and how close the two must be: College
// Savant's team table rounds to one decimal; its play context publishes counts, so those are exact.
const SAME = [
  ['net', 'Net rating', (t) => t.net, 0.05],
  ['ortg', 'Offense', (t) => t.adjo, 0.05],
  ['drtg', 'Defense', (t) => t.adjd, 0.05],
  ['pace', 'Pace', (t) => t.tempo, 0.05],
  ['tov_pct', 'TOV%', (t) => t.tov, 0.05],
  ['o_tov', 'TOV% allowed', (t) => t.otov, 0.05],
  ['orb_pct', 'Reb% (offense)', (t) => t.orb, 0.05],
  ['drb_pct', 'Reb% (defense)', (t) => t.drb, 0.05],
  ['ftr', 'FT rate', (t) => t.ftr, 0.05],
  ['o_ftr', 'FT rate allowed', (t) => t.oftr, 0.05],
  ['o_efg', 'eFG% allowed', (t) => t.oefg, 0.05],
  ['rim', 'Rim', (t) => t.rim, 0.05],
  ['o_rim', 'Rim allowed', (t) => t.orim, 0.05],
  ['clutch_net', 'Clutch net', (t, c) => (c && c.clutch.own[0] && c.clutch.opp[0] ? 100 * (ppp(c.clutch.own) - ppp(c.clutch.opp)) : null), 0.001],
  ['ppp_stl', 'After a steal (PPP)', (t, c) => (c ? ppp(c.starts.own.steal) : null), 0.0001],
  ['ato', 'After own timeouts', (t, c) => (c ? ppp(c.ato) : null), 0.0001],
  ['ppp_dreb', 'After a defensive rebound (PPP)', (t, c) => (c ? ppp(c.starts.own.dreb) : null), 0.0001],
]
// Coaching keys that measure something College Savant measures differently: [key, College Savant's name]
const DIFFERENT = [
  ['mid', 'Mid'],
  ['o_mid', 'Mid'],
  ['fg3r', 'Three'],
  ['o_fg3r', 'Three'],
  ['ppp_made', 'After a made basket'],
  ['trans', 'How often they run'],
  ['o_trans', 'Transition defense'],
  ['early', 'Early shots (estimated)'],
  ['winpct', 'W–L'],
]

const seasons = index.meta.seasons.filter((s) => CS(`teams/${s}.json`))
const live = index.meta.current || seasons[seasons.length - 1]

// Seasons one coach worked only part of, whose other games the coach list leaves with no coach. Will Wade served a
// ten-game NCAA suspension to open McNeese's 2023-24, and no source we read names the coach of each of those games.
const PART_COACHED = new Map([['2023-24|2377', 'Will Wade was suspended for the first ten games']])

// The conference record: ESPN's standings' on both sites, or not tracked on both. The one exception is counted from the
// games here, because the standings leave the team out; College Savant shows no record for it.
const CONF_FROM = '2013-14'          // the coaching page has none before it
const CONF_COUNTED = new Set(['2021-22|28'])
function confRecord({ season, team, coach, row, t, games, gcol }) {
  const text = (w, l) => (w == null ? 'not tracked' : `${w}-${l}`), at = `${season} ${t.name} (${coach}): conference record`
  if (row.conf_src !== 'games') return (row.cw ?? null) === (t.cw ?? null) && (row.cl ?? null) === (t.cl ?? null) ? [] : [`${at} ${text(row.cw, row.cl)} here, ${text(t.cw, t.cl)} on College Savant`]
  const bad = []
  if (!CONF_COUNTED.has(`${season}|${team}`)) bad.push(`${at} is counted from games, and it is not in CONF_COUNTED`)
  if (t.cw != null) bad.push(`${at} is counted from games, but College Savant has the standings' ${text(t.cw, t.cl)}`)
  const w = wl(games.rows.filter((r) => r[gcol.team] === team && r[gcol.conf]).map((r) => ({ pts: r[gcol.pts], opp: r[gcol.opp_pts] })))
  if (w.w !== row.cw || w.l !== row.cl) bad.push(`${at} ${text(row.cw, row.cl)}, but its conference games make ${w.text}`)
  return bad
}
const byCol = (f) => Object.fromEntries(f.cols.map((c, i) => [c, i]))
const wl = (list) => { const w = list.filter((g) => g.pts > g.opp).length; return { w, l: list.length - w, text: `${w}-${list.length - w}` } }

// A team's D1 games the coach list leaves with no coach: the opponent's side is there, this team's is not.
// Results from the opponent's row, turned round.
function noCoach(games, gcol, team, T) {
  const his = new Set(), theirs = []
  for (const r of games.rows) {
    if (r[gcol.team] === team) his.add(r[gcol.gid])
    else if (r[gcol.opp] === team && T.has(r[gcol.team])) theirs.push(r)
  }
  return theirs.filter((r) => !his.has(r[gcol.gid])).map((r) => ({ gid: r[gcol.gid], pts: r[gcol.opp_pts], opp: r[gcol.pts] }))
}

// A pinned season: his games plus the games with no coach are College Savant's season, in the D1 record and in the
// count of every game. all: College Savant's games file. Returns what is wrong, and the line to print.
function splitAddsUp({ season, team, coach, row, t, games, gcol, T, open, all }) {
  const bad = [], at = `${season} ${t.name} (${coach})`
  const mine = games.rows.filter((r) => r[gcol.team] === team)
  const his = wl(mine.filter((r) => T.has(r[gcol.opp])).map((r) => ({ pts: r[gcol.pts], opp: r[gcol.opp_pts] }))), none = wl(open)
  if (his.w + none.w !== t.w || his.l + none.l !== t.l) bad.push(`${at}: ${his.text} against D1 opponents plus ${none.text} with no coach here, ${t.w}-${t.l} on College Savant`)
  // his card is his games
  if (row.g !== mine.length) bad.push(`${at}: his card says ${row.g} games, the games table has ${mine.length}`)
  // every game, non-D1 opponents too: each one on College Savant is his or has no coach, and the counts add up
  const c = byCol(all), full = all.rows.filter((r) => r[c.home] === team || r[c.away] === team)
  const ids = new Set(mine.map((r) => r[gcol.gid])), rest = full.filter((r) => !ids.has(r[c.gid]))
  if (mine.length + rest.length !== full.length) bad.push(`${at}: ${mine.length} games of his plus ${rest.length} with no coach, ${full.length} on College Savant`)
  // the same games have no coach by either site's list, with the same results
  const res = (l) => l.map((g) => `${g.gid} ${g.pts}-${g.opp}`).sort()
  const d1 = rest.filter((r) => !r[c.non_d1]).map((r) => (r[c.home] === team ? { gid: r[c.gid], pts: r[c.home_pts], opp: r[c.away_pts] } : { gid: r[c.gid], pts: r[c.away_pts], opp: r[c.home_pts] }))
  if (res(d1).join() !== res(open).join()) bad.push(`${at}: the D1 games with no coach are not the same on both sites (${open.length} here, ${d1.length} on College Savant)`)
  return { bad, note: `${at}: ${PART_COACHED.get(`${season}|${team}`)}. His ${his.text} plus ${none.text} with no coach is College Savant's ${t.w}-${t.l}; ${mine.length} games plus ${rest.length} is ${full.length}. Not compared, because they cover his games only: ${SAME.map(([key]) => stats.get(key)?.label ?? key).join(', ')}` }
}

const published = {
  rows,
  teams: (season) => CS(`teams/${season}.json`).teams,
  games: (season) => CB(`data/games/${season}.json`),
  all: (season) => CS(`games/${season}.json`),
  ctx: (season, team) => CS(`ctx/${season}/${team}.json`),
}

function compareSeason(season, sameGames = false, src = published) {
  const T = new Map(src.teams(season).map((t) => [t.id, t]))
  const games = src.games(season)
  const gcol = games ? byCol(games) : null
  const out = { n: 0, bad: [], skipped: 0, notes: [] }
  for (const [k, list] of src.rows) {
    const [s, team] = k.split('|')
    if (s !== season || !T.has(team) || list.length !== 1) continue
    const { coach, row } = list[0]
    const t = T.get(team)
    // the season in progress: compare a team only where both sites hold the same games (a refresh can land
    // while a night's late games are still being played, so one site has a game the other does not yet)
    if (sameGames) {
      const pos = CS(`pos/${season}/${team}.json`)
      const theirs = new Set((pos?.rows || []).map((r) => r[0]))
      const ours = new Set(games.rows.filter((r) => r[gcol.team] === team).map((r) => r[gcol.gid]))
      if (theirs.size !== ours.size || [...ours].some((g) => !theirs.has(g))) { out.skipped++; continue }
    }
    const open = games && !sameGames ? noCoach(games, gcol, team, T) : []
    if (open.length && PART_COACHED.has(k)) {
      const r = splitAddsUp({ season, team, coach, row, t, games, gcol, T, open, all: src.all(season) })
      out.n += 4
      out.bad.push(...r.bad)
      out.notes.push(r.note)
      continue
    }
    if (open.length) out.bad.push(`${season} ${t.name} (${coach}): the coach list leaves ${open.length} of its D1 games with no coach, and it is not in PART_COACHED`)
    const ctx = src.ctx(season, team)
    const c = ctx && ctx.pbp ? ctx : null
    for (const [key, name, f, tol] of SAME) {
      const v = row.values[key]?.[0]
      const w = f(t, c)
      if (v == null || w == null) continue
      out.n++
      if (Math.abs(v - w) > tol + 1e-6) out.bad.push(`${season} ${t.name} (${coach}): ${stats.get(key).label} ${v} here, College Savant's ${name} ${w}`)
    }
    if (games && !sameGames && season >= CONF_FROM) { out.n++; out.bad.push(...confRecord({ season, team, coach, row, t, games, gcol })) }
    // the record: College Savant's team pages count D1-against-D1 games; the coach's, every game
    if (games) {
      const mine = games.rows.filter((r) => r[gcol.team] === team && T.has(r[gcol.opp]))
      const w = mine.filter((r) => r[gcol.pts] > r[gcol.opp_pts]).length
      const l = mine.length - w
      out.n++
      if (w !== t.w || l !== t.l) out.bad.push(`${season} ${t.name} (${coach}): ${w}-${l} against D1 opponents here, ${t.w}-${t.l} on College Savant`)
    }
  }
  return out
}

test('every shared stat says the same number on both pages, for every team one coach ran all season', (t) => {
  let n = 0
  const bad = []
  for (const season of seasons.filter((s) => s !== live)) {
    const r = compareSeason(season)
    n += r.n
    bad.push(...r.bad)
    for (const note of r.notes) t.diagnostic(`part of a season: ${note}`)
  }
  t.diagnostic(`${n.toLocaleString()} figures compared across ${seasons.length - 1} completed seasons`)
  assert.ok(n > 50000, `only ${n} figures compared: the files did not load`)
  assert.deepEqual(bad.slice(0, 25), [], `${bad.length} shared figures disagree`)
})

// Made-up seasons, one per direction. Team 2377 (the pinned McNeese id) plays two D1 games under coach-a and one with no
// coach; team 9 is the same season under an id that is not pinned. The scores are made up.
function madeUp({ team = '2377', record = [2, 1], g = 2, wrong = false, drop = false } = {}) {
  const cols = ['gid', 'team', 'coach', 'opp', 'pts', 'opp_pts']
  const game = (gid, a, ca, b, cb, x, y) => [[gid, a, ca, b, x, y], [gid, b, cb, a, y, x]]
  const list = [...game('g1', team, 'coach-a', '1', 'coach-b', 70, 60), ...game('g2', team, 'coach-a', '1', 'coach-b', 80, 60), ...game('g3', team, null, '1', 'coach-b', wrong ? 50 : 65, 75).slice(drop ? 2 : 1)]
  return {
    rows: new Map([[`2023-24|${team}`, [{ coach: 'coach-a', row: { g, values: { net: [12, 2] } } }]]]),
    teams: () => [{ id: team, name: 'Made-up', w: record[0], l: record[1], net: 5 }, { id: '1', name: 'Other', w: 1, l: 2 }],
    games: () => ({ cols, rows: list }),
    all: () => ({ cols: ['gid', 'home', 'away', 'home_pts', 'away_pts', 'non_d1'], rows: [['g1', team, '1', 70, 60, 0], ['g2', '1', team, 60, 80, 0], ['g3', team, '1', 65, 75, 0]] }),
    ctx: () => null,
  }
}

test('a pinned part-coached season passes on its split record, and is printed', () => {
  const r = compareSeason('2023-24', false, madeUp())
  assert.deepEqual(r.bad, [])
  assert.equal(r.notes.length, 1)
  assert.match(r.notes[0], /His 2-0 plus 0-1 with no coach is College Savant's 2-1; 2 games plus 1 is 3/)
})

test('a part-coached season that is not pinned fails', () => {
  const r = compareSeason('2023-24', false, madeUp({ team: '9' }))
  assert.equal(r.notes.length, 0)
  assert.ok(r.bad.some((b) => /leaves 1 of its D1 games with no coach, and it is not in PART_COACHED/.test(b)), r.bad.join('\n'))
  assert.ok(r.bad.some((b) => /12 here, College Savant's Net rating 5/.test(b)), 'its rates are compared as before')
})

test('a pinned season whose split record or game count is wrong fails', () => {
  assert.ok(compareSeason('2023-24', false, madeUp({ record: [3, 0] })).bad.some((b) => /2-0 against D1 opponents plus 0-1 with no coach here, 3-0/.test(b)))
  assert.ok(compareSeason('2023-24', false, madeUp({ g: 3 })).bad.some((b) => /his card says 3 games, the games table has 2/.test(b)))
  assert.ok(compareSeason('2023-24', false, madeUp({ wrong: true })).bad.some((b) => /not the same on both sites/.test(b)), 'a wrong score in a game with no coach')
})

test('a conference record is the same on both sites; one counted from games is only ever the pinned one', () => {
  const cols = ['gid', 'team', 'coach', 'opp', 'pts', 'opp_pts', 'conf'], g = [['a', '28', 'c', '1', 70, 60, 1], ['b', '28', 'c', '1', 50, 60, 1], ['d', '28', 'c', '1', 90, 60, 0]]
  const ask = (row, t, season = '2021-22', team = '28') => confRecord({ season, team, coach: 'c', row, t: { name: 'Made-up', ...t }, games: { cols, rows: g }, gcol: byCol({ cols }) })
  const none = { cw: null, cl: null }, mine = { cw: 1, cl: 1, conf_src: 'games' }                   // made-up scores
  assert.deepEqual(ask({ cw: 9, cl: 4 }, { cw: 9, cl: 4 }), [])
  assert.deepEqual(ask(none, none), [])
  assert.match(ask({ cw: 9, cl: 4 }, { cw: 9, cl: 5 })[0], /9-4 here, 9-5 on College Savant/)
  assert.match(ask({ cw: 1, cl: 1 }, none)[0], /1-1 here, not tracked on College Savant/)            // not marked as counted: still a disagreement
  assert.match(ask(none, { cw: 9, cl: 5 })[0], /not tracked here, 9-5/)
  assert.deepEqual(ask(mine, none), [])
  assert.match(ask(mine, none, '2020-21')[0], /not in CONF_COUNTED/)
  assert.match(ask(mine, none, '2021-22', '29')[0], /not in CONF_COUNTED/)
  assert.match(ask(mine, { cw: 0, cl: 0 })[0], /College Savant has the standings' 0-0/)
  assert.match(ask({ ...mine, cw: 2 }, none)[0], /2-1, but its conference games make 1-1/)
})

test('a pinned season with no game left without a coach is compared like any other', () => {
  const r = compareSeason('2023-24', false, madeUp({ drop: true }))       // g3 is gone from the coach list altogether
  assert.equal(r.notes.length, 0)
  assert.ok(r.bad.some((b) => /2-0 against D1 opponents here, 2-1 on College Savant/.test(b)), r.bad.join('\n'))
})

// The season in progress runs on the same code, so the completed seasons above are what prove a definition.
// Here the two sites can hold different ESPN pulls of the same night (a refresh lands while late games are
// on; ESPN revises a game's play-by-play afterwards), which no definition can fix. In the cloud both are
// built from one cache in one run, so this should be quiet there; locally it reports and fails only if the
// disagreement is broad enough (over 2%) to be a definition rather than a pull.
test('the season in progress agrees wherever both sites hold the same games', (t) => {
  const lg = CS(`ctx/${live}/league.json`)
  if (!lg || lg.through !== through) return t.skip(`College Savant's data run through ${lg?.through ?? 'nothing'}, the coaching page's through ${through}`)
  const r = compareSeason(live, true)
  t.diagnostic(`${live}: ${r.n.toLocaleString()} figures compared, ${r.skipped} teams skipped (their games not yet the same on both sites), ${r.bad.length} disagree`)
  for (const b of r.bad.slice(0, 10)) t.diagnostic(b)
  assert.ok(r.bad.length <= 0.02 * r.n, `${r.bad.length} of ${r.n} figures disagree in ${live}: that is a definition, not a refresh`)
})

test('a stat College Savant measures differently has a different name and says how it differs', () => {
  for (const [key, theirs] of DIFFERENT) {
    const s = stats.get(key)
    assert.ok(s, `${key} is not in the registry`)
    assert.notEqual(s.label.toLowerCase(), theirs.toLowerCase(), `${key} shares College Savant's name "${theirs}"`)
    assert.match(s.what, /CBB Savant/, `${key} ("${s.label}") does not say how it differs from College Savant's ${theirs}`)
  }
  for (const [key] of SAME) assert.ok(stats.has(key), `${key} is not in the registry`)
})

// Where the two pages show one count, they give it one name, and the College Savant page says so.
const SAME_NAME = [['ato', 'After own timeouts']]
test('a stat both pages count the same way has the same name on both', () => {
  const page = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  for (const [key, name] of SAME_NAME) {
    assert.equal(stats.get(key)?.label, name, `${key} is "${stats.get(key)?.label}" here`)
    assert.ok(page.includes(`'${name}'`), `CBB Savant's page does not call it "${name}"`)
    assert.ok(!page.includes("'After timeouts'"), 'CBB Savant still has a stat called "After timeouts"')
  }
})

test('the season in progress is the same data on both pages', (t) => {
  const lg = CS(`ctx/${live}/league.json`)
  if (!lg) return t.skip(`College Savant has no play context for ${live}`)
  if (lg.through !== through) t.diagnostic(`${live}: College Savant through ${lg.through}, the coaching page through ${through}; they refresh separately`)
  assert.ok(lg.through >= through, `the coaching page (${through}) runs past College Savant (${lg.through}), which it is built from`)
})
