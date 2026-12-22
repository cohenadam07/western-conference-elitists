// tools/bug-squash/b262_connector.mjs — B262, B263, B322, B323 (Dec 2026): four sentences of the NBA connector.
//
//   node --test tools/bug-squash/b262_connector.mjs
//
//   B262  nba_injury_report said "teammates who gained" over men who lost minutes, and "No clear beneficiary" for men
//         with too few games to compare
//   B263  the Data Room did not say that nba.player_games and nba.games write old teams' codes differently
//   B322  a traded man's play types covered only his old team, and nothing said so
//   B323  no month or shot chart for the season in progress was put down to the wrong reason
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync, statSync } from 'node:fs'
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
const MURRAY = data.data[LIVE].players.find((p) => p.name === 'Dejounte Murray')
MURRAY.ptg = [['NOP', 9, 9], ['PHX', 0, 6]]                       // his games through Dec 20 2026
data.current.playtypes = { ...data.current.playtypes, short_games: 3 }
const files = JSON.parse(JSON.stringify(buildSavantApi({ data, html: readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8'), valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const proj = JSON.parse(readFileSync(path.join(PUB, 'savant-proj.json')))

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
  await buildServer({ state: 'valid', id: 'b262-check', tier: 'member' }).connect(a)
  client = new Client({ name: 'b262-check', version: '0' })
  await client.connect(b)
  tools = (await client.listTools()).tools
})
after(async () => { await client?.close(); cdn.close() })
const call = async (name, args) => { const r = await client.callTool({ name, arguments: args }); return { error: !!r.isError, text: r.content.map((c) => c.text).join('\n'), s: r.structuredContent } }

test('B262: the injury report does not call a man who lost minutes a gainer', async () => {
  const r = await call('nba_injury_report', { limit: 60 })
  assert.ok(!r.error, r.text)
  assert.match(r.text, /the teammates whose numbers moved most, up or down, in the games he missed/)
  assert.doesNotMatch(r.text, /gained|beneficiary/)
  assert.doesNotMatch(tools.find((t) => t.name === 'nba_injury_report').description, /rose/)
  assert.ok(r.s.players.some((p) => p.beneficiaries.some((b) => b.minutes_change < 0)), 'someone on today\'s list lost minutes')
})

test('B262: a man with under 5 games is too few to compare, and only he is', async () => {
  const r = await call('nba_injury_report', { limit: 60 }), gp = Object.fromEntries(Object.entries(proj.players).map(([id, p]) => [id, p.gp]))
  let few = 0
  for (const p of r.s.players) {
    if (p.beneficiaries.length) { assert.equal(p.no_comparison, undefined); continue }
    const said = /too few to compare/.test(p.no_comparison)
    assert.equal(said, gp[p.id] < 5 && proj.ww_inv.season === proj.season, `${p.name}, ${gp[p.id]} games: ${p.no_comparison}`)
    if (said) few++
  }
  assert.ok(few, 'nobody on the list has under 5 games')
})

test('B263: both sides of the join say how they write an old team', async () => {
  const d = JSON.parse(gunzipSync(readFileSync(path.join(PUB, 'dataroom/dictionary.json.gz')))).sports.nba
  for (const [t, c] of [['player_games', 'team'], ['player_games', 'opponent'], ['shots', 'team'], ['shots', 'opponent']]) assert.match(d[t].columns[c].caveat, /NJN.*season and game_id/, `${t}.${c}`)
  const { MORE } = await import('../../pipeline/dataroom/analysis_tables.mjs')
  const g = MORE(() => 0)['nba.games'].dictionary
  for (const c of ['home', 'away']) assert.match(g[c].caveat, /BKN.*season and game_id/, c)
})

test('B322: play types say which games they cover', async () => {
  const r = await call('nba_player_splits', { player: String(MURRAY.id), season: LIVE, view: 'play_types' })
  const say = 'Play types cover his 9 games with NOP; the NBA has not added his 6 PHX games yet.'
  assert.ok(!r.error, r.text)
  assert.equal(r.s.notes[0], say)
  assert.ok(r.text.includes(say))
  const other = await call('nba_player_splits', { player: '203999', season: LIVE, view: 'play_types' })
  assert.doesNotMatch(other.text, /Play types cover/)
})

test('B322: the card and the connector say it in the same words', async () => {
  const page = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8').match(/\nfunction ptGamesNote\([\s\S]*?\n}\n/)
  const { playTypeGames } = await import('../../api/_basketball-lists.js')
  const cases = [[['NOP', 9, 9], ['PHX', 0, 6]], [['MEM', 12, 20]], [['LAC', 24, 24], ['DEN', 0, 1]], [['A', 0, 1], ['B', 9, 12], ['C', 0, 1]], [['A', 0, 9]]]
  if (page) { const f = new Function(`${page[0]} return ptGamesNote`)(); for (const g of cases) assert.equal(playTypeGames(g, 3) || '', f(g, 3)) }
  assert.equal(playTypeGames(cases[1], 3), 'Play types cover 12 of his 20 games; the NBA has not added the rest yet.')
})

test('B323: the season in progress is not built yet; an older season keeps its reason', async () => {
  for (const view of ['months', 'shots']) {
    const r = await call('nba_player_splits', { player: '203999', season: LIVE, view })
    assert.ok(r.error)
    assert.match(r.text, new RegExp(`are not built yet for ${LIVE}, the season in progress`))
  }
  const old = await call('nba_player_splits', { player: '2544', season: '2008-09', view: 'months' })
  assert.match(old.text, /The splits on file start in 2011-12/)
})
