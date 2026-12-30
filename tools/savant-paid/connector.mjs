// What the AI connector says about contracts (api/_value.js, on scripts/lib/savant-api-contract.mjs).
//
//   node --test tools/savant-paid/connector.mjs        (part of npm run check:savant-paid)
//
// The files are the page's own code run at build time, so running that code again would prove nothing. Held instead to:
//   1. the Python second calculation (second.py): every player's worth, both ways, his rank, and every per-$1M number with
//      both percentiles, for the season under way and three older ones, read out of the connector's answers
//   2. the salary files and forecast.json, read straight and added up here
//   3. the words: every number goes out with its meaning, use and limits, the same sentences as public/savant-paid-guide.js
//   4. questions as people ask them: names for stats, "worst contracts", a stat that has no such number, a season with none
//   5. what an assistant could get wrong: a rookie deal, two methods apart, a loss, more-is-worse stats, a blank, a held season
//   6. wce_check_numbers reads the answers: "$36.6M" passes, a wrong one fails, and the pool has to be named right

import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { cpSync, existsSync, mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import http from 'node:http'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import '../../public/savant-paid.js'
import '../../public/savant-paid-guide.js'
import { buildContractApi, writeContractApi } from '../../scripts/lib/savant-api-contract.mjs'
import { writeSavantApi } from '../../scripts/lib/savant-api.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..'), PUB = path.join(ROOT, 'public')
const J = (...p) => JSON.parse(readFileSync(path.join(...p), 'utf8'))
const G = globalThis.SavantPaidGuide, SP = globalThis.SavantPaid
const MODEL = J(PUB, 'contract-value', 'model.json'), FORE = J(PUB, 'contract-value', 'forecast.json'), NOW = Object.keys(J(PUB, 'savant-current.json').data)[0]
const dist = mkdtempSync(path.join(tmpdir(), 'contract-connector-'))
let serve = dist, client
const cdn = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]), ok = (b) => { res.writeHead(200, { 'content-type': 'application/json', connection: 'close' }); res.end(b) }
  for (const dir of [serve, dist, PUB]) {
    const f = path.join(dir, u)
    if (dir === dist && u.startsWith('/savant-api/contract/') && serve !== dist) continue
    if (existsSync(f + '.gz')) return ok(gunzipSync(readFileSync(f + '.gz')))
    if (u !== '/' && existsSync(f)) return ok(readFileSync(f))
  }
  res.writeHead(200, { 'content-type': 'text/html', connection: 'close' }); res.end('<!doctype html>')
})
before(async () => {
  writeSavantApi({ publicDir: PUB, dist }); writeContractApi({ publicDir: PUB, dist })
  await new Promise((r) => cdn.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  client = await connect()
})
after(() => { cdn.close(); rmSync(dist, { recursive: true, force: true }) })
async function connect() {
  const { buildServer } = await import('../../api/mcp.js')
  const s = buildServer({ state: 'valid', id: 'test', tier: null }), c = new Client({ name: 'check', version: '1' }), [a, b] = InMemoryTransport.createLinkedPair()
  await s.connect(a); await c.connect(b); await c.listTools()          // with the list in hand the client holds each answer to its declared shape
  return c
}
const ask = async (args, tool = 'nba_contract_value') => { const r = await client.callTool({ name: tool, arguments: args }); return { bad: !!r.isError, text: r.content[0].text, ...(r.structuredContent || {}) } }
const near = (a, b, tol, say) => assert.ok(a != null && b != null && Math.abs(a - b) <= tol, `${say}: ${a} against ${b}`)
const of = (a, k) => a.numbers.find((x) => x.key === k)
const file = (s) => JSON.parse(gunzipSync(readFileSync(path.join(dist, 'savant-api/contract/v1/seasons', s + '.json.gz'))))

test('every player, every number, in four seasons: the answers are the second calculation in Python', async () => {
  const run = async (s) => JSON.parse((await promisify(execFile)('python3', [path.join(ROOT, 'tools/savant-paid/second.py'), ...s], { maxBuffer: 1 << 28 })).stdout)
  const seasons = [NOW, '2025-26', '2015-16', '1997-98'], got = Object.assign({}, ...(await Promise.all([seasons.slice(0, 1), seasons.slice(1)].map(run)))), two = seasons.map((s) => got[s])
  let n = 0
  for (const [i, s] of seasons.entries()) {
    const T = two[i], sal = J(PUB, 'contracts', 's', s + '.json'), keys = Object.keys(T.per), doc = file(s)
    assert.ok(doc.players.length > 300, `${s}: ${doc.players.length} players`)
    for (const [at, q] of doc.players.entries()) {
      // each player is asked about 8 stats in turn, so every stat is asked many times over
      const mine = Array.from({ length: 8 }, (_, j) => keys[(at * 8 + j) % keys.length]), a = await ask({ player: q.id, season: s, stat: mine.join(',') })
      assert.ok(!a.bad, `${s} ${q.name}: ${a.text}`)
      assert.equal(of(a, 'salary').value, sal.players[q.id][0], `${s} ${q.name}`)
      const w = T.worth?.[q.id], full = q.salary / sal.cap >= MODEL.floor
      if (w && full) {
        // the ratings are on file to nine decimals in every season (Dec 26, 2026), so what is left is each answer's own rounding to a dollar
        const give = 2
        near(of(a, 'worth').value, w[0] * sal.cap, give, `${s} ${q.name} worth`); near(of(a, 'worthvorp').value, w[1] * sal.cap, give, `${s} ${q.name} by VORP`)
        assert.ok(!('worthwins' in q) && !a.text.includes('by wins'), `${s} ${q.name}: one price, half titles and half wins, so no second one`)
        near(of(a, 'surplus').value, w[0] * sal.cap - q.salary, give, `${s} ${q.name} worth minus pay`); assert.equal(of(a, 'surplusrank').value, T.rank[q.id], `${s} ${q.name} rank`)
        if (T.alone?.[q.id]) near(of(a, 'worthnow').value, T.alone[q.id][0] * sal.cap, give, `${s} ${q.name} this season alone`)
        const all = T.full?.[q.id], f = of(a, 'worthfull'); assert.equal(!!all, !!f, `${s} ${q.name} over a full season`)
        if (all) { near(f.value, all[0] * sal.cap, give, `${s} ${q.name} over a full season`); assert.equal(!!f.low_sample, all[1], q.name) }
        // this season's contract by itself: that, less his salary, for whoever played a quarter of his team's games
        const y = of(a, 'yearnet'); assert.equal(!!(all && !all[1]), !!y, `${s} ${q.name} this season's contract`)
        if (y) near(y.value, all[0] * sal.cap - q.salary, give, `${s} ${q.name} this season's contract`)
        const up = T.title?.[q.id], o = of(a, 'titleodds'); assert.equal(!!up, !!o, `${s} ${q.name} championship value`)
        if (up) { near(o.value, 100 * up[0], 0.0051, `${s} ${q.name} championship value`); assert.equal(o.rank, up[2], `${s} ${q.name} championship rank`); near(o.playoff_minutes, up[1], 0.051, q.name); near(o.likely_low, 100 * up[3], 0.051, q.name); near(o.likely_high, 100 * up[4], 0.051, q.name) }
        const lv = T.level?.[q.id], g = of(a, 'addpg'); assert.equal(!!lv, !!g, `${s} ${q.name} how good`)
        if (lv) { near(g.value, lv[0], 0.0051, `${s} ${q.name} how good`); assert.equal(g.rank ?? null, lv[4], `${s} ${q.name} how good, rank`); near(g.likely_low, lv[1], 0.0051, q.name); near(g.likely_high, lv[2], 0.0051, q.name) }
        const hm = T.home?.[q.id], h = of(a, 'homeodds'); assert.equal(!!hm && hm[0] != null, !!h, `${s} ${q.name} his own team`)
        if (h) { near(h.value, 100 * hm[0], 0.0051, `${s} ${q.name} his own team`); near(h.likely_low, 100 * hm[1], 0.051, q.name); near(h.likely_high, 100 * hm[2], 0.051, q.name); near(h.team_chance_now, 100 * hm[3], 0.051, q.name); assert.equal(h.rank ?? null, hm[4], `${s} ${q.name} his own team, rank`) }
        n += 6
      } else assert.equal(of(a, 'worth'), undefined, `${s} ${q.name} has a worth here only`)
      for (const x of a.stats) {
        const t = full && q.games ? T.per[x.key]?.[q.id] : null
        if (x.value == null) { assert.ok(!t, `${s} ${q.name} ${x.key}: blank here, ${t} there`); assert.ok(x.why_blank.length > 10); continue }
        near(x.season_total, t[0], 2e-4 * Math.max(1, Math.abs(t[0])), `${s} ${q.name} ${x.key} total`); near(x.value, t[1], 2e-4 * Math.max(1, Math.abs(t[1])), `${s} ${q.name} ${x.key}`)
        if (x.no_percentile) assert.ok(SP.spec(x.key).bad, x.key)
        else assert.deepEqual([x.similar_pay_percentile, x.league_percentile], [t[2], t[3]], `${s} ${q.name} ${x.key} percentiles`)
        n++
      }
    }
    // and the whole file, every stat of every player
    for (const k of keys) doc.players.forEach((q, j) => {
      const v = doc.per[k]?.t[j] ?? null, t = q.salary / sal.cap >= MODEL.floor && q.games ? T.per[k][q.id] : null
      if (v == null) return assert.ok(!t, `${s} ${q.name} ${k}`)
      near(v, t[0], 1e-4 * Math.max(1, Math.abs(t[0])), `${s} ${q.name} ${k}`); assert.deepEqual([doc.per[k].p[j], doc.per[k].l[j]], [t[2], t[3]], `${s} ${q.name} ${k}`)
      n++
    })
  }
  assert.ok(n > 150000, `${n} numbers compared`)
})

test('a new deal: the forecast, added up here, with its range', async () => {
  const doc = file(NOW), C = FORE.caps
  for (const q of doc.players.filter((x) => FORE.players[x.id]).slice(0, 120)) {
    const a = await ask({ player: q.id }), p = FORE.players[q.id]
    for (const n of [1, 2, 3, 4, 5]) {
      const x = of(a, 'deal' + n), want = p.w.slice(0, n).reduce((t, v, i) => t + v * C[i], 0) / n
      near(x.value, want, 1, `${q.name} ${n} years`)
      assert.ok(x.low <= x.value && x.value <= x.high && x.range, `${q.name} ${n}: ${x.low} ${x.value} ${x.high}`)
    }
    near(of(a, 'nextmin').value, p.m[0], 1e-9, q.name); near(of(a, 'nextlvl').value, p.l[0], 1e-9, q.name)
    for (const m of a.new_deal.moves_a_3_year_price) { const k = Object.keys(G.MOVES).find((z) => G.MOVES[z][0] === m.what); near(m.dollars_a_year, p.if[k].slice(0, 3).reduce((t, v, i) => t + v * C[i], 0) / 3, 1, `${q.name} ${k}`) }
  }
  const old = await ask({ stat: 'deal3', season: '2024-25' })
  assert.ok(old.bad && old.text.includes(NOW), old.text)
})

test('the whole contract: the second calculation in Python, the parts, and the lists from both ends', async () => {
  const { players, well } = JSON.parse((await promisify(execFile)('python3', [path.join(ROOT, 'tools/savant-paid/whole.py')], { maxBuffer: 1 << 26 })).stdout), doc = file(NOW)
  const mine = doc.players.filter((q) => players[q.id]?.pool && !players[q.id].none), some = mine.filter((q, i) => players[q.id].ext != null || i % 5 === 0)
  assert.ok(some.length > 80 && some.some((q) => players[q.id].ext != null))
  for (const q of some) {
    const a = await ask({ player: q.id }), w = players[q.id], x = a.whole_contract
    near(of(a, 'dealnet').value, w.net, 1000, q.name); near(of(a, 'dealworth').value, w.worth, 1000, q.name); near(of(a, 'moneysure').value, w.owed, 1000, q.name); near(x.pays, w.pay, 2, q.name)
    assert.equal(x.rank, w.rank, q.name); near(of(a, 'dealedge').value, w.edge, 5000, q.name); assert.equal(of(a, 'dealedge').rank, w.rank, q.name); near(x.that_pay_usually_gets_a_season, w.gets, 1000, q.name); assert.deepEqual(x.seasons.map((s) => s.season), w.seasons, q.name)
    x.seasons.forEach((s, i) => { near(s.counts_for, w.counts[i], 1000, `${q.name} ${s.season}`); assert.equal(!!s.option, w.stays[i] != null || s.option === 'both sides must agree', `${q.name} ${s.season}`) })
    if (w.ext != null) { near(of(a, 'extnet').value, w.ext, 1000, q.name); near(x.extension_not_started.worth_minus_pay + x.deal_he_is_on.worth_minus_pay, x.worth_minus_pay, 2, q.name); assert.match(a.text, /is an extension that has not started/) }
    // the label on his tab, the same words, said as the model's
    if (w.call != null) { const l = a.label, size = SP.CALLED[w.call]; assert.deepEqual([l.label, l.size ?? l.label], [w.end ? `${w.end} 5 value contract` : size, size], q.name); assert.ok(a.text.includes(`The label on his Value tab: ${l.label}`) && /^the model has him as/.test(l.say), q.name); if (w.n > 1) { near(l.worth_a_season, w.worth / w.span, 1000, q.name); near(l.paid_a_season, w.pay / w.span, 1000, q.name) } } else assert.ok(!a.label, q.name)
    assert.match(x.missed_games_ahead, /none forecast/, q.name); assert.match(a.text, /no missed games/)
    // the same with injuries ignored, and said as a what-if only where it makes a difference
    const z = well[q.id], y = x.injuries_ignored
    near(of(a, 'dealedgewell').value, z.edge, 5000, q.name); near(of(a, 'dealnetwell').value, z.net, 1000, q.name); near(y.worth_minus_pay, z.net, 1000, q.name); near(y.worth, z.worth, 1000, q.name); near(of(a, 'worthwell').value, y.this_season_worth, 0, q.name); assert.equal(y.rank, z.rank, q.name)
    if (Math.abs(Math.abs(z.net - w.net) - 5e6) > 2000) assert.equal(/What if nobody had been hurt/.test(a.text), Math.abs(z.net - w.net) > 5e6, q.name)
    if (w.likely) x.seasons.slice(1).forEach((s, i) => s.likely_percent_of_cap.forEach((v, k) => near(v, 100 * w.likely[i][k], 0.051, `${q.name} ${s.season} range`)))
    if (w.seasons.length > 1) assert.ok(a.text.includes('His whole contract, ') && a.read_this.some((r) => r.startsWith('Best and worst contracts')), q.name)
  }
  const order = [...mine].sort((a, b) => players[b.id].edge - players[a.id].edge).map((q) => q.name)
  const best = await ask({ stat: 'best contracts', top: 10 }), worst = await ask({ stat: 'worst contracts', top: 10 })
  assert.deepEqual(best.players.map((p) => p.name), order.slice(0, 10)); assert.deepEqual(worst.players.map((p) => p.name), order.slice(-10).reverse())
  assert.ok(best.stat.key === 'dealedge' && best.total === mine.length && /extension counted/.test(best.text + worst.text))
  const ext = await ask({ stat: 'extension', order: 'low' }); assert.ok(ext.stat.key === 'extnet' && ext.total === mine.filter((q) => players[q.id].ext != null).length && ext.players.every((p) => p.from > NOW), ext.text)
  const heal = await ask({ stat: 'worst contracts without injuries', top: 10 }), up = [...mine].sort((a, b) => well[a.id].edge - well[b.id].edge).map((q) => q.name)
  assert.ok(heal.stat.key === 'dealedgewell' && heal.players.every((p, i) => p.name === up[i] && p.with_injuries != null), heal.text)
  const one = await ask({ stat: 'worth if healthy', top: 5 }); assert.ok(one.stat.key === 'worthwell' && one.players.every((p) => p.value > 0), one.text)
  const old = await ask({ stat: 'best contracts', season: '2015-16' }); assert.ok(old.bad && /surplus/.test(old.text), old.text)
  const card = await ask({ player: order.at(-1) }, 'nba_get_player_profile'); near(card.contract_value.whole_contract_worth_minus_pay, players[mine.find((q) => q.name === order.at(-1)).id].net, 1000, 'on his card'); assert.match(card.text, /His whole contract, through/)
  const q = await ask({ dataset: 'nba_players', sort: { by: 'whole_contract', order: 'low' }, limit: 3 }, 'savant_query'); assert.ok(!q.bad && q.rows.length === 3 && q.text.includes(G.MONEY.dealnet.not), q.text)
  // players with enough minutes to qualify, so not always the list's own first three
  for (const r of q.rows) near(r.whole_contract ?? r.fields?.whole_contract, players[mine.find((x) => x.name === r.name).id].net, 1000, r.name)
})

test('every number goes out with its meaning, and the words are the guide\'s', async () => {
  const cut = (t) => t.replace(/\s+The model’s view, not a verdict\.$/, ''), all = await ask({}), keys = all.per_1m.map((m) => m.key)
  assert.deepEqual(all.money.map((m) => m.key), Object.keys(G.MONEY)); assert.equal(all.read_this.length, G.RULES.length)
  for (const m of all.money) { const g = G.MONEY[m.key]; assert.deepEqual([m.label, m.means, m.how, m.use, m.not_for], [g.label, cut(g.what), g.how, g.use, g.not]); assert.ok(all.text.includes(`${m.key} = ${g.label}`), m.key) }
  assert.deepEqual(keys, Object.keys(SP.STATS).filter((k) => SP.counts(k)).sort((a, b) => keys.indexOf(a) - keys.indexOf(b)), 'a counted stat is missing from the guide')
  for (let i = 0; i < keys.length; i += 8) {
    const a = await ask({ player: 'Nikola Jokić', season: '2025-26', stat: keys.slice(i, i + 8).join(',') })
    assert.equal(a.stats.length, Math.min(8, keys.length - i))
    for (const x of a.stats) for (const k of ['means', 'how', 'use', 'not_for']) assert.ok(x[k]?.length > 10, `${x.key}.${k}`)
  }
  for (const x of (await ask({ player: 'Nikola Jokić', stat: 'pts' })).numbers) for (const k of ['label', 'unit', 'display', 'means', 'how', 'use', 'not_for']) assert.ok(x[k], `${x.key}.${k}`)
  const b = await ask({ stat: 'pts', top: 3 })
  assert.ok(b.stat.means && b.text.includes(b.stat.not_for) && b.pools.similar_pay && b.pools.league)
})

test('questions as people ask them', async () => {
  const to = async (stat, key, more = {}) => { const a = await ask({ stat, top: 3, ...more }); assert.ok(!a.bad, `${stat}: ${a.text}`); assert.equal(a.stat.key, key, stat); return a }
  for (const [q, k] of [['worth', 'worth'], ['Worth minus pay', 'yearnet'], ['surplus value', 'yearnet'], ['contract value', 'worthfull'], ['Worth over a full season', 'worthfull'], ['surplus', 'surplus'], ['Worth, missed games counted', 'worth'], ['best contracts this season', 'yearedge'], ['this season alone', 'yearnet'], ['new deal', 'deal3'], ['next contract', 'deal3'], ['new 5-year deal', 'deal5'], ['4 year contract', 'deal4'], ['cap share', 'capshare'], ['Championship value', 'titleodds'], ['title odds', 'titleodds'], ['his team\'s title odds', 'homeodds'], ['Title chance he adds to his team', 'homeodds'], ['best players', 'addpg'], ['points added per game', 'addpg'], ['pts', 'pts'], ['Points per $1M', 'pts'], ['points per million', 'pts'],
    ['pm_blk', 'blk'], ['Blocks / 75', 'blk'], ['3-pointers per $1M', 'tp3'], ['VORP per $1M', 'vorp'], ['assists', 'ast75'], ['steals per $1 million of salary', 'stl']]) await to(q, k)
  const worst = await to('worst contracts', 'dealedge'), best = await to('best contracts', 'dealedge')
  assert.ok(worst.players[0].value < 0 && best.players[0].value > 0 && worst.order === 'least first')
  // the same two for this season by itself, where each row says both sides of the difference and rookies are priced on what they are now
  const low = await to('worst contracts this season', 'yearedge'), high = await to('best contracts this season', 'yearedge', { top: 50 })
  assert.ok(low.order === 'least first' && low.players[0].value < 0 && high.players.every((p, i, a) => !i || p.value <= a[i - 1].value) && high.players.every((p) => Math.abs(p.worth_over_a_full_season - p.that_pay_usually_gets - p.value) <= 2), JSON.stringify(high.players[0]))
  assert.ok(high.read_this.some((r) => /^Best and worst contracts:/.test(r)) && high.read_this.some((r) => /^Rookie and minimum deals:/.test(r)), high.read_this.join().slice(0, 300))
  const pct = await to('ast', 'ast75'); assert.ok(pct.notes.some((n) => /counted by the same thing/.test(n)))        // assist % is counted by assists
  const no = await ask({ stat: 'rapm3' }); assert.ok(no.bad && /no per-\$1M number\. Three seasons/.test(no.text), no.text)
  const typo = await ask({ stat: 'zzz' }); assert.ok(typo.bad && /Money: salary/.test(typo.text))
  for (const stat of ['worth', 'points per $1M', 'contract value']) { const a = await ask({ stat }, 'nba_leaderboard'); assert.ok(a.bad && /nba_contract_value/.test(a.text), a.text) }
  const early = await ask({ stat: 'worth', season: '1998-99' }); assert.ok(early.bad && /starts in 2005-06/.test(early.text), early.text)
  const none = await ask({ stat: 'defl', season: '2005-06' }); assert.ok(none.bad && /it starts in 2016-17/.test(none.text), none.text)
  assert.ok((await ask({ stat: 'salary', season: '1983-84' })).bad)
  const big = await to('salary', 'salary', { position: 'center', top: 50 }), team = await to('surplus', 'surplus', { team: 'Celtics', top: 50 })
  assert.ok(big.players.every((p) => p.position === 'Center') && team.players.every((p) => p.team === 'BOS') && team.players.length > 5)
})

test('what an assistant could get wrong is said in the answer', async () => {
  const doc = file(NOW), has = (a, name) => a.read_this.some((r) => r.startsWith(name + ':')), pick = (f) => doc.players.find((q) => q.worth != null && f(q))
  const rookie = await ask({ player: pick((q) => q.deal === 'rookie').id }), apart = pick((q) => q.reading === 'apart'), even = pick((q) => q.reading === 'even')
  assert.ok(has(rookie, 'Rookie and minimum deals') && rookie.player.kind_of_deal === 'rookie scale')
  const a = await ask({ player: apart.id }), e = await ask({ player: even.id })
  assert.ok(has(a, 'Two methods') && /give both and lean on neither/.test(a.text) && of(a, 'surplus').reading_means === 'the two methods disagree')
  assert.ok(/too close to call/.test(e.text) && of(e, 'surplus').usual_miss > Math.abs(of(e, 'surplus').value))
  for (const x of [rookie, a, e]) assert.ok(has(x, 'The model’s view') && has(x, 'Worth looks back, a new deal looks ahead') && has(x, 'The season under way') && x.how_it_tested.worth)
  // a loss, and a stat where more is worse
  const lost = doc.per.onoffadj.t.findIndex((t, i) => t < -20 && doc.players[i].games > 20), l = await ask({ player: doc.players[lost].id, stat: 'onoffadj,tov75' })
  assert.ok(l.stats[0].value < 0 && has(l, 'Below zero') && l.stats[1].no_percentile && l.stats[1].similar_pay_percentile === undefined && /not ranked/.test(l.text))
  const t = await ask({ stat: 'tov75' }); assert.ok(t.notes.some((n) => /not a ranking/.test(n)) && t.players.every((p) => p.league_percentile === undefined))
  // under the minimum, and nobody on file: blank with the reason, never zero
  const small = doc.players.find((q) => q.salary < doc.floor)
  if (small) { const s = await ask({ player: small.id, stat: 'pts' }); assert.ok(!of(s, 'worth') && s.stats[0].value === null && /full season's minimum/.test(s.stats[0].why_blank), s.text) }
  // a price over the most a contract can start at says so
  const star = Object.entries(FORE.players).find(([id, p]) => p.w[0] > 0.4 && doc.players.some((q) => q.id === id))
  if (star) assert.ok((await ask({ player: star[0] })).notes.some((n) => /35% of the (projected )?\d{4}-\d\d cap/.test(n)))
  // a board of losses runs from the biggest loss, whatever each man is paid
  const low = await ask({ stat: 'onoffadj', order: 'low', top: 10 })
  assert.deepEqual(low.players.map((p) => p.season_total), low.players.map((p) => p.season_total).slice().sort((x, y) => x - y))
})

test('his card and savant_query carry it too, with where the meaning is', async () => {
  const c = await ask({ player: 'Jayson Tatum' }, 'nba_get_player_profile'), a = await ask({ player: 'Jayson Tatum' })
  assert.equal(c.contract_value.worth, of(a, 'worth').value); assert.equal(c.contract_value.new_3_year_deal_a_year, of(a, 'deal3').value); assert.match(c.text, /nba_contract_value says what each means/)
  const q = await ask({ dataset: 'nba_players', where: [{ stat: 'worth_minus_pay', op: 'gte', value: 2e7 }], sort: { by: 'new_deal' }, limit: 5 }, 'savant_query'), doc = file(NOW)
  assert.ok(!q.bad, q.text)
  for (const r of q.rows) { const mine = doc.players.find((p) => p.name === r.name); assert.equal(r.worth_minus_pay ?? r.fields?.worth_minus_pay, mine.surplus, r.name) }
  assert.ok(q.text.includes(G.MONEY.surplus.not) && q.text.includes(G.MONEY.deal3.use))
})

test('wce_check_numbers reads the answers', async () => {
  const a = await ask({ player: 'Jayson Tatum', stat: 'ast75' }), m = (v) => '$' + (v / 1e6).toFixed(1) + 'M', s = a.stats[0], src = { tool: 'nba_contract_value', args: { player: 'Jayson Tatum', stat: 'ast75' } }
  const other = s.similar_pay_percentile === s.league_percentile ? null : s.league_percentile
  const r = await ask({ checks: [{ ...src, stat: 'worth', value: m(of(a, 'worth').value) }, { ...src, stat: 'deal3', value: m(of(a, 'deal3').value) }, { ...src, stat: 'ast75', value: s.display, percentile: s.similar_pay_percentile, pool: 'players paid like him' }, { ...src, stat: 'salary', value: `$${(of(a, 'salary').value / 1e6).toFixed(0)} million` },
    { ...src, stat: 'worth', value: m(of(a, 'worth').value + 2e6) }, ...(other ? [{ ...src, stat: 'ast75', percentile: other, pool: 'similar pay' }] : [])] }, 'wce_check_numbers')
  assert.ok(!r.bad, r.text)
  assert.deepEqual(r.checks.map((x) => x.verdict === 'pass'), [true, true, true, true, false, ...(other ? [false] : [])], r.text)
})

test('a season that failed the overnight check: salaries and the reason, and no worth or per $1M', async () => {
  // public/ as it is, with the hold the nightly gate writes
  const pub = mkdtempSync(path.join(tmpdir(), 'held-')), out = mkdtempSync(path.join(tmpdir(), 'held-out-'))
  try {
    for (const f of readdirSync(PUB)) if (f !== 'contract-value') symlinkSync(path.join(PUB, f), path.join(pub, f))
    mkdirSync(path.join(pub, 'contract-value')); cpSync(path.join(PUB, 'contract-value'), path.join(pub, 'contract-value'), { recursive: true })
    writeFileSync(path.join(pub, 'contract-value', 'model.json'), JSON.stringify({ ...MODEL, hold: { season: NOW, why: 'test' } }))
    writeFileSync(path.join(pub, 'contract-value', 'forecast.json'), JSON.stringify({ hold: 'test' }))
    const b = buildContractApi({ publicDir: pub, html: readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8'), only: [NOW] })
    assert.equal(b.deals, null); assert.ok(b.seasons[NOW].held && b.seasons[NOW].players.every((q) => q.worth === undefined && q.salary > 0) && !Object.keys(b.seasons[NOW].per).length)
    writeContractApi({ publicDir: pub, dist: out, only: [NOW] })
    serve = out
    // a fresh server: the files are kept in memory for ten minutes
    const { contractValue } = await import('../../api/_value.js?held')
    const a = await contractValue({ player: 'Jayson Tatum', stat: 'pts' })
    assert.ok(a.structured.numbers.every((x) => !/worth|surplus|deal/.test(x.key)) && a.structured.stats[0].value === null, a.text)
    assert.match(a.text, /failed a check overnight/)
    await assert.rejects(() => contractValue({ stat: 'worth' }), /failed a check overnight/)
    await assert.rejects(() => contractValue({ stat: 'deal3' }), /held back/)
    // the title chances held back by themselves: his card says nothing of them, the board says why, championship value stands
    writeFileSync(path.join(pub, 'contract-value', 'model.json'), JSON.stringify(MODEL)); writeFileSync(path.join(pub, 'contract-value', 'own.json'), JSON.stringify({ season: NOW, hold: 'test' })); writeContractApi({ publicDir: pub, dist: out, only: [NOW] })
    const again = await import('../../api/_value.js?own'), one = await again.contractValue({ player: 'Jayson Tatum' })
    assert.ok(!one.structured.numbers.some((x) => x.key === 'homeodds') && one.structured.numbers.some((x) => x.key === 'titleodds'))
    await assert.rejects(() => again.contractValue({ stat: 'homeodds' }), /held back right now/)
  } finally { serve = dist; rmSync(pub, { recursive: true, force: true }); rmSync(out, { recursive: true, force: true }) }
})
