/* WCE loader: the one progress meter and set of skeletons every page on wcehoops.com shares.
 *
 * The meter is a Savant percentile bar. It fills from blue to red as the data arrives, the WCE
 * badge rides the end of it, and the word above climbs a ladder to "Elite". The skeleton under it
 * is the shape of the page that is coming, and its ghost bars fill with the same real number.
 *
 * TO USE IT (LOADING.md has the longer version)
 *   1. In <head>, before the page's own scripts, not deferred:   <script src="/wce-load.js"></script>
 *   2. Download data with wceLoad.fetch(url, options) where the page used fetch(). Same answer, but
 *      the bytes are counted, so the bar shows real progress. Write it so the page still works if
 *      this file did not arrive:   (window.wceLoad ? wceLoad.fetch : fetch)(url)
 *   3. Put this wherever a reader waits, and replace it with the content when it is ready:
 *        <wce-loading kind="head bars*3" label="Loading the season">Loading…</wce-loading>
 *      kind   the skeleton, top to bottom: words from PARTS below; "*3" sets three columns
 *      label  the small line beside the meter. Say what is loading.
 *      size   "sm" for one panel inside a page that is already up
 *      plain  the skeleton alone, where another meter is already on the screen
 *      panel  the tag sits on a card, not on the page's ground (NFL pages: dark type, not white)
 *      The text inside the tag shows only if this file did not load.
 *   4. For a whole page's first load, use <wce-loading boot ...> and call wceLoad.ready() after the
 *      first render, or wceLoad.fail('message') if the data could not load. Add `cover` to hide the
 *      page's own empty markup until then, and `for="deep"` or `for="home"` to show it only when
 *      the address does or doesn't open something (a player, a team, a tab).
 *
 *   5. For a jump inside a page (tapping a name loads his file): var off = wceLoad.cover(kind, label);
 *      then off() when he is on the screen. Nothing shows if he arrives within an eighth of a second.
 *
 * WHERE THE NUMBER COMES FROM. The files are gzipped, so the browser knows the packed size but
 * hands over unpacked bytes. The build writes each big file's unpacked size into SIZES below
 * (scripts/lib/load-sizes.mjs); without it the packed size times a typical ratio is used. If neither
 * is known there is no percentage: the bar sweeps instead. A number is never made up. The last
 * 8% is the browser reading the file, which cannot be measured; the bar eases through it.
 *
 * Movement is transforms only, so the badge keeps hopping while a 70 MB file is being read, when
 * the page's own scripts are frozen. Styles live in a shadow root, like the ribbon (wce-nav.js).
 */
;(function () {
  'use strict'
  if (window.wceLoad || !window.customElements) return

  var SIZES = '__WCE_SIZES__'               // {path: bytes, 'dir/*': [bytes, ratio]}, written at build
  if (typeof SIZES === 'string') SIZES = {}

  // ── What each page looks like ────────────────────────────────────────────────────────────
  // skin: the colours and type (SKINS). ladder: the words the meter climbs.
  var LADDER = {
    site: ['Bench', 'Rotation', 'Starter', 'All-Star', 'Elite'],
    nba: ['Two-way', 'Rotation', 'Starter', 'All-Star', 'Elite'],
    media: ['Sound check', 'Opening act', 'Guest', 'Co-host', 'Elite'],
    gm: ['Intern', 'Scout', 'Assistant GM', 'GM', 'Elite'],
    coach: ['Film room', 'Assistant', 'Head coach', 'Coach of the Year', 'Elite'],
    college: ['Walk-on', 'Rotation', 'Starter', 'All-American', 'Elite'],
    intl: ['Academy', 'Rotation', 'Starter', 'All-League', 'Elite'],
    draft: ['Undrafted', 'Second round', 'First round', 'Lottery', 'Elite'],
    nfl: ['Practice squad', 'Backup', 'Starter', 'Pro Bowl', 'Elite'],
    ufc: ['Prelims', 'Main card', 'Contender', 'Champion', 'Elite'],
  }
  var STEP = [0.2, 0.45, 0.7, 0.9]          // where each next word starts
  var PAGES = {
    'nba-savant': ['paper', 'nba'], 'basketball-savant': ['paper', 'nba'],
    'nba-gm-savant': ['paper', 'gm'], 'gm-savant': ['paper', 'gm'],
    'media-savant': ['studio', 'media'],
    'nba-coaching-savant': ['paper', 'coach'], 'basketball-coaching-savant': ['paper', 'coach'],
    'nba-draft-savant': ['paper', 'draft'], 'draft-savant': ['paper', 'draft'],
    'cbb-savant': ['college', 'college'], 'college-basketball-savant': ['college', 'college'],
    'cbb-coaching-savant': ['college', 'coach'], 'college-basketball-coaching-savant': ['college', 'coach'],
    'cfb-savant': ['sticker', 'college'], 'college-football-savant': ['sticker', 'college'],
    'nfl-savant': ['pixel', 'nfl'], 'football-savant': ['pixel', 'nfl'], 'game': ['pixel', 'nfl'],
    'nfl-coaching-savant': ['pixel', 'coach'], 'coaching-savant': ['pixel', 'coach'],
    'ufc-savant': ['octagon', 'ufc'],
    'international-savant': ['night', 'intl'],
    'lab': ['lab', 'site'], 'dynasty': ['book', 'site'],
  }
  var SANS = '"IBM Plex Sans",system-ui,-apple-system,sans-serif', MONO = '"IBM Plex Mono",ui-monospace,Menlo,monospace'
  // g ground, t text, s small text, k meter track, lo/mid/hi the percentile colours, p panel, l its line, r its corners,
  // b bone on a panel, bg bone on the ground, w the sweep of light, bb/bt badge and its letters, ring round the badge,
  // sh hard shadow, d/m display and small type, dw/ds the display weight and size, up small type in capitals
  var SKINS = {
    paper: { g: '#ECEBE8', t: '#191B1F', s: '#4E535B', k: '#D9D7D1', p: '#FFFFFF', l: '#E1E0DC', r: 12, b: '#E9E8E4', bg: '#DBD9D3', w: 'rgba(255,255,255,.55)', ring: '#ECEBE8', d: 'Newsreader,Georgia,serif', dw: 600, ds: 26, rule: '#C2A263' },
    college: { g: '#FFFFFF', t: '#131416', s: '#555B65', k: '#DDE2EA', p: '#FFFFFF', l: '#E1E5EB', r: 8, b: '#E9ECF1', bg: '#E4E8EE', w: 'rgba(255,255,255,.6)', ring: '#FFFFFF', d: SANS, dw: 700, ds: 21 },
    lab: { g: '#FFFFFF', t: '#09090B', s: '#52525B', k: '#E4E4E7', p: '#FFFFFF', l: '#E4E4E7', r: 12, b: '#EEEEF0', bg: '#EEEEF0', w: 'rgba(255,255,255,.65)', ring: '#FFFFFF', d: 'Geist,' + SANS, m: '"Geist Mono",' + MONO, dw: 600, ds: 21 },
    pixel: { g: '#1D6B3A', t: '#FFFFFF', s: '#E4EFE0', k: '#0E2A17', lo: '#4FA3E3', mid: '#E4D8A6', hi: '#FF5C33', p: '#F2F7EE', pt: '#0E2A17', ps: '#3E6B4C', pk: '#C9D5C5', l: '#0E2A17', lw: 2, r: 0, b: '#D6E1D2', bg: '#155029', w: 'rgba(255,255,255,.28)', bb: '#F4C430', bt: '#0E2A17', ring: '#0E2A17', br: 0, sh: '6px 6px 0 rgba(14,42,23,.5)', d: 'Silkscreen,ui-monospace,monospace', m: '"Roboto Mono",ui-monospace,monospace', dw: 400, ds: 19 },
    sticker: { g: '#0B1730', t: '#FFFFFF', s: '#B8C3D9', k: '#24365C', lo: '#4F8FD6', mid: '#C2C0B6', hi: '#E0503F', p: '#101F3E', l: '#33476E', r: 0, b: '#24365C', bg: '#1A2A4C', w: 'rgba(255,255,255,.07)', bb: '#2E8FE8', ring: '#FFFFFF', br: 4, sh: '6px 6px 0 #030914', d: 'Anton,Impact,"Arial Narrow",sans-serif', dw: 400, ds: 24, du: 1 },
    night: { g: '#070F17', t: '#F5F3EE', s: '#B4B9C0', k: '#1C2833', lo: '#4F86D6', mid: '#7D838C', hi: '#E8604A', p: '#0C1722', l: 'rgba(245,243,238,.16)', r: 0, b: '#1B2935', bg: '#14202C', w: 'rgba(255,255,255,.05)', bb: '#F4EEE2', bt: '#070F17', ring: '#070F17', br: 6, d: '"Inter Tight",' + SANS, dw: 800, ds: 24 },
    book: { g: '#0A0D12', t: '#E9EDF3', s: '#8D97A6', k: '#1F2733', lo: '#4F86D6', mid: '#8D97A6', hi: '#EA5A4B', p: '#11161F', l: '#1F2733', r: 10, b: '#1F2733', bg: '#1A212C', w: 'rgba(255,255,255,.05)', bb: '#C2A263', bt: '#0A0D12', ring: '#0A0D12', d: SANS, dw: 700, ds: 21 },
    studio: { g: '#1B0709', t: '#FFF4E4', s: '#E6CDBB', k: '#4A1D1C', lo: '#5A93DE', mid: '#CDAE9C', hi: '#E8483F', p: '#32090D', l: 'rgba(255,232,210,.17)', r: 24, b: '#52211F', bg: '#3A1214', w: 'rgba(255,236,214,.08)', bb: '#7E2226', ring: '#1B0709', d: 'Newsreader,Georgia,serif', m: SANS },
    octagon: { g: '#0B0B0B', t: '#F5F3EC', s: '#A8A8A8', k: '#2B2B2B', lo: '#4C86C6', mid: '#A8A8A8', hi: '#E0262D', p: '#171717', l: '#262626', r: 4, b: '#2A2A2A', bg: '#1F1F1F', w: 'rgba(255,255,255,.05)', bb: '#D20A11', ring: '#0B0B0B', d: '"Barlow Condensed","Arial Narrow",system-ui,sans-serif', m: '"Roboto Mono",ui-monospace,monospace', dw: 700, ds: 27, du: 1 },
  }
  var LETTERS = 'M1567 0H1217L1026 815Q991 959 967 1116Q943 985 928.0 916.5Q913 848 715 0H365L2 1409H301L505 499L551 279Q579 418 605.5 544.5Q632 671 805 1409H1135L1313 659Q1334 575 1384 279L1409 395L1462 625L1632 1409H1931ZM2728 212Q2995 212 3099 480L3356 383Q3273 179 3112.5 79.5Q2952 -20 2728 -20Q2388 -20 2202.5 172.5Q2017 365 2017 711Q2017 1058 2196.0 1244.0Q2375 1430 2715 1430Q2963 1430 3119.0 1330.5Q3275 1231 3338 1038L3078 967Q3045 1073 2948.5 1135.5Q2852 1198 2721 1198Q2521 1198 2417.5 1074.0Q2314 950 2314 711Q2314 468 2420.5 340.0Q2527 212 2728 212ZM3549 0V1409H4657V1181H3844V827H4596V599H3844V228H4698V0Z'

  function pageKey() { return location.pathname.replace(/\.html$/, '').replace(/^\/+|\/+$/g, '').split('/')[0] }
  function pageLook() { return PAGES[pageKey()] || ['paper', 'site'] }

  // ── Counting the bytes ───────────────────────────────────────────────────────────────────
  // Everything downloading at once is one job. It ends when all of it is read, and the next
  // download starts a new one. READ is the share of a file's progress left for reading it.
  var READ = 0.08, job = [], els = [], queued = false
  function key(url) { try { var u = new URL(url && url.url || url, location.href); return u.origin === location.origin ? u.pathname.slice(1) : u.href } catch (e) { return String(url) } }
  function known(k) { return SIZES[k.replace(/\.gz$/, '')] || SIZES[k.replace(/[^/]*$/, '*')] || null }
  function entry(url) {
    var k = key(url), i
    if (job.length && job.every(function (e) { return e.end })) job = []
    var z = known(k), size = z ? (z[0] || z) : 0, e
    // a file the page said was coming: its own name first, then a name that ends in * and starts the same
    for (i = 0; i < job.length; i++) if (job[i].planned && !job[i].end && job[i].k === k) e = job[i]
    for (i = 0; !e && i < job.length; i++) if (job[i].planned && !job[i].end && /\*$/.test(job[i].k) && k.indexOf(job[i].k.slice(0, -1)) === 0) e = job[i]
    if (e) { e.planned = false; e.k = k; e.exact = z > 0; e.size = size || e.size; e.ratio = z && z[1] || 6; return e }
    e = { k: k, exact: z > 0, got: 0, size: size, ratio: z && z[1] || 6, bytesIn: false, end: false, planned: false }
    job.push(e)
    return e
  }
  function state() {
    if (!job.length || job.every(function (e) { return e.end })) return null
    var all = 0, got = 0, blind = false, reading = true
    job.forEach(function (e) {
      if (!e.size && !e.end && !e.planned) blind = true
      var size = Math.max(e.size || 3e5, 1), f = e.end ? 1 : (1 - READ) * (e.bytesIn ? 1 : Math.min(0.99, e.got / size))
      all += size; got += size * f
      if (!e.end && !e.bytesIn) reading = false
    })
    return { p: got / all, blind: blind, reading: reading }
  }
  function changed() {
    if (queued) return
    queued = true
    requestAnimationFrame(function () { queued = false; paint() })
  }
  function paint() { var s = state(); els.forEach(function (el) { el._show(s) }) }
  function finish(e) { if (!e.end) { e.end = true; changed() } }
  // let the bar's last stretch start moving before the browser freezes to read the file
  function breath() { return new Promise(function (ok) { var t = setTimeout(ok, 60); requestAnimationFrame(function () { setTimeout(function () { clearTimeout(t); ok() }, 0) }) }) }

  function count(r, e) {
    if (!r.ok || !r.body || !r.body.getReader || !window.ReadableStream) {
      if (!r.ok) finish(e); else { var j0 = r.json.bind(r); r.json = function () { return j0().then(function (v) { finish(e); return v }, function (x) { finish(e); throw x }) } }
      return r
    }
    var len = +r.headers.get('content-length') || 0, packed = r.headers.get('content-encoding')
    if (len && !packed) e.size = len
    else if (len && !e.exact) e.size = len * e.ratio
    changed()
    var rd = r.body.getReader(), out
    try {
      out = new Response(new ReadableStream({
        pull: function (c) {
          return rd.read().then(function (x) {
            if (!x.done) { e.got += x.value.length; c.enqueue(x.value); changed(); return }
            e.bytesIn = true
            changed()
            return (e.got > 4e5 ? breath() : Promise.resolve()).then(function () { c.close(); setTimeout(function () { finish(e) }, 15000) })
          })
        },
        cancel: function (why) { finish(e); return rd.cancel(why) },
      }), { status: r.status, statusText: r.statusText, headers: r.headers })
    } catch (x) { rd.releaseLock(); finish(e); return r }
    ;['json', 'text', 'arrayBuffer'].forEach(function (how) {
      var read = out[how].bind(out)
      out[how] = function () { return read().then(function (v) { finish(e); return v }, function (x) { finish(e); throw x }) }
    })
    return out
  }
  function load(url, options) {
    var e = entry(url)
    changed()
    return window.fetch(url, options).then(function (r) { return count(r, e) }, function (x) { finish(e); throw x })
  }
  // Files the page knows it will ask for next, so one bar covers the whole chain instead of filling twice.
  // A name can end in * when the page can't know it yet ('/cbb/s/*', the season the index will name), and
  // [name, bytes] gives a size the build does not know. ready() forgets any that were never asked for.
  function plan(urls) {
    urls.forEach(function (u) { var e = entry(u[1] > 0 ? u[0] : u); if (u[1] > 0) e.size = u[1]; e.planned = true; setTimeout(function () { if (e.planned) finish(e) }, 20000) })
  }

  // ── The skeleton ─────────────────────────────────────────────────────────────────────────
  function bone(w, h, x) { return '<i class="b" style="width:' + (typeof w === 'number' ? w + 'px' : w) + ';height:' + h + 'px' + (x ? ';' + x : '') + '"></i>' }
  var T = [82, 64, 91, 47, 73, 38, 88, 56, 69, 95, 43, 77], N = [96, 128, 84, 112, 142, 74, 104, 120, 90, 134]
  function title(w) { return '<div class="h">' + bone(w || 150, 16) + '<u></u></div>' }
  function bar(i) { return '<span class="bar"><s style="--t:' + T[i % 12] / 100 + '"></s></span>' }
  function many(n, f) { var s = ''; for (var i = 0; i < n; i++) s += f(i); return s }
  function panel(h, c) { return '<div class="p ' + (c || '') + '">' + h + '</div>' }
  var PARTS = {
    head: function () { return panel('<div class="row"><i class="b ph"></i><div class="gr">' + bone('min(260px,80%)', 24) + bone('min(190px,62%)', 11) + bone('min(230px,70%)', 11) + '</div></div>') },
    title: function () { return '<div class="gd">' + bone('min(280px,70%)', 24) + bone('min(420px,92%)', 11) + '</div>' },
    tabs: function () { return '<div class="gd pills">' + many(5, function (i) { return bone([86, 104, 72, 118, 90][i], 36, 'border-radius:var(--ctl)') }) + '</div>' },
    chips: function () { return '<div class="gd pills mid">' + many(6, function (i) { return bone(N[i] + 34, 38, 'border-radius:var(--pill)') }) + '</div>' },
    bars: function (i) { return panel(title(N[i] + 6) + many(7, function (k) { return '<div class="br"><div>' + bone(N[(k + i * 3) % 10], 10) + bone(30, 10) + '</div>' + bar(k + i * 5) + '</div>' })) },
    board: function () { return panel(title(180) + many(8, function (k) { return '<div class="row ln"><i class="b av"></i><div class="gr">' + '<div class="sp">' + bone(N[k] + 14, 12) + bone(34, 12) + '</div>' + bar(k) + '</div></div>' })) },
    rows: function (i) { return panel(title(N[i] + 40) + many(8, function (k) { return '<div class="row ln"><i class="b dot"></i><div class="sp gr">' + bone(N[(k + i * 3) % 10] + 10, 12) + '<span class="sp nm">' + bone(38, 12) + bone(30, 12) + '</span></div></div>' })) },
    chart: function (i) { return panel(title(N[i] + 60) + '<svg class="ch" viewBox="0 0 640 220" preserveAspectRatio="none"><path class="gl" d="M0 1H640M0 55H640M0 110H640M0 165H640M0 219H640"/><path class="ar" d="M0 220V168L60 150 120 160 180 112 240 124 300 84 360 98 420 60 480 76 540 42 600 54 640 30V220Z"/></svg>') },
    court: function () { return panel(title(110) + '<svg class="ct" viewBox="0 0 500 380" fill="none"><rect x="1.5" y="1.5" width="497" height="377"/><rect x="170" y="1.5" width="160" height="188"/><circle cx="250" cy="190" r="60"/><path d="M30 1.5V140A238 238 0 0 0 470 140V1.5M210 40A40 40 0 0 0 290 40"/><circle cx="250" cy="52" r="8"/></svg>') },
    tiles: function () { return '<div class="tl">' + many(4, function (k) { return panel(bone(N[k] * 0.6, 10) + bone(74, 26)) }) + '</div>' },
    logos: function () { return '<div class="gd lg">' + many(30, function () { return '<i class="b"></i>' }) + '</div>' },
    five: function () { return '<div class="fv">' + many(5, function (k) { return panel('<i class="b fc"></i>' + bone('78%', 12) + bone('52%', 10) + bar(k)) }) + '</div>' },
    cards: function () { return '<div class="cd">' + many(6, function (k) { return panel('<i class="b im"></i>' + bone('88%', 14) + bone(k % 2 ? '64%' : '52%', 14) + bone(90, 10)) }) + '</div>' },
    text: function () { return '<div class="gd tx">' + many(9, function (k) { return bone(['100%', '96%', '98%', '61%', '100%', '93%', '97%', '99%', '44%'][k], 13, k === 3 ? 'margin-bottom:16px' : '') }) + '</div>' },
    line: function () { return '<div class="gd">' + bone('min(340px,85%)', 12) + '</div>' },
  }
  function skeleton(kind) {
    return kind.split(/\s+/).map(function (w) {
      var m = /^([a-z]+)(?:\*(\d))?$/.exec(w)
      if (!m || !PARTS[m[1]]) return ''
      return m[2] ? '<div class="cols" style="--n:' + m[2] + '">' + many(+m[2], PARTS[m[1]]) + '</div>' : PARTS[m[1]](0)
    }).join('')
  }

  // ── The look ─────────────────────────────────────────────────────────────────────────────
  var CSS = [
    ':host{display:block;box-sizing:border-box;width:100%;text-align:left;font:500 12px/1.4 var(--m);color:var(--tx);letter-spacing:0;text-transform:none;-webkit-font-smoothing:antialiased}',
    ':host([hidden]){display:none!important}',
    ':host([cover]){position:absolute;left:0;right:0;top:var(--at,60px);z-index:80;min-height:calc(100vh - var(--at,60px));background:var(--g)}',
    ':host([cover=fixed]){position:fixed;bottom:0;min-height:0;overflow:hidden;animation:in .15s .12s both}',
    ':host([cover]) .in{max-width:1080px;margin:0 auto;padding:26px 20px 60px}',
    ':host(.out){opacity:0;transition:opacity .18s;pointer-events:none}',
    '*,*::before,*::after{box-sizing:border-box}i,s,u{display:block;text-decoration:none}',

    /* the meter */
    '.mt{max-width:560px;margin:10px auto 26px;animation:in .2s .12s both}',
    '.wd{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:11px;font:var(--dw) var(--ds)/1.05 var(--d);text-transform:var(--du)}',
    '.pc{font-variant-numeric:lining-nums tabular-nums;white-space:nowrap}',
    '.tr{position:relative;height:var(--kn);margin:0}',
    '.tk{position:absolute;left:0;right:0;top:50%;height:var(--th);margin-top:calc(var(--th)/-2);background:var(--k);border-radius:var(--br);overflow:hidden}',
    '.fl{position:absolute;top:0;bottom:0;left:calc(var(--kn)*1.5 - 100%);width:calc(100% - var(--kn));background:var(--lo)}',
    ':host(.blind) .fl::before{display:none}',
    '.fl::before{content:"";position:absolute;top:0;bottom:0;right:100%;width:var(--kn);background:inherit}',
    '.nt{position:absolute;top:0;bottom:0;width:2px;margin-left:-1px;background:var(--g);opacity:.75}',
    /* hangs off the left, never the right: a box past the right edge would let a phone scroll sideways */
    '.cr{position:absolute;left:calc(var(--kn)*2 - 100%);top:0;width:calc(100% - var(--kn));height:var(--kn);pointer-events:none}',
    '.fl,.cr{transform:translateX(calc(var(--p)*100%));transition:transform .28s cubic-bezier(.3,.6,.4,1)}',
    ':host(.read) .fl,:host(.read) .cr,:host(.read) .bar s{transition-duration:2.8s;transition-timing-function:cubic-bezier(.1,.7,.3,1)}',
    '.kn{position:absolute;right:0;top:0;width:var(--kn);height:var(--kn);animation:hop .62s cubic-bezier(.3,0,.6,1) infinite alternate;transform-origin:50% 100%}',
    '.kn svg{display:block;width:100%;height:100%;overflow:visible}',
    '.sm{display:flex;justify-content:space-between;gap:14px;margin-top:9px;font:500 11.5px/1.4 var(--m);color:var(--s)}',
    '.sm span+span{flex:none}',
    '@keyframes hop{0%{transform:translateY(0) scale(1.05,.94)}18%{transform:none}100%{transform:translateY(-9px) rotate(-7deg)}}',
    '@keyframes in{from{opacity:0}to{opacity:1}}',
    /* nothing to measure: the badge runs the floor and the bar follows it */
    ':host(.blind) .fl,:host(.blind) .cr{animation:run 1.5s cubic-bezier(.45,0,.55,1) infinite alternate;transition:none}',
    '@keyframes run{from{transform:translateX(0)}to{transform:translateX(100%)}}',
    /* one panel inside a page that is already up */
    ':host([size=sm]){--kn:24px!important;--th:10px!important;animation:in .2s .15s both}',
    ':host([size=sm]) .mt{max-width:420px;margin:14px auto 18px;animation:none}',
    ':host([size=sm]) .wd{display:none}:host([size=sm]) .sm{margin-top:7px}',
    ':host([size=sm]) .p{border:0;box-shadow:none;background:none;padding:4px 0}:host([size=sm]) .h{display:none}',

    ':host([plain]) .mt{display:none}',

    /* the skeleton */
    '.sk{position:relative;overflow:hidden;display:grid;gap:16px;grid-template-columns:minmax(0,1fr)}',
    '.sk::after{content:"";position:absolute;inset:0;background:linear-gradient(100deg,transparent 30%,var(--w) 50%,transparent 70%);transform:translateX(-100%);animation:sw 1.9s ease-in-out infinite}',
    '@keyframes sw{60%,100%{transform:translateX(100%)}}',
    '.p{background:var(--pn);border:var(--lw) solid var(--l);border-radius:var(--r);box-shadow:var(--sh);padding:18px;min-width:0}',
    '.b{background:var(--b);border-radius:min(var(--r),6px);max-width:100%;flex:none}',
    '.gd .b{background:var(--bg)}.gd{display:grid;gap:10px}',
    '.h{margin-bottom:16px}.h u{height:3px;width:150px;max-width:60%;margin-top:8px;background:var(--rule,transparent)}',
    '.row{display:flex;align-items:center;gap:14px}.gr{flex:1;min-width:0;display:grid;gap:9px}.sp{display:flex;justify-content:space-between;align-items:center;gap:12px}.nm{gap:18px}',
    '.ln{padding:10px 0;border-top:1px solid var(--b)}.h+.ln{border-top:0}',
    '.ph{width:84px;height:84px;border-radius:min(var(--r),14px)}.av{width:38px;height:38px;border-radius:min(var(--r),9px)}.dot{width:22px;height:22px}',
    '.pills{display:flex;gap:8px;overflow:hidden}.mid{flex-wrap:wrap;justify-content:center}',
    '.cols{display:grid;gap:16px;grid-template-columns:repeat(var(--n),minmax(0,1fr))}',
    '.br{margin-top:13px}.br>div{display:flex;justify-content:space-between;margin-bottom:6px}',
    '.bar{display:block;height:14px;border-radius:min(var(--r),5px);background:var(--b);overflow:hidden}',
    '.bar s{height:100%;background:var(--tx);opacity:.17;transform-origin:0 50%;transform:scaleX(calc(var(--p)*var(--t)));transition:transform .28s cubic-bezier(.3,.6,.4,1)}',
    ':host(.blind) .bar s{transform:scaleX(var(--t));animation:br 1.1s ease-in-out infinite alternate}@keyframes br{from{opacity:.07}to{opacity:.17}}',
    '.ch{display:block;width:100%;height:220px}.gl{stroke:var(--b);stroke-width:2;vector-effect:non-scaling-stroke}.ar{fill:var(--b)}',
    '.ct{display:block;width:100%;max-width:460px;margin:0 auto;stroke:var(--b);stroke-width:4}',
    '.tl{display:grid;gap:12px;grid-template-columns:repeat(4,minmax(0,1fr))}.tl .p{display:grid;gap:12px}',
    '.lg{grid-template-columns:repeat(10,44px);justify-content:center;gap:12px}.lg .b{width:44px;height:44px;border-radius:min(var(--r),10px)}',
    '.fv{display:grid;gap:12px;grid-template-columns:repeat(5,minmax(0,1fr))}.fv .p{display:grid;gap:10px;padding:14px}.fc{width:100%;aspect-ratio:1}',
    '.cd{display:grid;gap:18px;grid-template-columns:repeat(3,minmax(0,1fr))}.cd .p{display:grid;gap:10px}.im{width:100%;aspect-ratio:16/9}',
    '.tx{max-width:680px;margin:0 auto;width:100%}',
    '@media (max-width:760px){.cols,.cd{grid-template-columns:minmax(0,1fr)}.tl{grid-template-columns:repeat(2,minmax(0,1fr))}.lg{grid-template-columns:repeat(6,44px)}.fv{grid-template-columns:repeat(2,minmax(0,1fr))}.fv .p:last-child{display:none}',
    '  :host([cover]) .in{padding:22px 16px 48px}.mt{margin-bottom:22px}}',
    '@media (max-width:350px){.lg{grid-template-columns:repeat(5,44px)}}',
    '@media (prefers-reduced-motion:reduce){.kn,.sk::after,:host(.blind) .bar s{animation:none}:host(.blind) .fl,:host(.blind) .cr{animation-duration:4s}:host(.out){transition:none}}',

    /* the page could not load */
    '.er{max-width:520px;margin:10px auto 0;text-align:center;font:500 15px/1.5 var(--m)}.er b{display:block;font:var(--dw) var(--ds)/1.2 var(--d);margin-bottom:8px;text-transform:var(--du)}',
    '.er button{margin-top:16px;min-height:44px;padding:0 20px;border:0;border-radius:var(--ctl);background:var(--bb);color:var(--bt);font:600 13px/1 var(--m);cursor:pointer}',
    '.er button:focus-visible{outline:2px solid var(--tx);outline-offset:3px}',
    '@media print{:host{display:none}}',
  ].join('\n')

  function mix(a, b, t) {
    var x = parseInt(a.slice(1), 16), y = parseInt(b.slice(1), 16)
    return 'rgb(' + [16, 8, 0].map(function (n) { var u = x >> n & 255; return Math.round(u + ((y >> n & 255) - u) * t) }).join(',') + ')'
  }
  function safe(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c] }) }
  // Does the address open something, rather than the page's front? (#g=, ?p=, #lb..., never a bare "#p" or a tracking tag)
  function isDeep() {
    if (/[?&](p|player|team|view|country|f|id)=[^&]/.test(location.search)) return true
    var h = location.hash.replace(/^#/, '')
    return !!h && h !== 'p' && h !== 'home' && !/^(:~:|q=)/.test(h)
  }

  class Loading extends HTMLElement {
    connectedCallback() {
      if (this.shadowRoot) { if (els.indexOf(this) < 0) els.push(this); return }
      var want = this.getAttribute('for')
      if (want && (want === 'deep') !== isDeep()) { this.hidden = true; return }
      var look = pageLook(), k = this._k = SKINS[this.getAttribute('skin') || look[0]] || SKINS.paper
      this._words = LADDER[this.getAttribute('ladder') || look[1]] || LADDER.site
      this._max = 0
      var lo = this._lo = k.lo || '#1C4E86'
      this._mid = k.mid || '#C2C0B6'; this._hi = k.hi || '#BC3A2C'
      var v = { g: k.g, tx: k.t, s: k.s, k: k.k, lo: lo, pn: k.p, l: k.l, lw: (k.lw || 1) + 'px', r: k.r + 'px', b: k.b, bg: k.bg, w: k.w, sh: k.sh || 'none',
        d: k.d, m: k.m || MONO, dw: k.dw, ds: k.ds + 'px', du: k.du ? 'uppercase' : 'none', bb: k.bb || '#22395A', bt: k.bt || '#FFFFFF', rule: k.rule || 'transparent',
        kn: '36px', th: '18px', br: k.r ? '99px' : '0px', ctl: Math.min(k.r, 8) + 'px', pill: k.r ? '99px' : '0px', p: 0 }
      if (this.hasAttribute('panel') && k.pt) { v.tx = k.pt; v.s = k.ps; v.k = k.pk }
      if (this.hasAttribute('at')) v.at = this.getAttribute('at')
      var css = ':host{' + Object.keys(v).map(function (n) { return '--' + n + ':' + v[n] }).join(';') + '}\n' + CSS
      var label = this.getAttribute('label') || 'Loading', kind = this.getAttribute('kind') || ''
      var rx = k.br === undefined ? 24 : k.br * 2.4
      this.attachShadow({ mode: 'open' }).innerHTML = '<style>' + css + '</style><div class="in"><div class="mt" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-label="' + safe(label) + '">' +
        '<div class="wd" aria-hidden="true"><span class="rg"></span><span class="pc"></span></div>' +
        '<div class="tr"><div class="tk"><div class="fl"></div>' + [25, 50, 75].map(function (n) { return '<i class="nt" style="left:' + n + '%"></i>' }).join('') + '</div>' +
        '<div class="cr"><div class="kn"><svg viewBox="0 0 100 100" aria-hidden="true"><rect x="1" y="1" width="98" height="98" rx="' + rx + '" fill="var(--bb)" stroke="' + (k.ring || '#fff') + '" stroke-width="7"/>' +
        '<g transform="translate(17 60.5) scale(.01405 -.01405)"><path fill="var(--bt)" d="' + LETTERS + '"/></g></svg></div></div></div>' +
        '<div class="sm" aria-hidden="true"><span class="lb">' + safe(label) + '</span><span class="p2"></span></div></div>' +
        (kind ? '<div class="sk" aria-hidden="true">' + skeleton(kind) + '</div>' : '') + '</div>'
      var root = this.shadowRoot
      this._e = { mt: root.querySelector('.mt'), rg: root.querySelector('.rg'), pc: root.querySelector('.pc'), p2: root.querySelector('.p2'), fl: root.querySelector('.fl') }
      els.push(this)
      this._show(state())
    }
    disconnectedCallback() { var i = els.indexOf(this); if (i >= 0) els.splice(i, 1) }
    _show(s) {
      var e = this._e
      if (!e || this._failed) return
      // a page's first load starts at 0 and waits there; anything else with nothing to count sweeps
      var blind = !this._max && (s ? s.blind : !this.hasAttribute('boot'))
      this.classList.toggle('blind', blind)
      if (blind) { e.rg.textContent = 'Warming up'; e.pc.textContent = e.p2.textContent = ''; e.mt.removeAttribute('aria-valuenow'); e.fl.style.background = 'linear-gradient(90deg,transparent 70%,' + this._mid + ')'; this._n = -1; return }
      if (s) this._max = Math.max(this._max, s.p)
      var p = this._max, n = Math.floor(p * 100), r = 0
      while (r < 4 && p >= STEP[r]) r++
      if (this._n !== n) {
        this._n = n
        e.rg.textContent = this._words[r]
        e.pc.textContent = n + '%'
        if (this.getAttribute('size') === 'sm') e.p2.textContent = n + '%'
        e.mt.setAttribute('aria-valuenow', n)
        e.fl.style.background = p < 0.5 ? mix(this._lo, this._mid, p * 2) : mix(this._mid, this._hi, p * 2 - 1)
      }
      var reading = !!s && s.reading
      this.classList.toggle('read', reading)
      this.style.setProperty('--p', reading ? 0.99 : p.toFixed(4))
    }
    fail(message) {
      if (!this._e || this.hidden) return
      this._failed = true
      this.shadowRoot.querySelector('.in').innerHTML = '<div class="er" role="alert"><b>That didn\u2019t load</b>' + safe(message || 'Check your connection and try again.') + '<br><button type="button">Try again</button></div>'
      this.shadowRoot.querySelector('button').onclick = function () { location.reload() }
    }
  }
  customElements.define('wce-loading', Loading)

  // While a cover is up, what is under it is not shown (it keeps its size, so charts measure right).
  var veil = document.createElement('style')
  veil.textContent = 'wce-loading:not(:defined){display:block}wce-loading[cover=""]:not([hidden]):not(.out)~:not(#wce-human){visibility:hidden}'
  document.head.appendChild(veil)

  function drop(el) { el.classList.add('out'); setTimeout(function () { el.remove() }, 200) }
  function cover(kind, label, at) {
    if (boots().some(function (el) { return el.hasAttribute('cover') && !el.hidden && !el.classList.contains('out') })) return function () {}
    var el = document.createElement('wce-loading')
    el.setAttribute('cover', 'fixed'); el.setAttribute('kind', kind); el.setAttribute('label', label)
    if (at) el.setAttribute('at', at)
    document.body.appendChild(el)
    return function () { drop(el) }
  }
  function boots() { return Array.prototype.slice.call(document.querySelectorAll('wce-loading[boot]')) }
  window.wceLoad = {
    fetch: load,
    plan: plan,
    isDeep: isDeep,
    cover: cover,
    // The page has drawn itself: take the first-load meters away. A cover fades; the rest just go.
    ready: function () {
      job.forEach(function (e) { if (e.planned) finish(e) })
      boots().forEach(function (el) {
        if (!el.hasAttribute('cover') || el.hidden) { el.remove(); return }
        drop(el)
      })
    },
    fail: function (message) { boots().forEach(function (el) { if (el.fail) el.fail(message) }) },
    parts: Object.keys(PARTS), pages: PAGES, ladders: LADDER, state: state,
  }
})()
