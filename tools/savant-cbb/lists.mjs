// Check for CBB Savant's tabs and the lists that rank players (Player ratings, Savant value and the All-Savant teams): what is on which
// tab, old addresses, each player's place on every list (savant-cbb.js places), Savant value, the same number against his own
// position, the betting market's gap, and the explainer every stat opens.
//
//   node --test tools/savant-cbb/lists.mjs        (part of check:savant-cbb and check:savant)
import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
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

test('Home, four tabs, and the tabs inside them, in order', () => {
  const nav = html.slice(html.indexOf('<nav class="nav"'), html.indexOf('</nav>', html.indexOf('<nav class="nav"')))
  assert.deepEqual([...nav.matchAll(/href="#([^"]*)" data-k="([^"]+)"/g)].map((m) => [m[1], m[2]]),
    [['home', 'home'], ['ratings', 'leaders'], ['teams', 'teams'], ['predictions', 'predictions'], ['compare', 'compare']])
  assert.deepEqual(Object.fromEntries(Object.entries(TABS).map(([k, l]) => [k, l.map((t) => t[0])])), {
    leaders: ['ratings', 'savant-value', 'all-savant', 'leaders', 'best-games', 'nba-chances', 'risers'], teams: ['teams', 'teams/style'], predictions: ['predictions', 'predictions/march', 'predictions/big-games', 'predictions/accuracy'] })
  for (const l of Object.values(TABS)) for (const t of l) assert.ok(t[2].endsWith('?') && t[3].length < 100 && (!t[4] || t[4].endsWith('?')), `${t[1]} asks one question and answers it in a line`)
  assert.ok(!/cur:'(players|allsavant)'/.test(html), 'no page lights up a tab that is gone')
  assert.equal(TABS.leaders[1][1], 'Savant value', 'Adam, Dec 29, 2026: "best seasons just be called savant value"')
  assert.ok(html.includes('Player ratings (predictive)'), 'and the ratings say they look ahead, on the home page')
})

test('every address that was public still opens a page, and an address that moved is sent on', () => {
  for (const [h, f] of [['ratings', 'vRatings'], ['ratings/why', 'vWhy'], ['all-savant', 'vAllSavant'], ['best-games', 'vGames'], ['nba-chances', 'vPros'], ['risers', 'vRisers']]) {
    assert.ok(html.includes(`else if(h==='${h}')p=${f}();`), h)
    assert.ok(html.includes(`function ${f}(`), f)
  }
  for (const f of ['vSeasons(', 'vLeaders(', 'vCompare(']) assert.ok(html.includes('p=' + f) && html.includes('function ' + f), f)
  assert.ok(html.includes("else if(h==='predictions/big-games'||h.indexOf('predictions/big-games/')===0)") && html.includes('p=vBig();}') && html.includes('function vBig('), 'Big games, and each list on it by its own address')
  assert.ok(html.includes("else if(h==='predictions/march'||h.indexOf('predictions/march/')===0)p=vMarch(h.split('/')[2]);") && html.includes('function vMarch(') && html.includes('function vRace('), 'March odds, and each view and league by its own address')
  assert.deepEqual(MOVED, { 'top-20': 'savant-value', 'best-seasons': 'savant-value', 'all-americans': 'all-savant', 'teams/schedule': 'teams' })
  const now = new Set([...Object.values(TABS).flat().map((t) => t[0])])
  for (const [from, to] of Object.entries(MOVED)) assert.ok(now.has(to) && !now.has(from), `${from} lands on a tab that is there`)
  assert.ok(html.includes("if(MOVED[h]){h=MOVED[h];history.replaceState(history.state,'','#'+h);}"))
  assert.deepEqual(Object.keys(TV), TABS.teams.map((t) => t[0]), 'every tab of Teams has its numbers')
  assert.ok(['cbb.prtg', 'cbb.value', 'cbb.value_pos'].every((k) => html.includes(`<wce-why k="${k}"></wce-why>`)), 'every list has the light bulb')
  assert.ok(html.includes('href="#ratings/why"') && html.includes("backPill('#ratings','Player ratings')"), 'Why it matters can be reached, and left')
})

test('the Top 20 and the name Best seasons are gone from the page, and no team of ours is called All-American', () => {
  const shown = code.replace(/\/\*[\s\S]*?\*\//g, '')
  assert.equal(TABS.leaders[2][1], 'All-Savant', 'Adam, Dec 29, 2026: "instead of saying All American so far, can we just say All Savant so far"')
  assert.deepEqual([...shown.matchAll(/All-Americans?/g)].map((m) => shown.slice(m.index - 24, m.index)).filter((x) => !/AP’s |AP |named |voters /.test(x)), [], 'All-American is only ever the AP’s')
  assert.ok(!/Top 20\b|Best seasons/.test(shown + html.slice(html.indexOf('<body'), html.indexOf('<script', html.indexOf('<body')))))
  assert.ok(!/allsavant\/|honours\.json/.test(shown), 'and the page no longer loads the picks')
})

test('every team number the page has is on a tab, once', () => {
  const on = Object.values(TV).flatMap((v) => v.flatMap((x) => x[1]))
  assert.deepEqual([...on].sort(), Object.keys(TC).sort())
  assert.ok(html.includes('<col class="crk"><col class="ctm">') && html.includes('.tt.all .ctm{width:'), 'the team column has its own width: without it the names broke mid-word at 1,360 pixels')
})

/* B586: a missing photo called a function that a handler in the tag can't reach, so the logo never came */
test('no handler written into a tag calls one of the page’s own functions', () => {
  for (const m of html.matchAll(/\son(?:error|click|load|change|input)="([^"]*)"/g)) assert.match(m[1], /^(this\.[\w.]+\([^()]*\);?)+$/, m[1])
})

/* Dec 28, 2026: a helper went out with the page that held it, and every team page stopped loading. Nothing else here runs the page. */
test('every name the page uses is there', () => {
  const have = new Set('window document location history fetch console setTimeout clearTimeout requestAnimationFrame matchMedia performance navigator localStorage sessionStorage getComputedStyle addEventListener innerWidth innerHeight scrollTo scrollY HTMLDialogElement ResizeObserver IntersectionObserver CSS undefined arguments wceLoad getSelection'.split(' ')), used = new Map()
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
  assert.equal(html.match(/more:HOWB/g).length, 3, 'every list leads to it')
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
  assert.deepEqual(at(2), { rating: null, top: null, pos: null }, 'not qualified: on none')
  assert.deepEqual(M.places({ players: d.players, values: {}, samples: d.samples })(0), { rating: null, top: null, pos: null })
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

test('the i on every player and team card opens with one bold line', () => {
  assert.ok(html.includes(`'<p class="fine in1">'+esc(in1(k))+'</p>'`))
  const lines = [...html.slice(html.indexOf('var IN1=['), html.indexOf('function in1(t)')).matchAll(/^  \['(.+?)','(.+)'\],?$/gm)].map((m) => [m[1], m[2]])
  assert.ok(lines.length >= 28)
  for (const [t, l] of lines) { assert.ok(l.length <= 110, `${t}: too long for one line`); assert.match(l, /\.$/, t); assert.ok(html.includes(`<h2>${t}`) || /^(What changed since|Shot chart: where|Team shot chart|Where does the)/.test(t), `${t}: no card is called that any more`) }
  // a card on these pages that hides small print needs a line: its title is written in the page, with its notes beside it
  const src = readFileSync(path.join(ROOT, 'tools/savant-cbb/page-src/05a-page.js'), 'utf8')
  for (const [, t] of src.matchAll(/<h2>([A-Z][^<'+]{3,})<\/h2><span class="meta">/g)) assert.ok(lines.some(([s]) => t.startsWith(s)), `${t}: its i has no bold first line (IN1, 05h-lists.js)`)
})

test('no player is featured above a list: any row opens on his own places', () => {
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
  assert.deepEqual([...new Set(panels)].sort(), ['lst', 'lst cside', 'lst five', 'lst poy'], 'and no tall panel takes the small panels’ glass')
})

// Savant value has no votes in it. The AP's All-Americans are the outside check, never a target: ap-all-americans.json is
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
  assert.ok(html.includes('M.withSeasonValue(noGhosts(markYears(d,a[1])))'), 'the page does it to every season it opens')
})

test('its words go with it, wherever the registry is read, and only over the older ones', () => {
  const reg = read('registry'), old = reg.stats.find((x) => x.key === 'value'), rest = JSON.stringify(reg.stats.filter((x) => !['value', 'pts'].includes(x.key))), pts = reg.stats.find((x) => x.key === 'pts')
  M.withValueWords(reg)
  assert.match(old.what, /over an average D1 player/); assert.doesNotMatch(old.what + old.formula, /replacement/); assert.equal(old.k, null, 'a running total has no settle point')
  assert.equal(JSON.stringify(reg.stats.filter((x) => !['value', 'pts'].includes(x.key))), rest, 'no other stat is touched')
  assert.match(pts.formula, /his team’s possessions while he is on the floor/, 'Adam read "the player’s possessions" as the ones he finished')
  assert.equal(M.withValueWords({ stats: [{ key: 'value', what: 'Said better since.' }] }).stats[0].what, 'Said better since.')
  assert.ok(html.includes("p==='registry.json'?M.withValueWords(d)"), 'the page reads them here too')
})

/* Whatever reads a season's table has to put Savant value right first, or the site says two numbers under one name. The AI connector
   and its raw tables wait for Adam's yes, so they are named here until then. */
const WAITING = ['api/_cbb.js', 'pipeline/dataroom/analysis_tables.mjs']
test('every reader of a season table uses the one conversion', () => {
  const found = []
  for (const dir of ['scripts/lib', 'api', 'pipeline/dataroom']) for (const f of readdirSync(path.join(ROOT, dir)).filter((x) => /\.m?js$/.test(x))) {
    const src = readFileSync(path.join(ROOT, dir, f), 'utf8'), at = `${dir}/${f}`
    if (!/cbb\/s\/\$\{/.test(src) && !(/_cbb\.js$/.test(f) && /`s\/\$\{/.test(src)) && !(/join\(publicDir, 'cbb'\)/.test(src) && /join\(root, 's'/.test(src))) continue
    found.push(at)
    assert.equal(/withSeasonValue\(|\.allAmericans\(/.test(src), !WAITING.includes(at), `${at}: ${WAITING.includes(at) ? 'switched, so take it off the waiting list' : 'prints the older Savant value'}`)
  }
  assert.deepEqual(found.sort(), ['api/_cbb.js', 'pipeline/dataroom/analysis_tables.mjs', 'scripts/lib/lab-data.mjs', 'scripts/lib/tile-data.mjs'], 'a new reader is welcome: add it here once it converts')
})

test('the pipeline works Savant value out the same way, for every man of every season', () => {
  const files = seasons.map((s) => path.join(CBB, 's', s + '.json.gz'))
  const py = JSON.parse(execFileSync('python3', ['-W', 'ignore', path.join(ROOT, 'pipeline/college/season_value.py'), ...files], { maxBuffer: 1 << 28 }))
  let n = 0
  seasons.forEach((s, k) => { const js = M.seasonValue(docs.get(s)).map((x) => x && x.total + 0); assert.deepEqual(py[files[k]].map((x) => (x === null ? null : x + 0)), js, s); n += js.length })
  assert.ok(n > 70000, `${n} men checked`)
})

/* ---------- Savant value against his own position, and the All-Savant teams (Dec 29, 2026) ---------- */
/* a made-up season with positions, leagues and classes: [name, position, rating, possessions, qualified, league, class] */
function league(men) {
  const d = made(men.map((m) => [m[0], m[2], m[3], 80, 0, m[4] ?? true]))
  men.forEach((m, i) => { d.players[i][C.pos] = m[1]; d.players[i][C.conf] = m[5] || '1'; d.players[i][C.cls] = m[6] || 'So' })
  return d
}

test('by hand: against his own position, the average man there is zero', () => {
  // guards: (6 x 1000 + 0 x 500) / 1500 = 4; centers: (8 x 1000 + 5 x 500) / 1500 = 7, the 500 possessions by a man who does not qualify
  const d = league([['g1', 'Guard', 6, 1000], ['g2', 'Guard', 0, 500], ['c1', 'Center', 8, 1000], ['c2', 'Center', 5, 500, false]])
  assert.deepEqual(M.positionAverages(d), { Guard: 4, Center: 7 })
  const T = M.positionSeasons(d)
  assert.deepEqual(T.rows.map((r) => [d.players[r.i][C.name], r.total, r.rank, r.posRank]), [['g1', 20, 1, 1], ['c1', 10, 2, 1], ['g2', -20, 3, 2]])
  assert.deepEqual([T.of, T.posOf], [3, { Guard: 2, Center: 1 }], 'a man who does not qualify counts in the average and not in the ranking')
  assert.deepEqual(M.topSeasons(d, 9).rows.map((r) => d.players[r.i][C.name]), ['c1', 'g1', 'g2'], 'the center leads against everybody, the guard against his own position')
  assert.deepEqual([M.places(d)(0).pos.posRank, M.places(d)(0).pos.of, M.places(d)(3).pos], [1, 2, null])
})

test('by hand: a team is two guards, two wings or forwards and a center, and nobody makes two', () => {
  const men = []
  for (let k = 0; k < 8; k++) men.push(['g' + k, 'Guard', 20 - k, 1000, true, k < 2 ? '1' : '2', k === 3 ? 'Fr' : 'So'])
  for (let k = 0; k < 4; k++) men.push(['w' + k, 'Wing', 9 - 2 * k, 1000, true, '1'], ['f' + k, 'Forward', 8 - 2 * k, 1000, true, '2'])
  for (let k = 0; k < 4; k++) men.push(['c' + k, 'Center', 5 - k, 1000, true, '2'])
  const d = league(men), t = M.allAmericans(d), nm = (five) => five.map((r) => d.players[r.i][C.name])
  assert.deepEqual(t.national.map(nm), [['g0', 'g1', 'w0', 'f0', 'c0'], ['g2', 'g3', 'w1', 'f1', 'c1'], ['g4', 'g5', 'w2', 'f2', 'c2']])
  assert.deepEqual(nm(t.conference['1']), ['g0', 'g1', 'w0', 'w1', 'w2'], 'a league with no center gives the seat to its next best man')
  assert.deepEqual(t.conference['1'].map((r) => r.filled || ''), ['', '', '', '', 'Center'], 'and the card says so')
  assert.deepEqual(nm(t.freshman), ['g3'], 'no freshman at a position: an empty seat, never a sophomore')
  assert.equal(M.allAmericans({ players: d.players, values: {}, samples: d.samples }), null, 'a season with no ratings has no teams')
})

const LOST = JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'pipeline/college/seed/lost_games.json.gz'))))
test('every season: the position averages, the numbers and the teams, worked out a second way', () => {
  let checked = 0
  for (const s of seasons) {
    const d = docs.get(s), P = d.players, V = d.values, S = d.samples, rec = d.rparts.recruiting, sum = {}
    // with the games the season table leaves out back in, read from the seed and not from the column the page reads
    const lost = P.map((p) => (LOST[s] || {})[p[C.id]]), more = (i) => (lost[i] ? lost[i].g.reduce((a, g) => a + g[4], 0) : 0)
    const rate = P.map((_, i) => (V.prtg.r[i] === null ? null : V.prtg.r[i] - (rec[i] || 0) + (lost[i] ? lost[i].r : 0))), poss = (S.poss_g || S.poss).map((n, i) => (n === null ? null : n + more(i)))
    P.forEach((p, i) => { if (rate[i] === null || !(poss[i] > 0) || !p[C.pos]) return; const a = (sum[p[C.pos]] ??= { t: 0, n: 0 }); a.t += rate[i] * poss[i]; a.n += poss[i] })
    const T = M.positionSeasons(d), all = Object.values(sum).reduce((x, a) => [x[0] + a.t, x[1] + a.n], [0, 0])
    assert.deepEqual(Object.keys(T.zero).sort(), ['Center', 'Forward', 'Guard', 'Wing'], s)
    for (const [k, a] of Object.entries(sum)) assert.ok(Math.abs(a.t / a.n - T.zero[k]) < 0.011, `${s} ${k}`)
    assert.ok(Math.abs(all[0] / all[1]) < 0.35, `${s}: the four together come out near the average D1 player (${(all[0] / all[1]).toFixed(2)})`)
    const by = new Map(M.topSeasons(d, Infinity).rows.map((r) => [r.i, r]))
    assert.equal(T.of, by.size, `${s}: the same men as Savant value`)
    for (const r of T.rows) { const a = by.get(r.i); assert.ok(Math.abs(a.total - r.zero * r.full / 100 - r.total) <= 0.11, `${s} ${P[r.i][C.name]}: Savant value less what the average man at his position adds in the same time`); checked++ }
    const t = M.allAmericans(d), men = t.national.flat()
    assert.deepEqual([men.length, new Set(men.map((r) => r.i)).size], [15, 15], s)
    for (const [pos, n] of [[['Guard'], 6], [['Wing', 'Forward'], 6], [['Center'], 3]]) {
      const best = P.map((_, i) => i).filter((i) => by.has(i) && pos.includes(P[i][C.pos])).map((i) => [i, T.rows.find((r) => r.i === i).total]).sort((a, b) => b[1] - a[1])
      const picked = men.filter((r) => pos.includes(r.pos)).map((r) => r.total)
      assert.deepEqual(picked, best.slice(0, n).map((x) => x[1]), `${s}: the best ${n} at ${pos.join(' and ')}, in order`)
    }
  }
  console.log(`${checked} men against their own position, ${docs.size} seasons`)
})

test('outside check: the AP All-Americans on our three teams, and the page says no more than that', () => {
  let names = 0, ours = 0, older = 0, points = 0
  for (const [s, t] of Object.entries(AP)) {
    const d = docs.get(s), P = d.players, ap = new Set([...t[1], ...t[2], ...t[3]].map(plain)), hit = (i) => ap.has(plain(P[i][C.name]))
    names += ap.size; ours += M.allAmericans(d).national.flat().filter((r) => hit(r.i)).length
    const teams = (v) => [[['Guard'], 6], [['Wing', 'Forward'], 6], [['Center'], 3]].flatMap(([pos, n]) => P.map((_, i) => i).filter((i) => P[i][C.qual] && v[i] !== null && pos.includes(P[i][C.pos])).sort((a, b) => v[b] - v[a]).slice(0, n)).filter(hit).length
    if (!d.value_basis) older += teams(d.values.value.r)
    points += teams(P.map((p, i) => (d.values.pts.r[i] === null ? null : d.values.pts.r[i] * (d.samples.poss_g || d.samples.poss)[i])))
  }
  console.log(`${names} AP All-Americans on three teams by position:`, { ours, older, points })
  assert.ok(ours > names / 2 && ours > older && ours > points)
  assert.ok(html.includes('more than half of the players the AP’s voters named All-Americans are on our three teams that year'))
  assert.ok(html.includes(`in our ${Object.keys(AP).length} finished seasons`))
})

/* ---------- the market ---------- */
test('by hand: our gap to the market is in places, and a team with no line has none', () => {
  const t = M.withMarketGap({ teams: [{ net: 30, market: 10 }, { net: 20, market: 15 }, { net: 10, market: 12 }, { net: 10, market: 1 }, { net: 25, market: null }] }).teams
  assert.deepEqual(t.map((r) => [r.us_rank, r.market_rank, r.gap]), [[1, 3, 2], [2, 1, -1], [3, 2, -1], [3, 4, 1], [null, null, null]])
})

test('every season: the places add up, and the page never compares points with the market', () => {
  let lines = 0
  for (const s of seasons) {
    const t = M.withMarketGap(read('teams/' + s)).teams, on = t.filter((r) => r.gap !== null)
    lines += on.length
    for (const r of t) if (r.market === null || r.market === undefined) assert.equal(r.gap, null, `${s} ${r.name}`)
    for (const r of on) assert.equal(r.gap, on.filter((x) => +x.market > +r.market).length - on.filter((x) => +x.net > +r.net).length, `${s} ${r.name}`)
  }
  assert.ok(lines > 300)
  assert.ok(html.includes('/^teams\\//.test(p)?M.withMarketGap(d)'), 'the page works it out as a teams file loads')
})

/* ---------- a stat says what it is, a roster shows every rating, a man against his own past ---------- */
test('any stat on a player’s page opens on what it is', () => {
  const stats = read('registry').stats
  assert.ok(stats.length > 60)
  assert.deepEqual(stats.filter((x) => !(x.what && x.formula && x.start && x.source)).map((x) => x.key), [], 'every stat has what it is, how it is worked out, from when and from where')
  assert.ok(html.includes('<details class="prx') && /function prow\([\s\S]{0,1800}exRow\(/.test(html), 'the rows are built to open')
  assert.ok(html.includes('data-kx="') && html.includes('id="kx"'), 'and so are the tiles')
})

test('a roster shows a rating for every man who has one', () => {
  const src = code.slice(code.indexOf('function vTeam('), code.indexOf('function vTeam(') + 14000)
  assert.ok(src.includes('Hardly played') && src.includes('% of min'), 'unranked men keep their number, with why they are not ranked')
  assert.ok(src.includes('return k<13||(i!=null&&d.values.prtg&&M.ok(d.values.prtg.r[i]));'), 'the first 13 by minutes, and past them anyone with a rating: 108 teams rate more than 13')
  const d = docs.get(current), arizona = d.players.map((p, i) => i).filter((i) => String(d.players[i][C.team]) === '12')
  assert.ok(arizona.filter((i) => d.values.prtg.r[i] !== null).length > arizona.filter((i) => M.rated(d, i, 'prtg')).length, 'Arizona has men with a rating and no rank, which used to be blank')
})

test('Compare: a season in the address for each side, and one man against his own past', () => {
  assert.ok(html.includes('one player against his own past') && /function cmpHref\(/.test(html))
  const href = new Function('esc', lit('function cmpHref', '\n').replace(/^/, 'return function cmpHref'))((x) => x)
  assert.equal(href({ id: '1', s: '2026-27' }, { id: '1', s: '2024-25' }), '#compare/1/2026-27/1/2024-25')
})

/* ---------- Adam's notes of Dec 30, 2026 ---------- */
test('a menu stays closed after a pick on a phone: it is not focused again when the page is redrawn', () => {
  assert.ok(html.includes("var TOUCH=matchMedia('(pointer:coarse)').matches;")); assert.ok(html.includes("if(f&&!(f.tagName==='SELECT'&&TOUCH))try{f.focus({preventScroll:true});}"))
  assert.equal(html.split('.focus({preventScroll:true})').length, 8, 'a new place that moves the focus: check it on a phone, then raise this number')
})

test('names that explain themselves: the tab, the forecast in sentences, his lineup spots, our past guesses', () => {
  for (const t of ["'Stat leaderboard'", 'Scoring so far', 'Predicted scoring', 'Predicted volume', '<h2>Lineup spots</h2>', 'How do we know?</b> Nobody records who played where', 'How good were our past guesses on ', 'We missed by, on average']) assert.ok(html.includes(t), t)
  for (const t of ['Shots taken next game', 'Scoring next game', 'Shots to expect', 'Points to expect', 'How close has it been', 'No ranking on file', "'Every stat"]) assert.ok(!html.includes(t), t)
})

test('Net, Off and Def are centered on Home only, and on a phone the squares never touch and the tabs never lie over the page', () => {
  assert.ok(html.includes('.hg .tt :is(th,td).r:not(:first-child),.hg .tt th.r:not(:first-child) .th{text-align:center}'))
  /* Adam, Dec 30, 2026: the other tables stay as they were, and so do the logos on a small phone */
  assert.match(html, /\.tt th\.r\{width:92px;text-align:right\}/); assert.match(html, /\.tt td\.r\{text-align:right;/); assert.ok(!html.includes('.tt.c4 .tl,.hg'))
  assert.ok(html.includes('.ap .tt td .hc{box-sizing:border-box;width:calc(100% - 6px);min-width:0!important')); assert.ok(html.includes('  .lsw{position:relative;top:0}')); assert.ok(html.includes('.ap .rctl{display:grid;gap:10px;'))
})

/* Adam, Dec 30, 2026: "NBA chances and Risers, the background red and blue dot placement doesn't move" */
test('the two dots behind the glass have a place of their own for every tab of a row', () => {
  const at = (k) => { const g = (sel) => { const m = [...html.matchAll(/body\[data-list="(\d)"\] \.gbg b(:nth-of-type\(2\))?\{transform:translateX\(([^{}]+)\)\}/g)].filter((x) => +x[1] === k && !!x[2] === sel).pop(); return m && m[3] }; const all = g(false); return [all || 'var(--a)', g(true) || all || 'var(--c)'].join(' ') }
  const most = Math.max(...['TABS', 'PTABS', 'TTABS'].flatMap((n) => { const v = new Function('return ' + new RegExp('\\nvar ' + n + '=([\\s\\S]*?);\\n').exec(html)[1])(); return Array.isArray(v) ? [v.length] : Object.values(v).map((l) => l.length) }))
  const L = Array.from({ length: most }, (_, k) => at(k)); assert.ok(most >= 7); assert.equal(new Set(L).size, most, 'two tabs share a place, so the dots stand still between them: give the new tab one in 03i-profile.css. ' + L.join(' | '))
})

test('a table with a rank of 100 or more gives it room, so it never runs into the logo', () => {
  const f = new Function(/function wideRank\(L\)\{.*\}/.exec(html)[0] + ';return wideRank')()
  assert.deepEqual([f([1, 99]), f([1, 100]), f([])], ['', ' r3', ''])
  assert.equal(html.split("'<table class=\"tt'+wideRank(").length, 3, 'the team tables and March odds'); assert.match(html, /\.ap \.tt\.c4\.r3 th:first-child\.r\{width:32px\}/)
})

/* Adam, Dec 30, 2026: pace stays adjusted, and its explanation says so. It said the opposite (B639) */
test('the explanation of Pace is what ratings.py does', () => {
  assert.ok(html.includes("'possessions per 40 minutes, adjusted for how fast their opponents play'"))
  const py = readFileSync(path.join(ROOT, 'pipeline/college/ratings.py'), 'utf8'); assert.ok(py.includes('tp = 40 * poss / gm.minutes.values') && py.includes('np.add.at(num, h, w * tp * lt / T[a])'), 'pace is worked out another way now: say so on the page')
})

/* ---------- 5th year and later, and more than one class at once (Dec 30, 2026) ---------- */

const years = new Map(seasons.map((s) => [s, read('years/' + s)])), fall = (s) => +s.slice(0, 4)
test('5th year: only men our source stops at Senior or calls a graduate, who started in the same season every time and were here no earlier', () => {
  const start = new Map(), first = new Map()
  for (const s of seasons) for (const p of docs.get(s).players) if (!first.has(String(p[C.id]))) first.set(String(p[C.id]), fall(s))
  for (const s of seasons) {
    const Y = years.get(s), men = new Map(docs.get(s).players.map((p) => [String(p[C.id]), p]))
    assert.equal(Y.season, s)
    for (const [id, n] of Object.entries(Y.men)) {
      const p = men.get(id), F = fall(s) - n + 1
      assert.ok(p && ['Sr', 'Gr'].includes(p[C.cls]), `${s} ${id}`)
      assert.ok(Number.isInteger(n) && n >= 5 && n <= 9, `${s} ${id}: ${n}`)
      assert.ok(first.get(id) >= F, `${s} ${p[C.name]}: here in ${first.get(id)}, before he started in ${F}`)
      assert.equal(start.get(id) ?? F, F, `${p[C.name]} started twice`); start.set(id, F)
    }
  }
  const now = years.get('2026-27').men, is = (id) => now[id]
  // Fermin, Handlogten, Logan, Haynes (looked up on their schools' own pages Dec 30, 2026) and Kaufman-Renn
  assert.deepEqual(['5106041', '5108992', '5105866', '4709151', '4897438'].map(is), [5, 5, 5, 6, 6])
  assert.deepEqual(['5107864', '5105641', '5117648'].map(is), [undefined, undefined, undefined], 'Falslev, Iwuchukwu, Natt: not proven, so left alone')
})

const fn = (name) => new RegExp(`function ${name}\\([\\s\\S]*?\\n(?=function |var |/\\*|document)`).exec(code)[0]
const pageBits = () => new Function('M', 'C', 'CLS2', 'S', 'REG', `${/var CLO=.*\n/.exec(code)[0]}${['ord', 'markYears', 'clsOf', 'clsKey', 'rcSet', 'rcKeep', 'wordList', 'roleOn', 'inRole', 'inWho', 'whoWord'].map(fn).join('')};return {markYears,clsOf,clsKey,rcSet,rcKeep,inWho,whoWord}`)
test('his label says 5th or 6th year, stays as it was without a file, and never changes the class the numbers use', () => {
  const P = pageBits()(M, C, { Sr: 'Senior', Gr: 'Graduate' }, {}, {}), d = structuredClone(docs.get('2026-27')), was = d.players.map((p) => p[C.cls])
  P.markYears(d, null); assert.ok(d.players.every((p) => P.clsOf(p) === p[C.cls]))
  P.markYears(d, years.get('2026-27')); const by = (id) => d.players.find((p) => String(p[C.id]) === id)
  assert.deepEqual([P.clsOf(by('5105866')), P.clsOf(by('4709151'), 1), P.clsOf(by('5107864')), P.clsOf(by('5107864'), 1)], ['5th year', '6th year', 'Sr', 'Senior'])
  assert.deepEqual(d.players.map((p) => p[C.cls]), was)
  assert.equal(d.players.filter((p) => P.clsKey(p) === '5th').length, Object.keys(years.get('2026-27').men).length)
  assert.ok(!/esc\(p\[C\.cls\]/.test(code), 'every page that prints his class goes through clsOf')
})

test('more than one class at once: the picks add up, and the words say which', () => {
  const S = { rcls: 'Fr+So', rpos: 'all', rconf: 'all' }, P = pageBits()(M, C, {}, S, {}), d = P.markYears(structuredClone(docs.get('2026-27')), years.get('2026-27'))
  const n = (k) => { S.rcls = k; return d.players.filter(P.inWho).length }, have = ['Fr', 'So', 'Jr', 'Sr', '5th']
  assert.equal(n('Fr+So'), n('Fr') + n('So')); assert.equal(n('left'), n('Fr') + n('So') + n('Jr'))
  assert.equal(n('Sr+5th'), d.players.filter((p) => ['Sr', 'Gr'].includes(p[C.cls])).length); assert.equal(have.reduce((a, k) => a + n(k), 0) + d.players.filter((p) => !p[C.cls]).length, n('all'))
  S.rcls = 'Fr+So'; assert.deepEqual([P.whoWord(2), P.whoWord(1)], ['freshmen and sophomores', 'freshman or sophomore'])
  assert.deepEqual([P.rcKeep(['So', 'Fr'], have), P.rcKeep(have, have), P.rcKeep([], have), P.rcKeep(['Gr'], have), P.rcKeep(['Fr', 'So', 'Jr'], have)], ['Fr+So', 'all', 'all', 'all', 'left'])
})

test('the freshman and sophomore All-Savant teams are the best of both, and one class alone is what it was', () => {
  for (const s of [current, '2025-26']) {
    const d = M.withSeasonValue(structuredClone(docs.get(s))), T = M.allAmericans(d), two = (p) => ['Fr', 'So'].includes(p[C.cls]), ids = (t) => t.map((f) => f.map((r) => r.i))
    assert.deepEqual(ids(T.cut(null, (p) => p[C.cls] === 'Fr')), ids(T.cut(null, 'Fr')))
    // by hand: everybody in both classes in order, two guards, two wings or forwards and a center at a time
    let left = M.positionSeasons(d).rows.filter((r) => two(d.players[r.i]))
    const hand = [1, 2, 3].map(() => { const at = (pos, n) => left.filter((r) => pos.includes(r.pos)).slice(0, n), t = [...at(['Guard'], 2), ...at(['Wing', 'Forward'], 2), ...at(['Center'], 1)].map((r) => r.i); left = left.filter((r) => !t.includes(r.i)); return t })
    assert.deepEqual(ids(T.cut(null, two)), hand)
    // the award for both: the best total of either class, or the best rate among those within 3% of it
    const both = M.topSeasons(d, 1e5).rows.filter((r) => two(d.players[r.i]))
    assert.equal(M.playerOfYear(d, null, two).i, both.filter((r) => r.total / both[0].total >= 0.97).sort((a, b) => b.rate - a.rate || b.total - a.total)[0].i)
  }
})
