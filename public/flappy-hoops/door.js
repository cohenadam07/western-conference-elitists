// The front door, wcehoops.com/hoops, with no connection. The Home Screen icon opens /hoops, a page of the site with the
// game in a frame, and the game's own sw.js can't answer for a page outside its folder. This can (it's registered for
// /hoops alone), and does one thing: when the site can't be reached, it opens a bare page with the same frame in it
// (door.html, saved with the game by sw.js). It saves nothing itself and leaves every other page alone.
const HOME = '/flappy-hoops/';
const WAIT = 3500;
const door = () => caches.match(new URL(HOME + 'door.html', self.location.origin).href);

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', (e) => {
  const q = e.request, u = new URL(q.url);
  if (q.mode !== 'navigate' || q.method !== 'GET' || !/^\/hoops\/?$/.test(u.pathname)) return;
  e.respondWith((async () => {
    const saved = await door();
    if (!saved) return fetch(q);
    if (self.navigator.onLine === false) return saved;
    let timer;
    const slow = new Promise((ok) => { timer = setTimeout(() => ok(null), WAIT); });
    try { const r = await Promise.race([fetch(q), slow]); return r && r.status < 500 ? r : saved; }
    catch { return saved; } finally { clearTimeout(timer); }
  })());
});
