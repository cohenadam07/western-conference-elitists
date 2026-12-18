// B52 and B80 (Dec 2026): the name lists of CBB Savant's lineup tables, as the connector and the Data Room serve them
// (api/_cbb.js cbbTable). Fail on the code before the fix: a name with its own comma ("Wesley Cardet, Jr.") split one
// five into six, and a possession could list three or four players with nothing to say why. Offline: the committed
// files under public/cbb, served to the loader the way the site serves them.
//
//   node --test tools/bug-squash/cbb_lists.mjs
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public', 'cbb', p + '.gz'))).toString('utf8'))
const idx = read('index.json')
let server
before(async () => {
  server = http.createServer((req, res) => {
    const f = path.join(ROOT, 'public', decodeURIComponent(req.url.split('?')[0]) + '.gz')
    if (!existsSync(f)) { res.writeHead(404); res.end(); return }
    res.writeHead(200, { 'content-type': 'application/json' })
    res.end(gunzipSync(readFileSync(f)))
  })
  await new Promise((r) => server.listen(0, r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  process.env.VERCEL_URL = ''
})
after(() => server.close())

test('B52: a five\'s names split back into five, a comma in a name or not, with their ids alongside', async () => {
  const { cbbTable, NAMES } = await import('../../api/_cbb.js')
  const seasons = idx.seasons.map((x) => x.season).filter((s) => s >= '2024-25')
  let units = 0, cardet = 0
  for (const s of seasons) {
    for (const t of read(`teams/${s}.json`).teams) {
      let u
      try { u = await cbbTable({ table: 'units', season: s, team: t.id }) } catch { continue }
      const pi = u.cols.indexOf('players'), ii = u.cols.indexOf('player_ids')
      for (const r of u.rows) {
        const n = r[pi].split(NAMES), ids = r[ii].split(NAMES)
        assert.equal(n.length, 5, `${s} ${t.name}: "${r[pi]}"`)
        assert.equal(ids.length, 5, `${s} ${t.name}: ids "${r[ii]}"`)
        units++
        if (n.includes('Wesley Cardet, Jr.')) cardet++
      }
    }
  }
  assert.ok(units > 20000, `${units} units`)
  assert.ok(cardet >= 70, `Wesley Cardet, Jr. in ${cardet} of Providence's 2024-25 units`)   // 79 read as six players before
})
test('B80: a possession lists five, or is in a game whose lineups failed their check, and says so', async () => {
  const { cbbTable, NAMES } = await import('../../api/_cbb.js')
  // the team-seasons that held a short five on Dec 18 2026 (Providence 2026-27, 2025-26 Colorado State and others)
  for (const [s, team] of [['2025-26', '156'], ['2025-26', '111'], ['2026-27', '2507'], ['2026-27', '2655']]) {
    const p = await cbbTable({ table: 'possessions', season: s, team })
    const fi = p.cols.indexOf('five'), ii = p.cols.indexOf('five_ids'), li = p.cols.indexOf('lineup_ok')
    let short = 0
    for (const r of p.rows) {
      const n = r[fi] ? r[fi].split(NAMES) : [], ids = r[ii] ? r[ii].split(NAMES) : []
      assert.equal(ids.length, n.length, `${s} ${team}`)
      assert.ok(r[li] === 0 || r[li] === 1, `${s} ${team} ${r[0]}: lineup_ok ${r[li]}`)
      if (n.length !== 5) { assert.equal(r[li], 0, `${s} ${team} game ${r[0]}: ${n.length} names in a game whose lineups passed`); short++ }
    }
    assert.ok(short > 0, `${s} ${team}: the short fives this test was written for are gone; pick another team-season`)
  }
})
