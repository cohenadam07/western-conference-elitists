// Dynasty Exchange swipe mode: the cards, the dealer, the pricing and the one write.
//
//   npm run check:dynasty-swipe      (node --test tools/dynasty-swipe/check.mjs)
//
// 1. CARDS match Savant. Every number on a card is compared with the Savant API file it came
//    from, so a card can never show a percentile the NBA Savant page would not.
// 2. The DEALER only deals the mode you asked for, never repeats, honours "go again".
// 3. A BATCH is accepted only as one unbroken chain through dealt cards.
// 4. PRICING: a batch moves the market exactly as the same swipes would one at a time; a
//    champion's run is damped; the daily budget holds.
// 5. END TO END through api/dynasty.js on an in-memory store running the real Lua: prices
//    move by what was priced, a deck cannot be spent twice, history reads back, a preview
//    deployment writes nothing to the market, and what a batch costs in store commands.
// 6. A SIMULATION of what one person can do to one player's price, printed for the record.
//
// No network, no keys. Reads the real public/ data, so it takes a few seconds.

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { writeSavantApi } from '../../scripts/lib/savant-api.mjs'
import { writeDraftApi } from '../../scripts/lib/savant-api-draft.mjs'
import { writeDynastyCards, freshBoard, CURRENT_MIN_GP, NBA_SUMMARY, DRAFT_SUMMARY } from '../../scripts/lib/dynasty-cards.mjs'
import { fakeRedis } from './fake-redis.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUBLIC = path.join(ROOT, 'public')
const DIST = mkdtempSync(path.join(os.tmpdir(), 'dyn-swipe-'))
process.on('exit', () => rmSync(DIST, { recursive: true, force: true }))

writeSavantApi({ publicDir: PUBLIC, dist: DIST })
writeDraftApi({ publicDir: PUBLIC, dist: DIST })
const built = writeDynastyCards({ publicDir: PUBLIC, dist: DIST })
const CARDS = JSON.parse(readFileSync(path.join(DIST, 'dynasty/cards.json'), 'utf8'))
const SWPOOL = JSON.parse(readFileSync(path.join(DIST, 'dynasty/swipe-pool.json'), 'utf8'))
const POOL = JSON.parse(readFileSync(path.join(PUBLIC, 'dynasty/players.json'), 'utf8')).players
const SEED_DOC = JSON.parse(readFileSync(path.join(PUBLIC, 'dynasty/players.json'), 'utf8'))
const PAGE = readFileSync(path.join(ROOT, 'src/pages/Dynasty.jsx'), 'utf8')
const gz = (f) => JSON.parse(gunzipSync(readFileSync(f)).toString('utf8'))

// ---------------------------------------------------------------- 1. cards

test('every player on the board has a card, and nearly all have real data', () => {
  assert.equal(Object.keys(CARDS.players).length, POOL.length)
  for (const p of POOL) assert.ok(CARDS.players[p.id], `no card for ${p.name}`)
  const bare = Object.values(CARDS.players).filter((c) => !c.s && !c.q && !c.d)
  assert.ok(bare.length <= 3, `${bare.length} cards with no data: ${bare.map((c) => c.n).join(', ')}`)
  console.log('  ' + built.summary)
})

test('card percentiles are the Savant API numbers, stat for stat', () => {
  const meta = JSON.parse(readFileSync(path.join(DIST, 'savant-api/basketball/v1/meta.json'), 'utf8'))
  const files = {}
  for (const s of meta.seasons.slice(0, 3)) files[s] = gz(path.join(DIST, `savant-api/basketball/v1/seasons/${s}.json.gz`))
  const row = (s, id) => files[s].players.find((r) => r.id === id)
  let checked = 0
  for (const [id, c] of Object.entries(CARDS.players)) {
    for (const [season, q] of Object.entries(c.q || {})) {
      const r = row(season, Number(id))
      for (const [, key] of NBA_SUMMARY) assert.deepEqual(q.m[key], r.m[key], `${c.n} ${season} ${key}`)
      assert.deepEqual(q.low || [], (r.low || []).filter((k) => q.m[k]), `${c.n} ${season} low sample`)
      checked++
    }
    for (const line of c.s || []) {
      const r = row(line[0], Number(id))
      assert.equal(line[1], r.gp, `${c.n} ${line[0]} gp`)
      assert.equal(line[3], Math.round(r.line.ppg * 10) / 10, `${c.n} ${line[0]} ppg`)
      assert.equal(line[6], Math.round(r.line.tpg * 10) / 10, `${c.n} ${line[0]} tpg`)
    }
  }
  assert.ok(checked > 600, `only ${checked} season summaries checked`)
})

test('rookie cards carry NBA Draft Savant class percentiles, unchanged', () => {
  const dmeta = JSON.parse(readFileSync(path.join(DIST, 'savant-api/draft/v1/meta.json'), 'utf8'))
  const year = CARDS.draft.year
  assert.ok(dmeta.classes.some((c) => c.year === year))
  const cls = gz(path.join(DIST, `savant-api/draft/v1/classes/${year}.json.gz`))
  const rookies = Object.values(CARDS.players).filter((c) => c.r)
  const withDraft = rookies.filter((c) => c.d)
  assert.equal(withDraft.length, rookies.length, 'a rookie without his NBA Draft Savant card')
  for (const c of withDraft) {
    const pr = cls.players.find((p) => p.pick === c.pk)
    for (const [, key] of DRAFT_SUMMARY) {
      if (!c.d.m[key]) continue
      assert.deepEqual(c.d.m[key], [pr.m[key][0], pr.m[key][1], pr.m[key][2]], `${c.n} ${key}`)
    }
  }
})

test('the season in progress is flagged and the card knows when to trust it', () => {
  assert.equal(typeof CARDS.currentMinGp, 'number')
  if (CARDS.inProgress) assert.notEqual(CARDS.latest, CARDS.prevFull)
})

// ---------------------------------------------------------------- 1b. the board's own list (B249)

test('the board shows this season\'s team, age and averages, and says so when it cannot (B249)', () => {
  const out = JSON.parse(readFileSync(path.join(DIST, 'dynasty/players.json'), 'utf8'))
  // Against the season file the refresh commits, not the API files the build read.
  const cur = JSON.parse(readFileSync(path.join(PUBLIC, 'savant-current.json'), 'utf8'))
  const live = cur.seasons[0]
  const now = new Map(cur.data[live].players.map((p) => [p.id, p]))
  assert.equal(out.live_season, live)
  assert.equal(out.players.length, SEED_DOC.players.length)
  const r1 = (v) => Math.round(v * 10) / 10
  let moved = 0, old = 0, thin = 0
  out.players.forEach((p, i) => {
    const was = SEED_DOC.players[i], n = now.get(p.id)
    assert.deepEqual([p.id, p.name, p.pos, p.seed, p.rating], [was.id, was.name, was.pos, was.seed, was.rating], `${was.name}: his place or price changed`)
    if (n) {
      assert.deepEqual([p.season, p.team, p.age, p.ppg, p.rpg, p.apg], [live, n.team, r1(n.age), r1(n.line.ppg), r1(n.line.rpg), r1(n.line.apg)], p.name)
      if (p.team !== was.team) moved++
      if (p.gp != null) { thin++; assert.ok(p.gp > 0 && p.gp < CURRENT_MIN_GP, `${p.name}: gp ${p.gp}`) }
    } else {
      assert.notEqual(p.season, live, `${p.name} has no ${live} games but his line says ${live}`)
      if (p.season === was.season) assert.deepEqual(p, was, `${p.name}: his old line changed`)
      old++
    }
  })
  const bytes = JSON.stringify(out).length, before = JSON.stringify(SEED_DOC).length
  assert.ok(bytes < before * 1.1, `the list the browser loads grew from ${before} to ${bytes} bytes`)
  console.log(`  ${moved} players on a new team, ${old} with no ${live} games, ${thin} under ${CURRENT_MIN_GP} games; ${before} -> ${bytes} bytes`)
})

test('an old line stays, labelled, and is never a zero (B249, made-up players)', () => {
  const doc = { count: 5, players: [
    { id: 1, name: 'Moved', team: 'AAA', age: 25, rating: 1800, ppg: 20, rpg: 5, apg: 5, mpg: 30, season: '2025-26' },
    { id: 2, name: 'Hurt', team: 'AAA', age: 26, rating: 1700, ppg: 10, rpg: 4, apg: 3, mpg: 20, season: '2025-26' },
    { id: 3, name: 'Two Years Out', team: 'AAA', age: 27, rating: 1600, ppg: 9, rpg: 3, apg: 2, mpg: 18, season: '2024-25' },
    { id: 4, name: 'Rookie', team: 'AAA', age: 19, rating: 1500, ppg: null, rpg: null, apg: null, mpg: null, season: null, rookie: true },
    { id: 5, name: 'Rookie Played', team: 'AAA', age: 19, rating: 1400, ppg: null, rpg: null, apg: null, mpg: null, season: null, rookie: true },
  ] }
  const row = (id, team, gp, ppg) => ({ id, team, age: 30.04, gp, line: { ppg, rpg: 1.25, mpg: 12 } })
  const seasons = { '2025-26': { players: [row(1, 'OLD', 70, 1), row(2, 'OLD', 70, 1), row(3, 'BBB', 50, 8.04)] }, '2026-27': { players: [row(1, 'CCC', 28, 22.24), row(5, 'DDD', 3, 4)] } }
  const { doc: out, updated } = freshBoard({ doc, latest: '2026-27', seasons })
  const [a, b, c, d, e] = out.players
  assert.equal(updated, 2)
  assert.deepEqual([a.team, a.age, a.ppg, a.season, a.gp, a.rating], ['CCC', 30, 22.2, '2026-27', undefined, 1800])
  assert.equal(a.apg, null, 'a missing average must stay missing, not turn into last season\'s number or a zero')
  assert.deepEqual(b, doc.players[1])
  assert.deepEqual([c.team, c.ppg, c.season], ['BBB', 8, '2025-26'])
  assert.deepEqual(d, doc.players[3])
  assert.deepEqual([e.team, e.gp, e.season], ['DDD', 3, '2026-27'])
  // The page's own line under a name.
  const at = PAGE.indexOf('const assetLine = '), end = PAGE.indexOf('\n}\n', at)
  assert.ok(at > 0 && end > at, 'Dynasty.jsx no longer has assetLine()')
  const assetLine = new Function(`${PAGE.slice(at, end + 2)}; return assetLine`)()
  assert.equal(assetLine(a, out.live_season), 'CCC 30Y')
  assert.equal(assetLine(b, out.live_season, ' · '), 'AAA · 26Y · 2025-26')
  assert.equal(assetLine(d, out.live_season), 'AAA 19Y NO NBA GAMES YET')
  assert.equal(assetLine(doc.players[0], undefined), 'AAA 25Y 2025-26', 'a list the build never touched must not pass for this season')
  assert.equal(PAGE.split('assetLine(').length - 1, 3, 'the page prints a team or an age some other way')
  assert.doesNotMatch(PAGE, /\b(p|pl)\.team\b(?!,)/, 'a team printed without assetLine()')
})

// ---------------------------------------------------------------- 2-4. pure pieces

const S = await import('../../api/_dynasty-swipe.js')
const D = await import('../../api/dynasty.js')

const board = POOL.slice().sort((a, b) => b.rating - a.rating).map((p) => String(p.id))
const entry = (id) => SWPOOL.players[id]
const seeded = (seed) => { let a = seed >>> 0; return () => { a = (a + 0x6d2b79f5) >>> 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 } }

test('the dealer deals only the mode asked for, without repeats', () => {
  for (const mode of Object.keys(S.MODES)) {
    for (let k = 0; k < 20; k++) {
      const d = S.dealDeck(board, entry, { mode, rnd: seeded(k + 1) })
      assert.ok(d, mode)
      const all = [d.start, ...d.deck]
      assert.equal(new Set(all).size, all.length, `${mode}: repeat`)
      for (const id of all) assert.ok(S.MODES[mode].test(entry(id)), `${mode}: dealt ${id}`)
      assert.ok(d.deck.length >= Math.min(S.DECK, 20), `${mode}: thin deck ${d.deck.length}`)
    }
  }
})

test('a carried champion stays, excluded ones never come back', () => {
  const champ = board[40]
  const ex = board.slice(0, 10)
  const d = S.dealDeck(board, entry, { champ, exclude: ex, rnd: seeded(7) })
  assert.equal(d.start, champ)
  for (const id of ex) assert.ok(!d.deck.includes(id))
  const near = d.deck.filter((id) => Math.abs(board.indexOf(id) - 40) <= S.NEAR_ABOVE).length
  assert.ok(near >= Math.round(S.DECK * S.NEAR_SHARE) - 2, `only ${near} near the champion`)
})

test('a batch must be one unbroken chain through dealt cards', () => {
  const d = S.dealDeck(board, entry, { rnd: seeded(3) })
  const [a, b, c] = d.deck
  const good = S.checkSteps(d.start, d.deck, [[d.start, a, 1, 900], [a, b, 0, 400], [a, c, 1, 2000]])
  assert.equal(good.champ, c)
  assert.equal(S.checkSteps(d.start, d.deck, [[a, b, 1, 1]]).error, 'broken chain')
  assert.equal(S.checkSteps(d.start, d.deck, [[d.start, board[0] === d.start ? board[1] : board.find((x) => !d.deck.includes(x) && x !== d.start), 1, 1]]).error, 'not dealt')
  assert.equal(S.checkSteps(d.start, d.deck, [[d.start, a, 0, 1], [d.start, a, 0, 1]]).error, 'not dealt')
  assert.equal(S.checkSteps(d.start, d.deck, [[d.start, a, 2, 1]]).error, 'bad pick')
  assert.equal(S.checkSteps(d.start, d.deck, []).error, 'no swipes')
  assert.equal(S.checkSteps(d.start, d.deck, 'x').error, 'no swipes')
})

const ratingsOf = () => Object.fromEntries(POOL.map((p) => [String(p.id), p.rating]))

test('a batch prices exactly as its swipes would one at a time', () => {
  const d = S.dealDeck(board, entry, { rnd: seeded(11) })
  let champ = d.start
  const steps = d.deck.slice(0, 12).map((x, i) => { const s = [champ, x, i % 3 === 0 ? 1 : 0, 500]; if (s[2]) champ = x; return s })
  const r0 = ratingsOf()
  const batch = S.priceSteps(steps, r0, {}, {}, D.eloUpdates)
  // one at a time, carrying prices and the champion's run forward by hand
  const r = { ...r0 }; let run = 0, prev = null
  for (const [c, x, took] of steps) {
    run = c === prev ? run + 1 : 1; prev = c
    const w = 1 / Math.sqrt(run)
    const dd = D.eloUpdates(took ? [x, c] : [c, x], r, {}, {})
    for (const id of [c, x]) r[id] += dd[id] * w
  }
  for (const id of Object.keys(batch.delta)) assert.ok(Math.abs(batch.after[id] - r[id]) < 1e-9, id)
  const sum = Object.values(batch.delta).reduce((a, b) => a + b, 0)
  assert.ok(Math.abs(sum) < 1e-9, 'not zero-sum: ' + sum)
  assert.equal(batch.odds.length, steps.length)
})

test('your personal board moves only on your own calls, and adds up', () => {
  const r0 = ratingsOf()
  const steps = [[board[50], board[60], 1, 1], [board[60], board[40], 0, 1], [board[60], board[45], 1, 1]]
  const p = S.personalSteps(steps, r0)
  const touched = [board[50], board[60], board[40], board[45]]
  const sum0 = touched.reduce((a, id) => a + r0[id], 0), sum1 = touched.reduce((a, id) => a + p.ratings[id], 0)
  assert.ok(Math.abs(sum0 - sum1) < 1e-9, 'not zero-sum')
  assert.ok(p.ratings[board[45]] > r0[board[45]] && p.ratings[board[50]] < r0[board[50]])
  assert.deepEqual(p.wins, [board[60], board[60], board[45]])
})

test('a champion defending again is worth less each time, and the budget holds', () => {
  const champ = board[100]
  const steps = board.slice(110, 120).map((x) => [champ, x, 0, 300])   // stays under his player cap
  const w = S.priceSteps(steps, ratingsOf(), {}, {}, D.eloUpdates)
  const expected = steps.reduce((a, _, i) => a + 1 / Math.sqrt(i + 1), 0)
  assert.ok(Math.abs(w.spent - expected) < 1e-9, `spent ${w.spent} vs ${expected}`)
  const over = S.priceSteps(steps, ratingsOf(), {}, {}, D.eloUpdates, { spentUid: S.BUDGET_UID })
  assert.ok(Math.abs(over.spent - expected * S.OVER_BUDGET) < 1e-9, 'past budget not damped')
  assert.ok(Math.abs(over.delta[champ] - w.delta[champ] * S.OVER_BUDGET) / w.delta[champ] < 0.02)
})

test('no browser moves one player more than his daily cap', () => {
  const champ = board[100]
  const steps = board.slice(110, 140).map((x) => [champ, x, 0, 300])
  const p = S.priceSteps(steps, ratingsOf(), {}, {}, D.eloUpdates)
  assert.ok(Math.abs(p.perPlayer[champ] - S.PLAYER_CAP_UID) < 1e-9, `spent ${p.perPlayer[champ]} on him`)
  const next = S.priceSteps(steps, ratingsOf(), {}, {}, D.eloUpdates, { playerUid: { [champ]: S.PLAYER_CAP_UID } })
  assert.equal(next.delta[champ] || 0, 0, 'a capped player still moved')
  // the cap is per player: the challengers he beat are untouched by it
  assert.ok(Object.keys(next.delta).length === 0 || next.spent === 0)
})

// ---------------------------------------------------------------- 5. end to end

const R = fakeRedis()
const realFetch = globalThis.fetch
globalThis.fetch = async (url, opts) => {
  const u = String(url)
  if (u.startsWith('http://fake-redis.local')) return R.fetch(url, opts)
  const file = u.includes('/dynasty/swipe-pool.json') ? path.join(DIST, 'dynasty/swipe-pool.json')
    : u.includes('/dynasty/players.json') ? path.join(PUBLIC, 'dynasty/players.json') : null
  if (file) { const t = readFileSync(file, 'utf8'); return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => JSON.parse(t) } }
  return realFetch(url, opts)
}
process.env.KV_REST_API_URL = 'http://fake-redis.local'
process.env.KV_REST_API_TOKEN = 'test'
// api/dynasty.js reads the store settings at import: load a fresh copy now they are set.
const { default: handler } = await import('../../api/dynasty.js?e2e')

let ipN = 0
const call = (method, query, body, ip) => new Promise((resolve) => {
  const req = { method, query, body, headers: { host: 'localhost', 'x-forwarded-for': ip || '10.0.0.' + (++ipN % 200) }, socket: {} }
  let code = 200
  const res = { setHeader() {}, status(c) { code = c; return this }, json(j) { resolve({ code, ...j }) } }
  handler(req, res)
})

// Plays a deck the way the browser does: next card is the nearest dealt player above the
// champion; `pick(champ, challenger)` says whom you take.
function play(dealt, pick, n = 15) {
  const left = [...dealt.deck]; let champ = dealt.start; const steps = []
  while (steps.length < n && left.length) {
    left.sort((a, b) => Math.abs(board.indexOf(a) - board.indexOf(champ) + 3) - Math.abs(board.indexOf(b) - board.indexOf(champ) + 3))
    const x = left.shift()
    const took = pick(champ, x) ? 1 : 0
    steps.push([champ, x, took, 700])
    if (took) champ = x
  }
  return steps
}
const better = (a, b) => board.indexOf(a) < board.indexOf(b)   // the board's own opinion

test('end to end: deal, swipe, the market moves by exactly what was priced', async () => {
  delete process.env.VERCEL_ENV
  const b0 = await call('GET', { action: 'board', limit: 600 })
  assert.equal(b0.seeded, true)
  const before = Object.fromEntries(b0.board.map((r) => [r.id, r]))

  const dealt = await call('GET', { action: 'swipe-deal', mode: 'guard' })
  assert.equal(dealt.ok, true)
  assert.equal(dealt.preview, false)
  const steps = play(dealt, (c, x) => !better(c, x))       // a contrarian, so prices move
  R.reset()
  const sub = await call('POST', { action: 'swipe-submit' }, { nonce: dealt.nonce, uid: 'tester01', run: 'runabc123', done: true, place: 1, undos: 2, steps })
  const cost = R.commands()
  assert.equal(sub.ok, true, sub.error)
  assert.equal(sub.swipes, steps.length)
  console.log(`  a batch of ${steps.length} swipes cost ${cost} store commands`)
  assert.ok(cost <= 13, `a batch cost ${cost} commands`)

  const zset = R.S.get('dyn:rating')
  for (const m of sub.moved) {
    const was = before[m.id].rating                      // the board rounds; allow for it
    assert.ok(Math.abs(zset.get(m.id) - was - m.delta) < 0.6, `${m.id}: stored move ${zset.get(m.id) - was} vs priced ${m.delta}`)
    assert.equal(Number(R.S.get('dyn:seen').get(m.id)), 1, `${m.id} seen count`)
  }
  assert.equal(Number(R.S.get('dyn:sw:n')), steps.length)
  const again = await call('POST', { action: 'swipe-submit' }, { nonce: dealt.nonce, uid: 'tester01', steps })
  assert.equal(again.code, 409, 'a deck spent twice')

  const me = await call('GET', { action: 'swipe-me', uid: 'tester01' })
  assert.equal(me.swipes, steps.length)
  assert.equal(me.runs, 1)
  assert.equal(me.log[0].f, Number(sub.champ))
  assert.equal(me.log[0].s.length, steps.length)
  assert.deepEqual(me.log[0].s[0].slice(0, 3), [Number(steps[0][0]), Number(steps[0][1]), steps[0][2]])

  assert.equal(me.log[0].u, 2, 'undos not kept')
  // the personal board: everyone swiped on, and a record that adds up
  const ids = new Set(steps.flatMap(([c, x]) => [String(c), String(x)]))
  assert.equal(me.board.length, ids.size)
  assert.equal(me.board.reduce((a, r) => a + r.w, 0), steps.length)
  assert.equal(me.board.reduce((a, r) => a + r.l, 0), steps.length)
  assert.equal(me.tops[0].id, sub.champ)

  // the shared link: every pick, in order, and nothing about who made them
  const run = await call('GET', { action: 'swipe-run', id: 'runabc123' })
  assert.equal(run.ok, true)
  assert.equal(run.champ, sub.champ)
  assert.equal(run.swipes, steps.length)
  assert.deepEqual(run.steps.map((r) => r.slice(0, 3)), steps.map(([c, x, k]) => [Number(c), Number(x), k]))
  assert.ok(!JSON.stringify(run).includes('tester01'), 'a shared run leaks the browser id')

  // somebody else naming the same run cannot write into it
  const d2 = await call('GET', { action: 'swipe-deal', mode: 'all' })
  const hijack = await call('POST', { action: 'swipe-submit' }, { nonce: d2.nonce, uid: 'intruder1', run: 'runabc123', done: true, steps: play(d2, () => true, 3) })
  assert.equal(hijack.ok, true)
  const after = await call('GET', { action: 'swipe-run', id: 'runabc123' })
  assert.equal(after.swipes, steps.length, 'another browser wrote into a run')
  assert.equal(after.champ, sub.champ)
  assert.equal((await call('GET', { action: 'swipe-run', id: 'nosuchrun9' })).code, 404)

  // rank your #1s: only players you crowned, an order your picks actually produce, no market
  const d3 = await call('GET', { action: 'swipe-deal', mode: 'guard', ex: sub.champ })
  const sub3 = await call('POST', { action: 'swipe-submit' }, { nonce: d3.nonce, uid: 'tester01', run: 'runabc456', done: true, place: 2, steps: play(d3, (c, x) => better(x, c)) })
  const [one, two] = [sub.champ, sub3.champ]
  const marketBefore = new Map(R.S.get('dyn:rating'))
  const fin = (body) => call('POST', { action: 'swipe-final' }, { uid: 'tester01', id: 'finabc123', mode: 'guard', ...body })
  assert.equal((await fin({ order: [one, two], pairs: [[one, two, 1, 900]] })).code, 400, 'an order the picks contradict was accepted')
  assert.equal((await fin({ order: [one, board[0]], pairs: [[one, board[0], 0, 1]] })).code, 403, 'ranked someone never crowned')
  const ok = await fin({ order: [two, one], pairs: [[one, two, 1, 900]] })
  assert.equal(ok.ok, true, ok.error)
  assert.deepEqual(new Map(R.S.get('dyn:rating')), marketBefore, 'a final moved the market')
  const got = await call('GET', { action: 'swipe-final-get', id: 'finabc123' })
  assert.deepEqual(got.order.map(String), [two, one])
  assert.ok(!JSON.stringify(got).includes('tester01'), 'a shared final leaks the browser id')
  const intr = await call('POST', { action: 'swipe-final' }, { uid: 'intruder1', id: 'finabc123', order: [two, one], pairs: [[one, two, 1, 1]] })
  assert.ok(intr.code === 403 || intr.code === 409, 'someone else overwrote a final')
  const me2 = await call('GET', { action: 'swipe-me', uid: 'tester01' })
  assert.equal(me2.finals, 1)
  assert.deepEqual(me2.finalRankings[0].order.map(String), [two, one])

  const tape = await call('GET', { action: 'board', limit: 5 })
  assert.ok(tape.recent.some((r) => r.swipe && String(r.order[0]) === sub.champ), 'the #1 is not on the tape')
})

test('end to end: a preview prices a batch but never trades it', async () => {
  process.env.VERCEL_ENV = 'preview'
  const snapshot = new Map(R.S.get('dyn:rating'))
  const seenBefore = new Map(R.S.get('dyn:seen') || [])
  const dealt = await call('GET', { action: 'swipe-deal', mode: 'all' })
  assert.equal(dealt.preview, true)
  const sub = await call('POST', { action: 'swipe-submit' }, { nonce: dealt.nonce, uid: 'tester02', done: true, steps: play(dealt, (c, x) => !better(c, x)) })
  assert.equal(sub.ok, true, sub.error)
  assert.ok(sub.moved.some((m) => m.delta !== 0), 'a preview should still say what would move')
  assert.deepEqual(new Map(R.S.get('dyn:rating')), snapshot, 'a preview moved the market')
  assert.deepEqual(new Map(R.S.get('dyn:seen') || []), seenBefore, 'a preview counted views')
  assert.ok(R.S.has('dynpv:u:tester02:sw'), 'preview history not kept apart')
  assert.ok(!R.S.has('dyn:u:tester02:sw'))
  delete process.env.VERCEL_ENV
})

test('end to end: bad input is turned away', async () => {
  const dealt = await call('GET', { action: 'swipe-deal' })
  const bad = (body) => call('POST', { action: 'swipe-submit' }, { nonce: dealt.nonce, uid: 'tester03', ...body })
  assert.equal((await bad({ uid: 'x' })).code, 400)
  // two players he was not dealt. Not simply the board's first two: now and then the random deal holds both.
  const held = new Set([dealt.start, ...dealt.deck].map(String))
  const [a, b] = board.filter((id) => !held.has(String(id)))
  assert.equal((await bad({ steps: [[a, b, 1, 1]] })).code, 400)
  assert.equal((await call('POST', { action: 'swipe-submit' }, { nonce: 'nosuchdeck123', uid: 'tester03', steps: [[1, 2, 1, 1]] })).code, 409)
  assert.equal((await call('GET', { action: 'swipe-me', uid: '../etc' })).code, 400)
})

// ---------------------------------------------------------------- 6. what one person can do

// The worst case for the market: someone who opens run after run and takes the same player
// every time he is dealt, for a whole day. `browsers` is how many ids he mints on one address.
function rig({ browsers, runs, settled }) {
  const target = board[150]
  const r0 = ratingsOf(), r = { ...r0 }
  const seen = settled ? Object.fromEntries(board.map((id) => [id, 40])) : {}
  const rank = () => board.slice().sort((a, b) => r[b] - r[a]).indexOf(target) + 1
  const startRank = rank()
  const ip = { spent: 0, player: {} }
  const ids = Array.from({ length: browsers }, () => ({ spent: 0, player: {} }))
  let rnd = seeded(99)
  for (let n = 0; n < runs; n++) {
    const me = ids[n % browsers]
    const steps = board.filter((id) => id !== target).sort(() => rnd() - 0.5).slice(0, 15).map((x) => [target, x, 0, 300])
    const p = S.priceSteps(steps, r, {}, seen, D.eloUpdates,
      { spentUid: me.spent, spentIp: ip.spent, playerUid: me.player, playerIp: ip.player })
    Object.assign(r, p.after); me.spent += p.spent; ip.spent += p.spent
    for (const [id, w] of Object.entries(p.perPlayer)) { me.player[id] = (me.player[id] || 0) + w; ip.player[id] = (ip.player[id] || 0) + w }
  }
  return { target, startRank, endRank: rank(), gain: r[target] - r0[target], seen }
}

// ---------------------------------------------------------------- 5a. rooms (B252)

test('a room\'s round moves the market once, however many polls find it over (B252)', async () => {
  const lob = (action, uid, body, code) => (body
    ? call('POST', { action, ...(code ? { code } : {}) }, { uid, name: uid, ...body })
    : call('GET', { action, uid, code }))
  const market = () => ({
    rating: new Map(R.S.get('dyn:rating')), seen: new Map(R.S.get('dyn:seen') || []),
    streak: new Map(R.S.get('dyn:streak') || []), n: Number(R.S.get('dyn:n') || 0),
    tape: (R.S.get('dyn:recent') || []).filter((x) => x.includes('"lobby"')).length,
  })
  const code = (await lob('lobby-create', 'ann', {})).code
  await lob('lobby-join', 'bob', {}, code)
  await lob('lobby-join', 'cat', {}, code)
  const room = R.S.get('dyn:lob:' + code)
  // Ann and Bob agree, Cat lets the clock run out: the round is over for whoever asks next.
  const playRound = async () => {
    const g = (await lob('lobby-start', 'ann', {}, code)).group
    assert.equal(g.length, 4)
    for (const u of ['ann', 'bob']) assert.equal((await lob('lobby-submit', u, { order: g }, code)).status, 'live')
    room.set('deadline', String(Date.now() - 1))
    return g
  }
  const movedOnce = (was, now, r) => {
    for (const m of r.moved) {
      assert.ok(Math.abs(now.rating.get(m.id) - was.rating.get(m.id) - m.delta) < 0.51, `${m.id} moved ${now.rating.get(m.id) - was.rating.get(m.id)}, the round was worth ${m.delta}`)
      assert.equal(Number(now.seen.get(m.id)), Number(was.seen.get(m.id) || 0) + 1, 'counted as one ranking')
    }
    assert.deepEqual([now.n, now.tape], [was.n + 1, was.tape + 1], 'one ranking and one line on the tape')
  }

  // 1. Every member's poll lands at the same moment.
  await playRound()
  let was = market()
  const polls = await Promise.all(['ann', 'bob', 'cat', 'ann', 'bob', 'cat'].map((u) => lob('lobby-state', u, null, code)))
  movedOnce(was, market(), polls[0].result)
  for (const p of polls) {
    assert.deepEqual([p.status, p.round], ['settled', 1])
    assert.deepEqual(p.result, polls[0].result, 'everyone sees the same result')
    assert.deepEqual(p.abstained, ['cat'])
  }
  assert.equal(polls[2].youAbstained, true)

  // 2. The function that goes to settle dies before the store hears it: the next poll settles.
  await playRound()
  was = market()
  const before = globalThis.fetch
  const settling = (o) => String(o?.body || '').startsWith('["EVAL"')
  globalThis.fetch = async (u, o) => { if (settling(o)) throw new Error('made-up crash'); return before(u, o) }
  await lob('lobby-state', 'ann', null, code)
  globalThis.fetch = before
  assert.deepEqual(market(), was, 'a crash left part of a vote behind')
  const second = await lob('lobby-state', 'bob', null, code)
  movedOnce(was, market(), second.result)

  // 3. One request is slow: by the time it goes to settle, the round is settled and the next is live.
  await playRound()
  was = market()
  let release, first = true
  const held = new Promise((r) => { release = r })
  globalThis.fetch = async (u, o) => { if (settling(o) && first) { first = false; await held } return before(u, o) }
  const slow = lob('lobby-state', 'ann', null, code)
  while (first) await new Promise((r) => setTimeout(r, 1))
  const third = await lob('lobby-state', 'bob', null, code)
  movedOnce(was, market(), third.result)
  const g4 = (await lob('lobby-start', 'ann', {}, code)).group
  was = market()
  release()
  const late = await slow
  globalThis.fetch = before
  assert.deepEqual(market(), was, 'a late request counted an old round')
  assert.deepEqual([late.status, late.round, late.group, late.result], ['live', 4, g4, null], 'and it answers with the round being played')

  // 4. A round nobody ranked settles too, and moves nothing.
  room.set('deadline', String(Date.now() - 1))
  const none = await lob('lobby-state', 'cat', null, code)
  assert.deepEqual([none.status, none.result.voters], ['settled', 0])
  assert.deepEqual(market(), was)
})

// ---------------------------------------------------------------- 5b. connecting a league (B251)

test('a platform that does not answer is never remembered as one with no players (B251)', async () => {
  // Stand-ins for Sleeper and Fantrax: one league each, and a player list that can be down.
  let down = 'http500'
  const before = globalThis.fetch
  globalThis.fetch = async (url, opts) => {
    const u = new URL(String(url))
    const reply = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
    const list = u.pathname === '/v1/players/nba' ? { 11: { full_name: 'Made Up', fantasy_positions: ['C'] } }
      : u.pathname === '/fxea/general/getPlayerIds' ? { f1: { name: 'Up, Made', position: 'C' } } : null
    if (list) return down === 'http500' ? reply({}, 500) : down === 'empty' ? reply({}) : reply(list)
    if (u.pathname.endsWith('/rosters')) return reply([{ roster_id: 1, owner_id: 'o', players: ['11'] }])
    if (u.pathname.endsWith('/users')) return reply([{ user_id: 'o', display_name: 'Team A' }])
    if (u.pathname === '/fxea/general/getTeamRosters') return reply({ rosters: { t1: { teamName: 'Team A', rosterItems: [{ id: 'f1' }] } } })
    if (u.hostname === 'api.sleeper.app') return reply({ name: 'Check League', roster_positions: ['C'] })
    return before(url, opts)
  }
  try {
    const league = async (platform, copy) => {
      const { default: h } = await import(`../../api/league.js?${copy}`)       // a fresh copy = a cold start
      return new Promise((resolve) => h({ query: { platform, code: platform === 'sleeper' ? '1111111111111' : 'fx1' } },
        { setHeader() {}, status() { return this }, json: resolve }))
    }
    for (const platform of ['sleeper', 'fantrax']) {
      const key = `lg:dict:${platform}`
      for (down of ['http500', 'empty']) {
        const r = await league(platform, 'b251')
        assert.deepEqual([r.ok, r.error], [false, 'no-players'], `${platform} ${down}: should say it could not be reached`)
        assert.equal(R.S.has(key), false, `${platform} ${down}: an empty player list was stored`)
      }
      R.run(['SET', key, '{}'])                                                // one stored before this fix
      down = null
      const ok = await league(platform, 'b251')                                // the same warm copy recovers at once
      assert.equal(ok.ok, true, ok.error)
      assert.deepEqual(ok.teams[0].players.map((p) => p.name), ['Made Up'])
      assert.equal(Object.keys(JSON.parse(R.S.get(key))).length, 1, 'a good list is still stored')
      down = 'http500'
      assert.equal((await league(platform, 'b251cold')).ok, true, 'a cold start uses the stored list')
    }
    assert.match(PAGE, /'no-players': '[^']*Try again in a minute/, 'the page has no words for it')
  } finally { globalThis.fetch = before }
})

test('simulation: what one person can do to one player in a day', () => {
  const lines = []
  let worst = 0
  for (const settled of [true, false]) {
    for (const browsers of [1, 25]) {
      const o = rig({ browsers, runs: 40, settled })
      worst = Math.max(worst, o.gain)
      lines.push(`  40 rigged runs, ${browsers === 1 ? 'one browser ' : browsers + ' browsers'} on one address, ${settled ? 'settled price  ' : 'brand-new price'}: #${o.startRank} -> #${o.endRank}, +${o.gain.toFixed(1)} Elo`)
    }
  }
  const settledSeen = Object.fromEntries(board.map((id) => [id, 40]))
  const oneBallot = D.eloUpdates([board[150], board[149], board[151], board[152]], ratingsOf(), {}, settledSeen)[board[150]]
  lines.push(`  for scale, one honest 4-player ballot he wins, settled price: +${oneBallot.toFixed(1)} Elo`)
  console.log(lines.join('\n'))
  // One address can never be worth more than the per-address player cap of results.
  assert.ok(worst < S.PLAYER_CAP_IP * 25 * 0.6, 'one address can buy a player too much: +' + worst.toFixed(1))
})
