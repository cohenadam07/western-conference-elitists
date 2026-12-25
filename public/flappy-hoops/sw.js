// Flappy Hoops with no connection: this keeps the whole game on the phone, and hands it over when the network can't.
// The build fills in the four values below (tools/offline.mjs) and writes this next to the game as sw.js.
//
// What it touches: the game's own folder (HOME) and nothing else. Not the rest of wcehoops.com, and never /api/, so
// accounts, records and races always talk to the real server or fail honestly.
//
// The page itself always comes from the network when there is one, so an update shows the moment you open the game, as it
// did before. The saved copy is only for when the network is missing, broken, or too slow to wait for. A new version is
// saved whole, every file checked against its fingerprint, before it replaces the old one: a download cut off half way
// leaves the last good copy in place and carries on from there next time.
const HOME = '/flappy-hoops/';           // '/flappy-hoops/'
const BUILD = '103dff287812';      // changes whenever any file does
const FILES = {
 "app/icon-180.png": "sha256-ayFzzZONvdIMkkuC8LUGD2dARTAxWcNXsQ1vFM3IOvg=",
 "app/icon-192.png": "sha256-CTP+W+zub/n0Yg7Qrt3SO4G4jKjzEWncymvWdHsE2vI=",
 "app/icon-512.png": "sha256-7Pe5G7j0JbGdHpkSWjK2lhQtxli0C2yU7LyUq9ASQ2c=",
 "app/icon-maskable-512.png": "sha256-Zqmnclvbzy6tILz2MhKi+GWk6qXACTNUrWBPUp7yzb4=",
 "app/manifest.webmanifest": "sha256-GyCgvNXeYByQO0WRvWfcwVrZxzfzhbmFRZs+EV2px0s=",
 "assets/college3d-CM1eGtQp.js": "sha256-QCrOYYHbpSTr8qoJuQn92kRoRpBhGMwNn+cYtGY3ZDM=",
 "assets/fredoka-latin-DM6njrJ3.woff2": "sha256-mdbHjgQ3ENT4PtkHFneXmLewTraQ9z4K0OjzLR8OmMI=",
 "assets/ibm-plex-mono-latin-500-normal-DCk7SIos.woff2": "sha256-bmGDRDNcxDb/0l3rpPTLWmDKbDpIMuZ/I2ykOSL3Tuo=",
 "assets/ibm-plex-mono-latin-600-normal-BIgdCK9e.woff2": "sha256-zsuPC8WLmWqCi8CiPigU5KzsM/D1Ma31ZcAkjiQgYeE=",
 "assets/index-B-pwhc3M.js": "sha256-aB+Yszom448+1ZcwqItrhloEUXf4ong4eEDmDJ9V85s=",
 "assets/index-OLnx6nuP.css": "sha256-JK9cBYeOEE2AmczDjp7B1YowvPmd6WHfE+HQiPmX+fw=",
 "assets/kit3d-CdeAK6Xe.js": "sha256-XmThEITBX9O8shzhpYTVrQjOspiGIwXZNP96yRhvycw=",
 "assets/roadtrip3d-caf4vJOY.js": "sha256-CE4LVt2kfGSNc2WHfF0oFXJJ5Pv+Jaxh5HX6faOvTQk=",
 "door.html": "sha256-A4HEKEtkE4ah8Eg3mi+7FZRX/X0lu5YUFE7ScCslY48=",
 "index.html": "sha256-Kht7aMA+hriJHSx9VyCSIzQgoELWvHgELc0O3F7qrCg="
};           // { 'assets/index-abc.js': 'sha256-…' }: everything the game can ask for
const PAGE = 'index.html';
const WAIT = 3500;                    // how long a page may take to answer before the saved copy opens instead (ms)

const PREFIX = 'fh-offline:' + HOME + ':', CACHE = PREFIX + BUILD, LOG = PREFIX + 'log';
const SUM = 'x-fh-sum';
const url = (f) => new URL(HOME + f, self.location.origin).href;

async function tell(m) { for (const c of await self.clients.matchAll({ includeUncontrolled: true, type: 'window' })) if (new URL(c.url).pathname.startsWith(HOME)) c.postMessage({ fh: 1, build: BUILD, ...m }); }

/* ------------------------------------------------------------------ saving a version */

async function getFile(f, sum, older) {
  // the same file as in a version already saved (Phaser and three.js hardly ever change): no download
  for (const c of older) { const r = await c.match(url(f)); if (r && r.headers.get(SUM) === sum) return r; }
  // (the browser refuses the answer if its fingerprint is wrong, so an error page or half a file is never saved. The page
  // carries its build's name instead of a fingerprint, since a host may add a tag of its own to it.)
  // The page has only just downloaded most of these itself, so take the browser's own copy first: saving is then done in a
  // moment, before anyone has closed the game again. The fingerprint says whether that copy is the right one.
  const ask = (cache) => fetch(url(f), { cache, credentials: 'same-origin', ...(f === PAGE ? {} : { integrity: sum }) });
  let r = f === PAGE ? null : await ask('force-cache').catch(() => null);
  if (!r || !r.ok) r = await ask('no-cache');
  if (!r.ok) throw new Error(`${f}: ${r.status}`);
  const body = await r.arrayBuffer();
  if (f === PAGE && !new TextDecoder().decode(body).includes(`name="fh-build" content="${BUILD}"`)) throw new Error('the page is from another build');
  return new Response(body, { headers: { 'content-type': r.headers.get('content-type') || 'application/octet-stream', [SUM]: sum } });
}

async function saveAll() {
  const names = (await caches.keys()).filter((k) => k.startsWith(PREFIX) && k !== CACHE && k !== LOG);
  const older = await Promise.all(names.map((k) => caches.open(k)));
  const mine = await caches.open(CACHE), todo = Object.entries(FILES);
  let done = 0; const total = todo.length;
  const worker = async () => {
    for (let q; (q = todo.shift());) {
      const [f, sum] = q, had = await mine.match(url(f));          // (left by a download that was cut off)
      if (!had || had.headers.get(SUM) !== sum) await mine.put(url(f), await getFile(f, sum, older));
      await tell({ t: 'saving', done: ++done, total });
    }
  };
  await Promise.all([worker(), worker(), worker()]);
}

self.addEventListener('install', (e) => e.waitUntil((async () => {
  try { await saveAll(); } catch (err) { await tell({ t: 'failed', why: String(err && err.message || err).slice(0, 120) }); throw err; }
  await self.skipWaiting();                                         // (it only serves the page when the network can't, so it's safe to start now)
})()));

self.addEventListener('activate', (e) => e.waitUntil((async () => {
  // keep this version and the one before it (a game still open from before may yet ask for a piece of it), drop the rest
  const log = await caches.open(LOG), was = await log.match(url('log')), kept = was ? await was.json() : [];
  const keep = [BUILD, ...kept.filter((b) => b !== BUILD)].slice(0, 2);
  await log.put(url('log'), new Response(JSON.stringify(keep)));
  for (const k of await caches.keys()) if (k.startsWith(PREFIX) && k !== LOG && !keep.includes(k.slice(PREFIX.length))) await caches.delete(k);
  await self.clients.claim();
  await tell({ t: 'ready' });
})()));

// "What have you got?" Look before answering: a phone short of space can throw saved files away. If any are gone, fetch them.
self.addEventListener('message', (e) => {
  if (!(e.data && e.data.fh && e.data.t === 'build' && e.source)) return;
  e.waitUntil((async () => {
    const mine = await caches.open(CACHE), has = new Set((await mine.keys()).map((q) => q.url));
    try { if (Object.keys(FILES).some((f) => !has.has(url(f)))) await saveAll(); e.source.postMessage({ fh: 1, t: 'have', build: BUILD }); }
    catch (err) { e.source.postMessage({ fh: 1, t: 'failed', gone: true, build: BUILD, why: String(err && err.message || err).slice(0, 120) }); }
  })());
});

/* ------------------------------------------------------------------ handing it over */

const savedPage = async () => (await caches.open(CACHE)).match(url(PAGE));

async function page(req) {
  const saved = await savedPage();
  if (!saved) return fetch(req);
  // (saved=1: from door.html, which only opens when the site has already failed to answer. No second wait.)
  if (self.navigator.onLine === false || new URL(req.url).searchParams.has('saved')) return saved;
  let timer;
  const slow = new Promise((ok) => { timer = setTimeout(() => ok(null), WAIT); });
  try {
    const r = await Promise.race([fetch(req), slow]);
    return r && r.status < 500 ? r : saved;                         // (a page that says "are you a person?" or "moved" is a real answer: pass it on)
  } catch { return saved; } finally { clearTimeout(timer); }
}

async function file(req, f) {
  const hit = FILES[f] && await (await caches.open(CACHE)).match(url(f));
  if (hit) return hit;
  try {
    const r = await fetch(req);
    if (r.ok) return r;
    return (await before(f)) || r;
  } catch (err) { const b = await before(f); if (b) return b; throw err; }
}
// a piece of the version before this one, for a game that was already open when the update came
async function before(f) {
  for (const k of await caches.keys()) if (k.startsWith(PREFIX) && k !== LOG && k !== CACHE) { const r = await (await caches.open(k)).match(url(f)); if (r) return r; }
  return null;
}

self.addEventListener('fetch', (e) => {
  const q = e.request, u = new URL(q.url);
  if (q.method !== 'GET' || u.origin !== self.location.origin || !u.pathname.startsWith(HOME)) return;
  const f = u.pathname.slice(HOME.length);
  if (q.mode === 'navigate') { if (f === '' || f === PAGE) e.respondWith(page(q)); return; }
  if (FILES[f] || f.startsWith('assets/')) e.respondWith(file(q, f));
});
