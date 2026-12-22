// B370, B371, B374 on NBA Savant: the compare view's small samples, the leaderboard's double column and lost salary
// filter, and what the text says about projected minutes. The functions are cut from the page itself; the players are
// made up.
//   node --test tools/bug-squash/b370_page.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const page = readFileSync(new URL('../../public/basketball-savant.html', import.meta.url), 'utf8')
const cut = (name) => { const i = page.indexOf(`\nfunction ${name}(`); assert.ok(i > 0, name); return page.slice(i, page.indexOf('\n}\n', i) + 3) }

test('B370: a small sample and a bound are marked in the compare view too', () => {
  const v = { a: [50, 30, null], b: [60, 300, null], c: [70, 400, 'floor'] }
  const row = new Function('v', `const win='season', CMP_COLORS=['x','y','z'], miss=(x)=>x==null;
    const val=(p,k)=>k==='k_moe'?4:v[p.id][0], smpl=(p)=>v[p.id][1], cellNote=(p)=>v[p.id][2], pctOf=(x)=>x, poolVals=()=>[], fmt=(u,x)=>String(x), shortName=(n)=>n;
    ${page.match(/\nfunction notYet\(.*/)[0]}${page.match(/\nfunction bandOf\(.*/)[0]}${page.match(/\nfunction bandText\(.*/)[0]}
    ${cut('cmpRow')} return cmpRow`)(v)
  const man = (id) => ({ p: { id, name: 'Man ' + id.toUpperCase() }, season: '2025-26' })
  const html = row({ key: 'k', label: 'Stat', layer: 'output', unit: 'num0', thr: 100, ext: true }, [man('a'), man('b'), man('c')])
  assert.equal(html.match(/class="cbar un"/g)?.length, 1)
  assert.match(html, /OUTPUT · low sample</)
  assert.match(html, /Man A '25: 50 pct \(low sample, n=30\)/)
  assert.match(html, /<\/span>≤70</)
  assert.match(html, /Man C '25: ≤70 pct/)
  const fine = row({ key: 'k', label: 'Stat', layer: 'output', unit: 'num0', thr: 100, ext: true }, [man('b')])
  assert.doesNotMatch(fine, /low sample|cbar un|90% range/)
  // a stat with a range (RAPM) says it beside the same two marks
  const range = row({ key: 'k', label: 'Stat', layer: 'output', unit: 'num0', thr: 100, ext: true, band: 'k_moe' }, [man('a'), man('b')])
  assert.match(range, /Man A '25: 50 pct, 90% range 46 to 54 \(low sample, n=30\)/)
  assert.match(range, /Man B '25: 60 pct, 90% range 56 to 64/)
})

test('B371: the ranked stat is one column', () => {
  const src = cut('lbRender')
  const line = src.match(/\n {2}var cols=.*/)[0]
  const cols = new Function('LB', 'byKey', `${line}\n return cols`)({ rankKey: 'ts', cols: ['ts', 'tp3', 'ft'] }, (k) => k)
  assert.deepEqual(cols, ['tp3', 'ft'])
})

test('B371: a copied link keeps the salary filter', () => {
  const LB = { season: '2026-27', window: 'season', rankKey: 'pts', cols: ['ts'], pos: 'All', team: '', ageMin: null, ageMax: null, expMin: null, expMax: null, minMpg: 0, topN: 25, est: 'settled', basis: 'cohort', display: 'value', salMin: 5, salMax: 12.5 }
  const hash = new Function('LB', `${cut('lbEncode')} return lbEncode()`)(LB)
  const open = (h) => { const got = {}; new Function('LB', 'location', 'DATA', 'byKey', 'LB_MAXCOLS', 'document', `${cut('lbParseHash')} lbParseHash()`)(got, { hash: h }, { data: { '2026-27': {} } }, (k) => k, 6, { querySelectorAll: () => [] }); return got }
  assert.deepEqual([open(hash).salMin, open(hash).salMax], [5, 12.5])
  assert.deepEqual([open('#lb?s=2026-27&r=pts').salMin, open('#lb?s=2026-27&r=pts').salMax], [null, null])
})

test('B374: the text says the preseason minutes never drop out, as the formula has it', () => {
  const py = readFileSync(new URL('../../pipeline/basketball/projections.py', import.meta.url), 'utf8')
  assert.match(py, /mpg = \(g \* recent \+ MPG_K_GAMES \* pre\["mpg"\]\) \/ \(g \+ MPG_K_GAMES\)/)
  const k = +py.match(/\nMPG_K_GAMES = ([\d.]+)/)[1]
  assert.deepEqual([k / (10 + k), k / (30 + k)], [0.5, 0.25]) // the two shares the text names
  for (const key of ['pj_method', 'pj_min', 'pj_pts']) {
    const line = page.split('\n').find((l) => l.startsWith(` ${key}:`))
    assert.match(line, /blended with the preseason number, which counts as 10 games: half the number after 10 games, a quarter after 30, never quite gone\./, key)
    assert.doesNotMatch(line, /over his first 10 games/)
  }
})
