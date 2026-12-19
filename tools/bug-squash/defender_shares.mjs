// B140 (Dec 2026): the NBA's tracking gives some shots no closest-defender distance (2026-27 so far: 2.8% of
// the league's shots; Shai Gilgeous-Alexander 53 of 590). The shot splits' closest-defender shares were the
// NBA's frequencies over all his shots, so they summed to 91 with nothing saying why. ext_engine now gives
// shares of the shots that have a distance and "defn" = [banded, all]; the connector and the page say how
// many have none. This runs the connector's describePanel and the page's own panel code on SGA's numbers.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { describePanel } from '../../api/_basketball-ext.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const PAGE = readFileSync(path.join(ROOT, 'public', 'basketball-savant.html'), 'utf8')

const DEF = { '0-2 Feet - Very Tight': [5.8, 54.8, 31], '2-4 Feet - Tight': [46.9, 51.4, 252], '4-6 Feet - Open': [34.6, 51.1, 186], '6+ Feet - Wide Open': [12.7, 62.5, 68] }
const SGA = { drib: { '0 Dribbles': [100, 50, 590] }, def: DEF, defn: [537, 590] }
const FULL = { drib: { '0 Dribbles': [100, 50, 537] }, def: DEF }
const NOTE = 'Closest defender: shares of the 537 shots with a defender distance. The NBA\u2019s tracking has none for the other 53 of his 590.'

test('the connector says how many shots have no defender distance, and only when some do', () => {
  const got = describePanel('ss', SGA)
  assert.ok(got.lines.includes(NOTE.replace('\u2019', "'")), got.lines.join('\n'))
  assert.deepEqual(got.data['closest defender coverage'], { shots_with_defender_distance: 537, all_shots: 590, without: 53 })
  assert.deepEqual(got.data['closest defender'].map((r) => r.share), [5.8, 46.9, 34.6, 12.7])
  const noTable = describePanel('ss', { drib: SGA.drib, defn: [537, 590] })
  assert.ok(!noTable.lines.some((l) => l.includes('defender distance')), 'a note without the table')
  const full = describePanel('ss', FULL)
  assert.ok(!full.lines.some((l) => l.includes('defender distance')), full.lines.join('\n'))
  assert.equal(full.data['closest defender coverage'], undefined)
})

// The page's XRENDER.ss, run as the page runs it, with its table helpers stubbed to plain text.
function pageSS() {
  const i = PAGE.indexOf('  ss:function(d){')
  const j = PAGE.indexOf('\n  tp:function(d){', i)
  assert.ok(i > 0 && j > i, 'XRENDER.ss not found on the page')
  const body = PAGE.slice(i, j).replace(/^ {2}ss:/, 'return ').replace(/,\s*$/, '')
  const stubs = {
    xTable: (h, rows) => rows.join('|'), xRow: (cells) => cells.join(','), xpct: (v) => `${v}%`,
    xssLabel: (k, v) => v, XSS_ORDER: { def: Object.keys(DEF), drib: ['0 Dribbles'] },
  }
  return new Function(...Object.keys(stubs), body)(...Object.values(stubs))
}

test('the page says the same under the closest-defender table, and nothing when every shot has a distance', () => {
  const ss = pageSS()
  const html = ss(SGA)
  assert.ok(html.includes(NOTE), html)
  assert.ok(!ss(FULL).includes('defender distance'))
  assert.ok(!ss({ drib: SGA.drib, defn: [537, 590] }).includes('defender distance'), 'a note without the table')
})

test('Self-creation\'s explainer says it divides by the shots with a defender distance', () => {
  const line = PAGE.split('\n').find((l) => l.startsWith(' selfcr:{'))
  assert.ok(line, 'selfcr explainer not found')
  const e = JSON.parse(line.slice(line.indexOf('{')).replace(/,\s*$/, ''))
  assert.match(e.formula, /÷ \(FGA with a defender distance\)/)
  assert.doesNotMatch(e.formula, /share of his FGA with the closest defender 0/)
  const src = readFileSync(path.join(ROOT, 'tools', 'savant-explainers', 'explainers.py'), 'utf8')
  assert.ok(src.includes(e.formula), 'the page and tools/savant-explainers/explainers.py disagree on the formula')
})

test('the shot splits\' explainer says its closest-defender shares are of the shots with a distance, as its source does', () => {
  const line = PAGE.split('\n').find((l) => l.startsWith(' x_ss:{'))
  assert.ok(line, 'x_ss explainer not found')
  const e = JSON.parse(line.slice(line.indexOf('{')).replace(/,\s*$/, ''))
  assert.match(e.formula, /Closest defender, from 2026-27: share of the attempts that have a defender distance/)
  const src = readFileSync(path.join(ROOT, 'pipeline', 'basketball', 'ext_config.py'), 'utf8')
  assert.ok(src.includes('share of the attempts that have a defender distance'), 'pipeline/basketball/ext_config.py lost the closest-defender sentence')
})
