// tools/savant-mcp/skills.mjs — the connector's skills (api/_skills.js, connector-skills/).
//
//   node --test tools/savant-mcp/skills.mjs     (part of npm run check:savant-mcp)
//
// Four things have to be true:
//   1. Every skill is valid as the official SDK reads it, strictly: no skill is ever left out.
//   2. Every skill fits what Claude loads (at most 100 skills a server, 100 KB a text file,
//      400 KB a skill; no archives, WebP, OTF or dist/ files) and names only tools that exist.
//   3. A 2026-07-28 app sees the skills through the real endpoint and can read and verify them;
//      the analysis tier reaches only addresses that list savant_sql, and never the public one.
//   4. A 2025 app is served exactly as before (check.mjs holds the rest of that).
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { Client, StreamableHTTPClientTransport } from '@modelcontextprotocol/client'
import { SkillsClient } from '@modelcontextprotocol/client/ext/skills'
import { createMcpHandler } from '@modelcontextprotocol/server'
import { SkillsExtension, memorySkillFiles } from '@modelcontextprotocol/server/ext/skills'
import { toNodeHandler } from '@modelcontextprotocol/node'
import { Client as LegacyClient } from '@modelcontextprotocol/sdk/client/index.js'
import { StreamableHTTPClientTransport as LegacyTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import { TIERS, readTier, skillNames, skillWarnings } from '../../api/_skills.js'
import { buildServer } from '../../api/mcp.js'
import { SETTLE_K } from '../../api/_analyze.js'
import defaultHandler from '../../api/mcp.js'

const MODERN = { versionNegotiation: { mode: { pin: '2026-07-28' } } }
const PUBLIC = ['basketball-analyst', 'check-numbers', 'fantasy-trade-check', 'read-savant-numbers', 'roster-fit', 'scouting-report', 'what-drives-production']
const ANALYSIS = ['data-room-analyst']
// Adam's own content skills and the private Live Lineups product: never on this public connector.
const NEVER = [/wce-basketball-research/, /wce-basketball-visuals/, /football-savant-video/, /\bclips\b/, /league-texts/, /live[- ]lineups/i]

// Data Room column names that look like tool names.
const COLUMNS = ['nba_gid', 'cbb_player_id', 'nba_player_id']

const listen = (server) => new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server.address().port)))
const asVercel = (handle) => http.createServer(async (req, res) => {
  const chunks = []
  for await (const c of req) chunks.push(c)
  const raw = Buffer.concat(chunks).toString('utf8')
  Object.defineProperty(req, 'body', { get() { return raw ? JSON.parse(raw) : undefined } })
  handle(req, res)
})

// The real endpoint (the public address), and one built for a founder key, as api/mcp.js builds it.
let pub, founder
before(async () => {
  pub = asVercel(defaultHandler)
  const node = toNodeHandler(createMcpHandler(() => buildServer({ state: 'valid', id: 'skillscheck00', tier: 'founder' }), { responseMode: 'json' }))
  founder = asVercel((req, res) => node(req, res, req.body))
  pub.url = new URL(`http://127.0.0.1:${await listen(pub)}/api/mcp`)
  founder.url = new URL(`http://127.0.0.1:${await listen(founder)}/api/mcp`)
})
after(() => { pub.close(); founder.close() })

const connect = async (url, options = MODERN) => {
  const client = new Client({ name: 'skills-check', version: '0' }, options)
  await client.connect(new StreamableHTTPClientTransport(url))
  return client
}

test('every skill loads strictly, with nothing left out', async () => {
  for (const tier of TIERS) {
    const files = readTier(tier)
    assert.ok(Object.keys(files).length > 0, `${tier} has no files`)
    await SkillsExtension.load(memorySkillFiles(files), { strict: true }) // throws on any problem
  }
  assert.deepEqual(skillWarnings(), [])
  assert.deepEqual(skillNames('public').sort(), PUBLIC)
  assert.deepEqual(skillNames('analysis').sort(), [...ANALYSIS, ...PUBLIC].sort())
})

test('every skill fits what Claude loads, and names only real tools', async () => {
  const client = await connect(founder.url)
  const tools = new Set((await client.listTools()).tools.map((t) => t.name))
  await client.close()
  for (const tier of TIERS) {
    const files = readTier(tier)
    const bySkill = {}
    for (const [p, bytes] of Object.entries(files)) {
      const skill = p.split('/')[0]
      bySkill[skill] = (bySkill[skill] || 0) + bytes.length
      assert.ok(bytes.length <= 100 * 1024, `${p}: ${bytes.length} bytes, over Claude's 100 KB a file`)
      assert.doesNotMatch(p, /\.(zip|tar|gz|tgz|webp|otf)$|(^|\/)dist\//, `${p}: a kind of file Claude does not load`)
      const text = bytes.toString('utf8')
      for (const never of NEVER) assert.doesNotMatch(text, never, `${p} mentions ${never}`)
      // Every `tool_name` in backticks that looks like a connector tool must be one.
      for (const [, name] of text.matchAll(/`((?:nba|nfl|cbb|cfb|ufc|intl|wce|savant)_[a-z_]*[a-z])`/g)) {
        assert.ok(tools.has(name) || COLUMNS.includes(name) || name === 'savant_data' || name === 'savant_dictionary', `${p} names \`${name}\`, which is not a connector tool`)
      }
    }
    for (const [skill, size] of Object.entries(bySkill)) assert.ok(size <= 400 * 1024, `${skill}: ${size} bytes, over 400 KB`)
    assert.ok(Object.keys(bySkill).length <= 100)
  }
})

// The analyst skill prints NBA Savant's settle points: they must be the ones the site uses.
test('the settle points in the analyst skill are the site\'s own', () => {
  const text = readTier('public')['basketball-analyst/references/nba.md'].toString('utf8')
  const rows = { '3-point %': 'tp3', 'Free throw %': 'ft', 'True shooting %': 'ts', '2-point %': 'tp2', Usage: 'usg', 'Points / 75': 'pts', 'Assists / 75': 'ast75', 'Turnovers / 75': 'tov75', 'Defensive rebound %': 'dreb', 'Offensive rebound %': 'oreb', 'Steals / 75': 'stl', 'Blocks / 75': 'blk' }
  const table = text.split('## Settle points')[1].split('\n## ')[0]
  for (const [label, key] of Object.entries(rows)) {
    const line = table.split('\n').find((l) => l.startsWith(`| ${label} |`))
    assert.ok(line, `${label} is missing`)
    assert.deepEqual(line.split('|').slice(2, 4).map((c) => Number(c.replace(/,/g, ''))), SETTLE_K[key], label)
  }
})

test('a 2026-07-28 app sees the public skills on the real endpoint, and each one reads back verified', async () => {
  const client = await connect(pub.url)
  assert.equal(client.getNegotiatedProtocolVersion(), '2026-07-28')
  const skills = new SkillsClient(client)
  assert.equal(skills.supported, true)
  const listing = await skills.list()
  assert.deepEqual(listing.invalid, [])
  assert.deepEqual(listing.skills.map((s) => s.frontmatter.name).sort(), PUBLIC)
  for (const s of listing.skills) {
    assert.ok(s.frontmatter.description.length >= 80 && s.frontmatter.description.length <= 1024, s.frontmatter.name)
    for (const r of s.resources) {
      const file = await skills.read(s, r.uri)
      assert.equal(file.verified, true, r.uri)
    }
  }
  // Tools and the server's instructions are unchanged by the new protocol.
  assert.ok((await client.listTools()).tools.some((t) => t.name === 'nba_get_player_profile'))
  assert.match(client.getInstructions(), /Every percentile belongs to a pool/)
  await client.close()
})

test('the analysis tier reaches founder keys only', async () => {
  const client = await connect(founder.url)
  const names = (await new SkillsClient(client).list()).skills.map((s) => s.frontmatter.name).sort()
  assert.deepEqual(names, [...ANALYSIS, ...PUBLIC].sort())
  await client.close()
  for (const key of [{ state: 'none' }, { state: 'valid', id: 'skillscheck01', tier: null }, { state: 'unknown' }]) {
    const node = toNodeHandler(createMcpHandler(() => buildServer(key), { responseMode: 'json' }))
    const app = asVercel((req, res) => node(req, res, req.body))
    const url = new URL(`http://127.0.0.1:${await listen(app)}/`)
    const c = await connect(url)
    const n = (await new SkillsClient(c).list()).skills.map((s) => s.frontmatter.name)
    assert.ok(!n.includes('data-room-analyst'), key.state)
    await c.close()
    app.close()
  }
})

test('a 2025 app is still served, with the same tools', async () => {
  const client = new LegacyClient({ name: 'skills-check-legacy', version: '0' })
  await client.connect(new LegacyTransport(pub.url))
  const { tools } = await client.listTools()
  assert.ok(tools.length > 50)
  assert.match(client.getInstructions(), /Every percentile belongs to a pool/)
  await client.close()
})
