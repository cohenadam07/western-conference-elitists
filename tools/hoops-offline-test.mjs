// tools/hoops-offline-test.mjs — Flappy Hoops with no connection, from the Home Screen icon's page to the account:
// the real game (public/flappy-hoops/), the real accounts and records (api/race.js through tools/race-dev.mjs, with a
// throwaway redis), and a stand-in for /hoops, the site's page with the game in a frame. The connection is really cut:
// the web server stops. Nothing here touches the live site.
//   node tools/hoops-offline-test.mjs [folder for screenshots]
// Needs redis-server on the PATH, and Playwright with Chromium (NODE_PATH="$(npm root -g)" where it's global).
import http from 'node:http'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { createRequire } from 'node:module'
import { fileURLToPath, pathToFileURL } from 'node:url'
const { chromium } = createRequire(import.meta.url)('playwright')

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..'), SHOTS = process.argv[2] || null
const PORT = 8921, API = 8931, ORIGIN = `http://127.0.0.1:${PORT}`
const SIM = await import(pathToFileURL(path.join(ROOT, 'public/flappy-hoops/server/sim.mjs')).href)
let bad = 0; const ok = (c, what) => { console.log(c ? 'PASS' : 'FAIL', what); if (!c) bad++ }

const dev = spawn(process.execPath, [path.join(ROOT, 'tools/race-dev.mjs'), String(API)], { cwd: ROOT, stdio: ['ignore', 'pipe', 'inherit'] })
process.on('exit', () => dev.kill())
await new Promise((go) => dev.stdout.on('data', (d) => { if (String(d).includes('race api on')) go() }))

// the site: /hoops, one other page, the game's folder with the header vercel.json gives door.js, and the race endpoint
const HOOPS = `<!doctype html><title>Flappy Hoops | WCE</title><meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1, viewport-fit=cover"><body data-page="site" style="margin:0"><iframe src="/flappy-hoops/index.html?site=1" style="position:fixed;inset:0;width:100%;height:100%;border:0"></iframe>`
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.woff2': 'font/woff2', '.webmanifest': 'application/manifest+json' }
const doorHeader = JSON.parse(fs.readFileSync(path.join(ROOT, 'vercel.json'), 'utf8')).headers.find((h) => h.source === '/flappy-hoops/door.js')
const net = { eat: 0, eaten: 0 }; let server = null; const socks = new Set()
const up = () => new Promise((go) => {
  server = http.createServer(async (q, r) => {
    const u = new URL(q.url, ORIGIN)
    if (u.pathname.startsWith('/api/race')) {
      let raw = ''; for await (const d of q) raw += d
      const a = await fetch(`http://127.0.0.1:${API}${q.url}`, { method: q.method, headers: { 'content-type': 'application/json' }, ...(q.method === 'POST' ? { body: raw } : {}) }), text = await a.text()
      // the server heard, and did it, but its answer never arrives
      if (net.eat && /acct\.sync/.test(raw)) { net.eat--; net.eaten++; q.socket.destroy(); return }
      r.statusCode = a.status; r.setHeader('content-type', 'application/json'); r.end(text); return
    }
    r.setHeader('cache-control', 'no-store')
    if (u.pathname === '/hoops') { r.setHeader('content-type', 'text/html'); r.end(HOOPS); return }
    if (u.pathname === '/hoops-savant' || u.pathname === '/nba-savant') { r.setHeader('content-type', 'text/html'); r.end('<title>another page</title>hello'); return }
    const f = path.join(ROOT, 'public', u.pathname)
    if (!u.pathname.startsWith('/flappy-hoops/') || !fs.existsSync(f)) { r.statusCode = 404; r.end('no'); return }
    r.setHeader('content-type', TYPES[path.extname(f)] || 'application/octet-stream')
    if (u.pathname === '/flappy-hoops/door.js' && doorHeader) for (const h of doorHeader.headers) r.setHeader(h.key, h.value)
    r.end(fs.readFileSync(f))
  })
  server.on('connection', (s) => { socks.add(s); s.on('close', () => socks.delete(s)) })
  server.listen(PORT, '127.0.0.1', go)
})
const down = () => new Promise((go) => { server.close(go); for (const s of socks) s.destroy() })

const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'fh-live-')), errs = []
const phone = (name) => chromium.launchPersistentContext(path.join(dir, name), { viewport: { width: 844, height: 390 }, deviceScaleFactor: SHOTS ? 2 : 1, hasTouch: true, isMobile: true, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] })
const G = '/flappy-hoops/index.html'
async function icon(ctx) {   // open the game the way its icon does
  const p = await ctx.newPage(); p.on('pageerror', (e) => errs.push(e.message)); await p.goto(ORIGIN + '/hoops', { waitUntil: 'load' })
  let f; for (let i = 0; i < 100 && !(f = p.frames().find((x) => x.url().includes(G))); i++) await p.waitForTimeout(50)
  await f.waitForFunction(() => window.__fh2 && window.__fh2.game.scene, null, { timeout: 60000 }); p.g = f; return p
}
const tix = (p) => p.g.evaluate(() => window.__fh2.wallet.tickets())
const acct = (p) => p.g.evaluate(() => JSON.parse(localStorage.getItem('fh2.acct.v1')))
const synced = (p) => p.g.waitForFunction(() => { const a = JSON.parse(localStorage.getItem('fh2.acct.v1')); return a && !a.out && a.base.tickets === window.__fh2.wallet.tickets() }, null, { timeout: 20000 }).then(() => true, () => false)
const server_ = async () => (await (await fetch(`http://127.0.0.1:${API}/api/race`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ a: 'acct.signin', name: 'Rex Test', pin: '1234' }) })).json()).save
const board = async () => (await (await fetch(`http://127.0.0.1:${API}/api/race?rec=all&fresh=1`)).json())
async function sign(p, create) {
  await p.g.evaluate(() => window.__fh2.account.openAccount()); await p.g.click(`.acct-tab[data-m=${create ? 'create' : 'signin'}]`)
  await p.g.fill('#acctName', 'Rex Test'); await p.g.fill('#acctPin', '1234'); if (create) await p.g.fill('#acctPin2', '1234')
  await p.g.click('#acctGo'); await p.g.waitForFunction(() => window.__fh2.account.signedIn(), null, { timeout: 15000 }); await p.g.evaluate(() => document.getElementById('acctClose').click())
}
// play New York's hole i on the taps given, through the game's own loop, to the card
async function sink(p, i, inputs) {
  await p.g.evaluate(([i]) => { document.getElementById('title').classList.add('hidden'); window.__fh2.setCourse('newyork'); window.__fh2.startHole(i) }, [i])
  await p.g.waitForFunction((i) => { const s = window.__fh2.game.scene; return s.mode === 'play' && s.hole === window.__fh2.COURSE.holes[i] && s.s }, i)
  await p.g.evaluate((q) => { window.__fh2.game.scene.qaInputs = q.map((x) => [...x]) }, inputs)
  await p.g.waitForFunction(() => !document.getElementById('card').classList.contains('hidden'), null, { timeout: 40000 })
}
const shot = async (p, n) => { if (SHOTS) await p.screenshot({ path: path.join(SHOTS, n + '.png') }) }
const HOLE = await (async () => { const c = SIM.CITIES.find((x) => x.id === 'newyork'); return c.holes[0] })(), LINE = SIM.LINES[HOLE]

try {
  await up()
  let ctx = await phone('a'), p = await icon(ctx)
  await sign(p, true)
  await p.g.evaluate(() => window.__fh2.wallet.earn(100)); ok(await synced(p) && (await server_()).wallet.tickets === 100, 'signed in online: 100 tickets reach the account')
  await p.g.waitForFunction(() => localStorage.getItem('fh2.offline.saved'), null, { timeout: 60000 })
  const scopes = await p.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).map((r) => new URL(r.scope).pathname).sort())
  ok(JSON.stringify(scopes) === '["/flappy-hoops/","/hoops"]', 'saved; it looks after /flappy-hoops/ and /hoops only: ' + scopes.join(' '))
  { const q = await ctx.newPage(); for (const u of ['/nba-savant', '/hoops-savant']) { await q.goto(ORIGIN + u); ok(await q.title() === 'another page', `${u} is untouched`) } await q.close() }

  // the connection goes, the app is closed and opened again from its icon
  await ctx.close(); await down(); ctx = await phone('a'); await ctx.setOffline(true); p = await icon(ctx)
  ok(await p.evaluate(() => document.body.dataset.page !== 'site') && await tix(p) === 100, 'no connection: the icon opens the game, signed in, with its tickets')
  await p.waitForTimeout(1500); await shot(p, 'live-offline-title')
  await p.g.evaluate(() => document.getElementById('tRace').click()); await p.waitForTimeout(700)
  ok(/needs a connection/.test(await p.g.textContent('#raceCard')), 'Race friends: ' + (await p.g.textContent('#raceCard')).replace(/\s+/g, ' ').trim().slice(0, 150)); await shot(p, 'live-offline-race')
  await p.g.evaluate(() => [...document.querySelectorAll('#raceCard [data-act=close]')].pop().click())
  await sink(p, 0, LINE.inputs)
  await p.waitForTimeout(3200); ok(/saved here/.test(await p.g.textContent('#cdRec')), 'a record run offline: the card says it’s saved and goes in later'); await shot(p, 'live-offline-record')
  await p.g.evaluate(() => { window.__fh2.wallet.buy('ball', 'none'); window.__fh2.wallet.earn(50) })
  const T1 = await tix(p); ok(T1 > 150, `tickets earned offline: ${T1 - 100}`)
  await p.g.evaluate(async () => { window.__fh2.account.openAccount(); document.getElementById('acctOut').click(); document.getElementById('acctOut').click(); await new Promise((r) => setTimeout(r, 500)) })
  ok(await p.g.evaluate(() => window.__fh2.account.signedIn()) && await tix(p) === T1, 'signing out offline is refused, and nothing is lost')
  await p.g.evaluate(() => document.getElementById('acctClose').click())
  await ctx.close()

  // a second device plays online meanwhile
  await up(); const ctx2 = await phone('b'); let p2 = await icon(ctx2); await sign(p2, false)
  await p2.g.evaluate(() => window.__fh2.wallet.earn(30)); ok(await synced(p2) && await tix(p2) === 130, 'another device, online meanwhile: 100 + 30')

  // back online, and the first two answers are lost on the way: the server did it, the phone never heard
  net.eat = 2; ctx = await phone('a'); p = await icon(ctx)
  await p.g.waitForFunction(() => true); for (let i = 0; i < 60 && net.eaten < 2; i++) await p.waitForTimeout(500)
  await p.g.evaluate(() => window.__fh2.wallet.earn(7))
  const want = T1 + 30 + 7; const s1 = await synced(p), sv = await server_()
  ok(net.eaten === 2 && s1 && await tix(p) === want && sv.wallet.tickets === want, `two answers lost, then it gets through: ${want} tickets on the phone and in the account (${await tix(p)}, ${sv.wallet.tickets}), nothing lost, nothing twice`)
  ok(sv.wallet.earned === want, `and lifetime earned agrees (${sv.wallet.earned})`)
  ok(sv.bests[HOLE] && sv.bests[HOLE].flaps === LINE.flaps, `the hole sunk offline is in the account (${sv.bests[HOLE]?.flaps} flaps)`)
  let R; for (let i = 0; i < 40; i++) { R = await board(); if (R.records[HOLE + '|f']) break; await p.waitForTimeout(500) }
  const e = R.records[HOLE + '|f']; ok(e && e.n === 'Rex Test' && e.f === LINE.flaps && e.k === LINE.step, `the offline record went in by itself, checked by the server’s own replay (${e?.f} flaps, ${e?.k} steps)`)
  await p.waitForTimeout(500); ok(await p.g.evaluate(() => JSON.parse(localStorage.getItem('fh2.rec.pending') || '[]').length) === 0, 'and nothing is left waiting')
  await p2.close(); p2 = await icon(ctx2); await p2.waitForTimeout(3000); ok(await tix(p2) === want, `the other device sees the same ${want}`); await ctx2.close()

  // signed out by the server (a PIN reset), then back into the same account: not counted all over again
  await p.g.evaluate(() => { const a = JSON.parse(localStorage.getItem('fh2.acct.v1')); a.t = 'x'.repeat(32); localStorage.setItem('fh2.acct.v1', JSON.stringify(a)) })
  await p.close(); p = await icon(ctx); await p.g.waitForFunction(() => !window.__fh2.account.signedIn(), null, { timeout: 15000 })
  await p.g.evaluate(() => window.__fh2.wallet.earn(5)); await sign(p, false); await p.waitForTimeout(1500)
  ok(await synced(p) && await tix(p) === want + 5 && (await server_()).wallet.tickets === want + 5, `signed out by the server and back in: ${want + 5}, not double`)
  ok(errs.length === 0, `no errors on the page${errs.length ? ': ' + errs.slice(0, 3).join(' | ') : ''}`)
  await ctx.close()
} catch (e) { bad++; console.log('FAIL', e.message.split('\n').slice(0, 2).join(' ')) } finally { if (server?.listening) await down(); fs.rmSync(dir, { recursive: true, force: true }) }
console.log(bad ? `${bad} failed` : 'all passed'); process.exit(bad ? 1 : 0)
