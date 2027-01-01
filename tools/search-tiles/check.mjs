/* Every Savant's search results stay inside their tile, and the tile stays on the screen, on a phone.
   Adam, Jan 1, 2027: "Slight bug here with the top right where the name goes off the tile". Measured in a real Chrome, which GitHub's machines have:
   each page in a frame as wide as a phone, with names typed into its own search boxes.
     node --test tools/search-tiles/check.mjs        (CHROME_PATH if Chrome is somewhere else) */
import test from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import { createServer } from 'node:http'
import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, rmSync, statSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const CHROME = [process.env.CHROME_PATH, '/usr/bin/google-chrome', '/opt/pw-browsers/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find((f) => f && existsSync(f))
const WIDTHS = [320, 360, 390, 430]
/* [page, its search boxes as input>list, a name to open from the first box before the ones after it are on the screen] */
const PAGES = [
  ['college-basketball-savant', ['q>res']], ['college-basketball-coaching-savant', ['q>results']], ['college-football-savant', ['q>res']],
  ['basketball-savant', ['homeq>homeResults', 'q>results'], 'williams'], ['football-savant', ['homeq>homeResults', 'q>results'], 'williams'],
  ['ufc-savant', ['homeq>homeResults', 'q>results'], 'williams'], ['draft-savant', ['homeq>homeResults', 'q>results'], 'williams'],
  ['basketball-coaching-savant', ['q>results']], ['coaching-savant', ['homeq>homeResults', 'q>results'], 'john'], ['gm-savant', ['homeq>homeRes', 'q>res'], 'john'],
  ['international-savant', ['fq>fres']],
]
const ASKS = ['van', 'mc', 'john', 'williams', 'jackson', 'smith', 'gilgeous', 'christ', 'north', 'saint', 'de ', 'hollinger', 'car', 'rich', 'bill']

/* runs in the page */
function measure (job) {
  const wait = (ms) => new Promise((ok) => setTimeout(ok, ms))
  const until = async (f, ms) => { for (const t = Date.now(); Date.now() - t < ms; await wait(100)) { try { const x = f(); if (x) return x } catch (e) { /* not there yet */ } } return null }
  const one = async (w) => {
    const f = document.createElement('iframe'); f.style.cssText = 'border:0;height:844px;width:' + w + 'px'; f.src = '/' + job.page + '.html'; document.body.appendChild(f)
    const d = () => f.contentDocument, at = (id) => d().getElementById(id), out = { w, boxes: {}, off: [] }
    const type = (q, v) => { q.value = v; q.dispatchEvent(new (d().defaultView.Event)('input', { bubbles: true })) }
    const rows = (list) => list.hidden ? [] : [...list.querySelectorAll('.res,a')].filter((x) => x.getBoundingClientRect().height)
    for (const [k, box] of job.boxes.entries()) {
      const [qi, li] = box.split('>')
      if (k && job.open) {   // open somebody: the box in the page's own header shows then
        type(at('homeq'), job.open); const r = await until(() => rows(at(job.boxes[0].split('>')[1]))[0], 5000)
        if (r) for (const e of ['mousedown', 'mouseup', 'click']) r.dispatchEvent(new (d().defaultView.MouseEvent)(e, { bubbles: true, cancelable: true }))
      }
      if (!await until(() => at(qi).getBoundingClientRect().width > 40, 30000)) { out.off.push(box + ': the box is not on the page'); continue }
      let n = 0
      await until(() => { type(at(qi), 'john'); return rows(at(li)).length }, 30000)   // its names have loaded
      for (const ask of job.asks) {
        type(at(qi), ask); await wait(job.slow || 30); const list = at(li), T = list.getBoundingClientRect(), seen = new Set()
        if (!list.hidden && T.width && (T.left < 0 || T.right > w)) out.off.push(box + ': the tile runs from ' + Math.round(T.left) + ' to ' + Math.round(T.right))
        for (const a of rows(list)) {
          n++; const g = d().createRange(), text = a.textContent.replace(/\s+/g, ' ').trim(), bad = (why) => { if (!seen.has(why)) { seen.add(why); out.off.push(ask + ', ' + text + ': ' + why) } }
          g.selectNodeContents(a); if (g.getBoundingClientRect().right > T.right) bad('runs off the tile')
          for (const e of a.querySelectorAll('*')) if (e.scrollWidth > e.clientWidth + 1 && e.clientWidth && d().defaultView.getComputedStyle(e).overflowX === 'hidden' && e.textContent.trim().length > 3) bad('cut off')
        }
      }
      type(at(qi), ''); out.boxes[box] = n
    }
    f.remove(); return out
  }
  return Promise.all(job.widths.map(one))
}

const jobs = PAGES.map(([page, boxes, open]) => ({ page, boxes, open, asks: ASKS, widths: WIDTHS }))
let srv, chrome, dir
const results = new Map(), waiting = new Map()
const result = (page) => results.has(page) ? Promise.resolve(results.get(page)) : new Promise((ok, no) => { waiting.set(page, ok); setTimeout(() => no(new Error('no answer from the page in 3 minutes')), 180000).unref() })

test.before(async () => {
  if (!CHROME) return
  const harness = `<!doctype html><body><script>${measure};(async function(){for(const j of ${JSON.stringify(jobs)}){let r;try{r=await measure(j)}catch(e){r=[{w:0,boxes:{},off:[String(e)]}]}await fetch('/done?'+j.page,{method:'POST',body:JSON.stringify(r)})}})()</script>`
  const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' }
  srv = createServer((q, r) => {
    const [p, query] = decodeURIComponent(q.url).split('?')
    if (p === '/harness') { r.setHeader('content-type', 'text/html'); return r.end(harness) }
    if (p === '/done') { let b = ''; q.on('data', (x) => { b += x }); return q.on('end', () => { r.end(); const v = JSON.parse(b); results.set(query, v); waiting.get(query)?.(v) }) }
    const f = path.join(ROOT, 'public', p), gz = !existsSync(f) && existsSync(f + '.gz')
    if (!path.extname(p) || (!gz && !existsSync(f)) || (!gz && statSync(f).isDirectory())) { r.statusCode = 404; return r.end() }
    if (gz) r.setHeader('content-encoding', 'gzip')
    r.setHeader('content-type', types[path.extname(p)] || 'application/octet-stream')
    r.end(readFileSync(gz ? f + '.gz' : f))
  })
  await new Promise((ok) => srv.listen(0, '127.0.0.1', ok))
  dir = mkdtempSync(path.join(tmpdir(), 'search-tiles-'))
  chrome = spawn(CHROME, ['--headless=new', '--hide-scrollbars', '--no-sandbox', '--disable-gpu', '--no-first-run', '--window-size=1000,1000', '--user-data-dir=' + dir,
    '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', `http://127.0.0.1:${srv.address().port}/harness`], { stdio: 'ignore' })
})
test.after(async () => {
  if (!chrome) return
  const over = new Promise((ok) => chrome.once('exit', ok)); chrome.kill(); await over; srv.closeAllConnections(); srv.close()
  try { rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }) } catch { /* Chrome's last writes: the machine's temporary folder is cleared anyway */ }
})

for (const { page, boxes } of jobs) {
  test(`${page}: every search result is whole, inside its tile, on a phone`, { skip: !CHROME && !process.env.CI ? 'no Chrome on this machine' : false, timeout: 200000 }, async () => {
    assert.ok(CHROME, 'this test needs Chrome')
    for (const x of await result(page)) {
      assert.deepEqual(x.off.slice(0, 12), [], `${page} at ${x.w} wide`)
      for (const b of boxes) assert.ok(x.boxes[b] >= 20, `${page} at ${x.w}: ${b} answered with ${x.boxes[b]} results`)
    }
  })
}
