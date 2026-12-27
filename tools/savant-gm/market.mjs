// This season's title chance on a GM's page, ours beside the betting markets' (page/market.js): what shows and when, by hand.
//   node --test tools/savant-gm/market.mjs        (part of npm run check:savant-gm)
// No network, no browser: the page's own code, run against a page made of three boxes.

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..'), GM = path.join(ROOT, 'pipeline/basketball/gm')
const code = readFileSync(path.join(GM, 'page/market.js'), 'utf8'), app = readFileSync(path.join(GM, 'page/app.js'), 'utf8')
await import('../../public/savant-paid.js')
const SP = globalThis.SavantPaid
const M = { season: '2026-27', day: '2026-12-27', source: 'The Odds API', url: 'https://the-odds-api.com/', books: ['BetMGM', 'FanDuel'], teams: { SAS: 0.263, BOS: 0.11, UTA: 0, BKN: 0.0004 } }
const at = (d) => Date.parse(d)

/* The page's own helpers, out of app.js, with the clock at `now` and `file` for an answer ('gone': 404; 'down': no network). */
async function shown(s, file, now = '2026-12-27T18:00:00Z') {
  const line = (n) => { const l = app.split('\n').find((x) => x.startsWith(`const ${n} = `)); assert.ok(l, n); return l }
  const boxes = [{}, {}], asked = []
  class Day extends Date { static now() { return at(now) } }
  const c = vm.createContext({ Date: Day, document: { querySelectorAll: () => boxes }, S: s,
    fetch: async (u) => { asked.push(u); if (file === 'down') throw new Error('offline'); return { ok: file !== 'gone', json: async () => { if (file === 'junk') throw new SyntaxError('x'); return file } } } })
  vm.runInContext(['esc', 'code3', 'seasonOf', 'place'].map(line).join('\n') + '\nconst playedTo = () => 2026, team = (t) => ({ SAS: "San Antonio", BOS: "Boston", BKN: "Brooklyn", UTA: "Utah" }[t]); let SPELL = 0, CUR = { spells: [S] };\n' + code + '\nnowOdds(S);', c)
  const first = boxes[0].innerHTML
  for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r))
  assert.deepEqual(boxes[0], boxes[1], 'the overview and What if say the same')
  return { hidden: boxes[0].hidden, first, html: boxes[0].innerHTML, words: boxes[0].innerHTML.replace(/<[^>]*>/g, '|').replace(/\|+/g, '|'), asked }
}
const spurs = { team: 'SAS', active: true, title_chances: { 2026: 0.12, 2027: 0.3789 } }

test('by hand: ours, theirs with the day, and where theirs comes from behind a tap', async () => {
  const r = await shown(spurs, M)
  assert.equal(r.hidden, false); assert.deepEqual(r.asked, ['/contract-value/market.json'])
  assert.match(r.first, /Our model/); assert.doesNotMatch(r.first, /Betting/)          // ours does not wait for theirs
  assert.match(r.words, /^\|San Antonio's title chance, 2026-27\|Our model\|38%\|Betting markets, Dec 27\|26%\|About the betting number\|The middle of BetMGM and FanDuel on Dec 27, with the bookmakers' cut taken out, from \|The Odds API\|\. Our number does not use theirs, and no grade or rank here does\.\|$/)
  assert.match(r.html, /class="us" style="width:100\.0%"/); assert.match(r.html, /class="mk" style="width:69\.4%"/)       // 26.3 of 37.89
  assert.ok(r.html.indexOf('<details') < r.html.indexOf('BetMGM') && !/<details[^>]* open/.test(r.html))
})

test('no file, no network, half a file, last season’s or an old one: only ours', async () => {
  for (const [f, now] of [['gone'], ['down'], ['junk'], [{ season: '2026-27' }], [{ ...M, season: '2025-26' }], [M, '2026-12-31T00:00:00Z'], [{ ...M, teams: { BOS: 0.11 } }]]) {
    const r = await shown(spurs, f, now)
    assert.match(r.words, /^\|San Antonio's title chance, 2026-27\|Our model\|38%\|$/, JSON.stringify(f))
  }
})

test('nothing at all for a GM who has left, with our number held back, or where both are next to nothing', async () => {
  for (const s of [{ ...spurs, active: false }, { ...spurs, title_chances: { 2026: 0.12 } }, { team: 'SAS', active: true }]) { const r = await shown(s, M); assert.equal(r.hidden, true); assert.deepEqual(r.asked, []) }
  assert.equal((await shown({ team: 'BRK', active: true, title_chances: { 2027: 0.0001 } }, M)).hidden, true)
  assert.match((await shown({ team: 'BOS', active: true, title_chances: { 2027: 0.0001 } }, M)).words, /Our model\|0%\|Betting markets, Dec 27\|11%/)       // the gap is the point
})

test('the cut-off is the Value tab’s, case by case', () => {
  const c = vm.createContext({}); vm.runInContext(code, c)
  for (const m of [M, { ...M, season: '2027-28' }, { ...M, day: '' }, { ...M, teams: null }, {}, null]) for (const t of ['SAS', 'UTA', 'XXX']) for (const s of ['2026-27', '2025-26'])
    for (const d of ['2026-12-26T12:00:00Z', '2026-12-27T00:00:00Z', '2026-12-30T23:59:59Z', '2026-12-31T00:00:00Z', '2027-02-01T00:00:00Z'])
      assert.equal(JSON.stringify(c.marketOdds(m, t, s, at(d))), JSON.stringify(SP.marketOdds(m, t, s, at(d))), [JSON.stringify(m), t, s, d].join(' '))
})

test('shown, never used: no code behind a grade reads the markets', () => {
  for (const f of readdirSync(GM).filter((x) => x.endsWith('.py'))) assert.ok(!/market\.json|import market\b|contract_value\W+market\b/.test(readFileSync(path.join(GM, f), 'utf8')), f)
  for (const f of readdirSync(path.join(GM, 'page')).filter((x) => x.endsWith('.js') && x !== 'market.js')) assert.ok(!/MARKET\b|marketOdds|market\.json/.test(readFileSync(path.join(GM, 'page', f), 'utf8')), f)
  assert.equal(app.match(/nowOdds\(/g).length, 1)
  const page = readFileSync(path.join(ROOT, 'public/gm-savant.html'), 'utf8')
  assert.ok(page.includes(code), 'the page is built with it: run page/assemble.py'); assert.equal(page.match(/class="nowodds"/g).length, 2)
})
