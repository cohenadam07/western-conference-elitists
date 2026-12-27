// Check for the player rating (pipeline/college/player_rating.py), CBB Savant's one-list rating for every position.
//
//   node --test tools/savant-cbb/rating.mjs        (part of check:savant-cbb and check:savant)
//   CBB_DIR=<a folder like public/cbb> node --test tools/savant-cbb/rating.mjs       the same, on files not published yet
//
// A second calculation, in JavaScript, of every player-season from the published tables, with nothing of the Python's
// but its weights: the ten box features, the team, his teammates' box, minutes, stars, position, the scale and the
// centring. The lineup step needs every stint, so here it is the published part; its own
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
const docs = all.filter((d) => d.values.prtg)
const model = json('pipeline/college/seed/player_rating.json'), beta = json('pipeline/college/seed/value_model.json').beta
const reg = gz(path.join(LIVE, 'registry.json.gz')), K = Object.fromEntries(reg.stats.map((s) => [s.key, s.k]))
const teamsOf = (s) => gz(path.join(existsSync(path.join(DIR, 'teams', `${s}.json.gz`)) ? DIR : LIVE, 'teams', `${s}.json.gz`)).teams

const STAT = { usg: ['usg', 'poss'], tp3r: ['tpar', 'n_fga'], ftr: ['ftr', 'n_fga'], ast: ['ast_pct', 'n_astd'], tov: ['tov_pct', 'n_u'], oreb: ['orb_pct', 'n_orbd'], dreb: ['drb_pct', 'n_drbd'], stl: ['stl_pct', 'dposs'], blk: ['blk_pct', 'n_blkd'] }
const num = (v) => (M.ok(v) ? +v : null)
function mean(ids, v, w) { let a = 0, b = 0; for (const i of ids) { const x = v(i), y = w(i) || 0; if (x !== null && y > 0) { a += x * y; b += y } } return b ? a / b : 0 }

/* one season's men: { id: { m, t, poss, i } }. rating.teams is his team's strength this season only, given while the
   published team ratings still lean on last season */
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
  const own = d.rating.teams
  const T = (own ? Object.entries(own).map(([id, [adjo, adjd]]) => ({ id, adjo, adjd })) : teamsOf(d.season)).filter((t) => M.ok(t.adjo) && M.ok(t.adjd)), mid = T.reduce((a, t) => a + t.adjo + t.adjd, 0) / T.length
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

/* the whole rating but the lineup step */
function rating(d) {
  const r = new Map()
  for (const [id, a] of season(d)) {
    const m = model.scale.margin * a.m, t = model.scale.total * a.t
    r.set(id, { o: (m + t) / 2, d: (m - t) / 2, poss: a.poss, i: a.i })
  }
  const l = [...r.values()], all_ = l.reduce((a, x) => a + x.poss, 0)
  for (const k of ['o', 'd']) { const c = l.reduce((a, x) => a + x[k] * x.poss, 0) / all_; for (const x of l) x[k] -= c }
  return r
}

test('either every season has the player rating or none does yet', (t) => {
  t.diagnostic(`${docs.length} of ${all.length} season tables have it`)
  /* Only the cloud publishes the season in progress. Until its first refresh with this version (it writes index.json's
     version), that one season may still be without; after it, never. */
  const idx = gz(path.join(LIVE, 'index.json.gz')), lack = all.filter((d) => !d.values.prtg).map((d) => d.season)
  if (docs.length && lack.length === 1 && lack[0] === idx.current && idx.version !== reg.version) return t.diagnostic(`${idx.current} waits for its first ${reg.version} refresh`)
  if (docs.length && docs.length < all.length) assert.fail(`only ${docs.map((d) => d.season).join(', ')}: run build.py --revalue on the rest`)
})

test('every rating, worked out a second time', { skip: !docs.length }, (t) => {
  let n = 0, worst = 0
  for (const d of docs) {
    const r = rating(d), v = d.values.prtg.r, L = d.rparts.lineups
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

test('it is this season only, and unsettled until he has played 10 games', { skip: !docs.length }, (t) => {
  let young = 0
  for (const d of docs) {
    assert.ok(!('history' in d.rparts) && !('past' in d.rating), `${d.season}: a part from past seasons`)
    d.players.forEach((p, i) => {
      assert.equal(d.samples.gp[i], p[C.gp], `${d.season} ${p[C.name]}: his games`)
      for (const key of ['prtg', 'prtg_o', 'prtg_d']) {
        const u = M.unsettled(d, { key, k: 10, sample: 'gp' }, i)
        assert.equal(u, p[C.gp] < 10 ? p[C.gp] : null, `${d.season} ${p[C.name]}`)
        if (key === 'prtg' && u !== null && p[C.qual]) young++
      }
    })
  }
  t.diagnostic(`${young} qualified player-seasons unsettled`)
})

test('likely to settle at: his games of it and two of the average', () => {
  const doc = { season: '2026-27', players: [], values: { prtg: { r: [12, 0, 6] } }, samples: { gp: [4, 12, 12] } }
  const st = { key: 'prtg', k: 10, pull: 2, sample: 'gp' }
  assert.equal(M.likely(doc, {}, st, 0, [0, 1, 2], {}), 10)              // (4 x 12 + 2 x 6) / 6
  assert.equal(M.likely(doc, {}, st, 1, [0, 1, 2], {}), null)
})

/* "Why it matters" (rating_proof.py): what its two files say, worked out again */
const PROOF = path.join(DIR, 'rating-proof.json.gz'), NOW = path.join(DIR, 'rating-proof-now.json.gz')
const judged = (d, m) => {
  let sq = 0, ok = 0, n = 0
  d.net.forEach((v, i) => { sq += ((d[m][i] - v) / 10) ** 2; for (let j = 0; j < i; j++) if (d.s[i] === d.s[j] && v !== d.net[j]) { n++; const x = (d[m][i] - d[m][j]) * (v - d.net[j]); ok += x > 0 ? 1 : x === 0 ? 0.5 : 0 } })
  return [Math.sqrt(sq / d.net.length), 100 * ok / n]
}

test('why it matters: the numbers the page gives, and the sentences it writes about them', { skip: !existsSync(PROOF) }, (t) => {
  const d = gz(PROOF), G = d.groups
  for (const m of ['rating', 'points', 'team']) {
    const [miss, pairs] = judged(d, m)
    assert.ok(Math.abs(miss - d.judge[m][0]) < 0.02 && Math.abs(pairs - d.judge[m][1]) < 0.2, `${m}: ${miss} and ${pairs} against ${d.judge[m]}`)
    t.diagnostic(`${m}: ${miss.toFixed(2)} off, ${pairs.toFixed(1)}% of pairs`)
  }
  assert.ok(d.judge.rating[0] < d.judge.team[0] && d.judge.team[0] < d.judge.points[0], 'the rating is no longer the best of the three: rewrite 05f-why.js')
  const sure = (k) => Math.abs(G[k][0]) > G[k][1]
  assert.ok(!sure('up') && !sure('side') && !sure('down'), 'the page says it is fair to men who change teams')
  assert.ok(sure('fr') && G.fr[0] < 0, 'the page says it sells freshmen short')
  assert.ok(sure('starweak') && G.starweak[0] > 0, 'the page says it is too kind to stars on weak teams')
  const off = (lo, hi) => { const i = d.new.map((v, k) => k).filter((k) => d.new[k] >= lo && d.new[k] < hi); return Math.sqrt(i.reduce((a, k) => a + ((d.rating[k] - d.net[k]) / 10) ** 2, 0) / i.length) }
  assert.ok(off(40, 101) > off(0, 10) + 0.3, 'the page says new faces are the hard part')
})

test('why it matters: every guess for the season in progress, from the published tables', { skip: !existsSync(NOW) }, (t) => {
  const d = gz(NOW), s = d.seasons[0], y = +s.slice(0, 4) - 1, last = `${y}-${String(y + 1).slice(2)}`, L = gz(PROOF).line
  const now = all.find((x) => x.season === s), was = all.find((x) => x.season === last)
  const old = new Map(), club = new Map(teamsOf(last).map((x) => [String(x.id), +x.net]))
  was.players.forEach((p, i) => { if (+was.samples.poss[i] > 0 && !old.has(p[C.id]) && M.ok(was.values.prtg.r[i])) old.set(p[C.id], +was.values.prtg.r[i]) })
  const sum = new Map(), seen = new Set()
  now.players.forEach((p, i) => {
    const w = +now.samples.poss[i] || 0
    if (!(w > 0) || seen.has(p[C.id])) return
    seen.add(p[C.id])
    const g = sum.get(p[C.team]) || { all: 0, fresh: 0, r: 0 }
    g.all += w
    if (old.has(p[C.id])) g.r += w * old.get(p[C.id]); else g.fresh += w
    sum.set(p[C.team], g)
  })
  let worst = 0
  d.t.forEach((k, i) => {
    const id = d.teams[k][0], g = sum.get(id), f = g.fresh / g.all, [a, b, c, e] = L.rating
    const x = a + b * 5 * g.r / g.all + c * f + e * f * club.get(id)
    worst = Math.max(worst, Math.abs(x - d.rating[i] / 10))
    assert.equal(Math.round(100 * f), d.new[i], `${d.teams[k][1]}: his new men's minutes`)
  })
  assert.ok(worst < 0.11, `a guess ${worst} off`)
  t.diagnostic(`${d.net.length} teams, the furthest ${worst.toFixed(3)} apart`)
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
