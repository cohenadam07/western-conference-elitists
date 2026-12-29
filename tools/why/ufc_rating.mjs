/* Does our UFC rating pick winners? Each man's rating as it stood walking in, against who won. Fights since 2010 where both
   men had three UFC fights behind them, and beside it the plainest rival: whoever had won more of his UFC fights.
   Writes research/why-care/ufc-rating.json.
     node tools/why/ufc_rating.mjs */
import fs from 'node:fs'

const ROOT = new URL('../../', import.meta.url)

/* fights: [{ date, f: [{ id, res, elo }, { id, res, elo }] }] */
export function grade(fights, { since = '2010', least = 3 } = {}) {
  const past = {}, o = { fights: 0, right: 0, both: 0, rating: 0, record: 0, bins: {} }
  for (const { date, f: [a, b] } of [...fights].sort((x, y) => x.date < y.date ? -1 : x.date > y.date ? 1 : 0)) {
    if (!(a.res === 'W' && b.res === 'L') && !(a.res === 'L' && b.res === 'W')) continue
    const pa = past[a.id] ||= [0, 0], pb = past[b.id] ||= [0, 0]
    if (date >= since && Math.min(pa[0] + pa[1], pb[0] + pb[1]) >= least && a.elo && b.elo && a.elo !== b.elo) {
      const up = a.elo > b.elo ? a : b, won = up.res === 'W', p = 1 / (1 + 10 ** (-Math.abs(a.elo - b.elo) / 400))
      o.fights++; o.right += won
      const t = o.bins[Math.floor(p * 20) * 5] ||= { fights: 0, said: 0, won: 0 }
      t.fights++; t.said += p; t.won += won
      const wa = pa[0] / (pa[0] + pa[1]), wb = pb[0] / (pb[0] + pb[1])
      if (wa !== wb) { o.both++; o.rating += won; o.record += (wa > wb ? a : b).res === 'W' }
    }
    pa[a.res === 'W' ? 0 : 1]++; pb[b.res === 'W' ? 0 : 1]++
  }
  return o
}

if (process.argv[1] && import.meta.url.endsWith(process.argv[1].split('/').pop())) {
  const o = grade(Object.values(JSON.parse(fs.readFileSync(new URL('public/ufc-savant-fights.json', ROOT))))), pc = (a, b) => +(100 * a / b).toFixed(1)
  const out = { since: 2010, least_fights_each: 3, fights: o.fights, rating_right: pc(o.right, o.fights), same_fights: { fights: o.both, rating_right: pc(o.rating, o.both), better_record_right: pc(o.record, o.both) },
    said_and_won: Object.values(o.bins).map((t) => ({ fights: t.fights, said: pc(t.said, t.fights), won: pc(t.won, t.fights) })) }
  fs.writeFileSync(new URL('research/why-care/ufc-rating.json', ROOT), JSON.stringify(out, null, 1) + '\n')
  console.log(JSON.stringify(out))
}
