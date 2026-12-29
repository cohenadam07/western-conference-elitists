// What every contract number means (public/savant-paid-guide.js), held to what the site and the connector show.
//
//   node --test tools/savant-paid/guide.mjs        (part of npm run check:savant-paid)
//
//   1. every stat on the card has its per-$1M words, or the reason it has no such number: a new stat with neither fails here
//   2. every money and team number in WCE Lab, on the leaderboard and in the connector has an entry
//   3. each entry says four things, in whole sentences: what it is, how it is worked out, what to use it for, what it can't say
//   4. no name stands for two numbers, no entry is left over, and nothing reads as a verdict
//   5. facts in the words are the facts in the code: how many players he is compared with, the minimum, the look-back
//      weights, the ranges, how many games are needed

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import '../../public/savant-paid.js'
import '../../public/savant-paid-guide.js'
import { readPageConfig } from '../../scripts/lib/savant-api.mjs'
import { FIXED, TEAM_MONEY } from '../../scripts/lib/lab-contracts.mjs'

const PUB = path.join(path.dirname(fileURLToPath(import.meta.url)), '../../public'), J = (f) => JSON.parse(readFileSync(path.join(PUB, f), 'utf8'))
const SP = globalThis.SavantPaid, G = globalThis.SavantPaidGuide
const { cfg, explain } = readPageConfig(readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8'))
const card = (m) => ({ label: m.label, what: explain[m.key]?.what, first: m.first || m.since })
const PER = cfg.metrics.filter((m) => SP.counts(m.key)).map((m) => [m.key, G.per(m.key, card(m))])
const MODEL = J('contract-value/model.json'), FORE = J('contract-value/forecast.json')
const rule = (name) => G.RULES.find((r) => r[0] === name)[1]

const sentence = (t, at, min = 12) => {
  assert.equal(typeof t, 'string', `${at}: nothing there`)
  assert.ok(t.length >= min, `${at}: "${t}" is too short to help`)
  assert.match(t, /[.?]$/, `${at}: not a whole sentence: "${t.slice(-40)}"`)
  assert.doesNotMatch(t, /undefined|null|NaN|\{|\}|\s{2}|\.\./, `${at}: ${t}`)
  assert.doesNotMatch(t, /[—–]/, `${at}: a dash the site does not use: ${t}`)
}
const whole = (g, at) => { for (const k of ['what', 'how', 'use', 'not']) sentence(g[k], `${at}.${k}`); assert.ok(g.label && g.unit, `${at}: no label or unit`) }

test('every stat on the card has its per-$1M words, or the reason it has none', () => {
  const labels = Object.fromEntries(cfg.metrics.map((m) => [m.key, m.label]))
  for (const m of cfg.metrics) {
    const g = G.per(m.key, card(m)), w = G.why(m.key, (k) => labels[k])
    assert.ok(!g !== !w, `${m.key} (${m.label}): it needs its words or its reason, and has ${g ? 'both' : 'neither'}`)
    if (w) { sentence(w, m.key); continue }
    whole(g, m.key)
    assert.ok(g.label.endsWith(' per $1M') && g.unit.endsWith(' per $1M of pay'), `${m.key}: ${g.label}`)
    assert.ok(explain[m.key]?.what && g.what.includes(explain[m.key].what), `${m.key}: the card's own explanation is not in it`)
    assert.equal(g.more_is_worse, !!SP.spec(m.key).bad, m.key)
    if (g.also) sentence(g.also, `${m.key}.also`)
    if (g.more_is_worse) assert.match(g.not, /More is worse/, `${m.key} does not say more is worse`)
    if (g.signed) assert.match(`${g.use} ${g.not} ${g.also || ''}`, /zero/i, `${m.key} can fall below zero`)
  }
  assert.ok(PER.length > 150, `${PER.length} stats`)
})

test('a share says what it is a share of, and nothing is left over', () => {
  for (const [k] of PER) {
    const kind = SP.spec(k).kind
    assert.ok(G.HOW[kind], `${k}: no words for how a "${kind}" is counted`)
    if (G.HOW[kind].includes('{of}')) assert.ok(G.OF[k], `${k}: a ${kind} of what?`)
  }
  const keys = new Set(PER.map(([k]) => k))
  assert.deepEqual(Object.keys(G.OF).filter((k) => !keys.has(k)), [], 'in OF, not a counted stat')
  for (const [name, map] of [['also', G.ALSO], ['groups', Object.assign({}, ...G.GROUPS.map((g) => g[0]))]]) assert.deepEqual(Object.keys(map).filter((k) => !keys.has(k)), [], `in ${name}, not a counted stat`)
  const said = G.GROUPS.flatMap((g) => Object.keys(g[0]))
  assert.deepEqual(said.filter((k, i) => said.indexOf(k) !== i), [], 'in two groups')
})

test('every money number the site and the connector show has an entry', () => {
  for (const [k, g] of [...Object.entries(G.MONEY), ...Object.entries(G.TEAM)]) whole(g, k)
  const site = readFileSync(path.join(PUB, 'savant-paid-tab.js'), 'utf8')
  const board = [...site.matchAll(/\{key: '(\w+)', label: '([^']+)', unit: 'usds?', group: 'Contract'/g)]
  assert.equal(board.length, 8)
  for (const [, k, label] of board) assert.equal(G.MONEY[k]?.label, label, `the leaderboard calls ${k} "${label}"`)
  assert.deepEqual(FIXED.map((f) => f[0]).filter((k) => !G.MONEY[k]), [], 'in WCE Lab without an entry')
  assert.deepEqual(TEAM_MONEY.map((t) => t.key).sort(), Object.keys(G.TEAM).sort())
  // not columns in the Lab since Adam's "there's no way we need them all" (Dec 29 2026): the connector can still be asked for them. The last two are a place and a word
  assert.deepEqual(Object.keys(G.MONEY).filter((k) => !FIXED.some((f) => f[0] === k)).sort(), ['deal1', 'deal2', 'deal4', 'deal5', 'dealedgewell', 'dealnetwell', 'extnet', 'moneysure', 'nextlvl', 'nextmin', 'reading', 'surplus', 'surplusrank', 'worth', 'worthnow', 'worthvorp', 'worthwell'])
  assert.ok(G.RULES.some(([, t]) => t.includes('Every worth is priced by wins and championships, three quarters and one quarter')), 'how stars are priced')
  // the numbers behind the price, and how many contracts they were compared on
  const F = MODEL.free, word = { 1.4: '1.4', 2: 'two', 3: 'three', 4: 'four', 4.5: 'four and a half', 5: 'five', 5.5: 'five and a half', 6: 'six' }[F.points]
  assert.ok(G.MONEY.worth.how.includes(`An average starter is ${word} points a game above that player`) && G.MONEY.worth.how.includes(`${F.deals.toLocaleString('en-US')} contracts`) && G.MONEY.worth.how.includes(`${F.games.toLocaleString('en-US')} playoff games`), 'the level of a free player moved: reword worth')
  assert.deepEqual([F.under, F.titles], [2, 0.25], 'reword worth'); assert.ok(G.MONEY.worth.how.includes(`anything from ${F.lo} to ${F.hi} does`) && G.MONEY.worth.how.includes(`A sure title costs ${Math.round(100 * F.price)}% of the cap`), 'the price moved: reword worth')
  assert.ok(G.MONEY.worth.how.includes(`${String(F.load).slice(1)} of a point a game for each point of usage`), 'what usage adds moved: reword worth')
  for (const p of Object.values(FORE.players).slice(0, 50)) assert.deepEqual(Object.keys(p.if).filter((k) => !G.MOVES[k]), [], 'moves a price, with no words')
})

test('no name stands for two numbers, and nothing reads as a verdict', () => {
  const names = [...Object.values(G.MONEY), ...Object.values(G.TEAM), ...PER.map((x) => x[1])].map((g) => g.label.toLowerCase())
  assert.deepEqual(names.filter((x, i) => names.indexOf(x) !== i), [])
  for (const [name, text] of G.RULES) { sentence(text, name); if (name !== 'The model’s view') assert.doesNotMatch(text, /overpaid|underpaid|bargain|steal\b/i, name) }
  for (const g of [...Object.values(G.MONEY), ...Object.values(G.TEAM), ...PER.map((x) => x[1])]) assert.doesNotMatch(`${g.what} ${g.how} ${g.use} ${g.not}`, /overpaid|underpaid|bargain|should (buy|sell|trade)/i, g.label)
  for (const k of ['worth', 'addpg', 'titleodds', 'homeodds', 'worthvorp', 'worthnow', 'worthfull', 'surplus', 'yearnet', 'deal1', 'deal3', 'deal5', 'dealnet', 'dealworth', 'extnet']) assert.ok(G.MONEY[k].what.includes(G.VIEW), `${k} does not say it is the model's view`)
})

test('the facts in the words are the ones in the code', () => {
  const pct = (x) => `${+(100 * x).toFixed(2)}%`
  assert.ok(G.MONEY.surplusrank.how.includes(pct(MODEL.floor)) && rule('Blank is not zero').includes(pct(MODEL.floor)), `the minimum is ${pct(MODEL.floor)}`)
  for (const w of MODEL.past.rate) assert.ok(G.MONEY.addpg.how.includes(String(+w.toFixed(2))), `a past season counts ${w}`)
  { const T = JSON.parse(readFileSync(new URL('../../pipeline/basketball/contract_value/own_tests.json', import.meta.url), 'utf8')).after_28_games, b = T.off['2.5'], e = Math.floor(b.favorites_expected)
    assert.ok(G.MONEY.homeodds.not.includes(`In ${T.seasons} past seasons, 28 games in, favorites won ${b.favorites_won} titles where this said ${e} or ${e + 1}.`), `favorites won ${b.favorites_won} against ${b.favorites_expected}`) }
  const miss = MODEL.misses, lo = 100 * miss[0][1], hi = 100 * miss.at(-1)[1]
  const [, a, b] = G.MONEY.reading.how.match(/from about ([\d.]+)% of the cap at the bottom to ([\d.]+)% at the top/)
  assert.ok(Math.abs(a - lo) <= 0.15 && Math.abs(b - hi) <= 0.6, `the usual miss runs from ${lo} to ${hi}`)
  const stars = Object.values(FORE.players).filter((p) => p.l[0] >= 3).length
  assert.ok(stars >= 12 && stars <= 30, `"about 20 players a season are forecast at +3 or better": ${stars} now`)
  assert.equal(MODEL.priced_from, G.MONEY.worth.since); assert.equal(MODEL.priced_from, G.MONEY.addpg.since)
  assert.ok(G.MONEY.addpg.how.includes(`Ranked from ${SP.LEVEL_MIN} minutes`))
  for (const n of [1, 2, 3, 4, 5]) assert.ok(FORE.range[n], `no range for ${n} years`)
})
