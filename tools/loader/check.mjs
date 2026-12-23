// The site's loader: public/wce-load.js (LOADING.md), its file sizes, and every page that uses it.
//
//   node --test tools/loader/check.mjs        (npm run check:loader)
//
// 1. The number is real: it follows the bytes, never falls, never reaches 100 early, and there is no
//    number at all when a file's size is not known. A failed download ends instead of hanging.
// 2. The page gets the same answer it would get from fetch.
// 3. Every page that shows <wce-loading> loads the script first, and asks only for skeletons that exist.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import vm from 'node:vm'
import { fileURLToPath } from 'node:url'
import { gzipSync } from 'node:zlib'
import { loadSizes, sizeOf, writeSizes } from '../../scripts/lib/load-sizes.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const read = (f) => readFileSync(path.join(ROOT, f), 'utf8')
const CODE = read('public/wce-load.js')

// Just enough browser for the counting; the drawing is checked by eye in a real one.
function browser(sizes, answer) {
  const w = {
    location: { href: 'https://wcehoops.com/nba-savant', origin: 'https://wcehoops.com', pathname: '/nba-savant', search: '', hash: '' },
    document: { createElement: () => ({}), head: { appendChild() {} }, body: { appendChild() {} }, querySelectorAll: () => [] },
    customElements: { define() {} }, HTMLElement: class {}, URL, Response, ReadableStream, Promise, console,
    setTimeout: (f, ms) => { const t = setTimeout(f, Math.min(ms, 50)); return t }, clearTimeout,
    requestAnimationFrame: (f) => setTimeout(f, 0), fetch: async (u, o) => answer(u, o),
  }
  w.window = w
  vm.runInNewContext(CODE.replace("'__WCE_SIZES__'", JSON.stringify(sizes)), w)
  return w
}
// A download handed over one piece at a time, so the test can look between pieces.
function pieces(text, n, headers = {}, status = 200) {
  const bytes = new TextEncoder().encode(text), size = Math.ceil(bytes.length / n)
  let i = 0, give
  const body = new ReadableStream({ pull: (c) => new Promise((ok) => { give = () => { if (i >= bytes.length) c.close(); else { c.enqueue(bytes.slice(i, i + size)); i += size } ok() } }) }, { highWaterMark: 0 })
  return { response: new Response(body, { status, headers }), step: async () => { for (let k = 0; k < 20 && !give; k++) await tick(); const g = give; give = null; g?.(); await tick(); await tick() } }
}
const tick = () => new Promise((r) => setTimeout(r, 2))
const DOC = JSON.stringify({ a: Array.from({ length: 2000 }, (_, i) => i) })

test('the number follows the bytes, never falls, and stops short of 100 until the file is read', async () => {
  const p = pieces(DOC, 10, { 'content-encoding': 'gzip', 'content-length': '900' })
  const w = browser({ 'savant-data.json': DOC.length }, () => p.response)
  const wait = w.wceLoad.fetch('savant-data.json').then((r) => r.json())
  const seen = []
  for (let i = 0; i < 9; i++) { await p.step(); seen.push(w.wceLoad.state().p) }
  assert.ok(seen.every((x, i) => i === 0 || x >= seen[i - 1]), `fell: ${seen}`)
  assert.ok(Math.abs(seen[4] - 0.92 * 0.5) < 0.12, `half the bytes should read near half: ${seen[4]}`)
  assert.ok(seen.at(-1) < 0.95)
  for (let i = 0; i < 4; i++) await p.step()
  assert.deepEqual(await wait, JSON.parse(DOC), 'the page gets what fetch would have given it')
  assert.equal(w.wceLoad.state(), null, 'and the job is over')
})

test('no size, no number', async () => {
  const p = pieces(DOC, 4)
  const w = browser({}, () => p.response)
  const wait = w.wceLoad.fetch('/api/thing').then((r) => r.json())
  await p.step()
  assert.equal(w.wceLoad.state().blind, true)
  for (let i = 0; i < 6; i++) await p.step()
  await wait
})

test('a plain file uses its own length; a packed one the folder’s ratio', async () => {
  for (const [headers, sizes] of [[{ 'content-length': String(DOC.length) }, {}], [{ 'content-length': String(DOC.length / 4), 'content-encoding': 'gzip' }, { 'gms/g/*': [99, 4] }]]) {
    const p = pieces(DOC, 2, headers), w = browser(sizes, () => p.response)
    const wait = w.wceLoad.fetch('/gms/g/x.json').then((r) => r.json())
    await p.step()
    assert.ok(Math.abs(w.wceLoad.state().p - 0.46) < 0.05, `${JSON.stringify(headers)}: ${w.wceLoad.state().p}`)
    for (let i = 0; i < 4; i++) await p.step()
    await wait
  }
})

test('a download that fails ends the job and the page still hears about it', async () => {
  const w = browser({}, (u) => { if (u === 'gone') throw new Error('offline'); return new Response('no', { status: 404 }) })
  await assert.rejects(w.wceLoad.fetch('gone'), /offline/)
  assert.equal((await w.wceLoad.fetch('missing.json')).status, 404)
  assert.equal(w.wceLoad.state(), null)
})

test('a planned chain is one climb, by name and by *', async () => {
  const w = browser({ 'cbb/index.json': 1000, 'cbb/s/*': [9000, 5] }, () => new Response('{}'))
  w.wceLoad.plan(['/cbb/index.json', '/cbb/s/*'])
  await (await w.wceLoad.fetch('/cbb/index.json')).json()
  assert.ok(w.wceLoad.state().p < 0.15, 'the index is a tenth of the work')
  await (await w.wceLoad.fetch('/cbb/s/2026-27.json')).json()
  assert.equal(w.wceLoad.state(), null)
  w.wceLoad.plan(['/cbb/never.json'])
  w.wceLoad.ready()
  assert.equal(w.wceLoad.state(), null, 'ready() forgets a planned file nobody asked for')
})

test('the build measures files as they ship and writes them in once', () => {
  const dist = mkdtempSync(path.join(os.tmpdir(), 'load-sizes-'))
  try {
    mkdirSync(path.join(dist, 'gms/g'), { recursive: true })
    writeFileSync(path.join(dist, 'savant-data.json.gz'), gzipSync(DOC))
    writeFileSync(path.join(dist, 'gms/index.json'), DOC)
    for (const f of ['a', 'b']) writeFileSync(path.join(dist, `gms/g/${f}.json.gz`), gzipSync(DOC))
    writeFileSync(path.join(dist, 'wce-load.js'), CODE)
    assert.equal(sizeOf(path.join(dist, 'savant-data.json.gz')).raw, DOC.length)
    const s = loadSizes(dist)
    assert.equal(s['savant-data.json'], DOC.length)
    assert.equal(s['gms/index.json'], DOC.length)
    assert.equal(s['gms/g/*'][0], DOC.length)
    writeSizes(dist)
    assert.ok(!readFileSync(path.join(dist, 'wce-load.js'), 'utf8').includes('__WCE_SIZES__'))
    assert.throws(() => writeSizes(dist), /exactly once/)
  } finally { rmSync(dist, { recursive: true, force: true }) }
})

const walk = (dir) => readdirSync(path.join(ROOT, dir), { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(`${dir}/${e.name}`) : [`${dir}/${e.name}`]))
const PAGES = readdirSync(path.join(ROOT, 'public')).filter((f) => f.endsWith('.html')).map((f) => `public/${f}`)
const users = [...PAGES, 'index.html'].filter((f) => read(f).includes('<wce-loading') || f === 'index.html')

test('every Savant page uses the loader, and loads it before anything that needs it', () => {
  for (const f of PAGES.filter((x) => x.endsWith('savant.html'))) assert.ok(users.includes(f), `${f} has no <wce-loading>`)
  for (const f of users) {
    const html = read(f), at = html.indexOf('<script src="/wce-load.js"></script>')
    assert.ok(at > 0, `${f}: no plain <script src="/wce-load.js"></script>`)
    const first = html.indexOf('<wce-loading')
    assert.ok(first < 0 || at < first, `${f}: the tag comes before the script`)
  }
})

test('every skeleton asked for exists', () => {
  const parts = new Set(browser({}, () => null).wceLoad.parts)
  const files = [...PAGES, ...readdirSync(path.join(ROOT, 'public')).filter((f) => /^savant-.*\.js$/.test(f)).map((f) => `public/${f}`), ...walk('src').filter((f) => /\.jsx$/.test(f))]
  let n = 0
  for (const f of files) for (const m of read(f).matchAll(/<(?:wce-loading|Loading)\b[^>]*?\skind="([a-z*\d ]+)"/g)) {
    for (const w of m[1].split(' ')) assert.ok(parts.has(w.replace(/\*\d$/, '')), `${f}: no skeleton called ${w}`)
    n++
  }
  assert.ok(n > 30, `only ${n} found: did the tags change shape?`)
})
