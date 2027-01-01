// Stat titles in college basketball: who led the country, and who led his conference, in scoring, rebounds, assists, steals, blocks, threes
// made, and field-goal, 3-point and free-throw percentage (Adam, Jan 1 2027: "I also mean all savant and wce awards. Scoring title, etc.").
//   node tools/savant-cbb/titles.mjs           -> public/cbb/titles.json.gz, every finished season
//   node tools/savant-cbb/titles.mjs --check   -> fails if the file is not what the game logs say, or the logs and the NCAA disagree
// The national ones are the NCAA's own statistical champions (ncaa-leaders.json). The conference ones are ours: no league publishes them one
// way, so they go by the NCAA's rules for its champions, on every game a man played: three quarters of his team's games, and 5 field goals,
// 2.5 threes or 2.5 free throws made a game for the percentages. Two men exactly level share it.
// A few hundred games have no box score on file. Where a contender for a title is missing one and the race was within 3%, nobody gets it.
// CBB_PUBLIC reads the season files from somewhere else. When a season ends, add it to ncaa-leaders.json and run this.
import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import { gunzipSync, gzipSync } from 'node:zlib'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { plain } from './awards.mjs'

const HOME = new URL('../../public/cbb/', import.meta.url), CBB = process.env.CBB_PUBLIC ? pathToFileURL(process.env.CBB_PUBLIC.replace(/\/?$/, '/')) : HOME, OUT = new URL('titles.json.gz', HOME)
const unzip = (u) => JSON.parse(gunzipSync(readFileSync(u)))
const NCAA = JSON.parse(readFileSync(new URL('./ncaa-leaders.json', import.meta.url))).seasons
// a game in a man's log (05a-page.js logOf): what is counted, over what, the least a game for a percentage, and the digits shown
const AT = { min: 7, pts: 8, fgm: 9, fga: 10, m3: 11, a3: 12, ftm: 13, fta: 14, reb: 15, ast: 16, stl: 18, blk: 19 }
export const STATS = { pts: ['pts'], reb: ['reb'], ast: ['ast'], stl: ['stl'], blk: ['blk'], m3: ['m3'], fg: ['fgm', 'fga', 5], p3: ['m3', 'a3', 2.5], ft: ['ftm', 'fta', 2.5] }
const CLOSE = 0.03

/* every man's totals in a season, every game counted */
export function totals(s, cbb = CBB) {
  const out = []
  for (const f of readdirSync(new URL(`t/${s}/`, cbb))) {
    const t = unzip(new URL(`t/${s}/${f}`, cbb)), games = t.results.length, missing = games - (t.box_games ? t.box_games[0] : games)
    if (games < 10) continue   // a school below Division I that one of ours played
    for (const [i, log] of Object.entries(t.log)) {
      const L = log.filter((g) => g[AT.min] === null || g[AT.min] > 0 || g.slice(AT.pts, 20).some(Boolean)), r = t.roster[+i], n = {}
      for (const k of Object.keys(AT)) n[k] = L.reduce((a, g) => a + (g[AT[k]] || 0), 0)
      out.push({ id: String(r[0]), name: r[1], team: String(t.team), gp: L.length, games, missing, n })
    }
  }
  return out
}
// a percentage, points and rebounds to one digit, the rest to two, as the NCAA prints them
const DIGITS = { ast: 100, stl: 100, blk: 100, m3: 100 }
export const shown = (k, v) => (STATS[k][1] ? Math.round(1000 * v) / 10 : Math.round((DIGITS[k] || 10) * v) / (DIGITS[k] || 10))
/* the men who qualify for a title, best first */
export function race(men, k) {
  const [a, b, least] = STATS[k]
  return men.filter((m) => m.gp >= 0.75 * m.games - 1e-9 && (!b || m.n[a] >= least * m.gp - 1e-9) && m.n[a] > 0).map((m) => ({ m, v: m.n[a] / (b ? m.n[b] : m.gp) })).sort((x, y) => y.v - x.v)
}

export function build() {
  const idx = unzip(new URL('index.json.gz', CBB)), seasons = idx.seasons.filter((s) => s.season !== idx.current).map((s) => s.season).sort(), men = {}, bad = [], open = []
  const add = (id, ...x) => (men[id] ||= []).push(x)
  for (const s of seasons) {
    if (!NCAA[s]) { bad.push(`${s}: the NCAA's champions are not in ncaa-leaders.json`); continue }
    const all = totals(s), conf = unzip(new URL(`finish/${s}.json.gz`, HOME)).teams, of = (m) => conf[m.team]?.c?.[0], leagues = [...new Set(all.map(of).filter(Boolean))].sort()
    for (const k of Object.keys(STATS)) {
      const [name, school, v] = NCAA[s][k], hit = race(all.filter((m) => plain(m.name) === plain(name)), k).concat(all.filter((m) => plain(m.name) === plain(name)).map((m) => ({ m, v: null })))
      // the NCAA's man has to be one of ours, with the NCAA's number: to 2%, since ESPN's box and the scorer's final count can part by a
      // rebound or two, and more by the share of his team's games that have no box
      const best = hit.sort((x, y) => Math.abs((x.v ?? 9) * (STATS[k][1] ? 100 : 1) - v) - Math.abs((y.v ?? 9) * (STATS[k][1] ? 100 : 1) - v))[0], x = best && best.m.n[STATS[k][0]] / (STATS[k][1] ? best.m.n[STATS[k][1]] / 100 : best.m.gp)
      if (!best || Math.abs(x - v) > (0.02 + best.m.missing / best.m.games) * v) bad.push(`${s} ${k}: the NCAA has ${name}, ${school}, ${v}; our logs ${best ? x.toFixed(2) + (best.m.missing ? ' with ' + best.m.missing + ' games missing' : '') : 'nobody by that name'}`)
      if (best) add(best.m.id, s, k, null, v)
      for (const c of leagues) {
        const R = race(all.filter((m) => of(m) === c), k)
        if (!R.length) continue
        const top = shown(k, R[0].v), won = R.filter((r) => R[0].v - r.v < 1e-9), near = R.filter((r) => r.v >= R[0].v * (1 - CLOSE))
        if (near.length > 1 && near.some((r) => r.m.missing)) { open.push(`${s} ${c} ${k}`); continue }
        for (const r of won) if (!best || r.m.id !== best.m.id) add(r.m.id, s, k, c, top)
      }
    }
  }
  return { file: { seasons, men }, bad, open }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { file, bad, open } = build()
  if (process.argv.includes('--check')) {
    const has = existsSync(OUT) ? unzip(OUT) : { men: {} }, only = (m) => JSON.stringify(Object.entries(m).map(([id, L]) => [id, L.filter((x) => file.seasons.includes(x[0]))]).filter(([, L]) => L.length).sort())
    if (only(has.men) !== only(file.men)) bad.push('titles.json.gz is not what the game logs say: run node tools/savant-cbb/titles.mjs')
  }
  if (bad.length) { console.error(bad.join('\n')); process.exit(1) }
  if (!process.argv.includes('--check')) { const z = gzipSync(JSON.stringify(file), { level: 9 }); z[9] = 255; writeFileSync(OUT, z); console.log(z.length, 'bytes') }
  console.log('titles:', Object.keys(file.men).length, 'men,', Object.values(file.men).flat().length, 'titles,', file.seasons.length, 'seasons; too close to call with a game missing:', open.length)
}
