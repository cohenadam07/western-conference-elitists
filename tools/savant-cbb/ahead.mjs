// Check that a tap on another tab of the row on screen never waits: CBB Savant loads the rest of a row ahead (page-src/05u-ahead.js), and
// the build makes a player's Career tab small (scripts/lib/cbb-careers.mjs).
//
//   node --test tools/savant-cbb/ahead.mjs        (part of check:savant-cbb)
//
// The page's own script runs here on a stand-in for the browser that draws nothing. Every file it asks for is written down: first with the
// loading ahead turned off, to see what each tab needs, then with it on.
import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { gunzipSync } from 'node:zlib'
import { careers } from '../../scripts/lib/cbb-careers.mjs'
import { seasonRoles } from '../../scripts/lib/cbb-roles.mjs'

const ROOT = path.resolve(import.meta.dirname, '../..'), PUB = path.join(ROOT, 'public'), CBB = path.join(PUB, 'cbb')
const html = readFileSync(path.join(PUB, 'college-basketball-savant.html'), 'utf8')
const code = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).find((s) => s.includes('function render(){'))
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))))
const current = read('index').current
const M = globalThis.SavantCBB

const parsed = new Map()
const getJson = (u) => { if (!parsed.has(u)) parsed.set(u, readFileSync(path.join(PUB, u + '.gz'))); return JSON.parse(gunzipSync(parsed.get(u))) }
// An element that answers every question with something harmless.
function stub(over = {}) {
  const t = Object.assign(function () {}, { dataset: {}, style: {}, children: [], innerHTML: '', textContent: '', value: '', nextSibling: null }, over)
  return new Proxy(t, {
    get(o, k) {
      if (k in over || k in { dataset: 1, style: 1, children: 1, innerHTML: 1, textContent: 1, value: 1, nextSibling: 1 }) return o[k]
      if (k === 'classList') return { add() {}, remove() {}, toggle() {}, contains: () => false }
      if (k === 'querySelectorAll') return () => []
      if (k === 'querySelector' || k === 'closest') return () => null
      if (k === 'getBoundingClientRect') return () => ({ top: 0, left: 0, bottom: 0, right: 0, width: 0, height: 0 })
      if (k === Symbol.toPrimitive) return () => ''
      if (/^client|^offset|^scroll(Top|Left|Width|Height)/.test(String(k))) return 390
      return typeof k === 'string' && /^(add|remove|set|get|insert|append|focus|blur|click|scroll|replace|dispatch|observe|has|toggle|matches|contains)/.test(k) ? () => null : null
    },
  })
}
// The page, open at an address. o.save: the phone asks to save data, which turns loading ahead off. o.gone: files that answer 404.
async function open(hash, o = {}) {
  const asked = [], on = {}, els = {}, el = (id) => (els[id] ||= stub()), later = []
  const listen = (k, f) => (on[k] ||= []).push(f)
  const doc = stub({ documentElement: stub(), body: stub(), head: stub(), activeElement: stub(), addEventListener: listen, querySelector: (s) => (/^#[\w-]+$/.test(s) ? el(s) : null), getElementById: (i) => el('#' + i), querySelectorAll: () => [], createElement: () => stub() })
  els['#acall'] = stub({ clientWidth: 0 })   // the one chart drawn on a canvas: no width, nothing to draw
  const location = { hash, href: 'https://x/cbb-savant' + hash, origin: 'https://x', pathname: '/cbb-savant', search: '' }
  const fetch = async (u) => {
    asked.push(u.replace(/^\/cbb\//, ''))
    const f = path.join(PUB, u + '.gz')
    if ((o.gone && o.gone.test(u)) || !existsSync(f)) { if (o.files && o.files[u]) return { ok: true, json: async () => JSON.parse(JSON.stringify(o.files[u])) }; return { ok: false, status: 404 } }
    return { ok: true, status: 200, json: async () => getJson(u) }
  }
  const errors = [], win = { document: doc, location, fetch, navigator: { connection: { saveData: !!o.save }, clipboard: {}, userAgent: '' }, history: { state: null, replaceState() {}, pushState() {} }, addEventListener: listen, innerWidth: 390, innerHeight: 844, scrollY: 0, scrollTo() {}, matchMedia: () => ({ matches: false, addEventListener() {} }), getComputedStyle: () => ({ getPropertyValue: () => '#224466' }), requestAnimationFrame: (f) => setTimeout(f, 0), setTimeout: (f, ms) => { if (ms >= 300) { const h = setTimeout(f, 5); later.push(h); return h } return setTimeout(f, 0) }, clearTimeout, setInterval: () => 0, clearInterval() {}, sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} }, localStorage: { getItem: () => null, setItem() {}, removeItem() {} }, console: { ...console, error: (e) => errors.push(e) }, CSS: { escape: String }, URL, URLSearchParams, Intl, Map, Set, Promise, SavantCBB: M, IntersectionObserver: function () { return stub() }, ResizeObserver: function () { return stub() }, MutationObserver: function () { return stub() } }
  win.window = win; win.self = win; win.globalThis = win
  vm.runInNewContext(code, win)
  const settle = async () => { for (let n = -1, same = 0; same < 6;) { await new Promise((r) => setTimeout(r, 15)); if (asked.length === n && !/wce-loading/.test(el('#view').innerHTML)) same++; else { same = 0; n = asked.length } } }
  await settle()
  win.navigator.connection.saveData = true   // from here on, only what a tap itself asks for
  return { asked: asked.slice(), errors, view: () => el('#view').innerHTML, go: async (h) => { asked.length = 0; location.hash = h; for (const f of on.hashchange || []) f({}); await settle(); return asked.slice() } }
}
const tabs = (view) => { const row = /<nav class="lsw[^>]*>(.*?)<\/nav>/s.exec(view); return row ? [...row[1].matchAll(/href="(#[^"]+)"/g)].map((m) => m[1]) : [] }

const season = read(`s/${current}`), team = read(`teams/${current}`).teams.filter((t) => t.net != null).sort((a, b) => b.net - a.net)[0].id
const vet = (() => { for (const p of season.players) if (p[M.COL.team] === team) { const c = read('p/' + String(p[0]).slice(-2))[p[0]]; if (c && c.r.length > 2) return p[0] } return null })()
const shard = String(vet).slice(-2), CAREERS = careers(CBB), files = { [`/cbb/career/${shard}.json`]: CAREERS[shard], [`/cbb/roles/${current}.json`]: seasonRoles(CBB, current) }
const ROWS = { leaders: '#ratings', teams: '#teams', predictions: '#predictions', 'a team': `#team-${team}/${current}`, 'a player': `#player-${vet}/${current}` }

for (const [name, first] of Object.entries(ROWS)) {
  test(`${name}: with any tab open, every other tab of the row is already in memory`, { timeout: 240000 }, async () => {
    const list = tabs((await open(first, { save: true, files })).view())
    assert.ok(list.length > 1, name + ' has a row of tabs')
    for (const start of list) {
      const p = await open(start, { files })
      assert.deepEqual(p.errors, [], start)
      for (const h of list) if (h !== start) assert.deepEqual(await p.go(h), [], `from ${start}, a tap on ${h} had to load`)
      assert.deepEqual(p.errors, [], start)
    }
  })
}

test('Big games: its own switches are in memory too', { timeout: 60000 }, async () => {
  const p = await open('#predictions/big-games', { files })
  for (const h of ['wild', 'comebacks', 'lead']) assert.deepEqual(await p.go('#predictions/big-games/' + h), [], h)
})

test('nothing is loaded ahead for a reader who asked to save data', { timeout: 60000 }, async () => {
  const p = await open(ROWS['a team'], { save: true, files }), seen = new Set(p.asked)
  assert.ok(!seen.has('next/roster.json') && !seen.has('next/matchups.json'))
  assert.ok((await p.go(`#team-${team}/${current}/build`)).includes('next/roster.json'))
})

test('a row never brings in another whole season for a player', { timeout: 60000 }, async () => {
  const p = await open(ROWS['a player'], { files })
  assert.deepEqual(p.asked.filter((f) => /^s\//.test(f)), [`s/${current}.json`])
  assert.ok(p.asked.includes(`career/${shard}.json`))
})

test('Career tab: the small file and the whole seasons draw the same page', { timeout: 60000 }, async () => {
  const h = `${ROWS['a player']}/career`, small = await open(h, { files }), whole = await open(h, { gone: /\/career\// })
  assert.ok(whole.asked.filter((f) => /^s\//.test(f)).length > 2, 'without the small file it reads the seasons')
  assert.equal(small.view(), whole.view())
  assert.match(small.view(), /How good he’s been/)
})

test('Career lines: made for every man with two seasons, from the same numbers the season files hold', () => {
  const men = Object.values(CAREERS).flatMap((s) => Object.entries(s.men)), d = M.withSeasonValue(season), at = new Map(d.players.map((p, i) => [String(p[0]), i]))
  assert.ok(men.length > 15000, men.length + ' men'); assert.ok(men.every(([, by]) => Object.keys(by).length > 1))
  const T = M.topSeasons(d, Infinity).rows, top = T.find((r) => CAREERS[String(d.players[r.i][0]).slice(-2)]?.men[d.players[r.i][0]]?.[current]), id = String(d.players[top.i][0]), l = CAREERS[id.slice(-2)].men[id][current]
  assert.equal(l[3], top.rank); assert.equal(l[0], d.values.prtg.r[at.get(id)]); assert.equal(l[2], d.values.value.r[at.get(id)])
  /* second way to the rating's place: count the men above him among those the ranking keeps */
  const up = d.players.filter((_, i) => M.rated(d, i, 'prtg') && d.values.prtg.r[i] > l[0]).length
  assert.equal(l[1], up + 1)
  const MADE = new Function('return ' + html.slice(html.indexOf('var MADE=[') + 9, html.indexOf('];', html.indexOf('var MADE=[')) + 1))()
  assert.deepEqual([...M.PARTS], MADE.map((m) => m[0]), 'the parts are in the order the page names them')
})
