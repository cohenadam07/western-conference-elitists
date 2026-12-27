// tools/bug-squash/b215_connector.mjs — B215, B216, B218 to B224 (Dec 2026): nine connector bugs, each held to the data.
//
//   node --test tools/bug-squash/b215_connector.mjs     (about two minutes)
//
//   B215  a last-10/25/75 profile showed full-season stats as if they were his last ten games
//   B216  wce_check_numbers failed right numbers ("among all centers", CBB, savant_query) and passed wrong ones ("0.7%" for .663)
//   B218  CBB boards ranked a stat a season did not track, at 0.0, or came back empty without a word
//   B219  nba_lineups looked for the last word of a name: "Jr.", "III"
//   B220  team names were matched as substrings, and never for the season asked
//   B221  an age was rounded up before the birthday
//   B222  CBB `value` was per possession while the answer said per 70
//   B223  a season before a view's first said "could not be loaded right now"
//   B224  a CBB opponent-adjusted value over no attempts at all (the finished seasons' files still hold them)
//
// Answers go through the SDK's own strict client, as in b206_both_halves.mjs. What they are held to is worked out here from the
// files in public/, by other code.
import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import http from 'node:http'
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { Client } from '@modelcontextprotocol/sdk/client/index.js'
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js'
import { buildSavantApi, writeAll } from '../../scripts/lib/savant-api.mjs'
import { readSavantDataForChecks } from '../../scripts/lib/savant-merge.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const pub = (f) => { const p = path.join(PUB, f); return JSON.parse(existsSync(`${p}.gz`) ? gunzipSync(readFileSync(`${p}.gz`)) : readFileSync(p)) }
const html = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')
const files = JSON.parse(JSON.stringify(buildSavantApi({ data: readSavantDataForChecks(PUB), html, valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })))
const SEASONS = files.meta.seasons, LATEST = files.meta.latestSeason
const dist = mkdtempSync(path.join(os.tmpdir(), 'bug-squash-b215-'))
writeAll({ publicDir: PUB, dist, log: () => {} })

const send = (res, body) => { res.writeHead(200, { 'content-type': 'application/json', connection: 'close' }); res.end(body) }
const miss = (res) => { res.writeHead(404, { connection: 'close' }); res.end('not found') }
const cdn = http.createServer((req, res) => {
  const url = decodeURIComponent(req.url.split('?')[0])
  if (url.startsWith('/savant-api/basketball/v1/')) {
    const p = url.replace('/savant-api/basketball/v1/', ''), season = p.match(/^seasons\/(.+)\.json$/)
    const body = p === 'meta.json' ? files.meta : p === 'players.json' ? files.players : season ? files.seasons[season[1]] : null
    return body ? send(res, JSON.stringify(body)) : miss(res)
  }
  for (const base of [PUB, dist]) {
    const f = path.join(base, url)
    if (!f.startsWith(base)) return miss(res)
    if (existsSync(`${f}.gz`)) return send(res, gunzipSync(readFileSync(`${f}.gz`)))
    if (existsSync(f) && statSync(f).isFile()) return send(res, readFileSync(f))
  }
  miss(res)
})

let client, nbaTeam
before(async () => {
  await new Promise((r) => cdn.listen(0, '127.0.0.1', r))
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${cdn.address().port}`
  delete process.env.PRO_ANALYSIS_OPEN
  ;({ nbaTeam } = await import('../../api/_ambiguous.js'))
  const { buildServer } = await import('../../api/mcp.js')
  const [a, b] = InMemoryTransport.createLinkedPair()
  await buildServer({ state: 'valid', id: 'b215-check', tier: 'member' }).connect(a)
  client = new Client({ name: 'b215-check', version: '0' })
  await client.connect(b)
  await client.listTools()
})
after(async () => { await client?.close(); cdn.close(); rmSync(dist, { recursive: true, force: true }) })

async function call(name, args) {
  const r = await client.callTool({ name, arguments: args })
  return { error: !!r.isError, text: r.content.map((c) => c.text).join('\n'), s: r.structuredContent }
}
const ask = async (name, args) => { const r = await call(name, args); assert.ok(!r.error, `${name} ${JSON.stringify(args)}: ${r.text.slice(0, 300)}`); return r }
const refused = async (name, args, re) => { const r = await call(name, args); assert.ok(r.error, `${name} ${JSON.stringify(args)}: answered "${r.text.slice(0, 120)}"`); assert.match(r.text, re); return r }

// ---- B215 --------------------------------------------------------------------------------------
test('B215: the page leaves the same stats out of its Last 10, 25 and 75 views', () => {
  const page = readFileSync(path.join(ROOT, 'public/basketball-savant.html'), 'utf8')
  const m = page.match(/const SEASON_ONLY=new Set\((\[[^\]]+\])\);/)
  assert.ok(m, 'the page has its list')
  const list = JSON.parse(m[1].replace(/'/g, '"'))
  assert.deepEqual(list.sort(), files.meta.metrics.filter((x) => !x.ext && x.season_only).map((x) => x.key).sort())
  const line = (start) => page.split('\n').find((l) => l.startsWith(start))
  const val = new Function('SEASON_ONLY', `${line('const wholeOnly=')}${line('const val=')}return val`)(new Set(list))
  const p = { m: { xefg: { season: { v: 1 }, l10: { v: 1 } }, ts: { season: { v: 2 }, l10: { v: 3 } } } }
  assert.deepEqual([val(p, 'xefg', 'l10'), val(p, 'xefg', 'season'), val(p, 'ts', 'l10')], [null, 1, 3])
})

test('B215: the stats marked season_only are the ones the config does not compute by window', () => {
  const config = readFileSync(path.join(ROOT, 'pipeline/basketball/savant_config.py'), 'utf8')
  const lines = [...config.matchAll(/^\s*dict\(key="(\w+)",.*sub="([^"]*)".*windowed=(True|False)/gm)]
  assert.ok(lines.length >= 55, `${lines.length} metrics read from savant_config.py`)
  const want = lines.filter(([, , sub, win]) => win === 'False' && sub !== 'Body & athleticism').map(([, k]) => k).sort()
  assert.deepEqual(files.meta.metrics.filter((m) => !m.ext && m.season_only).map((m) => m.key).sort(), want)
})

test('B215: no last-10/25/75 profile shows a full-season stat, and both halves name what was left out', async () => {
  const by = Object.fromEntries(files.meta.metrics.map((m) => [m.key, m]))
  const file = files.seasons[LATEST], body = new Set(['height', 'strength', 'length', 'reach', 'lateral', 'vert'])
  // the fault in the data itself: a core stat whose window cell is the season's number for everyone has no window
  const core = files.meta.metrics.filter((m) => !m.ext && !body.has(m.key))
  const same = core.filter((m) => { const has = file.players.filter((p) => p.w && p.w.l10 && p.w.l10.m[m.key] && p.m[m.key]); return has.length > 50 && has.every((p) => p.w.l10.m[m.key][0] === p.m[m.key][0]) }).map((m) => m.key)
  assert.ok(same.every((k) => by[k].season_only), `carry the season's number in every window: ${same.filter((k) => !by[k].season_only)}`)
  let n = 0
  for (const p of file.players.filter((x) => x.qualified && x.w && x.w.l10).slice(0, 25)) {
    for (const window of ['l10', 'l25', 'l75'].filter((w) => p.w[w])) {
      const { s, text } = await ask('nba_get_player_profile', { player: String(p.id), window })
      assert.deepEqual(s.stats.filter((x) => by[x.key].season_only).map((x) => x.key), [], `${p.name} ${window}`)
      const left = files.meta.metrics.filter((m) => !m.ext && m.season_only && p.m[m.key]).map((m) => m.label)
      assert.ok(left.length > 5)
      for (const half of [text, s.notes.join('\n')]) for (const l of left) assert.ok(half.split('\n').some((x) => /^Full-season numbers only/.test(x) && x.includes(l)), `${p.name} ${window}: ${l} not named`)
      n++
    }
  }
  assert.ok(n > 25)
  const whole = await ask('nba_get_player_profile', { player: 'Jaylen Brown', season: LATEST, group: 'offense' })
  assert.ok(whole.s.stats.some((x) => x.key === 'xefg') && !/Full-season numbers only/.test(whole.text), 'the full season keeps them')
  const lb = await ask('nba_leaderboard', { stat: 'xefg', window: 'l10', top: 3, columns: ['ts', 'bpm'] })
  for (const half of [lb.text, lb.s.notes.join('\n')]) assert.match(half, /Shot quality \(expected eFG%\).*full-season number/)
  assert.equal(lb.s.stat.season_only, true)
  // every full-season stat, the core's and the additions': the same men and numbers as the season's board, and never an empty one
  let boards = 0
  for (const m of files.meta.metrics.filter((x) => x.season_only)) {
    const [r, season] = [await call('nba_leaderboard', { stat: m.key, window: 'l10', top: 5 }), await call('nba_leaderboard', { stat: m.key, estimate: 'raw', top: 5 })]
    assert.equal(r.error, season.error, m.key)
    if (r.error) continue
    assert.deepEqual(r.s.players.map((x) => [x.id, x.value]), season.s.players.map((x) => [x.id, x.value]), `${m.key}: ranked on the season`)
    if (r.s.players.length) boards++
  }
  assert.ok(boards >= 12, `${boards} boards with players`)
})

// ---- B216 --------------------------------------------------------------------------------------
const checked = async (checks) => {
  // 25 numbers and 6 different calls at a time, the tool's own limits
  const out = [], runs = new Set()
  let batch = []
  const flush = async () => { if (batch.length) out.push(...(await ask('wce_check_numbers', { checks: batch })).s.checks); batch = []; runs.clear() }
  for (const c of checks) {
    const run = JSON.stringify([c.tool, c.args])
    if (batch.length === 25 || (!runs.has(run) && runs.size === 6)) await flush()
    batch.push(c); runs.add(run)
  }
  await flush()
  return out
}
const table = async (rows) => {
  const got = await checked(rows.map(([, tool, args, x]) => ({ tool, args, ...x })))
  const bad = rows.map((r, i) => (got[i].verdict === r[0] ? null : `${r[1]} ${JSON.stringify(r[3])}: ${got[i].verdict}, not ${r[0]}. ${got[i].note || ''}`)).filter(Boolean)
  assert.deepEqual(bad, [], bad.join('\n'))
  return got
}

test('B216: pools are read by the position first, and only the pool that is named passes', async () => {
  const J = { player: 'Nikola Jokic', season: '2024-25', group: 'offense' }, B = { player: 'Cameron Boozer', season: '2025-26' }
  const N = 'nba_get_player_profile', C = 'cbb_get_player_profile', p = (percentile, pool) => ({ stat: 'ts', percentile, pool })
  const row = files.seasons['2024-25'].players.find((x) => x.name === 'Nikola Jokić').m.ts
  assert.deepEqual(row.slice(0, 3), [0.663, 96, 85])
  await table([
    ['pass', N, J, p(85, 'among all centers')], ['wrong', N, J, p(96, 'among all centers')], ['pass', N, J, p(85, 'among NBA centers')], ['pass', N, J, p(85, 'vs. his position')],
    ['pass', N, J, p(85, 'centers league-wide')], ['pass', N, J, p(96, 'league-wide')], ['pass', N, J, p(96, 'among all qualified players')], ['pass', N, J, p(96, 'in the NBA')], ['wrong', N, J, p(85, 'league-wide')],
    ['wrong', N, J, p(85, 'among guards')], ['wrong', N, J, p(96, 'among all forwards')], ['wrong', N, J, p(85, 'among 29-year-old centers')], ['wrong', N, J, p(85, 'among centers in 2023-24')], ['wrong', N, J, p(96, 'all-time')],
    ['pass', C, B, p(97, 'vs D1 forwards')], ['wrong', C, B, p(95, 'vs D1 forwards')], ['wrong', C, B, p(97, 'vs D1 bigs')], ['pass', C, B, p(97, 'at his position')], ['wrong', C, B, p(97, 'vs all D1 players')], ['wrong', C, B, p(97, 'vs D1 guards')], ['wrong', C, B, p(97, 'vs high-major forwards')], ['wrong', C, B, p(97, 'vs Big Ten players')], ['wrong', C, B, p(94, 'vs D1 bigs')],
  ])
  const q = (await ask('nfl_get_player_profile', { player: 'Patrick Mahomes', season: '2023' })).s.stats.find((x) => x.season_percentile != null && x.all_time_percentile != null && x.season_percentile !== x.all_time_percentile)
  const F = ['nfl_get_player_profile', { player: 'Patrick Mahomes', season: '2023' }], f = (percentile, pool) => ({ stat: q.key, percentile, pool })
  await table([
    ['pass', ...F, f(q.season_percentile, 'among quarterbacks')], ['pass', ...F, f(q.all_time_percentile, 'all-time among QBs')], ['wrong', ...F, f(q.all_time_percentile, 'among quarterbacks that season')], ['wrong', ...F, f(q.season_percentile, 'among wide receivers')],
  ])
})

test('B216: a percent is compared as a percent, and a rounding passes only where it rounds', async () => {
  const J = { player: 'Nikola Jokic', season: '2024-25', group: 'offense' }, N = 'nba_get_player_profile', v = (value, stat = 'ts') => ({ stat, value })
  const s = (await ask(N, J)).s, usg = s.stats.find((x) => x.key === 'usg')
  assert.match(usg.display, /^\d+\.\d%$/)
  const u = parseFloat(usg.display)
  await table([
    ...['.663', '66.3%', '66%', 0.663, 0.66, '.7'].map((x) => ['pass', N, J, v(x)]),
    ...['1%', '0.7%', '0.66%', '0.663%', 1, '1', '67%', '65%', '66.2%', '66.4%', 0.67, 0.65, '.664', '.662', 0.6634, '6.63%'].map((x) => ['wrong', N, J, v(x)]),
    ...[usg.display, u, `${Math.round(usg.value)}%`].map((x) => ['pass', N, J, v(x, 'usg')]),
    ...[`${(u + 0.1).toFixed(1)}%`, `${(u / 100).toFixed(3)}%`, `${(u / 100).toFixed(1)}%`, `${Math.round(usg.value) + 1}%`].map((x) => ['wrong', N, J, v(x, 'usg')]),
  ])
})

test('B216: a stat is found where each tool puts it, and a list number needs its owner', async () => {
  const rows = []
  const add = async (tool, args, make) => { const { s } = await ask(tool, args); for (const [want, x] of make(s)) rows.push([want, tool, args, x]) }
  await add('cbb_leaderboard', { stat: 'ts', season: '2025-26', limit: 3 }, (s) => [
    ['pass', { stat: 'ts', who: s.rows[0].name, value: s.rows[0].shown, percentile: s.rows[0].percentile, pool: 'vs D1 players' }], ['pass', { stat: s.label, who: s.rows[1].name, value: s.rows[1].shown }],
    ['wrong', { stat: 'ts', who: s.rows[1].name, value: s.rows[0].shown }], ['not found', { stat: 'ts', value: s.rows[1].shown }]])
  await add('savant_query', { dataset: 'nba_players', season: '2024-25', where: [{ stat: 'bpm', op: 'gte', value: 8 }], show: ['ts'], limit: 10 }, (s) => {
    const j = s.rows.find((r) => /Joki/.test(r.name)).stats.bpm, o = s.rows[1]
    return [['pass', { stat: 'bpm', who: 'Jokic', value: j.display, percentile: j.pct_position, pool: 'among centers' }], ['pass', { stat: 'ts', who: o.name, value: o.stats.ts.display, percentile: o.stats.ts.pct_league, pool: 'league' }],
      ['wrong', { stat: 'bpm', who: o.name, value: 99 }], ['not found', { stat: 'bpm', value: o.stats.bpm.display }]]
  })
  await add('savant_query', { dataset: 'nba_players', season: '2024-25', group_by: 'team', summarize: [{ fn: 'mean', stat: 'ts' }], limit: 30 }, (s) => {
    const g = s.groups[1], v = g.aggregates[0].display
    return [['pass', { stat: 'ts', who: g.group, value: v }], ['not found', { stat: 'ts', value: v }]]
  })
  await add('nba_get_player_profile', { player: 'Nikola Jokic', season: '2024-25', group: 'offense' }, (s) => [
    ['pass', { stat: 'ts', who: 'Nikola Jokic', value: '.663' }], ['pass', { stat: 'ts', who: 'Jokić', value: '.663' }], ['pass', { stat: 'points', who: 'Jokic', value: s.per_game.points }], ['not found', { stat: 'ts', who: 'Jamal Murray', value: '.663' }]])
  await add('cbb_team_rankings', { season: '2024-25', sort: 'net', limit: 5 }, (s) => [
    ['not found', { stat: 'net', value: s.teams[1].net }], ['pass', { stat: 'net', who: s.teams[1].name, value: s.teams[1].net }], ['wrong', { stat: 'net', who: s.teams[1].name, value: s.teams[0].net }]])
  await add('nba_team_rankings', { season: '2024-25' }, (s) => [
    ['pass', { stat: 'Net rating', who: s.teams[1].name, value: s.teams[1].values.net }], ['not found', { stat: 'net', value: s.teams[1].values.net }]])
  await add('nba_lineups', { season: '2024-25', limit: 5 }, (s) => [
    ['pass', { stat: 'net', who: s.units[0].names.join(' / '), value: s.units[0].net }], ['wrong', { stat: 'net', who: s.units[0].names.join(' / '), value: s.units[1].net }], ['not found', { stat: 'net', value: s.units[1].net }]])
  await add('nba_player_career', { player: 'Nikola Jokic', stats: ['ts'] }, (s) => [
    ['pass', { stat: 'bpm', who: s.arc[3].season, value: s.arc[3].bpm }], ['wrong', { stat: 'bpm', who: s.arc[3].season, value: s.arc[6].bpm }], ['pass', { stat: 'bpm', value: s.arc[3].bpm }], ['pass', { stat: 'ts', value: s.series[0].seasons[2].display }]])
  const got = await table(rows)
  // a number that fits one season of many says which
  assert.match(got[got.length - 2].note, /That is the 2018-19 row/)
})

test('B216: every stat of a card in every sport passes as the card writes it, and fails when changed', async () => {
  const CARDS = [['nba_get_player_profile', { player: 'Luka Doncic', season: '2023-24' }], ['nba_get_player_profile', { player: 'LeBron James', season: '2012-13', pool: 'same_age_position' }], ['cbb_get_player_profile', { player: 'Cooper Flagg' }],
    ['nfl_get_player_profile', { player: 'Josh Allen', season: '2024' }], ['cfb_get_player_profile', { player: 'Fernando Mendoza', season: 2025 }], ['intl_get_player_profile', { player: 'Sasha Vezenkov' }], ['ufc_get_fighter_profile', { fighter: 'Islam Makhachev' }],
    ['nba_draft_get_prospect_profile', { prospect: 'Cooper Flagg' }]]
  const rows = []
  for (const [tool, args] of CARDS) {
    const { s } = await ask(tool, args)
    for (const x of s.stats) {
      const shown = x.display ?? x.shown
      if (typeof x.value !== 'number' || !/^[-+−]?[\d.,]+%?$/.test(shown || '')) continue
      const pk = Object.keys(x).find((k) => /percentile$/.test(k) && typeof x[k] === 'number'), pct = shown.endsWith('%')
      const n = parseFloat(shown.replace('−', '-').replace(/,/g, '')), places = (shown.split('.')[1] || '').replace('%', '').length
      rows.push(['pass', tool, args, { stat: x.key, value: shown, ...(pk ? { percentile: x[pk] } : {}) }], ['pass', tool, args, { stat: x.label, value: shown, who: Object.values(args)[0] }])
      rows.push(['wrong', tool, args, { stat: x.key, value: (n + (places ? 3 * 10 ** -places : 3)).toFixed(places) + (pct ? '%' : '') }])
      if (pct && n) rows.push(['wrong', tool, args, { stat: x.key, value: `${(n / 100).toFixed(4)}%` }])
      if (/^\.\d{3}$/.test(shown) && n) rows.push(['pass', tool, args, { stat: x.key, value: `${(n * 100).toFixed(1)}%` }], ['wrong', tool, args, { stat: x.key, value: `${n.toFixed(2)}%` }])
    }
  }
  assert.ok(rows.length > 1000, `${rows.length} checks`)
  await table(rows)
})

// ---- B218 --------------------------------------------------------------------------------------
test('B218: a CBB board ranks a stat only in a season that tracked it, and otherwise says from when', async () => {
  const reg = pub('cbb/registry.json'), seasons = pub('cbb/index.json').seasons.map((x) => x.season).sort()
  let ranked = 0, turned = 0
  for (const s of seasons) {
    const doc = pub(`cbb/s/${s}.json`)
    for (const st of reg.stats) {
      const col = doc.values[st.key], has = s >= st.start && !!col && [col.a, col.r].some((c) => c && c.some((v) => v != null))
      const args = { stat: st.key, season: s, limit: 1, min_possessions: 0 }
      if (has) { const r = await ask('cbb_leaderboard', args); assert.ok(r.s.rows.length, `${st.key} ${s}: tracked, and nobody ranked`); ranked++ } else {
        // a stat added since the season in progress was last published: its season tracks it, and the numbers are on the way
        const soon = s >= st.start && s === seasons.at(-1) && !col
        const r = await refused('cbb_leaderboard', args, new RegExp(soon ? `is not in the ${s} numbers yet` : `is not tracked in ${s}`)); turned++
        if (s < st.start) assert.ok(r.text.endsWith(`not tracked in ${s}; from ${st.start}.`), r.text)
      }
    }
  }
  assert.ok(ranked > 300 && turned > 100, `${ranked} ranked, ${turned} not tracked`)
  await refused('cbb_leaderboard', { stat: 'uast70', season: '2015-16' }, /Unassisted makes is not tracked in 2015-16; from 2022-23\./)
})

test('B218: the CBB team table does the same', async () => {
  const seasons = pub('cbb/index.json').seasons.map((x) => x.season).sort(), docs = Object.fromEntries(seasons.map((s) => [s, pub(`cbb/teams/${s}.json`).teams]))
  const sorts = (await client.listTools()).tools.find((t) => t.name === 'cbb_team_rankings').inputSchema.properties.sort.enum
  for (const k of sorts) {
    const first = seasons.find((s) => docs[s].some((t) => t[k] != null))
    for (const s of seasons) {
      if (docs[s].some((t) => t[k] != null)) assert.ok((await ask('cbb_team_rankings', { sort: k, season: s, limit: 1 })).s.teams.length)
      else await refused('cbb_team_rankings', { sort: k, season: s, limit: 1 }, first > s ? new RegExp(`not tracked in ${s}; from ${first}\\.`) : new RegExp(`not tracked in ${s}\\.`))
    }
  }
  await refused('cbb_team_rankings', { sort: 'bpi', season: '2009-10' }, /BPI is not tracked in 2009-10; from 2023-24\./)
})

// ---- B219 --------------------------------------------------------------------------------------
test('B219: a full name gives that man\'s units and nobody else\'s', async () => {
  const season = '2024-25', L = pub(`lineups/${season}.json`)
  const inUnits = new Map()
  for (const u of L.units['5']) for (const id of u.ids) inUnits.set(String(id), (inUnits.get(String(id)) || 0) + 1)
  const men = files.seasons[season].players.filter((p) => inUnits.has(String(p.id)))
  const last = (n) => n.split(' ').pop()
  const hard = men.filter((p) => /^(Jr\.?|Sr\.?|I+|IV)$/.test(last(p.name)) || men.some((q) => q !== p && last(q.name) === last(p.name)))
  assert.ok(hard.length > 60, `${hard.length} players share a last word`)
  for (const p of hard) {
    const { s } = await ask('nba_lineups', { season, player: p.name, min_minutes: 0, limit: 100 })
    assert.equal(s.units.length, Math.min(100, inUnits.get(String(p.id))), p.name)
    assert.ok(s.units.every((u) => u.ids.map(String).includes(String(p.id))), `${p.name}: a unit without him`)
  }
  for (const [player, tag] of [['Jaren Jackson Jr.', 'J. Jackson Jr.'], ['Trey Murphy III', 'T. Murphy III'], ['Anthony Davis', 'A. Davis']]) {
    const { s } = await ask('nba_lineups', { season, player, min_minutes: 0, limit: 100 })
    assert.ok(s.units.length && s.units.every((u) => u.names.includes(tag)), player)
  }
  // one word is still a last name, and says when it is several men's
  const allen = await ask('nba_lineups', { season, player: 'Allen', min_minutes: 0, limit: 100 })
  assert.ok(allen.s.units.every((u) => u.names.some((n) => / Allen$/.test(n))))
  for (const half of [allen.text, allen.s.notes.join('\n')]) assert.match(half, /"Allen" is the last name of \d+ players here/)
  const g = await ask('nba_lineups', { season, player: 'Giannis', min_minutes: 0 })
  assert.ok(g.s.units.length && g.s.units.every((u) => u.names.includes('G. Antetokounmpo')))
})

// ---- B220 --------------------------------------------------------------------------------------
test('B220: in every season since 1979-80, each team on file answers to its code, its name and its nickname', async () => {
  // the names by code, written out here apart from the resolver's own table
  const NAME = { ATL: 'Atlanta Hawks', BKN: 'Brooklyn Nets', BOS: 'Boston Celtics', CHH: 'Charlotte Hornets', CHI: 'Chicago Bulls', CLE: 'Cleveland Cavaliers', DAL: 'Dallas Mavericks', DEN: 'Denver Nuggets', DET: 'Detroit Pistons', GSW: 'Golden State Warriors',
    HOU: 'Houston Rockets', IND: 'Indiana Pacers', KCK: 'Kansas City Kings', LAC: 'LA Clippers', LAL: 'Los Angeles Lakers', MEM: 'Memphis Grizzlies', MIA: 'Miami Heat', MIL: 'Milwaukee Bucks', MIN: 'Minnesota Timberwolves', NJN: 'New Jersey Nets', NOH: 'New Orleans Hornets',
    NOK: 'New Orleans/Oklahoma City Hornets', NOP: 'New Orleans Pelicans', NYK: 'New York Knicks', OKC: 'Oklahoma City Thunder', ORL: 'Orlando Magic', PHI: 'Philadelphia 76ers', PHO: 'Phoenix Suns', PHX: 'Phoenix Suns', POR: 'Portland Trail Blazers', SAC: 'Sacramento Kings',
    SAS: 'San Antonio Spurs', SDC: 'San Diego Clippers', SEA: 'Seattle SuperSonics', TOR: 'Toronto Raptors', UTA: 'Utah Jazz', VAN: 'Vancouver Grizzlies', WSB: 'Washington Bullets' }
  const nameIn = (c, y) => (c === 'CHA' ? (y < 2014 ? 'Charlotte Bobcats' : 'Charlotte Hornets') : c === 'WAS' ? (y < 1997 ? 'Washington Bullets' : 'Washington Wizards') : NAME[c])
  assert.equal(SEASONS[SEASONS.length - 1], '1979-80')
  let n = 0
  for (const season of SEASONS) {
    const y = +season.slice(0, 4)
    for (const code of new Set(files.seasons[season].players.map((p) => p.team).filter((t) => t && /^[A-Z]{3}$/.test(t)))) {
      const name = nameIn(code, y)
      assert.ok(name, `${season}: ${code} is not a team this test knows`)
      const nick = /Trail Blazers$/.test(name) ? 'Trail Blazers' : name.split(' ').pop()
      for (const q of [code, code.toLowerCase(), name, nick]) { const t = nbaTeam(q, season); assert.deepEqual([t.code, t.name, t.note], [code, name, null], `${q} ${season}`); n++ }
    }
  }
  assert.ok(n > 5000, `${n} names`)
  // and every code a name can resolve to is on file that season: no answer about a team that is not there
  for (const season of SEASONS) {
    const have = new Set(files.seasons[season].players.map((p) => p.team))
    for (const q of [...Object.keys(NAME), ...Object.values(NAME), 'Sonics', 'Bobcats', 'Bullets', 'Wizards', 'Thunder', 'Hornets', 'Nets', 'Grizzlies', 'Kings', 'Charlotte', 'Washington', 'New Orleans', 'Seattle']) {
      let t = null
      try { t = nbaTeam(q, season) } catch (e) { assert.match(e.message, /^No team matches|could be the .* or the /); continue }
      assert.ok(have.has(t.code), `${q} ${season}: ${t.code} is not on file`)
    }
  }
})

test('B220: the names that went wrong, through the tools', async () => {
  const lead = async (team, season) => new Set((await ask('nba_leaderboard', { team, season, top: 100, qualified_only: false })).s.players.map((p) => p.team))
  for (const [team, season, code] of [['Hornets', '2009-10', 'NOH'], ['Nets', '2009-10', 'NJN'], ['Hornets', '2001-02', 'CHH'], ['Grizzlies', '1999-00', 'VAN'], ['Kings', '1983-84', 'KCK'], ['Thunder', '2006-07', 'SEA'], ['Sonics', '1995-96', 'SEA'], ['Bobcats', '2009-10', 'CHA'], ['Bullets', '1990-91', 'WSB'], ['Oklahoma', '2024-25', 'OKC']]) {
    assert.deepEqual([...await lead(team, season)], [code], `${team} ${season}`)
    assert.equal((await ask('nba_team_rankings', { team, season })).s.depth_chart.team, code)
  }
  for (const [team, code] of [['SA', 'SAS'], ['GS', 'GSW'], ['Cavs', 'CLE'], ['Sixers', 'PHI'], ['LA Lakers', 'LAL'], ['OKC Thunder', 'OKC'], ['Clippers', 'LAC']]) {
    assert.equal((await ask('nba_team_profile', { team, season: '2024-25' })).s.team.abbr, code, team)
    assert.ok((await ask('nba_lineups', { team, season: '2024-25', limit: 5 })).s.units.every((u) => u.t === code), team)
    assert.deepEqual([...await lead(team, '2024-25')], [code])
  }
  // two teams in one city: ask, in every tool that takes a team
  for (const team of ['LA', 'Los Angeles']) for (const [tool, more] of [['nba_leaderboard', {}], ['nba_team_profile', {}], ['nba_lineups', {}], ['nba_team_rankings', {}], ['nba_fantasy_rankings', {}], ['nba_injury_report', {}], ['savant_query', { dataset: 'nba_players' }]]) {
    await refused(tool, { team, ...more }, /could be the Los Angeles Lakers or the LA Clippers.*Ask which one is meant/)
  }
  // a name from another season says so in both halves
  const t = await ask('nba_leaderboard', { team: 'Thunder', season: '2006-07', top: 3 })
  for (const half of [t.text, t.s.notes.join('\n')]) assert.match(half, /the franchise was the Seattle SuperSonics \(SEA\) in 2006-07/)
  const q = await ask('savant_query', { dataset: 'nba_players', season: '2011-12', through: '2014-15', team: 'NOP', limit: 100 })
  assert.deepEqual([...new Set(q.s.rows.map((r) => r.team))].sort(), ['NOH', 'NOP'])
  assert.match(q.s.notes.join('\n'), /went by another name in 2011-12, 2012-13 \(New Orleans Hornets, NOH\)/)
  await refused('nba_team_rankings', { team: 'Charlotte', season: '2002-03' }, /No team matches "Charlotte" in 2002-03/)
  // and the shared-name ask names that season's team
  assert.match((await ask('nba_leaderboard', { team: 'Washington', season: '1990-91', top: 3 })).s.team_note, /the NBA's Washington Bullets/)
})

// ---- B221 --------------------------------------------------------------------------------------
test('B221: nobody is older than his birthday says', async () => {
  // whole years by counting birthdays, apart from the connector's own arithmetic
  const years = (born, on) => { let n = 0; const [y, m, d] = born.split('-').map(Number); while (Date.UTC(y + n + 1, m - 1, d) <= Date.parse(on)) n++; return n }
  let close = 0
  for (const season of [LATEST, '2024-25', '2010-11']) {
    const on = `${+season.slice(0, 4) + 1}-02-01`
    const men = files.seasons[season].players.filter((p) => p.birthdate && p.qualified)
    // everyone within three weeks of a birthday, and a few who are not
    for (const p of [...men.filter((x) => x.age % 1 > 0.94 || x.age % 1 < 0.02), ...men.slice(0, 5)]) {
      const { s, text } = await ask('nba_get_player_profile', { player: String(p.id), season, group: 'rebounding' }), want = years(p.birthdate, on)
      assert.equal(s.player.age, want, `${p.name} ${season}: born ${p.birthdate}`)
      assert.equal(Math.floor(s.player.age_exact), want)
      assert.match(text, s.player.age_today == null ? new RegExp(`Age ${want} \\(`) : new RegExp(`Age ${years(p.birthdate, new Date().toISOString().slice(0, 10))} today \\(.*${want} on February 1`))
      close++
    }
  }
  assert.ok(close > 60)
  const j = await ask('nba_get_player_profile', { player: 'Nikola Jokic', season: '2024-25', group: 'rebounding' })
  assert.equal(j.s.player.age, 29)
  // the fantasy tools, whose file rounds to a tenth
  const born = new Map(files.seasons[LATEST].players.filter((p) => p.birthdate).map((p) => [String(p.id), p.birthdate]))
  const f = (await ask('nba_fantasy_rankings', { limit: 200 })).s.players.filter((p) => born.has(p.id))
  assert.ok(f.length > 150)
  for (const p of f) assert.equal(Math.floor(p.age), years(born.get(p.id), `${+LATEST.slice(0, 4) + 1}-02-01`), p.name)
  // CBB and International print a tenth: cut, not rounded
  for (const [tool, args, age] of [['cbb', '2025-26']].flatMap(([, s]) => pub(`cbb/s/${s}.json`).players.filter((p) => p[5] != null && p[5] % 1 >= 0.95).slice(0, 5).map((p) => ['cbb_get_player_profile', { player: p[0], season: s, group: 'impact' }, p[5]]))) {
    const said = Number((await ask(tool, args)).text.match(/age ([\d.]+) on Feb 1/)[1])
    assert.ok(said <= age && said > age - 0.1, `${JSON.stringify(args)}: ${said} for ${age}`)
  }
})

test('B221: nba_leaderboard and savant_query filter on the same age, the page\'s exact one, and say so', async () => {
  for (const [lb, where] of [[{ age_max: 25 }, { op: 'lte', value: 25 }], [{ age_min: 30 }, { op: 'gte', value: 30 }], [{ age_min: 22, age_max: 24 }, { op: 'between', value: [22, 24] }]]) {
    const a = await ask('nba_leaderboard', { stat: 'bpm', season: '2024-25', top: 100, ...lb }), b = await ask('savant_query', { dataset: 'nba_players', season: '2024-25', where: [{ stat: 'age', ...where }], sort: { by: 'bpm' }, limit: 100 })
    assert.equal(a.s.total, b.s.matching)
    assert.deepEqual(new Set(a.s.players.map((p) => p.value)), new Set(b.s.rows.map((r) => r.stats.bpm.value)))
    const want = files.seasons['2024-25'].players.filter((p) => p.qualified && p.m.bpm && p.age >= (lb.age_min ?? 0) && p.age <= (lb.age_max ?? 99)).length
    assert.equal(a.s.total, want)
    for (const r of [a, b]) for (const half of [r.text, r.s.notes.join('\n')]) assert.match(half, /exact age on February 1/)
  }
  const eq = await ask('savant_query', { dataset: 'nba_players', season: '2024-25', where: [{ stat: 'age', op: 'eq', value: 29 }], limit: 100 })
  assert.ok(eq.s.rows.length && eq.s.rows.every((r) => r.age === 29))
})

// ---- B222 --------------------------------------------------------------------------------------
test('B222: a CBB value is in the unit the answer states', async () => {
  const reg = pub('cbb/registry.json'), rates = reg.stats.filter((s) => s.unit === 'per').map((s) => s.key)
  assert.ok(rates.length >= 5)
  const doc = pub('cbb/s/2025-26.json'), at = new Map(doc.players.map((p, i) => [p[0], i]))
  let n = 0
  for (const per of [70, 100]) {
    const card = (await ask('cbb_get_player_profile', { player: 'Cameron Boozer', season: '2025-26', per })).s
    for (const x of card.stats.filter((x) => rates.includes(x.key))) {
      const v = doc.values[x.key], raw = (v.a || v.r)[at.get(card.player.id)]
      assert.ok(Math.abs(x.value - raw * per) < 1e-3, `${x.key} per ${per}: ${x.value}`)
      assert.equal(x.value.toFixed(1), x.shown); n++
    }
    for (const stat of rates) {
      const { s, text } = await ask('cbb_leaderboard', { stat, season: '2025-26', per, limit: 10 })
      assert.equal(s.per, per)
      assert.match(text, new RegExp(`per ${per} possessions`))
      for (const r of s.rows) { assert.equal(Math.abs(r.value - Number(r.shown)) <= 0.0501, true, `${stat} ${r.name}: ${r.value}, shown ${r.shown}`); n++ }
      for (let i = 1; i < s.rows.length; i++) assert.ok(reg.stats.find((x) => x.key === stat).lower ? s.rows[i].value >= s.rows[i - 1].value : s.rows[i].value <= s.rows[i - 1].value)
    }
  }
  for (const x of (await ask('cbb_player_career', { player: 'Zach Edey' })).s.seasons) for (const k of rates.filter((k) => x.stats[k])) { assert.ok(Math.abs(x.stats[k].value - Number(x.stats[k].shown)) <= 0.0501, `${x.season} ${k}`); n++ }
  assert.ok(n > 100)
})

// ---- B223 --------------------------------------------------------------------------------------
test('B223: a season before a view\'s first says when the view starts, never "could not be loaded"', async () => {
  const VIEW = { sm: 'shot_menu', ss: 'shot_splits', tp: 'touches', pn: 'passing', dpt: 'defensive_play_types', cl: 'clutch', sp: 'game_splits', off4: 'on_off_four_factors', tm: 'turnover_mix', hs: 'handle_score', dk: 'dunk_score', pe: 'position_estimate' }
  // the first season with anything in it, from the files
  const first = {}
  for (const f of readdirSync(path.join(PUB, 'savant-ext/panels')).filter((x) => /^\d{4}-\d\d\.json/.test(x)).sort()) {
    const s = f.slice(0, 7), P = Object.values(pub(`savant-ext/panels/${s}.json`).players)
    for (const k of Object.keys(VIEW)) if (!first[k] && P.some((p) => p[k] && (Array.isArray(p[k]) ? p[k].some(Boolean) : Object.keys(p[k]).length))) first[k] = s
  }
  assert.deepEqual(Object.keys(first).sort(), Object.keys(VIEW).sort())
  for (const [k, view] of Object.entries(VIEW)) {
    const y = +first[k].slice(0, 4)
    for (const start of [y - 1, 1990]) {
      const season = `${start}-${String(start + 1).slice(2)}`, p = files.seasons[season].players.filter((x) => x.qualified)[0]
      const r = await refused('nba_player_splits', { player: String(p.id), season, view }, new RegExp(`starts? in ${first[k]}; .*${season} is before it`))
      assert.doesNotMatch(r.text, /could not be loaded/)
    }
  }
  const MJ = { player: 'Michael Jordan', season: '1990-91' }
  await refused('nba_player_splits', { ...MJ, view: 'play_types' }, /start in 2015-16; .* is before it/)
  await refused('nba_player_splits', { ...MJ, view: 'months' }, /The splits on file start in \d{4}-\d\d/)
  await refused('nba_player_splits', { ...MJ, view: 'shots' }, /1996-97 on/)
})

// ---- B224 --------------------------------------------------------------------------------------
test('B224: a CBB stat with no raw value has no adjusted value, in every season on file', async () => {
  const { noGhosts } = await import('../../api/_cbb.js')
  let taken = 0
  for (const f of readdirSync(path.join(PUB, 'cbb', 's'))) {
    const doc = pub(`cbb/s/${f.replace(/\.gz$/, '')}`), before = JSON.stringify(doc.values)
    const V = JSON.parse(before)
    noGhosts(doc)
    for (const [k, v] of Object.entries(doc.values)) {
      for (const [raw, adj] of [['r', 'a'], ['rg', 'ag']]) {
        if (!v[raw] || !v[adj]) continue
        v[adj].forEach((x, i) => {
          if (v[raw][i] == null) { assert.equal(x, null, `${f} ${k} row ${i}`); if (V[k][adj][i] != null) taken++ } else assert.equal(x, V[k][adj][i], `${f} ${k} row ${i}: a real value is untouched`)
        })
      }
    }
  }
  console.log(`      ${taken.toLocaleString('en-US')} adjusted values with no attempts under them left out`)
  const r = await ask('cbb_get_player_profile', { player: 'Zach Edey', season: '2023-24' })
  assert.doesNotMatch(r.text, /34\.1%/)
  const three = r.s.stats && r.s.stats.find((x) => x.key === 'fg3')
  assert.ok(!three || three.value == null, JSON.stringify(three))
})
