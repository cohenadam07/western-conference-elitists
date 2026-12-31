// tools/savant-mcp/checknumbers.mjs — wce_check_numbers (api/_check.js) and the listing it had to fit in.
//
//   node --test tools/savant-mcp/checknumbers.mjs     (part of npm run check:savant-mcp)
//
// The checker is held to the real tools on real data: the data is built from public/ the way the build
// writes it and served from a local port, a profile is read through the connector, and the answers below
// are written from it, some right and some wrong in the ways answers go wrong (the wrong pool, the wrong
// rounding, the wrong player, a stat that is not there). Nothing here hard-codes a live number.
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
import { writeAll } from '../../scripts/lib/savant-api.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const dist = mkdtempSync(path.join(os.tmpdir(), 'checknumbers-'))
writeAll({ publicDir: path.join(ROOT, 'public'), dist, log: () => {} })

const send = (res, body) => { res.writeHead(200, { 'content-type': 'application/json', connection: 'close' }); res.end(body) }
const cdn = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0])
  for (const base of [dist, path.join(ROOT, 'public')]) {
    const f = path.join(base, url)
    if (!f.startsWith(base)) break
    if (existsSync(f) && statSync(f).isFile()) return send(res, readFileSync(f))
    if (existsSync(`${f}.gz`)) return send(res, gunzipSync(readFileSync(`${f}.gz`)))
  }
  res.writeHead(200, { 'content-type': 'text/html', connection: 'close' }); res.end('<!doctype html>')
})

let mcp
const clients = []
async function connect(key) {
  const server = mcp.buildServer(key)
  const [a, b] = InMemoryTransport.createLinkedPair()
  await server.connect(a)
  const c = new Client({ name: 'checknumbers', version: '0' })
  await c.connect(b)
  clients.push(c)
  return c
}
let pub
before(async () => {
  await new Promise((r) => cdn.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  mcp = await import('../../api/mcp.js')
  pub = await connect({ state: 'none' })
  await readSource()
})
after(async () => { for (const c of clients) await c.close(); cdn.close() })

const call = async (c, name, args) => {
  const r = await c.callTool({ name, arguments: args })
  return r
}
const check = async (checks, c = pub) => {
  const r = await call(c, 'wce_check_numbers', { checks })
  assert.ok(!r.isError, r.content[0].text)
  return r.structuredContent
}

// The source of every answer below: the first qualified player's card in the newest season the data has.
let profile, args, stat
async function readSource() {
  const meta = JSON.parse(readFileSync(path.join(dist, 'savant-api/basketball/v1/meta.json'), 'utf8'))
  const lb = await call(pub, 'nba_leaderboard', { stat: 'ts', top: 3, estimate: 'raw' })
  assert.ok(!lb.isError, lb.content[0].text)
  const who = lb.structuredContent.players[0]
  args = { player: who.id, group: 'offense' }
  const p = await call(pub, 'nba_get_player_profile', args)
  assert.ok(!p.isError, p.content[0].text)
  profile = p.structuredContent
  // A settled stat whose league and position percentiles differ, so a pool mix-up shows.
  stat = profile.stats.find((s) => !s.low_sample && s.league_percentile !== s.position_percentile && typeof s.value === 'number' && !Number.isInteger(s.value))
  assert.ok(stat, `no usable stat on ${who.name}'s card (${meta.latestSeason})`)
}

test('a number as the card shows it, with its percentile in the pool the answer names, passes', async () => {
  const r = await check([
    { tool: 'nba_get_player_profile', args, stat: stat.key, value: stat.display, percentile: stat.position_percentile, pool: `among ${profile.pools.position_label}` },
    { tool: 'nba_get_player_profile', args, stat: stat.label, value: stat.display, percentile: stat.league_percentile, pool: 'league-wide' },
  ])
  assert.equal(r.all_pass, true, JSON.stringify(r.checks))
  assert.equal(r.passed, 2)
  assert.equal(r.data_as_of, profile.data_as_of)
})

test('the right percentile in the wrong pool fails, and says which pool it belongs to', async () => {
  const r = await check([{ tool: 'nba_get_player_profile', args, stat: stat.key, value: stat.display, percentile: stat.league_percentile, pool: `vs ${profile.pools.position_label}` }])
  assert.equal(r.checks[0].verdict, 'wrong')
  assert.match(r.checks[0].note, new RegExp(`${stat.league_percentile} is the league percentile`))
})

test('a percentile with no pool passes only with a note to name it; one that no pool has fails', async () => {
  const r = await check([
    { tool: 'nba_get_player_profile', args, stat: stat.key, percentile: stat.league_percentile },
    { tool: 'nba_get_player_profile', args, stat: stat.key, percentile: (stat.league_percentile + 37) % 100 === stat.position_percentile ? 2 : (stat.league_percentile + 37) % 100 },
  ])
  assert.equal(r.checks[0].verdict, 'pass')
  assert.match(r.checks[0].note, /Name the pool/)
  assert.equal(r.checks[1].verdict, 'wrong')
})

test('a value passes at the answer\'s rounding and fails at any other number', async () => {
  const v = stat.value
  const coarse = Math.round(v)
  const r = await check([
    { tool: 'nba_get_player_profile', args, stat: stat.key, value: Math.abs(v) < 1 ? Number(v.toFixed(2)) : coarse },
    { tool: 'nba_get_player_profile', args, stat: stat.key, value: Number((v + (Math.abs(v) < 1 ? 0.011 : 1.1)).toFixed(3)) },
    { tool: 'nba_get_player_profile', args, stat: stat.key, value: Number((v + (Math.abs(v) < 1 ? 0.0004 : 0.04)).toFixed(4)) },
  ])
  assert.equal(r.checks[0].verdict, 'pass', JSON.stringify(r.checks[0]))
  assert.equal(r.checks[1].verdict, 'wrong')
  assert.match(r.checks[1].note, /The data says/)
  // More places than the data has, and not what it rounds to: wrong.
  assert.equal(r.checks[2].verdict, 'wrong', JSON.stringify(r.checks[2]))
})

test('a share written as a percent passes, with a note; per game is not per 75', async () => {
  const share = profile.stats.find((s) => typeof s.value === 'number' && s.value > 0 && s.value < 1 && /^\.\d{3}$/.test(s.display))
  const r = await check([
    ...(share ? [{ tool: 'nba_get_player_profile', args, stat: share.key, value: `${(share.value * 100).toFixed(1)}%` }] : []),
    { tool: 'nba_get_player_profile', args, stat: 'points', value: profile.per_game.points },
    { tool: 'nba_get_player_profile', args, stat: 'pts', value: profile.per_game.points },
  ])
  const [pct, perGame, per75] = share ? r.checks : [null, ...r.checks]
  if (pct) { assert.equal(pct.verdict, 'pass'); assert.match(pct.note, /as a percent/) }
  assert.equal(perGame.verdict, 'pass')
  const p75 = profile.stats.find((s) => s.key === 'pts')
  if (p75 && p75.display !== String(profile.per_game.points)) assert.equal(per75.verdict, 'wrong')
})

test('a stat the result does not hold is "not found", never a pass', async () => {
  const r = await check([{ tool: 'nba_get_player_profile', args, stat: 'clutch dunk index', value: 3 }])
  assert.equal(r.checks[0].verdict, 'not found')
  assert.equal(r.all_pass, false)
})

test('in a list, who picks the row: the right player passes and another player\'s number fails', async () => {
  const lbArgs = { stat: 'ts', top: 5, estimate: 'raw' }
  const lb = (await call(pub, 'nba_leaderboard', lbArgs)).structuredContent
  const [first, second] = lb.players
  const r = await check([
    { tool: 'nba_leaderboard', args: lbArgs, stat: 'ts', who: first.name, value: first.display, percentile: first.percentile, pool: lb.basis },
    { tool: 'nba_leaderboard', args: lbArgs, stat: 'ts', who: second.name, value: first.display },
  ])
  assert.equal(r.checks[0].verdict, 'pass', JSON.stringify(r.checks[0]))
  if (first.display !== second.display) assert.equal(r.checks[1].verdict, 'wrong', JSON.stringify(r.checks[1]))
  // With no who, a list's number can't be pinned on anyone: never a pass.
  const anyone = await check([{ tool: 'nba_leaderboard', args: lbArgs, stat: 'ts', value: second.display }])
  assert.equal(anyone.checks[0].verdict, 'not found')
  assert.match(anyone.checks[0].note, /say whose with who/)
})

/* cbb_season_ahead says "<1%", ">99%" and "90%+" where its tests can't tell closer; "not a number this tool can read" sent the assistant to
   fix a figure that was right (Dec 31, 2026) */
test('a chance given only as a limit passes as that limit, in signs or words, and as nothing closer', async () => {
  const at = { view: 'march', list: 'makes_it', limit: 50 }, row = (await call(pub, 'cbb_season_ahead', at)).structuredContent.teams.find((t) => t.title === '<1%')
  assert.ok(row, 'fifty teams, and none with under a 1% chance at the title')
  const r = await check(['<1%', 'under 1%', '0.4%', '1%', '>99%'].map((value) => ({ tool: 'cbb_season_ahead', args: at, stat: 'title', who: row.name, value })))
  assert.deepEqual(r.checks.map((c) => c.verdict), ['pass', 'pass', 'wrong', 'wrong', 'wrong'], JSON.stringify(r.checks))
  assert.match(r.checks[2].note, /The data says <1%, not 0\.4%/)
})

test('it re-runs only tools this address lists, with their own argument checks', async () => {
  const off = await call(pub, 'wce_check_numbers', { checks: [{ tool: 'savant_sql', args: { sql: 'select 1' }, stat: 'x', value: 1 }] })
  assert.equal(off.isError, true)
  assert.match(off.content[0].text, /not a tool this tool can check from on this connection/)
  const self = await call(pub, 'wce_check_numbers', { checks: [{ tool: 'wce_check_numbers', stat: 'x', value: 1 }] })
  assert.equal(self.isError, true)
  const r = await check([{ tool: 'nba_get_player_profile', args: { player: 'x', window: 'l99' }, stat: 'ts', value: 1 }])
  assert.equal(r.checks[0].verdict, 'not checked')
  assert.match(r.checks[0].note, /not valid for nba_get_player_profile/)
})

// Every Savant's player card: a stat with a percentile, read off the card, checks out through the same matcher.
const CARDS = [
  ['cbb', 'cbb_leaderboard', 'cbb_get_player_profile'],
  ['intl', 'intl_leaderboard', 'intl_get_player_profile'],
  ['nfl', 'nfl_leaderboard', 'nfl_get_player_profile', { position: 'QB' }],
  ['cfb', 'cfb_leaderboard', 'cfb_get_player_profile'],
  ['ufc', 'ufc_leaderboard', 'ufc_get_fighter_profile'],
]
const firstRanked = (x) => {
  for (const o of [x].flat()) {
    if (!o || typeof o !== 'object') continue
    if (('key' in o || 'label' in o) && typeof o.value === 'number' && Object.keys(o).some((k) => /percentile$/.test(k) && typeof o[k] === 'number')) return o
    for (const v of Object.values(o)) { const f = firstRanked(v); if (f) return f }
  }
  return null
}
for (const [sport, board, card, boardArgs = {}] of CARDS) {
  test(`${sport}: a number off the ${card} card passes, and a changed one fails`, async () => {
    const lb = await call(pub, board, boardArgs)
    assert.ok(!lb.isError, lb.content[0].text)
    const list = Object.values(lb.structuredContent).find((v) => Array.isArray(v) && v.length && v[0].id != null)
    assert.ok(list, `${board} lists no rows with ids`)
    const id = String(list[0].id)
    const argName = Object.keys((await pub.listTools()).tools.find((t) => t.name === card).inputSchema.properties)[0]
    const cardArgs = { [argName]: id }
    const p = await call(pub, card, cardArgs)
    assert.ok(!p.isError, p.content[0].text)
    const st = firstRanked(p.structuredContent)
    assert.ok(st, `${card}: no stat with a percentile`)
    const pk = Object.keys(st).find((k) => /percentile$/.test(k) && typeof st[k] === 'number')
    const name = st.key || st.label
    const shown = st.display ?? st.shown ?? st.value
    const r = await check([
      { tool: card, args: cardArgs, stat: name, value: shown, percentile: st[pk], pool: pk === 'percentile' ? undefined : pk.replace(/_percentile$/, '').replace(/_/g, ' ') },
      { tool: card, args: cardArgs, stat: name, value: st.value + (Math.abs(st.value) < 1 ? 0.2 : 7) },
    ])
    assert.equal(r.checks[0].verdict, 'pass', JSON.stringify(r.checks[0]))
    assert.equal(r.checks[1].verdict, 'wrong', JSON.stringify(r.checks[1]))
  })
}

// The keywords draft-07 and 2020-12 read differently, wherever a schema (not a property name) uses them.
const DIFFER = ['$ref', '$defs', 'definitions', 'additionalItems', 'dependencies', '$recursiveRef', '$dynamicRef']
function keywords(schema, at = '') {
  if (!schema || typeof schema !== 'object') return []
  const out = DIFFER.filter((k) => k in schema).map((k) => `${at}/${k}`)
  if (Array.isArray(schema.items)) out.push(`${at}/items[]`)
  const subs = [['items', schema.items], ['additionalProperties', schema.additionalProperties], ['not', schema.not], ['propertyNames', schema.propertyNames]]
  for (const [k, v] of subs) if (v && typeof v === 'object' && !Array.isArray(v)) out.push(...keywords(v, `${at}/${k}`))
  for (const k of ['anyOf', 'oneOf', 'allOf']) for (const [i, v] of (schema[k] || []).entries()) out.push(...keywords(v, `${at}/${k}/${i}`))
  for (const [name, v] of Object.entries(schema.properties || {})) out.push(...keywords(v, `${at}/${name}`))
  return out
}

test('every address lists it, and every listing is under the 90,000-character cap with no $schema label', async () => {
  const keys = [{ state: 'none' }, { state: 'unknown' }, { state: 'valid', id: 'aaaaaaaaaaaa', tier: null }, { state: 'valid', id: 'bbbbbbbbbbbb', tier: 'founder' }]
  for (const key of keys) {
    const { tools } = await (await connect(key)).listTools()
    assert.ok(tools.some((t) => t.name === 'wce_check_numbers'), key.state)
    const upfront = tools.reduce((n, x) => n + JSON.stringify({ name: x.name, description: x.description, inputSchema: x.inputSchema }).length, 0)
    assert.ok(upfront < 90000, `${key.state}/${key.tier}: ${upfront}`)
    for (const t of tools) {
      for (const s of [t.inputSchema, t.outputSchema].filter(Boolean)) {
        assert.ok(!('$schema' in s), `${t.name} still carries $schema`)
        // Nothing draft-07 and 2020-12 read differently, so an unlabelled schema means the same in both.
        const found = keywords(s)
        assert.deepEqual(found, [], `${t.name}: ${found.join(', ')}`)
      }
    }
  }
})
