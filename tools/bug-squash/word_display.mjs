// B147: a stat the page shows as a tier word (Self-creation, unit "word") read "—" on nba_leaderboard,
// in its rows, in its extra columns and in a settling row's actual. display() turns a word stat's league
// percentile into its word, and the board passed it no percentile. The word is the player card's:
// elite 82+, high 62+, avg 40+, low below 40, from the league percentile stored beside the value.
//
//   node --test tools/bug-squash/word_display.mjs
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
const html = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')
const files = JSON.parse(JSON.stringify(buildSavantApi({ data: readSavantDataForChecks(PUB), html, valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const dist = mkdtempSync(path.join(os.tmpdir(), 'bug-squash-b147-'))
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
  const all = (await import('../../api/_basketball-lists.js')).tools
  tool = (name) => all.find((t) => t.name === name)
})
after(() => { cdn.close(); rmSync(dist, { recursive: true, force: true }) })

const tier = (p) => (p >= 82 ? 'elite' : p >= 62 ? 'high' : p >= 40 ? 'avg' : 'low')
const WORDS = new Set(['elite', 'high', 'avg', 'low'])
const word = files.meta.metrics.filter((m) => m.unit === 'word')
// the league percentile the season file stores beside each value, as the card reads it
const stored = (season, id, key, settled) => {
  const s = files.seasons[season]
  const r = s && s.players.find((x) => String(x.id) === String(id))
  if (!r) return null
  const c = settled && r.settle && r.settle[key] ? r.settle[key] : r.m[key]
  return c ? c[1] : null
}

test('B147: some stat is a word stat, so the tests below test something', () => {
  assert.ok(word.length >= 1, 'no metric has unit "word"')
  assert.ok(word.some((m) => m.key === 'selfcr'))
})

for (const m of word) {
  test(`B147: nba_leaderboard by ${m.label} prints each row's tier word, the card's`, async () => {
    for (const season of [files.meta.latestSeason, '2024-25']) {
      for (const estimate of ['settled', 'raw']) {
        const r = await tool('nba_leaderboard').run({ stat: m.key, season, estimate, top: 100 })
        const rows = r.structured.players
        assert.ok(rows.length >= 25, `${season}: ${rows.length} rows`)
        if (process.env.B147_SHOW) console.log(season, estimate, rows.length, rows.slice(0, 3).map((x) => `${x.name} ${x.value} ${x.display}`).join('; '))
        for (const x of rows) {
          assert.ok(WORDS.has(x.display), `${season} ${x.name}: "${x.display}"`)
          const lg = stored(season, x.id, m.key, estimate === 'settled' && season === files.meta.latestSeason)
          assert.equal(x.display, tier(lg), `${season} ${x.name}: ${x.display} against the stored ${lg}`)
          if (x.still_settling) assert.ok(WORDS.has(x.still_settling.display), `${x.name} actual "${x.still_settling.display}"`)
        }
        assert.doesNotMatch(r.text, new RegExp(`${m.label}[^\\n]*—`), `${season}: the text has a "—"`)
      }
    }
  })

  test(`B147: ${m.label} as an extra column prints the word too`, async () => {
    const r = await tool('nba_leaderboard').run({ stat: 'pts', columns: [m.key], top: 50 })
    const cols = r.structured.players.flatMap((x) => (x.columns || []).filter((c) => c.key === m.key).map((c) => [x, c]))
    assert.ok(cols.filter(([, c]) => c.value != null).length >= 25, `${cols.length} columns`)
    if (process.env.B147_SHOW) console.log('columns', cols.length, cols.slice(0, 3).map(([x, c]) => `${x.name} ${c.value} ${c.display}`).join('; '))
    for (const [x, c] of cols) {
      if (c.value == null) { assert.equal(c.display, '—'); continue }
      assert.ok(WORDS.has(c.display), `${x.name}: "${c.display}"`)
      assert.equal(c.display, tier(stored(files.meta.latestSeason, x.id, m.key, true)), x.name)
    }
  })
}
