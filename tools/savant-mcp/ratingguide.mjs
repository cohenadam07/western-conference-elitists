// tools/savant-mcp/ratingguide.mjs — what the connector says about the college player rating is true, and it sends "who is
// the best player" to it.
//
//   node --test tools/savant-mcp/ratingguide.mjs     (part of npm run check:savant-mcp)
//
// The words are in api/_value-guide.js (RATING_GUIDE). Each claim is held here to the model (player_rating.py, config.py), the
// published proof (public/cbb/rating-proof.json.gz) and the season files, so a refit that makes one false fails until it is changed.
import { before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import path from 'node:path'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { RATING_GUIDE as G, RATING_SHORT, ratingNotes } from '../../api/_value-guide.js'
import { readTier } from '../../api/_skills.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..'), PUB = path.join(ROOT, 'public')
const text = (f) => readFileSync(path.join(ROOT, f), 'utf8')
const json = (f) => JSON.parse(gunzipSync(readFileSync(path.join(PUB, 'cbb', `${f}.json.gz`))).toString('utf8'))
const SEASON = '2025-26'                                                   // a finished season: its numbers don't move

test('the proof it quotes is the published one', () => {
  const p = json('rating-proof'), g = p.groups
  const [mine, points] = G.proof.match(/(\d+)% of the time, against (\d+)%/).slice(1).map(Number)
  assert.equal(mine, Math.round(p.judge.rating[1]))
  assert.equal(points, Math.round(p.judge.points[1]))
  assert.match(G.proof, new RegExp(`${p.seasons[0]} to ${p.seasons.at(-1)}`))
  assert.ok(g.fr[0] <= -0.3 && g.fr[0] >= -0.7, `freshmen ${g.fr[0]}: "about half a point low"`)
  assert.ok(g.starweak[0] > 1 && g.starweak[0] > g.starweak[1], `stars on weak teams ${g.starweak[0]}: "more than a point high"`)
  for (const k of ['up', 'side', 'down']) assert.ok(Math.abs(g[k][0]) <= g[k][1], `${k}: it says transfers are read fairly`)
})

test('ten games, this season only, team strength a part, lineups from 2024-25', () => {
  const c = text('pipeline/college/config.py')
  assert.match(c, /GAMES_SETTLE = \{"prtg": 10, "prtg_o": 10, "prtg_d": 10\}/)
  assert.match(c, /3\.2 points after 2 games, 2\.3 after 5 or 6, 1\.7 after 10/)
  assert.match(G.early, /10 games: after 2 games it is typically 3\.2 points .* after 10 games 1\.7/)
  assert.match(G.counts, /that season only/)
  const d = json(`s/${SEASON}`), old = json('s/2023-24')
  assert.deepEqual(Object.keys(d.rparts).sort(), ['lineups', 'minutes', 'playmaking', 'position', 'rebounding', 'recruiting', 'scoring', 'stocks', 'team'])
  assert.ok(d.rparts.lineups.some((x) => Math.abs(x) > 0.5) && old.rparts.lineups.every((x) => !x), 'lineups start in 2024-25')
})

test('it never claims to beat another site or the betting line', () => {
  const all = [...ratingNotes(), RATING_SHORT].join(' ')
  assert.doesNotMatch(all, /evan|miya|bpr|kenpom|torvik|vegas|betting/i)
  assert.match(all, /has not been tested against other sites' player ratings, so never say it beats one/)
})

test('the skill prints the same words, and the analyst starts there', () => {
  const files = readTier('public'), f = files['explain-savant-value/references/college-player-rating.md'].toString()
  for (const s of [...Object.values(G), RATING_SHORT]) assert.ok(f.includes(s), s.slice(0, 60))
  assert.match(files['explain-savant-value/SKILL.md'].toString(), /college-player-rating\.md/)
  assert.match(files['basketball-analyst/references/cbb.md'].toString(), /How good is he\? Start with the player rating/)
})

let client
before(async () => {
  const srv = http.createServer((req, res) => {
    const f = path.join(PUB, decodeURIComponent(req.url.split('?')[0]))
    res.setHeader('connection', 'close')
    if (f.startsWith(PUB) && existsSync(`${f}.gz`)) return res.end(gunzipSync(readFileSync(`${f}.gz`)))
    if (f.startsWith(PUB) && existsSync(f) && statSync(f).isFile()) return res.end(readFileSync(f))
    res.statusCode = 404; res.end()
  })
  await new Promise((r) => srv.listen(0, '127.0.0.1', r)); srv.unref()
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${srv.address().port}`
  const { buildServer } = await import('../../api/mcp.js')
  const [a, b] = InMemoryTransport.createLinkedPair()
  await buildServer({ state: 'none' }).connect(a)
  client = new Client({ name: 'rating-check', version: '0' })
  await client.connect(b)
  await client.listTools()                                                  // the strict client: a field no schema declares is refused
})
const call = async (name, args) => { const r = await client.callTool({ name, arguments: args }); assert.ok(!r.isError, r.content[0].text); return { t: r.content[0].text, s: r.structuredContent } }

test('"who is the best college player" is sent to the rating, up front and on the tool', async () => {
  assert.match(client.getInstructions(), /Best men's college players: the player rating \(prtg\)/)
  const { tools } = await client.listTools()
  assert.match(tools.find((t) => t.name === 'cbb_leaderboard').description, /For the best players use prtg, the player rating; for the most valuable seasons use value/)
})

test('the leaderboard ranks as the Player ratings page does, and says what the number is', async () => {
  const d = json(`s/${SEASON}`), c = d.values.prtg.r, m = d.values.min_share.r
  const want = d.players.map((p, i) => [p[0], c[i], p[11] && m[i] >= 50]).filter((x) => x[2] && x[1] != null).sort((x, y) => y[1] - x[1])
  const { t, s } = await call('cbb_leaderboard', { stat: 'prtg', season: SEASON, limit: 10 })
  assert.equal(s.players, want.length)
  assert.deepEqual(s.rows.map((r) => r.value), want.slice(0, 10).map((x) => x[1]))
  assert.ok(s.rows.every((r) => r.minutes_share >= 50 && r.unsettled === false))
  for (const n of ratingNotes()) assert.ok(t.includes(n) && s.notes.includes(n))
  const team = await call('cbb_leaderboard', { stat: 'prtg', season: SEASON, team: 'Duke', limit: 25 })
  assert.ok(team.s.rows.some((r) => r.minutes_share < 50), 'one team: every player, not only the ranked ones')
  assert.match((await call('cbb_leaderboard', { stat: 'pts', season: SEASON, limit: 1 })).t, /min 300 possessions/)     // every other stat keeps its floor
})

test('the profile gives the rating, its halves, its rank and parts that add up', async () => {
  const { t, s } = await call('cbb_get_player_profile', { player: 'Cameron Boozer', season: SEASON, group: 'impact' }), r = s.player_rating
  assert.ok(Math.abs(r.offense + r.defense - r.rating) < 0.11)
  assert.ok(Math.abs(Object.values(r.parts).reduce((a, b) => a + b, 0) - r.rating) < 0.11)
  assert.equal(r.rank.rank, 1)
  assert.equal(r.unsettled, false)
  assert.match(t, /Player rating: \+[\d.]+ points per 100 possessions against an average D1 player at any position .* 1st of [\d,]+ D1 players on at least half their team's minutes in 2025-26\. Made of /)
  assert.ok(s.notes.includes(RATING_SHORT) && t.includes(RATING_SHORT))
})

test('under 10 games it says unsettled, in both halves', async () => {
  const d = json(`s/${SEASON}`), i = d.players.findIndex((p, k) => d.samples.gp[k] >= 5 && d.samples.gp[k] < 10 && d.values.prtg.r[k] != null)
  const { t, s } = await call('cbb_get_player_profile', { player: d.players[i][0], season: SEASON, group: 'impact' })
  assert.equal(s.player_rating.unsettled, true)
  assert.match(t, /UNSETTLED: \d games, and it takes 10/)
  assert.ok(s.notes.some((n) => /unsettled: \d games, and it takes 10/.test(n)))
})
