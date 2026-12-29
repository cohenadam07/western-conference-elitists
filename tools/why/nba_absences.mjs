// How much worse does an NBA team get when a player sits, by his Savant value?
//
//   node tools/why/nba_absences.mjs DIR      DIR holds the Data Room's nba-player_games-<season>.json.gz files
//
// The second calculation behind the "Savant value" entry in public/wce-why.js. The first was a pandas script (Dec 25-26, 2026);
// this one shares no code with it. Result: research/why-care/nba-absences.json, which tools/why/check.mjs holds the page to.
//
// A man counts if he played for one team all season, 20+ games at 24+ minutes, and missed 5 or more. His team's margin in
// each game is corrected for home court and the opponent. "Worse without him" is the average with him minus the average
// without. His worth is the box-score part of Savant value only: the on/off part has already seen the games he missed.
import { readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import path from 'node:path'
import '../../public/savant-value.js' // sets globalThis.SavantValue, the page's own code

const ROOT = path.resolve(import.meta.dirname, '../..')
const json = (f) => JSON.parse(readFileSync(path.join(ROOT, f)))
const HOME = 2.7
const BINS = [[-99, 0], [0, 2], [2, 4], [4, 6], [6, 99]]

const quantile = (a, p) => { const h = (a.length - 1) * p, lo = Math.floor(h), hi = Math.min(lo + 1, a.length - 1); return a[lo] + (h - lo) * (a[hi] - a[lo]) }

/** Each team's average margin a game, corrected for who it played: repeat until it stops moving. */
export function ratings(games) {
  const by = new Map()
  for (const g of games) { if (!by.has(g.team)) by.set(g.team, []); by.get(g.team).push(g) }
  let r = new Map([...by.keys()].map((t) => [t, 0]))
  for (let k = 0; k < 500; k++) {
    const next = new Map([...by].map(([t, G]) => [t, G.reduce((a, g) => a + g.margin + (r.get(g.opp) ?? 0), 0) / G.length]))
    const mid = [...next.values()].reduce((a, b) => a + b, 0) / next.size
    let far = 0
    for (const [t, v] of next) { const w = (r.get(t) + v - mid) / 2; far = Math.max(far, Math.abs(w - r.get(t))); next.set(t, w) }
    r = next
    if (far < 1e-9) break
  }
  return r
}

/** One season's absences: [{ worth, drop, weight, missed }]. rows: the season's player games. */
export function absences(rows, worth) {
  const pts = new Map()
  rows = rows.filter((r) => r.min > 0)
  for (const r of rows) { const k = r.game_id + '|' + r.team; pts.set(k, (pts.get(k) || 0) + r.pts) }
  const games = new Map()
  for (const r of rows) {
    const k = r.game_id + '|' + r.team
    if (!games.has(k) && pts.has(r.game_id + '|' + r.opponent)) games.set(k, { team: r.team, opp: r.opponent, margin: pts.get(k) - pts.get(r.game_id + '|' + r.opponent) - (+r.home ? HOME : -HOME) })
  }
  const rate = ratings([...games.values()])
  for (const g of games.values()) g.fair = g.margin + rate.get(g.opp)
  const team = new Map()
  for (const g of games.values()) { const t = team.get(g.team) || { n: 0, sum: 0 }; t.n++; t.sum += g.fair; team.set(g.team, t) }
  const men = new Map()
  for (const r of rows) {
    const g = games.get(r.game_id + '|' + r.team), id = String(r.player_id)
    if (!g) continue
    const m = men.get(id) || { teams: new Set(), n: 0, min: 0, sum: 0 }
    m.teams.add(r.team); m.n++; m.min += +r.min; m.sum += g.fair; men.set(id, m)
  }
  const out = []
  for (const [id, m] of men) {
    if (m.teams.size !== 1 || m.n < 20 || m.min / m.n < 24) continue
    const t = team.get([...m.teams][0]), missed = t.n - m.n
    if (missed < 5 || !worth.has(id)) continue
    out.push({ worth: worth.get(id) * (m.min / m.n) / 48, drop: m.sum / m.n - (t.sum - m.sum) / missed, weight: 1 / (1 / m.n + 1 / missed), missed })
  }
  return out
}

/** Box-score points per 100 above a replacement (the 25th-percentile qualified man at his position), by player id. */
export function worths(players, model) {
  const rows = [...globalThis.SavantValue.season(players, model)].map(([id, r]) => ({ id: String(id), pos: r.pos, q: r.q, box: r.rate - (r.parts.floor || 0) }))
  const base = {}
  for (const pos of new Set(rows.map((r) => r.pos))) base[pos] = quantile(rows.filter((r) => r.pos === pos && r.q).map((r) => r.box).sort((a, b) => a - b), .25)
  return new Map(rows.map((r) => [r.id, r.box - base[r.pos]]))
}

if (process.argv[1] && path.resolve(process.argv[1]) === import.meta.filename) {
  const dir = process.argv[2], model = json('public/savant-value.json')
  const data = { ...json('public/savant-data.json').data, ...(json('public/savant-current.json').data || {}) }
  let all = []; const seasons = []
  for (const f of readdirSync(dir).filter((x) => /^nba-player_games-\d{4}-\d\d\.json\.gz$/.test(x)).sort()) {
    const s = f.slice(17, 24)
    if (s < '1997-98' || s > '2025-26' || !data[s]) continue
    const d = JSON.parse(gunzipSync(readFileSync(path.join(dir, f))))
    const cols = d.columns || d.cols, raw = d.rows || d.data || d
    const rows = Array.isArray(raw[0]) ? raw.map((r) => Object.fromEntries(cols.map((c, i) => [c.key || c.name || c, r[i]]))) : raw
    all = all.concat(absences(rows, worths(data[s].players, model))); seasons.push(s)
  }
  const bins = BINS.map(([lo, hi]) => {
    const x = all.filter((r) => r.worth > lo && r.worth <= hi), w = x.reduce((a, r) => a + r.weight, 0)
    return { over: lo, to: hi, players: x.length, games: x.reduce((a, r) => a + r.missed, 0), worth: +(x.reduce((a, r) => a + r.weight * r.worth, 0) / w).toFixed(2), drop: +(x.reduce((a, r) => a + r.weight * r.drop, 0) / w).toFixed(4) }
  })
  const res = { what: 'NBA teams with and without a regular, by the box-score part of his Savant value a game', seasons: seasons[0] + ' to ' + seasons.at(-1), absences: all.length, games: all.reduce((a, r) => a + r.missed, 0), bins }
  writeFileSync(path.join(ROOT, 'research/why-care/nba-absences.json'), JSON.stringify(res, null, 1) + '\n')
  console.log(res)
}
