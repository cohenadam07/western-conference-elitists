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

test('B52: a five\'s names split back into five, a comma in a name or not, with their ids alongside in order', async () => {
  const { cbbTable, NAMES } = await import('../../api/_cbb.js')
  const seasons = idx.seasons.map((x) => x.season).filter((s) => s >= '2024-25')
  let units = 0, cardet = 0
  for (const s of seasons) {
    let teams = 0
    for (const t of read(`teams/${s}.json`).teams) {
      if (!existsSync(path.join(ROOT, 'public', 'cbb', 't', s, `${t.id}.json.gz`))) continue   // no team file: no units to read
      const roster = new Map(read(`t/${s}/${t.id}.json`).roster.map((r) => [String(r[0]), r[1]]))
      const u = await cbbTable({ table: 'units', season: s, team: t.id })
      const pi = u.cols.indexOf('players'), ii = u.cols.indexOf('player_ids')
      for (const r of u.rows) {
        const n = r[pi].split(NAMES), ids = r[ii].split(NAMES)
        assert.equal(n.length, 5, `${s} ${t.name}: "${r[pi]}"`)
        assert.deepEqual(ids.map((x) => roster.get(x)), n, `${s} ${t.name}: ids "${r[ii]}" are not "${r[pi]}", in order`)
        units++
        if (n.includes('Wesley Cardet, Jr.')) cardet++
      }
      teams++
    }
    assert.ok(teams > 300, `${s}: units read for ${teams} teams`)
  }
  assert.ok(units > 20000, `${units} units`)
  assert.ok(cardet >= 70, `Wesley Cardet, Jr. in ${cardet} of Providence's 2024-25 units`)   // 79 read as six players before
})
test('B80: a possession lists five, or is in a game whose lineups failed their check, and says so with the game\'s own flag', async () => {
  const { cbbTable, NAMES } = await import('../../api/_cbb.js')
  const flag = (s) => { const g = read(`games/${s}.json`); const gi = g.cols.indexOf('gid'), li = g.cols.indexOf('lineup_ok'); return new Map(g.rows.map((r) => [String(r[gi]), r[li]])) }
  // 2025-26 is finished: Colorado State (156) and Alabama (111) held short fives on Dec 18 2026 and will keep them.
  // 2026-27 teams that held them then (Providence 2507, Tulane 2655) are checked for the rule only, since a later
  // refresh may repair those games.
  for (const [s, team, mustHold] of [['2025-26', '156', true], ['2025-26', '111', true], ['2026-27', '2507', false], ['2026-27', '2655', false]]) {
    const games = flag(s)
    const p = await cbbTable({ table: 'possessions', season: s, team })
    const fi = p.cols.indexOf('five'), gi = p.cols.indexOf('gid'), li = p.cols.indexOf('lineup_ok')
    let short = 0
    for (const r of p.rows) {
      assert.equal(r[li], games.get(String(r[gi])), `${s} ${team} game ${r[gi]}: lineup_ok ${r[li]}, the game's is ${games.get(String(r[gi]))}`)
      const n = r[fi] ? r[fi].split(NAMES) : []
      if (n.length !== 5) { assert.equal(r[li], 0, `${s} ${team} game ${r[gi]}: ${n.length} names in a game whose lineups passed`); short++ }
    }
    if (mustHold) assert.ok(short > 0, `${s} ${team}: the short fives this test was written for are gone`)
  }
})
test('the Parquet build\'s checksum without a copy of the rows equals the checksum of the copy it used to make', async () => {
  // Dec 18 2026: a copy of every row (season prepended) and another of the read-back ran cbb.possessions' build out
  // of a 2 GB heap once it gained a column. The checksum is the published one (parquet.json.gz sha256): it must not move.
  const { checksum } = await import('../../pipeline/dataroom/parquet.mjs')
  const { cbbTable } = await import('../../api/_cbb.js')
  const p = await cbbTable({ table: 'possessions', season: '2025-26', team: '156' })
  const kinds = ['VARCHAR', ...p.cols.map((c, j) => (typeof p.rows[0][j] === 'number' ? (Number.isInteger(p.rows[0][j]) ? 'BIGINT' : 'DOUBLE') : 'VARCHAR'))]
  assert.equal(checksum(kinds, p.rows, { lead: '2025-26' }), checksum(kinds, p.rows.map((r) => ['2025-26', ...r])))
  const big = { toString: () => '7' }   // a Parquet BIGINT as DuckDB hands it back
  const conv = (v) => (v && typeof v === 'object' && typeof v.toString === 'function' && !Array.isArray(v) ? v.toString() : v)
  const got = [['2025-26', big, 'a; b', null, 1.5], ['2025-26', big, 'c', 2, null]]
  const k = ['VARCHAR', 'BIGINT', 'VARCHAR', 'BIGINT', 'DOUBLE']
  assert.equal(checksum(k, got, { conv }), checksum(k, got.map((r) => r.map(conv))))
  assert.equal(checksum(k, [[big, 'a; b', null, 1.5]], { lead: '2025-26', conv }), checksum(k, [['2025-26', '7', 'a; b', null, 1.5]]))
})
test('B57: a team\'s lineups say how much of its season they cover, counted again from the season\'s games file', async () => {
  // Until Dec 2026 nothing said so: Providence's 2024-25 lineups read as its season from 24 of its 32 D1 games, and
  // one team's from 8 of 31. The games file (lineup_ok, non_d1, ot) is a second source for the counts; the minutes
  // are the fives' seconds, garbage time out, which never exceed the tracked games' minutes.
  const { tools } = await import('../../api/_cbb.js')
  const run = tools.find((t) => t.name === 'cbb_lineups').run
  const page = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.equal((page.match(/'\+covTxt\+'/g) || []).length, 2, 'the page names the coverage on Most-used lineups and on With / Without')
  let n = 0, low = 1
  for (const s of idx.seasons.map((x) => x.season).filter((x) => x >= '2024-25')) {
    const g = read(`games/${s}.json`), c = Object.fromEntries(g.cols.map((k, i) => [k, i]))
    const by = new Map()
    for (const r of g.rows) {
      if (r[c.non_d1]) continue
      for (const t of [r[c.home], r[c.away]]) {
        const a = by.get(String(t)) || { games: 0, tracked: 0, min: 0 }
        a.games++; a.tracked += r[c.lineup_ok] ? 1 : 0; a.min += 40 + 5 * (r[c.ot] || 0); by.set(String(t), a)
      }
    }
    for (const t of read(`teams/${s}.json`).teams) {
      if (!existsSync(path.join(ROOT, 'public', 'cbb', 't', s, `${t.id}.json.gz`))) continue
      const out = await run({ team: t.id, season: s, size: 5 })
      const cv = out.structured.coverage, want = by.get(String(t.id))
      if (!want) continue                      // a team with no D1 game in the games file
      assert.ok(cv, `${s} ${t.name}: no coverage`)
      assert.deepEqual([cv.games, cv.d1_games, cv.d1_minutes], [want.tracked, want.games, want.min], `${s} ${t.name}`)
      assert.ok(cv.minutes <= 40.0001 * cv.games + 5 * 60 && cv.minutes <= cv.d1_minutes + 0.05, `${s} ${t.name}: ${cv.minutes} minutes from ${cv.games} games`)
      assert.match(out.text, new RegExp(`From ${cv.games} of ${cv.d1_games} D1 games`), `${s} ${t.name}: the text says it`)
      if (cv.share != null) low = Math.min(low, cv.share)
      n++
    }
  }
  assert.ok(n > 1000, `${n} team-seasons`)
  assert.ok(low < 0.3, `the lowest coverage, ${low}, is the one the bug was found with`)
})
test('a shortened name never keeps the comma before its suffix, on the three pages that shorten names', async () => {
  // Dec 2026: "Wesley Cardet, Jr." shortened to "Cardet," and Providence's units read "Joseph, Floyd, Cardet,, Pierre, ...".
  await import('../../public/savant-cbb.js')
  const M = globalThis.SavantCBB
  assert.equal(M.surname('Wesley Cardet, Jr.'), 'Cardet')
  assert.equal(M.surname('Patrick Ngongba II'), 'Ngongba')
  const u = M.unitNames(['Bensley Joseph', 'Corey Floyd Jr.', 'Wesley Cardet, Jr.', 'Jayden Pierre', 'Christ Essandoko'])
  assert.deepEqual(u, ['Joseph', 'Floyd', 'Cardet', 'Pierre', 'Essandoko'])
  for (const f of ['tools/savant-bcoaching/page-src/02-core.js', 'tools/savant-cbcoaching/page-src/02-core.js']) {
    const src = readFileSync(path.join(ROOT, f), 'utf8')
    const m = src.match(/const LAST_SUFFIX = [^\n]*?;\s*(?:\/\/[^\n]*\n\s*)*const last = n => \{.*?\};/)
    assert.ok(m, `${f}: the surname rule moved; point this check at it`)
    const last = new Function(`${m[0]}; return last`)()
    assert.equal(last('Wesley Cardet, Jr.'), 'Cardet', f)
    assert.equal(last('Jaren Jackson Jr.'), 'Jackson', f)
  }
})
