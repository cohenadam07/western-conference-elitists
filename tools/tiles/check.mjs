// npm run check:tiles
//
// The homepage tiles each show one true, current fact (scripts/lib/tile-data.mjs). This checks
// every fact against the file its tool reads, so a tile can never say something its tool does
// not, and that the homepage draws a fact on each tile that has one.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { gather, ufc } from '../../scripts/lib/tile-data.mjs'
import { buildSavantApi } from '../../scripts/lib/savant-api.mjs'
import { readAllSavantSlots, readValueModel } from '../../scripts/lib/savant-value.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUB = path.join(ROOT, 'public')
const json = (rel) => {
  const b = readFileSync(path.join(PUB, rel))
  return JSON.parse(rel.endsWith('.gz') ? zlib.gunzipSync(b) : b)
}
const warnings = []
const tiles = gather(ROOT, (m) => warnings.push(m))
const KEYS = ['nba', 'nfl', 'ufc', 'cbb', 'cfb', 'nbac', 'cbbc', 'nflc', 'gm', 'draft', 'news', 'intl']

test('every tile that should have a fact has one, read without a warning', () => {
  assert.deepEqual(warnings, [])
  assert.deepEqual(Object.keys(tiles).sort(), [...KEYS].sort())
  for (const [k, f] of Object.entries(tiles)) {
    assert.ok(f.label && !/undefined|null|NaN/.test(JSON.stringify(f.rows || f.text)), `${k}: an empty or broken value`)
    if (f.rows) {
      assert.ok(f.rows.length >= 3 && f.rows.length <= 5, `${k}: ${f.rows.length} rows`)
      for (const r of f.rows) assert.ok(r.name && r.show, `${k}: a row without a name or a number`)
    } else assert.ok(f.text, `${k}: neither rows nor text`)
  }
})

test('NBA Savant: the tile is the page\'s own All-Savant 1st Team, with the page\'s values', () => {
  const cur = json('savant-current.json')
  const out = buildSavantApi({ data: cur, html: readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8'), valueModel: readValueModel(PUB), allSavantSlots: readAllSavantSlots(PUB) })
  const s = out.seasons[cur.seasons[0]]
  const by = new Map(s.players.map((p) => [p.id, p]))
  const want = s.all_savant[0].map((id) => [by.get(id).name, by.get(id).sv[0]]).sort((a, b) => b[1] - a[1])
  assert.deepEqual(tiles.nba.rows.map((r) => [r.name, r.value]), want)
  assert.equal(tiles.nba.through, cur.through)
})

test('NBA GM Savant: the page\'s Active board at its default blend, top three, and this season\'s graded moves', () => {
  const idx = json('gms/index.json.gz')
  const want = idx.boards.active.slice().sort((a, b) => b.blended - a.blended).slice(0, 3)
  assert.deepEqual(tiles.gm.rows.map((r) => [r.name, r.value]), want.map((r) => [r.name, r.blended]))
  // the stored blend is the page's own score at the default (p = 50: points + lambda x expected titles added)
  for (const r of want) assert.ok(Math.abs(r.gva + idx.meta.titles.lambda * r.titles_added - r.blended) < 0.5, `${r.name}: blended`)
  assert.equal(tiles.gm.through, idx.meta.through)
  const season = tiles.gm.sub.match(/in (\d{4}-\d{2})$/)[1]
  assert.equal(tiles.gm.sub, `${json(`gms/data/gm_decisions/${season}.json.gz`).rows.length.toLocaleString('en-US')} moves graded in ${season}`)
})

test('NFL Savant: the three highest Savant values among qualified players', () => {
  const d = json('football-savant-current.json')
  const q = d.data[d.seasons[0]].players.filter((p) => p.qualified && Number.isFinite(p.m?.sav)).sort((a, b) => b.m.sav - a.m.sav)
  assert.deepEqual(tiles.nfl.rows.map((r) => r.name), q.slice(0, 3).map((p) => p.name))
  assert.ok(q.slice(3).every((p) => p.m.sav <= tiles.nfl.rows[2].value))
})

test('CFB Savant: seeds one to four of the playoff field, by school name and record', () => {
  const season = json('cfb/index.json.gz').current
  const p = json(`cfb/playoff/${season}.json.gz`)
  assert.deepEqual(tiles.cfb.rows.map((r) => r.show), p.field.slice(0, 4).map((f) => `${f.w}-${f.l}`))
  assert.deepEqual(p.field.slice(0, 4).map((f) => f.seed), [1, 2, 3, 4])
  assert.equal(tiles.cfb.label.includes('if the season ended today'), !p.final)
})

test('CBB Savant shows the season being played, not the one the page still opens on', () => {
  const idx = json('cbb/index.json.gz')
  assert.equal(tiles.cbb.season, idx.current)
  // the five men worked out here again from the season's table, not by the page's allAmericans: rating less its recruiting part, less
  // the average at his position, times what his season counts for (doc.full, checked against every game by tools/savant-cbb/top20.mjs).
  // The page counts in tenths, from averages in hundredths, and men level on that go by id: on Dec 30, 2026 Keyshawn Hall and Roman Domon
  // were both 73.2 for the last seat
  const d = json(`cbb/s/${idx.current}.json.gz`), S = d.samples, P = d.players
  const men = P.map((p, i) => {
    const r = d.values.prtg.r[i], n = S.poss_g[i]
    return r == null || n == null ? null : { id: String(p[0]), name: p[1], pos: p[3], q: p[11], n, rate: r - (d.rparts.recruiting[i] || 0), full: d.full.poss[i] }
  }).filter(Boolean)
  const zero = Object.fromEntries(['Guard', 'Wing', 'Forward', 'Center'].map((k) => { const L = men.filter((m) => m.pos === k); return [k, Math.round(100 * L.reduce((a, m) => a + m.rate * m.n, 0) / L.reduce((a, m) => a + m.n, 0)) / 100] }))
  const best = men.filter((m) => m.q && m.pos).map((m) => ({ ...m, v: Math.round((m.rate - zero[m.pos]) * m.full / 10) / 10 })).sort((a, b) => b.v - a.v || (a.id < b.id ? -1 : 1))
  const five = [...best.filter((m) => m.pos === 'Guard').slice(0, 2), ...best.filter((m) => m.pos === 'Wing' || m.pos === 'Forward').slice(0, 2), best.find((m) => m.pos === 'Center')]
  assert.deepEqual(new Set(tiles.cbb.rows.map((r) => r.name)), new Set(five.map((m) => m.name)))
  for (const m of five) assert.ok(Math.abs(tiles.cbb.rows.find((r) => r.name === m.name).value - m.v) < 0.05, m.name)
  assert.match(tiles.cbb.label, /^All-Savant 1st Team/)
})

test('the coaching tiles print the top of a Leaders board as the page prints it', () => {
  const b = json('bcs/index.json').leaders.find((x) => x.id === 'season_w_talent')
  assert.deepEqual(tiles.nbac.rows.map((r) => r.name), b.rows.slice(0, 3).map((r) => r.name))
  const c = json('cbcs/index.json.gz').leaders.find((x) => x.id === 'cur_w_roster')
  assert.deepEqual(tiles.cbbc.rows.map((r) => r.name), c.rows.slice(0, 3).map((r) => r.name))
  const d = json('coaching-savant-current.json')
  const best = Math.max(...Object.values(d.coaches).map((x) => x.seasons.find((s) => s.season === d.season)?.waa ?? -Infinity))
  assert.equal(tiles.nflc.rows[0].value, best)
})

test('the homepage draws a fact on each of those tiles, sorted under six headers', () => {
  const jsx = readFileSync(path.join(ROOT, 'src/components/Gateway.jsx'), 'utf8')
  for (const k of [...KEYS, 'analysis']) assert.equal(jsx.split(`<Live k="${k}" />`).length - 1, 1, `the ${k} tile should draw its fact once`)
  const heads = [...jsx.matchAll(/<h2 className="gh g-[a-z]+"><span>([^<]+)<\/span>/g)].map((m) => m[1])
  assert.deepEqual(heads, ['NBA', 'NFL', 'College', 'UFC', 'Games', 'Read'])
  assert.equal(jsx.split('<a className="card ').length - 1, 18, 'a tile went missing') // 18 with International Savant (Dec 2, 2026)
})

test('UFC: a card already fought is never the next card (B353)', () => {
  const cards = json('ufc-savant-data.json').upcoming.cards
  const at = (iso) => ufc(ROOT, new Date(iso))
  const first = cards[0].date
  assert.equal(at(`${first}T17:00:00Z`).date, first, 'on the day, it is still next')
  const night = new Date(Date.parse(`${first}T12:00:00Z`) + 86400000).toISOString().slice(0, 10)
  assert.equal(at(`${night}T03:00:00Z`).date, first, 'and that night, 3am UTC')
  const next = cards.find((c) => c.date > first)
  assert.equal(at(`${night}T17:00:00Z`)?.date, next?.date, 'the day after, it is the one after it')
  assert.equal(at('2099-01-01T12:00:00Z'), null, 'none left: no fact, never an old one')
})

test('International Savant: the first registry league\'s top teams, as its front file and team table state them', () => {
  const idx = json('intl/index.json.gz')
  const lg = idx.leagues[0]
  const f = json('intl/front.json.gz').leagues[lg.key]
  assert.equal(tiles.intl.season, f.season)
  assert.equal(tiles.intl.season, lg.seasons[0].season, 'the tile is not on the league\'s latest season')
  assert.deepEqual(tiles.intl.rows.map((r) => r.value), f.top_teams.slice(0, 4).map((t) => t[1]))
  const t = json(`intl/${lg.key}/${f.season}/teams.json.gz`).teams
  assert.deepEqual(tiles.intl.rows.map((r) => r.value), t.slice(0, 4).map((x) => x.net), 'the order is the team table\'s')
})

test('every fact with a season is about the season being played', () => {
  const current = {
    nba: json('savant-current.json').seasons[0],
    nfl: json('football-savant-current.json').seasons[0],
    cbb: json('cbb/index.json.gz').current,
    cfb: json('cfb/index.json.gz').current,
    nbac: json('bcs/index.json').meta.current,
    cbbc: json('cbcs/index.json.gz').meta.current,
  }
  for (const [k, season] of Object.entries(current)) assert.equal(String(tiles[k].season), String(season), `the ${k} tile is not on the current season`)
  assert.ok(tiles.nflc.label.includes(String(json('coaching-savant-current.json').season)))
  for (const [k, f] of Object.entries(tiles)) assert.ok(!/career|all-time/i.test(`${f.label} ${f.sub || ''}`), `the ${k} tile shows a career number`)
})
