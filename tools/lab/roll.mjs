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
import { TRACK_COLS, addShots, addTracking, checkAgainstSeason, fetchPublished, packRollSeason, writeLabGames } from '../../scripts/lib/lab-games.mjs'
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
const SHOTS = catalog.sports.nba.shots.seasons
const rawShots = (s) => JSON.parse(gunzipSync(readFileSync(path.join(cacheDir, `${SHOTS[s].sha256}.json.gz`))).toString('utf8'))
// the shot chart summed per "player|game", written apart from lab-games.mjs
function shotSums(doc) {
  const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
  const out = new Map()
  for (const r of doc.rows) {
    const k = r[I.player_id] + '|' + r[I.game_id]
    const a = out.get(k) || { sh: 0, ra_a: 0, ra_m: 0, dist: 0, mr_a: 0, mr_m: 0 }
    a.sh += 1; a.dist += r[I.distance]
    if (r[I.zone] === 'Restricted Area') { a.ra_a += 1; a.ra_m += r[I.made] }
    if (r[I.zone] === 'Mid-Range') { a.mr_a += 1; a.mr_m += r[I.made] }
    out.set(k, a)
  }
  return out
}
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
    // the shot chart joined, and in a finished season agreeing with the box score on every game
    assert.ok(pack.cols.includes('sh'), `${s}: no shot chart (${idx.info[s].shotNote})`)
    if (!pack.in_progress) assert.equal(idx.info[s].shots.off, 0, s)
    else assert.ok(idx.info[s].shots.off <= CAT[s].rows * 0.01, s)
  }
})

test('totals: every column summed over the packed file equals the raw table', () => {
  for (const s of [idx.seasons[0], '2025-26', '2019-20']) {
    const pack = rollFile(s), doc = raw(s)
    const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
    const C = Object.fromEntries(pack.cols.map((c, i) => [c, i]))
    for (const c of pack.cols.slice(4)) {
      if (!(c in I) && !['pm', 'win'].includes(c)) continue   // shot-chart columns: below
      const val = (r) => (c === 'pm' ? r[I.plus_minus] : c === 'win' ? (r[I.result] === 'W' ? 1 : 0) : r[I[c]])
      const a = doc.rows.reduce((t, r) => t + (val(r) || 0), 0)
      const b = pack.g.reduce((t, g) => t + g.reduce((u, r) => u + (r[C[c]] || 0), 0), 0)
      assert.ok(Math.abs(a - b) < (['min', 'poss', 'usg'].includes(c) ? doc.rows.length * 0.006 : 1e-6), `${s} ${c}: ${a} vs ${b}`)
      // a blank stays blank: fouls drawn in the season in progress
      if (c === 'pfd') assert.equal(doc.rows.filter((r) => r[I.pfd] == null).length, pack.g.reduce((t, g) => t + g.filter((r) => r[C.pfd] == null).length, 0))
    }
    const sd = rawShots(s), SI = Object.fromEntries(sd.columns.map((c, i) => [c, i]))
    const tot = (c) => pack.g.reduce((t, g) => t + g.reduce((u, r) => u + (r[C[c]] || 0), 0), 0)
    assert.equal(tot('sh'), sd.rows.length, s)
    assert.equal(tot('ra_a'), sd.rows.filter((r) => r[SI.zone] === 'Restricted Area').length)
    assert.equal(tot('c3_m'), sd.rows.filter((r) => /Corner 3/.test(r[SI.zone]) && r[SI.made]).length)
    assert.ok(Math.abs(tot('dist') - sd.rows.reduce((t, r) => t + r[SI.distance], 0)) < pack.g.length * 0.1 + 1)
    // every game in date order, the dates real
    for (const g of pack.g) for (let k = 1; k < g.length; k++) assert.ok(g[k][0] >= g[k - 1][0])
    assert.ok(pack.dates.every((d) => /^\d{4}-\d{2}-\d{2}$/.test(d)))
  }
})

// ---- the second calculation: plain loops over the raw table, by player and date -----------
function plainWindows(rows, I, key, by, n, per, shots) {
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
    const sh = (r) => shots.get(r[I.player_id] + '|' + r[I.game_id]) || { sh: 0, ra_a: 0, ra_m: 0, dist: 0, mr_a: 0, mr_m: 0 }
    if (key === 'rim') { const a = S(w, (r) => sh(r).ra_a); v = a > 0 ? (100 * S(w, (r) => sh(r).ra_m)) / a : null }
    else if (key === 'dist') { const a = S(w, (r) => sh(r).sh); v = a > 0 ? S(w, (r) => sh(r).dist) / a : null }
    else if (key === 'usg') { const m = S(w, (r) => r[I.min]); v = m > 0 ? S(w, (r) => (r[I.usg] || 0) * r[I.min]) / m : null }
    else if (key === 'win') v = (100 * S(w, (r) => (r[I.result] === 'W' ? 1 : 0))) / w.length
    else if (key === 'fp') v = S(w, (r) => r[I.pts] + 0.5 * r[I.fg3m] + 1.25 * r[I.reb] + 1.5 * r[I.ast] + 2 * r[I.stl] + 2 * r[I.blk] - 0.5 * r[I.tov] + 1.5 * r[I.dd2] + 3 * r[I.td3]) / w.length
    else if (per === '100') { const p0 = S(w, (r) => r[I.poss]); v = p0 > 0 ? (100 * S(w, (r) => col(r, key))) / p0 : null }
    else if (key === 'ts') v = fga + 0.44 * fta > 0 ? (100 * S(w, (r) => r[I.pts])) / (2 * (fga + 0.44 * fta)) : null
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
    const shots = shotSums(rawShots(s))
    const cases = [['pts', 'g', 10, 'g'], ['ts', 'fga', 100, 'g'], ['fg3', 'g', 15, 'g'], ['reb', 'min', 300, '36'], ['gmsc', 'days', 30, 'g'], ['stocks', 'g', 5, 'g'], ['pm', 'days', 14, 'g'], ['ast', 'fga', 200, '36'],
      ['rim', 'g', 10, 'g'], ['dist', 'fga', 150, 'g'], ['usg', 'g', 10, 'g'], ['win', 'days', 30, 'g'], ['fp', 'g', 10, 'g'], ['pts', 'g', 10, '100']]
    // minutes, possessions and usage are kept to 2 decimals in the file, so those cases agree to rounding
    const tol = (k, per) => (k === 'usg' || per === '100' || per === '36' ? 0.05 : k === 'dist' ? 1e-6 : 1e-9)
    pack.id.forEach((id, i) => {
      const rows = by.get(id)
      for (const [k, w, n, per] of cases) {
        const a = rollWindows(games[i], stat(k), { by: w, n }, per)
        const b = plainWindows(rows, I, k, w, n, per, shots)
        assert.equal(a.length, b.length, `${s} ${pack.name[i]} ${k} ${w}${n}`)
        a.forEach((p, j) => {
          assert.equal(p.e, b[j].e); assert.equal(p.n, b[j].n)
          assert.ok(Math.abs(p.v - b[j].v) < tol(k, per), `${s} ${pack.name[i]} ${k} ${w}${n} ${per} at ${p.e}: ${p.v} vs ${b[j].v}`)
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
  // Giannis Antetokounmpo's last 10 games (Jan 15 to Mar 15 2026), from the shot chart: 76 of 104
  // at the rim (73.1%), 154 shots averaging 5.44 feet; usage 37.1, 41.7 points per 100, 3 wins
  const ga = G('Giannis Antetokounmpo')
  const rim = rollWindows(ga, stat('rim'), { by: 'g', n: 10 }, 'g').pop()
  assert.equal(rim.sums.ra_m, 76); assert.equal(rim.sums.ra_a, 104); assert.equal(rim.v.toFixed(1), '73.1')
  const ds = rollWindows(ga, stat('dist'), { by: 'g', n: 10 }, 'g').pop()
  assert.equal(ds.sums.sh, 154); assert.equal(ds.v.toFixed(2), '5.44')
  assert.equal(rollWindows(ga, stat('usg'), { by: 'g', n: 10 }, 'g').pop().v.toFixed(1), '37.1')
  assert.equal(rollWindows(ga, stat('pts'), { by: 'g', n: 10 }, '100').pop().v.toFixed(1), '41.7')
  assert.equal(rollWindows(ga, stat('win'), { by: 'g', n: 10 }, 'g').pop().v, 30)
  // Stephen Curry's last 10 games: 36.4 DraftKings points a game
  assert.equal(rollWindows(G('Stephen Curry'), stat('fp'), { by: 'g', n: 10 }, 'g').pop().v.toFixed(1), '36.4')
})

test('a column a season does not record is never read as zero', () => {
  const cur = unpack(rollFile(idx.seasons[0]))
  const some = cur.find((g) => g.length > 10)
  // fouls drawn are blank in the season in progress: no windows, no level
  assert.equal(rollWindows(some, stat('pfd'), { by: 'g', n: 5 }, 'g').length, 0)
  // assisted makes are recorded only in the season in progress
  const old = unpack(rollFile('2025-26')).find((g) => g.length > 10)
  assert.equal(rollWindows(old, stat('astd'), { by: 'g', n: 5 }, 'g').length, 0)
  assert.ok(rollWindows(some, stat('astd'), { by: 'g', n: 5 }, 'g').length > 0)
  // and a season without its shot chart has no shot-chart windows
  const noShots = unpack({ ...rollFile('2025-26'), cols: rollFile('2025-26').cols.slice(0, 27), g: rollFile('2025-26').g.map((g) => g.map((r) => r.slice(0, 27))) })
  assert.equal(rollWindows(noShots.find((g) => g.length > 10), stat('rim'), { by: 'g', n: 5 }, 'g').length, 0)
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
  // a finished season's shot chart that disagrees with its box score by one shot is refused
  const sd = rawShots('2025-26')
  const pk = packRollSeason({ sport: 'nba', season: '2025-26', doc: raw('2025-26'), entry: CAT['2025-26'] })
  assert.ok(addShots(pk, sd, { inProgress: false }).cols.includes('sh'))
  assert.throws(() => addShots(pk, { ...sd, rows: sd.rows.slice(1) }, { inProgress: false }), /shot chart/)
  // a shot from a game the box score does not have is refused even in a season in progress
  const SI = Object.fromEntries(sd.columns.map((c, i) => [c, i]))
  const stray = Object.assign([...sd.rows[0]], { [SI.game_id]: 'nope' })
  assert.throws(() => addShots(pk, { ...sd, rows: [...sd.rows, stray] }, { inProgress: true }), /not in the box score/)
  for (const d of [cold, d2, d3]) rmSync(d, { recursive: true, force: true })
})

test.after(() => rmSync(dist, { recursive: true, force: true }))

test('tracking games: joined by player and game; a game without a row, or after the date, is blank, never zero', () => {
  const pack = {
    season: '2026-27', cols: ['d', 't', 'o', 'h', 'min'], dates: ['2026-12-01', '2026-12-02', '2026-12-03'], teams: ['AAA', 'BBB'],
    id: ['1', '2'], name: ['A', 'B'],
    g: [[[0, 0, 1, 1, 30], [1, 0, 1, 0, 20]], [[0, 1, 0, 0, 10], [2, 1, 0, 1, 5]]],
    _gid: [['g1', 'g2'], ['g1', 'g3']],
  }
  const row = (gid, date, pid, v) => [gid, date, pid, 'x', 'AAA', 'BBB', ...TRACK_COLS.map((c) => (c === 'deflections' ? v : 1))]
  const doc = (rows) => ({ schema: 1, table: 'tracking_games', season: '2026-27', through: '2026-12-02',
    columns: ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', ...TRACK_COLS], rows })
  const ok = addTracking(pack, doc([row('g1', '2026-12-01', 1, 3), row('g2', '2026-12-02', 1, null), row('g1', '2026-12-01', 2, 0)]))
  const C = Object.fromEntries(ok.cols.map((c, i) => [c, i]))
  assert.equal(ok.tracking.missing, 0)
  assert.equal(ok.g[0][0][C.deflections], 3)
  assert.equal(ok.g[0][1][C.deflections], null, 'a blank cell stays blank')
  assert.equal(ok.g[1][0][C.deflections], 0, 'a real zero stays zero')
  assert.equal(ok.g[1][1][C.deflections], null, 'a game after the tracking date is blank')
  // windows: the blank game is skipped, so with one tracked game there is no 2-game window yet
  const games = unpack({ ...ok, g: ok.g })
  const w = rollWindows(games[0], stat('deflect'), { by: 'g', n: 2 }, 'g')
  assert.equal(w.length, 0)
  assert.equal(rollWindows(games[0], stat('deflect'), { by: 'g', n: 1 }, 'g').map((p) => p.v).join(), '3')
  // a player-game through the date with no row: over 2% of them and the season ships without tracking
  assert.throws(() => addTracking(pack, doc([row('g1', '2026-12-01', 1, 3), row('g1', '2026-12-01', 2, 0)])), /1 of 3 player-games/)
  // a tracking row with no player-game, or two rows for one game, is refused
  assert.throws(() => addTracking(pack, doc([row('g1', '2026-12-01', 1, 3), row('g2', '2026-12-02', 1, 1), row('g1', '2026-12-01', 2, 0), row('g1', '2026-12-01', 3, 0)])), /not in the box score/)
  assert.throws(() => addTracking(pack, doc([row('g1', '2026-12-01', 1, 3), row('g1', '2026-12-01', 1, 3)])), /two tracking rows/)
  // every tracking stat names the columns it reads, and each is a bundle column or derived from one
  for (const st of ROLL_STATS.nba.filter((x) => x.track)) for (const c of st.needs) assert.ok(TRACK_COLS.includes(c), `${st.key} needs ${c}`)
})

// ---- NBA tracking and hustle, 2026-27 (the Mac's game-by-game table, nba.tracking_games) --------------
const TRK = (() => {
  const e = ((catalog.sports.nba.tracking_games || {}).seasons || {})['2026-27']
  const p = e ? path.join(cacheDir, `${e.sha256}.json.gz`) : path.join(ROOT, '.lab-preview', 'nba-tracking_games-2026-27.json.gz')
  return existsSync(p) ? J(p) : null
})()
const noTrk = !TRK && 'no tracking table for 2026-27 yet'

test('tracking: published for 2026-27, every column summed over the packed file equals the table', { skip: noTrk }, () => {
  const info = idx.info['2026-27']
  assert.ok(info.tracking && info.tracking.through === TRK.through, 'the index names the tracking date')
  assert.equal(info.tracking.missing, 0)
  assert.ok(TRK.checked && TRK.checked.ok && TRK.checked.off === 0, 'the Mac check against NBA.com season totals passed')
  const pack = rollFile('2026-27'), C = Object.fromEntries(pack.cols.map((c, i) => [c, i]))
  const I = Object.fromEntries(TRK.columns.map((c, i) => [c, i]))
  for (const c of TRACK_COLS) {
    const a = pack.g.flat().reduce((x, r) => x + (r[C[c]] || 0), 0)
    const b = TRK.rows.reduce((x, r) => x + (+r[I[c]] || 0), 0)
    // the packed file keeps 2 decimals (feet, minutes of possession): at most 0.005 a row apart
    assert.ok(Math.abs(a - b) <= 0.005 * TRK.rows.length, `${c}: ${a} vs ${b}`)
    if (!['feet', 'poss_min', 'touch_sec', 'dribbles', 'miles_off', 'miles_def', 'speed', 'speed_off', 'speed_def'].includes(c)) assert.equal(a, b, `${c} is a count: exact`)
  }
  // rows with tracking = table rows; games after the tracking date are blank
  const withT = pack.g.flat().filter((r) => TRACK_COLS.some((c) => r[C[c]] != null)).length
  assert.equal(withT, TRK.rows.filter((r) => TRACK_COLS.some((c) => r[I[c]] != null)).length)
  assert.ok(pack.g.flat().filter((r) => pack.dates[r[C.d]] > TRK.through).every((r) => TRACK_COLS.every((c) => r[C[c]] == null)))
})

test('tracking: second calculation, every window of every player against a plain loop over the two raw tables', { skip: noTrk }, () => {
  const pack = rollFile('2026-27'), doc = raw('2026-27'), games = unpack(pack)
  const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
  const K = Object.fromEntries(TRK.columns.map((c, i) => [c, i]))
  const tr = new Map(TRK.rows.map((r) => [r[K.player_id] + '|' + r[K.game_id], r]))
  const by = new Map()
  for (const r of doc.rows) { const id = String(r[I.player_id]); if (!by.has(id)) by.set(id, []); by.get(id).push(r) }
  for (const rows of by.values()) rows.sort((a, b) => (a[I.date] < b[I.date] ? -1 : a[I.date] > b[I.date] ? 1 : String(a[I.game_id]).localeCompare(String(b[I.game_id]))))
  const v = (t, c) => (t == null || t[K[c]] == null ? null : +t[K[c]])
  const F = {
    drfg: [['drive_fgm', 'drive_fga'], (s) => (s.drive_fga > 0 ? (100 * s.drive_fgm) / s.drive_fga : null)],
    sectouch: [['touch_sec', 'touches'], (s) => (s.touches > 0 ? s.touch_sec / s.touches : null)],
    mph: [['feet'], (s) => (s.min > 0 ? s.feet / 5280 / (s.min / 60) : null)],
    deflect: [['deflections'], (s, n, per) => (per === '36' ? (s.min > 0 ? (s.deflections * 36) / s.min : null) : s.deflections / n)],
    rebchp: [['reb_ch'], (s) => (s.reb_ch > 0 ? (100 * s.reb) / s.reb_ch : null)],
    potast: [['pot_ast'], (s, n) => s.pot_ast / n],
    rimdfg: [['rim_dfga', 'rim_dfgm'], (s) => (s.rim_dfga > 0 ? (100 * s.rim_dfgm) / s.rim_dfga : null)],
  }
  const cases = [['drfg', 'g', 10, 'g'], ['sectouch', 'g', 5, 'g'], ['mph', 'g', 10, 'g'], ['deflect', 'g', 10, '36'], ['rebchp', 'days', 14, 'g'], ['potast', 'g', 15, 'g'], ['rimdfg', 'g', 10, 'g']]
  let compared = 0
  pack.id.forEach((id, i) => {
    const all = by.get(id)
    for (const [k, w, n, per] of cases) {
      const [cols, f] = F[k]
      // games NBA.com did not track for these columns are skipped; e counts in his full game list
      const orig = [], rows = []
      all.forEach((r, j) => { const t = tr.get(id + '|' + r[I.game_id]); if (!cols.some((c) => v(t, c) == null)) { orig.push(j); rows.push(r) } })
      const a = rollWindows(games[i], stat(k), { by: w, n }, per)
      const b = []
      const day = (r) => dayNum(r[I.date])
      for (let e = 0; e < rows.length; e++) {
        let s0
        if (w === 'g') { s0 = e - n + 1; if (s0 < 0) continue } else {
          if (day(rows[e]) - day(rows[0]) < n - 1) continue
          s0 = rows.findIndex((r) => day(r) > day(rows[e]) - n)
        }
        const win = rows.slice(s0, e + 1)
        const ts = win.map((r) => tr.get(id + '|' + r[I.game_id]))
        const s = { min: 0, reb: 0 }
        for (const c of cols) s[c] = ts.reduce((x, t) => x + v(t, c), 0)
        for (const r of win) { s.min += r[I.min]; s.reb += r[I.reb] }
        const val = f(s, win.length, per)
        if (val == null) continue
        b.push({ e: orig[e], n: win.length, v: val })
      }
      assert.equal(a.length, b.length, `${pack.name[i]} ${k} ${w}${n}`)
      a.forEach((p, j) => {
        assert.equal(p.e, b[j].e); assert.equal(p.n, b[j].n)
        const tol = k === 'mph' || per === '36' ? 0.01 : 1e-6
        assert.ok(Math.abs(p.v - b[j].v) < tol, `${pack.name[i]} ${k} at ${p.e}: ${p.v} vs ${b[j].v}`)
        compared++
      })
    }
  })
  assert.ok(compared > 20000, `only ${compared} windows compared`)
})

// The Mac holds back days NBA.com is still correcting (tracking_games.py), so the table can end before Dec 16 for a while
// (Dec 22 2026: it went from Dec 20 back to Dec 14, and these windows were other games). They are checked only when the table has all their games (B424).
test('tracking: hand-checked windows, last 10 games through Dec 16 2026 (worked from the raw rows)', { skip: noTrk }, (t) => {
  const pack = rollFile('2026-27'), games = unpack(pack)
  if (pack.tracking.through < '2026-12-16') return t.skip(`the tracking table ends ${pack.tracking.through}: later days are held back until NBA.com's totals agree`)
  const last10 = (name, k, per = 'g') => {
    const i = pack.name.indexOf(name)
    const gs = games[i].filter((g) => g.date <= '2026-12-16')
    const p = rollWindows(gs, stat(k), { by: 'g', n: 10 }, per)
    return p[p.length - 1]
  }
  // Shai Gilgeous-Alexander, Nov 20 to Dec 16: 210 drives, 52 of 105 on them, 111 potential assists
  assert.equal(last10('Shai Gilgeous-Alexander', 'drives').v, 21)
  assert.ok(Math.abs(last10('Shai Gilgeous-Alexander', 'drfg').v - 49.52) < 0.01)
  assert.ok(Math.abs(last10('Shai Gilgeous-Alexander', 'potast').v - 11.1) < 1e-9)
  // Victor Wembanyama: 22 of 55 allowed at the rim (40.0%), 3.65 deflections per 36
  assert.ok(Math.abs(last10('Victor Wembanyama', 'rimdfg').v - 40) < 1e-9)
  assert.ok(Math.abs(last10('Victor Wembanyama', 'deflect', '36').v - 3.653) < 0.001)
  // Nikola Jokić: 13.9 potential assists a game, 48 of 68 allowed at the rim
  assert.ok(Math.abs(last10('Nikola Jokić', 'potast').v - 13.9) < 1e-9)
  assert.ok(Math.abs(last10('Nikola Jokić', 'rimdfg').v - (100 * 48) / 68) < 1e-9)
  // Stephen Curry: 4.23 mph, 4.15 seconds a touch
  assert.ok(Math.abs(last10('Stephen Curry', 'mph').v - 4.234) < 0.001)
  assert.ok(Math.abs(last10('Stephen Curry', 'sectouch').v - 4.145) < 0.001)
})

test('tracking: a game NBA.com did not track is skipped (hand-checked, Nov 16 2026)', { skip: noTrk }, () => {
  const pack = rollFile('2026-27'), games = unpack(pack)
  // a game NBA.com did not track is skipped: Jokić's 10 tracked games through Nov 16 leave out Nov 7
  // (IND at DEN, no camera tracking for either team) and reach back to Oct 24: 56 drives, 5.6 a game
  {
    const i = pack.name.indexOf('Nikola Jokić')
    const p = rollWindows(games[i].filter((g) => g.date <= '2026-11-16'), stat('drives'), { by: 'g', n: 10 }, 'g').pop()
    assert.equal(p.v, 5.6)
    assert.equal(games[i][p.s].date, '2026-10-24')
  }
})
