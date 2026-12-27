// Check for the three lists that rank players (Player ratings, Top 20, All-Savant Teams): where they live, the one player
// each page shows on all three (savant-cbb.js threeLists), and what the pages say the two numbers predict.
//
//   node --test tools/savant-cbb/lists.mjs        (part of check:savant-cbb and check:savant)
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const CBB = path.join(ROOT, 'public', 'cbb')
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))).toString('utf8'))
const seasons = readdirSync(path.join(CBB, 's')).map((f) => f.slice(0, 7)).sort()
const current = read('index').current
const docs = new Map(seasons.map((s) => [s, read('s/' + s)]))

test('the Players tab opens the player ratings, and All-Savant holds only the All-Savant Teams', () => {
  const nav = html.slice(html.indexOf('<nav class="nav"'), html.indexOf('</nav>', html.indexOf('<nav class="nav"')))
  assert.deepEqual([...nav.matchAll(/href="#([^"]+)" data-k="([^"]+)"/g)].map((m) => [m[1], m[2]]),
    [['ratings', 'players'], ['teams', 'teams'], ['predictions', 'predictions'], ['all-savant', 'allsavant'], ['leaders', 'leaders'], ['compare', 'compare']])
  assert.equal(html.match(/cur:'allsavant'/g).length, 1, 'one page lights up the All-Savant tab')
})

test('every address that was public before the tabs moved still opens its own page', () => {
  for (const [h, f] of [['all-savant', 'vAllSavant'], ['ratings', 'vRatings'], ['top-20', 'vTop20'], ['ratings/why', 'vWhy'], ['teams', 'vTeams'], ['leaders', 'vLeaders'], ['compare', 'vCompare']]) {
    assert.ok(html.includes(`else if(h==='${h}')p=${f}();`), h)
    assert.ok(html.includes(`function ${f}(`), f)
  }
  for (const k of ['ratings', 'top-20', 'all-savant']) assert.ok(html.includes(`threeWays('${k}',`), `${k} says how the three lists differ`)
  assert.ok(html.includes('href="#ratings/why"') && html.includes('class="back" href="#ratings"'), 'Why it matters can be reached, and left')
})

test('the Why? sheet opens, says what it is, and can always be closed', () => {
  assert.ok(html.includes('data-sheet="how"') && html.includes('<dialog class="sheet" id="how" closedby="any" aria-labelledby="howt">') && html.includes('id="howt"'))
  assert.ok(/<button type="button" class="shx" data-shut aria-label="Close">/.test(html), 'a close button')
  assert.ok(html.includes("!('closedBy' in HTMLDialogElement.prototype)"), 'a tap outside closes it on Safari, which has no closedby')
})

/* a made-up season: [name, rating, possessions, share of minutes] */
function made(men) {
  return { season: '2020-21', players: men.map((m, i) => { const p = []; p[C.id] = String(i); p[C.name] = m[0]; p[C.pos] = 'Guard'; p[C.qual] = true; return p }), values: { prtg: { r: men.map((m) => m[1]) }, min_share: { r: men.map((m) => m[3] ?? 80) } }, samples: { poss: men.map((m) => m[2]) } }
}
const first = (...ids) => ({ national: { 1: ids.map((id) => ({ id: String(id), slot: 'Guard' })) } })

test('by hand: the first-teamer who climbs furthest from the rating to the Top 20', () => {
  // by rating a b c d e; times possessions: d 160, b 90, c 80, a 50, e 10
  const d = made([['a', 10, 500], ['b', 9, 1000], ['c', 8, 1000], ['d', 7, 2286], ['e', 1, 1000]])
  assert.deepEqual(M.threeLists(d, first(1, 3)), { i: 3, rating: 4, top: 1, slot: 'Guard' })
  assert.equal(M.threeLists(d, first(1, 2)), null, 'second and third on both lists: nobody climbs')
  assert.equal(M.threeLists(d, first(0)), null, 'he falls, so he is no example')
})

test('by hand: nobody to show is null, not a crash', () => {
  const d = made([['a', 10, 500], ['b', 9, 1000, 40]])
  assert.equal(M.threeLists(d, first(1)), null, 'on under half his team’s minutes he has no national rank')
  assert.equal(M.threeLists(d, null), null)
  assert.equal(M.threeLists(d, { national: {} }), null)
  assert.equal(M.threeLists({ players: [], values: {}, samples: {} }, first(0)), null)
})

test('every season: his three places, counted a second way', () => {
  let shown = 0
  for (const [s, d] of docs) {
    const ast = read('allsavant/' + s), x = M.threeLists(d, ast)
    if (!x) continue
    shown++
    const id = String(d.players[x.i][C.id]), r = d.values.prtg.r
    assert.ok(ast.national['1'].some((p) => String(p.id) === id), `${s}: he is on the first team`)
    const better = d.players.filter((p, i) => p[C.qual] && d.values.min_share.r[i] >= 50 && r[i] !== null && r[i] > r[x.i]).length
    assert.equal(x.rating, better + 1, s)
    assert.equal(x.top, M.topSeasons(d, 1e5).rows.find((q) => q.i === x.i).rank, s)
    assert.ok(x.top <= 20 && x.top < x.rating, s)
  }
  console.log(`one player on all three lists in ${shown} of ${docs.size} seasons`)
  assert.ok(shown >= docs.size - 2)
})

// "What a team loses when he sits. Across more than 6,000 absences of three games or more, it tracked the drop closer than the rating did."
// A regular (20 minutes a night, 8 games or more) who missed three or more: his team's margin with him less without him, per 100,
// opponent and home court taken out, against each number times his minutes. The lineup parts are left out of both numbers: they
// come partly from the same games. Finished seasons only. First worked out in Python (COLLEGE-BASKETBALL-SAVANT.md).
const quantile = (v, q) => { const a = [...v].sort((x, y) => x - y), k = (a.length - 1) * q, i = Math.floor(k); return a[i] + (k - i) * ((a[i + 1] ?? a[i]) - a[i]) }
function corr(rows, k) {
  let w = 0, x = 0, y = 0
  for (const r of rows) { w += r.w; x += r.w * r[k]; y += r.w * r.drop }
  x /= w; y /= w
  let xy = 0, xx = 0, yy = 0
  for (const r of rows) { xy += r.w * (r[k] - x) * (r.drop - y); xx += r.w * (r[k] - x) ** 2; yy += r.w * (r.drop - y) ** 2 }
  return xy / Math.sqrt(xx * yy)
}
function absences(s) {
  const d = docs.get(s), T = new Map(read('teams/' + s).teams.map((t) => [String(t.id), t])), P = d.players
  const box = P.map((_, i) => (d.vparts.rate[i] == null ? null : ['scoring', 'playmaking', 'rebounding', 'defense'].reduce((a, k) => a + (d.vparts[k][i] || 0), 0)))
  const rating = P.map((_, i) => (d.values.prtg.r[i] == null ? null : d.values.prtg.r[i] - (d.rparts.lineups[i] || 0)))
  const low = {}
  for (const pos of new Set(P.map((p) => p[C.pos]))) low[pos] = quantile(P.map((p, i) => (p[C.qual] && p[C.pos] === pos ? box[i] : null)).filter((v) => v !== null), 0.25)
  const base = quantile(P.map((p, i) => (p[C.qual] ? rating[i] : null)).filter((v) => v !== null), 0.25)
  const at = new Map()
  P.forEach((p, i) => { if (!at.has(String(p[C.id]))) at.set(String(p[C.id]), i) })
  const out = []
  for (const f of readdirSync(path.join(CBB, 't', s))) {
    const t = JSON.parse(gunzipSync(readFileSync(path.join(CBB, 't', s, f)))), me = T.get(String(t.team)), G = new Map()
    if (!me) continue
    for (const [gid, , opp, home, neutral, pf, pa] of t.results) {
      const o = T.get(String(opp))
      if (o && o.net != null) G.set(gid, (100 * (pf - pa)) / me.tempo + o.net - (neutral ? 0 : home ? 4.5 : -4.5))
    }
    const all = [...G.values()].reduce((a, b) => a + b, 0)
    for (const [k, log] of Object.entries(t.log)) {
      const mine = log.filter((g) => g[7] > 0 && G.has(g[0])), n = mine.length, miss = G.size - n, i = at.get(String(t.roster[k][0]))
      const mpg = mine.reduce((a, g) => a + g[7], 0) / n
      if (n < 8 || miss < 3 || mpg < 20 || i === undefined || box[i] === null || rating[i] === null) continue
      const on = mine.reduce((a, g) => a + G.get(g[0]), 0)
      out.push({ drop: on / n - (all - on) / miss, w: 1 / (1 / n + 1 / miss), value: ((box[i] - low[P[i][C.pos]]) * mpg) / 40, rating: ((rating[i] - base) * mpg) / 40, games: miss })
    }
  }
  return out
}
test('what the pages say Savant value predicts still holds, and the count they give', () => {
  const rows = seasons.filter((s) => s !== current).flatMap(absences), v = corr(rows, 'value'), r = corr(rows, 'rating')
  console.log(`${rows.length} absences, ${rows.reduce((a, x) => a + x.games, 0)} games missed: Savant value ${v.toFixed(3)}, player rating ${r.toFixed(3)}`)
  assert.ok(v > r + 0.01, 'the pages say Savant value tracks the drop closer')
  const said = +html.match(/more than ([\d,]+) absences/)[1].replace(',', '')
  assert.ok(rows.length > said && rows.length < said + 1500, `the pages say more than ${said} absences, and there are ${rows.length}`)
})
