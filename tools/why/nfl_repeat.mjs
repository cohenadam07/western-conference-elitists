/* How well one NFL season of our adjusted numbers matches the same man's next one, from the finished cards the site serves.
   Correlation weighted by the smaller season's plays (a cousin of research/nfl-adjusted-epa/positions/cards.py, which did
   the same in pandas while the numbers were being built). Writes research/why-care/nfl-repeat.json.
     node tools/why/nfl_repeat.mjs */
import fs from 'node:fs'

const ROOT = new URL('../../', import.meta.url)

/* pairs of [this season, next season, weight] */
export function corr(pairs) {
  let W = 0, mx = 0, my = 0
  for (const [x, y, w] of pairs) { W += w; mx += w * x; my += w * y }
  mx /= W; my /= W
  let xy = 0, xx = 0, yy = 0
  for (const [x, y, w] of pairs) { xy += w * (x - mx) * (y - my); xx += w * (x - mx) ** 2; yy += w * (y - my) ** 2 }
  return xy / Math.sqrt(xx * yy)
}

/* men at one position with enough plays in two seasons in a row */
export function pairs(data, key, den, least, pos) {
  const by = {}
  for (const y of Object.keys(data)) for (const p of data[y].players) {
    if (+y < 2013 || p.pos !== pos || p.m[key] == null || !((p.d[den] || 0) >= least)) continue
    ;(by[y] ||= {})[p.id] = [p.m[key], p.d[den]]
  }
  const out = []
  for (const y of Object.keys(by)) for (const [id, [v, n]] of Object.entries(by[y])) {
    const b = by[+y + 1] && by[+y + 1][id]
    if (b) out.push([v, b[0], Math.min(n, b[1])])
  }
  return out
}

export const STATS = [
  ['prsspass', 'dpsnap', 250, ['ED', 'DI']],
  ['epasnx', 'opsnap', 150, ['WR', 'TE']], ['rushepa', 'dpsnap', 250, ['ED', 'DI']], ['covepa', 'dpsnap', 250, ['CB', 'S', 'LB']],
  ['rsepa', 'drsnap', 150, ['ED', 'DI', 'LB', 'CB', 'S']], ['pepax', 'punt', 40, ['P']], ['fgpax', 'fga', 20, ['K']]
]

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const data = JSON.parse(fs.readFileSync(new URL('public/football-savant-data.json', ROOT))).data
  const live = JSON.parse(fs.readFileSync(new URL('public/football-savant-current.json', ROOT))).data
  for (const y of Object.keys(live)) delete data[y]                      // a season still being played is not a season
  const seasons = Object.keys(data).map(Number).filter((y) => y >= 2013), out = { seasons: [Math.min(...seasons), Math.max(...seasons)], repeats: {} }
  for (const [key, den, least, at] of STATS) for (const pos of at) {
    const p = pairs(data, key, den, least, pos)
    out.repeats[`${key}.${pos}`] = { r: +corr(p).toFixed(3), pairs: p.length, least: `${least} ${den}` }
  }
  /* what a starter's season looks like, for the "about 3 points a game" lines */
  const last = data[Math.max(...seasons)].players, mid = (a) => a.sort((x, y) => x - y)[Math.floor(a.length / 2)]
  out.starters = {
    qb_dropbacks_per_game: +mid(last.filter((p) => p.pos === 'QB' && p.d.db >= 400).map((p) => p.d.db / p.d.g)).toFixed(1),
    most_targets_in_a_season: Math.max(...seasons.flatMap((y) => data[y].players.map((p) => p.d.tgt || 0)))
  }
  fs.writeFileSync(new URL('research/why-care/nfl-repeat.json', ROOT), JSON.stringify(out, null, 1) + '\n')
  console.log(JSON.stringify(out, null, 1))
}
