// B405 (Dec 2026): comparing with a player's 2015-16 season showed deflections, from a table with 223 for the whole
// league. The card and the leaderboards start the stat in 2016-17; Compare now does too. Runs the page's own row.
//
//   node --test tools/bug-squash/b405_compare.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const html = readFileSync(new URL('../../public/basketball-savant.html', import.meta.url), 'utf8')
const fn = (name) => { const i = html.indexOf(`function ${name}(`); return html.slice(i, html.indexOf('\n}', i) + 2).split('\n').slice(0, ['notYet', 'bandOf', 'bandText'].includes(name) ? 1 : undefined).join('\n') }
const row = new Function(`const win='season',curSeason='2025-26',CMP_COLORS=['a','b'];
  const val=(p)=>p.v, miss=(v)=>v==null, pctOf=()=>50, poolVals=()=>[1], smpl=()=>900, cellNote=()=>null, fmt=(u,v)=>'v'+v, shortName=(n)=>n;
  ${fn('notYet')}\n${fn('bandOf')}\n${fn('bandText')}\n${fn('cmpRow')}\nreturn cmpRow`)()
const defl = { key: 'defl', label: 'Deflections / 75', since: '2016-17', layer: 'ingredient', unit: 'num1', thr: 210 }

test('a season before the stat starts is a dash; the first season and later are numbers', () => {
  const h = row(defl, [{ p: { name: 'A', v: 3.1 }, season: '2025-26' }, { p: { name: 'B', v: 0.2 }, season: '2015-16' }])
  assert.match(h, /v3\.1/)
  assert.ok(!h.includes('v0.2'), 'no 2015-16 number')
  assert.match(h, /B '15: n\/a/)
  assert.match(row(defl, [{ p: { name: 'B', v: 2.2 }, season: '2016-17' }]), /v2\.2/)
})

test('an addition starts at its own first season', () => {
  const m = { ...defl, key: 'x', since: '2016-17', first: '2017-18' }
  assert.ok(!row(m, [{ p: { name: 'B', v: 2.2 }, season: '2016-17' }]).includes('v2.2'))
})
