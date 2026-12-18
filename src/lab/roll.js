// WCE Lab rolling charts: windows over a player's games, worked out in the browser from the
// compact per-game files scripts/lib/lab-games.mjs writes. Pure functions, no React, so
// tools/lab/check.mjs can test them against a second, plain implementation.
//
// A window always holds whole games, ending at one game and reaching back:
//   g     his last N games
//   fga   the fewest recent games that hold his last N shot attempts (field-goal attempts)
//   min   the fewest recent games that hold his last N minutes
//   days  every game he played in the last N days, counting the day of the game
// A window is "full" once it reaches its size; only full windows are drawn.
//
// Window values are totals over the window, never averages of game averages: true shooting is
// sum of points / (2 x (sum of FGA + 0.44 x sum of FTA)), points a game is sum of points / games,
// per 36 is sum x 36 / sum of minutes.

import { loadJson, miss } from './engine.js'

export const ROLL_SPORTS = ['nba']
export const loadRollIndex = (sport) => loadJson(`/lab-data/${sport}/roll/index.json`)
export const loadRollSeason = (sport, season) => loadJson(`/lab-data/${sport}/roll/${season}.json.gz`)

// Hollinger's Game Score, per game
export const gameScore = (r) => r.pts + 0.4 * r.fgm - 0.7 * r.fga - 0.4 * (r.fta - r.ftm) + 0.7 * r.oreb + 0.3 * r.dreb + r.stl + 0.7 * r.ast + 0.7 * r.blk - 0.4 * r.pf - r.tov

const pct = (a, b) => (b > 0 ? (100 * a) / b : null)
// count: a box-score total, shown a game or per 36. rate: a ratio of totals. minDen: under that
// many attempts in the window the point is drawn as a small window (dashed).
export const ROLL_STATS = {
  nba: [
    { key: 'pts', label: 'Points', kind: 'count', col: 'pts', unit: 'f1' },
    { key: 'gmsc', label: 'Game Score', kind: 'count', col: 'gs', unit: 'f1', per36: false, what: "John Hollinger's one-number box score: PTS + 0.4 FGM - 0.7 FGA - 0.4 (FTA - FTM) + 0.7 OREB + 0.3 DREB + STL + 0.7 AST + 0.7 BLK - 0.4 PF - TOV, averaged over the window's games." },
    { key: 'reb', label: 'Rebounds', kind: 'count', col: 'reb', unit: 'f1' },
    { key: 'ast', label: 'Assists', kind: 'count', col: 'ast', unit: 'f1' },
    { key: 'fg3m', label: '3-pointers made', kind: 'count', col: 'fg3m', unit: 'f1' },
    { key: 'stl', label: 'Steals', kind: 'count', col: 'stl', unit: 'f1' },
    { key: 'blk', label: 'Blocks', kind: 'count', col: 'blk', unit: 'f1' },
    { key: 'stocks', label: 'Steals + blocks', kind: 'count', col: 'stocks', unit: 'f1' },
    { key: 'tov', label: 'Turnovers', kind: 'count', col: 'tov', unit: 'f1', lower: true },
    { key: 'fga', label: 'Shot attempts (FGA)', kind: 'count', col: 'fga', unit: 'f1' },
    { key: 'fg3a', label: '3-point attempts', kind: 'count', col: 'fg3a', unit: 'f1' },
    { key: 'fta', label: 'Free-throw attempts', kind: 'count', col: 'fta', unit: 'f1' },
    { key: 'oreb', label: 'Offensive rebounds', kind: 'count', col: 'oreb', unit: 'f1' },
    { key: 'pm', label: 'Plus-minus', kind: 'count', col: 'pm', unit: 's1', what: 'The score margin while he was on the floor, from the NBA box score.' },
    { key: 'min', label: 'Minutes', kind: 'count', col: 'min', unit: 'f1', per36: false },
    { key: 'ts', label: 'True shooting %', kind: 'rate', unit: 'p1', minDen: 40, den: (s) => s.fga + 0.44 * s.fta, f: (s) => (s.fga + 0.44 * s.fta > 0 ? (100 * s.pts) / (2 * (s.fga + 0.44 * s.fta)) : null), what: 'Points / (2 x (FGA + 0.44 x FTA)), over the whole window.' },
    { key: 'efg', label: 'Effective FG %', kind: 'rate', unit: 'p1', minDen: 40, den: (s) => s.fga, f: (s) => pct(s.fgm + 0.5 * s.fg3m, s.fga), what: '(FGM + 0.5 x 3PM) / FGA, over the whole window.' },
    { key: 'fg', label: 'Field goal %', kind: 'rate', unit: 'p1', minDen: 40, den: (s) => s.fga, f: (s) => pct(s.fgm, s.fga) },
    { key: 'fg3', label: '3-point %', kind: 'rate', unit: 'p1', minDen: 20, den: (s) => s.fg3a, f: (s) => pct(s.fg3m, s.fg3a) },
    { key: 'ft', label: 'Free throw %', kind: 'rate', unit: 'p1', minDen: 15, den: (s) => s.fta, f: (s) => pct(s.ftm, s.fta) },
    { key: 'fg3r', label: '3-point attempt rate', kind: 'rate', unit: 'p1', minDen: 40, den: (s) => s.fga, f: (s) => pct(s.fg3a, s.fga), what: 'Share of his field-goal attempts that were threes.' },
    { key: 'ftr', label: 'Free-throw rate', kind: 'rate', unit: 'f2', minDen: 40, den: (s) => s.fga, f: (s) => (s.fga > 0 ? s.fta / s.fga : null), what: 'Free-throw attempts per field-goal attempt.' },
    { key: 'astto', label: 'Assists per turnover', kind: 'rate', unit: 'f2', minDen: 10, den: (s) => s.ast + s.tov, f: (s) => (s.tov > 0 ? s.ast / s.tov : null) },
  ],
}
export const ROLL_WINDOWS = [
  ['g', 'games', [5, 10, 15, 20, 30], 10],
  ['fga', 'shots', [50, 100, 200, 300, 500], 100],
  ['min', 'minutes', [150, 300, 500, 750, 1000], 300],
  ['days', 'days', [7, 14, 30, 45, 60], 30],
]
export const FMT = {
  f1: (v) => (miss(v) ? '—' : v.toFixed(1)),
  f2: (v) => (miss(v) ? '—' : v.toFixed(2)),
  s1: (v) => (miss(v) ? '—' : (v > 0 ? '+' : '') + v.toFixed(1)),
  p1: (v) => (miss(v) ? '—' : v.toFixed(1) + '%'),
}
// columns every window sums
const SUM = ['min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'oreb', 'dreb', 'reb', 'ast', 'stl', 'blk', 'stocks', 'tov', 'pf', 'pm', 'gs']

// one season file -> game objects per player, with a calendar day number for each game
export const dayNum = (iso) => Math.round(Date.parse(iso + 'T00:00:00Z') / 86400000)
export function unpack(file) {
  const C = Object.fromEntries(file.cols.map((c, i) => [c, i]))
  return file.g.map((rows) => rows.map((r) => {
    const o = { date: file.dates[r[C.d]], team: file.teams[r[C.t]], opp: file.teams[r[C.o]], home: !!r[C.h], season: file.season }
    for (const c of file.cols.slice(4)) o[c] = r[C[c]] == null ? 0 : r[C[c]]
    o.reb = o.oreb + o.dreb
    o.stocks = o.stl + o.blk
    o.gs = gameScore(o)
    o.day = dayNum(o.date)
    return o
  }))
}

export function statValue(stat, s, n, per) {
  if (!n) return null
  if (stat.kind === 'rate') return stat.f(s)
  if (per === '36' && stat.per36 !== false) return s.min > 0 ? (s[stat.col] * 36) / s.min : null
  return s[stat.col] / n
}

// Every window of one player's games (in date order). Returns one point per game that ends a
// full window: { e: end index, s: start index, n: games, v, low, sums }.
export function rollWindows(games, stat, win, per) {
  const N = games.length
  const P = {}
  for (const c of SUM) { const a = new Float64Array(N + 1); for (let i = 0; i < N; i++) a[i + 1] = a[i] + (games[i][c] || 0); P[c] = a }
  const out = []
  let s = 0
  for (let e = 0; e < N; e++) {
    let full
    if (win.by === 'g') { s = e - win.n + 1; full = s >= 0 }
    else if (win.by === 'days') {
      while (games[s].day <= games[e].day - win.n) s++
      full = games[e].day - games[0].day >= win.n - 1
    } else {
      // the latest start that still holds n of the column: P[e+1] - P[s] >= n
      const col = P[win.by], want = col[e + 1] - win.n
      if (want < -1e-9) { full = false } else {
        let lo = 0, hi = e
        while (lo < hi) { const m = (lo + hi + 1) >> 1; if (col[m] <= want + 1e-9) lo = m; else hi = m - 1 }
        s = lo; full = true
      }
    }
    if (!full) continue
    const sums = {}
    for (const c of SUM) sums[c] = P[c][e + 1] - P[c][s]
    const n = e - s + 1
    const v = statValue(stat, sums, n, per)
    if (miss(v)) continue
    out.push({ e, s, n, v, sums, low: stat.kind === 'rate' && stat.den(sums) < stat.minDen })
  }
  return out
}

// The player's own level over everything loaded, the same formula over all his games.
export function baseline(games, stat, per) {
  const s = {}
  for (const c of SUM) s[c] = games.reduce((a, g) => a + (g[c] || 0), 0)
  return statValue(stat, s, games.length, per)
}

// Hot and cold: a full window in the best fifth of his own windows over the span is hot, the
// worst fifth cold (lower-is-better stats flipped). Needs 10 or more windows; otherwise none.
export function hotCold(points, lower) {
  const vals = points.filter((p) => !p.low).map((p) => p.v).sort((a, b) => a - b)
  if (vals.length < 10) return { hi: null, lo: null }
  // a fifth of his windows, rounded up, at each end (ties at the edge come along)
  const k = Math.ceil(vals.length / 5)
  const p20 = vals[k - 1], p80 = vals[vals.length - k]
  if (!(p80 > p20)) return { hi: null, lo: null }
  return lower ? { hot: (v) => v <= p20, cold: (v) => v >= p80, p20, p80 } : { hot: (v) => v >= p80, cold: (v) => v <= p20, p20, p80 }
}

// Best and worst full windows, small windows left out.
export function peaks(points, lower) {
  let best = null, worst = null
  for (const p of points) {
    if (p.low) continue
    if (!best || (lower ? p.v < best.v : p.v > best.v)) best = p
    if (!worst || (lower ? p.v > worst.v : p.v < worst.v)) worst = p
  }
  return { best, worst }
}

// The league line for rates and per-36 numbers: every player's games in that season up to and
// including each date, the same formula. Not drawn for per-game counts, which depend on role.
export function leagueLine(allGames, stat, per) {
  if (stat.kind === 'count' && !(per === '36' && stat.per36 !== false)) return null
  const bySeason = new Map()
  for (const games of allGames) for (const g of games) {
    let m = bySeason.get(g.season); if (!m) bySeason.set(g.season, (m = new Map()))
    let d = m.get(g.date); if (!d) m.set(g.date, (d = Object.fromEntries(SUM.map((c) => [c, 0]))))
    for (const c of SUM) d[c] += g[c] || 0
    d._n = (d._n || 0) + 1
  }
  const out = []
  for (const [season, m] of [...bySeason.entries()].sort()) {
    const run = Object.fromEntries(SUM.map((c) => [c, 0])); let n = 0
    for (const date of [...m.keys()].sort()) {
      const d = m.get(date)
      for (const c of SUM) run[c] += d[c]
      n += d._n
      out.push({ season, date, v: statValue(stat, run, n, per) })
    }
  }
  return out
}
