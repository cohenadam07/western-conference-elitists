// tools/bug-squash/schemas.mjs — every connector tool whose code bug-squash waves 1-4 touched, called through the MCP SDK's
// own client, which holds each reply to the output schema the tool declares (a JSON schema with no extra properties
// allowed). The server does not: zod drops a key it does not know, so a reply with an undeclared field passes every
// check that calls the tool directly and is still refused by a strict client.
//     node --test tools/bug-squash/schemas.mjs          (reads this checkout's public/, about a minute)
//     SCHEMAS_PUBLIC=<a build's public/> node --test tools/bug-squash/schemas.mjs   (that build's files first: new fields
//                                                    only reach a reply once a build has written them)
//
// Why (Dec 9 2026, the merge sitting's trial merge): wave 4 added `acting` to nba_get_coach_profile's reply and not to
// its schema, so a strict client refused every coach profile. The tools listed are those in the api files the waves
// changed: _bcoaching.js, _gm.js, _basketball-lists.js and _basketball-ext.js (nba_player_splits and its panels),
// _dataroom.js (savant_data and savant_dictionary). savant_sql (_sql.js) reads the release and is checked by hand.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { buildSavantApi, writeAll } from '../../scripts/lib/savant-api.mjs'
import { readSavantDataForChecks } from '../../scripts/lib/savant-merge.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const OVER = process.env.SCHEMAS_PUBLIC ? path.resolve(process.env.SCHEMAS_PUBLIC) : null
const html = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')
const files = JSON.parse(JSON.stringify(buildSavantApi({ data: readSavantDataForChecks(PUB), html, valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const dist = mkdtempSync(path.join(os.tmpdir(), 'bug-squash-schemas-'))
writeAll({ publicDir: PUB, dist, log: () => {} })

// The site as Vercel serves it (tools/savant-mcp/check.mjs): basketball from the build above, the rest from public/ and
// the scratch folder, x.json answered from x.json.gz.
const send = (res, body) => { res.writeHead(200, { 'content-type': 'application/json', connection: 'close' }); res.end(body) }
const miss = (res) => { res.writeHead(404, { connection: 'close' }); res.end('not found') }
const cdn = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0])
  if (url.startsWith('/savant-api/basketball/v1/')) {
    const p = url.replace('/savant-api/basketball/v1/', ''), season = p.match(/^seasons\/(.+)\.json$/)
    const body = p === 'meta.json' ? files.meta : p === 'players.json' ? files.players : season ? files.seasons[season[1]] : null
    return body ? send(res, JSON.stringify(body)) : miss(res)
  }
  for (const base of [OVER, PUB, dist].filter(Boolean)) {
    const f = path.join(base, url)
    if (!f.startsWith(base)) return miss(res)
    if (existsSync(`${f}.gz`)) return send(res, gunzipSync(readFileSync(`${f}.gz`)))
    if (existsSync(f) && statSync(f).isFile()) return send(res, readFileSync(f))
  }
  miss(res)
})

let client
before(async () => {
  await new Promise((r) => cdn.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  const { buildServer } = await import('../../api/mcp.js')
  // a key holder's tools: every section and WCE Pro. (With the analysis tier, savant_sql stands in for savant_data
  // and savant_dictionary, which are then not listed; savant_sql is checked by hand.)
  delete process.env.PRO_ANALYSIS_OPEN
  const server = buildServer({ state: 'valid', id: 'schemas-check', tier: 'member' })
  const [a, b] = InMemoryTransport.createLinkedPair()
  await server.connect(a)
  client = new Client({ name: 'schemas-check', version: '0' })
  await client.connect(b)
  await client.listTools()   // the client keeps each tool's declared output schema and checks every reply against it
})
after(async () => { await client?.close(); cdn.close(); rmSync(dist, { recursive: true, force: true }) })

const json = (rel) => {
  for (const base of [OVER, PUB].filter(Boolean)) {
    const f = path.join(base, rel)
    if (existsSync(`${f}.gz`)) return JSON.parse(gunzipSync(readFileSync(`${f}.gz`)))
    if (existsSync(f)) return JSON.parse(readFileSync(f))
  }
  throw new Error(`${rel}: not found`)
}

// One call: the strict client must accept the reply. A tool's own "no such thing" answer (isError) is not a schema
// failure, but every call here asks for something the data has, so it must not happen either.
async function strict(name, args) {
  let r
  try { r = await client.callTool({ name, arguments: args }) } catch (e) { assert.fail(`${name} ${JSON.stringify(args)}: ${e.message}`) }
  const text = (r.content || []).map((c) => c.text).join('\n')
  assert.ok(!r.isError, `${name} ${JSON.stringify(args)} answered with an error: ${text.slice(0, 300)}`)
  assert.ok(r.structuredContent, `${name}: no structured reply`)
  return r.structuredContent
}

test('NBA Coaching Savant: every tool, every profile group, a coach from before 1996-97', async () => {
  const idx = json('bcs/index.json')
  const top = idx.leaders.find((b) => b.id === 'most_wins').rows[0].id
  await strict('nba_search_coaches', { query: 'Popovich' })
  for (const group of ['all', 'career', 'rotation', 'game_management', 'identity', 'context', 'development', 'staff', 'seasons']) {
    await strict('nba_get_coach_profile', { coach: top, group })
  }
  const auerbach = (await strict('nba_search_coaches', { query: 'Red Auerbach' })).coaches[0]
  await strict('nba_get_coach_profile', { coach: auerbach.id })
  // whoever the files list as an acting coach (wave 4 files), else the latest season's last head coach
  const coaches = json('bcs/data/coaches.json')
  const acting = (coaches.acting || [])[0]
  if (acting) await strict('nba_get_coach_profile', { coach: acting.acting || acting.coach })
  for (const b of idx.leaders.slice(0, 3)) await strict('nba_coaching_leaders', { board: b.id })
  await strict('nba_coaching_tree', { coach: top })
})

test('NBA GM Savant: profile, every board, decisions with an old team code', async () => {
  const idx = json('gms/index.json')
  await strict('nba_search_gms', { query: 'Presti' })
  await strict('nba_get_gm_profile', { gm: 'Sam Presti' })
  const un = (idx.unranked || [])[0]   // B38: a spell under two finished seasons (built files)
  if (un) await strict('nba_get_gm_profile', { gm: un.file })
  for (const board of ['all', 'active', 'points', 'titles', ...Object.keys(idx.skills || {})]) await strict('nba_gm_leaders', { board })
  await strict('nba_gm_decisions', { gm: 'Sam Presti' })
  await strict('nba_gm_decisions', { gm: 'Sam Presti', team: 'OKC', type: 'trade' })
  // the old code for Brooklyn must still find the team's decisions (B41)
  const bkn = idx.boards.all.find((x) => x.team === 'BKN' || x.team === 'BRK' || x.team === 'NJN')
  if (bkn) await strict('nba_gm_decisions', { gm: bkn.file, team: 'BRK' })
})

test('NBA Savant splits: with/without both ways, play types, every breakdown panel', async () => {
  await strict('nba_player_splits', { player: 'Victor Wembanyama', view: 'with_without', season: '2025-26' })
  await strict('nba_player_splits', { player: 'Victor Wembanyama', view: 'with_without', season: '2025-26', mode: 'games' })
  await strict('nba_player_splits', { player: 'Nikola Jokic', view: 'play_types', season: '2025-26' })
  for (const view of ['shot_menu', 'shot_splits', 'touches', 'passing', 'defensive_play_types', 'clutch', 'game_splits', 'on_off_four_factors', 'turnover_mix']) {
    await strict('nba_player_splits', { player: 'Nikola Jokic', view, season: '2025-26' })
  }
})

test('the Data Room: rows and dictionary for the tables the waves changed', async () => {
  for (const [sport, table, season] of [['cbb', 'games', '2025-26'], ['nba', 'coaching_games', '2025-26'], ['nba', 'gm_decisions', '2025-26']]) {
    await strict('savant_dictionary', { sport, table })
    await strict('savant_data', { sport, table, season, limit: 5 })
  }
  await strict('savant_dictionary', { sport: 'nba', table: 'shots' })
})
