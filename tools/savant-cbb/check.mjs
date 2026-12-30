// Check for CBB Savant: the files pipeline/college/build.py writes under public/cbb/,
// the page, and the connector section (api/_cbb.js) that quotes them.
//
//   node --test tools/savant-cbb/check.mjs        (npm run check:savant-cbb)
//
// What it holds:
//   1. the files are whole: every season the index lists has a table, a teams file and team files;
//      every stat in a table is in the registry, and every registry stat has an explainer
//   2. nothing that must not ship is in the files: no birthdates, no Torvik ratings, no CBBD field
//   3. the numbers are sound: pools over the floor, percentiles 1..99, "not tracked" kept apart from
//      zero, and no season shows lineups it did not earn
//   4. every connector value is held to the page's own math: each tool is called through a real MCP
//      client against these very files, and its percentile is recomputed here with public/savant-cbb.js
//      over the same table the page reads
//   5. the page's script parses, and every percentile names its pool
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
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const CBB = path.join(ROOT, 'public', 'cbb')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.gz'))).toString('utf8'))
const reg = read('registry.json')
const idx = read('index.json')
const byKey = Object.fromEntries(reg.stats.map((s) => [s.key, s]))

test('the registry is complete: every stat has its explainer', () => {
  assert.ok(reg.stats.length >= 40)
  for (const s of reg.stats) for (const k of ['label', 'group', 'kind', 'unit', 'what', 'formula', 'source', 'start']) assert.ok(s[k] !== undefined && s[k] !== '', `${s.key}: ${k}`)
  for (const s of reg.stats) assert.ok(reg.groups.includes(s.group), s.key)
})

test('every season the index lists has its files, and every stat in a table is in the registry', () => {
  for (const x of idx.seasons) {
    const d = read(`s/${x.season}.json`)
    for (const k of Object.keys(d.values)) assert.ok(byKey[k], `${x.season}: ${k} is not in the registry`)
    assert.equal(d.players.length, x.players)
    for (const c of Object.values(d.values)) for (const arr of Object.values(c)) assert.equal(arr.length, d.players.length)
    const t = read(`teams/${x.season}.json`)
    assert.ok(t.teams.length >= 2)
    for (const r of t.teams.slice(0, 12)) assert.ok(existsSync(path.join(CBB, 't', x.season, `${r.id}.json.gz`)), `${x.season} ${r.name}`)
  }
})

test('no birthdate, Torvik rating or CBBD field reaches public/cbb', () => {
  const banned = /"(dob|birthdate|dateOfBirth|porpag|bpm_torvik|usg_torvik|offensiveRating|gameSourceId|onFloor|shotInfo|athleteSourceId)"/i
  const walk = (d) => readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(path.join(d, e.name)) : [path.join(d, e.name)]))
  const files = walk(CBB).filter((f) => f.endsWith('.gz'))
  for (const f of files.filter((_, i) => i % 7 === 0 || !/\/(t|p)\//.test(_))) assert.ok(!banned.test(gunzipSync(readFileSync(f)).toString('utf8')), f)
  for (const col of read(`s/${idx.seasons[0].season}.json`).cols) assert.ok(!/birth|dob/i.test(col))
})

test('B224: an adjusted value with no raw value never reaches the page, and nothing real is taken out', () => {
  // the page's own function, out of the built page. Seasons finished before Dec 2026 still hold such values (a man with no
  // threes given the league's 3P%) until each is rebuilt
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  const fn = html.match(/^function noGhosts\(d\)\{.*\}$/m)
  assert.ok(fn && /return sn\?M\.withSeasonValue\(noGhosts\(markYears\(d,a\[1\]\)\)\):/.test(html), 'the page cleans every season file as it loads it')
  const noGhosts = new Function(`${fn[0]};return noGhosts;`)()
  for (const x of idx.seasons) {
    const was = read(`s/${x.season}.json`), d = noGhosts(read(`s/${x.season}.json`))
    for (const [k, c] of Object.entries(d.values)) for (const [raw, adj] of [['r', 'a'], ['rg', 'ag']]) {
      if (!c[raw] || !c[adj]) continue
      c[adj].forEach((v, i) => {
        assert.equal(v == null, c[raw][i] == null, `${x.season} ${k}.${adj} ${d.players[i][1]}`)
        if (c[raw][i] != null) assert.equal(v, was.values[k][adj][i])
      })
      assert.deepEqual(c[raw], was.values[k][raw])
    }
    const i = d.players.findIndex((p) => p[0] === '4600663')          // Zach Edey
    if (x.season === '2023-24') {
      assert.equal(d.samples.n_fg3a[i] || 0, 0)
      const r = M.row(d, reg, byKey.fg3, i, { poolName: 'pos', adj: true, gt: false, per: 70 })
      assert.deepEqual([r.tracked, r.reason, r.pct], [false, 'no value', undefined])
    }
  }
})

test('pools are over the floor, or widened and labelled; percentiles sit in 1..99', () => {
  for (const x of idx.seasons) {
    const d = read(`s/${x.season}.json`)
    if (x.qualified < 300) continue
    let n = 0
    for (let i = 0; i < d.players.length; i += 41) {
      for (const pool of Object.keys(M.POOLS)) {
        const p = M.pool(d, reg, i, pool)
        if (p.name !== pool) assert.ok(p.widened, 'a changed pool must say so')
        assert.ok(p.ids.length >= reg.min_pool || d.players[i][M.COL.age] == null, `${x.season} ${pool}: ${p.ids.length}`)
        const label = M.poolLabel(p, d.players[i], { adj: true, season: x.season })
        assert.match(label, /^vs .+, (opponent-adjusted|raw), \d{4}-\d{2}$/)
      }
      for (const s of reg.stats) {
        const r = M.row(d, reg, s, i, { poolName: 'pos', adj: true, gt: false, per: 70 })
        if (r.pct != null) { assert.ok(r.pct >= 1 && r.pct <= 99, `${s.key} ${r.pct}`); n++ }
        if (r.tracked === false) assert.equal(r.value, undefined, 'not tracked is not zero')
      }
    }
    assert.ok(n > 1000, `${x.season}: only ${n} percentiles`)
  }
})

test('a season without lineups shows none', () => {
  for (const x of idx.seasons) {
    if (x.court) continue
    const d = read(`s/${x.season}.json`)
    for (const k of ['onoff', 'onoff_luck', 'rapm']) assert.ok(d.values[k].r.every((v) => v === null), `${x.season} ${k}`)
  }
})

test('the page parses, names its pool and starts itself', () => {
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  const js = html.slice(html.lastIndexOf('<script>') + 8, html.lastIndexOf('</script>'))
  new Function(js) // eslint-disable-line no-new-func
  assert.match(js, /poolLabel/)
  assert.match(html, /Some birthdates come from T-Rank's public player file/)
  assert.match(html, /viewport-fit=cover/)
  assert.ok(!/fictional|dir-ledger|dir-terminal/.test(html))
})

// ---- the connector, against these files -----------------------------------------------
let server, client, S
before(async () => {
  server = http.createServer((req, res) => {
    const u = decodeURIComponent(req.url.split('?')[0])
    const f = path.join(ROOT, 'public', u + '.gz')
    if (!existsSync(f)) { res.writeHead(404); res.end(); return }
    res.writeHead(200, { 'content-type': 'application/json' })
    res.end(gunzipSync(readFileSync(f)))
  })
  await new Promise((r) => server.listen(0, r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  process.env.VERCEL_URL = ''
  const { tools } = await import('../../api/_cbb.js')
  S = tools
  const mcp = new McpServer({ name: 't', version: '0' })
  const { tools: dataroomTools } = await import('../../api/_dataroom.js')
  for (const t of [...tools, ...dataroomTools]) mcp.registerTool(t.name, t.config, async (a) => { try { const r = await t.run(a); return { content: [{ type: 'text', text: r.text }], structuredContent: r.structured } } catch (e) { return { isError: true, content: [{ type: "text", text: e.message }] } } })
  const [a, b] = InMemoryTransport.createLinkedPair()
  client = new Client({ name: 'c', version: '0' })
  await Promise.all([mcp.connect(a), client.connect(b)])
})
after(() => server.close())
const call = async (name, args = {}) => {
  const r = await client.callTool({ name, arguments: args })
  assert.ok(!r.isError, `${name}: ${r.content?.[0]?.text}`)
  return r.structuredContent
}

test('every connector value equals the page\'s math', async () => {
  const s = idx.default_season
  const d = M.withSeasonValue(read(`s/${s}.json`))                                    // as the page reads it
  const q = d.players.map((p, i) => [p, i]).filter(([p]) => p[M.COL.qual])
  let n = 0
  for (const [p, i] of q.filter((_, k) => k % Math.ceil(q.length / 12) === 0)) {
    for (const [pool, key] of [['position', 'pos'], ['all', 'all'], ['high_major', 'hm']]) {
      const a = await call('cbb_get_player_profile', { player: p[0], season: s, pool })
      assert.equal(a.player.id, p[0])
      assert.match(a.pool.name, /^vs /)
      for (const st of a.stats) {
        const r = M.row(d, reg, byKey[st.key], i, { poolName: key, adj: true, gt: false, per: 70 })
        assert.equal(st.percentile ?? null, r.pct ?? null, `${p[1]} ${st.key} ${pool}`)
        if (r.tracked && !r.low) assert.equal(st.shown, r.shown)
        if (!r.tracked) assert.equal(st.value, null)
        n++
      }
    }
  }
  assert.ok(n > 1000, `only ${n} values compared`)
})

test('RAPM says it is early, on the page and through the connector', async () => {
  assert.match(reg.rapm_early, /pools 2024-25 onward/)
  assert.match(reg.rapm_early, /firms up as the season goes/)
  for (const k of ['rapm', 'rapm_o', 'rapm_d']) assert.ok(byKey[k].note.includes(reg.rapm_pool), `${k} explainer`)
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.match(html, /REG\.rapm_early/)
  const s = idx.seasons.find((x) => x.final === false).season
  const d = read(`s/${s}.json`)
  const p = d.players.find((x) => x[M.COL.qual])
  const a = await call('cbb_get_player_profile', { player: p[0], season: s })
  for (const st of a.stats.filter((x) => x.key.startsWith('rapm'))) assert.equal(st.early, reg.rapm_early)
  assert.equal((await call('cbb_leaderboard', { stat: 'rapm', season: s })).early, reg.rapm_early)
})

// B59 (Dec 2026): Cameron Boozer's 2025-26 card said his RAPM "firms up as the season goes", months after it ended,
// and With/Without read "With Cameron Boozer, without nobody".
test('a finished season says its RAPM is final, and With/Without names only the side asked for', async () => {
  const full = async (name, args) => {
    const r = await client.callTool({ name, arguments: args })
    assert.ok(!r.isError, `${name}: ${r.content?.[0]?.text}`)
    return { ...r.structuredContent, text: r.content[0].text }
  }
  assert.ok(!/firms up/.test(reg.rapm_final) && /Final/.test(reg.rapm_final), reg.rapm_final)
  for (const x of idx.seasons) assert.equal(typeof x.final, 'boolean', `${x.season} final`)
  assert.ok(idx.seasons.filter((x) => !x.final).length <= 1, 'at most one season in progress')
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.match(html, /REG\.rapm_final/)
  assert.ok(!/esc\(REG\.rapm_early\)/.test(html), 'the page prints the note for the season shown, not the early one always')
  const s = idx.seasons.filter((x) => x.final && x.court).at(-1).season
  const d = read(`s/${s}.json`)
  const p = d.players.find((x) => x[M.COL.qual])
  const a = await full('cbb_get_player_profile', { player: p[0], season: s })
  const rs = a.stats.filter((x) => x.key.startsWith('rapm'))
  assert.equal(rs.length, 3)
  for (const st of rs) assert.equal(st.early, reg.rapm_final)
  assert.ok(a.text.includes(`RAPM: ${reg.rapm_final}`) && !/firms up/.test(a.text), a.text.split('\n').find((l) => l.startsWith('RAPM')))
  assert.equal((await call('cbb_leaderboard', { stat: 'rapm', season: s })).early, reg.rapm_final)
  const team = a.player.team_id, man = a.player.name
  const w = await full('cbb_lineups', { team, season: s, size: 5, with: [man] })
  assert.ok(w.with_without.possessions > 0)
  const line = (x) => x.text.split('\n').find((l) => /^With|^Without/.test(l))
  assert.ok(line(w).startsWith(`With ${man} on the floor:`) && !/nobody|anyone/.test(line(w)), line(w))
  const wo = await full('cbb_lineups', { team, season: s, size: 5, without: [man] })
  assert.ok(line(wo).startsWith(`Without ${man} on the floor:`) && !/anyone/.test(line(wo)), line(wo))
  const both = await full('cbb_lineups', { team, season: s, size: 5, with: [man], without: [d.players.find((x) => x[M.COL.team] === p[M.COL.team] && x[0] !== p[0])[M.COL.name]] })
  assert.match(line(both), new RegExp(`^With ${man}, without `))
})

test('the raw archive stays off GitHub, and rung 2 travels encrypted', () => {
  const yml = readFileSync(path.join(ROOT, '.github/workflows/college-basketball-savant-cloud.yml'), 'utf8')
  assert.ok(!/archive\.py|gh release/.test(yml), 'the workflow must not upload the archive')
  assert.ok(!/gh", "release/.test(readFileSync(path.join(ROOT, 'pipeline/college/archive.py'), 'utf8')), 'archive.py must not upload')
  assert.match(readFileSync(path.join(ROOT, 'pipeline/college/mac_pull.sh'), 'utf8'), /openssl enc -aes-256-cbc/)
})

test('names work wherever a tool takes one, the way a person asks', async () => {
  const s = idx.default_season
  const d = read(`s/${s}.json`)
  const t = read(`teams/${s}.json`).teams[0]
  const p = d.players.find((x) => x[M.COL.qual])
  const name = p[M.COL.name]
  assert.equal((await call('cbb_get_player_profile', { player: name, season: s })).player.name, name)
  assert.ok((await call('cbb_get_player_profile', { player: name.toLowerCase() })).player.id)
  assert.equal((await call('cbb_player_career', { player: name })).player.name, name)
  assert.equal((await call('cbb_player_splits', { player: name, season: s })).player.name, name)
  assert.equal((await call('cbb_team_profile', { team: t.name, season: s })).team.id, t.id)
  const lu = await call('cbb_lineups', { team: t.name, season: s, size: 5 })
  assert.equal(lu.team, t.name)
  assert.ok(lu.units.length >= 1)
  const man = lu.units[0].players[0]
  assert.ok((await call('cbb_lineups', { team: t.name, season: s, size: 5, with: [man] })).with_without.possessions > 0)
  assert.equal((await call('savant_data', { sport: 'cbb', table: 'units', season: s, team: t.name, limit: 2 })).rows.length, 2)
  const miss = await client.callTool({ name: 'cbb_get_player_profile', arguments: { player: 'Zzzz Qqqq' } })
  assert.ok(miss.isError || /No men/.test(miss.content[0].text), 'an unknown name says so')
})

test('every tool answers', async () => {
  const s = idx.default_season
  const d = read(`s/${s}.json`)
  const t = read(`teams/${s}.json`).teams[0]
  const p = d.players[0]
  const f = await call('cbb_search_players', { query: p[1] })
  assert.ok(f.players.some((x) => x.id === p[0]))
  const c = await call('cbb_player_career', { player: p[0] })
  assert.ok(c.seasons.length >= 1)
  const sp = await call('cbb_player_splits', { player: p[0], season: s })
  assert.ok(sp.games.length >= 1)
  const lb = await call('cbb_leaderboard', { stat: 'ts', season: s })
  const col = M.column(d, 'ts', { adj: true, gt: false })
  assert.ok(Math.abs(lb.rows[0].value - col[d.players.findIndex((x) => x[0] === lb.rows[0].id)]) < 1e-9)
  for (let i = 1; i < lb.rows.length; i++) assert.ok(lb.rows[i].value <= lb.rows[i - 1].value)
  const tp = await call('cbb_team_profile', { team: t.id, season: s })
  assert.equal(tp.team.net, t.net)
  const tr = await call('cbb_team_rankings', { season: s, limit: 5 })
  assert.equal(tr.teams[0].id, t.id)
  const lu = await call('cbb_lineups', { team: t.id, season: s, size: 5 })
  assert.equal(lu.tracked, !!idx.seasons.find((x) => x.season === s).court)
  const g = read(`games/${s}.json`).rows[0]
  const gg = await call('cbb_game', { game_id: g[0], season: s })
  assert.equal(gg.game.home_pts, g[4])
  // Nov 2026: the Data Room is the connector's shared savant_data / savant_dictionary (sport cbb)
  const dr = await call('savant_data', { sport: 'cbb', table: 'games', season: s, limit: 5 })
  assert.equal(dr.rows.length, 5)
  const dp = await call('savant_data', { sport: 'cbb', table: 'player_games', season: s, team: t.id, limit: 3 })
  assert.equal(dp.rows.length, 3)
  const dd = await call('savant_dictionary', { sport: 'cbb', table: 'stats' })
  assert.equal(dd.stats.length, reg.stats.length)
})

// College Savant 1.4.0 shows the head coach on a team page and "coaches who used players like him" on a player
// card, both from CBB Coaching Savant's files; the connector gives the same (Nov 6 2026).
test('the connector gives the page\'s head coach and the coaches who used players like him', async () => {
  const cb = (p) => JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public', 'cbcs', p + '.gz'))).toString('utf8'))
  const links = cb('links.json'), fits = cb('player-fits.json')
  for (const s of idx.seasons.map((x) => x.season).slice(-2)) {
    const teams = read(`teams/${s}.json`).teams.filter((t) => links.ts[`${t.id}|${s}`]).slice(0, 3)
    assert.ok(teams.length, `${s}: no team with a head coach of record`)
    for (const t of teams) {
      const tp = await call('cbb_team_profile', { team: t.id, season: s })
      assert.deepEqual(tp.head_coach.map((c) => [c.id, c.name, c.interim]), links.ts[`${t.id}|${s}`].map(([id, name, i]) => [id, name, !!i]), `${s} ${t.name}`)
      assert.ok(tp.head_coach.every((c) => c.url.includes(`#c=${encodeURIComponent(c.id)}&season=${s}`)))
    }
  }
  const s = idx.default_season, d = read(`s/${s}.json`)
  const withFits = d.players.filter((p) => fits.rows[p[0]]?.length).slice(0, 3)
  assert.ok(withFits.length, `${s}: no player with coach fits`)
  for (const p of withFits) {
    const pr = await call('cbb_get_player_profile', { player: p[0], season: s })
    assert.deepEqual(pr.coaches_like_him.coaches.map((c) => [c.id, c.name, c.match]), fits.rows[p[0]].map(([c, m]) => [c, fits.names[c] || c, m]), p[1])
    assert.equal(pr.coaches_like_him.label, fits.label)
  }
  const none = d.players.find((p) => !fits.rows[p[0]])
  if (none) assert.deepEqual((await call('cbb_get_player_profile', { player: none[0], season: s })).coaches_like_him.coaches, [])
})

// ---- 1.4.1: four bugs that must not come back -------------------------------------------
test('1.4.1: every team is ranked by its net rating, and a net of exactly 0 is not sent to last', () => {
  for (const s of idx.seasons.map((x) => x.season)) {
    const T = read(`teams/${s}.json`).teams.slice().sort((a, b) => a.rank - b.rank)
    T.forEach((t, i) => assert.equal(t.rank, i + 1, `${s}: ranks run 1..${T.length}`))
    for (let i = 1; i < T.length; i++) assert.ok(T[i - 1].net >= T[i].net, `${s}: ${T[i - 1].name} (${T[i - 1].net}) is ranked above ${T[i].name} (${T[i].net})`)
  }
  const wku = read('teams/2025-26.json').teams.find((t) => t.name === 'Western Kentucky')
  assert.equal(wku.net, 0)
  assert.ok(wku.rank > 100 && wku.rank < 200, `Western Kentucky 2025-26 is ${wku.rank}th`)
  const src = readFileSync(path.join(ROOT, 'pipeline', 'college', 'build.py'), 'utf8')
  assert.ok(!/r\["net"\] or -99/.test(src), 'build.py ranks a net of 0.0 as missing again')
})

test('1.4.1: a lineup names the surname, never Jr. or II', () => {
  assert.equal(M.surname('Patrick Ngongba II'), 'Ngongba')
  assert.equal(M.surname('Deron Rippey Jr.'), 'Rippey')
  assert.equal(M.surname('Ellis Robinson IV'), 'Robinson')
  assert.equal(M.surname('John Blackwell'), 'Blackwell')
  assert.equal(M.surname('Jr.'), 'Jr.')
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.ok(!/\.split\(' '\);return (esc\()?w\[w\.length-1\]/.test(html))
  assert.ok(!/String\(name\|\|''\)\.split\(' '\)\.slice\(-1\)\[0\]/.test(html))
})

test('1.4.1: the Defense column is all opponents, and Paint and mid-range says what it counts', async () => {
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  // Dec 28, 2026: a row a stat, Offense and Defense side by side, so it fits a phone
  assert.ok(html.includes("['Offensive rebound %',num(r.orb)+ff('orb'),num(r.drb==null?null:100-r.drb)+ff('oorb')]"))
  assert.ok(html.includes("['Paint and mid-range, %',num(r.mid)+ff('mid'),num(r.omid)+ff('omid')]"))
  assert.ok(!/<th class="r">(Reb%|Mid)<\/th>|\['(Reb%|Rebound %|Mid|Mid-range)',num\(r\./.test(html))
  assert.match(html, /num\(r\.drb==null\?null:100-r\.drb\)/, 'the Defense column shows opponents\' offensive rebound rate')
  const r = await client.callTool({ name: 'cbb_team_profile', arguments: { team: 'Duke', season: '2025-26' } })
  assert.ok(!r.isError, r.content?.[0]?.text)
  const text = r.content[0].text
  assert.match(text, /paint and mid-range/)
  assert.ok(!/\bmidrange\b/.test(text))
})

// ---- 1.5.0: team ranks, roster value, lineup names --------------------------------------------
test('1.5.0: every team stat has a D1 rank from one rule, and the page and the connector both use it', async () => {
  for (const s of idx.seasons.map((x) => x.season)) {
    const tb = read(`teams/${s}.json`)
    for (const r of tb.teams) {
      const R = M.teamRanks(tb, r)
      // the net rank agrees with the published order wherever no two teams share a net
      if (tb.teams.filter((x) => x.net === r.net).length === 1) assert.equal(R.net.rank, r.rank, `${s} ${r.name}: net rank`)
      for (const x of Object.values(R)) if (x.rank != null) assert.ok(x.rank >= 1 && x.rank <= x.of && x.of <= tb.teams.length, `${s} ${r.name} ${x.key}`)
    }
  }
  const tb = read('teams/2025-26.json'), duke = tb.teams.find((t) => t.name === 'Duke')
  const R = M.teamRanks(tb, duke)
  assert.equal(R.oorb.value, 22.6, "the Defense row's opponents' OReb% is ranked as shown")
  assert.equal(R.oorb.rank, 1 + tb.teams.filter((t) => t.drb > duke.drb).length, 'opponents\' OReb% ranks as defensive rebounding does')
  assert.equal(R.sos.word, 'hardest')
  const res = await client.callTool({ name: 'cbb_team_profile', arguments: { team: 'Duke', season: '2025-26' } })
  assert.ok(!res.isError, res.content?.[0]?.text)
  const st = res.structuredContent, text = res.content[0].text
  for (const [k, x] of Object.entries(R)) assert.deepEqual([st.team.ranks[k].rank, st.team.ranks[k].of], [x.rank, x.of], `connector ${k}`)
  assert.equal(st.team.sos_rank, R.sos.rank)
  assert.equal(st.team.ranks_pool, `the ${tb.teams.length} D1 teams, 2025-26`)
  assert.match(text, new RegExp(`Schedule: opponents' average net ${duke.sos} \\(${R.sos.rank}\\w\\w hardest of ${R.sos.of}\\)`))
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.match(html, /var RK=M\.teamRanks\(tb,r\)/, 'the page ranks with the shared rule')
  assert.ok(html.includes("</b> of '+x.of+' D1':'Not ranked'"), 'every rank in the tiles names its pool')
  assert.ok(html.includes("'Where the team stands on each number among the '+nD+' D1 teams in '+sn+'. 1st is best, except where"), 'and the explainer says which way each rank runs')
  for (const k of ['efg', 'tov', 'orb', 'ftr', 'rim', 'mid', 'three', 'oefg', 'otov', 'oorb', 'oftr', 'orim', 'omid', 'othree']) assert.ok(html.includes(`ff('${k}')`), `four factors: ${k} has its rank`)
})

test('1.5.0: the roster shows Savant value; the connector ranks it in the country and at his position', async () => {
  const d = M.withSeasonValue(read('s/2025-26.json')), P = d.players, c = d.values.value.r
  const i = P.findIndex((p) => p[M.COL.name] === 'Cameron Boozer')
  const V = M.valueRank(d, i), pos = P[i][M.COL.pos]
  const pool = P.map((p, j) => j).filter((j) => P[j][M.COL.qual] && P[j][M.COL.pos] === pos && c[j] != null)
  assert.equal(V.of, pool.length)
  assert.equal(V.rank, 1 + pool.filter((j) => c[j] > c[i]).length)
  const u = P.findIndex((p) => !p[M.COL.qual] && c[P.indexOf(p)] != null)
  assert.equal(M.valueRank(d, u).rank, null, 'under the qualifier: a value but no rank')
  const res = await client.callTool({ name: 'cbb_team_profile', arguments: { team: 'Duke', season: '2025-26' } })
  const boozer = res.structuredContent.roster.find((x) => x.name === 'Cameron Boozer')
  const all = P.map((p, j) => j).filter((j) => P[j][M.COL.qual] && c[j] != null), nat = 1 + all.filter((j) => c[j] > c[i]).length
  assert.deepEqual([boozer.savant_value, boozer.national_rank.rank, boozer.national_rank.of, boozer.position_rank.rank, boozer.position_rank.of], [V.value, nat, all.length, V.rank, V.of])
  assert.equal(boozer.position_rank.pool, `qualified D1 ${V.pool}, 2025-26`)
  assert.match(res.content[0].text, new RegExp(`Cameron Boozer \\(${V.value}, ${nat}\\w\\w of ${all.length}\\)`))
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  // Dec 28, 2026: the page's roster shows the two numbers the Leaders tab ranks by, each with his place on that list
  assert.ok(html.includes('<th class="r">Player rating</th><th class="r">Savant value</th></tr></thead><tbody>\'+names.filter(function(n,k){'))
  assert.match(html, /M\.valueRank\(d,i\)/)
  assert.match(html, /<summary>The two numbers on the roster<\/summary>/, 'the columns have an explainer')
  assert.match(html, /tex\('Savant value','Points: how many points he added to his team this season over an average D1 player/, 'the explainer says what the number is')
  assert.match(html, /Savant value: the points he added over an average D1 player, '\+esc\(sn\)\+'\. No\. is his place in the country\./, 'so does the roster header')
})

test('1.5.0: a lineup names two players of one surname apart', () => {
  assert.deepEqual(M.unitNames(['Al Boozer', 'Cayden Boozer', 'Isaiah Evans']), ['A. Boozer', 'C. Boozer', 'Evans'])
  assert.deepEqual(M.unitNames(['Cameron Boozer', 'Cayden Boozer', 'Patrick Ngongba II']), ['Cameron Boozer', 'Cayden Boozer', 'Ngongba'])
  assert.deepEqual(M.unitNames(['Isaiah Evans', 'Deron Rippey Jr.']), ['Evans', 'Rippey'])
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.match(html, /var u=M\.unitNames\(/, 'lineups use unitNames')
  assert.match(html, /var top8n=M\.unitNames\(/, 'the pair matrix uses unitNames')
  assert.ok(!/return M\.surname\(y\[1\]\);/.test(html), 'a lineup goes back to bare surnames')
})

test('1.5.0: CBB Coaching Savant shows the surname, never Jr. or II', () => {
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-coaching-savant.html'), 'utf8')
  const src = html.slice(html.indexOf('const LAST_SUFFIX'), html.indexOf('\n', html.indexOf('const last =')))
  const last = new Function(`${src}; return last`)()
  assert.equal(last('Patrick Ngongba II'), 'Ngongba')
  assert.equal(last('Deron Rippey Jr.'), 'Rippey')
  assert.equal(last('Ellis Robinson IV'), 'Robinson')
  assert.equal(last('John Blackwell'), 'Blackwell')
})

// ---- bug squash wave 1 (Dec 8 2026) ----
test('B51: the page names no market rating where there is no line', () => {
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  assert.ok(html.includes("(r.market!=null?tl('market','Market',") && html.includes('<div class="v">No line</div><div class="s">no closing lines on file</div>'), 'the tile gives the market only where there is one, and says so where there is not')
  assert.ok(!html.includes('The market has them at'), 'the bare sentence printed "The market has them at — points"')
  assert.ok(html.includes("c[0]==='market'?'no line'"), 'the teams table says "no line"')
})

test('B53: no qualified player lacks an age an earlier season gives him', () => {
  const last = new Map(), miss = []
  for (const s of idx.seasons.map((x) => x.season).sort()) {
    const d = read(`s/${s}.json`), C = Object.fromEntries(d.cols.map((c, i) => [c, i])), y = +s.slice(0, 4)
    for (const p of d.players) { const l = last.get(p[C.id]); if (p[C.qual] && p[C.age] == null && l && l[1] + y - l[0] <= 27) miss.push(`${s} ${p[C.name]}`) }
    for (const p of d.players) if (p[C.age] != null) last.set(p[C.id], [y, p[C.age]])
  }
  assert.equal(miss.length, 0, `${miss.length}: ${miss.slice(0, 4).join('; ')}`)
})

test('B112: a name a player goes by finds him, on the page and in the connector, with its source', async () => {
  const { ALIASES } = await import('../../api/_core.js')
  const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
  const page = JSON.parse(html.match(/var ALIASES=(\[\[.*?\]\]);/)[1].replace(/'/g, '"'))
  const fold = (x) => String(x).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  assert.deepEqual(page, ALIASES.filter((a) => a.where === 'cbb').map((a) => [fold(a.name), fold(a.is)]), 'the page and the connector list the same names')
  for (const a of ALIASES) assert.match(a.source, /^https:\/\//, `${a.name}: every alias names where it comes from`)
  const f = await call('cbb_search_players', { query: 'Budd Clark' })
  assert.ok(f.players.some((x) => x.id === '5177275'), 'Budd Clark finds Adam Clark (Ole Miss)')
})

// ---- overnight squash, Dec 18 2026: on/off's samples and the toggles (B102, B107, B113, B114) ----------
const COURT_FINISHED = ['2024-25', '2025-26']
test('B114: on/off, luck-adjusted on/off and shot-making have a garbage-time-in side that differs', () => {
  for (const s of COURT_FINISHED) {
    const d = read(`s/${s}.json`)
    for (const k of ['onoff', 'onoff_luck', 'shotmk']) {
      const c = d.values[k]
      assert.ok(c.rg, `${s} ${k}: no garbage-time-in column, so the toggle falls back to the same numbers`)
      const filled = c.r.filter((v) => v !== null).length, moved = c.r.filter((v, i) => v !== null && c.rg[i] !== null && v !== c.rg[i]).length
      assert.ok(moved > filled * 0.3, `${s} ${k}: only ${moved} of ${filled} differ with garbage time in`)
    }
  }
})
test('B114: a stat the toggles cannot move says so, and says which side it uses', () => {
  const d = read('s/2025-26.json'), i = d.players.findIndex((p) => p[M.COL.qual])
  for (const [k, side] of [['rapm', 'out'], ['bi', 'in'], ['value', 'in'], ['pace', 'in']]) {
    assert.equal(byKey[k].gt_side, side, `${k}: registry side`)
    assert.equal(M.row(d, reg, byKey[k], i, { gt: true }).fixed.gt, side, `${k}: row`)
  }
  assert.equal(M.row(d, reg, byKey.onoff, i, { gt: true }).fixed.gt, null)
  assert.equal(M.row(d, reg, byKey.onoff, i, { adj: true }).fixed.adj, 'raw')
})
test('B113: on/off is judged by its thinner side against a measured settle point, and shows both sides', () => {
  for (const k of ['onoff', 'onoff_luck']) { assert.equal(byKey[k].sample, 'oo_n'); assert.ok(byKey[k].k > 1000, `${k}: settle point ${byKey[k].k}`) }
  for (const s of COURT_FINISHED) {
    const d = read(`s/${s}.json`)
    let n = 0
    for (let i = 0; i < d.players.length; i++) {
      if (!d.players[i][M.COL.qual] || d.values.onoff.r[i] === null) continue
      const on = d.samples.on_poss[i], off = d.samples.off_poss[i], thin = d.samples.oo_n[i]
      assert.equal(thin, Math.min(on, off), `${s} ${d.players[i][1]}: thinner side`)
      const r = M.row(d, reg, byKey.onoff, i, {})
      assert.deepEqual(r.sides, { on, off })
      if (thin < byKey.onoff.k) { assert.ok(r.settling, `${s} ${d.players[i][1]}: ${thin} possessions on the thinner side and not marked settling`); n++ }
    }
    assert.ok(n > 1000, `${s}: ${n} settling`)
  }
})
test('1.7.0: the on/off four factors and rim protection settle by the thinner side, and a missing side is named', () => {
  const keys = ['oc_efg', 'oc_tov', 'oc_orb', 'oc_ftr', 'oc_oefg', 'oc_otov', 'oc_drb', 'oc_oftr', 'rimp_fg', 'rimp_rate']
  const measured = JSON.parse(readFileSync(path.join(ROOT, 'pipeline/college/audit/court-settle.json'), 'utf8'))
  for (const k of keys) {
    assert.equal(byKey[k].settle_sample, 'oo_n', k)
    assert.equal(byKey[k].k, measured[k.replace('rimp_fg', 'rim_fg').replace('rimp_rate', 'rim_rate')].k, `${k}: the settle point is the measured one`)
    for (const s of COURT_FINISHED.filter((x) => x >= byKey[k].start)) {
      const d = read(`s/${s}.json`)
      let shown = 0, thin = 0, settling = 0
      for (let i = 0; i < d.players.length; i++) {
        for (const gt of [false, true]) {
          const r = M.row(d, reg, byKey[k], i, { gt })
          if (!r.tracked) { if (d.samples.off_poss[i] !== null && d.samples.off_poss[i] !== undefined) {
            const on = d.samples.on_poss[i], off = d.samples.off_poss[i]
            assert.equal(r.reason, on < 150 && on <= off ? `too little play with him on the floor (${on} possessions)` : off < 150 ? `too little play without him (${off} possessions)` : 'too few opponent rim tries without him to compare', `${s} ${k} ${d.players[i][1]}: on ${on}, off ${off}`)
            assert.ok(on < 150 || off < 150 || k.startsWith('rimp'), `${s} ${k} ${d.players[i][1]}: blank with ${on} on and ${off} off`)
            thin++
          } continue }
          assert.equal(r.value, d.values[k].r[i])
          if (r.low) { assert.ok(r.n < byKey[k].floor); continue }
          assert.equal(r.n, d.samples[byKey[k].sample][i], `${s} ${k}: the sample stays with a value the toggle cannot move`)
          const side = d.samples.oo_n[i]
          assert.equal(r.settling, side < byKey[k].k, `${s} ${d.players[i][1]} ${k}: ${side} possessions on the thinner side`)
          if (r.settling) { assert.ok(r.likelyShown); settling++ }
          shown++
        }
      }
      assert.ok(shown > 2000 && thin > 100 && settling > 0.85 * shown, `${s} ${k}: ${shown} shown, ${settling} settling, ${thin} too thin`)
    }
  }
})
test('1.7.0: a season file written before a stat existed says so, and a height has no garbage time', () => {
  const d = read('s/2025-26.json'), old = { ...d, values: { ...d.values } }
  for (const k of ['oc_efg', 'dunk70', 'rimp_fg']) {
    delete old.values[k]
    const r = M.row(old, reg, byKey[k], 0, {})
    assert.equal(r.tracked, false); assert.equal(r.reason, "comes with this season's next update")
  }
  assert.equal(M.row({ ...old, season: '2015-16' }, reg, byKey.dunk70, 0, {}).reason, 'not tracked before 2022-23')
  for (const k of ['height', 'weight']) assert.equal(M.row(d, reg, byKey[k], 0, {}).fixed.gt, null)
})
test('1.7.0: the headline names the pool its number came from', () => {
  const src = readFileSync(path.join(ROOT, 'tools/savant-cbb/page-src/05a-page.js'), 'utf8')
  assert.match(src, /endOf=function\(s\)\{[^}]*M\.poolLabel\(pl,p,\{adj:S\.adj&&M\.hasAdj\(d,s\.key\)/, 'Best at and Worst at each name theirs')
})
test('B102: the attempts under a rate move with the garbage-time toggle', () => {
  const d = read('s/2025-26.json')
  let moved = 0
  for (let i = 0; i < d.players.length; i++) {
    const a = M.row(d, reg, byKey.fg3, i, {}), b = M.row(d, reg, byKey.fg3, i, { gt: true })
    if (!a.tracked || !b.tracked) continue
    assert.equal(b.n, d.samples.n_fg3a_g[i]); assert.ok(b.n >= a.n, d.players[i][1])
    if (b.n > a.n) moved++
  }
  assert.ok(moved > 500, `only ${moved} players' 3PA move with garbage time`)
})
test('B107: no leader is ranked on a rate with no attempts behind it', async () => {
  for (const [stat, gt] of [['fg2', false], ['fg2', true], ['fg3', false], ['ft', true]]) {
    const r = await call('cbb_leaderboard', { stat, season: '2025-26', min_possessions: 0, garbage_time: gt, limit: 100 })
    for (const x of r.rows) assert.ok(x.sample > 0, `${stat} gt=${gt}: ${x.name} ranked on ${x.sample} attempts`)
  }
})
