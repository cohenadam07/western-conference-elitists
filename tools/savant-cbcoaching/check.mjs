// Check for CBB Coaching Savant: the files pipeline/college/coaching/build.py writes under
// public/cbcs/, the page that draws them, and the connector section (api/_cbcoaching.js) that quotes them.
//
//   node --test tools/savant-cbcoaching/check.mjs        (npm run check:savant-cbcoaching)
//
// What it holds (spec §7 and §8 step 11):
//   1. the files are whole: the index, a page for every coach it lists, a team-season file for every
//      season row with a Rotation Map, the Data Room tables and the dictionary
//   2. the numbers are the page's: every stat is in the registry, percentiles sit in 1..99 and name a
//      pool, Leaders rows point at coaches with pages, the tree's mentors are coaches
//   3. the game rules: one head coach per team-game; team minutes in the stints = 200 + 25 per overtime;
//      team timeouts within the most any game allows (6 + 1 per overtime), in games where ESPN logged TV timeouts; challenges only from 2025-26,
//      at most two a game and a second only after a first that won
//   4. no CollegeBasketballData row is published raw (recruit ratings, portal rows, birthdates)
//   5. the connector answers every tool through a real MCP client against these very files (served
//      from a local HTTP server, .json answered from .json.gz), and its numbers are the files' and the
//      page's own math: career and season stats, Leaders, the tree, the similarity scores, the Data Room
//   6. the page's script parses and ends by starting itself; College Savant's page links back
//
// No network, no keys.

import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
// CBCS_CHECK_PUBLIC checks files built somewhere else, before they are published
const CB = path.join(process.env.CBCS_CHECK_PUBLIC || path.join(ROOT, 'public'), 'cbcs')
const readGz = (p) => JSON.parse(gunzipSync(readFileSync(p)).toString('utf8'))
const J = (rel) => readGz(path.join(CB, rel + '.gz'))

const index = J('index.json')
const stats = new Map(index.stats.map((s) => [s.key, s]))
const pages = Object.fromEntries(index.coaches.map((c) => [c.id, J(`c/${c.id}.json`)]))
const seasons = index.meta.seasons
const table = (t, s) => { const p = path.join(CB, 'data', t, `${s}.json.gz`); return existsSync(p) ? readGz(p) : null }

// ESPN's mislabelled challenge results: 11 of 158 second challenges in 2025-26 follow a first that,
// read from the parenthetical, failed (Rule 11-4.1.d allows a second only after a win).
const NOISE_SECOND_AFTER_LOSS = 11 / 158
// P(X >= k) for X ~ Binomial(n, p): the chance the noise alone gives k or more.
export function binomTail(k, n, p) {
  if (k <= 0) return 1
  let term = (1 - p) ** n, tail = 0                     // P(X = 0), then each next term from the last
  for (let i = 0; i <= n; i++) { if (i >= k) tail += term; term *= ((n - i) / (i + 1)) * (p / (1 - p)) }
  return Math.min(1, tail)                              // summed upward: exact in the small tail
}

// ---- 1 + 2 ------------------------------------------------------------------------------
test('the index lists every coach once and every coach has a page', () => {
  const ids = index.coaches.map((c) => c.id)
  assert.equal(new Set(ids).size, ids.length, 'a coach is listed twice')
  for (const id of ids) assert.ok(pages[id], `no page for ${id}`)
  assert.ok(index.coaches.filter((c) => c.hc).length > 2000, 'the index should hold every D1 head coach on record')
  assert.ok(index.meta.rules.career_pool >= 150, `the career pool is suspiciously small (${index.meta.rules.career_pool})`)
  for (const k of ['roster', 'parts', 'development', 'fit', 'resources']) assert.ok(index.meta.fits[k], `the ${k} fit is missing from meta`)
  assert.equal(index.meta.fits.roster.headline, true, 'the roster model is the headline only if it beat both baselines')
  assert.ok(index.meta.fits.roster.vs_last.ours_rmse < index.meta.fits.roster.vs_last.baseline_rmse)
  assert.ok(index.meta.fits.roster.vs_ap.ours_rmse < index.meta.fits.roster.vs_ap.baseline_rmse)
  assert.ok(Math.abs(index.meta.fits.development.check.weighted_mean_residual) < 0.05, 'development residuals do not sum to about zero')
})

test('every stat is in the registry, every percentile sits in 1..99 and names a pool', () => {
  let n = 0
  for (const [id, p] of Object.entries(pages)) {
    for (const [key, v] of Object.entries(p.career.stats)) {
      assert.ok(stats.get(key), `${id}: career stat ${key} is not in the registry`)
      if (v.pct != null) { assert.ok(v.pct >= 1 && v.pct <= 99, `${id} ${key}: ${v.pct}`); assert.ok(v.pool >= 2, `${id} ${key}: no pool`) }
      n++
    }
    if (!p.career.eligible) assert.ok(Object.values(p.career.stats).every((v) => v.pct == null), `${id}: ranked without being eligible`)
    for (const s of p.seasons) {
      for (const k of Object.keys(s.values)) assert.ok(stats.get(k), `${id} ${s.season}: ${k} not in the registry`)
      const pools = s.ranked ? index.league[s.season]?.pools || {} : s.live_pools || {}
      for (const [k, pct] of Object.entries(s.ranked ? s.pct : s.live_pct || {})) { assert.ok(pct >= 1 && pct <= 99, `${id} ${s.season} ${k}: ${pct}`); assert.ok(pools[k] >= 2, `${id} ${s.season} ${k}: no pool`) }
      if (!s.ranked) assert.equal(Object.keys(s.pct || {}).length, 0, `${id} ${s.season}: ranked under the line`)
      // B109: the season in progress is ranked provisionally all season, in one pool; a coach past 15 games used to
      // leave it for the finished-season pool, a handful of coaches in December ("75th percentile of 2")
      if (s.in_progress) assert.ok(!s.ranked, `${id} ${s.season}: the season in progress ranked as a finished one`)
    }
  }
  assert.ok(n > 10000, `only ${n} career stats`)
  for (const s of index.stats) for (const f of ['what', 'formula', 'source', 'sample', 'first']) assert.ok(s[f], `${s.key}: no ${f}`)
})

// B108: one man, one id. An id merged into another keeps only a forwarding page, to a coach the index lists;
// no two listed coaches with the same name carry the same Wikipedia article.
// the front page's file, recounted from the pages alone (pipeline/college/coaching/board.py)
test('the front page board says what the coach pages say, and its follows-the-coach dots recount', () => {
  const board = J('board.json')
  assert.equal(board.season, index.meta.current)
  assert.equal(board.through, index.meta.through, 'the board is older than the pages: run coaching/board.py')
  const now = Object.values(pages).filter((p) => p.seasons.some((s) => s.season === board.season))
  assert.deepEqual(board.coaches.map((c) => c.id), now.map((p) => p.id).sort())
  const want = { career: 0, now: 0 }, got = { career: 0, now: 0 }
  board.coaches.forEach((c, i) => {
    const p = pages[c.id], s = p.seasons.filter((x) => x.season === board.season).at(-1), pct = (s.ranked ? s.pct : s.live_pct) ?? {}
    assert.deepEqual([c.name, c.team, c.w, c.l], [p.name, s.team, s.w, s.l], c.id)
    for (const key of stats.keys()) {
      const life = p.career.stats[key], mine = { career: life?.v != null && [life.v, life.pct ?? null, life.pct == null ? life.early ?? null : null],
        now: s.values[key]?.[0] != null && [s.values[key][0], pct[key] ?? null, pct[key] == null ? s.early?.[key] ?? null : null] }
      for (const span of ['career', 'now']) {
        const col = board.stats[key]?.[span], cell = col && col.v[i] != null && [col.v[i], col.p[i], col.e?.[i] ?? null]
        assert.deepEqual(cell || null, mine[span] || null, `${c.id} ${span} ${key}`)
        want[span] += !!mine[span]; got[span] += !!cell
      }
    }
  })
  assert.deepEqual(got, want)
  assert.ok(got.now > 15000, `only ${got.now} numbers for this season`)
  for (const [key, n] of Object.entries(board.pools)) assert.ok(Object.values(pages).every((p) => !p.career.stats[key]?.pool || p.career.stats[key].pool === n), `${key}: the career pool`)

  // the dots: does a season's percentile repeat when he stays, and when he changes schools
  const rows = Object.values(pages).flatMap((p) => p.seasons.filter((s) => s.ranked && s.season !== board.season).map((s) => ({ y: +s.season.slice(0, 4), team: s.team, id: p.id, pct: s.pct })))
  const seat = Map.groupBy(rows, (r) => `${r.y} ${r.team}`), byCoach = Map.groupBy(rows, (r) => r.id)
  const corr = (ps) => {
    const m = (i) => ps.reduce((a, q) => a + q[i], 0) / ps.length, mx = m(0), my = m(1)
    const sum = (f) => ps.reduce((a, q) => a + f(q[0] - mx, q[1] - my), 0)
    return sum((x, y) => x * y) / Math.sqrt(sum((x) => x * x) * sum((_, y) => y * y))
  }
  let dotted = 0
  for (const key of stats.keys()) {
    const t = board.travels[key], stay = [], move = []
    for (const r of rows) {
      const next = seat.get(`${r.y + 1} ${r.team}`) || []
      if (seat.get(`${r.y} ${r.team}`).length === 1 && next.length === 1 && next[0].id === r.id && r.pct[key] != null && next[0].pct[key] != null) stay.push([r.pct[key], next[0].pct[key]])
    }
    for (const all of byCoach.values()) {
      const mine = all.toSorted((a, b) => a.y - b.y)
      for (let i = 1; i < mine.length; i++) if (mine[i].team !== mine[i - 1].team && mine[i].pct[key] != null && mine[i - 1].pct[key] != null) move.push([mine[i - 1].pct[key], mine[i].pct[key]])
    }
    assert.deepEqual([t.stay_n, t.move_n], [stay.length, move.length], `${key}: pairs`)
    if (stay.length < board.min_pairs || move.length < board.min_pairs) { assert.equal(t.level, null, `${key}: a level on too few pairs`); continue }
    assert.ok(Math.abs(t.stay - corr(stay)) < 0.0051 && Math.abs(t.move - corr(move)) < 0.0051, `${key}: ${t.stay} ${t.move} against ${corr(stay)} ${corr(move)}`)
    const low = Math.min(t.stay, t.move)
    assert.equal(t.level, low >= 0.3 ? 3 : low >= 0.15 ? 2 : 1, `${key}: level`)
    dotted++
  }
  assert.ok(dotted > 70, `only ${dotted} stats with a level`)
})

test('the conferences on the board are CBB Savant\'s, by its own names', () => {
  const cbb = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  const names = Object.fromEntries([...cbb.match(/var CONF=\{([^}]*)\}/)[1].matchAll(/(\d+): ?(["'])(.*?)\2/g)].map((m) => [m[1], m[3]]))
  assert.ok(Object.keys(names).length > 25)
  const board = J('board.json')
  const teams = new Map(readGz(path.join(ROOT, 'public', 'cbb', 'teams', `${board.season}.json.gz`)).teams.map((t) => [String(t.id), t]))
  for (const c of board.coaches) assert.equal(c.conf, names[teams.get(c.team)?.conf] ?? null, c.name)
})

test('every stat is on a card of its own subject, or on Every number', () => {
  const page = readFileSync(path.join(ROOT, 'public', 'college-basketball-coaching-savant.html'), 'utf8')
  const at = page.indexOf('const ROWS = {'), listed = page.slice(at, page.indexOf('};', at)).match(/'[a-z0-9_]+'/g).map((k) => k.slice(1, -1))
  assert.equal(new Set(listed).size, listed.length, 'a stat is on two cards')
  // the page may be a refresh ahead of the data: until 1.2.0's data is published its three habits, and nothing else, may be missing
  for (const k of listed) assert.ok(stats.get(k) || (!since(10200) && HABITS.includes(k)), `${k} is not in the registry`)
})

// 1.2.0's rotation habits, counted again from the published stints with none of habits.py's code
const HABITS = ['fives_g', 'h2_starters', 'late_swaps']
const since = (v) => index.meta.version.split('.').reduce((s, n) => s * 100 + +n, 0) >= v
test('the rotation habits recount from the Data Room stints, every coach and season', { skip: !since(10200) && `data is ${index.meta.version}` }, () => {
  let n = 0
  for (const season of seasons) {
    const d = table('stints', season)
    const tally = new Map()
    if (d) {
      const at = Object.fromEntries(d.cols.map((c, i) => [c, i])), games = new Map()
      for (const r of d.rows) if (r[at.coach]) { const k = `${r[at.gid]} ${r[at.team]} ${r[at.coach]}`; games.has(k) ? games.get(k).push(r) : games.set(k, [r]) }
      const add = (who, key, v) => { const k = `${who} ${key}`, t = tally.get(k) || [0, 0]; tally.set(k, [t[0] + v, t[1] + 1]) }
      for (const [k, rows] of games) {
        const who = k.slice(k.indexOf(' ') + 1), fives = new Set()
        let us = 0, them = 0, first = null, before = null, half = null, close = false, swaps = 0
        for (const r of rows) {
          const lead = us - them, five = r[at.five]
          us += r[at.pts]; them += r[at.opp_pts]
          if (r[at.start] <= r[at.end] || new Set(five).size !== 5) continue          // on the floor for some time
          first ??= five
          fives.add([...five].sort().join())
          if (r[at.period] === 2) {
            half ??= five.filter((p) => first.includes(p)).length
            if (Math.abs(lead) <= 8) {
              if (r[at.end] < 180) close = true
              if (r[at.start] <= 180 && before && five.some((p) => !before.includes(p))) swaps++
            }
            before = five
          }
        }
        if (first) add(who, 'fives_g', fives.size)
        if (half != null) add(who, 'h2_starters', half)
        if (close) add(who, 'late_swaps', swaps)
      }
    }
    for (const [id, p] of Object.entries(pages)) for (const s of p.seasons) if (s.season === season) for (const key of HABITS) {
      const t = tally.get(`${s.team} ${id} ${key}`), got = s.values?.[key]
      if (!t) { assert.equal(got, undefined, `${id} ${season} ${key}: a value with no games`); continue }
      assert.ok(got && got[1] === t[1] && Math.abs(got[0] - t[0] / t[1]) < 0.0002, `${id} ${season} ${s.team} ${key}: page ${got}, stints ${t[0] / t[1]} over ${t[1]}`)
      n++
    }
  }
  assert.ok(n > 3000, `only ${n} values recounted`)
})

test('a season with no NCAA Tournament field gives nobody a tournament rate', { skip: index.meta.version === '1.0.2' && 'files built before 1.1.0' }, () => {
  const field = new Set(), rated = new Set()
  for (const p of Object.values(pages)) for (const s of p.seasons) {
    if (s.tournament?.seed) field.add(s.season)
    if (s.values.ncaa_rate) rated.add(s.season)
  }
  assert.deepEqual([...rated].filter((s) => !field.has(s)), [])
})

test('merged ids forward to a listed coach, and no article is listed twice', () => {
  const listed = new Set(index.coaches.map((c) => c.id))
  for (const [old, kept] of Object.entries(index.moved || {})) {
    assert.ok(!listed.has(old), `${old}: merged into ${kept} but still listed`)
    assert.ok(listed.has(kept), `${old}: forwards to ${kept}, which is not listed`)
    assert.equal(J(`c/${old}.json`).moved_to, kept, `${old}: its page does not forward to ${kept}`)
  }
  const byWiki = new Map()
  for (const [id, p] of Object.entries(pages)) {
    const w = p.bio?.wiki_url
    if (!w || !p.career?.all_time?.g) continue
    const k = p.name + '|' + w
    assert.ok(!byWiki.has(k), `${id} and ${byWiki.get(k)}: one article, two coaches (${w})`)
    byWiki.set(k, id)
  }
})

// Added Dec 2026 (B124): a staff season both the team-season infobox and the biography listed counted twice, in
// "N seasons on D1 staffs before it" (Tommy Lloyd's 20 Gonzaga seasons read 39) and in each head coach's count
// under Lineage, which is also what picks the suggested mentor (Shaka Smart's one season under Oliver Purnell
// read 2 and tied Keith Dambrot's two). Every count must be the number of distinct seasons it names.
test('staff seasons are counted as seasons: the bio\'s count and every Lineage count match the seasons listed', () => {
  for (const [id, p] of Object.entries(pages)) {
    const first = p.bio?.first_hc
    const before = new Set((p.assistant || []).filter((a) => !first || a.season < first).map((a) => a.season))
    assert.equal(p.bio?.assistant_seasons_before ?? 0, before.size, `${id}: ${p.bio?.assistant_seasons_before} seasons on staffs before his first head job, ${before.size} listed`)
    const L = p.lineage || {}
    for (const u of L.under || []) assert.equal(u[2], new Set(u[3]).size, `${id}: ${u[2]} seasons under ${u[0]}, ${new Set(u[3]).size} listed`)
    for (const u of L.later || []) assert.equal(u[2], new Set(u[3]).size, `${id}: ${u[2]} later seasons under ${u[0]}, ${new Set(u[3]).size} listed`)
    if (L.mentor) {
      const top = (L.under || [])[0]
      assert.equal(top?.[0], L.mentor, `${id}: the suggested mentor is not the head coach he served under most`)
      assert.equal(L.seasons, top[2], `${id}: the mentor's ${L.seasons} seasons, ${top[2]} listed`)
    }
  }
})

// Python's round(): half to even. 100 * midrank / n lands on .5 often enough to matter.
const roundHalfEven = (x) => { const f = Math.floor(x), d = x - f; return d > 0.5 ? f + 1 : d < 0.5 ? f : (f % 2 === 0 ? f : f + 1) }
// modules.pct_rank: midrank percentile, held to 1..99; fewer than two in the pool ranks nobody.
export function pctRank(pairs) {
  const vals = pairs.map(([, v]) => v).sort((a, b) => a - b), n = vals.length, out = new Map()
  if (n < 2) return out
  const lower = (v) => { let lo = 0, hi = n; while (lo < hi) { const m = (lo + hi) >> 1; if (vals[m] < v) lo = m + 1; else hi = m } return lo }
  const upper = (v) => { let lo = 0, hi = n; while (lo < hi) { const m = (lo + hi) >> 1; if (vals[m] <= v) lo = m + 1; else hi = m } return lo }
  for (const [id, v] of pairs) { const lo = lower(v), hi = upper(v); out.set(id, Math.min(99, Math.max(1, roundHalfEven((100 * (lo + 0.5 * (hi - lo))) / n)))) }
  return out
}

// Added Dec 2026: every finished season's sec_poss percentiles ran backwards (built while the registry
// still said lower = True). Recomputing every stored season percentile from the published values catches
// any stat whose stored ranks disagree with the registry's direction, threshold or pool.
test('finished seasons: every stored percentile is the registry\'s own ranking of the published values', () => {
  const ming = index.meta.rules.min_season_games
  const units = new Map()                                   // season -> [{ id, s }]
  for (const [id, p] of Object.entries(pages)) {
    for (const s of p.seasons || []) {
      if (s.season === index.meta.current) continue
      if (!units.has(s.season)) units.set(s.season, [])
      units.get(s.season).push({ id: `${id}|${s.team}`, s })
    }
  }
  const wrong = new Map()                                   // stat -> [count, first example]
  const miss = (k, msg) => { const w = wrong.get(k) || [0, msg]; w[0]++; wrong.set(k, w) }
  let cells = 0
  for (const [season, us] of units) {
    const pools = new Map()
    for (const u of us) {
      if ((u.s.g || 0) < ming) continue
      for (const [k, vn] of Object.entries(u.s.values || {})) {
        const st = stats.get(k)
        if (!st || vn == null || vn[0] == null || vn[1] < st.thr) continue
        if (!pools.has(k)) pools.set(k, [])
        pools.get(k).push([u.id, st.lower ? -vn[0] : vn[0]])
      }
    }
    const ranks = new Map([...pools].map(([k, pairs]) => [k, pctRank(pairs)]))
    for (const u of us) {
      const stored = u.s.pct || {}
      for (const [k, r] of ranks) {
        if (!r.has(u.id)) continue
        cells++
        if (stored[k] !== r.get(u.id)) miss(k, `${season} ${u.id} ${k}: stored ${stored[k]}, the values give ${r.get(u.id)}`)
      }
      for (const [k, p] of Object.entries(stored)) {
        if (p != null && !ranks.get(k)?.has(u.id)) miss(k, `${season} ${u.id} ${k}: stored ${p}, but not in the pool`)
      }
    }
  }
  assert.ok(cells > 100000, `only ${cells} season percentiles checked`)
  assert.equal(wrong.size, 0, [...wrong].map(([k, [n, ex]]) => `${k}: ${n} off (e.g. ${ex})`).join('\n'))
})

test('Leaders rows point at coaches with pages; every board names its pool; the tree is made of coaches', () => {
  for (const b of index.leaders) {
    assert.ok(b.pool && b.pool.length > 10, `${b.id}: pool`)
    for (const r of b.rows) if (r.id) assert.ok(pages[r.id], `${b.id}: ${r.name} has no page`)
  }
  for (const [id, n] of Object.entries(index.tree.nodes)) {
    if (n.mentor) assert.ok(index.tree.nodes[n.mentor], `${id}: mentor ${n.mentor} is not a node`)
    for (const k of n.kids) assert.equal(index.tree.nodes[k]?.mentor, id, `${id}: kid ${k} does not name him`)
  }
})

test('a team-season file for every season row with a Rotation Map; Data Room tables for every season', () => {
  for (const [id, p] of Object.entries(pages)) for (const s of p.seasons) if (s.rotation) {
    const f = path.join(CB, 't', `${s.team}-${s.season}.json.gz`)
    assert.ok(existsSync(f), `${id} ${s.season}: no team-season file`)
    const e = readGz(f).coaches.find((x) => x.coach === id)
    assert.ok(e && e.rotation, `${id} ${s.season}: not in its team-season file`)
    for (const r of e.rotation.rows) { assert.equal(r.played.length, 40); assert.ok(r.played.every((v) => v >= 0 && v <= 100)); for (const [a, b] of r.windows) for (let m = a; m <= b; m++) assert.ok(r.played[m] >= 60, `${id} ${s.season} ${r.name}: window minute ${m} at ${r.played[m]}`) }
  }
  for (const s of seasons.filter((x) => x >= '2013-14')) for (const t of ['games', 'decisions', 'roster_moves']) assert.ok(table(t, s), `no ${t} table for ${s}`)
  for (const s of seasons.filter((x) => x >= '2023-24')) for (const t of ['stints', 'units', 'rotation']) assert.ok(table(t, s), `no ${t} table for ${s}`)
  const d = J('data/dictionary.json')
  for (const t of ['games', 'decisions', 'stints', 'units', 'rotation', 'roster_moves', 'programs']) assert.ok(d.tables[t]?.cols?.length, `the dictionary lacks ${t}`)
  for (const s of seasons.filter((x) => x >= '2013-14')) { const g = table('games', s); assert.deepEqual(g.cols, d.tables.games.cols, `${s}: games columns differ from the dictionary`) }
})

// ---- 3. the rules --------------------------------------------------------------------------
test('one head coach per team-game', () => {
  // B128 (Dec 2026): a team-season whose coach list names a school or two men in one name ("Lamar Cardinals", "Chris
  // Holtmann/Jake Diebler") is credited to no one, and its games carry no coach. That is the only blank allowed: the
  // programs table, published beside these, has to give the season no single coach, and then no game of it has one.
  const prog = J('data/programs.json'), P = (k) => prog.cols.indexOf(k), onRecord = new Map()
  for (const r of prog.rows) { const k = r[P('season')] + '|' + r[P('team')]; if (!onRecord.has(k)) onRecord.set(k, new Set()); if (r[P('coach')]) onRecord.get(k).add(r[P('coach')]) }
  const noOne = new Set([...onRecord].filter(([, c]) => c.size !== 1).map(([k]) => k))
  for (const s of seasons.filter((x) => x >= '2013-14')) {
    const g = table('games', s), I = (k) => g.cols.indexOf(k)
    const seen = new Set(), named = new Set(), blank = new Set()
    for (const r of g.rows) {
      const k = r[I('gid')] + '|' + r[I('team')]
      assert.ok(!seen.has(k), `${s}: team-game ${k} has two rows`)
      seen.add(k)
      const ts = s + '|' + r[I('team')]
      if (r[I('coach')]) named.add(ts); else blank.add(ts)
      assert.ok(r[I('coach')] || noOne.has(ts), `${s}: ${k} has no head coach, and the programs table gives the season one`)
    }
    for (const ts of blank) assert.ok(!named.has(ts), `${ts}: some of its games have a coach and some do not`)
  }
})

test('team minutes in the stints are 200 a game plus 25 per overtime', () => {
  for (const s of seasons.filter((x) => x >= '2023-24')) {
    const st = table('stints', s), g = table('games', s)
    const ot = new Map(g.rows.map((r) => [r[g.cols.indexOf('gid')], r[g.cols.indexOf('ot')]]))
    const I = (k) => st.cols.indexOf(k)
    const sec = new Map()
    for (const r of st.rows) { const k = r[I('gid')] + '|' + r[I('team')]; sec.set(k, (sec.get(k) || 0) + (r[I('start')] - r[I('end')]) * r[I('five')].length) }
    let ok = 0
    for (const [k, v] of sec) { const want = 200 + 25 * (ot.get(k.split('|')[0]) || 0); ok += Math.abs(v / 60 - want) <= 1 }
    assert.ok(ok / sec.size >= 0.995, `${s}: ${(100 * ok / sec.size).toFixed(2)}% of team-games add to 200 + 25 per OT`)
  }
})

test('timeouts and challenges sit inside each season\'s rules', () => {
  for (const s of seasons.filter((x) => x >= '2013-14')) {
    const d = table('decisions', s), g = table('games', s), I = (k) => d.cols.indexOf(k)
    const ot = new Map(g.rows.map((r) => [r[g.cols.indexOf('gid')], r[g.cols.indexOf('ot')]]))
    const to = new Map(), ch = new Map()
    for (const r of d.rows) {
      const k = r[I('gid')] + '|' + r[I('team')]
      if (String(r[I('kind')]).startsWith('timeout') && r[I('tv_logged')] === 1) to.set(k, (to.get(k) || 0) + 1)
      else if (r[I('kind')] === 'challenge') { (ch.get(k) || ch.set(k, []).get(k)).push(r) }
    }
    let over = 0
    for (const [k, n] of to) over += n > 6 + (ot.get(k.split('|')[0]) || 0)
    // games where ESPN logged the TV timeouts separately (the stats use only these); measured Nov 6 2026:
    // 16 of 9,048 team-games over in 2013-14, 5 a season after, none from 2021-22
    assert.ok(over / Math.max(1, to.size) <= 0.002, `${s}: ${over} of ${to.size} team-games over the most timeouts any game allows (6 + 1 per OT)`)
    if (s < '2025-26') assert.equal(ch.size, 0, `${s}: challenges before the men's challenge existed`)
    let pairs = 0, after_loss = 0
    for (const [k, rows] of ch) {
      assert.ok(rows.length <= 2, `${s} ${k}: ${rows.length} challenges`)
      if (rows.length === 2) { pairs++; after_loss += rows[0][I('challenge_won')] !== 1 }
    }
    // A second challenge is allowed only after a first that won (Rule 11-4.1.d). Read from the
    // parenthetical, 11 of 158 pairs in 2025-26 still break it on every signal ESPN gives: feed noise,
    // listed in the build notes. So the test is whether a season's count is more than that noise can
    // explain: one-sided binomial at ESPN's measured rate, 11/158, failing below p = 0.01. A fixed bound
    // did not hold up: "no more than 2 below 30 pairs" failed 2026-27 at 3 of 11 (p = 0.036 at that rate,
    // nothing wrong), and "8% from 30 pairs" passes or fails a few pairs either side of the same noise.
    // The reading this guards against, the timeout clause, broke it 41 of 158 times (p = 1e-13).
    const p = binomTail(after_loss, pairs, NOISE_SECOND_AFTER_LOSS)
    assert.ok(p >= 0.01, `${s}: ${after_loss} of ${pairs} second challenges follow a failed first; ESPN's noise (${(100 * NOISE_SECOND_AFTER_LOSS).toFixed(1)}%) explains that with p = ${p.toPrecision(2)} (fails below 0.01)`)
  }
})

// ---- 4. nothing from CBBD raw ------------------------------------------------------------
test('against the spread: covers and losses fit inside the games with a line, and the page\'s ATS rate agrees', () => {
  // Nov 2026: `covered` was the roster model's places filled (out of 5), published beside spread_g, and
  // read as covers (Jon Scheyer 2026-27: covered 5, spread_g 2). It is now covers; the roster figure is roster_places.
  let n = 0
  for (const [id, p] of Object.entries(pages)) {
    for (const sr of p.seasons || []) {
      const x = sr.exp
      if (!x || x.spread_g == null) continue
      const tag = `${id} ${sr.season} ${sr.team}`
      n++
      for (const k of ['covered', 'ats_l']) assert.ok(Number.isInteger(x[k]) && x[k] >= 0, `${tag}: ${k} ${x[k]}`)
      assert.ok(x.covered <= x.spread_g, `${tag}: covered ${x.covered} > spread_g ${x.spread_g}`)
      assert.ok(x.covered + x.ats_l <= x.spread_g, `${tag}: ${x.covered}-${x.ats_l} against the spread in ${x.spread_g} games with a line`)
      if (x.roster_places != null) assert.ok(x.roster_places >= 0 && x.roster_places <= 5, `${tag}: roster_places ${x.roster_places}`)
      // the page's ATS stat counts this coach's games without pushes: never more than the team's decided ones,
      // and the same rate when he coached all of them
      const a = sr.values?.ats
      if (a && a[1] != null) {
        const decided = x.covered + x.ats_l
        assert.ok(a[1] <= decided, `${tag}: ATS stat on ${a[1]} games, team decided ${decided}`)
        if (a[1] === decided && decided) assert.ok(Math.abs(a[0] - 100 * x.covered / decided) < 0.15, `${tag}: ATS ${a[0]} vs ${x.covered}/${decided}`)
      }
    }
  }
  assert.ok(n > 1000, `only ${n} coach-seasons with a line`)
})

test('no CollegeBasketballData row is published raw', () => {
  const banned = /"(committedTo|athleteId|heightInches|weightPounds|dateOfBirth|sourceId|yearsRemaining|eligibility|rrating|rating)"\s*:/
  const walk = (d) => { for (const f of readdirSync(d, { withFileTypes: true })) { const p = path.join(d, f.name); if (f.isDirectory()) walk(p); else if (f.name.endsWith('.gz')) { const s = gunzipSync(readFileSync(p)).toString('utf8'); assert.ok(!banned.test(s), `${path.relative(CB, p)} carries a CBBD field`) } } }
  walk(CB)
})

// ---- 5. the connector --------------------------------------------------------------------
let server, client, mod
before(async () => {
  server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split('?')[0])
    const f = path.join(ROOT, 'public', url)
    const p = existsSync(f) ? f : existsSync(f + '.gz') ? f + '.gz' : null
    if (!p) { res.statusCode = 404; return res.end('not found') }
    res.setHeader('content-type', 'application/json'); res.end(p.endsWith('.gz') ? gunzipSync(readFileSync(p)) : readFileSync(p))
  })
  await new Promise((r) => server.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  mod = await import('../../api/_cbcoaching.js')
  const srv = new McpServer({ name: 't', version: '0' })
  const { tools: dataroomTools } = await import('../../api/_dataroom.js')
  for (const t of [...mod.tools, ...dataroomTools]) srv.registerTool(t.name, t.config, async (a) => { try { const { text, structured } = await t.run(a); return { content: [{ type: 'text', text }], structuredContent: structured } } catch (e) { return { isError: true, content: [{ type: 'text', text: e.message }] } } })
  const [a, b] = InMemoryTransport.createLinkedPair()
  await srv.connect(a)
  client = new Client({ name: 'check', version: '0' })
  await client.connect(b)
})
after(async () => { await client?.close(); server?.close() })
const call = async (name, args) => { const r = await client.callTool({ name, arguments: args }); return { ...r, text: r.content.map((c) => c.text).join('\n') } }

test('the seven tools are declared and listed', async () => {
  const names = (await client.listTools()).tools.map((t) => t.name).sort()
  // Nov 2026: the Data Room moved to the shared savant_data / savant_dictionary (sport cbb, coaching_<name>)
  assert.deepEqual(names, ['cbb_coaching_fit', 'cbb_coaching_leaders', 'cbb_coaching_tree', 'cbb_get_coach_profile', 'cbb_search_coaches', 'savant_data', 'savant_dictionary'])
  for (const t of mod.tools) assert.ok(t.config.description.length <= 700, `${t.name}: description over 700 characters`)
})

test('search finds coaches by name and by id, and says so when it finds nobody', async () => {
  const top = index.coaches.filter((c) => c.eligible).slice(0, 25)
  for (const c of top) {
    const r = await call('cbb_search_coaches', { query: c.name })
    assert.ok(!r.isError && r.structuredContent.coaches.some((x) => x.id === c.id), `${c.name}: ${r.text.slice(0, 200)}`)
  }
  const r = await call('cbb_search_coaches', { query: 'zzqxv' })
  assert.ok(!r.isError && r.structuredContent.count === 0)
})

test('the profile quotes the page: career stats and the current season\'s, value for value and percentile for percentile', async () => {
  const sample = index.coaches.filter((c) => c.eligible).slice(0, 40).concat(index.coaches.filter((c) => c.active && !c.eligible).slice(0, 10))
  for (const c of sample) {
    const p = pages[c.id]
    const r = await call('cbb_get_coach_profile', { coach: c.id })
    assert.ok(!r.isError, `${c.id}: ${r.text.slice(0, 300)}`)
    const S = r.structuredContent
    if (p.career.eligible) for (const row of S.career_stats) { const v = p.career.stats[row.key]; assert.equal(row.value, v.v, `${c.id} ${row.key}`); assert.equal(row.percentile, v.pct ?? null, `${c.id} ${row.key} pct`); assert.equal(row.pool_size, v.pool ?? null) }
    const sr = p.seasons.find((x) => x.season === index.meta.current) || p.seasons[p.seasons.length - 1]
    if (sr && S.season) {
      assert.equal(S.season.season, sr.season)
      const x = S.season.expectation
      if (x?.spread_g != null) assert.ok(x.covered <= x.spread_g && x.covered + x.ats_l <= x.spread_g, `${c.id} ${sr.season}: connector says ${x.covered}-${x.ats_l} in ${x.spread_g} with a line`)
      const pct = sr.ranked ? sr.pct : sr.live_pct || {}
      for (const g of ['rotation', 'game_management', 'identity', 'development', 'roster_building', 'tournament', 'resources', 'context']) for (const row of S[g]?.stats || []) { assert.equal(row.value, sr.values[row.key][0], `${c.id} ${sr.season} ${row.key}`); assert.equal(row.percentile, pct[row.key] ?? null, `${c.id} ${sr.season} ${row.key} pct`) }
    }
  }
})

// Will Wade's 2023-24 read +8.4 above the roster, the whole team's figure, where the page said +6.1; in season the
// block stopped at the last bundle push.
test('the roster line is his own games, in both halves, as the page has it', async () => {
  const far = []
  for (const c of index.coaches) for (const s of pages[c.id].seasons) { const v = s.values.w_roster; if (v && Math.abs((s.exp?.w_roster ?? 99) - v[0]) >= 0.2) far.push([c.id, s.season]) }
  const pick = [...far.filter(([, s]) => s !== index.meta.current), ...far.filter(([, s]) => s === index.meta.current).slice(0, 6), ['bill-self', '2018-19']]
  assert.ok(pick.some(([id, s]) => id === 'will-wade' && s === '2023-24'), 'Will Wade 2023-24 is one of them')
  for (const [id, season] of pick) {
    const sr = pages[id].seasons.find((x) => x.season === season), v = sr.values.w_roster, r = await call('cbb_get_coach_profile', { coach: id, season, group: 'identity' })
    assert.ok(!r.isError, r.text.slice(0, 200))
    const x = r.structuredContent.season.expectation, line = r.text.split('\n').find((l) => l.startsWith('Roster model'))
    assert.ok(Math.abs(x.w_roster - v[0]) < 0.006 && Math.abs(x.exp_w - (sr.w - v[0])) < 0.006 && x.exp_games === v[1], `${id} ${season}: ${JSON.stringify(x)} against ${v}`)
    const said = line?.match(/ ([\d.]+) expected wins in his (\d+) games; ([+−-]?[\d.]+) above the roster/)
    assert.ok(said, `${id} ${season}: ${line}`)
    assert.ok(Math.abs(+said[1] - x.exp_w) < 0.0501 && +said[2] === v[1] && Math.abs(+said[3].replace('−', '-') - x.w_roster) < 0.0501, `${id} ${season}: ${line}`)
  }
})

test('Leaders and the tree are the index\'s own', async () => {
  const r = await call('cbb_coaching_leaders', { board: 'all', limit: 10 })
  assert.ok(!r.isError)
  for (const b of r.structuredContent.boards) { const ib = index.leaders.find((x) => x.id === b.id); b.rows.forEach((row, i) => { assert.equal(row.name, ib.rows[i].name); assert.equal(row.display, ib.rows[i].display) }) }
  const withKids = Object.entries(index.tree.nodes).filter(([, n]) => n.kids.length).slice(0, 10)
  for (const [id, n] of withKids) { const t = await call('cbb_coaching_tree', { coach: id, depth: 1 }); assert.ok(!t.isError); assert.deepEqual(t.structuredContent.branch.map((b) => b.id).sort(), [...n.kids].sort()) }
})

test('similar players: the connector\'s scores are the page\'s and College Savant\'s cards\'', async () => {
  const F = J('fit.json'), PF = J('player-fits.json')
  assert.ok(['fit score', 'similar players under him'].includes(F.label))
  assert.equal(F.label, index.meta.fits.fit.ships_as)
  let n = 0
  for (const [cid, p] of Object.entries(pages)) {
    if (!p.fits?.rows?.length || n >= 8) continue
    n++
    const r = await call('cbb_coaching_fit', { coach: cid, limit: 10 })
    assert.ok(!r.isError, r.text)
    r.structuredContent.players.forEach((x, i) => { assert.equal(x.id, p.fits.rows[i].eid); assert.equal(x.match, p.fits.rows[i].match) })
    for (const row of p.fits.rows.slice(0, 3)) {
      const P = F.players[row.eid], sys = F.systems[cid][P[0]]
      assert.equal(mod.fitScore(mod.fitDistance(P[3], sys[0]), F.scale), row.match, `${cid} ${row.eid}: the connector's math differs from the build's`)
    }
  }
  assert.ok(n >= 5, 'too few current coaches with similar players')
  const eids = Object.keys(PF.rows).slice(0, 15)
  for (const e of eids) {
    const r = await call('cbb_coaching_fit', { player: e, limit: 5 })
    assert.ok(!r.isError, r.text)
    assert.deepEqual(r.structuredContent.coaches.map((c) => [c.id, c.match]), PF.rows[e], `${e}: the connector's coaches differ from the card's`)
  }
})

test('the Data Room hands back the file\'s rows, filtered and paged', async () => {
  const s = '2025-26', g = table('games', s)
  const r = await call('savant_data', { sport: 'cbb', table: 'coaching_games', season: s, filters: [{ column: 'team', op: 'eq', value: '150' }], limit: 500 })
  assert.ok(!r.isError, r.text)
  const want = g.rows.filter((x) => x[g.cols.indexOf('team')] === '150')
  assert.equal(r.structuredContent.total_matching, want.length)
  assert.deepEqual(r.structuredContent.rows, want.slice(0, 500))
  const d = await call('savant_dictionary', { sport: 'cbb', table: 'coaching_stats' })
  assert.ok(!d.isError && d.structuredContent.stats.length === index.stats.length)
  const bad = await call('savant_data', { sport: 'cbb', table: 'coaching_stints', season: '2015-16' })
  assert.ok(bad.isError && /2023-24/.test(bad.text), 'a season without lineups should say when they begin')
})

// ---- 6. the pages ----------------------------------------------------------------------------
test('the page parses, reads /cbcs and starts itself; College Savant links back', () => {
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-coaching-savant.html'), 'utf8')
  const js = html.slice(html.indexOf('<script>') + 8, html.lastIndexOf('</script>'))
  assert.doesNotThrow(() => new Function(js))
  assert.ok(/const BASE = '\/cbcs';/.test(js))
  assert.ok(/init\(\);\s*$/.test(js.trim() + '\n'))
  const cbb = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.ok(cbb.includes('/cbb-coaching-savant'), 'College Savant does not link to the coaching page')
  assert.ok(cbb.includes("loadCB('player-fits.json')") && cbb.includes("loadCB('links.json')"))
})

test('1.0.2: two players of one surname on a chart are named apart, as in CBB Savant\'s lineups', () => {
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-coaching-savant.html'), 'utf8')
  const from = html.indexOf('const LAST_SUFFIX'), to = html.indexOf('\n', html.indexOf('const labeler ='))
  const { shortNames, labeler } = new Function(`${html.slice(from, to)}; return { shortNames, labeler }`)()
  assert.deepEqual(shortNames(['Al Boozer', 'Cayden Boozer', 'Isaiah Evans']), ['A. Boozer', 'C. Boozer', 'Evans'])
  assert.deepEqual(shortNames(['Cameron Boozer', 'Cayden Boozer', 'Patrick Ngongba II']), ['Cameron Boozer', 'Cayden Boozer', 'Ngongba'])
  // Duke 2025-26's pairs chart: both Boozers are among its men
  const T = readGz(path.join(ROOT, 'public', 'cbcs', 't', '150-2025-26.json.gz')), e = T.coaches[0]
  const men = e.men.slice(0, 12).map((m) => T.names[String(m)])
  const nl = labeler(men)
  assert.equal(nl('Cameron Boozer'), 'Cameron Boozer')
  assert.equal(nl('Cayden Boozer'), 'Cayden Boozer')
  assert.equal(nl('Isaiah Evans'), 'Evans')
  assert.equal(new Set(men.map(nl)).size, men.length, 'every label on the chart is different')
  for (const re of [/const nl = labeler\(men\.map\(pname\)\), name = p => nl\(pname\(p\)\);/, /const unames = ids => shortNames\(ids\.map\(pname\)\);/, /const mvl = labeler\(/, /const dvl = labeler\(all\.map\(r => r\[2\]\)\);/]) assert.match(html, re)
})

test('B129: a career record says how many of his seasons it adds up, and a coach with none on file reads none', async () => {
  // Dec 2026: the W-L added up only the seasons with a record on file and said nothing: Jay Wright read 519-197 over
  // 28 seasons (his 7 at Hofstra have none; the books say 642-282) and Ray Meyer 0-0 over 42.
  const recS = (p) => new Set((p.records || []).filter((x) => x.w != null).map((x) => x.season)).size
  const allS = (p) => new Set((p.records || []).map((x) => x.season)).size
  const some = Object.values(pages).filter((p) => p.records && recS(p) > 0 && recS(p) < allS(p)).sort((a, b) => (allS(b) - recS(b)) - (allS(a) - recS(a)) || (a.id < b.id ? -1 : 1))
  const none = Object.values(pages).filter((p) => p.records && p.records.length > 1 && recS(p) === 0).sort((a, b) => allS(b) - allS(a) || (a.id < b.id ? -1 : 1))
  assert.ok(some.length > 100 && none.length > 100, `${some.length} coaches with a gap, ${none.length} with no record at all`)
  for (const p of some.slice(0, 5)) {
    const r = await call('cbb_get_coach_profile', { coach: p.id, group: 'career' })
    assert.ok(!r.isError, r.text.slice(0, 200))
    assert.match(r.text, new RegExp(`in the ${recS(p)} of his ${allS(p)} seasons with a record on file`), `${p.name}: ${r.text.split('\n')[2]}`)
    assert.equal(r.structuredContent.all_time.seasons_with_record, recS(p))
  }
  for (const p of none.slice(0, 5)) {
    const r = await call('cbb_get_coach_profile', { coach: p.id, group: 'career' })
    const line = r.text.split('\n').find((x) => x.startsWith('Head coach'))
    assert.match(line, new RegExp(`no record on file for his ${allS(p)} seasons`), `${p.name}: ${line}`)
    assert.doesNotMatch(line, /0–0/, `${p.name}: ${line}`)
  }
  const page = readFileSync(path.join(ROOT, 'public', 'college-basketball-coaching-savant.html'), 'utf8')
  assert.ok(page.includes('OF ${at.seasons} SEASONS') && page.includes('No record on file for any of his'), 'the page names the gap on the statline')
  // the search box and the tree read the index's all_rec_seasons through recLine
  const m = page.match(/function recLine\(r\)\{[\s\S]*?\n\}/)
  assert.ok(m, 'recLine is on the page')
  const recLine = new Function(`${m[0]}; return recLine`)()
  assert.equal(recLine({ all_w: 519, all_l: 197, all_seasons: 28, all_rec_seasons: 21 }), '519–197 in 21 of 28 seasons')
  assert.equal(recLine({ all_w: 0, all_l: 0, all_seasons: 42, all_rec_seasons: 0 }), '42 seasons, no record on file')
  assert.equal(recLine({ all_w: 264, all_l: 177, all_seasons: 14, all_rec_seasons: 14 }), '264–177, 14 seasons')
  assert.equal(recLine({ all_w: 264, all_l: 177, all_seasons: 14 }), '264–177, 14 seasons')     // an index before the count
  assert.ok(!/\$\{c\.all_w\}–\$\{c\.all_l\}, \$\{c\.all_seasons\} seasons/.test(page) && !/\$\{r\.all_w\}–\$\{r\.all_l\}, \$\{r\.all_seasons\} season/.test(page), 'no W–L over every season left on the page')
})

// The season chart's hover, tick and bar read the exp block, which is the whole team's: McNeese under Will Wade read
// +8.4 beside the table's +6.1, and in season the block stops at the last bundle push, behind the record.
test('the season chart sets his wins against the roster over his own games, and a missing conference record is not 0-0', () => {
  const page = readFileSync(path.join(ROOT, 'public', 'college-basketball-coaching-savant.html'), 'utf8')
  const fn = (name) => { const m = page.match(new RegExp(`function ${name}\\([\\s\\S]*?\\n\\}`)); assert.ok(m, `${name} is on the page`); return m[0] }
  const line = page.match(/function confRec\(s\)\{.*\}/)
  assert.ok(line, 'confRec is on the page')
  const { ownRoster, seasonTipHTML, confRec } = new Function(`const miss = v => v == null, signed = v => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1), esc = x => x, teamName = x => x, pbox = x => 'p' + x, ROUND_L = {};
    ${fn('ownRoster')}; ${fn('seasonTipHTML')}; ${line[0]}; return { ownRoster, seasonTipHTML, confRec }`)()
  const s = { w: 20, l: 4, values: { w_roster: [6, 24] }, exp: { exp_w: 22, w_roster: 8 } }                    // made up: his 24 games of the team's 34
  const own = ownRoster(s)
  assert.deepEqual(own, { over: 6, exp_w: 14, g: 24 })
  const tip = seasonTipHTML({ season: '2023-24', team: 'T', w: 20, l: 4, g: 24, exp: s.exp, own })
  assert.match(tip, /expected 14\.0 wins \(58\.3%\) → <b>\+6\.0<\/b> above the roster/)
  assert.doesNotMatch(tip, /22\.0|8\.0/)
  assert.equal(ownRoster({ w: 3, values: {} }), null)
  assert.doesNotMatch(seasonTipHTML({ season: '2023-24', team: 'T', w: 3, l: 1, g: 4, exp: s.exp, own: null }), /roster model/)
  const chart = fn('renderCareerChart')
  assert.ok(!/exp\?*\.(exp_w|w_roster)/.test(chart) && /r\.own\.exp_w \/ r\.own\.g/.test(chart), 'the tick and the bar use his own games too')
  assert.equal(confRec({ cw: 12, cl: 4 }), '12–4')
  assert.equal(confRec({ cw: 0, cl: 0 }), '0–0')                                                               // before league play
  assert.match(confRec({ cw: null, cl: null }), />not tracked</)
  // counted from the games where ESPN's standings leave the team out: marked in the table, and the note says why
  const { confNote } = new Function(`const esc = x => x, teamName = x => 'Made-up ' + x; ${fn('confNote')}; return { confNote }`)()
  assert.equal(confRec({ cw: 7, cl: 11, conf_src: 'games' }), '7–11†')
  assert.match(confNote([{ season: '2021-22', team: 'T', conf_src: 'games' }, { season: '2022-23', team: 'T' }]), /† conference record counted from the games, because ESPN's standings leave the team out: Made-up T 2021-22</)
  assert.equal(confNote([{ season: '2022-23', team: 'T' }]), '')
  assert.ok(/confNote\(S\)/.test(fn('renderSeasons')), 'the note is under the table')
})

// Adam, Dec 21 2026: a coach's bars fill from his first season, an early read against the ranked coaches. The
// files carry it from the first refresh after this shipped; until then there is nothing to hold.
test('an early read never sits beside a percentile, is 1 to 99, and leaves no active coach a blank career bar', () => {
  const all = Object.values(pages).filter((p) => p.career)
  if (!all.some((p) => p.seasons.some((r) => r.early))) return
  for (const p of all) {
    for (const [key, v] of Object.entries(p.career.stats)) {
      if (v.early == null) continue
      assert.ok(v.pct == null, `${p.id} ${key}: ranked and an early read at once`)
      assert.ok(Number.isInteger(v.early) && v.early >= 1 && v.early <= 99 && v.pool >= 2, `${p.id} ${key}: early read ${v.early}`)
    }
    for (const r of p.seasons) {
      const ranked = (r.ranked ? r.pct : r.live_pct) || {}
      for (const [key, e] of Object.entries(r.early || {})) {
        assert.ok(ranked[key] == null, `${p.id} ${r.season} ${key}: ranked and an early read at once`)
        assert.ok(Number.isInteger(e) && e >= 1 && e <= 99, `${p.id} ${r.season} ${key}: early read ${e}`)
      }
    }
  }
  // the second calculation: each season's early reads again, by counting, from the published pages alone
  const sign = (key) => (stats.get(key).lower ? -1 : 1)
  const pools = new Map()
  const rows = all.flatMap((p) => p.seasons.map((r) => [p.id, r]))
  for (const [, r] of rows) {
    for (const key of Object.keys((r.ranked ? r.pct : r.live_pct) || {})) {
      const id = `${r.season}|${key}`
      if (!pools.has(id)) pools.set(id, [])
      pools.get(id).push(sign(key) * r.values[key][0])
    }
  }
  for (const [id, r] of rows) {
    for (const [key, e] of Object.entries(r.early || {})) {
      const pool = pools.get(`${r.season}|${key}`), v = sign(key) * r.values[key][0]
      const p = (100 * (pool.filter((x) => x < v).length + 0.5 * pool.filter((x) => x === v).length)) / pool.length
      assert.ok(Math.abs(e - Math.min(99, Math.max(1, p))) <= 0.5001, `${id} ${r.season} ${key}: early read ${e}, counted ${p}`)
    }
  }
  for (const c of index.coaches.filter((x) => x.active && pages[x.id])) {
    for (const [key, v] of Object.entries(pages[c.id].career.stats)) assert.ok(v.pct != null || v.early != null || !v.pool, `${c.id} ${key}: a blank career bar`)
  }
})
