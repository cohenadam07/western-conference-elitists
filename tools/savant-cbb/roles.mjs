// The Starters or Bench switch on CBB Savant's player lists.
//
//   node --test tools/savant-cbb/roles.mjs        (part of check:savant-cbb)
//
// Who is which is counted again here from the game logs by other code than the build's (scripts/lib/lab-roles.mjs), checked against men
// whose season is known, and then the page's own script is run with the switch on every list.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { gunzipSync } from 'node:zlib'
import { roleSeasons, seasonRoles } from '../../scripts/lib/cbb-roles.mjs'

const ROOT = path.resolve(import.meta.dirname, '../..'), PUB = path.join(ROOT, 'public'), CBB = path.join(PUB, 'cbb')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))))
await import('../../public/savant-cbb.js')
const M = globalThis.SavantCBB, C = M.COL, now = read('index').current, R = Object.fromEntries(roleSeasons(CBB).map((s) => [s, seasonRoles(CBB, s)]))
const idOf = (d, name) => d.players.filter((p) => p[C.name] === name).map((p) => String(p[C.id]))

test('starters and bench: the same split when every log is counted another way', () => {
  for (const s of ['2017-18', now]) {
    const men = {}, r = R[s], d = read('s/' + s)
    for (const f of readdirSync(path.join(CBB, 't', s))) {
      const T = read(`t/${s}/${f.replace('.json.gz', '')}`), named = {}, lines = []
      for (const [k, L] of Object.entries(T.log)) for (const g of L) if (!g[22]) { lines.push([String(T.roster[k][0]), g[0], !!g[21]]); if (g[21]) named[g[0]] = (named[g[0]] || 0) + 1 }
      for (const [id, g, started] of lines) { const m = (men[id] ||= { on: 0, off: 0, dark: 0 }); if (named[g] === 5) m[started ? 'on' : 'off']++; else m.dark++ }
    }
    let seen = 0
    for (const p of d.players) {
      const id = String(p[C.id]), m = men[id], is = r.start[id] ? 'start' : r.bench[id] ? 'bench' : null
      assert.ok(!(r.start[id] && r.bench[id]), 'one or the other')
      if (!m || m.dark || !is) continue
      seen++
      assert.equal(is, m.off > m.on ? 'bench' : 'start', `${s} ${p[C.name]}: ${m.on} starts, ${m.off} off the bench`)
      assert.deepEqual(r[is][id], [m.on, m.on + m.off], p[C.name])
    }
    assert.ok(seen > (s === now ? .97 : .8) * d.players.length, `${s}: only ${seen} of ${d.players.length} checked`)
  }
})

test('this season: every qualified man but a few has a role, and a team starts five', () => {
  const d = read('s/' + now), r = R[now], q = d.players.filter((p) => p[C.qual])
  const none = q.filter((p) => !r.start[p[C.id]] && !r.bench[p[C.id]])
  assert.ok(none.length <= .05 * q.length, `${none.length} of ${q.length} qualified men have no role`)
  const by = {}
  for (const p of q) if (r.start[p[C.id]]) by[p[C.team]] = (by[p[C.team]] || 0) + 1
  const n = Object.values(by)
  assert.ok(Math.max(...n) <= 9 && n.reduce((a, b) => a + b, 0) / n.length > 3.5 && n.reduce((a, b) => a + b, 0) / n.length < 6, 'about five a team')
})

test('known men: sixth men of the year are bench, stars are starters, a season without lineups is not split', () => {
  const is = (s, name) => { const ids = idOf(read('s/' + s), name); assert.equal(ids.length, 1, name); return R[s].start[ids[0]] ? 'start' : R[s].bench[ids[0]] ? 'bench' : null }
  // Big Ten sixth men of the year (Wikipedia): Trevion Williams 4 starts of 37, Payton Sandfort 7 of 33
  assert.equal(is('2021-22', 'Trevion Williams'), 'bench')
  assert.equal(is('2022-23', 'Payton Sandfort'), 'bench')
  assert.equal(is('2022-23', 'Zach Edey'), 'start')
  assert.equal(is('2024-25', 'Cooper Flagg'), 'start')
  for (const s of ['2009-10', '2010-11']) assert.ok(R[s].why && !R[s].start, s)
})

// ---- the page, on a stand-in for the browser that draws nothing ----
const html = readFileSync(path.join(PUB, 'college-basketball-savant.html'), 'utf8')
const code = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).find((s) => s.includes('function render(){'))
const got = new Map(), file = (p) => { if (!got.has(p)) got.set(p, p.startsWith('roles/') ? R[p.slice(6)] : read(p)); return JSON.parse(JSON.stringify(got.get(p))) }
function page(o = {}) {
  const any = () => new Proxy(function () {}, { get: (t, k) => (k === Symbol.toPrimitive ? () => '' : k === 'dataset' || k === 'style' ? (t[k] ||= {}) : k === 'querySelectorAll' ? () => [] : k === 'querySelector' ? any : k === 'closest' ? () => null : /^(children)$/.test(String(k)) ? [] : /^(innerHTML|textContent|value)$/.test(String(k)) ? t['_' + k] || '' : /^(client|offset|scroll)(Top|Left|Width|Height)$/.test(String(k)) ? 390 : k === 'nextSibling' ? null : k === 'classList' ? { add() {}, remove() {}, toggle() {}, contains: () => false } : typeof k === 'string' ? () => null : undefined), set: (t, k, v) => { t['_' + k] = v; return true } })
  const doc = any(), els = {}
  const document = new Proxy({}, { get: (t, k) => (k === 'querySelector' ? (s) => (els[s] ||= any()) : k === 'getElementById' ? (s) => (els['#' + s] ||= any()) : k === 'querySelectorAll' ? () => [] : k === 'createElement' ? any : k === 'addEventListener' ? () => {} : doc) })
  const win = { document, location: { hash: '#none', href: '', origin: '', pathname: '/cbb-savant', search: '' }, navigator: { connection: { saveData: true }, userAgent: '' }, history: { state: null, replaceState() {}, pushState() {} }, addEventListener() {}, innerWidth: 390, innerHeight: 844, scrollY: 0, scrollTo() {}, matchMedia: () => ({ matches: false, addEventListener() {} }), getComputedStyle: () => ({ getPropertyValue: () => '#224466' }), requestAnimationFrame() {}, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, sessionStorage: { getItem: () => null, setItem() {} }, localStorage: { getItem: () => null, setItem() {} }, console, CSS: { escape: String }, URL, URLSearchParams, Intl, Map, Set, Promise, SavantCBB: M, IntersectionObserver: any, ResizeObserver: any, MutationObserver: any,
    fetch: async (u) => { const p = u.replace(/^\/cbb\//, '').replace(/\.json$/, ''); if (o.gone && o.gone.test(p)) return { ok: false, status: 404 }; try { const j = file(p); return { ok: true, status: 200, json: async () => j } } catch { return { ok: false, status: 404 } } } }
  win.window = win; win.self = win; win.globalThis = win
  const put = 'window.T={S:S,vRatings:vRatings,vTop20:vTop20,vLeaders:vLeaders,ready:new Promise(function(ok){window.T0=ok;})};', at = code.lastIndexOf('})();')
  const started = code.indexOf('  render();\n}).catch(', code.indexOf("$('#ver').textContent"))   // the page's own start, once its first files are in
  assert.ok(at > 0 && started > 0 && started < at, 'the page starts the way this test expects')
  vm.runInNewContext(code.slice(0, started) + '  window.T0();return;\n' + code.slice(started, at) + put + code.slice(at), win)
  return win.T
}
const shown = (h) => [...h.matchAll(/started (\d+) of (\d+)</g)].map((m) => [+m[1], +m[2]])
const LISTS = { 'Player ratings': (T) => T.vRatings(), 'Top 20': (T) => T.vTop20(), Leaders: (T) => T.vLeaders() }

test('every list has the switch, and each choice shows only its own men', async () => {
  const T = page(); await T.ready
  for (const [name, draw] of Object.entries(LISTS)) {
    T.S.role = 'all'
    const all = (await draw(T)).html
    assert.match(all, /data-role="all" aria-pressed="true">Everyone<.*data-role="start".*data-role="bench"/, name)
    assert.equal(shown(all).length, 0, `${name}: nothing new on a row until it is picked`)
    for (const k of ['start', 'bench']) {
      T.S.role = k
      const h = (await draw(T)).html, s = shown(h)
      assert.equal(s.length, { 'Player ratings': 50, 'Top 20': 20, Leaders: 100 }[name], `${name}, ${k}`)
      assert.ok(s.every(([a, b]) => (k === 'bench' ? 2 * a < b : 2 * a >= b)), `${name}, ${k}`)
      assert.match(h, k === 'bench' ? /Bench: came off the bench in more games than he started/ : /Starters: started at least half of his games/, name)
    }
  }
})

test('the national rank and the number stay the same with the switch on', async () => {
  const rows = (h) => Object.fromEntries([...h.matchAll(/href="#player-(\d+)\/.*?<span class="rn">([^<]*)<.*?<span class="rv">([^<]*)</gs)].map((m) => [m[1], m[2] + ' ' + m[3]]))
  const T = page(); await T.ready; T.S.rmore = 6000
  const all = rows((await T.vRatings()).html); T.S.role = 'start'
  const a = rows((await T.vRatings()).html); T.S.role = 'bench'
  const b = rows((await T.vRatings()).html), r = R[now]
  for (const [k, v] of [...Object.entries(a), ...Object.entries(b)]) assert.equal(v, all[k])
  const out = Object.keys(all).filter((id) => !a[id] && !b[id])
  assert.ok(out.every((id) => !r.start[id] && !r.bench[id]))
  assert.equal(Object.keys(a).length + Object.keys(b).length + out.length, Object.keys(all).length)
})

test('no lineups, or no file: everyone is shown, and nobody is called bench', async () => {
  const T = page(); await T.ready; T.S.season = '2010-11'; T.S.role = 'bench'
  const h = (await T.vRatings()).html
  assert.match(h, /Starters not on file for 2010-11/); assert.equal(T.S.role, 'all'); assert.ok(/class="rn"/.test(h))
  const G = page({ gone: /^roles\// }); await G.ready; G.S.role = 'bench'
  const g = (await G.vRatings()).html
  assert.ok(!/data-role/.test(g)); assert.ok(/class="rn"/.test(g)); assert.equal(shown(g).length, 0)
})
