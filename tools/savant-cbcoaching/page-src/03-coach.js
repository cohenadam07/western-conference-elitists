
// ---------------------------------------------------------------- coach page
// the page opens on the season in progress when he is coaching it, on his career when he is not
const firstMode = () => COACH.seasons.some(s => s.season === IDX.meta.current) ? IDX.meta.current : 'career';
// a coach's address: his id, then the season and the tab when they are not the first ones
const coachHash = (season, tab) => `c=${COACH.id}${season === firstMode() ? '' : `&season=${season}`}${tab === 'overview' ? '' : `&tab=${tab}`}`;
function pickSeason(season){
  const h = coachHash(season, state.tab);
  if (decodeURIComponent(location.hash.slice(1)) === h) return;
  const y = window.scrollY;
  history.replaceState(null, '', '#' + h);
  state.mode = season;
  const rotSeasons = COACH.seasons.filter(s => s.rotation);
  state.season = season !== 'career' && rotSeasons.find(s => s.season === season) ? season : state.season;
  state.game = null;
  renderCoach();
  window.scrollTo(0, y);
}
const modeRow = () => state.mode === 'career' ? null : COACH.seasons.find(s => s.season === state.mode);
const modeLabel = () => state.mode === 'career' ? 'career' : `${state.mode} ${tAbbr(modeRow()?.team) || ''}`;
// a season under the 41-game line but in progress is ranked provisionally among coaches with 10+ games
const liveMode = sr => !!(sr && !sr.ranked && sr.live_pct);
const seasonPct = sr => liveMode(sr) ? sr.live_pct : (sr.ranked ? sr.pct || {} : {});
const seasonPools = sr => liveMode(sr) ? (sr.live_pools || {}) : (IDX.league[sr.season]?.pools || {});
// An early read: a coach (or a stat) short of the ranked line, placed against the ranked coaches without joining
// them. The pipeline writes it as `early`; the row draws it hatched and says so.
const withEarly = v => miss(v.pct) && !miss(v.early) ? {...v, pct: v.early, isEarly: true} : v;
const earlyRows = rows => Object.fromEntries(Object.entries(rows).map(([k, v]) => [k, withEarly(v)]));
function cardRows(sr, page){
  // {key: {v, n, pct, pool, seasons}} for the career or for one season, for this coach or a compared one
  page = page || COACH;
  // a career counts finished seasons (B109), so a first-year coach has none yet: his career so far is this season
  if (!sr && !Object.keys(page.career.stats).length && page.seasons.length) sr = page.seasons[page.seasons.length - 1];
  if (!sr) return earlyRows(page.career.stats);
  const row = page.seasons.includes(sr) ? sr : page.seasons.find(s => s.season === sr.season);
  if (!row) return {};
  const pools = seasonPools(row), P = seasonPct(row), out = {};
  for (const [k, v] of Object.entries(row.values || {})) if (v && !miss(v[0])) out[k] = {v: v[0], n: v[1], pct: P[k], early: row.early?.[k], pool: pools[k], seasons: 1};
  return earlyRows(out);
}

// a man with no season since 1996-97 has a record and a lineage, and nothing the other tabs could show
const tabsFor = () => COACH.seasons.length ? TABS : TABS.filter(t => t[0] === 'overview' || t[0] === 'tree');
function renderCoach(){
  if (!tabsFor().some(t => t[0] === state.tab)) state.tab = 'overview';
  const el = document.getElementById('coach');
  const sr = modeRow();
  const parts = [];
  parts.push(renderIdentity(sr));
  parts.push(`<nav class="ctabs" aria-label="${esc(COACH.name)}, by subject">${tabsFor().map(([k, l]) => `<a href="#${coachHash(state.mode, k)}" data-ctab="${k}" class="${k === state.tab ? 'on' : ''}"${k === state.tab ? ' aria-current="page"' : ''}>${l}</a>`).join('')}</nav>`);
  if (COACH.seasons.length) parts.push(renderControls(sr));
  parts.push(withDotKey(TAB_BODY[state.tab](sr)));
  el.innerHTML = parts.join('');
  wireCoach();
  if (state.tab === 'rotation') loadSeason(state.season);
  if (state.tab === 'roster') loadResources(sr);
  const fb = document.querySelector('#fpplate .tab');
  document.querySelectorAll('#fpplate [data-fp]').forEach(x => x.addEventListener('click', () => drawFingerprint(x.dataset.fp, sr)));
  drawFingerprint(fb ? fb.dataset.fp : null, sr);
  const embed = document.getElementById('treeEmbed');
  if (embed) mountTree(embed, COACH.id);
  const on = document.querySelector('.ctabs .on');
  if (on && on.offsetLeft + on.offsetWidth > on.parentNode.clientWidth) on.parentNode.scrollLeft = on.offsetLeft - 40;
  requestAnimationFrame(() => document.querySelectorAll('.fill[data-w]').forEach(f => { f.style.width = f.dataset.w + '%'; }));
}

// the key to the dots, above the first card that has them: always in view, not behind "What the bars mean"
const DOT_KEY = [[3, 'follows the coach'], [2, 'partly'], [1, 'roster or chance']];
function withDotKey(html){
  if (!html.includes('class="dots" role="img"')) return html;
  const key = `<p class="dotkey">${DOT_KEY.map(([n, l]) => `<span><span class="dots" role="img" aria-label="${n} dot${n === 1 ? '' : 's'}">${dotMarks(n)}</span>${l}</span>`).join('')}</p>`;
  return html.replace('<div class="panels">', () => key + '<div class="panels">');
}
const panels = (...html) => `<div class="panels">${html.join('')}</div>`;
const lineupCards = () => `<div class="col wide" id="rotation"><h2 class="col-h">The Rotation Map</h2><p class="since">When each man plays, 2023-24 on, in the games CBB Savant's lineup gate passes · updated after every game · the model's view, not a verdict · hover a cell for the man, the minute and the share</p><div id="rotbody"></div></div>` +
  `<div class="col wide" id="pairs"><h2 class="col-h">Who he plays together</h2><p class="since">2023-24 on · above the diagonal: share of the row's minutes with the column; below: net together, pulled toward the team by 1,800 possessions (CBB Savant's pair constant) · hover a cell</p><div id="pairbody"></div></div>` +
  `<div class="col wide" id="quad"><h2 class="col-h">Is he playing his best groups?</h2><p class="since">2023-24 on · five-man units with 10+ minutes: minutes against a projection from the five men's Savant rates · ${IDX.meta.fits.parts?.validated ? 'validated out of sample' : '<b>unvalidated</b>: out of sample it barely beat the team\'s own net'} · hover a dot</p><div id="quadbody"></div></div>` +
  `<div class="col wide" id="mvi"><h2 class="col-h">Who he trusts</h2><p class="since">2013-14 on · minutes per game against Savant rate, with D1's fair-minutes line that season · hover a dot</p><div id="mvibody"></div></div>`;
const moneyCard = () => `<div class="col wide" id="resources"><h2 class="col-h">Did he win with money, or without it?</h2><p class="since">every D1 program-season: men's basketball spending percentile (EADA) against net above the roster model; his seasons ringed · from 2021-22 NIL and collective money is not in EADA, so read those seasons as weaker · hover a dot</p><div id="resbody"><wce-loading size="sm" panel kind="chart" label="Loading the programs">Loading…</wce-loading></div></div>`;
const TAB_BODY = {
  overview: sr => COACH.seasons.length ? panels(renderApart(sr), panelHTML('results', 'Results', sr)) + renderCareerChart() + renderScouting(sr) + renderArrival() : renderCareerChart() + renderStaff(sr) + renderSeasons(),
  system: sr => panels(panelHTML('offense', 'Offensive habits', sr), panelHTML('defense', 'Defensive habits', sr)) + renderDiet(sr, 'o') + renderDiet(sr, 'd') + renderDrift() + renderComps(sr),
  rotation: sr => panels(panelHTML('subs', 'Substitution habits', sr), panelHTML('minutes', 'Who gets the minutes', sr)) + lineupCards(),
  game: sr => panels(panelHTML('timeouts', 'Timeouts', sr, null, 'the coach\'s own, never the TV timeouts'), panelHTML('ato', 'Out of a timeout', sr), panelHTML('late', 'The clock and late games', sr), panelHTML('challenges', 'Challenges', sr, null, '', challengeLine(sr))) + renderManagement(sr) + panels(panelHTML('situations', 'Situation by situation', sr)) + renderSplits(sr),
  roster: sr => panels(panelHTML('roster', 'Where his minutes come from', sr)) + renderRosterBuilding(sr) + panels(panelHTML('resources', 'Resources', sr)) + moneyCard(),
  players: sr => panels(panelHTML('development', 'Players under him', sr)) + renderDevelopment(sr) + renderFits(),
  march: sr => panels(panelHTML('march', 'Against the seed and the odds', sr)) + renderTournament(sr),
  tree: sr => `<div class="col wide" id="treecard"><h2 class="col-h">His place in the tree</h2><p class="since">drag to pan, scroll or pinch to zoom, hover a coach to light his line, click to open his page · <a href="#tree=${COACH.id}">the whole forest ↗</a></p><div class="treestage embed" id="treeEmbed"></div></div>` + renderStaff(sr),
  all: sr => panels(...IDX.groups.map(g => panelHTML(null, IDX.group_labels[g] || g, sr, IDX.stats.filter(s => s.group === g).map(s => s.key)))) + renderSeasons(),
};
// what sets him apart: the tendencies furthest from the middle, among those that at least partly follow a coach to a new
// team (two dots or three). Stats that say the same thing twice count once, and spending is his school's, not his.
const TWIN = {early: 'pace', sec_poss: 'pace', trans: 'pace', first_sub: 'spell', top7share: 'depth10', starters_min: 'depth10'};
function apartKeys(sr){
  const rows = cardRows(sr), seen = new Set();
  return IDX.stats.filter(s => s.kind === 'much' && s.group !== 'context' && s.group !== 'resources' && (travelOf(s.key)?.level || 0) >= 2 && !miss(rows[s.key]?.pct) && Math.abs(rows[s.key].pct - 50) >= 15)
    .sort((a, b) => Math.abs(rows[b.key].pct - 50) - Math.abs(rows[a.key].pct - 50))
    .filter(s => { const t = TWIN[s.key] || s.key; return !seen.has(t) && seen.add(t); }).slice(0, 8).map(s => s.key);
}
function renderApart(sr){
  const keys = apartKeys(sr);
  if (!keys.length) return '';
  return panelHTML(null, 'What sets him apart', sr, keys, 'his habits furthest from the average coach, of the kind that follow coaches to new teams');
}
// how the system has changed: six habits, season by season, as percentiles
const DRIFT = ['pace', 'fg3r', 'rim', 'press', 'to_g', 'tr_min'];
function renderDrift(){
  const S = COACH.seasons.filter(s => !s.in_progress || seasonPct(s).pace != null);
  if (S.length < 2) return '';
  const cell = k => {
    const pts = S.map((s, i) => [i / (S.length - 1) * 300, cardRows(s)[k]?.pct, s]).filter(p => !miss(p[1]));
    if (pts.length < 2) return '';
    const y = p => 6 + (100 - p) * .8;
    return `<div><b>${esc(STATS[k].label)}</b><svg viewBox="-6 0 312 92" preserveAspectRatio="none" role="img" aria-label="${esc(STATS[k].label)}, ${pts[0][2].season} to ${pts[pts.length - 1][2].season}"><line x1="0" x2="300" y1="${y(50)}" y2="${y(50)}" stroke="#C9C7C0" stroke-dasharray="3 3"/><polyline points="${pts.map(p => `${p[0].toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ')}" fill="none" stroke="#22395A" stroke-width="2" vector-effect="non-scaling-stroke"/>${pts.map(p => `<line class="hit" x1="${p[0].toFixed(1)}" x2="${p[0].toFixed(1)}" y1="${y(p[1]).toFixed(1)}" y2="${y(p[1]).toFixed(1)}" stroke="#22395A" stroke-width="7" stroke-linecap="round" vector-effect="non-scaling-stroke"${tipAttr(`<b>${p[2].season} ${esc(teamName(p[2].team))}</b><br>${esc(STATS[k].label)}: ${fmt(STATS[k], p[2].values[k][0])}, ${ord(p[1])} percentile`)}/>`).join('')}</svg><div class="ends"><span>${pts[0][2].season}</span><span>${pts[pts.length - 1][2].season}: ${ord(pts[pts.length - 1][1])}</span></div></div>`;
  };
  const cells = DRIFT.map(cell).filter(Boolean);
  return cells.length ? `<div class="col wide"><h2 class="col-h">How the system has changed</h2><p class="since">percentile among that season's coaches · a flat line is a coach who does the same thing with every roster · hover a dot</p><div class="sm3">${cells.join('')}</div></div>` : '';
}

// ---------------------------------------------------------------- identity card
// the career arc: one tick per season, height his wins per 82 against his own range, the star on his
// peak (playoff success first, then the regular season); a tick picks that season
function renderArcButton(){
  if (!COACH.records.length && !COACH.seasons.length) return '';
  const {peak} = arcPoints();
  const cur = state.mode === 'career' ? null : state.mode;
  return `<button type="button" class="arcbtn" id="arcBtn" aria-expanded="${state.arcOpen}">Career arc${cur && cur !== peak ? ` <span class="cur">${cur}</span>` : ''}${peak ? ` <span class="pk">★ ${peak}</span>` : ''}<span class="caret" aria-hidden="true">▾</span></button>`;
}

// ---------------------------------------------------------------- the controls bar
// the number, then its unit in a smaller face (config.U)
function valHTML(s, v){
  const t = fmt(s.unit, v);
  return t === '—' || !s.u || s.u === '%' ? t : `${t}<small class="u">${esc(s.u)}</small>`;
}

// ---------------------------------------------------------------- the panels: Savant's card rows
function statBtn(key, label){
  return `<button type="button" class="statbtn" data-stat="${key}" aria-expanded="false" title="Chart ${esc(label)} season by season" aria-label="Chart ${esc(label)} season by season"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 11.5L6 7l3 2.5L14 4"/><circle cx="2" cy="11.5" r="1.1"/><circle cx="6" cy="7" r="1.1"/><circle cx="9" cy="9.5" r="1.1"/><circle cx="14" cy="4" r="1.1"/></svg></button>`;
}
// the small line under a row's name: only what the bar's colour and hatching cannot say
const rowTag = bits => { const t = bits.filter(Boolean).map(esc).join(' · '); return t ? `<div class="tag">${t}</div>` : ''; };
function rowHTML(s, v, sr){
  const p = v.pct, un = v.n < s.thr || v.isEarly, col = s.kind === 'good' ? gradeColor(p) : muchColor();
  return `<div class="row${un ? ' un' : ''}${miss(p) ? ' na' : ''}" data-k="${s.key}"${tipAttr(statTip(s.key, {v: v.v, pct: p, avg: v.avg, pool: v.pool, n: v.n, seasons: v.seasons, season: sr?.season, early: v.isEarly}))}><div class="rl"><div class="name">${esc(s.label)}<wce-why k="cbcs.${s.key}"></wce-why></div>${rowTag([s.lower && 'lower is better', v.isEarly ? (sr ? sr.ranked || liveMode(sr) : COACH.career.eligible) && 'early read' : un && 'low sample', s.sub])}</div>
    <div class="track"><div class="tick" style="left:25%"></div><div class="tick mid" style="left:50%"></div><div class="tick" style="left:75%"></div><div class="fill" data-w="${miss(p) ? 0 : Math.max(p, 1.5)}" style="background:${col}"><div class="hatch"></div></div><div class="pnum" style="${pnumAt(miss(p) ? 0 : p)}${s.kind === 'good' && p >= 92 && !un ? ';color:#fff' : ''}">${miss(p) ? 'no percentile yet' : p}</div></div>
    <div class="rv">${valHTML(s, v.v)}</div>${dotsHTML(s.key)}${statBtn(s.key, s.label)}</div>`;
}
// compare: the way player compare draws it, one thin bar per coach inside the track
function cmpRowHTML(s, entries, sr){
  const bh = entries.length > 2 ? 12 : 14, gap = 4, pad = 5, trH = entries.length * bh + (entries.length - 1) * gap + 10;
  const items = entries.map(e => { const v = e.rows[s.key]; return v ? {pct: miss(v.pct) ? 0 : v.pct, p: v.pct, txt: fmt(s, v.v), v: v.v, n: v.n, pool: v.pool, early: v.isEarly, nm: e.name} : {pct: 0, p: null, txt: '—', nm: e.name}; });
  const bars = items.map((it, i) => `<div class="cbar" style="top:${pad + i * (bh + gap)}px;height:${bh}px;width:${Math.max(it.pct, 1.5)}%;background:${CMP_COLORS[i]}">${it.pct >= 22 ? `<span class="cbar-lab">${esc(last(it.nm))}${it.p != null ? ' ' + it.p : ''}</span>` : ''}</div>`).join('');
  const vals = items.map((it, i) => `<div class="cv"><span class="cdot" style="background:${CMP_COLORS[i]}"></span>${it.txt}</div>`).join('');
  const tip = `<b>${esc(s.label)}</b><br>` + items.map((it, i) => `<span class="cdot" style="background:${CMP_COLORS[i]};margin-right:5px"></span>${esc(it.nm)}: <b>${it.txt}</b>${it.p != null ? ` ${s.kind === 'good' ? pbox(it.p) : goldbox(it.p)}<span class="k">${it.early ? 'early read, against' : 'of'} ${it.pool ?? '—'}</span>` : ' <span class="k">not ranked</span>'}`).join('<br>') + `<div class="def">${esc(s.what)}</div>`;
  return `<div class="row nochart" data-k="${s.key}"${tipAttr(tip)}><div class="rl"><div class="name">${esc(s.label)}<wce-why k="cbcs.${s.key}"></wce-why></div>${rowTag([s.lower && 'lower is better'])}</div><div class="track" style="height:${trH}px"><div class="tick" style="left:25%"></div><div class="tick mid" style="left:50%"></div><div class="tick" style="left:75%"></div>${bars}</div><div class="rv" style="display:flex;flex-direction:column;align-items:flex-end;gap:2px">${vals}</div></div>`;
}
function cmpEntries(sr){
  const e = [{id: COACH.id, name: COACH.name, rows: cardRows(sr)}];
  for (const id of cmp) if (CMPC[id]) e.push({id, name: CMPC[id].name, rows: cardRows(sr, CMPC[id])});
  return e;
}
// one card of rows: a named list from ROWS, or the keys given
function panelHTML(id, title, sr, keys, note, after = ''){
  const cs = cardRows(sr), entries = cmp.length ? cmpEntries(sr) : null;
  const all = (keys || ROWS[id]).map(k => STATS[k]).filter(s => s && (cs[s.key] || (entries && entries.some(e => e.rows[s.key]))));
  if (!all.length) return sr || COACH.seasons.length ? `<div class="col"${id ? ` data-group="${id}"` : ''}><h2 class="col-h">${esc(title)}</h2><div class="empty">${sr ? `nothing for ${sr.season}` : 'nothing tracked in his seasons'}</div></div>` : '';
  const since = Math.min(...all.map(s => +s.first.slice(0, 4)).filter(Boolean));
  const when = sr ? `${sr.season} ${esc(tAbbr(sr.team))}, ${sr.g} games${!sr.ranked && !liveMode(sr) ? ` · under ${IDX.meta.rules.min_season_games} games, so every bar is an early read` : ''}` : COACH.career.eligible ? 'career, games-weighted' : Object.keys(COACH.career.stats).length ? 'his career so far, an early read' : '';
  return `<div class="col"${id ? ` data-group="${id}"` : ''}><h2 class="col-h">${esc(title)}</h2><p class="since">${note ? `${note} · ` : ''}${isFinite(since) ? `from ${since}-${String(since + 1).slice(2)} · ` : ''}${when}</p>${all.map(s => entries ? cmpRowHTML(s, entries, sr) : rowHTML(s, cs[s.key], sr)).join('')}${after}</div>`;
}
function explain(key, after, sr){
  const s = STATS[key]; if (!s) return;
  const nxt = after.nextElementSibling;
  if (nxt && nxt.classList.contains('expl')) { nxt.remove(); return; }
  document.querySelectorAll('.expl').forEach(e => e.remove());
  const v = cardRows(sr)[key];
  const div = document.createElement('div'); div.className = 'expl';
  div.innerHTML = `<b>${esc(s.label)}</b> <span class="k">${s.kind === 'good' ? 'how good' : 'how much'}${s.lower ? ' · lower is better' : ''} · from ${s.first}</span><br>${esc(s.what)}<br><span class="k">${esc(s.formula)}</span><br><span class="k">Source: ${esc(s.source)} · ${esc(s.sample)}${v ? ` · his sample ${Number(v.n).toLocaleString()}${v.seasons ? `, ${v.seasons} season${v.seasons === 1 ? '' : 's'}` : ''}, pool ${v.pool ?? '—'}` : ''}</span>`;
  after.insertAdjacentElement('afterend', div);
}
// the per-row chart: his seasons, dots coloured by that season's percentile, the league median dashed
function rcOpen(btn, key){
  const row = btn.closest('.row'); if (!row) return;
  rcClose();
  const host = document.createElement('div'); host.className = 'statchart'; host.dataset.stat = key;
  row.parentNode.insertBefore(host, row.nextSibling);
  btn.setAttribute('aria-expanded', 'true');
  const s = STATS[key];
  const pts = COACH.seasons.filter(x => x.values?.[key] && !miss(x.values[key][0])).map(x => ({s: x.season, team: x.team, v: x.values[key][0], n: x.values[key][1], pct: (x.ranked ? x.pct?.[key] : x.live_pct?.[key]) ?? x.early?.[key] ?? null, med: IDX.league[x.season]?.median?.[key]}));
  const head = `<div class="rc-top"><div class="rc-name">${esc(s.label)}<em>season by season</em></div><button type="button" class="rc-x" aria-label="Close">×</button></div>`;
  if (pts.length < 2) { host.innerHTML = head + '<div class="rc-empty">Only one season of this stat — nothing to plot yet.</div>'; return; }
  const W = Math.max(260, Math.min(680, (host.clientWidth || 520) - 28)), H = W < 360 ? 132 : 158, L = W < 360 ? 38 : 48, R = 10, T = 10, B = 22;
  const vals = pts.map(p => p.v).concat(pts.map(p => p.med).filter(v => !miss(v)));
  let lo = Math.min(...vals), hi = Math.max(...vals); if (hi - lo < 1e-9) { lo -= 1; hi += 1; } const pad = (hi - lo) * .12; lo -= pad; hi += pad;
  if (s.unit === 'pct1' && lo < 0 && Math.min(...vals) >= 0) lo = 0;
  const X = i => L + (W - L - R) * i / (pts.length - 1), Y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo));
  let g = '';
  for (let t = 0; t <= 2; t++) { const v = lo + (hi - lo) * t / 2, y = Y(v); g += `<line class="rc-gl" x1="${L}" x2="${W - R}" y1="${y.toFixed(1)}" y2="${y.toFixed(1)}"/><text class="rc-ax" x="${L - 7}" y="${(y + 3).toFixed(1)}" text-anchor="end">${fmt(s.unit, v)}</text>`; }
  const step = Math.max(1, Math.ceil(pts.length / (W < 360 ? 4 : 8)));
  for (let i = pts.length - 1; i >= 0; i -= step) g += `<text class="rc-ax" x="${X(i).toFixed(1)}" y="${H - B + 14}" text-anchor="middle">${pts[i].s.slice(2, 4)}-${pts[i].s.slice(5)}</text>`;
  const line = pts.map((p, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(p.v).toFixed(1)}`).join(' ');
  g += `<path class="rc-ar" d="${line} L${X(pts.length - 1).toFixed(1)} ${H - B} L${X(0).toFixed(1)} ${H - B} Z"/>`;
  const medPts = pts.map((p, i) => miss(p.med) ? null : `${X(i).toFixed(1)} ${Y(p.med).toFixed(1)}`);
  if (medPts.some(Boolean)) { let d = '', pen = false; medPts.forEach(m => { if (!m) { pen = false; return; } d += (pen ? 'L' : 'M') + m + ' '; pen = true; }); g += `<path class="rc-med" d="${d}"/>`; }
  g += `<path class="rc-ln" d="${line}"/>`;
  pts.forEach((p, i) => { g += `<circle class="rc-pt hit" cx="${X(i).toFixed(1)}" cy="${Y(p.v).toFixed(1)}" r="3.6" fill="${p.pct == null ? '#22395A' : (s.kind === 'good' ? gradeColor(p.pct) : '#C2A263')}"${tipAttr(`<b>${p.s} ${esc(teamName(p.team))}</b><br>${esc(s.label)}: <b>${fmt(s, p.v)}</b>${p.pct != null ? ` ${s.kind === 'good' ? pbox(p.pct) : goldbox(p.pct)}<span class="k">that season</span>` : ''}${miss(p.med) ? '' : `<br><span class="k">league median ${fmt(s, p.med)}</span>`}<br><span class="k">sample ${Number(p.n).toLocaleString()}</span>`)}></circle>`; });
  const first = pts[0], lastp = pts[pts.length - 1];
  host.innerHTML = head + `<svg class="rc-plot" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(s.label)} for ${esc(COACH.name)}, ${first.s} to ${lastp.s}">${g}</svg><div class="rc-note">${pts.length} seasons · ${first.s} → ${lastp.s} · dot colour = percentile that season · <span style="color:var(--gold)">- - -</span> league median</div>`;
}
function rcClose(){ document.querySelectorAll('.statchart').forEach(n => n.remove()); document.querySelectorAll('.statbtn[aria-expanded="true"]').forEach(b => b.setAttribute('aria-expanded', 'false')); }

// ---------------------------------------------------------------- compare
async function addCompare(id){
  if (!id || id === COACH.id || cmp.includes(id) || cmp.length >= 2) return;
  if (!CMPC[id]) { try { CMPC[id] = await fetchJSON(`${BASE}/c/${encodeURIComponent(id)}.json`); } catch (e) { return; } }
  cmp.push(id); const y = window.scrollY; renderCoach(); window.scrollTo(0, y);
}

// ---------------------------------------------------------------- events (delegated: the page is rebuilt on every change)
function wireCoach(){
  const sr = modeRow();
  document.querySelectorAll('#coach [data-pick]').forEach(x => x.addEventListener('click', e => { if (e.target.closest('a')) return; pickSeason(x.dataset.pick); }));
  const btn = document.getElementById('selxBtn'), pop = document.getElementById('selxPop');
  if (btn) {
    btn.addEventListener('click', () => { const open = pop.hidden; pop.hidden = !open; btn.setAttribute('aria-expanded', String(open)); if (open) { const on = pop.querySelector('[aria-selected="true"]'); if (on) on.scrollIntoView({block:'nearest'}); } });
    pop.querySelectorAll('.selx-opt').forEach(o => o.addEventListener('click', () => { pop.hidden = true; pickSeason(o.dataset.s); }));
    document.addEventListener('click', e => { if (!e.target.closest('#selx')) { pop.hidden = true; btn.setAttribute('aria-expanded', 'false'); } }, {once: true, capture: true});
  }
  const more = document.getElementById('idMore'), key = document.getElementById('keyBtn');
  if (more) more.addEventListener('click', () => { state.idOpen = document.getElementById('id').classList.toggle('open'); more.textContent = state.idOpen ? 'Less' : 'Bio, career arc, compare'; });
  if (key) key.addEventListener('click', () => key.setAttribute('aria-expanded', String(key.closest('.controls').classList.toggle('open'))));
  const arc = document.getElementById('arcBtn');
  if (arc) arc.addEventListener('click', () => { state.arcOpen = !state.arcOpen; const y = window.scrollY; renderCoach(); window.scrollTo(0, y); });
  document.querySelectorAll('.arc-col').forEach(a => a.addEventListener('click', () => { if (a.dataset.has === '1') pickSeason(a.dataset.s); }));
}
document.addEventListener('click', e => {
  const t = e.target;
  const b = t.closest ? t.closest('.statbtn') : null;
  if (b) { if (b.getAttribute('aria-expanded') === 'true') rcClose(); else rcOpen(b, b.dataset.stat); return; }
  if (t.closest && t.closest('.rc-x')) { rcClose(); return; }
  const x = t.closest ? t.closest('.cmp-x') : null;
  if (x) { cmp.splice(+x.dataset.idx, 1); const y = window.scrollY; renderCoach(); window.scrollTo(0, y); return; }
  if (t.closest && t.closest('#cmpAdd')) { enterAdd(); return; }
  const rl = t.closest ? t.closest('.rl') : null;
  if (rl) { const row = rl.closest('.row'); if (row && row.dataset.k && COACH) explain(row.dataset.k, row, modeRow()); }
});

// ---------------------------------------------------------------- scouting report
function seasonScout(sr){
  const pools = seasonPools(sr), P = seasonPct(sr);
  if (COACH.scouting_season && COACH.scouting_season.season === sr.season) return COACH.scouting_season.lines;
  const out = [];
  for (const g of IDX.groups) {
    const cands = [];
    for (const s of IDX.stats) {
      if (s.group !== g) continue;
      const p = P[s.key], v = sr.values?.[s.key];
      if (miss(p) || !v || miss(v[0]) || v[1] < Math.max(1, Math.floor(s.thr / 4))) continue;
      if (p >= 85 || p <= 15) cands.push({d: Math.abs(p - 50), s, p, v: v[0], n: v[1]});
    }
    cands.sort((a, b) => b.d - a.d);
    for (const c of cands.slice(0, 2)) {
      const how = c.s.kind === 'much' ? (c.p >= 85 ? 'among the most' : 'among the least') : (c.p >= 85 ? 'among the best' : 'among the worst');
      const settled = c.n >= c.s.thr;
      out.push({group: g, key: c.s.key, pct: c.p, value: c.v, n: c.n, settled, text: `${c.s.label}: ${fmt(c.s, c.v)}, ${how} of ${pools[c.s.key] ?? '—'} coaches in ${sr.season} (${ord(c.p)} percentile), over ${Number(c.n).toLocaleString()} ${c.s.thr === 41 || c.s.thr === 82 ? 'games' : 'in the sample'}${settled ? '.' : `; it settles at ${c.s.thr.toLocaleString()}, so this can still move.`}`});
    }
  }
  return out;
}
