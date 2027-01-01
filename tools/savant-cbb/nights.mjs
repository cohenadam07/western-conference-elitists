// Check for what Adam's walk through CBB Savant on Dec 30, 2026 added or fixed: one player's one game on its own page (every number of that
// night, his usual, its place among his games, his score), what a player has won, who a defense slows down, typing a team, bars that start from zero, the freshman
// switch, Home in the sidebar, and one owner for every name on the page. Each number is worked out a second way, by other code or by hand.
//
//   node --test tools/savant-cbb/nights.mjs        (part of check:savant-cbb and check:savant)
import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, cpSync, appendFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const CBB = path.join(ROOT, 'public', 'cbb')
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))).toString('utf8'))
const current = read('index').current
const near = (a, b, by, why) => assert.ok(Math.abs(a - b) <= by, `${why}: ${a} against ${b}`)
const fn = (name) => { const i = html.indexOf(`\nfunction ${name}(`); assert.ok(i > 0, name); const e = html.indexOf('\n', i + 1), one = html.slice(i + 1, e); return /\}\s*(\/\/.*)?$/.test(one) && one.split('{').length === one.split('}').length ? one : html.slice(i + 1, html.indexOf('\n}', i) + 2) }
const onDay = (md) => `${+current.slice(0, 4) + (md < '07' ? 1 : 0)}-${md}`      // a game log's '12-30' as 2026-12-30
const COLS = ['gid', 'date', 'opp', 'home', 'neutral', 'pf', 'pa', 'min', 'pts', 'fgm', 'fga', 'm3', 'a3', 'ftm', 'fta', 'reb', 'ast', 'tov', 'stl', 'blk', 'pfl', 'start', 'nd', 'post']
const logOf = (T, ix) => (T.log[ix] || []).map((g) => { const o = Object.fromEntries(COLS.map((k, i) => [k, g[i]])); return { ...o, counts: !o.nd && o.min > 0 } })
/* his team's shots, trips and turnovers, and its minutes, in each game */
const teamNights = (T) => { const o = {}; for (const L of Object.values(T.log)) for (const g of L) { const t = (o[g[0]] ||= [0, 0]); t[0] += g[10] + 0.44 * g[14] + g[17]; t[1] += Math.max(0, g[7] || 0) } return o }

/* ---------- one player, one game ---------- */
test('Motiejus Krivas at St. John’s, Dec 5, 2026, by hand', () => {
  const T = read('t/2026-27/12'), ix = T.roster.findIndex((r) => String(r[0]) === '5174954'), L = logOf(T, ix), g = L.find((x) => String(x.gid) === '401909745'), tm = teamNights(T)
  L.forEach((x) => { [x.tp, x.tm] = tm[x.gid] })
  // the box: 12 points on 5 of 12, 0 of 1 from three, 2 of 4 at the line, 10 rebounds, 3 assists, 2 turnovers, 1 steal, 2 blocks, 4 fouls in 31 minutes; Arizona lost 62 to 64
  const v = Object.fromEntries(M.night(L, g).map((r) => [r.key, r.v]))
  assert.deepEqual([v.pts, v.reb, v.ast, v.tov, v.stl, v.blk, v.pfl, v.min, v.fga, v.a3, v.fta, g.pf, g.pa], [12, 10, 3, 2, 1, 2, 4, 31, 12, 1, 4, 62, 64])
  near(v.ts, 43.17, 0.01, 'true shooting: 12 / (2 x (12 + .475 x 4))'); near(v.efg, 41.67, 0.01, '5 / 12'); near(v.fg2, 45.45, 0.01, '5 / 11')
  assert.equal(v.fg3, 0); assert.equal(v.ft, 50); near(v.pts40, 15.48, 0.01, '12 x 40 / 31'); near(v.reb40, 12.9, 0.01, '10 x 40 / 31')
})

test('by hand: his usual is his other games, a made-up man', () => {
  const g = (gid, min, pts, fgm, fga, tov, o = {}) => ({ gid, min, pts, fgm, fga, m3: 0, a3: 0, ftm: 0, fta: 0, reb: 0, ast: 0, tov, stl: 0, blk: 0, pfl: 0, tp: 70, tm: 200, counts: true, ...o })
  const L = [g('a', 20, 10, 5, 10, 1), g('b', 20, 20, 10, 12, 2), g('c', 40, 30, 15, 38, 3), g('d', 20, 30, 15, 20, 0), g('x', 20, 99, 40, 40, 0, { counts: false }), g('y', 0, 0, 0, 0, 0)]
  const N = Object.fromEntries(M.night(L, L[3]).map((r) => [r.key, r]))
  assert.equal(N.pts.usual, 20, '(10 + 20 + 30) / 3: not itself, not the game that does not count, not the one he sat')
  assert.equal(N.efg.usual, 50, '30 of 60, every shot counted, where the average of the nights is 57.6'); assert.equal(N.efg.v, 75)
  assert.equal(N.pts40.usual, 30, '60 points in 80 minutes'); assert.equal(N.pts40.v, 60)
  assert.deepEqual([N.pts.place, N.pts.of], [1, 4]); assert.deepEqual([N.tov.place, N.tov.v, N.tov.kind], [1, 0, 'low'], 'the fewest turnovers is first')
  near(N.usg.v, 100 * 20 * 40 / (20 * 70), 1e-9, 'usage: 20 plays of the 35 while he was on')
  assert.equal(N.fg3.v, null, 'no threes taken is not 0%'); assert.equal(N.fg3.place, null)
  assert.ok(!N.score, 'no game score on file, no row'); assert.equal(M.night(L.slice(2), L[3]), null, 'one other game is not a usual')
})

test('every night of the season: places and gaps, counted a second way', () => {
  let nights = 0
  for (const id of ['12', '2599', '356', '248', '150', '242', '2250']) {
    const T = read(`t/${current}/${id}`), tm = teamNights(T)
    T.roster.forEach((_, ix) => {
      const L = logOf(T, ix); L.forEach((x) => { [x.tp, x.tm] = tm[x.gid] })
      for (const g of L) {
        const N = M.night(L, g); if (!N) continue
        nights++
        const o = L.filter((x) => x.gid !== g.gid && x.counts), sum = (k) => o.reduce((a, x) => a + x[k], 0)
        for (const r of N) {
          if (['pts', 'reb', 'ast', 'stl', 'blk', 'tov', 'pfl'].includes(r.key)) {
            near(r.usual, sum(r.key) / o.length, 1e-9, r.key)
            const all = o.map((x) => x[r.key]).concat(g[r.key]).sort((a, b) => (r.kind === 'low' ? a - b : b - a)); assert.equal(r.place, all.indexOf(g[r.key]) + 1, `${id} ${g.gid} ${r.key}`)
          }
          if (['ts', 'fg2', 'fg3', 'ft', 'usg'].includes(r.key) && r.v != null) assert.ok(r.v >= 0 && r.v <= (r.key === 'ts' ? 151 : 100), `${id} ${g.gid} ${r.key} ${r.v}`)
          if (r.place != null) assert.ok(r.place >= 1 && r.place <= r.of && r.of <= o.length + 1)
          assert.ok(r.z == null || (Number.isFinite(r.z) && Math.sign(r.z) === Math.sign(r.diff)))
        }
      }
    })
  }
  assert.ok(nights > 300, `${nights} nights`); console.log(`${nights} nights`)
})

test('a man’s score for every game is the Best games score, which other code (next_refresh.py) works out', () => {
  let n = 0, off = 0
  const B = read('next/best-games'), k = Object.fromEntries(B.cols.map((c, i) => [c, i])), T = new Map(), R = new Map(), G = new Map()
  for (const r of [...B.season, ...B.week, ...B.all, ...B.march]) {
    const s = r[k.season], f = `next/wild-${s}`; if (!existsSync(path.join(CBB, f + '.json.gz'))) continue
    if (!R.has(s)) { R.set(s, read(f).rate); T.set(s, read('teams/' + s).teams) }
    const id = `${s}/${r[k.team_id]}`; if (!G.has(id)) G.set(id, M.gameScores(R.get(s), T.get(s), read('t/' + id)))
    const v = G.get(id)[r[k.gid]]?.[r[k.player_id]]; if (v == null) continue
    n++; off = Math.max(off, Math.abs(v - r[k.score])); near(v, r[k.score], 0.6, `${r[k.player]} ${r[k.date]}`)
  }
  assert.ok(n >= 100, `${n} games compared`); console.log(`${n} games, ${off.toFixed(2)} apart at most`)
})

test('the page opens a night, links to it, and never calls a missing number zero', () => {
  assert.ok(/night-/.test(html) && html.includes('function vNight('))
  assert.ok(html.includes("href=\"#night-'") && html.includes('Every number from this game'), 'from his game log and from the game’s page')
  assert.ok(fn('nightTable').includes("v==null?'—'"))
  const word = new Function(fn('nightWord') + ';return nightWord')(), w = (z, place, of = 14) => word({ z, place, of })
  assert.deepEqual([w(2, 1), w(-2, 14), w(1.5, 2), w(0.5, 6), w(0, 7), w(-0.8, 8), w(-0.8, 12), w(-1.5, 13)], ['His best game of the season.', 'His worst game of the season.', 'A hot night.', 'Better than usual.', 'About his usual.', 'Worse than usual.', 'A cold night.', 'A cold night.'])
})

/* ---------- who a defense slows down ---------- */
/* The file is rebuilt once a day and says through when; tonight's box scores go up before it, so they are left out here (B673). */
test('points and shots against each position, worked out again here from every team’s box scores', () => {
  const D = read('next/matchups'), d = read('s/' + current), pos = new Map(d.players.map((p) => [String(p[C.id]), p[C.pos]])), men = new Map()
  for (const t of read('teams/' + current).teams) {
    const T = read(`t/${current}/${t.id}`)
    for (const ix of Object.keys(T.log)) { const id = String(T.roster[ix][0]), L = logOf(T, ix).filter((g) => !g.nd && g.min >= 10 && D.teams[g.opp] !== undefined && g.date && onDay(g.date) <= D.through); if (D.pos.includes(pos.get(id))) men.set(id + '/' + t.id, L.map((g) => ({ ...g, id, opp: String(g.opp), pos: pos.get(id), site: g.neutral ? 0 : g.home ? 1 : -1 }))) }
  }
  const by = new Map(); for (const L of men.values()) for (const g of L) by.set(g.id, (by.get(g.id) || []).concat(g))
  const N = [...by.values()].filter((L) => L.length >= 8).flat(); near(N.length, D.nights, 0.01 * D.nights, 'nights')
  for (const s of ['pts', 'fga']) {
    const me = {}, op = {}; let site = 0; const add = (o, k, a, b) => { const x = (o[k] ||= [0, 0]); x[0] += a; x[1] += b }
    for (const g of N) { me[g.id] = 0; op[g.opp] = 1 }
    for (let r = 0; r < 25; r++) {
      let a = {}; for (const g of N) add(a, g.id, g[s], g.min * op[g.opp] * (1 + site * g.site)); for (const k in a) me[k] = a[k][0] / a[k][1]
      a = {}; for (const g of N) add(a, g.opp, g[s], g.min * me[g.id] * (1 + site * g.site)); for (const k in a) op[k] = a[k][0] / a[k][1]
      let u = 0, v = 0; for (const g of N) { const e = g.min * me[g.id] * op[g.opp]; u += g.site * (g[s] - e); v += g.site ** 2 * e } site = u / v
    }
    const a = {}; for (const g of N) add(a, g.opp + g.pos, g[s], g.min * me[g.id] * (1 + site * g.site))
    let off = 0, n = 0
    for (const [t, r] of Object.entries(D.teams)) D.pos.forEach((q, i) => { const x = a[t + q]; if (!x || r[s][0][i] == null) return; n++; off = Math.max(off, Math.abs(100 * (x[0] / x[1] - 1) - r[s][0][i])) })
    assert.ok(n > 1200, `${n}`); assert.ok(off < 0.2, `${s}: ${off.toFixed(2)} apart`); console.log(`${s}: ${n} numbers, ${off.toFixed(2)} points of a percent apart at most`)
  }
})

test('what to expect is never wilder than what happened, and the card says so in plain words', () => {
  const D = read('next/matchups')
  const src = html.slice(html.indexOf('\nvar SLW='), html.indexOf('\nfunction slowCard(')), F = new Function('clamp', src + ';return {pcs:pcs,slWord:slWord,slPlace:slPlace}')((v, a, b) => Math.max(a, Math.min(b, v)))
  assert.deepEqual([F.pcs(-13.3), F.pcs(4.2), F.pcs(-0.2), F.slWord(-29.7), F.slWord(3), F.slWord(0.3)], ['−13%', '+4%', '0%', '30% less than usual', '3% more than usual', 'about their usual'])
  const T = Object.keys(D.teams), f = (t) => t.pts[1][3], hard = T.reduce((a, b) => (f(D.teams[b]) < f(D.teams[a]) ? b : a)), easy = T.reduce((a, b) => (f(D.teams[b]) > f(D.teams[a]) ? b : a))
  assert.ok(F.slPlace(D, hard, f) > 99 - 1 && F.slPlace(D, easy, f) < 2, 'the hardest is reddest')
  for (const t of T) assert.ok(D.teams[t].n.every(Number.isInteger) && D.teams[t].games >= 5)
  assert.ok(html.includes('No defense we tested makes one position miss more than another'))
})

test('the line about pace: only for a team clearly fast or slow, never against the numbers over it', () => {
  const F = new Function('esc', fn('paceLine') + ';return paceLine')((s) => s), up = [1, 1, 1, 1], down = [-1, -1, -1, -1]
  /* by hand, Dec 29, 2026, D1 at 70.2: Illinois 78.7, 12.1% faster; Iowa 62.2, 11.4% slower; 73.6 is 4.8%, which reads 5; 73.2 is 4.3% */
  assert.equal(F('Illinois', 78.7, 70.2, [11.9, 7.8, 12.3, 12.5]), 'Illinois plays fast, so everybody gets about 12% more chances.')
  assert.equal(F('Iowa', 62.2, 70.2, down), 'Iowa plays slow, so everybody gets about 11% fewer chances.')
  assert.match(F('A', 73.6, 70.2, up), /5% more/); assert.equal(F('A', 73.2, 70.2, up), ''); assert.equal(F('A', 78.7, 70.2, down), ''); assert.equal(F('A', undefined, 70.2, up), ''); assert.equal(F('A', 78.7, undefined, up), '')
  /* the pace itself, a second way: possessions and seconds of every lineup, against what the same opponents usually play at */
  const D = read('next/matchups'), tb = read('teams/' + current), own = {}, opp = {}
  for (const t of tb.teams) { const T = read(`t/${current}/${t.id}`), s = (T.fives || []).reduce((a, x) => [a[0] + x[1], a[1] + (x[2] + x[3]) / 2], [0, 0]); if (s[0]) own[t.id] = 2400 * s[1] / s[0]; opp[t.id] = T.results.map((g) => String(g[2])) }
  let n = 0, off = 0
  for (const t of tb.teams) {
    const r = D.teams[t.id]; if (!r || !own[t.id] || !F(t.name, t.tempo, tb.tempo, r.fga[1])) continue
    const o = opp[t.id].map((x) => own[x]).filter(Boolean), v = 100 * (own[t.id] / (o.reduce((a, b) => a + b, 0) / o.length) - 1), w = 100 * (t.tempo / tb.tempo - 1)
    n++; off = Math.max(off, Math.abs(v - w)); assert.ok(v * w > 0, `${t.name}: ${w.toFixed(1)} and ${v.toFixed(1)}`)
  }
  assert.ok(n > 40 && off < 6, `${n} teams, ${off.toFixed(1)} apart at most`); console.log(`${n} teams get the line, ${off.toFixed(1)} points of a percent apart at most`)
})

/* ---------- who beats them ---------- */
test('the best nights against each team, worked out again here from every team’s box scores', () => {
  const D = read('next/matchups'), K = Object.fromEntries(D.best.map((c, i) => [c, i])), R = read('next/wild-' + current).rate, tb = read('teams/' + current).teams, by = {}, box = {}
  for (const t of tb) {
    const T = read(`t/${current}/${t.id}`), S = M.gameScores(R, tb, T)
    for (const ix of Object.keys(T.log)) { const id = String(T.roster[ix][0]); for (const g of logOf(T, ix)) { const s = S[g.gid]?.[id]; if (s != null) (by[id] ||= []).push({ id, s, g, opp: String(g.opp), team: String(t.id) }) } }
  }
  const vs = {}; for (const L of Object.values(by)) if (L.length >= 8) { const sum = L.reduce((a, x) => a + x.s, 0); for (const x of L) if (x.g.min >= 10) { x.usual = (sum - x.s) / (L.length - 1); x.gap = x.s - x.usual; (vs[x.opp] ||= []).push(x) } }
  let n = 0, off = 0, up = 0, all = 0
  for (const [t, r] of Object.entries(D.teams)) {
    const V = vs[t] || []; near(V.length, r.up[1], 3, t); near(V.filter((x) => x.gap > 0).length, r.up[0], 4, t); up += r.up[0]; all += r.up[1]
    assert.equal(new Set(r.best.map((b) => b[0])).size, r.best.length)
    const top = Math.max(...V.map((x) => x.gap)); if (r.best.length) near(r.best[0][K.score] - r.best[0][K.usual], top, 0.8, t)
    for (const b of r.best) { const x = V.find((q) => q.id === b[K.player_id] && String(q.g.gid) === b[K.gid]); assert.ok(x, `${t} ${b[0]}`); n++; off = Math.max(off, Math.abs(x.s - b[K.score]), Math.abs(x.usual - b[K.usual])); assert.deepEqual([x.g.pts, x.g.reb, x.g.ast, x.team], [b[K.pts], b[K.reb], b[K.ast], b[K.team_id]]) }
  }
  assert.ok(n > 1500 && off < 0.6, `${n} nights, ${off.toFixed(2)} apart at most`); near(100 * up / all, D.up, 0.6); console.log(`${n} nights, ${off.toFixed(2)} apart at most`)
})

test('who beats them: the card leads with the positions, and never sells one big night as a pattern', () => {
  const src = html.slice(html.indexOf('\nvar SLW='), html.indexOf('\nfunction slowCard(')) + ['beatUp', 'beatSay', 'beatEx', 'slAmt', 'slEx'].map(fn).join(''), F = new Function('clamp', 'acAnd', src + ';return {beatUp,beatSay,beatEx,slAmt,slEx}')((v) => v, (L) => L.join(' and '))
  const r = (pts, fga = [0, 0, 0, 0]) => ({ pts: [[], pts], fga: [[], fga] })
  const so = (a, n = [20, 20, 20, 20]) => ({ pts: [a, [-4.2, -4.7, -7.9, -1.9]], fga: [[], []], n })
  /* Oklahoma on Dec 29, 2026: the forecast has nobody, but centers have scored 6% more so far, and that is what the card has to say */
  assert.equal(F.beatSay(so([-1.8, -13, -24.5, 5.5])), '<b>Centers, so far.</b>'); assert.equal(F.beatEx(so([-1.8, -13, -24.5, 5.5], [43, 21, 16, 10]), 3), 'So far this season, over 10 nights. Next time we expect 2% fewer points than usual.')
  assert.equal(F.beatEx(so([1, 1, 1, 1], [1, 1, 1, 6]), 3), 'So far this season, over only 6 nights. Next time we expect 2% fewer points than usual.')
  assert.equal(F.beatSay(so([4, -1, 9, 1])), '<b>Forwards and guards, so far.</b>'); assert.match(F.beatSay(so([4, 5, 9, 3])), /Every position, so far\.<\/b> Forwards most/)
  assert.match(F.beatSay(so([2, -1, 0, 1])), /Nobody by much/); assert.match(F.beatSay(so([-2, -1, 0.3, null])), /No position, so far\..*Too few nights to judge centers\./)
  /* every team: a position that is 3% up or more is always named */
  const D = read('next/matchups'), T = Object.values(D.teams); let named = 0
  for (const t of T) { const up = t.pts[0].map((v, i) => [v, i]).filter(([v]) => v != null && Math.round(v) >= 3), say = F.beatSay(t).split('</b>')[0].toLowerCase(); if (up.length) { named++; for (const [, i] of up) assert.ok(up.length === 4 || say.includes(['guards', 'wings', 'forwards', 'centers'][i]), say) } else assert.match(say, /nobody by much|no position/) }
  console.log(`${named} of ${T.length} teams have a position at least 3% up`)
  assert.equal(F.slEx(r([-8, -6, -4, -9], [8, 7, 12, 2])), 'How to read it: the next center they play should score 9% fewer points than he usually does, on 2% more shots, for the same minutes.')
  assert.ok(html.includes('<th class="r">Predicted scoring</th><th class="r">Predicted volume</th>'))
  assert.ok(html.includes('A big night doesn’t mean he has their number'))
})

/* ---------- what he has won ---------- */
test('the accolades are what the season files say', () => {
  assert.match(execFileSync('node', [path.join(ROOT, 'tools/savant-cbb/accolades.mjs'), '--check'], { encoding: 'utf8' }), /up to date/)
  assert.ok(!JSON.stringify(read('accolades')).includes(`"${current}"`), 'the season in progress is worked out on the page, not saved')
})

/* ---------- the fixes ---------- */
test('typing a team: a saint, a dot or an apostrophe makes no difference', () => {
  const teams = Object.fromEntries(read('search').teams.map((t) => [String(t[0]), { name: t[1] }]))
  const i = html.indexOf('\nvar plain=function(x)'), src = html.slice(i, html.indexOf('\n', i + 1))
  const find = new Function('TEAMS', fn('fold') + ';function tname(id){return TEAMS[id].name;}' + src + '\n' + fn('findTeams') + ';return function(q){return findTeams(q,Object.keys(TEAMS)).map(tname);}')(teams)
  for (const q of ['st joh', 'st. john’s', "saint john's", 'St Johns']) assert.equal(find(q)[0], "St. John's", q)
  assert.equal(find('duke')[0], 'Duke'); assert.equal(find('arizona')[0], 'Arizona'); assert.ok(find('texas a&m').length >= 1); assert.deepEqual(find('zzz'), [])
  for (const t of Object.values(teams)) assert.ok(find(t.name).includes(t.name), t.name)
  assert.ok(!/<select[^>]*id="ld[ao]"/.test(html) && html.includes("ldPick('lda'") && html.includes("ldPick('ldo'"))
})

test('a bar below zero runs left of the zero line, and a worse number runs further left', () => {
  const zero = new Function(fn('zeroBars') + ';return zeroBars')(), at = (h) => [h.match(/left:([-\d.]+)%;width:([\d.]+)%/).slice(1).map(Number), +h.match(/<u style="left:([\d.]+)%/)[1]]
  // Rice's portal class, the card Adam caught: -3.2, -1.8 and -0.8
  const b = zero([-3.2, -1.8, -0.8]), [a, m, s] = [-3.2, -1.8, -0.8].map((v) => at(b(v)))
  for (const [[l, w], z] of [a, m, s]) { assert.equal(z, 100); near(l + w, z, 0.11, 'ends at the zero line') }
  assert.ok(a[0][0] < m[0][0] && m[0][0] < s[0][0], 'the worst starts furthest left')
  const c = zero([4, -2]), [[l, w], z] = at(c(4)); near(l, z, 0.11, 'a plus starts at the line'); near(w, 66.7, 0.1, 'to scale'); near(at(c(-2))[0][0], 0, 0.11, 'to scale')
  assert.equal(at(zero([5, 2])(5))[1], 0, 'all plus: the line is at the left edge')
  assert.ok(fn('madeOf').includes('zeroBars(') && html.split('zeroBars(').length >= 4, 'the rating’s parts and the portal class both use it')
})

test('the rotation map’s circle has a name of its own, and is as wide as its square', () => {
  assert.ok(fn('rmShow').includes("classList.add('rmon')") && !/rmr[^"'{]*\.sel\b/.test(html), '.sel is the menus’ class: 40 pixels tall')
  assert.match(html, /\.rmr i\.rmon\{[^}]*aspect-ratio:1;border-radius:50%/)
})

test('Home is first in the sidebar and lit on the home page; freshmen are a switch on Savant value', () => {
  const nav = html.slice(html.indexOf('<nav class="nav"'), html.indexOf('</nav>', html.indexOf('<nav class="nav"')))
  assert.equal(nav.match(/data-k="(\w+)"/)[1], 'home'); assert.ok(html.includes("navMark('home')") || /navMark\(/.test(html))
  assert.ok(html.includes("seg('fro',[['0','Everyone'],['1','Freshmen']]") && html.includes('+freshSwitch(d)+'))
})

test('no two things on the page have one name: a second one silently replaces the first (B614)', () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'cbbnames-')), run = () => execFileSync('python3', [path.join(dir, 'tools/savant-cbb/assemble.py'), '--out', path.join(dir, 'x.html')], { encoding: 'utf8', stdio: 'pipe' })
  for (const p of ['tools/savant-cbb/assemble.py', 'tools/savant-cbb/page-src', 'tools/themes']) cpSync(path.join(ROOT, p), path.join(dir, p), { recursive: true })
  assert.match(run(), /wrote/)
  appendFileSync(path.join(dir, 'tools/savant-cbb/page-src/05t-night.js'), 'var zzOk=1,CLN=[null];\n')
  assert.throws(run, /CLN: 05h-lists\.js and 05t-night\.js/)
  // and the menu it emptied: every class of the season is one the page has a word for
  const d = read('s/' + current); assert.deepEqual([...new Set(d.players.filter((p) => p[C.qual]).map((p) => p[C.cls]).filter(Boolean))].filter((c) => !M.CLASS[c]), [])
})

/* Adam, Dec 30, 2026: Back landed on the right page, zoomed in. The zoom was left over from the search box. */
test('a tap on the search box never leaves an iPhone zoomed in, and Android keeps its pinch', () => {
  const src = html.slice(html.indexOf('\nfunction noTapZoom('), html.indexOf('\nnoTapZoom(navigator')), was = /<meta name="viewport" content="([^"]+)"/.exec(html)[1]
  const f = new Function('getComputedStyle', src + ';return noTapZoom')(() => ({ fontSize: '14px' }))
  /* the page's viewport line, and the listeners it asked for; run twice, because the site's menu does the same */
  const on = (userAgent, maxTouchPoints) => { const m = { content: was }, L = {}, doc = { querySelector: () => m, addEventListener: (t, g) => { (L[t] = L[t] || []).push(g) } }; const how = f({ userAgent, maxTouchPoints }, doc); f({ userAgent, maxTouchPoints }, doc); return { how, meta: m.content, L } }
  assert.ok(!/maximum-scale|user-scalable/.test(was), 'the page itself never forbids a pinch')
  const ip = 'Mozilla/5.0 (iPhone; CPU iPhone OS 19_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)', mac = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/19.1 Safari/605.1.15'
  for (const [ua, t] of [[ip + ' Version/19.1 Mobile/15E148 Safari/604.1', 5], [mac, 5]]) { const r = on(ua, t); assert.equal(r.how, 'page'); assert.equal(r.meta, was + ', maximum-scale=1', ua) }
  for (const [ua, t] of [['Mozilla/5.0 (Linux; Android 16; Pixel 9) Chrome/140 Mobile', 5], [mac, 0]]) { const r = on(ua, t); assert.equal(r.how, 'none'); assert.equal(r.meta, was, ua) }
  /* inside X or Instagram the pinch stays, and the tapped box alone goes to 16px until it is left */
  const r = on(ip + ' Mobile/15E148 Twitter for iPhone', 5); assert.equal(r.how, 'box'); assert.equal(r.meta, was)
  let left; const box = { style: { fontSize: '', setProperty(k, v) { this.fontSize = v } }, closest: (q) => (q === 'label' ? null : box), addEventListener: (t, g) => { left = g } }
  for (const g of [...r.L.mousedown, ...r.L.focusin]) g({ target: box })
  assert.equal(box.style.fontSize, '16px'); left(); assert.equal(box.style.fontSize, '')
})
