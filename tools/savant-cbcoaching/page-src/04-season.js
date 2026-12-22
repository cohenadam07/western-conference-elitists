
// ---------------------------------------------------------------- the team-season file: rotation, pairs, quadrant, minutes vs impact
const pname = p => TFILE.names[p] || TFILE.names[String(p)] || COACH.player_names?.[String(p)] || String(p);
function wireSeasonTabs(root){
  root.querySelectorAll('[data-season]').forEach(x => x.addEventListener('click', () => { state.season = x.dataset.season; state.game = null; loadSeason(state.season); }));
}
const REGM = 40, HALFM = 20, REGS = 2400;
const clockAt = m => `${HALFM - (m % HALFM)}:00 of the ${m < HALFM ? '1st' : '2nd'} half`;
const axisHTML = () => `<div class="rotaxis halves"><span>1st half</span><span>2nd half</span></div>`;

// what a game's intervals say about each regular: missing (no minutes at all), or off his usual windows
function gameDeviations(g, rows){
  const missing = [], off = [];
  for (const r of rows) {
    if (!r.windows || !r.windows.length) continue;
    const iv = g.iv?.[r.id] || g.iv?.[String(r.id)];
    if (!iv) { missing.push(r); continue; }
    // minutes on the floor outside his windows + window minutes he sat
    const on = new Array(REGM).fill(0);
    for (const [a, b] of iv) for (let s = a; s < Math.min(b, REGS); s += 60) on[Math.floor(s / 60)] = 1;
    const win = new Array(REGM).fill(0);
    for (const [a, b] of r.windows) for (let m = a; m <= b; m++) win[m] = 1;
    let dev = 0; for (let m = 0; m < REGM; m++) if (on[m] !== win[m]) dev++;
    if (dev >= 8) off.push([r, dev]);
  }
  return {missing, off: off.sort((a, b) => b[1] - a[1])};
}
function gameTip(g, rows){
  const d = gameDeviations(g, rows);
  const res = `${g.margin > 0 ? 'won' : 'lost'} by ${Math.abs(g.margin)}${g.ot ? ' in OT' : ''}`;
  const causes = CAUSES.map((c, k) => `${CAUSE_L[c]} ${g.scripted ? (100 * g.causes[k] / g.scripted).toFixed(0) : 0}%`).join(' · ');
  return `<b>${g.date} ${g.home ? 'vs' : '@'} ${esc(teamName(g.opp))}</b>, ${res}${g.garbage ? ' <span class="k">· garbage time</span>' : ''}<br>` +
    `<b>${(100 * g.share).toFixed(0)}%</b> of ${g.scripted} scripted player-minutes went off script<br><span class="k">${causes}</span>` +
    (d.missing.length ? `<br>missing: ${d.missing.map(r => playerLink(r.id, r.name)).join(', ')}` : '') +
    (d.off.length ? `<br>off his usual windows: ${d.off.slice(0, 6).map(([r, dv]) => `${playerLink(r.id, r.name)} <span class="k">${dv} min</span>`).join(', ')}` : '') +
    `<br><span class="k">click to lay this game over the Rotation Map</span>`;
}
function gameLine(g, rows){
  const d = gameDeviations(g, rows);
  return `<b>${g.date} ${g.home ? 'vs' : '@'} ${esc(teamName(g.opp))}</b>, ${g.margin > 0 ? 'won' : 'lost'} by ${Math.abs(g.margin)}${g.ot ? ' in OT' : ''}: ${(100 * g.share).toFixed(0)}% of scripted minutes off script (${CAUSES.map((c, k) => `${CAUSE_L[c]} ${g.causes[k]}`).join(', ')} of ${g.scripted} player-minutes)${g.garbage ? ' · garbage time' : ''}.${d.missing.length ? ` Missing: ${d.missing.map(r => playerLink(r.id, r.name)).join(', ')}.` : ''}${d.off.length ? ` Off their usual windows: ${d.off.slice(0, 6).map(([r]) => playerLink(r.id, r.name)).join(', ')}.` : ''} Red marks on the map: who was actually on the floor.`;
}
function offScriptChart(view, rows){
  const G = view.game_rows; if (!G.length) return '<div class="empty">no games</div>';
  const W = CW(), H = W < 600 ? 150 : 190, left = 36, bottom = 22, top = 8, n = G.length, bw = (W - left - 8) / n;
  const val = (g, k) => g.scripted ? 100 * g.causes[k] / g.scripted : 0;
  const tot = g => state.allCauses ? CAUSES.reduce((s, c, k) => s + val(g, k), 0) : val(g, 3);
  const ymax = Math.max(10, Math.ceil(Math.max(...G.map(tot)) / 10) * 10);
  const y = v => top + (H - top - bottom) * (1 - v / ymax);
  let svg = `<svg class="chart" viewBox="0 0 ${W} ${H}">`;
  for (let g = 0; g <= ymax; g += ymax > 40 ? 20 : 10) svg += `<line x1="${left}" x2="${W - 8}" y1="${y(g)}" y2="${y(g)}" stroke="#E4E1D9"/><text x="${left - 5}" y="${y(g) + 3}" font-size="9" text-anchor="end" fill="#8A95A3">${g}%</text>`;
  let lastMo = null;
  G.forEach((g, i) => {
    const x = left + i * bw;
    let acc = 0;
    const order = state.allCauses ? [3, 0, 1, 2] : [3];
    svg += `<g class="hit" data-g="${i}"${tipAttr(gameTip(g, rows))}><rect x="${x}" y="${top}" width="${bw}" height="${H - top - bottom}" fill="transparent"/>`;
    for (const k of order) { const v = val(g, k); if (v <= 0) continue; svg += `<rect x="${x + bw * .12}" y="${y(acc + v)}" width="${Math.max(1, bw * .76)}" height="${y(acc) - y(acc + v)}" fill="${CAUSE_C[CAUSES[k]]}"/>`; acc += v; }
    if (state.game === i) svg += `<rect x="${x + bw * .06}" y="${top}" width="${bw * .88}" height="${H - top - bottom}" fill="none" stroke="#BC3A2C" stroke-width="1.5"/>`;
    svg += '</g>';
    const mo = g.date.slice(0, 7);
    if (mo !== lastMo) { if (lastMo) svg += `<line x1="${x}" x2="${x}" y1="${top}" y2="${H - bottom}" stroke="#D9D6CF"/>`; svg += `<text x="${x + 2}" y="${H - 7}" font-size="9" fill="#8A95A3">${new Date(g.date + 'T12:00:00').toLocaleString('en-US', {month:'short'})}</text>`; lastMo = mo; }
  });
  svg += `<line x1="${left}" x2="${W - 8}" y1="${y(0)}" y2="${y(0)}" stroke="#C4C0B6"/></svg>`;
  return svg;
}
function drawMap(cv, rows, base, outline, game, cell){
  const n = rows.length; if (!n) { cv.width = 1; cv.height = 1; return; }
  const CW = cell || 24, CH = cell || 22, W = REGM * CW, H = n * CH;
  cv.width = W; cv.height = H; cv.style.height = (n * CH) + 'px';
  const ctx = cv.getContext('2d');
  ctx.fillStyle = '#22395A'; ctx.fillRect(0, 0, W, H);
  rows.forEach((r, i) => {
    const arr = base === 'all' ? r.all : r.played;
    for (let m = 0; m < REGM; m++) {
      const v = (arr[m] || 0) / 100;
      ctx.fillStyle = mix('#22395A', '#C2A263', Math.pow(v, 0.9)); ctx.fillRect(m * CW, i * CH, CW, CH);
    }
    if (outline) for (const [a, b] of r.windows || []) { ctx.strokeStyle = 'rgba(255,255,255,.9)'; ctx.lineWidth = 1.5; ctx.strokeRect(a * CW + .75, i * CH + 1.5, (b - a + 1) * CW - 1.5, CH - 3); }
  });
  ctx.strokeStyle = 'rgba(255,255,255,.35)'; ctx.lineWidth = 1;
  ctx.lineWidth = 2.5; ctx.strokeStyle = 'rgba(255,255,255,.75)'; ctx.beginPath(); ctx.moveTo(HALFM * CW + .5, 0); ctx.lineTo(HALFM * CW + .5, H); ctx.stroke(); ctx.lineWidth = 1;
  ctx.strokeStyle = 'rgba(255,255,255,.18)'; for (const q of [4, 8, 12, 16, 24, 28, 32, 36]) { ctx.beginPath(); ctx.moveTo(q * CW + .5, 0); ctx.lineTo(q * CW + .5, H); ctx.stroke(); }
  if (game && game.iv) {
    rows.forEach((r, i) => {
      const iv = game.iv[r.id] || game.iv[String(r.id)]; if (!iv) return;
      ctx.fillStyle = 'rgba(188,58,44,.9)';
      for (const [a, b] of iv) { const x0 = Math.min(W, a / 60 * CW), x1 = Math.min(W, b / 60 * CW); ctx.fillRect(x0, i * CH + CH - 5, Math.max(1, x1 - x0), 4); }
    });
  }
}
// hover on the map: the man, the minute and the share. The box opens to the right of the pointer
// so it never sits on the names column.
function wireMapHover(cv, rows, base, month){
  const n = rows.length; if (!n) return;
  const move = e => {
    const r = cv.getBoundingClientRect();
    const m = Math.min(REGM - 1, Math.max(0, Math.floor((e.clientX - r.left) / r.width * REGM))), i = Math.min(n - 1, Math.max(0, Math.floor((e.clientY - r.top) / r.height * n)));
    const key = `${cv.id || cv.dataset.month}:${i}:${m}`;
    if (tipKey === key) return;
    tipKey = key; tipAnchor = cv;
    const row = rows[i], arr = base === 'all' ? row.all : row.played, v = arr[m] || 0;
    const inWin = (row.windows || []).some(([a, b]) => m >= a && m <= b);
    showTip(`<b>${playerLink(row.id, row.name)}</b>: on the floor in <b>${Math.round(v)}%</b> of ${base === 'all' ? 'all games' : 'the games he played'} at ${clockAt(m)}${month ? ` <span class="k">(${month})</span>` : ''}${inWin ? '<br><span class="k">inside his usual window</span>' : ''}`, e.clientX, e.clientY, {minLeft: r.left + 4});
  };
  cv.addEventListener('pointermove', move);
  cv.addEventListener('pointerdown', move);
  cv.addEventListener('pointerleave', () => armHide(200));
}

