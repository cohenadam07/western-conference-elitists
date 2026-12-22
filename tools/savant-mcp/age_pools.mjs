// tools/savant-mcp/age_pools.mjs — why a same-age percentile is missing, said truthfully (B89).
//
//   node --test tools/savant-mcp/age_pools.mjs      (part of npm run check:bug-squash)
//
// Until Dec 2026 nba_get_player_profile said "too few qualified player-seasons at his age" whenever
// it had no same-age percentile, including when the pools had simply failed to load, and
// nba_leaderboard said "a null percentile means the pool is too small". Both now tell a pool that
// could not be loaded from a pool that is too small (and, for the profile, an age not known).
// Offline: the files come from a local server over the repo's own public/ and the API build, so the
// site's bot gate does not matter. Any path in FAIL answers 500. Every call goes through the MCP SDK's own client,
// which holds each reply to the tool's declared output schema (no extra keys): a field added to a reply and not to
// the schema is refused there even though calling the tool directly works (tools/bug-squash/schemas.mjs).
import { after, before, beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { writeAll } from '../../scripts/lib/savant-api.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const dist = mkdtempSync(path.join(os.tmpdir(), 'savant-agepools-'))
writeAll({ publicDir: PUB, dist, log: () => {}, warn: () => {} })
const FAIL = new Set()
const send = (res, code, type, body) => { res.writeHead(code, { 'content-type': type, connection: 'close' }); res.end(body) }
const cdn = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0])
  if (FAIL.has(url)) return send(res, 500, 'text/plain', 'down')
  if (/^\/savant-ext\/[\w/.-]+\.json$/.test(url)) {
    const f = path.join(PUB, url)
    return existsSync(f) ? send(res, 200, 'application/json', readFileSync(f)) : send(res, 200, 'text/html', '<!doctype html>')
  }
  const file = path.join(dist, url)
  if (file.startsWith(dist) && existsSync(file) && statSync(file).isFile()) return send(res, 200, 'application/json', readFileSync(file))
  if (file.startsWith(dist) && existsSync(`${file}.gz`)) return send(res, 200, 'application/json', gunzipSync(readFileSync(`${file}.gz`)))
  return send(res, 200, 'text/html', '<!doctype html>')
})
let client, clearCache
before(async () => {
  await new Promise((resolve) => cdn.listen(0, '127.0.0.1', resolve))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  const { buildServer } = await import('../../api/mcp.js')
  const server = buildServer({ state: 'valid', id: 'age-pools-check', tier: 'member' })
  const [a, b] = InMemoryTransport.createLinkedPair()
  await server.connect(a)
  client = new Client({ name: 'age-pools-check', version: '0' })
  await client.connect(b)
  await client.listTools()          // the client keeps each tool's output schema and checks every reply against it
  ;({ clearCache } = await import('../../api/_core.js'))
})
beforeEach(() => { FAIL.clear(); clearCache() })
after(async () => { await client?.close(); cdn.close(); rmSync(dist, { recursive: true, force: true }) })

// a call through the strict client: { structured, text }, failing on a schema refusal or a tool error
async function call(name, args) {
  let r
  try { r = await client.callTool({ name, arguments: args }) } catch (e) { assert.fail(`${name} ${JSON.stringify(args)}: ${e.message}`) }
  const text = (r.content || []).map((c) => c.text).join('\n')
  assert.ok(!r.isError, `${name} answered with an error: ${text.slice(0, 300)}`)
  return { structured: r.structuredContent, text }
}
const profile = { run: (args) => call('nba_get_player_profile', args) }
const leaderboard = { run: (args) => call('nba_leaderboard', args) }

const WEMBY = { player: 'Victor Wembanyama', season: '2024-25', group: 'defense' }   // 21 on Feb 1 2025
const noteOf = (s) => s.notes.find((n) => /same-age|pool_percentile/.test(n)) || ''

test('the index fails to load: the profile says so, not "too few"', async () => {
  FAIL.add('/savant-ext/age/index.json')
  const { structured: s } = await profile.run({ ...WEMBY, pool: 'same_age' })
  assert.equal(s.pools.selected, null)
  assert.equal(s.pools.selected_missing, 'not_loaded')
  assert.match(noteOf(s), /could not be loaded/)
  assert.doesNotMatch(noteOf(s), /too few/)
  assert.ok(s.stats.every((x) => x.pool_percentile == null))
})

test("his age's pool fails to load: the profile says so", async () => {
  FAIL.add('/savant-ext/age/21.json')
  const { structured: s } = await profile.run({ ...WEMBY, pool: 'same_age_position' })
  assert.equal(s.pools.selected, null)
  assert.equal(s.pools.selected_missing, 'not_loaded')
  assert.match(noteOf(s), /could not be loaded/)
})

test('a pool under its minimum still says too few, with the minimums', async () => {
  // a 19-year-old center: 18 such player-seasons since 1996-97, under the 50 a position pool needs
  const index = JSON.parse(readFileSync(path.join(PUB, 'savant-ext/age/index.json'), 'utf8'))
  assert.ok(index.ages['19'].Center < index.min_age_pos)
  const { data } = JSON.parse(readFileSync(path.join(PUB, 'savant-data.json'), 'utf8'))
  const { wholeAge } = await import('../../api/_basketball-ext.js')
  let pick = null
  for (const [season, b] of Object.entries(data)) {
    if (season < '1996-97' || pick) continue
    const r = b.players.find((p) => p.pos === 'Center' && p.qualified && wholeAge(p, season) === 19)
    if (r) pick = { player: String(r.id), season }
  }
  assert.ok(pick, 'no 19-year-old center in the archive')
  const { structured: s } = await profile.run({ ...pick, pool: 'same_age_position' })
  assert.equal(s.pools.selected, null)
  assert.equal(s.pools.selected_missing, 'too_few')
  assert.match(noteOf(s), /too few qualified player-seasons at his age \(19\)/)
  assert.match(noteOf(s), /50 for same age and position/)
})

test('everything loads: the pool is named and used, nothing missing', async () => {
  for (const pool of ['same_age', 'same_age_position']) {
    clearCache()
    const { structured: s } = await profile.run({ ...WEMBY, pool })
    assert.equal(s.pools.selected.pool, pool)
    assert.equal(s.pools.selected.age, 21)
    assert.equal(s.pools.selected_missing, undefined)
    assert.ok(s.stats.some((x) => x.pool_percentile != null))
  }
})

test('the leaderboard: a pool that failed to load is not "too small"', async () => {
  const args = { stat: 'bpm', season: '2024-25', basis: 'same_age', top: 10 }
  FAIL.add('/savant-ext/age/index.json')
  let s = (await leaderboard.run(args)).structured
  assert.ok(s.notes.some((n) => /could not be loaded/.test(n)), s.notes.join('\n'))
  assert.ok(!s.notes.some((n) => /means the pool is too small/.test(n)))
  // with no index nothing is known to be too small: every row says not loaded (or age unknown), none "too_few"
  // (found on the PR's preview deployment, where the pools could not be fetched)
  assert.ok(s.players.length && s.players.every((p) => p.pool == null && ['not_loaded', 'age_unknown'].includes(p.pool_missing)),
    JSON.stringify([...new Set(s.players.map((p) => p.pool_missing))]))

  FAIL.clear(); clearCache()
  s = (await leaderboard.run(args)).structured
  const ages = [...new Set(s.players.filter((p) => p.pool).map((p) => p.pool.match(/vs\. (\d+)-year-olds/)[1]))]
  assert.ok(ages.length, 'no row with a pool')
  assert.ok(!s.notes.some((n) => /could not be loaded/.test(n)))

  FAIL.add(`/savant-ext/age/${ages[0]}.json`); clearCache()
  const r = await leaderboard.run(args)
  s = r.structured
  // only the age that failed is named, and its rows neither name the pool nor pass for "too small"
  assert.ok(s.notes.some((n) => n.includes(`except at age ${ages[0]}, whose pool could not be loaded`)), s.notes.join('\n'))
  assert.ok(!s.notes.some((n) => new RegExp(`except at age [\\d, ]*\\b(?!${ages[0]}\\b)\\d+`).test(n)), 'an age that loaded is listed as failed')
  const hit = s.players.filter((p) => p.pool_missing === 'not_loaded')
  assert.ok(hit.length, 'no row says its pool could not be loaded')
  assert.ok(hit.every((p) => p.pool == null && p.percentile == null))
  assert.ok(s.players.filter((p) => p.pool).every((p) => !p.pool_missing && !p.pool.includes(`vs. ${ages[0]}-year-olds`)))
  assert.match(r.text, /could not be loaded/)
})

test('the leaderboard by age and position: names each pool, or says why not', async () => {
  const s = (await leaderboard.run({ stat: 'bpm', season: '2024-25', basis: 'same_age_position', top: 25 })).structured
  assert.ok(s.players.some((p) => p.pool && p.percentile != null))
  assert.ok(s.players.every((p) => (p.pool == null) === (p.pool_missing != null)), 'a row with no pool and no reason, or both')
})

test('an age not on record says so, on the profile and the leaderboard', async (t) => {
  // a player-season with no birthdate and no age (the season in progress has a few), from the files the tool reads
  // (the API build's seasons/), found rather than named, since the data moves
  const { wholeAge } = await import('../../api/_basketball-ext.js')
  const dir = path.join(dist, 'savant-api/basketball/v1/seasons')
  let pick = null
  for (const name of readdirSync(dir).sort().reverse()) {
    const season = name.replace(/\.json(\.gz)?$/, '')
    const raw = readFileSync(path.join(dir, name))
    const file = JSON.parse(name.endsWith('.gz') ? gunzipSync(raw) : raw)
    const r = (file.players || []).find((p) => wholeAge(p, season) == null)
    if (r) { pick = { player: String(r.id), season, team: r.team, name: r.name }; break }
  }
  if (!pick) return t.skip('every player-season in the build has an age')
  const { structured: s, text } = await profile.run({ player: pick.player, season: pick.season, pool: 'same_age' })
  assert.equal(s.pools.selected, null)
  assert.equal(s.pools.selected_missing, 'age_unknown')
  assert.match(noteOf(s), /is not on record/)
  assert.doesNotMatch(noteOf(s), /too few/)
  assert.match(text, /not on record/)
  // his team's board, every player: his row has no pool and says why, and the note says so
  const b = (await leaderboard.run({ stat: 'mpg', season: pick.season, team: pick.team, qualified_only: false, basis: 'same_age', top: 100 })).structured
  const row = b.players.find((p) => p.id === pick.player)
  assert.ok(row, `${pick.name} is not on ${pick.team}'s board`)
  assert.equal(row.pool, null)
  assert.equal(row.pool_missing, 'age_unknown')
  assert.ok(b.notes.some((n) => /age is not on record/.test(n)), b.notes.join('\n'))
})
