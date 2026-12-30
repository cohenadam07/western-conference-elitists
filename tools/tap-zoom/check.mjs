// Tapping a text box must not zoom the page in on an iPhone (B632, Dec 30 2026).
//
//   node --test tools/tap-zoom/check.mjs        (npm run check:tap-zoom)
//
// An iPhone zooms in on a box whose letters are under 16px, and never zooms back out. public/wce-nav.js
// stops that for the whole site (noTapZoom), so a page is safe if it loads that file. This holds:
// 1. What it does in each kind of browser, the pinch included.
// 2. Every page we ship loads it, or has no box under 16px.
// 3. No page turns the pinch off for everyone (the games aside).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const read = (f) => readFileSync(path.join(ROOT, f), 'utf8')
const NAV = read('public/wce-nav.js')

const IOS = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) '
const UA = {
  safari: IOS + 'Version/26.1 Mobile/15E148 Safari/604.1',
  chromeIos: IOS + 'CriOS/143.0.7499.92 Mobile/15E148 Safari/604.1',
  instagram: IOS + 'Mobile/15E148 Instagram 410.0.0.1 (iPhone17,1; iOS 26_1)',
  x: IOS + 'Version/26.1 Mobile/15E148 Safari/604.1 Twitter for iPhone/11.50',
  ipad: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/26.1 Safari/605.1.15',
  android: 'Mozilla/5.0 (Linux; Android 16; Pixel 10) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36',
}

// Runs the shipped file the way a page does, with just enough browser for this one job.
function open(ua, { touch = 5, viewport = 'width=device-width, initial-scale=1', size = '13px' } = {}) {
  const meta = { content: viewport }, heard = {}
  const box = {
    style: { fontSize: '', setProperty(k, v) { assert.equal(k, 'font-size'); this.fontSize = v } },
    on: {}, addEventListener(k, f) { this.on[k] = f }, closest: (s) => (s === 'label' ? null : box),
  }
  const w = {
    navigator: { userAgent: ua, maxTouchPoints: touch },
    document: { querySelector: (s) => (s === 'meta[name="viewport"]' ? meta : null), addEventListener: (k, f) => { heard[k] = f } },
    customElements: { get: () => undefined, define() {} }, HTMLElement: class {},
    getComputedStyle: (e) => ({ fontSize: e.style.fontSize || size }),
  }
  w.window = w
  vm.runInNewContext(NAV, w)
  return { meta, box, tap: () => heard.mousedown?.({ composedPath: () => [box] }), leave: () => box.on.blur?.() }
}

test('Safari on an iPhone or iPad is told not to zoom, and no letter changes size', () => {
  for (const k of ['safari', 'ipad']) {
    const p = open(UA[k])
    assert.equal(p.meta.content, 'width=device-width, initial-scale=1, maximum-scale=1', k)
    p.tap()
    assert.equal(p.box.style.fontSize, '', k)
  }
  const once = 'width=device-width,initial-scale=1,maximum-scale=1'
  assert.equal(open(UA.safari, { viewport: once }).meta.content, once, 'said once is enough')
})

test("another app's browser keeps the pinch: only the tapped box goes to 16px, and goes back after", () => {
  for (const k of ['chromeIos', 'instagram', 'x']) {
    const p = open(UA[k])
    assert.doesNotMatch(p.meta.content, /maximum-scale/, k)
    p.tap(); p.tap()
    assert.equal(p.box.style.fontSize, '16px', k)
    p.leave()
    assert.equal(p.box.style.fontSize, '', k)
    const big = open(UA[k], { size: '19px' })
    big.tap()
    assert.equal(big.box.style.fontSize, '', 'a box already big enough is left alone')
  }
})

test('Android and computers are left alone', () => {
  for (const [ua, touch] of [[UA.android, 5], [UA.ipad, 0]]) {
    const p = open(ua, { touch })
    assert.doesNotMatch(p.meta.content, /maximum-scale/)
    p.tap()
    assert.equal(p.box.style.fontSize, '')
  }
})

// ── Every page we ship ──────────────────────────────────────────────────────────────────────
const html = (d) => readdirSync(path.join(ROOT, d)).filter((f) => f.endsWith('.html')).map((f) => path.join(d, f))
const PAGES = ['index.html', ...html('public')].filter((f) => !path.basename(f).startsWith('google'))
const BOX = /<(?:textarea|select)\b|<input\b(?![^>]*type=["']?(?:checkbox|radio|range|hidden|submit|button)\b)/i
const LOADS = /<script[^>]+src="\/wce-nav\.js"/

test('every page with a text box loads the ribbon file, or its boxes are 16px on a phone', () => {
  assert.ok(PAGES.length > 14, `found only ${PAGES.length} pages`)
  const bad = PAGES.filter((f) => {
    const s = read(f)
    return !LOADS.test(s) && BOX.test(s) && !/@media \(pointer: ?coarse\) ?\{[^}]*input ?\{ ?font-size: ?16px/.test(s)
  })
  assert.deepEqual(bad, [])
  assert.match(read('index.html'), LOADS, 'the React pages')
  assert.match(read('scripts/lib/player-pages.mjs'), /<script defer src=\/wce-nav\.js>/, 'the player pages')
  assert.match(read('pipeline/basketball/gm/page/assemble.py'), /wce-nav\.js/, 'GM Savant is rebuilt with it')
  assert.match(read('api/scouting.js'), /@media \(pointer:coarse\)\{input\{font-size:16px\}\}/, 'the private sign-in page')
})

test('no page turns the pinch off for everyone', () => {
  for (const f of PAGES) {
    const v = read(f).match(/<meta[^>]+name="viewport"[^>]*>/)?.[0]
    assert.ok(v, `${f} has no viewport line`)
    assert.doesNotMatch(v, /maximum-scale|user-scalable/, f)
  }
})
