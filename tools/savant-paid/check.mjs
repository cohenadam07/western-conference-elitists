// Check for the Value tab and the leaderboard's per-$1M view: public/savant-paid.js (the math), the small file it reads
// (public/contract-value/model.json) and the page that shows it (public/savant-paid-tab.js).
//
//   node --test tools/savant-paid/check.mjs        (npm run check:savant-paid)
//
// What it holds:
//   1. every stat on the card has an entry saying what it counts, or why it can't be divided by a salary; no extras
//   2. every season total, per-$1M number, percentile, worth and rank equals a second calculation in Python
//      (second.py), for the season under way and five older ones
//   3. the totals: the league's worth equals the league's pay; twos, threes and free throws add up to the points;
//      steals and blocks to both together; the counts match the per-game line on the card
//   4. five players worked by hand from ESPN's season totals and the salaries on file
//   5. the edges: a man paid who never played, a stat nobody tracked, losses, ties, thin seasons
//   6. the season under way counts the last three too: worked by hand, a cold start costs less than it does on this season
//      alone, a finished season stands by itself, and the weights are the ones past.py measured
//   7. what a new deal is worth (forecast.json) equals a second calculation in another language (deal.mjs) for every player;
//      the price adds up to a league's pay; getting older never helps; each learned number is the one the tests scored;
//      and so does what every contract is worth from this season to its last (whole.py), with options worked by hand
//   8. each team's title chance this season, with and without its players (own.json), equals the season played out again by
//      other code on other random numbers (own.py); worked by hand; and what it said of past seasons is on file
//   9. model.json is what build.py writes, its price is point.json's, and a stale or broken input is caught
// The tests named "gate:", "new deal gate:" and "own title gate:" are the ones the nightly refresh runs before it commits
// (contract_value/gate.py).
// No network, no keys. Needs python3 with numpy (tools/savant-value/value.py uses it).

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFile, spawnSync } from 'node:child_process'
import fs, { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import os, { tmpdir } from 'node:os'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-value.js'
import '../../public/savant-paid.js'
import { HUNDREDS, LOOK, TREES_COUNT, TRUST, ahead, boxOnly, cameTo, carries, crowned, expected, givenBack, history, lift, lostOne, miss, played, price, secondOpinion, stands, staysOn, unhurt, worths } from './deal.mjs'
import { apart, recount } from './twos.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const text = (...p) => readFileSync(path.join(ROOT, ...p), 'utf8')
const json = (...p) => JSON.parse(readFileSync(path.join(PUB, ...p), 'utf8'))
const SP = globalThis.SavantPaid, SV = globalThis.SavantValue

const page = text('public', 'basketball-savant.html')
const CFG = JSON.parse(page.slice(page.indexOf('const CFG  = ') + 13, page.indexOf('\n};', page.indexOf('const CFG  = ')) + 2))
const grab = (name) => { const m = page.match(new RegExp(`const ${name}\\s*=\\s*(\\{[^;]*\\});`)); return m ? Function(`return (${m[1]})`)() : {} }
const FIX_ID = grab('POS_FIX_ID'), FIX_NAME = grab('POS_FIX_NAME')
const plain = (s) => (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
const posOf = (p) => FIX_ID[p.id] || FIX_NAME[plain(p.name)] || p.pos
const MODEL = json('contract-value', 'model.json'), VALUE = json('savant-value.json')
const NOWFILE = json('savant-current.json'), NOW = Object.keys(NOWFILE.data)[0]
const OLD = json('savant-data.json')

// the season's rows as the page holds them: the card's stats, then the More stats once their file is in (extLoad)
const ROWS = {}
function rowsOf(s) {
  if (ROWS[s]) return ROWS[s]
  const rows = (NOWFILE.data[s] || OLD.data[s]).players, f = path.join(PUB, 'savant-ext', 's', s + '.json')
  if (existsSync(f)) {
    const x = JSON.parse(readFileSync(f, 'utf8'))
    for (const p of rows) (x.players[p.id]?.season || []).forEach((c, i) => { if (c) (p.m[x.keys[i]] ||= {}).season = c[2] ? { v: c[0], n: c[1], note: c[2] } : { v: c[0], n: c[1] } })
  }
  return (ROWS[s] = rows)
}
const courtOf = (s) => (existsSync(path.join(PUB, 'contract-value', 'court', s + '.json')) ? json('contract-value', 'court', s + '.json') : null)
const DONE = {}
function make(s, change) {
  let rows = rowsOf(s), sal = json('contracts', 's', s + '.json')
  if (change) { rows = structuredClone(rows); change(rows, sal) }
  return SP.season({ season: s, players: rows, sal, model: MODEL, live: s === NOW, value: MODEL.seasons[s] ? SV.season(rows, VALUE, posOf) : null, court: courtOf(s), past: s === NOW ? pastOf(s) : null })
}
// the three seasons before, as the page hands them over (savant-paid-tab.js pastOf)
const before = (s, i) => `${+s.slice(0, 4) - i}-${String((+s.slice(0, 4) - i + 1) % 100).padStart(2, '0')}`
const pastOf = (s) => ({ seasons: [1, 2, 3].map((i) => ({ season: before(s, i), players: OLD.data[before(s, i)]?.players || [] })), value: (rows) => SV.season(rows, VALUE, posOf), posOf })
const season = (s) => (DONE[s] ||= make(s))
const COUNTED = CFG.metrics.map((m) => m.key).filter((k) => SP.counts(k))
const OLDER = ['2025-26', '2024-25', '2019-20', '2008-09', '1998-99', '1991-92']      // seasons that no longer change

const second = (list) => new Promise((ok, no) => execFile('python3', [path.join(ROOT, 'tools/savant-paid/second.py'), ...list], { maxBuffer: 1 << 28 }, (e, out, err) => (e ? no(new Error(err || e.message)) : ok(JSON.parse(out)))))
const RUN = {}
const twice = async (s) => (RUN[s === NOW] ||= second(s === NOW ? [NOW] : OLDER)).then((x) => x[s])

/* Everything the two calculations disagree on for one season (or for one player in it). */
function differences(S, two, only) {
  const bad = [], say = (t) => bad.push(t), near = (a, b, tol) => (a == null || b == null ? a == null && b == null : Math.abs(a - b) <= tol)
  if (S.pool.length !== two.pool || S.ranks !== two.ranks) say(`pool ${S.pool.length} against ${two.pool}`)
  const who = only ? S.all.filter((r) => r.id === only) : S.all
  for (const r of who) {
    const w = two.worth?.[r.id]
    if (!!w !== (r.worth != null)) { say(`${r.id}: a worth on one side only`); continue }
    if (w && !near(r.wins, two.wins[r.id], 1e-7)) say(`${r.id} worth by wins ${r.wins} against ${two.wins[r.id]}`)
    if (w && ![r.worth, r.worthVorp, r.lo, r.hi].every((x, i) => near(x, w[i], 1e-7))) say(`${r.id} worth ${[r.worth, r.worthVorp, r.lo, r.hi]} against ${w}`)
    const own = two.alone?.[r.id]
    if (!!own !== !!r.alone || (own && !(near(r.alone.worth, own[0], 1e-7) && near(r.alone.worthVorp, own[1], 1e-7)))) say(`${r.id} this season alone ${r.alone?.worth} against ${own}`)
    const all = two.full?.[r.id]
    if (!!all !== (r.full != null) || (all && !(near(r.full, all[0], 1e-7) && r.fullLow === all[1]))) say(`${r.id} worth over a full season ${r.full} against ${all}`)
    const up = two.title?.[r.id]
    if (!!up !== !!r.title || (up && !(near(r.title.odds, up[0], 1e-7) && near(r.title.minutes, up[1], 1e-6) && r.title.rank === up[2] && near(r.title.lo, up[3], 1e-7) && near(r.title.hi, up[4], 1e-7)))) say(`${r.id} championship value ${r.title && [r.title.odds, r.title.minutes, r.title.rank]} against ${up}`)
    const lv = two.level?.[r.id], lk = two.likely?.[r.id]
    if (!!lv !== !!r.level || (lv && !([r.level.game, r.level.lo, r.level.hi].every((x, i) => near(x, lv[i], 1e-6)) && near(r.level.minutes, lv[3], 1e-6) && (r.level.rank ?? null) === lv[4]))) say(`${r.id} how good, per game ${r.level && [r.level.game, r.level.lo, r.level.hi, r.level.minutes, r.level.rank]} against ${lv}`)
    if (lk && ![0, 1].every((i) => near(r.likely?.[i], lk[i], 1e-7))) say(`${r.id} the likely range of worth ${r.likely} against ${lk}`)
    if ((r.rank ?? null) !== (two.rank?.[r.id] ?? null)) say(`${r.id} rank ${r.rank} against ${two.rank?.[r.id]}`)
    if (S.ranks && SP.peers(S, r.id).map((x) => x.id).sort().join() !== [...two.peers[r.id]].sort().join()) say(`${r.id}: other players paid like him`)
  }
  let n = 0
  for (const k of COUNTED) {
    for (const r of who) {
      const a = SP.statPer(S, k, r.id), b = two.per[k]?.[r.id]
      if (!a !== !b) { say(`${k} ${r.id}: ${a ? a.total : 'nothing'} against ${b ? b[0] : 'nothing'}`); continue }
      if (!a) continue
      n++
      if (!near(a.total, b[0], 1e-6 * Math.max(1, Math.abs(b[0]))) || !near(a.per, b[1], 1e-6 * Math.max(1, Math.abs(b[1])))) say(`${k} ${r.id}: ${a.total} (${a.per} per $1M) against ${b[0]} (${b[1]})`)
      if (a.peer !== b[2] || a.league !== b[3]) say(`${k} ${r.id}: percentiles ${a.peer}/${a.league} against ${b[2]}/${b[3]}`)
    }
  }
  // "His regular stats": the middle of the men paid like him, and both percentiles, for every stat on the card
  for (const m of CFG.metrics) {
    for (const r of who) {
      const a = SP.statFor(S, m, r.id), b = two.beside[m.key]?.[r.id]
      if (!a !== !b) { say(`beside ${m.key} ${r.id}: on one side only`); continue }
      if (!a) continue
      n++
      if (!near(a.usual, b[0], 1e-9) || a.peer !== b[1] || a.n !== b[2] || (S.ranks && SP.statFor(S, m, r.id, true).peer !== b[3])) say(`beside ${m.key} ${r.id}: ${a.usual} ${a.peer} ${a.n} against ${b}`)
    }
  }
  return { bad, n }
}
/* Where the league priced by wins misses the league's pay, by more than a thousandth of a percent of it, and where its worth is out of range: some of what teams pay is for games
   nobody played and minutes that win nothing, so it is under the pay, and never by half. */
function unbalanced(S) {
  const pay = S.all.reduce((t, r) => t + r.pay, 0), sum = (k) => S.all.reduce((t, r) => t + (r[k] || 0), 0) / pay
  return [Math.abs(sum('wins') - 1) > 1e-5 && `by wins ${sum('wins')}`, ...['worth', 'worthVorp'].map((k) => !(sum(k) > 0.5 && sum(k) < 1) && `${k} ${sum(k)}`), !(sum('full') > sum('worth') && sum('full') < 1.15) && `full ${sum('full')}`].filter(Boolean)
}

test('every stat on the card says what it counts, or why it cannot be divided', () => {
  const keys = CFG.metrics.map((m) => m.key)
  assert.deepEqual(keys.filter((k) => !SP.STATS[k]), [], 'on the card, not in STATS')
  assert.deepEqual(Object.keys(SP.STATS).filter((k) => !keys.includes(k)), [], 'in STATS, not on the card')
  for (const k of keys) {
    const s = SP.spec(k)
    if (s.kind === 'rate') assert.ok(SP.WHY[s.what], `${k}: no reason`)
    else if (s.kind === 'same') assert.ok(SP.counts(s.what), `${k}: points at ${s.what}, which counts nothing`)
    else assert.ok(s.what && (s.one || s.bad || /leverage|isolations|win chance/.test(s.what)), `${k}: no words`)
  }
  for (const [k, z] of Object.entries(SP.NONE_IF)) assert.ok(SP.STATS[k] && SP.STATS[z], k)
  const names = COUNTED.map((k) => SP.spec(k).what)
  assert.deepEqual(names.filter((x, i) => names.indexOf(x) !== i), [], 'two stats under one name')
})

for (const s of [NOW, ...OLDER]) {
  test(`${s === NOW ? 'gate: ' : ''}${s}: a second calculation gets the same numbers`, async () => {
    const two = await twice(s), S = season(s), { bad, n } = differences(S, two)
    assert.deepEqual(bad.slice(0, 8), [], `${bad.length} differences`)
    assert.ok(n > (s < '1996-97' ? 8000 : s < '2001-02' ? 15000 : 25000), `only ${n} numbers compared`)
    if (two.worth) assert.ok(two.total[1] < two.total[0], 'the league is worth less than its pay')
  })
}

function balances(seasons) {
  for (const s of seasons) {
    const S = season(s)
    assert.ok(S.ranks, s)
    if (S.early) { assert.ok(s === NOW && S.all.every((r) => r.worth === undefined), `${s}: a worth before every team has played ${SP.MIN_GAMES} games`); continue }
    if (!MODEL.seasons[s]) { assert.ok(s === NOW && S.all.every((r) => r.worth === undefined), `${s}: a worth with no price`); continue }
    assert.deepEqual(unbalanced(S), [], s)
    // by wins nobody is worth a whole cap. Half by titles the best few seasons are (LeBron James, 2009-10)
    const most = 1.3
    for (const r of S.all) {
      const at = `${s} ${r.id}`
      assert.ok(r.lo <= r.worth && r.worth <= r.hi, at)
      assert.ok(r.worth === 0 ? !(r.min > 0) : r.worth >= MODEL.floor - 1e-12 && r.worth < most && r.wins < 1, `${at}: ${r.worth}, ${r.wins} by wins`)
      assert.ok(r.worthVorp >= 0 && r.worthVorp < most, `${at}: VORP ${r.worthVorp}`)
      assert.ok(r.paid > 0 && r.paid <= r.dollars, at); assert.ok(r.full == null || r.full >= (r.worth * 82) / Math.max(82, r.games82) - 1e-12, `${at}: worth more with games missed`)
    }
    if (s !== NOW && !OLDER.includes(s)) delete DONE[s]
  }
}
test("gate: the league's worth adds up to the league's pay, and nothing is out of range", () => balances([NOW]))
test('the same in every priced season', () => balances(Object.keys(MODEL.seasons)))

function addsUp(seasons) {
  for (const s of seasons) {
    const S = season(s), t = (p, k) => SP.total(p, k, S)
    let n = 0
    for (const p of S.players) {
      const g = p.m.avail?.season.n, at = `${s} ${p.name}`, off = p.m.pts?.season.n / 75
      if (!g || t(p, 'pts') == null) continue
      n++
      const pts = 2 * t(p, 'tp2') + 3 * t(p, 'tp3') + t(p, 'ft')
      assert.ok(Math.abs(pts - t(p, 'pts')) <= 2.5 + 0.003 * pts + 0.06 * off, `${at}: ${pts} by shot, ${t(p, 'pts')} in all`)
      if (t(p, 'stl') != null && t(p, 'blk') != null) assert.ok(Math.abs(t(p, 'stl') + t(p, 'blk') - t(p, 'stk75')) <= 1.5 + 0.16 * off, `${at}: steals and blocks`)
      for (const [k, l] of [['pts', 'ppg'], ['ast75', 'apg'], ['reb75', 'rpg'], ['tov75', 'tpg']]) {
        if (p.line?.[l] != null && t(p, k) != null) assert.ok(Math.abs(t(p, k) - p.line[l] * g) <= 0.6 + 0.051 * g + 0.051 * off, `${at}: ${k} ${t(p, k)}, his line says ${p.line[l] * g}`)
      }
      const open = ['wo3p', 'op3p', 'tg3p'].map((k) => t(p, k))
      // the NBA's closest-defender table can hold a few attempts the box score doesn't (Darius Garland 2024-25: 10 of 539),
      // so it may have that many more makes, and no more
      const tries = ['wo3p', 'op3p', 'tg3p'].reduce((x, k) => x + (p.m[k]?.season?.n || 0), 0) - (p.m.tp3?.season?.n || 0)
      if (open.every((x) => x != null)) assert.ok(open.reduce((a, b) => a + b) <= t(p, 'tp3') * 1.005 + 1.5 + Math.max(0, tries), `${at}: ${open} open threes, ${t(p, 'tp3')} in all`)
      if (t(p, 'c3pct') != null && t(p, 'ab3pct') != null) assert.ok(Math.abs(t(p, 'c3pct') + t(p, 'ab3pct') - t(p, 'tp3')) <= 2.5 + 0.03 * t(p, 'tp3'), `${at}: corner ${t(p, 'c3pct')} and above the break ${t(p, 'ab3pct')}, ${t(p, 'tp3')} in all`)
    }
    assert.ok(n > (s === NOW ? (S.early ? 0 : 200) : 300), `${s}: ${n}`)
  }
}
test('gate: the counts add up: points, threes, steals and blocks, open threes, and the per-game line on the card', () => addsUp([NOW]))
test('the same in older seasons', () => addsUp(OLDER.slice(0, 5)))

/* Worked by hand. Counts: ESPN's 2025-26 season totals (sports.core.api.espn.com, athlete statistics, read Dec 22
   2026). Salaries: public/contracts. Jokic: 1,799 points / $55.224526M = 32.58 per $1M, $30,697 a point. The card's rates
   are rounded, so a count can sit a few off ESPN's. */
const HAND = [
  ['203999', 'Nikola Jokić', 55224526, { pts: 1799, reb75: 836, ast75: 697, tov75: 243, tp3: 112, ft: 399, stk75: 145, mpg: 2265, avail: 65 }, 32.58],
  ['1628973', 'Jalen Brunson', 34944001, { pts: 1927, reb75: 247, ast75: 503, tov75: 175, tp3: 195, ft: 354, stk75: 65, mpg: 2590, avail: 74 }, 55.15],
  ['1641705', 'Victor Wembanyama', 13376880, { pts: 1600, reb75: 736, ast75: 199, tov75: 155, tp3: 122, ft: 372, stk75: 263, mpg: 1866, avail: 64 }, 119.61],
  ['201939', 'Stephen Curry', 59606817, { pts: 1142, reb75: 154, ast75: 203, tov75: 121, tp3: 190, ft: 204, stk75: 66, mpg: 1329, avail: 43 }, 19.16],
  ['203497', 'Rudy Gobert', 35000000, { pts: 829, reb75: 872, ast75: 128, tov75: 106, tp3: 0, ft: 159, stk75: 182, mpg: 2380, avail: 76 }, 23.69],
]
test("five players worked by hand from ESPN's totals", () => {
  const S = season('2025-26')
  for (const [id, name, pay, c, perPts] of HAND) {
    const r = S.rows[id]
    assert.equal(r.p.name, name)
    assert.equal(r.dollars, pay, name)
    for (const [k, v] of Object.entries(c)) {
      const x = SP.statPer(S, k, id)
      assert.ok(Math.abs(x.total - v) <= Math.max(3.1, 0.004 * v), `${name} ${k}: ${x.total}, ESPN has ${v}`)
      assert.ok(Math.abs(x.per - x.total / (pay / 1e6)) < 1e-9)
    }
    assert.ok(Math.abs(SP.statPer(S, 'pts', id).per - perPts) < 0.003 * perPts, `${name}: ${SP.statPer(S, 'pts', id).per} points per $1M`)
  }
  assert.equal(SP.statPer(S, 'tp3', '203497').total, 0, 'no threes is none, not "not tracked"')
})

/* Worked by hand. Two guards on 1,000 and 3,000 possessions. Averages by possession: box score (4 x 1000 + 0 x 3000) / 4000 = 1, lineups
   -0.5, starts 25. At .01 a point of starts the first one is 3 + 1.5 + .75 = 5.25 above average, and the second a third of that below it: -1.75. */
test('how good he is, by hand: the parts against his position, then a game of them', () => {
  const P = (id, n) => ({ id, pos: 'Guard', m: { pts: { season: { v: 20, n } } } }), near9 = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} against ${b}`)
  const men = [P(1, 1000), P(2, 3000)], val = new Map([[1, { pos: 'Guard', q: true }], [2, { pos: 'Guard', q: true }]]), w = { starts: 0.01 }
  const court = { 1: [4, 1, 100, 8, 2], 2: [0, -1, 0, 0, -2] }, n = SP.mixed(men, val, court, w), a = n.get(1), b = n.get(2)
  near9(a.rate, 5.25); near9(b.rate, -1.75)
  near9(a.repl, 0)                                     // a quarter of the way from -1.75 to 5.25
  near9(a.value, 52.5); near9(b.value, -52.5)          // 5.25 a hundred on 1,000 possessions, -1.75 on 3,000
  near9(SP.mixed(men, val, court, w, true).get(1).rate, 6 + 3 + 0.75)       // this season alone: 8 against an average of 2, 2 against -1
  near9(SP.mixed(men, val, { 1: [4, null, 100], 2: [0, -1, 0] }, w).get(1).of.more, 0)                 // nothing on file is the average, not zero
  // 5.25 per 100 over 32 of 48 minutes is 3.5 a game, however many games he missed; a spread of 2 per 100 is 1.2816 x 2 x 32 / 48 = 1.7087 each way
  const m = { mix: { off: 2 } }, r = { of: a.of, games82: 82, min: 82 * 32 }, l = SP.level(m, r)
  near9(l.game, 3.5); near9(SP.level(m, { ...r, games82: 41, min: 41 * 32 }).game, 3.5); assert.ok(Math.abs(l.hi - 3.5 - 1.70873541) < 1e-7 && Math.abs(3.5 - l.lo - 1.70873541) < 1e-7)
  assert.equal(SP.level(m, { of: a.of, games82: 0, min: 0 }), null)
})

/* Worked by hand. A contender wins a title 10% of the time, 2% with 4 points a game less, 5% with 2 less, 20% with 2 more, 40% with 4 more, 70% with 6 more.
   A man anybody can have is 4 points a game under an average starter, who plays 34 minutes. Half the price is title chances. The other half is wins, even with them for a
   man 2 points over an average starter: from 2% to 20% over 6 points, so 3 points of title chance for each. A sure title costs one cap.
     A   an average player, 34 minutes, 82 games: 4 points above that man, 2% to 10%, so 8 by titles and 12 by wins: 10% of the cap
     B   6 per 100 better than average in the same minutes: 6 x 34 / 48 = 4.25 a game, 8.25 above. 43.75%, so 41.75 by titles and 24.75 by wins: 33.25%
     C   average, 17 minutes, 41 games: 2 above. 3 by titles, 6 by wins, 4.5%, and he gave half a season of it: 2.25%
     D   average, 34 minutes, 10.25 games: priced as if on 20.5 of them, so 17 minutes, 4.5%, and a quarter season: 1.125%
     E   has not played
   On 82 games C and D are 4.5% each */
const ODDS = { step: 2, curve: [0, 0.02, 0.05, 0.1, 0.2, 0.4, 0.7] }, FIVE = () => [[0, 34, 82, 0.3], [6, 34, 82, 0.1], [0, 17, 41, 0.05], [0, 34, 10.25, 0.04], [0, 0, 0, 0.03]].map(([box, mpg, games82, pay]) => ({ of: { box, more: 0, starts: 0 }, min: mpg * games82, games82, gp: games82, g: 82, pay }))
test('priced by championships, by hand: worth, a full season, and what a salary asks of a starter', () => {
  const near = (a, b, say) => assert.ok(Math.abs(a - b) < 1e-9, `${say}: ${a} against ${b}`), COST = { points: 4, under: 2, titles: 0.5, price: 1 }, rows = FIVE(), Q = SP.priced(rows, 0.005, ODDS, COST)
  near(Q.k, 1, 'a sure title'); [0.1, 0.3325, 0.0225, 0.01125, 0].forEach((x, i) => near(Q.worth[i], x, 'ABCDE'[i]))
  near(Q.moved(0, 6), 0.3325, 'A, six better'); near(Q.moved(0, -40), 0.005, 'A, so bad that he is held at the minimum')
  // minutes count for less under the average and for nothing from 2 per 100 below it: a man at -1 in A's minutes is .7083 a game worse and keeps half of the 4, 1.2917 above:
  // 1.9375 by titles, 3.875 by wins. At -2 he is under the man anybody can have, however much he plays
  near(Q.moved(0, -1), 0.0290625, 'A, one worse'); near(Q.moved(0, -2), 0.005, 'A, two worse'); near(SP.priced([{ ...rows[0], min: 82 * 44 }], 0.005, ODDS, COST).moved(0, -2.1), 0.005, '44 minutes of it')
  near(SP.priced(rows, 0.005, ODDS, { ...COST, price: 2 }).worth[1], 0.665, 'at twice the price, whatever the league is paid')
  SP.fullSeason(rows, 0.005, ODDS, COST); [0.1, 0.3325, 0.045, 0.045].forEach((x, i) => near(rows[i].full, x, 'full ' + 'ABCD'[i])); assert.equal(rows[4].full, null)
  assert.deepEqual(rows.map((r) => r.fullLow), [false, false, false, true, false])
  // paid 30% of the cap: between 2 and 4 points a game over the average each one is 10 by titles and 3 by wins, 6.5% of the cap, from 18% at 2
  near(SP.needs(COST, ODDS, 0.3), 2 + 12 / 6.5, 'what 30% asks'); assert.equal(SP.needs(COST, ODDS, 0.7), null)
  // three average men, 34 minutes and every game. One is 2 points further above the man anybody can have for the offense he carries (6 above: 18 both ways), one is 2 less
  // above him (2: 3 and 6), one neither (8 and 12). In 17 minutes the first is 3 above him: 5.5 and 9
  const men = [[34, 2], [34, -2], [34, 0], [17, 2]].map(([mpg, load]) => ({ of: { box: 0, more: 0, starts: 0 }, load, min: 82 * mpg, games82: 82, gp: 82, g: 82, pay: 0.345 / 4 })), C = SP.priced(men, 0.005, ODDS, COST)
  ;[0.18, 0.045, 0.1, 0.0725].forEach((x, i) => near(C.worth[i], x, `carries ${men[i].load} in ${men[i].min / 82}`))
  // the same six points a game over average: 60 points of title chance from one man, 30 from three men with two each
  const more = (x) => SP.chance(ODDS, x) - SP.chance(ODDS, 0); near(more(6), 0.6, 'one'); near(3 * more(2), 0.3, 'three')
})

test('lineups move a man off his box score only as far as they can show, by hand, and a cold start is softened by his past', () => {
  // two men on 6,000 possessions each, whose lineups ran 2 a hundred past the box scores on offense: with 10,000 of doubt each keeps 6 parts in 16, .75.
  // Defense is read off its own right side, the one with opponents' luck on twos out: a point lower here, 6,000 possessions against 6,000 of doubt, so -.5
  // Then Curry's own box score is cut by 5 a hundred for the season under way: with his past in he falls by less than on this season alone
  const code = `
import sys, json; sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'pipeline', 'basketball', 'contract_value'))})
import numpy as np, mix
m = json.load(open(mix.os.path.join(mix.HERE, 'mix.json')))
y = max(mix.book()); real = mix.baseline; men = list(mix.book()[y])[:2]
mix.baseline = lambda *a: {i: np.array([1.0, 0.5, 0.0]) for i in men}
start = (1, 1, 0, 0); box = np.array([1, 1, .5, .5]); want = box + np.array([2, 2, 0, 0])
print(json.dumps([list(map(float, v)) for v in mix.lifted(y, start, 1, (1.0,), got={y: (men, 6000 * np.eye(4), 6000 * want, 6000 * (want - np.array([0, 0, 1, 1])))}).values()]))
mix.baseline = real; got = {t: mix.five(t) for t in range(y - mix.SEASONS + 1, y + 1)}; i = 201939
go = lambda: (mix.lifted(y, m['start'], got=got)[i][:2].sum(), mix.lifted(y, m['start'], 1, (1.0,), got=got)[i][:2].sum())
a = go(); mix.raw.cache_clear(); q = mix.book()[y]; q[i] = (q[i][0] - 5, *q[i][1:]); b = go()
print(json.dumps([float(a[0] - b[0]), float(a[1] - b[1])]))`
  const p = spawnSync('python3', ['-c', code], { encoding: 'utf8', maxBuffer: 1 << 26 }); assert.equal(p.status, 0, p.stderr)
  const [hand, cold] = p.stdout.trim().split('\n').map((x) => JSON.parse(x))
  for (const v of hand) [1, 0.5, 0.75, -0.5].forEach((x, i) => assert.ok(Math.abs(v[i] - x) < 1e-9, `${v}`))
  assert.ok(cold[0] > 0 && cold[0] < 0.75 * cold[1], `a cold start cost ${cold[0]} a hundred with his past in, ${cold[1]} without`)
})

/* By hand. Minutes = 4 - 10 x share + 1.2 x share x minutes a game + 1 x how good (4 at the most). 30 a game in all 82, +6: 4 - 10 + 36 + 4 = 34.
   6 points per 100 over 34 of 48 minutes is 4.25 a game. On a curve of 10, 20, 40, 70% at 0, 2, 4, 6 points, 4.25 is 43.75%: 33.75 points more. */
test('championship value, by hand', () => {
  const T = { minutes: [4, -10, 1.2, 1], hold: 4, most: 42, step: 2, curve: [0, 0.02, 0.05, 0.1, 0.2, 0.4, 0.7] }, of = (x) => ({ box: x, more: 0, starts: 0 }), mix = { off: 2 }
  const go = (x, games, mpg) => SP.title({ titles: T, mix }, { of: of(x), games82: games, min: games * mpg }), a = go(6, 82, 30), near9 = (x, y) => assert.ok(Math.abs(x - y) < 1e-9, `${x} against ${y}`)
  near9(a.minutes, 34); near9(a.points, 4.25); near9(a.odds, 0.3375); near9(a.base, 0.1)
  near9(go(0, 82, 30).odds, 0)                                        // an average player at his position changes nothing
  near9(go(-6, 82, 30).points, -6 * 26 / 48)                          // a man this far below plays less, and costs
  near9(go(6, 41, 30).minutes, 4 - 5 + 18 + 4)                        // half the season missed
  near9(go(40, 82, 40).minutes, 42); near9(go(40, 82, 40).odds, 0.6)  // held at 42 minutes and at the curve's end
  assert.equal(SP.title({ titles: T, mix }, { of: of(3), games82: 0, min: 0 }), null); assert.equal(SP.title({}, { of: of(3), games82: 82, min: 2000 }), null)
})

test('championship value: the curve is GM Savant\'s, better always helps, and past champions had one of the best', () => {
  const T = MODEL.titles, O = JSON.parse(text('pipeline', 'basketball', 'gm', 'out', 'title_odds.json')).seasons, F = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'titles.json'))
  for (const k of ['minutes', 'curve', 'hold', 'most', 'step', 'teams']) assert.deepEqual(T[k], F[k], k)
  // the average of the eight strongest teams of ten seasons, added up again here
  const ten = Object.keys(O).filter((s) => O[s].champion).sort().slice(-10), grids = ten.flatMap((s) => Object.values(O[s].teams).sort((a, b) => b.rating - a.rating).slice(0, 8).map((t) => t.grid))
  assert.equal(grids.length, T.teams)
  T.curve.forEach((x, i) => assert.ok(Math.abs(x - grids.reduce((t, g) => t + g[i], 0) / grids.length) < 1e-6, `point ${i}`))
  let had = 0
  for (const s of Object.keys(MODEL.seasons).filter((x) => x !== NOW)) {
    const S = season(s), r = S.all.filter((x) => x.title)
    for (const x of r) assert.ok(x.title.odds > -T.curve[8] - 1e-9 && x.title.odds < 0.8 && x.title.minutes >= 0 && x.title.minutes <= T.most && Math.sign(x.title.points) === (x.title.minutes ? Math.sign(x.title.good) : 0), `${s} ${x.id}`)
    if (r.some((x) => x.p.team === O[s].champion && x.title.rank <= 10)) had++
    if (!OLDER.includes(s)) delete DONE[s]
  }
  assert.equal(had, 17)        // the page says 17 of 21; another count means its words are out of date
  assert.equal(Object.keys(MODEL.seasons).length - 1, 21)
})

test("the learned numbers are the ones on file, and each part adds up to the worth on the page", () => {
  const M = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'mix.json'))
  assert.deepEqual(MODEL.mix.weights, { starts: M.weights.starts }); assert.equal(MODEL.mix.off, M.off[0])
  // each half of the seasons, asked by itself, puts men about as far from their ratings
  assert.ok(M.off[1] > 0.8 * M.off[0] && M.off[2] > 0.8 * M.off[0] && M.off[1] < 1.2 * M.off[0] && M.off[2] < 1.2 * M.off[0], `${M.off}`)
  for (const s of [NOW, '2025-26']) {
    const S = season(s)
    let n = 0
    for (const r of S.all) {
      const m = SP.madeOf(S, r)
      if (!m) { assert.ok(!(r.worth > 0) || !r.of, `${s} ${r.id}`); continue }
      // the parts in front of the last step are half titles, half wins with the titles taken out: his points above a free man, each at the one price where the two agree
      const sum = m.average + m.parts.reduce((t, x) => t + x.v, 0) + (m.titles || 0), less = m.parts.find((x) => x.k === 'less').v, per = SP.PARTS.reduce((t, k) => t + r.of[k], 0)
      assert.ok(m.floor ? Math.abs(r.worth - MODEL.floor) < 1e-9 && sum < r.worth + 1e-9 : Math.abs(sum - r.worth) < 1e-9, `${s} ${r.id}: ${sum} against ${r.worth}`)
      assert.ok(per >= 0 ? less === 0 : per <= -2 ? Math.abs(less + m.average) < 1e-12 : Math.abs(less - (m.average * per) / 2) < 1e-12, `${s} ${r.id}: minutes under the average ${less}`)
      assert.ok(m.average > 0 || m.floor || r.min < 300, `${s} ${r.id}: an average player worth ${m.average}`); n++
    }
    assert.ok(n > 300, `${s}: ${n}`)
  }
})

test('without the file of ratings nothing claims a worth, and per $1M still works', () => {
  const s = '2025-26', rows = rowsOf(s), S = SP.season({ season: s, players: rows, sal: json('contracts', 's', s + '.json'), model: MODEL, live: false, value: SV.season(rows, VALUE, posOf), court: null })
  assert.ok(S.all.every((r) => r.worth === undefined && r.rank === undefined) && SP.statPer(S, 'pts', '203999').per > 30)
})

test('the edges', () => {
  const S = season('2025-26')
  // paid and never played: zero of everything, worth nothing, still ranked on what the money bought
  const out = S.all.find((r) => !r.gp && r.pay > MODEL.floor)
  assert.ok(out, 'somebody was paid and did not play')
  assert.equal(out.worth, 0); assert.equal(SP.statPer(S, 'pts', out.id).total, 0)
  // a stat nobody has that season is not tracked: nothing, not zero (deflections begin in 2015-16)
  const T = season('2008-09'), kobe = '977'
  assert.equal(SP.statPer(T, 'defl', kobe), null)
  assert.ok(SP.statPer(T, 'pts', kobe).total > 2000)
  // a loss ranks behind every gain, and by its size, not by its size over the salary
  assert.ok(SP.order(-10, 50) < SP.order(0, 1) && SP.order(-10, 50) === SP.order(-10, 5) && SP.order(-10, 5) < SP.order(-2, 1))
  // ties count half; under ten players there is no percentile
  assert.equal(SP.pctOf(1, [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]), 50)
  assert.equal(SP.pctOf(5, [1, 2, 3]), null)
  // salaries for 49 players rank nobody
  const thin = season('1986-87')
  assert.equal(thin.ranks, false)
  const some = thin.all.find((r) => r.gp)
  assert.equal(SP.statPer(thin, 'pts', some.id).peer, null)
  assert.ok(SP.statPer(thin, 'pts', some.id).per > 0)
  // 40 paid closest, ties included, himself left out
  for (const r of S.pool) { const a = SP.peers(S, r.id); assert.ok(a.length >= SP.PEERS && !a.includes(r)) }
  // before the priced seasons there is no worth at all
  assert.ok(season('1998-99').all.every((r) => r.worth === undefined))
})

test('a stat nobody tracked is nothing, never zero', () => {
  // the NBA's 2024-25 drives table came out broken for points and free throws, and the pipeline withholds them
  const S = season('2024-25'), withheld = Object.keys(json('savant-ext', 's', '2024-25.json').withheld)
  assert.ok(withheld.includes('drvpts') && withheld.includes('drvft'))
  for (const k of withheld.filter((x) => SP.counts(x))) assert.equal(SP.perMillion(S, k).any, false, k)
  assert.ok(SP.statPer(S, 'drv', '2544').total > 500, 'LeBron James drove')
  // before the More stats arrive, or when their file can't be had: nothing that lives there may show as none
  const rows = structuredClone(rowsOf('2022-23')), extra = CFG.metrics.filter((m) => m.ext).map((m) => m.key)
  for (const p of rows) for (const k of extra) delete p.m[k]
  const bare = SP.season({ season: '2022-23', players: rows, sal: json('contracts', 's', '2022-23.json'), model: MODEL, live: false, value: SV.season(rows, VALUE, posOf) })
  for (const k of extra.filter((x) => SP.counts(x))) assert.deepEqual(Object.values(SP.perMillion(bare, k).by).filter((x) => x.total != null).length, 0, k)
  // no play-by-play before 2002-03; deflections only from 2016-17, whatever stray numbers the first year holds
  for (const k of ['stlint', 'blkret']) assert.equal(SP.perMillion(season('1998-99'), k).any, false, k)
  assert.equal(SP.perMillion(season('2015-16'), 'defl').any, false)
  // Kevin Duckworth made 3 threes in 1996-97 and the shot chart has none of them: unknown, not zero from the corner
  const D = season('1996-97'), duck = D.players.find((p) => p.name === 'Kevin Duckworth')
  assert.ok(SP.total(duck, 'tp3', D) > 2.5 && SP.total(duck, 'c3pct', D) === null && SP.total(duck, 'ab3pct', D) === null)
  // no turnovers at all is no live-ball turnovers
  const E = season('2025-26'), none = E.players.find((p) => E.rows[p.id] && p.m.tov75?.season.v === 0 && p.m.tov75.season.n > 0)
  assert.equal(SP.total(none, 'livetov', E), 0)
})

test("the source's own totals: defended shots, drives and the play-by-play shares", () => {
  const S = season('2025-26'), sum = (k) => S.players.reduce((t, p) => t + (SP.total(p, k, S) || 0), 0)
  // Kevin Durant took 974 shots with a man within 4 feet, 92 and 882 on the card's shot split (817 before B403's corrected table): the stat's sample is that count already, not all his shots
  assert.equal(SP.statPer(S, 'selfcr', '201142').total, 974)
  // a drive ends in one way: his passes, shots and turnovers can't outnumber his drives
  const Z = season(NOW)
  for (const p of Z.players) { const d = SP.total(p, 'drv', Z); if (d) assert.ok((SP.total(p, 'drvpass', Z) || 0) + (SP.total(p, 'drvtov', Z) || 0) <= 1.02 * d + 1, `${p.name}: ${d} drives`) }
  // a team drives about 45 to 60 times a night. The table of how drives ended holds a third more in these two seasons, so
  // drives come from the card's rate (Shai Gilgeous-Alexander: 18.8 a game in 2025-26) and their endings are left out
  for (const s of ['2023-24', '2024-25', '2025-26', NOW]) {
    const Q = season(s), d = Q.players.reduce((t, p) => t + (SP.total(p, 'drv', Q) || 0), 0), g = Q.players.reduce((t, p) => t + (p.m.minshare?.season.n || 0), 0) / 240
    assert.ok(d / g > 44 && d / g < 60, `${s}: ${d / g} drives a team a game`)
    assert.equal(SP.perMillion(Q, 'drvpass').any, s === '2023-24' || s === NOW, s)
  }
  { const sga = S.rows['1628983']; assert.ok(Math.abs(SP.statPer(S, 'drv', sga.id).total / sga.gp - 18.8) < 0.1) }
  // every steal is somebody's live-ball turnover
  assert.ok(Math.abs(sum('livetov') / sum('stl') - 1) < 0.02, `${sum('livetov')} live-ball turnovers, ${sum('stl')} steals`)
  assert.ok(Math.abs(sum('blka') / sum('blk') - 1) < 0.02)
  assert.ok(sum('stlint') < sum('stl') && sum('blkret') < sum('blk'))
})

test('2019-20: each team is counted on its own games', () => {
  const S = season('2019-20'), r = S.rows['1626157']      // Karl-Anthony Towns: 35 of Minnesota's 64
  assert.equal(r.p.name, 'Karl-Anthony Towns'); assert.equal(r.gp, 35); assert.equal(r.g, 64)
  assert.equal(r.paid, r.dollars, 'a finished season is paid in full')
})

test('opening night: no worth until every team has played ten games, and the per-$1M numbers still work', () => {
  for (const [teams, games] of [[4, 1], [30, 1], [30, 9], [30, 10]]) {
    const rows = structuredClone(rowsOf(NOW)), names = [...new Set(rows.map((p) => p.team))].slice(0, teams)
    const kept = rows.filter((p) => names.includes(p.team) && p.m.avail?.season.n)
    for (const p of kept) p.m.avail.season = { v: 100, n: games }
    const S = SP.season({ season: NOW, players: kept, sal: json('contracts', 's', NOW + '.json'), model: MODEL, live: true, value: SV.season(kept, VALUE, posOf), court: courtOf(NOW) })
    assert.equal(S.early, games < 10, `${teams} teams, ${games} games`)
    assert.equal(S.all.some((r) => r.worth != null), games >= 10 && !!MODEL.seasons[NOW])
    assert.ok(SP.statPer(S, 'pts', String(kept.find((p) => S.rows[p.id]).id)).per >= 0)
  }
})

test('a new season nobody has priced yet: per $1M works, and nothing claims a worth', () => {
  const kept = MODEL.seasons[NOW], was = DONE[NOW]
  try {
    delete MODEL.seasons[NOW]; delete DONE[NOW]
    const S = season(NOW)
    assert.ok(!S.early && S.all.every((r) => r.worth === undefined && r.rank === undefined) && SP.statPer(S, 'pts', '203999').per > 1)
    balances([NOW])
  } finally { if (kept) MODEL.seasons[NOW] = kept; DONE[NOW] = was; if (!was) delete DONE[NOW] }
  const ron = MODEL.kinds['2025-26'].r
  assert.ok(ron.includes(1641842), 'Ron Holland, whose salary rows carry only a Basketball Reference id, is on a rookie deal')
})

test('how a worth is read: the methods apart, a gap inside the usual miss, a real gap', () => {
  const at = (pay, worth, worthVorp) => SP.reading({ pay, worth, worthVorp }, MODEL)
  assert.equal(at(0.34, 0.07, 0.25), 'apart')      // Jaylen Brown, 2025-26
  assert.equal(at(0.10, 0.12, 0.13), 'even')
  assert.equal(at(0.0402, 0.0077, 0.0425), 'apart', 'one method under his pay by a real gap, the other over it (Jarace Walker, 2025-26)')
  assert.equal(at(0.087, 0.40, 0.41), 'gap')
  const v = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'validation.json'))
  assert.equal(v.deals, 1568)
  assert.deepEqual(MODEL.misses, v.misses.map((x) => x.slice(0, 2)))
  assert.deepEqual(MODEL.tested, { deals: v.deals, within: v.within_2_5.worth, old: v.within_2_5.old, big: v.over_10.median_miss })
  assert.ok(MODEL.misses.every((x, i, a) => !i || (x[0] > a[i - 1][0] && x[1] > a[i - 1][1])), 'the miss grows with worth')
})

test("gate: the season under way: paid so far is the team's games over 82", () => {
  // worth leans on the last three seasons, so they have to be there
  if (season(NOW).all.some((r) => r.worth != null) && season(NOW).live) for (const h of pastOf(NOW).seasons) assert.ok(h.players.length > 300, `${h.season} is missing: worth would lean on older seasons only`)
  const S = season(NOW), teams = Object.values(json('savant-teams-current.json').data)[0].teams, tg = SP.teamGames(S.players)
  // the last night of the season: every game played is a finished season, whichever file it sits in
  const done = structuredClone(S.players); for (const p of done) if (p.m.avail?.season) p.m.avail.season = { v: 100, n: 82 }
  assert.equal(SP.season({ season: NOW, players: done, sal: json('contracts', 's', NOW + '.json'), model: MODEL, live: true, value: null }).live, false)
  for (const t of teams) if (t.gp) assert.ok(Math.abs((tg[t.abbr] || 0) - t.gp) <= 1, `${t.abbr}: ${tg[t.abbr]} games by availability, ${t.gp} in the standings`)
  for (const r of S.all) assert.ok(Math.abs(r.paid - r.dollars * Math.min(1, r.g / 82)) < 1e-6 && r.g <= 82)
})

/* Worked by hand. Two guards; A shot .500 on 200 attempts this season against .600 on 1,000 last season, and the averages
   are .550 now and .560 then. At a weight of 0.3 last season is 300 attempts at .600 - .560 + .550 = .590, so together
   (200 x .500 + 300 x .590) / 500 = .554. His evidence: 1,000 possessions now and 0.3 x 5,000 then, so 40% and 60%. */
test('past seasons, worked by hand', () => {
  const man = (id, poss, ts, tries, min, share) => ({ id, name: id, pos: 'Guard', qualified: true, m: { pts: { season: { v: 20, n: poss } }, ts: { season: { v: ts, n: tries } }, minshare: { season: { v: share, n: min } }, onoffadj: { season: { v: 1, n: min } } } })
  const now = [man('A', 1000, 0.5, 200, 500, 50), man('B', 1000, 0.6, 200, 500, 50)], last = [man('A', 5000, 0.6, 1000, 2000, 50), man('C', 5000, 0.52, 1000, 2000, 50)]
  const { players: [a, b], mix } = SP.withPast(now, [{ season: 'x', players: last }], [0.3], (p) => p.pos)
  assert.ok(Math.abs(a.m.ts.season.v - 0.554) < 1e-9 && a.m.ts.season.n === 500, JSON.stringify(a.m.ts))
  assert.deepEqual(mix.A.map((x) => +x.toFixed(6)), [0.4, 0.6])
  assert.ok(a.m.minshare.season.n === 500 + 0.3 * 2000 && Math.abs(a.m.minshare.season.v - 50) < 1e-9)
  assert.deepEqual([b.m.ts.season, mix.B], [{ v: 0.6, n: 200 }, [1, 0]], 'no past: this season as it is')
})

/* By hand, with round numbers: he plays 0.25 + 0.5 x his share so far of the games left. He has played 18 of 20 at 30
   minutes, and 41 of 82 at 36 last season. Of the 62 left he plays 0.25 + 0.45 = 70%, 43.4, so 61.4 in all. His minutes in them:
   18 games of this season against a hold of 6, so 36 + 18/24 x (30 - 36) = 31.5, and 18 x 30 + 43.4 x 31.5 = 1,907.1 */
test('the games left, by hand: what he has played stays as it was, and games lost last season change nothing', () => {
  const m = (min, n) => ({ age: 28, m: { minshare: { season: { v: 50, n: min } }, avail: { season: { v: 50, n } } } }), past = { rest: [0.25, 0.5, 0, 0, -0.01], hold: 6 }, near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} against ${b}`)
  const t = SP.seasonTime(m(540, 18), 18, 20, 540, 82, m(1476, 41), 1, past); near(t.games, 61.4); near(t.min, 1907.1)
  near(SP.seasonTime(m(540, 18), 18, 20, 540, 82, m(2952, 82), 1, past).min, 1907.1)      // 82 of 82 last season, at the same minutes a game
  const r = SP.seasonTime(m(540, 18), 18, 20, 540, 82, null, 1, past); near(r.games, 61.4); near(r.min, 30 * r.games)       // no last season: this one's minutes
  near(SP.seasonTime({ ...m(540, 18), age: 40 }, 18, 20, 540, 82, null, 1, past).games, 18 + 62 * 0.6)
  near(SP.seasonTime(m(2400, 80), 80, 82, 2400, 82, m(1476, 41), 1, past).games, 80)      // the last game played: what they were
})

test('the season under way: his minutes and games count his past, and it still adds up', () => {
  // 2025-26 cut to a season under way: the same rates on a third of the games
  const s = '2025-26', sal = json('contracts', 's', s + '.json')
  const early = () => {
    const rows = structuredClone(rowsOf(s))
    for (const p of rows) {
      const g = p.m.avail?.season
      if (!g?.n) continue
      for (const c of Object.values(p.m)) if (c?.season?.n) c.season.n /= 3
      g.n = Math.max(1, Math.round(0.28 * g.v)); g.v = 100 * g.n / 28
      if (p.m.vorp?.season?.v != null) p.m.vorp.season.v /= 3
    }
    return SP.season({ season: s, players: rows, sal, model: MODEL, live: true, value: SV.season(rows, VALUE, posOf), court: courtOf(s), past: pastOf(s) })
  }
  const S = early()
  assert.equal(S.live, true)
  assert.deepEqual(unbalanced(S), [])
  for (const r of S.all) {
    if (!r.mix) continue
    assert.ok(Math.abs(r.mix.reduce((x, y) => x + y) - 1) < 1e-9 && r.min <= 48 * 82, r.id)
    // healthy in both: a third of the way in, this season is already a big part of him
    if (r.gp >= 27) assert.ok(r.mix[0] > 0.3, `${r.id}: ${r.mix}`)
  }
  // no games yet: nothing, whatever he used to be. A rookie: this season as it is. The last game played: this season alone
  assert.ok(S.all.filter((r) => !r.gp).every((r) => r.worth === 0 && !r.mix))
  assert.ok(S.all.some((r) => r.mix && r.mix[0] === 1))
  assert.ok(season(s).all.every((r) => r.alone && !r.mix), 'a finished season keeps its own minutes')
  const w = MODEL.past
  assert.ok(w.rate.every((x, i) => x < (i ? w.rate[i - 1] : 0.5)), 'this season counts the most, and the older the less')
})

test('how much the past counts is what past.py measured, and it held up on the seasons it was not picked on', () => {
  const q = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'past.json'))
  assert.deepEqual([MODEL.past.rate, MODEL.past.rest, MODEL.past.hold, MODEL.past.misses], [q.rate, q.rest, q.hold, q.misses.map((x) => x.slice(0, 2))])
  assert.ok(q.picked_on[1] < q.checked_on[0])
  for (const k of ['rate']) for (const [g, x] of Object.entries(q.check[k].games)) assert.ok(x.with_past < x.alone && x.with_past < 1.01 * x.best, `${k} after ${g} games: ${JSON.stringify(x)}`)
  // the games left: closer than this season's own pace and than the blend it replaced, however many are played, and in every season checked
  const R = q.check.rest
  for (const [g, x] of Object.entries(R.games)) assert.ok(x.line < x.blend && x.line < x.alone, `the rest after ${g} games: ${JSON.stringify(x)}`)
  assert.ok(R.better_in[0] === R.better_in[1] && R.better_in[1] >= 10 && R.groups.everyone.line[0] < R.groups.everyone.blend[0] && R.groups.healthy_both.line[0] < 0.95 * R.groups.healthy_both.blend[0], JSON.stringify(R))
  assert.ok(q.deals.with_past.deals > 1400 && q.deals.with_past.r > q.deals.alone.r && q.deals.with_past.miss < q.deals.alone.miss, JSON.stringify(q.deals))      // the average miss, as point.py and forecast_fit.py score deals; the middle one is a tie since titles set the price (Dec 24 2026)
  assert.ok(MODEL.past.misses.every((x, i, a) => !i || (x[0] > a[i - 1][0] && x[1] > a[i - 1][1])), 'the miss grows with worth')
})

test('a broken input is caught', async () => {
  const two = await twice('2025-26'), id = '203999'
  const caught = (change) => differences(make('2025-26', change), two, id).bad.length
  const at = (rows) => rows.find((p) => String(p.id) === id).m
  assert.ok(caught((rows, sal) => { sal.players[id][0] *= 1.02 }) > 0, 'a salary off by 2%')
  assert.ok(caught((rows) => { at(rows).pts.season.v += 0.1 }) > 0, 'a rate off by a tenth')
  assert.ok(caught((rows) => { delete at(rows).tp3.season }) > 0, 'a stat gone')
  assert.ok(caught((rows) => { at(rows).minshare.season.n = 0 }) > 0, 'minutes lost')
  const S = season('2025-26'), w = S.rows[id].wins
  S.rows[id].wins *= 1.05
  assert.equal(unbalanced(S).length, 1, 'worth by wins above the league pay')
  S.rows[id].wins = w
  assert.equal(unbalanced(S).length, 0)
})

// ------------------------------------------------------------------ a new deal
const FORE = json('contract-value', 'forecast.json'), LEARNED = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'forecast_model.json'))
const TESTS = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'forecast_tests.json')), PICKS = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'draft.json')).picks
const CONTENDER = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'contender.json'))
const NOWY = +NOW.slice(0, 4), MISSED = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'injuries.json')), PLAYOFFS = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'playoffs.json'))
let PAST
// his 3-year RAPM as each season's file has it: [offense, defense, possessions]
const RAPM = {}
const rapmOf = (id, y) => {
  if (!(y in RAPM)) { const f = path.join(PUB, 'savant-ext', 's', `${y}-${String((y + 1) % 100).padStart(2, '0')}.json`), x = y >= 2005 && existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')) : null; RAPM[y] = x && { o: x.keys.indexOf('orapm3'), d: x.keys.indexOf('drapm3'), p: x.players } }
  const x = RAPM[y], r = x && x.o >= 0 && x.d >= 0 && x.p[id]?.season
  return r && r[x.o] && r[x.d] ? [r[x.o][0], r[x.d][0], r[x.o][1]] : null
}
const deepOf = (s) => { const f = path.join(PUB, 'savant-ext', 's', `${s}.json`); return existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')) : null }
const cards = () => (PAST ||= history({ players: (s) => (NOWFILE.data[s] || OLD.data[s]).players, values: (rows) => SV.season(rows, VALUE, posOf), posOf, last: NOWY, live: NOWY, missed: MISSED, rapm: rapmOf, playoffs: PLAYOFFS.seasons, deeper: deepOf, every: LEARNED.every }))
const teamGames = () => { const a = [...cards().by.values()].map((m) => m.get(NOWY)?.games).filter(Boolean).sort((x, y) => x - y), h = a.length >> 1; return a.length % 2 ? a[h] : (a[h - 1] + a[h]) / 2 }
const AVERAGE = Object.fromEntries(Object.keys(LEARNED.every).map((k) => [`all_${k}`, 0]))      // a made-up man, average in every stat on file
const now = (id, change = {}) => { const b = stands(cards(), id, NOWY, Math.min(teamGames() / 82, 1), PICKS[id]); return b && { ...b, ...change } }
const never = (id) => stands(cards(), id, NOWY, Math.min(teamGames() / 82, 1), PICKS[id], true)
const LIKE = secondOpinion(JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'pipeline', 'basketball', 'contract_value', 'trees.json.gz'))).toString('utf8')))
const priced = (b) => worths(b, LEARNED, MODEL.floor, LIKE, MODEL.titles), shares = (b) => priced(b).map((x) => x.worth)
// after a merge the two files can be from different nights; the nightly gate (SAVANT_GATE) never lets that by
const TOGETHER = FORE.made_from === NOWFILE.generated
const ready = (t) => { if (process.env.SAVANT_GATE) assert.ok(TOGETHER, 'forecast.json was not made from tonight\'s stats'); if (FORE.wait) { assert.ok(teamGames() < SP.MIN_GAMES); return false } if (!TOGETHER) t.diagnostic(`forecast.json is from ${FORE.made_from}, the stats from ${NOWFILE.generated}: compared loosely`); return true }

test('new deal gate: every forecast, worked out again', (t) => {
  if (!ready(t)) return
  assert.equal(FORE.season, NOW)
  const tol = TOGETHER ? [0.00011, 0.0101, 0.101] : [0.08, 3, 12], bad = []
  for (const [id, p] of Object.entries(FORE.players)) {
    const b = now(+id) || now(id)
    if (!b) { bad.push(`${id}: no cards`); continue }
    const q = played(b, LEARNED), w = shares(b)
    w.forEach((x, i) => { if (Math.abs(x - p.w[i]) > tol[0] || Math.abs(q[i].level - p.l[i]) > tol[1] || Math.abs(48 * q[i].minutes - p.m[i]) > tol[2]) bad.push(`${id} season ${i + 1}: ${x} ${q[i].level} ${48 * q[i].minutes} against ${p.w[i]} ${p.l[i]} ${p.m[i]}`) })
    if (!TOGETHER) continue
    // with injuries off
    const u = never(+id) || never(id), off = played(unhurt(b), LEARNED, u), worthOff = worths(unhurt(b), LEARNED, MODEL.floor, LIKE, MODEL.titles, u)
    worthOff.forEach((x, i) => { if (Math.abs(x.worth - p.well.w[i]) > tol[0] || Math.abs(48 * off[i].minutes - p.well.m[i]) > tol[2]) bad.push(`${id} injuries off, season ${i + 1}: ${x.worth} ${48 * off[i].minutes} against ${p.well.w[i]} ${p.well.m[i]}`) })
    if (Math.abs(u.due - p.well.n) > 0.00501) bad.push(`${id} injuries off: ${u.due} minutes a game this season against ${p.well.n}`)
    const f = (c) => shares({ ...b, ...c }), was = { age: f({ age: 27, exp: b.exp - (b.age - 27) }), draft: f({ lp: Math.log(30) - 3.2 }), health: shares(unhurt(b)), floor: shares(boxOnly(b)), playoffs: f({ po: 0 }) }
    const own = (100 * b.s.rt.evidence) / (b.s.rt.evidence + LOOK.rt[3])
    if (Math.abs(own - p.own) > 0.501 || SP.thin(FORE, id) !== p.own < 50) bad.push(`${id}: ${own}% his own play against ${p.own}`)
    if (lostOne(b, q[0].level) !== !!p.lost) bad.push(`${id}: a lost season in one and not the other`)
    for (const k in was) was[k].forEach((x, i) => { if (Math.abs(w[i] - x - p.if[k][i]) > tol[0]) bad.push(`${id} ${k}: ${w[i] - x} against ${p.if[k][i]}`) })
    priced(b).forEach((x, i) => { if (Math.abs(x.titles - p.if.titles[i]) > tol[0]) bad.push(`${id} titles: ${x.titles} against ${p.if.titles[i]}`) })
    FORE.stats.forEach((k, i) => {
      const x = b.s[k], a = p.s[i], next = x.ahead ? x.ahead[0] : x.off
      if (Math.abs(next + x.mean - a[0]) > 0.0006 || Math.abs(x.mean - a[1]) > 0.0006 || (a[2] == null) !== (x.share == null) || (a[2] != null && Math.abs(100 * x.share - a[2]) > 0.501)) bad.push(`${id} ${k}: ${next + x.mean} ${100 * x.share}% against ${a}`)
    })
  }
  assert.deepEqual(bad.slice(0, 8), [], `${bad.length} differ`)
})
test('new deal gate: everyone is there, nothing is out of range, and nobody gains by a birthday past 30', (t) => {
  if (!ready(t)) return
  const ids = Object.keys(FORE.players)
  if (TOGETHER) for (const p of NOWFILE.data[NOW].players) if (cards().by.get(p.id)?.has(NOWY)) assert.ok(FORE.players[p.id], `${p.name} has no forecast`)
  assert.ok(ids.length >= 350 && ids.length < 700, `${ids.length} players`)
  // the most a season has been worth is a little over one cap (LeBron James, 2009-10)
  const most = 1.3
  for (const id of ids) {
    const p = FORE.players[id]
    assert.ok(p.w.length === 5 && p.w.every((x) => x >= MODEL.floor && x <= most + 0.00005), `${id} ${p.w}`)
    assert.ok(p.m.every((x) => x >= 0 && x <= 42) && p.l.every((x) => Math.abs(x) < 16), id)
  }
  // no team's cap could hold a league priced like this if the total drifted: next season's league is worth about what this one is paid
  const league = ids.reduce((s, id) => s + FORE.players[id].w[0], 0)
  assert.ok(league > 26 && league < 42, `next season's league is worth ${league} caps`)
  for (const id of ids) {
    const b = now(+id) || now(id)
    let was = null
    for (let age = 30; age <= 38; age++) {
      const w = shares({ ...b, age, exp: b.exp + age - b.age })
      if (was) w.forEach((x, i) => assert.ok(x - was[i] < 0.0125, `${id}: turning ${age} adds ${x - was[i]} of the cap in season ${i + 1}`))
      was = w
    }
  }
})
// ---- the whole contract: every season left, an extension that has not started and every option counted
const wholeTwice = async () => JSON.parse(await new Promise((done, no) => execFile('python3', [path.join(ROOT, 'tools', 'savant-paid', 'whole.py')], { maxBuffer: 1 << 26 }, (e, out, err) => (e ? no(new Error(err || e)) : done(out)))))
function wholeDiffer(W, two) {
  const bad = [], off = (id, k, a, b, tol) => { if (!(Math.abs(a - b) <= tol)) bad.push(`${id} ${k}: ${a} against ${b}`) }
  let n = 0
  for (const [id, d] of Object.entries(W.by)) {
    const q = two.players[id]
    if (!q || !!d.none !== !!q.none) { bad.push(`${id}: ${d.none ? 'no forecast' : 'priced'} against ${q ? (q.none ? 'no forecast' : 'priced') : 'nothing'}`); continue }
    if (d.none) continue
    n++
    if (d.years.map((y) => y.season).join() !== q.seasons.join()) { bad.push(`${id}: ${d.years.map((y) => y.season)} against ${q.seasons}`); continue }
    // sums run to hundreds of millions; the page's formula and the grid agree to a few hundred dollars
    for (const k of ['net', 'pay', 'worth', 'owed', 'salary', 'year']) off(id, k, d[k], q[k], 1000)
    d.years.forEach((y, i) => { off(id, y.season, y.counts, q.counts[i], 1000); if (q.stays[i] != null) off(id, `${y.season} stays`, y.stays, q.stays[i], 0.004) })
    if (!d.ext !== (q.ext == null)) bad.push(`${id}: an extension in one and not the other`); else if (d.ext) off(id, 'extension', d.ext.net, q.ext, 1000)
    if (d.miss) off(id, 'miss', d.miss, q.miss, 1000)
    if (q.likely) d.years.slice(1).forEach((y, i) => { off(id, `${y.season} low end`, y.lo / W.cap, q.likely[i][0], 1e-6); off(id, `${y.season} high end`, y.hi / W.cap, q.likely[i][1], 1e-6); if (!(y.lo <= y.worth && y.worth <= y.hi)) bad.push(`${id} ${y.season}: outside its own range`) })
    if (d.rank !== q.rank) bad.push(`${id}: ${d.rank} against ${q.rank}`)
    off(id, 'what his pay usually gets', d.gets, q.gets, 1000); off(id, 'against others paid like him', d.edge, q.edge, 5000)
    if (d.like && (d.like.rank !== q.like[0] || d.like.of !== q.like[1])) bad.push(`${id} among pay like his: ${d.like.rank} of ${d.like.of} against ${q.like}`)
  }
  for (const [id, q] of Object.entries(two.players)) if (q.pool && !W.by[id]) bad.push(`${id}: left out`)
  return { bad, n }
}
// the label at the top of the tab, against whole.py's
function callDiffer(S, two, well) {
  const bad = [], seen = {}, W = SP.wholeDeals(S, FORE, well)
  for (const id of Object.keys(W.by)) {
    const c = SP.call(S, FORE, id, well, MODEL), q = two[id], end = c.end ? (c.end > 0 ? 'Top' : 'Bottom') : undefined
    if (c.early ? q.call != null : c.step !== q.call || end !== q.end) bad.push(`${id}: ${c.label || 'too early'} against ${q.call} ${q.end || ''}`)
    if (!c.early) { seen[c.label] = (seen[c.label] || 0) + 1; if (c.label !== SP.CALLED[c.end || c.step]) bad.push(`${id}: ${c.label}`) }
  }
  return { bad, seen }
}
test('new deal gate: every whole contract, worked out again from the contract file', async (t) => {
  if (!ready(t)) return
  const S = season(NOW)
  if (S.early || !S.all.some((r) => r.worth != null)) return
  const W = SP.wholeDeals(S, FORE), two = await wholeTwice(), { bad, n } = wholeDiffer({ ...W, cap: S.cap }, two)
  assert.deepEqual(bad.slice(0, 8), [], `${bad.length} differ`)
  // the same with injuries ignored
  const Z = SP.wholeDeals(S, FORE, true), off = wholeDiffer({ ...Z, cap: S.cap }, { players: two.well })
  assert.deepEqual(off.bad.slice(0, 8), [], `injuries ignored: ${off.bad.length} differ`)
  assert.equal(off.n, n)
  // and the label at the top of the tab: the same from both, five at each end, and each of the seven sizes used
  for (const [w, q] of [[false, two.players], [true, two.well]]) {
    const { bad: b, seen } = callDiffer(S, q, w)
    assert.deepEqual(b.slice(0, 8), [], `${b.length} labels differ`)
    assert.ok(seen['Top 5 value contract'] <= 5 && seen['Bottom 5 value contract'] <= 5, JSON.stringify(seen))
    for (const k of ['3', '2', '1', '0', '-1', '-2', '-3']) assert.ok(seen[SP.CALLED[k]] > 0, `${SP.CALLED[k]}: nobody`)
  }
  assert.deepEqual([W.list[0], W.list.at(-1)].map((id) => SP.call(S, FORE, id, false, MODEL).label), ['Top 5 value contract', 'Bottom 5 value contract'])
  // the price is the same, so nobody is worth less than over a full season at the minutes he plays
  const H = SP.healthy(S, FORE)
  for (const r of S.all) if (r.games82 > 0) assert.ok(H.by[r.id] >= r.full - 1e-12, `${r.id}: ${H.by[r.id]} with injuries ignored, ${r.full} over a full season`)
  for (const r of S.all) if (H.next[r.id]) assert.ok(!r.gp && H.by[r.id] === FORE.players[r.id].well.w[0], r.id)
  assert.ok(n > 350 && n === W.list.length, `${n} contracts`)
  for (const id of W.list) {
    const d = W.by[id], sum = (k) => d.years.reduce((a, y) => a + y[k], 0)
    assert.ok(Math.abs(sum('counts') - d.net) < 1 && Math.abs(sum('pay') - d.pay) < 1 && Math.abs(sum('worth') - d.worth) < 1 && d.owed <= d.salary + 1 && d.years.every((y) => Math.abs(y.pay / S.cap / (y.rest || 1) - y.salary / y.cap) < 1e-9), id)
    if (d.ext) assert.ok(d.ext.from > NOW && Math.abs(d.now.net + d.ext.net - d.net) < 1 && Math.abs(d.now.pay + d.ext.pay - d.pay) < 1, `${id}: the two parts add up`)
    d.years.forEach((y, i) => { if (y.who === 'm') assert.ok(Math.abs(y.counts + d.years.slice(i + 1).reduce((a, z) => a + z.counts, 0)) < 1, id); if (y.who) assert.ok(i > 0 && (y.who === 'm' || (y.stays >= 0 && y.stays <= 1)), id) })
  }
  assert.ok(W.list.every((id, i) => !i || W.by[id].edge <= W.by[W.list[i - 1]].edge), 'best to worst')
  /* Adam, Dec 28 2026: "the entire contract for Tatum being ranked in the 300s is not possible". By dollars alone, whoever is on the minimum can't lose more than
     the minimum, so a star worth his pay ranked behind them. Nobody paid 25% of the cap or more a season who is worth 95% of it may rank in the bottom half,
     and nobody worth less than his pay usually gets may rank ahead of a man worth more than his does. */
  for (const id of W.list) { const d = W.by[id]; if (d.pay / d.span >= 0.25 * S.cap && d.net >= -0.05 * d.pay) assert.ok(d.rank <= n / 2, `${id}: worth ${Math.round(100 * d.worth / d.pay)}% of a star's pay, and ${d.rank} of ${n}`) }
  assert.ok(W.list.every((id, i) => !i || !(W.by[id].net / W.by[id].span > W.by[id].usual && W.by[W.list[i - 1]].net / W.by[W.list[i - 1]].span < W.by[W.list[i - 1]].usual)))
})

// what a salary usually gets, found the slow way: everyone else in order of distance, the first 40 and whoever ties with the last of them
function usualTwice(Y) {
  const bad = [], rows = Y.list.map((id) => ({ id, ...Y.by[id] }))
  for (const r of rows) {
    const far = (x) => Math.abs(Math.log(x.pay) - Math.log(r.pay)), o = rows.filter((x) => x.id !== r.id).sort((a, b) => far(a) - far(b)), near = o.filter((x) => far(x) <= far(o[Math.min(40, o.length) - 1]) + 1e-9)
    const net = near.reduce((a, x) => a + x.worth - x.pay, 0) / near.length
    if (Math.abs(r.gets - r.pay - net) > 1 || Math.abs(r.edge - (r.worth - r.pay - net)) > 1) bad.push(`${r.id}: ${r.edge} against ${r.worth - r.pay - net}`)
  }
  for (const r of rows) { const at = 1 + rows.filter((x) => x.edge > r.edge + 1).length; if (Math.abs(at - r.rank) > 1) bad.push(`${r.id}: ${r.rank} against ${at}`) }
  return bad
}
test('this season against others paid like him, in finished seasons too', () => {
  for (const s of ['2025-26', '2015-16', '2005-06']) { const Y = SP.oneSeason(season(s), null, 0); assert.ok(Y.list.length > 250, s); assert.deepEqual(usualTwice(Y).slice(0, 5), [], s) }
})
test('new deal gate: one season of every contract by itself, rookies by the same rule as everyone', (t) => {
  if (!ready(t)) return
  const S = season(NOW)
  if (S.early || !S.all.some((r) => r.worth != null)) return
  // this season: what he is worth over all 82 games (held to Python's in the test of every season) less his whole salary, for whoever played a quarter of his team's games
  const pay = json('contracts', 's', NOW + '.json'), dollars = (id) => pay.players[id][0], first = SP.oneSeason(S, FORE, 0)
  assert.deepEqual([...first.list].sort((a, b) => a - b), S.pool.filter((r) => r.full != null && !r.fullLow).map((r) => r.id).sort((a, b) => a - b)); assert.equal(first.season, NOW)
  for (const id of first.list) assert.ok(Math.abs(first.by[id].net - (S.rows[id].full * pay.cap - dollars(id))) < 1, id)
  // each season after it, from the forecast and the contract file: his share of that season's cap less his salary's, in today's dollars. Nothing for being young
  let n = 0, young = 0
  for (const k of [1, 2, 3, 4, 5]) {
    const Y = SP.oneSeason(S, FORE, k)
    for (const r of S.pool) {
      const row = FORE.terms[r.id]?.y[k], p = FORE.players[r.id]
      if (!row || !p || r.worth == null) { assert.equal(Y.by[r.id], undefined, `${r.id} ${Y.season}`); continue }
      n++; if (p.age < 22) young++
      assert.ok(Math.abs(Y.by[r.id].net - (p.w[k - 1] - row[0] / FORE.caps[k - 1]) * pay.cap) < 1, `${r.id} ${Y.season}`)
    }
  }
  assert.ok(n > 600 && young > 50, `${n} seasons, ${young} of men under 22`)
  for (const k of [0, 1, 2, 3, 4, 5]) { const Y = SP.oneSeason(S, FORE, k); assert.ok(Y.list.every((id, i) => !i || Y.by[id].edge <= Y.by[Y.list[i - 1]].edge + 1e-6) && Y.list.every((id, i) => Y.by[id].rank <= i + 1), 'best to worst'); assert.deepEqual(usualTwice(Y).slice(0, 5), [], Y.season) }
})

test('injuries ignored, by hand and as tested', (t) => {
  // three men as good as each other, 34 minutes a game: one has played every game, one half of them at 20 minutes since he was hurt, one none
  const of = { box: 3, more: 0, starts: 0 }, T = MODEL.titles, man = (id, games82, min) => ({ id, pay: 0.1, min, games82, of })
  const S = { live: true, season: '2026-27', cap: 1, floor: MODEL.floor, curve: T, titles: { free: MODEL.free.points }, market: MODEL.free, all: [man(1, 82, 82 * 34), man(2, 41, 41 * 20), man(3, 0, 0)] }
  const F = { season: '2026-27', players: { 1: { well: { n: 33.9, w: [0.12] } }, 2: { well: { n: 34, w: [0.12] } }, 3: { well: { n: 34, w: [0.123] } } } }, H = SP.healthy(S, F)
  assert.ok(Math.abs(H.by[1] - H.by[2]) < 1e-12 && H.by[3] === 0.123); assert.deepEqual(H.next, { 3: true })
  assert.ok(Math.abs(H.by[1] - SP.priced([man(1, 82, 82 * 34)], 0, T, MODEL.free).worth[0]) < 1e-12, 'at the same price')
  assert.equal(SP.healthy({ ...S, live: false }, F), null); assert.equal(SP.healthy(S, { ...F, season: '2025-26' }), null, 'never on a finished season')
  // minutes: 10 games of 82 at 20 a game, 72 lost hurt, after two whole seasons at 36. What he had been getting: (10/82 x 20 + .35 x 36 + .1225 x 36) / (10/82 + .4725)
  const card = (gp, mp) => ({ pos: 'Guard', p: { age: 25, exp: 5 }, of: () => null, games: 82, min: gp * mp, gp, stat: { bp: [0, 1], mpg: [mp, gp] } })
  const by = new Map([[1, new Map([[2026, card(10, 20)], [2025, card(82, 36)], [2024, card(82, 36)]])]]), at = { by, tall: {}, mean: () => 0, lost: (id, y) => (y === 2026 ? { heals: 72 / 82 } : {}) }
  const had = ((10 / 82) * 20 + 0.4725 * 36) / (10 / 82 + 0.4725), b = stands(at, 1, 2026, 1, 30, true), usual = stands(at, 1, 2026, 1, 30)
  assert.ok(Math.abs(b.due - ((10 / 82) * 20 + (72 / 82) * had)) < 1e-9, `${b.due}`); assert.equal(usual.due, 20)
  // with nothing lost it changes nothing
  const fit = { ...at, by: new Map([[1, new Map([[2026, card(82, 30)], [2025, card(82, 36)]])]]), lost: () => ({ heals: 0, lasts: 0, nags: 0 }) }
  assert.deepEqual(stands(fit, 1, 2026, 1, 30, true), stands(fit, 1, 2026, 1, 30))
  // and it never takes minutes away from anyone tonight
  if (FORE.players) for (const [id, p] of Object.entries(FORE.players)) p.well.m.forEach((m, i) => assert.ok(m >= p.m[i] - 0.051, `${id} season ${i + 1}: ${m} with injuries ignored, ${p.m[i]} with them`))
  // checked on past players who were hurt and then healthy: closer than the usual forecast, one, two and three seasons on. And why it is not the forecast:
  // counting the ones who were not healthy again, the usual one is about right
  const { back, all } = TESTS.if_healthy
  for (const h of [1, 2, 3]) { const [n, low, less, was, now] = back[h]; assert.ok(n > 300 && Math.abs(less) < Math.abs(low) && now < was, JSON.stringify(back[h])); assert.ok(all[h][0] > n && Math.abs(all[h][1]) < 1.5, JSON.stringify(all)) }
})

/* By hand. Caps 100 now, then 100 a season. He is worth 20, 15, 10 and paid 10, 15, 10; forecasts move by 0.05 of the cap in a season
   of news, and the season has not begun, so a choice made next summer is one season of news away. Worth and pay are level in
   both later seasons, so an option there is worth 0.05 x 100 x 0.39894 (the average of the good half of a bell curve): 1.9947 a side. */
test('a whole contract: options, guarantees and an extension, by hand', () => {
  const S = { live: true, season: '2026-27', cap: 100, rows: { 1: { worth: 0.2, dollars: 10 } } }
  const F = (y, more = {}) => ({ games: 0, caps: [100, 100, 100, 100, 100], news: { 1: [[0.1, 0.05], [0.2, 0.05]], 2: [[0.1, 0.05], [0.2, 0.05]] }, range: { 1: [[0.1, 0.05, 0.2, 9, 0.03], [0.3, 0.1, 0.5, 9, 0.04]], 2: [[0.1, 0.05, 0.2, 9, 0.03], [0.3, 0.1, 0.5, 9, 0.04]] }, players: { 1: { w: [0.15, 0.1, 0.1, 0.1, 0.1], if: {} } }, terms: { 1: { y, ...more } } })
  const near = (a, b, say) => assert.ok(Math.abs(a - b) < 1e-4, `${say}: ${a} against ${b}`), of = (...a) => SP.wholeDeal(S, F(...a), 1), half = 5 * 0.3989423
  const plain = of([[10], [15], [10]])
  near(plain.net, 10, 'plain'); near(plain.pay, 35, 'pay'); near(plain.worth, 45, 'worth'); near(plain.owed, 35, 'owed'); assert.equal(plain.ext, undefined)
  // the cap goes 100, 120, 150 and his salary with it: 15 of 100 is 18 of 120, 10 of 100 is 15 of 150. Nothing about the contract changes
  const up = SP.wholeDeal(S, { ...F([[10], [18], [15]]), caps: [120, 150, 150, 150, 150] }, 1)
  near(up.net, plain.net, 'a rising cap'); near(up.pay, 35, 'in dollars of now'); near(up.salary, 43, 'as the contract says it'); near(up.miss, plain.miss, 'the miss too'); near(up.later.worth, 25, 'the forecast')
  const cut = SP.wholeDeal(S, { ...F([[10], [18, 't', 7.2]]), caps: [120, 150, 150, 150, 150] }, 1); near(cut.net, of([[10], [15, 't', 6]]).net, 'a guarantee under a higher cap'); near(cut.owed, 17.2, 'owed, as the contract says it')
  const team = of([[10], [15, 't']]), his = of([[10], [15, 'p']]), both = of([[10], [15, 'm']])
  near(team.net, 10 + half, 'team option'); near(his.net, 10 - half, 'player option'); near(both.net, 10, 'mutual')
  near(team.years[1].stays, 0.5, 'team stays'); near(his.years[1].stays, 0.5, 'he stays'); near(team.owed, 10, 'nothing owed past this season')
  // 6 of it guaranteed: letting him go costs 6, so keeping him only has to beat that. E[max(X, -6)] with X spread 5 about 0
  const z = 6 / 5, bell = Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI)      // normal table: 0.8849 below 1.2
  near(of([[10], [15, 't', 6]]).net, 10 - 6 + 6 * 0.8849303 + 5 * bell, 'part guaranteed'); near(of([[10], [15, 't', 6]]).owed, 16, 'the guarantee is owed')
  // a bad season behind a team option can be walked away from, so it takes the good season before it down only a little
  const bad = of([[10], [15], [60, 't']]); assert.ok(bad.net > 9.99 && bad.net < 10.01 && bad.years[2].stays < 1e-6, `${bad.net}`)
  const ext = of([[10], [15], [40]], { x: 2, unsure: 7 })
  near(ext.now.net, 10, 'the deal he is on'); near(ext.ext.net, -30, 'the extension'); near(ext.net, -20, 'together'); assert.equal(ext.unsure, 7); assert.deepEqual([ext.ext.from, ext.ext.to], ['2028-29', '2028-29'])
  // from today on: half his team's games are gone and half this season's money is paid. He has played 10 of the 40 he is forecast for, so three quarters of
  // this season's 20 is still to come: 15 for 5. Money and games gone by are the same whoever holds him tomorrow. With injuries ignored it is half and half
  const half_ = { ...S, rows: { 1: { ...S.rows[1], g: 41, games82: 40, gp: 10 } } }, on = SP.wholeDeal(half_, F([[10], [15]]), 1)
  near(on.pay, 20, 'the pay still to come'); near(on.worth, 30, 'the games still to come'); near(on.net, 10, 'from today'); near(on.salary, 25, 'the contract says the same'); near(on.span, 1.5, 'a season and a half'); near(on.year, 20, 'all of this season'); near(on.years[0].rest, 0.5, 'half of it left')
  const out_ = SP.wholeDeal({ ...S, rows: { 1: { ...S.rows[1], g: 41, games82: 10, gp: 10 } } }, F([[10], [15]]), 1); near(out_.net, -5, 'out for the year: paid 5 more for nothing')
  // his team has ruled him out, whatever his games so far say of the rest; with injuries ignored he plays it
  const said = { ...F([[10], [15]]), gone: { 1: '2027-10-01' } }; near(SP.wholeDeal(half_, said, 1).worth, 15, 'ruled out for the season: no more play this season'); near(SP.wholeDeal(half_, said, 1).pay, 20, 'and all of the pay')
  assert.deepEqual(SP.wholeDeal(S, { ...F([[10], [15]]), players: {} }, 1), { none: true, n: 2 })
  assert.equal(SP.wholeDeal({ ...S, live: false }, F([[10], [15]]), 1), null, 'the season under way only')
  assert.equal(SP.wholeDeal(S, { ...F([[10]]), terms: undefined }, 1), null, 'held back')
})

test('the label at the top: its cutoffs, the five at each end, options, one season and past seasons, by hand', () => {
  const say = (g) => SP.CALLED[SP.step(g)]
  assert.deepEqual([0, 0.0199, -0.0199, 0.02, -0.02, 0.0499, 0.05, -0.05, 0.0999, 0.1, -0.1, 0.6].map(say), ['Fair value', 'Fair value', 'Fair value', 'Slightly underpaid', 'Slightly overpaid', 'Slightly underpaid', 'Underpaid', 'Overpaid', 'Underpaid', 'Heavily underpaid', 'Heavily overpaid', 'Heavily underpaid'])
  // a cap of 100: he is worth 20 this season for 10, then 15 for 15 and 10 for 13. That is 45 for 38 over three seasons, 2.33 a season
  const F = (y) => ({ games: 0, caps: [100, 100, 100, 100, 100], news: { 1: [[0.1, 0.05], [0.2, 0.05]], 2: [[0.1, 0.05], [0.2, 0.05]] }, range: { 1: [[0.1, 0.05, 0.2, 9, 0.03], [0.3, 0.1, 0.5, 9, 0.04]], 2: [[0.1, 0.05, 0.2, 9, 0.03], [0.3, 0.1, 0.5, 9, 0.04]] }, players: { 1: { w: [0.15, 0.1, 0.1, 0.1, 0.1], if: {} } }, terms: { 1: { y } } })
  const S = (r = {}) => { const row = { id: 1, worth: 0.2, full: 0.2, pay: 0.1, dollars: 10, ...r }; return { live: true, season: '2026-27', cap: 100, rows: { 1: row }, pool: [row] } }
  const c = SP.call(S(), F([[10], [15], [13]]), 1)
  assert.ok(c.whole && Math.abs(c.worth - 15) < 1e-9 && Math.abs(c.pay - 38 / 3) < 1e-9, JSON.stringify(c)); assert.deepEqual([c.label, c.close, SP.CALLED[c.now], c.to], ['Slightly underpaid', false, 'Heavily underpaid', '2028-29'])
  // the same man paid 40 in the last season: 45 for 65, 6.67 a season the other way
  assert.equal(SP.call(S(), F([[10], [15], [40]]), 1).label, 'Overpaid')
  // worth 6 more than he is paid next season, but he can leave: his team keeps only the bad side of it
  const his = SP.call(S({ worth: 0.1, full: 0.1 }), F([[10], [9, 'p']]), 1); assert.deepEqual([his.turned, his.label], [true, 'Fair value'])
  // one season: 82 games of it, whatever he has missed. Too few games says so and gives no label
  const one = SP.call(S({ worth: 0.05, full: 0.17 }), F([[10]]), 1); assert.deepEqual([one.whole, one.label, one.worth], [false, 'Underpaid', 17])
  assert.deepEqual(SP.call(S({ fullLow: true }), F([[10]]), 1), { early: true }); assert.equal(SP.call(S({ worth: null }), F([[10]]), 1), null)
  // a finished season has its own top and bottom five: 60 men, each worth .5% of the cap less than the one before, from 15% over his pay to 14.5% under
  const rows = Object.fromEntries(Array.from({ length: 60 }, (_, i) => [i + 1, { id: i + 1, worth: 0.3, pay: 0.2, full: 0.35 - i * 0.005 }])), past = { live: false, season: '2015-16', cap: 1e8, rows, pool: Object.values(rows) }
  const at = (i) => SP.call(past, null, i), L = (i) => at(i).label
  assert.deepEqual([L(1), L(5), L(6), L(12), L(31), L(55), L(56), L(60)], ['Top 5 value contract', 'Top 5 value contract', 'Heavily underpaid', 'Underpaid', 'Fair value', 'Heavily overpaid', 'Bottom 5 value contract', 'Bottom 5 value contract'])
  assert.deepEqual([at(1).size, at(60).size, at(6).rank, at(6).of], ['Heavily underpaid', 'Heavily overpaid', 6, 60])
})

test('paid like him: the forty closest by pay a season, ranked on what each counts for a season, by hand', () => {
  // 60 one-season contracts paying 1.00, 1.01 ... 1.59; every one is worth 1.30, so the less it pays the better it is
  const rows = Object.fromEntries(Array.from({ length: 60 }, (_, i) => [i + 1, { id: i + 1, worth: 0.013, dollars: 1 + i / 100 }]))
  const W = SP.wholeDeals({ live: true, season: '2026-27', cap: 100e6 / 1e6, rows, pool: Object.values(rows) }, { games: 0, caps: [], news: {}, range: {}, players: {}, terms: {} })
  // under a dollar apart counts as level, so in single dollars all are; a million times bigger they are not
  assert.deepEqual([W.by[1].like.rank, W.by[60].like.rank, W.by[1].like.of], [1, 1, 41])
  for (const r of Object.values(rows)) r.dollars *= 1e6
  const B = SP.wholeDeals({ live: true, season: '2026-27', cap: 100e6, rows, pool: Object.values(rows) }, { games: 0, caps: [], news: {}, range: {}, players: {}, terms: {} }).by
  assert.deepEqual([B[1].like.rank, B[60].like.rank, B[60].rank], [1, 41, 60]); assert.ok(Math.abs(B[1].like.hi - 1.4e6) < 1 && Math.abs(B[60].like.lo - 1.19e6) < 1)
  assert.ok(!B[30].like.ids.includes(30) && B[30].like.ids.length === 40)
  // what 1.00 usually gets: the next forty pay 1.01 to 1.40 and are worth 1.30 each, so .095 over their pay on average. He is .30 over his: 1.095 is usual, and he gives .205 more
  assert.ok(Math.abs(B[1].gets - 1.095e6) < 1 && Math.abs(B[1].edge - 0.205e6) < 1, `${B[1].gets} ${B[1].edge}`)
})

test('a star worth his pay ranks ahead of the bench, by hand', () => {
  // 50 men paid 2 and worth 1 or nothing, 50 paid 50 and worth 30, and one paid 50 and worth 49. By dollars he is level with the best of the bench; for his pay he is the best deal there is
  const row = (id, worth, pay) => [id, { id, worth: worth / 100, dollars: pay * 1e6 }]
  const rows = Object.fromEntries([...Array.from({ length: 50 }, (_, i) => row(i + 1, i % 2, 2)), ...Array.from({ length: 50 }, (_, i) => row(i + 51, 30, 50)), row(101, 49, 50)])
  const W = SP.wholeDeals({ live: true, season: '2026-27', cap: 100e6, rows, pool: Object.values(rows) }, { games: 0, caps: [], news: {}, range: {}, players: {}, terms: {} })
  assert.deepEqual([W.list[0], W.by[101].rank], [101, 1])
  assert.ok(Math.abs(W.by[101].net + 1e6) < 1 && Math.abs(W.by[101].gets - 30e6) < 1 && Math.abs(W.by[101].edge - 19e6) < 1, JSON.stringify(W.by[101].gets))
  assert.ok(W.by[2].rank < W.by[51].rank && W.by[1].rank > W.by[51].rank, 'worth 1 of his 2 beats the usual there, worth nothing does not')
})

test('what is left on a contract: declined options, extensions, guarantees, by hand', () => {
  const code = `
import sys, json
sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'pipeline', 'basketball', 'contract_value'))})
from terms import seasons_left as f
y = lambda s, p, **k: dict({"season": s, "salary": p}, **k)
A = [y("2025-26", 9), y("2026-27", 10), y("2027-28", 20, option="player"), y("2028-29", 30, option="team")]
print(json.dumps([
  f(A, "2026-27", None, {}, None),
  f(A, "2026-27", "2027-28", {}, None),
  f(A, "2026-27", None, {"2028-29": {"salary": 30, "declined": True}}, None),
  f(A, "2026-27", None, {"2028-29": {"salary": 60, "declined": True}}, None),
  f([y("2026-27", 10), y("2027-28", 20, option="team", option_status="exercised Oct 2026")], "2026-27", None, {}, None),
  f([y("2026-27", 10), y("2027-28", 20, guarantee="partially guaranteed")], "2026-27", None, {}, 14),
  f([y("2026-27", 10), y("2027-28", 20)], "2026-27", None, {"2027-28": {"salary": 20, "guaranteed": 5}}, None),
  f([y("2026-27", 10), y("2028-29", 20)], "2026-27", None, {}, None)]))`
  const r = spawnSync('python3', ['-c', code], { encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr)
  assert.deepEqual(JSON.parse(r.stdout), [
    [[10, '', null], [20, 'p', null], [30, 't', null]],
    [[10, '', null], [20, '', null], [30, 't', null]],      // an extension was signed on top of his option
    [[10, '', null], [20, 'p', null]],                       // declined: that season is not there
    [[10, '', null], [20, 'p', null], [30, 't', null]],      // the report was about another salary, so it does not count
    [[10, '', null], [20, '', null]],                        // already picked up
    [[10, '', null], [20, 't', 4]],                          // 14 guaranteed in all, 10 of it this season
    [[10, '', null], [20, 't', 5]],
    [[10, '', null]],                                        // a gap ends it
  ])
  // every reported term names its source and matches a salary on file, so none has gone stale
  const T = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'terms_reported.json')).terms
  for (const q of T) assert.ok(/^https:\/\//.test(q.source) && q.salary > 0 && (q.option || q.declined || q.guaranteed != null), `${q.player} ${q.season}`)
  if (NOW !== '2026-27') return
  // Poeltl: Toronto's extension starts in 2027-28 at $27.3M and only $5M of 2029-30 is guaranteed
  assert.deepEqual(FORE.terms['1627751'], { y: [[19500000], [27300000], [29484000], [27300000, 't', 5000000]], x: 1, ...(FORE.terms['1627751'].k ? { k: FORE.terms['1627751'].k } : {}) })
})

test('what a past season was worth, with luck taken out on average, by hand', () => {
  // luck moves a season of 3,123 possessions by 1 per 100 (462 x 2.6 squared, over 3,123). Where worth is the square of his level, 3 per 100 was seen as 2 as often as 4: 4 and 16,
  // 10 on average and not 9, so 1 comes off: 8. Where worth goes up in a straight line nothing does, and four times the possessions halve the luck: 8.75
  const py = spawnSync('python3', ['-c', `import sys, json, numpy as np
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast_fit as L
n = np.array([3123.12, 4 * 3123.12, 0])
print(json.dumps([L.luck_out(lambda x: x ** 2, np.array([3.0, 3, 3]), n).tolist(), L.luck_out(lambda x: 5 * x, np.array([3.0, 3, 3]), n).tolist()]))`], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(py.status, 0, py.stderr)
  JSON.parse(py.stdout).flat().forEach((x, i) => assert.ok(Math.abs(x - [8, 8.75, 0, 15, 15, 0][i]) < 1e-9, `${i}: ${x}`))
})
test('whole contracts on past ones: it beat saying he stays as he was, and it does not lean', () => {
  const T = LEARNED.tested.span, a = T.all
  // three rulers: how closely the two go together, the usual size of a miss (squares), and the middle miss. What is said is an average over everything he may turn out
  // to be, so the middle miss is asked of the forecast's own middle, which like `flat` has no allowance for surprises. With one a bench man on his last season is said to
  // be worth a little more than the minimum, and the middle one never is
  for (const k of ['all', 'two_or_more', 'three_or_more']) assert.ok(TESTS.span[k].said[0] > TESTS.span[k].flat[0] && TESTS.span[k].said[1] < TESTS.span[k].flat[1] && TESTS.span[k].middle < TESTS.span[k].flat[2], `${k} ${JSON.stringify(TESTS.span[k])}`)
  assert.ok(a.contracts > 1000 && Math.abs(a.lean) < 0.005, JSON.stringify(a))
  // the label at the top of the tab, on the same contracts: the better the label, the fewer went on to be worth less than their pay, and the two "heavily" ones hold up nine times in ten
  const Q = [3, 2, 1, 0, -1, -2, -3].map((k) => T.labels[k])
  assert.equal(Q.reduce((n, q) => n + q[0], 0), a.contracts); assert.ok(Q.every((q, i) => q[0] >= 40 && (!i || q[1] > Q[i - 1][1])), JSON.stringify(Q)); assert.ok(Q[0][1] < 0.1 && Q[6][1] > 0.9, JSON.stringify(Q))
  // what a contract went on to be worth has the luck of a season taken out on average (luck_out). By hand in the next test. On outcomes held toward what was forecast
  // it is closer than `flat` too, for one season left, two and three
  for (const k of ['all', 'two_or_more', 'three_or_more']) { const h = TESTS.span.held_to_forecast; assert.ok(h[k].said[0] > h[k].flat[0] && h[k].said[1] < h[k].flat[1], JSON.stringify(h[k])) }
  // each summer's ten highest went on to gain more than the ten highest of the simple way, and its ten lowest to cost more. Counted by which side of zero they ended on, it is no worse
  // than two of the 160 behind at either end
  const { said: S10, flat: F10 } = T.each_summer
  assert.ok(S10.best_10 > F10.best_10 && S10.worst_10 < F10.worst_10 && S10.worst_10_below_zero > F10.worst_10_below_zero - 0.013 && S10.best_10_above_zero > F10.best_10_above_zero - 0.013, JSON.stringify(T.each_summer))
  assert.deepEqual(FORE.news, LEARNED.news, 'how far a forecast moves is the one measured')
  if (FORE.caps) { assert.equal(FORE.caps[0], FORE.cap.cap); FORE.caps.forEach((c, i) => { if (i) assert.ok(Math.abs(c / FORE.caps[i - 1] - 1 - FORE.grow) < 1e-4) }); assert.ok(Math.abs(FORE.caps[0] / season(NOW).cap - 1 - FORE.grow) < 1e-4, 'the cap grows as the league projects it to next season') }
})

test('a new deal: seasons after the next one are moved to what such men went on to be worth, and a miss is counted as the price counts it, by hand', () => {
  // over a minimum of 1% of the cap, by a fifth: 11% is .10 over it and .44 of the way to a quarter, so .11 + .2 x .10 x .44; from .26 on it is .25 x .2 = .05 for everyone. All of that at
  // 25 and under, half at 26 and a half, nothing from 28
  const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} ${b}`)
  near(cameTo(0.11, 0.2, 0.01, 22), 0.1188); near(cameTo(0.41, 0.2, 0.01, 25), 0.46); near(cameTo(0.41, 0.2, 0.01, 26.5), 0.435); near(cameTo(0.41, 0.2, 0.01, 28), 0.41); near(cameTo(0.41, 0.2, 0.01, 34), 0.41)
  near(cameTo(0.01, 0.2, 0.01, 22), 0.01); near(cameTo(0.3, 0, 0.01, 22), 0.3)
  assert.ok(LEARNED.turned.length === 5 && LEARNED.turned[0] === 0 && LEARNED.turned.slice(1).every((c) => c > 0 && c < 0.5), `the next season is what the price is set on: ${LEARNED.turned}`)
  // on summers it had not seen it is closer than without it in six of ten or more, over all four seasons it moves, and so are whole contracts
  const moved = TESTS.turned.everyone.slice(1), sum = (k) => moved.reduce((t, r) => t + r[k], 0), without = TESTS.turned.contracts_without
  assert.ok(sum(4) >= 0.6 * sum(5) && moved.every((r) => r[3] <= r[2]), JSON.stringify(moved))
  assert.ok(TESTS.span.all.said[0] > without.said[0] && TESTS.span.all.said[1] < without.said[1], JSON.stringify(without))
  // a starter 34 minutes a game, 6 points over a free man at the average: 2 a game over average is 8 above, and the way back is 2. Two per 100 under (17 minutes: .7083 a game)
  // his minutes count for nothing, and half way there is half the 3 points his minutes are worth, less the .354. Under
  // that a minute has no price, so a man that far down in 34 minutes in place of 17 lands at the points he cost, 1.42, and nothing for the minutes
  const r = spawnSync('python3', ['-c', `import sys, json, numpy as np
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F, title_price as TP
say = lambda x, m, c=0.0: [float(TP.above(x, m, 6, c)), float(TP.points_for(TP.above(x, m, 6, c), m, 6, c))]
print(json.dumps([say(2, 34), say(-17 / 24, 17), say(-17 / 48, 17), say(-3, 34), say(1, 17, 2), float(TP.points_for(TP.above(-34 / 24, 34, 6), 17, 6)), F.turned(np.array([[.3, .11], [.3, .41], [.3, .41]]), [0, .2], .01, np.array([22, 26.5, 28])).tolist()]))`], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr); const v = JSON.parse(r.stdout)
  const want = [[8, 2], [-17 / 24, -17 / 24], [1.5 - 17 / 48, -17 / 48], [-3, -3], [1 + 3 + 1, 1]]
  want.forEach((q, i) => q.forEach((x, j) => near(v[i][j], x))); near(v[5], -34 / 24); near(v[6][0][1], 0.1188); near(v[6][1][1], 0.435); near(v[6][2][1], 0.41); near(v[6][0][0], 0.3)
})
test('a new deal: draft slot fades out, and no missed game takes minutes off, by hand', () => {
  // after one season the slot counts in full, after two two thirds, after four nothing
  const flat = { level: { at: 0, by: { pick: 1 } }, minutes: { at: 0.5, by: {} }, most: 0.8 }, one = (exp, lp = 1.5) => {
    const s = Object.fromEntries(Object.keys(LOOK).map((k) => [k, { off: 0, mean: k === 'mpg' ? 24 : 0, evidence: 0, now: 0 }]))
    return { s, lp, exp, rapm: [0, 0], age: 24, ht: 79, wt: 215, pos: 'Guard', repeat: 0, lately: [0, 1, 2].map(() => ({ role: 0.5, can: 24, known: 1, idle: 0 })) }
  }
  assert.deepEqual([1, 2, 3, 4, 9].map((e) => +ahead(one(e), { ahead: [flat] })[0].level.toFixed(6)), [1.5, 1, 0.5, 0, 0])
  // missed games are not forecast: a repeat injury, or a tear he is not back from, moves nothing in his minutes, and no line is taught on either
  const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-12, `${a} ${b}`), real = { ahead: LEARNED.ahead }, at = (b) => ahead({ ...b, proven: 5000, po: 0, every: AVERAGE }, real).map((x) => [x.minutes, x.level])
  assert.deepEqual(at({ ...one(5), repeat: 1, torn: 1 }), at(one(5)))
  for (const h of LEARNED.ahead) assert.ok(!('repeat' in h.minutes.by) && !('torn' in h.minutes.by))
  // a knee ligament torn on January 20 2026: back January 20 2027, 91 days into a season of 173, so 52.6% of it gone. The card
  // says so, and his price does not count it. Torn in October it costs nothing of the next season
  const H = history({ players: () => [], values: () => new Map(), posOf: () => 'Guard', last: 1995, live: 2026, missed: { seasons: {}, torn: { 2025: { 1: '2026-01-20', 2: '2025-10-21', 3: '2026-06-22' } } } })
  near(H.torn(1, 2025), 91 / 173); near(H.torn(2, 2025), 0); near(H.torn(3, 2025), 1); near(H.torn(4, 2025), 0)
})
test('a new deal: a star who lost a season hurt is as proven as if he had played it, and a season under way counts at its pace, by hand', () => {
  // two seasons at three quarters of every game when he plays: all of last season's 6,000 possessions, and this one lost whole. At a rating of 3 it comes
  // back as .75 x 82 x 48 x 2.08 = 6,140.16; at 2.5 half of it, at 2 none. An older season counts .45 of the next
  const read = (rate, { part = 1, hurt = 1, poss = 0, age = 31, mpg = 36 } = {}, what = 'proven') => {
    const card = (y, gp, n) => [y, { stat: { bp: [rate, 1e13], rt: [rate, 1e13] }, of: () => null, pos: 'Guard', games: 82 * part, gp, min: gp * mpg, poss: n, p: { age: age - 2026 + y, exp: 6 } }]
    const by = new Map([poss ? card(2026, 82 * part * (1 - hurt), poss) : null, [2025, { ...card(2025, 82, 6000)[1], games: 82 }]].filter(Boolean))
    return stands({ tall: {}, by: new Map([[1, by]]), mean: () => 0, lost: (id, y) => ({ lasts: y === 2026 ? hurt : 0 }) }, 1, 2026, part, 30)[what]
  }
  const near = (a, b) => assert.ok(Math.abs(a - b) < 0.01, `${a} ${b}`)
  near(read(3), 6140.16 + 2700); near(read(2.5), 3070.08 + 2700); near(read(2), 2700); near(read(9), 6140.16 + 2700)
  near(read(3, { part: 0.5, hurt: 0, poss: 3000 }), 6000 + 2700)      // half way, 3,000 so far: on pace for 6,000
  // half way with 1,000 so far, a season at his role is 6,140.16: he is 4,140.16 short of it, and half the season is still to come
  near(read(3, { part: 0.5, hurt: 0, poss: 1000 }, 'owed'), 2070.08); near(read(3, { part: 0.5, hurt: 0, poss: 4000 }, 'owed'), 0); near(read(3, {}, 'owed'), 0)
  // a good young regular gets half of it back: all of that half at 27, a third of it at 29, none at 30, half of it at a rating of .75, none at 0, and none at
  // 24 minutes a game. At 27 minutes a season is .5625 x 82 x 48 x 2.08 = 4,605.12, and half of the half is a quarter of that. A star still gets it all
  near(read(1.5, { age: 26 }), 3070.08 + 2700); near(read(1.5, { age: 27 }), 3070.08 + 2700); near(read(1.5, { age: 29 }), 1023.36 + 2700); near(read(1.5, { age: 30 }), 2700)
  near(read(0.75, { age: 26 }), 1535.04 + 2700); near(read(0, { age: 26 }), 2700); near(read(1.5, { age: 26, mpg: 24 }), 2700); near(read(1.5, { age: 26, mpg: 27 }), 1151.28 + 2700)
  near(read(3, { age: 26 }), 6140.16 + 2700); near(read(2.2, { age: 26 }), 3070.08 + 2700); near(read(1.5, { age: 26, hurt: 0.5, poss: 3000 }), 3000 + 1535.04 + 2700)
})
test('a new deal: his role is what he plays when he can, a repeat injury is two seasons of three, and the season after a tear costs him some of his level, by hand', () => {
  const near = (a, b, what = '') => assert.ok(Math.abs(a - b) < 1e-9, `${what} ${a} ${b}`)
  // [share of games, minutes a game, share lost hurt, share out with no reason on file], this season first
  const read = (years, { part = 1, exp = 9, torn = [] } = {}) => {
    const by = new Map(years.map(([gs, mp], j) => { const G = j ? 82 : 82 * part, gp = gs * G; return [2026 - j, { stat: {}, of: () => null, pos: 'Guard', games: G, gp, min: gp * mp, p: { age: 32 - j, exp: exp - j } }] }))
    return stands({ tall: {}, by: new Map([[1, by]]), mean: () => 0, lost: (id, y) => ({ lasts: years[2026 - y]?.[2] || 0, sat: years[2026 - y]?.[3] || 0 }), tore: (id, y) => +torn.includes(2026 - y) }, 1, 2026, part, 30)
  }
  const now_ = (...a) => { const q = read(...a).lately[0]; return [q.role, q.can] }
  // half way through, every game so far at 30 minutes, three quarters of last season lost hurt and the rest played at 24: last season says
  // 24 of 48, whatever he missed, and his 41 games count 41 parts to its 5. .5 + 41/46 x (.625 - .5), and 24 + 41/46 x 6 minutes
  const back = [[1, 30, 0, 0], [0.25, 24, 0.75, 0]]
  near(now_(back, { part: 0.5 })[0], 0.5 + (41 / 46) * 0.125); near(now_(back, { part: 0.5 })[1], 24 + (41 / 46) * 6)
  // hurt for 40% of this one so far: the same role, from 24.6 games. A rookie has nothing before to be read against
  near(now_([[0.6, 30, 0.4, 0], back[1]], { part: 0.5 })[0], 0.5 + (24.6 / 29.6) * 0.125); near(now_(back, { part: 0.5, exp: 1 })[0], 0.625)
  // 70% of the games missed with nothing on file: the coach's choice at 12 minutes a game, not at 26, half of it at 20
  const calm = [0.9, 24, 0, 0]
  near(now_([[0.3, 12, 0, 0.7], calm])[0], 0.25 * 0.3); near(now_([[0.3, 26, 0, 0.7], calm])[0], 26 / 48); near(now_([[0.3, 20, 0, 0.7], calm])[0], ((20 / 48) * 0.3) / 0.65)
  // four games at 10 minutes in a season lost hurt say nothing of him: the season before does
  assert.deepEqual(now_([[0.05, 10, 0.95, 0], [1, 36, 0, 0]]).map((x) => +x.toFixed(9)), [0.75, 36])
  // repeat: 40% lost hurt in two of three, not one, not 35%, and one torn Achilles over two seasons is one injury. Half a season counts half
  const h = (x) => [1 - x, 30, x, 0], again = (a, b, c, o) => read([h(a), h(b), h(c)], o).repeat
  assert.deepEqual([again(0.5, 0.4, 0), again(0.5, 0, 0.5), again(0.5, 0.35, 0), again(0.5, 0.5, 0, { torn: [0, 1] }), again(0.5, 0.5, 0.5, { torn: [0, 1] }), again(0.5, 0.5, 0, { part: 0.5 }), again(0.9, 0.5, 0, { part: 0.5 })], [1, 1, 0, 0, 1, 0, 1])
  // forecast.py reads the same seasons the same way
  const seasons = [[back[0], back[1]], [[0.3, 20, 0, 0.7], calm], [[0.05, 10, 0.95, 0], [1, 36, 0, 0]]]
  const r = spawnSync('python3', ['-c', `import sys, json, numpy as np, pandas as pd
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
men = json.loads(sys.argv[1])
lag = [pd.DataFrame([dict(gs=m[j][0], mp=float(m[j][1]), heals=0., lasts=float(m[j][2]), nags=0., sat=float(m[j][3]), here=1.) for m in men]) for j in (0, 1)]
q = F.roles(lag, np.array([2026] * len(men)))
print(json.dumps([[float(q[0][k][i]) for k in ('role', 'mp', 'hurt')] for i in range(len(men))]))`, JSON.stringify(seasons)], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr)
  JSON.parse(r.stdout.trim().split('\n').pop()).forEach(([role, mp, hurt], i) => { const q = now_(seasons[i]); near(role, q[0], i); near(mp, q[1], i); near(hurt, [0, 0, 0.95][i], i) })
  // the season after the tear and no other: not the ones past it, and not for a sprained ankle
  const flat = { level: { at: 1, by: {} }, minutes: { at: 0.5, by: {} }, most: 0.8 }
  const H = history({ players: () => [], values: () => new Map(), posOf: () => 'Guard', last: 1995, live: 2026, missed: { seasons: { 2025: { 1: [50, 0, 0, 0, [['acl', 50]]], 2: [30, 0, 0, 0, [['ankle', 30]]] } }, torn: { 2025: { 3: '2026-03-01' } } } })
  assert.deepEqual([1, 2, 3, 4].map((i) => H.tore(i, 2025)), [1, 0, 1, 0]); assert.equal(H.tore(1, 2026), 0)
  const S = Object.fromEntries(Object.keys(LOOK).map((k) => [k, { off: 0, mean: k === 'mpg' ? 24 : 0, evidence: 0, now: 0 }]))
  const b = { s: S, lp: 0, exp: 9, rapm: [0, 0], age: 28, ht: 79, wt: 215, pos: 'Guard', tear: 1, repeat: 0, lately: [0, 1, 2].map(() => ({ role: 0.5, can: 24, known: 1, idle: 0 })) }
  assert.deepEqual(ahead(b, { ahead: [{ ...flat, tear: -0.7 }, flat] }).map((x) => +x.level.toFixed(9)), [0.3, 1])
})
test('injuries: the piles, the reasons and the nightly update, on seasons made up for it', () => {
  const code = `import sys, json, datetime as dt, gzip, os, tempfile
sys.path.insert(0, 'pipeline/basketball/contract_value')
import injuries as J
D = lambda n: dt.date(2026, 10, 20) + dt.timedelta(2 * n)          # a game every other day
teams = {'AAA': [D(n) for n in range(60)]}
def row(i, gone): return [(i, f'Player {i}', 'AAA', D(n)) for n in range(60) if n not in gone]
rows = row(1, range(10, 35)) + row(2, range(10, 35)) + row(3, range(10, 16)) + row(4, range(10, 16)) + row(5, range(10, 16)) + row(6, ())
ev = {1: [(D(10), None, 'acl')], 2: [(D(9), None, 'achilles_tear')], 3: [(D(11), D(11), 'knee')], 4: [(D(10), None, 'ankle')], 7: [(D(3), D(3), 'achilles_tear')], 8: [(D(-300), None, 'ankle')]}
s, count, torn = J.add_season(rows, teams, ev, {7: D(-90), 8: D(-90)})
print(json.dumps([count, {str(k): [v['n'], v['long']] for k, v in sorted(s.items())}]))
print(json.dumps({str(k): str(v) for k, v in sorted(torn.items())}))
# who still has a tear to come back from when the season ends, and since when
last = D(59); G = dt.date(2027, 6, 1)
e = {1: [(D(21), None, 'acl')], 2: [(D(21), None, 'acl')], 3: [(G, G, 'achilles_tear')], 4: [(D(-20), None, 'tendon_tear')], 5: [(D(21), None, 'meniscus')], 6: [(D(-300), None, 'acl')]}
end = dt.date(2027, 4, 11)
print(json.dumps({str(k): str(v) for k, v in sorted(J.tears({1: D(20), 2: D(50), 3: end, 5: D(20)}, e, {4: D(-90), 6: D(-310)}, D(0), end).items())}))
print(json.dumps([J.kind(x) for x in ('torn left Achillles tendon', 'surgery to repair torn ACL in right knee', 'sore left knee', 'returned to lineup', 'rest', 'fractured left foot', 'strained right hamstring')]))
# the nightly pass: tonight's box scores and list; then a list that can't be read; then no box scores at all
d = tempfile.mkdtemp(); J.OUT = os.path.join(d, 'injuries.json'); J.REPORTS = os.path.join(d, 'reports.json')
json.dump({'reports': {}}, open(J.REPORTS, 'w'))
json.dump({'note': '', 'live': 2026, 'games': 0, 'open': {}, 'last': {'9': '2026-04-01', '10': '2026-04-01'}, 'this': {}, 'names': {'9': 'Old Hand', '10': 'Gone Man'}, 'seasons': {'2025': {'9': [1, 0, 0, 0]}}}, open(J.OUT, 'w'))
cols = ['player_id', 'player', 'team', 'date', 'min']
# where pipeline/dataroom/nba.py leaves tonight's tables: its own writer makes the file
os.makedirs(os.path.join(d, 'nba', 'player_games'))
with gzip.open(os.path.join(d, 'nba', 'player_games', '2026-27.json.gz'), 'wt') as f:
    json.dump({'columns': cols, 'rows': [[i, f'Player {chr(64 + i)}', 'AAA', str(D(n)), 20] for i, last in ((1, 30), (2, 6)) for n in range(last)]}, f)
def broken(): raise OSError('no list')
a = J.tonight(d, lambda: [('Player B', 'arm', '2027-01-05'), ('Old Hand', 'acl')], D(28)); one = json.load(open(J.OUT))
b = J.tonight(d, broken, D(29)); two = json.load(open(J.OUT))
before = open(J.OUT).read(); c = J.tonight(os.path.join(d, 'nothing'))
# box scores with most of the season's players gone would have the rest hurt all year: refused, and the file stands
q = json.load(open(J.OUT)); q['this'].update({str(100 + i): '2026-12-01' for i in range(9)}); json.dump(q, open(J.OUT, 'w')); kept = open(J.OUT).read()
try: J.tonight(d, broken, D(29)); print('taken')
except ValueError as x: print('refused', open(J.OUT).read() == kept)
open(J.OUT, 'w').write(before)
print(json.dumps([a, one['games'], one['seasons'], one['open'], b, two['seasons'] == one['seasons'], c, one['torn'], open(J.OUT).read() == before, one['back'], two['back']]))`
  const r = spawnSync('python3', ['-c', code], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr)
  assert.match(r.stdout, /^refused True$/m)
  const [a, t1, t2, b, c] = r.stdout.trim().split('\n').filter((x) => /^[[{]/.test(x)).map((x) => JSON.parse(x))
  assert.deepEqual(a, [60, { 1: [[25, 0, 0, 0], [['acl', 25]]], 2: [[0, 25, 0, 0], [['achilles_tear', 25]]], 3: [[0, 0, 6, 0], []], 4: [[0, 0, 0, 0], []], 5: [[0, 0, 0, 6], []], 6: [[0, 0, 0, 0], []], 7: [[0, 60, 0, 0], [['achilles_tear', 60]]] }])
  assert.deepEqual(b, ['achilles_tear', 'acl', 'knee', null, 'rest', 'leg_break', 'hamstring'])
  // the two who came back this season are not on it; the one who tore his Achilles before it began is, from the opening night
  assert.deepEqual(t1, { 7: '2026-10-20' })
  // out since his last game; back already; hurt in the playoffs, and hurt in the summer before: on the day it was reported;
  // a meniscus is not a tear that costs a year; and one from two years back is long healed
  assert.deepEqual(t2, { 1: '2026-11-29', 3: '2027-06-01', 4: '2026-09-10' })
  // 24 straight games out with a hand injury on tonight's list; a man who has not played all season, on it with his knee; one
  // nobody lists is out of the league; the season before is left as it was; and the day the list gives for a return is kept, also when the next night's can't be read
  assert.deepEqual(c, [true, 30, { 2025: { 9: [1, 0, 0, 0] }, 2026: { 2: [24, 0, 0, 0, [['arm', 24]]], 9: [30, 0, 0, 0, [['acl', 30]]] } }, { 2: [['2026-12-15', '2026-12-15', 'arm']], 9: [['2026-12-15', '2026-12-15', 'acl']] }, true, true, false, { 2026: { 9: '2026-10-20' } }, true, { 2: '2027-01-05' }, { 2: '2027-01-05' }])
})
test('what each long absence did to the players before him, worked out again', () => {
  // everyone at the end of a season he played in, from 2009-10 on, with the kinds of long absence he had the season after
  const last = LEARNED.last_finished.slice(0, 4), H = cards(), kinds = (id, y) => (MISSED.seasons[y]?.[id]?.[4] || []).map((x) => x[0]), all = []
  const share = (id, y) => { const c = H.by.get(id).get(y); return c ? c.min / (48 * c.games) : 0 }
  for (const [id, mine] of H.by) for (const y of mine.keys()) if (y >= 2009 && y < last) {
    const b = stands(H, id, y, 1, null), n = b.lately[0]
    all.push({ id, y, age: b.age + 1, at: [b.age / 3, (n.ms * 48) / 6, n.mp / 6, b.s.bp.off / 1.5], mp: n.mp, next: kinds(id, y + 1), now: kinds(id, y) })
  }
  const table = (group, h, [lo, hi]) => {
    const well = all.filter((q) => !q.next.length && q.y + 1 + h <= last), t = [0, 0, 0, 0, 0]
    for (const p of all) {
      if (p.mp < 15 || p.y + 1 + h > last || p.age < lo || p.age >= hi || !p.next.some((k) => group.includes(k)) || p.now.some((k) => group.includes(k))) continue
      const like = well.filter((q) => q.id !== p.id).map((q) => [q.at.reduce((s, v, i) => s + (v - p.at[i]) ** 2, 0), share(q.id, q.y + 1 + h)]).sort((a, b) => a[0] - b[0]).slice(0, 20)
      const his = share(p.id, p.y + 1 + h)
      t[0]++; t[1] += his; t[2] += like.reduce((s, q) => s + q[1], 0) / 20; t[3] += his > 0; t[4] += like.filter((q) => q[1] > 0).length / 20
    }
    return [t[0], t[1] / t[2] - 1, t[3] / t[0], t[4] / t[0]]
  }
  for (const [words, group] of [['torn ACL', ['acl']], ['torn Achilles', ['achilles_tear']], ['knee surgery', ['knee_surgery', 'meniscus']], ['hand or arm', ['arm']]])
    for (const [age, span] of [['all', [0, 99]], ['25 to 28', [25, 29]], ['29 or older', [29, 99]]])
      LEARNED.recovery[words][age].forEach((row, i) => table(group, i + 1, span).forEach((x, j) => assert.ok(Math.abs(x - row[j]) < 0.0051, `${words}, ${age}, season ${i + 1}: ${row} against ${x}`)))
  // the card shows them for the injuries its players had, and only those
  if (!FORE.wait) {
    const had = new Set(Object.values(FORE.players).flatMap((p) => (p.out || []).map((x) => x[1])))
    for (const k in FORE.after) assert.deepEqual([had.has(k), FORE.after[k]], [true, LEARNED.recovery[k]], k)
    for (const k of had) assert.ok(!LEARNED.recovery[k] || FORE.after[k], k)
  }
})
test('injuries: the seasons on file are real ones we can check, and the nightly job keeps them', () => {
  const S = MISSED.seasons, long = (y, id) => (S[y]?.[id]?.[4] || []).map((x) => x.join(' '))
  assert.ok(MISSED.live >= NOWY - 1 && Object.keys(S).length >= 17 && +Object.keys(S)[0] === 2010)
  // Tatum tore his Achilles on May 12 2025 and came back on March 6 2026; Durant missed all of 2019-20 with his
  assert.deepEqual([long(2025, 1628369), long(2019, 201142)], [['achilles_tear 62'], ['achilles_tear 72']])
  for (const y in S) for (const id in S[y]) { const v = S[y][id]; assert.ok(v.length >= 4 && v.slice(0, 4).every((n) => Number.isInteger(n) && n >= 0) && v[0] + v[1] + v[2] + v[3] <= 84, `${y} ${id} ${v}`); assert.equal(v[0] + v[1], (v[4] || []).reduce((s, x) => s + x[1], 0), `${y} ${id}`) }
  assert.match(text('pipeline', 'basketball', 'contract_value', 'gate.py'), /injuries\.tonight\(\)/)
  assert.ok(/git add [^\n]*(\\\n[^\n]*)*contract_value\/injuries\.json/.test(text('pipeline', 'basketball', 'cloud_run.sh')))
  // no injury is in the minutes forecast (Adam, Dec 23 2026), so men come back from some kinds of absence off it: every kind that is off by three
  // standard errors, or by four minutes a game in any season, is one the card names for a man who had it, with the number for the season it is most off
  const off = Object.entries(TESTS.after_injury).filter(([, v]) => Object.values(v).some((q) => Object.values(q).some(([, e, se]) => Math.abs(e) >= 3 * se)) || Object.values(v.all).some(([, e]) => Math.abs(e) >= 4)).map(([k]) => k)
  assert.deepEqual(Object.keys(LEARNED.leans).sort(), off.sort())
  if (!FORE.wait) assert.deepEqual(FORE.leans, LEARNED.leans)
  for (const [k, [n, e, h]] of Object.entries(LEARNED.leans)) {
    const all = TESTS.after_injury[k].all
    assert.deepEqual([n, e], all[h].slice(0, 2), k); assert.ok(Object.values(all).every((q) => Math.abs(q[1]) <= Math.abs(e)), k)
  }
  // and his record alone says what his record and his draft slot say together, from his first season on
  for (const [y, [n, , record, both]] of Object.entries(TESTS.slot_or_record)) assert.ok(n > 500 && record > 0.5 && record < 1 && both - record < 0.01, `after ${y} seasons: ${record}, ${both}`)
})
test('a new deal, one stat and one price worked by hand', () => {
  // two seasons of threes: 40% on 100 this season, 30% on 200 the last, position average 35% in both. Last season's 200 count
  // 95% each: (100 x 5 - 190 x 5) / (41 + 100 + 190) = -1.36 points, so 33.64% (his minutes and how proven he is are read this way, and what he will be by how big each sample is: expected, below)
  const card = (y, v, n) => [y, { pos: 'Guard', p: { age: 25, exp: 3 }, of: () => null, games: 82, min: 0, gp: 0, stat: { sh3: [v, n] } }]
  const H = { by: new Map([[1, new Map([card(2025, 40, 100), card(2024, 30, 200)])]]), tall: {}, mean: (y, pos, k) => (k === 'sh3' ? 35 : 0) }
  const x = stands(H, 1, 2025, 1, 30).s.sh3
  assert.ok(Math.abs(x.off + 450 / 331) < 1e-9 && Math.abs(x.evidence - 290) < 1e-9)
  // with half the season left, last season is half a season nearer: it counts 0.95 to the 0.75
  const half = stands(H, 1, 2025, 0.5, 30).s.sh3
  assert.ok(Math.abs(half.evidence - 100 - 200 * 0.95 ** 0.75) < 1e-9)
  // and what he will be is read from the same two seasons, this one a quarter of a season further from the next while it is half played
  assert.deepEqual([x.ahead, half.ahead], [1, 1.25].map((when) => expected([[when, 100, 5], [2, 200, -5]], TRUST.sh3).ahead))
  // 20 minutes over 50 games after 30 over 60: with a season back counting a fifth, 50 of 62 parts of the evidence are this season's
  const m = stands({ ...H, by: new Map([[1, new Map([[2025, 20, 50], [2024, 30, 60]].map(([y, v, n]) => [y, { ...card(y, 0, 0)[1], stat: { mpg: [v, n] } }]))]]) }, 1, 2025, 1, 30).s.mpg
  assert.ok(Math.abs(m.share - 50 / 62) < 1e-9 && m.ahead === undefined)
  // half of every game at 2 points per 100 above average: .5 x (.2162 + .0008336 x 81.8688 x 2) = 17.6% of the cap
  assert.ok(Math.abs(price({ minutes: 0.5, level: 2 }, { a: 0.2162, point: 0.0008336 }) - 0.17635) < 1e-4)
})
test('a new deal: every stat over every season on file, by hand in both languages, and as tested', () => {
  // two guards. A shot 10 on 100 tries, then 20 on 300; the other 6 on 100, then 12 on 100: the average guard 8, then 18. With 100 tries held to the average A
  // is (100 x 2 + 300 x 2) / 500 = 1.6 over it, 1 after the first season, and the other (100 x -2 + 100 x -6) / 300 = 2.67 under. A stat of the deeper
  // file with no count of its own counts by possessions, 400 and 100: 5 and 1, average 4.2, so .8 x 400 / 500 = .64
  const men = { 2024: { 1: [10, 100, 200], 2: [6, 100, 100] }, 2025: { 1: [20, 300, 400], 2: [12, 100, 100] } }, year = (s) => men[s.slice(0, 4)] || {}
  const rows = (s) => Object.entries(year(s)).map(([id, [v, n, poss]]) => ({ id: +id, m: { q: { season: { v, n } }, pts: { season: { v: 20, n: poss } } } }))
  const deep = (s) => ({ keys: ['r', 'z'], players: s === '2025-26' ? { 1: { season: [[5], null] }, 2: { season: [[1, null], [3, 0]] } } : {} })
  const H = history({ players: rows, values: (r) => new Map(r.map((p) => [p.id, { rate: 0 }])), posOf: () => 'Guard', last: 2025, live: 2026, deeper: deep, every: { q: 100, x_r: 100, x_z: 50 } })
  const want = [[1, 2024, 1, 0], [1, 2025, 1.6, 0.64], [2, 2025, -800 / 300, -1.6]], near = (a, b, say) => assert.ok(Math.abs(a - b) < 1e-9, `${say}: ${a} against ${b}`)
  for (const [id, y, q, r] of want) { const x = H.record(id, y); near(x.all_q, q, `${id} ${y}`); near(x.all_x_r, r, `${id} ${y}, deeper`); assert.equal(x.all_x_z, 0) }
  const go = (holds) => spawnSync('python3', ['-c', `import sys, json, numpy as np, pandas as pd
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
f = lambda *rows: tuple(np.array(c, float if i > 1 else int) for i, c in enumerate(zip(*rows)))
F.on_file = lambda until=None: {'q': f((1, 2024, 10, 100), (2, 2024, 6, 100), (1, 2025, 20, 300), (2, 2025, 12, 100)), 'x_r': f((1, 2025, 5, np.nan), (2, 2025, 1, np.nan)), 'x_z': f((2, 2025, 3, 0))}
d = pd.DataFrame([dict(id=i, y=y, pos='Guard', poss=p) for i, y, p in ((1, 2024, 200), (2, 2024, 100), (1, 2025, 400), (2, 2025, 100))])
b = d[['id', 'y']].iloc[[0, 2, 3]]
print(json.dumps(F.whole_record(d, b, ${holds})[0][['all_q', 'all_x_r', 'all_x_z']].values.tolist()))`], { cwd: ROOT, encoding: 'utf8' })
  const said = go('{"q": 100, "x_r": 100, "x_z": 50}')
  assert.equal(said.status, 0, said.stderr)
  JSON.parse(said.stdout).forEach(([q, r, z], i) => { near(q, want[i][2], `Python ${i}`); near(r, want[i][3], `Python ${i}, deeper`); assert.equal(z, 0) })
  // a stat the forecast was taught on that is no longer on file stops it, in place of being read as average
  const gone = go('{"q": 100, "x_gone": 100}')
  assert.ok(gone.status !== 0 && /not on file: \['x_gone'\]/.test(gone.stderr), gone.stderr)
  // every stat has a place in every line, none of them games played, and with them the forecasts came closer: teams and minutes in every season ahead, ratings from the second on
  const names = Object.keys(LEARNED.every), T = TESTS.every
  assert.ok(names.length >= 150 && names.length === T.stats && !names.some((k) => ['avail', 'minshare'].includes(k)))
  for (const h of LEARNED.ahead) for (const m of [h.level, h.minutes]) assert.ok(names.every((k) => `all_${k}` in m.by))
  for (const h of [1, 2, 3, 4, 5]) for (const k of ['teams', 'minutes', ...(h > 1 ? ['ratings'] : [])]) assert.ok(T[h][k].miss < T[h][k].miss_without && T[h][k].closer_in > T[h][k].seasons / 2, `${k}, ${h} ahead: ${JSON.stringify(T[h][k])}`)
})
test('a new deal: minutes past 34 count in part, by hand and as tested', () => {
  const b = { ...(now(1628369) || now('1628369')), every: AVERAGE }, at = (m, top) => 48 * ahead(b, { ahead: [{ level: { at: 0, by: {} }, minutes: { at: m / 48, by: {}, ...(top && { top }) }, most: 1 }] })[0].minutes
  const near = (x, y) => assert.ok(Math.abs(x - y) < 1e-9, `${x} ${y}`)
  near(at(40, [34 / 48, 0.4]), 36.4); near(at(34, [34 / 48, 0.4]), 34); near(at(20, [34 / 48, 0.4]), 20); near(at(40), 40)
  for (const h of LEARNED.ahead) assert.ok(Math.abs(h.minutes.top[0] - 34 / 48) < 1e-7 && h.minutes.top[1] > 0 && h.minutes.top[1] < 1, JSON.stringify(h.minutes.top))
  for (const h of [1, 2, 3, 4, 5]) { const t = TESTS.top[h]; assert.ok(t.miss < t.miss_without && t.closer_in > 0.7 * t.seasons && Math.abs(t.high) < t.high_without, `${h} ahead: ${JSON.stringify(t)}`) }
})
test('a new deal: a big sample counts for more than a small one, by hand in both languages and as tested', () => {
  // half of what sets men apart is theirs for good, and half of the rest lasts a season. At 100 shots luck counts as much as the man.
  // One season of 100 shots, 1 over the average: .75 of it is still there next season and .625 the season after, and half of what he did was luck
  const near = (a, b, say) => assert.ok(Math.abs(a - b) < 1e-9, `${say || ''} ${a} ${b}`), by = [0.5, 0.5, 100]
  const one = expected([[1, 100, 1]], by, true)
  near(one.ahead[0], 0.375); near(one.ahead[1], 0.3125); near(one.share, 1)
  // 100 poor shots last season after 400 good ones: the older season has 11/18.5 of the say, and more two seasons out
  const two = (h) => [0, 1].map((i) => expected([[1, 100, +!i], [2, 400, i]], by).ahead[h - 1])
  near(expected([[1, 100, 0], [2, 400, 0]], by, true).share, 0.46875 / 1.15625); near(expected([[2, 400, 1]], by).share, 0)
  near(two(1)[0], 0.46875 / 1.9375); near(two(1)[1], 0.6875 / 1.9375)
  assert.ok(two(1)[1] > 1.4 * two(1)[0] && two(2)[1] / two(2)[0] > two(1)[1] / two(1)[0])
  // the same shots the other way round, and last season has most of it
  assert.ok(expected([[1, 400, 1], [2, 100, 0]], by).ahead[0] > 2 * expected([[1, 400, 0], [2, 100, 1]], by).ahead[0])
  assert.deepEqual(expected([], by), { ahead: [0, 0, 0, 0, 0], share: null })
  // forecast.py solves for every season at once: the same to nine places on made-up careers with holes in them, and the same numbers for every stat
  const careers = [...Array(40).keys()].map((i) => [...Array(8).keys()].map((j) => ((i * 7 + j * 5) % 4 ? 30 + ((i * 131 + j * 97) % 2400) : 0)))
  const r = spawnSync('python3', ['-c', `import sys, json, numpy as np
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
n = np.array(json.loads(sys.argv[1]), float)
when = np.arange(1.0, 9) + np.array([.3] + [0] * 7) * np.ones((len(n), 1))
print(json.dumps({'trust': F.TRUST, 'reads': {k: [F.reads(n, when, *v, h).tolist() for h in range(1, 6)] for k, v in F.TRUST.items()}}))`, JSON.stringify(careers)], { cwd: ROOT, encoding: 'utf8', maxBuffer: 1 << 26 })
  assert.equal(r.status, 0, r.stderr)
  const py = JSON.parse(r.stdout), did = (i, j) => ((i * 13 + j * 29) % 17) / 4 - 2
  assert.deepEqual(py.trust, TRUST)
  for (const k in TRUST) careers.forEach((n, i) => {
    const mine = expected(n.map((m, j) => [j ? j + 1 : 1.3, m, did(i, j)]).filter(([, m]) => m), TRUST[k], n[0] > 0).ahead
    // (a season he did not play is there for forecast.py, with next to no sample: good to the sixth place)
    mine.forEach((v, h) => assert.ok(Math.abs(v - py.reads[k][h][i].reduce((t, w, j) => t + w * (n[j] ? did(i, j) : 0), 0)) < 1e-5, `${k} career ${i}, ${h + 1} ahead`))
  })
  // every stat is guessed closer next season than with a set fade, on seasons the numbers were not learned on, and all but one further ahead
  const T = Object.entries(TESTS.trust)
  assert.deepEqual(T.map(([k]) => k).sort(), Object.keys(TRUST).sort())
  for (const [k, { used, miss }] of T) {
    assert.deepEqual(used, TRUST[k], k)
    assert.ok(miss[0][1] < miss[0][0], `${k} next season: ${miss[0]}`)
    miss.forEach(([fade, now], h) => assert.ok(now < fade * (k === 'oreb' ? 1.015 : 1), `${k}, ${h + 1} ahead: ${now} against ${fade}`))
  }
  // a short season a point or more worse than the full one before it: neither told the truth, and the forecast lands nearer than both
  TESTS.short_or_long.forEach(([players, short, long, went, said], h) => {
    assert.ok(players > 90 && short < went && went < long, `${h + 1} ahead: ${short} ${went} ${long}`)
    assert.ok(Math.abs(said - went) < Math.min(went - short, long - went) / 2, `${h + 1} ahead: said ${said}, went on to ${went}`)
  })
})
test('a new deal: the latest RAPM on file, and what a player without one is taken to have', () => {
  // BPM 4 over the average on 443 possessions, half of it settled: +2. No on/off
  const card = (y) => [y, { pos: 'Guard', p: { age: 25, exp: 3 }, of: () => null, games: 82, min: 0, gp: 0, stat: { bp: [4, 443] } }]
  const by = new Map([[1, new Map([card(2026)])]]), on = (file, part = 1) => stands({ by, tall: {}, mean: () => 0, rapm: (id, y) => (file[y] ? [...file[y], 1e15].slice(0, 3) : null) }, 1, 2026, part, 30)
  // a RAPM on so many possessions that nothing is missing from it stands as it is
  const near = (a, b, say) => assert.ok(Math.abs(a - b) < 1e-9, `${say || ''} ${a} ${b}`), both = (q, a, b, say) => { near(q.rapm[0], a, say); near(q.rapm[1], b, say) }
  both(on({ 2026: [1, 2], 2025: [3, 4] }), 1, 2)
  both(on({ 2026: [1, 2], 2025: [3, 4] }, 0.25), 2.5, 3.5, 'a quarter of the way in, a quarter of the way there')
  near(on({ 2026: [1, 2] }, 0.25).rapm[0], 0.25 + 0.75 * (-0.262 + 0.401 * 2), 'a rookie leans on what men like him had')
  both(on({ 2025: [3, 4] }), 3, 4, 'before the season\'s first fit, or on a night it is held back, last season\'s')
  assert.deepEqual(on({ 2023: [3, 4] }).own, false, 'three seasons old is too old')
  // on 8,820 possessions half of an offensive RAPM is still the zero it starts from, and .60395 of a defensive one. His BPM of +2 usually comes with
  // -.137 + .513 x 2 = .889 and .018 + .131 x 2 = .28. So 1 + .5 x .889, and .5 + .60395 x .28
  both(on({ 2026: [1, 0.5, 8820] }), 1.4445, 0.5 + (13450 / 22270) * 0.28, 'what is missing comes from his box score, not from zero')
  // three seasons before he had +3 on as many, when his BPM said -.137: 3 - .5 x -.137 = 3.0685 beyond it, and half of that counts in the missing half
  both(on({ 2026: [1, 0.5, 8820], 2023: [3, 0, 8820] }), 1.4445 + 0.25 * 3.0685, 0.5 + (13450 / 22270) * (0.28 - 0.5 * (8820 / 22270) * 0.018), 'and half of what he was beyond it before')
  const said = spawnSync('python3', ['-c', `import sys, json, numpy as np
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
n = float('nan')
print(json.dumps([F.filled(np.array([[1, .5, 8820.]]), np.array([2.]), np.array([b]), np.array([0.]))[0].tolist() for b in ([n, n, n], [3, 0, 8820.])]))`], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(said.status, 0, said.stderr)
  JSON.parse(said.stdout).forEach((v, i) => both({ rapm: v }, ...on(i ? { 2026: [1, 0.5, 8820], 2023: [3, 0, 8820] } : { 2026: [1, 0.5, 8820] }).rapm, 'in Python'))
  // the possessions are the ones RAPM's own margins of error say
  for (const k of ['rapm_o', 'rapm_d']) assert.ok(Math.abs(TESTS.rapm_hold[k].used / TESTS.rapm_hold[k].best - 1) < 0.05, JSON.stringify(TESTS.rapm_hold))
  const none = on({})
  near(none.rapm[0], -0.262 + 0.401 * 2); near(none.rapm[1], 0.022 + 0.07 * 2)
  // +3 on offense where his BPM usually comes with .889, at .5 a point of level: 1.0555 points of it is not in his box score
  const line = { ahead: [{ level: { at: 0, by: { rapm_o: 0.5 } }, minutes: { at: 0.5, by: {} }, most: 0.8 }] }, him = on({ 2026: [3, 0] })
  near(ahead(him, line)[0].level - ahead(boxOnly(him), line)[0].level, 0.5 * (3 - (-0.137 + 0.513 * 2)))
  assert.equal(boxOnly(none), none)
})
test('a new deal: with no RAPM in the season\'s file the nightly job still prices everybody', () => {
  const out = spawnSync('python3', ['-c', `import sys, json
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
real = F.load
def load(*p):
    x = real(*p)
    if p[-1] == '${NOW}.json' and 'savant-ext' in p:
        k = [i for i, q in enumerate(x['keys']) if q in ('orapm3', 'drapm3')]
        x['keys'] = [q if i not in k else 'held' for i, q in enumerate(x['keys'])]
    return x
F.load = load
print(json.dumps(F.rapm([1641705, 5], [${NOWY}, ${NOWY}]).tolist()).replace('NaN', 'null'))`], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(out.status, 0, out.stderr)
  assert.deepEqual(JSON.parse(out.stdout), [rapmOf('1641705', NOWY - 1), [null, null, null]])
})
test('a new deal: the length chosen, the range around it, and what moves it', () => {
  const F = { players: { 1: { w: [0.3, 0.2, 0.1, 0.1, 0.1], if: { age: [-0.03, -0.06, -0.09, 0, 0] } } }, caps: [100, 110, 120, 130, 140], range: { 1: [[0.01, 0, 0.02, 1, 0.01], [0.2, 0.1, 0.25, 1, 0.02]], 2: [[0.2, 0.1, 0.3, 1, 0.03], [0.3, 0.2, 0.4, 1, 0.04]], 3: [[0.1, 0.02, 0.2, 1, 0.02], [0.3, 0.12, 0.4, 1, 0.04]] } }
  const q = SP.newDeal(F, 1, 3), near = (a, b) => assert.ok(Math.abs(a - b) < 1e-12, `${a} ${b}`)
  near(q.worth, 0.2); near(q.lo, 0.07); near(q.hi, 0.3); near(q.by.age, -0.06)
  // in dollars, each season under its own cap: (30 + 22 + 12) / 3; the range and what moves it keep their proportions
  near(q.dollars, 64 / 3); near(q.from, 0.07 * (64 / 3) / 0.2); near(q.to, 0.3 * (64 / 3) / 0.2); near(q.byDollars.age, (-3 - 6.6 - 10.8) / 3)
  near(SP.newDeal(F, 1, 2).lo, 0.15)
  near(SP.newDeal(F, 1, 1).hi, 0.375)      // better than any before him: the top group's miss, in proportion
  assert.equal(SP.newDeal(F, 2, 1), null)
  assert.equal(SP.newDeal(null, 1, 1), null)
})
test('a new deal: the learned numbers are the ones that were tested, and the price adds up to the league it came from', () => {
  assert.equal(LEARNED.last_finished, MODEL.last_finished, 'run forecast_fit.py for the season that finished')
  assert.equal(LEARNED.price.point, MODEL.seasons[MODEL.last_finished].price, 'the new deal and the season use one price')
  if (!FORE.wait) assert.deepEqual([FORE.tested, FORE.range, FORE.each, FORE.well], [LEARNED.tested, LEARNED.range, LEARNED.each, LEARNED.well])
  assert.deepEqual(LEARNED.tested.deals, [TESTS.deals.deals, TESTS.deals.first_season.median_miss, TESTS.deals.first_season.within_2_5])
  // the league of the last finished season, forecast from the one before: worth what it was paid
  const y = +MODEL.last_finished.slice(0, 4), H = cards(), pay = json('contracts', 's', MODEL.last_finished + '.json')
  const all = [...H.by.keys()].map((id) => stands(H, id, y - 1, 1, PICKS[id])).filter(Boolean).reduce((s, b) => s + price(ahead(b, LEARNED)[0], LEARNED.price), 0)
  const paid = Object.values(pay.players).reduce((s, v) => s + (v[0] || 0), 0) / pay.cap
  assert.ok(Math.abs(all / paid - 1) < 1e-4, `${all} against ${paid}`)
  // it earned its place: closer than one rating alone, on teams and on minutes, and no lean on real contracts
  const T = TESTS.team
  assert.ok(T[1].teams >= 500 && T[1].miss < T.bpm_alone.miss && T[1].miss < T.savant_value_alone.miss)
  for (const h of [1, 2, 3, 4, 5]) assert.ok(TESTS.minutes[h].miss < TESTS.minutes[h].same_as_last_year)
  assert.ok(TESTS.deals.deals > 1400 && TESTS.deals.first_season.r_by_wins > 0.74 && Math.abs(TESTS.deals.first_season.lean_by_wins) < 0.003)
  // how far worth is from what players signed for, reported beside the same by wins alone
  assert.ok(TESTS.deals.first_season.average_miss > 0 && TESTS.deals.first_season.average_miss_by_wins > 0, JSON.stringify(TESTS.deals.first_season))
  // and each stat's look-back is within a hair of the best one for it, and beats last season alone
  const py = text('pipeline', 'basketball', 'contract_value', 'forecast.py')
  for (const k in LOOK) {
    const m = TESTS.look[k].miss
    assert.ok(m.used <= m.best * 1.002 && m.used < m.last_season && m.used < m.average, k)
    assert.deepEqual(TESTS.look[k].used, LOOK[k].slice(2), k)
    assert.match(py, new RegExp(`"${k}": \\([^)]*, 0?\\.?${String(LOOK[k][2]).replace(/^0\./, '')}0?, ${LOOK[k][3]}\\)`), k)
  }
  const N = TESTS.rapm_none
  for (const q of [N.rapm_o, N.rapm_d, ...Object.values(N.box)]) assert.deepEqual(q.used, q.best)
  for (const q of [N.rapm_o, N.rapm_d]) assert.ok(q.miss.used < q.miss.zero && q.rookies > 500)
})
test('a new deal: the players most like him, by hand in both languages and as tested', () => {
  // two trees. The first: under 30.5 years old is worth 20%; older, 5% when the lines said under 10% and 15% when they said that or more. The second says 10% to all
  const b64 = (a, wide) => Buffer.from(wide ? new Uint16Array(a).buffer : new Uint8Array(a)).toString('base64')
  const tree = { cuts: { age: [3.5], line: [0.1] }, ahead: [{ starts: [0, 5], by: b64([0, 255, 1, 255, 255, 255]), cut: b64([0, 0, 0, 0, 0, 0]), right: b64([2, 0, 2, 0, 0, 0], 1), say: b64([0, 2000, 0, 500, 1500, 1000], 1) }] }
  const S = Object.fromEntries(Object.keys(LOOK).map((k) => [k, { off: 0, mean: k === 'mpg' ? 24 : 0, evidence: 0, now: 0 }]))
  const him = (age) => ({ s: S, lp: 0, exp: 9, rapm: [0, 0], age, ht: 79, wt: 215, pos: 'Guard', po: 0, lately: [0, 1, 2].map(() => ({ role: 0.5, can: 24, known: 1, idle: 0 })) }), says = secondOpinion(tree)
  const cases = [[29, 0.3, 0.15], [30.4, 0.1, 0.15], [30.5, 0.09, 0.075], [33, 0.1, 0.125]]
  for (const [age, line, want] of cases) assert.ok(Math.abs(says(him(age), 0, line) - want) < 1e-12, `${age} ${line}: ${says(him(age), 0, line)}`)
  // two parts lines to one of trees, then a last step that doubles it: lines 20%, trees 32%, so 24% and 48%
  assert.ok(Math.abs(lift(0.2, him(30), [0, 0, 0, 0, 0, 0], (w) => 2 * w, 0.0077, () => [0.32, 1 / 3]).worth - 0.48) < 1e-12)
  const r = spawnSync('python3', ['-c', `import sys, json, numpy as np, pandas as pd
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
t = json.loads(sys.argv[1])
raw = lambda q, k: np.frombuffer(F.base64.b64decode(q), k).astype(int)
forest = {'cuts': t['cuts'], 'ahead': [{'starts': np.array(h['starts']), 'by': raw(h['by'], 'u1'), 'cut': raw(h['cut'], 'u1'), 'right': raw(h['right'], '<u2'), 'say': raw(h['say'], '<i2')} for h in t['ahead']]}
F.tree_inputs = lambda b: pd.DataFrame({'age': b.age - 27})
print(json.dumps([float(F.like_him(pd.DataFrame({'age': [a]}), np.array([[w]]), forest)[0, 0]) for a, w, _ in json.loads(sys.argv[2])]))`, JSON.stringify(tree), JSON.stringify(cases)], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr)
  JSON.parse(r.stdout).forEach((v, i) => assert.ok(Math.abs(v - cases[i][2]) < 1e-12, `${v} against ${cases[i]}`))
  // it earned its place: closer for everyone in every season ahead and in most years; a good deal closer for stars past 30, three seasons out and more; and no worse for the others
  const T = TESTS.trees
  assert.ok(T.everyone.every(([n, lines, , both, won, of]) => n > 4000 && both < lines && won / of > 0.6), JSON.stringify(T.everyone))
  // how much they count for goes down in step with how many past players there are to learn from, and is the same in both languages
  TREES_COUNT.forEach((x, i) => assert.ok(Math.abs(x / TREES_COUNT[0] - T.everyone[i][0] / T.everyone[0][0]) < 0.01, `${i + 1} ahead: ${x}`))
  assert.ok(text('pipeline', 'basketball', 'contract_value', 'forecast.py').includes(`TOGETHER = np.array([${TREES_COUNT.map((x) => x.toFixed(2)).join(', ')}])`))
  // for stars past 30, with what aging gives back, against the lines with neither, three seasons out and more
  assert.ok(TESTS.aging['stars 30 and up'].slice(2).every(([n, lines, , both]) => n >= 40 && both < 0.95 * lines), JSON.stringify(TESTS.aging['stars 30 and up']))
  for (const k of ['stars 27 to 29', 'stars under 27']) assert.ok(T[k].reduce((a, v) => a + v[0] * v[3], 0) < 1.02 * T[k].reduce((a, v) => a + v[0] * v[1], 0), k)
})
test('a new deal: room to grow and the price by championships, by hand and as tested', () => {
  // 24 minutes a game, 24 years old, usage 6 points over his position, settled BPM +2, worth 20% of the cap before either step:
  // 3 years x (-.02 x .2 + 24/36 x (.003 + .002 x .6 + .005 x .4) + .001 x .7 - .002 x (.7 - .5)) = +.0013. His best season of the last three is
  // the one before this: 70% of his team's minutes to 50% now
  const man = { age: 24, lately: [{ role: 0.5 }, { role: 0.7 }, { role: 0.6 }], s: { mpg: { off: 4, mean: 20 }, usg: { off: 6 }, bp: { off: 2 } } }, row = [-0.02, 0.003, 0.002, 0.005, 0.001, -0.002], is = (x, y) => assert.ok(Math.abs(x - y) < 1e-12, `${x} ${y}`), same = (w) => w
  is(lift(0.2, man, row, same, 0.0077).worth, 0.2013); is(lift(0.2, man, row, same, 0.0077).titles, 0)
  is(lift(0.2, { ...man, age: 31 }, row, same, 0.0077).worth, 0.2)
  is(lift(0.2, man, row, (w) => 3 * w, 0.0077).titles, 0.4026)
  is(lift(0.0077, { ...man, s: { ...man.s, bp: { off: -9 } } }, row, same, 0.0077).worth, 0.0077)
  // and a start of its own: .004 a year for everyone, .01 more for a first-year man, .002 less for a second-year one, 3 years of it
  const starts = [...row, 0.004, 0.01, -0.002]
  is(lift(0.2, { ...man, exp: 5 }, starts, same, 0.0077).worth, 0.2133); is(lift(0.2, { ...man, exp: 1 }, starts, same, 0.0077).worth, 0.2433); is(lift(0.2, { ...man, exp: 2 }, starts, same, 0.0077).worth, 0.2073)
  // how far a forecast like his misses, squared: at 24 and 12 minutes a game, half way to 21, (1 + .5 x .5) x 1 + (2 + .5 x 1.5) x .5 = 2.625; at 30 and 5 minutes, .5 + 2 x 5 / 24
  const wide = [[0.25, 24, Math.sqrt(2.625)], [5 / 48, 30, Math.sqrt(0.5 + 10 / 24)]], swing = spawnSync('python3', ['-c', `import sys, json, numpy as np
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
print(json.dumps([float(F.spread(np.array([[m / 48]]), np.array([a]), [[1, 2, .5, 1.5]])[0, 0]) for m, a in ((12, 24), (5, 30))]))`], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(swing.status, 0, swing.stderr)
  wide.forEach(([m, a, want], i) => { is(miss(m, a, [1, 2, 0.5, 1.5]), want); is(JSON.parse(swing.stdout)[i], want) })
  // every season ahead, a 20-year-old in a small role is harder to call than a man of 30 in one
  LEARNED.price.spread.forEach((q, h) => { const more = miss(15 / 48, 20, q) - miss(15 / 48, 30, q); assert.ok(more > 0, `season ${h + 1}: ${more}`) })
  // the title step on the worked odds above, half titles and half wins: 6 per 100 better than average in 34 of 48 minutes is 33.25%, average in 17 minutes 4.5%, one worse in 34
  // 2.90625%. What a minute and a point cost by wins cancels out
  for (const [a, point] of [[0.17, 0.0009], [0.3, 0.0004]]) {
    const HALVES = { under: 2, titles: 0.5 }, cost = { a, point, titles: 1, free: 4 }, byWins = (minutes, level) => price({ minutes, level }, cost)
    is(crowned(byWins(34 / 48, 6), 34 / 48, ODDS, cost, 0.0077, 0, 0, HALVES), 0.3325); is(crowned(byWins(17 / 48, 0), 17 / 48, ODDS, cost, 0.0077, 0, 0, HALVES), 0.045); is(crowned(byWins(34 / 48, -1), 34 / 48, ODDS, cost, 0.0077, 0, 0, HALVES), 0.0290625); is(crowned(byWins(5 / 48, -9), 5 / 48, ODDS, cost, 0.0077, 0, 0, HALVES), 0.0077)
    // half a point for each point of usage: 4 over his position puts an average starter 2 points further up, 18%, and 4 under it 2 points down
    const carry = { ...cost, load: 0.5 }; is(crowned(byWins(34 / 48, 0), 34 / 48, ODDS, carry, 0.0077, 0, 4, HALVES), 0.18); is(crowned(byWins(34 / 48, 0), 34 / 48, ODDS, carry, 0.0077, 0, -4, HALVES), 0.045)
  }
  // shots count only as far as he makes them: 8 points of usage over his position at the average true shooting or better is 8, at a point and a half under it 4, at
  // three points under or worse nothing. Taking fewer than the average costs nothing however he shoots
  const shots = [[8, 0.02, 8], [8, 0, 8], [8, -0.015, 4], [8, -0.03, 0], [8, -0.05, 0], [-5, -0.05, 0], [-5, 0.05, 0], [0, -0.05, 0]], credit = spawnSync('python3', ['-c', `import sys, json
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
print(json.dumps(F.carried(*zip(*json.loads(sys.argv[1]))).tolist()))`, JSON.stringify(shots.map((x) => x.slice(0, 2)))], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(credit.status, 0, credit.stderr)
  shots.forEach(([usage, shoots, want], i) => { is(carries(usage, shoots), want); is(JSON.parse(credit.stdout)[i], want) })
  // what a title chance costs when nobody counts for more than his maximum: .4, .1 and .1 to share 50% of the cap at 1.25 a point, the first held to 25% (.8333 with no
  // maximum). A league that can't reach its payroll stops everything. The maximums: 25% of the cap, 30% from the eighth season, 35% from the eleventh
  const held = spawnSync('python3', ['-c', `import sys, json, numpy as np
sys.path.insert(0, 'pipeline/basketball/contract_value')
import title_price as T, forecast_fit as L
def stops():
    try: T.settle([.4, .1, .1], .5, 0, np.array([.1, .1, .1]))
    except ValueError: return True
print(json.dumps([T.settle([.4, .1, .1], .5, 0, np.array([.25, .3, .3])), T.settle([.4, .1, .1], .5), stops(), [float(x) for x in L.most_paid(np.array([0, 6, 7, 9, 10, 18]))]]))`], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(held.status, 0, held.stderr); const [top, open, stops, most] = JSON.parse(held.stdout)
  is(top, 1.25); is(open, 5 / 6); assert.equal(stops, true); assert.deepEqual(most, [0.25, 0.25, 0.3, 0.3, 0.35, 0.35])
  // a forecast misses. Odds that go up 5% a point all the way, so titles and wins say the same. Forecast right at the man any team can have, he is better half the time, by .7979 of the
  // usual miss on average, and when he turns out worse he sits: a miss of .1 points is worth 5% x .5 x .7979 x .1 = .19947%. An average starter, 4 points above that man,
  // is worth 20%, and with that miss a little less: above the average a point is a point, and under it each one also costs him credit for his minutes, all 4 of them within 1.4167.
  // In both languages, and the same on the real odds
  const line = { step: 2, curve: [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6] }, one = { a: 0, point: 1 / HUNDREDS, titles: 1, free: 4 }, half = 0.1 / Math.sqrt(2 * Math.PI)
  const tried = [[-6, 5, 0.4], [-0.5, 12, 1], [0, 34, 1.38], [5, 36, 2.28], [13, 34, 2], [-1.6, 30, 3.1], [2, 20, 0.7]], py = spawnSync('python3', ['-c', `import sys, json
sys.path.insert(0, 'pipeline/basketball/contract_value')
import title_price as T
line = {'step': 2, 'curve': [0, .1, .2, .3, .4, .5, .6]}
print(json.dumps([float(T.rise(0, 0, 4, line, .1)), float(T.rise(0, 34, 4, line, .1))] + [float(T.rise(x, m, 4, T.odds(), s, 1)) for x, m, s in json.loads(sys.argv[1])]))`, JSON.stringify(tried)], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(py.status, 0, py.stderr)
  const both = JSON.parse(py.stdout), hand = [0.05 * half, 0.2 - 0.05 * half * (4 / ((2 * 34) / 48))]
  hand.forEach((x, i) => { is(both[i], x); is(crowned(0, i * 34 / 48, line, one, -1, 0.1), x) })
  for (const [i, [x, m, off]] of tried.entries()) { const got = crowned(x, m / 48, MODEL.titles, { ...one, load: 1 }, -1, off, 1); assert.ok(Math.abs(got - both[i + 2]) < 1e-9, `${x} ${m} ${off}: ${got} ${both[i + 2]}`) }
  const real = Object.keys(FORE.players || {}).map((id) => now(+id) || now(id)).filter(Boolean)
  // nobody 27 or older gains or loses by growth
  const flat = { ...LEARNED, growth: LEARNED.growth.map(() => Array(9).fill(0)) }
  for (const b of real) if (b.age >= 27) { const f = worths(b, flat, MODEL.floor, LIKE, MODEL.titles); priced(b).forEach((x, i) => assert.equal(x.worth, f[i].worth, b.id)) }
  // aging, by hand: at a BPM 5 over his position, 1 over, and none: -.4 + 1.2 x 3 / 3 = .8 of what the years past 30 took is given back; -.4, so more
  // comes off; and never more than all of it. Worth 20% where the lines at 30 said 25%
  const old = (bp) => ({ ...man, age: 33, s: { ...man.s, bp: { off: bp } } }), back = (bp) => givenBack(old(bp), [-0.4, 1.2])
  is(back(5), 0.8); is(back(1), -0.4); is(back(12), 1)
  is(lift(0.2, old(5), row, same, 0.0077, null, 0.05, back(5)).worth, 0.24); is(lift(0.2, old(1), row, same, 0.0077, null, 0.05, back(1)).worth, 0.18)
  // and his minutes: half of a game now where the lines at 30 said 60%, .8 of that tenth back, 58%; an average man .4 of it less, 46%. From 32 on no season
  // has more of them than the one before, and nobody plays less than none
  const on = (bp, mins = [0.5, 0.52], then = [0.6, 0.66], age = 33) => staysOn({ ...old(bp), age }, mins.map((minutes) => ({ minutes, level: 1 })), then.map((minutes) => ({ minutes })), [[-0.4, 1.2], [-0.4, 1.2]]).map((x) => x.minutes)
  is(on(5)[0], 0.58); is(on(5)[1], 0.58); is(on(5, undefined, undefined, 31)[1], 0.632); is(on(1)[0], 0.46); is(on(1, [0.01, 0.01])[0], 0)
  const twoWays = spawnSync('python3', ['-c', `import sys, json, numpy as np, pandas as pd
sys.path.insert(0, 'pipeline/basketball/contract_value')
import forecast as F
b = pd.DataFrame({'age': [33., 31., 33., 33.], 'f_bp': [5., 5., 1., 1.]})
m, top = np.array([[.5, .52], [.5, .52], [.5, .52], [.01, .01]]), np.array([[.6, .66]] * 4)
print(json.dumps(F.stays_on(b, m, top, np.array([F.given_back(b, [-.4, 1.2])] * 2).T).tolist()))`], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(twoWays.status, 0, twoWays.stderr)
  JSON.parse(twoWays.stdout).forEach((v, i) => [on(5), on(5, undefined, undefined, 31), on(1), on(1, [0.01, 0.01])][i].forEach((x, j) => is(v[j], x)))
  // it earned its place: stars past 30, in minutes, closer than the lines in every season ahead, and nobody else further off
  for (const h of [1, 2, 3, 4, 5]) { const m = TESTS.minutes[h].stars_past_30; assert.ok(m.players > 100 && m.miss < m.miss_of_the_lines && Math.abs(m.under) < Math.abs(m.under_by_the_lines), JSON.stringify(m)) }
  // growth earned its place on seasons it had not seen
  const S = TESTS.titles, Y = TESTS.growth
  // worth is a contender's price, held to what wins and to a contender's payroll in the test of point.json. How far it is from what players signed for is reported, and stops nothing
  // (Adam, Dec 26, 2026, asked if these should be replaced: "Replace them for this change"): every comparison is there, with its deals counted
  for (const k of ['all', 'over_6', 'over_12', 'at_the_maximum', 'under_the_maximum']) assert.ok(S[k].deals > 50 && S[k].miss > 0 && S[k].miss_by_wins > 0 && S[k].summers >= 12, `${k} ${JSON.stringify(S[k])}`)
  for (const k of ['bad', 'middle', 'good']) assert.ok(S.eats_minutes[k].length === 3 && S.eats_minutes[k].every(Number.isFinite), JSON.stringify(S.eats_minutes))
  assert.ok(S.all.deals > 1400 && S.all.summers >= 15)
  // and among those signed before opening night, whose first salary is for a whole season
  assert.ok(S.before_opening_night.all.deals > 1100 && S.before_opening_night.all.miss > 0)
  assert.deepEqual(LEARNED.tested.titles, { from: S.from, to: S.to, all: S.all, over_6: S.over_6, at_the_maximum: S.at_the_maximum, games: S.wins['regular season'].games + S.wins.playoffs.games })
  for (const t of Object.values(Y)) for (const [n, , , , was, grown] of t) assert.ok(n >= 50 && grown < was)
  // no extra wins from a star: the number is not above zero by more than chance, in the season or in the playoffs
  for (const w of Object.values(S.wins)) assert.ok(w.games > 1000 && w.more_if_a_star - w.give_or_take <= 0, JSON.stringify(w))
  // when a regular sat, a point of his level showed. Where the man behind him was, and what usage won beyond it, are held to the price in the test of point.json
  assert.ok(S.missed.man_behind[0] > 0 && S.missed.for_a_point[0] - S.missed.for_a_point[1] > 0.5, JSON.stringify(S.missed))
})
test('a new deal: minutes gained in the playoffs, worked out again and by hand', () => {
  // every player, every playoffs: seconds on the floor in his playoff games against his last 41 regular-season games for that team
  const S = PLAYOFFS.seasons, from = path.join(ROOT, 'public', 'bcs', 'data', 'rotation')
  assert.equal(Object.keys(S).length, +LEARNED.last_finished.slice(0, 4) - 2001, 'run forecast_fit.py playoffs for the season that finished')
  for (const y in S) {
    const t = JSON.parse(gunzipSync(readFileSync(path.join(from, `${y}-${String((+y + 1) % 100).padStart(2, '0')}` + '.json.gz')))), at = (k) => t.columns.indexOf(k), men = new Map()
    for (const r of t.rows) {
      const kind = r[at('kind')], who = `${r[at('pid')]} ${r[at('team')]}`
      if (kind !== 'RS' && kind !== 'PO') continue
      if (!men.has(who)) men.set(who, { RS: [], PO: [] })
      men.get(who)[kind].push([r[at('date')], r[at('intervals')].reduce((s, [a, b]) => s + b - a, 0)])
    }
    let n = 0
    for (const [who, { RS, PO }] of men) {
      const id = who.split(' ')[0], last = RS.sort((a, b) => (a[0] < b[0] ? 1 : -1)).slice(0, 41), mean = (a) => a.reduce((s, x) => s + x[1], 0) / a.length / 60
      if (!/^\d+$/.test(id) || PO.length < 4 || last.length < 20) continue
      n++
      assert.ok(Math.abs((mean(PO) - mean(last)) * Math.min(PO.length / 15, 1) - S[y][id]) < 0.0051, `${y} ${who}: ${S[y][id]}`)
    }
    assert.equal(n, Object.keys(S[y]).length, y)
  }
  // +3, +2 and -1 in his last three: (3 + .7 x 2 - .49) / 3. Before this season's playoffs are played, last season's is the latest
  const H = history({ players: () => [], values: () => new Map(), posOf: () => 'Guard', last: 1995, live: 2026, playoffs: { 2025: { 7: 3 }, 2024: { 7: 2 }, 2023: { 7: -1 }, 2022: { 7: 9 } } })
  for (const y of [2025, 2026]) assert.ok(Math.abs(H.po(7, y) - 3.91 / 3) < 1e-9, y)
  assert.equal(H.po(8, 2025), 0, 'never in the playoffs: no change, not a mark against him')
  // more minutes there never lowers a forecast of minutes, at any age, by more than a hair (3 more a game: a tenth of a minute)
  for (const h of LEARNED.ahead) assert.ok(h.minutes.by.po > 0 && h.minutes.by.po + Math.min(0, h.minutes.by.young_po) >= -0.001, JSON.stringify([h.minutes.by.po, h.minutes.by.young_po]))
})
test('a new deal: low samples are marked, and what became of young regulars who lost a season', () => {
  const F = { players: { 1: { own: 49 }, 2: { own: 50 }, 3: {} } }
  assert.deepEqual([1, 2, 3, 4].map((id) => SP.thin(F, id)), [true, false, false, false])
  assert.equal(SP.thin(null, 1), false)
  const b = (o) => ({ age: 25, lately: [{ gs: 0.2, mp: 30, in: 1 }, { gs: 0.9, mp: 33, in: 1 }, { gs: 0, mp: 0, in: 0 }], ...o })
  assert.deepEqual([lostOne(b(), 1), lostOne(b({ age: 28 }), 1), lostOne(b(), -1)], [true, false, false])
  assert.ok(LEARNED.lost.length >= 2 && LEARNED.lost.every(([n, , e]) => n >= 40 && e > 0))
  if (!FORE.wait) assert.deepEqual([FORE.lost, FORE.moves], [LEARNED.lost, LEARNED.moves])
  // a new team against his own: said only while it is below zero by more than chance, over all of them and in both halves
  const V = TESTS.moves, holds = [V, ...V.halves].every((v) => v.new > 100 && v.own > 100 && v.gap + v.give_or_take < 0)
  assert.deepEqual(LEARNED.moves, holds ? V : null, JSON.stringify(V))
  assert.equal(V.new, V.halves[0].new + V.halves[1].new)
})
/* Each team's title chance this season, and what each man adds to it (own_title.py, own.json; savant-paid.js homeTitles). */
const HOME = existsSync(path.join(PUB, 'contract-value', 'own.json')) ? json('contract-value', 'own.json') : null
const OWNED = () => { const S = season(NOW); SP.homeTitles(S, HOME); return S }
const noTitles = (t) => { if (HOME.wait || HOME.over) { t.skip(HOME.wait || 'the regular season is over'); return true } }
test('own title gate: every team, played out again on other random numbers', async (t) => {
  if (noTitles(t)) return
  const two = await new Promise((ok, no) => execFile('python3', [path.join(ROOT, 'tools/savant-paid/own.py')], { maxBuffer: 1 << 24 }, (e, out, err) => (e ? no(new Error(err || e.message)) : ok(JSON.parse(out)))))
  const teams = Object.entries(HOME.teams), bad = []
  // luck alone moves the gap between two runs of this size by up to .47 of a point at even odds, one standard deviation: four of them, and a little for a team at zero
  const far = (p, q) => Math.abs(p - q) > 0.001 + 4 * Math.sqrt((p * (1 - p)) / HOME.runs + (q * (1 - q)) / two.runs)
  assert.equal(teams.length, 30)
  for (const [k, x] of teams) {
    if (far(x.odds, two.teams[k][0])) bad.push(`${k} ${x.odds} against ${two.teams[k][0]}`)
    if (Math.abs(x.good - two.teams[k][1]) > 0.02) bad.push(`${k} is ${x.good} points a game against ${two.teams[k][1]}`)
  }
  for (const [k, v] of Object.entries(two.without)) { const [team, less] = k.split(' '), p = HOME.teams[team].without[''][(+less - HOME.from) / HOME.step]; if (far(p, v)) bad.push(`${team} with ${less} points taken away ${p} against ${v}`) }
  for (const [k, [id, game, next, left]] of Object.entries(two.first)) {
    const f = HOME.teams[k].first; if (!f) { bad.push(`${k}: no best man`); continue }
    if (f.id !== id || Math.abs(f.game - game) > 0.002 || Math.abs(f.next - next) > 0.002) bad.push(`${k}'s best man is ${f.id} at ${f.game} over ${f.next}, against ${id} at ${game} over ${next}`)
    const p = Object.values(f.without)[0][(4 - HOME.from) / HOME.step]; if (left != null && !HOME.back[id] && far(p, left)) bad.push(`${k} with 4 points of its best man's gone ${p} against ${left}`)
  }
  assert.deepEqual(bad, [])
  assert.deepEqual(HOME.new, two.new, 'who his team\'s chance doesn\'t count yet')
})
test('own title gate: the chances add to one, less is never better, and each man reads his own team', async (t) => {
  if (noTitles(t)) return
  const S = OWNED(), two = await twice(NOW), at = -HOME.from / HOME.step, near = (a, b) => (a == null || b == null ? a == null && b == null : Math.abs(a - b) < 1e-7)
  assert.equal(HOME.season, NOW)
  if (process.env.SAVANT_GATE) assert.equal(HOME.through, JSON.parse(gunzipSync(readFileSync(path.join(PUB, 'bcs', 'data', 'games', NOW + '.json.gz')))).rows.map((r) => r).reduce((m, r) => { const d = r.find((x) => /^\d{4}-\d\d-\d\d$/.test(x)); return d > m ? d : m }, ''), 'not made from the latest games')
  assert.ok(Math.abs(Object.values(HOME.teams).reduce((a, x) => a + x.odds, 0) - 1) < 1e-3)
  for (const [k, x] of Object.entries(HOME.teams)) for (const [day, c] of [...Object.entries(x.without), ...Object.entries(x.first.without)]) {
    assert.equal(c.length, 11, k); assert.ok(Math.abs(c[at] - x.odds) < 1e-9, `${k} ${day}: nothing taken away is the team as it is`)
    c.forEach((v, i) => assert.ok(v >= 0 && v <= 1 && (!i || v <= c[i - 1] + 1e-9), `${k} ${day}: a better chance with less`))
  }
  // losing the best man costs at least as much as losing the same points off the bench (luck of the runs aside)
  for (const [k, x] of Object.entries(HOME.teams)) if (x.first.without['']) x.first.without[''].forEach((v, i) => assert.ok(v <= x.without[''][i] + 0.004, `${k}: ${v} without its best man, ${x.without[''][i]} without as much from the others`))
  let n = 0
  for (const r of S.all) {
    const o = r.home, w = two.home[r.id]
    assert.equal(!!o, !!w, `${r.id} on one side only`)
    if (!o) continue
    n++
    if (o.gone) { assert.ok(w[0] === null && near(o.now, w[3]), r.id); continue }
    assert.ok([o.odds, o.lo, o.hi, o.now].every((x, i) => near(x, w[i])) && (o.rank ?? null) === w[4], `${r.id}: ${[o.odds, o.lo, o.hi, o.now, o.rank]} against ${w}`)
    assert.ok(o.lo <= o.odds + 1e-9 && o.odds <= o.hi + 1e-9 && o.odds <= o.now + 1e-9 && o.without >= 0, `${r.id}: outside his range, or more than his team has`)
  }
  assert.ok(n > 300, `${n} players`)
})
test('his own team, by hand', () => {
  // 3 points a game over 36 minutes: .87 x 3 + .71 x 36 / 48 = 3.1425 taken away, a bit over halfway from 2 to 4
  const H = { season: 'x', from: -4, step: 2, game: 0.87, minutes: 0.71, back: { b: '2027-02-01', c: null }, teams: { AAA: { odds: 0.3, without: { '': [0.6, 0.45, 0.3, 0.2, 0.1, 0.05, 0.02, 0.01, 0, 0, 0], '2027-02-01': [0.5, 0.4, 0.3, 0.25, 0.2, 0.15, 0.1, 0.05, 0, 0, 0] } } } }
  const man = (id, game, extra) => ({ id, p: { team: 'AAA' }, level: { game, minutes: 36, lo: game - 1, hi: game + 1, rank: 1 }, ...extra }), all = [man('a', 3), man('b', 3), man('c', 3), man('d', -2), man('e', 3, { level: null }), man('f', 1, { p: { team: 'BBB' } })]
  const S = { season: 'x', all }; SP.homeTitles(S, H)
  const [a, b, c, d, e, f] = all.map((r) => r.home), near = (x, y) => assert.ok(Math.abs(x - y) < 1e-9, `${x} against ${y}`)
  near(a.without, 0.2 - 0.1 * 0.57125); near(a.odds, 0.3 - a.without); near(b.without, 0.25 - 0.05 * 0.57125); assert.equal(b.back, '2027-02-01')
  // out for the season: nothing is his. A man worse than who would play for him: the team is better without him
  assert.deepEqual([c.gone, c.odds, c.now, c.rank], [true, 0, 0.3, undefined]); near(d.odds, 0.3 - (0.3 + 0.15 * (1.74 - 0.5325) / 2)); assert.equal(e, null); assert.equal(f, null)
  assert.deepEqual([a.rank, b.rank, d.rank, a.of], [1, 2, 3, 3])
  // the best man reads his own line, and nobody else does
  { const first = { id: 'a', game: 3, next: 1, without: { '': [0.6, 0.45, 0.3, 0.1, 0.05, 0.02, 0, 0, 0, 0, 0] } }, T = { season: 'x', all: [man('a', 3), man('g', 3)] }; SP.homeTitles(T, { ...H, teams: { AAA: { ...H.teams.AAA, first } } })
    near(T.all[0].home.without, 0.1 - 0.05 * 0.57125); near(T.all[1].home.without, 0.2 - 0.1 * 0.57125) }
  // nobody counts him there yet: no share of his. Once the card's team is another, he is read again
  { const T = { season: 'x', all: [man('a', 3), man('b', 3)] }; SP.homeTitles(T, { ...H, new: { a: 'AAA', b: 'BBB' } }); assert.equal(T.all[0].home, null); near(T.all[1].home.now, 0.3); assert.equal(T.all[1].home.of, 1) }
  for (const bad of [null, { season: 'x', hold: 'no' }, { ...H, season: 'y' }]) { const T = { season: 'x', all: [man('a', 3)] }; SP.homeTitles(T, bad); assert.equal(T.all[0].home, null) }
})
test('own_title.py by hand: who is missed, who is out, a schedule cut short, and a season with one team left standing', () => {
  const code = `import sys, json, datetime as dt
sys.path.insert(0, 'pipeline/basketball/contract_value')
import own_title as O
import numpy as np
# A beats B by 10 at home, then by 4 on the road: 7 a game better than B, 3 for the home floor
g = [('2026-11-01', 'A', 'B', 10, False, '1'), ('2026-11-03', 'B', 'A', -4, False, '2')]
m = O.margins(g); print(json.dumps([round(m['A'], 2), round(m['B'], 2)]))
print(json.dumps(round(O.missed_for(4, [320, 10, '']), 6)))                      # 32 minutes: (.87 x 4 + .71) x 32 / 48
# twenty games: one man played them all, one missed the first ten and is back, one is on tonight's list until March
days = [str(dt.date(2026, 11, 1) + dt.timedelta(2 * n)) for n in range(20)]
g = [(d, *('AB' if n % 2 else 'BA'), 0, False, str(n)) for n, d in enumerate(days)]
men = {'A': {1: [600.0, 20, days[-1]], 2: [300.0, 10, days[-1]], 3: [300.0, 10, days[9]]}, 'B': {4: [600.0, 20, days[-1]]}}
# B623: 1 went from A to B yesterday, 2 has one game for B, 5 has none for anybody, 6 is on no team we know
two = {**men, 'B': {**men['B'], 2: [30.0, 1, days[-1]]}}; card = {1: 'B', 2: 'B', 3: 'A', 4: 'B', 5: 'A', 6: 'C'}; gone, came, new = O.moves(two, card)
print(json.dumps([sorted(gone['A']), sorted(came['B']), came['B'][1][:2], new]))
v = {1: 4, 2: 4, 3: 4, 4: 0}; none = {i: 0 for i in v}; one = {1: 'B', 2: 'A', 3: 'A', 4: 'B'}; gone, came, _ = O.moves(men, one); was, now = O.strengths(g, men, v, none, {})[0], O.strengths(g, men, v, none, {}, gone, came)[0]
c = 20 / 42 * O.missed_for(4, men['A'][1]); print(json.dumps([round(now['B'] - was['B'] - c, 9), round(now['A'] - was['A'] + c, 9)]))      # he played all 20 for A: it loses all he brings, B gains it
print(json.dumps([O.leaders(g, men, {1: 9, 2: 4}, {}, '2027-04-20', gone, came)[t][0][1] for t in 'AB']))
hurt = O.strengths(g, men, v, none, {1: '2027-03-01'}, gone, came); print(json.dumps([round(hurt[0]['B'] - was['B'] - c / 2, 9), hurt[1]['B'][0][0], round(hurt[1]['B'][0][1] - c, 9)]))      # out until March: B waits for him; A has lost him either way
s, due = O.strengths(g, men, {1: 0, 2: 4, 3: 4, 4: 0}, {1: 0, 2: 0, 3: 0, 4: 0}, {3: '2027-03-01'})
cost, w = O.missed_for(4, [300.0, 10, '']), 20 / 42
print(json.dumps([round(s['A'] - s['B'] - (w * cost * .5 - w * cost * .5), 9), due['A'][0][0], round(due['A'][0][1] - w * cost, 9)]))
# a team 40 points better than everybody wins every title, and not one once 80 are taken away
teams = sorted(O.EAST) + ['W%02d' % n for n in range(15)]
left = [('2027-04-01', teams[n], teams[29 - n], False) for n in range(15)]
S = O.Season(teams, {t: 60 if t == 'BOS' else 40 for t in teams}, left, {t: 40.0 * (t == 'BOS') for t in teams}, off=0, runs=2000)
p = S.without('BOS', 0); q = S.without('BOS', 80)
print(json.dumps([round(float(p[S.k['BOS']]), 3), float(q[S.k['BOS']]), round(float(p.sum()), 6), round(float(q.sum()), 6)]))
# two level teams, one led by a man worth 9 a game: in the playoffs that is .6 x 9 more; take him away and the next man, worth 2, leads
best = {t: (9.0, 2.0) if t == 'BOS' else (2.0, 2.0) for t in teams}
S = O.Season(teams, {t: 40 for t in teams}, left, {t: 0.0 for t in teams}, off=0, runs=4000, best=best); k = S.k['BOS']; seen = []
real = S.playoffs; S.playoffs = lambda rank, true: (seen.append(true[0].copy()), real(rank, true))[1]
S.without('BOS', 0); S.without('BOS', 9, first=True); S.without('BOS', 9); o = S.k['NYK']
print(json.dumps([round(float(v[k] - v[o]), 4) for v in seen]))        # .6 x 7; then -.8 x 9 and no lead; then his points gone and his lead kept
# known for 9 a game, he brings 3 now: with those 3 gone, all 7 of his lead are
S = O.Season(teams, {t: 40 for t in teams}, left, {t: 0.0 for t in teams}, off=0, runs=4000, best={**best, 'BOS': (9.0, 2.0, 3.0)}); real2 = S.playoffs; seen = []; S.playoffs = lambda rank, true: (seen.append(true[0].copy()), real2(rank, true))[1]
S.without('BOS', 3, first=True); print(json.dumps([round(float(seen[0][k] - seen[0][o]), 4)]))
# B685: what he was known for before the season, last season's rating first and the one before it for a man who missed all of that
was = O.rated; O.rated = lambda q: {2025: {1: 2.0}, 2024: {1: 9.0, 7: 3.0}, 2026: {1: -5.0, 7: -5.0, 8: 1.0}}[q]; print(json.dumps(O.reputation(2026))); O.rated = was
top = O.leaders(g, men, {1: 0, 2: 4, 3: 9, 4: 0}, {3: '2027-03-01'}, '2027-04-20')['A']; late = O.leaders(g, men, {1: 0, 2: 4, 3: 9, 4: 0}, {3: '2027-05-01'}, '2027-04-20')['A']
print(json.dumps([top[0][1], top[1][1], late[0][1], late[1][1]]))
print(json.dumps([round(O.strengths([('2026-11-01', 'A', 'B', m, False, '1'), ('2026-11-03', 'B', 'A', -m, False, '2')] * 2, {t: {i: [120.0, 4, '2026-11-03']} for t, i in (('A', 1), ('B', 2))}, {}, {1: 0, 2: 0})[0]['A'], 2) for m in (20, 25, 60)]))
# ESPN out of reach: last week's schedule less what has been played stands; one that is short a game does not
def broken(*a): raise OSError('no list')
O.fetch_schedule = broken
y = int(O.F.load('public', 'savant-current.json')['seasons'][0][:4]); real = O.played(y)
n = len(O.schedule(y, real, again=True)); print(json.dumps(n + len(real)))
try: O.schedule(y, real[1:]); print(json.dumps('took it'))
except ValueError as e: print(json.dumps(str(e)[:46]))`
  const r = spawnSync('python3', ['-c', code], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr)
  const got = r.stdout.trim().split('\n').filter((x) => /^[[{\d"]/.test(x)).map((x) => JSON.parse(x))
  assert.deepEqual(got, [[3.5, -3.5], 2.793333, [[1, 2], [1, 2], [600, 20], { 5: 'A', 6: 'C' }], [0, 0], [2, 1], [0, '2027-03-01', 0], [0, '2027-03-01', 0], [1, 0, 1, 1], [4.2, -7.2, -3], [-2.4], { 1: 2, 7: 3 }, [3, 2, 2, 1], [1.54, 1.92, 1.92], 1230, 'the schedule does not give every team 82 games'])
})
/* Two stretches of one game, 720 to 600 and 600 to 480 on the clock; home man 5 gives way to 6. From mid-range home man 1 goes 3 for 4 in the first, the last on
   the very second of the change, and 2 goes 0 for 2 in the second: the league shoots 50%, 1 is (3 + 30) / 64 = .5156, 2 is 30 / 62 = .4839. How often each shoots,
   over 200 possessions at the least: .022, .012 and .007 for the other three, so either five usually make .50273. Luck: 2 x (3 - 4 x .50273) = +1.98, then 2 x (0 -
   2 x .50273) = -2.01. In the paint road man 11 goes 2 for 2 in the first and 12 goes 0 for 2 in the second, 50% again, evenly spread: +2 and -2. A dunk counts nowhere. */
test('luck on twos away from the rim, by hand, by both counts, and the nightly pass', () => {
  const line = { gid: 'e1', nba_gid: 'n1', period: 1, away5: [11, 12, 13, 14, 15], poss_home: 10, poss_away: 10 }, table = (rows) => ({ columns: Object.keys(rows[0]), rows: rows.map((r) => Object.values(r)) })
  const stints = table([{ ...line, start: 720, end: 600, home5: [1, 2, 3, 4, 5] }, { ...line, start: 600, end: 480, home5: [1, 2, 3, 4, 6] }]), games = table([{ gid: 'e1', type: 'RS' }])
  const shot = (player_id, home, zone, seconds_left, made) => ({ game_id: 'e1', period: 1, player_id, home, zone, seconds_left, made }), mid = 'Mid-Range', paint = 'In The Paint (Non-RA)'
  const shots = table([shot(1, 1, mid, 700, 1), shot(1, 1, mid, 650, 1), shot(1, 1, mid, 640, 0), shot(1, 1, mid, 600, 1), shot(2, 1, mid, 550, 0), shot(2, 1, mid, 500, 0), shot(11, 0, paint, 690, 1), shot(11, 0, paint, 610, 1), shot(12, 0, paint, 590, 0), shot(12, 0, paint, 480, 0), shot(3, 1, 'Restricted Area', 630, 1)])
  const want = { 1: [-0.03, 0], 5: [1.98, 2], 6: [-2.01, -2], 11: [0, -0.03] }, dir = fs.mkdtempSync(path.join(os.tmpdir(), 'twos-')), put = (f, x) => { fs.mkdirSync(path.dirname(path.join(dir, f)), { recursive: true }); fs.writeFileSync(path.join(dir, f), gzipSync(JSON.stringify(x))) }
  const near = (got) => { for (const i in want) want[i].forEach((v, k) => assert.ok(Math.abs(got.men[i][k] - v) < 0.0051, `${i}: ${got.men[i]}`)); assert.ok(Math.abs(got.home + 0.03) < 0.0051 && Math.abs(got.all + 0.03) < 0.0051, `${got.home} ${got.all}`) }
  near(recount(stints, games, shots))
  put('stints.json.gz', stints); put('games.json.gz', games); put('nba/shots/2026-27.json.gz', shots)
  const code = `
import sys, json, os; sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'pipeline', 'basketball', 'contract_value'))})
import gzip, twos as T
d = ${JSON.stringify(dir)}; T.NOW, T.DONE = os.path.join(d, 'now.json'), os.path.join(d, 'done.json'); T.tables = lambda y: [os.path.join(d, k + '.json.gz') for k in ('stints', 'games')]
T.save(T.DONE, {'2024-25': {'men': {}, 'shots': 1}}); T.save(T.NOW, {'2025-26': {'men': {}, 'shots': 9}})
print(json.dumps([T.tonight(os.path.join(d, 'nothing')), T.tonight(d), sorted(json.load(open(T.DONE))['seasons']), json.load(open(T.NOW))['seasons']]))
f = os.path.join(d, 'nba', 'shots', '2026-27.json.gz'); t = json.load(gzip.open(f)); kept = open(T.NOW).read()
def refused(rows):
    json.dump({**t, 'rows': rows}, gzip.open(f, 'wt'))
    try: T.tonight(d); return 'taken'
    except ValueError as e: return str(e)
clock = t['columns'].index('seconds_left')
print(json.dumps([refused(t['rows'][:5]), refused([[*r[:clock], 100, *r[clock + 1:]] for r in t['rows']]), open(T.NOW).read() == kept]))`
  const p = spawnSync('python3', ['-c', code], { encoding: 'utf8' }); assert.equal(p.status, 0, p.stderr)
  const [[none, took, done, now], bad] = p.stdout.trim().split('\n').map((x) => JSON.parse(x)); fs.rmSync(dir, { recursive: true })
  assert.deepEqual([none, took, done, Object.keys(now)], [false, true, ['2024-25', '2025-26'], ['2026-27']], 'a new season: the last one is finished')
  near(now['2026-27']); assert.deepEqual([now['2026-27'].shots, now['2026-27'].placed, now['2026-27'].games], [10, 10, 1])
  assert.deepEqual(bad, ['5 shots tonight, 10 last time', '2026-27: 0 of 10 shots found their stretch of play', true], 'a cut table and one that does not fit are refused, and the count on file stands')
})
/* Where the nightly job leaves its tables is where this tab looks for them (until Dec 24, 2026 it looked for a name only the published copies have, so the season's injuries would have stopped the day it went live). */
test('tonight\'s Data Room files are read where they are written', () => {
  const nba = text('pipeline', 'dataroom', 'nba.py'), run = text('pipeline', 'basketball', 'cloud_run.sh'), py = (f) => text('pipeline', 'basketball', 'contract_value', f)
  for (const t of ['player_games', 'shots']) assert.ok(nba.includes(`os.path.join(out or OUT_HOSTED, 'nba', '${t}', f'{season}.json.gz')`), t)
  assert.ok(py('injuries.py').includes('os.path.join(folder, "nba", table, "????-??.json.gz")') && py('injuries.py').includes('hosted(folder, "player_games")') && py('twos.py').includes('J.hosted(folder, "shots")'))
  // B667: the ratings read the coaching pass's lineups, so they are worked out after it has written them (or main's are back), and committed after that
  const order = ['coaching/refresh_live.py', 'git clean -fdq public/bcs 2>', 'contract_value/gate.py || true', 'public/contract-value/court', 'dr_begin "$MSG"'].map((x) => run.indexOf(x))
  assert.ok(order.every((x, i) => x > (order[i - 1] ?? 0)), `the Value tab is built on the lineups before tonight's: ${order}`)
  assert.equal(run.split('contract_value/gate.py || true').length, 2)
  assert.ok(/export DATAROOM_HOSTED=/.test(run) && run.indexOf('cloud_refresh.py') < run.indexOf('contract_value/gate.py'))
  assert.ok(/git add [^\n]*(\\\n[^\n]*)*contract_value\/twos\.json[^\n]*contract_value\/twos_now\.json/.test(run)); assert.match(py('gate.py'), /twos\.tonight\(\)/)
})
/* Two centers on 300 shots each, opponents 4 points of FG% under their usual against A and 2 over against B, who had 600 at 4 under the year before, at half:
   600 in all at -1. The average center is at (300 x -4 + 600 x -1) / 900 = -2. A is 2 better on 300 against 300 of doubt, +1; B 1 worse on 600, -2/3. A guard gets nothing. */
test('shots defended, for centers, by hand', () => {
  const code = `
import sys, json; sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'pipeline', 'basketball', 'contract_value'))})
import mix, pandas as pd
mix.everyone = lambda: pd.DataFrame({'id': [1, 2, 3, 4], 'y': 2025, 'pos': ['Center', 'Center', 'Guard', 'Center']})
mix.shots_at = lambda s: {'2025-26': {1: (-4.0, 300), 2: (2.0, 300), 3: (-9.0, 900)}, '2024-25': {2: (-4.0, 600)}}.get(s, {})
print(json.dumps([mix.saved(2025), mix.saved(2025, (1.0,)), mix.saved(2010)]))`
  const p = spawnSync('python3', ['-c', code], { encoding: 'utf8' }); assert.equal(p.status, 0, p.stderr)
  const [three, one, none] = JSON.parse(p.stdout), near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} against ${b}`)
  near(three[1], 1); near(three[2], -2 / 3); near(one[1], 1.5); near(one[2], -1.5); assert.deepEqual([Object.keys(three), none], [['1', '2'], {}])
})
test('gate: luck on twos away from the rim: tonight\'s shots counted again, and none missing', () => {
  const file = (f) => JSON.parse(text('pipeline', 'basketball', 'contract_value', f)).seasons, done = file('twos.json'), now = file('twos_now.json'), all = { ...done, ...now }, close = (a, b, say) => assert.ok(Math.abs(a - b) < 3, `${say}: ${a} against ${b}`)
  for (const [s, t] of Object.entries(all)) {       // five men a side: every stretch is in each sum five times
    assert.ok(t.placed >= 0.98 * t.shots && t.shots > (now[s] ? 0 : 50000), `${s}: ${t.placed} of ${t.shots}`)
    for (const k of [0, 1]) close(Object.values(t.men).reduce((a, v) => a + v[k], 0), 5 * t.all, `${s} side ${k}`)
  }
  assert.deepEqual(Object.keys(all).sort(), Array.from({ length: +NOW.slice(0, 4) - 2002 }, (_, i) => `${2003 + i}-${String((2004 + i) % 100).padStart(2, '0')}`))
  const at = (k) => JSON.parse(gunzipSync(fs.readFileSync(path.join(ROOT, 'public', 'bcs', 'data', k, NOW + '.json.gz')))), stints = at('stints'), gid = stints.columns.indexOf('gid')
  const played = new Set(stints.rows.map((r) => r[gid])).size, hosted = process.env.DATAROOM_HOSTED && path.join(process.env.DATAROOM_HOSTED, 'nba', 'shots', NOW + '.json.gz')
  assert.ok(played - now[NOW].games <= 45, `${played} games on file, the luck on twos has ${now[NOW].games}: twos.py has not kept up`)
  if (hosted && fs.existsSync(hosted)) { const { men, most } = apart(NOW, hosted, now[NOW]); assert.ok(men > 300 && most < 0.02, `the two counts are ${most} points apart`) }
})
test('free throws are expected of the man who is fouled, not a fifth from each of the five (B611)', () => {
  // by hand: four .800 shooters there once per 100 and a .500 shooter there 12 times: (4 x .8 + 12 x .5) / 16 = .575. A fifth each would say .74, and call his own misses bad luck.
  // On the floor: the poor shooters who are fouled most, 2023-24 to 2025-26, must not make their lineups look unlucky at the line. Shared evenly they looked half a point per 100 unlucky, Giannis 1.7.
  const code = `import sys, json, gzip, os, collections
sys.path[:0] = ['pipeline/basketball/contract_value', 'tools/savant-paid']
import mix, lineups
men = [(0, .8, 2, 1)] * 4 + [(0, .5, 2, 12)]
out, F = [mix.line(men), lineups.fouled(men)], mix.F
for y in (2023, 2024, 2025):
    at = [json.load(gzip.open(os.path.join(F.ROOT, 'public', 'bcs', 'data', k, F.season(y) + '.json.gz'), 'rt')) for k in ('stints', 'games')]
    rows, games = ([dict(zip(t['columns'], r)) for r in t['rows']] for t in at)
    regular = {g['gid'] for g in games if g['type'] == 'RS'}
    m = {i: (0, .75 if v[4] is None else v[4] / 100, 0, max(100 * v[8] / mix.seen()[i, y][0], .5)) for i, v in mix.book()[y].items() if (i, y) in mix.seen()}
    n, luck, even = collections.Counter(), collections.Counter(), collections.Counter()
    for r in rows:
        for s, u in (('h', 'home'), ('a', 'away')):
            if r['gid'] in regular and len(r[u + '5'] or []) == 5 and r[s + '_fta']:
                on = [m.get(i, (0, .75, 0, .5)) for i in r[u + '5']]
                for i in r[u + '5']:
                    luck[i] += r[s + '_ftm'] - mix.line(on) * r[s + '_fta']; even[i] += r[s + '_ftm'] - sum(q[1] for q in on) / 5 * r[s + '_fta']
    for i, q in m.items():
        p = mix.seen()[i, y][0]
        if p >= 1500 and q[1] < .7 and q[3] >= 7: out.append([y, i, 100 * luck[i] / p, 100 * even[i] / p])
print(json.dumps(out))`
  const r = spawnSync('python3', ['-c', code], { cwd: ROOT, encoding: 'utf8' }); assert.equal(r.status, 0, r.stderr)
  const [one, two, ...men] = JSON.parse(r.stdout), mean = (k) => men.reduce((a, m) => a + m[k], 0) / men.length
  assert.ok(Math.abs(one - 0.575) < 1e-12 && Math.abs(two - 0.575) < 1e-12, `${one} ${two}`)
  assert.ok(men.length >= 6 && men.some((m) => m[1] === 203507), `${men.length} men`)
  assert.ok(Math.abs(mean(2)) < 0.25 && mean(3) < mean(2) - 0.3, `on average ${mean(2)} by who is fouled, ${mean(3)} shared evenly`)
})
test('the title chance on the page is the one that was tested: both read the best man\'s credit off the same rating (B685)', () => {
  // until Jan 1, 2027 the page read this season's rating there and the tests last season's, so the tests said nothing about what the page did
  const py = text('pipeline', 'basketball', 'contract_value', 'own_title.py'), body = (f) => py.match(new RegExp(`^def ${f}\\([\\s\\S]*?(?=\\n\\n\\n)`, 'm'))[0]
  for (const f of ['tonight', 'case']) {
    assert.match(body(f), /\bknown\b[^\n]* = [^\n]*\breputation\(y\)/, `${f}() does not read reputation(y)`)
    const calls = [...body(f).matchAll(/leaders\((\w+), (\w+), (\w+)/g)]; assert.equal(calls.length, 1, f); assert.equal(calls[0][3], 'known', `${f}() gives the credit by ${calls[0][3]}`)
  }
  assert.doesNotMatch(body('reputation'), /rated\(y\)/)
})
test('own_title.py: tonight\'s ratings are read the way the nightly job reads them', () => {
  // one season of lineups in place of six, so it takes seconds: the road is the same one
  const code = `import sys, json
sys.path.insert(0, 'pipeline/basketball/contract_value')
import own_title as O
import mix, numpy as np
y = int(O.F.load('public', 'savant-current.json')['seasons'][0][:4]) - 1; five = mix.five
mix.five = lambda q: five(q) if q == y else None
got = O.rated(y); v = np.array(list(got.values()), float)
print(json.dumps([len(got), bool(np.isfinite(v).all()), float(np.abs(v).max())]))`
  const r = spawnSync('python3', ['-c', code], { cwd: ROOT, encoding: 'utf8' })
  assert.equal(r.status, 0, r.stderr)
  const [n, whole, most] = JSON.parse(r.stdout.trim().split('\n').pop())
  assert.ok(n > 450 && whole && most > 4 && most < 20, JSON.stringify([n, whole, most]))
})
test('title chances on past seasons: what is said of them is what was measured', () => {
  const T = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'own_tests.json')), a = T.after_28_games, b = a.off['2.5']
  assert.ok(a.seasons >= 20 && b.log_score < 2.2, 'no better than half of what a coin toss among thirty scores')
  assert.ok(Math.abs(b.favorites_won - b.favorites_expected) < 4 && b.wins_in_80_range > 0.65)
  assert.equal(T.champions.length, a.seasons)
  // how far off a team really is, by three yardsticks: the setting is what 600 team-seasons say, it calls 300 playoff series better than less of it, and the favorites win about as often as said
  const off = +text('pipeline', 'basketball', 'contract_value', 'own_title.py').match(/^OFF = ([\d.]+)/m)[1]
  for (const x of [T.after_28_games, T.after_55_games]) {
    assert.ok(x.teams.n > 500 && Math.abs(x.teams.off - off) < 0.15, `teams were off by ${x.teams.off}, not ${off}`)
    // the two changes of Dec 27 2026 (a rout counted as 25, the best man counted again in the playoffs) against the way it was: series, conference winners, wins
    const was = x.off.plain, now = x.off[off.toFixed(1)]
    assert.ok(x.series.n > 250 && x.series.log_loss[off.toFixed(1)] < x.series.log_loss.plain - 0.005 && now.conferences.n >= 38 && now.conferences.log_score < was.conferences.log_score - 0.05 && now.wins_miss <= was.wins_miss + 0.005)
    assert.ok(now.log_score < was.log_score + 0.04, 'champions, too few to settle it, are called no worse than luck allows')
    assert.ok(Math.abs(x.series.favorites_said - x.series.favorites_won) < 0.05)
  }
})
test('a new deal: every first-year player drafted has his slot on file', () => {
  const rookies = NOWFILE.data[NOW].players.filter((p) => !OLD.seasons.some((s) => OLD.data[s].players.some((q) => q.id === p.id)))
  const have = rookies.filter((p) => PICKS[p.id]).length
  assert.ok(rookies.length < 20 || have >= 35, `${have} of ${rookies.length} rookies have a draft slot: run forecast_fit.py draft`)
})

test('title_price.py, for GM Savant: one man, one season, the same worth as the page', () => {
  const code = `
import sys, json; sys.path.insert(0, ${JSON.stringify(path.join(ROOT, 'pipeline', 'basketball', 'contract_value'))})
import title_price as T
print(json.dumps([T.share(*a) for a in json.load(sys.stdin)]))`
  const list = [], want = []
  for (const s of ['2025-26', '2024-25', '2019-20', '2008-09']) for (const r of season(s).all) if (r.level && r.games82 >= 20.5) { list.push([s, (r.level.game * 48) / r.level.minutes, r.level.minutes, r.games82, null, 0, r.load / MODEL.free.load]); want.push(r.worth) }
  const p = spawnSync('python3', ['-c', code], { encoding: 'utf8', input: JSON.stringify(list), maxBuffer: 1 << 26 }); assert.equal(p.status, 0, p.stderr)
  const got = JSON.parse(p.stdout), bad = got.map((x, i) => [x, want[i], list[i]]).filter(([x, w]) => Math.abs(x - w) > 2e-6)
  assert.ok(got.length > 1200, `${got.length}`); assert.deepEqual(bad.slice(0, 5), [], `${bad.length} differ`)
  const file = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'title_price.json'))
  assert.deepEqual(Object.keys(file.seasons), Object.keys(MODEL.seasons).filter((s) => !MODEL.seasons[s].borrowed)); for (const k of ['load', 'under', 'titles']) assert.equal(file[k], MODEL.free[k], k)
  assert.equal(file.free, MODEL.free.points); assert.deepEqual([...new Set(Object.values(file.seasons))], [MODEL.free.price], 'every season has the one price')
})

test('gate: model.json is what build.py writes, and no price tried suits a contender better', () => {
  const r = spawnSync('python3', [path.join(ROOT, 'pipeline/basketball/contract_value/build.py'), '--check'], { encoding: 'utf8' })
  assert.equal(r.status, 0, r.stdout + r.stderr)
  const { eras, tested, free } = JSON.parse(text('pipeline', 'basketball', 'contract_value', 'point.json'))
  const at = (s) => Object.values(eras).find((e) => +s.slice(0, 4) >= e.from && +s.slice(0, 4) <= e.to)
  for (const [s, p] of Object.entries(MODEL.seasons)) {
    assert.ok(p.price === at(p.borrowed || s).price, s)
    assert.ok(p.lo < p.price && p.price < p.hi && p.era > 0.7 && p.era < 1.4, s)
    assert.ok(p.borrowed ? s > MODEL.last_finished : true, `${s} borrows a price`)
  }
  // point.py: over every deal and maximum since 2006, no other multiple of the price misses by over 1% less
  assert.ok(tested.all.deals > 1500 && tested.all.maximums > 60)
  assert.ok(tested.all.miss['1.0'] <= 1.01 * Math.min(...Object.values(tested.all.miss)), JSON.stringify(tested.all.miss))
  // by titles, five numbers. The page, the forecast and the second calculation use the same ones
  const { points, lo, hi, load, under, titles, price: sure, loads: L, tested: T } = free, per100 = (x) => (x * 48) / 34, { missed: M, minimum, levels: V } = TESTS.titles
  assert.deepEqual(MODEL.free, { points, lo, hi, load, under, titles, price: sure, deals: T.all.deals, miss: T.all.miss[points], by_wins: Math.min(...Object.values(tested.all.miss)), games: CONTENDER.games })
  assert.deepEqual([LEARNED.price.free, LEARNED.price.load, LEARNED.price.titles], [points, load, sure]); assert.deepEqual([under, titles], [2, 0.25], 'deal.mjs has these two as its own')
  const least = (t) => Math.min(...Object.values(t.miss))
  // 1. a good player's minutes, how much is titles, and the price: what wins and what a contender can pay (contender.py), not what teams pay (Adam, Dec 26, 2026: "not all minutes are created
  // equal"). The numbers in use explain playoff games, champions and seasons better than the ones contracts suit best, in nearly every redraw of the seasons, and nothing tried is better on all
  // three. The same `titles` at either end of the range said on the page is within a twentieth on playoff games of the one in use, and better there than the contracts' numbers
  const C = CONTENDER.tried, mine = C[`${points} ${titles}`], theirs = C['6 0.5'], beats = (a, b) => a.playoffs > b.playoffs && a.champion < b.champion && a.season > b.season
  assert.deepEqual([CONTENDER.free, CONTENDER.titles, CONTENDER.load, CONTENDER.to], [points, titles, load, MODEL.last_finished], 'run contender.py')
  assert.ok(CONTENDER.games > 1700 && beats(mine, theirs) && CONTENDER.closer_than_market > 0.95 && CONTENDER.seasons_closer > 0.7 * CONTENDER.seasons, JSON.stringify([mine, theirs]))
  assert.deepEqual(Object.entries(C).filter(([, v]) => beats(v, mine)).map(([k]) => k), [], 'something tried is better on all three')
  assert.ok(lo < points && points < hi); for (const k of [lo, hi]) assert.ok(C[`${k} ${titles}`].playoffs > 0.95 * mine.playoffs && C[`${k} ${titles}`].playoffs > theirs.playoffs, `${k}: ${JSON.stringify(C)}`)
  // the men contenders pay the least are no further under the average than the man any team can have
  assert.ok(-CONTENDER.behind.rating > 0 && -CONTENDER.behind.rating < under && CONTENDER.behind.men > 500, JSON.stringify(CONTENDER.behind))
  // one price for every season: the players of the three best teams of a season add up to the first apron, and the champions within a twentieth of it
  assert.ok(Math.abs(CONTENDER.price / sure - 1) < 0.01 && Math.abs(CONTENDER.price_if_champions / sure - 1) < 0.05, JSON.stringify([CONTENDER.price, CONTENDER.price_if_champions]))
  // 2. a poor player's: a question about winning, because teams overpay for minutes. Men signed for the minimum and the man behind a regular who sat out were no further under the average than
  // that. Signings are compared (levels.under) and stop nothing: they are closest to a minute that pays the same whoever plays it, which is the thing Adam asked worth not to copy
  assert.ok(M.cases > 1500 && minimum.deals > 300 && minimum.under[1] < 0.2 && M.man_behind[0] < minimum.under[0] && minimum.under[0] < under, JSON.stringify([M, minimum]))
  for (const k of [1, 2, 3, 4, 1000]) assert.ok(V.under[k].miss > 0, `${k} under`)
  // 3. carrying more of the offense: no more than winning allows, the most contracts would have inside that, and three eras of four are closer with it than without. Carrying less costs
  // nothing, because teams missed such men no less than their level says
  const most = M.for_usage[0] + M.for_usage[1], tries = Object.keys(L.all.miss).filter((x) => per100(+x) <= most).sort((x, y) => L.all.miss[x] - L.all.miss[y])
  assert.ok(M.for_usage[0] - M.for_usage[1] < 0 && M.for_less[0] - M.for_less[1] <= 0, JSON.stringify(M)); assert.equal(+tries[0], load); assert.equal(L.all.miss[load], T.all.miss[points])
  assert.ok(Object.keys(eras).filter((k) => L[k].miss[load] < L[k].miss[0]).length >= 3, 'usage, by era')
  // a poor shooter's extra shots count for less, and contracts can't tell that from counting them however he shoots
  assert.ok(free.shots.miss['0.03'] === T.all.miss[points] && free.shots.miss['0.03'] <= 1.01 * least(free.shots), JSON.stringify(free.shots.miss))
  // a new season has no price until it joins point.json's last era. Per $1M works without one; nothing may claim a worth
  if (!MODEL.seasons[NOW]) assert.ok(season(NOW).all.every((r) => r.worth === undefined), `${NOW} has no price and shows a worth`)
})

/* A rookie's box scores are mixed with a forecast of him, read off his college or overseas record, slot and age (pipeline/basketball/contract_value/rookies.py). */
const ROOKIES = json('..', 'pipeline', 'basketball', 'contract_value', 'rookies.json').seasons
const again = (file, ...a) => new Promise((ok, no) => execFile('python3', ['-W', 'ignore', path.join(ROOT, 'tools', 'savant-paid', file), ...a], { maxBuffer: 1 << 26 }, (e, out, err) => (e ? no(new Error(err || e.message)) : ok(JSON.parse(out)))))
let SECOND
const forecastTwice = () => (SECOND ||= again('rookies.py', NOW))
test('gate: every rookie has a forecast, and a second calculation lands on the same one', async () => {
  const have = ROOKIES[NOW]?.men || {}, old = new Set(OLD.seasons.flatMap((s) => OLD.data[s].players.map((p) => p.id)))
  const need = rowsOf(NOW).filter((p) => /^\d+$/.test(p.id) && !old.has(p.id) && p.m.pts?.season?.n)
  assert.deepEqual(need.filter((p) => !have[p.id]).map((p) => p.name), [], 'rookies with no forecast')
  assert.deepEqual(Object.values(have).filter(([v, from]) => !(v > -9 && v < 6) || !['college', 'overseas', 'nothing'].includes(from)), [], 'out of range')
  if (!need.length) return
  // a forecast is made once and kept, and a college season's numbers can be brought up to date after: so close, not the same to the last digit
  const two = (await forecastTwice()).men, gap = Object.entries(have).map(([i, v]) => [Math.abs(v[0] - two[i]), v[2]]).sort((a, b) => b[0] - a[0])
  assert.ok(gap.every(([d]) => d < 0.5) && gap.reduce((t, [d]) => t + d, 0) / gap.length < 0.1, JSON.stringify(gap.slice(0, 5)))
})

test("a rookie's forecast: closer than his slot on classes it had not seen, and what is on file is what was said", async () => {
  const two = await forecastTwice(), was = ROOKIES['2026-27']
  for (const k of ['early', 'later']) {
    const a = was.tests[k], b = two.unseen[k]
    assert.ok(a.forecast > a.slot + 0.15 && b.forecast > b.slot + 0.15, k)
    if (NOW === '2026-27') { assert.equal(a.men, b.men, k); assert.ok(Math.abs(a.forecast - b.forecast) < 0.02 && Math.abs(a.slot - b.slot) < 0.02, `${k}: ${JSON.stringify([a, b])}`) }
  }
  // Dec 30, 2026: a class is forecast once, so these never move
  for (const [i, v] of Object.entries({ 1643409: [0.8171, 'college', 'Cameron Boozer'], 1642865: [1.435, 'college', 'Yaxel Lendeborg'], 1643415: [-2.5258, 'college', 'Brayden Burries'], 1643547: [-3.7332, 'overseas', 'Sergio de Larrea'], 1642615: [-2.4208, 'nothing', 'Tyreke Key'] })) assert.deepEqual(was.men[i], v, i)
})

test("a rookie's rating by hand: 800 possessions of his forecast in with his own, where this season alone has 400 of what his minutes say", () => {
  if (NOW !== '2026-27' && !ROOKIES[NOW]) return
  const C = courtOf(NOW), rows = []
  for (const p of rowsOf(NOW)) {
    const f = ROOKIES[NOW].men[p.id]?.[0], c = C[p.id], n = p.m.pts?.season?.n
    if (f == null || !c || !n || !p.m.mpg?.season) continue
    // both are his own box score with something mixed in. Take the forecast out of the one, and what is left of the other is a straight line in minutes a game
    rows.push([p.m.mpg.season.v, (c[3] * (400 + n) - c[0] * (800 + n) + 800 * f) / 400, p.name])
  }
  const mean = (k) => rows.reduce((t, r) => t + r[k], 0) / rows.length, x = mean(0), y = mean(1)
  const step = rows.reduce((t, r) => t + (r[0] - x) * (r[1] - y), 0) / rows.reduce((t, r) => t + (r[0] - x) ** 2, 0)
  if (rows.length < 20) return
  assert.deepEqual(rows.filter((r) => Math.abs(r[1] - y - step * (r[0] - x)) > 0.12), [])
  // nobody but a rookie has one, and no season before 2026-27 does
  assert.deepEqual(Object.keys(ROOKIES).filter((s) => s < '2026-27'), [])
})

test("nothing from after the draft reaches a rookie's forecast: everything later turned to noise changes no number", async () => {
  const got = await again('rookies_sealed.py', '2016', '2026')
  for (const [y, [men, after, before]] of Object.entries(got)) assert.ok(men > 60 && after === 0 && before > men * 0.9, `${y}: ${[men, after, before]}`)
})

test('a rookie who turns up later gets the number he would have had, and one that makes no sense stops the run', () => {
  const code = `import sys; sys.path.insert(0, 'pipeline/basketball/contract_value')
import json, os, rookies as K
x, season = K.saved(), sorted(K.saved()['seasons'])[-1]
real, K.OUT = K.saved, sys.argv[1]
K.saved = lambda: json.load(open(K.OUT))
i, was = [(i, v) for i, v in x['seasons'][season]['men'].items() if v[1] == 'college'][0]
del x['seasons'][season]['men'][i]
K.put(x)
a = [K.missing(season) == [i], K.tonight(season), abs(K.saved()['seasons'][season]['men'][i][0] - was[0]) < 0.5, len(K.saved()['seasons'][season]['men']), K.tonight(season)]
x['seasons'][season]['level'] = 50
K.put(x)
try: K.tonight(season); a.append('went through')
except ValueError as e: a.append('stopped')
print(json.dumps(a + [i in K.saved()['seasons'][season]['men']]))`
  const f = path.join(mkdtempSync(path.join(tmpdir(), 'rookies-')), 'rookies.json'), last = Object.keys(ROOKIES).sort().at(-1)
  if (last !== NOW) return                              // before the first night of a season nobody is new
  const r = spawnSync('python3', ['-W', 'ignore', '-c', code, f], { cwd: ROOT, encoding: 'utf8' })
  assert.deepEqual(JSON.parse(r.stdout || '0'), [true, 1, true, Object.keys(ROOKIES[NOW].men).length, 0, 'stopped', false], r.stderr)
  // and a night when it can't be made holds the tab back, as any other failure does
  const gate = text('pipeline', 'basketball', 'contract_value', 'gate.py')
  assert.ok(gate.indexOf('model = json.loads(build.text())') < gate.indexOf('rookies.tonight(season_now())') && gate.indexOf('rookies.tonight(season_now())') < gate.indexOf('mix.write(season_now())'))
  assert.ok(/git add [^\n]*(\\\n[^\n]*)*contract_value\/rookies\.json/.test(text('pipeline', 'basketball', 'cloud_run.sh')), 'the bot commits the file')
})

test('the nightly gate: a failure holds the tab back, raises an alarm and is lifted by the next pass', () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'paid-')), out = path.join(dir, 'model.json'), alarms = path.join(dir, 'alarms.txt')
  const code = `import sys; sys.path.insert(0, 'pipeline/basketball/contract_value')
import build, gate, json, os
build.OUT = sys.argv[1]
alarms = lambda: open(os.environ['SAVANT_ALARMS']).read()
print([gate.run(lambda: 'the totals differ'), json.load(open(build.OUT)).get('hold'), alarms(), gate.run(lambda: None), json.load(open(build.OUT)).get('hold'), alarms()])
def broken(): raise OSError('no node')
print([gate.run(broken), json.load(open(build.OUT))['hold']['why']])
f = os.path.join(os.path.dirname(build.OUT), 'forecast.json')
ok = lambda: open(f, 'w').write('{"players":{}}')
print([gate.run_deals(ok, lambda: '3 differ'), json.load(open(f)), alarms(), gate.run_deals(ok, lambda: None), json.load(open(f)), alarms()])
print([gate.run_deals(broken, lambda: None), json.load(open(f))['hold']])
f = os.path.join(os.path.dirname(build.OUT), 'own.json')
print([gate.run_own(ok, lambda: 'far apart'), json.load(open(f))['hold'], gate.OWN_ALARM + 'far apart' in alarms(), gate.run_own(ok, lambda: None), json.load(open(f)), gate.OWN_ALARM in alarms()])`
  writeFileSync(alarms, 'somebody else\n')
  const r = spawnSync('python3', ['-c', code, out], { cwd: ROOT, encoding: 'utf8', env: { ...process.env, SAVANT_ALARMS: alarms } })
  const [one, two, three, four, five] = r.stdout.split('\n').filter((x) => x.startsWith('['))
  assert.equal(one, `[1, {'season': '${NOW}', 'why': 'the totals differ'}, 'somebody else\\nNBA Savant Value tab held back: the totals differ\\n', 0, None, 'somebody else\\n']`, r.stderr)
  assert.equal(two, `[1, "OSError('no node')"]`, 'a check that cannot run has not passed')
  // the new-deal card is held by itself: the tab's own alarm (raised just above) stays, and the other way round
  const tab = "somebody else\\nNBA Savant Value tab held back: OSError(\'no node\')\\n"
  assert.equal(three.replace(/\\'/g, "'").replace(/"/g, "'"), `[1, {'season': '${NOW}', 'hold': '3 differ'}, '${tab}NBA Savant new-deal forecast held back: 3 differ\\n', 0, {'players': {}}, '${tab}']`, r.stderr)
  assert.equal(four, `[1, "OSError('no node')"]`)
  assert.equal(five, "[1, 'far apart', True, 0, {'players': {}}, False]", r.stderr)
  assert.ok(/HOME\.hold/.test(text('public', 'savant-paid-tab.js')) && /contract-value\/own\.json/.test(text('pipeline', 'basketball', 'cloud_run.sh')) && /contract_value\/schedule\.json/.test(text('pipeline', 'basketball', 'cloud_run.sh')))
  assert.equal(text('tools', 'savant-paid', 'check.mjs').match(/^test\('own title gate: /gm).length, +text('pipeline', 'basketball', 'contract_value', 'gate.py').match(/^OWN_GATES = (\d+)/m)[1])
  assert.ok(/FORE\.hold/.test(text('public', 'savant-paid-tab.js')) && /git add [^\n]*(\\\n[^\n]*)*contract-value\/forecast\.json/.test(text('pipeline', 'basketball', 'cloud_run.sh')), 'the page reads the hold, and the bot commits the file')
  assert.equal(text('tools', 'savant-paid', 'check.mjs').match(/^test\('new deal gate: /gm).length, +text('pipeline', 'basketball', 'contract_value', 'gate.py').match(/^DEAL_GATES = (\d+)/m)[1])
  assert.ok(/MODEL\.hold\.season === s/.test(text('public', 'savant-paid-tab.js')), 'the page reads the hold')
  const sh = text('pipeline', 'basketball', 'cloud_run.sh')
  assert.ok(sh.indexOf('cloud_publish.py stage') < sh.indexOf('contract_value/gate.py') && sh.indexOf('contract_value/gate.py') < sh.indexOf('git add public/contract-value/model.json') && sh.indexOf('contract_value/gate.py') < sh.indexOf('dr_begin "$MSG"'), 'the gate runs between the build and the commit')
  const gates = text('tools', 'savant-paid', 'check.mjs').match(/^test\(.gate: |test\(`\$\{s === NOW \? 'gate: '/gm).length
  assert.equal(gates, +text('pipeline', 'basketball', 'contract_value', 'gate.py').match(/^GATES = (\d+)/m)[1], 'every gate test must run')
})

test('the page: the tab, its scripts and its words', () => {
  const tab = text('public', 'savant-paid-tab.js')
  for (const s of ['id="ptabValue"', 'id="vtab"', 'id="pvSeason"', 'data-v="per"', 'savant-paid.js?v=', 'savant-paid-tab.js?v=']) assert.ok(page.includes(s), s)
  assert.ok(page.indexOf('savant-paid.js?v=') < page.indexOf('savant-paid-tab.js?v='))
  // the label at the top is the one place that says overpaid or underpaid: Adam asked for it in those words (Dec 27, 2026)
  const label = tab.slice(tab.indexOf('  function callCard('), tab.indexOf('  /* This season with injuries off:')); assert.ok(label.length > 1000 && /model’s view/.test(label))
  const words = tab.replace(label, '').replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
  assert.ok(!/—/.test(words), 'an em dash')
  assert.ok(!/\b(overpaid|underpaid|bargain|steal of|buy low|sell high)\b/i.test(words), 'a verdict on a contract')
  assert.ok(/The model’s view, not a verdict/.test(words))
})
