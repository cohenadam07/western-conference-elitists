// Check for Savant value, once the Top 20 (savant-cbb.js topSeasons, page-src/05g-seasons.js): Savant value,
// the player rating without its recruiting part, times possessions.
//
//   node --test tools/savant-cbb/top20.mjs        (part of check:savant-cbb and check:savant)
//   CBB_DIR=<a folder like public/cbb> node --test tools/savant-cbb/top20.mjs       the same, on files not published yet
//
// Tables built before the player rating existed have no column and are skipped.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const DIR = path.join(process.env.CBB_DIR || path.join(ROOT, 'public', 'cbb'), 's')
const docs = readdirSync(DIR).filter((f) => f.endsWith('.json.gz')).sort().map((f) => JSON.parse(gunzipSync(readFileSync(path.join(DIR, f))).toString('utf8'))).filter((d) => d.values.prtg)
const skip = docs.length ? false : 'no published table has the player rating yet'

/* a made-up season: [name, rating, possessions, qualified] */
function made(men) {
  const at = (n, id, q) => { const p = []; p[C.id] = id; p[C.name] = n; p[C.pos] = 'Guard'; p[C.qual] = q; return p }
  return { season: '2025-26', players: men.map((m, i) => at(m[0], m[4] || String(i), m[3] !== false)), values: { prtg: { r: men.map((m) => m[1]) } }, samples: { poss: men.map((m) => m[2]) } }
}

test('by hand: the total and the order', () => {
  const T = M.topSeasons(made([['Star, half the minutes', 10, 900], ['Star who never sits', 6, 2000], ['Regular', 2, 1500], ['Replacement', -2, 1000], ['Below', -6, 1000]]))
  assert.equal(T.of, 5)
  assert.deepEqual(T.rows.map((r) => [r.i, r.total, r.rank]), [[1, 120, 1], [0, 90, 2], [2, 30, 3], [3, -20, 4], [4, -60, 5]])
})

test('by hand: an average man adds nothing however much he plays, and the pool he is in changes nobody', () => {
  const men = [['a', 0, 2500], ['b', 8.5, 640], ['c', -3, 100]]
  assert.deepEqual(M.topSeasons(made(men)).rows.map((r) => r.total), [54.4, 0, -3])
  assert.equal(M.topSeasons(made([...men, ['d', -9, 1000], ['e', -9, 1000]])).rows[0].total, 54.4)
})

test('by hand: a blowout does not count against him', () => {
  // two men, same rating, 30 of 40 minutes while the game is alive. One team never blows anyone out. The other's does: 1,000 of
  // its possessions, 200 of them garbage time he sat through, so he played 600 and is on the floor for 600 of 800 live ones
  const d = made([['Close games', 10, 750], ['Blowouts', 10, 600], ['Sits in close games too', 10, 500]])
  Object.assign(d.samples, { poss_g: [750, 600, 500], on_poss: [750, 600, 400], off_poss: [250, 200, 400], on_poss_g: [750, 600, 500], off_poss_g: [250, 400, 500] })
  assert.deepEqual(M.topSeasons(d).rows.map((r) => [r.i, r.poss, r.full, r.total, r.rank]), [[0, 750, 750, 75, 1], [1, 600, 750, 75, 1], [2, 500, 500, 50, 3]])
})

test('no lineups, or a man never on a clean one: the possessions he played, garbage time in', () => {
  const d = made([['a', 10, 500], ['b', 10, 400]])
  d.samples.poss_g = [600, 450]
  assert.deepEqual(M.topSeasons(d).rows.map((r) => r.full), [600, 450])
  Object.assign(d.samples, { on_poss: [0, null], off_poss: [0, null], on_poss_g: [0, null], off_poss_g: [0, null] })
  assert.deepEqual(M.topSeasons(d).rows.map((r) => r.full), [600, 450])
})

test('left out: not qualified, no rating, no possessions; a tie shares its rank and goes by id', () => {
  const men = [['b', 5, 1000, true, '20'], ['a', 5, 1000, true, '10'], ['c', 1, 1000], ['never qualified', 30, 90, false], ['no rating', null, 1500], ['no possessions', 9, null]]
  for (const l of [men, [...men].reverse()]) {
    const d = made(l), T = M.topSeasons(d)
    assert.deepEqual(T.rows.map((r) => [d.players[r.i][C.name], r.rank]), [['a', 1], ['b', 1], ['c', 3]])
  }
})

test('a season without ratings says so, and one with nobody qualified is empty, not a crash', () => {
  assert.equal(M.topSeasons({ players: [], values: {}, samples: {} }), null)
  assert.deepEqual(M.topSeasons(made([['x', 4, 50, false]])).rows, [])
})

// By hand, from a table with full_games.py's column: it is what counts, and a man's lost games are in his games, possessions and rating
test('by hand: lost games are back in', () => {
  const d = made([['Lost two', 10, 1000], ['Lost none', 10, 1100]])
  d.players[0][C.gp] = 31; d.players[1][C.gp] = 33
  d.full = { poss: [1150, 1200], back: { 0: [2, 100, 0.5] } }
  assert.deepEqual(M.topSeasons(d).rows.map((r) => [r.i, r.gp, r.poss, r.rate, r.full, r.total]), [[0, 33, 1100, 10.5, 1150, 120.8], [1, 33, 1100, 10, 1200, 120]])
})

/* the long way, from the game logs on the site and not from doc.full: every game a man played, one at a time. The season's lost games come from
   the seed. What he counts for in a game decided by 15 or more is his share of the closer ones, pulled toward his whole season's by five games, unless
   he played under two fifths of that. */
const gz = (p) => JSON.parse(gunzipSync(readFileSync(p)))
const SEED = gz(path.join(ROOT, 'pipeline/college/seed/lost_games.json.gz'))
function played(season) {
  const G = gz(path.join(DIR, '..', 'games', season + '.json.gz')), g = new Map(G.rows.map((r) => [r[0], r])), at = (k) => G.cols.indexOf(k), men = new Map(), box = season < '2022-23'
  for (const f of readdirSync(path.join(DIR, '..', 't', season))) {
    const t = gz(path.join(DIR, '..', 't', season, f))
    for (const [k, rows] of Object.entries(t.log)) for (const r of rows) {
      const x = g.get(r[0])
      if (r[22] || !r[7] || (box && !(x && x[at('box_ok')]))) continue
      const id = String(t.roster[k][0])
      if (!men.has(id)) men.set(id, [])
      men.get(id).push([r[7], 40 + 5 * ((x && x[at('ot')]) || 0), r[5] - r[6]])
    }
  }
  return men
}
function multiple(L) {
  const part = ([m, len]) => Math.min(1, m / len), mean = (l) => l.reduce((a, b) => a + part(b), 0) / l.length, close = L.filter((x) => Math.abs(x[2]) < 15)
  const usual = ((close.length ? mean(close) * close.length : 0) + 5 * mean(L)) / (close.length + 5)
  let a = 0, b = 0
  for (const x of L) { a += x[1] * (Math.abs(x[2]) >= 15 && part(x) >= 0.4 * usual ? usual : part(x)); b += x[1] * part(x) }
  return a / b
}
// for a table built before Dec 30, 2026: what he would have played had he kept, all game, to his part of the team's undecided possessions
const lift = (s, i) => {
  const [a, b, x, y] = ['on_poss', 'off_poss', 'on_poss_g', 'off_poss_g'].map((k) => (s[k] ? s[k][i] : null))
  if ([a, b, x, y].some((v) => v === null || v === undefined) || !a || !x) return 1
  return ((x + y) * a) / (a + b) / x
}
test('every season: the same 20 from a second calculation', { skip }, () => {
  for (const d of docs) {
    const L = d.full ? played(d.season) : null, lost = (d.full && SEED[d.season]) || {}
    const more = (id) => (lost[id] ? lost[id].g.reduce((a, g) => a + g[4], 0) : 0), k = (id, i) => (L ? multiple([...(L.get(id) || []), ...(lost[id] ? lost[id].g.map((g) => [g[1], 40 + 5 * g[2], g[3]]) : [])]) : lift(d.samples, i))
    // the long way round: a plain table, offense and defense apart, and the cut found by sorting the totals alone
    const men = d.players.map((p, i) => ({ id: String(p[C.id]), q: p[C.qual], r: d.values.prtg.r[i], od: d.values.prtg_o.r[i] + d.values.prtg_d.r[i] - d.rparts.recruiting[i] + ((lost[String(p[C.id])] || {}).r || 0), n: d.samples.poss_g[i] === null ? null : d.samples.poss_g[i] + more(String(p[C.id])), k: p[C.qual] ? k(String(p[C.id]), i) : 1 })).filter((m) => m.q && m.r !== null && m.n !== null && m.n !== undefined)
    const left = men.map((m) => ({ ...m, z: m.od / (100 / Math.round(m.n * m.k)) })), T = M.topSeasons(d, 20)
    assert.equal(T.of, men.length)
    assert.equal(T.rows.length, 20)
    const cut = left.map((m) => m.z).sort((a, b) => b - a)[19]
    for (const r of T.rows) {
      const m = left.find((x) => x.id === String(d.players[r.i][C.id]) && x.n === r.poss)
      assert.ok(Math.abs(m.z - r.total) <= 0.0501, `${d.season} ${d.players[r.i][C.name]}: ${r.total} against ${m.z}`)
      assert.ok(m.z >= cut - 0.11, `${d.season} ${d.players[r.i][C.name]} is not one of the best 20`)
      assert.equal(r.rank, 1 + T.rows.filter((x) => x.total > r.total).length)
    }
  }
})

// Adam was shown Keaton Wagler fifth; Tyler Tanner passed him on Dec 30, 2026, when the credit for blowouts became the same rule every season
test('the top five of 2025-26, to the man', { skip: skip || (docs.some((d) => d.season === '2025-26') ? false : '2025-26 not in this folder') }, () => {
  const d = docs.find((x) => x.season === '2025-26')
  assert.deepEqual(M.topSeasons(d, 5).rows.map((r) => d.players[r.i][C.name]), ['Cameron Boozer', 'Yaxel Lendeborg', 'Jeremy Fears Jr.', 'Zuby Ejiofor', 'Tyler Tanner'])
})

// The national player of the year (Wooden Award) of each finished season on the site, from the award's own list
const WOODEN = { '2009-10': 'Evan Turner', '2010-11': 'Jimmer Fredette', '2011-12': 'Anthony Davis', '2012-13': 'Trey Burke', '2013-14': 'Doug McDermott', '2014-15': 'Frank Kaminsky', '2015-16': 'Buddy Hield', '2016-17': 'Frank Mason III', '2017-18': 'Jalen Brunson', '2018-19': 'Zion Williamson', '2019-20': 'Obi Toppin', '2020-21': 'Luka Garza', '2021-22': 'Oscar Tshiebwe', '2022-23': 'Zach Edey', '2023-24': 'Zach Edey', '2024-25': 'Cooper Flagg' }
test('outside check: where the Wooden Award winner stands', { skip }, () => {
  const out = []
  for (const d of docs.filter((x) => WOODEN[x.season])) {
    const r = M.topSeasons(d, 1e4).rows.find((x) => d.players[x.i][C.name] === WOODEN[d.season])
    assert.ok(r, `${d.season}: ${WOODEN[d.season]} not found`)
    out.push([d.season, WOODEN[d.season], r.rank])
  }
  console.log(out.map((x) => x.join(' ')).join('; '))
  assert.ok(out.filter((x) => x[2] <= 20).length >= 0.9 * out.length, 'the award winners should be on the list')
})
