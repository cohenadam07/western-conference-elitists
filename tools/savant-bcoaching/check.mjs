// Check for NBA Coaching Savant: the files pipeline/basketball/coaching/build.py writes
// under public/bcs/, the page that draws them, and the connector section (api/_bcoaching.js)
// that quotes them.
//
//   node --test tools/savant-bcoaching/check.mjs        (npm run check:savant-bcoaching)
//   BCS_CHECK_PUBLIC=<dir> node --test tools/savant-bcoaching/check.mjs   (a scratch build's public/)
//
// What it holds:
//   1. the files are whole: the index, a page for every coach it lists, a team-season file for
//      every season row that has a Rotation Map, the Data Room tables and the dictionary, and
//      every stat key on a page is in the registry
//   2. the numbers are the page's: percentiles are 1..99 and name a pool; a career stat below
//      its settle point is flagged; a Leaders row points at a coach with a page; the tree's
//      mentors are coaches; each Rotation Map row's shares are 0..100 and its windows sit at
//      60%+; a unit's minutes add up with the stints behind it
//   3. the connector answers every tool through a real MCP client, against these very files
//      (served from a local HTTP server), and every number it quotes is read back from the file
//   4. the page's script still parses and still ends by starting itself
//
// No network, no keys. Takes a few seconds.

import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, readFileSync, readdirSync, statSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
// BCS_CHECK_PUBLIC: run the same checks on a scratch build's public/ (the bcs/ files and the assembled page)
const PUB = process.env.BCS_CHECK_PUBLIC || path.join(ROOT, 'public')
const BCS = path.join(PUB, 'bcs')
const readJson = (p) => JSON.parse(p.endsWith('.gz') ? gunzipSync(readFileSync(p)).toString('utf8') : readFileSync(p, 'utf8'))
const gz = (p) => (existsSync(p) ? p : existsSync(p + '.gz') ? p + '.gz' : null)

const index = readJson(path.join(BCS, 'index.json'))
const stats = new Map(index.stats.map((s) => [s.key, s]))
const pages = Object.fromEntries(index.coaches.map((c) => [c.id, readJson(path.join(BCS, 'c', `${c.id}.json`))]))
const nodes = index.tree.nodes

// ---- 1 + 2. the files and the numbers ------------------------------------------------------
test('the index lists every coach once and every coach has a page', () => {
  const ids = index.coaches.map((c) => c.id)
  assert.equal(new Set(ids).size, ids.length, 'a coach is listed twice')
  for (const id of ids) assert.ok(pages[id], `no page for ${id}`)
  assert.ok(index.coaches.filter((c) => c.hc).length > 300, 'the index should hold every head coach since 1946-47')
  assert.ok(index.meta.rules.career_pool >= 60, 'the career pool is suspiciously small')
  for (const k of ['talent', 'parts']) assert.ok(index.meta.fits[k], `the ${k} fit is missing from meta`)
})

test('every stat on a page is in the registry, every percentile names a pool and sits in 1..99', () => {
  let n = 0
  for (const [id, p] of Object.entries(pages)) {
    for (const [key, v] of Object.entries(p.career.stats)) {
      const s = stats.get(key)
      assert.ok(s, `${id}: career stat ${key} is not in the registry`)
      if (v.pct != null) { assert.ok(v.pct >= 1 && v.pct <= 99, `${id} ${key}: percentile ${v.pct}`); assert.ok(v.pool >= 2, `${id} ${key}: a percentile without a pool`) }
      assert.equal(typeof v.v, 'number', `${id} ${key}: value`)
      n++
    }
    for (const srow of p.seasons) {
      for (const key of Object.keys(srow.values)) assert.ok(stats.get(key), `${id} ${srow.season}: season stat ${key} is not in the registry`)
      for (const [key, pct] of Object.entries(srow.pct)) assert.ok(pct >= 1 && pct <= 99 && stats.get(key), `${id} ${srow.season}: ${key} ${pct}`)
      if (!srow.ranked) assert.equal(Object.keys(srow.pct).length, 0, `${id} ${srow.season}: ranked below ${index.meta.rules.min_season_games} games`)
    }
    if (!p.career.eligible) assert.ok(Object.values(p.career.stats).every((v) => v.pct == null), `${id}: ranked without being eligible`)
  }
  assert.ok(n > 5000, `only ${n} career stats`)
})

// the front page's file, recounted from the pages alone (pipeline/basketball/coaching/board.py)
test('the front page board says what the coach pages say, and its follows-the-coach dots recount', () => {
  const board = readJson(gz(path.join(BCS, 'board.json')))
  assert.equal(board.season, index.meta.current)
  assert.equal(board.through, index.meta.through, 'the board is older than the pages: run coaching/board.py')
  const now = Object.values(pages).filter((p) => p.seasons.some((s) => s.season === board.season))
  assert.deepEqual(Object.keys(board.coaches).sort(), now.map((p) => p.id).sort())
  for (const [id, c] of Object.entries(board.coaches)) {
    const p = pages[id], s = p.seasons.filter((x) => x.season === board.season).at(-1)
    assert.deepEqual([c.name, c.team, c.w, c.l], [p.name, s.team, s.w, s.l], id)
    for (const [k, [v, pct, early]] of Object.entries(c.career)) {
      const mine = p.career.stats[k]
      assert.deepEqual([v, pct], [mine.v, early ? mine.early : mine.pct ?? null], `${id} career ${k}`)
    }
    for (const [k, [v, pct, early]] of Object.entries(c.now)) {
      assert.deepEqual([v, pct], [s.values[k][0], early ? s.early[k] : (s.ranked ? s.pct : s.live_pct ?? {})[k] ?? null], `${id} now ${k}`)
    }
  }
  const rows = Object.values(pages).flatMap((p) => p.seasons.filter((s) => s.ranked && s.season !== board.season).map((s) => ({ y: +s.season.slice(0, 4), team: s.team, id: p.id, pct: s.pct })))
  const seat = new Map()
  for (const r of rows) seat.set(`${r.y} ${r.team}`, [...(seat.get(`${r.y} ${r.team}`) || []), r])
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
    for (const p of Object.values(pages)) {
      const mine = rows.filter((r) => r.id === p.id).sort((a, b) => a.y - b.y)
      for (let i = 1; i < mine.length; i++) if (mine[i].team !== mine[i - 1].team && mine[i].pct[key] != null && mine[i - 1].pct[key] != null) move.push([mine[i - 1].pct[key], mine[i].pct[key]])
    }
    assert.deepEqual([t.stay_n, t.move_n], [stay.length, move.length], `${key}: pairs`)
    if (stay.length < board.min_pairs || move.length < board.min_pairs) { assert.equal(t.level, null, `${key}: a level on too few pairs`); continue }
    assert.ok(Math.abs(t.stay - corr(stay)) < 0.0051 && Math.abs(t.move - corr(move)) < 0.0051, `${key}: ${t.stay} ${t.move} against ${corr(stay)} ${corr(move)}`)
    const low = Math.min(t.stay, t.move)
    assert.equal(t.level, low >= 0.3 ? 3 : low >= 0.15 ? 2 : 1, `${key}: level`)
    dotted++
  }
  assert.ok(dotted > 60, `only ${dotted} stats with a level`)
})

// 1.2.0's rotation and timeout habits, counted again from the published tables with none of habits.py's code. Skipped
// while the published data is still from before them.
const HABITS = ['fives_g', 'q2_starters', 'q4_starters', 'late_swaps', 'run_answer']
const since = (v) => index.meta.version.split('.').reduce((s, n) => s * 100 + +n, 0) >= v
test('the rotation and timeout habits recount from the Data Room tables, every coach and season', { skip: !since(10200) && `data is ${index.meta.version}` }, () => {
  const rowsOf = (name, season) => { const d = readJson(gz(path.join(BCS, 'data', name, `${season}.json`))); return d.rows.map((r) => Object.fromEntries(d.columns.map((c, i) => [c, r[i]]))) }
  const group = (a, f) => { const m = new Map(); for (const x of a) { const k = f(x); m.has(k) ? m.get(k).push(x) : m.set(k, [x]) } return m }
  const has = (f, ids) => ids.filter((p) => f.includes(p)).length
  let n = 0
  for (const season of [...new Set(Object.values(pages).flatMap((p) => p.seasons.map((s) => s.season)))].filter((s) => s >= '2002-03').sort()) {
    const stints = group(rowsOf('stints', season), (s) => s.gid)
    const runs = group(rowsOf('decisions', season).filter((d) => d.kind === 'run_against' && +d.b > 7), (d) => `${d.gid} ${d.team}`)
    // On a game night the stints file goes up once the slate is all in (cloud_run.sh), so until then
    // tonight's games are on the page and not in the table. A team with one waits for that file; a
    // game missing from any night the table already covers is still a failure.
    const slate = rowsOf('games', season).filter((g) => g.type === 'RS' && g.stints_ok)
    const newest = slate.filter((g) => stints.has(g.gid)).reduce((d, g) => (g.date > d ? g.date : d), '')
    const waiting = new Set(slate.filter((g) => !stints.has(g.gid) && g.date > newest).map((g) => g.team))
    assert.ok(!waiting.size || season === index.meta.current, `${season}: a finished season is missing stints`)
    const tally = new Map()
    const add = (who, key, v) => { const k = `${who} ${key}`, t = tally.get(k) || [0, 0]; tally.set(k, [t[0] + v, t[1] + 1]) }
    for (const g of rowsOf('games', season)) {
      if (g.type !== 'RS') continue
      const who = `${g.team} ${g.coach}`
      for (const r of runs.get(`${g.gid} ${g.team}`) || []) add(who, 'run_answer', r.c ? 100 : 0)
      const all = (stints.get(g.gid) || []).filter((s) => s.start > s.end && new Set(s.home === g.team ? s.home5 : s.away5).size === 5)   // on the floor for some time, five different men (B146: 32 stints of 2004-05 name one twice)
      if (!g.stints_ok || !all.length) continue
      const fives = all.map((s) => (s.home === g.team ? s.home5 : s.away5))
      const five0 = fives[0]
      add(who, 'fives_g', new Set(fives.map((f) => [...f].sort((a, b) => a - b).join())).size)
      for (const [q, key] of [[2, 'q2_starters'], [4, 'q4_starters']]) { const i = all.findIndex((s) => s.period === q); if (i >= 0) add(who, key, has(fives[i], five0)) }
      let close = false, swaps = 0
      all.forEach((s, i) => {
        if (s.period !== 4 || Math.abs(s.margin_home_start) > 8) return
        if (s.end < 180) close = true
        if (s.start <= 180 && all[i - 1]?.period === 4 && has(fives[i], fives[i - 1]) < 5) swaps++
      })
      if (close) add(who, 'late_swaps', swaps)
    }
    for (const [id, p] of Object.entries(pages)) for (const s of p.seasons) if (s.season === season) for (const key of HABITS) {
      if (waiting.has(s.team) && key !== 'run_answer') continue
      const t = tally.get(`${s.team} ${id} ${key}`), got = s.values[key]
      if (!t) { assert.equal(got, undefined, `${id} ${season} ${key}: a value with no games`); continue }
      assert.ok(got && got[1] === t[1] && Math.abs(got[0] - t[0] / t[1]) < 0.0002, `${id} ${season} ${s.team} ${key}: page ${got}, tables ${t[0] / t[1]} over ${t[1]}`)
      n++
    }
  }
  assert.ok(n > 4000, `only ${n} values recounted`)
})

test('every stat is on a card of its own subject, or on Every number', () => {
  const page = readFileSync(path.join(PUB, 'basketball-coaching-savant.html'), 'utf8')
  const at = page.indexOf('const ROWS = {'), listed = page.slice(at, page.indexOf('};', at)).match(/'[a-z0-9_]+'/g).map((k) => k.slice(1, -1))
  assert.equal(new Set(listed).size, listed.length, 'a stat is on two cards')
  // the page may be a refresh ahead of the data: until 1.2.0's data is published its five habits, and nothing else, may be missing
  for (const k of listed) assert.ok(stats.get(k) || (!since(10200) && HABITS.includes(k)), `${k} is not in the registry`)
  assert.match(page, /all: sr => panels\(\.\.\.IDX\.groups\.map/)
})

test('every Leaders row points at a coach with a page, and every board names its pool', () => {
  for (const b of index.leaders) {
    assert.ok(b.pool && b.pool.length > 10, `${b.id}: pool`)
    for (const r of b.rows) assert.ok(pages[r.id], `${b.id}: ${r.name} has no page`)
    const vals = b.rows.map((r) => r.value)
    const s = stats.get(b.id)
    const lower = s ? s.lower : false
    const byValue = (i) => (lower ? vals[i] >= vals[i - 1] : vals[i] <= vals[i - 1])
    // a career board ranks by the career percentile (season by season, B01/B08), the value breaking a tie
    if (b.rows.every((r) => r.pct != null)) {
      for (let i = 1; i < vals.length; i++) assert.ok(b.rows[i].pct < b.rows[i - 1].pct || (b.rows[i].pct === b.rows[i - 1].pct && byValue(i)), `${b.id}: not in the page's order at row ${i}`)
    } else {
      for (let i = 1; i < vals.length; i++) assert.ok(byValue(i), `${b.id}: not in the page's order at row ${i}`)
    }
  }
})

test('the tree is whole: every mentor is a coach, sizes add up, roots have no mentor', () => {
  for (const [id, n] of Object.entries(nodes)) {
    if (n.mentor) assert.ok(nodes[n.mentor], `${id}: mentor ${n.mentor} is not in the tree`)
    for (const k of n.kids) assert.equal(nodes[k].mentor, id, `${id}: ${k} is a kid but does not name him`)
    assert.equal(n.size, 1 + n.kids.reduce((s, k) => s + nodes[k].size, 0), `${id}: size`)
  }
  for (const r of index.tree.roots) assert.equal(nodes[r].mentor, null, `${r} is a root with a mentor`)
})

test('a team-season file exists for every season row with a Rotation Map, and its map is sound', () => {
  let files = 0, units = 0
  for (const [id, p] of Object.entries(pages)) {
    for (const s of p.seasons) {
      if (!s.rotation) continue
      const f = gz(path.join(BCS, 't', `${s.team}-${s.season}.json`))
      assert.ok(f, `${id} ${s.season}: no team-season file ${s.team}-${s.season}`)
      if (files++ % 40) continue   // a sample is read in full
      const file = readJson(f)
      const t = file.coaches.find((e) => e.coach === id)
      assert.ok(t, `${s.team} ${s.season}: no entry for ${id}`)
      const fileCoaches = file.coaches.map((e) => e.coach)
      assert.equal(new Set(fileCoaches).size, fileCoaches.length, `${s.team} ${s.season}: a coach twice`)
      for (const r of t.rotation.rows) {
        assert.ok(r.played.length === 48 && r.all.length === 48, `${s.team} ${s.season} ${r.name}: 48 minutes`)
        assert.ok(r.played.every((v) => v >= 0 && v <= 100), `${s.team} ${s.season} ${r.name}: shares`)
        for (const [a, b] of r.windows) for (let m = a; m <= b; m++) assert.ok(r.played[m] >= 60, `${s.team} ${s.season} ${r.name}: a window minute under 60%`)
        assert.ok(r.min >= 100, `${s.team} ${s.season} ${r.name}: under 100 minutes on the map`)
      }
      for (const g of t.rotation.game_rows) assert.ok(g.share >= 0 && g.share <= 1 && g.causes.length === 4, `${s.team} ${s.season} ${g.date}: off-script share`)
      for (const u of t.units5) { assert.equal(u.ids.length, 5); assert.ok(u.min >= 25); units++ }
      assert.equal(t.rotation.off_script, s.rotation.off_script, `${s.team} ${s.season}: the page row and the file disagree on off-script`)
    }
  }
  assert.ok(files > 700, `only ${files} team-season files`)
  assert.ok(units > 0)
})

test('the Data Room has every table for every season it claims, with its columns, and the dictionary covers them', () => {
  const dict = readJson(path.join(BCS, 'data', 'dictionary.json'))
  for (const t of ['games', 'stints', 'units', 'rotation', 'decisions']) {
    assert.ok(dict.tables[t], `${t} is not defined`)
    const dir = path.join(BCS, 'data', t)
    const seasons = readdirSync(dir).filter((f) => f.endsWith('.json.gz')).map((f) => f.slice(0, 7))
    assert.ok(seasons.length >= (t === 'games' ? 30 : 24), `${t}: ${seasons.length} seasons`)
    const f = readJson(path.join(dir, `${seasons[seasons.length - 2]}.json.gz`))
    assert.equal(f.table, t)
    assert.ok(Array.isArray(f.columns) && f.rows.length > 100, `${t}: rows`)
    for (const r of f.rows.slice(0, 50)) assert.equal(r.length, f.columns.length, `${t}: a row with the wrong number of columns`)
  }
  assert.equal(dict.stats.length, index.stats.length)
  assert.ok(existsSync(path.join(BCS, 'data', 'coaches.json')))
})

test('the page script parses and still ends by starting itself', async () => {
  const html = readFileSync(path.join(PUB, 'basketball-coaching-savant.html'), 'utf8')
  const src = html.slice(html.indexOf('<script>') + 8, html.lastIndexOf('</script>'))
  assert.ok(/\binit\(\);\s*$/.test(src))
  assert.doesNotThrow(() => new Function(src))
  for (const f of ['renderRotation', 'renderPairs', 'renderQuadrant', 'renderMVI', 'renderManagement', 'renderSplits', 'renderDevelopment', 'renderStaff', 'openTree']) assert.ok(src.includes(`function ${f}(`), f)
})

// B287: Bernie Bickerstaff left Denver 13 games into 1996-97 and finished it in Washington. The picker found a season by its
// year alone, so Washington's row opened Denver. Every season row of every coach has to open itself.
test('every season in the picker opens its own row, two teams in one season too', async () => {
  const html = readFileSync(path.join(PUB, 'basketball-coaching-savant.html'), 'utf8')
  const cut = (a, b) => { const i = html.indexOf(a); assert.ok(i >= 0, a); return html.slice(i, html.indexOf(b, i)) }
  const src = cut('async function openCoach', 'const liveMode') + cut('function careerRows', 'function peakOf') + (html.includes('const keyOf') ? cut('const keyOf', 'async function openCoach') : '')
  const run = new Function('page', `const state = {}, TABS = [['overview']], cmp = [], BASE = ''; let COACH = page
    const el = { style: {} }, document = { body: { dataset: {} }, getElementById: () => el }, window = { scrollTo() {}, scrollY: 0 }
    const location = { hash: '' }, history = { replaceState: (a, b, h) => { location.hash = h } }, syncTabs = () => {}, renderCoach = () => {}
    ${src}
    return { open: async (h) => { await openCoach(COACH.id, h); return modeRow() }, pick: (k) => { pickSeason(k); return [location.hash.slice(1), modeRow()] }, rows: careerRows }`)
  let two = 0
  for (const p of Object.values(pages)) {
    const page = run(p), season = (s) => [s.season, s.team, s.w, s.l]
    for (const r of page.rows()) {
      if (!r.has) continue
      const s = p.seasons.find((x) => x.season === r.season && x.team === r.team)
      const [hash, picked] = page.pick(r.key ?? r.season)
      assert.deepEqual(season(picked), season(s), `${p.name} ${r.season} ${r.team}: the chart and the picker`)
      assert.deepEqual(season(await page.open(hash)), season(s), `${p.name} ${r.season} ${r.team}: its link`)
    }
    if (new Set(p.seasons.map((s) => s.season)).size < p.seasons.length) two++
    // a link from before, with the season alone, still opens the season it did
    for (const s of p.seasons) assert.equal((await page.open(`c=${p.id}&season=${s.season}`)).season, s.season)
  }
  assert.ok(two >= 1, 'no coach with two teams in a season to try')
})

// B288 and B330: what a row says when its number is not only his, and when a man's games are short of what he played
test('a shared season and a season with games missing say so', () => {
  const html = readFileSync(path.join(PUB, 'basketball-coaching-savant.html'), 'utf8')
  const cut = (a, b) => { const i = html.indexOf(a); assert.ok(i >= 0, a); return html.slice(i, html.indexOf(b, i)) }
  const s = { key: 'defl', label: 'Deflections', kind: 'much', thr: 41 }, v = { v: 14.14, n: 43, pct: 60 }
  const row = new Function('esc', 'miss', 'gradeColor', 'muchColor', 'tipAttr', 'statTip', 'fmt', 'pnumAt', 'dotsHTML', 'statBtn', 'liveMode', 'COACH',
    cut('const rowTag', '// compare: the way') + 'return rowHTML')((x) => x, ...Array(11).fill(() => ''))
  assert.match(row(s, v, { whole_team: ['defl'] }), /the team's whole season/)
  assert.doesNotMatch(row(s, v, { whole_team: [] }), /whole season/)
  assert.doesNotMatch(row(s, v, null), /whole season/)
  const games = new Function(cut('const gamesRead', 'const clockAt') + 'return gamesRead')()
  assert.equal(games(68, { g: 82, rotation: { games: 69 } }), '68 of the 69 games we can read (82 played)')
  assert.equal(games(68, { g: 82, rotation: { games: 82 } }), '68 games')
})

// Adam, Dec 21 2026: a pop-up opens once the pointer has stayed a little, never on the way past.
// The tooltip code of both coach pages runs here on a stand-in page with a clock turned by hand.
for (const page of ['basketball-coaching-savant.html', 'college-basketball-coaching-savant.html']) {
  test(`pop-ups wait for the pointer to rest: ${page}`, (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] })
    const html = readFileSync(path.join(ROOT, 'public', page), 'utf8')
    const from = html.indexOf('const TIP = document'), end = "if (e.key === 'Escape') hideTip(); });"
    const src = html.slice(from, html.indexOf(end, from) + end.length)
    const on = {}
    const box = { style: { display: 'none' }, contains: (x) => x === box, matches: () => false, addEventListener() {}, getBoundingClientRect: () => ({ width: 100, height: 40 }) }
    const thing = (tip, act) => { const el = { dataset: { tip }, contains: (x) => x === el, dispatchEvent() {}, closest: (s) => (s.startsWith('[data-tip]') || act ? el : null) }; return el }
    const doc = { getElementById: () => box, addEventListener: (k, f) => (on[k] ||= []).push(f) }
    new Function('document', 'window', src)(doc, { innerWidth: 1200, innerHeight: 900 })
    const fire = (k, target, x = 0, y = 0, more = {}) => on[k].forEach((f) => f({ target, clientX: x, clientY: y, buttons: 0, pointerType: 'mouse', relatedTarget: null, ...more }))
    const open = () => box.style.display === 'block'
    const a = thing('first'), b = thing('second'), link = thing('a link', true)

    for (let i = 0; i < 30; i++) { fire('pointermove', i % 2 ? a : b, i * 10); t.mock.timers.tick(100) }
    assert.ok(!open(), 'passing over things opens nothing')
    t.mock.timers.tick(400); assert.ok(!open(), 'half a second is too soon')
    t.mock.timers.tick(200); assert.ok(open() && box.innerHTML === 'first', 'resting opens it')

    fire('pointerout', a, 300, 0, { relatedTarget: b }); fire('pointermove', b, 300)
    t.mock.timers.tick(300); assert.ok(!open(), 'the first closes, the next has to wait its turn')
    t.mock.timers.tick(400); assert.ok(open() && box.innerHTML === 'second', 'then the next opens')

    fire('scroll', doc); assert.ok(!open(), 'a scroll closes it')
    fire('pointermove', a, 301); t.mock.timers.tick(2000); assert.ok(!open(), 'the page moving under a still pointer opens nothing')

    const touch = { pointerType: 'touch' }
    fire('pointerdown', a, 50, 50, touch); fire('pointermove', a, 50, 90, touch); t.mock.timers.tick(2000)
    assert.ok(!open(), 'a finger scrolling opens nothing')
    fire('pointerdown', a, 50, 50, touch); fire('pointerup', a, 50, 50, touch); fire('click', a, 50, 50)
    assert.ok(open(), 'a tap opens it'); t.mock.timers.tick(2000); assert.ok(open(), 'and it stays')
    fire('pointerdown', link, 50, 200, touch); assert.ok(!open(), 'a tap elsewhere closes it')
    fire('pointerup', link, 50, 200, touch); fire('click', link, 50, 200); assert.ok(!open(), 'a tap on a link is the link')
    fire('pointerdown', link, 50, 200, touch); t.mock.timers.tick(700); assert.ok(open(), 'holding it shows its note')
  })
}

// ---- 3. the connector ----------------------------------------------------------------------
let server, client, mod
before(async () => {
  // serve public/ over HTTP the way the live site does, .json.gz answering for .json
  server = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split('?')[0])
    const f = gz(path.join(PUB, url))
    if (!f) { res.statusCode = 404; return res.end('not found') }
    const body = f.endsWith('.gz') ? gunzipSync(readFileSync(f)) : readFileSync(f)
    res.setHeader('content-type', 'application/json'); res.end(body)
  })
  await new Promise((r) => server.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${server.address().port}`
  mod = await import('../../api/_bcoaching.js')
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

// Nov 2026: the Data Room and its dictionary moved to the connector's shared savant_data and
// savant_dictionary (api/_dataroom.js, sport nba, tables coaching_<name>); the calls below use them.
test('the four tools are declared and listed, with the shared Data Room', async () => {
  const names = (await client.listTools()).tools.map((t) => t.name).sort()
  assert.deepEqual(names, ['nba_coaching_leaders', 'nba_coaching_tree', 'nba_get_coach_profile', 'nba_search_coaches', 'savant_data', 'savant_dictionary'])
})

test('search finds a coach by last name and by id, and says what it covers when it finds nobody', async () => {
  let r = await call('nba_search_coaches', { query: 'Popovich' })
  assert.ok(!r.isError && r.structuredContent.coaches[0].id === 'popovgr99c', r.text)
  r = await call('nba_search_coaches', { query: 'zzqx' })
  assert.ok(!r.isError && r.structuredContent.count === 0 && /1946-47/.test(r.text))
})

test('a profile quotes the page: record, every career stat with its pool, the rotation season, the lineage', async () => {
  const id = index.leaders.find((b) => b.id === 'most_wins').rows[0].id
  const p = pages[id]
  const r = await call('nba_get_coach_profile', { coach: id })
  assert.ok(!r.isError, r.text)
  const s = r.structuredContent
  assert.equal(s.coach.id, id)
  assert.equal(s.all_time.w, p.career.all_time.w)
  assert.equal(s.career_stats.length, Object.keys(p.career.stats).length)
  for (const row of s.career_stats) { const v = p.career.stats[row.key]; assert.equal(row.value, v.v); assert.equal(row.percentile, v.pct ?? null); assert.equal(row.pool_size, v.pool ?? null); assert.ok(row.pool.includes('head coaches'), row.key) }
  assert.ok(r.text.includes(`${p.career.all_time.w}–${p.career.all_time.l}`))
  assert.ok(/percentile of \d+/.test(r.text))
  assert.ok(r.text.includes(index.meta.model_note), 'the model caveat reaches the answer')
  assert.ok(r.text.includes(index.tree.note), 'the tree caveat reaches the answer')
  if (s.rotation) { const last = p.seasons.slice().reverse().find((x) => x.rotation); assert.equal(s.rotation.season, last.season); assert.equal(s.rotation.on_script_pct, +(100 * (1 - last.rotation.off_script)).toFixed(1)) }
  for (const g of ['career', 'rotation', 'game_management', 'identity', 'context', 'development', 'staff', 'seasons', 'lineage']) { const x = await call('nba_get_coach_profile', { coach: id, group: g }); assert.ok(!x.isError, `${g}: ${x.text}`) }
  // B287: game management holds every stat the page has in that group (the new "Answers an 8-0 run" was left out)
  const gm = (await call('nba_get_coach_profile', { coach: id, group: 'game_management' })).structuredContent.game_management.stats.map((x) => x.key)
  assert.deepEqual(gm.slice().sort(), index.stats.filter((x) => x.group === 'management' && p.career.stats[x.key]).map((x) => x.key).sort())
})

test('an ambiguous name lists the candidates; an unknown one explains', async () => {
  const r = await call('nba_get_coach_profile', { coach: 'Brown' })
  assert.ok(r.isError && /Call again with one of these ids/.test(r.text))
  const u = await call('nba_get_coach_profile', { coach: 'Nobody Atall Xq' })
  assert.ok(u.isError && /nba_search_coaches/.test(u.text))
})

test('the Leaders tool reads every board from its first row down, as the page orders it', async () => {
  const r = await call('nba_coaching_leaders', { limit: 50 })
  assert.ok(!r.isError, r.text)
  for (const b of r.structuredContent.boards) {
    const mine = index.leaders.find((x) => x.id === b.id)
    assert.deepEqual(b.rows.map((x) => [x.id, x.value]), mine.rows.slice(0, 50).map((x) => [x.id, x.value]), b.id)
  }
})

test('the tree tool gives a coach his line and his branch', async () => {
  const root = index.tree.roots[0]
  const r = await call('nba_coaching_tree', { coach: root, depth: 2 })
  assert.ok(!r.isError, r.text)
  assert.equal(r.structuredContent.coach.branch_size, nodes[root].size - 1)
  const all = await call('nba_coaching_tree', {})
  assert.ok(!all.isError && all.structuredContent.trees.length === index.tree.roots.length)
})

test('the Data Room pulls rows with filters, columns and paging, and the dictionary defines the tables', async () => {
  const season = readdirSync(path.join(BCS, 'data', 'games')).filter((f) => f.endsWith('.json.gz')).map((f) => f.slice(0, 7)).sort().slice(-2)[0]
  const r = await call('savant_data', { sport: 'nba', table: 'coaching_games', season, filters: [{ column: 'type', op: 'eq', value: 'RS' }, { column: 'b2b', op: 'eq', value: true }], columns: ['date', 'team', 'opp', 'w', 'margin', 'rest_days'], limit: 20 })
  assert.ok(!r.isError, r.text)
  const s = r.structuredContent
  assert.deepEqual(s.columns, ['date', 'team', 'opp', 'w', 'margin', 'rest_days'])
  assert.ok(s.total_matching > 100 && s.rows.length === 20 && s.rows.every((row) => row[5] === 0))
  const file = readJson(path.join(BCS, 'data', 'games', `${season}.json.gz`))
  const ci = Object.fromEntries(file.columns.map((c, i) => [c, i]))
  const expect = file.rows.filter((row) => row[ci.type] === 'RS' && row[ci.b2b] === true).length
  assert.equal(s.total_matching, expect)
  const bad = await call('savant_data', { sport: 'nba', table: 'coaching_games', season, filters: [{ column: 'nope', op: 'eq', value: 1 }] })
  assert.ok(bad.isError && /No column "nope"/.test(bad.text))
  const d = await call('savant_dictionary', { sport: 'nba', table: 'coaching_stats' })
  assert.ok(!d.isError && d.structuredContent.stats.length === index.stats.length && d.structuredContent.tables.games)
  for (const t of ['stints', 'units', 'rotation', 'decisions']) { const x = await call('savant_data', { sport: 'nba', table: `coaching_${t}`, season, limit: 3 }); assert.ok(!x.isError && x.structuredContent.rows.length === 3, `${t}: ${x.text}`) }
})

// Nov 2026: date >= "2026-10-30" returned the whole season (the range ops ran +v on a date, NaN),
// and every answer said "Data as of <today>", the read date, while the rows were days old.
test('range filters work on dates and numbers, and data_as_of is the newest game in the rows', async () => {
  const seasons = readdirSync(path.join(BCS, 'data', 'games')).filter((f) => f.endsWith('.json.gz')).map((f) => f.slice(0, 7)).sort()
  for (const season of [seasons.at(-1), seasons.at(-2)]) {
    const file = readJson(path.join(BCS, 'data', 'games', `${season}.json.gz`))
    const ci = Object.fromEntries(file.columns.map((c, i) => [c, i]))
    const dates = [...new Set(file.rows.map((r) => r[ci.date]))].sort()
    const mid = dates[Math.floor(dates.length / 2)]
    const count = (fn) => file.rows.filter(fn).length
    const pull = async (filters) => { const r = await call('savant_data', { sport: 'nba', table: 'coaching_games', season, filters, columns: ['date', 'team', 'margin'], limit: 500 }); assert.ok(!r.isError, r.text); return r.structuredContent }
    for (const [op, fn] of [['gte', (d) => d >= mid], ['gt', (d) => d > mid], ['lte', (d) => d <= mid], ['lt', (d) => d < mid]]) {
      const s = await pull([{ column: 'date', op, value: mid }])
      assert.equal(s.total_matching, count((r) => fn(r[ci.date])), `${season} date ${op} ${mid}`)
      assert.ok(s.total_matching < file.rows.length || op === 'gte' && mid === dates[0], `${season} date ${op}: the filter let everything through`)
      assert.ok(s.rows.every((r) => fn(r[0])), `${season} date ${op}: a row outside the range`)
    }
    const between = await pull([{ column: 'date', op: 'gte', value: dates[1] }, { column: 'date', op: 'lte', value: dates.at(-2) }])
    assert.equal(between.total_matching, count((r) => r[ci.date] >= dates[1] && r[ci.date] <= dates.at(-2)))
    // numbers: numerically, also when the value comes as a string
    for (const v of [10, '10']) {
      const s = await pull([{ column: 'margin', op: 'gte', value: v }])
      assert.equal(s.total_matching, count((r) => r[ci.margin] != null && r[ci.margin] >= 10), `margin gte ${JSON.stringify(v)}`)
    }
    assert.equal((await pull([{ column: 'margin', op: 'lt', value: -20 }])).total_matching, count((r) => r[ci.margin] != null && r[ci.margin] < -20))
    // contains: text in a string column, a name inside a list column
    const city = file.rows.find((r) => r[ci.city])[ci.city]
    assert.equal((await pull([{ column: 'city', op: 'contains', value: city.slice(1, 5).toLowerCase() }])).total_matching, count((r) => String(r[ci.city] ?? '').toLowerCase().includes(city.slice(1, 5).toLowerCase())))
    const ref = file.rows.find((r) => (r[ci.officials] || []).length)
    if (ref) { const name = ref[ci.officials][0]; assert.equal((await pull([{ column: 'officials', op: 'contains', value: name }])).total_matching, count((r) => JSON.stringify(r[ci.officials] ?? '').toLowerCase().includes(name.toLowerCase()))) }
    // the stamp: the table's newest game, not the day it was read
    const r = await call('savant_data', { sport: 'nba', table: 'coaching_games', season, limit: 1 })
    const newest = file.through || dates.at(-1)
    assert.equal(r.structuredContent.data_through, newest)
    assert.ok(r.text.includes(`Data through ${newest} `), r.text.slice(-200))
  }
  // the other tools: the build's newest game when the index carries it
  const d = await call('savant_dictionary', { sport: 'nba', table: 'coaching_stats' })
  if (index.meta.through) assert.equal(d.structuredContent.data_as_of, index.meta.through.slice(0, 10))
})

test('the comparison behind the range ops orders numbers as numbers and ISO dates as text', () => {
  const { compare } = mod
  assert.ok(compare('2026-10-31', '2026-10-30') > 0 && compare('2026-10-20', '2026-10-30') < 0 && compare('2026-10-30', '2026-10-30') === 0)
  assert.ok(compare(9, '10') < 0 && compare('9', 10) < 0 && compare(-3.5, -3) < 0)
  assert.equal(compare(null, 1), null); assert.equal(compare([1], 1), null)
})

test('1.0.1: a chart names the surname, never Jr. or II', () => {
  const html = readFileSync(path.join(PUB, 'basketball-coaching-savant.html'), 'utf8')
  const src = html.slice(html.indexOf('const LAST_SUFFIX'), html.indexOf('\n', html.indexOf('const last =')))
  const last = new Function(`${src}; return last`)()
  assert.equal(last('Jaren Jackson Jr.'), 'Jackson')
  assert.equal(last('Robert Williams III'), 'Williams')
  assert.equal(last('Gary Payton II'), 'Payton')
  assert.equal(last('Michael Porter Jr'), 'Porter')
  assert.equal(last('Nikola Jokić'), 'Jokić')
  assert.equal(last('Jr.'), 'Jr.')
  assert.ok(!/const last = n => String\(n \|\| ''\)\.split\(' '\)\.slice\(-1\)\[0\];/.test(html), 'the old last() is back')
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

test('the key to the dots sits above the first bars, once, on both coach pages, and only where there are dots', () => {
  for (const page of ['basketball-coaching-savant.html', 'college-basketball-coaching-savant.html']) {
    const src = readFileSync(path.join(ROOT, 'public', page), 'utf8');
    const marks = src.match(/const dotMarks = [^\n]+/)?.[0], key = src.match(/const DOT_KEY = [^\n]+/)?.[0], fn = src.match(/function withDotKey\(html\)\{[\s\S]*?\n\}/)?.[0];
    assert.ok(marks && key && fn, `${page}: the key is missing`);
    assert.match(src, /parts\.push\(withDotKey\(TAB_BODY\[state\.tab\]\(sr\)\)\)/, `${page}: the tabs do not get the key`);
    const withDotKey = new Function(`${marks}\n${key}\n${fn}\nreturn withDotKey;`)();
    const panel = '<div class="panels"><span class="dots" role="img" aria-label="x"></span></div>';
    const out = withDotKey(`<p>top</p>${panel}${panel}`);
    assert.equal(out.split('class="dotkey"').length, 2, `${page}: the key shows once`);
    assert.ok(out.indexOf('class="dotkey"') > out.indexOf('top') && out.indexOf('class="dotkey"') < out.indexOf('class="panels"'), `${page}: the key sits above the first bars`);
    const lit = [...out.slice(0, out.indexOf('class="panels"')).matchAll(/aria-label="(\d) dots?">(.*?)<\/span>/g)].map(m => [Number(m[1]), m[2].split('class="on"').length - 1]);
    assert.deepEqual(lit, [[3, 3], [2, 2], [1, 1]], `${page}: each line of the key lights the dots it names`);
    const none = '<div class="panels"><span class="dots"></span></div>';
    assert.equal(withDotKey(none), none, `${page}: no dots, no key`);
  }
});
