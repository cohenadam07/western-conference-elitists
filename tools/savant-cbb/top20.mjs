// Check for Best seasons, once the Top 20 (savant-cbb.js topSeasons, page-src/05g-seasons.js): Savant value,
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

// the long way: what he would have played had he kept, all game, to his part of the team's undecided possessions
const lift = (s, i) => {
  const [a, b, x, y] = ['on_poss', 'off_poss', 'on_poss_g', 'off_poss_g'].map((k) => (s[k] ? s[k][i] : null))
  if ([a, b, x, y].some((v) => v === null || v === undefined) || !a || !x) return 1
  return ((x + y) * a) / (a + b) / x
}
test('every season: the same 20 from a second calculation', { skip }, () => {
  for (const d of docs) {
    // the long way round: a plain table, offense and defense apart, and the cut found by sorting the totals alone
    const men = d.players.map((p, i) => ({ id: String(p[C.id]), q: p[C.qual], r: d.values.prtg.r[i], od: d.values.prtg_o.r[i] + d.values.prtg_d.r[i] - d.rparts.recruiting[i], n: d.samples.poss_g[i], k: lift(d.samples, i) })).filter((m) => m.q && m.r !== null && m.n !== null && m.n !== undefined)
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

test('the 2025-26 list Adam was shown, to the man', { skip: skip || (docs.some((d) => d.season === '2025-26') ? false : '2025-26 not in this folder') }, () => {
  const d = docs.find((x) => x.season === '2025-26')
  assert.deepEqual(M.topSeasons(d, 5).rows.map((r) => d.players[r.i][C.name]), ['Cameron Boozer', 'Yaxel Lendeborg', 'Jeremy Fears Jr.', 'Zuby Ejiofor', 'Keaton Wagler'])
})

// The national player of the year (Wooden Award) of each finished season on the site, from the award's own list
const WOODEN = { '2009-10': 'Evan Turner', '2010-11': 'Jimmer Fredette', '2013-14': 'Doug McDermott', '2014-15': 'Frank Kaminsky', '2015-16': 'Buddy Hield', '2016-17': 'Frank Mason III', '2017-18': 'Jalen Brunson', '2018-19': 'Zion Williamson', '2019-20': 'Obi Toppin', '2020-21': 'Luka Garza', '2021-22': 'Oscar Tshiebwe', '2022-23': 'Zach Edey', '2023-24': 'Zach Edey', '2024-25': 'Cooper Flagg' }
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
