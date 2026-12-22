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
    const val=(p)=>v[p.id][0], smpl=(p)=>v[p.id][1], cellNote=(p)=>v[p.id][2], pctOf=(x)=>x, poolVals=()=>[], fmt=(u,x)=>String(x), shortName=(n)=>n;
    ${cut('cmpRow')} return cmpRow`)(v)
  const man = (id) => ({ p: { id, name: 'Man ' + id.toUpperCase() }, season: '2025-26' })
  const html = row({ key: 'k', label: 'Stat', layer: 'output', unit: 'num0', thr: 100, ext: true }, [man('a'), man('b'), man('c')])
  assert.equal(html.match(/class="cbar un"/g)?.length, 1)
  assert.match(html, /OUTPUT · low sample</)
  assert.match(html, /Man A '25: 50 pct \(low sample, n=30\)/)
  assert.match(html, /<\/span>≤70</)
  assert.match(html, /Man C '25: ≤70 pct/)
  const fine = row({ key: 'k', label: 'Stat', layer: 'output', unit: 'num0', thr: 100, ext: true }, [man('b')])
  assert.doesNotMatch(fine, /low sample|cbar un/)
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
