// Check for CBB Savant's tabs and the two lists that rank players (Player ratings and Best seasons): what is on which tab, old
// addresses, each player's place on both lists (savant-cbb.js places), and Savant value, which ranks the second.
//
//   node --test tools/savant-cbb/lists.mjs        (part of check:savant-cbb and check:savant)
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { parseAst } from 'vite'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const CBB = path.join(ROOT, 'public', 'cbb')
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))).toString('utf8'))
const seasons = readdirSync(path.join(CBB, 's')).map((f) => f.slice(0, 7)).sort()
const current = read('index').current
const docs = new Map(seasons.map((s) => [s, read('s/' + s)]))   // as published; the page puts Savant value right as it loads one

/* the page's own tables of tabs, read off the page rather than copied here */
const lit = (from, to) => { const i = html.indexOf(from); assert.ok(i > 0, from); return html.slice(i + from.length, html.indexOf(to, i)) }
const TABS = new Function('return ' + lit('var TABS=', '\n};') + '\n}')()
const MOVED = new Function('return ' + lit('var MOVED=', ';'))()
const TV = new Function('return ' + lit('var TV=', '\n};') + '\n}')(), TC = new Function('return ' + lit('var TC=', '\n};') + '\n}')()
const code = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/g)].map((m) => m[1]).sort((a, b) => b.length - a.length)[0]

test('three tabs, and the tabs inside them, in order', () => {
  const nav = html.slice(html.indexOf('<nav class="nav"'), html.indexOf('</nav>', html.indexOf('<nav class="nav"')))
  assert.deepEqual([...nav.matchAll(/href="#([^"]+)" data-k="([^"]+)"/g)].map((m) => [m[1], m[2]]),
    [['ratings', 'leaders'], ['teams', 'teams'], ['predictions', 'predictions']])
  assert.deepEqual(Object.fromEntries(Object.entries(TABS).map(([k, l]) => [k, l.map((t) => t[0])])), {
    leaders: ['ratings', 'best-seasons', 'leaders', 'best-games', 'nba-chances', 'risers'], teams: ['teams', 'teams/style', 'teams/schedule'], predictions: ['predictions', 'predictions/march', 'predictions/big-games', 'predictions/accuracy'] })
  for (const l of Object.values(TABS)) for (const t of l) assert.ok(t[2].endsWith('?') && t[3].length < 100 && (!t[4] || t[4].endsWith('?')), `${t[1]} asks one question and answers it in a line`)
  assert.ok(!/cur:'(players|compare|allsavant)'/.test(html), 'no page lights up a tab that is gone')
  assert.equal(html.match(/href="#compare"/g).length, 2, 'Compare is reached from a player and from Every stat')
})

test('every address that was public still opens a page, and an address that moved is sent on', () => {
  for (const [h, f] of [['ratings', 'vRatings'], ['best-seasons', 'vSeasons'], ['ratings/why', 'vWhy'], ['leaders', 'vLeaders'], ['compare', 'vCompare'], ['best-games', 'vGames'], ['nba-chances', 'vPros'], ['risers', 'vRisers']]) {
    assert.ok(html.includes(`else if(h==='${h}')p=${f}();`), h)
    assert.ok(html.includes(`function ${f}(`), f)
  }
  assert.ok(html.includes("else if(h==='predictions/big-games'||h.indexOf('predictions/big-games/')===0)") && html.includes('p=vBig();}') && html.includes('function vBig('), 'Big games, and each list on it by its own address')
  assert.ok(html.includes("else if(h==='predictions/march'||h.indexOf('predictions/march/')===0)p=vMarch(h.split('/')[2]);") && html.includes('function vMarch(') && html.includes('function vRace('), 'March odds, and each view and league by its own address')
  assert.deepEqual(MOVED, { 'top-20': 'best-seasons', 'all-savant': 'best-seasons' })
  assert.ok(html.includes("if(MOVED[h]){h=MOVED[h];history.replaceState(history.state,'','#'+h);}"))
  assert.deepEqual(Object.keys(TV), TABS.teams.map((t) => t[0]), 'every tab of Teams has its numbers')
  assert.ok(['cbb.prtg', 'cbb.value'].every((k) => html.includes(`<wce-why k="${k}"></wce-why>`)), 'both lists have the light bulb')
  assert.ok(html.includes('href="#ratings/why"') && html.includes('class="back" href="#ratings"'), 'Why it matters can be reached, and left')
})

test('All-Savant and the Top 20 are gone from the page: the best seasons took their place', () => {
  const shown = code.replace(/\/\*[\s\S]*?\*\//g, '')
  assert.ok(!/All-Savant|Top 20\b/.test(shown + html.slice(html.indexOf('<body'), html.indexOf('<script', html.indexOf('<body')))))
  assert.ok(!/allsavant\/|honours\.json/.test(shown), 'and the page no longer loads the picks')
})

test('every team number the page has is on a tab, once', () => {
  const on = Object.values(TV).flatMap((v) => v.flatMap((x) => x[1]))
  assert.deepEqual([...on].sort(), Object.keys(TC).sort())
})

/* B586: a missing photo called a function that a handler in the tag can't reach, so the logo never came */
test('no handler written into a tag calls one of the page’s own functions', () => {
  for (const m of html.matchAll(/\son(?:error|click|load|change|input)="([^"]*)"/g)) assert.match(m[1], /^this\.remove\(\)$/, m[1])
})

/* Dec 28, 2026: a helper went out with the page that held it, and every team page stopped loading. Nothing else here runs the page. */
test('every name the page uses is there', () => {
  const have = new Set('window document location history fetch console setTimeout clearTimeout requestAnimationFrame matchMedia performance navigator localStorage sessionStorage getComputedStyle addEventListener innerWidth innerHeight scrollTo scrollY HTMLDialogElement ResizeObserver IntersectionObserver CSS undefined arguments wceLoad'.split(' ')), used = new Map()
  for (const k of Object.getOwnPropertyNames(globalThis)) if (/^[A-Z]|^(parse|is|encode|decode)/.test(k) && k !== 'SavantCBB') have.add(k)
  const bind = (n) => { if (!n) return; if (n.type === 'Identifier') have.add(n.name); else for (const x of [n.argument, n.left, n.value, ...(n.elements || []), ...(n.properties || [])]) if (x) bind(x) }
  ;(function walk(n, up, key) {
    if (Array.isArray(n)) return n.forEach((x) => walk(x, up, key))
    if (!n || typeof n.type !== 'string') return
    if (n.type === 'VariableDeclarator') bind(n.id)
    if (/Function/.test(n.type)) { bind(n.id); n.params.forEach(bind) }
    if (n.type === 'CatchClause') bind(n.param)
    if (n.type === 'Identifier' && !(up.type === 'MemberExpression' && key === 'property' && !up.computed) && !(up.type === 'Property' && key === 'key' && !up.computed) && key !== 'label') used.set(n.name, code.slice(Math.max(0, n.start - 40), n.end + 20))
    for (const k in n) if (k !== 'type' && n[k] && typeof n[k] === 'object') walk(n[k], n, k)
  })(parseAst(code), {}, '')
  assert.ok(used.size > 300)
  assert.deepEqual([...used].filter(([k]) => !have.has(k)), [])
})

test('the sheet on how the lists differ opens, says what it is, and can always be closed', () => {
  assert.ok(html.includes('data-sheet="how"') && html.includes('<dialog class="sheet" id="how" closedby="any" aria-labelledby="howt">') && html.includes('id="howt"'))
  assert.equal(html.match(/more:HOWB/g).length, 2, 'both lists lead to it')
  assert.ok(/<button type="button" class="shx" data-shut aria-label="Close">/.test(html), 'a close button')
  assert.ok(html.includes("!('closedBy' in HTMLDialogElement.prototype)"), 'a tap outside closes it on Safari, which has no closedby')
})

/* a made-up season: [name, rating, possessions, share of minutes, Savant value, qualified] */
function made(men) {
  return { season: '2020-21', players: men.map((m, i) => { const p = []; p[C.id] = String(i); p[C.name] = m[0]; p[C.pos] = 'Guard'; p[C.qual] = m[5] ?? true; return p }), values: { prtg: { r: men.map((m) => m[1]) }, min_share: { r: men.map((m) => m[3] ?? 80) }, value: { r: men.map((m) => m[4] ?? 0) } }, samples: { poss: men.map((m) => m[2]) } }
}

test('by hand: one man, a different place on each list', () => {
  // by rating a b c d e; times possessions: d 160, b 90, c 80, a 50, e 10
  const d = made([['a', 10, 500, 80, 20], ['b', 9, 1000, 80, 90], ['c', 8, 1000, 80, 40], ['d', 7, 2286, 80, 60], ['e', 1, 1000, 80, 5]])
  const at = M.places(d)
  assert.deepEqual([0, 1, 2, 3, 4].map((i) => [at(i).rating.rank, at(i).top.rank]), [[1, 4], [2, 2], [3, 3], [4, 1], [5, 5]])
})

test('by hand: a list that does not rank him says so, and never a zero or a crash', () => {
  const d = made([['a', 10, 500], ['b', 9, 1000, 40], ['c', 8, 900, 20, 3, false]])
  const at = M.places(d)
  assert.equal(at(1).rating, null, 'under half his team’s minutes: no national rating rank')
  assert.equal(at(1).top.rank, 1)
  assert.deepEqual(at(2), { rating: null, top: null }, 'not qualified: on neither')
  assert.deepEqual(M.places({ players: d.players, values: {}, samples: d.samples })(0), { rating: null, top: null })
})

test('the slider: 1st at the right end, even steps for each ten times, never off the track', () => {
  assert.deepEqual([1, 10, 100, 1000, 4000].map((r) => +M.slide(r).toFixed(6)), [1, 0.666667, 0.333333, 0, 0])
})

test('every season: the places, counted a second way, and one Savant value everywhere', () => {
  let men = 0
  for (const s of seasons) {
    const d = M.withSeasonValue(read('s/' + s)), at = M.places(d), P = d.players, V = d.values, T = M.topSeasons(d, 1e5).rows
    const rated = P.map((_, i) => i).filter((i) => P[i][C.qual] && V.min_share.r[i] >= 50 && V.prtg.r[i] !== null)
    for (const i of [...rated.slice(0, 40), ...T.slice(0, 20).map((r) => r.i)]) {
      const x = at(i)
      if (rated.includes(i)) assert.equal(x.rating.rank, 1 + rated.filter((j) => V.prtg.r[j] > V.prtg.r[i]).length, `${s} rating`)
      else assert.equal(x.rating, null, `${s} rating`)
      assert.equal(x.top.rank, 1 + P.filter((p, j) => p[C.qual] && V.value.r[j] > V.value.r[i]).length, `${s} best seasons, by the value in his row`)
      assert.equal(x.top.total, V.value.r[i], `${s}: one number on the list and on his page`)
      men++
    }
  }
  console.log(`${men} players' places checked in ${docs.size} seasons`)
})

test('small print is behind the i, and what a reader must not miss is not', () => {
  assert.ok(html.includes("if(r.cur!=='predictions')tuck($('#view'))") && html.includes('.card:not(.notes) .fine{display:none}'))
  assert.ok(html.includes("if(x.classList.contains('keep')"))
  for (const s of ['class="meta keep">\'+esc(label)', 'class="ctxnote keep">Small sample.', 'class="pool-n keep">Partial season', 'class="small keep">Early'.replace('small keep', 'keep'), 'is a box-score season: shot zones']) assert.ok(html.includes(s), s)
  assert.ok(!/class="pool-n"[^>]*>'\+esc\(sn\)\+' is a box-score season/.test(html), 'what a season did not track stays out')
})

test('no player is featured above a list: any row opens on his own two places', () => {
  assert.ok(!html.includes('One player, three answers'))
  assert.ok(html.match(/listRow\(\{/g).length >= 3, 'the lists share one row')
  assert.ok(html.includes('<details data-place="') && html.includes('<summary class="lr">') && html.includes('M.places(d)'))
  assert.ok(html.includes("’s full page</a>'"), 'and leads to his page')
})

test('a long list keeps its glass: the blur is a window-sized lens, never on the panel itself', () => {
  const css = html.slice(html.indexOf('<style'), html.lastIndexOf('</style>')), rule = (sel) => css.match(new RegExp('\\n\\' + sel + '\\{([^}]*)\\}'))[1]
  assert.ok(!/backdrop-filter|mask/.test(rule('.lst')), 'phones stop blurring behind a panel this tall')
  assert.ok(/position:sticky/.test(rule('.lens i')) && /height:100lvh/.test(rule('.lens i')) && /backdrop-filter:blur/.test(rule('.lens i')))
  const panels = [...html.matchAll(/<section class="([^"]*)"><div class="lens"/g)].map((m) => m[1])
  assert.deepEqual([...new Set(panels)], ['lst'], 'and no tall panel takes the small panels’ glass')
})

// Best seasons is ranked with no votes in it. The AP's All-Americans are the outside check, never a target: ap-all-americans.json is
// read here and nowhere else, and the sheet says the top 15 of each season holds more than half of them.
const AP = JSON.parse(readFileSync(new URL('./ap-all-americans.json', import.meta.url)))
const plain = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\b(jr|sr|ii|iii|iv)\b\.?/g, '').replace(/[^a-z]/g, '')
test('outside check: the AP All-Americans in the top 15 of each season, against ranking by the rating, the older Savant value or points', () => {
  const top = { ours: 0, rating: 0, older: 0, points: 0 }
  let names = 0
  for (const [s, t] of Object.entries(AP)) {
    const d = docs.get(s), P = d.players, ap = new Set([...t[1], ...t[2], ...t[3]].map(plain))
    const own = P.map((p, i) => (p[C.qual] ? i : -1)).filter((i) => i >= 0), all = new Set(own.map((i) => plain(P[i][C.name])))
    for (const n of ap) assert.ok(all.has(n), `${s} ${n} is not among our players`)
    names += ap.size
    const pts = P.map((p, i) => (d.values.pts.r[i] === null ? null : d.values.pts.r[i] * (d.samples.poss_g || d.samples.poss)[i]))
    const first = (v) => own.filter((i) => v[i] !== null).sort((a, b) => v[b] - v[a]).slice(0, 15).filter((i) => ap.has(plain(P[i][C.name]))).length
    top.ours += M.topSeasons(d, 15).rows.filter((r) => ap.has(plain(P[r.i][C.name]))).length
    top.rating += first(d.values.prtg.r); top.points += first(pts); if (!d.value_basis) top.older += first(d.values.value.r)
  }
  console.log(`${names} AP All-Americans, in the top 15 of their season:`, top)
  assert.ok(top.ours > names / 2, 'the page says more than half')
  assert.ok(top.ours > top.rating && top.ours > top.older && top.ours > top.points)
  assert.ok(html.includes('its top 15 each year still holds more than half of the AP’s All-Americans since 2009-10'))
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
