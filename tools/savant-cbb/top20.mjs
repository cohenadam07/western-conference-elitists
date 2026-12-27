// Check for the Top 20 page (savant-cbb.js topSeasons, page-src/05g-top20.js): the player rating times possessions.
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

test('every season: the same 20 from a second calculation', { skip }, () => {
  for (const d of docs) {
    // the long way round: a plain table, offense and defense apart, and the cut found by sorting the totals alone
    const men = d.players.map((p, i) => ({ id: String(p[C.id]), q: p[C.qual], r: d.values.prtg.r[i], od: d.values.prtg_o.r[i] + d.values.prtg_d.r[i], n: d.samples.poss[i] })).filter((m) => m.q && m.r !== null && m.n !== null && m.n !== undefined)
    const left = men.map((m) => ({ ...m, z: m.od / (100 / m.n) })), T = M.topSeasons(d, 20)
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
  assert.deepEqual(M.topSeasons(d, 5).rows.map((r) => d.players[r.i][C.name]), ['Cameron Boozer', 'Yaxel Lendeborg', 'Jeremy Fears Jr.', 'Zuby Ejiofor', 'Bruce Thornton'])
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
