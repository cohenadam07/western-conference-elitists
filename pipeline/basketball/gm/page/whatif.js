// ---------------------------------------------------------------- what if: the score with moves out, or with only some of them (whatif.py has the sums)
let WI = null;
const wiAt = (T, v) => { const G = WI.d.grid, step = G[1] - G[0], k = Math.max(0, Math.min(G.length - 1.0001, (v - G[0]) / step)), i = Math.floor(k); return T[i] + (T[i + 1] - T[i]) * (k - i); };
function whatIf(s) {
  const key = `${s.team}|${s.start}`;
  if (WI && WI.file === CURFILE && WI.key === key) return wiDraw();
  WI = null; $('wiBody').hidden = true; $('wiNone').hidden = false; $('wiNone').innerHTML = '<wce-loading size="sm" kind="bars chart" label="Loading his moves">Loading his moves…</wce-loading>';
  const file = CURFILE;
  load(`whatif/${file}.json`).then((D) => {
    if (CURFILE !== file) return;
    const d = D.jobs[key];
    if (!d || !d.moves.length) { $('wiNone').textContent = 'No graded moves in this job.'; return; }
    WI = { file, key, d: { ...d, grid: D.grid }, s, only: false, on: new Set(), sel: null, zoom: 1, mid: 0.5, n: 6 };
    // what the score loses without a move and the later ones that used what it brought, the rest as they are
    d.moves.forEach((m, i) => { const r = m.h ? { score: 0, pts: 0, tit: 0 } : wiSum(wiDown(new Set([i]))); m.w = -r.score; m.a = -r.pts; m.b = -r.tit; });
    WI.show = d.moves.map((_, i) => i).filter((i) => !d.moves[i].h);
    WI.big = WI.show.slice().sort((a, b) => Math.abs(d.moves[b].w) - Math.abs(d.moves[a].w));
    WI.sel = WI.big[0];
    $('wiBody').hidden = false; $('wiNone').hidden = true; wiDraw();
  }).catch(() => { $('wiNone').textContent = 'His moves did not load. Try again in a minute.'; });
}
// everything that falls with these moves (whatif.py, fall): what cannot do without them, and a trade that loses half or more of what he sent
const wiDown = (set) => {
  const out = new Set(set), M = WI.d.moves;
  for (let more = true; more;) { more = false; M.forEach((m, i) => { if (!out.has(i) && (m.n.some((j) => out.has(j)) || (m.p || []).reduce((a, [js, w]) => a + (js.some((j) => out.has(j)) ? w : 0), 0) >= 0.49999)) { out.add(i); more = true; } }); }
  return out;
};
// everything these moves need
const wiUp = (set) => { const out = new Set(set), q = [...set]; while (q.length) { const m = WI.d.moves[q.pop()]; [...m.n, ...(m.p || []).flatMap((x) => x[0])].forEach((k) => { if (!out.has(k)) { out.add(k); q.push(k); } }); } return out; };
// the moves that are out now
const wiOut = () => { if (!WI.only) return wiDown(WI.on); const keep = wiUp(WI.on); WI.d.moves.forEach((m, i) => { if (m.h === 2 && m.n.every((j) => keep.has(j))) keep.add(i); }); return new Set(WI.d.moves.map((_, i) => i).filter((i) => !keep.has(i))); };
function wiSum(out) {
  const { moves, lam } = WI.d, P = WI.d.P1 || WI.d.P, T = WI.d.T1 || WI.d.T, by = {}, bt = {}, put = (o, st, k) => st.forEach(([y, v]) => { o[y] = (o[y] || 0) + k * v; });      // bt: what the title chances are read at (beyondpay.py)
  out.forEach((i) => { const m = moves[i]; if (m.k && m.n.some((j) => out.has(j))) return; put(by, m.v, 1); put(bt, m.u || m.v, 1); });
  moves.forEach((m, i) => { if (m.p && !out.has(i)) m.p.forEach(([js, , st, tt]) => { if (js.some((j) => out.has(j))) { put(by, st, -1); put(bt, tt || st, -1); } }); });   // the trade stands without that piece
  let pts = 0, tit = 0;
  Object.entries(by).forEach(([y, v]) => { pts -= v * (P[y] || 0); });
  Object.entries(bt).forEach(([y, v]) => { if (T[y]) tit += wiAt(T[y], v); });
  return { pts, tit, by: bt, score: pts + lam * tit };
}
const wiRank = (v) => 1 + WI.pool.filter((x) => x > v).length;
const wiKind = { trade: 'Trade', draft: 'Draft pick', signing: 'Signing', 're-signing': 'Re-signing', extension: 'Extension', waiver: 'Release', release: 'Release', 'left in free agency': 'Let walk', 'waiver claim': 'Claim', 'sign-and-trade': 'Sign-and-trade' };
const wiGone = (m) => ({ trade: 'he keeps what he sent and never gets what came back', 'sign-and-trade': 'he keeps what he sent and never gets what came back', draft: 'he takes what that slot usually brings instead', signing: 'the spot goes to a freely available player', 'waiver claim': 'the spot goes to a freely available player',
  're-signing': 'the player leaves for nothing when the deal before it ended', extension: 'the player leaves for nothing when the deal before it ended' }[m.t] || 'he stays, and plays as he did where he went next');
function wiFlip(i) {
  const W = WI, out = wiOut(), isOut = out.has(i);
  if (!W.only) { if (!isOut) W.on.add(i); else { const up = wiUp(new Set([i])); [...W.on].forEach((j) => { if (up.has(j)) W.on.delete(j); }); } }
  else if (isOut) W.on.add(i);
  else { const down = wiDown(new Set([i])); [...W.on].forEach((j) => { if (down.has(j)) W.on.delete(j); }); }
  W.sel = i; wiDraw();
}
function wiDraw() {
  const W = WI, { d, s } = W, M = d.moves, out = wiOut(), r = wiSum(out), row = (b) => b.file === CURFILE && b.team === s.team && b.start === s.start;
  const B = s.active ? IDX.boards.active : IDX.boards.all, now = (standing(CURFILE, s, HOW0(), s.active ? 'active' : 'all') || {}).n || B.findIndex(row) + 1;
  // in hindsight, like the rest of the page (P1, T1: whatif.py); a file from before 2.0.1 has only the blend
  const V = seen(s), base = V.h ? V.gva + d.lam * V.titles : s.blended;
  W.pool = B.filter((b) => !row(b)).map((b) => (V.h ? b.turned_out[0] + d.lam * b.turned_out[1] : b.blended));
  const score = base + r.score, rank = out.size ? wiRank(score) : now, whom = s.active ? 'GMs in charge now' : 'GM jobs since 1979-80', shown = W.show.filter((i) => out.has(i)).length;
  $('wiMode').querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', (b.dataset.v === 'only') === W.only));
  const nm = last(CUR.name), low = (m) => clip(m.l[0].toLowerCase() + m.l.slice(1), 80), pick = [...W.on], one = pick.length === 1 ? M[pick[0]] : null;
  $('wiSay').textContent = W.only ? (pick.length ? one && W.show.length - shown === 1 ? `${nm} with one move: ${low(one)}` : `${nm} with only ${W.show.length - shown} of his ${W.show.length} moves` : `${nm} with none of his moves. Tap one to add it.`)
    : pick.length ? one ? `If ${nm} had not ${low(one)}`.replace('had not left in free agency: ', 'had not let walk: ') : `${nm} without ${shown} of his ${W.show.length} moves` : `${nm} as he is. Tap a move to take it out.`;
  const at = (v) => 100 * (W.pool.length + 1 - v) / Math.max(1, W.pool.length);
  $('wiRank').innerHTML = `<div class="wi-r"><b>${ord(now)}</b><span class="ts">now</span></div><span class="wi-a" aria-hidden="true">→</span><div class="wi-r new ${rank < now ? 'up' : rank > now ? 'dn' : ''}"><b>${ord(rank)}</b><span class="ts">${rank === now ? 'no change' : `${rank < now ? '▲ up' : '▼ down'} ${Math.abs(rank - now)}`}</span></div>
    <div class="wi-f"><span>Wins added <b>${sgn(V.gva)}</b> → <b>${sgn(V.gva + r.pts)}</b></span><span>Titles added <b>${tt(V.titles)}</b> → <b>${tt(V.titles + r.tit)}</b></span></div>`;
  $('wiTrack').innerHTML = `<i class="a" style="left:${at(now)}%"></i><i class="b" style="left:${at(rank)}%"></i>`; $('wiOf').textContent = `of ${B.length} ${whom}, everyone else as they are`;
  // the one move his place leans on most: out by itself, with what falls with it, it moves him the furthest
  if (!W.lean) W.lean = W.show.map((i) => { const v = base + wiSum(wiDown(new Set([i]))).score; return { i, r: wiRank(v), by: Math.abs(v - base) }; }).sort((p, q) => Math.abs(q.r - now) - Math.abs(p.r - now) || q.by - p.by)[0];
  const ln = W.lean, m1 = M[ln.i];
  $('wiLean').innerHTML = ln.r === now ? `No single move decides his place: he is ${ord(now)} without any one of them.` : `His place leans most on one move: ${esc(low(m1))} (${m1.d.slice(0, 4)}). Without it he would be <b class="${ln.r > now ? 'b' : 'g'}">${ord(ln.r)}</b>, not ${ord(now)}. <button class="chip" type="button" id="wiLeanB">See it</button>`;
  $('wiReset').disabled = !W.on.size;
  $('wiBar').hidden = !W.on.size; $('wiBarT').innerHTML = `${esc(nm)} <b>${ord(now)}</b> → <b class="${rank < now ? 'g' : rank > now ? 'b' : ''}">${ord(rank)}</b>${rank === now ? '' : ` <span class="ts">${rank < now ? '▲ up' : '▼ down'} ${Math.abs(rank - now)}</span>`}`;
  wiChart(out); wiCard(out); wiSeasons(r.by);
  const kinds = [['trade', 'Trades'], ['draft', 'Draft picks'], ['signing', 'Signings'], ['re-signing', 'Re-signings and extensions']];
  $('wiAll').innerHTML = kinds.map(([k, l]) => { const ids = W.show.filter((i) => wiFam(M[i].t) === k); if (!ids.length) return ''; const set = ids.every((i) => W.on.has(i)); return `<button class="chip" type="button" data-k="${k}" aria-pressed="${set}">${l} ${ids.length}</button>`; }).join('');
  $('wiAllL').textContent = W.only ? 'Keep all of one kind' : 'Take out all of one kind';
  $('wiList').innerHTML = W.big.slice(0, W.n).map((i) => { const m = M[i], o = out.has(i); return `<li class="${o ? 'out' : ''}"><button type="button" class="wi-t" role="switch" aria-checked="${!o}" data-i="${i}" aria-label="${esc(clip(m.l, 90))}"><i></i></button><button type="button" class="wi-l" data-s="${i}"><span class="wi-n">${esc(clip(m.l, 92))}</span><span class="ts">${m.d.slice(0, 4)} · ${wiKind[m.t] || cap1(m.t)}</span></button><b class="${m.w >= 0 ? 'g' : 'b'}">${m.w >= 0 ? '▲' : '▼'} ${sgn(m.a)}<i>wins</i><span>${tt(m.b)}<i>titles</i></span></b></li>`; }).join('');
  $('wiMore').hidden = W.n >= W.big.length;
}
const wiFam = (t) => ({ 'sign-and-trade': 'trade', extension: 're-signing', 'waiver claim': 'signing' }[t] || t);
// time runs across; up is a move that helped, down one that hurt; square roots, so small moves can still be seen
function wiChart(out) {
  const W = WI, M = W.d.moves, svg = $('wiSvg'), w = Math.max(290, width(svg)), H = 300, L = 8, R = 8, mid = 150, t = (x) => Date.parse(x), ids = W.show;
  const a0 = t(M[ids[0]].d) - 6e9, z0 = t(M[ids[ids.length - 1]].d) + 6e9, len = (z0 - a0) / W.zoom, half = 0.5 / W.zoom;
  W.mid = Math.max(half, Math.min(1 - half, W.mid));
  const a = a0 + (W.mid - half) * (z0 - a0), x = (q) => L + (w - L - R) * (t(q) - a) / len, m = Math.max(...ids.map((i) => Math.abs(M[i].w)), 1), y = (v) => mid - Math.sign(v) * Math.sqrt(Math.abs(v) / m) * 112;
  const y0 = +new Date(a).getFullYear(), y1 = +new Date(a + len).getFullYear(), every = Math.max(1, Math.ceil((y1 - y0 + 1) / (w / 46)));
  let h = '';
  for (let k = y0 + 1; k <= y1; k++) { const X = x(`${k}-01-01`); if (X < 14 || X > w - 14) continue; if ((k - y0) % every === 0) h += `<line x1="${X}" x2="${X}" y1="18" y2="${H - 22}" stroke="#ECEBE8"/><text x="${X}" y="${H - 6}" text-anchor="middle">${every > 1 || w < 500 ? `'${String(k).slice(2)}` : k}</text>`; }
  h += `<text class="k g" x="${L}" y="12">▲ Helped</text><text class="k b" x="${L}" y="${H - 26}">▼ Hurt</text>`;
  W.pts = [];
  const lab = new Set(ids.filter((i) => x(M[i].d) >= 0 && x(M[i].d) <= w).sort((p, q) => Math.abs(M[q].w) - Math.abs(M[p].w)).slice(0, 40));
  ids.slice().sort((p, q) => (p === W.sel) - (q === W.sel) || Math.abs(M[p].w) - Math.abs(M[q].w)).forEach((i) => {
    const v = M[i].w, X = x(M[i].d), Y = y(v); if (X < -8 || X > w + 8) return;
    const o = out.has(i), big = lab.has(i), c = v >= 0 ? '#1F7A4D' : '#BC3A2C', r = i === W.sel ? 8 : big ? 5.5 : 2.6;
    W.pts.push([i, X, Y, big]);
    if (big || i === W.sel) h += `<line x1="${X.toFixed(1)}" x2="${X.toFixed(1)}" y1="${mid}" y2="${Y.toFixed(1)}" stroke="${o ? '#B9BDC3' : c}" stroke-width="${i === W.sel ? 2.5 : 1.5}"${o ? ' stroke-dasharray="3 3"' : ''}/>`;
    h += `<circle cx="${X.toFixed(1)}" cy="${Y.toFixed(1)}" r="${r}" fill="${o ? '#fff' : c}" stroke="${i === W.sel ? '#191B1F' : o ? '#8A93A0' : '#fff'}" stroke-width="${i === W.sel ? 2 : 1.2}"/>`;
  });
  h += `<line x1="0" x2="${w}" y1="${mid}" y2="${mid}" stroke="#191B1F"/>`;
  svg.setAttribute('viewBox', `0 0 ${w} ${H}`); svg.setAttribute('height', H); svg.innerHTML = h; W.w = w;
  $('wiIn').disabled = W.zoom >= 16; $('wiOutZ').disabled = W.zoom <= 1; $('wiPan').hidden = W.zoom <= 1;
}
function wiCard(out) {
  const W = WI, M = W.d.moves, i = W.sel, m = M[i], o = out.has(i), at = W.show.indexOf(i);
  const link = (W.only ? wiUp(new Set([i])) : wiDown(new Set([i]))); link.delete(i);
  const L = [...link].filter((j) => !M[j].h).sort((p, q) => Math.abs(M[q].w) - Math.abs(M[p].w));
  const say = W.only ? `${o ? 'Adding it also adds' : 'It came with'} ${L.length === 1 ? 'the move' : `the ${L.length} moves`} that brought what he sent or kept` : `${o ? 'Out with it' : 'Taking it out also undoes'}${o ? ':' : ''} ${L.length === 1 ? 'one later move' : `${L.length} later moves`} that used what it brought`;
  $('wiCard').innerHTML = `<div class="wi-h"><button class="chip" type="button" data-go="-1" aria-label="The move before"${at <= 0 ? ' disabled' : ''}>‹</button><span class="ts">${esc(m.d)} · ${wiKind[m.t] || cap1(m.t)}</span><button class="chip" type="button" data-go="1" aria-label="The next move"${at >= W.show.length - 1 ? ' disabled' : ''}>›</button></div>
    <p class="wi-m">${esc(clip(m.f || m.l, 240))}</p><p class="wi-v"><b class="${m.w >= 0 ? 'g' : 'b'}">${m.w >= 0 ? '▲ Helped' : '▼ Hurt'}: ${both(m.a, m.b)}</b>${L.length && !W.only ? ' <span class="ts">with what hangs on it</span>' : ''}</p>
    ${L.length ? `<details class="fold"><summary>${say}</summary><ul>${L.slice(0, 12).map((j) => `<li>${M[j].d.slice(0, 4)}: ${esc(clip(M[j].l, 110))} (${both(M[j].a, M[j].b)})</li>`).join('')}${L.length > 12 ? `<li>and ${L.length - 12} smaller ones</li>` : ''}</ul></details>` : ''}
    <button class="wi-go${o ? ' back' : ''}" type="button">${o ? (W.only ? 'Keep this move' : 'Put it back') : 'Take it out'}</button><p class="cap">Without it, ${wiGone(m)}.</p>`;
}
// the title chance each season he was in charge: as it was, and at the strength left
function wiSeasons(by) {
  const C = WI.d.C, ys = Object.keys(C).sort(), svg = $('wiSea'), w = Math.max(290, width(svg)), H = 150, base = 122, gap = (w - 4) / Math.max(1, ys.length), bw = Math.min(16, gap * 0.36);
  const v = ys.map((y) => { const z = wiAt(C[y], 0), q = by[y] ? wiAt(C[y], by[y]) : z; return [y, z, Math.max(0, q)]; }), m = Math.max(0.1, ...v.flatMap((q) => q.slice(1))), every = Math.max(1, Math.ceil(30 / gap));
  $('wiSeaP').hidden = !ys.length; if (!ys.length) return;
  svg.setAttribute('viewBox', `0 0 ${w} ${H}`); svg.setAttribute('height', H);
  const top = v.reduce((p, q) => (Math.max(q[1], q[2]) > Math.max(p[1], p[2]) ? q : p));
  svg.innerHTML = v.map(([y, p, q], i) => { const X = 2 + gap * (i + 0.5), h = (z) => Math.max(1.5, z / m * 96); return `<rect x="${X - bw - 1}" y="${base - h(p)}" width="${bw}" height="${h(p)}" rx="2" fill="#B9C0CA"/><rect x="${X + 1}" y="${base - h(q)}" width="${bw}" height="${h(q)}" rx="2" fill="#22395A"/>${(ys.length - 1 - i) % every === 0 ? `<text x="${X}" y="${base + 17}" text-anchor="middle">'${y.slice(2)}</text>` : ''}${y === top[0] ? `<text class="k" x="${Math.max(16, Math.min(w - 16, X))}" y="${base - h(Math.max(p, q)) - 5}" text-anchor="middle">${place(Math.max(p, q))}</text>` : ''}`; }).join('') + `<line x1="0" x2="${w}" y1="${base}" y2="${base}" stroke="#C9CBCE"/>`;
  svg.setAttribute('aria-label', `Title chance by season, as it was and in this what-if: ${v.map((q) => `${seasonOf(q[0])} ${place(q[1])} and ${place(q[2])}`).join('; ')}`);
}
function wiStart() {
  $('wiMode').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b || !WI) return; WI.only = b.dataset.v === 'only'; WI.on = new Set(); wiDraw(); });
  ['wiReset', 'wiReset2'].forEach((k) => $(k).addEventListener('click', () => { WI.on = new Set(); wiDraw(); }));
  $('wiAll').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; const ids = WI.show.filter((i) => wiFam(WI.d.moves[i].t) === b.dataset.k), all = ids.every((i) => WI.on.has(i)); ids.forEach((i) => (all ? WI.on.delete(i) : WI.on.add(i))); wiDraw(); });
  $('wiMore').addEventListener('click', () => { WI.n += 12; wiDraw(); });
  $('wiLean').addEventListener('click', (e) => { if (!e.target.closest('button')) return; WI.sel = WI.lean.i; wiSee(true); wiDraw(); $('wiCard').scrollIntoView({ block: 'nearest' }); });
  $('wiList').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.i) { const i = +b.dataset.i; wiFlip(i); const n = $('wiList').querySelector(`[data-i="${i}"]`); if (n) n.focus({ preventScroll: true }); } else { WI.sel = +b.dataset.s; wiDraw(); $('wiChart').scrollIntoView({ block: 'nearest' }); } });
  $('wiCard').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; if (b.classList.contains('wi-go')) return wiFlip(WI.sel); const k = WI.show.indexOf(WI.sel) + +b.dataset.go; if (WI.show[k] != null) { WI.sel = WI.show[k]; wiSee(); wiDraw(); } });
  const zoom = (f) => { WI.zoom = Math.max(1, Math.min(16, WI.zoom * f)); wiSee(true); wiDraw(); };
  $('wiIn').addEventListener('click', () => zoom(2)); $('wiOutZ').addEventListener('click', () => zoom(0.5));
  // a tap takes the nearest move; a sideways drag moves along the years; up and down still scrolls the page
  const svg = $('wiSvg'); let p = null;
  svg.addEventListener('pointerdown', (e) => { p = { x: e.clientX, y: e.clientY, mid: WI.mid, moved: false }; });
  svg.addEventListener('pointermove', (e) => { if (!p) return; const dx = e.clientX - p.x; if (Math.abs(dx) > 8) p.moved = true; if (p.moved && WI.zoom > 1) { WI.mid = p.mid - dx / WI.w / WI.zoom; wiChart(wiOut()); } });
  const up = (e) => { const q = p; p = null; if (!q || q.moved || e.type === 'pointercancel') return; const b = svg.getBoundingClientRect(), k = WI.w / b.width, X = (e.clientX - b.left) * k, Y = (e.clientY - b.top) * k;
    const near = WI.pts.map(([i, x, y, big]) => [i, Math.hypot(x - X, y - Y) - (big ? 8 : 0)]).sort((m, n) => m[1] - n[1])[0]; if (near && near[1] < 34) { WI.sel = near[0]; wiDraw(); } };
  svg.addEventListener('pointerup', up); svg.addEventListener('pointercancel', up); svg.addEventListener('pointerleave', () => { p = null; });
}
// keep the chosen move in view when the years are zoomed
function wiSee(centre) { const M = WI.d.moves, a = Date.parse(M[WI.show[0]].d), z = Date.parse(M[WI.show[WI.show.length - 1]].d), at = (Date.parse(M[WI.sel].d) - a) / Math.max(1, z - a); if (centre || Math.abs(at - WI.mid) > 0.42 / WI.zoom) WI.mid = at; }
