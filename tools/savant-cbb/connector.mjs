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

let server, api, tools, built = {}
before(async () => {
  server = http.createServer((q, r) => {
    const u = decodeURIComponent(q.url.split('?')[0]), f = path.join(ROOT, 'public', u + '.gz'), k = /^\/cbb\/career\/(\d\d)\.json$/.exec(u)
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
