// ---------------------------------------------------------------- the trade web
// /gms/web.json (tradeweb.py): trades, pieces and STAYS. A stay is one piece in one team's hands; t0 is the trade that
// brought it (-1: it came another way) and t1 the trade that sent it out. A dot is one team's side of one trade.
// Clockwise from the northeast, so a team sits about where it plays.
// Its own scope: only these three names are the page's.
const { webTab, webStart, follow } = (() => {
const RING = 'TOR BOS NYK BKN PHI WAS CHA ATL ORL MIA NOP MEM HOU SAS DAL OKC PHX LAC LAL GSW SAC POR UTA DEN MIN MIL CHI IND DET CLE'.split(' ');
const CALM = !!window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
let WEB = null, SEL = {}, PLAYING = false;
const follow = (a, name) => `<button class="fl" type="button" data-a="${a}">${esc(name)}</button>`;
const go = (t, code, text) => `<button class="fl" type="button" data-t="${t}" data-c="${code}">${text}</button>`;
const day = (s) => +s.slice(0, 4) + (+s.slice(5, 7) - 1) / 12 + +s.slice(8, 10) / 372;      // a date as a year and its fraction
function webData(D) {
  const S = D.stays, n = S.in.length, W = { D, S, n, A: D.assets, T: D.trades, nodes: [], by: {}, at: new Map(), out: new Map(), into: new Map(), cross: [], y1: +D.through.slice(0, 4) };
  const push = (m, k, v) => { const L = m.get(k); if (L) L.push(v); else m.set(k, [v]); };
  for (let i = 0; i < n; i++) { if (S.t0[i] >= 0) push(W.into, `${S.t0[i]}|${S.team[i]}`, i); if (S.t1[i] >= 0) push(W.out, `${S.t1[i]}|${S.team[i]}`, i); }
  RING.forEach((c) => { W.by[c] = []; });
  W.T.forEach(([, date], t) => {
    const teams = RING.filter((c) => W.into.has(`${t}|${c}`) || W.out.has(`${t}|${c}`));
    teams.forEach((c) => { const nd = { t, c, d: day(date), y: +date.slice(0, 4), i: W.by[c].length, k: (W.into.get(`${t}|${c}`) || []).length + (W.out.get(`${t}|${c}`) || []).length }; W.by[c].push(nd); W.nodes.push(nd); W.at.set(`${t}|${c}`, nd); });
    teams.forEach((c) => (W.out.get(`${t}|${c}`) || []).forEach((i) => {
      const to = teams.find((d) => d !== c && (W.into.get(`${t}|${d}`) || []).some((j) => S.in[j] === S.out[i]));
      if (to) W.cross.push({ i, t, d: day(date), a: S.out[i], from: c, to, p: W.at.get(`${t}|${c}`), q: W.at.get(`${t}|${to}`) });
    }));
  });
  W.sent = new Map(W.cross.map((e) => [e.i, e]));
  W.inner = []; for (let i = 0; i < n; i++) if (S.t0[i] >= 0 && S.t1[i] >= 0) W.inner.push({ i, v: Math.max(0, S.pts[i] || 0), y: +S.to[i].slice(0, 4), p: W.at.get(`${S.t0[i]}|${S.team[i]}`), q: W.at.get(`${S.t1[i]}|${S.team[i]}`) });
  W.same = new Map(); for (let i = 0; i < n; i++) if (S.in[i] !== S.out[i]) W.same.set(S.in[i], S.out[i]);   // a pick, and the man it became
  const same = new Map(); W.cross.forEach((e) => { const j = (W.into.get(`${e.t}|${e.to}`) || []).find((x) => S.in[x] === e.a); e.v = Math.max(0, (j == null ? 0 : S.pts[j]) || 0); e.j = j; push(same, `${e.t}|${[e.from, e.to].sort()}`, e); });
  same.forEach((L) => L.sort((a, b) => (a.from < b.from ? -1 : a.from > b.from ? 1 : b.v - a.v)).forEach((e, i) => { e.fan = (i - (L.length - 1) / 2) * (e.from < e.to ? 1 : -1); }));
  W.big = W.cross.slice().sort((a, b) => b.v - a.v);
  W.cross.sort((a, b) => a.d - b.d); W.mine = {}; RING.forEach((c) => { W.mine[c] = W.cross.filter((e) => e.from === c || e.to === c); });
  W.links = {}; RING.forEach((c) => { W.links[c] = W.inner.filter((e) => e.p.c === c); });
  W.end = W.y1 + 1; W.year = W.end;
  return W;
}
// a team's nickname on a day, and a piece's points with the team they were for written under them
const nick = (c, day) => club(c, day).match(/Trail Blazers$|\S+$/)[0];
const gave = (v, who) => (sgn(v || 0) !== '0' ? `<b class="v ${sgcls(v)}">${sgn(v)}<i>for the ${esc(who)}</i></b>` : '');
const club = (c, day) => { const L = WEB.D.names[c], y = +day.slice(0, 4) + (day.slice(5, 7) >= '07' ? 1 : 0); let nm = L[0][1]; L.forEach(([f, x]) => { if (f <= y) nm = x; }); return nm; };
const the = (c, day) => `the ${esc(club(c, day))}`;
const nameOf = (a) => WEB.A[a][0];
const teamsIn = (t) => RING.filter((c) => WEB.at.has(`${t}|${c}`));
const others = (t, c) => teamsIn(t).filter((d) => d !== c);

// ---- what is lit: the trades and stays behind and ahead of a trade, for one team
function lineage(t, c) {
  const S = WEB.S, back = new Set(), fwd = new Set(), B = new Set([t]), F = new Set([t]);
  const up = (x) => (WEB.out.get(`${x}|${c}`) || []).forEach((i) => { back.add(i); if (S.t0[i] >= 0 && !B.has(S.t0[i])) { B.add(S.t0[i]); up(S.t0[i]); } });
  const down = (x) => (WEB.into.get(`${x}|${c}`) || []).forEach((i) => { fwd.add(i); if (S.t1[i] >= 0 && !F.has(S.t1[i])) { F.add(S.t1[i]); down(S.t1[i]); } });
  up(t); down(t);
  return { back, fwd, B, F };
}
// every trade a piece was in, under both its names (the pick, then the man), oldest first
function path(a) {
  const ids = new Set([a]); WEB.same.forEach((v, k) => { if (v === a) ids.add(k); }); if (WEB.same.has(a)) { ids.add(WEB.same.get(a)); WEB.same.forEach((v, k) => { if (v === WEB.same.get(a)) ids.add(k); }); }
  return WEB.cross.filter((e) => ids.has(e.a)).sort((x, y) => (WEB.T[x.t][1] < WEB.T[y.t][1] ? -1 : 1));
}

// ---- the picture
// One loop draws while something moves and stops when all is still. Everything that moves is a value with a goal that it
// eases to (smooth), so a tap in the middle of a move bends the motion instead of restarting it. The web itself, some
// 7,000 lines, is drawn once to a layer of its own (INK) and the ring's dots to another (DOTS): a frame lays them down
// and draws only what moves.
const PIC = { W: 0, H: 0, dpr: 1, home: {}, pos: {}, on: false, last: 0, inked: 0, dotKey: '' }, POS = {}, LIT = [];
const V = { web: { v: 0, to: 1, s: 0 }, ring: { v: 1, to: 1, s: 0 }, dim: { v: 0, to: 0, s: 0 }, hot: { v: 0, to: 0, s: 0 }, glow: { v: 0, to: 0, s: 0 } };
// The camera: k is the zoom, x and y where the picture's corner is. Text and strokes keep near their own size as it nears.
const CAM = { k: { v: 1, to: 1, s: 0 }, x: { v: 0, to: 0, s: 0 }, y: { v: 0, to: 0, s: 0 } }, LAB = new Map(), KMAX = 9;
let PICK = null, HELD = false;
const scr = ([x, y]) => [x * CAM.k.v + CAM.x.v, y * CAM.k.v + CAM.y.v];
function look(k, x, y, glide) {      // the picture never leaves its frame
  k = Math.max(1, Math.min(KMAX, k)); x = Math.min(0, Math.max(PIC.W * (1 - k), x)); y = Math.min(0, Math.max(PIC.H * (1 - k), y));
  Object.entries({ k, x, y }).forEach(([n, to]) => { CAM[n].to = to; if (!glide) { CAM[n].v = to; CAM[n].s = 0; } });
  $('webBox').classList.toggle('near', k > 1.02); $('webTeams').classList.toggle('near', k > 1.7); $('webOut').disabled = k <= 1.02; $('webIn').disabled = k >= KMAX - 0.01; wake();
}
const zoomAt = (f, px, py, glide) => { const c = glide ? 'to' : 'v', k0 = CAM.k[c], k = Math.max(1, Math.min(KMAX, k0 * f)); look(k, px - (px - CAM.x[c]) * k / k0, py - (py - CAM.y[c]) * k / k0, glide); };
let HOT = null, INTRO = false;
function smooth(o, T, dt) {      // critically damped: no overshoot, starts and stops gently
  const w = 2 / T, x = w * dt, k = 1 / (1 + x + 0.48 * x * x + 0.235 * x * x * x), d = o.v - o.to, m = (o.s + w * d) * dt;
  o.s = (o.s - w * m) * k; o.v = o.to + (d + m) * k;
  if (CALM || (Math.abs(o.v - o.to) < 0.002 && Math.abs(o.s) < 0.02)) { o.v = o.to; o.s = 0; return false; }
  return true;
}
const clamp = (x) => Math.max(0, Math.min(1, x)), ease = (u) => (u < 0.5 ? 2 * u * u : 1 - 2 * (1 - u) * (1 - u)), pop = (u) => (u <= 0 ? 0 : u >= 1 ? 1 : 1 + 2.2 * (u - 1) ** 3 + 1.2 * (u - 1) ** 2);
function ringAt(k, W, H, R) {      // evenly along a rounded box, from just right of the top middle, clockwise
  const x0 = R + 3, y0 = R + 3, w = W - 2 * x0, h = H - 2 * y0, r = Math.min(w, h) * 0.32, q = Math.PI * r / 2, L = 2 * (w + h - 4 * r) + 4 * q;
  let s = ((k + 0.5) / 30) * L + w / 2 - r;
  const legs = [[w - 2 * r, (u) => [x0 + r + u, y0]], [q, (u) => [x0 + w - r + r * Math.sin(u / r), y0 + r - r * Math.cos(u / r)]], [h - 2 * r, (u) => [x0 + w, y0 + r + u]], [q, (u) => [x0 + w - r + r * Math.cos(u / r), y0 + h - r + r * Math.sin(u / r)]],
    [w - 2 * r, (u) => [x0 + w - r - u, y0 + h]], [q, (u) => [x0 + r - r * Math.sin(u / r), y0 + h - r + r * Math.cos(u / r)]], [h - 2 * r, (u) => [x0, y0 + h - r - u]], [q, (u) => [x0 + r - r * Math.cos(u / r), y0 + r - r * Math.sin(u / r)]]];
  s %= L;
  for (const [len, f] of legs) { if (s <= len) return f(s); s -= len; }
  return [x0 + r, y0];
}
const layer = () => document.createElement('canvas');
function size() {
  const box = $('webBox'), W = box.clientWidth, H = W < 600 ? Math.round(Math.min(W * 1.36, 520)) : Math.round(Math.min(W * 0.86, 760)), dpr = Math.min(2, window.devicePixelRatio || 1);
  if (W === PIC.W && H === PIC.H && dpr === PIC.dpr) return false;
  Object.assign(PIC, { W, H, dpr, R: Math.min(46, (W + H - 40) * 2 / 30 * 0.46), ink: PIC.ink || layer(), dots: PIC.dots || layer(), near: PIC.near || layer(), inked: 0, dotKey: '' }); NEAR.cam = null;
  [$('webCanvas'), PIC.ink, PIC.dots, PIC.near].forEach((c) => { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); });
  $('webCanvas').style.height = box.style.height = H + 'px';
  RING.forEach((c, k) => { const [x, y] = ringAt(k, W, H, PIC.R); PIC.home[c] = { x, y, r: PIC.R, hole: 0.55, mid: 0 }; const b = $('wt-' + c); b.style.width = b.style.height = 2 * PIC.R + 'px'; b.firstElementChild.style.width = b.firstElementChild.style.height = PIC.R + 'px'; });
  return true;
}
function move() {      // sets every goal; the loop does the rest
  const fresh = size(), { W, H, R } = PIC, c0 = SEL.team;
  RING.forEach((c) => {
    const g = c === c0 ? { x: W / 2, y: H / 2, r: Math.min(W, H) / 2 - 2 * R - 16, hole: 0.24, mid: 1 } : PIC.home[c], p = POS[c] = POS[c] || {};
    Object.entries(g).forEach(([k, to]) => { p[k] = p[k] || { v: to, s: 0 }; p[k].to = to; if (fresh) { p[k].v = to; p[k].s = 0; } });
    $('wt-' + c).classList.toggle('mid', c === c0);
  });
  const lit = SEL.t != null || SEL.chain || SEL.a != null;
  V.web.to = c0 ? 0 : SEL.a != null ? 0.22 : 1; V.ring.to = c0 || lit ? 0.4 : 1; V.dim.to = lit ? 1 : 0; HOT = null; V.hot.to = 0;
  PICK = null; $('webTip').hidden = true; $('webTip').classList.remove('act');
  if (c0 !== PIC.team || SEL.a != null) look(1, 0, 0, !fresh); else if (SEL.t != null && CAM.k.v > 1.02) { const p = spot(WEB.at.get(`${SEL.t}|${c0}`)), k = CAM.k.to; look(k, W / 2 - p[0] * k, H / 2 - p[1] * k, true); }
  PIC.team = c0;
  LIT.forEach((L) => { L.out = true; });
  if (lit) light(c0 && POS[c0].mid.v < 0.9 ? 420 : 60);
  wake();
}
function light(delay) {
  const sel = { ...SEL }, n = sel.a != null ? path(sel.a).length : 0;
  LIT.push({ sel, a: 0, t0: performance.now() + (CALM ? -1e5 : delay), dur: n ? Math.min(4200, 460 * n) : sel.chain ? 2600 : 1300, ...(sel.t != null ? lineage(sel.t, sel.team) : {}) });
}
const wake = () => { if (!PIC.on && WEB) { PIC.on = true; PIC.last = performance.now(); requestAnimationFrame(frame); } };
function frame(now) {
  if ($('web').hidden) { PIC.on = false; return; }
  const dt = Math.min(0.05, Math.max(0.001, (now - PIC.last) / 1000)); PIC.last = now;
  let going = false;
  RING.forEach((c) => { const p = POS[c], q = PIC.pos[c] = PIC.pos[c] || {}; for (const k in p) { going = smooth(p[k], 0.3, dt) || going; q[k] = p[k].v; } });
  for (const k in CAM) going = smooth(CAM[k], 0.22, dt) || going;
  for (const k in V) going = smooth(V[k], k === 'glow' ? 0.35 : 0.2, dt) || going;
  for (let i = LIT.length - 1; i >= 0; i--) { const L = LIT[i]; L.a = CALM ? +!L.out : clamp(L.a + (L.out ? -dt / 0.2 : dt / 0.12)); L.u = clamp((now - L.t0) / L.dur); if (L.out && !L.a) LIT.splice(i, 1); else if (L.out || L.u < 1 || L.a < 1) going = true; }
  if (PLAYING) { setYear(WEB.year + dt * (INTRO ? 26 : 3.2)); if (WEB.year >= WEB.end) play(false); going = true; }
  going = draw(now, dt) || going;
  if (going || PLAYING) requestAnimationFrame(frame); else PIC.on = false;
}
// A small cluster is a sunflower around its logo. The team in the middle is a spiral: time runs out along it, clockwise,
// oldest trade by the logo and the newest at the end. `mid` blends the two while a team moves.
function polar(nd, P = PIC.pos[nd.c]) {
  const n = WEB.by[nd.c].length, f = Math.sqrt(P.hole * P.hole + (1 - P.hole * P.hole) * (nd.i + 0.5) / n), turns = Math.sqrt(n / Math.PI) * 0.62;
  return [P.r * f, 2 * Math.PI * turns * f / (1 - P.hole)];
}
function spot(nd, P = PIC.pos[nd.c]) {
  const [r, th] = polar(nd, P), a = nd.i * 2.39996, m = P.mid;
  return [P.x + r * ((1 - m) * Math.cos(a) + m * Math.cos(th)), P.y + r * ((1 - m) * Math.sin(a) + m * Math.sin(th))];
}
function arc(g, e, lo = 0, hi = 1) {      // from trade to later trade the way the spiral turns, bowed a little outward; returns where it stops
  const P = PIC.pos[e.p.c], [r0, a0] = polar(e.p), [r1, a1] = polar(e.q), gap = P.r * 0.05, k = Math.max(4, Math.ceil(Math.abs((a1 - a0) * (hi - lo)) * 18)); let x, y;
  for (let i = 0; i <= k; i++) { const u = lo + (hi - lo) * i / k, r = r0 + (r1 - r0) * u + gap * Math.sin(Math.PI * u) * Math.min(2, a1 - a0), a = a0 + (a1 - a0) * u; x = P.x + r * Math.cos(a); y = P.y + r * Math.sin(a); g[i ? 'lineTo' : 'moveTo'](x, y); }
  return [x, y];
}
function bend(a, b, pull, fan = 0) {      // a line's control point: toward the middle, and off to its own side where several pieces went the same way
  const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2, l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, f = fan * Math.min(22, l * 0.09);
  return [mx + (PIC.W / 2 - mx) * pull - (b[1] - a[1]) / l * f, my + (PIC.H / 2 - my) * pull + (b[0] - a[0]) / l * f];
}
const on = (a, c, b, t) => [(1 - t) ** 2 * a[0] + 2 * t * (1 - t) * c[0] + t * t * b[0], (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * c[1] + t * t * b[1]];
function curve(g, a, b, pull, u = 1, fan = 0) {      // the first `u` of it
  const [cx, cy] = bend(a, b, pull, fan);
  g.moveTo(a[0], a[1]);
  if (u >= 1) g.quadraticCurveTo(cx, cy, b[0], b[1]);
  else { const p = [a[0] + (cx - a[0]) * u, a[1] + (cy - a[1]) * u], q = [cx + (b[0] - cx) * u, cy + (b[1] - cy) * u]; g.quadraticCurveTo(p[0], p[1], p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u); }
}
function strokes(g, L, color, width, chunk, pull, u = 1, at = PIC.pos) {      // a few lines to a stroke: where many cross, the ink builds up
  g.strokeStyle = color; g.lineWidth = width * PIC.s;
  for (let i = 0; i < L.length; i += chunk) { g.beginPath(); for (let j = i; j < Math.min(L.length, i + chunk); j++) curve(g, spot(L[j].p, at[L[j].p.c]), spot(L[j].q, at[L[j].q.c]), pull, u, L[j].fan); g.stroke(); }
}
const PULL = { in: 0.12, out: -0.12, ring: 0.72 };
const wide = (e) => 0.7 + Math.min(3.2, Math.sqrt(e.v) / 9);      // a line is as thick as what the player gave the team that got him
function threads(g, L, me, a, u = 1) {      // one team's lines, each in its own width: navy came in, gold was sent out
  L.forEach((e) => { const got = e.to === me; g.strokeStyle = got ? NAVY(a) : GOLD(a * 1.35); g.lineWidth = wide(e) * PIC.s; g.beginPath(); curve(g, spot(e.p), spot(e.q), got ? PULL.in : PULL.out, u, e.fan); g.stroke(); });
}
const upTo = (L, d) => { let a = 0, b = L.length; while (a < b) { const m = (a + b) >> 1; if (L[m].d <= d) a = m + 1; else b = m; } return a; };
// The web is two pictures: all of it, kept as it is and stretched while the camera moves, and a sharp one of what is in view,
// drawn once the camera rests. Both are drawn a few hundred lines at a time, as many as the device keeps up with.
let PACE = 200;
const NEAR = { cam: null, k: -1, i: 0, a: 0, at: 0 };
const still = () => !HELD && Object.values(CAM).every((c) => c.v === c.to && !c.s);
function lines(g, a, b, cam) {      // lines a to b of the web as this camera sees them
  const big = PIC.W >= 600, [z, x, y] = cam, s = z ** -0.72, L = WEB.cross, h = PIC.home; let n = 0;
  g.setTransform(PIC.dpr * z, 0, 0, PIC.dpr * z, PIC.dpr * x, PIC.dpr * y); g.strokeStyle = NAVY(big ? 0.1 : 0.085); g.lineWidth = (big ? 0.7 : 0.5) * s; g.beginPath();
  const x0 = -x / z, y0 = -y / z, x1 = x0 + PIC.W / z, y1 = y0 + PIC.H / z;
  for (let i = a; i < b; i++) {
    const p = spot(L[i].p, h[L[i].p.c]), q = spot(L[i].q, h[L[i].q.c]);
    if (z > 1) { const m = bend(p, q, PULL.ring, L[i].fan); if (Math.max(p[0], q[0], m[0]) < x0 || Math.min(p[0], q[0], m[0]) > x1 || Math.max(p[1], q[1], m[1]) < y0 || Math.min(p[1], q[1], m[1]) > y1) continue; }
    curve(g, p, q, PULL.ring, 1, L[i].fan); if (++n % 5 === 0) { g.stroke(); g.beginPath(); }
  }
  g.stroke();
}
function ink(d, dt) {      // the web through a date: later lines are added to what is there, and only going back starts it over
  const k = upTo(WEB.cross, d), wipe = (c) => { const g = c.getContext('2d'); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, c.width, c.height); return g; };
  if (PIC.busy) PACE = Math.max(50, Math.min(1500, PACE * (dt < 0.022 ? 1.3 : dt > 0.03 ? 0.6 : 1))); PIC.busy = false;      // (only a frame that drew lines says how fast that goes)
  if (k < PIC.inked) { wipe(PIC.ink); PIC.inked = 0; }
  if (k > PIC.inked) { const to = Math.min(k, PIC.inked + PACE | 0); lines(PIC.ink.getContext('2d'), PIC.inked, to, [1, 0, 0]); PIC.inked = to; PIC.busy = true; }
  const C = [CAM.k.v, CAM.x.v, CAM.y.v], same = NEAR.cam && NEAR.k === k && C.every((v, i) => Math.abs(v - NEAR.cam[i]) < 0.01);
  if (C[0] <= 1.02 || NEAR.k !== k) NEAR.a = 0;
  if (C[0] > 1.02 && !same && still() && !PLAYING) { wipe(PIC.near); Object.assign(NEAR, { cam: C, k, i: 0, a: 0 }); }
  else if (same && NEAR.i < k) { const to = Math.min(k, NEAR.i + PACE * 2 | 0); lines(PIC.near.getContext('2d'), NEAR.i, to, NEAR.cam); NEAR.i = to; PIC.busy = true; }
  else if (same) NEAR.a = CALM ? 1 : Math.min(1, NEAR.a + dt / 0.22);
  return PIC.inked < k || C[0] > 1.02 && !PLAYING && (!same || NEAR.a < 1);
}
function web(g, a) {      // the sharp picture over the stretched one, which shows wherever the sharp one does not reach
  const n = NEAR.i >= NEAR.k && CAM.k.v > 1.02 ? NEAR.a : 0;
  if (n < 1) { g.globalAlpha = a * (1 - n); sheet(g, PIC.ink, [1, 0, 0]); }
  else {
    const z = CAM.k.v / NEAR.cam[0], x = CAM.x.v - NEAR.cam[1] * z, y = CAM.y.v - NEAR.cam[2] * z;
    if (x > 0.5 || y > 0.5 || x + PIC.W * z < PIC.W - 0.5 || y + PIC.H * z < PIC.H - 0.5) { g.save(); g.setTransform(PIC.dpr, 0, 0, PIC.dpr, 0, 0); g.beginPath(); g.rect(0, 0, PIC.W, PIC.H); g.rect(x, y, PIC.W * z, PIC.H * z); g.clip('evenodd'); g.globalAlpha = a; sheet(g, PIC.ink, [1, 0, 0]); g.restore(); }
  }
  if (n > 0) { g.globalAlpha = a * n; sheet(g, PIC.near, NEAR.cam); }
}
function sheet(g, img, C) {      // a layer drawn for one camera, laid where the camera is now
  const z = CAM.k.v / C[0]; g.save(); g.setTransform(PIC.dpr, 0, 0, PIC.dpr, 0, 0); g.drawImage(img, CAM.x.v - C[1] * z, CAM.y.v - C[2] * z, PIC.W * z, PIC.H * z); g.restore();
}
function dots(away) {      // the ring's dots, but for the teams that are on the move
  const n = upTo(WEB.nodes, WEB.year), key = `${n}|${away}|${CAM.k.v}|${CAM.x.v}|${CAM.y.v}`;
  if (key === PIC.dotKey) return; PIC.dotKey = key;
  const g = PIC.dots.getContext('2d'), r = (PIC.W >= 600 ? 1.7 : 1.1) * PIC.s * Math.min(2.4, CAM.k.v ** 0.45);
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, PIC.dots.width, PIC.dots.height); g.setTransform(PIC.dpr * CAM.k.v, 0, 0, PIC.dpr * CAM.k.v, PIC.dpr * CAM.x.v, PIC.dpr * CAM.y.v);
  // (one dot drawn once and stamped, which is many times quicker than four thousand circles)
  const S = PIC.stamp = PIC.stamp || layer(), z = CAM.k.v, px = Math.ceil(r * z * PIC.dpr) + 1, R = px / z / PIC.dpr; S.width = S.height = px * 2; const q = S.getContext('2d'); q.beginPath(); q.arc(px, px, r * z * PIC.dpr, 0, 7); q.fillStyle = NAVY(0.55); q.fill();
  const x0 = -CAM.x.v / z - R, y0 = -CAM.y.v / z - R, x1 = x0 + PIC.W / z + 2 * R, y1 = y0 + PIC.H / z + 2 * R;
  for (let i = 0; i < n; i++) { const nd = WEB.nodes[i]; if (away.includes(nd.c)) continue; const [x, y] = spot(nd, PIC.home[nd.c]); if (x > x0 && x < x1 && y > y0 && y < y1) g.drawImage(S, x - R, y - R, 2 * R, 2 * R); }
}
function disc(g, nd, r, color, ring) { if (r <= 0) return; const [x, y] = spot(nd); r *= PIC.s * Math.min(1.7, CAM.k.v ** 0.25); g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = color; g.fill(); if (ring) { g.strokeStyle = '#fff'; g.lineWidth = 1.5 * PIC.s; g.stroke(); } }
// Words are asked for in order of what matters, and each takes the first free place by its point: what does not fit waits
// until there is room, so more of them come as the picture nears. They fade in and out as they win or lose their place.
const WIDTH = new Map();
let ASK = [];
const say = (id, x, y, text, col, a = 1, mid = false, e = null, me = null) => ASK.push({ id, x, y, text, col, a, mid, e, me });
const tag = (g, nd, text, a = 1) => { const [x, y] = scr(spot(nd)); say(`${nd.t}|${nd.c}`, x, y, text, null, a); };
function words(g, dt) {
  const used = [], keep = new Set(), max = Math.round((PIC.W * PIC.H) / 7000); let going = false, n = 0;
  g.setTransform(PIC.dpr, 0, 0, PIC.dpr, 0, 0); g.font = "600 11.5px 'IBM Plex Sans',sans-serif"; g.lineJoin = 'round';
  RING.forEach((c) => { const P = PIC.pos[c], [x, y] = scr([P.x, P.y]), h = PIC.R * CAM.k.v * ((1 - P.mid) * 0.5 + P.mid * 0.17 * P.r / PIC.R); used.push([x - h, y - h, x + h, y + h]); });      // (never over a logo)
  for (const q of ASK) {
    if (n >= max) break; if (keep.has(q.id) || q.x < 4 || q.y < 4 || q.x > PIC.W - 4 || q.y > PIC.H - 4) continue;
    let w = WIDTH.get(q.text); if (w == null) WIDTH.set(q.text, w = g.measureText(q.text).width); const pad = q.col ? 11 : 0;
    const L = LAB.get(q.id), tries = q.mid ? [[-w / 2, 4], [-w / 2, -8], [-w / 2, 16]] : [[9, 4], [-w - 9 - pad, 4], [-w / 2, -10], [-w / 2, 19]];
    for (const [dx, dy] of L ? [L.at, ...tries] : tries) {
      const b = [q.x + dx - 3, q.y + dy - 11, q.x + dx + w + pad + 3, q.y + dy + 4];
      if (b[0] < 0 || b[2] > PIC.W || b[1] < 0 || b[3] > PIC.H || used.some((u) => b[0] < u[2] && b[2] > u[0] && b[1] < u[3] && b[3] > u[1])) continue;
      used.push(b); keep.add(q.id); n++; const l = L || { a: 0 }; Object.assign(l, { x: q.x + dx, y: q.y + dy, at: [dx, dy], text: q.text, col: q.col, top: q.a, e: q.e, me: q.me }); LAB.set(q.id, l); break;
    }
  }
  LAB.forEach((l, id) => {
    const to = keep.has(id) ? l.top : 0; l.a = CALM ? to : l.a + Math.max(-dt / 0.14, Math.min(dt / 0.2, to - l.a)); if (Math.abs(l.a - to) > 0.01) going = true; if (l.a <= 0.01 && !to) { LAB.delete(id); return; }
    g.globalAlpha = Math.max(0, l.a); g.strokeStyle = 'rgba(255,255,255,.94)'; g.lineWidth = 4.5; const x = l.x + (l.col ? 11 : 0); g.strokeText(l.text, x, l.y); if (l.col) { g.beginPath(); g.arc(l.x + 4, l.y - 4, 3.6, 0, 7); g.fillStyle = l.col; g.stroke(); g.fill(); } g.fillStyle = '#191B1F'; g.fillText(l.text, x, l.y);
  });
  g.globalAlpha = 1; ASK = []; return going;
}
const INK_IN = '#22395A', INK_OUT = '#B0883A';
const threadAt = (e, me, t) => { const ring = !me, a = spot(e.p, ring ? PIC.home[e.p.c] : undefined), b = spot(e.q, ring ? PIC.home[e.q.c] : undefined); return on(a, bend(a, b, ring ? PULL.ring : e.to === me ? PULL.in : PULL.out, e.fan), b, t); };
// close in, a name also says where he went and when
const fuller = (e, me) => CAM.k.v < 3.1 ? nameOf(e.a) : `${nameOf(e.a)} ${me && e.to === me ? 'from' : 'to'} ${club(me && e.to === me ? e.from : e.to, WEB.T[e.t][1])}${me ? '' : `, ${WEB.T[e.t][1].slice(0, 4)}`}`;
function nameThread(e, me, a) {      // on the line itself, nearer the other team, where the lines have spread out
  const t = e.to === me ? 0.3 : 0.7, places = [t, 0.5, 1 - t, 0.15, 0.85, 0.06, 0.94]; let p = null;
  for (const u of places) { const q = scr(threadAt(e, me, u)); if (q[0] > 30 && q[0] < PIC.W - 30 && q[1] > 12 && q[1] < PIC.H - 12) { p = q; break; } }
  if (p) say(`e${e.i}`, p[0], p[1], fuller(e, me), !me || e.to === me ? INK_IN : INK_OUT, a, true, e, me);
}
const NAVY = (a) => `rgba(34,57,90,${a})`, GOLD = (a) => `rgba(176,136,58,${a})`;
function draw(now0, dt) {
  let more = false; const W = WEB, g = $('webCanvas').getContext('2d'), Y = W.year, big = PIC.W >= 600, home = PIC.home;
  const away = RING.filter((k) => POS[k].mid.v > 0.0005 || POS[k].mid.to), dim = V.dim.v, glow = V.glow.v * 1.1;
  const K = CAM.k.v, view = () => g.setTransform(PIC.dpr * K, 0, 0, PIC.dpr * K, PIC.dpr * CAM.x.v, PIC.dpr * CAM.y.v); PIC.s = K ** -0.72;
  g.setTransform(PIC.dpr, 0, 0, PIC.dpr, 0, 0); g.clearRect(0, 0, PIC.W, PIC.H); view(); g.lineCap = 'round';
  RING.forEach((k) => { const P = PIC.pos[k], z = (1 - P.mid) + P.mid * 0.34 * P.r / PIC.R; $('wt-' + k).style.transform = `translate(${P.x * K + CAM.x.v - PIC.R}px,${P.y * K + CAM.y.v - PIC.R}px) scale(${z * K})`; });
  if (V.web.v > 0.004) {
    more = ink(Y - glow, dt || 0.016); web(g, V.web.v * (1 - 0.75 * V.hot.v) * (1 - 0.6 * clamp((K - 1.3) / 2)));
    if (glow > 0.01) {      // the last year or so, each line drawing itself in gold and cooling to navy
      const a = upTo(W.cross, Y - glow), b = upTo(W.cross, Y); g.lineWidth = (big ? 1.2 : 0.9) * PIC.s;
      for (let i = a; i < b; i++) { const e = W.cross[i], u = clamp((Y - e.d) / glow); g.globalAlpha = V.web.v * (1 - u * 0.85); g.strokeStyle = GOLD(1); g.beginPath(); curve(g, spot(e.p, home[e.p.c]), spot(e.q, home[e.q.c]), 0.72, clamp(u * 2.2), e.fan); g.stroke(); }
    }
  }
  if (V.hot.v > 0.01 && HOT) {      // the team under the pointer: all its lines, or those it shares with the team in the middle
    const c = SEL.team, L = W.mine[HOT].filter((e) => e.d <= Y && (!c || e.from === c || e.to === c)), me = c || HOT; g.globalAlpha = V.hot.v;
    if (c) threads(g, L, c, 0.7); else { strokes(g, L.filter((e) => e.to === me), NAVY(0.4), 0.9, 2, 0.72, 1, home); strokes(g, L.filter((e) => e.from === me), GOLD(0.55), 0.9, 2, 0.72, 1, home); }
    L.slice().sort((a, b) => b.v - a.v).slice(0, 60).forEach((e) => nameThread(e, c, V.hot.v));
  }
  LAB.forEach((l) => { if (!l.e) return; g.globalAlpha = l.a; if (l.me) threads(g, [l.e], l.me, 0.5); else { g.beginPath(); curve(g, spot(l.e.p, home[l.e.p.c]), spot(l.e.q, home[l.e.q.c]), PULL.ring, 1, l.e.fan); g.strokeStyle = NAVY(0.8); g.lineWidth = (0.8 + wide(l.e) * 0.45) * PIC.s; g.stroke(); } }); g.globalAlpha = 1;      // a line with its name showing is drawn dark, so the two read together
  g.globalAlpha = V.ring.v; dots(away); sheet(g, PIC.dots, [K, CAM.x.v, CAM.y.v]);
  away.forEach((c) => {
    const m = PIC.pos[c].mid, mine = W.mine[c].slice(0, upTo(W.mine[c], Y)), hush = (1 - 0.72 * dim) * (1 - 0.6 * V.hot.v);
    g.globalAlpha = m * m * hush;
    threads(g, mine, c, 0.2);
    g.globalAlpha = m * m * m * (1 - dim); if (g.globalAlpha > 0.01) { g.strokeStyle = NAVY(0.38); W.links[c].forEach((e) => { if (e.q.d <= Y) { g.lineWidth = wide(e) * 1.1 * PIC.s; g.beginPath(); arc(g, e); g.stroke(); } }); }
    g.globalAlpha = 1; const col = NAVY(0.55 + 0.3 * m - 0.62 * dim * m);
    W.by[c].forEach((nd) => { if (nd.d <= Y) disc(g, nd, (big ? 1.7 : 1.1) * (1 - m) + m * ((big ? 3 : 2.4) + Math.min(3, nd.k * 0.28)) * (PLAYING ? pop(clamp((Y - nd.d) * 1.6)) : 1), col); });
    const say1 = clamp((m - 0.7) / 0.3) * (1 - dim); g.globalAlpha = 1;
    if (say1 > 0.01 && c === SEL.team) {
      [1980, 1990, 2000, 2010, 2020].forEach((d) => { const nd = W.by[c].find((x) => x.y >= d); if (nd && nd.d <= Y) tag(g, nd, String(nd.y), say1); });
      if (V.hot.v < 0.5) { const top = mine.slice().sort((a, b) => b.v - a.v); top.slice(0, Math.round((big ? 14 : 7) * K ** 1.7)).forEach((e) => nameThread(e, c, say1)); }
      if (K > 1.8) W.links[c].filter((e) => e.q.d <= Y).sort((a, b) => b.v - a.v).slice(0, Math.round(12 * K)).forEach((e) => nameArc(e, INK_IN, say1));
      if (K > 2.2) W.by[c].forEach((nd) => { if (nd.d <= Y) tag(g, nd, mon(W.T[nd.t][1]), say1); });
    }
  });
  LIT.forEach((L) => { if (L.a > 0 && L.u > 0) { g.globalAlpha = L.a; (L.sel.a != null ? hops : grow)(g, L); } });
  // near the ring, the lines and dots in view say what they are, the players who gave the most first
  if (!SEL.team && SEL.a == null && K > 1.5 && !PLAYING && V.web.v > 0.6 && V.hot.v < 0.5) {
    let n = 0; for (const e of W.big) { if (n >= (big ? 26 : 13)) break; if (e.d > Y) continue; e.lp = e.lp || {}; const q = e.lp[PIC.W] = e.lp[PIC.W] || threadAt(e, null, 0.12 + 0.76 * ((e.i * 0.618) % 1)), [x, y] = scr(q); if (x > 20 && x < PIC.W - 20 && y > 10 && y < PIC.H - 10) { n++; say(`e${e.i}`, x, y, fuller(e), INK_IN, 1, true, e); } }
    if (K > 3) for (let i = upTo(W.nodes, Y) - 1; i >= 0; i--) { const nd = W.nodes[i], [x, y] = scr(spot(nd)); if (x > 0 && x < PIC.W && y > 0 && y < PIC.H) say(`${nd.t}|${nd.c}`, x, y, mon(W.T[nd.t][1])); }
  }
  if (PICK) { const e = PICK, me = SEL.team, a = spot(e.p, me ? undefined : home[e.p.c]), b = spot(e.q, me ? undefined : home[e.q.c]); view(); g.globalAlpha = 1; for (const [w, col] of [[7, '#fff'], [3.4, me && e.from === me ? INK_OUT : INK_IN]]) { g.beginPath(); curve(g, a, b, !me ? PULL.ring : e.to === me ? PULL.in : PULL.out, 1, e.fan); g.strokeStyle = col; g.lineWidth = w * PIC.s; g.stroke(); } }
  g.globalAlpha = 1; more = words(g, dt || 0.016) || more;
  const now = LIT.find((L) => !L.out), seen = SEL.a != null ? now && now.seen : SEL.t != null ? new Set(teamsIn(SEL.t)) : null;
  RING.forEach((k) => $('wt-' + k).classList.toggle('off', SEL.a != null ? !(seen && seen.has(k)) : !!seen && !seen.has(k)));
  return more;
}
function nameArc(e, col, a) {      // at the middle of the link, or wherever along it is in view
  const P = PIC.pos[e.p.c], [r0, a0] = polar(e.p), [r1, a1] = polar(e.q);
  for (const u of [0.5, 0.35, 0.65, 0.2, 0.8, 0.08, 0.92]) {
    const r = r0 + (r1 - r0) * u + P.r * 0.05 * Math.sin(Math.PI * u) * Math.min(2, a1 - a0), th = a0 + (a1 - a0) * u, [x, y] = scr([P.x + r * Math.cos(th), P.y + r * Math.sin(th)]);
    if (x > 40 && x < PIC.W - 40 && y > 12 && y < PIC.H - 12) return say(`s${e.i}`, x, y, nameOf(WEB.S.out[e.i]), col, a, true);
  }
}
// a tree or a chain, drawn outward from where it starts, as time passed along the spiral
function grow(g, L) {
  const W = WEB, { t, team: c, chain } = L.sel, at = (x) => W.at.get(`${x}|${c}`), u = ease(L.u), said = L.out ? 0 : 1;
  if (!L.fw) {
    const I = chain ? new Set(W.D.chains[c]) : L.fwd; L.fw = W.links[c].filter((e) => I.has(e.i)); L.bw = chain ? [] : W.links[c].filter((e) => L.back.has(e.i));
    L.start = chain ? Math.min(...L.fw.map((e) => e.p.i)) : at(t).i; L.hi = Math.max(L.start, ...L.fw.map((e) => e.q.i)); L.lo = Math.min(L.start, ...L.bw.map((e) => e.p.i));
    const N = (E, col) => [...new Set(E.flatMap((e) => [e.p, e.q]))].filter((nd) => chain || nd.t !== t).map((nd) => [nd, col]);
    L.nodes = [...N(L.bw, '#B0883A'), ...N(L.fw, '#22395A')]; const years = new Set(chain ? [] : [at(t).y]);
    L.tags = L.nodes.slice().sort((a, b) => (chain ? a[0].i - b[0].i : b[0].k - a[0].k)).filter(([nd]) => !years.has(nd.y) && years.add(nd.y)); if (chain) L.tags.unshift(L.tags.pop());
  }
  const F = L.start + (L.hi - L.start) * u, B = L.start - (L.start - L.lo) * u, heads = [];
  const run = (E, col, fwd) => { g.strokeStyle = col; E.forEach((e) => { g.lineWidth = (1.4 + wide(e)) * PIC.s; const span = e.q.i - e.p.i || 1, p = fwd ? clamp((F - e.p.i) / span) : clamp((e.q.i - B) / span); if (p <= 0) return; g.beginPath(); const end = fwd ? arc(g, e, 0, p) : arc(g, e, 1, 1 - p); g.stroke(); if (p < 1 && L.u < 1) heads.push(end); }); };
  if (!chain) {
    const hot = W.mine[c].filter((e) => e.t === t), k = ease(clamp(L.u * 3.2));
threads(g, hot, c, 0.72, k); if (k >= 1 && said) hot.slice().sort((a, b) => b.v - a.v).slice(0, PIC.W >= 600 || CAM.k.v > 1.6 ? 99 : 4).forEach((e) => nameThread(e, c, 1));
  }
  run(L.bw, '#B0883A', false); run(L.fw, '#22395A', true);
  const near = Math.max(2, (L.hi - L.lo) * 0.05), come = (nd) => (L.u >= 1 ? 1 : clamp((nd.i >= L.start ? F - nd.i : nd.i - B) / near + (nd.i === L.start ? 1 : 0)));
  L.nodes.forEach(([nd, col]) => disc(g, nd, 5.2 * pop(come(nd)), col, true));
  heads.forEach(([x, y]) => { g.beginPath(); g.arc(x, y, 3.6 * PIC.s, 0, 7); g.fillStyle = '#C2A263'; g.fill(); });
  if (!chain) {
    const nd = at(t), [x, y] = spot(nd), k = clamp(L.u * 2.4);
    if (k < 1) { g.beginPath(); g.arc(x, y, (8 + 22 * k) * PIC.s, 0, 7); g.strokeStyle = `rgba(188,58,44,${0.5 * (1 - k)})`; g.lineWidth = 2 * PIC.s; g.stroke(); }
    disc(g, nd, 8 * pop(clamp(L.u * 5)), '#BC3A2C', true); if (said) { const [x1, y1] = scr([x, y]); ASK.unshift({ id: `${t}|${c}`, x: x1, y: y1, text: mon(W.T[t][1]), col: null, a: 1 }); }
  }
  if (!said) return;
  // each link is named for the piece that makes it, the bigger names first; then the years
  const arcs = [...L.bw.map((e) => [e, INK_OUT]), ...L.fw.map((e) => [e, INK_IN])].filter(([e]) => L.u >= 1 || come(e.p) >= 1 && come(e.q) >= 1).sort((a, b) => b[0].v - a[0].v), top = Math.round((PIC.W >= 600 ? 12 : 5) * CAM.k.v ** 1.5);
  arcs.slice(0, top).forEach(([e, col]) => nameArc(e, col, 1));
  L.tags.forEach(([nd]) => { if (come(nd) > 0.4) tag(g, nd, CAM.k.v > 2 ? mon(W.T[nd.t][1]) : String(nd.y)); });
  arcs.slice(top).forEach(([e, col]) => { if (CAM.k.v > 2) nameArc(e, col, 1); });
}
// one piece, team to team, a trade at a time
function hops(g, L) {
  const P = L.path = L.path || path(L.sel.a), k = L.u * P.length; L.seen = new Set(P.length ? [P[0].from] : []);
  const nums = [], z0 = PIC.s;
  P.forEach((e, i) => {
    const u = ease(clamp(k - i)); if (u <= 0) return; g.lineCap = 'round'; if (u > 0.8) L.seen.add(e.to);
    const A = PIC.pos[e.from], B = PIC.pos[e.to], cx = (A.x + B.x) / 2 + (PIC.W / 2 - (A.x + B.x) / 2) * 0.55, cy = (A.y + B.y) / 2 + (PIC.H / 2 - (A.y + B.y) / 2) * 0.55 + (i % 2 ? 10 : -10);
    const off = (Q, d) => { const l = Math.hypot(cx - Q.x, cy - Q.y) || 1; return [Q.x + (cx - Q.x) / l * (Q.r + d), Q.y + (cy - Q.y) / l * (Q.r + d)]; }, a = off(A, 2), b = off(B, 7);
    const p = [a[0] + (cx - a[0]) * u, a[1] + (cy - a[1]) * u], q = [cx + (b[0] - cx) * u, cy + (b[1] - cy) * u], z = [p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u], h = Math.atan2(q[1] - p[1], q[0] - p[0]);
    g.beginPath(); g.moveTo(a[0], a[1]); g.quadraticCurveTo(p[0], p[1], z[0], z[1]); g.strokeStyle = '#22395A'; g.lineWidth = 2.6 * z0; g.stroke();
    if (u < 1) { g.beginPath(); g.arc(z[0], z[1], 5 * z0, 0, 7); g.fillStyle = '#C2A263'; g.fill(); } else { g.beginPath(); g.moveTo(z[0] + 6 * z0 * Math.cos(h), z[1] + 6 * z0 * Math.sin(h)); g.lineTo(z[0] + 7 * z0 * Math.cos(h + 2.3), z[1] + 7 * z0 * Math.sin(h + 2.3)); g.lineTo(z[0] + 7 * z0 * Math.cos(h - 2.3), z[1] + 7 * z0 * Math.sin(h - 2.3)); g.fillStyle = '#22395A'; g.fill(); }
    nums.push([0.25 * a[0] + 0.5 * cx + 0.25 * b[0], 0.25 * a[1] + 0.5 * cy + 0.25 * b[1], i + 1, pop(clamp((u - 0.5) * 2.4))]);
  });
  nums.forEach(([x, y, n, s]) => { if (s <= 0) return; g.save(); g.setTransform(PIC.dpr, 0, 0, PIC.dpr, 0, 0); [x, y] = scr([x, y]); g.beginPath(); g.arc(x, y, 10 * s, 0, 7); g.fillStyle = '#C2A263'; g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 2; g.stroke(); if (s < 0.6) { g.restore(); return; } g.font = "600 12px 'IBM Plex Mono',monospace"; g.fillStyle = '#191B1F'; g.textAlign = 'center'; g.fillText(n, x, y + 4); g.restore(); });
}

// ---- the words beside it
const count = (n, one, many) => `${n.toLocaleString('en-US')} ${n === 1 ? one : many || one + 's'}`;
const pick = (L) => L.slice().sort((x, y) => WEB.A[x][1] - WEB.A[y][1]);
const gotBy = (t, c) => pick((WEB.into.get(`${t}|${c}`) || []).map((i) => WEB.S.in[i]));
const sentBy = (t, c) => pick((WEB.out.get(`${t}|${c}`) || []).map((i) => WEB.S.out[i]));
const few = (L, n = 3) => (L.length > n + 1 ? `${L.slice(0, n).map((a) => esc(nameOf(a))).join(', ')} and ${L.length - n} more` : listed(L.map((a) => esc(nameOf(a)))));
function webNode(i, seen, depth) {      // a stay in the shape the trails on a GM's page have, so both are drawn the same way
  const S = WEB.S, a = S.out[i], n = { name: nameOf(a), follow: a, player_id: WEB.A[a][2] || null, kind: ['player', 'pick', 'swap'][WEB.A[a][1]], from: S.from[i] || S.to[i], to: S.to[i], points: S.pts[i] || 0, who: nick(S.team[i], S.from[i] || S.to[i] || WEB.D.through) };
  if (S.in[i] !== a) n.via = nameOf(S.in[i]) + (S.no[i] ? `, No. ${S.no[i]}` : '');
  if (S.went[i] === 'here') n.here = true; else if (S.went[i]) n.fate = S.went[i];
  const t = S.t1[i], c = S.team[i];
  if (t >= 0) {
    const to = (WEB.sent.get(i) || {}).to;
    n.trade = { date: S.to[i], to: to ? club(to, S.to[i]) : 'another team', with: sentBy(t, c).filter((x) => x !== a).map(nameOf) };
    if (seen.has(t)) n.trade.told = true;
    else if (!(WEB.into.get(`${t}|${c}`) || []).length) n.trade.more = ' for cash or considerations';
    else if (!depth) n.trade.more = ` · ${go(t, c, 'follow it on')}`;
    else { seen.add(t); n.trade.got = WEB.into.get(`${t}|${c}`).map((j) => webNode(j, seen, depth - 1)); }
  }
  return n;
}
function tradeCard(t, c) {
  const [, date, extra] = WEB.T[t], S = WEB.S, seen = new Set([t]), got = (WEB.into.get(`${t}|${c}`) || []).map((i) => webNode(i, seen, 3)), sent = WEB.out.get(`${t}|${c}`) || [], teams = teamsIn(t), { B, F } = lineage(t, c);
  const src = (i) => { const p = S.t0[i], nm = `${nameOf(S.out[i])}${S.in[i] !== S.out[i] ? ` (the ${nameOf(S.in[i])})` : ''}`; return `<li><span class="pn">${follow(S.out[i], nm)}</span><span class="ts">${p >= 0 ? `from the ${go(p, c, mon(WEB.T[p][1]))} trade with ${listed(others(p, c).map((d) => the(d, WEB.T[p][1])))}` : `${esc(S.came[i])}${S.from[i] && !/1979|on file/.test(S.came[i]) ? `, ${mon(S.from[i])}` : ''}`}</span></li>`; };
  return `<h3 class="wh">${mon(date)}</h3><div class="legs">${teams.map((k) => `<div class="leg"><b>${esc(club(k, date))} got</b>${gotBy(t, k).length ? `<ul>${gotBy(t, k).map((a) => { const x = (WEB.into.get(`${t}|${k}`) || []).find((n) => S.in[n] === a), o = x == null ? a : S.out[x]; return `<li class="pc"><span>${follow(a, nameOf(a))}${o !== a ? `<span class="ts">became ${esc(nameOf(o))}</span>` : ''}</span>${x == null ? '' : gave(S.pts[x], nick(k, date))}</li>`; }).join('')}</ul>` : '<p class="less">No player or pick.</p>'}</div>`).join('')}</div><p class="cap">A plus or minus is the wins above a replacement player a piece gave the team named under it, until that team moved on from him.</p>${extra.length ? `<p class="ts">Also in the trade: ${listed(extra.map((x) => ({ cons: 'other considerations', staff: 'a coach or executive', exception: 'a trade exception' }[x] || x)))}.</p>` : ''}
    ${teams.length > 1 ? `<div class="chips" style="margin-top:14px">${teams.map((k) => `<button class="chip" type="button" aria-pressed="${k === c}" data-t="${t}" data-c="${k}">${esc(team(k))}'s side</button>`).join('')}</div>` : ''}
    <p class="cap">${B.size > 1 || F.size > 1 ? `Lit up: ${[B.size > 1 && `${count(B.size - 1, 'earlier trade')} that led here`, F.size > 1 && `${count(F.size - 1, 'later trade')} that came out of it`].filter(Boolean).join(', and ')}.` : 'No other trade leads here or comes out of it.'}</p>
    <h3 class="sh2">What ${the(c, date)} got, and what became of it</h3>${got.length ? pieces(got) : '<p class="less">No player or pick.</p>'}
    ${sent.length ? `<h3 class="sh2">Where what they sent came from</h3><ul class="tl">${sent.map(src).join('')}</ul>` : ''}`;
}
let WLIST = 8;
function teamCard(c) {
  const L = WEB.by[c], p = new Map(); L.forEach((nd) => others(nd.t, c).forEach((d) => p.set(d, (p.get(d) || 0) + 1)));
  const top = [...p].sort((a, b) => b[1] - a[1]), ch = WEB.D.chains[c], rows = L.slice().reverse();
  return `<h3 class="wh">${esc(club(c, WEB.D.through))}</h3><p class="cap">${count(L.length, 'trade')} since 1979${WEB.D.names[c].length > 1 ? `, counting its years as the ${listed([...new Set(WEB.D.names[c].slice(0, -1).map((x) => esc(x[1])))])}` : ''}. Most often with ${listed(top.slice(0, 3).map(([d, n]) => `${esc(team(d))} (${n})`))}.</p>
    ${ch ? chainRow(c) : ''}
    <h3 class="sh2">Its trades, newest first</h3><ul class="tl">${rows.slice(0, WLIST).map((nd) => `<li><button class="tr" type="button" data-t="${nd.t}" data-c="${c}"><span class="ts">${mon(WEB.T[nd.t][1])}, with ${listed(others(nd.t, c).map((d) => the(d, WEB.T[nd.t][1])))}</span><span>Got ${few(gotBy(nd.t, c)) || 'no player or pick'}</span><span class="less">Sent ${few(sentBy(nd.t, c)) || 'no player or pick'}</span></button></li>`).join('')}</ul>${rows.length > WLIST ? `<button class="more" type="button" id="webMore">Show all ${rows.length}</button>` : ''}`;
}
const chainEnds = (c) => { const I = WEB.D.chains[c], S = WEB.S; return { n: I.length - 1, a: nameOf(S.out[I[0]]), y: S.to[I[0]].slice(0, 4), z: nameOf(S.out[I[I.length - 1]]), via: I.slice(1, -1).filter((i) => (S.pts[i] || 0) > 0).sort((x, y) => S.pts[y] - S.pts[x]).slice(0, 3).sort((x, y) => x - y).map((i) => nameOf(S.out[i])) }; };
const chainRow = (c) => { const e = chainEnds(c); return `<button class="chain" type="button" data-chain="${c}"><img class="logo" src="${logoUrl(c)}" alt="" data-code="${c}"><span><b>${esc(e.a)} to ${esc(e.z)}</b><span class="ts">${count(e.n, 'trade')} since ${e.y}${e.via.length ? `, by way of ${listed(e.via.map(esc))}` : ''}</span></span></button>`; };
function chainCard(c) {
  const S = WEB.S, I = WEB.D.chains[c], e = chainEnds(c);
  return `<h3 class="wh">${esc(e.a)} to ${esc(e.z)}</h3><p class="cap">${esc(team(c))}'s longest chain: ${count(e.n, 'trade')} in a row, each sending out a piece the one before brought in. Most of these trades had other pieces in them too. A plus or minus is what the piece gave the ${esc(nick(c, WEB.D.through))}.</p><ol class="run">${I.map((i, k) => `<li><div class="pc"><div><span class="pn">${follow(S.out[i], nameOf(S.out[i]))}</span><span class="ts">${S.in[i] !== S.out[i] ? `from the ${esc(nameOf(S.in[i]))}${S.no[i] ? `, No. ${S.no[i]}` : ''} · ` : ''}${k === 0 ? `${esc(S.came[i] || '')}${S.from[i] ? ` ${S.from[i].slice(0, 4)}` : ''}` : S.went[i] === 'here' ? `<b class="here">${WEB.A[S.out[i]][1] ? 'still owned' : 'still on the team'}</b>` : `${S.from[i].slice(0, 4)}${S.to[i].slice(0, 4) !== S.from[i].slice(0, 4) ? ` to ${S.to[i].slice(0, 4)}` : ''}`}</span></div>${gave(S.pts[i], nick(c, S.from[i] || S.to[i] || WEB.D.through))}</div>${S.t1[i] >= 0 ? `<p class="sh">${go(S.t1[i], c, mon(S.to[i]))} traded to ${the((WEB.sent.get(i) || {}).to || c, S.to[i])} for</p>` : ''}</li>`).join('')}</ol>`;
}
function pathCard(a) {
  const L = path(a), id = WEB.A[a][2], S = WEB.S, man = WEB.same.get(a);
  return `<h3 class="wh">${esc(nameOf(a))}</h3><p class="cap">${man != null ? `Became ${follow(man, nameOf(man))}. ` : ''}Traded ${L.length === 1 ? 'once' : L.length === 2 ? 'twice' : `${L.length} times`}${id ? ` · ${pl(id, 'NBA Savant page')}` : ''}</p><ol class="run">${L.map((e, i) => `<li><i class="no">${i + 1}</i><div class="pc"><div><span class="pn">${go(e.t, e.to, `${esc(club(e.from, WEB.T[e.t][1]))} to ${esc(club(e.to, WEB.T[e.t][1]))}`)}</span><span class="ts">${mon(WEB.T[e.t][1])}${e.a !== a ? ` · as the ${esc(nameOf(e.a))}` : ''} · for ${few(gotBy(e.t, e.from)) || 'no player or pick'}</span></div>${(() => { const j = (WEB.into.get(`${e.t}|${e.to}`) || []).find((x) => S.in[x] === e.a), v = j == null ? 0 : S.pts[j] || 0; return gave(v, nick(e.to, WEB.T[e.t][1])); })()}</div></li>`).join('')}</ol><p class="cap">A plus or minus is what he gave the team named under it, the one that got him in that trade, until he left.</p>`;
}
function homeCard() {
  const D = WEB.D, L = Object.keys(D.chains).sort((a, b) => D.chains[b].length - D.chains[a].length), many = new Map(); WEB.cross.forEach((e) => { if (WEB.A[e.a][1] === 0) many.set(e.a, (many.get(e.a) || 0) + 1); });
  const most = [...many].sort((a, b) => b[1] - a[1] || (nameOf(a[0]) < nameOf(b[0]) ? -1 : 1)).slice(0, 6);
  return `<p class="lead">${count(D.trades.length, 'trade')}, ${D.moves.toLocaleString('en-US')} times a player or pick changed teams. Follow the pieces and ${D.joined.toLocaleString('en-US')} of those trades join into one web.</p><p class="cap">Tap a team to bring its trades to the middle, then tap a dot to light up its tree.</p>
    <h3 class="sh2">The longest chains</h3><p class="less">Trade after trade, each sending out a piece the last one brought in, down to something the team has today.</p>${L.slice(0, 5).map(chainRow).join('')}
    <h3 class="sh2">Traded the most</h3><p class="cap">${most.map(([a, n]) => `${follow(a, nameOf(a))} ${n}`).join(' · ')}</p>`;
}

// ---- the tab
function webTab(h) {
  if (!WEB) {
    // The meter sits in the empty web itself: on a phone the card below it is off the screen.
    if (!$('webWait')) $('webBox').insertAdjacentHTML('beforeend', '<div id="webWait"><wce-loading size="sm" label="Loading every trade since 1979">Loading…</wce-loading></div>');
    const up = () => $('webWait')?.remove();
    return load('web.json').then((D) => { up(); WEB = webData(D); const r = $('webYear'); r.min = 1979; r.max = WEB.end; r.step = 'any'; r.value = WEB.end; if (!$('web').hidden) webTab(location.hash.slice(4)); })
      .catch((e) => { up(); $('webCard').innerHTML = `<p class="cap">The trade web could not be loaded (${esc(e.message)}). Try again in a minute.</p>`; });
  }
  const q = Object.fromEntries(h.replace(/^=/, 'team=').split('&').filter(Boolean).map((x) => x.split('=').map(decodeURIComponent))), was = SEL.team;
  SEL = {};
  if (RING.includes(q.team)) SEL.team = q.team;
  if (q.t && SEL.team) { const t = WEB.T.findIndex((x) => x[0] === `tx:${q.t}`); if (WEB.at.has(`${t}|${SEL.team}`)) SEL.t = t; }
  if (q.chain && WEB.D.chains[SEL.team]) SEL.chain = true;
  if (q.p) { const a = WEB.A.findIndex((x) => String(x[2] || x[3]) === q.p); if (a >= 0) SEL = { a }; }
  const { team: c, t, a, chain } = SEL, lit = t != null || a != null || chain, first = !PIC.W;
  if (c !== was) WLIST = 8;
  if (PLAYING) play(false);
  if (lit || c !== was) setYear(WEB.end);                 // a tree is always the whole tree
  $('webBack').hidden = !c && a == null; $('webBack').textContent = t != null || chain ? team(c) : 'All teams'; $('webReset').hidden = !lit; $('webBar').classList.toggle('sel', !!c || a != null);
  $('webTime').classList.toggle('lit', lit); $('webPlay').textContent = lit ? 'Replay' : 'Play';
  now();
  $('webKey').innerHTML = t != null ? '<span><i style="--c:#BC3A2C"></i>This trade</span><span><i style="--c:#B0883A"></i>What led to it</span><span><i style="--c:#22395A"></i>What came of it</span>' : chain ? '<span>Clockwise from the logo, oldest to newest. Each link is named for the piece that makes it.</span>' : a != null ? '<span>Numbered in order</span>' : c ? '<span><i style="--c:#22395A"></i>Came in</span><span><i style="--c:#B0883A"></i>Sent out</span><span>Thicker: gave the team more</span><span>Curves around the logo: the piece that links two trades</span>' : '<span>Each line is one player or pick going to a new team. Tap a line to see who, and zoom in to read the names.</span>';
  const card = $('webCard'); if (window.innerWidth < 900) { card.style.minHeight = card.offsetHeight + 'px'; setTimeout(() => { card.style.minHeight = ''; }, 900); }      // (so the page does not jump while the words change)
  card.innerHTML = a != null ? pathCard(a) : t != null ? tradeCard(t, c) : chain ? chainCard(c) : c ? teamCard(c) : homeCard();
  if (!CALM && card.animate) card.animate([{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }], { duration: 320, easing: 'cubic-bezier(.2,.7,.2,1)' });
  move();
  card.scrollTop = 0; card.style.maxHeight = window.innerWidth >= 900 ? $('webBox').parentNode.offsetHeight + 'px' : '';
  if (first && !c && !lit && !CALM) { INTRO = true; setYear(1979); play(true); }      // the first look: the web weaves itself, once
}
// the strip over the picture: what is lit, and a step to the trade before or after it
function now() {
  const { team: c, t, a, chain } = SEL, L = c && WEB.by[c], i = t != null ? WEB.at.get(`${t}|${c}`).i : L ? L.length : 0;
  $('webOld').hidden = $('webNew').hidden = !c || !!chain; $('webOld').disabled = i <= 0; $('webNew').disabled = !L || i >= L.length - 1;
  $('webNow').innerHTML = t != null ? `<b>${mon(WEB.T[t][1])}</b><span class="ts">${i + 1} of ${L.length}, with ${listed(others(t, c).map((d) => esc(team(d))))}</span>` : chain ? `<b>${esc(team(c))}'s longest chain</b><span class="ts">${count(WEB.D.chains[c].length - 1, 'trade')} in a row</span>` : a != null ? `<b>${esc(nameOf(a))}</b><span class="ts">${count(path(a).length, 'trade')}</span>` : c ? `<b>${esc(team(c))}</b><span class="ts">${count(L.length, 'trade')}</span>` : '';
}
function stepTrade(k) { const { team: c, t } = SEL; if (!c || SEL.chain) return; const L = WEB.by[c], i = (t != null ? WEB.at.get(`${t}|${c}`).i : k < 0 ? L.length : -1) + k; if (L[i]) replaceGo(tradeHash(L[i].t, c), t != null); }
function setYear(y) { WEB.year = Math.min(WEB.end, y); $('webYear').value = WEB.year; $('webYearN').textContent = Math.min(WEB.y1, Math.floor(WEB.year)); }
const replaceGo = (h, same) => { if (!same) return webGo(h); history.replaceState(null, '', '#web' + h); webTab(h); };      // stepping leaves one entry behind, so Back goes back to the team
const webGo = (h) => { location.hash = 'web' + h; };
const pieceHash = (a) => `&p=${encodeURIComponent(WEB.A[a][2] || WEB.A[a][3])}`;
const tradeHash = (t, c) => `=${c}&t=${encodeURIComponent(WEB.T[t][0].slice(3))}`;
function play(on) {
  if (on && (SEL.t != null || SEL.chain || SEL.a != null)) { LIT.forEach((L) => { L.out = true; }); light(150); return wake(); }
  if (on && WEB.year >= WEB.end) setYear(1979);
  PLAYING = on; if (!on) INTRO = false; V.glow.to = on && !INTRO ? 1 : 0;
  $('webPlay').textContent = on ? 'Pause' : SEL.t != null || SEL.chain || SEL.a != null ? 'Replay' : 'Play'; wake();
}
function webStart() {
  $('webTeams').innerHTML = RING.map((c) => `<button type="button" class="wt" id="wt-${c}" data-c="${c}" aria-label="${esc(team(c))}"><img class="logo" src="${logoUrl(c)}" alt="" data-code="${c}"></button>`).join('');
  $('webTeams').addEventListener('click', (e) => { const b = e.target.closest('.wt'); if (b && WEB) webGo(b.dataset.c === SEL.team && SEL.t == null && !SEL.chain ? '' : `=${b.dataset.c}`); });
  $('webBack').addEventListener('click', () => webGo(SEL.t != null || SEL.chain ? `=${SEL.team}` : ''));
  $('webReset').addEventListener('click', () => { clear(); look(1, 0, 0, true); webGo(''); });      // straight back to the whole web, from however deep
  $('webYear').addEventListener('input', (e) => { if (WEB) { if (PLAYING) play(false); setYear(+e.target.value); wake(); } });
  $('webPlay').addEventListener('click', () => WEB && play(!PLAYING));
  $('webOld').addEventListener('click', () => stepTrade(-1)); $('webNew').addEventListener('click', () => stepTrade(1));
  document.addEventListener('keydown', (e) => {
    if ($('web').hidden || !WEB || e.target.closest('input,textarea')) return;
    if (e.key === 'ArrowLeft') stepTrade(-1); else if (e.key === 'ArrowRight') stepTrade(1); else if (e.key === '+' || e.key === '=') $('webIn').click(); else if (e.key === '-') $('webOut').click(); else if (e.key === 'Escape' && $('expl').hidden && (SEL.team || SEL.a != null)) $('webBack').click();
  });
  let over = 0; const heat = (c) => { clearTimeout(over); over = setTimeout(() => { if (!WEB || PLAYING || SEL.a != null || SEL.t != null || SEL.chain || c === SEL.team) c = null; if (c) HOT = c; V.hot.to = c ? 1 : 0; wake(); }, c ? 90 : 40); };
  RING.forEach((c) => { const b = $('wt-' + c); b.addEventListener('pointerenter', (e) => { if (e.pointerType === 'mouse') heat(c); }); b.addEventListener('pointerleave', () => heat(null)); });
  $('webCard').addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.id === 'webMore') { WLIST = Infinity; $('webCard').innerHTML = teamCard(SEL.team); return; }
    webGo(b.dataset.chain ? `=${b.dataset.chain}&chain=1` : b.dataset.t ? tradeHash(+b.dataset.t, b.dataset.c) : pieceHash(+b.dataset.a));
    const top = $('webBox').getBoundingClientRect().top; if (top < 0) window.scrollBy({ top: top - 70, behavior: CALM ? 'auto' : 'smooth' });
  });
  const cv = $('webCanvas'), box = $('webBox'), xy = (e) => { const r = box.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const dotAt = ([x, y], d) => {      // the nearest dot that can be opened
    if (!SEL.team && (CAM.k.v < 1.7 || SEL.a != null)) return null;
    let best = null, bd = d; (SEL.team ? WEB.by[SEL.team] : WEB.nodes).forEach((nd) => { if (nd.d > WEB.year) return; const [a, b] = scr(spot(nd)), q = Math.hypot(a - x, b - y); if (q < bd) { bd = q; best = nd; } });
    return best;
  };
  const lineAt = ([x, y], d) => {      // the nearest line, a thick one a little easier to hit
    if (SEL.a != null || SEL.chain) return null;
    const c = SEL.team, L = SEL.t != null ? WEB.mine[c].filter((e) => e.t === SEL.t) : HOT && V.hot.to ? WEB.mine[HOT].filter((e) => !c || e.from === c || e.to === c) : c ? WEB.mine[c] : WEB.cross; let best = null, bd = d;
    const px = (x - CAM.x.v) / CAM.k.v, py = (y - CAM.y.v) / CAM.k.v, z = CAM.k.v;
    for (const e of L) {
      if (e.d > WEB.year) break; const a = spot(e.p), b = spot(e.q), m = bend(a, b, !c ? PULL.ring : e.to === c ? PULL.in : PULL.out, e.fan), R = d / z;
      if (px < Math.min(a[0], b[0], m[0]) - R || px > Math.max(a[0], b[0], m[0]) + R || py < Math.min(a[1], b[1], m[1]) - R || py > Math.max(a[1], b[1], m[1]) + R) continue;
      let p = a; for (let i = 1; i <= 14; i++) { const n = on(a, m, b, i / 14), dx = n[0] - p[0], dy = n[1] - p[1], u = clamp(((px - p[0]) * dx + (py - p[1]) * dy) / (dx * dx + dy * dy || 1)), q = Math.hypot(px - p[0] - u * dx, py - p[1] - u * dy) * z - Math.min(2, e.v / 300); if (q < bd) { bd = q; best = e; } p = n; }
    }
    return best;
  };
  const show = (html, [x, y], act) => { const T = $('webTip'); T.innerHTML = html; T.classList.toggle('act', !!act); T.hidden = false; const w = T.offsetWidth, h = T.offsetHeight; T.style.left = Math.max(0, Math.min(PIC.W - w, x - w / 2)) + 'px'; T.style.top = (y + 18 + h > PIC.H ? Math.max(0, y - h - 14) : y + 18) + 'px'; };
  const clear = () => { $('webTip').hidden = true; if (PICK) { PICK = null; wake(); } };
  const lineText = (e) => { const v = Math.round(e.v); return `<b>${esc(nameOf(e.a))}</b><br>${esc(club(e.from, WEB.T[e.t][1]))} to ${esc(club(e.to, WEB.T[e.t][1]))}, ${mon(WEB.T[e.t][1])}${sgn(v) !== '0' ? `<br><span class="ts">Gave the ${esc(nick(e.to, WEB.T[e.t][1]))} ${sgn(v)} wins</span>` : ''}`; };
  const tap = (e) => {
    if (!WEB) return; const p = xy(e), touch = e.pointerType !== 'mouse', nd = dotAt(p, touch ? 20 : 13); clear();
    if (nd) return webGo(tradeHash(nd.t, nd.c));
    const l = lineAt(p, touch ? 16 : 8); if (!l) return;
    PICK = l; wake(); show(`${lineText(l)}<span class="acts"><button type="button" data-a="${l.a}">Follow</button>${SEL.t === l.t ? '' : `<button type="button" data-t="${l.t}" data-c="${SEL.team || l.to}">See trade</button>`}</span>`, p, true);
  };
  $('webTip').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) webGo(b.dataset.t ? tradeHash(+b.dataset.t, b.dataset.c) : pieceHash(+b.dataset.a)); });
  // fingers and mouse: one drags the picture once it is near, two pinch, and a press that does not move is a tap
  const down = new Map(); let from = null, moved = false, fling = [0, 0], rest = 0;
  box.addEventListener('pointerdown', (e) => {
    if (!WEB || e.target.closest('.tip') || (e.pointerType === 'mouse' && e.button)) return;
    down.set(e.pointerId, xy(e)); if (down.size === 1) { moved = false; fling = [0, 0]; } if (down.size === 2) { moved = true; clear(); } from = null; clearTimeout(rest);
  });
  box.addEventListener('pointermove', (e) => {
    if (!WEB) return; const p = xy(e);
    if (down.has(e.pointerId)) {
      const was = down.get(e.pointerId);
      if (down.size === 1) {
        if (!moved && Math.hypot(p[0] - was[0], p[1] - was[1]) < 6) return;
        if (!moved) { moved = true; clear(); } if (CAM.k.v <= 1.02) return;
        HELD = true; if (box.setPointerCapture && !box.hasPointerCapture(e.pointerId)) box.setPointerCapture(e.pointerId);
        fling = [0.6 * fling[0] + 0.4 * (p[0] - was[0]), 0.6 * fling[1] + 0.4 * (p[1] - was[1])]; look(CAM.k.v, CAM.x.v + p[0] - was[0], CAM.y.v + p[1] - was[1]); down.set(e.pointerId, p);
      } else {
        const A = [...down.values()], d0 = Math.hypot(A[0][0] - A[1][0], A[0][1] - A[1][1]), m0 = [(A[0][0] + A[1][0]) / 2, (A[0][1] + A[1][1]) / 2]; down.set(e.pointerId, p);
        const B = [...down.values()], d1 = Math.hypot(B[0][0] - B[1][0], B[0][1] - B[1][1]), m1 = [(B[0][0] + B[1][0]) / 2, (B[0][1] + B[1][1]) / 2]; HELD = true;
        zoomAt(d1 / (d0 || 1), m0[0], m0[1]); look(CAM.k.v, CAM.x.v + m1[0] - m0[0], CAM.y.v + m1[1] - m0[1]);
      }
      return;
    }
    if (e.pointerType !== 'mouse' || PLAYING || $('webTip').classList.contains('act') && !$('webTip').hidden || e.target !== cv) return;
    clearTimeout(rest); rest = setTimeout(() => { if (down.size) return;      // a mouse at rest names what is under it
      const nd = dotAt(p, 11), l = nd ? null : lineAt(p, 6); cv.style.cursor = nd || l ? 'pointer' : ''; if (PICK !== l) { PICK = l; wake(); }
      if (nd) show(`<b>${mon(WEB.T[nd.t][1])}</b>, with ${listed(others(nd.t, nd.c).map((d) => esc(team(d))))}<br>Got ${few(gotBy(nd.t, nd.c)) || 'no player or pick'}`, p); else if (l) show(lineText(l), p); else $('webTip').hidden = true;
    }, 45);
  });
  const lift = (e) => {
    if (!down.has(e.pointerId)) return; const one = down.size === 1; down.delete(e.pointerId); HELD = false;
    if (one && !moved && e.type === 'pointerup' && e.target === cv) tap(e);
    if (one && moved && CAM.k.v > 1.02 && Math.hypot(...fling) > 3 && !CALM) look(CAM.k.v, CAM.x.v + fling[0] * 9, CAM.y.v + fling[1] * 9, true); wake();      // a flick glides on
  };
  ['pointerup', 'pointercancel'].forEach((t) => box.addEventListener(t, lift));
  box.addEventListener('pointerleave', (e) => { clearTimeout(rest); if (e.pointerType === 'mouse' && !$('webTip').classList.contains('act')) clear(); });
  box.addEventListener('click', (e) => { if (moved && !e.target.closest('.tip')) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true);
  ['touchstart', 'touchmove'].forEach((t) => box.addEventListener(t, (e) => { if (e.touches.length > 1 && e.cancelable) e.preventDefault(); }, { passive: false }));
  box.addEventListener('gesturestart', (e) => e.preventDefault());
  box.addEventListener('wheel', (e) => { if (!WEB || !(e.ctrlKey || e.metaKey)) return; e.preventDefault(); clear(); zoomAt(Math.exp(-Math.max(-60, Math.min(60, e.deltaY)) * 0.011), ...xy(e)); }, { passive: false });      // (a trackpad's pinch comes as a wheel with ctrl; a plain wheel still scrolls the page)
  cv.addEventListener('dblclick', (e) => { if (WEB && !dotAt(xy(e), 11)) { clear(); zoomAt(2, ...xy(e), true); } });
  const press = (f) => { if (!WEB) return; clear(); const p = SEL.t != null ? scr(spot(WEB.at.get(`${SEL.t}|${SEL.team}`))) : [PIC.W / 2, PIC.H / 2]; zoomAt(f, ...p, true); };
  $('webIn').addEventListener('click', () => press(1.8)); $('webOut').addEventListener('click', () => press(1 / 1.8));
  const q = $('webq'), res = $('webRes');
  const find = () => {
    const s = fold(q.value.trim()); if (!s || !WEB) { res.hidden = true; return; }
    const teams = RING.filter((c) => fold(WEB.D.names[c].map((x) => x[1]).join(' ')).includes(s)).slice(0, 4), men = [];
    WEB.A.forEach((x, a) => { if (x[1] === 0 && fold(x[0]).includes(s)) { const n = path(a).length; if (n) men.push([a, n]); } });
    men.sort((x, y) => fold(nameOf(y[0])).startsWith(s) - fold(nameOf(x[0])).startsWith(s) || y[1] - x[1]);
    res.innerHTML = teams.map((c) => `<div class="res" tabindex="0" data-h="=${c}"><img class="logo" src="${logoUrl(c)}" alt="" data-code="${c}"><span class="rn">${esc(club(c, WEB.D.through))}</span></div>`).join('') + men.slice(0, 10).map(([a, n]) => `<div class="res" tabindex="0" data-h="${pieceHash(a)}"><span><span class="rn">${esc(nameOf(a))}</span><span class="rs">Traded ${n === 1 ? 'once' : `${n} times`}</span></span></div>`).join('') || '<div class="res"><span class="rs">No traded player or team by that name.</span></div>';
    res.hidden = false;
  };
  const take = (r) => { if (!r || !r.dataset.h) return; res.hidden = true; q.value = ''; q.blur(); webGo(r.dataset.h); };
  q.addEventListener('input', find); q.addEventListener('keydown', (e) => { if (e.key === 'Enter') take(res.querySelector('.res')); if (e.key === 'Escape') res.hidden = true; });
  res.addEventListener('click', (e) => take(e.target.closest('.res'))); res.addEventListener('keydown', (e) => { if (e.key === 'Enter') take(e.target.closest('.res')); });
  document.addEventListener('click', (e) => { if (!e.target.closest('#web .search')) res.hidden = true; });
  let w = 0; if (window.ResizeObserver) new ResizeObserver(() => { const n = $('webBox').clientWidth; if (WEB && PIC.W && n && n !== w) { w = n; move(); $('webCard').style.maxHeight = window.innerWidth >= 900 ? $('webBox').parentNode.offsetHeight + 'px' : ''; } }).observe($('webBox'));
}
return { webTab, webStart, follow };
})();
