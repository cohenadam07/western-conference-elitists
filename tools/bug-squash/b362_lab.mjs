// B362 to B369: the Lab's faults, and BPM printed as a percent on NBA Savant and in the Lab. The players in the made-up
// season files below are made up; the BPM check runs over this season's real cards.
//   node --test tools/bug-squash/b362_lab.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import * as L from '../../src/lab/engine.js'
import { createEngine, fmt as cardFmt, loadPageConfig } from '../../scripts/lib/savant-core.mjs'
import { display } from '../../api/_basketball.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const read = (f) => readFileSync(path.join(ROOT, f), 'utf8')
const lab = read('src/pages/Lab.jsx')
const page = read('public/basketball-savant.html')
const BPM = ['bpm', 'obpm', 'dbpm']

// ---- B362 (L1): Box Plus/Minus is points per 100 possessions, not a percent
test('B362: BPM prints as points everywhere the unit is read', () => {
  const cfg = loadPageConfig(path.join(ROOT, 'public/basketball-savant.html'))
  const pageFmt = new Function('miss', 'word', 'inFt', `${page.match(/\nfunction fmt\(unit,v,pct\)\{[\s\S]*?\n}\n/)[0]} return fmt`)((v) => v == null)
  const swipe = new Function(`${read('src/pages/DynastySwipe.jsx').match(/\nfunction fmt\(unit, v\) \{[\s\S]*?\n}\n/)[0]} return fmt`)()
  for (const k of BPM) {
    const { unit } = cfg.CFG.metrics.find((m) => m.key === k)
    for (const [name, f] of Object.entries({ pageFmt, lab: L.fmt, cardFmt, swipe })) {
      assert.equal(f(unit, 13.1), '+13.1', `${name} ${k}`)
      assert.equal(f(unit, -2.04), '−2.0', `${name} ${k}`)
    }
    assert.equal(display(unit, 13.1), display('sgn', 13.1), 'the connector prints it as before')
    assert.match(read('pipeline/basketball/savant_config.py'), new RegExp(`key="${k}",.*unit="${unit}"`), 'the page and the config agree')
  }
  assert.equal(L.fmt('sgn', 4.2), '+4.2%') // a real percent keeps its sign: shooting against expected
})

test('B362: the player pages and the weekly movers print what they printed with their workaround', () => {
  const file = path.join(ROOT, 'public/basketball-savant.html')
  const profiles = (unit) => {
    const cfg = loadPageConfig(file)
    for (const m of cfg.CFG.metrics) if (BPM.includes(m.key) && unit) m.unit = unit
    const eng = createEngine(JSON.parse(read('public/savant-current.json')), cfg), s = eng.seasons[0]
    return eng.playersOf(s).map((p) => [p.id, eng.profile(p, s).map((r) => [r.key, r.league, r.position, r.stable,
      unit === 'sgn' && BPM.includes(r.key) ? r.text.replace(/%$/, '') : r.text])])
  }
  const now = profiles(), before = profiles('sgn')
  assert.ok(now.length > 300)
  assert.deepEqual(now, before)
  for (const f of ['scripts/lib/player-pages.mjs', 'scripts/lib/movers.mjs']) assert.doesNotMatch(read(f), /NOT_A_PERCENT/)
})

// ---- B363 (L2)
test('B363: a new blend opens on stats its own menu lists', () => {
  const nba = [{ key: 'pts' }, { key: 'ts' }, { key: 'usg' }]
  const college = [{ key: 'usg', ctx: true }, { key: 'rapm' }, { key: 'ts' }]
  assert.deepEqual(L.blendDefaults(nba), [{ key: 'ts', w: 1 }, { key: 'usg', w: 1 }])
  assert.deepEqual(L.blendDefaults(college), [{ key: 'ts', w: 1 }, { key: 'rapm', w: 1 }])
  assert.deepEqual(L.blendable(college).map((s) => s.key), ['rapm', 'ts'])
  assert.match(lab, /useState\(init\.parts \|\| blendDefaults\(stats\)\)/)
})

// ---- B364 (L3), B368 (L7)
const D = { id: ['1', '2', '2', '3', '4'], pos: ['WR', 'RB', 'RET', 'WR', 'QB'], q: [1, 1, 1, 0, 1], name: ['A', 'B', 'B', 'C', 'D'] }
const COL = [10, 20, null, 30, null]
test('B364: Then vs now leaves out a man who did not qualify last season, unless everyone is shown', () => {
  assert.equal(L.earlierValue(D, COL, true)('3', 'WR'), null)
  assert.equal(L.earlierValue(D, COL, false)('3', 'WR'), 30)
  assert.equal(L.earlierValue(D, COL, true)('1', 'WR'), 10)
  assert.match(lab, /earlierValue\(d1, r1\.values\(rank\), st\.all !== '1'\)/)
})
test('B368: a returner listed twice is found by his position, in Then vs now and in Careers', () => {
  const was = L.earlierValue(D, COL, true)
  assert.equal(was('2', 'RB'), 20)
  assert.equal(was('2', 'RET'), null)
  assert.equal(was('2', 'WR'), 20) // he changed position: his first row
  assert.equal(L.rowWith(D, COL, '2'), 1)
  assert.equal(L.rowWith(D, [null, null, 7, null, null], '2'), 2) // a return stat: the row that has it
  assert.equal(L.rowWith(D, COL, '2', 'RET'), 2)
  assert.equal(L.rowWith(D, COL, '2', 'WR'), 1) // no row at that position: his own
  assert.equal(L.rowWith(D, COL, '9'), null)
  assert.doesNotMatch(lab, /new Map\(d1?\.id\.map/)
})

// ---- B365 (L4)
test('B365: the swarm draws the whole range, not the top 600', () => {
  const all = Array.from({ length: 2768 }, (_, i) => i)
  const got = L.spread(all, 600)
  assert.equal(got.length, 600)
  assert.equal(new Set(got).size, 600)
  assert.deepEqual([got[0], got[599]], [0, 2767])
  assert.ok(Math.abs(got[300] - 1384) < 5, 'its middle is the middle')
  assert.deepEqual(L.spread([1, 2, 3], 600), [1, 2, 3])
  assert.doesNotMatch(lab, /ranked\.slice\(0, 600\)/)
  assert.match(lab, /drawn, spread evenly from first to last/)
})

// ---- B366 (L5)
test('B366: the CSV holds plain numbers', () => {
  assert.equal(L.csvNumber('word', 41.26), 41.26) // Self-creation shows as a word on the page
  assert.equal(L.csvNumber('sgn', -3.2), -3.2)
  assert.equal(L.csvNumber('pct3', 0.6234), 0.6234)
  assert.equal(L.csvNumber('per70', 0.25), 17.5) // college rates are stored per possession and shown per 70
  assert.equal(L.csvNumber('num1', null), '')
  const line = L.toCSV(['a'], [[L.csvNumber('snum', -2.5)]]).split('\n')[1]
  assert.equal(line, '-2.5')
  assert.match(lab, /csvNumber\(byKey\.get\(k\)\.unit, v\)/)
})

// ---- B367 (L6)
test('B367: deleting an invented stat leaves the others their names, and a seventh is refused', () => {
  const old = [{ name: 'a' }, { name: 'b' }, { name: 'c' }] // a link from before: numbered by place
  assert.deepEqual(L.withIds(old).map((c) => 'my' + c.k), ['my1', 'my2', 'my3'])
  const left = L.withIds(old).filter((_, i) => i !== 0)
  const link = L.decodeState(L.encodeState({ cx: left, r: 'my2' }))
  assert.deepEqual(L.withIds(link.cx).map((c) => ['my' + c.k, c.name]), [['my2', 'b'], ['my3', 'c']])
  const added = L.saveCustom(left, { name: 'd' })
  assert.equal(added.key, 'my4')
  assert.deepEqual(L.saveCustom(left, { name: 'b2' }, 0), { cx: [{ name: 'b2', k: 2 }, { name: 'c', k: 3 }], key: 'my2' })
  let cx = []
  for (let i = 0; i < 6; i++) cx = L.saveCustom(cx, { name: 's' + i }).cx
  assert.equal(cx.length, 6)
  assert.equal(L.saveCustom(cx, { name: 'seventh' }), null)
  assert.equal(L.saveCustom(cx, { name: 'edit' }, 5).key, 'my6')
})

// ---- B369 (L8)
test('B369: Careers opens on the best three, and a year has its label', () => {
  const d = { id: ['1', '2', '3', '4', '4', '5'], pos: ['G', 'G', 'G', 'G', 'F', 'G'], q: [1, 1, 1, 1, 1, 0] }
  const tov = [3, 1, 2, 4, 5, 0]
  assert.deepEqual(L.bestThree(d, tov, true), ['2', '3', '1'])
  assert.deepEqual(L.bestThree(d, tov, false), ['4', '1', '3']) // 4 is listed twice, counted once
  assert.deepEqual(['2025-26', '1999-00', '2026', 'career'].map(L.seasonTag), ["'26", "'00", "'26", 'career'])
  assert.doesNotMatch(lab, /r\.s\.slice\(5\)/)
})
