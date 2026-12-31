// WCE Lab's Role filter: starters or bench (scripts/lib/lab-roles.mjs, src/lab/engine.js).
//
//   node --test tools/lab/roles.mjs          (part of npm run check:lab)
//
//   1. the rule, by hand, and what missing games do to it
//   2. the season's starts must add up: short, doubled and stopped sources show no roles, never a guess
//   3. on the real files, as the build makes them: ten starts for every NBA game since 1996-97, and every Sixth Man of
//      the Year (the NBA's own pick, by the same rule) is a bench player
//   4. college: a second count straight from the game logs gives the same roles; hand-checked men
//   5. the page: the filter, its words, its link

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { readPageConfig, writeSavantApi } from '../../scripts/lib/savant-api.mjs'
import { buildCbbLab, buildNbaLab } from '../../scripts/lib/lab-data.mjs'
import { CBB_MAX_UNKNOWN, NBA_LATE_GAMES, cbbRoles, nbaRoles, nbaTeamGames, roleOf } from '../../scripts/lib/lab-roles.mjs'
import { decodeState, encodeState, filterRows, roleLine, roleTag } from '../../src/lab/engine.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const J = (f) => { const b = readFileSync(f); return JSON.parse((b[0] === 0x1f && b[1] === 0x8b ? gunzipSync(b) : b).toString('utf8')) }
const tmp = mkdtempSync(path.join(tmpdir(), 'lab-roles-'))
test.after(() => rmSync(tmp, { recursive: true, force: true }))

test('the rule: more games off the bench than started is a bench player', () => {
  assert.equal(roleOf(40, 82), 0)
  assert.equal(roleOf(41, 82), 1, 'half and half is not more games off the bench')
  assert.equal(roleOf(0, 1), 0)
  assert.equal(roleOf(null, 20), null)
  assert.equal(roleOf(0, 0), null)
  assert.equal(roleOf(5, 4), null, 'more starts than games is a fault, not a starter')
  // games whose starters are not on file: a role only when they could not change it
  assert.equal(roleOf(20, 30, 3), 1)
  assert.equal(roleOf(3, 30, 3), 0)
  assert.equal(roleOf(15, 31, 1), null)
  assert.equal(roleOf(0, 0, 33), null, 'a man no box score names is not known, not a bench player')
})

// two teams of six for `n` games: men 1 to 5 start, the sixth never does
const league = (n, onFile = n) => {
  const ids = ['a', 'b'].flatMap((t) => [1, 2, 3, 4, 5, 6].map((k) => t + k))
  return { season: '2026-27', ids, gp: ids.map(() => n), ext: { keys: ['startp'], players: Object.fromEntries(ids.map((x) => [x, { season: [[x[1] === '6' ? 0 : 100, onFile]] }])) }, games: n, live: true }
}

test('NBA: roles only when the starts add up to the games', () => {
  assert.deepEqual(nbaRoles(league(20)).role, [1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 0])
  assert.deepEqual(nbaRoles(league(20, 19)).role, nbaRoles(league(20)).role, 'last night is not in yet')
  assert.ok(nbaRoles(league(80, 80 - NBA_LATE_GAMES)).role)
  const off = (x, why) => { const r = nbaRoles(x); assert.equal(r.role, undefined, why); assert.match(r.roleWhy, /2026-27/) }
  off(league(80, 80 - NBA_LATE_GAMES - 1), 'the source stopped')
  off({ ...league(20), games: 19 }, 'more starts than games allow')
  const lost = league(20); lost.ext.players.a1.season[0][0] = 0
  off(lost, 'a starter counted as a bench man leaves the total short')
  off({ ...league(20), games: undefined }, 'no team table to count against')
  off({ ...league(20), ext: null }, 'no file')
  off({ ...league(20), ext: { ...league(20).ext, withheld: { startp: 'x' } } }, 'withheld on the card')
  const gone = league(20); gone.ext.players.a1.season[0] = null
  assert.deepEqual(nbaRoles(gone).role.slice(0, 2), [null, 1], 'a man without starts on file has no role; the rest stand')
  assert.match(nbaRoles({ ...league(20), season: '1990-91' }).roleWhy, /1996-97/)
})

// one college team of six in `games` ([starters named by index]), written as the site's team file
const college = (games, row = (id, gp, gs) => ({ id, gp, gs, q: 1 })) => {
  const root = mkdtempSync(path.join(tmp, 'cbb-'))
  mkdirSync(path.join(root, 't/2026-27'), { recursive: true })
  const men = [0, 1, 2, 3, 4, 5]
  const log = Object.fromEntries(men.map((m) => [m, games.map((five, g) => { const r = new Array(24).fill(0); r[0] = 'g' + g; r[21] = five.includes(m) ? 1 : 0; return r })]))
  writeFileSync(path.join(root, 't/2026-27/1.json'), JSON.stringify({ roster: men.map((m) => [100 + m, 'M' + m]), log }))
  return { root, season: '2026-27', rows: men.map((m) => row(100 + m, games.length, games.filter((f) => f.includes(m)).length)) }
}

test('CBB: a box score that does not name five starters is not held against anyone', () => {
  const full = [0, 1, 2, 3, 4]
  assert.deepEqual(cbbRoles(college(Array(10).fill(full))).role, [1, 1, 1, 1, 1, 0])
  // ESPN leaves one starter off every box score (Evan Battey, Colorado 2021-22): he is not known, not a bench man
  const four = cbbRoles({ ...college(Array(10).fill([0, 1, 2, 3])), rows: college(Array(10).fill([0, 1, 2, 3])).rows.map((r) => ({ ...r, q: 0 })) })
  assert.deepEqual(four.role, [1, 1, 1, 1, null, null])
  // too many qualified men not known: no list at all
  const bad = cbbRoles(college(Array(10).fill([0, 1, 2, 3])))
  assert.equal(bad.role, undefined)
  assert.match(bad.roleWhy, /100% of them/)
  // the season file and the game logs disagree about a man: no role for him
  const x = college(Array(10).fill(full)); x.rows[0].gs = 2; x.rows[0].q = 0
  assert.deepEqual(cbbRoles(x).role, [null, 1, 1, 1, 1, 0])
  assert.match(cbbRoles({ root: tmp, season: '1999-00', rows: [] }).roleWhy, /not on file/)
})

const at = (d, name, team) => { const i = d.name.findIndex((n, j) => n === name && (!team || d.team[j] === team)); assert.ok(i >= 0, `${name} ${d.season}`); return [d.role[i], d.gs[i], d.gg[i]] }

test('NBA on the real files: ten starts a game in every season, and every Sixth Man winner is a bench player', () => {
  const dist = path.join(tmp, 'dist')
  writeSavantApi({ publicDir: PUB, dist })
  const { meta, files } = buildNbaLab({ publicDir: PUB, dist, warn: () => {} })
  const E = meta.entities.player
  assert.ok(E.filters.includes('role'))
  const games = nbaTeamGames(PUB)
  const { awards } = readPageConfig(readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8'))
  let winners = 0
  for (const s of E.seasons) {
    const d = files[`player/${s}.json.gz`]
    if (s < '1996-97') { assert.ok(!d.role && d.roleWhy, s); continue }
    if (!d.role) { assert.ok(d.in_progress && d.roleWhy, `${s}: ${d.roleWhy}`); continue } // a live source that is behind hides it, by design
    const starts = d.gs.reduce((a, b) => a + (b || 0), 0)
    if (games[s] && !d.in_progress) assert.equal(starts, 10 * games[s], `${s}: ten starts a game`)
    const q = d.id.map((_, i) => i).filter((i) => d.q[i])
    const none = q.filter((i) => d.role[i] == null)
    assert.ok(none.length <= (d.in_progress ? 0.1 * q.length : 3), `${s}: ${none.length} qualified men without a role`)
    // a second reading of the published percentage, not of the count made from it
    const ext = J(path.join(PUB, 'savant-ext/s', `${s}.json`)); const j = ext.keys.indexOf('startp')
    d.id.forEach((id, i) => { if (d.role[i] != null && d.gg[i] >= d.gp[i]) assert.equal(d.role[i], ext.players[id].season[j][0] >= 50 ? 1 : 0, `${s} ${d.name[i]}`) })
    d.id.forEach((id, i) => { if (((awards.players[id] || {})[s] || []).includes('smoy')) { assert.equal(d.role[i], 0, `${s} ${d.name[i]} won Sixth Man`); winners++ } })
  }
  assert.ok(winners >= 28, `${winners} Sixth Man winners checked`)
  // by hand. nba.com, Apr 2025: Pritchard "80 games (three starts)"
  assert.deepEqual(at(files['player/2024-25.json.gz'], 'Payton Pritchard'), [0, 3, 80])
  assert.equal(at(files['player/2024-25.json.gz'], 'Nikola Jokić')[0], 1)
})

test('CBB on the real files: a second count from the game logs gives the same roles', () => {
  const { meta, files } = buildCbbLab({ publicDir: PUB })
  const E = meta.entities.player
  assert.ok(E.filters.includes('role'))
  const cur = E.seasons[0]
  let checked = 0
  for (const s of E.seasons) {
    const d = files[`player/${s}.json.gz`]
    if (!d.role) { assert.ok(['2009-10', '2010-11'].includes(s), `${s}: ${d.roleWhy}`); assert.match(d.roleWhy, /do not name their starters/); continue }
    const q = d.id.filter((_, i) => d.q[i]).length, none = d.id.filter((_, i) => d.q[i] && d.role[i] == null).length
    assert.ok(none <= CBB_MAX_UNKNOWN * q, s)
    if (![cur, '2025-26', '2020-21'].includes(s)) continue
    // every man's D1 games one by one: could he have started half, could he have started fewer?
    const dir = path.join(PUB, 'cbb/t', s), low = {}, high = {}, all = {}
    for (const f of readdirSync(dir)) {
      const T = J(path.join(dir, f)), named = {}
      const rows = Object.keys(T.log).flatMap((k) => T.log[k].filter((g) => g[22] === 0).map((g) => ({ id: String(T.roster[+k][0]), g: g[0], st: g[21] === 1 })))
      rows.forEach((r) => { named[r.g] = (named[r.g] || 0) + Number(r.st) })
      rows.forEach((r) => {
        const n = named[r.g], sure = n === 5 || (n < 5 ? r.st : !r.st)
        all[r.id] = (all[r.id] || 0) + 1
        low[r.id] = (low[r.id] || 0) + (r.st && sure ? 1 : 0)
        high[r.id] = (high[r.id] || 0) + (r.st || !sure ? 1 : 0)
      })
    }
    d.id.forEach((id, i) => {
      if (d.role[i] == null) return
      const half = all[id] / 2
      if (d.role[i] === 1) assert.ok(low[id] >= half, `${s} ${d.name[i]} starter`)
      else assert.ok(high[id] < half, `${s} ${d.name[i]} bench`)
      checked++
    })
  }
  assert.ok(checked > 10000, `${checked} roles counted twice`)
  // Big Ten Sixth Men of the Year; games and starts as Wikipedia's tables have them
  assert.deepEqual(at(files['player/2021-22.json.gz'], 'Trevion Williams'), [0, 4, 37])
  assert.deepEqual(at(files['player/2022-23.json.gz'], 'Payton Sandfort'), [0, 7, 33])
  assert.equal(at(files['player/2024-25.json.gz'], 'Cooper Flagg')[0], 1)
  // he started for Colorado and ESPN's box scores never say so
  assert.notEqual(at(files['player/2021-22.json.gz'], 'Evan Battey', 'Colorado')[0], 0)
})

test('the page: the filter keeps the right men, says the rule, and a copied link keeps the choice', () => {
  const d = { id: ['a', 'b', 'c', 'd'], q: [1, 1, 1, 0], pos: ['G', 'G', 'G', 'G'], team: ['X', 'X', 'X', 'X'], name: ['A', 'B', 'C', 'D'], v: {}, role: [1, 0, null, 0], gs: [30, 2, null, 0], gg: [32, 31, null, 4] }
  const old = { ...d, role: undefined, roleWhy: 'x' }
  assert.deepEqual(filterRows(d, { qualOnly: true, role: 's' }), [0])
  assert.deepEqual(filterRows(d, { qualOnly: true, role: 'b' }), [1])
  assert.deepEqual(filterRows(d, { role: 'b' }), [1, 3])
  assert.deepEqual(filterRows(d, { role: '' }), [0, 1, 2, 3])
  assert.deepEqual(filterRows(old, { role: 'b' }), [], 'a season without roles lists nobody, never everybody')
  assert.equal(roleLine({ now: d }, ['now'], { qualOnly: true, role: '' }), '')
  assert.equal(roleLine({ now: d }, ['now'], { qualOnly: true, role: 'b' }), 'Bench only: came off the bench in more games than he started. 1 left out: not enough starting lineups on file to say')
  assert.match(roleLine({ now: d, then: old }, ['then', 'now'], { qualOnly: true, role: 's' }), /^Starters only: started at least half of his games\..*then left out: starts not on file$/)
  assert.equal(roleTag(d, 1), 'started 2 of 31')
  assert.equal(roleTag(d, 2), null)
  assert.equal(decodeState('?' + encodeState({ r: 'pts', ro: 'b' })).ro, 'b')
})
