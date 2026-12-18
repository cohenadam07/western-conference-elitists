// WCE Lab rolling charts: the per-game files and the window arithmetic.
//
//   npm run check:lab   (runs this file too)
//
// On the real production path: the connector's NBA files and the Lab's files are written as the
// build writes them (writeAll), then writeLabGames downloads the Data Room's published
// nba.player_games seasons (or reads them from LAB_ROLL_CACHE) and writes the rolling files. Then
//   1. every season is published, matches the catalog's row count, and every player's games and
//      minutes equal NBA Savant's season line (the build's own check, run again here)
//   2. totals: every box-score column summed over the packed file equals the raw table
//   3. a second calculation: a plain loop, written apart from src/lab/roll.js, works out every
//      window for every player in two seasons, four window kinds and several stats: equal
//   4. his level over the season equals the NBA Savant card's TS%, FT% and Game Score
//   5. hand-checked windows, worked from the raw rows of the finished 2025-26 season
//   6. failure cases: a download that fails, bytes that do not match the checksum, a blank cell
//      or a season that does not match the page are skipped, never written, and never throw

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { cpSync, existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { writeAll } from '../../scripts/lib/savant-api.mjs'
import { checkAgainstSeason, fetchPublished, packRollSeason, writeLabGames } from '../../scripts/lib/lab-games.mjs'
import { ROLL_STATS, baseline, dayNum, gameScore, hotCold, leagueLine, peaks, rollWindows, unpack } from '../../src/lab/roll.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const J = (f) => { const b = readFileSync(f); return JSON.parse((b[0] === 0x1f && b[1] === 0x8b ? gunzipSync(b) : b).toString('utf8')) }
const quiet = { log: () => {}, warn: () => {} }
const cacheDir = process.env.LAB_ROLL_CACHE || path.join(ROOT, 'node_modules/.cache/wce-lab-roll')

const dist = mkdtempSync(path.join(tmpdir(), 'lab-roll-'))
writeAll({ publicDir: PUB, dist, ...quiet })
const catalog = J(path.join(PUB, 'dataroom/catalog.json.gz'))
const CAT = catalog.sports.nba.player_games.seasons
const warned = []
const result = await writeLabGames({ publicDir: PUB, dist, cacheDir, log: () => {}, warn: (m) => warned.push(m) })
const idx = result && result.nba
const rollFile = (s) => J(path.join(dist, 'lab-data/nba/roll', `${s}.json.gz`))
const labFile = (s) => J(path.join(dist, 'lab-data/nba/player', `${s}.json.gz`))
const raw = (s) => JSON.parse(gunzipSync(readFileSync(path.join(cacheDir, `${CAT[s].sha256}.json.gz`))).toString('utf8'))
const stat = (k) => ROLL_STATS.nba.find((x) => x.key === k)

test('every one of the newest ten seasons is published, and each matches the page', () => {
  assert.ok(idx, 'no rolling index written: ' + warned.join(' | '))
  const want = Object.keys(CAT).sort().reverse().slice(0, 10)
  assert.deepEqual(idx.seasons, want, warned.join(' | '))
  assert.deepEqual(idx.skipped, {})
  for (const s of want) {
    const pack = rollFile(s)
    assert.equal(pack.g.reduce((a, g) => a + g.length, 0), CAT[s].rows, s)
    const chk = checkAgainstSeason(pack, labFile(s))
    assert.ok(chk.ok, s + ': ' + chk.problems.join('; '))
    if (!pack.in_progress) assert.equal(chk.edge, 0, s)
  }
})

test('totals: every column summed over the packed file equals the raw table', () => {
  for (const s of [idx.seasons[0], '2025-26', '2019-20']) {
    const pack = rollFile(s), doc = raw(s)
    const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
    const C = Object.fromEntries(pack.cols.map((c, i) => [c, i]))
    for (const c of pack.cols.slice(4)) {
      const src = c === 'pm' ? 'plus_minus' : c
      const a = doc.rows.reduce((t, r) => t + r[I[src]], 0)
      const b = pack.g.reduce((t, g) => t + g.reduce((u, r) => u + r[C[c]], 0), 0)
      assert.ok(Math.abs(a - b) < (c === 'min' ? 1 : 1e-6), `${s} ${c}: ${a} vs ${b}`)
    }
    // every game in date order, the dates real
    for (const g of pack.g) for (let k = 1; k < g.length; k++) assert.ok(g[k][0] >= g[k - 1][0])
    assert.ok(pack.dates.every((d) => /^\d{4}-\d{2}-\d{2}$/.test(d)))
  }
})

// ---- the second calculation: plain loops over the raw table, by player and date -----------
function plainWindows(rows, I, key, by, n, per) {
  const out = []
  const S = (w, f) => w.reduce((a, r) => a + f(r), 0)
  const col = (r, c) => (c === 'pm' ? r[I.plus_minus] : c === 'reb' ? r[I.oreb] + r[I.dreb] : c === 'stocks' ? r[I.stl] + r[I.blk] : r[I[c]])
  const day = (r) => Math.round(Date.parse(r[I.date] + 'T00:00:00Z') / 86400000)
  for (let e = 0; e < rows.length; e++) {
    let w = null
    if (by === 'g') { if (e + 1 >= n) w = rows.slice(e + 1 - n, e + 1) }
    else if (by === 'days') { if (day(rows[e]) - day(rows[0]) >= n - 1) w = rows.slice(0, e + 1).filter((r) => day(r) > day(rows[e]) - n) }
    else {
      let t = 0
      for (let s = e; s >= 0; s--) { t += col(rows[s], by); if (t >= n - 1e-9) { w = rows.slice(s, e + 1); break } }
    }
    if (!w) continue
    let v
    const fga = S(w, (r) => r[I.fga]), fta = S(w, (r) => r[I.fta])
    if (key === 'ts') v = fga + 0.44 * fta > 0 ? (100 * S(w, (r) => r[I.pts])) / (2 * (fga + 0.44 * fta)) : null
    else if (key === 'fg3') { const a = S(w, (r) => r[I.fg3a]); v = a > 0 ? (100 * S(w, (r) => r[I.fg3m])) / a : null }
    else if (key === 'gmsc') v = S(w, (r) => r[I.pts] + 0.4 * r[I.fgm] - 0.7 * r[I.fga] - 0.4 * (r[I.fta] - r[I.ftm]) + 0.7 * r[I.oreb] + 0.3 * r[I.dreb] + r[I.stl] + 0.7 * r[I.ast] + 0.7 * r[I.blk] - 0.4 * r[I.pf] - r[I.tov]) / w.length
    else if (per === '36') { const m = S(w, (r) => r[I.min]); v = m > 0 ? (36 * S(w, (r) => col(r, key))) / m : null }
    else v = S(w, (r) => col(r, key)) / w.length
    if (v != null) out.push({ e, n: w.length, v })
  }
  return out
}

test('second calculation: every window of every player equals a plain loop over the raw rows', () => {
  let compared = 0
  for (const s of [idx.seasons[0], '2025-26']) {
    const pack = rollFile(s), doc = raw(s), games = unpack(pack)
    const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
    const by = new Map()
    for (const r of doc.rows) { const id = String(r[I.player_id]); if (!by.has(id)) by.set(id, []); by.get(id).push(r) }
    for (const rows of by.values()) rows.sort((a, b) => (a[I.date] < b[I.date] ? -1 : a[I.date] > b[I.date] ? 1 : String(a[I.game_id]).localeCompare(String(b[I.game_id]))))
    const cases = [['pts', 'g', 10, 'g'], ['ts', 'fga', 100, 'g'], ['fg3', 'g', 15, 'g'], ['reb', 'min', 300, '36'], ['gmsc', 'days', 30, 'g'], ['stocks', 'g', 5, 'g'], ['pm', 'days', 14, 'g'], ['ast', 'fga', 200, '36']]
    pack.id.forEach((id, i) => {
      const rows = by.get(id)
      for (const [k, w, n, per] of cases) {
        const a = rollWindows(games[i], stat(k), { by: w, n }, per)
        const b = plainWindows(rows, I, k, w, n, per)
        assert.equal(a.length, b.length, `${s} ${pack.name[i]} ${k} ${w}${n}`)
        a.forEach((p, j) => {
          assert.equal(p.e, b[j].e); assert.equal(p.n, b[j].n)
          assert.ok(Math.abs(p.v - b[j].v) < 1e-9, `${s} ${pack.name[i]} ${k} ${w}${n} at ${p.e}: ${p.v} vs ${b[j].v}`)
          compared++
        })
      }
    })
  }
  assert.ok(compared > 100000, `only ${compared} windows compared`)
})

test("his level over a finished season equals the NBA Savant card's TS%, FT% and Game Score", () => {
  let n = 0
  for (const s of ['2025-26', '2022-23', '2017-18']) {
    const pack = rollFile(s), games = unpack(pack), L = labFile(s)
    const ix = new Map(pack.id.map((id, i) => [id, i]))
    L.id.forEach((id, i) => {
      const g = games[ix.get(String(id))]
      if (!L.q[i] || !g) return
      const ts = baseline(g, stat('ts'), 'g'), ft = baseline(g, stat('ft'), 'g'), gs = baseline(g, stat('gmsc'), 'g')
      if (L.v.ts && L.v.ts[i] != null) assert.ok(Math.abs(ts / 100 - L.v.ts[i]) <= 0.0006, `${s} ${L.name[i]} TS ${ts} vs ${L.v.ts[i]}`)
      if (L.v.ft && L.v.ft[i] != null && ft != null) assert.ok(Math.abs(ft - L.v.ft[i]) <= 0.06, `${s} ${L.name[i]} FT ${ft} vs ${L.v.ft[i]}`)
      if (L.v.gmsc && L.v.gmsc[i] != null) assert.ok(Math.abs(gs - L.v.gmsc[i]) <= 0.06, `${s} ${L.name[i]} GmSc ${gs} vs ${L.v.gmsc[i]}`)
      n++
    })
  }
  assert.ok(n > 600, `${n} qualified player-seasons`)
})

test('hand-checked windows, 2025-26 (worked by hand from the raw rows)', () => {
  const pack = rollFile('2025-26'), games = unpack(pack)
  const G = (name) => games[pack.name.indexOf(name)]
  const sga = G('Shai Gilgeous-Alexander')
  const w10 = rollWindows(sga, stat('pts'), { by: 'g', n: 10 }, 'g')
  // his last 10 games, Mar 21 to Apr 8 2026: 290 points
  assert.equal(w10[w10.length - 1].v, 29.0)
  assert.equal(sga[w10[w10.length - 1].s].date, '2026-03-21')
  // games 21 to 30, ending Christmas Day: 307 points
  assert.equal(w10.find((p) => p.e === 29).v, 30.7)
  assert.equal(sga[29].date, '2025-12-25')
  // Jokic, the fewest games holding his last 150 shots at season's end: 9 games, 157 FGA, TS 62.83%
  const jk = rollWindows(G('Nikola Jokić'), stat('ts'), { by: 'fga', n: 150 }, 'g').pop()
  assert.equal(jk.n, 9); assert.equal(jk.sums.fga, 157)
  assert.equal(jk.v.toFixed(2), '62.83')
  // Wembanyama, the last 30 days of his season: 13 games, 3.38 blocks a game, 16.2 rebounds per 36
  const wb = G('Victor Wembanyama')
  const b30 = rollWindows(wb, stat('blk'), { by: 'days', n: 30 }, 'g').pop()
  assert.equal(b30.n, 13); assert.equal(b30.v.toFixed(2), '3.38')
  assert.equal(rollWindows(wb, stat('reb'), { by: 'days', n: 30 }, '36').pop().v.toFixed(1), '16.2')
})

test('hot, cold and peaks: his own best and worst fifth; small windows never a peak', () => {
  const pts = Array.from({ length: 20 }, (_, i) => ({ v: i, low: false }))
  const hc = hotCold(pts, false)
  assert.ok(hc.hot(16) && hc.hot(19) && !hc.hot(15)); assert.ok(hc.cold(3) && !hc.cold(4))
  const hl = hotCold(pts, true)
  assert.ok(hl.hot(0) && hl.cold(19))
  assert.equal(hotCold(pts.slice(0, 9), false).hot, undefined)
  const pk = peaks([{ v: 50, low: true }, { v: 30, low: false }, { v: 10, low: false }], false)
  assert.equal(pk.best.v, 30); assert.equal(pk.worst.v, 10)
  assert.equal(peaks([{ v: 3, low: false }, { v: 1, low: false }], true).best.v, 1)
  // Game Score, by hand: 30 pts 11-20 FG, 6-7 FT, 2 OREB 5 DREB 3 STL 8 AST 1 BLK 2 PF 4 TOV
  assert.equal(+gameScore({ pts: 30, fgm: 11, fga: 20, fta: 7, ftm: 6, oreb: 2, dreb: 5, stl: 3, ast: 8, blk: 1, pf: 2, tov: 4 }).toFixed(2), 27.4)
  assert.equal(dayNum('2026-01-02') - dayNum('2025-12-31'), 2)
})

test('the league line: the whole league season to date, the same formula, and none for per-game counts', () => {
  const pack = rollFile('2025-26'), games = unpack(pack)
  const line = leagueLine(games, stat('ts'), 'g')
  const last = line[line.length - 1]
  const all = games.flat()
  const s = (c) => all.reduce((a, g) => a + g[c], 0)
  assert.ok(Math.abs(last.v - (100 * s('pts')) / (2 * (s('fga') + 0.44 * s('fta')))) < 1e-9)
  assert.equal(leagueLine(games, stat('pts'), 'g'), null)
  assert.ok(leagueLine(games, stat('pts'), '36'))
})

test('failure cases: no download, a wrong checksum, a blank cell or a mismatch is skipped, never thrown', async () => {
  const s = idx.seasons[1]
  const entry = CAT[s]
  // the download fails: nothing in a cold cache, so the season is skipped
  const cold = mkdtempSync(path.join(tmpdir(), 'lab-roll-cold-'))
  await assert.rejects(fetchPublished({ sport: 'nba', table: 'player_games', season: s, entry, cacheDir: cold, fetchImpl: async () => { throw new Error('offline') } }), /offline/)
  // bytes that do not match the catalog
  await assert.rejects(fetchPublished({ sport: 'nba', table: 'player_games', season: s, entry, cacheDir: cold, fetchImpl: async () => new Response(gzipSync(Buffer.from('{}'))) }), /checksum/)
  // a whole build with no network: written nothing, thrown nothing
  const d2 = mkdtempSync(path.join(tmpdir(), 'lab-roll-d2-'))
  cpSync(path.join(dist, 'lab-data'), path.join(d2, 'lab-data'), { recursive: true })
  rmSync(path.join(d2, 'lab-data/nba/roll'), { recursive: true, force: true })
  const w2 = []
  const r2 = await writeLabGames({ publicDir: PUB, dist: d2, cacheDir: cold, fetchImpl: async () => { throw new Error('offline') }, log: () => {}, warn: (m) => w2.push(m) })
  assert.deepEqual(r2, {})
  assert.ok(!existsSync(path.join(d2, 'lab-data/nba/roll')))
  assert.ok(w2.length >= 10 && w2.every((m) => /SKIPPED/.test(m)))
  // a blank box-score cell: the season is refused, not read as zero
  const doc = raw(s)
  const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
  const bad = { ...doc, rows: doc.rows.map((r, k) => (k === 5 ? Object.assign([...r], { [I.pts]: null }) : r)) }
  assert.throws(() => packRollSeason({ sport: 'nba', season: s, doc: bad, entry }), /blank pts/)
  assert.throws(() => packRollSeason({ sport: 'nba', season: s, doc: { ...doc, rows: doc.rows.slice(1) }, entry }), /rows, the catalog says/)
  // a season that does not match the page: one player's games off by one
  const L = labFile(s)
  const L2 = { ...L, gp: L.gp.map((g, i) => (i === 0 ? g + 1 : g)) }
  assert.equal(checkAgainstSeason(rollFile(s), L2).ok, false)
  // ... and a build that meets it skips that season only
  const d3 = mkdtempSync(path.join(tmpdir(), 'lab-roll-d3-'))
  cpSync(path.join(dist, 'lab-data'), path.join(d3, 'lab-data'), { recursive: true })
  rmSync(path.join(d3, 'lab-data/nba/roll'), { recursive: true, force: true })
  writeFileSync(path.join(d3, 'lab-data/nba/player', `${s}.json.gz`), gzipSync(Buffer.from(JSON.stringify(L2))))
  const r3 = await writeLabGames({ publicDir: PUB, dist: d3, cacheDir, log: () => {}, warn: () => {} })
  assert.ok(!r3.nba.seasons.includes(s) && r3.nba.skipped[s] && r3.nba.seasons.length === 9)
  assert.ok(!existsSync(path.join(d3, 'lab-data/nba/roll', `${s}.json.gz`)))
  for (const d of [cold, d2, d3]) rmSync(d, { recursive: true, force: true })
})

test.after(() => rmSync(dist, { recursive: true, force: true }))
