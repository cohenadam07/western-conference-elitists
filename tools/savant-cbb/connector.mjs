// The connector (api/_cbb.js) held to the CBB Savant page, for what the page works out in its own script and not in public/savant-cbb.js:
// who is in his fifth year, a man's age or the guess at it, what he has won, his career lines, and the names of the conferences.
// The page's own functions are cut out of public/college-basketball-savant.html and run beside the connector's.
//
//   node --test tools/savant-cbb/connector.mjs        (part of check:savant-cbb)
//
// Savant value, the All-Savant teams and Player of the Year are in value.mjs. No network, no keys.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { z } from 'zod'
import '../../public/savant-cbb.js'
import { clearCache } from '../../api/_core.js'
import { careers, noGhosts } from '../../scripts/lib/cbb-careers.mjs'
import { seasonRoles } from '../../scripts/lib/cbb-roles.mjs'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(import.meta.dirname, '../..'), CBB = path.join(ROOT, 'public', 'cbb')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))))
const html = readFileSync(path.join(ROOT, 'public/college-basketball-savant.html'), 'utf8')
const idx = read('index'), seasons = idx.seasons.map((x) => x.season).sort(), now = idx.current
const season = (s) => M.withSeasonValue(noGhosts(read(`s/${s}`)))
// one of the page's functions or lists, from its first line to the first line that ends it
const cut = (start, end = '\n') => { const i = html.indexOf(start); assert.ok(i > 0, `the page no longer has ${start}`); return html.slice(i, html.indexOf(end, i)) }
const page = new Function('M', 'C', 'IDX', 'S', 'AAS', 'ord', `${cut('var CONF27=')}\n${cut('var CONF={')}\n${cut('function confName(')}\n${cut('function markYears(')}\n${cut('function clsOf(')}\n${cut('function clsKey(')}\n${cut('function ageLine(', '\n}') + '\n}'}\n${cut('function aaOf(')}\n${cut('function aaTeam(')}\n${cut('var WON=')}\n${cut('function wonNow(', '\n}') + '\n}'}
return { confName, markYears, clsOf, clsKey, ageLine, wonNow, WON }`)(M, C, idx, { season: now }, {}, (n) => `${n}th`)

// roles/<season>.json is made in the build and never stored: the build's own code makes it here for both sides
const ROLES = {}, roles = (s) => (ROLES[s] ||= seasonRoles(CBB, s))
let noRoles = false
let server, api, tools, built = {}
before(async () => {
  server = http.createServer((q, r) => {
    const u = decodeURIComponent(q.url.split('?')[0]), f = path.join(ROOT, 'public', u + '.gz'), k = /^\/cbb\/career\/(\d\d)\.json$/.exec(u), ro = /^\/cbb\/roles\/(\d{4}-\d\d)\.json$/.exec(u)
    if (ro && !noRoles) { r.writeHead(200); r.end(JSON.stringify(roles(ro[1]))); return }
    if (k && built[k[1]]) { r.writeHead(200); r.end(JSON.stringify(built[k[1]])); return }
    if (!existsSync(f)) { r.writeHead(404); r.end(); return }
    r.writeHead(200); r.end(gunzipSync(readFileSync(f)))
  })
  await new Promise((r) => server.listen(0, r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  api = await import('../../api/_cbb.js'); tools = Object.fromEntries(api.tools.map((t) => [t.name, t]))
})
after(() => server.close())
const call = async (name, args) => { const t = tools[name], r = await t.run(z.object(t.config.inputSchema).parse(args)); z.object(t.config.outputSchema).parse(r.structured); return r }

test('fifth years: every man of every season is called what the page calls him, and the class filter splits them the same way', async () => {
  let n = 0
  for (const s of seasons) {
    const Y = read(`years/${s}`), a = page.markYears(read(`s/${s}`), Y).players, b = api.markYears(read(`s/${s}`), Y).players
    a.forEach((p, i) => { assert.equal(b[i].nth, p.nth, `${s} ${p[C.name]}`); if (p.nth) n++ })
  }
  assert.ok(n > 1500, `${n} men past their fourth year`)
  const d = page.markYears(season(now), read(`years/${now}`)), T = M.topSeasons(d, Infinity).rows
  for (const cls of ['5th', 'Sr', 'Gr', 'Fr']) {
    const want = T.filter((r) => page.clsKey(d.players[r.i]) === cls), got = (await call('cbb_leaderboard', { stat: 'value', season: now, class: cls, limit: 100 })).structured
    assert.equal(got.players, want.length, cls)
    assert.deepEqual(got.rows.map((x) => [x.id, x.class]), want.slice(0, 100).map((r) => [d.players[r.i][C.id], page.clsOf(d.players[r.i])]), cls)
  }
  const p = d.players.find((x) => x.nth && x[C.qual]), one = (await call('cbb_get_player_profile', { player: p[C.id], season: now, group: 'impact' })).structured.player
  assert.equal(one.class, `${p.nth}th year`)
  const roster = (await call('cbb_team_profile', { team: p[C.team], season: now })).structured.roster
  for (const m of roster) { const q = d.players.find((x) => x[C.id] === m.id && x[C.team] === p[C.team]); if (q) assert.equal(m.class, page.clsOf(q), m.name) }
})

test('ages: the real one where there is a birthday, "about" and how it was guessed where there is not, and never the stand-in', async () => {
  const seen = { real: 0, about: 0, none: 0 }
  for (const s of ['2016-17', '2024-25', now]) {
    const d = read(`s/${s}`)
    for (const p of d.players.filter((_, i) => i % 151 === 0)) {
      const rows = ((read(`p/${String(p[C.id]).slice(-2)}`)[p[C.id]] || {}).r) || [], line = page.ageLine(p, s, rows)
      const r = await call('cbb_get_player_profile', { player: p[C.id], season: s, group: 'impact' }), x = r.structured.player
      if (/^About/.test(line)) { assert.deepEqual([x.age_feb_1, `About ${x.age_about}`], [null, line.split('<')[0]], `${s} ${p[C.name]}`); assert.match(r.text, new RegExp(`about ${x.age_about} years old \\(his birthday is not on file, so his age is a guess`)); assert.ok(r.structured.notes.some((k) => /birthday is not on file/.test(k))); seen.about++ }
      else if (line === 'Not on file') { assert.deepEqual([x.age_feb_1, x.age_about], [null, undefined], p[C.name]); assert.match(r.text, /age not on file/); seen.none++ }
      else { assert.equal(x.age_feb_1.toFixed(1), line, p[C.name]); assert.equal(x.age_about, undefined); seen.real++ }
    }
  }
  assert.ok(seen.real > 20 && seen.about > 30, JSON.stringify(seen))
  // a same-age pool is made of real ages only, and a man without one is told so
  const d = read(`s/${now}`), young = d.players.find((p) => p[C.qual] && M.ageOf(p, now) > 20 && M.ageOf(p, now) < 22), guess = d.players.find((p) => p[C.qual] && M.ageOf(p, now) === null && p[C.age] !== null)
  const want = d.players.filter((p) => p[C.qual] && M.ageOf(p, now) !== null && Math.abs(p[C.age] - young[C.age]) <= 0.5).length
  assert.equal((await call('cbb_get_player_profile', { player: young[C.id], season: now, pool: 'same_age', group: 'impact' })).structured.pool.players, want)
  assert.match((await call('cbb_get_player_profile', { player: guess[C.id], season: now, pool: 'same_age', group: 'impact' })).structured.pool.widened, /no birthdate on file/)
  const cls = (await call('cbb_get_player_profile', { player: guess[C.id], season: now, pool: 'same_class', group: 'impact' })).structured.pool
  assert.equal(cls.players, d.players.filter((p) => p[C.qual] && p[C.cls] === guess[C.cls]).length, 'the page\'s other pool, his own class')
})

test('honours: what the page\'s Accolades card says, for finished seasons and the one in progress, the AP\'s named as the AP\'s', async () => {
  // the same words, but a conference's award says All-Savant: away from the page it would read as the league's own
  for (const [k, w] of Object.entries(page.WON)) assert.equal(api.WON[k], /^cps?$/.test(k) ? `All-Savant ${w}` : w, k)
  assert.deepEqual(Object.keys(api.WON).sort(), Object.keys(page.WON).sort())
  const A = read('accolades'), d = season(now), over = idx.seasons.find((x) => x.season === now).final
  assert.ok(!A.seasons.includes(now))
  // everyone on the country's teams and on two conferences', and a man in a hundred of the rest: each answer works the teams out again
  const t = M.allAmericans(d), on = new Set([...t.national.flat(), ...t.freshman, ...t.cut('23').flat(), ...t.cut('13').flat()].map((r) => r.i))
  let men = 0
  for (const i of d.players.keys()) if (on.has(i) || i % 100 === 0) { const a = page.wonNow(d, i); assert.deepEqual(api.wonNow(d, i), a, d.players[i][C.name]); if (a.length) men++ }
  assert.ok(men >= on.size && on.size > 35, `${men} men on a team so far`)
  const ap = Object.entries(A.men).filter(([, l]) => l.some((x) => x[1][0] === 'a')).map(([id]) => id)
  for (const id of [...ap.filter((_, k) => k % 25 === 0), M.allAmericans(d).national[0].map((r) => d.players[r.i][C.id])[0]]) {
    const r = (await call('cbb_get_player_profile', { player: id, group: 'impact' })), i = d.players.findIndex((p) => p[C.id] === id), onNow = r.structured.season === now
    const want = [...(A.men[id] || []), ...(onNow ? page.wonNow(d, i).map((x) => [now, ...x]) : [])].map((x) => `${x[0]} ${/^cps?$/.test(x[1]) ? 'All-Savant ' : ''}${page.WON[x[1]].replace('%', x[2] != null ? page.confName(x[2], x[0]) : '')}`)
    assert.deepEqual(r.structured.honours.map((h) => `${h.season} ${h.label}`).sort(), want.sort(), id)
    for (const h of r.structured.honours) { assert.equal(h.voted_by, /^AP/.test(h.label) ? 'AP' : undefined); assert.equal(!!h.so_far, h.season === now && !over) }
  }
  const zion = (await call('cbb_get_player_profile', { player: 'Zion Williamson', group: 'impact' })).structured.honours.map((h) => h.label)
  assert.ok(zion.includes('All-Savant Player of the Year') && zion.includes('All-Savant ACC Player of the Year') && zion.includes('AP All-American, 1st team'), zion.join(', '))
})

test('a career: his rating, Savant value and All-Savant team each season, the same from the site\'s small file and from the season tables', async () => {
  const all = careers(CBB), some = Object.keys(all).sort().filter((_, k) => k % 25 === 0), prtg = read('registry').stats.find((s) => s.key === 'prtg')
  const docs = {}, line = (s, id) => { const d = (docs[s] ||= season(s)); return M.careerRows(d, prtg)(d.players.findIndex((p) => p[C.id] === id)) }
  for (const k of some) {
    const id = Object.keys(all[k].men).find((x) => Object.keys(all[k].men[x]).length > 2), plain = (await call('cbb_player_career', { player: id })).structured
    built = { [k]: all[k] }
    clearCache()
    const small = (await call('cbb_player_career', { player: id })).structured
    built = {}; clearCache()
    assert.deepEqual(small, plain, id)
    for (const x of plain.seasons) {
      const L = line(x.season, id)
      assert.deepEqual([x.player_rating?.rating ?? null, x.player_rating?.rank ?? null, x.savant_value?.value ?? null, x.savant_value?.national_rank ?? null, x.all_savant_team], [L[0], L[1] || null, L[2], L[3] || null, L[5] || null], `${id} ${x.season}`)
      assert.ok(!x.stats.value, 'one Savant value, not the older one beside it')
    }
  }
})

test('the Savant value list is the page\'s, every season: the same men in the same order with the same ranks', async () => {
  for (const s of seasons) {
    const d = season(s), T = M.topSeasons(d, 100), a = (await call('cbb_leaderboard', { stat: 'value', season: s, limit: 100 })).structured
    assert.equal(a.players, T.of, s)
    assert.deepEqual(a.rows.map((x) => [x.rank, x.id, x.value]), T.rows.map((r) => [r.rank, d.players[r.i][C.id], r.total]), s)
  }
})

test('conferences go by the page\'s names, in the season asked, and both names find them', async () => {
  for (const [s, name] of [[now, 'Metro'], ['2025-26', 'MAAC'], [now, 'UAC'], ['2025-26', 'WAC']]) {
    const t = (await call('cbb_team_rankings', { season: s, conference: name, limit: 3 })).structured
    assert.equal(t.conference, page.confName(t.teams[0].conf, s)); assert.equal(t.conference, name)
  }
  assert.equal((await call('cbb_team_rankings', { season: now, conference: 'MAAC', limit: 1 })).structured.conference, 'Metro')
})

/* The page's Starters or Bench menu (Adam, Dec 31, 2026). Its All-Savant view is run whole, with the cards it draws handed back instead */
const line = (n, end) => { const i = html.indexOf(`function ${n}(`); assert.ok(i > 0, `the page no longer has ${n}()`); return html.slice(i, html.indexOf(end || '\n', i) + (end ? 2 : 0)) }
async function pageTeams(s, rrole, rconf) {
  const five = [], out = {}, env = { M, C, IDX: idx, AAS: {}, REG: read('registry'), esc: String, n0: String, S: { season: s, rrole, rconf, rpos: 'all', rcls: 'all' }, whoMenus: null,
    load: async (f) => (/^roles/.test(f) ? roles(s) : season(s)), aaPanel: (name, men) => { five.push([name, men.map((r) => r.i)]); return '' }, poyCard: (d, w, sn, whose) => { out.whose = whose; out.poy = w.shared.map((r) => r.i); return '' } }
  const world = new Proxy(env, { has: (_, k) => typeof k === 'string', get: (t, k) => (k === Symbol.unscopables ? undefined : t[k] != null ? t[k] : k in globalThis ? globalThis[k] : k === 'AAN' ? ['1st', '2nd', '3rd'] : () => '') })
  await new Function('world', `with(world){return (function(){var RO=null;${cut('var CONF27=')}\n${cut('var CONF={')}\n${cut('function confName(')}\nfunction whoMenus(d){return roleMenu(d);}\n${['aaOf', 'withRoles', 'roleOn', 'inRole', 'roleMenu'].map((n) => line(n)).join('\n')}\n${line('rolePick', '\n}')}\n${line('roleSay', '\n}')}\n${line('vAllSavant', '\n}')}\nreturn vAllSavant()})()}`)(world)
  return { ...out, five }
}
test('starters or bench: the lists hold the page\'s men, the All-Savant teams and Player of the Year are the page\'s, and a season that can\'t be split says so', async () => {
  for (const s of ['2016-17', '2024-25', now]) {
    const d = season(s), R = roles(s), T = M.topSeasons(d, Infinity).rows
    for (const [role, key] of [['starters', 'start'], ['bench', 'bench']]) {
      const k = `${s} ${role}`, want = T.filter((r) => R[key][d.players[r.i][C.id]]), got = (await call('cbb_leaderboard', { stat: 'value', season: s, role, limit: 100 })).structured
      assert.equal(got.players, want.length, k); assert.ok(want.length < T.length)
      assert.deepEqual(got.rows.map((x) => [x.id, x.started, x.of_games]), want.slice(0, 100).map((r) => { const id = d.players[r.i][C.id]; return [id, ...R[key][id]] }), k)
      const all = (await call('cbb_leaderboard', { stat: 'pts', season: s, limit: 100 })).structured, some = (await call('cbb_leaderboard', { stat: 'pts', season: s, role, limit: 100 })).structured
      const both = all.rows.filter((x) => R[key][x.id]); assert.deepEqual(some.rows.slice(0, both.length).map((x) => [x.id, x.value, x.percentile]), both.map((x) => [x.id, x.value, x.percentile]), `${k}: a percentile stays against everyone`)
      for (const [conference, cid] of [[undefined, 'all'], ['Big 12', '8']]) {
        const page = await pageTeams(s, key, cid)
        for (const [n, team] of ['first', 'second', 'third'].entries()) {
          if (!page.five[n]) continue
          const a = (await call('cbb_all_savant_team', { season: s, team, role, conference })).structured
          assert.deepEqual(a.players.map((p) => p.id), page.five[n][1].map((i) => d.players[i][C.id]), `${k} ${team} ${cid}`)
          for (const p of a.players) assert.deepEqual([p.started, p.of_games], R[key][p.id])
          assert.ok(a.label.startsWith(page.five[n][0].split(/ 1st| 2nd| 3rd/)[0]), `${a.label}: ${page.five[n][0]}`)
        }
        const w = (await call('cbb_all_savant_team', { season: s, team: 'player_of_the_year', role, conference })).structured
        assert.deepEqual(w.players.map((p) => p.id), page.poy.map((i) => d.players[i][C.id]), `${k} Player of the Year ${cid}`)
      }
      const fr = (await call('cbb_all_savant_team', { season: s, team: 'freshman', role })).structured; assert.ok(fr.players.every((p) => p.class === 'Fr' && R[key][p.id]) && fr.freshman_of_the_year.every((p) => R[key][p.id]))
    }
  }
  // by hand: Payton Sandfort, the Big Ten's sixth man of the year, started 7 of 33
  const iowa = (await call('cbb_leaderboard', { stat: 'value', season: '2022-23', role: 'bench', team: 'Iowa' })).structured.rows.find((x) => x.name === 'Payton Sandfort'); assert.deepEqual([iowa.started, iowa.of_games], [7, 33])
  for (const name of ['cbb_leaderboard', 'cbb_all_savant_team']) {
    await assert.rejects(call(name, { season: '2009-10', role: 'bench' }), /can't be told apart in 2009-10: too many/)
    noRoles = true; clearCache()
    await assert.rejects(call(name, { season: now, role: 'bench' }), /not on file/); await call(name, { season: now })
    noRoles = false; clearCache()
  }
})
