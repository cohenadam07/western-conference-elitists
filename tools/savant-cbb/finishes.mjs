// Check for how a finished season ended (a team's "How they finished" card), and the awards, stat titles and All-Savant picks on a player's
// and a past team's Accolades card.
// The page's own functions run here on the files it reads (page-src/05v-past.js, and wonCard in 05t-night.js).
//
//   node --test tools/savant-cbb/finishes.mjs        (part of check:savant-cbb and check:savant)
import test from 'node:test'
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { CKEY } from './awards.mjs'
import { race, shown, totals } from './titles.mjs'
import { promisify } from 'node:util'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { gunzipSync } from 'node:zlib'
import '../../public/savant-cbb.js'

const ROOT = path.resolve(import.meta.dirname, '../..'), CBB = path.join(ROOT, 'public', 'cbb'), M = globalThis.SavantCBB, C = M.COL
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))))
const IDX = read('index'), over = IDX.seasons.filter((s) => s.season !== IDX.current || s.final).map((s) => s.season)
const TEAMS = Object.fromEntries(read('search').teams.map((t) => [t[0], { name: t[1], conf: t[3] }]))
const line = (start) => { const i = html.indexOf('\n' + start); assert.ok(i > 0, start); return html.slice(i + 1, html.indexOf('\n', i + 1)) }
const fn = (name) => { const i = html.indexOf(`\nfunction ${name}(`), one = line(`function ${name}(`); assert.ok(i > 0, name); return one.endsWith('}') ? one : html.slice(i + 1, html.indexOf('\n}', i) + 2) }
const P = { TEAMS, IDX, C, S: { season: IDX.current } }
vm.runInNewContext([...['var CONF=', 'var CONF27=', 'var NROUND=', 'var LROUND=', 'var NGAME=', 'var LGAME=', 'var REAL=', 'var VOTERS=', 'var WON=', 'var TITLE=', 'var HGROUPS=', 'var GAMES_FROM='].map(line), ...['esc', 'ord', 'confName', 'seasonOver', 'gameLink', 'leagueThen', 'gameWas', 'roundTag', 'roundsOf', 'pastOpp', 'pastGame', 'finishRows', 'titlesOf', 'finishCard', 'realName', 'playerLink', 'honorsOf', 'honorChip', 'honorGroup', 'teamHonors', 'wonCard'].map(fn), 'function wonNow(){return NOW;}var NOW=[];'].join('\n'), P)
const text = (h) => h.replace(/<\/(dt|dd|div|li|h\d|p|b|small)>/g, '|').replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/\|+/g, '|').replace(/\|$/, '')
const card = (id, s, F = read('finish/' + s)) => text(P.finishCard(F, id, s))

test('six seasons read by hand: what the card says, word for word', () => {
  const say = {
    '150 2014-15': '|National champions|Record|35–4|ACC|2nd of 15|15–3 in conference|ACC tournament|Lost in the semifinals|Lost to Notre Dame 64–74|NCAA tournament|National champions|No. 1 seed. Beat Wisconsin 68–63 in the final',
    '258 2017-18': '|ACC regular season champions|ACC tournament champions|Record|31–3|ACC|1st of 15|17–1 in conference|ACC tournament|Won it|Beat North Carolina 71–63 in the final|NCAA tournament|Round of 64|No. 1 seed. Lost to UMBC 54–74',
    '2305 2017-18': '|Final Four|Big 12 regular season champions|Big 12 tournament champions|Record|31–8|Big 12|1st of 10|13–5 in conference|Big 12 tournament|Won it|Beat West Virginia 81–70 in the final|NCAA tournament|Final Four|No. 1 seed. Lost to Villanova 79–95|Vacated later|15 wins|The NCAA took them away afterward. Official record: 16–8',
    '2670 2020-21': '|Record|19–7|A-10|2nd of 14|10–4 in conference|A-10 tournament|Lost in the final|Lost to St. Bonaventure 65–74|NCAA tournament|Made the field|No. 10 seed. Its first game was called off over COVID-19 tests',
    '150 2019-20': '|Record|25–6|ACC|Tied for 2nd of 15|15–5 in conference|ACC tournament|Called off|COVID-19 stopped it in March|NCAA tournament|Called off|COVID-19 ended the season in March',
    '235 2020-21': '|NIT champions|Record|20–8|American|3rd of 11|11–4 in conference|American tournament|Lost in the semifinals|Lost to Houston 74–76|NCAA tournament|Did not make it|NIT|Won it|Beat Mississippi State 77–64 in the final',
  }
  for (const [k, want] of Object.entries(say)) { const [id, s] = k.split(' '); assert.equal(card(id, s), `How they finished|${s}, every game counted${want}`, k) }
})

test('every finished season has its file, and every team on the site has a card that reads whole', () => {
  let n = 0
  for (const s of over) {
    assert.ok(existsSync(path.join(CBB, 'finish', s + '.json.gz')), `${s} is over and has no finish file: python3 pipeline/college/finishes.py pull ${s}`)
    const F = read('finish/' + s), all = Object.entries(F.teams), has = (t) => all.filter(([id]) => P.titlesOf(F.teams[id], s).some((x) => x[0] === t)).length, off = s === '2019-20'
    for (const t of read('teams/' + s).teams) {
      const c = card(t.id, s, F); assert.ok(c, `${s} ${t.id} ${t.name}`); n++
      assert.doesNotMatch(c, /undefined|NaN|null|\[object/, `${s} ${t.name}`)
      const [w, l] = F.teams[t.id].o; assert.ok(w >= t.w && l >= t.l, `${s} ${t.name}: ${w}-${l} with every game, ${t.w}-${t.l} against D1`)
    }
    assert.deepEqual([has('National champions'), has('Final Four')], off ? [0, 0] : [1, 3], s)
    // each league: somebody first, and everybody level with him says so
    const first = {}; for (const [, x] of all) if (x.c && x.c[3] === 1) (first[x.c[0]] ||= []).push(x.c[4])
    for (const [id, L] of Object.entries(first)) assert.deepEqual([...new Set(L)], [L.length], `${s} league ${id}`)
    for (const [, x] of all) if (x.c) assert.ok(first[x.c[0]], `${s} league ${x.c[0]} has a first place`)
  }
  assert.ok(n > 5000, String(n))
})

test('a season in progress, a missing file or a team with no row shows no card, never an empty one', () => {
  assert.equal(P.finishCard(null, '150', '2014-15'), ''); assert.equal(P.finishCard({ teams: {} }, '150', '2014-15'), '')
  if (!IDX.seasons.find((s) => s.season === IDX.current).final) assert.ok(!existsSync(path.join(CBB, 'finish', IDX.current + '.json.gz')))
  assert.match(html, /!tab&&seasonOver\(sn\)\?pastFiles\(sn\):null/)
})

test('every tournament game says which round it was, and only a game with no name on file says Postseason', async () => {
  const say = (gid, s, post = 1) => P.gameWas(read('rounds/' + s), gid, s, post)
  // read by hand: Edey's 2023-24 from the Big Ten semifinal to the title game, then one of each odd kind
  const T = read('t/2023-24/2509'), his = T.results.filter((g) => g[1] >= '2024-03-15').map((g) => say(g[0], '2023-24', g[8]))
  assert.deepEqual(his, ['Big Ten quarterfinal', 'Big Ten semifinal', 'Round of 64', 'Round of 32', 'Sweet 16', 'Elite Eight', 'Final Four', 'National championship'])
  const odd = { '300882670 2009-10': 'CBI final, game 1', '310710163 2010-11': 'Ivy playoff', '836462 2011-12': 'CIT final', '836465 2011-12': 'CBI final, game 3', '752089 2012-13': 'CIT final', '401311788 2020-21': 'NIT third-place game',
    '401423832 2021-22': 'The Basketball Classic second round', '401758636 2024-25': 'College Basketball Crown final', '320732400 2011-12': 'First Four' }
  for (const [k, want] of Object.entries(odd)) { const [g, s] = k.split(' '); assert.equal(say(g, s), want, k) }
  let n = 0
  for (const s of over) {
    const R = read('rounds/' + s), F = read('finish/' + s).teams, count = {}
    for (const g of Object.keys(R.games)) { const w = P.gameWas(R, g, s, 1); n++; count[w] = (count[w] || 0) + 1; assert.doesNotMatch(w, /undefined|null|NaN|^\d|Postseason| tournament$/, `${s} ${g}`) }
    const at = s === '2019-20' ? [0, 0, 0, 0] : [1, 2, 4, 8]
    assert.deepEqual(['National championship', 'Final Four', 'Elite Eight', 'Sweet 16'].map((k) => count[k] || 0), at, s)
    // the lists on the site: a flagged game always has its round, and a champion's last game there is the final
    for (const id of new Set(Object.values(R.games).map((x) => x[0]))) if (/^\d+$/.test(id)) {
      const champ = Object.entries(F).find(([, x]) => x.c?.[0] === id && x.t?.[0] === 0)
      if (champ) assert.deepEqual(R.games[champ[1].t[4]], [id, 1], `${s} ${id}`)
    }
    if (!existsSync(path.join(CBB, 'games', s + '.json.gz'))) continue
    const G = read('games/' + s), at2 = (k) => G.cols.indexOf(k)
    for (const r of G.rows) if (r[at2('postseason')]) assert.ok(R.games[r[at2('gid')]], `${s} ${r[at2('gid')]} is a postseason game with no name`)
  }
  assert.ok(n > 6000, String(n))
  assert.equal(P.gameWas(null, '1', '2023-24', 1), 'Postseason'); assert.equal(P.gameWas(null, '1', '2023-24', 0), ''); assert.equal(P.roundTag({ games: {} }, '1', '2023-24', 0), '')
  // before the first conference tournament nobody asks for a season's file, and a file that will not load costs only the names
  const asked = [], ix = P.IDX; P.load = (p) => { asked.push(p); return Promise.reject(new Error('404')) }; P.Promise = Promise
  P.IDX = { current: '2026-27', seasons: [{ season: '2026-27', through: '2026-12-31', final: false }] }
  assert.equal(await P.roundsOf('2026-27'), null); assert.deepEqual(asked, [])
  P.IDX.seasons[0].through = '2027-03-01'; assert.equal(await P.roundsOf('2026-27'), null); assert.deepEqual(asked, ['rounds/2026-27.json']); P.IDX = ix
})

const A = read('accolades'), W = read('awards'), L = read('titles'), won = (id, s, a = A, w = W, l = L) => { const p = []; p[C.id] = id; return P.wonCard({ players: [p] }, 0, s, a, w, l) }
const HEADS = ['Awards won', 'Stat titles', 'Our All-Savant picks', 'Our team ratings'], part = (h, k) => { const i = h.indexOf(`<h3>${HEADS[k]}</h3>`); if (i < 0) return ''; const e = HEADS.map((x) => h.indexOf(`<h3>${x}</h3>`)).filter((x) => x > i); return h.slice(i, e.length ? Math.min(...e) : undefined) }
const chips = (h) => [...h.matchAll(/<li[^>]*>([^<]*)/g)].map((m) => m[1])
test('real awards, stat titles and our own picks never share a heading, and every one of ours says All-Savant', () => {
  const vote = Object.keys(P.REAL), ours = Object.keys(P.WON), stat = Object.keys(P.TITLE)
  assert.equal(new Set([...vote, ...ours, ...stat]).size, vote.length + ours.length + stat.length, 'no key means two things')
  for (const k of ours) assert.match(P.WON[k], /^All-Savant /, k)
  for (const k of vote) assert.doesNotMatch(P.REAL[k], /Savant/, k)
  let all = 0
  for (const id of new Set([...Object.keys(A.men), ...Object.keys(W.men), ...Object.keys(L.men)])) {
    const h = won(id, over.at(-1)), [voted, titles, mine] = [0, 1, 2].map((k) => chips(part(h, k)))
    assert.doesNotMatch(h, /undefined|null|NaN/, id)
    assert.ok(voted.every((x) => !/Savant| title,/.test(x)) && titles.every((x) => / title, \d/.test(x) && !/Savant/.test(x)) && mine.every((x) => /^All-Savant /.test(x)), id)
    assert.equal(voted.length + titles.length + mine.length, (A.men[id] || []).length + (W.men[id] || []).length + (L.men[id] || []).length, `${id}: nothing left off`)
    if (voted.length && titles.length && mine.length) all++
  }
  assert.ok(all > 50, String(all))
})

test('four players and two teams read by hand', () => {
  const none = { men: {}, seasons: [] }
  assert.equal(text(won('4600663', '2023-24', none, W, none)), 'Accolades|Awards won|Real awards, picked by voters: the national ones, and the conference’s own wherever we have its list.|2023-24|National Player of the Year (AP, Naismith, Wooden, NABC, USBWA)|Big Ten Player of the Year|Consensus All-American, 1st team|Kareem Abdul-Jabbar Award, top center|Pete Newell Big Man of the Year|All-Big Ten, 1st team|Big Ten All-Defensive team|2022-23|National Player of the Year (AP, Naismith, Wooden, NABC, USBWA)|Big Ten Player of the Year|Consensus All-American, 1st team|Kareem Abdul-Jabbar Award, top center|Pete Newell Big Man of the Year|All-Big Ten, 1st team|Big Ten All-Defensive team|2021-22|All-Big Ten, 2nd team|2020-21|Big Ten All-Freshman team')
  const who = (name, s) => String(read('s/' + s).players.find((p) => p[C.name] === name)[C.id]), has = (name, s, ...want) => { const t = text(won(who(name, s), s)); for (const x of want) assert.ok(t.includes(x), `${name}: ${x}`) }
  has('Zion Williamson', '2018-19', 'National Player of the Year (AP, Naismith, Wooden, NABC, USBWA)', 'USBWA Freshman of the Year', 'Karl Malone Award, top power forward', 'AP All-American, 1st team')
  has('Trae Young', '2017-18', 'National scoring title, 27.4 a game', 'National assists title, 8.72 a game')
  has('Jared Butler', '2020-21', 'Final Four Most Outstanding Player', 'Consensus All-American, 1st team')
  assert.equal(won('0', '2023-24'), '', 'nothing won, no card')
  assert.ok(!won('4600663', '2023-24', A, null).includes('Player of the Year ('), 'the awards file missing: the rest of the card still shows')
  const team = (id, s, F = { fin: read('finish/' + s), A, W, L }) => { const tb = read('teams/' + s); return P.teamHonors(F, tb.teams.find((t) => t.id === id), tb, read(`t/${s}/${id}`).roster, s) }
  const duke = team('150', '2014-15'), zags = team('2250', '2016-17')
  assert.deepEqual([chips(part(duke, 0)), chips(part(duke, 1)), chips(part(duke, 3))], [['ACC Player of the Year', 'Consensus All-American, 1st team', 'AP All-American, 1st team', 'USBWA Freshman of the Year', 'Pete Newell Big Man of the Year', 'All-ACC, 1st team', 'ACC Freshman of the Year', 'ACC All-Freshman team', 'Final Four Most Outstanding Player', 'All-ACC, 3rd team', 'ACC All-Freshman team', 'All-ACC, 2nd team', 'ACC All-Freshman team'], ['ACC made threes title, 2.62 a game', 'ACC 3-point % title, 39.5%', 'ACC field-goal % title, 66.4%'], ['Best team in the ACC', 'Best offense in the ACC']])
  assert.ok(chips(part(duke, 2)).length > 5 && chips(part(duke, 2)).every((x) => /^All-Savant /.test(x)))
  assert.deepEqual(chips(part(zags, 3)), ['Best team in the WCC', 'Best defense in the country'])
  assert.equal(team('150', '2014-15', { fin: null }), '', 'no finish file, no card')
})

test('all-conference teams: the league lists say what the leagues themselves announced, and a season without a list says so', () => {
  const J = JSON.parse(readFileSync(path.join(ROOT, 'tools/savant-cbb/conference-awards.json'))).seasons, K = Object.keys(CKEY)
  // a second reading, by other code: every list copied from a league's own book or announcement has each of its men, by last name, and nobody else.
  // Twelve are spelled another way in our files than in the league's own, each looked up
  const SAME = { elliot: 'elliott', haynes: 'bellhaynes', caroll: 'carroll', guardarrama: 'guadarrama', cerrutti: 'cerruti', caraban: 'karaban', edward: 'edwards', berry: 'barry', vanderwal: 'wal', ewosho: 'ewuosho', rouzan: 'perezrouzan', '2023-24 62 jones': 'garcia' }
  const last = (n) => n.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/,? (Jr\.?|Sr\.?|I{2,3}|IV|V)$/, '').toLowerCase().replace(/[^a-z ]/g, '').trim().split(' ').at(-1)
  let n = 0, odd = []
  for (const l of readFileSync(path.join(ROOT, 'pipeline/college/seed/conference_award_books.txt'), 'utf8').split('\n')) {
    const m = l.match(/^(\d+) (\d{4}-\d\d) (\w+): (.+)$/); if (!m) { assert.match(l, /^(#|$)/); continue }
    const [, c, s, k, men] = m; assert.ok(K.includes(k), l); if (!J[s]?.[c]) { odd.push(`${s} ${c} ${k}`); continue }
    const above = { t2: ['t1'], t3: ['t1', 't2'] }[k] || [], got = (J[s][c][k] || []).map((x) => last(x.slice(x.indexOf(' ') + 1))), up = above.flatMap((a) => J[s][c][a] || []).map((x) => last(x.slice(x.indexOf(' ') + 1)))
    const want = [...new Set(men.split('; ').map((x) => last(x.replace(/ \([^()]*(\([^()]*\))?[^()]*\)$/, ''))))]
    const ok = (w) => [w, SAME[w], SAME[`${s} ${c} ${w}`]]
    for (const w of want) if (!ok(w).some((x) => got.includes(x) || up.includes(x))) odd.push(`${s} ${c} ${k} ${w}`)
    for (const g of got) if (!want.some((w) => ok(w).includes(g))) odd.push(`${s} ${c} ${k} has ${g}`)
    n++
  }
  assert.deepEqual(odd, [])
  assert.ok(n > 1000, String(n))
  for (const s of Object.keys(J)) for (const c of Object.keys(J[s])) for (const k of ['t1', 't2', 't3', 'def', 'fr', 'new']) if (J[s][c][k]) assert.ok(J[s][c][k].length <= 15, `${s} ${c} ${k}: ${J[s][c][k].length} men`)
  // the big leagues have a first team every season
  for (const s of over) for (const c of ['2', '3', '4', '7', '8', '21', '23', '29', '44']) if (Object.values(read('finish/' + s).teams).some((t) => t.c?.[0] === c)) assert.ok(W.lists[s].includes(c), `${s}: no all-conference team for league ${c}`)
  // read by hand from the announcements: the ACC's 2024-25, the SEC's 2019-20, the Big East's 2014-15, and a season of the American, whose team is never "All-American"
  const has = (name, s, x, yes = true) => { const p = read('s/' + s).players.find((q) => q[C.name] === name), h = chips(part(won(p[C.id], s), 0)); assert.equal(h.includes(x), yes, `${name} ${s}: ${x}: ${h}`) }
  has('Cooper Flagg', '2024-25', 'All-ACC, 1st team'); has('Cooper Flagg', '2024-25', 'ACC Freshman of the Year'); has('Jermaine Couisnard', '2019-20', 'SEC All-Freshman team'); has('Ryan Arcidiacono', '2014-15', 'All-Big East, 1st team')
  has('Tre Jones', '2018-19', 'ACC All-Defensive team'); has('Tre Jones', '2018-19', 'ACC All-Freshman team'); has('John Henson', '2010-11', 'ACC Defensive Player of the Year'); has('Chris Singleton', '2010-11', 'ACC Defensive Player of the Year', false)
  has('Yaxel Lendeborg', '2023-24', 'All-AAC, 1st team'); has('Yaxel Lendeborg', '2023-24', 'American Defensive Player of the Year')
  for (const [id, L] of Object.entries(W.men)) for (const x of L) if (x[2] === '62') assert.doesNotMatch(P.realName(x.slice(1), x[0]), /All-American,/, id)
  // a team's page: a league without lists is told, a league with one is not
  const honors = (id, s) => { const tb = read('teams/' + s); return text(P.teamHonors({ fin: read('finish/' + s), A, W, L }, tb.teams.find((t) => t.id === id), tb, read(`t/${s}/${id}`).roster, s)) }
  let told = 0, quiet = 0
  for (const s of ['2016-17', '2023-24']) { const F = read('finish/' + s).teams; for (const t of read('teams/' + s).teams) { const c = F[t.id]?.c?.[0], h = honors(t.id, s); if (!c || !h) continue; const no = /We don’t have the .+’s all-conference teams for /.test(h); assert.equal(no, !W.lists[s].includes(c), `${s} ${t.name}`); no ? told++ : quiet++ } }
  assert.ok(told > 50 && quiet > 100, `${told} ${quiet}`)
})

test('stat titles: the NCAA\'s champions every season, and a conference\'s worked out again from the men themselves', () => {
  const N = JSON.parse(readFileSync(path.join(ROOT, 'tools/savant-cbb/ncaa-leaders.json'))).seasons, all = Object.entries(L.men).flatMap(([id, x]) => x.map((y) => [id, ...y]))
  for (const s of over) {
    assert.ok(N[s] && L.seasons.includes(s), `${s} is over and has no stat titles: add the NCAA's champions to ncaa-leaders.json and run titles.mjs`)
    for (const k of Object.keys(P.TITLE)) { const c = all.filter((x) => x[1] === s && x[2] === k && !x[3]); assert.deepEqual(c.map((x) => x[4]), [N[s][k][2]], `${s} ${k}`) }
  }
  // a second way: nobody in the league who played three quarters of the games beats the man with the title, and no title is his twice
  const s = '2023-24', F = read('finish/' + s).teams, men = totals(s), at = { pts: 'pts', reb: 'reb', ast: 'ast', stl: 'stl', blk: 'blk', m3: 'm3' }
  let n = 0
  for (const [id, , k, c, v] of all.filter((x) => x[1] === s && x[3] && at[x[2]])) {
    for (const m of men) if (F[m.team]?.c?.[0] === c && m.gp >= 0.75 * m.games && m.id !== id && !all.some((x) => x[0] === m.id && x[1] === s && x[2] === k && !x[3])) assert.ok(m.n[at[k]] / m.gp <= v + 0.051, `${s} ${c} ${k}: ${m.name}`)
    n++
  }
  assert.ok(n > 120, String(n))
  // the rules, on made-up men: too few games, too few makes, a tie
  const m = (id, gp, n) => ({ id, gp, games: 32, missing: 0, n })
  assert.deepEqual(race([m('a', 23, { pts: 690 }), m('b', 24, { pts: 480 }), m('c', 32, { pts: 640 })], 'pts').map((x) => x.m.id), ['b', 'c'])
  assert.deepEqual(race([m('a', 30, { fgm: 149, fga: 150 }), m('b', 30, { fgm: 150, fga: 300 })], 'fg').map((x) => x.m.id), ['b'])
  assert.deepEqual([shown('pts', 25.54), shown('ast', 8.718), shown('ft', 0.9461)], [25.5, 8.72, 94.6])
})

test('every finished season has its awards: one Player of the Year at least, ten consensus All-Americans, one Most Outstanding Player', () => {
  for (const s of over) {
    assert.ok(W.seasons.includes(s), `${s} is over and has no awards: add it to tools/savant-cbb/awards-src.json and run awards.mjs`)
    const L = Object.values(W.men).flat().filter((x) => x[0] === s), n = (k) => L.filter((x) => x[1] === k).length
    assert.ok(n('poy') >= 1 && L.filter((x) => x[1] === 'poy' && x[2].includes('ap')).length === 1, s)
    const F = read('finish/' + s).teams, lg = new Set(Object.values(F).map((t) => t.c?.[0]).filter(Boolean)), got = new Set(L.filter((x) => x[1] === 'lpoy').map((x) => x[2]))
    assert.deepEqual([...lg].filter((c) => !got.has(c)), [], `${s}: every league that played has its Player of the Year`)
    assert.ok(n('con1') >= 5 && n('con2') >= 5, s); assert.equal(n('mop'), s === '2019-20' ? 0 : 1, s)
  }
})

const run = promisify(execFile)
test('all three files are what their sources say, and every season ended the way CBB Coaching Savant has it', { timeout: 120000 }, async () => {
  await Promise.all([run('node', [path.join(ROOT, 'tools/savant-cbb/awards.mjs'), '--check']), run('node', [path.join(ROOT, 'tools/savant-cbb/titles.mjs'), '--check']), run('python3', ['-W', 'ignore', path.join(ROOT, 'pipeline/college/finishes.py'), '--check']), run('python3', ['-W', 'ignore', path.join(ROOT, 'pipeline/college/test_finishes.py')]), run('python3', ['-W', 'ignore', path.join(ROOT, 'pipeline/college/test_conference_awards.py')]), run('python3', ['-W', 'ignore', path.join(ROOT, 'tools/savant-cbb/finishes_check.py')]), run('python3', ['-W', 'ignore', path.join(ROOT, 'pipeline/college/test_leagues.py')])])
})
