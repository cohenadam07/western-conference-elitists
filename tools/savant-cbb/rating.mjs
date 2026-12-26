// Check for the player rating (pipeline/college/player_rating.py), CBB Savant's one-list rating for every position.
//
//   node --test tools/savant-cbb/rating.mjs        (part of check:savant-cbb and check:savant)
//   CBB_DIR=<a folder like public/cbb> node --test tools/savant-cbb/rating.mjs       the same, on files not published yet
//
// A second calculation, in JavaScript, of every player-season from the published tables, with nothing of the Python's
// but its weights: the ten box features, the team, his teammates' box, minutes, stars, position, two seasons of
// history, the scale and the centring. The lineup step needs every stint, so here it is the published part; its own
// second calculation is test_player_rating.py. Tables built before the rating existed have no column and are skipped.
import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const LIVE = path.join(ROOT, 'public', 'cbb'), DIR = process.env.CBB_DIR || LIVE
const gz = (p) => JSON.parse(gunzipSync(readFileSync(p)).toString('utf8'))
const json = (p) => JSON.parse(readFileSync(path.join(ROOT, p), 'utf8'))
const all = readdirSync(path.join(DIR, 's')).filter((f) => f.endsWith('.json.gz')).sort().map((f) => gz(path.join(DIR, 's', f)))
const at = (s) => all.find((d) => d.season === s)
const docs = all.filter((d) => d.values.prtg)
const model = json('pipeline/college/seed/player_rating.json'), beta = json('pipeline/college/seed/value_model.json').beta
const reg = gz(path.join(LIVE, 'registry.json.gz')), K = Object.fromEntries(reg.stats.map((s) => [s.key, s.k]))
const teamsOf = (s) => gz(path.join(existsSync(path.join(DIR, 'teams', `${s}.json.gz`)) ? DIR : LIVE, 'teams', `${s}.json.gz`)).teams

const STAT = { usg: ['usg', 'poss'], tp3r: ['tpar', 'n_fga'], ftr: ['ftr', 'n_fga'], ast: ['ast_pct', 'n_astd'], tov: ['tov_pct', 'n_u'], oreb: ['orb_pct', 'n_orbd'], dreb: ['drb_pct', 'n_drbd'], stl: ['stl_pct', 'dposs'], blk: ['blk_pct', 'n_blkd'] }
const num = (v) => (M.ok(v) ? +v : null)
const back = (s, k) => { const y = +s.slice(0, 4) - k; return `${y}-${String(y + 1).slice(2)}` }
function mean(ids, v, w) { let a = 0, b = 0; for (const i of ids) { const x = v(i), y = w(i) || 0; if (x !== null && y > 0) { a += x * y; b += y } } return b ? a / b : 0 }

/* one season's men before history: { id: { m, t, poss, team, share } } */
function season(d) {
  const P = d.players, S = d.samples, V = d.values, w = model.weights
  const val = (k) => { const c = V[k], a = c.ag || c.a || c.rg || c.r; return (i) => num(a[i]) }
  const n = (k) => (i) => num(S[k] && S[k][i]) || 0
  const men = P.map((_, i) => i), x = P.map(() => ({}))
  const ts = (i) => { const v = val('ts')(i); return v === null ? null : v / 100 }
  const league = mean(men, ts, n('n_tsa'))
  for (const pos of ['Guard', 'Wing', 'Forward', 'Center']) {
    const g = men.filter((i) => P[i][C.pos] === pos)
    for (const [f, [stat, sample]] of Object.entries(STAT)) {
      const v = val(stat), s = n(sample), mu = mean(g, v, s)
      for (const i of g) {
        const off = v(i) === null ? 0 : s(i) * (v(i) - mu) / (s(i) + K[stat])
        x[i][f] = f === 'tov' ? off * (n('poss')(i) ? n('n_u')(i) / n('poss')(i) : 0) : off
      }
    }
    const mu = mean(g, ts, n('n_tsa')), raw = {}
    for (const i of g) {
      const t = ts(i), k = n('n_tsa')(i)
      raw[i] = t ? (val('pts')(i) || 0) * 100 / t * ((k * t + K.ts * mu) / (k + K.ts) - league) : 0
    }
    const c = mean(g, (i) => raw[i], n('poss'))
    for (const i of g) x[i].sceff = raw[i] - c
  }
  const T = teamsOf(d.season).filter((t) => M.ok(t.adjo) && M.ok(t.adjd)), mid = T.reduce((a, t) => a + t.adjo + t.adjd, 0) / T.length
  const team = new Map(T.map((t) => [String(t.id), { net: t.adjo - t.adjd, tot: t.adjo + t.adjd - mid }]))
  const share = (i) => (num(V.min_share.r[i]) || 0) / 100, box = {}
  for (const i of men) box[P[i][C.team]] = (box[P[i][C.team]] || 0) + share(i) * Object.entries(beta).reduce((a, [f, b]) => a + (f in x[i] ? b * x[i][f] : 0), 0)
  const out = new Map()
  for (const i of men) {
    const poss = n('poss')(i), id = String(P[i][C.id])
    if (!(poss > 0) || out.has(id)) continue
    const t = team.get(String(P[i][C.team])) || { net: 0, tot: 0 }, thin = 300 / (poss + 300)
    const line = { ...Object.fromEntries(Object.entries(x[i]).map(([f, v]) => ['x_' + f, v])), net: t.net, tot: t.tot, tbox: box[P[i][C.team]], share: share(i), thin, starthin: (num(P[i][C.stars]) || 0) * thin, [P[i][C.pos]]: 1 }
    const of = (o) => Object.entries(line).reduce((a, [k, v]) => a + (o[k] || 0) * v, 0)
    out.set(id, { m: of(w.margin), t: of(w.total), poss, i })
  }
  return out
}
const made = new Map(), men = (s) => { if (!at(s)) return new Map(); if (!made.has(s)) made.set(s, season(at(s))); return made.get(s) }

/* the whole rating but the lineup step */
function rating(s) {
  const now = men(s), one = men(back(s, 1)), two = men(back(s, 2)), r = new Map(), had = at(back(s, 1))
  for (const [id, a] of now) {
    const b = one.get(id), c = two.get(id), q = b ? b.poss : 0, h = had ? 700 * q / (q + 300) / (a.poss + 700) : 0
    const mix = (k) => { const y = (1 - h) * a[k] + h * (b ? b[k] : 0); return c ? 0.9 * y + 0.1 * c[k] : y }
    const m = model.scale.margin * mix('m'), t = model.scale.total * mix('t')
    r.set(id, { o: (m + t) / 2, d: (m - t) / 2, poss: a.poss, i: a.i })
  }
  const l = [...r.values()], all_ = l.reduce((a, x) => a + x.poss, 0)
  for (const k of ['o', 'd']) { const c = l.reduce((a, x) => a + x[k] * x.poss, 0) / all_; for (const x of l) x[k] -= c }
  return r
}

test('either every season has the player rating or none does yet', (t) => {
  t.diagnostic(`${docs.length} of ${all.length} season tables have it`)
  if (docs.length && docs.length < all.length) assert.fail(`only ${docs.map((d) => d.season).join(', ')}: run build.py --revalue on the rest`)
})

test('every rating, worked out a second time', { skip: !docs.length }, (t) => {
  let n = 0, worst = 0
  for (const d of docs) {
    const r = rating(d.season), v = d.values.prtg.r, L = d.rparts.lineups
    assert.equal(v.filter(M.ok).length, r.size, `${d.season}: how many men have one`)
    for (const x of r.values()) {
      const off = Math.abs(x.o + x.d + L[x.i] - v[x.i])
      worst = Math.max(worst, off); n++
      assert.ok(off < 0.25, `${d.season} ${d.players[x.i][C.name]}: ${(x.o + x.d + L[x.i]).toFixed(2)} against ${v[x.i]}`)
      if (d.season < '2024-25') assert.ok(Math.abs(x.o - d.values.prtg_o.r[x.i]) < 0.2 && Math.abs(x.d - d.values.prtg_d.r[x.i]) < 0.2, `${d.season} ${d.players[x.i][C.name]}: his halves`)
    }
  }
  t.diagnostic(`${n} player-seasons, the furthest ${worst.toFixed(3)} apart`)
  assert.ok(n > 70000, `only ${n} player-seasons`)
})

test('it adds up: the halves, the parts, and zero for the average possession', { skip: !docs.length }, () => {
  for (const d of docs) {
    const v = d.values.prtg.r, o = d.values.prtg_o.r, e = d.values.prtg_d.r
    let sum = 0, poss = 0
    d.players.forEach((p, i) => {
      if (!M.ok(v[i])) { assert.ok(!p[C.qual], `${d.season} ${p[C.name]}: qualified, no rating`); return }
      assert.ok(Math.abs(o[i] + e[i] - v[i]) < 0.051, `${d.season} ${p[C.name]}: ${o[i]} and ${e[i]} against ${v[i]}`)
      const parts = Object.values(d.rparts).reduce((a, c) => a + c[i], 0)
      assert.ok(Math.abs(parts - v[i]) < 0.16, `${d.season} ${p[C.name]}: his parts add up to ${parts}`)
      sum += v[i] * d.samples.poss[i]; poss += +d.samples.poss[i]
    })
    assert.ok(Math.abs(sum / poss) < 0.02, `${d.season}: the average possession is at ${sum / poss}`)
    if (d.season < '2024-25') assert.ok(d.rparts.lineups.every((x) => !x), `${d.season}: no lineups that season`)
  }
})

test('it is read against all of D1, whatever pool the reader picked', () => {
  const row = (id, pos, v) => { const p = []; p[C.id] = id; p[C.name] = id; p[C.pos] = pos; p[C.qual] = 1; p[C.conf] = '2'; p[C.age] = 20; return { p, v } }
  const people = [['a', 'Guard', 1], ['b', 'Guard', 2], ['c', 'Guard', 3], ['d', 'Guard', 9], ['e', 'Center', 4], ['f', 'Center', 5], ['g', 'Center', 6], ['h', 'Center', 7]].map((x) => row(...x))
  const doc = { season: '2025-26', players: people.map((m) => m.p), values: { prtg: { r: people.map((m) => m.v) } }, samples: { poss: people.map(() => 999) } }
  const st = { key: 'prtg', unit: 'sgn1', start: '2009-10', sample: 'poss', pool: 'all' }
  for (const poolName of ['pos', 'hm', 'conf', 'age', 'all']) {
    const r = M.row(doc, { min_pool: 2, high_major: ['2'] }, st, 7, { poolName })
    assert.deepEqual([r.pool.name, r.poolN, r.pct], ['all', 8, 81], poolName)
  }
  assert.equal(M.row(doc, { min_pool: 2, high_major: ['2'] }, { ...st, pool: undefined }, 7, { poolName: 'pos' }).poolN, 4)
})
