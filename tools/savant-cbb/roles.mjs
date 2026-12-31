// The Starters or Bench menu on CBB Savant's player lists.
//
//   node --test tools/savant-cbb/roles.mjs        (part of check:savant-cbb)
//
// Who is which is counted again here from the game logs by other code than the build's (scripts/lib/lab-roles.mjs), checked against men
// whose season is known, and then the page's own script is run with the menu on every list.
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

test('best games: starters and bench are the whole list cut in two, by that night', () => {
  const D = read('next/best-games'), K = Object.fromEntries(D.cols.map((c, i) => [c, i])), key = (r) => r[K.gid] + '|' + r[K.player_id]
  const check = (whole, start, bench, name, lost) => {
    const s = new Set(start.map(key)), b = new Set(bench.map(key))
    assert.ok([...s].every((k) => !b.has(k)), name)
    assert.ok(whole.filter((r) => !s.has(key(r)) && !b.has(key(r))).length <= lost, `${name}: games in neither`)
    const floor = Math.min(start.at(-1)[K.score], bench.at(-1)[K.score])
    for (const r of [...start, ...bench]) if (r[K.score] > whole.at(-1)[K.score]) assert.ok(whole.some((w) => key(w) === key(r)), `${name}: ${r[K.player]} is missing from the whole list`)
    assert.ok(floor > 0)
  }
  for (const k of ['season', 'week']) check(D[k], D.roles.start[k], D.roles.bench[k], k, 5)
  // by the logs: the men in the bench list did not start that night, and five others did
  for (const [s, L] of [[now, D.roles], ['2023-24', read('next/best-games-of-2023-24').roles]]) for (const [role, rows] of [['start', L.start.season || L.start.all], ['bench', L.bench.season || L.bench.all]]) for (const r of rows.slice(0, 15)) {
    const T = read(`t/${s}/${r[K.team_id]}`), men = Object.entries(T.log).flatMap(([k, G]) => G.filter((g) => String(g[0]) === String(r[K.gid]) && g[21]).map(() => String(T.roster[k][0])))
    assert.equal(men.length, 5, r[K.player])
    assert.equal(men.includes(String(r[K.player_id])), role === 'start', `${r[K.player]}, ${r[K.date]}`)
  }
  // Reed Sheppard had 32 off the bench at Mississippi State on Feb 27, 2024 (AP)
  const rs = read('next/best-games-of-2023-24').roles.bench.all.find((r) => r[K.player] === 'Reed Sheppard' && r[K.date] === '2024-02-27')
  assert.equal(rs && rs[K.pts], 32)
  for (const s of ['2009-10', '2010-11']) assert.equal(read('next/best-games-of-' + s).roles, undefined, s)
})

// ---- the page, on a stand-in for the browser that draws nothing ----
const html = readFileSync(path.join(PUB, 'college-basketball-savant.html'), 'utf8')
const code = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).find((s) => s.includes('function render(){'))
const got = new Map(), file = (p) => { if (!got.has(p)) got.set(p, p.startsWith('roles/') ? R[p.slice(6)] : read(p)); return JSON.parse(JSON.stringify(got.get(p))) }
function page(o = {}) {
  const any = () => new Proxy(function () {}, { get: (t, k) => (k === Symbol.toPrimitive ? () => '' : k === 'dataset' || k === 'style' ? (t[k] ||= {}) : k === 'querySelectorAll' ? () => [] : /^(querySelector|closest)$/.test(String(k)) ? () => null : /^(children)$/.test(String(k)) ? [] : /^(innerHTML|textContent|value)$/.test(String(k)) ? t['_' + k] || '' : /^(client|offset|scroll)(Top|Left|Width|Height)$/.test(String(k)) ? 390 : k === 'nextSibling' ? null : k === 'classList' ? { add() {}, remove() {}, toggle() {}, contains: () => false } : typeof k === 'string' ? () => null : undefined), set: (t, k, v) => { t['_' + k] = v; return true } })
  const doc = any(), els = {}
  const document = new Proxy({}, { get: (t, k) => (k === 'querySelector' ? (s) => (els[s] ||= any()) : k === 'getElementById' ? (s) => (els['#' + s] ||= any()) : k === 'querySelectorAll' ? () => [] : k === 'createElement' ? any : k === 'addEventListener' ? () => {} : doc) })
  const win = { document, location: { hash: '#none', href: '', origin: '', pathname: '/cbb-savant', search: '' }, navigator: { connection: { saveData: true }, userAgent: '' }, history: { state: null, replaceState() {}, pushState() {} }, addEventListener() {}, innerWidth: 390, innerHeight: 844, scrollY: 0, scrollTo() {}, matchMedia: () => ({ matches: false, addEventListener() {} }), getComputedStyle: () => ({ getPropertyValue: () => '#224466' }), requestAnimationFrame() {}, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0, clearInterval() {}, sessionStorage: { getItem: () => null, setItem() {} }, localStorage: { getItem: () => null, setItem() {} }, console, CSS: { escape: String }, URL, URLSearchParams, Intl, Map, Set, Promise, SavantCBB: M, IntersectionObserver: any, ResizeObserver: any, MutationObserver: any,
    fetch: async (u) => { const p = u.replace(/^\/cbb\//, '').replace(/\.json$/, ''); if (o.gone && o.gone.test(p)) return { ok: false, status: 404 }; try { const j = file(p); return { ok: true, status: 200, json: async () => j } } catch { return { ok: false, status: 404 } } } }
  win.window = win; win.self = win; win.globalThis = win
  const put = 'window.T={S:S,vRatings:vRatings,vSeasons:vSeasons,vAllSavant:vAllSavant,vLeaders:vLeaders,vGames:vGames,vPros:vPros,vRisers:vRisers,ready:new Promise(function(ok){window.T0=ok;})};', at = code.lastIndexOf('})();')
  const started = code.indexOf('  render();\n}).catch(', code.indexOf("$('#ver').textContent"))   // the page's own start, once its first files are in
  assert.ok(at > 0 && started > 0 && started < at, 'the page starts the way this test expects')
  vm.runInNewContext(code.slice(0, started) + '  window.T0();return;\n' + code.slice(started, at) + put + code.slice(at), win)
  return win.T
}
const ids = (h) => [...h.matchAll(/(?:href="#player-|data-place="\d+"[^>]*>.*?#player-)(\d+)/gs)].map((m) => m[1])
const LISTS = {
  'Player ratings': (T) => T.vRatings(), 'Savant value': (T) => T.vSeasons(), 'Savant value by position': (T) => T.vSeasons('position'), 'All-Savant': (T) => T.vAllSavant(), 'Stat leaderboard': (T) => T.vLeaders('pts'), 'NBA chances': (T) => T.vPros(),
  'Risers, steals': (T) => { T.S.kview = 'fresh'; T.S.rfresh = 'steals'; return T.vRisers() }, 'Risers, top recruits': (T) => { T.S.kview = 'fresh'; T.S.rfresh = 'top'; return T.vRisers() }, 'Risers, most improved': (T) => { T.S.kview = 'improved'; return T.vRisers() }, 'Risers, shooters': (T) => { T.S.kview = 'shots'; return T.vRisers() },
}
const shown = (h) => [...h.matchAll(/ · <span class="nw">started (\d+) of (\d+)/g)].map((m) => [+m[1], +m[2]])

test('every list has the menu, and each choice shows only its own men', async () => {
  const T = page(); await T.ready
  for (const [name, draw] of Object.entries(LISTS)) {
    T.S.rrole = 'all'
    const all = (await draw(T)).html
    assert.match(all, /<select class="sel" id="rrole"><option value="all" selected>Starters and bench<\/option><option value="start">Starters<\/option><option value="bench">Bench<\/option>/, name)
    assert.equal(shown(all).length, 0, `${name}: nothing new on a row until it is picked`)
    for (const k of ['start', 'bench']) {
      T.S.rrole = k
      const h = (await draw(T)).html, s = shown(h)
      assert.ok(s.length > 0, `${name}, ${k}: nobody`)
      assert.ok(s.every(([a, b]) => (k === 'bench' ? 2 * a < b : 2 * a >= b)), `${name}, ${k}`)
      const row = (h.match(/<li><(a|details)|class="ast-card"|class="lst poy"/g) || []).length
      if (!/All-Savant/.test(name)) assert.equal(s.length, row, `${name}, ${k}: a row without his starts`)
      assert.match(h, k === 'bench' ? /Bench: came off the bench in more games than he started/ : /Starters: started at least half of his games/, name)
      assert.equal(T.S.rrole, k, 'the pick stays on')
    }
  }
})

test('the national rank and the number stay the same with the menu on', async () => {
  const T = page(); await T.ready; T.S.rmore = 6000
  const rows = (h) => Object.fromEntries([...h.matchAll(/data-place="(\d+)".*?<span class="rn">([^<]*)<.*?<span class="rv">([^<]*)</gs)].map((m) => [m[1], m[2] + ' ' + m[3]]))
  const all = rows((await T.vRatings()).html); T.S.rrole = 'start'; T.S.rmore = 6000
  const a = rows((await T.vRatings()).html); T.S.rrole = 'bench'
  const b = rows((await T.vRatings()).html), d = read('s/' + now), r = R[now]
  for (const [k, v] of [...Object.entries(a), ...Object.entries(b)]) assert.equal(v, all[k])
  const out = Object.keys(all).filter((i) => !a[i] && !b[i]).map((i) => d.players[i][C.id])
  assert.ok(out.every((id) => !r.start[id] && !r.bench[id]))
  assert.equal(Object.keys(a).length + Object.keys(b).length + out.length, Object.keys(all).length)
})

test('All-Savant: a bench team, and a Bench Player of the Year', async () => {
  const T = page(); await T.ready; T.S.rrole = 'bench'
  const h = (await T.vAllSavant()).html
  assert.match(h, /All-Savant Bench 1st team/); assert.match(h, /Bench Player of the Year/)
  T.S.rcls = 'Fr'; assert.match((await T.vAllSavant()).html, /All-Savant Freshman Bench 1st team/)
})

test('best games: the choice is that night', async () => {
  const T = page(), D = read('next/best-games'); await T.ready
  for (const [view, year, k] of [['season', now, 'season'], ['week', now, 'week'], ['season', 'all', 'all'], ['march', 'all', 'march']]) for (const role of ['start', 'bench']) {
    Object.assign(T.S, { gview: view, gyear: year, rrole: role, rmore: 100 })
    const h = (await T.vGames()).html, want = D.roles[role][k].map((r) => String(r[3]))
    assert.deepEqual(ids(h).slice(0, want.length), want, `${view} ${year} ${role}`)
    assert.match(h, role === 'bench' ? /Only games he came off the bench/ : /Only games he started/)
  }
  Object.assign(T.S, { gview: 'season', gyear: '2009-10', rrole: 'bench' })
  const h = (await T.vGames()).html
  assert.match(h, /Starters not on file/); assert.equal(T.S.rrole, 'all'); assert.ok(ids(h).length >= 30)
})

test('no lineups, or no file: everyone is shown, and nobody is called bench', async () => {
  const T = page(); await T.ready; T.S.season = '2010-11'; T.S.rrole = 'bench'
  const h = (await T.vSeasons()).html
  assert.match(h, /Starters not on file/); assert.equal(T.S.rrole, 'all'); assert.ok(ids(h).length || /data-place/.test(h))
  const G = page({ gone: /^roles\// }); await G.ready; G.S.rrole = 'bench'
  const g = (await G.vRatings()).html
  assert.ok(!/id="rrole"/.test(g)); assert.ok(/data-place/.test(g)); assert.equal(shown(g).length, 0)
})
