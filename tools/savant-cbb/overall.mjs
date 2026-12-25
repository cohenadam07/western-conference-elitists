// Check for overall value and the Top 20 page: value over any D1 player, not just at the position.
//
//   node --test tools/savant-cbb/overall.mjs        (part of check:savant-cbb and check:savant)
//   CBB_DIR=<a folder of season files> node --test tools/savant-cbb/overall.mjs      the same, on files not published yet
//
// A second calculation, from the published parts of each season's table and nothing of the Python's: the stored rate,
// the position worths and the possessions give every value back; the replacement level is found again from the pool.
// Tables built before overall value existed have no column for it and are skipped, and the test says how many.
import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const DIR = process.env.CBB_DIR || path.join(ROOT, 'public', 'cbb')
const gz = (p) => JSON.parse(gunzipSync(readFileSync(p)).toString('utf8'))
const all = readdirSync(path.join(DIR, 's')).filter((f) => f.endsWith('.json.gz')).map((f) => gz(path.join(DIR, 's', f)))
const docs = all.filter((d) => d.values.ovalue)
const frozen = JSON.parse(readFileSync(path.join(ROOT, 'pipeline/college/position_worth.json'), 'utf8'))
const quantile = (a, p) => { const s = a.slice().sort((x, y) => x - y), k = (s.length - 1) * p, i = Math.floor(k); return s[i] + (k - i) * ((s[i + 1] ?? s[i]) - s[i]) }

test('either every season has overall value or none does yet', (t) => {
  t.diagnostic(`${docs.length} of ${all.length} season tables have it`)
  if (docs.length && docs.length < all.length) assert.fail(`only ${docs.map((d) => d.season).join(', ')}: run build.py --revalue on the rest`)
})

test('every value comes back from the rate, the position and the possessions', { skip: !docs.length }, () => {
  let n = 0
  for (const d of docs) {
    assert.deepEqual(d.overall.worth, frozen.worth, `${d.season}: position worths`)
    const pool = []
    d.players.forEach((p, i) => { const r = d.vparts.rate[i]; if (p[C.qual] && M.ok(r)) pool.push(r + frozen.worth[p[C.pos]]) })
    assert.ok(Math.abs(quantile(pool, 0.25) - d.overall.repl) < 0.011, `${d.season}: replacement ${quantile(pool, 0.25)} against ${d.overall.repl}`)
    d.players.forEach((p, i) => {
      const v = d.values.ovalue.r[i], r = d.vparts.rate[i], poss = +d.samples.poss[i] || 0
      assert.equal(M.ok(v), M.ok(d.values.value.r[i]), `${d.season} ${p[C.name]}: one value and not the other`)
      if (!M.ok(v)) return
      const want = (r + frozen.worth[p[C.pos]] - d.overall.repl) * poss / 100
      assert.ok(Math.abs(want - v) < 0.06 + poss * 0.00006, `${d.season} ${p[C.name]}: ${want} against ${v}`)
      n++
    })
  }
  assert.ok(n > 50000, `only ${n} player-seasons`)
})

test('it is read against all of D1, whatever pool the reader picked', () => {
  // four guards and four centers, all qualified: at a position the best center is 1st of 4, on this he is 1st of 8
  const row = (id, pos, v) => { const p = []; p[C.id] = id; p[C.name] = id; p[C.pos] = pos; p[C.qual] = 1; p[C.conf] = '2'; p[C.age] = 20; return { p, v } }
  const men = [['a', 'Guard', 10], ['b', 'Guard', 20], ['c', 'Guard', 30], ['d', 'Guard', 90], ['e', 'Center', 40], ['f', 'Center', 50], ['g', 'Center', 60], ['h', 'Center', 70]].map((x) => row(...x))
  const doc = { season: '2025-26', players: men.map((m) => m.p), values: { ovalue: { r: men.map((m) => m.v) } }, samples: { poss: men.map(() => 999) } }
  const reg = { min_pool: 2, high_major: ['2'] }
  const st = { key: 'ovalue', unit: 'num1', start: '2009-10', sample: 'poss', pool: 'all' }
  for (const poolName of ['pos', 'hm', 'conf', 'age', 'all']) {
    const r = M.row(doc, reg, st, 7, { poolName })
    assert.equal(r.pool.name, 'all', poolName)
    assert.equal(r.poolN, 8, poolName)
    assert.equal(r.pct, 81, poolName)
  }
  assert.equal(M.row(doc, reg, { ...st, pool: undefined }, 7, { poolName: 'pos' }).poolN, 4)
  assert.deepEqual(M.topOverall(doc, 3), { of: 8, ids: [3, 7, 6] })
  assert.equal(M.topOverall({ ...doc, values: {} }), null)
})

test('by hand: known seasons land where they should', { skip: !docs.length }, () => {
  const at = (s) => docs.find((d) => d.season === s)
  const first = (s) => { const d = at(s); return d.players[M.topOverall(d, 1).ids[0]][C.name] }
  assert.equal(first('2018-19'), 'Zion Williamson')
  assert.equal(first('2020-21'), 'Luka Garza')
  assert.equal(first('2023-24'), 'Zach Edey')
  assert.equal(first('2025-26'), 'Cameron Boozer')
  // an outside list: the Wooden Award winner of every finished season to 2024-25 is in our top 20
  const won = { '2009-10': 'Evan Turner', '2010-11': 'Jimmer Fredette', '2013-14': 'Doug McDermott', '2014-15': 'Frank Kaminsky', '2015-16': 'Buddy Hield', '2016-17': 'Frank Mason III', '2017-18': 'Jalen Brunson', '2018-19': 'Zion Williamson', '2019-20': 'Obi Toppin', '2020-21': 'Luka Garza', '2021-22': 'Oscar Tshiebwe', '2022-23': 'Zach Edey', '2023-24': 'Zach Edey', '2024-25': 'Cooper Flagg' }
  for (const [s, who] of Object.entries(won)) { const d = at(s); assert.ok(M.topOverall(d, 20).ids.some((i) => d.players[i][C.name] === who), `${s}: ${who}`) }
})

test('no position owns the list', { skip: !docs.length }, () => {
  for (const d of docs) {
    const n = {}
    for (const i of M.topOverall(d, 20).ids) n[d.players[i][C.pos]] = (n[d.players[i][C.pos]] || 0) + 1
    assert.ok(Math.max(...Object.values(n)) <= 16, `${d.season}: ${JSON.stringify(n)}`)
  }
})

test('the page carries the Top 20 and its registry entry', () => {
  const html = readFileSync(path.join(ROOT, 'public/college-basketball-savant.html'), 'utf8')
  assert.match(html, /h==='top-20'\)p=vTop20\(\)/)
  if (!docs.length || !existsSync(path.join(DIR, 'registry.json.gz'))) return
  const st = gz(path.join(DIR, 'registry.json.gz')).stats.find((x) => x.key === 'ovalue')
  assert.equal(st.pool, 'all')
  assert.equal(st.gt_side, 'in')
})
