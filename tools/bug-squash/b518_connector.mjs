// tools/bug-squash/b518_connector.mjs: B518, B537, B542, B547, B548 (Dec 2026): five answers of the connector.
//
//   node --test tools/bug-squash/b518_connector.mjs
//
//   B518  leaderboards put men with 1 to 5 tries first, unmarked (Mitchell Robinson, 3.00 on 2 possessions)
//   B537  NFL Coaching's tempo board ranked George Seifert 2nd on one season with a tempo
//   B542  the injury report said no teammate changed when nobody had been compared
//   B547  savant_sql refused count(*) on the largest tables
//   B548  savant_query's rows did not say that pts is points per 75
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, mkdtempSync, readFileSync, statSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { buildSavantApi } from '../../scripts/lib/savant-api.mjs'
import { readSavantDataForChecks } from '../../scripts/lib/savant-merge.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..'), PUB = path.join(ROOT, 'public')
const data = readSavantDataForChecks(PUB), LIVE = data.current.season
const files = JSON.parse(JSON.stringify(buildSavantApi({ data, html: readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8'), valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const proj = JSON.parse(readFileSync(path.join(PUB, 'savant-proj.json')))

const html = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')

const send = (res, body) => { res.writeHead(200, { 'content-type': 'application/json', connection: 'close' }); res.end(body) }
const miss = (res) => { res.writeHead(404, { connection: 'close' }); res.end('not found') }
const cdn = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0])
  if (url.startsWith('/savant-api/basketball/v1/')) {
    const p = url.replace('/savant-api/basketball/v1/', ''), season = p.match(/^seasons\/(.+)\.json$/)
    const body = p === 'meta.json' ? files.meta : p === 'players.json' ? files.players : season ? files.seasons[season[1]] : null
    return body ? send(res, JSON.stringify(body)) : miss(res)
  }
  const f = path.join(PUB, url)
  if (!f.startsWith(PUB)) return miss(res)
  if (existsSync(`${f}.gz`)) return send(res, gunzipSync(readFileSync(`${f}.gz`)))
  return existsSync(f) && statSync(f).isFile() ? send(res, readFileSync(f)) : miss(res)
})
let client, tools
before(async () => {
  await new Promise((r) => cdn.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  const { buildServer } = await import('../../api/mcp.js')
  const [a, b] = InMemoryTransport.createLinkedPair()
  await buildServer({ state: 'valid', id: 'b518-check', tier: 'founder' }).connect(a)
  client = new Client({ name: 'b518-check', version: '0' })
  await client.connect(b)
  tools = (await client.listTools()).tools
})
after(async () => { await client?.close(); cdn.close() })
const call = async (name, args) => { const r = await client.callTool({ name, arguments: args }); return { error: !!r.isError, text: r.content.map((c) => c.text).join('\n'), s: r.structuredContent } }


const pool = files.meta.metrics
const past = files.meta.seasons.find((s) => ((files.seasons[s].qualified || {}).league || 0) >= 200)

test('B518: nobody under a stat\'s sample line is ranked above a man over it, and each is marked', async () => {
  let marked = 0
  for (const [stat, season] of [['midfg', past], ['midfg', LIVE], ['rimfg', LIVE], ['c3pct', past], ['ts', past], ['tp3', past]]) {
    const r = await call('nba_leaderboard', { stat, season, top: 100, estimate: 'raw' })
    assert.ok(!r.error, r.text)
    const m = pool.find((x) => x.key === stat), low = r.s.players.map((p) => p.low_sample)
    assert.deepEqual(low, [...low].sort((a, b) => a - b), `${stat} ${season}: a small sample above a full one`)
    // the sample itself, read straight from the files, not through the connector's rule
    const ext = m.ext ? JSON.parse(readFileSync(path.join(PUB, `savant-ext/s/${season}.json`))) : null
    for (const p of r.s.players) {
      const n = ext ? ext.players[p.id].season[ext.keys.indexOf(stat)][1] : data.data[season].players.find((x) => String(x.id) === p.id).m[stat].season.n
      assert.equal(p.low_sample, n < m.lowSampleBelow, `${stat} ${season} ${p.name}: ${n} of ${m.lowSampleBelow}`)
    }
    if (low.some(Boolean)) { marked++; assert.match(r.text, /\[low sample\]/); assert.match(r.s.notes.join(' '), /ranked after everyone over it/) }
  }
  assert.ok(marked >= 3, 'no board had a small sample to test')
})

test('B518: the page ranks by the same rule', () => {
  const src = html.match(/function lbLow\(p,m\)\{[\s\S]*?\n\}/)[0]
  const lbLow = new Function('LB', 'lbSettling', 'settleEst', 'smpl', 'lbWhole', 'lbPer', `${src}; return lbLow`)
  const at = (n, est, per) => lbLow({ window: 'season', season: 'x' }, () => est, () => est, () => n, () => false, () => !!per)({}, { key: 'k', thr: 150 })
  assert.equal(at(2, false), true); assert.equal(at(150, false), false); assert.equal(at(null, false), false)
  assert.equal(at(2, true), false, 'a number shown where it is likely to settle is not low')
  assert.equal(at(2, false, true), false, 'a count divided by pay (per $1M) has no sample line')
  assert.ok(html.includes('return a.low-b.low ||'), 'lbRender sorts small samples last')
})

test('B542: a man nobody was compared with is not said to have changed nobody', async () => {
  const r = await call('nba_injury_report', { limit: 60 })
  assert.ok(!r.error, r.text)
  assert.doesNotMatch(r.text, /No teammate showed a clear change/)
  assert.doesNotMatch(readFileSync(path.join(PUB, 'savant-fantasy.js'), 'utf8'), /No teammate showed a clear change/)
})

test('B547: a plain row count costs no columns, and anything that reads one still does', async () => {
  const { planBytes } = await import('../../api/_sql.js')
  const { DuckDBInstance } = await import('@duckdb/node-api')
  const con = await (await DuckDBInstance.create(':memory:')).connect(), f = path.join(mkdtempSync(path.join(os.tmpdir(), 'b547-')), 't.parquet')
  await con.run(`COPY (SELECT range a, range * 2 b, '2024' season FROM range(1000)) TO '${f}'`)
  const T = { seasons: ['2024'], columns: [['season', 'VARCHAR'], ['a', 'BIGINT'], ['b', 'BIGINT']], colBytes: { 2024: { season: 7, a: 100, b: 1000 } }, bytes: { 2024: 1107 } }
  const cost = async (sql) => (await planBytes({ con, tables: { 'x.t': T } }, sql.replace('FROM T', `FROM read_parquet('${f}')`), ['x.t'])).bytes
  assert.equal(await cost('SELECT count(*) FROM T'), 0)
  assert.equal(await cost('SELECT season, count(*) FROM T GROUP BY 1'), 7)
  assert.equal(await cost('SELECT count(*) FROM T WHERE a > 5'), 100)
  assert.equal(await cost('SELECT sum(b) FROM T'), 1000)
  assert.equal(await cost('SELECT * FROM T'), 1107)
})

test('B548: savant_query names each stat it returns', async () => {
  const { tools: q } = await import('../../api/_query.js')
  const r = await q[0].run({ dataset: 'nba_players', seasons: [past], limit: 3 })
  assert.ok(r.structured.labels.includes('pts: Points / 75'))
  for (const row of r.structured.rows) for (const k of Object.keys(row.stats)) assert.ok(r.structured.labels.some((l) => l.startsWith(`${k}: `)), k)
})

test('B526: a man who moved clubs has his games for this club, not his season total', async () => {
  const { clubGames } = await import('../../api/_intl.js')
  assert.equal(clubGames(9, { gp: 21 }), 9)
  assert.equal(clubGames(undefined, { gp: 21 }), 21)
  assert.equal(clubGames(undefined, {}), null)
})
