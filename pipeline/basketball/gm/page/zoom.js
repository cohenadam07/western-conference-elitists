// ---------------------------------------------------------------- a chart to move around in (the way WCE Lab's full-screen chart works, drawn on the page)
// zoomChart(id, { pts, x, y, corners, tip, pick, note }) draws dots that can be zoomed (buttons, pinch, double tap, + and -, a wheel
// when it fills the screen) and dragged, with faces on the ones that matter most and on more of them the closer it gets.
// pts: [{ x, y, n: name, face: an NBA player's id or a logo's address, c: ring colour, w: how much it matters, dim }]
// x, y: { f: value -> 0..1 across the plot, ticks: [values, the ones to keep first], fmt, base: a value drawn as the strong line }
const NOFACE = () => { const g = document.createElementNS('http://www.w3.org/2000/svg', 'g'); g.innerHTML = '<circle cy="-5" r="6" fill="#BFC3C9"/><path d="M-12 17C-12 8-7 4 0 4S12 8 12 17Z" fill="#BFC3C9"/>'; return [g]; };
const FACE = (id) => `https://cdn.nba.com/headshots/nba/latest/260x190/${id}.png`;
const ZC = {};
const STILL = !!window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
const lim = (v, a, b) => Math.max(a, Math.min(b, v)), soft = (t) => { t = lim(t, 0, 1); return t * t * (3 - 2 * t); };
function zoomChart(id, o) {
  const box = $(id), old = ZC[id]; if (old) old.stop();
  const Z = ZC[id] = { box, o, cur: { k: 1, x: 0, y: 0 }, to: { k: 1, x: 0, y: 0 }, raf: 0, last: 0, on: new Set(o.pts.map((_, i) => i)), sel: -1, hot: -1, keys: new Set(), full: false };
  box.classList.add('zc');
  box.innerHTML = `<div class="zc-b"><svg class="ch" tabindex="0" role="img" aria-label="${esc(o.label)}"><defs><clipPath id="${id}-c"><circle r="20"/></clipPath><clipPath id="${id}-p"><rect/></clipPath></defs><g class="zc-g"></g><g clip-path="url(#${id}-p)"><g class="zc-d"></g></g><g class="zc-l"></g><g class="zc-k"></g></svg><div class="zt" hidden></div></div>
    <div class="zc-c"><button class="chip" type="button" data-z="out" aria-label="Zoom out">−</button><button class="chip" type="button" data-z="in" aria-label="Zoom in">+</button><button class="chip" type="button" data-z="home">Reset</button><span class="ts">${o.note || ''}</span><button class="chip" type="button" data-z="full" aria-pressed="false">Full screen</button></div>`;
  const svg = box.querySelector('svg'), G = box.querySelector('.zc-g'), D = box.querySelector('.zc-d'), T = box.querySelector('.zc-l'), K = box.querySelector('.zc-k'), tip = box.querySelector('.zt'), body = box.querySelector('.zc-b');
  // the ones that matter most are drawn last, so nothing covers them
  Z.rank = o.pts.map((p, i) => i).sort((a, b) => (o.pts[b].w || 0) - (o.pts[a].w || 0));
  Z.place = []; Z.rank.forEach((i, r) => { Z.place[i] = r; });
  D.innerHTML = Z.rank.slice().reverse().map((i) => { const p = o.pts[i]; return `<g class="dot${p.dim ? ' dim' : ''}" data-d="${i}"><circle r="20" fill="${p.c}" class="b"/><g class="f" clip-path="url(#${id}-c)" opacity="0"><circle r="20" fill="#EDEBE6"/></g><circle r="20" fill="none" stroke="${p.c}" class="r"/></g>`; }).join('');
  const el = []; D.querySelectorAll('.dot').forEach((g) => { el[+g.dataset.d] = g; });
  const M = { l: o.y.pad || 44, r: 12, t: o.corners ? 26 : 14, b: o.corners ? 44 : 30 };
  const size = () => { Z.W = Math.max(280, body.clientWidth || width(box)); Z.H = Z.full ? Math.max(260, body.clientHeight) : (Z.W < 600 ? o.hs || 400 : o.h || 480); Z.w = Z.W - M.l - M.r; Z.h = Z.H - M.t - M.b; svg.setAttribute('viewBox', `0 0 ${Z.W} ${Z.H}`); svg.setAttribute('height', Z.H); const r = box.querySelector(`#${id}-p rect`); r.setAttribute('x', M.l - 14); r.setAttribute('y', M.t - 14); r.setAttribute('width', Z.w + 28); r.setAttribute('height', Z.h + 28); };
  // where a point is: its place across the plot, moved and scaled by the view
  const px = (v, c = Z.cur) => M.l + (o.x.f(v) * Z.w) * c.k + c.x, py = (v, c = Z.cur) => M.t + ((1 - o.y.f(v)) * Z.h) * c.k + c.y;
  const hold = (c) => { c.k = lim(c.k, 1, 40); c.x = lim(c.x, Z.w * (1 - c.k), 0); c.y = lim(c.y, Z.h * (1 - c.k), 0); return c; };
  const faces = () => (Z.W < 600 ? 7 : 16) * Z.cur.k ** 1.6;
  function axes() {
    const near = (L, at, lo, hi, gap) => { const out = []; for (const v of L) { const q = at(v); if (q >= lo && q <= hi && out.every((x) => Math.abs(x[1] - q) >= gap)) out.push([v, q]); } return out; };
    const X = near(typeof o.x.ticks === 'function' ? o.x.ticks(Z.cur.k) : o.x.ticks, px, M.l, Z.W - M.r + 1, Z.W < 600 ? 54 : 74), Y = near(typeof o.y.ticks === 'function' ? o.y.ticks(Z.cur.k) : o.y.ticks, py, M.t, M.t + Z.h + 1, 38);
    G.innerHTML = X.map(([v, q]) => `<line x1="${q.toFixed(1)}" x2="${q.toFixed(1)}" y1="${M.t}" y2="${M.t + Z.h}" stroke="${v === o.x.base ? '#8A93A0' : grid}"/><text x="${q.toFixed(1)}" y="${M.t + Z.h + 16}" text-anchor="middle">${o.x.fmt(v)}</text>`).join('') +
      Y.map(([v, q]) => `<line x1="${M.l}" x2="${Z.W - M.r}" y1="${q.toFixed(1)}" y2="${q.toFixed(1)}" stroke="${v === o.y.base ? '#8A93A0' : grid}"/><text x="${M.l - 6}" y="${(q + 4).toFixed(1)}" text-anchor="end">${o.y.fmt(v)}</text>`).join('');
  }
  const C = o.corners;
  const corners = () => { K.innerHTML = C ? [[Z.W - M.r, 14, 'end', C[0]], [M.l, 14, 'start', C[1]], [M.l, Z.H - 5, 'start', C[2]], [Z.W - M.r, Z.H - 5, 'end', C[3]]].map((q) => `<text class="k" x="${q[0]}" y="${q[1]}" text-anchor="${q[2]}">${q[3]}</text>`).join('') : ''; };
  function points() {
    const n = faces(), big = Z.W < 600 ? 11 : 13, grow = 1 + 0.55 * soft((Z.cur.k - 1) / 4);
    o.pts.forEach((p, i) => {
      const f = p.face ? soft((n - Z.place[i]) / Math.max(3, n * 0.15)) : 0, hot = i === Z.sel || i === Z.hot, r = (5.5 + (big * grow - 5.5) * f) * (hot ? 1.25 : 1), X = px(p.x), Y = py(p.y), g = el[i], off = !Z.on.has(i);
      p.r = r; p.X = X; p.Y = Y;
      g.setAttribute('transform', `translate(${X.toFixed(1)} ${Y.toFixed(1)}) scale(${(r / 20).toFixed(3)})`);
      g.classList.toggle('off', off); g.classList.toggle('hot', hot);
      const F = g.children[1];
      if (f > 0 && !off && !F.dataset.on && X > -40 && X < Z.W + 40 && Y > -40 && Y < Z.H + 40) { F.dataset.on = 1; F.insertAdjacentHTML('beforeend', typeof p.face === 'string' ? `<image href="${esc(p.face)}" x="-13" y="-13" width="26" height="26"/>` : `<image href="${FACE(p.face)}" x="-29" y="-21" width="58" height="42.4" preserveAspectRatio="xMidYMin slice"/>`); const im = F.querySelector('image'), none = () => im.replaceWith(...NOFACE()); im.addEventListener('error', none); if (!im.getAttribute('href')) none(); }      // (no photo: a plain head and shoulders)
      F.setAttribute('opacity', f.toFixed(2));
    });
  }
  // names, the ones that matter first, wherever one fits
  function names() {
    const L = [], cap = (Z.W < 600 ? 5 : 12) * Z.cur.k ** 1.3, fs = Z.W < 600 ? 11.5 : 12.5, D2 = o.pts.filter((p, i) => Z.on.has(i));
    for (const i of Z.rank) {
      const p = o.pts[i]; if (L.length >= cap) break; if (!Z.on.has(i) || !p.n || p.X < M.l || p.X > Z.W - M.r || p.Y < M.t || p.Y > M.t + Z.h) continue;
      const w = p.n.length * fs * 0.54 + 4, h = fs + 4, r = p.r + 4;
      for (const [a, x, y] of [['start', r, -h / 2], ['end', -r - w, -h / 2], ['middle', -w / 2, -r - h], ['middle', -w / 2, r]]) {
        const b = [p.X + x, p.Y + y, p.X + x + w, p.Y + y + h];
        if (b[0] < 2 || b[2] > Z.W - 2 || b[1] < M.t - 8 || b[3] > M.t + Z.h + 4 || L.some((q) => b[0] < q.b[2] && b[2] > q.b[0] && b[1] < q.b[3] && b[3] > q.b[1]) || D2.some((q) => q !== p && q.X + q.r > b[0] && q.X - q.r < b[2] && q.Y + q.r > b[1] && q.Y - q.r < b[3])) continue;
        L.push({ i, a, b, x: a === 'start' ? b[0] : a === 'end' ? b[2] : (b[0] + b[2]) / 2, y: b[3] - 4 }); break;
      }
    }
    T.innerHTML = L.map((q) => `<text class="halo zn" x="${q.x.toFixed(1)}" y="${q.y.toFixed(1)}" text-anchor="${q.a}" style="font-size:${fs}px">${esc(o.pts[q.i].n)}</text>`).join('');
  }
  function draw(rest) { axes(); points(); T.style.opacity = rest ? 1 : 0; if (rest) names(); const k = Z.cur.k > 1.02; box.classList.toggle('in', k || Z.full); box.querySelector('[data-z="out"]').disabled = !k; box.querySelector('[data-z="home"]').disabled = !k; if (Z.sel >= 0 && rest) say(Z.sel, true); }
  function step(now) {
    Z.raf = 0; const dt = Math.min(64, now - (Z.last || now - 16)); Z.last = now;
    if (Z.keys.size) { const s = 0.75 * dt / 1000; let x = 0, y = 0; Z.keys.forEach((q) => { const d = PAN[q]; x += d[0]; y += d[1]; }); Z.to.x -= x * Z.W * s; Z.to.y -= y * Z.H * s; hold(Z.to); }
    const a = STILL ? 1 : 1 - Math.exp(-dt / 75), c = Z.cur, t = Z.to; c.k *= (t.k / c.k) ** a; c.x += (t.x - c.x) * a; c.y += (t.y - c.y) * a;
    const done = !Z.keys.size && Math.abs(Math.log(t.k / c.k)) < 1e-3 && Math.abs(t.x - c.x) < 0.3 && Math.abs(t.y - c.y) < 0.3;
    if (done) Object.assign(c, t);
    draw(done); if (!done) Z.raf = requestAnimationFrame(step); else Z.last = 0;
  }
  const kick = () => { if (!Z.raf) Z.raf = requestAnimationFrame(step); };
  const PAN = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1], a: [-1, 0], d: [1, 0], w: [0, -1], s: [0, 1] };
  const zoomAt = (x, y, f) => { const t = Z.to, k = lim(t.k * f, 1, 40), q = k / t.k; t.x = (x - M.l) - ((x - M.l) - t.x) * q; t.y = (y - M.t) - ((y - M.t) - t.y) * q; t.k = k; hold(t); kick(); };
  const mid = () => { const p = Z.sel >= 0 && o.pts[Z.sel]; return p ? [p.X, p.Y] : [M.l + Z.w / 2, M.t + Z.h / 2]; };
  function say(i, pin) {
    if (i < 0) { tip.hidden = true; return; }
    const p = o.pts[i]; if (!Z.on.has(i) || p.X < M.l - 14 || p.X > Z.W - M.r + 14 || p.Y < M.t - 14 || p.Y > M.t + Z.h + 14) { tip.hidden = true; return; }
    tip.innerHTML = o.tip(p, pin); tip.classList.toggle('held', !!pin); tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight; tip.style.left = lim(p.X + p.r + 12 + w > Z.W ? p.X - p.r - 12 - w : p.X + p.r + 12, 4, Math.max(4, Z.W - w - 4)) + 'px';
    tip.style.top = (w > Z.W * 0.6 ? (p.Y + p.r + 10 + h > Z.H ? Math.max(0, p.Y - p.r - 10 - h) : p.Y + p.r + 10) : lim(p.Y - h / 2, 0, Math.max(0, Z.H - h))) + 'px';
  }
  const at = (e) => { const r = svg.getBoundingClientRect(); return [(e.clientX - r.left) * (Z.W / (r.width || Z.W)), (e.clientY - r.top) * (Z.H / (r.height || Z.H))]; };
  const hit = ([x, y], reach) => { let b = -1, bd = 1e9; o.pts.forEach((p, i) => { if (!Z.on.has(i)) return; const q = Math.hypot(p.X - x, p.Y - y) - p.r; if (q < reach && q < bd) { bd = q; b = i; } }); return b; };
  const pick = (i) => { Z.sel = i; Z.hot = -1; say(i, true); points(); if (o.pick) o.pick(i < 0 ? null : o.pts[i]); };
  const down = new Map(); let moved = 0;
  svg.addEventListener('pointerdown', (e) => { if (e.button) return; down.set(e.pointerId, at(e)); moved = down.size > 1 ? 99 : 0; });
  svg.addEventListener('pointermove', (e) => {
    const p = at(e), was = down.get(e.pointerId);
    if (!was) { if (e.pointerType === 'mouse' && !Z.raf) { const i = hit(p, 5); svg.style.cursor = i >= 0 ? 'pointer' : ''; if (i !== Z.hot) { Z.hot = i; points(); if (i >= 0) say(i, false); else say(Z.sel, true); } } return; }
    if (down.size === 1) {
      moved += Math.hypot(p[0] - was[0], p[1] - was[1]); if (moved < 6 || Z.cur.k <= 1.02) return;
      if (svg.setPointerCapture && !svg.hasPointerCapture(e.pointerId)) svg.setPointerCapture(e.pointerId);
      down.set(e.pointerId, p); Z.to.x += p[0] - was[0]; Z.to.y += p[1] - was[1]; hold(Z.to); Object.assign(Z.cur, { x: Z.to.x, y: Z.to.y }); tip.hidden = true; kick();
    } else {
      const A = [...down.values()]; down.set(e.pointerId, p); const B = [...down.values()], d = (L) => Math.hypot(L[0][0] - L[1][0], L[0][1] - L[1][1]), m = (L) => [(L[0][0] + L[1][0]) / 2, (L[0][1] + L[1][1]) / 2];
      Z.to.x += m(B)[0] - m(A)[0]; Z.to.y += m(B)[1] - m(A)[1]; zoomAt(...m(B), d(B) / (d(A) || 1)); Object.assign(Z.cur, Z.to);
    }
  });
  const up = (e) => { if (!down.has(e.pointerId)) return; down.delete(e.pointerId); if (e.type === 'pointerup' && moved < 6) pick(hit(at(e), e.pointerType === 'mouse' ? 6 : 16)); };
  svg.addEventListener('pointerup', up); svg.addEventListener('pointercancel', up);
  svg.addEventListener('pointerleave', () => { if (Z.hot >= 0) { Z.hot = -1; points(); say(Z.sel, true); } });
  svg.addEventListener('click', (e) => { const g = e.target.closest('.dot'); if (g && !e.detail && !down.size) pick(+g.dataset.d); });      // a click with no pointer behind it: a screen reader's, or a test's
  svg.addEventListener('dblclick', (e) => { e.preventDefault(); zoomAt(...at(e), 2.2); });
  svg.addEventListener('wheel', (e) => { if (!Z.full && !e.ctrlKey && !e.metaKey) return; e.preventDefault(); const d = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY; zoomAt(...at(e), Math.exp(-lim(d, -80, 80) * (e.ctrlKey ? 0.011 : 0.0045))); }, { passive: false });
  ['touchstart', 'touchmove'].forEach((t) => svg.addEventListener(t, (e) => { if ((e.touches.length > 1 || Z.cur.k > 1.02) && e.cancelable) e.preventDefault(); }, { passive: false }));      // (one finger scrolls the page until it is zoomed)
  const fill = (v) => { Z.full = v; box.classList.toggle('full', v); document.body.style.overflow = v ? 'hidden' : ''; const b = box.querySelector('[data-z="full"]'); b.setAttribute('aria-pressed', v); b.textContent = v ? 'Close' : 'Full screen'; Z.to = { k: 1, x: 0, y: 0 }; Z.cur = { ...Z.to }; size(); corners(); draw(true); if (v) svg.focus({ preventScroll: true }); };
  Z.click = (e) => { const b = e.target.closest('[data-z]'); if (!b) return; const z = b.dataset.z; if (z === 'full') fill(!Z.full); else if (z === 'home') { Z.to = { k: 1, x: 0, y: 0 }; kick(); } else zoomAt(...mid(), z === 'in' ? 1.7 : 1 / 1.7); };
  box.querySelector('.zc-c').addEventListener('click', Z.click);
  const live = () => !box.closest('[hidden]') && (Z.full || (box.matches(':hover') || box.contains(document.activeElement)));
  Z.kd = (e) => {
    if (!live() || e.target.closest('input,textarea,select') || e.metaKey || e.ctrlKey || e.altKey) return;
    const q = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (q === 'Escape' && Z.full) return fill(false);
    if (q === '+' || q === '=') zoomAt(...mid(), 1.7); else if (q === '-' || q === '_') zoomAt(...mid(), 1 / 1.7); else if (q === '0') { Z.to = { k: 1, x: 0, y: 0 }; kick(); }
    else if (PAN[q] && (Z.full || Z.cur.k > 1.02)) { e.preventDefault(); Z.keys.add(q); kick(); }
  };
  Z.ku = (e) => { Z.keys.delete(e.key.length === 1 ? e.key.toLowerCase() : e.key); }; Z.bl = () => Z.keys.clear();
  document.addEventListener('keydown', Z.kd); document.addEventListener('keyup', Z.ku); window.addEventListener('blur', Z.bl);
  Z.stop = () => { cancelAnimationFrame(Z.raf); if (Z.full) document.body.style.overflow = ''; box.classList.remove('full'); document.removeEventListener('keydown', Z.kd); document.removeEventListener('keyup', Z.ku); window.removeEventListener('blur', Z.bl); };
  Z.only = (f) => { Z.on = new Set(o.pts.map((p, i) => i).filter((i) => f(o.pts[i]))); if (!Z.on.has(Z.sel)) { Z.sel = -1; tip.hidden = true; } draw(true); };
  Z.pick = (i) => pick(i);
  Z.fit = () => { size(); hold(Z.to); Object.assign(Z.cur, Z.to); corners(); draw(true); };
  size(); corners(); draw(true);
  return Z;
}
// square roots, either side of zero: the middle can be read beside the extremes
const rootAxis = (m) => { const c = [0]; [100, 50, 25, 10, 5, 2, 1, 0.5, 200, 75, 35, 15, 7, 3, 1.5, 0.2, 150, 60, 30, 20, 12, 8, 6, 4, 2.5, 0.8, 0.3, 0.1].forEach((q) => { if (q * PPW() <= m) c.push(q * PPW(), -q * PPW()); }); return { f: (v) => 0.5 + 0.5 * Math.sign(v) * Math.sqrt(Math.abs(v) / m), ticks: c, fmt: sgn, base: 0 }; };
// the card a dot opens: a face or a logo, a name, a line under it, and both grades as bars
const tipFace = (f) => (f == null ? '' : typeof f === 'string' ? `<img class="tl" src="${esc(f)}" alt="">` : `<img class="tf" src="${FACE(f)}" alt="" onerror="this.remove()">`);
const twoBars = (a, o2, m, unit = '') => [['At the time', a], ['In hindsight', o2]].map(([l, v]) => `<div class="db"><span>${l}</span><div class="dv"><i class="${v < 0 ? 'neg' : ''}" style="${v < 0 ? 'right' : 'left'}:50%;width:${v == null ? 0 : Math.max(0.6, 50 * Math.sqrt(Math.abs(v) / m))}%"></i></div><b>${sgn(v)}</b></div>`).join('') + (unit ? `<span class="ts">Wins${unit}</span>` : '');
