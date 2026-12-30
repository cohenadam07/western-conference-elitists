// Check for International Savant's connector section (api/_intl.js) against the files
// pipeline/intl/build.py writes under public/intl/ (contract: pipeline/intl/README.md, "Public data
// contract").
//
//   node --test tools/savant-intl/check.mjs        (npm run check:savant-intl)
//
// What it holds:
//   1. the files are whole: every league and season index.json lists has its players, teams and games
//      files, every array lines up with its stat list, every stat is in the registry with its explainer
//   2. nothing that must not ship is in the files or in any answer: no birthdate field, no date that is
//      not a game or data date, no image for an under-18
//   3. the files follow the contract's own percentile function (share below plus half the ties, x100,
//      rounded as the pipeline's Python rounds, flipped for lower-is-better, over the qualified players
//      of the pool, all positions where the bucket is widened)
//   4. every connector value is held to that math, recomputed here from the raw public files and not
//      from api/_intl.js: values and their per 75 / per 100 / per 40 scaling, percentiles and their pool
//      labels in every mode, settle flags, "not tracked" apart from zero, careers, splits, leaderboards,
//      team ratings and ranks, lineups and With/Without, game box lines, countries
//   5. every league in index.json is reachable through the tools, with no league named in this file
//
// Each tool is called through a real MCP client against these very files, served the way Vercel serves
// them (x.json answered from x.json.gz). No network, no keys. Every published league-season present is
// sampled, so the check grows with the data.

import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const INTL = path.join(ROOT, 'public', 'intl')
const HAVE = existsSync(path.join(INTL, 'index.json.gz'))
const skip = HAVE ? false : 'public/intl is not built on this checkout'
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(INTL, `${p}.json.gz`))).toString('utf8'))
const idx = HAVE ? read('index') : { leagues: [] }
const reg = HAVE ? read('registry') : { stats: [], groups: [] }
const byKey = Object.fromEntries(reg.stats.map((s) => [s.key, s]))
const LS = []                                    // every published league-season: { L, s, doc }
for (const L of idx.leagues) for (const s of L.seasons || []) if (existsSync(path.join(INTL, L.key, s.season, 'players.json.gz'))) LS.push({ L, s, doc: read(`${L.key}/${s.season}/players`) })
// The attempts a shot zone needs (B305), written out again: python3 pipeline/intl/settle.py zones, Dec 22 2026.
const ZONE_SETTLE = {
  euroleague: { rim_fg: 94.4, smid_fg: 141.3, lmid_fg: 100.0, c3_fg: 89.1, ab3_fg: 398.1, rim_freq: 15.8, mid_freq: 18.8 },
  eurocup: { rim_fg: 70.8, smid_fg: 266.1, lmid_fg: 42.2, c3_fg: 89.1, ab3_fg: 75.0, rim_freq: 23.7, mid_freq: 29.9 },
  nextgen: { rim_fg: 63.1, smid_fg: 105.9, lmid_fg: 100.0, c3_fg: 37.6, ab3_fg: 595.7, rim_freq: 22.4, mid_freq: 15.8 },
}
const MIN_POOL = 20                              // spec §11 step 8: no pool under 20 (pipeline/intl/config.py MIN_POOL)

// ---- the contract's arithmetic, written out again here ----------------------------------------
const halfEven = (x) => { const f = Math.floor(x); const d = x - f; return Math.abs(d - 0.5) < 1e-9 ? (f % 2 === 0 ? f : f + 1) : Math.round(x) }
function pct(dist, v, lower) {
  if (v == null || !dist.length) return null
  let below = 0, ties = 0
  for (const x of dist) { if (x < v) below += 1; else if (x === v) ties += 1 }
  const p = 100 * (below + 0.5 * ties) / dist.length
  return halfEven(lower ? 100 - p : p)
}
const scale = (st, v, per, poss, min) => (v == null ? null : st.unit !== 'per' ? v : per === 40 ? (min > 0 ? v * poss / min * 40 : null) : v * per)
const two = (x) => (x == null ? null : Math.round(x * 100) / 100)
const valueIn = (p, i, mode) => (mode === 'raw' ? p.raw[i] : mode === 'with_garbage_time' ? p.gt[i] : (p.adj[i] ?? p.raw[i]))
const widened = (doc, b) => !b || Object.prototype.hasOwnProperty.call((doc.pools.pos || {}).widened || {}, b)
const shard = (id, n) => parseInt(createHash('md5').update(id).digest('hex').slice(0, 4), 16) % n

// What the card shows for one stat, from the file alone, by the page's rules
// (tools/savant-intl/page-src/05c-player.js: valOf, storedKey, poolMembers, poolLabel): { tracked, value,
// percentile, pool }. The page's controls: pool pos|all|age, adjusted or not, garbage time in or out.
function expected(L, doc, p, st, { pool, mode, per }) {
  const i = doc.stats.indexOf(st.key)
  const adj = mode === 'adjusted', gt = mode === 'with_garbage_time', P = pool === 'position' ? 'pos' : pool
  if (i < 0 || !doc.tracked[st.key] || (gt && !doc.families.pbp)) return { tracked: false, value: null, percentile: null }
  const n = p.n[i]
  const v = valueIn(p, i, mode)
  if (n === 0 || v == null) return { tracked: true, value: null, percentile: null }
  const out = { tracked: true, value: two(scale(st, v, per, p.poss, p.min)) }
  const b = p.pos
  // the label
  let lb
  if (P === 'all' || (P === 'pos' && !b)) lb = doc.pools.all.label
  else if (P === 'age') lb = `${doc.pools.age.label}, ${doc.season}`
  else if (widened(doc, b)) lb = doc.pools.pos.widened_label
  else lb = doc.pools[adj ? 'pos' : 'raw'].label
  lb = lb.replace(/\{pos\}/g, String(b || 'player').toLowerCase())
  if (!adj || !doc.players.some((x) => x.adj[i] != null)) lb = lb.replace('schedule-adjusted', 'raw')      // B306: a stat with no adjusted version is raw
  if (gt) lb = lb.replace(', raw', ', raw with garbage time')
  out.pool = lb
  // the file's number where it has one (no bucket: the all-positions pool, which the contract says it is)
  if (!gt && P === 'pos' && b) return { ...out, percentile: num(p.pc[adj ? 'pos' : 'raw'][i]) }
  if (!gt && P === 'pos' && adj) return { ...out, percentile: num(p.pc.all[i]) }
  if (!gt && adj) return { ...out, percentile: num(p.pc[P][i]) }
  // worked out: the qualified players of the pool, in this mode
  const q = doc.players.filter((x) => x.q)
  let members
  if (P === 'all') members = q
  else if (P === 'age') { members = p.age == null ? [] : q.filter((x) => x.age != null && Math.abs(x.age - p.age) <= 0.5); if (members.length < MIN_POOL) return { ...out, percentile: null } }
  else members = widened(doc, b) ? q : q.filter((x) => x.pos === b)
  const dist = members.map((x) => valueIn(x, i, mode)).filter((x) => x != null)
  return { ...out, percentile: pct(dist, v, st.lower), pool_players: dist.length }
}
const num = (x) => (typeof x === 'number' ? x : null)

// ---- the connector, through a real client ---------------------------------------------------------
let server, client
const outputs = []                                // every answer, for the birthdate and image sweeps
before(async () => {
  if (!HAVE) return
  server = http.createServer((req, res) => {
    const u = decodeURIComponent(req.url.split('?')[0])
    const f = path.join(ROOT, 'public', `${u}.gz`)
    if (!u.startsWith('/intl/') || !existsSync(f)) { res.writeHead(200, { 'content-type': 'text/html' }); res.end('<!doctype html>'); return }
    res.writeHead(200, { 'content-type': 'application/json' })
    res.end(gunzipSync(readFileSync(f)))
  })
  await new Promise((r) => server.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  const { tools } = await import('../../api/_intl.js')
  const mcp = new McpServer({ name: 'intl-check', version: '0' })
  for (const t of tools) mcp.registerTool(t.name, t.config, async (a) => { try { const r = await t.run(a); return { content: [{ type: 'text', text: r.text }], structuredContent: r.structured } } catch (e) { return { isError: true, content: [{ type: 'text', text: e.message }] } } })
  const [a, b] = InMemoryTransport.createLinkedPair()
  client = new Client({ name: 'c', version: '0' })
  await Promise.all([mcp.connect(a), client.connect(b)])
})
after(async () => { if (client) await client.close(); if (server) server.close() })

async function call(name, args = {}, { error = false } = {}) {
  const r = await client.callTool({ name, arguments: args })
  const text = r.content[0].text
  outputs.push({ name, args, text, structured: r.structuredContent })
  if (error) { assert.ok(r.isError, `${name} ${JSON.stringify(args)} should have failed`); return text }
  assert.ok(!r.isError, `${name} ${JSON.stringify(args)}: ${text.slice(0, 300)}`)
  assert.match(text, /wcehoops\.com\/international-savant/, `${name}: links to the page`)
  assert.ok(text.length < 14000, `${name}: ${text.length} characters`)
  return { text, s: r.structuredContent }
}

// a handful of players from each season: one per bucket, the unqualified, minors, a player with no bucket
function sample(doc) {
  const pick = []
  for (const b of ['Guard', 'Wing', 'Big']) { const x = doc.players.filter((p) => p.q && p.pos === b); if (x.length) pick.push(x[Math.floor(x.length / 2)]) }
  const nq = doc.players.filter((p) => !p.q && p.poss > 0); if (nq.length) pick.push(nq[0])
  pick.push(...doc.players.filter((p) => p.minor).slice(0, 2))
  const nb = doc.players.filter((p) => !p.pos && p.q); if (nb.length) pick.push(nb[0])
  return [...new Map(pick.map((p) => [p.id, p])).values()]
}

// ---- 1. the files ---------------------------------------------------------------------------------
test('the registry is complete: every stat has its explainer, group, unit and settle key', { skip }, () => {
  assert.ok(reg.stats.length >= 30)
  for (const s of reg.stats) {
    for (const k of ['key', 'label', 'group', 'kind', 'unit', 'family', 'what', 'formula', 'source']) assert.ok(s[k] !== undefined && s[k] !== '', `${s.key}: ${k}`)
    assert.ok(reg.groups.includes(s.group), s.key)
    assert.ok(['per', 'pct1', 'sgn1', 'num1', 'num2'].includes(s.unit), `${s.key}: unit ${s.unit}`)
  }
})

test('every league-season index.json lists has its files, and every array lines up with its stats', { skip }, () => {
  assert.ok(idx.leagues.length >= 1)
  for (const L of idx.leagues) {
    for (const k of ['key', 'name', 'short', 'pools', 'seasons']) assert.ok(L[k] !== undefined, `${L.key}: ${k}`)
    for (const s of L.seasons) {
      for (const f of ['players', 'teams', 'games']) assert.ok(existsSync(path.join(INTL, L.key, s.season, `${f}.json.gz`)), `${L.key} ${s.season}: ${f}`)
    }
  }
  for (const { L, s, doc } of LS) {
    assert.equal(doc.players.length, s.players, `${L.key} ${s.season}: players`)
    assert.equal(doc.players.filter((p) => p.q).length, s.qualified, `${L.key} ${s.season}: qualified`)
    for (const k of doc.stats) assert.ok(byKey[k], `${L.key} ${s.season}: ${k} is not in the registry`)
    for (const p of doc.players) for (const arr of [p.raw, p.adj, p.gt, p.n, p.likely, p.pc.pos, p.pc.raw, p.pc.all, p.pc.age]) assert.equal(arr.length, doc.stats.length, `${p.id}`)
    const t = read(`${L.key}/${s.season}/teams`)
    for (const r of t.teams) assert.ok(existsSync(path.join(INTL, L.key, s.season, 'team', `${r.team}.json.gz`)), `${L.key} ${s.season} ${r.team}`)
  }
})

test('no birthdate, and no image for an under-18, anywhere in public/intl', { skip }, () => {
  const walk = (d) => readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]))
  const banned = /"(bdate|birth[a-z_]*|dob|dateOfBirth|date_of_birth)"\s*:/i
  for (const f of walk(INTL).filter((x) => x.endsWith('.json.gz'))) assert.doesNotMatch(gunzipSync(readFileSync(f)).toString('utf8'), banned, f)
  for (const { L, s, doc } of LS) for (const p of doc.players) if (p.minor) assert.equal(p.img, null, `${L.key} ${s.season} ${p.id}: an under-18 with an image`)
})

// An age the build withholds (a placeholder or impossible birthdate) must not make a junior an adult: in a
// youth competition's last three seasons, every player without an age is flagged a minor (Adam, Dec 2).
test('a youth competition\'s recent players without an age are still under 18: no image, not in search', { skip }, () => {
  const ppl = read('people'), pc = Object.fromEntries(ppl.cols.map((k, i) => [k, i]))
  const people = new Map(ppl.people.map((r) => [r[pc.id], r]))
  let n = 0
  for (const L of idx.leagues.filter((l) => l.minors)) {
    const yrs = L.seasons.map((s) => +s.season.slice(0, 4))
    const last = Math.max(...yrs)
    for (const { L: L2, s, doc } of LS) {
      if (L2.key !== L.key || +s.season.slice(0, 4) < last - 2) continue
      for (const p of doc.players.filter((x) => x.age == null)) {
        n++
        assert.equal(p.minor, true, `${L.key} ${s.season} ${p.id}: no age shown, not flagged a minor`)
        assert.equal(p.img, null)
        const r = people.get(p.id)
        if (r && r[pc.league] === L.key && r[pc.season] === s.season) assert.equal(r[pc.minor], 1, `${p.id}: searchable`)
      }
    }
  }
  console.log(`      ${n} recent youth player-seasons without an age, all minors`)
})

// ---- 3. the files against the contract's function -----------------------------------------------
// The pipeline works its percentiles out on unrounded values; the files carry 4 decimals, so two players
// a hair apart can read as a tie here. One point either way is that; more is the function itself.
test('the files\' percentiles follow the contract\'s function (within the 4-decimal rounding of the files)', { skip }, () => {
  const bad = []
  let n = 0, exact = 0
  for (const { L, s, doc } of LS) {
    const q = doc.players.filter((x) => x.q)
    doc.stats.forEach((k, i) => {
      const st = byKey[k]
      if (!doc.tracked[k]) return
      for (const p of doc.players) {
        const b = p.pos
        const posPool = widened(doc, b) ? q : q.filter((x) => x.pos === b)
        const checks = [['all', p.pc.all[i], q.map((x) => x.adj[i] ?? x.raw[i]), p.adj[i] ?? p.raw[i]]]
        if (b) checks.push(['pos', p.pc.pos[i], posPool.map((x) => x.adj[i] ?? x.raw[i]), p.adj[i] ?? p.raw[i]], ['raw', p.pc.raw[i], posPool.map((x) => x.raw[i]), p.raw[i]])
        else if ((p.adj[i] ?? p.raw[i]) != null && p.pc.all[i] != null && p.pc.pos[i] !== p.pc.all[i]) bad.push(`${L.key} ${s.season} ${p.id} ${k}: no bucket, so the default pool is all positions (pc.pos ${p.pc.pos[i]} should equal pc.all ${p.pc.all[i]})`)
        for (const [pool, got, dist, v] of checks) {
          if (v == null) continue
          const want = pct(dist.filter((x) => x != null), v, st.lower)
          n++
          if (got === want) exact++
          else if (got == null || Math.abs(got - want) > 1) bad.push(`${L.key} ${s.season} ${p.id} ${k} ${pool}: file ${got}, contract ${want}`)
        }
      }
    })
  }
  const nb = bad.filter((x) => x.includes('no bucket')).length
  console.log(`      ${n} file percentiles recomputed: ${exact} exact, ${n - exact - (bad.length - nb)} one point off (4-decimal rounding), ${bad.length - nb} off by more; ${nb} no-bucket players without the all-positions pool`)
  const tally = {}; for (const b of bad) { const w = b.split(" "); const key = `${w[0]} ${w[1]} ${w[3]} ${w[4].replace(":", "")}`; tally[key] = (tally[key] || 0) + 1 }; console.log("      off by more, by season and stat:", JSON.stringify(tally))
  assert.equal(bad.length, 0, `${bad.length} file percentiles break the contract, e.g.:\n${bad.slice(0, 12).join('\n')}\n(pipeline/intl/build.py: the position pools rank r1(value, 6) against unrounded values, so a player can sit below himself; a player with no bucket gets pc.pos for one stat only)`)
})

test('pools are over the floor, or widened and labelled', { skip }, () => {
  for (const { L, s, doc } of LS) {
    for (const [b, n] of Object.entries(doc.pools.pos.n || {})) if (n < MIN_POOL) assert.ok(widened(doc, b), `${L.key} ${s.season}: ${b} pool of ${n} is not widened`)
    for (const key of ['pos', 'raw', 'all']) assert.match(doc.pools[key].label, new RegExp(`^vs .*${L.name}.*, ${s.season}$`), `${L.key} ${s.season} ${key}`)
  }
})

// ---- 4. the connector against the math ------------------------------------------------------------
const MODES = [['adjusted', 'position', 75], ['raw', 'position', 100], ['with_garbage_time', 'position', 40], ['adjusted', 'all', 75], ['raw', 'all', 75], ['adjusted', 'age', 75], ['with_garbage_time', 'all', 100]]

test('every profile value, percentile, pool and flag is the file\'s, or the contract\'s where the page works it out', { skip }, async () => {
  let checked = 0, worked = 0
  for (const { L, s, doc } of LS) {
    for (const p of sample(doc)) {
      for (const [mode, pool, per] of MODES) {
        if (!(L.pools || []).includes(pool)) continue
        const { s: out, text } = await call('intl_get_player_profile', { player: p.id, league: L.key, season: s.season, pool, values: mode, per })
        assert.equal(out.player.id, p.id)
        assert.equal(out.player.age_feb_1, p.age)
        assert.equal(out.player.under_18, !!p.minor)
        if (p.minor) assert.equal(out.player.image, null, `${p.id}: an under-18 with an image`)
        else assert.equal(out.player.image, p.img || null)
        assert.equal(out.stats.length, reg.stats.length)
        for (const r of out.stats) {
          const st = byKey[r.key]
          const want = expected(L, doc, p, st, { pool, mode, per })
          const tag = `${L.key} ${s.season} ${p.id} ${r.key} ${mode}/${pool}/${per}`
          assert.equal(r.tracked, want.tracked, `${tag}: tracked`)
          if (!want.tracked) { assert.equal(r.value, null, tag); assert.match(r.note, /^not tracked/, tag); continue }
          assert.equal(r.value, want.value, `${tag}: value`)
          if (want.value == null) { assert.equal(r.shown, null, `${tag}: a missing value is shown as missing, not zero`); continue }
          assert.equal(r.percentile, want.percentile, `${tag}: percentile`)
          if (r.percentile != null || r.pool) assert.equal(r.pool, want.pool, `${tag}: pool label`)
          if (r.percentile != null) {
            assert.ok(r.percentile >= 0 && r.percentile <= 100, tag)
          }
          if (want.pool_players != null) { assert.equal(r.pool_players, want.pool_players, `${tag}: pool size`); worked++ }
          // the settle point: low only below it, and the likely value scaled as the value is
          const i = doc.stats.indexOf(r.key)
          const k = doc.settle ? (doc.settle[st.settle] ?? doc.settle[st.key] ?? (ZONE_SETTLE[L.key] || {})[st.key] ?? null) : null
          assert.equal(r.settle_point, k, `${tag}: settle point`)
          assert.equal(r.low_sample, k != null && p.n[i] != null && p.n[i] < k, `${tag}: low sample`)
          if (r.low_sample && p.likely[i] != null) assert.equal(r.likely_to_settle_at, two(scale(st, p.likely[i], per, p.poss, p.min)), `${tag}: likely`)
          checked++
        }
        assert.match(text, new RegExp(`within one competition \\(${L.name}, ${s.season}\\)`))
        assert.match(text, /Data through \d{4}-\d{2}-\d{2}/)
      }
    }
  }
  console.log(`      ${checked} profile values held to the files across ${LS.length} league-seasons; ${worked} percentiles worked out as the page does`)
  assert.ok(checked > 100)
})

test('a zone percentage on a few attempts is flagged, and a stat with no adjusted version is not called adjusted (B305, B306)', { skip }, async () => {
  for (const { L, s, doc } of LS.filter((x) => x.doc.tracked.c3_fg)) {
    const { s: out, text } = await call('intl_leaderboard', { stat: 'c3_fg', league: L.key, season: s.season, limit: 100 })
    for (const r of out.rows) { assert.equal(r.low_sample, r.sample < ZONE_SETTLE[L.key].c3_fg, `${r.name}, ${r.sample} corner threes`); assert.doesNotMatch(r.pool || '', /schedule-adjusted/) }
    assert.match(text.split('\n')[0], /raw \(no schedule-adjusted version of this stat\)/)
    assert.doesNotMatch(text, /, schedule-adjusted,/)
  }
  const { L, s } = LS[0]
  for (const [stat, word] of [['pir', /raw \(no schedule/], ['pts', /positions, schedule-adjusted, per 75/]]) assert.match((await call('intl_leaderboard', { stat, league: L.key, season: s.season })).text, word)
})

test('minutes are the minutes played, draws show, a retired id opens the man it became', { skip }, async () => {
  for (const { L, s, doc } of LS.filter((_, i) => i % 9 === 0)) {
    const p = doc.players.find((x) => x.q)
    const { s: out, text } = await call('intl_get_player_profile', { player: p.id, league: L.key, season: s.season })
    assert.equal(out.player.minutes, p.min_all ?? p.min)
    assert.ok(text.includes(`${p.min_all ?? p.min} minutes`))
  }
  for (const { L, s } of LS) for (const t of read(`${L.key}/${s.season}/teams`).teams.filter((x) => x.d)) {
    const { s: out, text } = await call('intl_team_profile', { team: t.team, league: L.key, season: s.season })
    assert.equal(out.team.d, t.d); assert.ok(text.includes(`: ${t.w}-${t.l}-${t.d}.`), text.slice(0, 120))
  }
  for (const [old, id] of Object.entries(read('people').moved || {}).slice(0, 5)) assert.equal((await call('intl_player_career', { player: old })).s.player.id, id)
})

test('a stat a season did not track is "not tracked", never zero', { skip }, async () => {
  let n = 0
  for (const { L, s, doc } of LS) {
    const off = doc.stats.filter((k) => !doc.tracked[k])
    if (!off.length) continue
    const p = doc.players.find((x) => x.q) || doc.players[0]
    const { s: out, text } = await call('intl_get_player_profile', { player: p.id, league: L.key, season: s.season })
    for (const k of off) { const r = out.stats.find((x) => x.key === k); assert.equal(r.tracked, false); assert.equal(r.value, null); assert.equal(r.percentile, null); n++ }
    assert.match(text, /not tracked/)
  }
  // and a value on no sample is not a zero either
  for (const { L, s, doc } of LS) {
    const p = doc.players.find((x) => x.n.some((n0, i) => n0 === 0 && doc.tracked[doc.stats[i]] && x.raw[i] === 0))
    if (!p) continue
    const { s: out } = await call('intl_get_player_profile', { player: p.id, league: L.key, season: s.season })
    for (const r of out.stats) { const i = doc.stats.indexOf(r.key); if (r.tracked && p.n[i] === 0) { assert.equal(r.value, null, `${p.id} ${r.key}`); assert.equal(r.note, 'no sample'); n++ } }
    break
  }
  console.log(`      ${n} not-tracked or no-sample stats answered as missing`)
})

test('careers: every player is in the shard md5(id) names, and the tool quotes it, scaled and with its pool', { skip }, async () => {
  const nShards = (idx.files && idx.files.careers_shards) || 64
  const shards = {}
  const shardOf = (id) => { const k = shard(id, nShards); if (!shards[k]) shards[k] = read(`careers/${String(k).padStart(2, '0')}`); return shards[k] }
  for (const { L, s, doc } of LS) for (const p of doc.players) assert.ok(shardOf(p.id)[p.id] && shardOf(p.id)[p.id].seasons.some((x) => x.league === L.key && x.season === s.season), `${p.id} ${L.key} ${s.season}: not in careers/${shard(p.id, nShards)}`)
  for (const { L, doc } of LS.slice(0, 6)) {
    for (const p of sample(doc).slice(0, 3)) {
      for (const per of [75, 40]) {
        const { s: out } = await call('intl_player_career', { player: p.id, per })
        const c = shardOf(p.id)[p.id]
        assert.equal(out.seasons.length, c.seasons.length)
        out.seasons.forEach((x, j) => {
          const cs = c.seasons[j]
          assert.equal(x.season, cs.season); assert.equal(x.league, cs.league)
          for (const [k, v] of Object.entries(x.stats)) {
            assert.equal(v.value, two(scale(byKey[k], cs[k], per, cs.poss, cs.min)), `${p.id} ${cs.season} ${k}`)
            if (k !== 'pir') assert.equal(v.percentile, cs.pc[k] ?? null, `${p.id} ${cs.season} ${k} pc`)
          }
          assert.match(x.pool, new RegExp(`^vs .*${(idx.leagues.find((l) => l.key === cs.league) || L).name}.*, schedule-adjusted, ${cs.season}$`))
        })
        if (p.minor) assert.equal(out.player.under_18, true)
      }
    }
  }
})

test('splits, zones and the game log are the team file\'s, scaled per 75, per 100 and per 40', { skip }, async () => {
  for (const { L, s, doc } of LS) {
    for (const p of sample(doc).slice(0, 3)) {
      for (const per of [75, 100, 40]) {
        const { s: out } = await call('intl_player_splits', { player: p.id, season: s.season, per })
        if (out.league !== L.key) continue                        // he played two leagues that season; the other was opened
        const T = read(`${L.key}/${s.season}/team/${p.team}`)
        const sp = (T.splits || {})[p.id] || {}
        for (const [k, v] of Object.entries(sp)) {
          const got = Object.values(out.splits).find((o) => o.games === v.gp && o.minutes === v.min && o.possessions === v.poss)
          assert.ok(got, `${p.id} split ${k}`)
          for (const sk of ['pts', 'ast', 'reb', 'ts', 'fg3']) if (v[sk] != null) assert.equal(got[sk], two(scale(byKey[sk], v[sk], per, v.poss, v.min)), `${p.id} ${k} ${sk} per ${per}`)
        }
        const z = (T.charts || {})[p.id]
        if (z && (p.teams || [p.team]).length === 1) for (const r of out.zones) assert.deepEqual([r.fga, r.fgm], z.z[r.zone], `${p.id} zone ${r.zone}`)
        if ((p.teams || [p.team]).length === 1) assert.equal(out.games.length, ((T.logs || {})[p.id] || []).length)
      }
    }
  }
})

test('leaderboards: order, values and percentiles as the files give them, qualified players by default', { skip }, async () => {
  for (const { L, s, doc } of LS) {
    for (const k of ['pts', 'ts', 'fg3', 'tov_pct', 'usg', 'rapm'].filter((x) => doc.tracked[x] && byKey[x])) {
      const st = byKey[k], i = doc.stats.indexOf(k)
      for (const position of ['all', 'Guard']) {
        const { s: out } = await call('intl_leaderboard', { stat: k, league: L.key, season: s.season, position, limit: 10 })
        const want = doc.players.filter((p) => p.q && (p.adj[i] ?? p.raw[i]) != null && (position === 'all' || p.pos === position)).sort((a, b) => (st.lower ? 1 : -1) * ((a.adj[i] ?? a.raw[i]) - (b.adj[i] ?? b.raw[i])))
        assert.equal(out.players, want.length, `${L.key} ${s.season} ${k} ${position}`)
        out.rows.forEach((r, j) => {
          const p = doc.players.find((x) => x.id === r.id)
          assert.equal(valueIn(p, i, 'adjusted'), valueIn(want[j], i, 'adjusted'), `${k} rank ${j + 1}`)
          const e = expected(L, doc, p, st, { pool: position === 'all' ? 'all' : 'position', mode: 'adjusted', per: 75 })
          assert.equal(r.value, e.value); assert.equal(r.percentile, e.percentile); if (r.percentile != null) assert.equal(r.pool, e.pool)
        })
      }
    }
    // a minimum sample opens the list to everyone with that sample
    const i = doc.stats.indexOf('pts')
    if (i >= 0) { const { s: out } = await call('intl_leaderboard', { stat: 'pts', league: L.key, season: s.season, min_sample: 50, limit: 5 }); assert.equal(out.players, doc.players.filter((p) => (p.n[i] || 0) >= 50 && (p.adj[i] ?? p.raw[i]) != null).length) }
  }
})

test('teams: ratings, four factors and ranks are teams.json\'s; rankings sort as the file does', { skip }, async () => {
  for (const { L, s } of LS) {
    const t = read(`${L.key}/${s.season}/teams`)
    const { s: rk } = await call('intl_team_rankings', { league: L.key, season: s.season, sort: 'adjd' })
    assert.equal(rk.teams.length, t.teams.filter((x) => x.adjd != null).length)
    rk.teams.forEach((r, j) => { if (j) assert.ok(r.value >= rk.teams[j - 1].value, 'adjd: lower first'); assert.equal(r.rank, 1 + t.teams.filter((x) => x.adjd < r.value).length) })
    for (const r of t.teams.slice(0, 3)) {
      const { s: out } = await call('intl_team_profile', { team: r.team, league: L.key, season: s.season })
      for (const k of ['w', 'l', 'adjo', 'adjd', 'net', 'tempo', 'sos', 'luck']) assert.equal(out.team[k], r[k], `${r.team} ${k}`)
      assert.deepEqual(out.team.four, r.four)
      assert.equal(out.ranks.net.rank, 1 + t.teams.filter((x) => x.net > r.net).length)
      assert.equal(out.ranks.oefg.rank, 1 + t.teams.filter((x) => x.four.oefg < r.four.oefg).length)
      assert.equal(out.roster.length, (r.roster || []).length)
      assert.match(out.ranks_pool, new RegExp(`the ${t.teams.length} ${L.name} teams, ${s.season}`))
    }
  }
})

test('lineups: units, on/off and With/Without are lineups.py\'s rows, or "not built yet"', { skip }, async () => {
  let built = 0
  for (const { L, s } of LS) {
    const t = read(`${L.key}/${s.season}/teams`)
    for (const r of t.teams.slice(0, 2)) {
      const T = read(`${L.key}/${s.season}/team/${r.team}`)
      const { s: out, text } = await call('intl_lineups', { team: r.team, league: L.key, season: s.season })
      if (!T.lineups) { assert.equal(out.built, false); assert.match(text, /not (built yet|tracked)/); continue }
      built++
      const lu = T.lineups, c = Object.fromEntries(lu.cols.map((x, i) => [x, i]))
      out.units.forEach((u, j) => { const row = lu.lineups['5'][j]; assert.equal(u.possessions, row[c.poss]); assert.equal(u.net, row[c.net]); assert.equal(u.luck_adjusted, row[c.adj]); assert.equal(u.shrunk, row[c.est]) })
      assert.equal(out.onoff.length, lu.onoff.length)
      // With/Without for the first pair of regulars, all four cells
      const wc = Object.fromEntries(lu.ww_cols.map((x, i) => [x, i]))
      const pair = lu.ww[0]
      if (!pair) continue
      const nameOf = (code) => out.onoff.find((o) => o.id.endsWith(code)).name
      const [a, b] = [nameOf(pair[wc.a]), nameOf(pair[wc.b])]
      for (const [w, wo, cell] of [[[a, b], [], 'both'], [[a], [b], 'a'], [[b], [a], 'b'], [[], [a, b], 'none']]) {
        const { s: o2 } = await call('intl_lineups', { team: r.team, league: L.key, season: s.season, size: 2, with: w, without: wo })
        assert.equal(o2.with_without.possessions, pair[wc[`${cell}_poss`]], `${r.team} ${cell}`)
        assert.equal(o2.with_without.net, pair[wc[`${cell}_net`]])
        assert.equal(o2.with_without.luck_adjusted, pair[wc[`${cell}_adj`]])
      }
    }
  }
  console.log(`      ${built} team lineup files read`)
})

test('a game: score from games.json, each box line from the team files\' logs', { skip }, async () => {
  for (const { L, s } of LS) {
    const g = read(`${L.key}/${s.season}/games`)
    const gi = Object.fromEntries(g.cols.map((c, i) => [c, i]))
    for (const x of [g.games[0], g.games[g.games.length - 1]].filter(Boolean)) {
      const { s: out } = await call('intl_game', { game_id: x[gi.gid] })
      assert.equal(out.game.home_pts, x[gi.hs]); assert.equal(out.game.away_pts, x[gi.as]); assert.equal(out.game.league, L.key)
      for (const side of ['home', 'away']) {
        const T = read(`${L.key}/${s.season}/team/${x[gi[side]]}`)
        const lines = Object.entries(T.logs).flatMap(([id, rows]) => rows.filter((r) => r[0] === x[gi.gid]).map((r) => [id, r]))
        assert.equal(out.box[side].players.length, lines.length)
        const pm = T.log_cols.indexOf('pm'), noPm = lines.every(([, r]) => !r[pm])      // never tracked, so not a 0 (B617)
        for (const [id, r] of lines) { const o = out.box[side].players.find((y) => y.id === id); for (const [k, c] of T.log_cols.entries()) if (k) assert.equal(o[c], c === 'pm' && noPm ? null : r[k], `${id} ${c}`) }
      }
    }
  }
})

test('countries: each nationality\'s players are countries.json\'s; search finds people.json, accents ignored', { skip }, async () => {
  const C = read('countries')
  for (const c of (idx.countries || []).slice(0, 4)) {
    const { s: out } = await call('intl_country', { country: c.code })
    assert.equal(out.players, new Set(C[c.code].players.map((x) => x[0])).size)
    assert.equal(out.players, c.n)
  }
  await call('intl_country', {})
  const ppl = read('people')
  const cols = Object.fromEntries(ppl.cols.map((c, i) => [c, i]))
  for (const r of ppl.people.filter((_, j) => j % Math.max(1, Math.floor(ppl.people.length / 12)) === 0)) {
    const { s: out } = await call('intl_search_players', { query: r[cols.name].normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase() })
    assert.ok(out.players.some((p) => p.id === r[cols.id]), r[cols.name])
    const hit = out.players.find((p) => p.id === r[cols.id])
    assert.equal(hit.under_18, !!r[cols.minor])
  }
})

// ---- 5. every league reachable, nothing private in any answer ---------------------------------------
test('every league in index.json is reachable through the tools', { skip }, async () => {
  const { s: all } = await call('intl_leagues')
  assert.deepEqual(all.leagues.map((l) => l.key), idx.leagues.map((l) => l.key))
  for (const L of idx.leagues) {
    const { s: one } = await call('intl_leagues', { league: L.name })
    assert.equal(one.leagues[0].key, L.key)
    if (!(L.seasons || []).length) continue
    const { s: lb } = await call('intl_leaderboard', { league: L.key, stat: 'pts' })
    assert.equal(lb.league, L.key)
    const { s: tr } = await call('intl_team_rankings', { league: L.short })
    assert.equal(tr.league, L.key)
  }
})

test('no answer carries a birthdate, a birth field, or an image of an under-18', { skip }, async () => {
  const dates = new Set([idx.built, idx.through])
  for (const L of idx.leagues) for (const s of L.seasons || []) { dates.add(s.through); const g = read(`${L.key}/${s.season}/games`); for (const x of g.games) dates.add(x[g.cols.indexOf('date')]) }
  const F = existsSync(path.join(INTL, 'front.json.gz')) ? read('front') : { leagues: {} }
  for (const f of Object.values(F.leagues || {})) for (const d of f.week || []) dates.add(d)
  const minors = new Set(LS.flatMap(({ doc }) => doc.players.filter((p) => p.minor).map((p) => p.id)))
  assert.ok(outputs.length > 50, `${outputs.length} answers`)
  for (const o of outputs) {
    const all = `${o.text}\n${JSON.stringify(o.structured)}`
    for (const m of all.matchAll(/\b(19|20)\d{2}-\d{2}-\d{2}\b/g)) assert.ok(dates.has(m[0]), `${o.name}: ${m[0]} is not a game or data date`)
    assert.doesNotMatch(JSON.stringify(o.structured || {}), /"(bdate|birth[a-z_]*|dob|date_of_birth)"\s*:/i, o.name)
    const walk = (x) => { if (!x || typeof x !== 'object') return; if (minors.has(x.id) && 'image' in x) assert.equal(x.image, null, `${o.name}: ${x.id}`); for (const v of Object.values(x)) walk(v) }
    walk(o.structured)
  }
  console.log(`      ${outputs.length} answers swept`)
})

// 5b. The files against themselves (Dec 22 2026, B300 to B304 and B307): each number below is worked out a second way,
// from the game logs and the final scores. A season built before then has no min_all; only the season in progress may
// still be one (the next refresh rebuilds it), and it is named.
const newest = LS.map((x) => x.s.season).sort().at(-1)
const REBUILT = LS.filter(({ doc }) => doc.players.some((p) => p.min_all != null))
test('every finished season is on the current build', { skip }, () => {
  const old = LS.filter((x) => !REBUILT.includes(x))
  if (old.length) console.log(`      waiting for the next refresh: ${old.map((x) => `${x.L.key} ${x.s.season}`).join(', ')}`)
  assert.deepEqual(old.filter((x) => x.s.season !== newest).map((x) => `${x.L.key} ${x.s.season}`), [])
})

test('heights and weights are ones a person can have (B307)', { skip }, () => {
  const bad = REBUILT.flatMap(({ L, s, doc }) => doc.players.filter((p) => (p.ht != null && (p.ht < 150 || p.ht > 240)) || (p.wt != null && (p.wt < 45 || p.wt > 180))).map((p) => `${p.name} ${L.key} ${s.season}: ${p.ht} cm, ${p.wt} kg`))
  assert.deepEqual(bad, [])
})

test('one man has one id: no two ids share a name and an age that can be one birthdate (B300)', { skip }, () => {
  const csv = readFileSync(path.join(ROOT, 'pipeline/intl/manual/same_player.csv'), 'utf8').trim().split('\n').slice(1).map((l) => l.match(/("[^"]*"|[^,]*)(,|$)/g).map((x) => x.replace(/,$/, '').replace(/^"|"$/g, '')))
  const ruled = new Set(csv.map((r) => [`el${r[0]}`, `el${r[2]}`].sort().join(' ')))
  const retired = new Set(csv.filter((r) => r[4] === 'same').map((r) => `el${r[0]}`))
  const key = (n) => n.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean).sort().join(' ')
  const men = new Map()                          // id -> name and the range of birth years his published ages allow
  for (const { s, doc } of LS) for (const p of doc.players) {
    assert.ok(!retired.has(p.id), `${p.id} ${p.name} ${s.season}: a retired id is still published`)
    if (p.age == null) continue
    const at = +s.season.slice(0, 4) + 1, m = men.get(p.id) || { name: p.name, lo: -Infinity, hi: Infinity }
    m.lo = Math.max(m.lo, at - p.age - 0.055); m.hi = Math.min(m.hi, at - p.age + 0.055); men.set(p.id, m)
  }
  const by = new Map()
  for (const [id, m] of men) by.set(key(m.name), [...(by.get(key(m.name)) || []), { id, ...m }])
  const pairs = []
  for (const g of by.values()) for (let i = 0; i < g.length; i++) for (let j = i + 1; j < g.length; j++) if (Math.max(g[i].lo, g[j].lo) <= Math.min(g[i].hi, g[j].hi) && !ruled.has([g[i].id, g[j].id].sort().join(' '))) pairs.push(`${g[i].name}: ${g[i].id}, ${g[j].id}`)
  assert.deepEqual(pairs, [], 'rule on each pair in pipeline/intl/manual/same_player.csv')
  const moved = read('people').moved || {}
  for (const [o, n] of Object.entries(moved)) { assert.ok(retired.has(o)); assert.ok(read('people').people.some((r) => r[0] === n), `${o} -> ${n}`) }
})

test("a team's record is its final scores, draws and all (B301)", { skip }, () => {
  const off = []
  for (const { L, s } of REBUILT) {
    const g = read(`${L.key}/${s.season}/games`), c = Object.fromEntries(g.cols.map((k, i) => [k, i])), R = {}
    for (const x of g.games) for (const [t, a, b] of [[x[c.home], x[c.hs], x[c.as]], [x[c.away], x[c.as], x[c.hs]]]) { const r = (R[t] ||= { gp: 0, w: 0, l: 0, d: 0 }); r.gp++; r[a > b ? 'w' : a < b ? 'l' : 'd']++ }
    for (const t of read(`${L.key}/${s.season}/teams`).teams) { const r = R[t.team]; if (t.gp !== r.gp || t.w !== r.w || t.l !== r.l || (t.d || 0) !== r.d) off.push(`${L.key} ${s.season} ${t.team}: shows ${t.w}-${t.l}-${t.d || 0}, played ${r.w}-${r.l}-${r.d}`) }
  }
  assert.deepEqual(off, [])
})

test('minutes shown are the box minutes: his game logs add up to them (B302, B303)', { skip }, () => {
  const off = []
  let n = 0
  for (const { L, s, doc } of REBUILT) {
    const min = {}, gp = {}, timed = {}
    // every team file, not teams.json's list: Next Gen 2021-22 has a select side (NGS) with a file and no row there
    for (const f of readdirSync(path.join(INTL, L.key, s.season, 'team'))) {
      const T = read(`${L.key}/${s.season}/team/${f.replace('.json.gz', '')}`), m = T.log_cols.indexOf('min')
      for (const [id, rows] of Object.entries(T.logs)) { gp[id] = (gp[id] || 0) + rows.length; min[id] = (min[id] || 0) + rows.reduce((a, r) => a + (r[m] || 0), 0); timed[id] = (timed[id] || 0) + rows.filter((r) => r[m] != null).length }
    }
    for (const t of read(`${L.key}/${s.season}/teams`).teams) {
      if (t.roster[0] && t.roster[0].length > 2) {
        // B526: his minutes and games for this club, from its own game logs; a man who moved is on both rosters
        const T = read(`${L.key}/${s.season}/team/${t.team}`), m = T.log_cols.indexOf('min'), here = new Set(doc.players.map((p) => p.id))
        assert.equal(t.roster.length, Object.keys(T.logs).filter((id) => here.has(id)).length, `${L.key} ${s.season} ${t.team}: every man with a game is on the roster`)
        for (const [id, min, games] of t.roster) {
          const rows = T.logs[id] || [], sum = rows.reduce((a, r) => a + (r[m] || 0), 0)
          if (games !== new Set(rows.map((r) => r[0])).size || Math.abs((min || 0) - sum) > 0.05 * rows.length + 0.06) off.push(`${L.key} ${s.season} ${t.team} ${id}: roster ${min} min, ${games} games; logs ${sum.toFixed(1)}, ${rows.length}`)
        }
      } else {
        const ros = Object.fromEntries(t.roster)
        for (const p of doc.players) if (p.team === t.team && ros[p.id] !== p.min_all) off.push(`${L.key} ${s.season} ${p.name}: roster ${ros[p.id]}, card ${p.min_all}`)
      }
    }
    for (const p of doc.players) {
      n++
      // a game with no minutes on record is not a game of 0 minutes: it stays out of minutes a game, and a man with nothing else has none
      if ((p.gp_min ?? p.gp) !== timed[p.id] || (p.min_all == null) !== !timed[p.id] || (p.min == null) !== !timed[p.id]) off.push(`${L.key} ${s.season} ${p.name}: ${p.gp_min ?? p.gp} of ${p.gp} games with minutes, logs have ${timed[p.id]}; shows ${p.min_all}`)
      if (p.gp !== gp[p.id] || Math.abs(p.min_all - min[p.id]) > 0.05 * p.gp + 0.06 || p.min > p.min_all + 0.11) off.push(`${L.key} ${s.season} ${p.name}: ${p.gp} games ${p.min_all} min (${p.min} for rates), logs ${gp[p.id]} games ${(min[p.id] || 0).toFixed(1)}`)
    }
  }
  assert.deepEqual(off.slice(0, 20), [], `${off.length} of ${n}`)
  // euroleaguebasketball.net's own totals would do here too; this one game is the find itself (EuroCup 2024-25 game 106)
  const T = read('eurocup/2024-25/players').players.find((p) => p.id === 'el009299')
  const log = read(`eurocup/2024-25/team/${T.team}`), r = log.logs.el009299.find((x) => x[0] === 'U2024_106')
  assert.ok(r, 'Mantas Rubstavicius started EuroCup 2024-25 game 106')
  assert.deepEqual([r[log.log_cols.indexOf('min')], r[log.log_cols.indexOf('pts')]], [26.7, 19])
})

test('shot zones leave garbage time out as every other stat does, and the toggle puts it back (B304)', { skip }, () => {
  const over = []
  const far = [], GAME_207 = new Set(['Dante Calabria', 'Iker Iturbe'])
  let zones = 0, back = 0, men = 0
  for (const { L, s, doc } of REBUILT) {
    if (!doc.families.shots) continue
    const at = (k) => doc.stats.indexOf(k), [c3, ab3, f3, rim] = ['c3_fg', 'ab3_fg', 'fg3', 'rim_fg'].map(at)
    for (const p of doc.players) {
      men++
      const more = (p.n[c3] || 0) + (p.n[ab3] || 0) - (p.n[f3] || 0)
      if (more > 2.11 && !GAME_207.has(p.name)) far.push(`${L.key} ${s.season} ${p.name}: ${p.n[c3]} + ${p.n[ab3]} threes by zone, ${p.n[f3]} in 3P%`)
      if (more > 0.11) over.push(`${L.key} ${s.season} ${p.name}: ${p.n[c3]} + ${p.n[ab3]} threes by zone, ${p.n[f3]} in 3P%`)
      if (doc.families.pbp && p.raw[rim] != null) { zones++; if (p.gt[rim] != null) back++ }
    }
  }
  // The league's play-by-play has an attempt or two more than its box for a few men: 24 of 18,492, traced one by one Dec 22
  // 2026 (18 by one, 4 by two). The other two are in EuroCup 2007-08 game 207, whose plays match no man's box. With garbage
  // time left in it was 8,297 men and up to 25 attempts.
  assert.deepEqual(far, [])
  assert.ok(over.length <= men * 0.002, `${over.length} of ${men}: ${over.slice(0, 20).join('; ')}`)
  // seasons whose box fails its gate have no garbage-time toggle: the page turns it off for every stat
  if (zones) assert.equal(back, zones, 'rim FG% with garbage time in')
})

test('possessions are real ones: no season of teams or men runs far from the box formula (B394, B396)', { skip }, () => {
  // Limits set on the finished seasons rebuilt Dec 22 2026, against the same seasons with the feed's wrong clocks:
  //   a team's tempo         60.4 to 91.6                      27.8 to 57 at the low end in seven broken seasons
  //   points a possession    0.856 to 1.123 a season           1.157 to 1.229 in EuroCup 2011-12 to 2014-15
  //   top qualified steal %  13.0 (Next Gen 2004-05)           15.8 and 242.9 in Next Gen 2018-19 and 2008-09
  //   men outside 50 to 95 possessions per 40   3.1% a season  4.5 to 18.8% in EuroCup 2012-13, Next Gen 2011-15 and 2018-19
  // The season in progress has too few games for them; build.py's own 5% gate covers it.
  const off = []
  for (const { L, s, doc } of REBUILT.filter((x) => x.s.season !== newest)) {
    const at = (k) => doc.stats.indexOf(k), name = `${L.key} ${s.season}`
    const tempo = read(`${L.key}/${s.season}/teams`).teams.filter((x) => x.tempo != null)
    assert.ok(tempo.length, `${name}: no team has a tempo`)
    for (const x of tempo) if (x.tempo < 60 || x.tempo > 93) off.push(`${name} ${x.team}: tempo ${x.tempo}`)
    const p = doc.players.filter((x) => x.poss && x.raw[at('pts')] != null).reduce((a, x) => [a[0] + x.raw[at('pts')] * x.poss, a[1] + x.poss], [0, 0])
    const ppp = 5 * p[0] / p[1]
    if (!(ppp >= 0.85 && ppp <= 1.15)) off.push(`${name}: ${ppp.toFixed(3)} points a possession`)
    for (const x of doc.players) if (x.q && x.raw[at('stl_pct')] > 15) off.push(`${name} ${x.name}: steal % ${x.raw[at('stl_pct')]}`)
    const per40 = doc.players.filter((x) => x.q && x.min && x.poss).map((x) => 40 * x.poss / x.min), odd = per40.filter((v) => v < 50 || v > 95).length
    if (odd > per40.length * 0.04) off.push(`${name}: ${odd} of ${per40.length} men outside 50 to 95 possessions per 40`)
  }
  assert.deepEqual(off, [])
})

test('transition share is tracked only where the clock has seconds, and is a share a team can run (B395)', { skip }, () => {
  const off = []
  for (const { L, s, doc } of REBUILT) {
    const i = doc.stats.indexOf('tr_freq')
    if (Number(s.season.slice(0, 4)) < 2011 && doc.tracked.tr_freq) off.push(`${L.key} ${s.season}: tracked on whole minutes`)
    const v = doc.players.filter((p) => p.q && p.raw[i] != null).map((p) => p.raw[i])
    if (doc.tracked.tr_freq ? !v.length || v.reduce((a, b) => a + b, 0) / v.length > 25 : v.length) off.push(`${L.key} ${s.season}: ${v.length} men, average ${(v.reduce((a, b) => a + b, 0) / v.length).toFixed(1)}`)
  }
  assert.deepEqual(off, [])
})

// Dec 29 2026: the team pages printed codes ("el006540, el011194, ...") for names in every lineup, pair and on/off row:
// the files had moved to WCE ids and the page still stripped the prefix. The page's own lookup runs here on every file.
test('the page names every man in a team\'s lineups, on/off and pairs', () => {
  const html = readFileSync(path.join(ROOT, 'public/international-savant.html'), 'utf8')
  const src = html.match(/function lineupMan\(e,by,team\)\{[\s\S]*?\n\}/)
  assert.ok(src, 'lineupMan is gone from the page')
  // five names on one line are wider than a phone, and the pinned column then sits on top of the numbers
  assert.match(html, /\.tbl td\.lu\{white-space:normal/)
  assert.match(html, /<td class="pin lu">'\+r\[C\.ids\]/)
  const lineupMan = new Function('PBY', `${src[0]}; return lineupMan`)({})
  const read = (rel) => JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public/intl', `${rel}.json.gz`))))
  const codes = []
  let men = 0
  for (const L of read('index').leagues) for (const s of L.seasons.slice(0, 2)) {
    const by = Object.fromEntries(read(`${L.key}/${s.season}/players`).players.map((p) => [p.id, p]))
    for (const t of read(`${L.key}/${s.season}/teams`).teams) {
      const lu = read(`${L.key}/${s.season}/team/${t.team}`).lineups
      if (!lu) continue
      const c = (lu.cols || []).indexOf('ids')
      const ids = new Set([...Object.values(lu.lineups).flat().flatMap((r) => r[c]), ...(lu.onoff || []).map((r) => r[0]), ...(lu.men || [])])
      for (const e of ids) { men++; if (!lineupMan(e, by, t.team).id) codes.push(`${L.key} ${s.season} ${t.team} ${e}`) }
    }
  }
  assert.ok(men > 500, `${men} men looked up`)
  assert.deepEqual(codes, [])
})

// Dec 30 2026: the feed sends 0 for every man's plus-minus before 2012-13, and the game logs printed it as a real 0.
// The ABA League's box scores have none before 2014-15.
test('a game nobody has a plus-minus in reads as not tracked, on the page and in the connector (B617)', async () => {
  const src = readFileSync(path.join(ROOT, 'public/international-savant.html'), 'utf8').match(/function realPM\(d\)\{[\s\S]*?return d;\}/)
  assert.ok(src, 'realPM is gone from the page')
  const page = new Function(`${src[0]}; return realPM`)()
  const { realPM } = await import(path.join(ROOT, 'api/_intl.js'))
  const read = (rel) => JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public/intl', `${rel}.json.gz`))))
  const made = () => ({ log_cols: ['gid', 'pm'], logs: { a: [['g1', 0], ['g2', 5]], b: [['g1', 0], ['g2', 0]] } })
  for (const f of [page, realPM]) assert.deepEqual(f(made()).logs, { a: [['g1', null], ['g2', 5]], b: [['g1', null], ['g2', 0]] })
  let gone = 0
  for (const L of read('index').leagues) for (const s of L.seasons) for (const t of read(`${L.key}/${s.season}/teams`).teams.slice(0, 3)) {
    const file = `${L.key}/${s.season}/team/${t.team}`
    const a = page(read(file)), b = realPM(read(file)), i = a.log_cols.indexOf('pm')
    assert.deepEqual(a.logs, b.logs, file)
    const rows = Object.values(a.logs).flat(), none = rows.filter((r) => r[i] == null).length
    gone += none
    if (Number(s.season.slice(0, 4)) >= (L.key === 'aba' ? 2014 : 2012)) assert.equal(none, 0, `${file}: ${none} lines lost their plus-minus`)
    else if (![2000, 2001, 2008].includes(Number(s.season.slice(0, 4)))) assert.equal(none, rows.length, file)
  }
  assert.ok(gone > 1000, `${gone} lines not tracked`)
})

test("the pipeline's own rules, on made-up games", () => {
  for (const f of ['test_intl.py', 'test_aba.py']) {
    const r = spawnSync('python3', ['-W', 'ignore', path.join(ROOT, 'pipeline/intl', f)], { encoding: 'utf8' })
    assert.equal(r.status, 0, r.stderr)
  }
})

// 6. The page's in-page controls keep the view. tools/savant-intl/controls.py drives Chrome over every
// view (player, players, team, teams, leaders, country, front), changes every dropdown and toggle once
// and checks that the view, the player or team and the other settings survive, and that Back and Forward
// still work. Added Dec 2 2026 after every control sent you to the front page. Needs Playwright for
// Python with Chrome; without it the test says so and skips rather than passing quietly.
test('the page: every dropdown and toggle keeps the view and its settings; back and forward work', { skip, timeout: 900000 }, async (t) => {
  const r = spawnSync('python3', [path.join(ROOT, 'tools/savant-intl/controls.py'), path.join(ROOT, 'public')], { encoding: 'utf8', timeout: 900000 })
  if (r.status === 3) return t.skip('Playwright for Python is not installed (pip install playwright): the browser walk did not run')
  const out = `${r.stdout || ''}${r.stderr || ''}`
  console.log(out.trim().split('\n').slice(-3).map((l) => `      ${l}`).join('\n'))
  assert.equal(r.status, 0, out.split('\n').filter((l) => l.startsWith('FAIL') || l.startsWith('  ')).join('\n') || out.slice(-2000))
})
