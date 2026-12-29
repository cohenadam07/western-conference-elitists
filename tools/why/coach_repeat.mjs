/* Does what a coach did one season show up again the next, with the same team and with a new one? Every number is taken
   against that season's average first, so a league-wide drift (more threes, more fourth-down tries) can't pass for a habit.
   Plain correlation. Seasons through 2025-26. Writes research/why-care/coach-repeat.json.
     node tools/why/coach_repeat.mjs */
import fs from 'node:fs'
import { gunzipSync } from 'node:zlib'

const ROOT = new URL('../../', import.meta.url), LAST = 2025
const load = (f) => { const b = fs.readFileSync(new URL(f, ROOT)); return JSON.parse(f.endsWith('.gz') ? gunzipSync(b) : b) }
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length

export function corr(p) {
  const mx = mean(p.map((q) => q[0])), my = mean(p.map((q) => q[1]))
  let xy = 0, xx = 0, yy = 0
  for (const [x, y] of p) { xy += (x - mx) * (y - my); xx += (x - mx) ** 2; yy += (y - my) ** 2 }
  return xy / Math.sqrt(xx * yy)
}

/* rows: { coach, year, team, v }. Same team: two seasons in a row. New team: his next season anywhere else. */
export function repeats(rows) {
  const years = {}, men = {}
  for (const r of rows) (years[r.year] ||= []).push(r.v)
  for (const r of rows) (men[r.coach] ||= []).push({ ...r, v: r.v - mean(years[r.year]) })
  const same = [], moved = []
  for (const S of Object.values(men)) {
    S.sort((a, b) => a.year - b.year)
    for (let i = 0; i + 1 < S.length; i++) {
      const a = S[i], b = S[i + 1]
      if (a.year === b.year) continue
      if (a.team !== b.team) moved.push([a.v, b.v])
      else if (b.year === a.year + 1) same.push([a.v, b.v])
    }
  }
  return { same, moved }
}

const folder = (dir) => fs.readdirSync(new URL(dir, ROOT)).map((f) => load(dir + f))
const first = (v) => Array.isArray(v) ? v[0] : v
const hoops = (dir) => folder(dir).flatMap((d) => (d.seasons || []).map((s) => ({ coach: d.id, year: +String(s.season).slice(0, 4), team: s.team || s.school, g: s.g || 0, m: s.values || {} })))
const SETS = {
  nba: { least: 41, rows: () => hoops('public/bcs/c/'), stats: ['winpct', 'net', 'w_talent', 'w_market', 'w_spread', 'to_g', 'spell', 'fives_g', 'fg3r', 'pace', 'chosen_dev', 'left_table', 'overplay', 'closes_best', 'halftime', 'run_stop', 'ato_vs', 'stability', 'aging'] },
  cbb: { least: 20, rows: () => hoops('public/cbcs/c/'), stats: ['winpct', 'net', 'w_roster', 'net_roster', 'w_spread', 'w_resources', 'to_g', 'pace', 'dev', 'dev_tr', 'portal_hit', 'recruit_hit', 'overplay', 'left_table', 'halftime', 'run_stop', 'ato_vs', 'closes_best', 'stability', 'chosen_dev'] },
  nfl: { least: 12, rows: () => Object.entries(load('public/coaching-savant-data.json').coaches).flatMap(([coach, c]) => c.seasons.map((s) => ({ coach, year: s.season, team: s.team, g: s.g, m: s }))), stats: ['waa', 'mov_oe', 'off_epa', 'def_epa', 'proe', 'go_oe', 'sec_play', 'pass_rate'] }
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const out = { through: LAST }
  for (const [k, S] of Object.entries(SETS)) {
    const all = S.rows().filter((r) => r.g >= S.least && r.year <= LAST)
    out[k] = { least_games: S.least }
    for (const key of S.stats) {
      const r = repeats(all.map((x) => ({ ...x, v: first(x.m[key]) })).filter((x) => Number.isFinite(x.v)))
      if (r.same.length < 30) continue
      const show = (p) => p.length < 30 ? null : { r: +corr(p).toFixed(4), pairs: p.length }
      out[k][key] = { same: show(r.same), moved: show(r.moved) }
      console.log(k, key.padEnd(12), JSON.stringify(out[k][key]))
    }
  }
  fs.writeFileSync(new URL('research/why-care/coach-repeat.json', ROOT), JSON.stringify(out, null, 1) + '\n')
}
