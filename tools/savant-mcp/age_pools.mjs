// tools/savant-mcp/age_pools.mjs — why a same-age percentile is missing, said truthfully (B89).
//
//   node --test tools/savant-mcp/age_pools.mjs      (part of npm run check:bug-squash)
//
// Until Dec 2026 nba_get_player_profile said "too few qualified player-seasons at his age" whenever
// it had no same-age percentile, including when the pools had simply failed to load, and
// nba_leaderboard said "a null percentile means the pool is too small". Both now tell a pool that
// could not be loaded from a pool that is too small (and, for the profile, an age not known).
// Offline: the files come from a local server over the repo's own public/ and the API build, so the
// site's bot gate does not matter. Any path in FAIL answers 500.
import { after, before, beforeEach, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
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
let profile, leaderboard, clearCache
before(async () => {
  await new Promise((resolve) => cdn.listen(0, '127.0.0.1', resolve))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  const { tools } = await import('../../api/_basketball.js')
  profile = tools.find((t) => t.name === 'nba_get_player_profile')
  leaderboard = (await import('../../api/_basketball-lists.js')).tools.find((t) => t.name === 'nba_leaderboard')
  ;({ clearCache } = await import('../../api/_core.js'))
})
beforeEach(() => { FAIL.clear(); clearCache() })
after(() => { cdn.close(); rmSync(dist, { recursive: true, force: true }) })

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
  // a 19-year-old big: 25 such player-seasons since 1996-97, under the 50 a position pool needs
  const index = JSON.parse(readFileSync(path.join(PUB, 'savant-ext/age/index.json'), 'utf8'))
  assert.ok(index.ages['19'].Big < index.min_age_pos)
  const { data } = JSON.parse(readFileSync(path.join(PUB, 'savant-data.json'), 'utf8'))
  const { wholeAge } = await import('../../api/_basketball-ext.js')
  let pick = null
  for (const [season, b] of Object.entries(data)) {
    if (season < '1996-97' || pick) continue
    const r = b.players.find((p) => p.pos === 'Big' && p.qualified && wholeAge(p, season) === 19)
    if (r) pick = { player: String(r.id), season }
  }
  assert.ok(pick, 'no 19-year-old big in the archive')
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

  FAIL.clear(); clearCache()
  s = (await leaderboard.run(args)).structured
  const ages = [...new Set(s.players.filter((p) => p.pool).map((p) => p.pool.match(/vs\. (\d+)-year-olds/)[1]))]
  assert.ok(ages.length, 'no row with a pool')
  assert.ok(!s.notes.some((n) => /could not be loaded/.test(n)))

  FAIL.add(`/savant-ext/age/${ages[0]}.json`); clearCache()
  s = (await leaderboard.run(args)).structured
  assert.ok(s.notes.some((n) => n.includes(`except at age ${ages[0]}, whose pool could not be loaded`)), s.notes.join('\n'))
})
