// End-to-end check for the AI connector (api/mcp.js) and its basketball section
// (api/_basketball.js, on api/_core.js).
//
//   npm run check:savant-mcp        (node --test tools/savant-mcp/check.mjs)
//
// Three questions, in order of how much they matter:
//
//   1. Does a profile say exactly what the Savant API files say, for every player in every
//      season? (check:savant-api already ties those files to the page, so together the two
//      checks tie an AI's answer to the card a fan sees.)
//   2. Does a real MCP client get on with the endpoint: handshake, tool list, tool calls,
//      results that fit their declared shape, and the HTTP manners the spec asks for?
//   3. When a question cannot be answered — a name three men share, a season that never
//      happened, the data being down — does it say what to do next rather than guess or
//      fall over?
//
// It also makes one pass over the whole connector: every tool of every section, called
// through the real endpoint, against files written the way the build writes them and served
// the way Vercel serves them (x.json answered from x.json.gz). Each section's own check, in
// the folder beside this one, is where its numbers are held to its page.
//
// The data is built from public/ and served from a local port, so there is no network and no
// dependence on what is live. Takes a few seconds.

import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import vm from 'node:vm'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js'
import { buildSavantApi, writeAll } from '../../scripts/lib/savant-api.mjs'
import { readSavantDataForChecks } from '../../scripts/lib/savant-merge.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'
import { CONNECTOR_URL, EXAMPLE, PROMPTS } from '../../src/data/connector.js'
import { startStore } from './redis.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const html = readFileSync(path.join(ROOT, 'public/basketball-savant.html'), 'utf8')
const data = readSavantDataForChecks(path.join(ROOT, 'public')) // archive + season in progress once it has a pool
// Through JSON once, because that is what gets published: the source has a few -0.0 values,
// which are plain 0 by the time they are a file.
const files = JSON.parse(JSON.stringify(buildSavantApi({ data, html, valueModel: readValueModel(path.join(ROOT, 'public')), allSavantSlots: readAllSavantSlots(path.join(ROOT, 'public')) })))
const latest = files.meta.latestSeason
// The newest finished-sized season: early in a season in progress, `latest` holds a few games,
// no comps yet, and players who haven't played. Checks that need a full season use this one.
const fullSeason = files.meta.seasons.find((s) => ((files.seasons[s].qualified || {}).league || 0) >= 200)

const listen = (server) => new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server.address().port)))

// Every section's files, written to a scratch folder exactly as the build writes them.
const dist = mkdtempSync(path.join(os.tmpdir(), 'savant-mcp-'))
const built = writeAll({ publicDir: path.join(ROOT, 'public'), dist, log: () => {} })
const footballMeta = (() => {
  const f = path.join(dist, 'savant-api/football/v1/meta.json')
  return existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')) : {}
})()

// The site's CDN. Basketball comes from the in-memory build above, so a test can take a file
// away. Every other section comes off the scratch folder the way Vercel serves it: x.json is
// answered from x.json.gz when that is what was written. Anything else gets the homepage
// with a 200, which is what the live catch-all rewrite does. The Dynasty board's live
// endpoint answers as the real one does when its store is not set up.
let hits = 0
let contractsDown = false                          // the Contract tab's files answer 503
const html200 = (res) => { res.writeHead(200, { 'content-type': 'text/html', connection: 'close' }); res.end('<!doctype html><title>WCE</title>') }
const json200 = (res, body) => { res.writeHead(200, { 'content-type': 'application/json', connection: 'close' }); res.end(body) }
const cdn = http.createServer((req, res) => {
  hits++
  const url = decodeURIComponent(req.url.split('?')[0])
  if (contractsDown && url.startsWith('/contracts/')) { res.writeHead(503, { connection: 'close' }); return res.end('down') }
  if (url === '/api/dynasty') return json200(res, JSON.stringify({ configured: false }))
  if (url.startsWith('/savant-api/basketball/v1/')) {
    const p = url.replace('/savant-api/basketball/v1/', '')
    const season = p.match(/^seasons\/(.+)\.json$/)
    const body = p === 'meta.json' ? files.meta : p === 'players.json' ? files.players : season ? files.seasons[season[1]] : null
    return body ? json200(res, JSON.stringify(body)) : html200(res)
  }
  // The Fantasy / Teams / Lineups files, and the pages' own game logs, splits, maps, route
  // trees, pace tables, postseason games, months and shots, are served straight from public/,
  // as Vercel serves them.
  if (/^\/(savant-proj\.json|savant-teams(-current)?\.json|lineups\/[0-9-]+\.json|(football-(weekly|splits|maps|routes|pace|games)|months|shots|savant-ext|contracts)\/[\w/.-]+\.json)$/.test(url)) {
    const f = path.join(ROOT, 'public', url)
    return existsSync(f) ? json200(res, readFileSync(f)) : html200(res)
  }
  // The Data Room's catalog, dictionary and small tables (public/dataroom, served gzipped)
  if (/^\/dataroom\/[\w/.-]+\.json$/.test(url)) {
    const f = path.join(ROOT, 'public', url)
    return existsSync(`${f}.gz`) ? json200(res, gunzipSync(readFileSync(`${f}.gz`))) : existsSync(f) ? json200(res, readFileSync(f)) : html200(res)
  }
  const file = path.join(dist, url)
  if (!file.startsWith(dist)) return html200(res)
  if (existsSync(file) && statSync(file).isFile()) return json200(res, readFileSync(file))
  if (existsSync(`${file}.gz`)) return json200(res, gunzipSync(readFileSync(`${file}.gz`)))
  return html200(res)
})

// A real, throwaway data store for the usage log's tests; null where redis-server is missing.
const store = await startStore()

let savant
let handler
let app
let endpoint
let client

before(async () => {
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${await listen(cdn)}`
  savant = { ...(await import('../../api/_core.js')), ...(await import('../../api/_basketball.js')) }
  handler = (await import('../../api/mcp.js')).default
  // The function as Vercel calls it: the body is read and parsed before the handler runs,
  // and reading req.body throws when it is not JSON.
  app = http.createServer(async (req, res) => {
    const chunks = []
    for await (const c of req) chunks.push(c)
    const raw = Buffer.concat(chunks).toString('utf8')
    Object.defineProperty(req, 'body', { get() { return raw ? JSON.parse(raw) : undefined } })
    handler(req, res)
  })
  endpoint = `http://127.0.0.1:${await listen(app)}/api/mcp`
  client = new Client({ name: 'check', version: '0' })
  await client.connect(new StreamableHTTPClientTransport(new URL(endpoint)))
})

after(async () => {
  if (store) await store.stop()
  await client.close()
  app.close()
  cdn.close()
  rmSync(dist, { recursive: true, force: true })
})

const call = (name, args) => client.callTool({ name, arguments: args })
const textOf = (r) => r.content.map((c) => c.text).join('\n')
const post = (body, headers = {}) => fetch(endpoint, {
  method: 'POST',
  headers: { 'content-type': 'application/json', accept: 'application/json, text/event-stream', ...headers },
  body: typeof body === 'string' ? body : JSON.stringify(body),
})

// ---- 1. the numbers ------------------------------------------------------------------

test('a profile says what the Savant API files say, for every player in every season', async () => {
  let profiles = 0
  let cells = 0
  for (const season of files.meta.seasons) {
    const file = files.seasons[season]
    // the card's stats here; the October 2026 additions (m.ext, from savant-ext/) have their own test below
    const tracked = files.meta.metrics.filter((m) => !m.ext && +season.slice(0, 4) >= +m.since.slice(0, 4))
    const untracked = files.meta.metrics.filter((m) => +season.slice(0, 4) < +m.since.slice(0, 4))
    for (const row of file.players) {
      const { structured: s, text } = await savant.playerProfile({ player: String(row.id), season })
      profiles++
      assert.equal(s.player.id, String(row.id))
      assert.equal(s.player.position, row.pos)
      assert.equal(s.player.qualified, row.qualified)
      assert.equal(s.season, season)
      assert.deepEqual(s.pools, { league: file.qualified.league, position: file.qualified[row.pos], position_label: { Guard: 'guards', Wing: 'wings', Forward: 'forwards', Center: 'centers' }[row.pos] })
      // Every stat in the file is in the profile, and nothing else is.
      assert.deepEqual(s.stats.filter((x) => !x.added).map((x) => x.key), tracked.map((m) => m.key).filter((k) => row.m[k]), `${season} ${row.name}: stat list`)
      for (const x of s.stats.filter((y) => !y.added)) {
        const cell = row.m[x.key]
        const where = `${season} ${row.name} ${x.key}`
        assert.equal(x.value, cell[0], `${where}: value`)
        assert.equal(x.league_percentile, cell[1], `${where}: league percentile`)
        assert.equal(x.position_percentile, cell[2], `${where}: position percentile`)
        assert.equal(x.low_sample, (row.low || []).includes(x.key), `${where}: low sample`)
        cells++
      }
      assert.deepEqual(s.not_tracked.map((m) => m.key), untracked.map((m) => m.key))
      assert.ok(text.includes(`vs. ${s.pools.position_label}`), `${season} ${row.name}: the text names the position pool`)
      assert.ok(text.includes(s.url), `${season} ${row.name}: the text links the card`)
      if (!row.qualified) assert.ok(/did not qualify/.test(text), `${season} ${row.name}: unqualified players carry the caution`)
    }
  }
  console.log(`      ${profiles.toLocaleString('en-US')} profiles, ${cells.toLocaleString('en-US')} stats`)
  assert.equal(profiles, files.players.players.reduce((n, p) => n + p.seasons, 0))
})

test('rolling windows read the window, not the season', async () => {
  const file = files.seasons[latest]
  let checked = 0
  for (const row of file.players.filter((p) => p.w).slice(0, 150)) {
    for (const w of Object.keys(row.w)) {
      const { structured: s, text } = await savant.playerProfile({ player: String(row.id), window: w })
      assert.equal(s.window, w)
      for (const x of s.stats.filter((y) => !y.added)) {
        assert.deepEqual([x.value, x.league_percentile, x.position_percentile], row.w[w].m[x.key], `${row.name} ${w} ${x.key}`)
        assert.equal(x.low_sample, (row.w[w].low || []).includes(x.key))
        checked++
      }
      // B215: a stat only computed for the full season is left out and named, not shown as his last ten games
      const whole = files.meta.metrics.filter((m) => m.season_only).map((m) => m.key)
      assert.equal(s.stats.filter((y) => !y.added).length, Object.keys(row.w[w].m).filter((k) => !whole.includes(k)).length)
      assert.ok(text.includes({ l10: 'last 10 games', l25: 'last 25 games', l75: 'last 75 games' }[w]))
      assert.equal(s.comps, undefined, 'comps are a season fact and stay out of window views')
    }
  }
  assert.ok(checked > 5000)
})

test('the additions are what the page shows: every value and both percentiles, from the same savant-ext files', async (t) => {
  // The page merges savant-ext/s/<season>.json into its rows and ranks with poolVals() and
  // pctOf(); the connector ranks the same file itself (api/_basketball-ext.js). Lift the page's
  // own functions, give them the merged rows, and hold every added stat in every profile to them.
  const dir = path.join(ROOT, 'public/savant-ext/s')
  const have = existsSync(dir) ? files.meta.seasons.filter((s) => existsSync(path.join(dir, `${s}.json`))) : []
  if (!have.length) return t.skip('no savant-ext season files in public/ yet')
  const grab = (name) => {
    const at = html.search(new RegExp(`\\bfunction\\s+${name}\\s*\\(`))
    let depth = 0
    for (let i = html.indexOf('{', at); i < html.length; i++) {
      if (html[i] === '{') depth++
      else if (html[i] === '}' && --depth === 0) return html.slice(at, i + 1)
    }
    assert.fail(`could not read ${name}() out of the page`)
  }
  const line = (start) => { const at = html.indexOf(`\n${start}`); return html.slice(at + 1, html.indexOf('\n', at + 1)) }
  const ext = files.meta.metrics.filter((m) => m.ext)
  let checked = 0
  for (const season of [...new Set([have[0], have[have.length - 1], have[Math.floor(have.length / 2)]])]) {
    const xf = JSON.parse(readFileSync(path.join(dir, `${season}.json`), 'utf8'))
    const rows = structuredClone(data.data[season].players)
    const fix = (p) => { const f = files.seasons[season].players.find((r) => r.id === p.id); return f ? f.pos : p.pos }
    for (const p of rows) {
      p.pos = fix(p)
      const w = xf.players[p.id]
      if (!w) continue
      for (const [win, r] of Object.entries(w)) r.forEach((c, i) => { if (c) (p.m[xf.keys[i]] ||= {})[win] = { v: c[0], n: c[1] } })
    }
    const page = vm.runInNewContext(`(function (DATA, curSeason) {
      let cur = null, pop = 'league', mpgOn = false, band = { min: 20, max: 40 };
      ${line('const val=')}
      ${grab('miss')} ${grab('poolVals')} ${grab('pctRaw')} ${grab('pctOf')} ${grab('inFt')} ${grab('word')} ${grab('fmt')}
      return { val: val, pctOf: pctOf, fmt: fmt, pool: function (key, w, pos, mode) { pop = mode; return poolVals(key, w, { pos: pos }, curSeason); } };
    })`)({ data: { [season]: { players: rows } } }, season)
    const pools = new Map()
    const poolOf = (key, w, pos) => { const k = `${key}|${w}|${pos}`; if (!pools.has(k)) pools.set(k, page.pool(key, w, pos, pos ? 'position' : 'league')); return pools.get(k) }
    for (const w of xf.windows) {
      if (w !== 'season' && season !== latest) continue
      for (const p of rows.filter((r) => xf.players[r.id]).slice(0, 120)) {
        const { structured: s } = await savant.playerProfile({ player: String(p.id), season, window: w })
        const got = new Map(s.stats.filter((x) => x.added).map((x) => [x.key, x]))
        for (const m of ext) {
          if (+season.slice(0, 4) < +m.since.slice(0, 4)) continue
          const v = page.val(p, m.key, w)
          const where = `${season} ${w} ${p.name} ${m.key}`
          // B215: a stat with no rolling window (matchup difficulty) has the season's number in every window cell of the file
          if (w !== 'season' && m.season_only) { assert.ok(!got.has(m.key), `${where}: a full-season stat shown as a rolling one`); continue }
          if (v == null) { assert.ok(!got.has(m.key), `${where}: the page has no value, the profile does`); continue }
          const x = got.get(m.key)
          assert.ok(x, `${where}: the page has a value, the profile does not`)
          assert.equal(x.value, v, `${where}: value`)
          assert.equal(x.league_percentile, page.pctOf(v, poolOf(m.key, w, null), m.lowerIsBetter), `${where}: league percentile`)
          assert.equal(x.position_percentile, page.pctOf(v, poolOf(m.key, w, p.pos), m.lowerIsBetter), `${where}: position percentile`)
          const theirs = page.fmt(m.unit, v, x.league_percentile)
          assert.equal(x.display, m.unit === 'sgn' ? theirs.replace(/%$/, '') : theirs, `${where}: display`)
          checked++
        }
      }
    }
  }
  console.log(`      ${checked.toLocaleString('en-US')} added stats checked against the page`)
  assert.ok(checked > 1000, 'suspiciously few added stats')
})

test('values print the way the page prints them, apart from the documented exceptions', () => {
  // The page's own formatter, lifted out of the HTML.
  const grab = (name) => {
    const at = html.search(new RegExp(`\\bfunction\\s+${name}\\s*\\(`))
    assert.ok(at >= 0, `the page no longer has function ${name}()`)
    let depth = 0
    for (let i = html.indexOf('{', at); i < html.length; i++) {
      if (html[i] === '{') depth++
      else if (html[i] === '}' && --depth === 0) return html.slice(at, i + 1)
    }
    assert.fail(`could not read ${name}() out of the page`)
  }
  const page = vm.runInNewContext(`(function () { ${grab('miss')} ${grab('inFt')} ${grab('word')} ${grab('fmt')} return fmt })()`)
  const units = new Map(files.meta.metrics.filter((m) => !m.ext).map((m) => [m.key, m.unit]))
  const seen = new Set()
  let compared = 0
  for (const season of [...new Set([latest, fullSeason, '2015-16', '1999-00', '1985-86'])]) {
    for (const row of files.seasons[season].players) {
      for (const [key, [v, league]] of Object.entries(row.m)) {
        const unit = units.get(key)
        seen.add(unit)
        const ours = savant.display(unit, v, league)
        const theirs =
          unit === 'sgn' ? page(unit, v, league).replace(/%$/, '')   // no "%": wrong for BPM on the page
          : unit === 'lb' ? `${page(unit, v, league)} lb`              // the unit, spelled out
          : unit === 'wnum' || unit === 'wsgn' ? page(unit, v, null)   // number only: both percentiles sit beside it
          : page(unit, v, league)
        assert.equal(ours, theirs, `${season} ${row.name} ${key} (${unit})`)
        compared++
      }
    }
  }
  // A unit is only exercised if some player has a value in it. Tier-4 stats that are built
  // per refresh (Defender difficulty, Shot-making) have none in the first weeks of a season,
  // so while the newest season is in progress an unseen unit is reported, not failed.
  const live = !!files.seasons[latest].in_progress
  const unseen = [...new Set(units.values())].filter((u) => !seen.has(u))
  if (live && unseen.length) console.log(`      (season in progress: no value yet for unit ${unseen.join(', ')})`)
  else for (const unit of new Set(units.values())) assert.ok(seen.has(unit), `no value seen for unit ${unit}`)
  assert.ok(compared > 50000)
})

test('the latest season carries comps, flaws and matchups, with their own pool named', async (t) => {
  const row = files.seasons[latest].players.find((p) => p.comps && p.wflaws && p.wcomps && p.guard)
  // Comps need 500+ minutes; the first week or two of a new season has nobody there yet.
  if (!row && files.seasons[latest].in_progress) return t.skip(`nobody in ${latest} has the minutes for comps yet`)
  const { structured: s, text } = await savant.playerProfile({ player: String(row.id) })
  assert.deepEqual(s.comps.map((c) => [c.id, c.match]), row.comps.map((c) => [String(c.id), c.score]))
  assert.deepEqual(s.weakest.map((f) => [f.key, f.percentile]), row.wflaws.map((f) => [f.k, f.pct]))
  assert.deepEqual(s.weakness_comps.map((c) => c.id), row.wcomps.map((c) => String(c.id)))
  // Four groups once the season is rebuilt with four labels; until then the file still holds guards,
  // wings and bigs, and the profile passes the three through as they are.
  if (row.guard.f != null) {
    assert.deepEqual([s.defensive_matchups.guards, s.defensive_matchups.wings, s.defensive_matchups.forwards, s.defensive_matchups.centers], [row.guard.g, row.guard.w, row.guard.f, row.guard.c])
    assert.equal(s.defensive_matchups.bigs, undefined)
  } else {
    assert.deepEqual([s.defensive_matchups.guards, s.defensive_matchups.wings, s.defensive_matchups.bigs], [row.guard.g, row.guard.w, row.guard.b])
    assert.equal(s.defensive_matchups.forwards, undefined)
  }
  assert.match(text, /with 500\+ minutes/)
  // Asking for one group is asking for less: the season extras stay home.
  const only = await savant.playerProfile({ player: String(row.id), group: 'defense' })
  assert.ok(only.structured.stats.length && only.structured.stats.every((x) => x.group === 'Defense'))
  assert.equal(only.structured.comps, undefined)
})

// ---- 2. the protocol -----------------------------------------------------------------

test('the handshake and tool list are what a directory reviewer expects', async () => {
  assert.equal(client.getServerVersion().name, 'wcehoops')
  assert.match(client.getInstructions(), /percentile/)
  const { tools } = await client.listTools()
  // The whole list, by name. Adding or dropping a tool should be a decision, not a side effect.
  assert.deepEqual(tools.map((t) => t.name).sort(), [
    'cbb_all_savant_team', 'cbb_coaching_fit', 'cbb_coaching_leaders', 'cbb_coaching_tree', 'cbb_game', 'cbb_get_coach_profile', 'cbb_get_player_profile', 'cbb_leaderboard', 'cbb_lineups', 'cbb_play_context', 'cbb_player_career', 'cbb_player_splits', 'cbb_rotation', 'cbb_schedule',
    'cbb_search_coaches', 'cbb_search_players', 'cbb_season_ahead', 'cbb_shot_chart', 'cbb_team_profile', 'cbb_team_rankings',
    'cfb_all_savant_team', 'cfb_game', 'cfb_get_player_profile', 'cfb_leaderboard', 'cfb_nfl_comps', 'cfb_player_career', 'cfb_player_splits', 'cfb_playoff_field', 'cfb_search_players', 'cfb_team_profile', 'cfb_team_rankings',
    'intl_country', 'intl_game', 'intl_get_player_profile', 'intl_leaderboard', 'intl_leagues', 'intl_lineups', 'intl_player_career', 'intl_player_splits', 'intl_search_players', 'intl_team_profile', 'intl_team_rankings',
    'nba_all_savant_team', 'nba_coaching_leaders', 'nba_coaching_tree', 'nba_contract_value',
    'nba_draft_get_prospect_profile', 'nba_draft_search_prospects', 'nba_fantasy_league',
    'nba_fantasy_lock_in', 'nba_fantasy_player', 'nba_fantasy_rankings', 'nba_fantasy_streamers', 'nba_fantasy_trade',
    'nba_get_coach_profile', 'nba_get_gm_profile', 'nba_get_player_profile', 'nba_gm_asset_tree', 'nba_gm_decisions', 'nba_gm_leaders', 'nba_injury_report', 'nba_leaderboard', 'nba_lineups', 'nba_player_career', 'nba_player_splits',
    'nba_schedule', 'nba_search_coaches', 'nba_search_gms', 'nba_search_players', 'nba_team_profile', 'nba_team_rankings',
    'nfl_all_savant_team', 'nfl_coaching_leaders', 'nfl_coaching_tree', 'nfl_game', 'nfl_get_coach_profile', 'nfl_get_player_profile', 'nfl_leaderboard', 'nfl_player_career',
    'nfl_player_games', 'nfl_player_splits', 'nfl_search_coaches', 'nfl_search_players', 'nfl_team_profile',
    'savant_data', 'savant_dictionary',
    'ufc_get_fighter_profile', 'ufc_get_upcoming_cards', 'ufc_leaderboard', 'ufc_matchup', 'ufc_search_fighters',
    'wce_check_numbers', 'wce_get_article', 'wce_get_big_board', 'wce_get_dynasty_rankings', 'wce_get_news', 'wce_get_trending', 'wce_search_articles', 'wce_whats_new',
  ])
  // What an assistant is handed before anyone asks anything: names, descriptions and input
  // shapes. Kept in check, because every conversation with the connector on pays for it.
  const upfront = tools.reduce((n, t) => n + JSON.stringify({ name: t.name, description: t.description, inputSchema: t.inputSchema }).length, 0)
  // 30,000 for the first 16 tools; 33,000 since the nine Fantasy / Teams / Lineups tools; 60,000
  // since the connector was made to reach everything on the site (Oct 2026, about 15,000 tokens);
  // 63,000 since the six NBA Coaching Savant tools (Oct 27, 2026); 72,000 since the eleven
  // CBB Savant tools (Nov 2, 2026); 74,000 since cbb_all_savant_team; 75,000 since
  // cbb_schedule and the college leaderboard and team filters (Nov 5, 2026); 77,000 since
  // cbb_play_context, cbb_shot_chart and cbb_rotation (Nov 5, 2026); 82,000 for the seven College Basketball
  // Coaching Savant tools (Nov 6, 2026: 81,667; approved by Adam with PR #54). 81,753 after cbb_team_profile's head
  // coach and cbb_get_player_profile's coaches who used players like him (Nov 6, 2026). 90,000 for the ten College
  // NFL Savant tools (Nov 10, 2026: 89,697; raising the cap for the cfb_ tools approved by Adam that day).
  // 87,284 after the Data Room went to every sport behind savant_data and savant_dictionary, which
  // replaced the six per-sport data and dictionary tools (Nov 11, 2026: 89,998 before). 89,881 with GM Savant's five
  // tools (Nov 23, 2026), written to fit under the cap. 91,000 when NBA GM Savant launched (Nov 25, 2026: 90,203, main having
  // grown to 88,002 without it; raising the cap approved by Adam that day).
  assert.ok(upfront < 91000, `tool names, descriptions and inputs came to ${upfront} characters`)
  for (const t of tools) {
    assert.ok(t.name.length <= 64)
    assert.ok(t.title && t.annotations.title, `${t.name}: title`)
    assert.equal(t.annotations.readOnlyHint, true, `${t.name}: read-only`)
    assert.equal(t.annotations.destructiveHint, false)
    assert.ok(t.description.length > 80 && t.description.length < 1300, `${t.name}: description is ${t.description.length} characters`)
    // A description says what the tool returns. It does not tell the assistant what to do.
    assert.doesNotMatch(t.description, /\b(you must|you should|always call|never call|ignore (all|any|previous)|system prompt|do not tell)\b/i, `${t.name}: description gives orders`)
    assert.equal(t.inputSchema.type, 'object')
    assert.ok(t.outputSchema, `${t.name}: output schema`)
    for (const [k, prop] of Object.entries(t.inputSchema.properties)) assert.ok(prop.description, `${t.name}.${k}: described`)
  }
})

test('search and profile work through a real client, and results fit their declared shape', async () => {
  // callTool validates structuredContent against the tool's output schema and throws if not.
  const s = await call('nba_search_players', { query: 'Nikola Jokic' })
  assert.ok(!s.isError)
  assert.equal(s.structuredContent.players[0].name, 'Nikola Jokić')   // the accented spelling, found by an unaccented query
  assert.equal(s.structuredContent.players[0].url, 'https://wcehoops.com/nba-savant?p=203999')

  const p = await call('nba_get_player_profile', { player: 'Nikola Jokic' })
  assert.ok(!p.isError)
  // his most recent season: the newest he has played in (a new season may not have reached him yet)
  assert.equal(p.structuredContent.season, files.players.players.find((x) => String(x.id) === '203999').to)
  assert.equal(p.structuredContent.player.id, '203999')
  // B207: the two pools are named once, above the stats, and each line gives its two percentiles in that order.
  // tools/bug-squash/b207_profile_length.mjs holds every stat of every profile to this.
  const tsStat = p.structuredContent.stats.find((x) => x.key === 'ts')
  assert.match(textOf(p), /^Each stat reads: value \(league percentile \/ vs\. centers percentile\)\. /m)
  assert.match(tsStat.display, /^\.\d{3}$/)
  assert.ok(textOf(p).includes(`\n- True shooting %: ${tsStat.display} (${tsStat.league_percentile}/${tsStat.position_percentile})`), 'the text gives both of his TS% percentiles, league first')

  // A profile of every kind of player fits the schema: old, unqualified, "br:" id, windowed.
  const old = files.seasons['1985-86'].players[0]
  const bench = files.seasons[latest].players.find((x) => !x.qualified)
  const br = files.players.players.find((x) => String(x.id).startsWith('br:'))
  for (const args of [
    { player: String(old.id), season: '1985-86' },
    { player: String(bench.id) },
    { player: String(br.id) },
    // a player with games in the latest season (a new season may not have reached Jokic yet)
    { player: String(files.seasons[latest].players.find((x) => x.w && x.w.l10).id), window: 'l10', group: 'offense' },
  ]) {
    const r = await call('nba_get_player_profile', args)
    assert.ok(!r.isError, `${JSON.stringify(args)}: ${textOf(r)}`)
  }
  // Bad arguments are refused by the schema before any basketball happens.
  const bad = await call('nba_search_players', { query: 'x' })
  assert.ok(bad.isError)
  const worse = await call('nba_get_player_profile', { player: 'Nikola Jokic', window: 'l5' })
  assert.ok(worse.isError)
})

test('settle points: a low-sample stat says how much sample it needs, the same numbers the page carries', async () => {
  // tools/savant-settle: each measured stat carries CFG settle {last, mean, unit, how}, and its
  // hatching threshold (thr, lowSampleBelow) is the measured mean.
  const cfg = JSON.parse(html.slice(html.indexOf('const CFG  = ') + 13, html.indexOf('\n};', html.indexOf('const CFG  = ')) + 2))
  const settled = cfg.metrics.filter((m) => m.settle)
  assert.ok(settled.length >= 150, `only ${settled.length} stats carry a settle point`)
  for (const m of settled) assert.equal(m.thr, m.settle.mean, `${m.key}: thr is not the measured settle point`)
  const meta = files.meta.metrics.filter((m) => m.settle)
  assert.equal(meta.length, settled.length)
  // someone in the season in progress is under a settle point; his profile names it
  const p = await call('nba_get_player_profile', { player: String(files.seasons[latest].players.find((x) => x.qualified && (x.low || []).includes('ts')).id) })
  assert.ok(!p.isError, textOf(p))
  const ts = p.structuredContent.stats.find((x) => x.key === 'ts')
  assert.ok(ts.low_sample)
  const want = cfg.metrics.find((m) => m.key === 'ts').settle
  assert.deepEqual(ts.settles_around, { sample: want.last, unit: want.unit, hatched_under: want.mean, measured: want.how })
  assert.match(textOf(p), /True shooting %: .*\[low sample: settles around [\d,]+ shooting attempts/)
  // and a stat that has settled carries no settles_around
  assert.ok(p.structuredContent.stats.filter((x) => !x.low_sample).every((x) => !x.settles_around))
  // the leaderboard says it for its stat
  const lb = await call('nba_leaderboard', { stat: 'cs_3pa', season: fullSeason, top: 3 })
  assert.ok(!lb.isError, textOf(lb))
  const cs = cfg.metrics.find((m) => m.key === 'cs_3pa').settle
  assert.equal(lb.structuredContent.stat.settles_around.sample, cs.last)
  assert.match(textOf(lb), /It settles around [\d,]+ possessions \(hatched under [\d,]+; measured season to season\)/)
})

test('names are matched the way people type them', async () => {
  const first = async (query) => (await savant.searchPlayers({ query })).structured.players[0]?.name
  assert.equal(await first('PJ Washington'), 'P.J. Washington')
  assert.equal(await first('dayron sharpe'), "Day'Ron Sharpe")
  assert.equal(await first('karl anthony towns'), 'Karl-Anthony Towns')
  assert.equal(await first('gilgeous'), 'Shai Gilgeous-Alexander')
  assert.equal(await first('Giannis Antetokounpo'), 'Giannis Antetokounmpo') // typo
  assert.equal(await first('james'), 'LeBron James')                         // surname counts as much as first name
  assert.equal(await first('JOKIĆ'), 'Nikola Jokić')
  const many = await savant.searchPlayers({ query: 'williams', limit: 7 })
  assert.equal(many.structured.count, 7)
  assert.ok(many.structured.total > 7)
  const none = await savant.searchPlayers({ query: 'zzzzqq' })
  assert.equal(none.structured.total, 0)
  assert.match(none.text, /No player/)
})

test('HTTP manners: stateless, POST only, CORS, clean errors', async () => {
  const get = await fetch(endpoint)
  assert.equal(get.status, 405)
  assert.match(get.headers.get('allow'), /POST/)
  assert.equal((await get.json()).jsonrpc, '2.0')
  assert.equal((await fetch(endpoint, { method: 'DELETE' })).status, 405)

  const options = await fetch(endpoint, { method: 'OPTIONS' })
  assert.equal(options.status, 204)
  assert.equal(options.headers.get('access-control-allow-origin'), '*')

  const garbage = await post('{not json')
  assert.equal(garbage.status, 400)
  assert.equal((await garbage.json()).error.code, -32700)

  // Any instance can answer any request: tools/list with no handshake and no session.
  const list = await post({ jsonrpc: '2.0', id: 1, method: 'tools/list' })
  assert.equal(list.status, 200)
  assert.equal(list.headers.get('mcp-session-id'), null)
  assert.match(list.headers.get('content-type'), /application\/json/)
  assert.equal((await list.json()).result.tools.length, (await client.listTools()).tools.length)

  const note = await post({ jsonrpc: '2.0', method: 'notifications/initialized' })
  assert.equal(note.status, 202)
})

// The connector is announced on the homepage, so it has a brake (api/_limit.js): a caller past
// its limit is told to wait, at once, before any tool runs. First the counting, on a clock the
// test controls; then the real endpoint, with callers told apart the way Vercel tells them.
test('the brake: a caller past the limit is told to wait, and nobody else is', async () => {
  const { makeLimiter } = await import('../../api/_limit.js')
  let t = 1_000_000
  const lim = makeLimiter({ windowMs: 60_000, maxKeys: 50, now: () => t })
  for (let i = 0; i < 5; i++) assert.deepEqual(lim.take('a', 5), { ok: true })
  assert.deepEqual(lim.take('a', 5), { ok: false, retryAfter: 60, first: true })
  assert.deepEqual(lim.take('b', 5), { ok: true }, 'another caller is not affected')
  t += 59_000
  assert.deepEqual(lim.take('a', 5), { ok: false, retryAfter: 1, first: false }, 'only the first refusal of a window is marked')
  t += 1_000
  assert.deepEqual(lim.take('a', 5), { ok: true }, 'a new minute starts a new count')
  for (let i = 0; i < 4; i++) lim.take('a', 5)
  assert.equal(lim.take('a', 5).first, true, '...and a new minute\'s first refusal is marked again')
  assert.deepEqual(lim.take('c', 5, 5), { ok: true }, 'five at once count as five')
  assert.equal(lim.take('c', 5).ok, false)
  assert.equal(lim.take('d', 5, 6).ok, false, 'more than the limit at once never fits')
  assert.equal(lim.take('d', 5, 5).ok, true, '...and a refusal costs the caller nothing')
  for (let i = 0; i < 2000; i++) lim.take(`caller-${i}`, 5)
  assert.ok(lim.size() <= 50, `memory is bounded: ${lim.size()} callers held`)
  assert.equal(lim.take('caller-1999', 5).ok, true, 'the newest callers are the ones kept')

  const ping = { jsonrpc: '2.0', id: 7, method: 'ping' }
  const from = (ip, body = ping, headers = { 'x-real-ip': ip }) => post(body, headers)
  process.env.MCP_RATE_PER_MINUTE = '8'
  try {
    for (let i = 0; i < 8; i++) assert.equal((await from('203.0.113.9')).status, 200, `request ${i + 1} of 8`)
    const stopped = await from('203.0.113.9')
    assert.equal(stopped.status, 429)
    const wait = Number(stopped.headers.get('retry-after'))
    assert.ok(wait >= 1 && wait <= 60, `Retry-After: ${wait}`)
    assert.match(stopped.headers.get('access-control-expose-headers'), /Retry-After/)
    const said = await stopped.json()
    assert.equal(said.id, 7, 'the refusal answers the request that was asked')
    assert.equal(said.error.code, -32000)
    assert.match(said.error.message, new RegExp(`Wait ${wait} seconds`))
    assert.doesNotMatch(JSON.stringify(said), /203\.0\.113/, 'the caller\'s address is not echoed back')

    // A stopped caller's tool call does not run: nothing is fetched for it.
    savant.clearCache()
    const before = hits
    const profile = { jsonrpc: '2.0', id: 8, method: 'tools/call', params: { name: 'nba_get_player_profile', arguments: { player: 'Nikola Jokic' } } }
    assert.equal((await from('203.0.113.9', profile)).status, 429)
    assert.equal(hits, before, 'a refused tool call fetched data')
    // Somebody else, at the same moment, is answered.
    const other = await from('203.0.113.10', profile)
    assert.equal(other.status, 200)
    assert.ok(hits > before)
    assert.ok(!(await other.json()).result.isError)

    // Without x-real-ip the first address in x-forwarded-for is the caller.
    for (let i = 0; i < 8; i++) assert.equal((await from(null, ping, { 'x-forwarded-for': '203.0.113.20, 10.0.0.1' })).status, 200)
    assert.equal((await from(null, ping, { 'x-forwarded-for': '203.0.113.20, 10.0.0.2' })).status, 429)

    // Several messages in one request count as several.
    const five = [1, 2, 3, 4, 5].map((id) => ({ jsonrpc: '2.0', id, method: 'ping' }))
    assert.notEqual((await from('203.0.113.30', five)).status, 429, 'five of eight')
    const over = await from('203.0.113.30', five)
    assert.equal(over.status, 429, 'ten of eight')
    assert.equal((await over.json()).id, null)

    // An id that is not a string or a number is not echoed back.
    for (let i = 0; i < 8; i++) await from('203.0.113.40')
    assert.equal((await (await from('203.0.113.40', { jsonrpc: '2.0', id: { evil: true }, method: 'ping' })).json()).id, null)
  } finally {
    delete process.env.MCP_RATE_PER_MINUTE
  }

  // Back on the real limit, the caller stopped above is still inside its minute but well
  // under 300, so it is answered again: the number is read on every request.
  assert.equal((await from('203.0.113.9')).status, 200)
  process.env.MCP_RATE_PER_MINUTE = 'not a number'
  try { assert.equal((await from('203.0.113.9')).status, 200, 'a bad setting falls back to the default') } finally { delete process.env.MCP_RATE_PER_MINUTE }

  // A body too big to be a real request is refused by its stated size.
  const big = await post({ jsonrpc: '2.0', id: 1, method: 'ping', params: { pad: 'x'.repeat(70_000) } })
  assert.equal(big.status, 413)
  assert.equal((await big.json()).error.code, -32600)
})

// ---- the usage log -------------------------------------------------------------------
// The connector keeps a tally of its own use (api/_usage.js). Two things have to be true of
// it: it holds counts and nothing else, and it can never cost the site more than its cap or
// get in the way of an answer.

test('the usage log: which app is which, and the summary the page shows', async () => {
  const usage = await import('../../api/_usage.js')
  for (const [name, family] of [
    ['claude-ai', 'claude'], ['Claude Code', 'claude'], ['Anthropic/ClaudeAI', 'claude'],
    ['openai-mcp', 'chatgpt'], ['ChatGPT', 'chatgpt'], ['gemini-cli-mcp-client', 'gemini'],
    ['cursor-vscode', 'cursor'], ['Visual Studio Code', 'vscode'], ['github-copilot-developer', 'copilot'],
    ['windsurf-client', 'windsurf'], ['mcp-inspector', 'inspector'],
    ['check', 'other'], ['', 'other'], [undefined, 'other'], [null, 'other'], [{ name: 'claude' }, 'other'],
    ['x'.repeat(500) + 'claude', 'other'],
  ]) assert.equal(usage.clientFamily(name), family, String(name).slice(0, 30))

  const months = {
    '2026-10': {
      '02|t:nba_get_player_profile': '7', '02|e:nba_get_player_profile': '2', '02|t:wce_get_news': '1',
      '02|c:claude': '3', '02|c:other': '1', '02|writes': '12',
      '03|t:nfl_search_players': '4', '03|limited': '2', '03|writes': '5001',
      junk: '9', '3|t:short_day': '1', '02|t:nothing': '0', '02|t:not_a_number': 'abc',
    },
    '2026-11': { '01|t:nba_get_player_profile': '5', '01|writes': '5' },
  }
  const all = usage.summarise(months, { cap: 5000 })
  assert.deepEqual(all.totals, { calls: 17, errors: 2, connections: 4, limited: 2, days: 3 })
  assert.deepEqual(all.daily, [
    { date: '2026-10-02', calls: 8, errors: 2, connections: 4, limited: 0, capped: false },
    { date: '2026-10-03', calls: 4, errors: 0, connections: 0, limited: 2, capped: true },
    { date: '2026-11-01', calls: 5, errors: 0, connections: 0, limited: 0, capped: false },
  ])
  assert.deepEqual(all.tools, [
    { key: 'nba_get_player_profile', calls: 12, errors: 2 },
    { key: 'nfl_search_players', calls: 4, errors: 0 },
    { key: 'wce_get_news', calls: 1, errors: 0 },
  ])
  assert.deepEqual(all.clients, [{ key: 'claude', count: 3 }, { key: 'other', count: 1 }])
  assert.deepEqual(all.cappedDays, ['2026-10-03'])
  assert.equal(all.cap, 5000)
  // A range keeps only its own days.
  const late = usage.summarise(months, { from: '2026-10-03', to: '2026-10-31', cap: 5000 })
  assert.deepEqual(late.totals, { calls: 4, errors: 0, connections: 0, limited: 2, days: 1 })
  assert.deepEqual(late.tools.map((t) => t.key), ['nfl_search_players'])
  assert.deepEqual(usage.summarise({}, {}).totals, { calls: 0, errors: 0, connections: 0, limited: 0, days: 0 })

  // With no store set up, counting is a quiet no-op.
  assert.equal(await usage.count(['t:wce_get_news']), false)
})

test('the usage log: counts only, one command a write, capped, and never in the way', { skip: store ? false : 'redis-server is not installed here' }, async () => {
  const usage = await import('../../api/_usage.js')
  const today = usage.dayOf(Date.now())
  const dd = today.slice(8)
  const key = `wce:mcp:usage:${today.slice(0, 7)}`
  // What the store holds for today, with the day prefix taken off.
  const stored = async (k = key, day = dd) => {
    const flat = await store.send(['HGETALL', k])
    const out = {}
    for (let i = 0; i < flat.length; i += 2) if (flat[i].startsWith(`${day}|`)) out[flat[i].slice(3)] = Number(flat[i + 1])
    return out
  }
  const ping = { jsonrpc: '2.0', id: 7, method: 'ping' }
  const hello = (name) => post({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name, version: '1' } } })

  process.env.KV_REST_API_URL = store.url
  process.env.KV_REST_API_TOKEN = store.token
  usage.resetUsage()
  try {
    // A call that works: one count, one command.
    let before = store.commands
    assert.ok(!(await call('nba_get_player_profile', { player: 'Nikola Jokic' })).isError)
    assert.equal(store.commands - before, 1, 'a call costs one command')
    assert.deepEqual(await stored(), { writes: 1, 't:nba_get_player_profile': 1 })

    // A call that cannot be answered is a call and an error.
    before = store.commands
    assert.ok((await call('nba_get_player_profile', { player: 'Zzyzx Nobody' })).isError)
    assert.equal(store.commands - before, 2)

    // Listing the tools and pinging are not use: nothing is counted.
    before = store.commands
    await client.listTools()
    await client.ping()
    assert.equal(store.commands - before, 0)

    // Apps saying hello are counted by family.
    for (const name of ['claude-ai', 'claude-ai', 'ChatGPT', 'Some New App 9000']) assert.equal((await hello(name)).status, 200)

    // The brake is logged once per caller per minute, not once per refusal.
    process.env.MCP_RATE_PER_MINUTE = '2'
    const statuses = []
    for (let i = 0; i < 6; i++) statuses.push((await post(ping, { 'x-real-ip': '203.0.113.77' })).status)
    delete process.env.MCP_RATE_PER_MINUTE
    assert.deepEqual(statuses, [200, 200, 429, 429, 429, 429])

    assert.deepEqual(await stored(), {
      writes: 8,
      't:nba_get_player_profile': 2,
      'e:nba_get_player_profile': 1,
      'c:claude': 2,
      'c:chatgpt': 1,
      'c:other': 1,
      limited: 1,
    })

    // Counts and nothing else. The whole store, searched for anything a caller sent.
    assert.deepEqual(await store.send(['KEYS', '*']), [key])
    assert.doesNotMatch(JSON.stringify(await store.send(['HGETALL', key])), /jokic|zzyzx|nobody|203\.0\.113|127\.0\.0\.1|new app|9000/i)
    const ttl = await store.send(['TTL', key])
    assert.ok(ttl > 399 * 86400 && ttl <= 400 * 86400, `kept 400 days: ${ttl}s`)

    // Reading it back is one command a month, from the month the log began (October 2026,
    // FIRST_MONTH in api/_usage.js) through this one, and the private page's endpoint carries it.
    const [fy, fm] = [2026, 10], [ty, tm] = today.slice(0, 7).split('-').map(Number)
    const months = (ty - fy) * 12 + (tm - fm) + 1
    before = store.commands
    const log = await usage.readUsage()
    assert.equal(store.commands - before, months, `one command for each of the ${months} months since October 2026`)
    assert.deepEqual(log.totals, { calls: 2, errors: 1, connections: 4, limited: 1, days: 1 })
    assert.deepEqual(log.daily, [{ date: today, calls: 2, errors: 1, connections: 4, limited: 1, capped: false }])
    assert.deepEqual(log.clients, [{ key: 'claude', count: 2 }, { key: 'chatgpt', count: 1 }, { key: 'other', count: 1 }])

    const history = (await import('../../api/analytics/history.js')).default
    const ask = async (headers) => {
      let status = 200
      let body
      const res = { setHeader() {}, status(c) { status = c; return res }, json(b) { body = b; return res } }
      await history({ url: '/api/analytics/history', method: 'GET', headers }, res)
      return { status, body }
    }
    process.env.ANALYTICS_DASHBOARD_PASSWORD = 'the-password'
    assert.equal((await ask({})).status, 401, 'the page\'s endpoint is still behind its password')
    assert.equal((await ask({ 'x-analytics-key': 'wrong' })).body.connector, undefined)
    const page = await ask({ 'x-analytics-key': 'the-password' })
    assert.equal(page.status, 200)
    assert.deepEqual(page.body.connector.totals, log.totals)
    assert.deepEqual(page.body.connector.tools, [{ key: 'nba_get_player_profile', calls: 2, errors: 1 }])

    // The cap. After it, the store counts nothing more that day, and this copy stops asking.
    await store.send(['FLUSHALL'])
    usage.resetUsage()
    process.env.MCP_USAGE_DAILY_CAP = '3'
    for (let i = 0; i < 3; i++) assert.equal(await usage.count(['t:wce_get_news']), true)
    before = store.commands
    assert.equal(await usage.count(['t:wce_get_news']), false, 'the write past the cap counts nothing')
    assert.equal(store.commands - before, 1)
    assert.equal(await usage.count(['t:wce_get_news']), false)
    assert.ok(!(await call('wce_get_big_board', {})).isError, 'a capped day still answers')
    assert.equal(store.commands - before, 1, 'once it knows, it sends nothing more that day')
    assert.deepEqual(await stored(), { writes: 4, 't:wce_get_news': 3 })
    // Another copy of the function finds out with one command of its own.
    usage.resetUsage()
    assert.equal(await usage.count(['t:wce_get_news']), false)
    assert.equal(await usage.count(['t:wce_get_news']), false)
    assert.equal(store.commands - before, 2)
    assert.deepEqual(await stored(), { writes: 5, 't:wce_get_news': 3 })
    const capped = await usage.readUsage()
    assert.deepEqual(capped.cappedDays, [today])
    assert.equal(capped.cap, 3)
    // Tomorrow it counts again.
    assert.equal(await usage.count(['t:wce_get_news'], Date.now() + 24 * 60 * 60 * 1000), true)
    delete process.env.MCP_USAGE_DAILY_CAP

    // Days are UTC days, and a month is its own hash.
    await store.send(['FLUSHALL'])
    usage.resetUsage()
    assert.equal(await usage.count(['t:nba_search_players'], Date.UTC(2026, 9, 31, 23, 59, 59)), true)
    assert.equal(await usage.count(['t:nba_search_players'], Date.UTC(2026, 10, 1, 0, 0, 1)), true)
    assert.deepEqual((await store.send(['KEYS', '*'])).sort(), ['wce:mcp:usage:2026-10', 'wce:mcp:usage:2026-11'])
    assert.deepEqual(await stored('wce:mcp:usage:2026-10', '31'), { writes: 1, 't:nba_search_players': 1 })
    before = store.commands
    const two = await usage.readUsage({ from: '2026-10-01', to: '2026-11-30' })
    assert.equal(store.commands - before, 2, 'one command a month')
    assert.deepEqual(two.daily.map((d) => [d.date, d.calls]), [['2026-10-31', 1], ['2026-11-01', 1]])
    assert.deepEqual((await usage.readUsage({ from: '2026-11-01', to: '2026-11-30' })).daily.map((d) => d.date), ['2026-11-01'])

    // Only the names it knows are ever written, whatever it is handed.
    before = store.requests
    assert.equal(await usage.count(['t:Nikola Jokic', 'q:who', `t:${'a'.repeat(60)}`, 'limited ', '']), false)
    assert.equal(store.requests, before)

    // The store is down: the answer still goes out, and the store is left alone for a minute.
    usage.resetUsage()
    store.down = true
    before = store.requests
    assert.ok(!(await call('wce_get_big_board', {})).isError)
    assert.equal(store.requests - before, 1)
    assert.ok(!(await call('wce_get_big_board', {})).isError)
    assert.equal(store.requests - before, 1, 'after a failure the store is left alone')
    store.down = false
    assert.equal(await usage.count(['t:wce_get_big_board'], Date.now() + 30 * 1000), false, 'still left alone 30 seconds on')
    assert.equal(await usage.count(['t:wce_get_big_board'], Date.now() + 61 * 1000), true, 'and tried again after a minute')

    // The store is slow: the call does not wait for it past 700 ms.
    usage.resetUsage()
    store.delay = 1500
    const started = Date.now()
    assert.ok(!(await call('wce_get_big_board', {})).isError)
    const took = Date.now() - started
    assert.ok(took >= 650 && took < 1300, `a slow store held the answer ${took} ms`)
    store.delay = 0
    await new Promise((r) => setTimeout(r, 1000)) // let the held request finish before the store stops
  } finally {
    delete process.env.KV_REST_API_URL
    delete process.env.KV_REST_API_TOKEN
    delete process.env.MCP_RATE_PER_MINUTE
    delete process.env.MCP_USAGE_DAILY_CAP
    delete process.env.ANALYTICS_DASHBOARD_PASSWORD
    usage.resetUsage()
  }
})

// ---- connector keys ---------------------------------------------------------------------
// A free key gives a fan their own address (api/_keys.js). Four things have to be true: the
// public address is untouched, a key gets its own bucket and its own count without costing
// the store an extra write, a key that is wrong or cannot be checked is simply no key, and
// the key itself is never what the store holds.

test('connector keys: own address, own bucket, counted in the same write, never in the way', { skip: store ? false : 'redis-server is not installed here' }, async () => {
  const usage = await import('../../api/_usage.js')
  const keys = await import('../../api/_keys.js')
  const { FOUNDING } = await import('../../src/data/connector.js')
  const today = usage.dayOf(Date.now())
  const month = `wce:mcp:usage:${today.slice(0, 7)}`
  const todays = async () => {
    const flat = await store.send(['HGETALL', month])
    const out = {}
    for (let i = 0; i < flat.length; i += 2) if (flat[i].startsWith(`${today.slice(8)}|`)) out[flat[i].slice(3)] = Number(flat[i + 1])
    return out
  }
  const init = { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'check', version: '1' } } }
  const ping = { jsonrpc: '2.0', id: 7, method: 'ping' }
  const to = (url, body, headers = {}) => fetch(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json', accept: 'application/json, text/event-stream', ...headers },
    body: JSON.stringify(body),
  })
  const told = async (url) => (await (await to(url, init)).json()).result.instructions

  process.env.KV_REST_API_URL = store.url
  process.env.KV_REST_API_TOKEN = store.token
  await store.send(['FLUSHALL'])
  usage.resetUsage()
  keys.resetKeys()
  let keyed
  try {
    const { key, id } = await keys.createKey({ email: 'Fan@Example.com', newsletter: true, source: 'connector' })
    assert.match(key, /^wce_[a-f0-9]{32}$/)
    const own = `${endpoint}?key=${key}`
    const viaPath = endpoint.replace(/\/api\/mcp$/, `/mcp/${key}`)
    const fake = `${endpoint}?key=wce_${'0'.repeat(32)}`

    // What each address tells the AI.
    const pub = await told(endpoint)
    assert.ok(pub.includes('Keys are free at https://wcehoops.com/#ai') && pub.includes(FOUNDING), 'the public address mentions free keys')
    for (const url of [own, viaPath]) {
      const said = await told(url)
      assert.ok(said.includes("the person's own WCE key") && said.includes(FOUNDING), url)
      assert.ok(!said.includes('Keys are free'), 'a key holder is not told to get a key')
    }
    assert.ok((await told(fake)).includes('is not one wcehoops.com knows'))
    assert.ok((await told(`${endpoint}?key=hello`)).includes('is not one wcehoops.com knows'))

    // A key is looked up once, then trusted for ten minutes by this copy of the function.
    keys.resetKeys()
    let before = store.commands
    await to(own, ping)
    assert.equal(store.commands - before, 1, 'first sight of a key: one lookup')
    before = store.commands
    await to(own, ping)
    await to(viaPath, ping)
    assert.equal(store.commands - before, 0, 'after that, none')
    before = store.commands
    await to(`${endpoint}?key=hello`, ping)
    assert.equal(store.commands - before, 0, 'something that is not shaped like a key is never looked up')

    // A keyed tool call is counted for its key in the same single write.
    keyed = new Client({ name: 'check', version: '0' })
    await keyed.connect(new StreamableHTTPClientTransport(new URL(own)))
    await store.send(['DEL', month])
    usage.resetUsage()
    before = store.commands
    assert.ok(!(await keyed.callTool({ name: 'wce_get_big_board', arguments: {} })).isError)
    assert.equal(store.commands - before, 1, 'a keyed call still costs one command')
    assert.deepEqual(await todays(), { writes: 1, 't:wce_get_big_board': 1, [`k:${id}`]: 1 })
    // ...and a call on the public address, or with a key that is not real, is not.
    assert.ok(!(await call('wce_get_big_board', {})).isError)
    const fakeClient = new Client({ name: 'check', version: '0' })
    await fakeClient.connect(new StreamableHTTPClientTransport(new URL(fake)))
    assert.ok(!(await fakeClient.callTool({ name: 'wce_get_big_board', arguments: {} })).isError, 'a wrong key is still answered')
    await fakeClient.close()
    const counts = await todays()
    assert.equal(counts['t:wce_get_big_board'], 3)
    assert.equal(counts[`k:${id}`], 1)
    assert.deepEqual(Object.keys(counts).filter((k) => k.startsWith('k:')), [`k:${id}`])

    // The private page puts the count next to an email, as a person.
    let summary = await keys.readKeySummary()
    assert.equal(summary.people, 1)
    assert.equal(summary.active30, 1)
    assert.deepEqual(summary.top.map((p) => [p.email, p.calls, p.newsletter]), [['fan@example.com', 1, true]])

    // Buckets: a real key is its own; a made-up key is the caller's address. (A second key,
    // so the minute starts clean: the first one has been busy above.)
    const second = `${endpoint}?key=${(await keys.createKey({ email: 'two@example.com' })).key}`
    process.env.MCP_RATE_PER_MINUTE = '2'
    const ip = { 'x-real-ip': '203.0.113.150' }
    assert.deepEqual([await to(second, ping, ip), await to(second, ping, ip), await to(second, ping, ip)].map((r) => r.status), [200, 200, 429])
    assert.equal((await to(endpoint, ping, ip)).status, 200, 'the address\'s own bucket is untouched by the key\'s')
    assert.equal((await to(fake, ping, ip)).status, 200)
    assert.equal((await to(fake, ping, ip)).status, 429, 'a made-up key does not buy a fresh bucket')
    delete process.env.MCP_RATE_PER_MINUTE

    // The store is down: the key cannot be checked, so it is served like the public address,
    // and its holder is not told to go and get a key.
    keys.resetKeys()
    usage.resetUsage()
    store.down = true
    const r = await to(own, init)
    assert.equal(r.status, 200)
    const said = (await r.json()).result.instructions
    assert.ok(!said.includes('Keys are free') && !said.includes('own WCE key') && !said.includes('not one wcehoops.com knows'))
    store.down = false

    // The store holds a fingerprint of the key, never the key.
    const everything = JSON.stringify(await Promise.all((await store.send(['KEYS', '*'])).map(async (k) => [k, await store.send(['TYPE', k]) === 'hash' ? await store.send(['HGETALL', k]) : await store.send(['GET', k])])))
    assert.ok(!everything.includes(key.slice(4)), 'the key itself is in the store')
    assert.ok(everything.includes(keys.hashOf(key)))
  } finally {
    if (keyed) await keyed.close()
    store.down = false
    delete process.env.KV_REST_API_URL
    delete process.env.KV_REST_API_TOKEN
    delete process.env.MCP_RATE_PER_MINUTE
    usage.resetUsage()
    keys.resetKeys()
  }
})

test('every tool of every section answers through the endpoint', async () => {
  assert.equal(built.failed, 0, 'a section failed to write its files')
  // callTool validates each result against its tool's declared output shape.
  const ok = async (name, args, expect) => {
    const r = await call(name, args)
    const text = textOf(r)
    assert.ok(!r.isError, `${name} ${JSON.stringify(args)}: ${text.slice(0, 300)}`)
    assert.match(text, expect, `${name} ${JSON.stringify(args)}`)
    // A size budget, not a measured limit. 13,000 until 2.9.0 (Nov 22, 2026): Jokić's profile was already 12,929 on
    // main, and under the positionless rule he is on the 2026-27 team so far, which adds the standing sentence (13,007).
    assert.ok(text.length < 14000, `${name}: ${text.length} characters`)
    assert.match(text, /wcehoops\.com/, `${name}: links to the site`)
    return r.structuredContent
  }
  await ok('nba_search_players', { query: 'jokic' }, /Nikola Jokić/)
  await ok('nba_get_player_profile', { player: 'Nikola Jokic' }, /vs\. centers/)
  // The All-Savant Team (2.9.0, All-NBA's rules by era): the page's own savant-value.js, read off the season file
  const ast = await ok('nba_all_savant_team', { season: '2025-26' }, /All-Savant Team, 2025-26.*Rule for 2025-26: Positionless/s)
  assert.equal(ast.teams.length, 2)
  assert.equal(ast.positionless, true)
  assert.match(ast.rule, /^Positionless, as All-NBA has been since 2023-24/)
  for (const t of ast.teams) {
    assert.deepEqual(t.players.map((x) => x.slot), [null, null, null, null, null])
    const v = t.players.map((x) => x.points_over_replacement)
    assert.deepEqual(v, [...v].sort((a, b) => b - a), 'positionless teams list by value')
  }
  assert.deepEqual(ast.teams.map((t) => t.players.map((x) => x.id)), files.seasons['2025-26'].all_savant.map((t) => t.map(String)))
  const one = await ok('nba_all_savant_team', { season: '1985-86', team: '1' }, /1st team:\n- G: /)
  assert.equal(one.teams.length, 1)
  assert.equal(one.positionless, false)
  assert.deepEqual(one.teams[0].players.map((x) => x.slot), ['G', 'G', 'F', 'F', 'C'])
  // 2010-11: Ginobili on the 1st team at forward, and his profile says so
  const old = await ok('nba_all_savant_team', { season: '2010-11' }, /- F: Manu Ginobili/)
  assert.match(old.rule, /^Two guards, two forwards and a center, as All-NBA was picked through 2022-23/)
  const manu = await ok('nba_get_player_profile', { player: 'Manu Ginobili', season: '2010-11' }, /All-Savant 1st Team \(forward\)/)
  assert.equal(manu.savant_value.all_savant_slot, 'F')
  const first = ast.teams[0].players[0]
  const prof = await ok('nba_get_player_profile', { player: first.id, season: '2025-26' }, /Savant value: \+[\d,]+ points over a replacement (guard|wing|forward|center) in 2025-26.*All-Savant 1st Team\./s)
  assert.equal(prof.savant_value.all_savant_team, '1st')
  assert.equal(prof.savant_value.all_savant_slot, null)
  assert.equal(prof.savant_value.points_over_replacement, first.points_over_replacement)
  // NBA Savant's Fantasy, Teams and Lineups tabs (api/_fantasy.js)
  const fr = await ok('nba_fantasy_rankings', { limit: 5 }, /Points \(Sleeper default\)/)
  assert.equal(fr.players.length, 5)
  await ok('nba_fantasy_rankings', { format: 'cats', window: 'dyn', limit: 3 }, /9-cat/)
  await ok('nba_fantasy_player', { player: 'Nikola Jokic', scoring: 'espn' }, /ESPN default scoring/)
  await ok('nba_fantasy_trade', { side_a: ['Nikola Jokic'], side_b: ['Anthony Edwards', 'Jalen Brunson'] }, /Rest of season: /)
  await ok('nba_fantasy_lock_in', { player: 'Nikola Jokic', my_other_slots: 300, opponent_total: 320 }, /Lock-In plan/)
  await ok('nba_fantasy_streamers', {}, /Streamers/)
  await ok('nba_injury_report', { limit: 3 }, /Injury designations/)
  await ok('nba_schedule', { limit: 5 }, /Games per team/)
  await ok('nba_team_profile', { team: 'Thunder' }, /Oklahoma City Thunder/)
  await ok('nba_lineups', { team: 'OKC', limit: 3 }, /5-man units/)
  const nobody = await call('nba_fantasy_player', { player: 'Qqqq Nobody' })
  assert.ok(nobody.isError && /No current NBA player/.test(textOf(nobody)))
  // The Leaderboard Builder, Teams table, career arc and the views below a card
  // (api/_basketball-lists.js; their numbers are held to the page in tools/savant-api/more.mjs)
  const nlb = await ok('nba_leaderboard', { stat: 'ts', season: '2024-25', top: 5 }, /^1\. /m)
  assert.equal(nlb.players.length, 5)
  const tr = await ok('nba_team_rankings', { season: '2024-25', top: 5 }, /^1\. /m)
  assert.equal(tr.teams.length, 5)
  await ok('nba_team_rankings', { season: '2024-25', team: 'OKC' }, /Guards: /)
  await ok('nba_player_career', { player: 'Nikola Jokic', stats: ['ts'] }, /Box Plus\/Minus by season/)
  await ok('nba_player_splits', { player: 'Nikola Jokic', season: '2024-25' }, /play types \(Synergy\)/)

  const qb = await ok('nfl_search_players', { query: 'patrick mahomes' }, /Patrick Mahomes/)
  await ok('nfl_get_player_profile', { player: qb.players[0].id }, /vs\. quarterbacks/)
  await ok('nfl_get_player_profile', { player: 'Patrick Mahomes', season: '2022', group: 'passing' }, /2022 regular season/)
  await ok('nfl_get_player_profile', { player: 'Patrick Mahomes', season: footballMeta.latestSeason, group: 'passing', rank_against: 'same_point' }, /Patrick Mahomes/)
  // The All-Savant Team, Leaderboard Builder, team pages, careers, game logs, splits and the
  // postseason game pages (api/_football*.js; numbers held to the page in tools/savant-football/)
  const fast = await ok('nfl_all_savant_team', { season: '2024' }, /The All-Savant Team, 2024/)
  assert.equal(fast.teams.length, 2)
  const flb = await ok('nfl_leaderboard', { position: 'QB', stat: 'epadb', season: '2024', top: 5 }, /^1\. /m)
  assert.equal(flb.players.length, 5)
  await ok('nfl_leaderboard', { position: 'team', season: '2024', top: 5 }, /all 32 teams in 2024/)
  await ok('nfl_leaderboard', { position: 'WR', season: 'career', top: 5 }, /^1\. /m)
  await ok('nfl_team_profile', { team: 'Bills', season: '2024' }, /Buffalo Bills, 2024/)
  await ok('nfl_player_career', { player: 'Patrick Mahomes', stat: 'epadb' }, /Patrick Mahomes, career/)
  await ok('nfl_player_games', { player: 'Patrick Mahomes', season: '2024' }, /game by game/)
  await ok('nfl_player_splits', { player: 'Patrick Mahomes', season: '2024' }, /Patrick Mahomes/)
  await ok('nfl_player_splits', { player: 'Patrick Mahomes', view: 'throw_map', season: 'career' }, /Patrick Mahomes/)
  await ok('nfl_player_splits', { player: "Ja'Marr Chase", view: 'route_tree', season: '2024' }, /Chase/)
  const pg = await ok('nfl_game', { season: '2024', team: 'KC' }, /Chiefs|KC/)
  if (pg.games && pg.games.length) await ok('nfl_game', { game: pg.games[0].id }, / won\./)

  await ok('nfl_search_coaches', { query: 'shanahan' }, /Kyle Shanahan/)
  await ok('nfl_get_coach_profile', { coach: 'Andy Reid' }, /hand-curated/)

  const fighter = await ok('ufc_search_fighters', { query: 'makhachev' }, /Islam Makhachev/)
  await ok('ufc_get_fighter_profile', { fighter: fighter.fighters[0].id }, /vs\. active /)
  await ok('ufc_get_fighter_profile', { fighter: 'Islam Makhachev', window: 'l3', group: 'striking' }, /last 3 fights/i)
  await ok('ufc_get_upcoming_cards', {}, /upcoming UFC card/)

  const prospect = await ok('nba_draft_search_prospects', { query: 'flagg' }, /Cooper Flagg/)
  await ok('nba_draft_get_prospect_profile', { prospect: prospect.prospects[0].id }, /not NBA stats/)

  await ok('wce_get_news', { section: 'headlines', limit: 3 }, /generated \d{4}-\d{2}-\d{2}/)
  const articles = await ok('wce_search_articles', {}, /WCE article/)
  if (articles.articles.length) await ok('wce_get_article', { article: articles.articles[0].slug }, /wcehoops\.com\/articles\//)
  await ok('wce_get_big_board', {}, /Big Board/)

  // Coaching Savant's Leaders and tree, UFC Savant's leaderboard and head-to-head, a draft
  // class as the board lists it, the homepage's What's new (numbers held to the pages in
  // tools/savant-coaching, -ufc, -draft and -site)
  await ok('nfl_coaching_leaders', { limit: 3 }, /Andy Reid|\d\. /)
  await ok('nfl_coaching_tree', { coach: 'Andy Reid', depth: 2 }, /Andy Reid/)
  await ok('ufc_leaderboard', { division: 'Lightweight', limit: 5 }, /Lightweight/)
  await ok('ufc_matchup', { fighter_a: 'Islam Makhachev', fighter_b: 'Charles Oliveira', window: 'career' }, /Makhachev/)
  await ok('ufc_get_fighter_profile', { fighter: 'Islam Makhachev', cohort: 'everyone', group: 'fights' }, /Makhachev/)
  await ok('nba_draft_search_prospects', { year: 2025 }, /Cooper Flagg/)
  await ok('wce_whats_new', {}, /./)
  // The Data Room (api/_dataroom.js; its own check is tools/dataroom/check.mjs)
  await ok('savant_dictionary', {}, /nfl \(NFL Savant\)/)
  await ok('savant_dictionary', { sport: 'ufc', table: 'fights' }, /fight_seconds/)
  const dr = await ok('savant_data', { sport: 'ufc', table: 'fights', season: '2024', filters: [{ column: 'finish', op: 'eq', value: 'KO' }], columns: ['date', 'fighter', 'opponent', 'round'], limit: 5 }, /Data through 2024-/)
  assert.ok(dr.total_matching > 50 && dr.rows.length === 5 && dr.definitions.round)

  // Trending and a fan's league are read live from the site's own endpoints. With those not
  // answering here, each must say so plainly rather than guess.
  for (const [name, args] of [['wce_get_trending', {}], ['nba_fantasy_league', { platform: 'sleeper', code: 'nobody_here_123' }]]) {
    const r = await call(name, args)
    assert.ok(r.isError, `${name} answered from nothing`)
    assert.doesNotMatch(textOf(r), /127\.0\.0\.1|ECONNREFUSED|\.js:\d+/, name)
  }

  // The Dynasty board is live. With its store not set up it must say so plainly, not guess.
  const board = await call('wce_get_dynasty_rankings', {})
  assert.ok(board.isError)
  assert.doesNotMatch(textOf(board), /127\.0\.0\.1|ECONNREFUSED|\.js:\d+/)
})

// No stamp ahead of its data (research/data-room/BUILD.md §3): every tool's "data as of" or "data
// through" is the date of the newest row it read, never the day the build ran. Until Nov 2026 most
// Basketball, Football and Coaching Savant answers said `generated` (a 03:55 UTC build on Nov 11
// said "Data as of 2026-11-11" for games through Nov 10).
test('no stamp ahead of its data: each tool\'s date is its newest row', async () => {
  const pub = (f) => JSON.parse(readFileSync(path.join(ROOT, 'public', f), 'utf8'))
  const nbaThrough = pub('savant-current.json').through
  const { footballThrough } = await import('../../scripts/lib/savant-api-football.mjs')
  const nflThrough = footballThrough(path.join(ROOT, 'public'), pub('football-savant-current.json'))
  const fights = pub('ufc-savant-fights.json')
  const ufcThrough = Object.values(fights).map((f) => f.date).filter(Boolean).sort().pop()
  const stamp = (r) => (r.structuredContent || {}).data_as_of || (r.structuredContent || {}).data_through
  const cases = [
    ['nba_get_player_profile', { player: 'Nikola Jokic' }, nbaThrough],
    ['nba_all_savant_team', { season: '2025-26' }, nbaThrough],
    ['nba_leaderboard', { stat: 'ts', season: '2024-25', top: 3 }, nbaThrough],
    ['nfl_get_player_profile', { player: 'Patrick Mahomes' }, nflThrough],
    ['nfl_leaderboard', { position: 'QB', stat: 'epadb', season: '2024', top: 3 }, nflThrough],
    ['nfl_team_profile', { team: 'Bills', season: '2024' }, nflThrough],
    ['nfl_player_games', { player: 'Patrick Mahomes', season: '2024' }, nflThrough],
    ['nfl_coaching_leaders', { limit: 3 }, nflThrough],
    ['ufc_leaderboard', {}, ufcThrough],
    ['savant_data', { sport: 'ufc', table: 'fights', limit: 1 }, ufcThrough],
  ]
  for (const [name, args, want] of cases) {
    const r = await call(name, args)
    assert.ok(!r.isError, `${name}: ${textOf(r).slice(0, 200)}`)
    assert.ok(want, `${name}: no reference date`)
    assert.equal(String(stamp(r)).slice(0, 10), want, `${name} says ${stamp(r)}; its newest row is ${want}`)
  }
  // The fantasy projections say the newest game they were built on once projections.py writes it
  // (the cloud refresh after this change); until then they say when they were generated, and that
  // must not be after the season file's newest game plus the overnight build.
  const proj = pub('savant-proj.json')
  const fr = await call('nba_fantasy_rankings', { limit: 1 })
  if (proj.through) assert.equal(stamp(fr), proj.through)
  else console.log(`      nba_fantasy_*: savant-proj.json has no through yet (written by the next refresh); stamp ${stamp(fr)}`)
})

// The homepage shows one worked answer and three questions to try (src/data/connector.js,
// drawn by AiConnector.jsx and Gateway.jsx). The answer is presented as real, so it has to
// be: every figure on it is held here to what the connector says for that player and season.
test('what the homepage says about the connector is true', async () => {
  const r = await call('nba_get_player_profile', { player: EXAMPLE.id, season: EXAMPLE.season })
  assert.ok(!r.isError, textOf(r))
  const p = r.structuredContent
  assert.equal(p.player.name, EXAMPLE.name)
  assert.equal(p.player.team, EXAMPLE.team)
  assert.equal(p.player.qualified, true)
  assert.equal(p.pools.league, EXAMPLE.pool)
  for (const k of ['points', 'rebounds', 'assists']) assert.equal(p.per_game[k], EXAMPLE.perGame[k], k)
  for (const shown of EXAMPLE.stats) {
    const got = p.stats.find((x) => x.key === shown.key)
    assert.ok(got, `${shown.key} is a stat on his profile`)
    assert.equal(got.label, shown.label)
    assert.equal(got.display, shown.display, shown.key)
    assert.equal(got.league_percentile, shown.percentile, shown.key)
    assert.equal(got.low_sample, false, shown.key)
  }
  assert.equal(p.url, `https://wcehoops.com${EXAMPLE.card}`)

  // The address the homepage hands out is this endpoint's.
  assert.equal(CONNECTOR_URL, 'https://wcehoops.com/api/mcp')

  // Each suggested question has a tool that answers it.
  assert.equal(PROMPTS.length, 3)
  const brown = await call('nfl_search_players', { query: 'Chase Brown' })
  assert.ok(!brown.isError && brown.structuredContent.players.some((x) => x.name === 'Chase Brown'), PROMPTS[0])
  const cards = await call('ufc_get_upcoming_cards', {})
  assert.ok(!cards.isError, PROMPTS[1])
  const boardTop = await call('wce_get_big_board', {})
  assert.ok(!boardTop.isError, PROMPTS[2])
  assert.match(textOf(boardTop), /\b1\. /, 'the Big Board has a No. 1')
})

// ---- 3. when it cannot answer --------------------------------------------------------

test('a career NBA Savant once split at 1996-97 is one player; its old id still finds him', async () => {
  const career = await call('nba_player_career', { player: 'br:ewingpa01' })
  assert.ok(!career.isError, textOf(career))
  const c = career.structuredContent
  assert.equal(c.player.id, '121')
  assert.equal(c.player.from, '1985-86')
  assert.equal(c.player.to, '2001-02')
  assert.ok(+c.peak.season.slice(0, 4) < 1996, `his peak is in his Knicks prime, not ${c.peak.season}`)
  // Micheal Ray Richardson: never matched before, now under his NBA id
  const mrr = await call('nba_player_career', { player: 'br:richami01' })
  assert.ok(!mrr.isError, textOf(mrr))
  assert.equal(mrr.structuredContent.player.id, '77952')
  const search = await call('nba_search_players', { query: 'Glen Rice' })
  assert.equal(search.structuredContent.players.filter((p) => p.id === '779').length, 1)
  assert.ok(search.structuredContent.players.every((p) => !p.id.startsWith('br:ricegl')), 'no second Glen Rice')
  assert.doesNotMatch(textOf(search), /split across two ids/)
})

test('a shared name lists the candidates, and a season settles it', async () => {
  // Patrick Ewing and his son: two players, each with one id for his whole career
  const shared = await call('nba_get_player_profile', { player: 'Patrick Ewing' })
  assert.ok(shared.isError)
  assert.match(textOf(shared), /id 121/)
  assert.match(textOf(shared), /id 201607/)
  assert.doesNotMatch(textOf(shared), /br:ewingpa01/)
  // 1989-90 can only be the Hall of Famer, under the id his whole career carries
  const knick = await call('nba_get_player_profile', { player: 'Patrick Ewing', season: '1989-90', group: 'value' })
  assert.ok(!knick.isError)
  assert.equal(knick.structuredContent.player.id, '121')
  assert.equal(knick.structuredContent.player.team, 'NYK')
  // "Jaren Jackson" could be the father or the son: never quietly the father.
  const jj = await call('nba_get_player_profile', { player: 'Jaren Jackson' })
  assert.ok(jj.isError)
  assert.match(textOf(jj), /Jaren Jackson Jr\./)
  const jr = await call('nba_get_player_profile', { player: 'Jaren Jackson Jr.', group: 'context' })
  assert.equal(jr.structuredContent.player.id, '1628991')
  // A near spelling never opens a card on its own, even when only one man is close: he is
  // named with his id instead, because a name one letter off may belong to someone who is
  // not in the data.
  const typo = await call('nba_get_player_profile', { player: 'Nikola Jokich' })
  assert.ok(typo.isError)
  assert.match(textOf(typo), /"Nikola Jokich" is not an exact match\. Call again with one of these ids:\n- Nikola Jokić \(id 203999\)/)
})

test('impossible questions get an answer that says what to try', async () => {
  const cases = [
    [{ player: 'LeBron James', season: '2026' }, /ambiguous.*2025-26.*2026-27/s],
    [{ player: 'LeBron James', season: '1995-96' }, /was not in the league in 1995-96/],
    [{ player: 'LeBron James', season: '1970-71' }, /covers 1979-80 through/],
    [{ player: 'LeBron James', season: 'last year' }, /is not a season/],
    [{ player: 'Michael Jordan', season: '1997-98', window: 'l10' }, /exists only for/],
    [{ player: '999999999' }, /No player has the id/],
    [{ player: 'Qwertyuiop Asdfgh' }, /No player matches/],
  ]
  for (const [args, expect] of cases) {
    const r = await call('nba_get_player_profile', args)
    assert.ok(r.isError, JSON.stringify(args))
    assert.match(textOf(r), expect, JSON.stringify(args))
    assert.equal(r.structuredContent, undefined)
  }
  // Both spellings of a season are the same season.
  for (const season of ['2015-16', '2015-2016', '2015/16']) {
    const r = await call('nba_get_player_profile', { player: 'Stephen Curry', season, group: 'context' })
    assert.equal(r.structuredContent.season, '2015-16', season)
  }
})

test('files are fetched once and reused; when the data is down the answer is honest', async () => {
  savant.clearCache()
  const before = hits
  await savant.playerProfile({ player: '203999' })
  await savant.playerProfile({ player: '203999', group: 'offense' })
  await savant.searchPlayers({ query: 'jokic' })
  assert.equal(hits - before, 6, 'meta, players, one season, its additions, his contract file (the Contract tab) and what the season\'s contracts are worth: six fetches for three calls')

  const origin = process.env.SAVANT_API_ORIGIN
  try {
    // A season file that is not there comes back as the homepage, with a 200.
    savant.clearCache()
    const real = files.seasons['2010-11']
    delete files.seasons['2010-11']
    const gone = await call('nba_get_player_profile', { player: 'Kobe Bryant', season: '2010-11' })
    files.seasons['2010-11'] = real
    assert.ok(gone.isError)
    assert.match(textOf(gone), /could not be loaded right now/)

    // The whole origin is unreachable.
    savant.clearCache()
    process.env.SAVANT_API_ORIGIN = 'http://127.0.0.1:9'
    const down = await call('nba_search_players', { query: 'jokic' })
    assert.ok(down.isError)
    assert.match(textOf(down), /could not be loaded right now/)
    assert.doesNotMatch(textOf(down), /ECONNREFUSED|127\.0\.0\.1|at .*\.js/)
  } finally {
    process.env.SAVANT_API_ORIGIN = origin
    savant.clearCache()
  }
  const back = await call('nba_search_players', { query: 'jokic' })
  assert.ok(!back.isError)
})

test('the Contract tab through the connector: profile, career and savant_query carry salaries with their tags', async () => {
  const p = await call('nba_get_player_profile', { player: '1629029', group: 'context' })
  assert.ok(!p.isError, p.content && p.content[0] && p.content[0].text)
  const c = p.structuredContent.contract
  assert.ok(c && c.current && c.current.salary > 0, 'a current salary')
  assert.ok(c.years.every((y) => y.tag), 'every season tagged')
  assert.ok(c.apron.every((a) => a.rules.length), 'every apron sentence names its CBA section')
  assert.match(p.content[0].text, /Contract \(2026-27\): \$[\d,]+/)
  const k = await call('nba_player_career', { player: '893' })
  assert.ok(!k.isError)
  const h = k.structuredContent.contract
  assert.ok(h && h.current === null && h.salary_history.length >= 10, 'a retired player: history only')
  assert.ok(h.salary_history.every((r) => r.tag), 'every salary tagged')
})

test('a contract that did not load is said so, not left out in silence (B254)', async () => {
  const said = /could not be loaded right now, so they are left out\. That does not mean he has none on record/
  savant.clearCache()
  contractsDown = true
  try {
    for (const [name, args] of [['nba_get_player_profile', { player: '1629029', group: 'context' }], ['nba_player_career', { player: '893' }]]) {
      const r = await call(name, args)
      assert.ok(!r.isError, `${name} still answers`)
      assert.equal(r.structuredContent.contract, undefined)
      assert.equal(r.structuredContent.notes.filter((n) => said.test(n)).length, 1, `${name}: in the notes`)
      assert.equal(textOf(r).split('That does not mean he has none on record').length - 1, 1, `${name}: once in the text`)
    }
  } finally {
    contractsDown = false
    savant.clearCache()
  }
  // Up again, the note is gone; and a man with no file (1979-80, before any salary on record) gets no note either.
  assert.ok((await call('nba_get_player_profile', { player: '1629029', group: 'context' })).structuredContent.contract)
  const none = files.players.players.find((p) => !existsSync(path.join(ROOT, 'public', 'contracts', 'p', `${p.id}.json`)))
  if (none) {
    const r = await call('nba_player_career', { player: String(none.id) })
    assert.ok(!r.isError && !r.structuredContent.contract && !r.structuredContent.notes.some((n) => said.test(n)), 'no file is not a failure')
  }
})

test('the Data Room serves the Contract tab\'s tables: salaries, team_payroll, cap_thresholds', async () => {
  const d = await call('savant_data', { sport: 'nba', table: 'salaries', season: '2013-14', filters: [{ column: 'team', op: 'eq', value: 'MIA' }] })
  assert.ok(!d.isError, textOf(d))
  assert.ok(d.structuredContent.rows.length >= 12, 'the 2013-14 Heat')
  const k = await call('savant_dictionary', { sport: 'nba', table: 'salaries' })
  assert.ok(!k.isError, textOf(k))
  assert.match(textOf(k), /tag — how the salary was verified/)
  const t = await call('savant_data', { sport: 'nba', table: 'cap_thresholds', season: 'all' })
  assert.ok(!t.isError, textOf(t))
  assert.ok(t.structuredContent.rows.some((r) => (r.season ?? r[0]) === '2026-27'))
})
