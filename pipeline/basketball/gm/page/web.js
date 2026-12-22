// ---------------------------------------------------------------- the trade web
// /gms/web.json (tradeweb.py): trades, pieces and STAYS. A stay is one piece in one team's hands; t0 is the trade that
// brought it (-1: it came another way) and t1 the trade that sent it out. A dot is one team's side of one trade.
// Clockwise from the northeast, so a team sits about where it plays.
// Its own scope: only these three names are the page's.
const { webTab, webStart, follow } = (() => {
const RING = 'TOR BOS NYK BKN PHI WAS CHA ATL ORL MIA NOP MEM HOU SAS DAL OKC PHX LAC LAL GSW SAC POR UTA DEN MIN MIL CHI IND DET CLE'.split(' ');
const CALM = !!window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
let WEB = null, SEL = {}, WPLAY = 0;
const follow = (a, name) => `<button class="fl" type="button" data-a="${a}">${esc(name)}</button>`;
const go = (t, code, text) => `<button class="fl" type="button" data-t="${t}" data-c="${code}">${text}</button>`;
function webData(D) {
  const S = D.stays, n = S.in.length, W = { D, S, n, A: D.assets, T: D.trades, nodes: [], by: {}, at: new Map(), out: new Map(), into: new Map(), cross: [], y1: +D.through.slice(0, 4) };
  const push = (m, k, v) => { const L = m.get(k); if (L) L.push(v); else m.set(k, [v]); };
  for (let i = 0; i < n; i++) { if (S.t0[i] >= 0) push(W.into, `${S.t0[i]}|${S.team[i]}`, i); if (S.t1[i] >= 0) push(W.out, `${S.t1[i]}|${S.team[i]}`, i); }
  RING.forEach((c) => { W.by[c] = []; });
  W.T.forEach(([, date], t) => {
    const teams = RING.filter((c) => W.into.has(`${t}|${c}`) || W.out.has(`${t}|${c}`));
    teams.forEach((c) => { const nd = { t, c, y: +date.slice(0, 4), i: W.by[c].length, k: (W.into.get(`${t}|${c}`) || []).length + (W.out.get(`${t}|${c}`) || []).length }; W.by[c].push(nd); W.nodes.push(nd); W.at.set(`${t}|${c}`, nd); });
    teams.forEach((c) => (W.out.get(`${t}|${c}`) || []).forEach((i) => {
      const to = teams.find((d) => d !== c && (W.into.get(`${t}|${d}`) || []).some((j) => S.in[j] === S.out[i]));
      if (to) W.cross.push({ i, t, y: +date.slice(0, 4), a: S.out[i], from: c, to, p: W.at.get(`${t}|${c}`), q: W.at.get(`${t}|${to}`) });
    }));
  });
  W.sent = new Map(W.cross.map((e) => [e.i, e]));
  W.inner = []; for (let i = 0; i < n; i++) if (S.t0[i] >= 0 && S.t1[i] >= 0) W.inner.push({ i, y: +S.to[i].slice(0, 4), p: W.at.get(`${S.t0[i]}|${S.team[i]}`), q: W.at.get(`${S.t1[i]}|${S.team[i]}`) });
  W.same = new Map(); for (let i = 0; i < n; i++) if (S.in[i] !== S.out[i]) W.same.set(S.in[i], S.out[i]);   // a pick, and the man it became
  W.year = W.y1;
  return W;
}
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
const PIC = { W: 0, H: 0, pos: {}, goal: {}, raf: 0 };
function ringAt(k, W, H, R) {      // evenly along a rounded box, from just right of the top middle, clockwise
  const x0 = R + 3, y0 = R + 3, w = W - 2 * x0, h = H - 2 * y0, r = Math.min(w, h) * 0.32, q = Math.PI * r / 2, L = 2 * (w + h - 4 * r) + 4 * q;
  let s = ((k + 0.5) / 30) * L + w / 2 - r;
  const legs = [[w - 2 * r, (u) => [x0 + r + u, y0]], [q, (u) => [x0 + w - r + r * Math.sin(u / r), y0 + r - r * Math.cos(u / r)]], [h - 2 * r, (u) => [x0 + w, y0 + r + u]], [q, (u) => [x0 + w - r + r * Math.cos(u / r), y0 + h - r + r * Math.sin(u / r)]],
    [w - 2 * r, (u) => [x0 + w - r - u, y0 + h]], [q, (u) => [x0 + r - r * Math.sin(u / r), y0 + h - r + r * Math.cos(u / r)]], [h - 2 * r, (u) => [x0, y0 + h - r - u]], [q, (u) => [x0 + r - r * Math.cos(u / r), y0 + r - r * Math.sin(u / r)]]];
  s %= L;
  for (const [len, f] of legs) { if (s <= len) return f(s); s -= len; }
  return [x0 + r, y0];
}
function layout() {
  const box = $('webBox'), W = box.clientWidth, H = W < 600 ? Math.round(Math.min(W * 1.36, 520)) : Math.round(Math.min(W * 0.86, 760));
  const cv = $('webCanvas'), dpr = Math.min(2, window.devicePixelRatio || 1);
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.height = box.style.height = H + 'px'; PIC.fresh = true; }
  PIC.W = W; PIC.H = H; PIC.dpr = dpr;
  const R = Math.min(46, (W + H - 40) * 2 / 30 * 0.46), mid = SEL.team;
  RING.forEach((c, k) => { const [x, y] = ringAt(k, W, H, R); PIC.goal[c] = c === mid ? { x: W / 2, y: H / 2, r: Math.min(W, H) / 2 - 2 * R - 16, hole: 0.24, mid: 1 } : { x, y, r: R, hole: 0.55, mid: 0 }; });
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
function arcs(g, L, color, width) {      // from trade to later trade the way the spiral turns, bowed a little outward
  g.strokeStyle = color; g.lineWidth = width;
  L.forEach((e) => {
    const P = PIC.pos[e.p.c], [r0, a0] = polar(e.p), [r1, a1] = polar(e.q), gap = P.r * 0.05, k = Math.max(6, Math.ceil(Math.abs(a1 - a0) * 9));
    g.beginPath();
    for (let i = 0; i <= k; i++) { const u = i / k, r = r0 + (r1 - r0) * u + gap * Math.sin(Math.PI * u) * Math.min(2, a1 - a0), a = a0 + (a1 - a0) * u; g[i ? 'lineTo' : 'moveTo'](P.x + r * Math.cos(a), P.y + r * Math.sin(a)); }
    g.stroke();
  });
}
function move() {
  layout();
  const from = {}, t0 = performance.now(), jump = CALM || PIC.fresh || !PIC.pos.BOS; PIC.fresh = false;
  RING.forEach((c) => { from[c] = PIC.pos[c] || PIC.goal[c]; });
  cancelAnimationFrame(PIC.raf);
  const step = (now) => {
    const u = jump ? 1 : Math.min(1, (now - t0) / 650), e = 1 - (1 - u) ** 3;
    RING.forEach((c) => { const a = from[c], b = PIC.goal[c]; PIC.pos[c] = { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, r: a.r + (b.r - a.r) * e, hole: a.hole + (b.hole - a.hole) * e, mid: a.mid + (b.mid - a.mid) * e }; });
    draw(); if (u < 1) PIC.raf = requestAnimationFrame(step);
  };
  if (jump) step(t0); else PIC.raf = requestAnimationFrame(step);
}
function curve(g, a, b, pull) { const mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2; g.moveTo(a[0], a[1]); g.quadraticCurveTo(mx + (PIC.W / 2 - mx) * pull, my + (PIC.H / 2 - my) * pull, b[0], b[1]); }
function strokes(g, L, color, width, chunk, pull) {      // a few lines to a stroke: where many cross, the ink builds up
  g.strokeStyle = color; g.lineWidth = width;
  for (let i = 0; i < L.length; i += chunk) { g.beginPath(); for (let j = i; j < Math.min(L.length, i + chunk); j++) curve(g, spot(L[j].p), spot(L[j].q), pull); g.stroke(); }
}
function disc(g, nd, r, color, ring) { const [x, y] = spot(nd); g.beginPath(); g.arc(x, y, r, 0, 7); g.fillStyle = color; g.fill(); if (ring) { g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.stroke(); } }
function tag(g, nd, text, used) {
  const [x, y] = spot(nd); g.font = "600 11.5px 'IBM Plex Sans',sans-serif"; const w = g.measureText(text).width;
  for (const [dx, dy] of [[9, 4], [-w - 9, 4], [-w / 2, -10], [-w / 2, 19]]) {
    const b = [x + dx - 2, y + dy - 10, x + dx + w + 2, y + dy + 3];
    if (b[0] < 0 || b[2] > PIC.W || used.some((u) => b[0] < u[2] && b[2] > u[0] && b[1] < u[3] && b[3] > u[1])) continue;
    used.push(b); g.lineJoin = 'round'; g.strokeStyle = '#fff'; g.lineWidth = 4; g.strokeText(text, x + dx, y + dy); g.fillStyle = '#191B1F'; g.fillText(text, x + dx, y + dy); return;
  }
}
const NAVY = (a) => `rgba(34,57,90,${a})`, GOLD = (a) => `rgba(176,136,58,${a})`;
function draw() {
  const W = WEB, g = $('webCanvas').getContext('2d'), Y = W.year, big = PIC.W >= 600, c = SEL.team, used = [];
  g.setTransform(PIC.dpr, 0, 0, PIC.dpr, 0, 0); g.clearRect(0, 0, PIC.W, PIC.H);
  RING.forEach((k) => { const P = PIC.pos[k], b = $('wt-' + k), z = (k === c ? 0.17 : 0.5) * 2 * P.r; b.style.transform = `translate(${P.x}px,${P.y}px) translate(-50%,-50%)`; const s = k === c ? z : 2 * P.r; b.style.width = b.style.height = s + 'px'; b.firstElementChild.style.width = b.firstElementChild.style.height = z + 'px'; });
  const live = (e) => e.y <= Y, dim = SEL.a != null || SEL.t != null || SEL.chain;
  if (!c) {
    const L = W.cross.filter(live);
    strokes(g, L, NAVY(dim ? 0.018 : big ? 0.1 : 0.085), big ? 0.7 : 0.5, 5, 0.72);
    if (WPLAY) strokes(g, L.filter((e) => e.y === Y), GOLD(0.8), 1, 4, 0.72);
  } else {
    const mine = W.cross.filter((e) => live(e) && (e.from === c || e.to === c));
    strokes(g, mine.filter((e) => e.to === c), NAVY(dim ? 0.05 : 0.14), 0.8, 2, 0.12);
    strokes(g, mine.filter((e) => e.from === c), GOLD(dim ? 0.06 : 0.2), 0.8, 2, -0.12);
    if (!dim) arcs(g, W.inner.filter((e) => live(e) && e.p.c === c), NAVY(0.38), 1.1);
  }
  W.nodes.forEach((nd) => { if (nd.y > Y) return; const me = nd.c === c; disc(g, nd, me ? (big ? 3 : 2.4) + Math.min(3, nd.k * 0.28) : big ? 1.7 : 1.1, me ? NAVY(dim ? 0.22 : 0.85) : NAVY(c || dim ? 0.2 : 0.55)); });
  if (c && !dim) [1980, 1990, 2000, 2010, 2020].forEach((d) => { const nd = W.by[c].find((x) => x.y >= d); if (nd && nd.y <= Y) tag(g, nd, String(nd.y), used); });
  // what is lit
  if (SEL.t != null && c) {
    const { back, fwd, B, F } = lineage(SEL.t, c), S = W.S, hot = W.cross.filter((e) => e.t === SEL.t);
    strokes(g, hot.filter((e) => e.to === c), NAVY(0.75), 1.4, 1, 0.12); strokes(g, hot.filter((e) => e.from === c), GOLD(0.95), 1.4, 1, -0.12); strokes(g, hot.filter((e) => e.to !== c && e.from !== c), NAVY(0.25), 1, 1, 0.3);
    const link = (I) => W.inner.filter((e) => I.has(e.i) && live(e));
    arcs(g, link(back), GOLD(1), 2.2); arcs(g, link(fwd), NAVY(1), 2.2);
    B.forEach((t) => { const nd = W.at.get(`${t}|${c}`); if (nd.y <= Y) disc(g, nd, 5, '#B0883A', true); }); F.forEach((t) => { const nd = W.at.get(`${t}|${c}`); if (nd.y <= Y) disc(g, nd, 5, '#22395A', true); });
    const nd = W.at.get(`${SEL.t}|${c}`); disc(g, nd, 8, '#BC3A2C', true); tag(g, nd, mon(W.T[SEL.t][1]), used);
    const years = new Set([nd.y]);
    [...new Set([...F, ...B])].filter((t) => t !== SEL.t).sort((a, b) => W.at.get(`${b}|${c}`).k - W.at.get(`${a}|${c}`).k).forEach((t) => { const x = W.at.get(`${t}|${c}`); if (x.y <= Y && !years.has(x.y)) { years.add(x.y); tag(g, x, String(x.y), used); } });
    void S;
  } else if (SEL.chain && c) {
    const I = new Set(W.D.chains[c]), L = W.inner.filter((e) => I.has(e.i) && live(e));
    arcs(g, L, '#22395A', 2.4);
    new Set(L.flatMap((e) => [e.p, e.q])).forEach((nd) => disc(g, nd, 5.5, '#22395A', true)); const all = [...new Set(L.flatMap((e) => [e.p, e.q]))]; [...all.slice(-1), ...all.filter((x, k) => all.findIndex((z) => z.y === x.y) === k)].forEach((nd) => tag(g, nd, String(nd.y), used));
  } else if (SEL.a != null) {
    const L = path(SEL.a).filter(live), hub = (k) => { const P = PIC.pos[k]; return P; };
    L.forEach((e, i) => {      // from the edge of one team's cluster to the edge of the next, with an arrow at the end
      const A = hub(e.from), B = hub(e.to), cx = (A.x + B.x) / 2 + (PIC.W / 2 - (A.x + B.x) / 2) * 0.55, cy = (A.y + B.y) / 2 + (PIC.H / 2 - (A.y + B.y) / 2) * 0.55 + (i % 2 ? 10 : -10);
      const off = (P, d) => { const l = Math.hypot(cx - P.x, cy - P.y) || 1; return [P.x + (cx - P.x) / l * (P.r + d), P.y + (cy - P.y) / l * (P.r + d)]; }, a = off(A, 2), b = off(B, 7);
      g.beginPath(); g.moveTo(a[0], a[1]); g.quadraticCurveTo(cx, cy, b[0], b[1]); g.strokeStyle = '#22395A'; g.lineWidth = 2.4; g.stroke();
      const h = Math.atan2(b[1] - cy, b[0] - cx); g.beginPath(); g.moveTo(b[0] + 6 * Math.cos(h), b[1] + 6 * Math.sin(h)); g.lineTo(b[0] + 7 * Math.cos(h + 2.3), b[1] + 7 * Math.sin(h + 2.3)); g.lineTo(b[0] + 7 * Math.cos(h - 2.3), b[1] + 7 * Math.sin(h - 2.3)); g.fillStyle = '#22395A'; g.fill();
      const m = [0.25 * a[0] + 0.5 * cx + 0.25 * b[0], 0.25 * a[1] + 0.5 * cy + 0.25 * b[1]];
      g.beginPath(); g.arc(m[0], m[1], 10, 0, 7); g.fillStyle = '#C2A263'; g.fill(); g.strokeStyle = '#fff'; g.lineWidth = 2; g.stroke(); g.font = "600 12px 'IBM Plex Mono',monospace"; g.fillStyle = '#191B1F'; g.textAlign = 'center'; g.fillText(i + 1, m[0], m[1] + 4); g.textAlign = 'left';
    });
  }
  const seen = SEL.a != null ? new Set(path(SEL.a).flatMap((e) => [e.from, e.to])) : SEL.t != null ? new Set(teamsIn(SEL.t)) : null;
  RING.forEach((k) => $('wt-' + k).classList.toggle('off', !!seen && !seen.has(k)));
}

// ---- the words beside it
const count = (n, one, many) => `${n.toLocaleString('en-US')} ${n === 1 ? one : many || one + 's'}`;
const pick = (L) => L.slice().sort((x, y) => WEB.A[x][1] - WEB.A[y][1]);
const gotBy = (t, c) => pick((WEB.into.get(`${t}|${c}`) || []).map((i) => WEB.S.in[i]));
const sentBy = (t, c) => pick((WEB.out.get(`${t}|${c}`) || []).map((i) => WEB.S.out[i]));
const few = (L, n = 3) => (L.length > n + 1 ? `${L.slice(0, n).map((a) => esc(nameOf(a))).join(', ')} and ${L.length - n} more` : listed(L.map((a) => esc(nameOf(a)))));
function webNode(i, seen, depth) {      // a stay in the shape the trails on a GM's page have, so both are drawn the same way
  const S = WEB.S, a = S.out[i], n = { name: nameOf(a), follow: a, kind: ['player', 'pick', 'swap'][WEB.A[a][1]], from: S.from[i] || S.to[i], to: S.to[i], points: S.pts[i] || 0 };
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
  return `<h3 class="wh">${mon(date)}</h3><div class="legs">${teams.map((k) => `<div><b>${esc(club(k, date))}</b> got ${gotBy(t, k).length ? listed(gotBy(t, k).map((a) => follow(a, nameOf(a)))) : 'no player or pick'}</div>`).join('')}</div>${extra.length ? `<p class="ts">Also in the trade: ${listed(extra.map((x) => ({ cons: 'other considerations', staff: 'a coach or executive', exception: 'a trade exception' }[x] || x)))}.</p>` : ''}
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
  return `<h3 class="wh">${esc(e.a)} to ${esc(e.z)}</h3><p class="cap">${esc(team(c))}'s longest chain: ${count(e.n, 'trade')} in a row, each sending out a piece the one before brought in. Most of these trades had other pieces in them too.</p><ol class="run">${I.map((i, k) => `<li><div class="pc"><div><span class="pn">${follow(S.out[i], nameOf(S.out[i]))}</span><span class="ts">${S.in[i] !== S.out[i] ? `from the ${esc(nameOf(S.in[i]))}${S.no[i] ? `, No. ${S.no[i]}` : ''} · ` : ''}${k === 0 ? `${esc(S.came[i] || '')}${S.from[i] ? ` ${S.from[i].slice(0, 4)}` : ''}` : S.went[i] === 'here' ? `<b class="here">${WEB.A[S.out[i]][1] ? 'still owned' : 'still on the team'}</b>` : `${S.from[i].slice(0, 4)}${S.to[i].slice(0, 4) !== S.from[i].slice(0, 4) ? ` to ${S.to[i].slice(0, 4)}` : ''}`}</span></div>${Math.round(S.pts[i] || 0) ? `<b class="v ${sgcls(S.pts[i])}">${sgn(S.pts[i])}</b>` : ''}</div>${S.t1[i] >= 0 ? `<p class="sh">${go(S.t1[i], c, mon(S.to[i]))} traded to ${the((WEB.sent.get(i) || {}).to || c, S.to[i])} for</p>` : ''}</li>`).join('')}</ol>`;
}
function pathCard(a) {
  const L = path(a), id = WEB.A[a][2], S = WEB.S, man = WEB.same.get(a);
  return `<h3 class="wh">${esc(nameOf(a))}</h3><p class="cap">${man != null ? `Became ${follow(man, nameOf(man))}. ` : ''}Traded ${L.length === 1 ? 'once' : L.length === 2 ? 'twice' : `${L.length} times`}${id ? ` · ${pl(id, 'NBA Savant page')}` : ''}</p><ol class="run">${L.map((e, i) => `<li><i class="no">${i + 1}</i><div class="pc"><div><span class="pn">${go(e.t, e.to, `${esc(club(e.from, WEB.T[e.t][1]))} to ${esc(club(e.to, WEB.T[e.t][1]))}`)}</span><span class="ts">${mon(WEB.T[e.t][1])}${e.a !== a ? ` · as the ${esc(nameOf(e.a))}` : ''} · for ${few(gotBy(e.t, e.from)) || 'no player or pick'}</span></div>${(() => { const j = (WEB.into.get(`${e.t}|${e.to}`) || []).find((x) => S.in[x] === e.a), v = j == null ? 0 : S.pts[j] || 0; return Math.round(v) ? `<b class="v ${sgcls(v)}">${sgn(v)}</b>` : ''; })()}</div></li>`).join('')}</ol><p class="cap">The points are what he gave the team that got him, until he left it.</p>`;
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
    $('webCard').innerHTML = '<p class="cap">Loading every trade since 1979.</p>';
    return load('web.json').then((D) => { WEB = webData(D); const r = $('webYear'); r.min = 1979; r.max = WEB.y1; r.value = WEB.y1; if (!$('web').hidden) webTab(location.hash.slice(4)); })
      .catch((e) => { $('webCard').innerHTML = `<p class="cap">The trade web could not be loaded (${esc(e.message)}). Try again in a minute.</p>`; });
  }
  const q = Object.fromEntries(h.replace(/^=/, 'team=').split('&').filter(Boolean).map((x) => x.split('=').map(decodeURIComponent))), was = SEL.team;
  SEL = {};
  if (RING.includes(q.team)) SEL.team = q.team;
  if (q.t && SEL.team) { const t = WEB.T.findIndex((x) => x[0] === `tx:${q.t}`); if (WEB.at.has(`${t}|${SEL.team}`)) SEL.t = t; }
  if (q.chain && WEB.D.chains[SEL.team]) SEL.chain = true;
  if (q.p) { const a = WEB.A.findIndex((x) => String(x[2] || x[3]) === q.p); if (a >= 0) SEL = { a }; }
  const { team: c, t, a, chain } = SEL;
  if (c !== was) WLIST = 8;
  $('webBack').hidden = !c && a == null;
  $('webKey').innerHTML = t != null ? '<span><i style="--c:#BC3A2C"></i>This trade</span><span><i style="--c:#B0883A"></i>What led to it</span><span><i style="--c:#22395A"></i>What came of it</span>' : chain ? '' : c ? '<span><i style="--c:#22395A"></i>Came in</span><span><i style="--c:#B0883A"></i>Sent out</span><span>Oldest by the logo, newest at the edge</span>' : '';
  $('webCard').innerHTML = a != null ? pathCard(a) : t != null ? tradeCard(t, c) : chain ? chainCard(c) : c ? teamCard(c) : homeCard();
  webYear(WEB.year); move();
  $('webCard').scrollTop = 0; $('webCard').style.maxHeight = window.innerWidth >= 900 ? $('webBox').parentNode.offsetHeight + 'px' : '';
}
function webYear(y) { WEB.year = y; $('webYear').value = y; $('webYearN').textContent = y; }
const webGo = (h) => { location.hash = 'web' + h; };
const pieceHash = (a) => `&p=${encodeURIComponent(WEB.A[a][2] || WEB.A[a][3])}`;
const tradeHash = (t, c) => `=${c}&t=${encodeURIComponent(WEB.T[t][0].slice(3))}`;
function play() {
  if (WPLAY) { clearInterval(WPLAY); WPLAY = 0; $('webPlay').textContent = 'Play'; return draw(); }
  if (WEB.year >= WEB.y1) webYear(1979);
  $('webPlay').textContent = 'Pause'; WPLAY = setInterval(() => { if (WEB.year >= WEB.y1 || $('web').hidden) return play(); webYear(WEB.year + 1); draw(); }, 280);
}
function webStart() {
  $('webTeams').innerHTML = RING.map((c) => `<button type="button" class="wt" id="wt-${c}" data-c="${c}" aria-label="${esc(team(c))}"><img class="logo" src="${logoUrl(c)}" alt="" data-code="${c}"></button>`).join('');
  $('webTeams').addEventListener('click', (e) => { const b = e.target.closest('.wt'); if (b && WEB) webGo(b.dataset.c === SEL.team && SEL.t == null && !SEL.chain ? '' : `=${b.dataset.c}`); });
  $('webBack').addEventListener('click', () => webGo(SEL.t != null || SEL.chain ? `=${SEL.team}` : ''));
  $('webYear').addEventListener('input', (e) => { if (WEB) { webYear(+e.target.value); draw(); } });
  $('webPlay').addEventListener('click', () => WEB && play());
  $('webCard').addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return;
    if (b.id === 'webMore') { WLIST = Infinity; $('webCard').innerHTML = teamCard(SEL.team); return; }
    webGo(b.dataset.chain ? `=${b.dataset.chain}&chain=1` : b.dataset.t ? tradeHash(+b.dataset.t, b.dataset.c) : pieceHash(+b.dataset.a));
    const top = $('webBox').getBoundingClientRect().top; if (top < 0) window.scrollBy({ top: top - 70, behavior: CALM ? 'auto' : 'smooth' });
  });
  const cv = $('webCanvas'), near = (e, d) => {
    if (!WEB || !SEL.team) return null;
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null, bd = d;
    WEB.by[SEL.team].forEach((nd) => { if (nd.y > WEB.year) return; const [a, b] = spot(nd), q = Math.hypot(a - x, b - y); if (q < bd) { bd = q; best = nd; } });
    return best;
  };
  let rest = 0;
  cv.addEventListener('click', (e) => { $('webTip').hidden = true; const nd = near(e, 22); if (nd) webGo(tradeHash(nd.t, nd.c)); });
  cv.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse') return; clearTimeout(rest); $('webTip').hidden = true;
    const nd = near(e, 12); cv.style.cursor = nd ? 'pointer' : ''; if (!nd) return;
    rest = setTimeout(() => { const [x, y] = spot(nd), T = $('webTip'); T.innerHTML = `${mon(WEB.T[nd.t][1])}, with ${listed(others(nd.t, nd.c).map((d) => esc(team(d))))}<br>Got ${few(gotBy(nd.t, nd.c)) || 'no player or pick'}`; T.hidden = false; T.style.left = Math.max(0, Math.min(PIC.W - 250, x - 110)) + 'px'; T.style.top = y + 14 + 'px'; }, 350);
  });
  cv.addEventListener('pointerleave', () => { clearTimeout(rest); $('webTip').hidden = true; });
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
  let w = 0; if (window.ResizeObserver) new ResizeObserver(() => { const n = $('webBox').clientWidth; if (WEB && n && n !== w) { w = n; move(); } }).observe($('webBox'));
}
return { webTab, webStart, follow };
})();
