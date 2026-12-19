// Checks for the Dec 8 2026 bug squash, wave 5 (NBA Savant cards), on the JavaScript side. Each fails on the bug it is
// named for. Offline: the connector's tools run against the repo's own public/ files, served the way Vercel serves
// them (tools/bug-squash/schemas.mjs), and the page's functions are lifted out of public/basketball-savant.html.
//
//   node --test tools/bug-squash/wave5.mjs
//   WAVE5_PAGE=/path/to/basketball-savant.html node --test tools/bug-squash/wave5.mjs    (another page, to see a check fail)
import { test, before, after } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import os from 'node:os'
import path from 'node:path'
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { buildSavantApi, writeAll } from '../../scripts/lib/savant-api.mjs'
import { readSavantDataForChecks } from '../../scripts/lib/savant-merge.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const PAGE = readFileSync(process.env.WAVE5_PAGE || path.join(PUB, 'basketball-savant.html'), 'utf8')

// ---- the site, served locally -----------------------------------------------------------------------------------
const html = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')
const files = JSON.parse(JSON.stringify(buildSavantApi({ data: readSavantDataForChecks(PUB), html, valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const dist = mkdtempSync(path.join(os.tmpdir(), 'bug-squash-wave5-'))
writeAll({ publicDir: PUB, dist, log: () => {} })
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
let tool
before(async () => {
  await new Promise((r) => cdn.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  const all = [...(await import('../../api/_basketball-lists.js')).tools, ...(await import('../../api/_fantasy.js')).tools, ...(await import('../../api/_bcoaching.js')).tools]
  tool = (name) => all.find((t) => t.name === name)
})
after(() => { cdn.close(); rmSync(dist, { recursive: true, force: true }) })

// one function of the page, lifted out with what it calls (the page itself needs a browser)
function pageFn(name, deps = []) {
  const grab = (n) => {
    const start = PAGE.indexOf(`function ${n}(`)
    assert.ok(start >= 0, `the page has no ${n}()`)
    return PAGE.slice(start, PAGE.indexOf('\n}\n', start) + 2)
  }
  return new Function(`${deps.map(grab).join('\n')}\n${grab(name)}\nreturn ${name};`)()
}

// ---- B49 ----------------------------------------------------------------------------------------------------------
test('B49: the page prints a trend percentile as the bars do, 1st to 99th, never "100th" or "0th"', () => {
  const pctShown = pageFn('pctShown', ['ordinal'])
  assert.equal(pctShown(99.75), '99th')
  assert.equal(pctShown(100), '99th')
  assert.equal(pctShown(0.25), '1st')
  assert.equal(pctShown(2), '2nd')
  assert.equal(pctShown(23), '23rd')
  // and nothing on the page prints a raw trend percentile with a bare "th" any more
  assert.doesNotMatch(PAGE, /Math\.round\(p\.(pct|v)\)\+'th/)
})

test('B49: nba_player_career never says "100th" (Michael Jordan 1995-96 to 1997-98, Stephen Curry 2015-16)', async () => {
  for (const player of ['Michael Jordan', 'Stephen Curry']) {
    const r = await tool('nba_player_career').run({ player })
    const pts = JSON.stringify(r.structured)
    const pcts = [...pts.matchAll(/"bpm_position_percentile":(\d+)/g)].map((m) => +m[1])
    assert.ok(pcts.length > 5, `${player}: ${pcts.length} seasons with a position percentile`)
    assert.ok(Math.max(...pcts) <= 99 && Math.min(...pcts) >= 1, `${player}: ${Math.min(...pcts)}..${Math.max(...pcts)}`)
    assert.doesNotMatch(r.text, /\b100th\b|\b0th\b/, player)
  }
})

// ---- B50 ----------------------------------------------------------------------------------------------------------
test('B50: nba_lineups sorted by minutes says "sorted by minutes", and the other sorts still say which net', async () => {
  const run = (sort) => tool('nba_lineups').run({ team: 'SAS', season: '2025-26', sort })
  const byMin = await run('minutes')
  assert.match(byMin.text, /sorted by minutes\./)
  assert.doesNotMatch(byMin.text, /minutes net/)
  const mins = byMin.structured.units.map((u) => u.min)
  assert.deepEqual(mins, mins.slice().sort((a, b) => b - a))
  assert.match((await run('raw')).text, /sorted by raw net\./)
  assert.match((await run('sample_adjusted')).text, /sorted by sample-adjusted net\./)
  assert.match((await run('luck_adjusted')).text, /sorted by luck-adjusted net\./)
})

// ---- B75 ----------------------------------------------------------------------------------------------------------
// A season's rotation counts only the games ESPN's play-by-play covers, and nothing said so: Steve Kerr's 2015-16 read
// "51 games" (of 82) and Stephen Curry's "over 49 games".
test('B75: the coach profile says how many of his games the rotation covers, and only when it is short', async () => {
  const run = (season) => tool('nba_get_coach_profile').run({ coach: 'Steve Kerr', group: 'rotation', season })
  const short = await run('2015-16')
  assert.match(short.text, /2015-16 GSW, 51 of his 82 regular-season games \(ESPN's play-by-play does not cover the other 31, so they have no rotation data\):/)
  assert.equal(short.structured.rotation.regular_season_games, 82)
  assert.equal(short.structured.rotation.games_without_play_by_play, 31)
  const full = await run('2016-17')
  assert.match(full.text, /2016-17 GSW, 82 games:/)
  assert.doesNotMatch(full.text, /play-by-play does not cover/)
  assert.equal(full.structured.rotation.games_without_play_by_play, 0)
})

test('B75: a player\'s rotation view says the same', async () => {
  const run = (season) => tool('nba_player_splits').run({ player: 'Stephen Curry', season, view: 'rotation' })
  const short = await run('2015-16')
  assert.match(short.text, /over \d+ games \(\d+ starts\), of the 51 of Steve Kerr's 82 regular-season games that ESPN's play-by-play covers \(the other 31 have no rotation data\)\./)
  assert.equal(short.structured.rotation.coach_games, 82)
  assert.equal(short.structured.rotation.coach_games_with_play_by_play, 51)
  const full = await run('2016-17')
  assert.doesNotMatch(full.text, /play-by-play covers/)
})
