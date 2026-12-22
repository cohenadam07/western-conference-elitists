// tools/bug-squash/b206_dictionary.mjs — B206: savant_sql's table list named the analysis-only tables
// (nba.player_stats, cbb.player_stats and others) in its text and left them out of its structured half,
// which is the only half many apps show the model. Both halves must name every one.
//
//   node --test tools/bug-squash/b206_dictionary.mjs     (part of npm run check:bug-squash)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import * as analysis from '../../api/_analysis.js'
import { manifest } from '../../api/_sql.js'

const sql = Object.values(analysis).find((v) => Array.isArray(v) && v[0]?.name === 'savant_sql')[0]

test('the table list names every analysis-only table in both halves', async () => {
  const only = Object.entries((await manifest()).tables).filter(([, v]) => v.analysis_only).map(([k]) => k).sort()
  assert.ok(only.includes('nba.player_stats') && only.includes('cbb.player_stats'))
  const all = await sql.run({ dictionary: {} })
  assert.deepEqual(Object.keys(all.structured.analysis_only_tables).sort(), only)
  for (const k of only) assert.ok(all.text.includes(k), k)
  const cbb = await sql.run({ dictionary: { sport: 'cbb' } })
  assert.deepEqual(Object.keys(cbb.structured.analysis_only_tables).sort(), only.filter((k) => k.startsWith('cbb.')))
  assert.match(cbb.structured.analysis_only_tables['cbb.player_stats'].seasons, /^2009-10 to 20\d\d-\d\d$/)
})

test('a sport with none says nothing about them', async () => {
  const nfl = await sql.run({ dictionary: { sport: 'nfl' } })
  assert.equal(nfl.structured.analysis_only_tables, undefined)
})
