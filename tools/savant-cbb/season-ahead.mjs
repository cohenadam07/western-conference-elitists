// cbb_season_ahead (api/_cbb-ahead.js) held to the CBB Savant page: the page's own view functions are cut out of
// public/college-basketball-savant.html and run here, with the few that draw a row swapped for ones that hand the row back. Every view,
// every list: the same players or teams, in the same places, with the same words for each number.
//
//   node --test tools/savant-cbb/season-ahead.mjs        (part of check:savant-cbb)
//
// The numbers themselves, and their second calculations, are in next.mjs. No network, no keys.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { z } from 'zod'
import '../../public/savant-cbb.js'
import { noGhosts } from '../../scripts/lib/cbb-careers.mjs'
import { seasonRoles } from '../../scripts/lib/cbb-roles.mjs'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(import.meta.dirname, '../..'), CBB = path.join(ROOT, 'public', 'cbb')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))))
const html = readFileSync(path.join(ROOT, 'public/college-basketball-savant.html'), 'utf8')
const idx = read('index'), now = idx.current, search = read('search')
const names = new Map(search.teams.map((t) => [t[0], t[1]]))

// ---- the page ----
const fn = (n) => { const i = html.indexOf(`function ${n}(`); assert.ok(i > 0, `the page no longer has ${n}()`); const line = html.slice(i, html.indexOf('\n', i)); return line.endsWith('}') && !/^function v[A-Z]/.test(line) ? line : html.slice(i, html.indexOf('\n}\n', i) + 2) }
const lit = (n) => { const i = html.indexOf(`var ${n}=`); assert.ok(i > 0, `the page no longer has ${n}`); return html.slice(i, html.indexOf(';\n', i) + 1) }
const SRC = ['var RO=null;', 'function whoMenus(d){return roleMenu(d);}', ...['CONF', 'CONF27', 'MV', 'GV', 'RV', 'SV'].map(lit), ...['withRoles', 'roleOn', 'inRole', 'rolePick', 'roleMenu', 'roleTag', 'roleSay', 'inWho', 'confName', 'raceOf', 'pctTxt', 'proTxt', 'nxOf', 'among', 'winsTo', 'winsMeta', 'shotOf', 'vMarch', 'vRace', 'vGames', 'vPros', 'vRisers', 'vShots'].map(fn)].join('\n')
const plain = (x) => String(x).replace(/<1%/g, 'LT1%').replace(/>99%/g, 'GT99%').replace(/<[^>]*>/g, '').replace(/LT1%/g, '<1%').replace(/GT99%/g, '>99%').trim()
const season = noGhosts(read(`s/${now}`)); M.withSeasonValue(season)
// roles/<season>.json is made in the build and never stored, so both sides get the build's own answer
const ROLES = {}, file = (p) => { const m = /^roles\/(\d{4}-\d\d)$/.exec(p); return m ? (ROLES[m[1]] ||= seasonRoles(CBB, m[1])) : read(p) }
const TEAMS = Object.fromEntries(search.teams.map((t) => [t[0], { name: t[1], conf: null }]))
for (const t of read(`teams/${now}`).teams) TEAMS[t.id] = { name: t.name, conf: t.conf }
/** One of the page's views with its menus set as S says: the rows it draws. */
async function view(name, S, arg) {
  const rows = [], s = { season: now, tconf: 'all', tmore: 1, rmore: 5000, mwho: 'all', rrole: 'all', rpos: 'all', rconf: 'all', rcls: 'all', ...S }
  const env = { arg, M, C, IDX: idx, S: s, TEAMS, PLACES: {}, OUTS: {}, esc: String, num: (v) => Number(v).toFixed(1), n0: (v) => Number(v).toLocaleString('en-US'), sg: (v) => `${v >= 0.05 ? '+' : v <= -0.05 ? '−' : ''}${Math.abs(v).toFixed(1)}`,
    ord: (n) => `#${n}`, tname: (id) => TEAMS[id]?.name || 'Non-D1', clamp: (v, a, b) => Math.max(a, Math.min(b, v)), chip: (p, t) => `[${t}]`, jump: (a, b) => `${a} to ${b}`, load: async (f) => (f === `s/${now}.json` ? season : file(f.replace(/\.json$/, ''))), NX: async (f) => read(`next/${f}`),
    listRow: (o) => { rows.push(Object.fromEntries(Object.entries(o).map(([k, v]) => [k, Array.isArray(v) ? v.map(plain) : typeof v === 'string' ? plain(v) : v]))); return '' }, listPanel: () => '' }
  const world = new Proxy(env, { has: (_, k) => typeof k === 'string' && k !== 'arguments' && k !== 'undefined', get: (t, k) => (k === Symbol.unscopables ? undefined : k in t ? t[k] : k in globalThis ? globalThis[k] : () => '') })
  const out = await new Function('world', `with(world){return (function(){${SRC}\nreturn ${name}(arg)})()}`)(world)
  return { rows, html: out.html }
}
/** The rows of the page's March tables: place, team and each cell as it reads. */
const table = (h) => [...h.matchAll(/<tr><td class="r rn">(\d+)<\/td><td class="tm"><a href="#team-(\d+)\/.*?<small>(.*?)<\/small>.*?<\/td>(.*?)<\/tr>/g)].map((m) => ({ rank: +m[1], id: m[2], meta: m[3], cells: m[4].split('</td>').slice(0, -1).map((x) => plain(x).replace(/^\[|\]$/g, '')) }))

// ---- the connector ----
let server, tool
before(async () => {
  server = http.createServer((q, r) => { const u = decodeURIComponent(q.url.split('?')[0]), k = /^\/cbb\/(roles\/.*)\.json$/.exec(u), f = path.join(ROOT, 'public', u + '.gz'); if (k) { r.writeHead(200); r.end(JSON.stringify(file(k[1]))); return } if (!existsSync(f)) { r.writeHead(404); r.end(); return } r.writeHead(200); r.end(gunzipSync(readFileSync(f))) })
  await new Promise((r) => server.listen(0, r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  tool = (await import('../../api/_cbb-ahead.js')).tools[0]
})
after(() => server.close())
const ask = async (args) => { const r = await tool.run(z.object(tool.config.inputSchema).parse(args)); z.object(tool.config.outputSchema).strict().parse(r.structured); assert.doesNotMatch(r.text, /\bnull\b|undefined|NaN/); for (const n of r.structured.notes) assert.ok(r.text.includes(n), `a note is in one half only: ${n}`); return r.structured }

test('March odds: the page\'s teams, places and words, for the country and for every league', async () => {
  for (const [list, sort] of [['makes_it', 'in'], ['sweet_16', 's16'], ['final_four', 'f4'], ['title', 'title']]) {
    const want = table((await view('vMarch', { mview: 'odds', msort: sort })).html), got = await ask({ view: 'march', list, limit: 50 })
    assert.equal(got.of, want.length); assert.equal(got.teams.length, 50)
    got.teams.forEach((t, i) => { const w = want[i]; assert.deepEqual([t.rank, t.id, t.makes_it, t.sweet_16, t.final_four, t.title], [w.rank, w.id, ...w.cells], `${list} ${i}`); assert.equal(t.seed ?? null, +(/, (\d+) seed/.exec(w.meta) || [])[1] || null, t.name); assert.ok(w.meta.startsWith(t.record.replace('-', '–'))) })
  }
  const resume = table((await view('vMarch', {}, 'resume')).html), wab = await ask({ view: 'march', list: 'wins_above_bubble', limit: 50 })
  wab.teams.forEach((t, i) => assert.deepEqual([t.rank, t.id, `${t.wins_above_bubble >= 0.05 ? '+' : t.wins_above_bubble <= -0.05 ? '−' : ''}${Math.abs(t.wins_above_bubble).toFixed(1)}`], [resume[i].rank, resume[i].id, resume[i].cells[0]]))
  let n = 0; const D = read('next/march'), raw = new Map(D.rows.map((r) => [r[0], r[D.cols.indexOf('league_first')]]))
  for (const c of new Set(Object.values(TEAMS).map((t) => t.conf).filter(Boolean))) {
    const nm = (await view('vMarch', {}, 'none')).html && new Function(`${lit('CONF')}${lit('CONF27')}var S={},IDX={current:'${now}'};${fn('confName')}\n${fn('raceOf')}\nreturn [confName('${c}','${now}'),raceOf('${c}')]`)()
    const want = new Map(table((await view('vMarch', {}, nm[1])).html).map((x) => [x.id, x])); if (!want.size) continue
    const got = await ask({ view: 'march', list: 'finish_first', conference: nm[0], limit: 50 })
    assert.equal(got.teams.length, want.size, nm[0])
    for (const t of got.teams) { const w = want.get(t.id); assert.deepEqual([t.league.projected_record.replace('-', '–'), t.league.finish_first, t.league.win_tournament], w.cells, `${nm[0]} ${t.name}`); assert.equal(t.conference, nm[0]); n++ }
    assert.deepEqual(got.teams.map((t) => t.rank), got.teams.map((t) => 1 + got.teams.filter((x) => raw.get(x.id) > raw.get(t.id)).length), `${nm[0]}: ranked in the league`)
  }
  assert.ok(n > 350, `${n} teams in a league`)
})

test('the wins a team needs: the page\'s bubble, and "any" and "none" where the page says them', async () => {
  const want = table((await view('vMarch', { mview: 'wins', mwho: 'bubble' }, 'wins')).html), got = await ask({ view: 'march', list: 'wins_needed', limit: 50 })
  assert.equal(got.of, want.length)   // by Selection Sunday nobody is on the bubble, and both are empty
  got.teams.forEach((t, i) => { assert.equal(t.id, want[i].id); assert.deepEqual([String(t.wins_needed.coin_flip), String(t.wins_needed.safe)], want[i].cells, t.name); if (/headed for/.test(want[i].meta)) assert.ok(want[i].meta.endsWith(`headed for ${t.projected_wins}`)) })
  // one team: its own card, and a school that can't be picked is never told how many wins would do it
  const D = read('next/march'), K = Object.fromEntries(D.cols.map((c, i) => [c, i])), W = read('next/wins').teams, id = Object.keys(W).find((k) => W[k].n50 != null), one = (await ask({ view: 'march', team: id })).team
  assert.equal(one.projected_wins, Math.round(W[id].proj)); assert.equal(one.wins_above_bubble_rank, D.rows.find((r) => r[0] === id)[K.wab_rank])
  const barred = D.rows.filter((r) => r[K.in] === 0 && r[K.league_title] > 0); assert.ok(barred.length)
  for (const r of barred.filter((x) => !W[x[0]].pct.some((p) => p > 0))) { const a = await ask({ view: 'march', team: r[0] }); assert.equal(a.team.cannot_play_in_it, true); assert.equal(a.team.wins_needed, undefined); assert.deepEqual(a.biggest_games, []); assert.ok(a.notes.some((x) => x.includes(names.get(r[0])))) }
})

test('NBA chances: the page\'s order, ties and words, and one player\'s line', async () => {
  for (const [list, pkind] of [['lasts', 'reg'], ['plays', 'any']]) {
    const want = (await view('vPros', { pkind })).rows, got = await ask({ view: 'nba', list, limit: 50 })
    assert.equal(got.of, want.length)
    got.players.forEach((p, i) => { const w = want[i], [a, b] = list === 'lasts' ? [p.lasts, p.plays] : [p.plays, p.lasts]; assert.deepEqual([p.id, a, `${list === 'lasts' ? 'Plays' : 'Lasts'}: ${b}`], [w.id, w.v, w.od[0]], p.name); assert.equal(p.rank, +w.rk.replace(/\D/g, '')) })
  }
  const N = read('next/players').players, id = Object.keys(N).find((k) => N[k].nba && N[k].next && N[k].start && N[k].start[1] <= 100), one = (await ask({ view: 'nba', player: id })).player
  assert.deepEqual([one.next_season.player_rating_next_season, one.next_season.likely_low, one.next_season.likely_high, one.start.rank], [...N[id].next, N[id].start[1]])
  for (const p of season.players.filter((x) => !x[C.cls] && N[x[C.id]]).slice(0, 5)) assert.doesNotMatch((await tool.run({ view: 'nba', player: p[C.id], limit: 10 })).text, /null|undefined|NaN/, p[C.name])   // no class on file
  const few = season.players.find((p) => p[C.min] < 20); assert.equal((await ask({ view: 'nba', player: few[C.id] })).player.nba, null, 'under 20 minutes there is no chance to show')
  assert.doesNotMatch(JSON.stringify(await ask({ view: 'nba', limit: 50 })), /9[1-9]%/, 'nobody is called surer than 90%+')
})

test('three-point shooters: best, due to cool and due to heat up, as the page has them', async () => {
  for (const [list, shv] of [['best', 'best'], ['due_to_cool', 'cool'], ['due_to_heat_up', 'heat']]) {
    const want = (await view('vRisers', { kview: 'shots', shv })).rows, got = await ask({ view: 'shooters', list, limit: 50 })
    assert.equal(got.of, want.length, list)
    got.players.forEach((p, i) => { const w = want[i]; assert.deepEqual([p.rank, p.id, `${Math.round(100 * p.made / p.tries)}% to ${Math.round(p.from_here_pct)}%`], [w.rk, w.id, w.v], p.name); assert.ok(w.meta.startsWith(`${p.made} of ${p.tries} so far`)); assert.ok(p.likely_low <= p.from_here_pct && p.from_here_pct <= p.likely_high) })
  }
  const D = read('next/shooters'), K = D.cols.indexOf('three_tries'), low = D.players.find((r) => r[K] < D.floor.threes)
  await assert.rejects(ask({ view: 'shooters', player: low[0] }), /needs 20 three-point tries/)
})

test('risers: jumps, the freshmen the rankings missed, and the top 25 recruits', async () => {
  const J = (await view('vRisers', { kview: 'improved' })).rows, j = await ask({ view: 'risers', limit: 50 })
  assert.equal(j.of, J.length)
  j.players.forEach((p, i) => { assert.deepEqual([p.rank, p.id], [J[i].rk, J[i].id]); const g = (v) => `${v >= 0.05 ? '+' : v <= -0.05 ? '−' : ''}${Math.abs(v).toFixed(1)}`; assert.equal(`${g(p.rating_last_season)} to ${g(p.rating_now)}`, J[i].v); assert.ok(J[i].meta.startsWith(`${g(p.better_than_expected)} on what we expected`)); assert.equal(!!p.from, /, from /.test(J[i].meta)) })
  for (const [list, rfresh] of [['freshman_steals', 'steals'], ['top_recruits', 'top']]) {
    const want = (await view('vRisers', { kview: 'fresh', rfresh })).rows, got = await ask({ view: 'risers', list, limit: 50 })
    assert.equal(got.of, want.length, list)
    got.players.forEach((p, i) => assert.deepEqual([p.rank, p.id, `${p.recruiting_rank ? `#${p.recruiting_rank}` : 'Unranked'} to #${p.freshman_rank_now}`], [want[i].rk, want[i].id, want[i].v], p.name))
  }
})

test('best games: this season, the week, March, every season and a past one', async () => {
  const past = idx.seasons.map((x) => x.season).sort().at(-2)
  for (const [args, S] of [[{}, {}], [{ list: 'week' }, { gview: 'week' }], [{ list: 'march' }, { gview: 'march' }], [{ list: 'all_time' }, { gyear: 'all' }], [{ season: past }, { gyear: past }], [{ list: 'march', season: past }, { gview: 'march', gyear: past }], [{ list: 'march', season: now }, { gview: 'march', gyear: now }]]) {
    const want = (await view('vGames', S)).rows, got = await ask({ view: 'best_games', ...args, limit: 50 }), k = JSON.stringify(args)
    assert.equal(got.of, want.length, k)
    got.games.forEach((g, i) => { assert.deepEqual([g.rank, g.id, g.player, g.score.toFixed(1)], [want[i].rk, want[i].id, want[i].name, want[i].v], k); assert.ok(want[i].meta.includes(g.result.replace(/(\d)-/, '$1–')) && want[i].meta.includes(`${g.points} pts`)) })
  }
  // by hand: Thomas Walkup, Stephen F. Austin over West Virginia, March 18, 2016
  const top = (await ask({ view: 'best_games', list: 'march', limit: 1 })).games[0]; assert.deepEqual([top.player, top.points, top.result, top.date], ['Thomas Walkup', 33, 'W 70-56', '2016-03-18'])
})

const ROLE = { starters: 'start', bench: 'bench' }
test('starters or bench: each list of players and of games is the page\'s with its Role menu set', async () => {
  const R = file(`roles/${now}`)
  for (const [role, rrole] of Object.entries(ROLE)) {
    const lists = [['nba', 'lasts', 'vPros', { pkind: 'reg' }], ['nba', 'plays', 'vPros', { pkind: 'any' }], ['shooters', 'best', 'vRisers', { kview: 'shots', shv: 'best' }], ['shooters', 'due_to_cool', 'vRisers', { kview: 'shots', shv: 'cool' }], ['shooters', 'due_to_heat_up', 'vRisers', { kview: 'shots', shv: 'heat' }], ['risers', 'jumps', 'vRisers', { kview: 'improved' }], ['risers', 'freshman_steals', 'vRisers', { kview: 'fresh', rfresh: 'steals' }], ['risers', 'top_recruits', 'vRisers', { kview: 'fresh', rfresh: 'top' }]]
    for (const [v, list, page, S] of lists) {
      const want = (await view(page, { ...S, rrole })).rows, all = (await view(page, S)).rows, got = await ask({ view: v, list, role, limit: 50 }), k = `${v} ${list} ${role}`, place = new Map(all.map((x) => [x.id, +String(x.rk).replace(/\D/g, '')]))   // the tool keeps his rank among everyone, and says so
      assert.equal(got.of, want.length, k); assert.ok(want.length < all.length, k)
      got.players.forEach((p, i) => {
        assert.deepEqual([p.id, +String(p.rank)], [want[i].id, place.get(p.id)], `${k} ${p.name}`)
        assert.deepEqual([p.started, p.of_games], R[rrole][p.id], p.name); assert.ok(want[i].meta.includes(`started ${p.started} of ${p.of_games}`), `${k} ${p.name}`); assert.equal(p.started / p.of_games < 0.5, role === 'bench', p.name)
      })
      if (want.length) assert.match(got.notes.join(' '), role === 'bench' ? /came off the bench in more games than he started/ : /started at least half of their games/)
    }
    const sec = (await view('vPros', { pkind: 'reg', rrole, rconf: '23' })).rows, one = await ask({ view: 'nba', role, conference: 'SEC', limit: 50 })
    assert.equal(one.of, sec.length); assert.deepEqual(one.players.map((p) => p.id), sec.slice(0, 50).map((x) => x.id))
    // a game goes by that night
    const past = idx.seasons.map((x) => x.season).sort().at(-2)
    for (const [args, S] of [[{}, {}], [{ list: 'week' }, { gview: 'week' }], [{ list: 'march' }, { gview: 'march' }], [{ list: 'all_time' }, { gyear: 'all' }], [{ season: past }, { gyear: past }], [{ list: 'march', season: past }, { gview: 'march', gyear: past }]]) {
      const want = (await view('vGames', { ...S, rrole })).rows, got = await ask({ view: 'best_games', role, ...args, limit: 50 }), k = `${JSON.stringify(args)} ${role}`
      assert.equal(got.of, want.length, k); assert.deepEqual(got.games.map((g) => [g.rank, g.id, g.score.toFixed(1)]), want.slice(0, 50).map((w) => [w.rk, w.id, w.v]), k)
    }
  }
  await assert.rejects(ask({ view: 'march', role: 'bench' }), /for the lists of players/)
  await assert.rejects(ask({ view: 'best_games', season: '2009-10', role: 'bench' }), /can't be told apart in 2009-10/)
  assert.equal((await view('vGames', { gyear: '2009-10', rrole: 'bench' })).rows.length, (await view('vGames', { gyear: '2009-10' })).rows.length, 'the page drops the menu there')
})

// ---- the views added with the games: the page's functions run with the pieces they draw handed back ----
/** Runs `expr` with the page's own functions `fns` and lists `lits`, in a world of `env`; anything else the page calls gives back ''. */
function onPage(fns, lits, env, expr) {
  const base = { M, C, IDX: idx, TEAMS, esc: String, num: (v, d = 1) => Number(v).toFixed(d), n0: (v) => Number(v).toLocaleString('en-US'), sg: (v) => `${v >= 0.05 ? '+' : v <= -0.05 ? '−' : ''}${Math.abs(v).toFixed(1)}`, tname: (id) => TEAMS[id]?.name || 'Non-D1', clamp: (v, a, b) => Math.max(a, Math.min(b, v)), chip: (p, t) => `[${t}]`, jump: (a, b) => `${a} to ${b}`, ord: (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th'}`, dateShort: (d) => d, NX: async (f) => read(`next/${f}`), load: async (f) => file(f.replace(/\.json$/, '')), S: { season: now }, big: (n) => n.toLocaleString('en-US'), ...env }
  const world = new Proxy(base, { has: (_, k) => typeof k === 'string' && k !== 'arguments' && k !== 'undefined', get: (t, k) => (k === Symbol.unscopables ? undefined : k in t ? t[k] : k in globalThis ? globalThis[k] : () => '') })
  return new Function('world', `with(world){return (function(){${[...lits.map(lit), ...fns.map(fn)].join('\n')}\nreturn ${expr}})()}`)(world)
}
const flat = (h) => String(h).replace(/<\/(dt|dd|li|td|th|p|small|b|span|strong)>/g, ' ').replace(/<\/?[a-z][^>]*>/gi, '').replace(/’/g, '\'').replace(/\s+/g, ' ').trim()   // a tag starts with a letter, so "<1%" stays
const minus = (v) => `${v >= 0.05 ? '+' : v <= -0.05 ? '−' : ''}${Math.abs(v).toFixed(1)}`

test('will his last five games last: the table on his Next tab, to the decimal, and nothing for a man without one', async () => {
  const X = read('next/players'), men = season.players.map((p, i) => [p, i]).filter(([p]) => X.players[p[C.id]]?.form)
  const cells = (p, i) => [...onPage(['nextTab', 'trOne', 'translate', 'trDot'], [], { X, p, d: season, i, pick: () => '', YRN: [], proTxt: String }, 'nextTab(X,null,p,d,i,S.season)').split('Will his last five games last?')[1]?.split('</table>')[0].matchAll(/<td class="r">(?:<b>)?([-\d.]+)/g) || []].map((m) => +m[1])
  for (const [p, i] of men.filter((_, k) => k % 60 === 0)) { const f = (await ask({ view: 'nba', player: p[C.id] })).player.last_five; assert.deepEqual([f.points.before, f.points.last_five, f.points.expect, f.minutes.before, f.minutes.last_five, f.minutes.expect], cells(p, i), p[C.name]) }
  assert.ok(men.length > 1000)
  const [no, k] = season.players.map((p, i) => [p, i]).find(([p]) => X.players[p[C.id]]?.nba && !X.players[p[C.id]].form); assert.equal((await ask({ view: 'nba', player: no[C.id] })).player.last_five, null); assert.equal(cells(no, k).length, 0)
})

test('the games to come: the page\'s games in its order, with its score, its chance and its reasons', async () => {
  const PD = read('predictions/now'), fns = ['etDay', 'etTime', 'dayName', 'pBy', 'logo', 'pScore', 'pWhy', 'pDays', 'pList'], F = ['pCard']
  const world = (day, sort) => ({ PD, PV: { day, sort, open: Object.fromEntries(PD.up.map((g) => [g.gid, true])), find: '' }, ET: { timeZone: 'America/New_York' }, MD: {}, fold: (x) => x.toLowerCase(), teamLink: (id) => PD.teams[id].s })
  const days = onPage(fns, [], world(), 'pDays()'); let n = 0
  for (const date of days) for (const [list, sort] of [['upcoming', 'best'], ['closest', 'close']]) {
    const want = [...onPage([...fns, ...F], [], world(date, sort), 'pList()').matchAll(/<article class="pg">.*?data-pg="(\d+)".*?<\/article>/g)], got = await ask({ view: 'games', list, date, limit: 50 })
    assert.equal(got.of, want.length, date); assert.deepEqual(got.days_on_file, days)
    got.games.forEach((g, i) => {
      const w = flat(want[i][0]); assert.equal(g.game_id, want[i][1], `${date} ${list} ${i}`)
      for (const x of [g.tip, `${g.favorite_chance}`, `No. ${g.home.rank} · ${g.home.record}`, `No. ${g.away.rank} · ${g.away.record}`, `Team strength ${g.why.team_strength.replace(/^even$/, 'Even')}`, ...g.two_in_three_land_between.map((y) => y.replace(/^even$/, 'Even')), g.favored_by ? `${g.favorite} by ${g.favored_by.toFixed(1)}` : 'Even']) assert.ok(w.includes(x), `${g.away.name} at ${g.home.name}: "${x}" is not in: ${w}`)
      const pts = [...want[i][0].matchAll(/<span class="sc">(\d+)<\/span>/g)].map((m) => +m[1]); assert.deepEqual([g.away.predicted_points, g.home.predicted_points], pts); assert.equal(g.neutral, /Neutral/.test(w)); n++
    })
  }
  assert.ok(n > 20 || !days.length)
  if (!days.length) return
  const g = PD.up[0], one = await ask({ view: 'games', team: g.h, limit: 50 }); assert.ok(one.games.length && one.games.every((x) => x.home.id === g.h || x.away.id === g.h)); assert.equal(one.of, PD.up.filter((x) => x.h === g.h || x.a === g.h).length)
  await assert.rejects(ask({ view: 'games', date: '2020-01-01' }), /a few days out/); await assert.rejects(ask({ view: 'nba', date: days[0] }), /games to come/)
})

test('the biggest games, the wildest and the comebacks: the page\'s rows and words', async () => {
  for (const [list, bview] of [['big_games', 'field'], ['big_league_games', 'league']]) {
    let rows = []
    await onPage(['pctTxt', 'moved', 'nxOf', 'stakeRow', 'vBig'], ['BV'], { S: { season: now, bview, rmore: 500 }, BW: {}, listPanel: (h, r) => { rows = r; return '' } }, 'vBig()')
    const got = await ask({ view: 'games', list, limit: 50 }); assert.equal(got.of, rows.length)
    got.games.forEach((g, i) => { const w = flat(rows[i]), side = (x) => new RegExp(`${x.name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')} (home, |away, )?${x.chance_to_win} to win ${x.now} \\[${x.with_a_win}\\] ?\\[${x.with_a_loss}\\]`); assert.match(w, side(g.away), `${list} ${i}`); assert.match(w, side(g.home), `${list} ${i}`); assert.ok(w.includes(g.date)) })
  }
  for (const s of ['2025-26', now]) for (const [list, v] of [['wildest', 'wild'], ['comebacks', 'comebacks']]) {
    const rows = [], out = await onPage(['nxOf', 'wpT', 'clockOf', 'whenOf', 'vWild'], [], { GAMES_FROM: '2025-26', allSeasons: () => idx.seasons.map((x) => x.season), S: { season: now, wsn: s, rmore: 500 }, listRow: (o) => { rows.push(o); return '' } }, `vWild('${v}')`)
    const got = await ask({ view: 'games', list, season: s, limit: 50 }); assert.equal(got.of, rows.length); assert.ok(out.html)
    got.games.forEach((g, i) => { const w = rows[i], [a, b] = g.score.split('-'), m = plain(w.meta); assert.equal(w.name, `${g.winner} ${a}, ${g.loser} ${b}`, `${s} ${list} ${i}`); assert.equal(plain(w.v), v === 'wild' ? g.swings.toFixed(1) : g.lowest_chance); assert.ok(m.includes(v === 'wild' ? `${g.lead_changes} lead changes` : `Down ${g.down} ${g.when}`), `${m} | ${g.when}`) })
  }
  await assert.rejects(ask({ view: 'games', list: 'wildest', season: '2023-24' }), /on file for 2025-26/)
})

test('is a lead safe: the page\'s chance at every lead and time, and its words', async () => {
  const D = read('next/lead'), W = read('next/march'), K = Object.fromEntries(W.cols.map((c, i) => [c, i])), { winChance } = await import('../../api/_cbb-more.js')
  const theirs = onPage(['phi', 'phiInv', 'playedOut', 'winChance'], [], {}, 'winChance')
  let worst = 0; for (const t of [1200, 700, 301, 119, 100, 60, 31, 30, 12, 10]) for (let m = 1; m <= 25; m += 2) for (const ball of [-1, 0, 1]) for (const mu of [-28, -9.4, 0, 3.3, 21]) worst = Math.max(worst, Math.abs(theirs(D, m, t, ball, mu) - winChance(D, m, t, ball, mu)))
  assert.ok(worst < 2e-6, `off by ${worst}`)
  const [A, B] = W.rows.slice(0, 2), els = {}, at = D.trips.map((x) => x[0]), ldr = Object.fromEntries(W.rows.map((r) => [r[K.id], r[K.pts]]))
  for (const [m, t, ball, site, teams] of [[8, 300, true, 'home', 1], [3, 30, false, 'away', 1], [15, 1200, true, 'neutral', 0], [1, 10, true, 'neutral', 0], [12, 600, false, 'home', 1], [2, 60, false, 'neutral', 0]]) {
    onPage(['phi', 'phiInv', 'playedOut', 'winChance', 'wpT', 'leadDraw'], [], { $: (q) => (els[q] ||= { setAttribute() {} }), S: { ld: D, ldat: at, ldt: at.indexOf(t), ldm: m, ldb: ball ? '1' : '-1', ldf: site === 'home' ? '1' : site === 'away' ? '-1' : '0', lda: teams ? A[K.id] : '', ldo: teams ? B[K.id] : '', ldr, ldh: W.home_pts } }, 'leadDraw()')
    const got = await ask({ view: 'lead', lead: m, seconds_left: t, has_ball: ball, ...(teams ? { team: A[K.id], opponent: B[K.id], site } : {}) }), k = `up ${m}, ${t} left`, L = got.lead, say = flat(els['#ldw'].innerHTML)
    assert.deepEqual([L.chance_to_win, L.verdict], [els['#ldp'].textContent, els['#lds'].textContent.replace(/’/g, '\'')], k); assert.ok(say.includes(`It takes ${L.lead_that_is_95_percent_safe} to be 95% safe`), say)
    if (L.real_games) assert.ok(say.includes(`${L.real_games.won.toLocaleString('en-US')} of ${L.real_games.teams.toLocaleString('en-US')}`), say)
    if (teams && Math.abs(L.our_margin_before_the_game) >= 0.5) assert.ok(say.includes(`by ${Math.abs(L.our_margin_before_the_game).toFixed(1)}`), say)
  }
  await assert.rejects(ask({ view: 'lead', lead: 5 }), /seconds left/); await assert.rejects(ask({ view: 'lead', lead: 5, seconds_left: 60, team: A[K.id] }), /both teams/)
})

test('another league: the page\'s line for every man, and who has none is told why', async () => {
  const T = read('next/translate'), { translate } = await import('../../api/_cbb-more.js'), theirs = onPage(['trDot', 'translate', 'trOne'], [], {}, 'translate')
  let n = 0; for (const m of Object.values(T.men)) if (M.ok(m[3]) && M.ok(m[4])) for (const c of ['8', '13']) { const a = theirs(T, m, T.leagues[c]), b = translate(T, m, T.leagues[c]); for (const s of T.show) a[s].forEach((v, i) => assert.ok(Math.abs(v - b[s][i]) < 1e-9)); n++ }
  assert.ok(n > 1000, `${n} lines`)
  const p = season.players.find((x) => T.men[x[C.id]] && String(x[C.conf]) !== '23' && M.ok(T.men[x[C.id]][3])), one = (await ask({ view: 'other_league', player: p[C.id], conference: 'SEC' })).player, w = theirs(T, T.men[p[C.id]], T.leagues['23'])
  assert.deepEqual(one.there.map((x) => x.there), T.show.map((s, i) => +w[s][0].toFixed([1, 1, 1, 1, 0, 0, 0, 1][i])))
  const senior = season.players.find((x) => x[C.qual] && x[C.cls] === 'Sr' && !T.men[x[C.id]]); await assert.rejects(ask({ view: 'other_league', player: senior[C.id], conference: 'SEC' }), /last college season/)
  await assert.rejects(ask({ view: 'other_league', player: p[C.id] }), /Name a player and a conference/)
})

test('how accurate: each record is the graded games added up again, and the others are as the page has them', async () => {
  const got = await ask({ view: 'accuracy' }), R = read('predictions/rivals')
  for (const [i, f] of read('predictions/accuracy').files.entries()) { const S = onPage(['acGames', 'acRoot', 'acShare', 'acSum'], [], {}, 'acSum')(onPage(['acGames'], [], {}, 'acGames')([read(`predictions/${f.f}`)])), r = got.records[i]; assert.equal(r.games, S.n); assert.ok(Math.abs(r.winners_picked_pct - S.won) < 0.06 && Math.abs(r.typical_miss - S.miss) < 0.006, `${f.f}: ${S.won} ${S.miss}`) }
  const sides = onPage(['acSides'], [], { AC_FEW: 100, MD: {}, dayName: String }, 'acSides')(structuredClone(R)); assert.equal(got.side_by_side.length, sides.length)
  for (const s of sides) assert.ok(got.side_by_side.some((x) => JSON.stringify(x.rows.map((r) => r.typical_miss)) === JSON.stringify(s.rows.map((r) => r.miss))), s.l)
  const worth = (await ask({ view: 'risers', list: 'recruit_worth' })).recruits, h = onPage(['worthOf'], [], { among: () => () => 50 }, 'worthOf')(read('next/recruits')); assert.deepEqual(worth.map((b) => [b.ranked, String(b.start_as_freshmen_pct), String(b.reach_the_nba_pct)]), [...h.matchAll(/<b>(.*?)<\/b><\/td><td class="r">\[(\d+)\]<\/td><td class="r">\[(\d+)\]/g)].map((m) => m.slice(1, 4)))
})

test('past freshman classes: the page\'s steals and top recruits, and who reached the NBA', async () => {
  for (const cls of ['2011-12', '2016-17', '2024-25']) for (const [list, rfresh] of [['freshman_steals', 'steals'], ['top_recruits', 'top']]) {
    const want = (await view('vRisers', { kview: 'fresh', rfresh, rclass: cls })).rows, got = await ask({ view: 'risers', list, season: cls, limit: 50 }); assert.equal(got.of, want.length, `${cls} ${list}`)
    got.players.forEach((p, i) => { assert.deepEqual([p.rank, p.id, `${p.recruiting_rank ? `#${p.recruiting_rank}` : 'Unranked'} to #${p.freshman_rank}`], [want[i].rk, want[i].id, want[i].v], p.name); assert.equal(p.played_in_the_nba, /played in the NBA/.test(want[i].meta), p.name) })
  }
  await assert.rejects(ask({ view: 'risers', list: 'freshman_steals', season: '2009-10' }), /classes on file/i); await assert.rejects(ask({ view: 'risers', season: '2024-25' }), new RegExp(`${now} only`))
})

test('a team\'s new cards: what the rating is made of, the portal, who they slow down, who beat them, the old teams and the gym, all as on its page', async () => {
  const cbb = (await import('../../api/_cbb.js')).tools.find((t) => t.name === 'cbb_team_profile'), seen = { made: 0, portal: 0, slow: 0, beat: 0, like: 0, home: 0 }
  for (const s of ['2015-16', now]) {
    const tb = read(`teams/${s}`), d = s === now ? season : read(`s/${s}`), byId = Object.fromEntries(d.players.map((p, i) => [p[C.id], i])), get = (f) => (s === now ? read(`next/${f}`) : null), D = get('matchups'), Y = read(`next/made-${s}`), env = { zeroBars: () => () => '', SLW: ['Guards', 'Wings', 'Forwards', 'Centers'] }
    for (const r of tb.teams.filter((_, i) => i % 37 === 0)) {
      const a = await cbb.run(z.object(cbb.config.inputSchema).parse({ team: r.id, season: s })), x = a.structured, k = `${s} ${r.name}`; z.object(cbb.config.outputSchema).strict().parse(x); assert.doesNotMatch(a.text.split('Latest results')[1] || '', /\bnull\b|undefined|NaN/, k); for (const n of x.notes.filter((y) => /^[a-z_]+: /.test(y))) assert.ok(a.text.includes(n), `${k}: ${n}`)
      assert.equal(x.team.conference, onPage(['confName'], ['CONF', 'CONF27'], {}, 'confName')(r.conf, s), `${k}: the league by its name that season`)
      const T = read(`t/${s}/${r.id}`), made = flat(onPage(['nxOf', 'madeOf'], ['MF'], env, 'madeOf')(Y, r, T.roster, s))
      assert.equal(!!x.made_of, !!made, k)
      if (made) { for (const p of x.made_of.players) assert.ok(made.includes(`${p.name}${minus(p.points)}`), `${k} ${p.name}: ${made}`); assert.ok(made.includes(`Everyone else ${minus(x.made_of.everyone_else)}`), made); assert.equal(x.made_of.not_explained_by_the_men != null, /Not explained by the men/.test(made)); for (const q of x.made_of.roster_mix) assert.ok(made.includes(q.place), `${k} ${q.what} ${q.place}: ${made}`); seen.made++ }
      const portal = flat(onPage(['portalOf'], [], env, 'portalOf')(get('portal'), r, s, d, byId)); assert.equal(!!x.portal_class, !!portal, k)
      if (portal) { const q = x.portal_class; assert.match(portal, new RegExp(`At their old schools ${minus(q.at_their_old_schools).replace('+', '\\+')} Expected here ${minus(q.expected_here).replace('+', '\\+')} So far ${minus(q.so_far).replace('+', '\\+')}`)); for (const m of q.players.slice(0, 8)) assert.ok(portal.includes(`${m.name}from ${m.from} ${minus(m.expected)} ${minus(m.so_far)}`), `${k} ${m.name}: ${portal}`); seen.portal++ }
      const slow = flat(onPage(['slPlace', 'paceLine', 'slowCard'], [], { ...env, pcs: (v) => `${Math.round(v) > 0 ? '+' : Math.round(v) < 0 ? '−' : ''}${Math.abs(Math.round(v))}%`, slWord: () => '', acAnd: () => '' }, 'slowCard')(D, r.id, r, tb.tempo)); assert.equal(!!x.slows_down, !!slow, k)
      if (slow) { const pc = (v) => (v == null ? '—' : `${Math.round(v) > 0 ? '+' : Math.round(v) < 0 ? '−' : ''}${Math.abs(Math.round(v))}%`); for (const q of x.slows_down.positions) { assert.ok(slow.includes(`${q.position} ${q.nights} ${q.nights === 1 ? 'night' : 'nights'} ${pc(q.scoring_so_far_pct)} [${pc(q.predicted_scoring_pct)}] [${pc(q.predicted_shots_pct)}]`), `${k} ${q.position}: ${slow}`); const i = ['Guards', 'Wings', 'Forwards', 'Centers'].indexOf(q.position); assert.equal(q.rank_hardest_to_score_on, Object.values(D.teams).map((t) => t.pts[1][i]).sort((u, v) => u - v).indexOf(q.predicted_scoring_pct) + 1) } seen.slow++ }
      const rows = [], beat = onPage(['beatCard'], [], { ...env, beatSay: () => '', beatPos: () => '', listRow: (o) => { rows.push(o); return '' } }, 'beatCard')(D, r.id, r.name, s, d, byId); assert.equal(!!x.best_nights_against_them, !!beat, k)
      if (beat) { assert.deepEqual(x.best_nights_against_them.best_nights.map((b) => [b.name, `${b.usual_game_score.toFixed(1)} to ${b.game_score.toFixed(1)}`]), rows.map((o) => [o.name, plain(o.v).replace(/−/g, '-')]), k); assert.ok(flat(beat).includes(`on ${x.best_nights_against_them.nights_above_their_usual_pct}% of nights`)); seen.beat++ }
      const like = flat(onPage(['likeOf'], ['ALK', 'RES'], env, 'likeOf')(get('twins'), read('next/home'), r))
      if (x.plays_like) { for (const q of x.plays_like.teams) assert.ok(like.toLowerCase().includes(`${q.season} ${q.name} ${q.because.join(', ')} · ${q.finish}`.toLowerCase()), `${k} ${q.name}: ${like}`); assert.equal(x.plays_like.nobody_very_close, /Nobody is very close/.test(like)); seen.like++ }
      if (x.home_court) { assert.ok(like.includes(`Home court is worth ${x.home_court.points.toFixed(1)} points`)); assert.ok(like.toLowerCase().includes(x.home_court.verdict)); seen.home++ }
    }
  }
  for (const [k, n] of Object.entries(seen)) assert.ok(n >= 7, `${k}: ${n} teams`)
})

test('what it says about its own accuracy is what the page says, and a question it can\'t answer gets a reason', async () => {
  const said = [['march', /9% chance made the field 8% of the time, 39% was 47%, 60% was 62%, 91% was 92%/, '9% chance made the field 8% of the time, 39% was 47%, 60% was 62%, 91% was 92%'], ['march', /about 78% got in 68%/, 'we gave about 78%, and 68% of them got in'], ['nba', /71 played in the NBA\. Around Christmas it is 66 of 100/, '71 played in the NBA'], ['nba', /66 of 100/, 'it is 66 of 100'], ['shooters', /by 7\.4 points, ours by 1\.8/, 'by 7.4 points. Ours missed by 1.8'], ['risers', /about 8 of the 25 names here at Christmas were still in the top 25 at the end/, 'about 8 of the 25 names here at Christmas were still in the top 25 at the end'], ['march', /Mercyhurst, New Haven, West Florida and West Georgia/, 'Mercyhurst, New Haven, West Florida and West Georgia', { team: 'West Georgia' }]]
  for (const [view, re, page, more] of said) { assert.match((await ask({ view, ...more })).notes.join(' '), re); assert.ok(html.includes(page) || html.replace(/<\/?b>/g, '').includes(page), `the page no longer says: ${page}`) }
  assert.match((await ask({ view: 'risers', list: 'freshman_steals' })).notes.join(' '), /74% of a Christmas top 25 finished in it/); assert.ok(html.includes('74% of a Christmas top 25 finished in it'))
  for (const v of ['march', 'nba', 'shooters', 'risers']) assert.match((await ask({ view: v })).notes.join(' '), /The model's view, not a verdict/)
  await assert.rejects(ask({ view: 'march', season: '2024-25' }), new RegExp(`worked out for ${now} only`))
  await assert.rejects(ask({ view: 'nba', list: 'title' }), /not a nba list\. Choose one of: lasts, plays/)
  await assert.rejects(ask({ view: 'best_games', team: 'Duke' }), /cbb_player_splits/)
})

/* Auburn is team 2 at ESPN and Arkansas 8: every college team argument asked for two characters or more, so the id these tools hand back was refused */
test('every college team can be asked for by the id the tools give it', async () => {
  const short = search.teams.filter((t) => String(t[0]).length === 1).map((t) => t[1]); assert.ok(short.includes('Auburn') && short.includes('Arkansas'), short.join(', '))
  const all = [...(await import('../../api/_cbb.js')).tools, ...(await import('../../api/_cfb.js')).tools, tool].filter((t) => /name|One team/.test(t.config.inputSchema.team?.description || '')); assert.ok(all.length >= 7, `${all.length} tools`)
  for (const t of all) for (const [id] of search.teams) assert.ok(t.config.inputSchema.team.safeParse(id).success, `${t.name} refuses team ${id}`)
  assert.equal((await ask({ view: 'march', team: '2' })).team.name, 'Auburn')
})
