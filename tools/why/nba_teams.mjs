// Do our NBA team and lineup numbers say anything about the games still to come?
//
//   node tools/why/nba_teams.mjs DIR      DIR holds the Data Room's nba-player_games-<season>.json.gz files
//
// Behind the team and lineup entries in public/wce-why.js. Result: research/why-care/nba-teams.json, which tools/why/check.mjs
// holds the page to. research/why-care/second_look.py asks the same questions again in pandas.
//
// Regular season only. Teams: each number after a team's first 20 games against what it did in the rest, 1996-97 on. Lineups:
// each five-man unit up to the season's middle date against the same five men after it, 100+ possessions on both sides,
// 2002-03 on (public/bcs/data/stints). League shooting rates come from the first part only, so nothing has seen what it guesses.
import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import path from 'node:path'

const ROOT = path.resolve(import.meta.dirname, '../..')
const CUT = 20, LEAST = 100
const K_SEASONS = ['2022-23', '2023-24', '2024-25'] // the pull was measured on these (teams_engine.py fit-k), so they can't test it
const table = (file) => {
  const d = JSON.parse(gunzipSync(readFileSync(file))), raw = d.rows || d.data || d, cols = d.columns || d.cols
  return Array.isArray(raw[0]) ? raw.map((r) => Object.fromEntries(cols.map((c, i) => [c.key || c.name || c, r[i]]))) : raw
}

/** Correlation and average miss of x against y; pairs are [x, y, weight]. */
export function against(pairs) {
  let n = 0, sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0, w = 0, miss = 0
  for (const [x, y, k = 1] of pairs) { n++; sx += x; sy += y; sxx += x * x; syy += y * y; sxy += x * y; w += k; miss += k * Math.abs(x - y) }
  return { r: (n * sxy - sx * sy) / Math.sqrt((n * sxx - sx * sx) * (n * syy - sy * sy)), miss: miss / w }
}
const pyth = (o, d) => o ** 14 / (o ** 14 + d ** 14)

/** One season's teams, before and after `cut` games. rows: one per team-game. */
export function teams(rows, cut = CUT) {
  const by = new Map(), other = new Map(rows.map((g) => [g.game + '|' + g.team, g]))
  for (const g of [...rows].sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0))) {
    const o = other.get(g.game + '|' + g.opp)
    if (o) (by.get(g.team) || by.set(g.team, []).get(g.team)).push({ ...g, o })
  }
  const add = (gs, f) => gs.reduce((a, g) => a + f(g), 0), early = [...by.values()].flatMap((gs) => gs.slice(0, cut))
  const three = add(early, (g) => g.o.m3) / add(early, (g) => g.o.a3), line = add(early, (g) => g.o.fm) / add(early, (g) => g.o.fa)
  const sum = (gs) => {
    const p = add(gs, (g) => g.poss), off = 100 * add(gs, (g) => g.pts) / p, def = 100 * add(gs, (g) => g.o.pts) / p
    const luck = 100 * add(gs, (g) => 3 * (g.o.m3 - g.o.a3 * three) + g.o.fm - g.o.fa * line) / p // above zero: opponents shot well
    return { off, def, net: off - def, luck, won: add(gs, (g) => +(g.pts > g.o.pts)) / gs.length }
  }
  return [...by.values()].filter((gs) => gs.length > cut).map((gs) => ({ was: sum(gs.slice(0, cut)), then: sum(gs.slice(cut)) }))
}

/** One season's five-man units, before and after its middle date. stints: rows as in public/bcs/data/stints. */
export function lineups(stints, { k = 843, least = LEAST } = {}) {
  const days = [...new Set(stints.flatMap((s) => [s.date + s.home, s.date + s.away]))].map((x) => x.slice(0, 10)).sort()
  const middle = days[(days.length - 1) >> 1], early = stints.filter((s) => s.date <= middle)
  const add = (f) => early.reduce((a, s) => a + f(s), 0)
  const three = add((s) => s.h_fg3m + s.a_fg3m) / add((s) => s.h_fg3a + s.a_fg3a), line = add((s) => s.h_ftm + s.a_ftm) / add((s) => s.h_fta + s.a_fta)
  const units = new Map(), club = new Map()
  for (const s of stints) for (const [me, us, them, sign] of [['home', 'h', 'a', 1], ['away', 'a', 'h', -1]]) {
    const part = s.date <= middle ? 0 : 1, p = (s.poss_home + s.poss_away) / 2, m = sign * (s.pts_home - s.pts_away)
    const luck = 3 * (s[them + '_fg3m'] - s[them + '_fg3a'] * three) + s[them + '_ftm'] - s[them + '_fta'] * line
    const id = s[me] + '|' + s[me + '5'].map(String).sort().join()
    for (const [map, key] of [[units, id], [club, s[me]]]) {
      const u = map.get(key) || map.set(key, [[0, 0, 0], [0, 0, 0]]).get(key)
      u[part][0] += p; u[part][1] += m; u[part][2] += luck
    }
  }
  const out = []
  for (const [id, [a, b]] of units) {
    if (a[0] < least || b[0] < least) continue
    const t = club.get(id.split('|')[0])[0], team = 100 * (t[1] + t[2]) / t[0], net = 100 * a[1] / a[0], adj = 100 * (a[1] + a[2]) / a[0]
    out.push({ net, adj, est: (a[0] * adj + k * team) / (a[0] + k), team, then: 100 * b[1] / b[0], poss: a[0], after: b[0] })
  }
  return out
}

if (process.argv[1] && path.resolve(process.argv[1]) === import.meta.filename) {
  const dir = process.argv[2], T = [], L = [], LK = [], seasons = [], lus = []
  for (const f of readdirSync(dir).filter((x) => /^nba-player_games-\d{4}-\d\d\.json\.gz$/.test(x)).sort()) {
    const s = f.slice(17, 24)
    if (s > '2025-26') continue
    const games = new Map()
    for (const r of table(path.join(dir, f))) {
      const id = r.game_id + '|' + r.team, g = games.get(id) || games.set(id, { game: r.game_id, team: r.team, opp: r.opponent, date: r.date, poss: +r.team_poss, pts: 0, m3: 0, a3: 0, fm: 0, fa: 0 }).get(id)
      g.pts += +r.pts; g.m3 += +r.fg3m; g.a3 += +r.fg3a; g.fm += +r.ftm; g.fa += +r.fta
    }
    T.push(...teams([...games.values()])); seasons.push(s)
    const st = path.join(ROOT, `public/bcs/data/stints/${s}.json.gz`)
    if (existsSync(st)) { (K_SEASONS.includes(s) ? LK : L).push(...lineups(table(st).filter((x) => String(x.nba_gid).startsWith('002')))); if (!K_SEASONS.includes(s)) lus.push(s) }
  }
  const round = (o) => ({ r: +o.r.toFixed(4), miss: +o.miss.toFixed(4) })
  const net = (f) => round(against(T.map((t) => [f(t.was), t.then.net])))
  const wins = (f) => { const a = against(T.map((t) => [82 * f(t.was), 82 * t.then.won])); return round(a) }
  const unit = (rows, k) => round(against(rows.map((u) => [u[k], u.then, u.after])))
  const five = (rows) => ({ units: rows.length, possessions: Math.round(rows.reduce((a, u) => a + u.poss, 0) / rows.length), net: unit(rows, 'net'), luck_adjusted: unit(rows, 'adj'), sample_adjusted: unit(rows, 'est'), team_alone: unit(rows, 'team') })
  const res = {
    what: 'NBA team and lineup numbers against the games after them, regular season',
    teams: {
      seasons: seasons[0] + ' to ' + seasons.at(-1), after_games: CUT, team_seasons: T.length,
      net: net((x) => x.net), luck_adjusted: net((x) => x.net + x.luck), a_third_out: net((x) => x.net + .3 * x.luck),
      luck_itself: +against(T.map((t) => [t.was.luck, t.then.luck])).r.toFixed(4),
      wins: { record: wins((x) => x.won), points: wins((x) => pyth(x.off, x.def)), expected: wins((x) => pyth(x.off, x.def - x.luck)) }
    },
    lineups: { seasons: lus[0] + ' to ' + lus.at(-1) + ', without ' + K_SEASONS[0] + ' to ' + K_SEASONS.at(-1), least_possessions: LEAST, ...five(L), seasons_k_came_from: five(LK) }
  }
  writeFileSync(path.join(ROOT, 'research/why-care/nba-teams.json'), JSON.stringify(res, null, 1) + '\n')
  console.log(JSON.stringify(res, null, 1))
}
