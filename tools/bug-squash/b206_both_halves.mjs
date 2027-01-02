// tools/bug-squash/b206_both_halves.mjs — B206: a tool's reply has a text half and a structured half, and many apps show
// the model only the structured one. Caveats, pools, gaps and the "which team do you mean?" ask were in the text alone.
//
//   node --test tools/bug-squash/b206_both_halves.mjs     (part of npm run check:bug-squash; about a minute)
//
// Root cause: every tool writes its two halves separately, and no check compared them. This one does, two ways, and reads the text for blanks:
//   1. SAID: one line per fact that was missing, each looked for in both halves.
//   2. CAVEATS: over every call here, a caveat word in the text (small sample, not tracked, garbage time, estimated,
//      the model's view...) has to be in the structured half too, so a new text-only caveat fails.
// The calls go through the SDK's own strict client, which refuses a reply holding a field its schema does not declare.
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
const html = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')
const files = JSON.parse(JSON.stringify(buildSavantApi({ data: readSavantDataForChecks(PUB), html, valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const dist = mkdtempSync(path.join(os.tmpdir(), 'bug-squash-b206-'))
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
  for (const base of [PUB, dist]) {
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
  delete process.env.PRO_ANALYSIS_OPEN
  const { buildServer } = await import('../../api/mcp.js')
  const [a, b] = InMemoryTransport.createLinkedPair()
  await buildServer({ state: 'valid', id: 'b206-check', tier: 'member' }).connect(a)
  client = new Client({ name: 'b206-check', version: '0' })
  await client.connect(b)
  await client.listTools()   // the client keeps each tool's declared output schema and checks every reply against it
})
after(async () => { await client?.close(); cdn.close(); rmSync(dist, { recursive: true, force: true }) })

const J = 'Nikola Jokic', L = 'Luka Doncic'
const splits = (view, ...says) => ['nba_player_splits', { player: L, view, season: '2025-26' }, ...says]
// [tool, arguments, what both halves must say]
const SAID = [
  ['nba_team_profile', { team: 'Oklahoma', season: '2024-25' }, /names both the NBA's/, /3P% and FT% set to league average/],
  ['cbb_team_profile', { team: 'Oklahoma', season: '2024-25' }, /names both the NBA's/],
  ['savant_dictionary', { sport: 'cbb' }, /2011-12/, /2012-13/],
  ['savant_query', { dataset: 'nba_players', seasons: ['2024-25'], columns: ['ts'], limit: 3 }, /the first row's pool/, /low sample/],
  splits('play_types', /Synergy credits the finisher/), splits('months', /too small a sample to rank/), splits('shots', /not a table/),
  splits('rotation', /60% or better/, /cannot see fatigue/), splits('shot_menu', /two families/), splits('defensive_play_types', /charges the defender on the final action/),
  splits('clutch', /Samples are tiny/), splits('on_off_four_factors', /Lineups drive this as much as he does/),
  ['nba_team_rankings', { season: '2024-25', top: 3 }, /points per 100 possessions/],
  ['nba_fantasy_rankings', { limit: 3 }, /regressed by measured settle points/, /Projections generated/],
  ['nba_fantasy_player', { player: J }, /Projections generated/],
  ['nba_fantasy_trade', { side_a: [J], side_b: ['Anthony Edwards'] }, /over replacement, so extra players pay/],
  ['nba_fantasy_lock_in', { player: J }, /unlocked, his last game counts/, /backward induction/],
  ['nba_fantasy_streamers', { limit: 3 }, /likely available/],
  ['nba_injury_report', { limit: 3 }, /Sleeper's feed/],
  ['nba_lineups', { season: '2024-25', limit: 3 }, /pulled toward the team's by k =/],
  ['nba_schedule', { limit: 3 }, /when stars rest/],
  ['nba_get_coach_profile', { coach: 'Erik Spoelstra', group: 'development' }, /regression to the mean all live in this number/],
  ['nba_get_coach_profile', { coach: 'Phil Jackson', group: 'seasons' }, /no game-level data/, /Percentiles in a season are among/],
  ['nba_search_gms', { query: 'presti' }, /every GM spell, 1979-80 to \d{4}-\d\d \(\d+ spells; (finished ones as they turned out, active ones on projection|each as it turned out, or has so far|each on what it has done, or has so far)\)/],   // the third since 2.0.1, the second since B458; the first in files built before it
  ['nba_gm_leaders', { limit: 3 }, /not a verdict/, /31\.7 = one win/],
  ['nba_gm_decisions', { gm: 'Sam Presti', limit: 3 }, /not a verdict/, /31\.7 = one win/],
  ['nfl_search_players', { query: 'josh allen' }, /different men/],
  ['cbb_player_splits', { player: 'Cameron Boozer', season: '2025-26' }, /no percentiles on splits/],
  ['cbb_all_savant_team', { season: '2023-24' }, /not a verdict/, /No votes; these are not the AP's teams/],
  ['cbb_lineups', { team: 'Duke', season: '2025-26' }, /garbage time out/, /shrunk pulls small samples/],
  ['cbb_lineups', { team: 'Duke', season: '2023-24' }, /they start in 2024-25/],
  ['cbb_play_context', { team: 'Duke', season: '2025-26' }, /its own D1 average/, /the feed has no shot clock/],
  ['cbb_shot_chart', { team: 'Duke', season: '2025-26' }, /edges are approximate/],
  ['cbb_rotation', { team: 'Duke', season: '2025-26' }, /at least half of games/],
  ['cbb_season_ahead', { view: 'march', limit: 3 }, /not a verdict/, /too few to prove the title odds/],
  ['cbb_season_ahead', { view: 'nba', limit: 3 }, /not a verdict/, /no wingspan, injuries or scouting/],
  ['cbb_season_ahead', { view: 'best_games', limit: 3 }, /cannot see most defense/],
  ['cbb_season_ahead', { view: 'games', limit: 3 }, /not a verdict/, /not the AP poll/, /does not read injury news/],
  ['cbb_season_ahead', { view: 'games', list: 'comebacks', limit: 3 }, /doesn't add up to the final score/],
  ['cbb_season_ahead', { view: 'lead', lead: 8, seconds_left: 300 }, /can't see fouls to give/],
  ['cbb_season_ahead', { view: 'accuracy' }, /A replay is a test on past games/],
  ['cbb_season_ahead', { view: 'risers', list: 'recruit_worth' }, /what luck allows/],
  ['cbb_team_profile', { team: 'Duke' }, /few nights are mostly luck/, /says nothing about March/],
  ['cbb_get_coach_profile', { coach: 'Jon Scheyer', group: 'career' }, /CC BY-SA/],
  ['cfb_get_player_profile', { player: 'Fernando Mendoza', season: 2025 }, /FBS-vs-FBS games only/],
  ['cfb_player_career', { player: 'Fernando Mendoza' }, /never pooled/],
  ['cfb_player_splits', { player: 'Fernando Mendoza', season: 2025 }, /garbage time included/, /not a skill/],
  ['cfb_team_rankings', { season: 2025, limit: 3 }, /Ranked among all \d+ FBS teams/],
  ['cfb_playoff_field', { season: 2012 }, /not the field that was played/, /No committee ranking is used/],
  // Dec 2026: Savant value came with no account of what it measures (api/_value-guide.js)
  ...[['nba_all_savant_team', {}], ['cbb_all_savant_team', {}], ['cbb_leaderboard', { stat: 'value', limit: 3 }], ['cfb_all_savant_team', { season: 2025 }], ['cfb_leaderboard', { limit: 3 }], ['nfl_all_savant_team', {}], ['nfl_leaderboard', { position: 'QB', top: 3 }]]
    .map(([t, a]) => [t, a, /Savant value is a season total: /, /What counts: /, /What it misses: /, /give the reason and not only his rank/]),
  ...[['nba_get_player_profile', { player: J }], ['cbb_get_player_profile', { player: 'Cameron Boozer', season: '2025-26' }], ['cbb_team_profile', { team: 'Duke', season: '2025-26' }], ['nfl_get_player_profile', { player: 'Patrick Mahomes' }], ['nfl_team_profile', { team: 'BUF' }], ['cfb_get_player_profile', { player: 'Fernando Mendoza', season: 2025 }], ['cfb_player_career', { player: 'Fernando Mendoza' }], ['cfb_team_profile', { team: 'Indiana', season: 2025 }]]
    .map(([t, a]) => [t, a, /the most valuable seasons, not the best players/]),
  ['intl_leagues', {}, /never zero/],
  ['intl_leaderboard', { stat: 'pts', limit: 3 }, /within one competition/],
  ['intl_player_splits', { player: 'Sasha Vezenkov' }, /no percentiles on splits/i],
  ['intl_player_career', { player: 'Sasha Vezenkov' }, /Comparing across leagues/],
  ['intl_team_profile', { team: 'Olympiacos', league: 'euroleague' }, /home court fitted/],
  ['intl_lineups', { team: 'Olympiacos', league: 'euroleague' }, /does not settle inside a season/],
]
// Calls with no line of their own, for the caveat sweep.
const MORE = [
  ['nba_get_player_profile', { player: 'Cooper Flagg' }], ['nba_leaderboard', { stat: 'tp3', top: 5 }], ['nba_all_savant_team', {}], ['nba_player_career', { player: 'Ben Simmons' }],
  splits('with_without'), splits('touches'), splits('shot_splits'), splits('turnover_mix'), splits('game_splits'), splits('passing'), splits('position_estimate'),
  ['nba_get_gm_profile', { gm: 'Sam Presti' }], ['nba_coaching_leaders', {}], ['nba_coaching_tree', { coach: 'Gregg Popovich' }],
  ['nfl_get_player_profile', { player: 'Tom Brady', season: '2000' }], ['nfl_leaderboard', { position: 'QB' }], ['nfl_get_coach_profile', { coach: 'Andy Reid' }],
  ['ufc_get_fighter_profile', { fighter: 'Royce Gracie' }], ['nba_draft_get_prospect_profile', { prospect: 'Cooper Flagg' }],
  ['cbb_get_player_profile', { player: 'Cooper Flagg' }], ['cbb_team_profile', { team: 'Duke' }], ['cbb_leaderboard', { limit: 3 }], ['cbb_player_career', { player: 'Zach Edey' }],
  ['cfb_team_profile', { team: 'Indiana', season: 2025 }], ['cfb_leaderboard', { limit: 3 }], ['cfb_all_savant_team', { season: 2025 }], ['cfb_get_player_profile', { player: 'Will Anderson', season: 2022 }],
  ['intl_get_player_profile', { player: 'Sasha Vezenkov' }],
]
// A caveat in the text, and what in the structured half counts as the same thing said (its words, or the flag for it).
const CAVEATS = [
  [/small sample/i, /small.sample|low.sample|"early"|under its settle point/i], [/low sample/i, /low.sample/i], [/not tracked/i, /not.tracked|"tracked":false|tracked_from/i],
  [/garbage time/i, /garbage.time/i], [/model's view/i, /model's view/i], [/not a verdict/i, /not a verdict/i], [/no percentiles?\b/i, /no percentile|"percentile":null/i],
  [/\bestimated\b/i, /estimate/i], [/approximate/i, /approximate/i], [/in progress/i, /in.progress|"final":false|so_far|"provisional":true/i], [/luck.adjust/i, /luck.adjust/i], [/different men/, /different men/],
]

const seen = new Map()
async function ask(name, args) {
  const k = name + JSON.stringify(args)
  if (!seen.has(k)) {
    const r = await client.callTool({ name, arguments: args })
    const text = r.content.map((c) => c.text).join('\n')
    assert.ok(!r.isError, `${name} ${JSON.stringify(args)}: ${text.slice(0, 300)}`)
    seen.set(k, { text, structured: JSON.stringify(r.structuredContent) })
  }
  return seen.get(k)
}

test('what the text says about reading the numbers, the structured half says too', async () => {
  const missing = []
  for (const [name, args, ...says] of SAID) {
    const { text, structured } = await ask(name, args)
    for (const re of says) {
      assert.match(text, re, `${name} ${JSON.stringify(args)}: not in the text half`)
      if (!re.test(structured)) missing.push(`${name} ${JSON.stringify(args)}: ${re}`)
    }
  }
  assert.deepEqual(missing, [], `only in the text half:\n${missing.join('\n')}`)
})

test('no caveat is in the text half alone, on any call here', async () => {
  const missing = []
  for (const [name, args] of [...SAID, ...MORE]) {
    const { text, structured } = await ask(name, args)
    for (const [say, same] of CAVEATS) {
      const m = text.match(say)
      if (m && !same.test(structured)) missing.push(`${name} ${JSON.stringify(args)}: "...${text.slice(Math.max(0, m.index - 60), m.index + 60).replace(/\n/g, ' ')}..."`)
    }
  }
  assert.deepEqual(missing, [], `only in the text half:\n${missing.join('\n')}`)
})

test('the shared-name ask is a declared field on every NBA and CBB tool that takes a team, and on no other', async () => {
  const { tools } = await client.listTools()
  const has = (t) => !!t.outputSchema?.properties?.team_note
  const should = (t) => /^(nba|cbb)_/.test(t.name) && !!t.inputSchema.properties?.team
  assert.ok(tools.filter(should).length >= 10)
  assert.deepEqual(tools.filter(has).map((t) => t.name), tools.filter(should).map((t) => t.name))
  const plain = await client.callTool({ name: 'nba_team_profile', arguments: { team: 'Celtics', season: '2024-25' } })
  assert.equal(plain.structuredContent.team_note, undefined)
})

test('no answer prints a blank where a value should be', async () => {
  // Seen Dec 22, 2026: "under Gregg Popovich (undefined)", "null% of shots at the rim", an apron line ending in "[]".
  const bad = []
  const calls = [...SAID, ...MORE, ['cbb_team_profile', { team: 'Duke', season: '2010-11' }], ['nba_get_player_profile', { player: 'Tre Jones' }]]
  for (const [name, args] of calls) {
    const { text } = await ask(name, args)
    const m = text.match(/\b(undefined|NaN|null)\b|\[object Object\]|\[\]/)
    if (m) bad.push(`${name} ${JSON.stringify(args)}: "...${text.slice(Math.max(0, m.index - 60), m.index + 40).replace(/\n/g, ' ')}..."`)
  }
  assert.deepEqual(bad, [])
})
