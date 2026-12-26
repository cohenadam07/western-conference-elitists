// tools/savant-mcp/valueguide.mjs — what the connector says about Savant value is true of the models.
//
//   node --test tools/savant-mcp/valueguide.mjs     (part of npm run check:savant-mcp)
//
// The words are in api/_value-guide.js and are a description of four models that live elsewhere. Each claim is held
// here to the model's own files, so a refit that makes a sentence false fails until the sentence is changed. That both
// halves of every answer carry the words is in tools/bug-squash/b206_both_halves.mjs.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { VALUE_GUIDE, VALUE_SHORT, valueNotes } from '../../api/_value-guide.js'
import { readTier } from '../../api/_skills.js'
import '../../public/savant-cbb.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const text = (f) => readFileSync(path.join(ROOT, f), 'utf8')
const json = (f) => JSON.parse(f.endsWith('.gz') ? gunzipSync(readFileSync(path.join(ROOT, f))).toString('utf8') : text(f))
const says = (sport, ...res) => { const s = valueNotes(sport).join(' '); for (const re of res) assert.match(s, re, sport) }

test('every sport: the 25th-percentile replacement, a season total, and never "best players"', () => {
  assert.equal(json('public/savant-value.json').repl_pct, 25)
  assert.equal(json('pipeline/college/seed/value_model.json').repl_pct, 25)
  assert.match(text('pipeline/football/award.py'), /^REPLACEMENT_PCT = 25\b/m)
  assert.match(text('pipeline/cfb/value.py'), /^REPL_PCT = 25\b/m)
  for (const sport of Object.keys(VALUE_GUIDE)) says(sport, /25th percentile of qualified players/, /season total/, /most valuable seasons .*not the best players/, /missed games/)
  assert.match(VALUE_SHORT, /most valuable seasons, not the best players/)
})

test('NBA: usage earns some credit, defense is steals and blocks, on/off is the smaller part and starts in 2007-08', () => {
  const m = json('public/savant-value.json'), feats = Object.fromEntries(m.parts.map((p) => [p.key, p.feats]))
  assert.deepEqual(feats, { scoring: ['sceff', 'usg', 'tp3r', 'ftr'], playmaking: ['ast', 'tov'], rebounding: ['oreb', 'dreb'], defense: ['stl', 'blk'], floor: [] })
  assert.ok(m.beta.usg > 0 && m.beta.sceff > m.beta.usg)
  assert.ok(m.K > 0 && Object.values(m.credit).some((c) => c < 1))
  says('nba', /efficiency first, with some credit for how much of the offense he uses/, /steals and blocks/, /follows a player to a new team/, /From 2007-08 a smaller part is his luck-adjusted on\/off/)
})

test('college basketball: volume by itself is worth nothing, and the weights come from team results', () => {
  const m = json('pipeline/college/seed/value_model.json')
  assert.equal(m.beta.usg, 0, 'usage has a weight now: "Taking a lot of shots earns nothing by itself" is no longer true')
  assert.equal(m.method, 'team results')
  assert.ok(m.beta.sceff > 0 && m.beta.ast > 0 && m.beta.tov < 0 && m.beta.oreb > 0 && m.beta.dreb > 0 && m.beta.stl > 0 && m.beta.blk > 0)
  assert.match(text('pipeline/college/college_value.py'), /return c\.get\("ag"\) or c\.get\("a"\)/)     // the opponent-adjusted column first
  says('cbb', /earns nothing by itself/, /adjusted for the opponents he faced/, /college teams' results/, /not for how good his own team is/)
})

test('college basketball: the on-floor part starts in 2024-25, and parts, rate and value add up in the published files', () => {
  says('cbb', /From 2024-25 a smaller part is how his team does with him on and off the floor/)
  const M = globalThis.SavantCBB
  for (const [season, floor] of [['2023-24', false], ['2025-26', true]]) {
    const d = json(`public/cbb/s/${season}.json.gz`)
    let box = 0, on = 0, n = 0
    d.players.forEach((p, i) => {
      if (!p[11]) return
      const v = M.valueLine(d, i)
      assert.equal(v.on_floor_part, floor)
      const parts = Object.values(v.parts).reduce((a, b) => a + (b || 0), 0)
      assert.ok(Math.abs(parts - v.rate) < 0.06, `${p[1]} ${season}: parts ${parts}, rate ${v.rate}`)
      assert.ok(Math.abs(((v.rate - v.replacement) * v.possessions) / 100 - v.value) < 0.3, `${p[1]} ${season}`)
      on += Math.abs(v.parts.floor || 0); box += Math.abs(v.parts.scoring) + Math.abs(v.parts.playmaking) + Math.abs(v.parts.rebounding) + Math.abs(v.parts.defense); n++
    })
    assert.ok(n > 1000)
    assert.ok(floor ? on > 0 && on < box / 4 : on === 0, `${season}: on-floor ${on}, box ${box}`)
  }
})

test('NFL: graded by parts of the job, a lineman mostly on his line, quarterbacks far above the rest', () => {
  const src = text('pipeline/football/award.py'), w = json('pipeline/football/award_weights.json')
  for (const label of ['Passing', 'Designed runs', 'Earning targets', 'What he does with a target', 'Coverage', 'Ball production', 'Staying clean', 'Run support and tackling']) assert.ok(src.includes(`'${label}'`), label)
  const credit = (g) => w.pos[g].facets.filter((f) => f.key !== 'flags' && f.credit).map((f) => f.credit)
  assert.ok(credit('OL').every((c) => c < 0.5), 'more of a lineman\'s play is his own now')
  const d = json('public/football-savant-data.json'), top = {}         // a finished season: week 1 can say anything
  for (const p of d.data['2025'].players) if (p.m.sav != null) top[p.pos] = Math.max(top[p.pos] ?? -Infinity, p.m.sav)
  for (const [pos, v] of Object.entries(top)) if (pos !== 'QB') assert.ok(top.QB > v, `${pos} ${v} is over the top quarterback's ${top.QB}`)
  says('nfl', /quarterback on passing and designed runs/, /most of an offensive lineman's value is his line's play/, /compare players within a position/)
})

test('college football: what defenders are credited for, and quarterbacks far above the rest', () => {
  const src = text('pipeline/cfb/value.py')
  for (const k of ['sack', 'hur', 'tfl', 'stop', 'int', 'pbu', 'ff']) assert.ok(src.includes(`w("${k}")`), k)
  const d = json('public/cfb/s/2025.json.gz'), slot = d.cols.indexOf('slot'), top = {}
  d.players.forEach((p, i) => { const v = d.value.v[i]; if (v != null) top[p[slot]] = Math.max(top[p[slot]] ?? -Infinity, v) })
  for (const [pos, v] of Object.entries(top)) if (pos !== 'QB') assert.ok(top.QB > 2 * v, `${pos} ${v}`)
  says('cfb', /sacks, other tackles for loss, run stops, interceptions, pass break-ups, forced fumbles and quarterback hurries/, /offensive line is valued only as a unit/, /FBS-vs-FBS games only/)
})

test('the explain-savant-value skill prints the same words, and no em dash reaches a post', () => {
  const files = readTier('public'), ref = files['explain-savant-value/references/by-sport.md'].toString('utf8')
  for (const g of Object.values(VALUE_GUIDE)) for (const line of Object.values(g)) assert.ok(ref.includes(line), `by-sport.md is missing: ${line}`)
  for (const [p, b] of Object.entries(files)) if (p.startsWith('explain-savant-value/')) assert.doesNotMatch(b.toString('utf8'), /\u2014/, p)
  assert.doesNotMatch(Object.keys(VALUE_GUIDE).flatMap(valueNotes).concat(VALUE_SHORT).join(' '), /\u2014/)
})
