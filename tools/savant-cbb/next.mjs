// Check for CBB Savant's March odds, Best games, NBA chances, a player's What's next tab and what a team is made of,
// wins needed, big games, risers and the portal class
// (page-src/05j-next.js and 05k-stakes.js, public/cbb/next/, research/cbb-next/).
//
//   node --test tools/savant-cbb/next.mjs        (part of check:savant-cbb)
import { project as tested } from '../../research/cbb-next/roster/project.mjs'
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { translate as study } from '../../research/cbb-next/translate/translate.mjs'

const ROOT = path.resolve(import.meta.dirname, '../..'), CBB = path.join(ROOT, 'public', 'cbb')
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))).toString('utf8'))
const clamp = (v, a, b) => Math.max(a, Math.min(b, v))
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

test('March odds: every team’s strength in points, for any matchup, agrees with its odds', () => {
  const D = read('next/march'), K = cols(D), pts = D.rows.map((r) => r[K.pts])
  assert.equal(D.cols.at(-1), 'pts'); assert.ok(pts.every((x) => Number.isFinite(x) && Math.abs(x) <= 45)); near(sum(pts, (x) => x) / pts.length, 0, 3, 'the average team')
  assert.ok(D.home_pts >= 2 && D.home_pts <= 4.5, 'home floor ' + D.home_pts)
  const best = D.rows.slice().sort((a, b) => b[K.pts] - a[K.pts]).slice(0, 10).map((r) => r[0]), top = D.rows.filter((r) => r[K.in] > 0).sort((a, b) => b[K.title] - a[K.title])[0]
  assert.ok(best.includes(top[0]), 'the likeliest champion is one of the ten strongest teams')
})

/* The race panel once quoted a test of the simulator before this one, and the odds panel left out the group that missed. quotes.json is made from the shipped simulator (test_next.py checks its fingerprint). */
test('March odds, wins needed and big games: what the page and the cards say about how good they are is what the tests found', () => {
  const Q = JSON.parse(readFileSync(path.join(ROOT, 'research/cbb-next/march/quotes.json'), 'utf8')), src = (f) => readFileSync(path.join(ROOT, f), 'utf8'), n = Math.round
  const P = src('tools/savant-cbb/page-src/05j-next.js'), B = src('tools/savant-cbb/page-src/05k-stakes.js'), W = src('public/wce-why.js'), has = (s, t) => assert.ok(s.includes(t), 'should say: ' + t)
  const f = Q.field, r = Q.race.said, [c, k] = Q.wins.coin, [a, b] = Q.wins.safe, w = Q.worse
  has(P, `we gave a ${n(f[2][0])}% chance made the field ${n(f[2][1])}% of the time, ${n(f[4][0])}% was ${n(f[4][1])}%, ${n(f[5][0])}% was ${n(f[5][1])}%, ${n(f[7][0])}% was ${n(f[7][1])}%.`)
  has(P, `${f[6][2]} teams we gave about ${n(f[6][0])}%, and ${n(f[6][1])}% of them got in`)
  has(P, `missed by ${n(w.field[0])}% more than we did, the AP poll by ${n(w.field_ap[0])}% more`); has(W, `missed by ${n(w.field[0])}% more, the AP poll by ${n(w.field_ap[0])}% more`)
  assert.ok(w.league[0] < 3 && w.s16[0] < 3, 'about as well as a formula that knows only the ratings')
  has(P, `got ${n(Q.top_team.said)}% on average, and ${['none', 'one', 'two', 'three', 'four'][Q.top_team.won]} of the eight won it`); assert.equal(Q.top_team.of, 8)
  has(P, 'missed by about two lines on average, no better than'); assert.equal(n(Q.seeds.page.miss), 2); assert.ok(Q.seeds.rating_rank.miss <= Q.seeds.page.miss + .1)
  has(P, `we gave a ${n(r[2][0])}% chance finished first ${n(r[2][1])}% of the time, ${n(r[3][0])}% was ${n(r[3][1])}%, ${n(r[4][0])}% was ${n(r[4][1])}%. The few we were surest of (${n(r[5][0])}%) did it only ${n(r[5][1])}% of the time, but that is ${r[5][2]} teams`)
  has(P, `Ours won or shared ${Q.race.ours} of the ${Q.race.races}, the best-rated team ${Q.race.best_rating}`); has(P, `league wins missed by ${Q.race.wins_miss.toFixed(1)} on average`)
  has(P, `got in ${c} of ${k} times (${n(100 * c / k)}%), and exactly on the safe number ${a} of ${b}. We had said ${n(Q.wins.safe[2])}%`)
  has(W, `number', '${n(100 * a / b)}%', 1], ['On our “coin flip” number', '${n(100 * c / k)}%']`); has(W, `${b} teams and ${k} teams. We had said ${n(Q.wins.safe[2])}% for the ${b}`); has(W, `alone missed by ${Q.wins.worse_league[0]}% more`)
  has(B, `We checked ${Q.stakes.games.toLocaleString('en-US')} past team games. When we said a result was worth 10 points of odds, it was worth about ${n(10 * Q.stakes.field[0])}. For finishing first in the league, about ${n(10 * Q.stakes.league[0])}.`)
  has(B, `about ${n(Q.stakes.bubble_swing)} points between a win and a loss`); has(W, `${Q.stakes.field[0].toFixed(2)} times as much as we said`)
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

/* Adam, Dec 30, 2026: "can we have a filter to look by year?" */
test('best games by year: every finished season has its list, and it holds that season’s part of the lists of all seasons', () => {
  const D = read('next/best-games'), K = cols(D), key = (r) => r[K.gid] + '/' + r[K.player_id], past = read('index').seasons.map((s) => s.season).filter((s) => s !== current)
  assert.ok(past.length >= 15); let shared = 0
  for (const s of past) {
    const Y = read('next/best-games-of-' + s); assert.equal(Y.season, s); assert.deepEqual(Y.cols, D.cols); assert.equal(Y.all.length, 100); assert.ok(Y.scored > 40000, s)
    if (s === '2019-20') assert.equal(Y.march.length, 0, 'the season the pandemic stopped')
    for (const L of s === '2019-20' ? [Y.all] : [Y.all, Y.march]) { assert.ok(L.length >= 30 && L.every((r, i) => r[K.season] === s && (!i || r[K.score] <= L[i - 1][K.score])), s); assert.equal(new Set(L.map(key)).size, L.length) }
    for (const [all, mine] of [[D.all, Y.all], [D.march, Y.march]]) for (const r of all.filter((x) => x[K.season] === s)) { shared++; assert.deepEqual(mine.find((x) => key(x) === key(r)), r, s) }
  }
  assert.ok(shared >= 130, `${shared} games on both`)
  const best = read('next/best-games-of-2009-10').all.find((r) => r[K.player] === 'Jimmer Fredette' && r[K.date] === '2009-12-28'); assert.deepEqual([best[K.pts], best[K.ast]], [49, 9])
  assert.ok(html.includes("pick('gyear','Season'") && html.includes("if(id==='gyear')"))
})

/* Adam, Dec 30, 2026: "usually blue for us implies not good. Let's make them red for good and blue for bad (compared to the rest)" */
test('odds are colored by where they stand among the rest: the same text has the same color, more is redder, and the middle is gray', () => {
  const F = new Function(html.slice(html.indexOf('\nfunction among('), html.indexOf('\n/* a chance after a win or a loss')) + ';return among')(), t = (v) => (v >= 99.5 ? '>99%' : v < 0.5 ? '<1%' : Math.round(v) + '%'), D = read('next/march'), K = cols(D)
  for (const k of ['in', 's16', 'f4', 'title']) {
    const V = D.rows.map((r) => r[K[k]]), at = F(V, t), P = [...V].sort((a, b) => a - b).map(at)
    P.forEach((p, i) => assert.ok(p > 0 && p < 100 && (!i || p >= P[i - 1]), k)); near(P.reduce((a, b) => a + b, 0) / P.length, 50, 0.01, k); assert.equal(at(0.1), at(0.4))
    assert.ok(at(Math.max(...V)) > 98)
  }
  assert.ok(!html.includes('rgba(28,78,134,\'+(0.05')); assert.ok(!/[Dd]arker/.test(html.slice(html.indexOf('/* ---------- March odds'), html.indexOf('/* ---------- what he has won'))))
})

test('the top 25 recruits: the number on the left is his ranking, so a missing man cannot push the rest up', () => {
  assert.ok(html.includes("v:jump(q?ord(q):'Unranked',ord(k)"), 'the arrow from his ranking to where he is now stays (Adam, Dec 30, 2026)'); assert.ok(html.includes("rk:f==='top'?q:i+1") && html.includes('class="lgn"')); assert.ok(!html.includes('Not here, because they haven’t played'))
})

/* Adam, Dec 30, 2026: "Who is this mysterious #10 recruit who is a ghost?" */
test('the top 25 recruits: a man named as out is on a real team, says why, and has not played', () => {
  const O = new Function('return ' + html.slice(html.indexOf('var OUTS=') + 9, html.indexOf(';\n', html.indexOf('var OUTS='))))(), S = read('search')
  assert.equal(O['2026-27'][10][0], 'Brandon McCoy Jr.')
  for (const [cls, by] of Object.entries(O)) for (const [q, [name, team, why]] of Object.entries(by)) {
    assert.ok(q >= 1 && q <= 25 && why.length > 10 && S.teams.some((t) => t[0] === team), name)
    const last = name.replace(/ (Jr\.|Sr\.|I+)$/, ''), at = read('s/' + cls).players.find((p) => p[2] === team && p[1].startsWith(last))
    assert.ok(!at, name + ' is in a box score now: take him off the list of men who are out')
  }
})

test('recruiting: a man our list left out is looked up in ESPN’s, and nobody is called unranked when it is our list that falls short', () => {
  const R = read('next/ranks'), d = read('s/' + current), K = cols(d), by = new Map(d.players.map((p) => [String(p[K.id]), p]))
  const men = Object.entries(R.men), here = men.filter(([id]) => by.has(id))
  assert.ok(here.length >= 60, `${here.length}`); for (const [id, v] of men) assert.ok(v[4] === 'file' ? v[0] > 0 : v[2] >= 60 && v[2] <= 100 && v[3] >= R.first, id)
  /* Mark Mitchell No. 20 of 2022 and Tre White No. 50, as in their earlier seasons here; Bryson Tiller No. 29 of 2024 by ESPN */
  const of = (n) => men.find(([id]) => by.get(id)?.[K.name] === n)?.[1]; assert.equal(of('Bryson Tiller')?.[0], 29)
  for (const [n, k] of [['Mark Mitchell Jr.', 20], ['Tre White', 50]]) assert.ok(of(n)?.[0] === k || [...by.values()].find((p) => p[K.name] === n)[K.recruit_rank] === k, n)
  const C = { id: 0, rrank: 1, stars: 2, cls: 3, home: 4 }, line = new Function('C', html.slice(html.indexOf('\nfunction rankLine('), html.indexOf('\n/* the positions he really plays')) + ';return rankLine')(C), Z = { first: 2021, men: { a: [64, 0, 86, 2026, 'espn'], b: [0, 0, 79, 2025, 'espn'], c: [20, 5, 0, 0, 'file'] } }
  const say = (id, rank, stars, cls, home, sn = '2026-27', r = Z) => line([id, rank, stars, cls, home], sn, r)
  assert.equal(say('x', 3, 5, 'Fr', 'Miami, FL'), '5-star, No. 3 in class'); assert.equal(say('a', null, null, 'Fr', 'Miami, FL'), 'No. 64 in class, by ESPN'); assert.equal(say('c', null, null, 'Sr', 'Miami, FL'), '5-star, No. 20 in class')
  assert.equal(say('b', null, null, 'So', 'Miami, FL'), 'Not ranked. ESPN graded him 79 of 100'); assert.equal(say('x', null, null, 'Jr', 'Miami, FL'), 'Never ranked out of high school')
  for (const h of ['Kaunas, Lithuania', 'Melbourne, VIC', 'Finland']) assert.match(say('x', null, null, 'Jr', h), /^Not ranked\. The lists are mostly U\.S\./, h)
  assert.equal(say('x', null, null, 'Sr', 'Miami, FL', '2009-10'), 'We don’t have rankings for his class'); assert.equal(say('x', null, null, 'So', 'Miami, FL', '2015-16'), 'Not ranked in the list we have'); assert.equal(say('x', null, null, 'Fr', 'Miami, FL', '2021-22'), 'Not ranked in the list we have', 'he may have sat out a year, and ESPN’s class of 2020 was not checked'); assert.equal(say('x', null, null, null, 'Miami, FL', '2026-27', null), 'Not ranked in the list we have')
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
    const a = page(T, m, L), b = study({ parts: T.parts }, { pos: m[0], ht: m[1], cls: m[2], league: m[3], team: m[4], share: m[5], now: { ...zip(T.show, m[6]), prtg: m[10] }, n: zip(T.samples, m[7]), before: zip(T.show, m[8]), n_before: zip(T.samples, m[9]) }, { league: L })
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
  // made from CBB Coaching's list of how each man arrived, which these two seasons don't have until its next rebuild: their team pages leave the card out
  const waiting = ['2011-12', '2012-13'], moves = new Set(readdirSync(path.join(CBB, '../cbcs/data/roster_moves')).map((f) => f.slice(0, 7)))
  assert.deepEqual(readdirSync(path.join(CBB, 's')).map((f) => f.slice(0, 7)).filter((s) => !files.some((f) => f.slice(5, 12) === s)), waiting.filter((s) => !moves.has(s)), 'every season on the page has one')
  for (const f of files) {
    const sn = f.slice(5, 12), D = read('next/made-' + sn), K = cols(D), gaps = []
    for (const t of read('teams/' + sn).teams) {
      const x = D.teams[t.id]; if (!x || !x[K.parts] || t.net == null) continue
      gaps.push(x[K.men] - t.net); assert.ok(Math.abs(x[K.men] - sum(x[K.parts], (p) => p[1])) <= 5, `${sn} ${t.id}: its men and their total`)
    }
    const typical = Math.sqrt(sum(gaps, (x) => x * x) / gaps.length)
    assert.ok(gaps.length > 300 && typical < 3.2, `${sn}: ${gaps.length} teams, typical gap ${typical.toFixed(2)}`)
  }
  const part = (sn, team, k) => read('next/made-' + sn).teams[team].at(-1)[k][1]
  assert.equal(part('2023-24', '2509', 0), 13.8, 'Zach Edey, Purdue: by hand 13.7 on 40-minute games; overtime counted, 13.8')
  assert.equal(part('2025-26', '150', 0), 13.7, 'Cameron Boozer, Duke')
})

test('where the rating comes from: the rows are the men’s own, and what they don’t explain has its own row', () => {
  const card = (team, w = 6) => page('var MF=[', '\nfunction likeOf(', ['nxOf', 'M', 'esc', 'sg', 'ord'], 'madeOf')(cols, { ok: (v) => typeof v === 'number' && isFinite(v) }, String, (v) => v.toFixed(1), String)(
    { cols: ['ht', 'exp', 'ret', 'new_tr', 'fr', 'oth', 'men', 'parts'], teams: { a: [78, 3, 50, 20, 20, 10, 9.5, team] } }, { id: 'a', net: 13, w, l: 0 }, team.map((p) => [p[0], 'M' + p[0]]), '2026-27')
  const men = [['1', 5], ['2', 3], ['3', 2], ['4', 1], ['5', .5], ['6', -1], ['7', -1.2]], h = card(men), row = (l) => h.match(new RegExp(l + '</span>.*?<strong>(.*?)</strong>'))?.[1]
  assert.equal(row('Everyone else'), '-2.0'); assert.equal(row('Not explained by the men'), '3.5')
  assert.equal(card(men, 4), '', 'no card under five games')
})

test('old teams: the nearest is first, and the card says so when nobody is close', () => {
  const D = read('next/twins'), n = Object.values(D.teams)
  for (const v of n) assert.ok(v.length === 3 && v[0][6] > 0 && v[0][6] <= v[1][6] && v[1][6] <= v[2][6])
  const far = n.filter((v) => v[0][6] > 3.2).length; assert.ok(far > 0 && far < n.length / 10, `${far} teams with nobody close`)
  const like = page('var ALK={', "\ndocument.addEventListener('click',function(e){\n  var t=e.target.closest('[data-msort]", ['esc', 'tinyLogo'], 'likeOf')(String, () => ''), says = (d) => like({ teams: { a: [0, 1, 2].map(() => ['2014-15', '96', 'Kentucky', 'F4', [['orb', '+']], ['ht', '+'], d]) } }, null, { id: 'a' }).includes('Nobody is very close.')
  assert.deepEqual([says(2.2), says(3.2), says(4.3)], [false, false, true])
})

test('home court: Colorado is one of the toughest, and most schools can’t be told from average', () => {
  const H = read('next/home'), all = Object.values(H.teams)
  assert.equal(H.teams['38'][0], 5.7); assert.equal(H.teams['38'][3], 'above')
  assert.ok(all.filter((x) => x[3] === 'above' || x[3] === 'below').length < all.length / 4)
  for (const x of all) assert.ok(x[0] > -1 && x[0] < 8 && x[1] > 0)
})

/* the page's own functions, run as they are: a slice of its code, with what it leans on stubbed */
const page = (from, to, args, ret) => new Function(...args, html.slice(html.indexOf(from), html.indexOf(to)) + '\nreturn ' + ret)

test('wins needed on a team page: a team that is in, or out, at every likely total gets a sentence, not a row of the same bar, and a lone card takes the row', () => {
  const W = read('next/wins'), B = read('next/big-games')
  const fn = new Function('esc', 'dateShort', 'teamLink', 'chip', 'pctTxt', 'moved', 'clamp', 'col', html.slice(html.indexOf('function winsSay('), html.indexOf('\n/* Big games: how far one night')) + '\nreturn needOf')(String, String, String, (v, t) => t, (v) => v >= 99.5 ? '>99%' : v < 0.5 ? '<1%' : Math.round(v) + '%', () => 50, (v) => v, () => 'red')
  let sure = 0, bars = 0
  for (const id of Object.keys(W.teams)) {
    const h = fn(W, B, { id, name: 'X' }, W.season); if (!h) continue
    const wins = h.split('Their biggest games left')[0], pct = [...wins.matchAll(/<strong>(<?[^<]*)<\/strong><\/li>/g)].map((m) => m[1])
    const all = wins.match(/keep">(More than 99%|Less than 1%) to make/)
    if (pct.length) { bars++; assert.ok(!all && pct.some((p) => p !== pct[0] || (p !== '>99%' && p !== '<1%')), id) } else { sure++; assert.ok(all && !wins.includes('in bold'), id) }
    assert.equal(h.startsWith('<div class="cols">'), h.split('<section').length === 3, id)
  }
  assert.ok(bars > 30, `${bars} teams with bars, ${sure} with a sentence`)
})

test('wins needed: chances rise with wins, the two lines sit where the page says, and the odds are the March odds', () => {
  const W = read('next/wins'), D = read('next/march'), K = cols(D), row = Object.fromEntries(D.rows.map((r) => [r[0], r]))
  assert.equal(W.season, D.season); assert.equal(W.through, D.through); assert.equal(W.runs, D.sims, 'the same runs')
  assert.equal(Object.keys(W.teams).length, D.rows.length)
  for (const [id, t] of Object.entries(W.teams)) {
    near(t.in, row[id][K.in], .06, id); assert.equal(t.w, row[id][K.now_w], id); assert.equal(t.l, row[id][K.now_l], id)
    const P = t.pct.map((p, i) => [t.lo + i, p]).filter((x) => x[1] != null)
    P.forEach((x, i) => i && assert.ok(x[1] >= P[i - 1][1], `${id} at ${x[0]} wins`))
    for (const [k, v] of [['n50', 50], ['n90', 90]]) assert.equal(t[k] ?? null, P.find((x) => x[1] >= v)?.[0] ?? null, `${id} ${k}`)
  }
})

test('wins needed: the sentence for each kind of team', () => {
  const say = page('function winsSay(', '\nfunction needOf(', [], 'winsSay')(), txt = (t) => say(t, 'X').replace(/<\/?b>/g, '')
  assert.equal(txt({ lo: 14, n50: 18, n90: 20 }), '18 wins makes X at least a coin flip. 20 makes it safe.')
  assert.equal(txt({ lo: 14, n50: 14, n90: 14 }), 'Any likely finish gets X in.')
  assert.equal(txt({ lo: 14, n50: 14, n90: 17 }), 'Any likely finish makes X at least a coin flip. 17 wins makes it safe.')
  assert.equal(txt({ lo: 14, n50: 24, n90: null }), '24 wins makes X at least a coin flip. No likely total makes it safe.')
  assert.match(txt({ lo: 5, n50: null, n90: null }), /have to win their league tournament/)
  assert.ok(html.includes('!t.in&&!t.pct.some('), 'a team that is not allowed in gets no card')
})

test('big games: a win helps, a loss hurts, and the two average to the odds now', () => {
  const B = read('next/big-games'), D = read('next/march'), M = cols(D), K = cols(B), now = Object.fromEntries(D.rows.map((r) => [r[0], r[M.in]]))
  assert.equal(B.through, D.through); assert.equal(B.runs, D.sims, 'the same runs')
  for (const k of ['field', 'league']) B[k].forEach((r, i) => {
    if (i) assert.ok(r[K.move] <= B[k][i - 1][K.move], 'the biggest first')
    assert.ok(r[K.date] >= B.window[0] && r[K.date] <= B.window[1], r[0])
    for (const s of ['h', 'a']) {
      const p = (s === 'h' ? r[K.home_win] : 100 - r[K.home_win]) / 100, id = r[K[s === 'h' ? 'home' : 'away']]
      assert.ok(r[K[s + '_win']] >= r[K[s + '_loss']] - .5, r[0]); near(p * r[K[s + '_win']] + (1 - p) * r[K[s + '_loss']], r[K[s + '_now']], .3, r[0])
      if (k === 'field') near(r[K[s + '_now']], now[id], .06, id)
    }
  })
  const T = Object.fromEntries(B.team_cols.map((c, i) => [c, i]))
  for (const [id, l] of Object.entries(B.teams)) { assert.ok(l.length <= 5, id); for (const g of l) assert.ok(g[T.if_win] >= g[T.if_loss] - .5, id) }
})

test('risers: places run in order, Savant value is the page’s own, and past classes do not change', () => {
  const R = read('next/risers'), P = read('next/freshmen-past'), F = Object.fromEntries(R.fresh.cols.map((c, i) => [c, i])), I = Object.fromEntries(R.improved.cols.map((c, i) => [c, i]))
  assert.equal(R.season, current)
  assert.deepEqual(P.cols, R.fresh.cols, 'one page reads both')
  for (const c of [R.fresh, ...Object.values(P.classes)]) c.players.forEach((r, i) => i && r[F.class_rank] && c.players[i - 1][F.class_rank] && assert.ok(r[F.class_rank] >= c.players[i - 1][F.class_rank] && r[F.savant_value] <= c.players[i - 1][F.savant_value]))
  R.improved.players.forEach((r, i) => { if (i) assert.ok(r[I.gain_over_expected] <= R.improved.players[i - 1][I.gain_over_expected]); near(r[I.rating_pace] - r[I.rating_expected], r[I.gain_over_expected], .11, r[0]) })
  /* the NCAA's classes: five men the old count had no class for, and no top 10 recruit passed off as one the rankings missed */
  for (const [s, n, recruit] of [['2010-11', 'Kyrie Irving', 2], ['2010-11', 'Jared Sullinger', 3], ['2013-14', 'Julius Randle', 2], ['2015-16', 'Jaylen Brown', 4], ['2015-16', 'Ivan Rabb', 8]]) {
    const d = read('s/' + s), i = d.players.find((p) => p[cols(d).name] === n)[0]
    assert.equal(P.classes[s].players.find((r) => r[0] === i)?.[F.recruit_rank], recruit, n)
  }
  /* Keaton Wagler, Illinois: recruited 263rd, second in last season's class */
  const S = read('s/2025-26'), k = cols(S), wag = S.players.find((p) => p[k.name] === 'Keaton Wagler')[0], w = P.classes['2025-26'].players.find((r) => r[0] === wag)
  assert.deepEqual([w[F.recruit_rank], w[F.class_rank]], [263, 2])
})

test('what a recruit is worth: the counts give the percentages, and a better rank is never worth less in the NBA', () => {
  const B = read('next/recruits').bands
  assert.deepEqual(B.map((b) => b.nba.k), [69, 88, 96, 103, 212, 15]); assert.deepEqual(B.map((b) => b.starts.n), [45, 72, 111, 216, 814, 294])
  B.forEach((b, i) => { for (const x of [b.starts, b.nba]) near(100 * x.k / x.n, x.pct, .51, b.band); if (i) assert.ok(b.nba.pct < B[i - 1].nba.pct) })
})

test('portal: a school’s men add up to its class, and every man came from somewhere else', () => {
  const D = read('next/portal'), K = Object.fromEntries(D.men_cols.map((c, i) => [c, i]))
  assert.equal(D.season, current)
  for (const [id, t] of Object.entries(D.teams)) {
    if (!t.in || !t.men || !t.men.length) continue
    near(sum(t.men, (m) => m[K.points] || 0), t.in.add, .06 * t.men.length + .06, id); near(sum(t.men, (m) => m[K.expected_points] || 0), t.in.exp, .06 * t.men.length + .06, id)
    assert.equal(t.men.length, t.in.n, id); for (const m of t.men) assert.notEqual(m[K.from_team], id)
  }
})

test('real three-point percentage: inside its own range, nearer the country than his start, and never shown on too few tries', () => {
  const D = read('next/shooters'), K = cols(D), L = D.players
  for (const r of L) {
    if (r[K.three_real] == null) { assert.ok(!(r[K.three_tries] >= D.floor.threes), r[0]); continue }
    assert.ok(r[K.three_tries] >= D.floor.threes && r[K.three_made] <= r[K.three_tries], r[0]); assert.ok(r[K.three_low] < r[K.three_real] && r[K.three_real] < r[K.three_high], r[0]); assert.ok(r[K.three_real] > 25 && r[K.three_real] < 42, r[0])
  }
  const S = read('s/' + current), k = cols(S), of = (n) => L.find((r) => r[0] === S.players.find((p) => p[k.name] === n)[0]), x = (n) => { const r = of(n); return [r[K.three_made], r[K.three_tries], r[K.three_real]] }
  /* worked out by hand on Dec 23, 2026. They shoot more as the season goes on, and the country's own rate moves a tenth: a case is checked while his tries are the same */
  for (const [n, made, tries, real] of [['Paul McNeil Jr.', 63, 139, 39.9], ['Oziyah Sellers', 36, 63, 38.3], ['Tyler Lundblade', 17, 63, 39.2]]) {
    const r = x(n); assert.ok(r[0] >= made && r[1] >= tries, n); if (r[1] === tries) { assert.equal(r[0], made); near(r[2], real, .35, n) }
  }
  const say = page('function shotSay(', '\nfunction vShots(', [], 'shotSay')()
  assert.equal(say({ raw: 57.1, real: 38.2 }), 'Hot so far. Bet on 38% from here.'); assert.equal(say({ raw: 27, real: 39.2 }), 'Cold so far. Bet on 39% from here.'); assert.equal(say({ raw: 40, real: 39.8 }), 'About right so far. Bet on 40% from here.')
})

test('the roster builder does the same sums as the tested one, and 200 minutes are always shared out', () => {
  const D = read('next/roster'), mine = page('function project(', '\nfunction rbFor(', [], 'project')(), ids = Object.keys(D.men), teams = Object.keys(D.teams)
  let s = 7; const rnd = (n) => { s = (s * 16807) % 2147483647; return s % n }
  for (let t = 0; t < 200; t++) {
    const team = teams[rnd(teams.length)], men = [...new Set(Array.from({ length: rnd(15) }, () => ids[rnd(ids.length)]))], a = mine(D, team, men), b = tested(D, team, men)
    near(a.net, b.net, 1e-6, team); near(a.lo, b.lo, 1e-6); near(a.hi, b.hi, 1e-6); assert.equal(a.open, b.open)
    near(sum(a.men, (m) => m.share), 5, 1e-6); near(sum(a.men, (m) => m.part) + D.teams[team].b, a.net, 1e-6); assert.ok(a.men.every((m) => m.share <= D.cap + 1e-9))
  }
  /* a shared link gives back the same team, and nonsense in one changes nothing */
  const { rbRead, rbWrite } = page('function rbStart(', '\nfunction vBuild(', [], '{rbRead,rbWrite}')(), own = ids.filter((m) => D.men[m][0] === '164'), other = ids.find((m) => D.men[m][0] !== '164')
  const link = [own[0], own[3], other].join('.'), B = rbRead(D, '164', link)
  assert.deepEqual(rbWrite(D, B).split('.').sort(), link.split('.').sort()); assert.deepEqual(B.add, [other]); assert.equal(rbWrite(D, rbRead(D, '164', '')), ''); assert.equal(rbWrite(D, rbRead(D, '164', 'constructor.<b>.999')), '')
  assert.ok(ids.every((m) => D.teams[D.men[m][0]]), 'every man has a team that can be built'); assert.ok(html.includes('4 in 10 freshmen, sophomores and juniors'), 'never everyone back as a forecast')
})

test('how close the roster builder came: what was is the site’s own rating, and the averages add up', () => {
  const Q = read('next/roster-past'), all = Object.entries(Q.teams).flatMap(([id, l]) => l.map((x) => [id, ...x])), mean = (f) => sum(all, f) / all.length
  assert.equal(all.length, Q.n); near(mean((x) => Math.abs(x[3] - x[2])), Q.miss, .01); near(mean((x) => Math.abs(x[3] - x[4])), Q.alone, .01); near(100 * mean((x) => +(Math.abs(x[3] - x[2]) <= 10.0001)), Q.within[10], .3)
  assert.deepEqual([Q.miss, Q.alone, Q.n], [4.79, 6.07, 3573], 'the numbers the words use'); assert.ok(all.every((x) => x[1] < current), 'finished seasons only')
  const net = {}; for (const f of readdirSync(path.join(CBB, 'teams'))) { const s = f.replace('.json.gz', ''); for (const t of read('teams/' + s).teams) net[s + t.id] = t.net }
  let n = 0; for (const [id, s, , was] of all) { const t = net[s + id]; if (t == null) continue; n++; near(was, t, .06, id + ' ' + s) }
  assert.ok(n > 3500, n + ' ratings checked')
})

test('who can play up a level: from the site’s own files, the rating finds more stars than points do', () => {
  const R = read('next/roster'), HM = new Set(read('registry').high_major), S = {}, all = []
  for (let y = 2015; y < 2026; y++) { const d = read(`s/${y}-${String((y + 1) % 100).padStart(2, '0')}`), c = cols(d); S[y] = new Map(d.players.map((p, i) => [p[c.id], { t: p[c.team], big: HM.has(String(p[c.conf])), min: p[c.min], gp: p[c.gp], r: d.values.prtg.r[i], pts: d.values.pts.r[i] }])) }
  for (let y = 2016; y < 2026; y++) { const l = []; for (const [id, b] of S[y]) { const a = S[y - 1].get(id); if (a && a.t !== b.t && b.big && !a.big && a.r != null && b.r != null && a.min >= 250 && b.min >= 100) l.push({ r: a.r, p: a.pts * a.min / a.gp, now: b.r }) } all.push(l) }
  const top = (k) => { const l = all.flatMap((g) => [...g].sort((a, b) => b[k] - a[k]).slice(0, Math.round(g.length / 5))); return l.filter((x) => x.now >= 5).length / l.length }
  assert.ok(top('r') > 1.5 * top('p'), `${top('r')} against ${top('p')}`)
  assert.ok(Object.keys(read('next/translate').men).every((m) => R.men[m]), 'anyone the page offers to put on a team is in the builder')
})

test('the page says how far the data goes, and never calls an old season current', () => {
  for (const f of ['march', 'wins', 'big-games', 'best-games', 'players', 'risers', 'portal', 'shooters', 'roster']) assert.match(read('next/' + f).through, /^20\d\d-\d\d-\d\d$/, f)
  assert.ok(html.includes("if(sn!==IDX.current)return onlyNow("), 'What’s next is this season only')
})

test('the roster builder keeps a roster for each team, and a shared link brings the same one back', () => {
  const D = { pros: [], men: { a: ['1', 'So'], b: ['1', 'Gr'], c: ['2', 'Jr'], d: ['3', 'Fr'] } }, S = {}
  const [of, write] = page('function rbFor(', '\nfunction vBuild(', ['S'], '[rbFor,rbWrite]')(S)
  assert.deepEqual(of(D, '1').on, { a: 1 }, 'graduates start off the roster'); assert.equal(write(D, of(D, '1')), '')
  of(D, '1').on.a = 0; of(D, '1').add.push('d'); assert.equal(write(D, of(D, '1')), 'a.d')
  assert.equal(write(D, of(D, '2')), '', 'another team starts fresh'); assert.equal(write(D, of(D, '1')), 'a.d', 'and the first is still there')
  S.rbh = 'b.c.zzz'; assert.deepEqual([of(D, '1').on.a, of(D, '1').on.b, of(D, '1').add], [1, 1, ['c']], 'a link wins, and someone unknown is dropped')
})

test('the roster builder opens without the likely pros, says so, and a link still brings back the same roster', () => {
  const D = { pros: ['p'], men: { a: ['1', 'So'], p: ['1', 'Fr'], b: ['1', 'Gr'], c: ['2', 'Jr'] } }, [read_, write] = page('function rbStart(', '\nfunction vBuild(', [], '[rbRead,rbWrite]')(), on = (s) => { const B = read_(D, '1', s); return [Object.keys(B.on).filter((m) => B.on[m]).sort().join(''), B.add.join('')] }
  assert.deepEqual([on(''), on('c'), on('all'), on('all.c'), on('a'), on('p'), on('b.c')], [['a', ''], ['a', 'c'], ['ap', ''], ['ap', 'c'], ['p', ''], ['a', ''], ['abp', 'c']], 'a link that names his own men starts from everyone, as links shared before did')
  for (const s of ['', 'c', 'all', 'all.c', 'a', 'a.p', 'b', 'b.p', 'a.b.p.c']) { const B = read_(D, '1', s), C = read_(D, '1', write(D, B)); assert.deepEqual([Object.keys(C.on).filter((m) => C.on[m]), C.add], [Object.keys(B.on).filter((m) => B.on[m]), B.add], s) }
  assert.equal(write(D, read_(D, '1', 'p')), '', 'the opening roster needs no link')
  const R = read('next/roster'), nba = read('next/players').players
  for (const m of R.pros) assert.ok(nba[m].nba[0] >= 90 && R.men[m][1] !== 'Sr' && R.men[m][1] !== 'Gr', m)
  assert.ok(html.includes('at least a 90% chance at the NBA') && html.includes('P.net>D.most'), 'the page says who is left out, and when a team is beyond anything tested')
})

test('adding a man: no multiplier, a range on the change, and one forecast on his page and in the builder', () => {
  const D = read('next/roster'), { project, rbSpan } = page('function project(', '\nfunction rbFor(', [], '{project,rbSpan}')(), men = read('next/players').players
  assert.equal(D.b, 1, 'a man counts for what he is'); assert.equal(D.range.length, D.fill.n + 1); assert.ok(D.most > 25 && D.most < 40)
  for (const [n, said] of [[1, 0], [1, 5], [3, 5], [1, 10]]) { const [lo, hi] = rbSpan(D, n, said); assert.ok(lo < said && said < hi); near(hi - lo, (D.change[3] - D.change[2]) * Math.sqrt(D.change[0] * n + D.change[1] * said * said), 1e-9) }
  assert.ok(rbSpan(D, 1, 10)[1] - rbSpan(D, 1, 10)[0] > rbSpan(D, 1, 2)[1] - rbSpan(D, 1, 2)[0], 'a bigger change is less sure')
  for (const [id, x] of Object.entries(men)) if (x.next) near(x.next[0], D.men[id][2], .0502, id)
  /* the team's rating is its past plus each man's rating times his minutes: nothing scaled */
  const team = '164', ids = Object.keys(D.men).filter((m) => D.men[m][0] === team), P = project(D, team, ids)
  near(P.net, D.teams[team].b + sum(P.men, (m) => m.share * m.rating), 1e-9)
})

test('schools that can’t be picked this season are never shown wins that would get them in', () => {
  const W = read('next/wins').teams, D = read('next/march'), K = cols(D)
  const out = D.rows.filter((r) => r[K.in] === 0 && r[K.league_title] > 0 && !W[r[0]].pct.some((x) => x > 0)).map((r) => r[0])
  assert.deepEqual(out.sort(), ['2385', '2441', '2697', '2698'])
  for (const id of out) assert.equal(W[id].n50, null)
})

/* B605: the site's games are refreshed many times a day and these files once, in the morning. A record or a rating is held to the team pages'
   own only while both have read the same games; the morning update runs this file right after it writes, when they always have. */
const inStep = () => {
  const D = read('next/march'), k = cols(D), G = read('games/' + D.season), g = cols(G), d1 = G.rows.filter((r) => !r[g.non_d1])
  return G.rows.map((r) => r[g.date]).sort().at(-1) === D.through && sum(D.rows, (r) => r[k.now_w]) === d1.length
}

test('a game’s page works out the same win chances as the morning update, and nobody’s score differs from Best games', () => {
  const fn = page('function phi(', '\nfunction wpT(', ['clamp'], '{phi,winChance,flowOf}')(clamp), D = read('next/lead')
  near(fn.phi(1.96), .9750021, 2e-7); near(fn.phi(-1), .1586553, 2e-7); near(fn.phi(0), .5, 2e-7)
  const madeIn = page('function madeIn(', '\nfunction vGame(', [], 'madeIn')(), LIST = read('predictions/accuracy').files
  const made4 = (sn) => madeIn(LIST.filter((f) => f.season === sn).sort((x, y) => (y.kind === 'locked') - (x.kind === 'locked')).map((f) => read('predictions/' + f.f)))
  /* the replay stops the day real predictions start: a game after that has its margin in the locked file */
  const L = read('predictions/games-locked-' + current); L.d.forEach((d, i) => near(made4(current)(L.days[d], String(L.teams[L.h[i]][0]), String(L.teams[L.a[i]][0])), L.m[i] / 10, 1e-9))
  for (const sn of ['2025-26', current]) {
    const W = read('next/wild-' + sn), K = cols(W), G = read('games/' + sn), k = cols(G), at = Object.fromEntries(G.rows.map((r) => [r[k.gid], r]))
    const made = made4(sn), d1 = G.rows.filter((r) => !r[k.non_d1]), told = d1.filter((r) => made(r[k.date], String(r[k.home]), String(r[k.away])) != null)
    if (sn !== current || inStep()) { assert.equal(W.of, d1.length); assert.equal(W.games + sum(W.no ?? [W.of - W.games], (v) => v), W.of); if (W.no) assert.ok(d1.filter((r) => r[k.pbp_ok]).length - told.filter((r) => r[k.pbp_ok]).length === W.no[1], 'games with no prediction from before them') }
    for (const r of [...W.wildest.slice(0, 25), ...W.comebacks.slice(0, 25)]) {
      const x = at[r[K.gid]], g = { gid: r[K.gid], hp: x[k.home_pts], ap: x[k.away_pts] }, h = String(x[k.home]), a = String(x[k.away])
      const F = fn.flowOf(D, g, made(x[k.date], h, a), read(`pos/${sn}/${h}`), read(`pos/${sn}/${a}`)), won = g.hp > g.ap
      assert.ok(F, g.gid); assert.ok(F.every((s, i) => !i || s.at >= F[i - 1].at), 'time only runs forward')
      near(Math.min(...F.slice(0, -1).map((s) => 100 * (won ? s.p : 1 - s.p))), r[K.low], .011, g.gid)
      near(sum(F.slice(1), (s) => Math.abs(s.p - F[F.indexOf(s) - 1].p)), r[K.drama], .011, g.gid)
    }
  }
  const night = page('function nightOf(', '\n/* our margin for the home side', [], 'nightOf')(), B = read('next/best-games'), b = cols(B), R = read('next/wild-' + current).rate, T = read('teams/' + current).teams
  if (inStep()) for (const r of B.season.slice(0, 25)) {
    const home = r[b.site] > 0, me = r[b.team_id], op = r[b.opponent_id], g = { gid: r[b.gid], home: home ? me : op, away: home ? op : me, neutral: r[b.site] === 0 ? 1 : 0, hp: home ? r[b.team_pts] : r[b.opp_pts], ap: home ? r[b.opp_pts] : r[b.team_pts] }
    const L = night(R, T, g, read(`t/${current}/${g.home}`), read(`t/${current}/${g.away}`)); near(L.find((m) => m.id === r[b.player_id]).score, r[b.score], .06, r[b.player])
    /* a man with no minutes and one free throw: his point counts for the team, the game keeps its scores, and he gets none */
    const H = structuredClone(read(`t/${current}/${g.home}`)), i = H.roster.length, x = Array(21).fill(0); x[0] = g.gid; x[8] = 1; x[14] = 1; H.roster.push(['nobody', 'Nobody']); H.log[i] = [x]
    const Z = night(R, T, { ...g, hp: g.hp + 1 }, H, read(`t/${current}/${g.away}`)); assert.equal(Z.length, L.length); near(Z.find((m) => m.id === r[b.player_id]).score, r[b.score], 1, 'one more free throw'); assert.ok(!Z.some((m) => m.id === 'nobody'))
  }
})

test('is my lead safe: the counts are whole and match the chance, and a lead is worth more with the ball, with less time and against a weaker team', () => {
  const D = read('next/lead'), { phi, phiInv, winChance } = page('function phi(', "\n/* both teams' possessions", ['clamp'], '{phi,phiInv,winChance}')(clamp)
  for (const p of [.0005, .01, .2, .5, .9, .9995]) near(phi(phiInv(p)), p, 1e-6, 'phiInv')
  assert.deepEqual(D.q, read('next/wild-' + current).q); assert.equal(D.end.length, 120); for (const r of D.end) { assert.equal(r.length, 31 * 7); assert.ok(r.every((v) => v >= 0 && v <= 1000)) }
  const big = D.rows.filter((r) => r[2] >= 300); assert.ok(big.length > 40)
  for (const [t, m, n, won] of D.rows) assert.ok(won <= n && m >= 1 && m <= 25 && t <= 1200)
  for (const [t, m, n, won] of big) near(100 * won / n, 100 * winChance(D, m, t, 0, 0), 9, `up ${m} with ${t}s left`)   // whoever they played, so a little off the even-teams chance
  assert.deepEqual(D.rows.find((r) => r[0] === 300 && r[1] === 10).slice(2), [326, 316])
  for (const t of [1200, 300, 121, 120, 60, 30, 10, 3]) for (const mu of [-12, 0, 7]) for (const b of [-1, 1]) {
    near(winChance(D, 4, t, b, mu) + winChance(D, -4, t, -b, -mu), 1, 1e-9, 'the two sides add to 1')
    for (let m = 1; m < 15; m++) { const p = winChance(D, m, t, b, mu); assert.ok(winChance(D, m + 1, t, b, mu) >= p - .012, `${m + 1} against ${m} with ${t}s`); assert.ok(winChance(D, m, t, b, mu + 5) >= p - .002, 'a better team'); assert.ok(winChance(D, m, t, 1, mu) >= winChance(D, m, t, -1, mu) - .002, `the ball, up ${m} with ${t}s`) }
  }
  /* the end of a game isn't smooth: what the formula alone got wrong */
  near(100 * winChance(D, 1, 5, 1, 0), 92, 4, 'up 1 with the ball'); near(100 * winChance(D, 3, 8, -1, 0), 94, 3, 'up 3, they have it')
  /* the page's matchups run on the March odds' own strengths */
  const M = read('next/march'), K = cols(M); assert.ok(M.rows.every((r) => Number.isFinite(r[K.pts]))); assert.ok(M.home_pts > 2 && M.home_pts < 4)
})

test('a game’s page says 100% only at the final horn, and names a time the way it was', () => {
  const { wpT, whenOf } = page('function num(', '\nfunction ini(', [], 'num') && new Function('num', html.slice(html.indexOf('function wpT('), html.indexOf('/* every man\'s score')) + '\nreturn {wpT,whenOf}')((v, d) => v.toFixed(d ?? 1))
  assert.deepEqual([wpT(1), wpT(.99999), wpT(0), wpT(1, true), wpT(0, true), wpT(.655), wpT(.004)], ['>99.9%', '>99.9%', '<0.1%', '100%', '0%', '66%', '0.4%'])
  assert.deepEqual([[1, 1200], [2, 1200], [1, 43], [2, 6], [3, 87], [4, 41]].map(([per, start]) => whenOf({ per, start })), ['at the tip', 'at half time', 'with 0:43 left in the first half', 'with 0:06 left', 'with 1:27 left in overtime', 'with 0:41 left in overtime 2'])
})

test('conference race: the table adds up, records are the team pages’ own, and every league has an address of its own', () => {
  const D = read('next/march'), B = read('next/big-games'), K = cols(D), G = cols(B), T = Object.fromEntries(read('teams/' + D.season).teams.map((t) => [String(t.id), t])), L = {}
  for (const r of D.rows) if (r[K.league_games]) (L[T[r[0]].conf] ||= []).push(r)
  assert.ok(Object.keys(L).length >= 28)
  for (const [c, l] of Object.entries(L)) {
    near(sum(l, (r) => r[K.league_first]), 100, 2, c); near(sum(l, (r) => r[K.league_finish]), l.length * (l.length + 1) / 2, .06 * l.length, c)
    near(sum(l, (r) => r[K.league_w]), sum(l, (r) => r[K.league_games]) / 2, .06 * l.length, c + ' wins')
    for (const r of l) assert.ok(r[K.league_w] >= r[K.league_now_w] - .06 && r[K.league_w] <= r[K.league_games] - r[K.league_now_l] + .06, r[0])
    /* the games that decide it: this league's, biggest first, and a win and a loss average to the odds now */
    const race = B.races[c] || [], first = Object.fromEntries(l.map((r) => [r[0], r[K.league_first]]))
    race.forEach((g, i) => {
      if (i) assert.ok(g[G.move] <= race[i - 1][G.move])
      for (const [s, id, p] of [['h', g[G.home], g[G.home_win]], ['a', g[G.away], 100 - g[G.home_win]]]) { assert.equal(g[G[s + '_now']], first[id], id); near((p * g[G[s + '_win']] + (100 - p) * g[G[s + '_loss']]) / 100, first[id], .3, id) }
    })
  }
  if (inStep()) for (const r of D.rows) if (T[r[0]].cw != null) assert.deepEqual([r[K.league_now_w], r[K.league_now_l]], [T[r[0]].cw, T[r[0]].cl], T[r[0]].name)
  const { raceOf, MV } = new Function('IDX', 'S', html.slice(html.indexOf('var CONF={'), html.indexOf('function confName(')) + html.slice(html.indexOf('function confName('), html.indexOf('\n', html.indexOf('function confName('))) + '\n' + html.slice(html.indexOf('var MV=['), html.indexOf('function vMarch(')) + '\nreturn {raceOf,MV}')({ current: D.season }, { season: D.season })
  const at = Object.keys(L).map(raceOf)
  assert.equal(new Set([...at, ...MV.map((v) => v[0])]).size, at.length + MV.length, 'no two leagues, and no league and view, share one'); assert.equal(raceOf('7'), 'big-ten')
  assert.ok(at.every((a) => /^[a-z0-9]+(-[a-z0-9]+)*$/.test(a) && a !== 'independent'), at.join(' '))
})
