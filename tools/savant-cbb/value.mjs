// Check for the older Savant value (points over a replacement at his position) and the All-Savant Teams it picked: every player,
// every season. The published files still hold it, retention and the forecast count on it, and past honours come from it. What the
// site and the connector call Savant value since Dec 2026 is worked out from the player rating (lists.mjs, top20.mjs, and 2 and 3 here).
//
//   node --test tools/savant-cbb/value.mjs        (part of check:savant-cbb and check:savant)
//
// tools/savant-cbb/expected-value.json.gz is the Python's own answer (college_value.py dump), and it
// holds, for every player-season on the site:
//   1. the table the page reads, and the page's arithmetic in public/savant-cbb.js
// and through a real MCP client, BY NAME as a person would ask, for every man on an All-Savant Team, every season:
//   2. cbb_get_player_profile gives the new number, worked out here a second way
//   3. cbb_all_savant_team gives the All-Savant Teams, picked here a second way
// plus:
//   4. the published teams are what the table's values pick, in the page's shape
//   5. honours are only for finished seasons; player pages and Draft cards carry the same list
//
// The Python's answer is held only for FINISHED seasons: a season in progress is rebuilt every day, so a
// dump of it is stale by the next refresh (it was, Nov 3 to Nov 6: 165 players against 3,532). A season in
// progress is held to its own structure instead, and to the page's arithmetic on the same day's file.
// When a season ends, `python3 pipeline/college/college_value.py dump` adds it to the dump.
//
// No network, no keys.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import '../../public/savant-cbb.js'
import { collegeHonour, collegeHonours } from '../../scripts/lib/player-pages.mjs'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const CBB = path.join(ROOT, 'public', 'cbb')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.gz'))).toString('utf8'))
const expected = JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'tools/savant-cbb/expected-value.json.gz'))).toString('utf8'))
const idx = read('index.json')
const seasons = idx.seasons.map((x) => x.season)
const docs = Object.fromEntries(seasons.map((s) => [s, read(`s/${s}.json`)]))
const teams = Object.fromEntries(seasons.map((s) => [s, read(`allsavant/${s}.json`)]))
const honours = read('honours.json')
const finished = (s) => teams[s].final === true
// Four position groups since Dec 2026. The tables and the teams change together, in one rebuild of every season; until
// it lands the published ones still hold Guard, Wing and Big, and are held to the shape that went with them.
const groupsOf = (d) => [...new Set(d.players.map((p) => p[C.pos]).filter(Boolean))].sort()
const SHAPE = (d) => (groupsOf(d).includes('Big') ? [[['Guard'], 2], [['Wing'], 2], [['Big'], 1]] : [[['Guard'], 2], [['Wing', 'Forward'], 2], [['Center'], 1]])
test('every season has the same position groups, and they are one of the two sets', () => {
  const sets = new Set(seasons.map((s) => groupsOf(docs[s]).join(' ')))
  assert.equal(sets.size, 1, `seasons disagree: ${[...sets].join(' | ')}`)
  assert.ok(['Center Forward Guard Wing', 'Big Guard Wing'].includes([...sets][0]), [...sets][0])
})
const valueAt = (s, i) => (finished(s) ? expected[s].value[i] : docs[s].values.value.r[i])

test('every player on the site: table, page math and Python agree', () => {
  let n = 0
  for (const s of seasons) {
    const d = docs[s], e = expected[s]
    if (finished(s)) {
      assert.ok(e, `${s}: finished, but no expected values: python3 pipeline/college/college_value.py dump`)
      assert.deepEqual(d.players.map((p) => p[C.id]), e.ids, `${s}: player order`)
      assert.deepEqual(d.repl, e.repl, `${s}: replacement`)
    } else {
      const ids = d.players.map((p) => p[C.id])
      assert.equal(new Set(ids).size, ids.length, `${s}: a player twice`)
      assert.equal(d.values.value.r.length, d.players.length, `${s}: values line up with players`)
      assert.deepEqual(Object.keys(d.repl).sort(), groupsOf(d), `${s}: replacement positions`)
      for (const v of Object.values(d.repl)) assert.ok(Number.isFinite(v), `${s}: replacement ${v}`)
    }
    for (let i = 0; i < d.players.length; i++) {
      const line = M.valueLine(d, i)
      assert.equal(line ? line.value : null, valueAt(s, i), `${s} ${d.players[i][C.name]}`)
      if (line) { assert.ok(Math.abs(M.recompute(line) - line.value) < 0.6, `${s} ${d.players[i][C.name]}: rate × possessions`); n++ }
    }
  }
  assert.ok(n > 50000, `only ${n} player-seasons`)
})

test('the published teams are what the values pick', () => {
  for (const s of seasons) {
    const d = docs[s], V = d.values.value.r, P = d.players, t = teams[s]
    const q = P.map((_, i) => i).filter((i) => P[i][C.qual] && V[i] !== null && P[i][C.pos]).sort((a, b) => V[b] - V[a] || (P[a][0] < P[b][0] ? -1 : 1))
    const used = new Set()
    for (const k of ['1', '2', '3']) {
      const want = []
      for (const [pos, n] of SHAPE(d)) {
        let got = 0
        for (const i of q) { if (got === n) break; if (pos.includes(P[i][C.pos]) && !used.has(i)) { want.push(P[i][0]); used.add(i); got++ } }
      }
      assert.deepEqual(t.national[k].map((x) => x.id), want, `${s} team ${k}`)
      if (want.length === 5) {
        const seats = SHAPE(d).flatMap(([pos, n]) => Array(n).fill(pos))
        assert.ok(t.national[k].every((x, i) => seats[i].includes(x.slot) && x.slot === x.pos), `${s} team ${k}: ${t.national[k].map((x) => x.slot)}`)
      }
    }
    assert.equal(new Set(['1', '2', '3'].flatMap((k) => t.national[k].map((x) => x.id))).size, ['1', '2', '3'].reduce((a, k) => a + t.national[k].length, 0), `${s}: one national team only`)
    assert.equal(t.poy.id, P[q[0]][0], `${s}: POY is the single highest value`)
    for (const [c, team] of Object.entries(t.conference)) {
      for (const x of team) {
        const p = P.find((y) => y[0] === x.id)
        assert.equal(String(p[C.conf]), c, `${s} conf ${c}: ${x.name}`)
        if (!x.filled) assert.equal(p[C.pos], x.slot)
      }
    }
    for (const x of t.freshman) assert.equal(x.cls, 'Fr', `${s}: ${x.name} is not a freshman`)
  }
})

test('a season in progress is a standing, and only finished seasons give honours', () => {
  for (const [id, list] of Object.entries(honours)) for (const [s] of list) assert.ok(teams[s].final, `${id}: an honour in ${s}, which is not over`)
  for (const s of seasons) if (s < '2026-27') assert.equal(teams[s].final, true, s)
  const cur = idx.seasons[idx.seasons.length - 1].season
  assert.equal(teams[cur].so_far, !teams[cur].final)
})

test('NBA player pages and Draft cards show the honours on his college page', () => {
  const A = read('accolades.json'), links = read('links.json'), map = collegeHonours(ROOT), draft = readFileSync(path.join(ROOT, 'public/draft-savant.html'), 'utf8'), cbb = readFileSync(path.join(ROOT, 'public/college-basketball-savant.html'), 'utf8')
  const cut = (html, a) => { const i = html.indexOf(a); assert.ok(i > 0, `no ${a}`); return html.slice(i, html.indexOf('\n', i)) }
  const page = new Function(`var S={season:'2025-26'};${cut(cbb, 'var CONF27=')}\n${cut(cbb, 'var CONF={')}\n${cut(cbb, 'function confName(')}\n${cut(cbb, 'var WON=')}\nreturn {WON,confName}`)()
  const card = new Function('cbbWon', `${cut(draft, 'function cbbHonours(')}\nreturn cbbHonours`)
  // the short words say what the Accolades card says, and every honour but the AP's has them
  const brief = (k) => page.WON[k].replace(/^All-Savant /, '').replace('Player of the Year', 'POY')
  assert.deepEqual(A.short, Object.fromEntries(Object.keys(page.WON).filter((k) => k[0] !== 'a').map((k) => [k, brief(k)])))
  const want = (e) => (A.men[e] || []).filter((x) => x[1][0] !== 'a').map(([s, k, c]) => `${brief(k).replace('%', c && page.confName(c, s))} ${s}`)
  let n = 0
  for (const [e, nba] of Object.entries(links.nba)) { assert.deepEqual(map.get(String(nba))?.list || [], want(e), e); if (want(e).length) n++ }
  assert.equal(map.size, n); assert.ok(n > 250, `only ${n} NBA players carry a college honour`)
  const bySeason = (list) => list.reduce((o, [s, w]) => { const at = o.find((x) => x[0] === s); if (at) at[1].push(w); else o.push([s, [w]]); return o }, []).map(([s, w]) => `${s}: ${w.join(', ')}`)
  const split = (x) => [x.slice(-7), x.slice(0, -8)], say = card(A); n = 0
  for (const e of Object.values(links.by_draft)) { assert.deepEqual(say(e), bySeason(want(e).map(split)), e); if (want(e).length) n++ }
  assert.ok(n > 250, `only ${n} prospects carry one`)
  // by hand, from the All-Savant tab: Zion Williamson 2018-19, Lonzo Ball 2016-17, Oscar Tshiebwe's shared award
  const id = (name, s) => read('search.json').players.find((p) => p[1] === name && p[3] >= s)[0]
  assert.deepEqual(say(id('Zion Williamson', '2018-19')), ['2018-19: POY, 1st team, Freshman of the Year, Freshman team, ACC POY, ACC 1st team'])
  assert.match(say(id('Lonzo Ball', '2016-17'))[0], /^2016-17: POY,/); assert.ok(say(id('Oscar Tshiebwe', '2021-22')).some((x) => /^2021-22: Co-POY,/.test(x)))
  // both pages say whose teams they are: a chip that says POY alone would read as the league's award
  assert.match(draft, /' · All-Savant '\+h/); assert.match(readFileSync(path.join(ROOT, 'scripts/lib/player-pages.mjs'), 'utf8'), />All-Savant in college</)
  // a league's name goes with the season
  const T = { ...A, men: { 1: [['2025-26', 'c1', '13'], ['2026-27', 'c1', '13'], ['2026-27', 'a1']] } }
  assert.deepEqual(card(T)('1'), ['2025-26: MAAC 1st team', '2026-27: Metro 1st team']); assert.deepEqual(T.men[1].slice(0, 2).map((x) => collegeHonour(T, x)), ['MAAC 1st team 2025-26', 'Metro 1st team 2026-27'])
  // the older picks (honours.json, draft_honours) go by the older Savant value: no page or tool may read them
  for (const f of ['public/draft-savant.html', 'public/basketball-savant.html', 'public/college-basketball-savant.html', 'scripts/lib/player-pages.mjs', 'api/_cbb.js']) assert.doesNotMatch(readFileSync(path.join(ROOT, f), 'utf8'), /cbb\/honours|draft_honours|'honours\.json/, f)
})

let server, client
before(async () => {
  server = http.createServer((req, res) => {
    const f = path.join(ROOT, 'public', decodeURIComponent(req.url.split('?')[0]) + '.gz')
    if (!existsSync(f)) { res.writeHead(404); res.end(); return }
    res.writeHead(200, { 'content-type': 'application/json' })
    res.end(gunzipSync(readFileSync(f)))
  })
  await new Promise((r) => server.listen(0, r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  const { tools } = await import('../../api/_cbb.js')
  const mcp = new McpServer({ name: 't', version: '0' })
  for (const t of tools) mcp.registerTool(t.name, t.config, async (a) => { try { const r = await t.run(a); return { content: [{ type: 'text', text: r.text }], structuredContent: r.structured } } catch (e) { return { isError: true, content: [{ type: 'text', text: e.message }] } } })
  const [a, b] = InMemoryTransport.createLinkedPair()
  client = new Client({ name: 'c', version: '0' })
  await Promise.all([mcp.connect(a), client.connect(b)])
})
after(() => server.close())
const call = async (name, args) => { const r = await client.callTool({ name, arguments: args }); assert.ok(!r.isError, `${name} ${JSON.stringify(args)}: ${r.content?.[0]?.text}`); return r.structuredContent }

/* Savant value and the All-Savant picks written out again from the table, none of savant-cbb.js: his rating without its recruiting part,
   times what his season counts for (full.poss: a blowout at the share of a game he plays in closer ones, a lost game back in; pipeline/college/test_full_games.py
   holds that column to the box scores); at his position, over the average man there, each weighed by the possessions he really played. */
function again(d) {
  const S = d.samples, F = d.full, up = Math.round, gone = (x) => x === null || x === undefined
  const men = d.players.map((p, i) => {
    const rating = d.values.prtg.r[i], all = (S.poss_g || S.poss)[i]
    if (gone(rating) || gone(all)) return null
    const lost = F.back[i] || [0, 0, 0], poss = F.poss[i], rate = up(100 * (rating - (d.rparts.recruiting[i] || 0) + lost[2])) / 100
    return { i, id: p[0], pos: p[C.pos], conf: p[C.conf], cls: p[C.cls], qual: p[C.qual], rate, poss, all: all + lost[1], value: up(rate * poss / 10) / 10 }
  })
  const zero = {}
  for (const pos of groupsOf(d)) { const g = men.filter((m) => m && m.pos === pos); zero[pos] = up(100 * g.reduce((a, m) => a + m.rate * m.all, 0) / g.reduce((a, m) => a + m.all, 0)) / 100 }
  for (const m of men) if (m && m.pos) m.here = up((m.rate - zero[m.pos]) * m.poss / 10) / 10
  return { men, zero, ranked: men.filter((m) => m && m.qual && m.pos).sort((a, b) => b.here - a.here || (a.id < b.id ? -1 : 1)) }   // a tie goes by id: Massinburg and Harper, 193.2 each in 2018-19
}
/* Player of the Year written out again (Adam, Dec 30, 2026): the men within 3% of the top total, the best of them per possession, and with him whoever is
   less than a point away. */
function poyAgain(men) {
  const L = men.filter((m) => m && m.qual).sort((a, b) => b.value - a.value), top = L[0].value
  const near = L.filter((m) => m === L[0] || (top > 0 && m.value >= 0.97 * top)), won = near.slice().sort((a, b) => b.rate - a.rate || b.value - a.value)[0]
  return { won, near, all: near.filter((m) => Math.round(10 * Math.abs(m.value - won.value)) < 10) }
}
test('the connector, by name, on every man of the All-Savant Teams: today\'s Savant value and teams, not the older ones', { timeout: 300000 }, async () => {
  let n = 0, moved = 0
  for (const s of seasons) {
    const d = docs[s], { men, zero, ranked } = again(d), used = new Set(), byValue = men.filter((m) => m && m.qual).sort((a, b) => b.value - a.value)
    for (const [k, name] of ['first', 'second', 'third'].entries()) {
      const want = SHAPE(d).flatMap(([pos, seats]) => { const got = ranked.filter((m) => pos.includes(m.pos) && !used.has(m.id)).slice(0, seats); got.forEach((m) => used.add(m.id)); return got })
      const a = await call('cbb_all_savant_team', { season: s, team: name })
      assert.deepEqual(a.players.map((x) => x.id).sort(), want.map((m) => m.id).sort(), `${s} ${name}`)
      assert.equal(a.label, `All-Savant ${name} team`)
      assert.deepEqual(a.position_averages, zero, s)
      for (const x of a.players) {
        const m = men.find((y) => y && y.id === x.id), of = byValue.filter((y) => y.value > m.value).length + 1
        assert.deepEqual([x.savant_value, x.position_value], [m.value, m.here], `${s} ${x.name}`)
        const r = await call('cbb_get_player_profile', { player: x.name, season: s, group: 'impact' })
        assert.equal(r.player.id, x.id, `${s}: "${x.name}" resolved to ${r.player.name}`)
        assert.deepEqual([r.savant_value.value, r.savant_value.rate, r.savant_value.full_game_possessions, r.savant_value.position_value], [m.value, m.rate, m.poss, m.here], `${s} ${x.name}`)
        assert.deepEqual([r.savant_value.national_rank.rank, r.savant_value.national_rank.of], [of, byValue.length], `${s} ${x.name}`)
        const bar = r.stats.find((y) => y.key === 'value')
        if (bar) assert.equal(bar.value, m.value, `${s} ${x.name}: one number on the bar and in the line`)
        assert.equal(r.tier, d.tier)
        assert.ok(r.adjustment_confidence && r.schedule_strength, `${s} ${x.name}`)
        if (m.value !== valueAt(s, m.i)) moved++
        n++
      }
    }
    const f = await call('cbb_all_savant_team', { season: s, team: 'freshman' })
    assert.ok(f.players.length === 5 && f.players.every((x) => x.class === 'Fr'), s)
    assert.deepEqual(f.freshman_of_the_year.map((x) => x.id), poyAgain(men.filter((m) => m && m.cls === 'Fr')).all.map((m) => m.id), `${s} Freshman of the Year`)
    const y = await call('cbb_all_savant_team', { season: s, team: 'player_of_the_year' }), want = poyAgain(men)
    assert.deepEqual(y.players.map((x) => [x.id, x.savant_value, x.rate]), want.all.map((m) => [m.id, m.value, m.rate]), s)
    assert.deepEqual((y.close || []).map((x) => x.id), want.near.length > 1 ? want.near.map((m) => m.id) : [], `${s}: who else was within 3%`)
    assert.equal(y.label, want.all.length > 1 ? 'All-Savant Co-Players of the Year' : 'All-Savant Player of the Year')
  }
  assert.ok(n >= 200 && moved > 0.95 * n, `${n} men, ${moved} with a number the older table does not have`)
})

test('Player of the Year as Adam settled it, by hand, and a conference has its own', async () => {
  const poy = async (season, conference) => (await call('cbb_all_savant_team', { season, team: 'player_of_the_year', ...(conference ? { conference } : {}) }))
  const names = async (...a) => (await poy(...a)).players.map((x) => x.name)
  const z = (await call('cbb_get_player_profile', { player: 'Zion Williamson', season: '2018-19', group: 'impact' })).savant_value
  assert.deepEqual([z.games, z.games_back, z.national_rank.rank], [33, 2, 2])      // 31 on his profile; the two lost to a broken box score count here (B644)
  assert.deepEqual(await names('2018-19'), ['Zion Williamson'])                      // 297.8 at +14.9 per 100, over Cassius Winston's 300.4 at +12.7
  assert.deepEqual((await poy('2018-19')).close.map((x) => x.name), ['Cassius Winston', 'Zion Williamson'])
  assert.deepEqual(await names('2021-22'), ['Keegan Murray', 'Oscar Tshiebwe'])      // 271.9 and 271.6: the one tie
  assert.deepEqual(await names('2022-23'), ['Zach Edey'])
  assert.deepEqual(await names('2023-24'), ['Zach Edey'])
  assert.deepEqual(await names('2018-19', 'Big Ten'), ['Cassius Winston'])
  for (const [s, c] of [['2018-19', 'ACC'], ['2025-26', 'SEC'], ['2016-17', 'WCC']]) {
    const d = docs[s], { men } = again(d), y = await poy(s, c), id = d.players.find((p) => p[C.id] === y.players[0].id)[C.conf]
    assert.deepEqual(y.players.map((x) => x.id), poyAgain(men.filter((m) => m && m.conf === id)).all.map((m) => m.id), `${s} ${c}`)
    assert.equal(y.label, `All-Savant ${c} Player of the Year`)
  }
  await assert.rejects(call('cbb_all_savant_team', { team: 'conference' }), /Name a conference/)
  await assert.rejects(call('cbb_all_savant_team', { team: 'player_of_the_year', conference: 'Nowhere' }), /No conference matches/)
})

test('a career, a roster and a leaderboard give the same number as the profile', async () => {
  const s = '2024-25', m = again(docs[s]).men.find((x) => x && docs[s].players[x.i][C.name] === 'Johni Broome')
  assert.equal(m.value, 309.5)                                                       // by hand: (15.7 - .21) x 1,998 / 100, Dec 30, 2026
  const career = await call('cbb_player_career', { player: 'Johni Broome' }), row = career.seasons.find((x) => x.season === s)
  assert.equal(row.savant_value.value, m.value)
  const team = await call('cbb_team_profile', { team: 'Auburn', season: s })
  assert.equal(team.roster.find((x) => x.name === 'Johni Broome').savant_value, m.value)
  const top = await call('cbb_leaderboard', { stat: 'value', season: s, limit: 2 })
  assert.deepEqual(top.rows.map((x) => [x.name, x.value]), [['Johni Broome', 309.5], ['Cooper Flagg', 271.2]])
})

test('box-score seasons say so', async () => {
  const s = seasons.find((x) => docs[x].tier === 'box')
  const d = docs[s], p = d.players.find((x) => x[C.qual])
  const r = await call('cbb_get_player_profile', { player: p[0], season: s })
  const by = Object.fromEntries(r.stats.map((x) => [x.key, x]))
  assert.equal(by.rapm.tracked, false)
  assert.match(by.rapm.note, /not tracked before 2024-25/)
  assert.equal(by.pts.tracked, true)
  const z = await call('cbb_get_player_profile', { player: p[0], season: s, group: 'shooting' })
  assert.equal(Object.fromEntries(z.stats.map((x) => [x.key, x])).rim_fg.tracked, false)
})
