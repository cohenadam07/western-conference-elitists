// Check for the three lists that rank players (Player ratings, Top 20, All-Savant Teams): where they live, each player's
// place on all three (savant-cbb.js places), and Savant value, which ranks the last two.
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
const docs = new Map(seasons.map((s) => [s, read('s/' + s)]))   // as published; the page puts Savant value right as it loads one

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
  assert.ok(['cbb.prtg', 'cbb.value'].every((k) => html.includes(`'<wce-why k="${k}"></wce-why>'`)), 'and each has the light bulb')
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
  for (const s of seasons) {
    const d = M.withSeasonValue(read('s/' + s)), ast = M.allSavant(d), at = M.places(d, ast), P = d.players, V = d.values, T = M.topSeasons(d, 1e5).rows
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
      assert.equal(a.value.value, a.top.total, `${s} ${x.name}: one number on both lists`)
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

// The All-Savant Teams are picked with no votes in them. The AP's are the outside check, never a target: ap-all-americans.json is read
// here and nowhere else, and the pages say our teams hold more than half of them.
const AP = JSON.parse(readFileSync(new URL('./ap-all-americans.json', import.meta.url)))
const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b\.?/g, '').replace(/[^a-z]/g, '')
test('outside check: the AP All-Americans on our teams, against picking by points or by the older Savant value', () => {
  const hit = { ours: 0, older: 0, points: 0 }, top = { ours: 0, rating: 0, points: 0 }
  let names = 0, recent = 0
  for (const [s, t] of Object.entries(AP)) {
    const d = docs.get(s), P = d.players, ap = new Set([...t[1], ...t[2], ...t[3]].map(plain)), on = (i) => ap.has(plain(P[i][C.name]))
    const own = P.map((p, i) => (p[C.qual] ? i : -1)).filter((i) => i >= 0), all = new Set(own.map((i) => plain(P[i][C.name])))
    for (const n of ap) assert.ok(all.has(n), `${s} ${n} is not among our players`)
    names += ap.size
    const pts = P.map((p, i) => (d.values.pts.r[i] === null ? null : d.values.pts.r[i] * d.samples.poss[i]))
    const seats = (r) => Object.values(M.allSavant({ ...d, values: { value: { r } } }).national).flat().filter((x) => ap.has(plain(x.name))).length
    hit.ours += seats(M.seasonValue(d).map((x) => x && x.total)); hit.older += seats(d.value_basis ? pts : d.values.value.r); hit.points += seats(pts)
    if (s < '2020-21') continue
    recent += ap.size
    const first = (v) => { const o = own.filter((i) => v[i] !== null).sort((a, b) => v[b] - v[a]), cut = v[o[14]]; return o.filter((i) => v[i] >= cut && on(i)).length }
    top.ours += first(M.seasonValue(d).map((x) => x && x.total)); top.rating += first(d.values.prtg.r); top.points += first(pts)
  }
  console.log(`${names} AP All-Americans, on our three teams:`, hit, `| the ${recent} since 2020-21 in each top 15:`, top)
  assert.ok(hit.ours > names / 2, 'the page says more than half')
  assert.ok(hit.ours > hit.points)
  assert.ok(html.includes('its teams still have more than half of the AP’s All-Americans since 2009-10'))
})

test('no hype: his recruiting stars and his votes move nothing', () => {
  const d = made([['a', 10, 1000], ['b', 10, 1000]])
  d.rparts = { recruiting: [2, 0] }
  assert.deepEqual(M.seasonValue(d).map((x) => x.total), [80, 100], 'the stars come off his rating')
  const src = readFileSync(path.join(ROOT, 'public', 'savant-cbb.js'), 'utf8'), f = src.slice(src.indexOf('function seasonValue('), src.indexOf('function pool(') > src.indexOf('function seasonValue(') ? undefined : src.indexOf('/* Where a player stands on each'))
  assert.ok(!/COL\.(stars|rrank|hs)|\bap\b/i.test(f.replace(/\/\*[\s\S]*?\*\//g, '')), 'and nothing else about recruiting or votes is read')
})

test('a season built before the change is put right as it loads, once, and one built after is left alone', () => {
  const d = made([['a', 10, 1000, 80, 5], ['b', -3, 1000, 80, 6]])
  M.withSeasonValue(d)
  assert.deepEqual([d.values.value.r, d.value_basis], [[100, -30], 'rating'])
  assert.deepEqual(M.withSeasonValue({ ...d, values: { ...d.values, value: { r: [1, 2] } } }).values.value.r, [1, 2])
  assert.deepEqual(M.withSeasonValue({ players: [], values: { value: { r: [] } }, samples: {} }).values.value.r, [], 'no ratings: untouched')
  assert.ok(html.includes('M.withSeasonValue(noGhosts(d))'), 'the page does it to every season it opens')
})

test('the All-Savant rules: the page’s copy picks what the pipeline picked, on the pipeline’s own numbers', () => {
  let n = 0
  const line = (t) => t.map((x) => [x.id, x.value, x.slot, !!x.filled])
  for (const s of seasons) {
    const d = read('s/' + s), a = read('allsavant/' + s), b = M.allSavant(d)
    for (const k of ['1', '2', '3']) { assert.deepEqual(line(b.national[k]), line(a.national[k]), s); n++ }
    for (const c of Object.keys(a.conference)) { assert.deepEqual(line(b.conference[c]), line(a.conference[c]), `${s} ${c}`); n++ }
    assert.deepEqual(line(b.freshman), line(a.freshman), s); assert.equal(b.poy.id, a.poy.id, s); n++
  }
  console.log(`${n} teams picked the same`)
})
