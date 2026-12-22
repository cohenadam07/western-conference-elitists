// tools/savant-rapm/check.mjs: RAPM (3-year and season), NBA Savant 2.14.0.
//
//   node --test tools/savant-rapm/check.mjs      (part of npm run check:savant)
//
// 1. The math, its second calculation and its gate: test_rapm.py. The nightly refit and what it does when a check
//    fails: test_live.py.
// 2. The files: every finished season's cells are its fit's own numbers (seed/ext-rapm), offense + defense is the total,
//    and the breakdown's steps add up to the bar, exactly, for every player since 2003-04.
// 3. The connector holds the page's numbers: values, ranges, percentiles (the page's midrank), the breakdown, the
//    career, the query, and plain "RAPM" meaning the 3-year number.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import http from 'node:http'
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { readPageConfig, writeAll } from '../../scripts/lib/savant-api.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const dist = mkdtempSync(path.join(os.tmpdir(), 'savant-rapm-'))
writeAll({ publicDir: PUB, dist, log: () => {} })
const json200 = (res, body) => { res.writeHead(200, { 'content-type': 'application/json', connection: 'close' }); res.end(body) }
const html200 = (res) => { res.writeHead(200, { 'content-type': 'text/html', connection: 'close' }); res.end('<!doctype html><title>WCE</title>') }
const over = new Map()                  // a file a test stands in for
const cdn = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0])
  if (over.has(url)) return json200(res, JSON.stringify(over.get(url)))
  if (/^\/(savant-ext|contracts)\/[\w/.-]+\.json$/.test(url)) {
    const f = path.join(PUB, url)
    return existsSync(f) ? json200(res, readFileSync(f)) : html200(res)
  }
  const file = path.join(dist, url)
  if (!file.startsWith(dist)) return html200(res)
  if (existsSync(file) && statSync(file).isFile()) return json200(res, readFileSync(file))
  if (existsSync(`${file}.gz`)) return json200(res, gunzipSync(readFileSync(`${file}.gz`)))
  return html200(res)
})
const listen = (server) => new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server.address().port)))
let client
before(async () => {
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${await listen(cdn)}`
  const mcp = await import('../../api/mcp.js')
  const server = mcp.buildServer({ state: 'valid', id: 'abcdef012345' })
  const [a, b] = InMemoryTransport.createLinkedPair()
  await server.connect(a)
  client = new Client({ name: 'check', version: '0' })
  await client.connect(b)
})
after(async () => { await client.close(); cdn.close(); rmSync(dist, { recursive: true, force: true }) })
const raw = async (name, args) => client.callTool({ name, arguments: args })
const call = async (name, args) => { const r = await raw(name, args); if (r.isError) throw new Error(r.content.map((c) => c.text).join('\n')); return r.structuredContent ?? JSON.parse(r.content.map((c) => c.text).join('')) }
const errorOf = async (name, args) => { const r = await raw(name, args); assert.ok(r.isError, `${name} should refuse`); return r.content.map((c) => c.text).join('\n') }

const extFile = (s, d = 's') => JSON.parse(readFileSync(path.join(PUB, 'savant-ext', d, `${s}.json`), 'utf8'))
const seed = (s) => JSON.parse(readFileSync(path.join(ROOT, 'pipeline/basketball/seed/ext-rapm', `${s}.json`), 'utf8'))
const archive = JSON.parse(readFileSync(path.join(PUB, 'savant-data.json'), 'utf8')).data
const cellOf = (doc, id, key) => { const r = (doc.players[String(id)] || {}).season; return (r && r[doc.keys.indexOf(key)]) || null }
const midrank = (v, pool) => { let less = 0, eq = 0; for (const x of pool) { if (x < v) less++; else if (x === v) eq++ } return Math.max(1, Math.min(99, Math.floor(100 * (less + 0.5 * eq) / pool.length + 0.5))) }
const near = (a, b, tol, what) => assert.ok(Math.abs(a - b) <= tol, `${what}: ${a} is not ${b}`)
const S = '2025-26'
const SEASONS = Array.from({ length: 23 }, (_, i) => `${2003 + i}-${String(2004 + i).slice(2)}`)
const PARTS = { season_fit: ['rapm1', 'orapm1', 'drapm1', 's'], rapm3: ['rapm3', 'orapm3', 'drapm3', 'y3'] }
const SGA = '1628983'
const py = (f) => execFileSync('python3', ['-W', 'ignore', path.join(ROOT, 'tools/savant-rapm', f)], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] })

test('the math, the second calculation and the gate (test_rapm.py)', () => { assert.match(py('test_rapm.py'), /passed/) })
test('the nightly refit, and what it does when a check fails (test_live.py)', () => { assert.match(py('test_live.py'), /passed/) })

test('every finished season: the page\'s cells are the fit\'s, and every breakdown adds up', () => {
  let cells = 0, panels = 0
  for (const s of SEASONS) {
    const d = extFile(s), pn = extFile(s, 'panels'), fit = seed(s)
    const at = Object.fromEntries(fit.cols.map((c, i) => [c, i]))
    for (const [part, [kt, ko, kd, pk]] of Object.entries(PARTS)) {
      if (!fit[part]) { assert.ok(s < '2005-06' && part === 'rapm3', `${s}: ${part}`); assert.ok(!Object.values(d.players).some((w) => w.season && w.season[d.keys.indexOf(kt)]), `${s}: no 3-year number before 2005-06`); continue }
      for (const id of Object.keys(d.players)) {
        const r = fit[part].players[id], t = cellOf(d, id, kt)
        if (!r) { assert.equal(t, null, `${s} ${id}: no fit, no number`); continue }
        const [o, e] = [cellOf(d, id, ko), cellOf(d, id, kd)]
        assert.deepEqual([o[0], e[0], o[1], e[1]], [r[at.o], r[at.d], r[at.poss_o], r[at.poss_d]], `${s} ${id}`)
        near(t[0], r[at.o] + r[at.d], 0.0051, `${s} ${id}: offense + defense`)
        assert.deepEqual([kt, ko, kd].map((k) => cellOf(d, id, `${k}_moe`)[0]), [r[at.moe_t], r[at.moe_o], r[at.moe_d]], `${s} ${id}: ranges`)
        cells++
        const p = (pn.players[id] || {}).rp
        if (!p || !p[pk]) { assert.ok(r[at.o_margin] == null || r[at.d_margin] == null, `${s} ${id}: a panel is missing`); continue }
        const add = ([m, tm, op, pull]) => m - tm + op - pull
        near(add(p[pk].o), o[0], 1e-9, `${s} ${id}: offense steps`)
        near(add(p[pk].d), e[0], 1e-9, `${s} ${id}: defense steps`)
        assert.equal(p[pk].moe, r[at.moe_t])
        panels++
      }
    }
    // qualified players without it would be a hole in the card
    if (s >= '2003-04') { const none = archive[s].players.filter((p) => p.qualified && !cellOf(d, p.id, 'rapm1')); assert.equal(none.length, 0, `${s}: ${none.map((p) => p.name)}`) }
  }
  assert.ok(cells > 20000 && panels > 20000, `${cells} cells, ${panels} panels`)
})

test('the page: labels, thresholds, the ± key and the start years', () => {
  const { cfg } = readPageConfig(readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8'))
  const m = Object.fromEntries(cfg.metrics.filter((x) => /rapm/.test(x.key)).map((x) => [x.key, x]))
  assert.deepEqual(Object.keys(m).sort(), ['drapm1', 'drapm3', 'orapm1', 'orapm3', 'rapm1', 'rapm3'], 'the half-widths are not stats of their own')
  assert.equal(m.rapm3.label, '3-year RAPM'); assert.equal(m.rapm1.label, 'Season RAPM')
  for (const k of Object.keys(m)) { assert.equal(m[k].band, `${k}_moe`); assert.equal(m[k].first, k.endsWith('3') ? '2005-06' : '2003-04') }
  assert.deepEqual([m.rapm3.thr, m.rapm1.thr, m.orapm3.thr, m.drapm3.thr, m.orapm1.thr, m.drapm1.thr], [4000, 3000, 3000, 7000, 2100, 7000])
  assert.ok(cfg.metrics.findIndex((x) => x.key === 'rapm3') < cfg.metrics.findIndex((x) => x.key === 'rapm1'), 'the headline comes first')
})

test('nba_leaderboard: the season file ranked the page\'s way, each with his range', async () => {
  const d = extFile(S)
  const q = archive[S].players.filter((p) => p.qualified)
  const pool = (k) => q.map((p) => cellOf(d, p.id, k)).filter(Boolean).map((c) => c[0])
  const lb = await call('nba_leaderboard', { stat: 'RAPM', season: S, top: 25, columns: ['drapm3', 'Season RAPM'] })
  assert.equal(lb.stat.key, 'rapm3', 'plain RAPM is the 3-year number')
  const p3 = pool('rapm3'), pd = pool('drapm3')
  assert.deepEqual(lb.players.map((p) => p.value), [...p3].sort((a, b) => b - a).slice(0, 25))
  for (const p of lb.players) {
    const c = cellOf(d, p.id, 'rapm3'), w = cellOf(d, p.id, 'rapm3_moe')[0], e = cellOf(d, p.id, 'drapm3')
    assert.equal(p.value, c[0]); assert.equal(p.percentile, midrank(c[0], p3))
    assert.equal(p.range_90.plus_minus, w); near(p.range_90.low, c[0] - w, 0.0051, 'low'); near(p.range_90.high, c[0] + w, 0.0051, 'high')
    assert.equal(p.columns[0].value, e[0]); assert.equal(p.columns[0].percentile, midrank(e[0], pd)); assert.equal(p.columns[0].range_90.plus_minus, cellOf(d, p.id, 'drapm3_moe')[0])
  }
  assert.ok(lb.notes.some((n) => /90% range for his true value/.test(n)), 'says what the ± is')
  const pts = await call('nba_leaderboard', { stat: 'pts', season: S, top: 3 })
  assert.ok(!pts.players.some((p) => p.range_90) && !pts.notes.some((n) => /90% range/.test(n)), 'only RAPM carries one')
  assert.match(await errorOf('nba_leaderboard', { stat: 'rapm3', season: '2004-05' }), /2005-06/)
  assert.match(await errorOf('nba_leaderboard', { stat: 'rapm1', season: '2002-03' }), /2003-04/)
})

test('the profile, the breakdown, the career and the query agree with the files', async () => {
  const d = extFile(S), pn = extFile(S, 'panels').players[SGA].rp
  const pf = await call('nba_get_player_profile', { player: SGA, season: S })
  for (const k of ['rapm3', 'orapm3', 'drapm3', 'rapm1', 'orapm1', 'drapm1']) {
    const x = pf.stats.find((y) => y.key === k), c = cellOf(d, SGA, k)
    assert.equal(x.value, c[0], k); assert.equal(x.range_90.plus_minus, cellOf(d, SGA, `${k}_moe`)[0], k)
    assert.equal(x.low_sample, k === 'drapm1', `${k}: low sample`)
  }
  assert.ok(!pf.stats.some((x) => /_moe$/.test(x.key)), 'the half-widths are not listed as stats')
  const b = (await call('nba_player_splits', { player: SGA, season: S, view: 'rapm_breakdown' })).breakdown.data
  for (const [k, p, key] of [['three_year', pn.y3, 'rapm3'], ['season', pn.s, 'rapm1']]) {
    const t = b[k].total
    near(t.with_him_on + t.teammates + t.opponents + t.pull, t.rating, 0.0051, `${k}: the steps add up`)
    near(t.rating, cellOf(d, SGA, key)[0], 0.0051, `${k}: to the bar`)
    assert.deepEqual([b[k].offense.with_him_on, b[k].defense.teammates], [p.o[0], -p.d[1]])
  }
  assert.match(await errorOf('nba_player_splits', { player: 'Tim Duncan', season: '1998-99', view: 'rapm_breakdown' }), /2003-04/)
  const car = (await call('nba_player_career', { player: 'LeBron James', stats: ['rapm3', 'rapm1'] })).series
  assert.equal(car[0].seasons[0].season, '2005-06'); assert.equal(car[1].seasons[0].season, '2003-04')
  for (const sr of car) for (const x of sr.seasons.filter((y) => y.season <= S)) { const f = extFile(x.season); assert.equal(x.value, cellOf(f, 2544, sr.key)[0], x.season); assert.equal(x.range_90.plus_minus, cellOf(f, 2544, `${sr.key}_moe`)[0]) }
  const qy = await call('savant_query', { dataset: 'nba_players', season: S, stats: ['rapm3'], sort: { by: 'rapm3', on: 'value' }, limit: 3 })
  assert.equal(qy.rows[0].id, SGA); assert.equal(qy.rows[0].stats.rapm3.value, cellOf(d, SGA, 'rapm3')[0]); assert.equal(qy.rows[0].stats.rapm3.range_90.plus_minus, cellOf(d, SGA, 'rapm3_moe')[0])
})

test('the Data Room\'s player-season table carries the same numbers, each column defined', async () => {
  const { EXTRA } = await import('../../pipeline/dataroom/parquet_sources.mjs')
  const T = EXTRA['nba.player_seasons'], t = await T.read(S), d = extFile(S)
  const at = (c) => t.columns.indexOf(c)
  const cols = t.columns.filter((c) => /rapm/.test(c))
  assert.equal(cols.length, 14)
  for (const c of cols) assert.ok(T.dictionary[c] && T.dictionary[c].definition && T.dictionary[c].first_season, `${c}: no dictionary entry`)
  assert.ok(t.rows.every((r) => r.length === t.columns.length))
  for (const r of t.rows) for (const c of cols.filter((x) => !/_poss$/.test(x))) assert.equal(r[at(c)], (cellOf(d, r[0], c) || [null])[0], `${r[1]} ${c}`)
  const old = await T.read('1998-99')
  assert.ok(old.rows.every((r) => cols.every((c) => r[old.columns.indexOf(c)] === null)), 'null before 2003-04')
})

test('this season: on a night the fit is held back, the board and the breakdown say why; otherwise they answer', async () => {
  const { clearExt } = await import('../../api/_basketball-ext.js')
  const LIVE = JSON.parse(readFileSync(path.join(PUB, 'savant-current.json'), 'utf8')).seasons[0]
  // the live file is rewritten by every refresh, so the test makes both nights itself, from the page's file and 2025-26's cells
  const d = extFile(LIVE), pn = extFile(LIVE, 'panels'), was = extFile(S), wasPn = extFile(S, 'panels')
  const RK = was.keys.filter((k) => /rapm/.test(k))
  const other = d.keys.filter((k) => !RK.includes(k))
  const night = (held) => {
    const keys = [...other, ...RK]
    const players = Object.fromEntries(Object.entries(d.players).map(([id, w]) => [id, { ...w, season: w.season && [...other.map((k) => w.season[d.keys.indexOf(k)]), ...RK.map((k) => (held ? null : cellOf(was, id, k)))] }]))
    for (const w of Object.values(players)) for (const win of Object.keys(w)) if (win !== 'season') w[win] = [...other.map((k) => d.players && w[win][d.keys.indexOf(k)]), ...RK.map(() => null)]
    const why = 'RAPM is not shown this season yet: it is held back until its nightly fit passes every check.'
    return [{ ...d, keys, players, withheld: { ...Object.fromEntries(Object.entries(d.withheld || {}).filter(([k]) => !RK.includes(k))), ...(held ? Object.fromEntries(RK.map((k) => [k, why])) : {}) } },
      { ...pn, players: Object.fromEntries(Object.entries(pn.players).map(([id, p]) => { const { rp, ...rest } = p; const y = (wasPn.players[id] || {}).rp; return [id, held || !y ? rest : { ...rest, rp: y }] })) }]
  }
  const put = (held) => { const [a, b] = night(held); over.set(`/savant-ext/s/${LIVE}.json`, a); over.set(`/savant-ext/panels/${LIVE}.json`, b); clearExt() }
  try {
    put(true)
    assert.match(await errorOf('nba_player_splits', { player: SGA, season: LIVE, view: 'rapm_breakdown' }), /held back until its nightly fit passes every check/)
    assert.match(await errorOf('nba_leaderboard', { stat: 'RAPM', season: LIVE }), /held back until its nightly fit passes every check/)
    const pf = await call('nba_get_player_profile', { player: SGA, season: LIVE })
    assert.ok(!pf.stats.some((x) => /rapm/.test(x.key) && x.value != null), 'never a zero or an old number')
    put(false)
    const lb = await call('nba_leaderboard', { stat: 'RAPM', season: LIVE, top: 5 })
    assert.equal(lb.stat.key, 'rapm3'); assert.ok(lb.players.every((p) => p.range_90.plus_minus > 0))
    const b = (await call('nba_player_splits', { player: SGA, season: LIVE, view: 'rapm_breakdown' })).breakdown.data
    assert.equal(b.three_year.total.rating, cellOf(was, SGA, 'rapm3')[0])
  } finally { over.clear(); clearExt() }
})
