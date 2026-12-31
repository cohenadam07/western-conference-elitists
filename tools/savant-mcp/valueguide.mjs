// tools/savant-mcp/valueguide.mjs — what the connector says about Savant value is true of the models.
//
//   node --test tools/savant-mcp/valueguide.mjs     (part of npm run check:savant-mcp)
//
// The words are in api/_value-guide.js and are a description of four models that live elsewhere (college basketball's is the player
// rating since Dec 2026: public/savant-cbb.js seasonValue). Each claim is held
// here to the model's own files, so a refit that makes a sentence false fails until the sentence is changed. That both
// halves of every answer carry the words is in tools/bug-squash/b206_both_halves.mjs.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { CBB_VALUE_SHORT, VALUE_GUIDE, VALUE_SHORT, valueNotes } from '../../api/_value-guide.js'
import { readTier } from '../../api/_skills.js'
import '../../public/savant-cbb.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const text = (f) => readFileSync(path.join(ROOT, f), 'utf8')
const json = (f) => JSON.parse(f.endsWith('.gz') ? gunzipSync(readFileSync(path.join(ROOT, f))).toString('utf8') : text(f))
const says = (sport, ...res) => { const s = valueNotes(sport).join(' '); for (const re of res) assert.match(s, re, sport) }

test('every sport: what its zero is, a season total, and never "best players"', () => {
  assert.equal(json('public/savant-value.json').repl_pct, 25)
  assert.match(text('pipeline/football/award.py'), /^REPLACEMENT_PCT = 25\b/m)
  assert.match(text('pipeline/cfb/value.py'), /^REPL_PCT = 25\b/m)
  for (const sport of Object.keys(VALUE_GUIDE)) says(sport, sport === 'cbb' ? /over an average D1 player, at any position/ : /25th percentile of qualified players/, /season total/, /most valuable seasons .*not the best players/, /missed games/)
  for (const s of [VALUE_SHORT, CBB_VALUE_SHORT]) assert.match(s, /most valuable seasons, not the best players/)
  assert.match(CBB_VALUE_SHORT, /against an average D1 player at any position/)
  assert.doesNotMatch([...valueNotes('cbb'), CBB_VALUE_SHORT].join(' '), /replacement/)
})

test('NBA: usage earns some credit, defense is steals and blocks, on/off is the smaller part and starts in 2007-08', () => {
  const m = json('public/savant-value.json'), feats = Object.fromEntries(m.parts.map((p) => [p.key, p.feats]))
  assert.deepEqual(feats, { scoring: ['sceff', 'usg', 'tp3r', 'ftr'], playmaking: ['ast', 'tov'], rebounding: ['oreb', 'dreb'], defense: ['stl', 'blk'], floor: [] })
  assert.ok(m.beta.usg > 0 && m.beta.sceff > m.beta.usg)
  assert.ok(m.K > 0 && Object.values(m.credit).some((c) => c < 1))
  says('nba', /efficiency first, with some credit for how much of the offense he uses/, /steals and blocks/, /follows a player to a new team/, /From 2007-08 a smaller part is his luck-adjusted on\/off/)
})

test('college basketball: the rating without its recruiting part, times possessions, and an average D1 player is zero', () => {
  says('cbb', /his player rating without its recruiting part/, /times the possessions he played/, /Recruiting stars, votes and awards are not in it/, /players at different positions can go on one list/)
  const M = globalThis.SavantCBB, sum = (a) => a.reduce((x, y) => x + y, 0)
  for (const season of ['2023-24', '2025-26']) {
    const d = json(`public/cbb/s/${season}.json.gz`), V = M.seasonValue(d), men = V.map((v, i) => i).filter((i) => V[i])
    for (const i of men) assert.ok(Math.abs(V[i].rate - (d.values.prtg.r[i] - (d.rparts.recruiting[i] || 0) + ((d.full.back[i] || [])[2] || 0))) < 0.006 && Math.abs(V[i].rate * V[i].full / 100 - V[i].total) < 0.051, `${d.players[i][1]} ${season}`)
    const mean = sum(men.map((i) => d.values.prtg.r[i] * V[i].poss)) / sum(men.map((i) => V[i].poss))
    assert.ok(Math.abs(mean) < 0.5, `${season}: the average D1 man's rating is ${mean}, not zero`)
  }
})

test('college basketball: what counts is what the rating is made of, lineups from 2024-25, and a blowout counts at his share of closer games', () => {
  says('cbb', /opponent-adjusted scoring, passing and turnovers, rebounding, and steals and blocks, with his team's strength, his role and position/, /From 2024-25, what his lineups did beyond that is added\. A game decided by 15 or more counts at the share of a game he plays in closer ones/, /His team's strength is part of it/, /defense beyond steals, blocks and rebounds/)
  const M = globalThis.SavantCBB, d = json('public/cbb/s/2025-26.json.gz'), old = json('public/cbb/s/2023-24.json.gz')
  assert.deepEqual(Object.keys(d.rparts).sort(), ['lineups', 'minutes', 'playmaking', 'position', 'rebounding', 'recruiting', 'scoring', 'stocks', 'team'])
  assert.ok(d.rparts.lineups.some((x) => Math.abs(x) > 0.5) && old.rparts.lineups.every((x) => !x), 'lineups start in 2024-25')
  const more = (doc) => M.seasonValue(doc).filter((v) => v && v.full > v.poss + 20).length
  for (const x of [old, d]) assert.ok(more(x) > 100, `${x.season}: men who sat out decided games are given them back, every season`)
  assert.match(text('pipeline/college/full_games.py'), /\b15\b/, 'the margin that makes a game decided')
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
  assert.doesNotMatch(Object.keys(VALUE_GUIDE).flatMap(valueNotes).concat(VALUE_SHORT, CBB_VALUE_SHORT).join(' '), /\u2014/)
})
