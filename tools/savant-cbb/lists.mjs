// Check for the three lists that rank players (Player ratings, Top 20, All-Savant Teams): where they live, each player's
// place on all three (savant-cbb.js places), and what the pages say the two numbers predict.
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

test('four tabs: Leaders opens the player ratings, and All-Savant holds only the All-Savant Teams', () => {
  const nav = html.slice(html.indexOf('<nav class="nav"'), html.indexOf('</nav>', html.indexOf('<nav class="nav"')))
  assert.deepEqual([...nav.matchAll(/href="#([^"]+)" data-k="([^"]+)"/g)].map((m) => [m[1], m[2]]),
    [['ratings', 'leaders'], ['teams', 'teams'], ['predictions', 'predictions'], ['all-savant', 'allsavant']])
  assert.ok(!/cur:'(players|compare)'/.test(html), 'no page lights up a tab that is gone')
  assert.ok(html.includes("LISTS.slice(0,2).concat([['leaders','Every stat']])"), 'the ratings, the Top 20 and every other stat share the Leaders tab')
  assert.equal(html.match(/href="#compare"/g).length, 2, 'Compare is reached from a player and from Every stat')
  assert.equal(html.match(/cur:'allsavant'/g).length, 1, 'one page lights up the All-Savant tab')
})

test('every address that was public before the tabs moved still opens its own page', () => {
  for (const [h, f] of [['all-savant', 'vAllSavant'], ['ratings', 'vRatings'], ['top-20', 'vTop20'], ['ratings/why', 'vWhy'], ['teams', 'vTeams'], ['leaders', 'vLeaders'], ['compare', 'vCompare']]) {
    assert.ok(html.includes(`else if(h==='${h}')p=${f}();`), h)
    assert.ok(html.includes(`function ${f}(`), f)
  }
  for (const k of ['ratings', 'top-20', 'all-savant', 'leaders']) assert.ok(html.includes(`listTop('${k}'`), `${k} says how the three lists differ`)
  assert.ok(['cbb.prtg','cbb.top20','cbb.value'].every((k) => html.includes(`'<wce-why k="${k}"></wce-why>'`)), 'and each has the light bulb')
  assert.ok(html.includes('href="#ratings/why"') && html.includes('class="back" href="#ratings"'), 'Why it matters can be reached, and left')
})

test('the sheet on how the lists differ opens, says what it is, and can always be closed', () => {
  assert.ok(html.includes('data-sheet="how"') && html.includes('<dialog class="sheet" id="how" closedby="any" aria-labelledby="howt">') && html.includes('id="howt"'))
  assert.ok(/<button type="button" class="shx" data-shut aria-label="Close">/.test(html), 'a close button')
  assert.ok(html.includes("!('closedBy' in HTMLDialogElement.prototype)"), 'a tap outside closes it on Safari, which has no closedby')
})

/* a made-up season: [name, rating, possessions, share of minutes, Savant value, qualified] */
function made(men) {
  return { season: '2020-21', players: men.map((m, i) => { const p = []; p[C.id] = String(i); p[C.name] = m[0]; p[C.pos] = 'Guard'; p[C.qual] = m[5] ?? true; return p }), values: { prtg: { r: men.map((m) => m[1]) }, min_share: { r: men.map((m) => m[3] ?? 80) }, value: { r: men.map((m) => m[4] ?? 0) } }, samples: { poss: men.map((m) => m[2]) } }
}

test('by hand: one man, a different place on each list', () => {
  // by rating a b c d e; times possessions: d 160, b 90, c 80, a 50, e 10; by value b d c a e
  const d = made([['a', 10, 500, 80, 20], ['b', 9, 1000, 80, 90], ['c', 8, 1000, 80, 40], ['d', 7, 2286, 80, 60], ['e', 1, 1000, 80, 5]])
  const at = M.places(d, { national: { 1: [{ id: '1' }], 2: [{ id: '3' }], 3: [] } })
  const ranks = (i) => { const x = at(i); return [x.rating.rank, x.top.rank, x.value.rank, x.team] }
  assert.deepEqual([0, 1, 2, 3, 4].map(ranks), [[1, 4, 4, null], [2, 2, 1, 1], [3, 3, 3, null], [4, 1, 2, 2], [5, 5, 5, null]])
})

test('by hand: a list that does not rank him says so, and never a zero or a crash', () => {
  const d = made([['a', 10, 500], ['b', 9, 1000, 40], ['c', 8, 900, 20, 3, false]])
  const at = M.places(d, null)
  assert.equal(at(1).rating, null, 'under half his team’s minutes: no national rating rank')
  assert.equal(at(1).top.rank, 1)
  assert.deepEqual(at(2), { rating: null, top: null, value: null, team: null }, 'not qualified: on none of the three')
  const bare = { players: d.players, values: {}, samples: d.samples }
  assert.deepEqual(M.places(bare, { national: {} })(0), { rating: null, top: null, value: null, team: null })
})

test('the slider: 1st at the right end, even steps for each ten times, never off the track', () => {
  assert.deepEqual([1, 10, 100, 1000, 4000].map((r) => +M.slide(r).toFixed(6)), [1, 0.666667, 0.333333, 0, 0])
})

test('every season: the places, counted a second way, and the All-Savant Teams agree with them', () => {
  let men = 0
  for (const [s, d] of docs) {
    const ast = read('allsavant/' + s), at = M.places(d, ast), P = d.players, V = d.values, T = M.topSeasons(d, 1e5).rows
    const row = new Map(P.map((p, i) => [String(p[C.id]), i]))
    const rated = P.map((_, i) => i).filter((i) => P[i][C.qual] && V.min_share.r[i] >= 50 && V.prtg.r[i] !== null)
    for (const i of [...rated.slice(0, 40), ...T.slice(0, 20).map((r) => r.i)]) {
      const x = at(i), pool = P.map((_, j) => j).filter((j) => P[j][C.qual] && P[j][C.pos] === P[i][C.pos] && V.value.r[j] !== null)
      if (rated.includes(i)) assert.equal(x.rating.rank, 1 + rated.filter((j) => V.prtg.r[j] > V.prtg.r[i]).length, `${s} rating`)
      else assert.equal(x.rating, null, `${s} rating`)
      assert.equal(x.top.rank, 1 + T.filter((r) => r.total > x.top.total).length, `${s} Top 20`)
      assert.equal(x.value.rank, 1 + pool.filter((j) => V.value.r[j] > V.value.r[i]).length, `${s} value`)
      men++
    }
    for (const k of ['1', '2', '3']) for (const x of ast.national[k]) {
      const i = row.get(String(x.id)), a = at(i)
      assert.equal(a.team, +k, `${s} ${x.name}`)
      assert.ok(Math.abs(a.value.value - x.value) < 0.051, `${s} ${x.name}: the same Savant value on the list and in his row`)
      if (!x.filled) assert.ok(a.value.rank <= 6, `${s} ${x.name}: a team of ${k} from ${a.value.rank}th at his position`)
    }
  }
  console.log(`${men} players' places checked in ${docs.size} seasons`)
})

test('the All-Savant Teams are teams: three fives as cards, each card his page', () => {
  const f = html.slice(html.indexOf('function vAllSavant(){'), html.indexOf('function vTeams('))
  for (const k of ['1', '2', '3']) assert.ok(f.includes(`t.national['${k}']`), `team ${k} is on the page`)
  assert.ok(f.includes('row.map(function(x,i){return astCard(x,i,sn);})') && !f.includes('listRow('))
})

test('small print is behind the i, and what a reader must not miss is not', () => {
  assert.ok(html.includes("if(r.cur!=='predictions')tuck($('#view'))") && html.includes('.card:not(.notes) .fine{display:none}'))
  assert.ok(html.includes("if(x.classList.contains('keep')"))
  for (const s of ['class="meta keep">\'+esc(label)', 'class="ctxnote keep">Small sample.', 'class="pool-n keep">Partial season', 'class="small keep">Early'.replace('small keep', 'keep'), 'is a box-score season: shot zones']) assert.ok(html.includes(s), s)
  assert.ok(!/class="pool-n"[^>]*>'\+esc\(sn\)\+' is a box-score season/.test(html), 'what a season did not track stays out')
})

test('no player is featured above a list: any row opens on his own three places', () => {
  assert.ok(!html.includes('One player, three answers'))
  assert.equal(html.match(/listRow\(\{/g).length, 2, 'the two lists share one row')
  assert.ok(html.includes('<details data-place="') && html.includes('<summary class="lr">') && html.includes('M.places(d,ast)'))
  assert.ok(html.includes("’s full page</a>'"), 'and leads to his page')
})

test('a long list keeps its glass: the blur is a window-sized lens, never on the panel itself', () => {
  const css = html.slice(html.indexOf('<style'), html.lastIndexOf('</style>')), rule = (sel) => css.match(new RegExp('\\n\\' + sel + '\\{([^}]*)\\}'))[1]
  assert.ok(!/backdrop-filter|mask/.test(rule('.lst')), 'phones stop blurring behind a panel this tall')
  assert.ok(/position:sticky/.test(rule('.lens i')) && /height:100lvh/.test(rule('.lens i')) && /backdrop-filter:blur/.test(rule('.lens i')))
  const panels = [...html.matchAll(/<section class="([^"]*)"><div class="lens"/g)].map((m) => m[1])
  assert.deepEqual(panels, ['lst five', 'lst card', 'lst'], 'and no tall panel takes the small panels’ glass')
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
