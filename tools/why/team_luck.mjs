// Does a college team's luck come back the next season? node tools/why/team_luck.mjs
//
// The "Luck" entry in public/wce-why.js, from CBB Savant's own team tables. Every team in two seasons in a row, both finished.
// Result: research/why-care/team-luck.json. research/why-care/second_look.py asks again in pandas.
import { readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import path from 'node:path'
import { against } from './nba_teams.mjs'

const ROOT = path.resolve(import.meta.dirname, '../..'), THROUGH = 2025 // 2025-26, the last finished season

/** Pairs of [this season, next season] for the same team. seasons: { 2024: [{ id, net, luck }] } by starting year. */
export function pairs(seasons, key) {
  const out = []
  for (const [y, rows] of Object.entries(seasons)) {
    const next = new Map((seasons[+y + 1] || []).map((t) => [t.id, t[key]]))
    for (const t of rows) if (t[key] != null && next.get(t.id) != null) out.push([t[key], next.get(t.id)])
  }
  return out
}

if (process.argv[1] && path.resolve(process.argv[1]) === import.meta.filename) {
  const dir = path.join(ROOT, 'public/cbb/teams'), S = {}
  for (const f of readdirSync(dir)) if (parseInt(f) <= THROUGH) S[parseInt(f)] = JSON.parse(gunzipSync(readFileSync(path.join(dir, f)))).teams
  const luck = pairs(S, 'luck'), years = Object.keys(S)
  const res = { what: 'College teams: one season against the next', seasons: `${years[0]} to ${years.at(-1)} (starting years)`, pairs: luck.length, luck: +against(luck).r.toFixed(4), net: +against(pairs(S, 'net')).r.toFixed(4) }
  writeFileSync(path.join(ROOT, 'research/why-care/team-luck.json'), JSON.stringify(res, null, 1) + '\n')
  console.log(res)
}
