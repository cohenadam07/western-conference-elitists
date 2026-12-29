// Check for CBB Savant's March odds, Best games, NBA chances, a player's What's next tab and what a team is made of
// (page-src/05j-next.js, public/cbb/next/, research/cbb-next/).
//
//   node --test tools/savant-cbb/next.mjs        (part of check:savant-cbb)
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { translate as study } from '../../research/cbb-next/translate/translate.mjs'

const ROOT = path.resolve(import.meta.dirname, '../..'), CBB = path.join(ROOT, 'public', 'cbb')
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))).toString('utf8'))
const near = (a, b, d, m) => assert.ok(Math.abs(a - b) <= d, `${m || ''} ${a} is not within ${d} of ${b}`)
const cols = (d) => Object.fromEntries(d.cols.map((c, i) => [c, i]))
const sum = (l, f) => l.reduce((s, x) => s + f(x), 0)
const current = read('index').current

test('March odds: every run fills 76 places, crowns one champion, and nobody goes further without getting in', () => {
  const D = read('next/march'), K = cols(D), col = (c) => sum(D.rows, (r) => r[K[c]])
  assert.equal(D.season, current)
  assert.equal(new Set(D.rows.map((r) => r[0])).size, D.rows.length)
  near(col('in'), 7600, 5); near(col('s16'), 1600, 5); near(col('e8'), 800, 5); near(col('f4'), 400, 3); near(col('final'), 200, 3); near(col('title'), 100, 2)
  const order = ['in', 'r32', 's16', 'e8', 'f4', 'final', 'title']
  for (const r of D.rows) for (let i = 1; i < order.length; i++) assert.ok(r[K[order[i]]] <= r[K[order[i - 1]]] + .11, `${r[0]}: ${order[i]}`)
  for (const r of D.rows) {
    /* still moving up from Division II, so not allowed in: Mercyhurst, New Haven, West Florida, West Georgia (checked Dec 29, 2026) */
    if (D.season === '2026-27' && ['2385', '2441', '2697', '2698'].includes(r[0])) assert.equal(r[K.in], 0, r[0])
    else assert.ok(r[K.league_title] <= r[K.in] + .11, `${r[0]} wins its league more often than it gets in`)
    assert.ok(r[K.w_lo] <= r[K.proj_w] + .5 && r[K.proj_w] <= r[K.w_hi] + .5 && r[K.proj_w] >= r[K.now_w], r[0])
  }
})

test('wins above bubble: never more than a team’s wins, never worse than all its losses', () => {
  const D = read('next/march'), K = cols(D)
  for (const r of D.rows) assert.ok(r[K.wab] <= r[K.now_w] && r[K.wab] >= -(r[K.now_w] + r[K.now_l]), r[0])
})

test('best games: known box scores, in order, and the same game reads the same on every list', () => {
  const D = read('next/best-games'), K = cols(D), g = (r, k) => r[K[k]], seen = {}
  const top = D.all.find((r) => g(r, 'gid') === '401745784' && g(r, 'player_id') === '5175737')
  assert.ok(D.season.every((r) => g(r, 'score') <= g(D.all[0], 'score')) && g(D.all[0], 'score') >= g(top, 'score'), 'a better game goes on top')
  if (D.all[0] !== top) assert.ok(D.all.indexOf(top) > 0 && D.all.slice(0, D.all.indexOf(top)).every((r) => g(r, 'date') >= '2026-12-23'), 'only a newer game can pass it')
  assert.deepEqual(['player', 'date', 'pts', 'reb', 'ast', 'stl', 'blk', 'tov', 'team_pts', 'opp_pts', 'score'].map((k) => g(top, k)), ['Yaxel Lendeborg', '2025-03-14', 30, 20, 8, 5, 4, 0, 94, 77, 26.1])
  const cole = D.all.find((r) => g(r, 'player') === 'Norris Cole'), jimmer = D.all.find((r) => g(r, 'player') === 'Jimmer Fredette' && g(r, 'date') === '2009-12-28')
  assert.deepEqual(['pts', 'reb', 'ast'].map((k) => g(cole, k)), [41, 20, 9]); assert.deepEqual(['pts', 'ast'].map((k) => g(jimmer, k)), [49, 9])
  for (const k of ['season', 'week', 'all', 'march']) {
    assert.ok(D[k].length >= 40, k)
    D[k].forEach((r, i) => {
      if (i) assert.ok(g(r, 'score') <= g(D[k][i - 1], 'score'), k)
      const id = g(r, 'gid') + g(r, 'player_id'); if (seen[id]) assert.deepEqual(r, seen[id]); seen[id] = r
      assert.ok(g(r, 'pts') <= g(r, 'team_pts') && g(r, 'team_pts') !== g(r, 'opp_pts'), id)
    })
  }
  assert.ok(D.season.every((r) => g(r, 'season') === current))
})

test('NBA chances: sticking is never likelier than playing, and next season sits inside its band', () => {
  const D = read('next/players'), men = Object.entries(D.players), ids = new Set(read('s/' + current).players.map((p) => p[0]))
  assert.equal(D.season, current)
  assert.ok(men.length > 3000)
  for (const [id, x] of men) {
    assert.ok(ids.has(id), `${id} is not in this season`)
    if (x.nba) assert.ok(x.nba[1] <= x.nba[0] + .11 && x.nba[1] >= 0 && x.nba[0] <= 100, id)
    if (x.next) assert.ok(x.next[1] < x.next[0] && x.next[0] < x.next[2], id)
  }
  /* 1,541 of 25,948 player-seasons later played: about 6%, so a season's sum should look like that and not like 2% or 20% */
  const share = sum(men, ([, x]) => (x.nba || [0])[0]) / men.filter(([, x]) => x.nba).length
  assert.ok(share > 4 && share < 12, `average chance ${share}`)
})

test('another league: the page’s own sums give what the study’s do, for every player and two leagues', () => {
  const T = read('next/translate'), from = html.indexOf('function trDot('), to = html.indexOf('\nfunction nextTab(')
  const page = new Function('M', html.slice(from, to) + '\nreturn translate')({ ok: (v) => typeof v === 'number' && isFinite(v) })
  const zip = (k, a) => Object.fromEntries(k.map((x, i) => [x, a ? a[i] : null]))
  let n = 0
  for (const m of Object.values(T.men)) for (const L of [T.leagues['8'], T.leagues['7']]) {
    if (m[3] == null || m[4] == null) continue
    const a = page(T, m, L), b = study({ stats: T.stats }, { pos: m[0], ht: m[1], cls: m[2], league: m[3], team: m[4], share: m[5], now: zip(T.show, m[6]), n: zip(T.samples, m[7]), before: zip(T.show, m[8]), n_before: zip(T.samples, m[9]) }, { league: L })
    for (const s of T.show) for (let i = 0; i < 3; i++) near(a[s][i], b[s][i], 1e-6, s)
    for (const s of T.show) assert.ok(a[s][1] <= a[s][0] && a[s][0] <= a[s][2], s)
    n++
  }
  const S = read('s/' + current), k = cols(S), want = S.players.filter((p) => p[k.min] >= 100 && !['Sr', 'Gr'].includes(p[k.cls]))
  /* 9 in 10, not all: the season's file can be a few hours newer than this one */
  assert.ok(want.length > 1500 && n > 1.8 * want.length && want.filter((p) => T.men[p[0]]).length > .9 * want.length, `${n / 2} men, of ${want.length} with 100 minutes and a season left`)
})

test('what a team is made of: its men add up to its rating, every season', () => {
  const files = readdirSync(path.join(CBB, 'next')).filter((f) => f.startsWith('made-'))
  assert.equal(files.length, readdirSync(path.join(CBB, 's')).length, 'every season on the page has one')
  for (const f of files) {
    const sn = f.slice(5, 12), D = read('next/made-' + sn), K = cols(D), gaps = []
    for (const t of read('teams/' + sn).teams) { const x = D.teams[t.id]; if (x && x[K.parts] && t.net != null) gaps.push(sum(x[K.parts], (p) => p[1]) - t.net) }
    const typical = Math.sqrt(sum(gaps, (x) => x * x) / gaps.length)
    assert.ok(gaps.length > 300 && typical < 3.2, `${sn}: ${gaps.length} teams, typical gap ${typical.toFixed(2)}`)
  }
  const part = (sn, team, k) => read('next/made-' + sn).teams[team].at(-1)[k][1]
  assert.equal(part('2023-24', '2509', 0), 13.7, 'Zach Edey, Purdue')
  assert.equal(part('2025-26', '150', 0), 13.7, 'Cameron Boozer, Duke')
})

test('home court: Colorado is one of the toughest, and most schools can’t be told from average', () => {
  const H = read('next/home'), all = Object.values(H.teams)
  assert.equal(H.teams['38'][0], 5.7); assert.equal(H.teams['38'][3], 'above')
  assert.ok(all.filter((x) => x[3] === 'above' || x[3] === 'below').length < all.length / 4)
  for (const x of all) assert.ok(x[0] > -1 && x[0] < 8 && x[1] > 0)
})

test('the page says how far the data goes, and never calls an old season current', () => {
  for (const f of ['march', 'best-games', 'players']) assert.match(read('next/' + f).through, /^20\d\d-\d\d-\d\d$/, f)
  assert.ok(html.includes("if(sn!==IDX.current)return onlyNow("), 'What’s next is this season only')
})
