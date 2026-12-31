// WCE Lab: who is a starter and who comes off the bench (the Role filter, src/pages/Lab.jsx).
//
// The rule is the Sixth Man award's: a bench player came off the bench in more games than he started. Half or more
// started is a starter. The season's own games decide it, so it moves with every refresh and nobody keeps a list.
//
//   NBA   Starts % and the games behind it (public/savant-ext, 1996-97 on)
//   CBB   the starting five in every D1 game log (public/cbb/t)
//
// Every team starts exactly five, so the starts can be counted against the games, and that decides what is shown:
//   a player   gets a role only when the games whose starters are not on file could not change it; else null
//   a season   gets no roles, and says why, when its starts do not add up to its games
//
// role[]: 1 starter, 0 bench, null not known. gs[] of gg[] games started, the games counted. roleWhy: a season without.

import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'

const readJson = (f) => {
  const buf = readFileSync(f)
  return JSON.parse((buf[0] === 0x1f && buf[1] === 0x8b ? gunzipSync(buf) : buf).toString('utf8'))
}

export const ROLE_RULE = 'came off the bench in more games than he started'

// `unknown`: games he played in whose starters are not on file, on top of the `games` counted.
export function roleOf(starts, games, unknown = 0) {
  const all = games + unknown
  if (starts == null || !(all > 0) || starts > games) return null
  if (2 * starts >= all) return 1
  if (2 * (starts + unknown) < all) return 0
  return null
}

// ---- NBA --------------------------------------------------------------------------------

export const NBA_SINCE = '1996-97'
// Regular-season games before NBA Savant's team table starts (2018-19); from there on the table is asked.
const NBA_GAMES = { '1998-99': 725, '2011-12': 990, '2012-13': 1229 } // two lockouts, and Indiana at Boston never replayed
const nbaGames = (s) => NBA_GAMES[s] || (s < '2004-05' ? 1189 : 1230)
// The box-score source posts a night's starts the next morning. Two full nights late is late; more is broken.
export const NBA_LATE_GAMES = 30

// Regular-season games played, from the team table's own records: a different table than the starts come from.
export function nbaTeamGames(publicDir) {
  const out = {}
  for (const f of ['savant-teams.json', 'savant-teams-current.json']) {
    const p = path.join(publicDir, f)
    if (!existsSync(p)) continue
    for (const [s, d] of Object.entries(readJson(p).data || {})) if (d && d.teams && d.teams.length) out[s] = d.teams.reduce((a, t) => a + t.gp, 0) / 2
  }
  return out
}

// ids[], gp[] as the Lab lists them; ext: the season's savant-ext file; games: nbaTeamGames()[season].
export function nbaRoles({ season, ids, gp, ext, games, live }) {
  if (season < NBA_SINCE) return { roleWhy: `Starts are on file from ${NBA_SINCE} on.` }
  const j = ext && Array.isArray(ext.keys) ? ext.keys.indexOf('startp') : -1
  if (j < 0 || (ext.withheld && ext.withheld.startp)) return { roleWhy: `Starts are not on file for ${season}.` }
  const role = [], gs = [], gg = []
  let sum = 0
  let hidden = 0 // games by a player whose starts are not on file: the most starts that can be missing
  ids.forEach((id, i) => {
    const row = ext.players[id] && ext.players[id].season
    const c = row && row[j]
    if (!c || c[0] == null || !(c[1] > 0)) { role.push(null); gs.push(null); gg.push(null); hidden += gp[i] || 0; return }
    const n = Math.round((c[0] * c[1]) / 100)
    const unknown = Math.max(0, (gp[i] || 0) - c[1])
    role.push(roleOf(n, c[1], unknown)); gs.push(n); gg.push(c[1])
    sum += n
    hidden += unknown
  })
  const want = 10 * (games || (live ? 0 : nbaGames(season)))
  const short = want - sum
  if (!want || short < 0 || short > hidden || (live && short > 10 * NBA_LATE_GAMES)) {
    return { roleWhy: `Starts for ${season} do not add up to the games played, so roles are not shown.`, roleOff: { starts: sum, want } }
  }
  return { role, gs, gg }
}

// ---- CBB --------------------------------------------------------------------------------

// Over this share of qualified players without a role, a list would miss too many to be one.
export const CBB_MAX_UNKNOWN = 0.1
const CBB_LEFT_OUT = 3

// { id: [starts, games counted, games not known] } over D1 games, from every team's game log.
export function cbbStarts(root, season) {
  const dir = path.join(root, 't', season)
  const out = new Map()
  let games = 0, whole = 0
  if (!existsSync(dir)) return { by: out, games, whole }
  for (const f of readdirSync(dir)) {
    if (!/\.json(\.gz)?$/.test(f)) continue
    const T = readJson(path.join(dir, f))
    const five = new Map() // game → starters this team's box score names
    const logs = Object.entries(T.log || {}).map(([k, rows]) => [String(T.roster[k][0]), rows.filter((g) => !g[22])])
    for (const [, rows] of logs) for (const g of rows) five.set(g[0], (five.get(g[0]) || 0) + (g[21] ? 1 : 0))
    for (const n of five.values()) { games++; if (n === 5) whole++ }
    for (const [id, rows] of logs) {
      const o = out.get(id) || [0, 0, 0]
      for (const g of rows) {
        const n = five.get(g[0])
        // too few named: the ones named did start, the rest are not known. Too many: the other way around.
        if (n === 5 || (n < 5 && g[21]) || (n > 5 && !g[21])) { o[1]++; if (g[21]) o[0]++ } else o[2]++
      }
      out.set(id, o)
    }
  }
  return { by: out, games, whole }
}

// rows: [{ id, gp, gs, q }] as the season file lists them, whose starts are counted apart from the logs.
export function cbbRoles({ root, season, rows }) {
  const { by, games, whole } = cbbStarts(root, season)
  if (!games) return { roleWhy: `Starts are not on file for ${season}.` }
  const role = [], gs = [], gg = []
  let q = 0, gone = 0
  for (const r of rows) {
    const o = by.get(String(r.id))
    // the log and the season file must tell the same season: the file leaves a game out here and there (a box score
    // that failed its checks), so it may have up to CBB_LEFT_OUT fewer, and starts that differ by no more than those
    const left = o ? o[1] + o[2] - r.gp : -1
    const same = left >= 0 && left <= CBB_LEFT_OUT && o[0] - left <= r.gs && r.gs <= o[0] + o[2]
    const x = same ? roleOf(o[0], o[1], o[2]) : null
    role.push(x); gs.push(same ? o[0] : null); gg.push(same ? o[1] : null)
    if (r.q) { q++; if (x == null) gone++ }
  }
  if (gone > CBB_MAX_UNKNOWN * q) {
    return { roleWhy: `Too many ${season} box scores do not name their starters (${Math.round(100 * (1 - whole / games))}% of them), so roles are not shown.`, roleOff: { games, whole } }
  }
  return { role, gs, gg }
}
