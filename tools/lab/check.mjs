// WCE Lab (/lab): its files and its arithmetic.
//
//   npm run check:lab
//
// The Lab shows numbers the Savant pages already publish and ranks them with the pages' rule.
// This proves both, on the real production path: it writes the connector's NBA files and the
// Lab's files exactly as the build does (writeAll → writeLabData), then
//   1. every value in a Lab season file equals the published value (savant-api and savant-ext)
//   2. every league and position percentile the Lab works out equals the published one, for
//      every player-season and stat on file (a second calculation by different code: the Lab
//      ranks raw value columns in src/lab/engine.js; savant-api.mjs ranks player rows)
//   3. hand-checked cases, three of them against Basketball Reference
//   4. a missing stat stays blank (never 0), presets name real stats, custom stats behave
//   5. the failure case: with no connector files the Lab is skipped, not half-written, and the
//      build is not failed
//   6. photos: each row's photo is the one its own Savant page shows (same source, same rule),
//      no photo where the page has none, and the page and the build read keys the same way

import vm from 'node:vm'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'
import '../../public/savant-cfb.js'
import { writeAll } from '../../scripts/lib/savant-api.mjs'
import { writeLabData } from '../../scripts/lib/lab-data.mjs'
import { decodeState, encodeState, endWords, evalFormula, faceOf, faceUrl as faceUrlClient, filterRows, listOrder, makeRanker, parseFormula, percentile } from '../../src/lab/engine.js'
import { faceUrl as faceUrlBuild } from '../../scripts/lib/lab-faces.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const J = (f) => { const b = readFileSync(f); return JSON.parse((b[0] === 0x1f && b[1] === 0x8b ? gunzipSync(b) : b).toString('utf8')) }
const quiet = { log: () => {}, warn: () => {} }

const dist = mkdtempSync(path.join(tmpdir(), 'lab-'))
// every connector section, as the deploy writes them (writeAll also writes the Lab once; the
// second call returns the index the tests read)
writeAll({ publicDir: PUB, dist, ...quiet })
const index = writeLabData({ publicDir: PUB, dist, ...quiet })
const LAB = path.join(dist, 'lab-data/nba')
const API = path.join(dist, 'savant-api/basketball/v1')
const meta = J(path.join(LAB, 'meta.json'))
const E = meta.entities.player
const season = (s) => J(path.join(LAB, `player/${s}.json.gz`))
const apiSeason = (s) => J(path.join(API, `seasons/${s}.json.gz`))

test('the index lists NBA, and every NBA season has a file', () => {
  assert.ok(index.sports.some((s) => s.sport === 'nba'))
  assert.ok(E.seasons.length >= 40, 'NBA Savant has 1979-80 on')
  for (const s of E.seasons) assert.ok(existsSync(path.join(LAB, `player/${s}.json.gz`)), s)
})

test('every value equals the published value, and every percentile equals the published percentile', () => {
  let values = 0
  let pcts = 0
  for (const s of E.seasons) {
    const d = season(s)
    const api = apiSeason(s)
    const R = makeRanker(d, E.stats, {})
    assert.equal(d.id.length, api.players.length, `${s}: row count`)
    api.players.forEach((p, i) => {
      assert.equal(d.id[i], String(p.id), `${s}: row order`)
      assert.equal(d.q[i], p.qualified ? 1 : 0, `${s} ${p.name}: qualified`)
      for (const [k, c] of Object.entries(p.m)) {
        if (!R.byKey.has(k)) continue
        assert.equal(d.v[k][i], c[0], `${s} ${p.name} ${k}: value`)
        assert.equal(R.pct(k, i, 'league'), c[1], `${s} ${p.name} ${k}: league percentile`)
        assert.equal(R.pct(k, i, 'pos'), c[2], `${s} ${p.name} ${k}: position percentile`)
        values++
        pcts += 2
      }
      if (p.sv) assert.equal(d.v.sv[i], p.sv[0], `${s} ${p.name}: Savant value`)
    })
  }
  assert.ok(values > 500000, `checked ${values} values`)
  assert.ok(pcts > 1000000, `checked ${pcts} percentiles`)
})

test('the October additions carry the savant-ext values, and withheld stats stay out', () => {
  let n = 0
  for (const s of E.seasons) {
    const f = path.join(PUB, 'savant-ext/s', `${s}.json`)
    if (!existsSync(f)) continue
    const x = J(f)
    const d = season(s)
    const keys = new Set(E.stats.map((m) => m.key))
    d.id.forEach((id, i) => {
      const r = x.players[id] && x.players[id].season
      if (!r) return
      x.keys.forEach((k, j) => {
        if (!keys.has(k) || !r[j] || r[j][0] == null) return
        if (x.withheld && x.withheld[k]) { assert.ok(!d.v[k], `${s} ${k} is withheld`); return }
        assert.equal(d.v[k][i] + 0, r[j][0] + 0, `${s} ${id} ${k}`) // + 0: JSON writes -0 as 0
        n++
      })
    })
  }
  assert.ok(n > 10000, `checked ${n} addition values`)
})

test('hand-checked cases (Basketball Reference agrees on the first three)', () => {
  const at = (s, name) => { const d = season(s); const i = d.name.indexOf(name); assert.ok(i >= 0, `${name} in ${s}`); return [d, i] }
  let [d, i] = at('2015-16', 'Stephen Curry')
  assert.equal(d.v.ts[i], 0.669) // BR: TS% .669
  assert.equal(d.v.tp3[i], 45.4) // BR: 3P% .454
  ;[d, i] = at('2021-22', 'Nikola Jokić')
  assert.equal(d.v.ts[i], 0.661) // BR: TS% .661
  ;[d, i] = at('1987-88', 'Michael Jordan')
  assert.equal(d.v.pts[i], 32.7) // NBA Savant card, points per 75
  assert.equal(d.q[i], 1)
  // Jordan's 1987-88 scoring tops the league that season
  const R = makeRanker(d, E.stats, {})
  assert.equal(R.pct('pts', i, 'league'), 99)
})

test('a stat a season never tracked is blank, never zero', () => {
  const d = season(E.seasons[E.seasons.length - 1]) // 1979-80
  for (const m of E.stats) {
    if (m.since <= d.season) continue
    const col = d.v[m.key]
    if (col) assert.ok(col.every((v) => v == null), `${m.key} has values before ${m.since}`)
  }
})

test('presets and chart starters name real stats', () => {
  const keys = new Set(E.stats.map((s) => s.key))
  for (const p of E.presets) for (const k of [p.rank, ...p.cols]) assert.ok(keys.has(k), `${p.name}: ${k}`)
  // Presets and every row name a position the page uses (four since NBA Savant 2.12.0).
  for (const p of E.presets) if (p.pos) assert.ok(E.positions.includes(p.pos), `${p.name}: ${p.pos}`)
  for (const s of E.seasons) { const d = season(s); for (const x of d.pos) assert.ok(x == null || E.positions.includes(x), `${s}: position ${x}`) }
  for (const c of E.charts) assert.ok(keys.has(c[0]) && keys.has(c[1]), c[2])
  assert.ok(keys.has(E.defaults.rank))
})

test('percentile: the pages\' midrank rule, held to 1..99, flipped when lower is better', () => {
  const pool = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
  assert.equal(percentile(10, pool, false), 95)
  assert.equal(percentile(1, pool, false), 5)
  assert.equal(percentile(1, pool, true), 95)
  assert.equal(percentile(5, [5, 5, 5, 5], false), 50)
  assert.equal(percentile(100, [1, 2], false), 99)
  assert.equal(percentile(5, [5], false), null)
  assert.equal(percentile(null, pool, false), null)
})

test('custom stats: formulas and blends', () => {
  const known = (k) => ['pts', 'tov', 'ast'].includes(k)
  assert.equal(evalFormula(parseFormula('(ast + 2) * 3 / tov', known), (k) => ({ ast: 4, tov: 2 })[k]), 9)
  assert.equal(evalFormula(parseFormula('-pts', known), () => 7), -7)
  assert.equal(evalFormula(parseFormula('ast / tov', known), (k) => ({ ast: 4, tov: 0 })[k]), null, 'divide by zero is blank')
  assert.equal(evalFormula(parseFormula('ast / tov', known), (k) => ({ ast: 4, tov: null })[k]), null, 'a missing part is blank')
  assert.throws(() => parseFormula('ast / nope', known), /not a stat/)
  assert.throws(() => parseFormula('ast; alert(1)', known), /not allowed/)
  assert.throws(() => parseFormula('(ast', known), /bracket/)

  // A blend of one stat at weight 1 is that stat's percentile.
  const d = season('2015-16')
  const R = makeRanker(d, E.stats, { customs: [{ key: 'my1', kind: 'blend', pool: 'league', parts: [{ key: 'ts', w: 1 }] }] })
  const i = d.name.indexOf('Stephen Curry')
  assert.equal(R.values('my1')[i], R.pct('ts', i, 'league'))
  // A formula column equals the arithmetic on the published values.
  const F = makeRanker(d, E.stats, { customs: [{ key: 'my1', kind: 'formula', expr: 'ast / tov' }] })
  assert.equal(F.values('my1')[i], d.v.ast[i] / d.v.tov[i])
})

test('filters narrow rows; the cohort pool ranks within them', () => {
  const d = season('2015-16')
  const guards = filterRows(d, { qualOnly: true, pos: 'Guard' })
  assert.ok(guards.length > 50 && guards.every((i) => d.pos[i] === 'Guard' && d.q[i]))
  const R = makeRanker(d, E.stats, {})
  const i = d.name.indexOf('Stephen Curry')
  // vs qualified guards, the cohort percentile equals the published position percentile
  assert.equal(R.pct('ts', i, 'cohort', guards), R.pct('ts', i, 'pos'))
})

test('worst first: the same list turned around, each row keeping its real place', () => {
  const ranked = [{ i: 4, v: 9 }, { i: 1, v: 7 }, { i: 2, v: 7 }, { i: 0, v: -3 }]
  assert.deepEqual(listOrder(ranked, false).map((r) => [r.i, r.n]), [[4, 1], [1, 2], [2, 3], [0, 4]])
  assert.deepEqual(listOrder(ranked, true).map((r) => [r.i, r.n]), [[0, 4], [2, 3], [1, 2], [4, 1]])
  assert.equal(ranked[0].n, undefined, 'the ranked list itself is left alone')
  assert.deepEqual(listOrder([], true), [])
  // the words: a good end for most stats (turnovers too), only high and low for a stat that says how much
  assert.deepEqual(endWords({ lower: true }), ['Best first', 'Worst first'])
  assert.deepEqual(endWords({ ctx: true }), ['Highest first', 'Lowest first'])
  assert.deepEqual(endWords({ custom: { kind: 'formula' } }), ['Highest first', 'Lowest first'])
  assert.deepEqual(endWords({ custom: { kind: 'blend' } }), ['Best first', 'Worst first'])
  assert.equal(decodeState('?' + encodeState({ r: 'sv', rev: '1' })).rev, '1', 'a copied link keeps the order')
})

test('failure case: no connector files means no Lab sport, and no thrown build', () => {
  const empty = mkdtempSync(path.join(tmpdir(), 'lab-empty-'))
  const warns = []
  const out = writeLabData({ publicDir: PUB, dist: empty, log: () => {}, warn: (m) => warns.push(m) })
  // sports read from connector files are skipped; ones read straight from public/ (CBB) still build
  assert.ok(!out.sports.some((s) => ['nba', 'nfl', 'ufc'].includes(s.sport)))
  assert.ok(warns.some((w) => /lab-data\/nba: SKIPPED/.test(w)))
  assert.ok(!existsSync(path.join(empty, 'lab-data/nba/meta.json')))
  rmSync(empty, { recursive: true, force: true })
})

// ---- NFL: every percentile is within position, as on the NFL Savant cards ----

test('NFL: every value and position percentile equals the published one', () => {
  const nm = J(path.join(dist, 'lab-data/nfl/meta.json')).entities.player
  const NAPI = path.join(dist, 'savant-api/football/v1')
  assert.ok(nm.seasons.length >= 20, 'NFL seasons missing')
  let n = 0
  for (const s of nm.seasons) {
    const d = J(path.join(dist, `lab-data/nfl/player/${s}.json.gz`))
    const api = J(path.join(NAPI, `seasons/${s}.json.gz`))
    assert.equal(d.id.length, api.players.length, `${s}: row count`)
    const R = makeRanker(d, nm.stats, {})
    api.players.forEach((p, i) => {
      assert.equal(d.id[i], String(p.id), `${s}: row order`)
      for (const src of [p.m, p.xm]) for (const [k, c] of Object.entries(src || {})) {
        if (!R.byKey.has(k) || !d.v[k]) continue
        assert.equal(d.v[k][i] + 0, c[0] + 0, `${s} ${p.name} ${k} value`)
        assert.equal(R.pct(k, i, 'pos'), c[1], `${s} ${p.name} ${k} percentile`)
        n++
      }
    })
  }
  assert.ok(n > 1e6, `only ${n} NFL percentiles checked`)
  for (const pr of nm.presets || []) assert.ok(nm.stats.some((x) => x.key === pr.rank), `NFL preset ${pr.name}`)
})

// ---- UFC: four pools per window (active or all-time, division or every fighter of his sex) ----

test('UFC: every value and both percentiles equal the published ones, in every window', () => {
  const um = J(path.join(dist, 'lab-data/ufc/meta.json')).entities.player
  const UAPI = path.join(dist, 'savant-api/ufc/v1')
  const am = J(path.join(UAPI, 'meta.json'))
  const F = {}
  for (const f of readdirSync(path.join(UAPI, 'fighters'))) Object.assign(F, J(path.join(UAPI, 'fighters', f)).fighters)
  assert.equal(um.seasons.length, 6)
  let n = 0
  for (const s of um.seasons) {
    const [base, win] = s.split('-')
    const d = J(path.join(dist, `lab-data/ufc/player/${s}.json.gz`))
    const R = makeRanker(d, um.stats, {})
    const vDiv = am.views.findIndex((v) => v[0] === base && v[1] === 'div')
    const vSex = am.views.findIndex((v) => v[0] === base && v[1] !== 'div')
    assert.ok(vDiv >= 0 && vSex >= 0, 'UFC views changed shape')
    d.id.forEach((id, i) => {
      const w = F[id].w[win]
      if (base === 'active') assert.ok(F[id].active, `${s}: ${F[id].name} is not active`)
      am.cells.forEach((k, j) => {
        const c = w.c[j]
        if (!c || c[0] == null || !R.byKey.has(k)) return
        assert.equal(d.v[k][i], +c[0], `${s} ${F[id].name} ${k} value`)
        assert.equal(R.pct(k, i, 'pos') ?? null, c[1 + vDiv] ?? null, `${s} ${F[id].name} ${k} division percentile`)
        assert.equal(R.pct(k, i, 'league') ?? null, c[1 + vSex] ?? null, `${s} ${F[id].name} ${k} sex percentile`)
        n += 2
      })
    })
  }
  assert.ok(n > 500000, `only ${n} UFC percentiles checked`)
  for (const pr of um.presets) assert.ok(um.stats.some((x) => x.key === pr.rank), `UFC preset ${pr.name}`)
})

// ---- CBB: the card's arithmetic is public/savant-cbb.js; the Lab must agree with M.row ----

test('CBB: values and percentiles equal the CBB Savant card (M.row), position and all-D1 pools', () => {
  const M = globalThis.SavantCBB
  const CB = path.join(PUB, 'cbb')
  const cm = J(path.join(dist, 'lab-data/cbb/meta.json')).entities.player
  const reg = M.withValueWords(J(path.join(CB, 'registry.json.gz')))
  // Savant value reads as on the page, by the one conversion (savant-cbb.js withSeasonValue), and so do its words
  const sv = cm.stats.find((x) => x.key === 'value')
  assert.match(sv.what, /over an average D1 player/); assert.equal(sv.thr, 0, 'a running total has no settle point')
  assert.ok(cm.seasons.length >= 14, 'CBB seasons missing')
  let n = 0
  // the full check (every row) took 8 minutes and found 0 of 4.46 million off; here every row of
  // the newest season and every 7th row of the rest
  for (const s of cm.seasons) {
    const d = J(path.join(dist, `lab-data/cbb/player/${s}.json.gz`))
    const doc = M.withSeasonValue(J(path.join(CB, 's', `${s}.json.gz`)))
    assert.equal(d.id.length, doc.players.length, `${s}: row count`)
    const R = makeRanker(d, cm.stats, {})
    const step = s === cm.seasons[0] ? 1 : 7
    for (const st of reg.stats) {
      if (!d.v[st.key]) { assert.ok(s < st.start || !M.column(doc, st.key), `${s} ${st.key} missing`); continue }
      for (let i = 0; i < d.id.length; i += step) {
        for (const [pool, pn] of [['pos', 'pos'], ['league', 'all']]) {
          const r = M.row(doc, reg, st, i, { poolName: pn })
          // no position on file (27 older player-seasons): the card falls back to all of D1 and says so, the Lab leaves it blank
          if (pn === 'pos' && !doc.players[i][3] && !st.pool) { assert.match(r.pool.widened, /^no position on file/); assert.equal(R.pct(st.key, i, pool), null); continue }
          assert.equal(r.pool.widened, null, `${s} ${st.key}: pool widened`)
          if (r.tracked) assert.equal(d.v[st.key][i] + 0, r.value + 0, `${s} ${doc.players[i][1]} ${st.key} value`)
          else assert.equal(d.v[st.key][i], null, `${s} ${doc.players[i][1]} ${st.key} should be blank`)
          assert.equal(R.pct(st.key, i, pool), r.tracked && !r.low ? r.pct : null, `${s} ${doc.players[i][1]} ${st.key} ${pool}`)
          n++
        }
      }
    }
  }
  assert.ok(n > 500000, `only ${n} CBB percentiles checked`)
})

test('CBB: the Lab shows only real ages, never a stand-in made from his class, and has no age filter', () => {
  const cm = J(path.join(dist, 'lab-data/cbb/meta.json')).entities.player
  assert.ok(!cm.filters.includes('age') && cm.filters.includes('exp'))
  let real = 0
  for (const s of cm.seasons) {
    const d = J(path.join(dist, `lab-data/cbb/player/${s}.json.gz`)), P = J(path.join(PUB, 'cbb/s', `${s}.json.gz`)).players
    P.forEach((p, i) => {
      const a = p[5], fake = a === null || a === undefined || (s >= '2017-18' && Math.round(a * 100) % 100 === 30)
      assert.equal(d.age[i], fake ? null : Math.round(a * 10) / 10, `${s} ${p[1]}`)
      if (!fake) real++
    })
  }
  assert.ok(real > 30000, `${real} real ages`)
})

// ---- CFB: within slot (widened as the page widens), return stats against every returner ----

test('CFB: values and percentiles equal the CFB Savant card (M.row), returners included', () => {
  const M = globalThis.SavantCFB
  const CF = path.join(PUB, 'cfb')
  const fm = J(path.join(dist, 'lab-data/cfb/meta.json')).entities.player
  const reg = J(path.join(CF, 'registry.json.gz'))
  assert.ok(fm.seasons.length >= 15, 'CFB seasons missing')
  let n = 0
  // a full run checked 1.23 million and found 0 off; here every row of the newest season, every 5th of the rest
  for (const s of fm.seasons) {
    const d = J(path.join(dist, `lab-data/cfb/player/${s}.json.gz`))
    const doc = J(path.join(CF, 's', `${s}.json.gz`))
    const n0 = doc.players.length
    const at = new Map(doc.players.map((p, i) => [String(p[0]), i]))
    const R = makeRanker(d, fm.stats, {})
    const step = s === fm.seasons[0] ? 1 : 5
    for (const st of reg.stats) {
      const forRet = st.slots.includes('RET')
      for (let r = 0; r < d.id.length; r += step) {
        if ((r >= n0) !== forRet) continue
        const i = r >= n0 ? at.get(d.id[r]) : r
        if (!forRet && !st.slots.includes(doc.players[i][M.COL.slot])) continue
        const row = M.row(doc, reg, st, i, { poolName: 'pos' })
        const want = row.tracked && !row.none ? row.pct : null
        if (row.tracked && !row.none) assert.equal(d.v[st.key][r] + 0, row.value + 0, `${s} ${doc.players[i][1]} ${st.key} value`)
        assert.equal(d.v[st.key] ? R.pct(st.key, r, 'pos') : null, want, `${s} ${doc.players[i][1]} ${st.key} percentile`)
        n++
      }
    }
  }
  assert.ok(n > 200000, `only ${n} CFB rows checked`)
})

// ---- International: the page's stored percentiles, its rounding rule, one pool per competition ----

test('International: values and percentiles equal the International Savant card, every competition', () => {
  const IN = path.join(PUB, 'intl')
  const im = J(path.join(dist, 'lab-data/intl/meta.json'))
  const players = Object.entries(im.entities).filter(([k]) => !k.endsWith('_team'))
  assert.deepEqual(players.map(([k]) => k).sort(), ['aba', 'eurocup', 'euroleague', 'nextgen'])
  assert.ok(!im.entities.aba.stats.some((x) => x.key === 'rim_fg') && im.entities.euroleague.stats.some((x) => x.key === 'rim_fg'), 'a league with no shot locations is not offered them')
  let n = 0, recomputed = 0, recomputedOff = 0
  for (const [lg, E] of players) {
    for (const s of E.seasons) {
      const d = J(path.join(dist, `lab-data/intl/${lg}/${s}.json.gz`))
      const doc = J(path.join(IN, lg, s, 'players.json.gz'))
      assert.equal(d.rule, 'rhe')
      const R = makeRanker(d, E.stats, {})
      doc.players.forEach((p, i) => {
        for (const st of E.stats) {
          const j = doc.stats.indexOf(st.key)
          if (j < 0 || !d.v[st.key]) continue
          const v = p.adj[j] ?? p.raw[j]
          // the card shows no value on no sample (a file can carry 0 over 0 attempts)
          assert.equal(d.v[st.key][i] == null ? null : d.v[st.key][i] + 0, v == null || p.n[j] === 0 ? null : v + 0, `${lg} ${s} ${p.name} ${st.key} value`)
          if (d.v[st.key][i] == null) continue
          assert.equal(R.pct(st.key, i, 'pos'), (p.pc[p.pos ? 'pos' : 'all'] || [])[j] ?? null, `${lg} ${s} ${p.name} ${st.key} position`)
          assert.equal(R.pct(st.key, i, 'league'), (p.pc.all || [])[j] ?? null, `${lg} ${s} ${p.name} ${st.key} league`)
          n += 2
          // the Lab's own arithmetic (used for "Your filters" and blends) against the stored one
          const sorted = []
          d.v[st.key].forEach((x, k) => { if (d.q[k] && x != null) sorted.push(x) })
          sorted.sort((a, b) => a - b)
          const want = (p.pc.all || [])[j]
          if (want != null && p.q) { recomputed++; if (percentile(v, sorted, st.lower, 'rhe') !== want) recomputedOff++ }
        }
      })
    }
  }
  assert.ok(n > 1500000, `only ${n} International percentiles checked`)
  // the files keep 6 decimals and the pipeline ranked full precision: a handful of near-ties
  // split by one point. More than that is a real disagreement.
  assert.ok(recomputedOff <= 5, `${recomputedOff} of ${recomputed} recomputed league percentiles differ`)
})

// ---- Coaches: NBA and CBB Coaching Savant, the cards' stored season percentiles ----

test('Coaches: stored percentiles pass through; the Lab\'s own ranking agrees with them', () => {
  for (const [sp, dir, ext] of [['nba', 'bcs', ''], ['cbb', 'cbcs', '.gz']]) {
    const E = J(path.join(dist, `lab-data/${sp}/meta.json`)).entities.coach
    assert.ok(E && E.seasons.length >= 10, `${sp} coaches missing`)
    const idx = J(path.join(PUB, dir, `index.json${ext}`))
    // pass-through: three coaches' every season, straight from their files
    for (const c of idx.coaches.filter((x) => x.seasons >= 5).slice(0, 3)) {
      const doc = J(path.join(PUB, dir, 'c', `${c.id}.json${ext}`))
      for (const s of doc.seasons.filter((x) => x.values)) {
        const d = J(path.join(dist, `lab-data/${sp}/coach/${s.season}.json.gz`))
        const i = d.id.findIndex((id, k) => id === doc.id && d.gp[k] === s.g)
        assert.ok(i >= 0, `${sp} ${doc.name} ${s.season} missing`)
        const R = makeRanker(d, E.stats, {})
        const pc = !s.ranked && s.live_pct && Object.keys(s.live_pct).length ? s.live_pct : s.ranked ? s.pct || {} : {}
        for (const st of E.stats) {
          const val = s.values[st.key]
          if (!val || val[0] == null) continue
          assert.equal(d.v[st.key][i], val[0], `${sp} ${doc.name} ${s.season} ${st.key} value`)
          assert.equal(R.pct(st.key, i, 'league'), pc[st.key] ?? null, `${sp} ${doc.name} ${s.season} ${st.key} percentile`)
        }
      }
    }
    // second calculation: the Lab's ranking of the same pool (qualified, over the stat's sample)
    // against the stored percentiles, every finished season
    let n = 0, off = 0
    for (const s of E.seasons) {
      const d = J(path.join(dist, `lab-data/${sp}/coach/${s}.json.gz`))
      if (d.in_progress) continue
      const R = makeRanker(d, E.stats, {})
      const coh = filterRows(d, { qualOnly: true })
      for (const st of E.stats) {
        if (!d.v[st.key]) continue
        for (let i = 0; i < d.id.length; i++) {
          const want = d.pc.league[st.key][i]
          if (want == null || !d.q[i]) continue
          n++
          if (R.pct(st.key, i, 'cohort', coh) !== want) off++
        }
      }
    }
    assert.equal(off, 0, `${sp}: ${off} of ${n} recomputed coach percentiles differ`)
  }
})

test('NFL coaches and play-callers: the page\'s stored percentiles, and the Lab\'s own ranking agrees', () => {
  const E0 = J(path.join(dist, 'lab-data/nfl/meta.json')).entities
  const api = path.join(dist, 'savant-api/coaching/v1')
  const people = J(path.join(api, 'profiles/all.json.gz')).people
  // hand cases straight from the connector files
  const reid = people['Andy Reid'].hc
  const d = J(path.join(dist, 'lab-data/nfl/coach/career.json.gz'))
  const i = d.id.indexOf('Andy Reid')
  assert.ok(i >= 0 && d.q[i] === 1)
  assert.equal(d.v.winpct[i], reid.m.winpct[0])
  assert.equal(d.rec[i], `${reid.w}-${reid.l}-${reid.t}`)
  const unranked = Object.values(people).find((x) => x.hc && !x.hc.qualified)
  const j = d.id.indexOf(unranked.name)
  assert.ok(j >= 0 && d.q[j] === 0 && d.v.winpct[j] === unranked.hc.winpct, 'an unranked coach keeps his record')
  for (const [ent, pool] of [['coach', 'league'], ['caller', 'pos']]) {
    const E = E0[ent]
    assert.ok(E && E.seasons.length, `nfl ${ent} missing`)
    let n = 0, off = 0, through = 0
    for (const s of E.seasons) {
      const f = J(path.join(dist, `lab-data/nfl/${ent}/${s}.json.gz`))
      const R = makeRanker(f, E.stats, {})
      for (const st of E.stats) {
        if (!f.v[st.key]) continue
        for (let k = 0; k < f.id.length; k++) {
          const want = f.pc[pool][st.key][k]
          if (want == null) continue
          n++
          if (R.pct(st.key, k, pool) !== want) through++
          const coh = filterRows(f, { qualOnly: true, pos: pool === 'pos' ? f.pos[k] : 'All' })
          if (R.pct(st.key, k, 'cohort', coh) !== want) off++
        }
      }
    }
    assert.ok(n > 1000, `nfl ${ent}: only ${n} percentiles`)
    assert.equal(through, 0, `nfl ${ent}: ${through} stored percentiles not passed through`)
    assert.equal(off, 0, `nfl ${ent}: ${off} of ${n} recomputed percentiles differ`)
  }
  // a 2025 unit straight from its file: a defensive stat that shares an offensive key
  const u = Object.values(J(path.join(api, 'units/2025.json.gz')).units).find((x) => x.side === 'D' && !x.small)
  const c = J(path.join(dist, 'lab-data/nfl/caller/2025.json.gz'))
  const r = c.id.findIndex((id, k) => id === u.caller && c.team[k] === u.team && c.pos[k] === 'DEF')
  assert.equal(c.v.d_pass_epa[r], u.m.pass_epa[0])
  assert.equal(c.pc.pos.d_pass_epa[r], u.m.pass_epa[1])
  assert.equal(c.v.pass_epa[r], null, 'an offensive stat is blank for a defence')
})

test('NBA GMs: every spell from GM Savant, its stored percentiles, and the Lab\'s own ranking agrees', () => {
  const E = J(path.join(dist, 'lab-data/nba/meta.json')).entities.gm
  const d = J(path.join(dist, 'lab-data/nba/gm/all.json.gz'))
  const idx = J(path.join(PUB, 'gms/index.json.gz'))
  assert.equal(d.id.length, idx.people.reduce((a, p) => a + p.spells.length, 0), 'one row per spell')
  const R = makeRanker(d, E.stats, {})
  const all = filterRows(d, { qualOnly: true }), act = filterRows(d, { qualOnly: true, pos: 'Active' })
  let n = 0
  for (const p of idx.people) {
    for (const s of p.spells) {
      const i = d.id.findIndex((id, k) => id === p.file && d.team[k] === (s.team_era || s.team) && d.rec[k].startsWith(s.start.slice(0, 4)))
      assert.ok(i >= 0, `${p.name} ${s.team} ${s.start} missing`)
      assert.equal(d.q[i], s.ranked ? 1 : 0)
      assert.equal(R.pct('gva', i, 'league'), s.pct_all ?? null, `${p.name} stored`)
      if (s.ranked) {
        n++
        assert.equal(R.pct('gva', i, 'cohort', all), s.pct_all, `${p.name} recomputed`)
        if (s.pct_active != null) assert.equal(R.pct('gva', i, 'cohort', act), s.pct_active, `${p.name} among active`)
      }
    }
  }
  assert.ok(n >= 150, `only ${n} ranked spells`)
  for (const k of ['blended', 'titles_added']) {
    for (let i = 0; i < d.id.length; i++) if (d.pc.league[k][i] != null) assert.equal(R.pct(k, i, 'cohort', all), d.pc.league[k][i], `${d.name[i]} ${k}`)
  }
  // a hand case: Sam Presti, Thunder, from his card
  const g = J(path.join(PUB, 'gms/g/prestsa99x.json.gz')).spells[0]
  const i = d.id.indexOf('prestsa99x')
  assert.equal(d.v.gva[i], g.gm_value_added['0.05'])
  assert.equal(d.v.drafting[i], g.detail.drafting.over_slot)
  assert.equal(d.v.at_time[i], null, 'at the time is not shown while in office')
})

test('NBA teams: every percentile is the bar the team pages draw (their own code, run here)', () => {
  const src = readFileSync(path.join(PUB, 'savant-teams.js'), 'utf8')
  const grab = (name) => {
    const i = src.indexOf('function ' + name + '(')
    let d = 0, j = src.indexOf('{', i)
    for (;; j++) { if (src[j] === '{') d++; else if (src[j] === '}') { d--; if (!d) break } }
    return src.slice(i, j + 1)
  }
  const ctx = {}
  vm.createContext(ctx)
  vm.runInContext('function ok(v){ return v!=null&&isFinite(v); }\n' + grab('rankOf') + '\n' + grab('getv') + '\n' + grab('rankIn') + '\nvar ROWS=' + src.match(/var STAT_ROWS=(\[[\s\S]*?\n\]);/)[1] + ';', ctx)
  const E = J(path.join(dist, 'lab-data/nba/meta.json')).entities.team
  const past = J(path.join(PUB, 'savant-teams.json')), cur = J(path.join(PUB, 'savant-teams-current.json'))
  let n = 0
  for (const s of E.seasons) {
    const d = J(path.join(dist, `lab-data/nba/team/${s}.json.gz`))
    const R = makeRanker(d, E.stats, {})
    const T = (cur.data[s] || past.data[s]).teams
    assert.equal(d.id.length, T.length)
    for (const [, rows] of ctx.ROWS) {
      for (const row of rows) {
        const k = row[1], dir = row[3]
        if (!d.v[k]) continue
        for (const t of T) {
          const ri = ctx.rankIn(T, t, k, dir === 'lo')
          if (!ri) continue
          n++
          const i = d.id.indexOf(t.abbr)
          assert.equal(R.pct(k, i, 'league'), ri.n > 1 ? Math.round((100 * (ri.n - ri.r)) / (ri.n - 1)) : 50, `${s} ${t.abbr} ${k}`)
        }
      }
    }
  }
  assert.ok(n > 5000, `only ${n} team percentiles`)
  // hand case: the value printed on the page
  const d = J(path.join(dist, 'lab-data/nba/team/2024-25.json.gz'))
  const okc = past.data['2024-25'].teams.find((t) => t.abbr === 'OKC')
  assert.equal(d.v.net[d.id.indexOf('OKC')], okc.net)
})

test('CBB teams: every percentile is the D1 rank the team pages show (savant-cbb.js teamRank), on 0 to 100', () => {
  const M = globalThis.SavantCBB
  const E = J(path.join(dist, 'lab-data/cbb/meta.json')).entities.team
  assert.ok(E && E.seasons.length >= 10)
  let n = 0
  for (const s of E.seasons) {
    const d = J(path.join(dist, `lab-data/cbb/team/${s}.json.gz`))
    const tb = J(path.join(PUB, 'cbb/teams', `${s}.json.gz`))
    assert.equal(d.id.length, tb.teams.length)
    const R = makeRanker(d, E.stats, {})
    for (const r of tb.teams) {
      const i = d.id.indexOf(String(r.id))
      for (const st of E.stats) {
        const x = M.teamRank(tb, r, st.key)
        if (x.rank == null) { assert.equal(R.pct(st.key, i, 'league'), null); continue }
        n++
        assert.equal(d.v[st.key][i], x.value, `${s} ${r.name} ${st.key} value`)
        assert.equal(R.pct(st.key, i, 'league'), x.of > 1 ? Math.round((100 * (x.of - x.rank)) / (x.of - 1)) : 50, `${s} ${r.name} ${st.key}`)
      }
    }
  }
  assert.ok(n > 50000, `only ${n} team percentiles`)
})

test('NFL teams: the page\'s stored team percentiles pass through, and the Lab\'s rank rule recomputes them', () => {
  const E = J(path.join(dist, 'lab-data/nfl/meta.json')).entities.team
  assert.ok(E && E.seasons.length >= 20)
  let n = 0
  for (const s of E.seasons) {
    const d = J(path.join(dist, `lab-data/nfl/team/${s}.json.gz`))
    const src = J(path.join(dist, 'savant-api/football/v1/seasons', `${s}.json.gz`)).teams
    const R = makeRanker(d, E.stats, {})
    const all = d.id.map((_, i) => i)
    for (const st of E.stats) {
      if (!d.v[st.key]) continue
      for (let i = 0; i < d.id.length; i++) {
        const c = src[d.id[i]].stats[st.key]
        if (!c) { assert.equal(d.v[st.key][i], null); continue }
        assert.equal(d.v[st.key][i], c[0])
        if (c[3] == null) continue
        n++
        assert.equal(R.pct(st.key, i, 'league'), c[3], `${s} ${d.id[i]} ${st.key}`)
        assert.equal(R.pct(st.key, i, 'cohort', all), c[3], `${s} ${d.id[i]} ${st.key} recomputed`)
      }
    }
  }
  assert.ok(n > 20000, `only ${n}`)
})

test('CFB teams: every value and percentile is savant-cfb.js teamRow() (adjusted, the page default)', () => {
  const M = globalThis.SavantCFB
  const E = J(path.join(dist, 'lab-data/cfb/meta.json')).entities.team
  assert.ok(E && E.seasons.length >= 15)
  let n = 0
  for (const s of E.seasons) {
    const d = J(path.join(dist, `lab-data/cfb/team/${s}.json.gz`))
    const D = J(path.join(PUB, 'cfb/teams', `${s}.json.gz`))
    const id = D.cols.indexOf('id')
    const R = makeRanker(d, E.stats, {})
    D.teams.forEach((row, ti) => {
      const i = d.id.indexOf(String(row[id]))
      assert.ok(i >= 0)
      for (const st of E.stats) {
        if (st.key === 'rating') continue
        const r = M.teamRow(D, st, ti, true)
        if (!r) { assert.equal(d.v[st.key] ? d.v[st.key][i] : null, null); continue }
        n++
        assert.equal(d.v[st.key][i], r.value, `${s} ${row[1]} ${st.key}`)
        assert.equal(R.pct(st.key, i, 'league'), r.pct, `${s} ${row[1]} ${st.key} pct`)
      }
    })
  }
  assert.ok(n > 100000, `only ${n}`)
})

test('International teams: the page\'s rank (net, offense, defense) and a plain count for every stat', () => {
  const meta = J(path.join(dist, 'lab-data/intl/meta.json'))
  const ents = Object.entries(meta.entities).filter(([k]) => k.endsWith('_team'))
  assert.ok(ents.length >= 3)
  let n = 0
  for (const [key, E] of ents) {
    const league = key.replace(/_team$/, '')
    for (const s of E.seasons) {
      const d = J(path.join(dist, `lab-data/intl/${key}/${s}.json.gz`))
      const t = J(path.join(PUB, 'intl', league, s, 'teams.json.gz'))
      const R = makeRanker(d, E.stats, {})
      for (const x of t.teams) {
        const i = d.id.indexOf(x.team)
        // the team page's own rank (05d-lists.js): its place in the sorted table
        for (const [k, lower] of [['net', 0], ['adjo', 0], ['adjd', 1]]) {
          if (x[k] == null || t.teams.filter((y) => y[k] === x[k]).length > 1) continue
          const r = t.teams.slice().sort((a, b) => (lower ? a[k] - b[k] : b[k] - a[k])).indexOf(x) + 1
          assert.equal(R.pct(k, i, 'league'), Math.round((100 * (t.teams.length - r)) / (t.teams.length - 1)), `${league} ${s} ${x.name} ${k}`)
        }
        for (const st of E.stats) {
          const col = d.v[st.key]
          if (!col || col[i] == null) continue
          const vals = col.filter((v) => v != null)
          let better = 0
          for (const v of vals) if (st.lower ? v < col[i] : v > col[i]) better++
          n++
          assert.equal(R.pct(st.key, i, 'league'), vals.length > 1 ? Math.round((100 * (vals.length - 1 - better)) / (vals.length - 1)) : 50, `${league} ${s} ${x.name} ${st.key}`)
        }
      }
    }
  }
  assert.ok(n > 10000, `only ${n}`)
})

// ---- photos ---------------------------------------------------------------------------------

const labMeta = (sp) => J(path.join(dist, `lab-data/${sp}/meta.json`))
const labFile = (sp, ek, s) => J(path.join(dist, `lab-data/${sp}/${ek}/${s}.json.gz`))

test('photos: the page reads a key exactly as the build writes it', () => {
  const faces = [['/', '/{k}'], ['br/', 'https://br/{k}.jpg'], ['', 'https://x/{k}.png']]
  for (const k of ['/goat.png', 'br/adelmri01c', '1630173', 'n/1/2/260x190/3']) assert.equal(faceUrlClient(faces, k), faceUrlBuild(faces, k), k)
  assert.equal(faceUrlClient(faces, null), null)
  assert.equal(faceUrlClient(null, '123'), null)
})

test('photos: every photo key lines up with its row, and a row\'s photo is its page\'s', () => {
  let checked = 0
  for (const sp of ['nba', 'cbb', 'nfl', 'cfb', 'ufc', 'intl']) {
    const M = labMeta(sp)
    for (const [ek, E2] of Object.entries(M.entities)) {
      assert.ok(['person', 'team'].includes(E2.faceKind), `${sp}/${ek} kind`)
      for (const s of E2.seasons.slice(0, 3)) {
        const d = labFile(sp, ek, s)
        if (d.hk) assert.equal(d.hk.length, d.id.length, `${sp}/${ek}/${s}`)
        if (d.hk) assert.ok(E2.faces, `${sp}/${ek} has keys but no templates`)
        for (let i = 0; i < d.id.length; i++) { const u = faceOf(E2, d, i); if (u) { assert.match(u, /^(https:\/\/|\/goat\.png$)/, `${sp}/${ek} ${d.name[i]}`); checked++ } }
      }
    }
  }
  assert.ok(checked > 10000, `only ${checked}`)
})

test('photos: hand-checked rows match each Savant page\'s own rule', () => {
  // NBA player: NBA Savant's cdn.nba.com headshot by player id
  const nbaE = labMeta('nba').entities.player
  const nba = labFile('nba', 'player', nbaE.open)
  const curry = nba.name.indexOf('Stephen Curry')
  assert.equal(faceOf(nbaE, nba, curry), 'https://cdn.nba.com/headshots/nba/latest/260x190/201939.png')
  // NBA coach: the Coaching page's headEntry/headSrc for that season
  const H = J(path.join(PUB, 'bcs/heads.json'))
  const cE = labMeta('nba').entities.coach
  const c = labFile('nba', 'coach', cE.open)
  let coachChecked = 0
  for (let i = 0; i < c.id.length; i++) {
    const L = H.p[c.id[i]]; if (!L) continue
    let e = null; for (const x of L) { if (x[0] <= parseInt(cE.open, 10)) e = x; else break } e = e || L[0]
    const want = !e || e[2] === 2 || !e[1] ? null : e[1].startsWith('br/') ? `https://www.basketball-reference.com/req/202106291/images/headshots/${e[1].slice(3)}.jpg` : /^(\d+)\/(\d+)\/(\d+)$/.test(e[1]) ? e[1].replace(/^(\d+)\/(\d+)\/(\d+)$/, 'https://cdn.nba.com/headshots/nba/$1/$2/260x190/$3.png') : `https://cdn.nba.com/headshots/nba/latest/260x190/${e[1]}.png`
    assert.equal(faceOf(cE, c, i), want, c.name[i]); coachChecked++
  }
  assert.ok(coachChecked >= 25)
  // CBB and CFB players: the card's own photo flag (M.COL.head), ESPN by id; none without it
  for (const [sp, M, sub] of [['cbb', globalThis.SavantCBB, 'mens-college-basketball'], ['cfb', globalThis.SavantCFB, 'college-football']]) {
    const E2 = labMeta(sp).entities.player
    const d = labFile(sp, 'player', E2.open)
    const doc = J(path.join(PUB, sp, 's', `${E2.open}.json.gz`))
    const head = new Map(doc.players.map((r) => [String(r[M.COL.id]), !!r[M.COL.head]]))
    let yes = 0, no = 0
    d.id.forEach((id, i) => {
      const u = faceOf(E2, d, i)
      if (head.get(id)) { assert.equal(u, `https://a.espncdn.com/i/headshots/${sub}/players/full/${id}.png`); yes++ } else { assert.equal(u, null, `${sp} ${d.name[i]} has no photo on the card`); no++ }
    })
    assert.ok(yes > 1000 && no > 0, `${sp} ${yes}/${no}`)
  }
  // NFL players: NFL Savant's season photo, none where it shows only the blank helmet
  const nflE = labMeta('nfl').entities.player
  const nfl = labFile('nfl', 'player', nflE.open)
  const NH = J(path.join(PUB, 'football-savant-heads.json')).p
  let blank = 0
  nfl.id.forEach((id, i) => {
    const L = NH[id]; if (!L || id === '00-0019596') return
    let e = null; for (const x of L) { if (x[0] <= parseInt(nflE.open, 10)) e = x; else break } e = e || L[0]
    if (e[2] === 2 || !e[1]) { assert.equal(faceOf(nflE, nfl, i), null); blank++ } else { const k = String(e[1]); const want = k.startsWith('http') ? k : 'https://static.www.nfl.com/image/' + (k.startsWith('u/') ? 'upload' : 'private') + '/f_auto,q_auto,w_420/league/' + k.replace(/^u\//, ''); assert.equal(faceOf(nflE, nfl, i), want, nfl.name[i]) }
  })
  assert.ok(blank > 0, 'NFL players with only the blank helmet get no photo')
  // UFC: UFC Savant's ESPN id for the fighter
  const uE = labMeta('ufc').entities.player
  const u = labFile('ufc', 'player', uE.open)
  const F = J(path.join(PUB, 'ufc-savant-data.json')).fighters
  u.id.forEach((id, i) => { const h = F[id] && F[id].h; assert.equal(faceOf(uE, u, i), h ? `https://a.espncdn.com/combiner/i?img=/i/headshots/mma/players/full/${h}.png&w=120&h=88&scale=crop` : null, u.name[i]) })
  // pages with no photos at all: no photo here either
  for (const [sp, ek] of [['nba', 'gm'], ['nfl', 'coach'], ['nfl', 'caller'], ['intl', 'nextgen']]) {
    const E2 = labMeta(sp).entities[ek]
    const d = labFile(sp, ek, E2.open)
    assert.ok(d.id.every((_, i) => faceOf(E2, d, i) == null), `${sp}/${ek}`)
  }
})

test.after(() => rmSync(dist, { recursive: true, force: true }))

test('filters: a row with no listed age or experience fails an age or experience filter', () => {
  const d = { id: ['a', 'b', 'c', 'd'], q: [1, 1, 1, 1], pos: ['G', 'G', 'G', 'G'], team: ['X', 'X', 'X', 'X'], name: ['A', 'B', 'C', 'D'], age: [21, null, 29, undefined], exp: [1, null, 7, 2], v: {} }
  assert.deepEqual(filterRows(d, { ageMax: 22 }), [0])
  assert.deepEqual(filterRows(d, { ageMin: 25 }), [2])
  assert.deepEqual(filterRows(d, { expMax: 3 }), [0, 3])
  assert.deepEqual(filterRows(d, {}), [0, 1, 2, 3])
  // the EuroLeague 2017-18 young players case: no listed age, not in the list
  const E = J(path.join(dist, 'lab-data/intl/meta.json')).entities
  const ek = Object.keys(E).find((k) => E[k].seasons.includes('2017-18') && k !== 'nextgen')
  if (ek) {
    const f = J(path.join(dist, `lab-data/intl/${ek}/2017-18.json.gz`))
    if (f.age) for (const i of filterRows(f, { ageMax: 22 })) assert.ok(f.age[i] != null && f.age[i] <= 22, f.name[i])
  }
})

