const BASE = '/bcs';
const SAVANT = '/nba-savant?p=';
const Z = ['ra','paint','mid','c3','ab3'], ZL = {ra:'Rim', paint:'Short mid', mid:'Mid-range', c3:'Corner 3', ab3:'Above-break 3'};
const CAUSES = ['absence','blowout','foul','choice'], CAUSE_C = {absence:'#8B9099', blowout:'#C2C0B6', foul:'#C2A263', choice:'#BC3A2C'}, CAUSE_L = {absence:'absence', blowout:'blowout', foul:'foul trouble', choice:"the coach's choice"};
const PT = {Isolation:'Isolation', Transition:'Transition', PRBallHandler:'P&R handler', PRRollman:'P&R roll man', Postup:'Post-up', Spotup:'Spot-up', Handoff:'Hand-off', Cut:'Cut', OffScreen:'Off screen', OffRebound:'Putback', Misc:'Misc'};
const ROUND_L = {0:'missed the playoffs', 1:'lost in the first round', 2:'lost in the second round', 3:'lost in the conference finals', 4:'lost in the Finals', 5:'won the title'};
const CMP_COLORS = ['#22395A', '#C2A263', '#BC3A2C'];
// the tabs of a coach's page, and the rows each panel shows. Between them the panels hold every stat but the few under
// "more"; the last tab lists all of them by group, so nothing depends on this list being complete.
const TABS = [['overview', 'Overview'], ['system', 'System'], ['rotation', 'Rotation'], ['game', 'In game'], ['players', 'Players'], ['tree', 'Coaching tree'], ['all', 'Every number']];
const ROWS = {
  results: ['winpct', 'net', 'adj_net', 'w_talent', 'w_market', 'w_spread', 'ortg', 'drtg', 'close_pct', 'po_rate'],
  offense: ['pace', 'sec_poss', 'early', 'trans', 'fg3r', 'c3', 'mid', 'rim', 'ast_pct', 'passes', 'drives', 'hub', 'pullup', 'screen_ast', 'orb_pct', 'ftr', 'tov_pct'],
  defense: ['o_fg3r', 'o_rim', 'o_mid', 'o_tov', 'stl100', 'defl', 'switch100', 'charges', 'pf100', 'o_ftr', 'drb_pct', 'o_trans', 'o_efg'],
  subs: ['spell', 'first_sub', 'fives_g', 'q2_starters', 'q4_starters', 'all_bench', 'stagger2', 'late_swaps', 'sit_q1', 'hot_hand', 'after_loss'],
  minutes: ['depth10', 'top5share', 'starters_min', 'youth_share', 'rookie_share', 'stability', 'chosen_dev', 'closes_near', 'closes_best', 'left_table', 'overplay'],
  timeouts: ['to_g', 'to_run', 'run_answer', 'unused', 'adv_to', 'run_stop'],
  ato: ['ato', 'ato_vs', 'ato_late', 'ato_d'],
  late: ['two41', 'eoq', 'foul_up3', 'chase', 'clutch_net', 'halftime'],
  challenges: ['ch_g', 'ch_success', 'ch_q4'],
  situations: ['gap_top10', 'gap_fav', 'gap_road', 'gap_b2b', 'gap_trail', 'gap_missing', 'tempo_ctl'],
  development: ['aging', 'aging_young'],
};
// the front page's questions; any other stat is in the picker beside them
const QUESTIONS = [['w_talent', 'Wins above talent'], ['pace', 'Fastest'], ['fg3r', 'Most threes'], ['spell', 'Longest stints'], ['depth10', 'Deepest benches'], ['youth_share', 'Plays the kids'], ['to_g', 'Most timeouts'], ['ch_success', 'Wins challenges']];
let IDX = null, HEADS = null, BOARD = null, COACH = null, TFILE = null, TCACHE = {}, STATS = {}, CMPC = {}, cmp = [], addMode = false;
let state = {mode:'career', base:'played', kind:'RS', game:null, season:null, allCauses:false, arcOpen:false, tab:'overview'};
let ask = {key:'w_talent', span:'career', flip:false};

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const miss = v => v === null || v === undefined || Number.isNaN(v);
function fmt(unit, v){
  if (miss(v)) return '—';
  v = +v;
  switch (unit){
    case 'pct1': return v.toFixed(1) + '%';
    case 'num0': return String(Math.round(v));
    case 'num1': return v.toFixed(1);
    case 'num2': return v.toFixed(2);
    case 'sgn1': return (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1);
    case 'sgn2': return (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(2);
    default: return String(v);
  }
}
const signed = (v, d=1) => miss(v) ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(d);
const pc1 = v => miss(v) ? '—' : (100 * v).toFixed(1) + '%';
function mix(a, b, t){ const p = x => parseInt(x,16); const c = (i) => Math.round(p(a.slice(i,i+2)) + (p(b.slice(i,i+2)) - p(a.slice(i,i+2))) * t); return `rgb(${c(1)},${c(3)},${c(5)})`; }
function gradeColor(p){ if (miss(p)) return '#C2C0B6'; const t = (p - 1) / 98; return t < .5 ? mix('#1C4E86', '#C2C0B6', t * 2) : mix('#C2C0B6', '#BC3A2C', (t - .5) * 2); }
const muchColor = () => '#C2A263';
const ord = n => { const s = ['th','st','nd','rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); };
const QN = ['1st','2nd','3rd','4th'];
const teamName = (k) => IDX.teams[k]?.name || k;
const teamColor = k => IDX.teams[k]?.color || '#22395A';
const fetchJSON = async (p) => { const r = await (window.wceLoad ? wceLoad.fetch : fetch)(p, {cache:'no-cache'}); if (!r.ok) throw new Error(p + ' ' + r.status); return r.json(); };
const nameOf = id => (IDX.tree.nodes[id]?.name) || (IDX.coaches.find(c => c.id === id)?.name) || id;
// the surname, never a suffix (as CBB Savant's surname() and CBB Coaching Savant): "Jaren Jackson Jr." is Jackson, not Jr.
const LAST_SUFFIX = /^(jr|sr|ii|iii|iv|v)\.?$/i;
// "Wesley Cardet, Jr." is Cardet, not "Cardet," (Dec 2026)
const last = n => { const w = String(n || '').trim().split(/\s+/); while (w.length > 1 && LAST_SUFFIX.test(w[w.length - 1])) w.pop(); return (w[w.length - 1] || '').replace(/,+$/, ''); };
const initials = nm => String(nm || '').split(' ').map(s => s[0] || '').slice(0, 2).join('').toUpperCase();

// ---------------------------------------------------------------- season photos
// bcs/heads.json (pipeline/basketball/coaching/heads.py) gives each coach-season one of three marks:
//   0  a photo the NBA shot that season, for that team: drawn as it is
//   1  the nearest photo of him there is (another season's, his newest, his playing days, Basketball-Reference's):
//      cropped to his face over a collar in that season's team colours, so no other shirt shows
//   2  no photo of him anywhere: a badge in those colours with his initials
// headEntry(id, year) is the entry in force for a season's start year; with no year, his latest.
const HEAD_CDN = 'https://cdn.nba.com/headshots/nba/', HEAD_BR = 'https://www.basketball-reference.com/req/202106291/images/headshots/';
const startYear = season => { const y = parseInt(String(season || ''), 10); return isNaN(y) ? null : y; };
function headEntry(id, year){ const L = HEADS?.p?.[id]; if (!L) return null; const y = year == null ? 9999 : year; let e = null; for (const x of L) { if (x[0] <= y) e = x; else break; } return e || L[0]; }
function headSrc(k, big){
  if (!k) return null;
  if (k.startsWith('br/')) return HEAD_BR + k.slice(3) + '.jpg';
  const sz = big ? '1040x760' : '260x190', m = k.match(/^(\d+)\/(\d+)\/(\d+)$/);
  return m ? `${HEAD_CDN}${m[1]}/${m[2]}/${sz}/${m[3]}.png` : `${HEAD_CDN}latest/${sz}/${k}.png`;
}
const _lum = hex => { const h = String(hex || '').replace('#', ''); const c = [0, 2, 4].map(i => { const v = parseInt(h.substr(i, 2), 16) / 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
// a team's two colours, and an ink for initials on the first: the second where it reads, white or near-black where it doesn't
function teamPair(t){
  const k = HEADS?.alias?.[t] || t, e = HEADS?.teams?.[k];
  const a = e ? e[0] : (IDX?.teams?.[k]?.color || '#22395A'), b = e ? e[1] : '#C2A263';
  const la = _lum(a), lb = _lum(b), cr = (Math.max(la, lb) + .05) / (Math.min(la, lb) + .05);
  return [a, b, cr >= 3 ? b : (la > .35 ? '#1A1A1A' : '#FFFFFF')];
}
// the picture for a coach in a season (or his latest), filling whatever frame the spot draws
function faceHTML(id, year, name, big){
  const e = headEntry(id, year), c = e && e[3] ? teamPair(e[3]) : null;
  const st = c ? `--tc:${c[0]};--tc2:${c[1]};--tc3:${c[2]}` : '', ini = `<b>${esc(initials(name))}</b>`;
  if (!e || e[2] === 2 || !e[1]) return `<span class="face badge" style="${st}" aria-hidden="true">${ini}</span>`;
  const url = headSrc(e[1], big);
  if (e[2] === 1) return `<span class="face crop${e[1].startsWith('br/') ? ' br' : ''}" style="${st};background-image:url(${url})" aria-hidden="true"></span>`;
  return `<span class="face badge" style="${st}" aria-hidden="true">${ini}<img src="${url}" alt="" loading="lazy" onerror="this.remove()"></span>`;
}
// where a coach's picture came from, for the card's hover
function headNote(id, year, season){
  const e = headEntry(id, year), team = e && e[3] ? esc(teamName(e[3])) : 'his team';
  const src = k => k.startsWith('br/') ? "Basketball-Reference's photo of him" : /\//.test(k) ? `the NBA's photo of him from ${k.split('/')[1]}-${String(+k.split('/')[1] + 1).slice(2)}` : "the NBA's newest photo of him";
  if (!e || e[2] === 2 || !e[1]) return `<b>No photo of him we can reach</b><br><span class="k">a badge in ${team}'s colours instead</span>`;
  if (e[2] === 0) return `<b>${season ? `The NBA's photo of him for ${season}` : "The NBA's newest photo of him"}</b><br><span class="k">shot for ${team}</span>`;
  return `<b>${src(e[1])}</b><br><span class="k">cropped to his face and framed in ${team}'s colours${season ? `, because there is no photo of him from ${season}` : ''}</span>`;
}
const CW = (max) => Math.max(340, Math.min(max || 1000, (document.getElementById('coach')?.clientWidth || 1000) - 40));
// links: a coach to his page here, a player to his NBA Savant card. An ESPN-only id ("e123")
// has no card, so it stays plain text.
const coachLink = (id, name) => id ? `<a class="cl" href="#c=${encodeURIComponent(id)}">${esc(name ?? nameOf(id))}</a>` : esc(name);
const playerLink = (pid, name) => (pid != null && /^\d+$/.test(String(pid))) ? `<a class="pl" href="${SAVANT}${pid}" title="his NBA Savant card">${esc(name)}</a>` : esc(name);
const svgCoach = (id, x, y, text, attrs='') => `<a href="#c=${encodeURIComponent(id)}"><text x="${x}" y="${y}" ${attrs}>${esc(text)}</text></a>`;
const svgPlayer = (pid, x, y, text, attrs='') => /^\d+$/.test(String(pid)) ? `<a href="${SAVANT}${pid}"><text x="${x}" y="${y}" ${attrs}>${esc(text)}</text></a>` : `<text x="${x}" y="${y}" ${attrs}>${esc(text)}</text>`;
const tipAttr = html => ` data-tip="${String(html).replace(/"/g, '&quot;')}"`;
// where the number rides: just past the end of the bar, or inside it when there is no room
const pnumAt = p => p >= 92 ? `right:${100 - p}%;padding-right:7px` : `left:calc(${p}% + 6px)`;
const pbox = p => miss(p) ? '<span class="pbox" style="background:#C2C0B6">—</span>' : `<span class="pbox" style="background:${gradeColor(p)};color:${p > 30 && p < 70 ? '#191B1F' : '#fff'}">${p}</span>`;
const goldbox = p => miss(p) ? '<span class="pbox" style="background:#C2C0B6">—</span>' : `<span class="pbox" style="background:#C2A263;color:#191B1F">${p}</span>`;

// ---------------------------------------------------------------- the tooltip
// One box for everything on the page. An element says what to show with data-tip (HTML); a
// canvas answers for the spot under the pointer through its own _tipAt(x, y).
// Nothing opens just because the pointer passed over it: a mouse has to come to rest on the
// thing for TIP_REST, as a browser's own tooltips do on the NBA Savant team pages. On a phone a
// tap opens it, or a hold where a tap already does something else; scrolling never does. Once
// open it stays put, so a link inside it can be reached, and it closes a beat after the
// pointer has left both the thing and the box.
const TIP = document.getElementById('tip');
const TIP_REST = 600, TIP_SLOP = 6;
let tipAnchor = null, tipTimer = null, tipKey = null;
let tipRest = null;            // what the pointer is resting on, with its running timer
let tipSeen = {x: -1, y: -1};  // where the pointer was last seen
let tipWait = null;           // after a click or a scroll: wait for a real move from here
const tipFar = (a, x, y) => Math.hypot(a.x - x, a.y - y) > TIP_SLOP;
const tipEl = t => t && t.closest ? t.closest('[data-tip],[data-tipmap]') : null;
// things where a tap already does something; their note needs a hold on a phone
const tapActs = (t, el) => { const b = t && t.closest ? t.closest('a,button,select,input,label,[data-pick],[data-g],.leaf,.rl,td.c') : null; return !!b && (el.contains(b) || b.contains(el)); };
function placeTip(x, y, opts){
  opts = opts || {};
  TIP.style.left = '0px'; TIP.style.top = '0px';
  const r = TIP.getBoundingClientRect(), vw = window.innerWidth, vh = window.innerHeight;
  let left = x + 14, top = y + 16;
  if (left + r.width > vw - 8) left = x - r.width - 14;
  if (opts.minLeft != null && left < opts.minLeft) left = Math.min(opts.minLeft, vw - r.width - 8);
  if (left < 8) left = 8;
  if (top + r.height > vh - 8) top = y - r.height - 12;
  if (top < 8) top = 8;
  TIP.style.left = left + 'px'; TIP.style.top = top + 'px';
}
// closing the box leaves a rest that has begun on the next thing running
function closeTip(){
  clearTimeout(tipTimer); TIP.style.display = 'none';
  const el = tipAnchor; tipAnchor = null; tipKey = null;
  if (el) el.dispatchEvent(new Event('tipclose'));
}
function hideTip(){ cancelRest(); closeTip(); }
function armHide(ms){ clearTimeout(tipTimer); tipTimer = setTimeout(closeTip, ms || 180); }
function cancelRest(){ if (tipRest) clearTimeout(tipRest.timer); tipRest = null; }
function openTip(el, x, y){
  cancelRest();
  if (el.isConnected === false) return;
  const at = el._tipAt ? el._tipAt(x, y) : {html: el.dataset.tip};
  if (!at || !at.html) return;
  if (tipAnchor !== el) { if (tipAnchor) hideTip(); tipAnchor = el; el.dispatchEvent(new Event('tipopen')); }
  clearTimeout(tipTimer); tipKey = at.key || null;
  TIP.innerHTML = at.html; TIP.style.display = 'block'; placeTip(x, y, at);
}
function restOn(el, x, y){ cancelRest(); tipRest = {el, x, y, timer: setTimeout(() => openTip(el, x, y), TIP_REST)}; }
document.addEventListener('pointermove', e => {
  const x = e.clientX, y = e.clientY; tipSeen = {x, y};
  if (e.pointerType === 'touch') { if (tipRest && tipFar(tipRest, x, y)) cancelRest(); return; }
  if (e.buttons) { cancelRest(); return; }
  if (tipWait) { if (!tipFar(tipWait, x, y)) return; tipWait = null; }
  if (TIP.contains(e.target)) { cancelRest(); return; }
  const el = tipEl(e.target);
  if (!el) { cancelRest(); return; }
  if (el === tipAnchor) {
    // back on it, or moving along an open map: the box follows from square to square
    cancelRest(); clearTimeout(tipTimer);
    if (el._tipAt && el._tipAt(x, y)?.key !== tipKey) openTip(el, x, y);
    return;
  }
  if (tipRest && tipRest.el === el && !tipFar(tipRest, x, y)) return;
  restOn(el, x, y);
});
document.addEventListener('pointerout', e => {
  if (e.pointerType === 'touch') return;
  const to = e.relatedTarget;
  if (tipRest && !(to && tipRest.el.contains(to))) cancelRest();
  if (!tipAnchor || (to && (TIP.contains(to) || tipAnchor.contains(to)))) return;
  armHide(180);
});
document.addEventListener('pointerdown', e => {
  tipSeen = tipWait = {x: e.clientX, y: e.clientY}; cancelRest();
  if (TIP.contains(e.target)) return;
  const el = tipEl(e.target);
  if (tipAnchor && el !== tipAnchor) hideTip();
  if (e.pointerType === 'touch' && el && el !== tipAnchor) restOn(el, e.clientX, e.clientY);
});
for (const ev of ['pointerup', 'pointercancel']) document.addEventListener(ev, cancelRest);
document.addEventListener('click', e => {
  if (TIP.contains(e.target)) return;
  const el = tipEl(e.target); if (!el) return;
  if (tapActs(e.target, el)) { if (el === tipAnchor) hideTip(); return; }
  openTip(el, tipSeen.x, tipSeen.y);
}, true);
TIP.addEventListener('pointerenter', () => clearTimeout(tipTimer));
TIP.addEventListener('pointerleave', e => { if (e.pointerType !== 'touch') armHide(150); });
document.addEventListener('scroll', e => {
  if (TIP.contains(e.target) && e.target !== document) return;
  tipWait = tipSeen; cancelRest();
  if (tipAnchor && !TIP.matches(':hover')) hideTip();
}, {passive: true, capture: true});
document.addEventListener('keydown', e => { if (e.key === 'Escape') hideTip(); });

// A stat's explainer, from config.STATS: value, percentile and pool, sample, definition.
function statTip(key, d){
  const s = STATS[key]; if (!s) return '';
  d = d || {};
  const how = s.kind === 'good' ? 'how good' : 'how much';
  const where = d.early ? `early read: where he would land among the ${d.pool} ${d.season ? `ranked coaches of ${d.season}` : 'ranked careers'}. He is not in that pool yet, so this can move a lot` : d.pool ? (d.season ? `percentile among ${d.pool} coaches of ${d.season}` : `percentile among ${d.pool} ranked careers: his place within each season, games-weighted${miss(d.avg) ? '' : ` (${ord(d.avg)} on average)`}, ranked among them`) : (d.season ? `not ranked in ${d.season}` : 'not ranked');
  const settled = (d.n == null) ? '' : (d.n >= s.thr ? ' · past its settle point' : ` · under its settle point of ${s.thr.toLocaleString()}`);
  return `<b>${esc(s.label)}</b> <span class="k">${how}${s.lower ? ' · lower is better' : ''} · from ${s.first}</span><br>` +
    `${d.v === undefined ? '' : `<b>${fmt(s.unit, d.v)}</b> `}${miss(d.pct) ? '' : (s.kind === 'good' ? pbox(d.pct) : goldbox(d.pct))}<span class="k">${miss(d.pct) ? (d.pool ? 'not ranked, ' + where.replace('percentile ', '') : where) : where}</span>` +
    `${d.n != null ? `<br><span class="k">sample ${Number(d.n).toLocaleString()}${d.seasons ? `, ${d.seasons} season${d.seasons === 1 ? '' : 's'}` : ''}${settled}</span>` : ''}` +
    `<div class="def">${esc(s.what)}<br><span class="k">${esc(s.formula)} · ${esc(s.source)}</span></div>${travelNote(key)}`;
}

// ---------------------------------------------------------------- routing and the shell
// does a stat follow the coach? (board.json, travels: coaching/board.py)
const FOLLOW = {3:'follows the coach', 2:'partly follows the coach', 1:'mostly the roster, or chance'};
const travelOf = key => BOARD?.travels?.[key];
function travelNote(key){
  const t = travelOf(key);
  if (!t || !t.level) return '';
  return `<div class="def">${t.level === 1 ? 'Mostly the roster, or chance, one season at a time' : t.level === 2 ? 'Partly follows the coach' : 'Follows the coach'}<br><span class="k">correlation of season percentiles: ${t.stay.toFixed(2).replace('-', '−')} from one year to the next on the same team (${t.stay_n} pairs), ${t.move.toFixed(2).replace('-', '−')} when a coach changes teams (${t.move_n})</span></div>`;
}
const dotMarks = n => [1, 2, 3].map(i => `<i class="${i <= n ? 'on' : ''}"></i>`).join('');
function dotsHTML(key){
  const t = travelOf(key);
  if (!t || !t.level) return '<span class="dots"></span>';
  return `<span class="dots" role="img" aria-label="${FOLLOW[t.level]}">${dotMarks(t.level)}</span>`;
}

function syncTabs(view){
  document.querySelectorAll('.sv-tab[data-tab]').forEach(t => t.classList.toggle('on', t.dataset.tab === view));
}
function route(){
  const h = decodeURIComponent(location.hash.slice(1));
  hideTip();
  if (h.startsWith('c=')) return openCoach(h.slice(2).split('&')[0], h);
  if (h === 'tree' || h.startsWith('tree=')) return openTree(h.startsWith('tree=') ? h.slice(5) : null);
  if (h === 'leaders') {
    document.body.className = 'view-leaders anim';
    document.title = 'Leaders — NBA Coaching Savant';
    syncTabs('leaders');
    window.scrollTo(0, 0);
    return;
  }
  // the front page; #q=<stat>[&now][&flip] is one question on it
  const was = document.body.classList.contains('view-home'), q = /^q=([a-z0-9_]+)/.exec(h);
  ask = {key: q && STATS[q[1]] ? q[1] : 'w_talent', span: /&now\b/.test(h) ? 'now' : 'career', flip: /&flip\b/.test(h)};
  document.body.className = 'view-home anim';
  document.title = 'NBA Coaching Savant — WCE Hoops';
  syncTabs('coaches');
  renderBoard();
  if (!was) window.scrollTo(0, 0);
}
async function start(){
  const one = /^#c=([^&]+)/.exec(location.hash);
  if (window.wceLoad) wceLoad.plan([`${BASE}/index.json`, `${BASE}/heads.json`, `${BASE}/board.json`, ...(one ? [`${BASE}/c/${one[1]}.json`] : [])]);
  [IDX, HEADS, BOARD] = await Promise.all([fetchJSON(`${BASE}/index.json`), fetchJSON(`${BASE}/heads.json`).catch(() => null), fetchJSON(`${BASE}/board.json`).catch(() => null)]);
  for (const s of IDX.stats) STATS[s.key] = s;
  const m = IDX.meta;
  document.getElementById('srcpill').textContent = `Live data: ${IDX.meta.seasons.length} seasons, ${m.current} through ${m.generated.slice(5, 10).replace('-', '/')}.`;
  document.getElementById('verchip').textContent = `Version ${m.version}.`;
  renderHome();
  wireSearch();
  window.addEventListener('hashchange', route);
  await route();
  if (window.wceLoad) wceLoad.ready();
}
function init(){ start().catch(e => { console.error(e); if (window.wceLoad) wceLoad.fail(); }); }
// ---------------------------------------------------------------- home
function renderHome(){
  const m = IDX.meta;
  document.getElementById('lead-since').textContent = `career boards: head coaches with ${m.rules.min_career_seasons}+ seasons and ${m.rules.min_career_games}+ games in the stat's window; this season: ${m.current}`;
  renderLeaders();
  renderTrends();
  const pr = IDX.produced.slice(0, 16).map(([n, id, kids]) => `<div class="lrow"${tipAttr(`<b>${esc(n)}</b><br>${kids.slice(0, 12).map(esc).join(', ')}${kids.length > 12 ? ` and ${kids.length - 12} more` : ''}`)}><span class="hf">${faceHTML(id, null, n)}</span><span class="ln">${coachLink(id, n)}</span><span class="lv">${kids.length}</span></div>`).join('');
  document.getElementById('produced').innerHTML = `<div class="grid3"><div>${pr}</div><div class="small" style="grid-column:span 2">Head coaches who served on a man's staff before their own first head job, counted by Basketball-Reference's assistant stints and the NBA's staff tables (which begin in the 2000s). ${esc(IDX.tree.note)} <a href="#tree">Open the tree ↗</a></div></div>`;
  const t = m.fits.talent || {}, p = m.fits.parts || {};
  document.getElementById('howto').innerHTML = `
    <p>The front page ranks this season's coaches. All ${IDX.coaches.filter(c => c.hc).length} head coaches since 1946-47, and their assistants, are in the search.</p>
    <p><b>Two kinds of rows.</b> A graded row (blue to red) is "how good": higher percentile, better, with lower-is-better rows already flipped. A gold row is "how much": a tendency, where a high percentile means more of it, not better. The number riding the bar is the percentile; every percentile names its pool. A hatched bar is under its settle point and should be read as what happened, not who he is. Hover anything for its value, its pool, its sample and its definition; click a row's name to pin the explainer; the small chart glyph draws his seasons against the league median.</p>
    <p><b>Does it follow the coach?</b> The one to three dots beside a row compare a stat's season percentiles from one year to the next: when a coach stays with his team, and when he changes teams. Three dots means both correlations are .30 or better, two dots .15 or better, one dot less than that. Habits such as stint length and timeouts travel with a coach. Most results, one season at a time, do not.</p>
    <p><b>Two expectations.</b> <i>Talent</i> is ours: each player's impact the season before, weighted by his role the season before, so the coach's own minutes cannot move it (out-of-sample R² ${t.oos_r2 ?? '—'} on team net rating, ${t.rmse ?? '—'} points of error, ${t.n ?? '—'} team-seasons). <i>The market</i> is the preseason win total, with the source page, and from 2015-16 the closing spread game by game.</p>
    <p><b>The Rotation Map</b> shows, for every man with 100 minutes under a coach, the share of games he was on the floor in each of the 48 minutes, measured on minutes still in the balance. His usual windows are where that share is 60% or better. Each game's off-script share is the minutes where someone's actual status differed from his usual one, and each off-script minute gets the first cause that fits: absence, blowout, foul trouble, then choice. ${esc(m.model_note)}</p>
    <p><b>Lineups are judged from their parts</b> (Σ impact of the five; out-of-sample R² ${p.oos_r2_talent ?? '—'} on luck-adjusted unit net over ${p.n ?? '—'} units), never from raw lineup net ratings, which inside a team are mostly noise. The four lineup pairings the lineup fit study found (hub big + stretch big, rim protector + stretch big, spacer + stopper, two bigs where neither shoots) were tested on units from 2018-19 to 2025-26; none met the bar, p < .05 in each half of the seasons, so no pairing adjustment is applied.</p>`;
}
// the front page's board: this season's coaches on one stat, the first five as cards, the rest on bars
const askHash = (key, span, flip) => `#q=${key}${span === 'now' ? '&now' : ''}${flip ? '&flip' : ''}`;
function boardRows(){
  const s = STATS[ask.key];
  const rows = Object.entries(BOARD?.coaches || {}).map(([id, c]) => { const x = c[ask.span][ask.key]; return x && !miss(x[1]) ? {id, c, v: x[0], p: x[1], early: x[2] === 1} : null; }).filter(Boolean);
  const better = v => s.lower ? -v : v;
  rows.sort((a, b) => b.p - a.p || better(b.v) - better(a.v) || a.c.name.localeCompare(b.c.name));
  return ask.flip ? rows.reverse() : rows;
}
const barHTML = (p, col, white) => `<div class="track"><div class="tick" style="left:25%"></div><div class="tick mid" style="left:50%"></div><div class="tick" style="left:75%"></div><div class="fill" style="width:${Math.max(p, 1.5)}%;background:${col}"><div class="hatch"></div></div><div class="pnum" style="${pnumAt(p)}${white ? ';color:#fff' : ''}">${p}</div></div>`;
function renderBoard(){
  const el = document.getElementById('board'), s = STATS[ask.key], good = s.kind === 'good', rows = boardRows();
  const ranked = rows.filter(r => !r.early), early = rows.filter(r => r.early), five = ranked.slice(0, 5);
  const color = p => good ? gradeColor(p) : muchColor();
  const line = (r, n) => `<a class="brow${n && n <= 5 ? ' lead' : ''} row-${r.early ? 'early' : 'ranked'}${r.early ? ' un' : ''}" href="#c=${r.id}"${tipAttr(statTip(s.key, {v: r.v, pct: r.p, early: r.early, pool: ask.span === 'career' ? IDX.meta.pools[s.key] : undefined, season: ask.span === 'now' ? BOARD.season : undefined}))}><span class="no">${n}</span><span class="pic">${faceHTML(r.id, null, r.c.name)}</span><span class="who"><b>${esc(r.c.name)}</b><small><span class="tn">${esc(teamName(r.c.team))},</span><span class="ta">${esc(r.c.team)}</span> ${r.c.w}–${r.c.l}</small></span>${barHTML(r.p, color(r.p), good && !r.early && r.p >= 92)}<span class="rv">${fmt(s.unit, r.v)}</span></a>`;
  const card = (r, i) => { const w = r.c.name.split(' ');
    return `<a class="fc" href="#c=${r.id}"><span class="fc-art"><span class="fc-no">No. ${i + 1}</span><svg viewBox="0 0 200 152" preserveAspectRatio="xMidYMax slice" fill="none" stroke="#fff" stroke-opacity=".13" stroke-width="1.5" aria-hidden="true"><path d="M20 152v-30a80 80 0 0 1 160 0v30M68 152V78h64v74M68 78a32 32 0 0 1 64 0"/></svg>${faceHTML(r.id, null, r.c.name, true)}</span><span class="fc-tx"><span class="fc-first">${esc(w[0])}</span><span class="fc-last">${esc(w.slice(1).join(' ') || w[0])}</span><small>${esc(teamName(r.c.team))}, ${r.c.w}–${r.c.l}</small><span class="fc-v">${fmt(s.unit, r.v)}</span><small class="fc-p">${ord(r.p)} percentile</small></span></a>`; };
  const asked = QUESTIONS.some(q => q[0] === ask.key);
  const picker = `<select class="pickstat${asked ? '' : ' on'}" id="pickstat" aria-label="Rank by any stat"><option value="">All stats</option>${IDX.groups.map(g => `<optgroup label="${esc(IDX.group_labels[g] || g)}">${IDX.stats.filter(x => x.group === g && BOARD && Object.values(BOARD.coaches).some(c => c.career[x.key])).map(x => `<option value="${x.key}"${!asked && x.key === ask.key ? ' selected' : ''}>${esc(x.label)}</option>`).join('')}</optgroup>`).join('')}</select>`;
  const pool = ask.span === 'career' ? `Career, ranked on how he placed within each season, so a bigger number can sit lower. ${IDX.meta.pools[s.key] ?? '—'} coaches since ${s.first}.` : `${BOARD?.season} so far, as a percentile among this season's coaches.`;
  const def = `<b>${esc(s.what)}</b> ${pool}`, ends = good ? ['Best first', 'Worst first'] : ['Most first', 'Least first'];
  el.innerHTML = `<div class="qs">${picker}${QUESTIONS.map(([k, l]) => `<a href="${askHash(k, ask.span, false)}" class="${k === ask.key ? 'on' : ''}"${k === ask.key ? ' aria-current="true"' : ''}>${esc(l)}</a>`).join('')}</div>
    <div class="qbar"><p class="qdef top">${def}</p><div class="qctl"><div class="seg"><button type="button" data-span="career" aria-pressed="${ask.span === 'career'}">Career</button><button type="button" data-span="now" aria-pressed="${ask.span === 'now'}">This season</button></div><button type="button" class="flip" data-flip="${ask.flip ? '' : '1'}" title="Reverse the order">${ends[ask.flip ? 1 : 0]}<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3.5 10.5v-9M1 4l2.5-2.5L6 4M8.5 1.5v9M6 8l2.5 2.5L11 8"/></svg></button></div></div>
    ${five.length ? `<div class="five">${five.map(card).join('')}</div>` : ''}
    ${ranked.length > 1 ? `<div class="col wide${ranked.length > 5 ? '' : ' leadonly'}"><h2 class="col-h">${esc(s.label)}</h2><p class="qdef low">${def}</p><div>${ranked.slice(1).map((r, i) => line(r, i + 2)).join('')}</div></div>` : ''}
    ${early.length ? `<div class="col wide"><h2 class="col-h">Early reads</h2><p class="since">Not ranked yet. The bar shows where the numbers so far would land among the ranked coaches, and it firms up as games are played.</p><div>${early.map(r => line(r, '')).join('')}</div></div>` : ''}
    ${rows.length ? '' : `<div class="col wide"><div class="empty">${BOARD ? 'Nobody has a number for this yet.' : 'The board could not load. Refresh to try again.'}</div></div>`}`;
  const move = (key, span, flip) => { location.hash = askHash(key, span, flip); };
  const on = el.querySelector('.qs .on'), qs = el.querySelector('.qs');
  if (on && on.offsetLeft + on.offsetWidth > qs.clientWidth) qs.scrollLeft = on.offsetLeft - 40;
  document.getElementById('pickstat').addEventListener('change', e => { if (e.target.value) move(e.target.value, ask.span, false); });
  el.querySelectorAll('[data-span]').forEach(b => b.addEventListener('click', () => move(ask.key, b.dataset.span, ask.flip)));
  el.querySelectorAll('[data-flip]').forEach(b => b.addEventListener('click', () => move(ask.key, ask.span, !!b.dataset.flip)));
}
function renderLeaders(){
  const el = document.getElementById('leadgrid');
  el.innerHTML = IDX.leaders.map(b => `<div><h3 class="lead-h"${tipAttr(`<b>${esc(b.title)}</b><br>${esc(b.note || '')}<br><span class="k">${esc(b.pool)}</span>`)}>${esc(b.title)}</h3><p class="lead-p">${esc(b.pool)}${b.rows.length ? ` · ${b.rows.length}` : ''}</p>${b.rows.slice(0, 10).map((r, i) => `<div class="lrow"><span class="lrk">${i + 1}</span><span class="hf">${faceHTML(r.id, r.season ? startYear(r.season) : null, r.name)}</span><span class="ln">${coachLink(r.id, r.name)}${r.team ? ` <small style="color:var(--faint)">${r.team}${r.season ? ' ' + r.season : ''}</small>` : ''}</span><span class="lv">${esc(r.display)}</span></div>`).join('') || '<div class="empty">nothing to rank yet</div>'}</div>`).join('');
}
function renderTrends(){
  const el = document.getElementById('trends');
  const keys = [['pace','Pace'],['fg3r','3-point rate'],['depth10','Rotation depth (10+ min)'],['stability','Rotation stability'],['ch_success','Challenge success'],['to_g','Timeouts per game']];
  el.innerHTML = keys.map(([k, label]) => {
    const pts = IDX.trends.filter(t => !miss(t[k])).map(t => [t.season, t[k]]);
    if (pts.length < 2) return `<div><h3 class="lead-h">${label}</h3><div class="empty">no seasons yet</div></div>`;
    const vals = pts.map(p => p[1]); const lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * .15 || 1;
    const W = 300, H = 90, x = i => 30 + i * (W - 40) / (pts.length - 1), y = v => 10 + (H - 30) * (1 - (v - (lo - pad)) / ((hi + pad) - (lo - pad)));
    const d = pts.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ');
    const u = STATS[k]?.unit || 'num1';
    return `<div><h3 class="lead-h"${tipAttr(statTip(k))}>${label}</h3><p class="lead-p">${pts[0][0]} → ${pts[pts.length-1][0]}: ${fmt(u, pts[0][1])} → ${fmt(u, pts[pts.length-1][1])}</p>
      <svg class="chart" viewBox="0 0 ${W} ${H}"><path d="${d}" fill="none" stroke="#22395A" stroke-width="2"/>${pts.map((p, i) => `<circle class="hit" cx="${x(i)}" cy="${y(p[1])}" r="3.5" fill="#C2A263"${tipAttr(`<b>${p[0]}</b><br>${esc(label)}: ${fmt(u, p[1])}<br><span class="k">league, games-weighted over every coach-season</span>`)}></circle>`).join('')}
      <text x="30" y="${H-4}" font-size="9" fill="#8B9099">${pts[0][0]}</text><text x="${W-10}" y="${H-4}" font-size="9" fill="#8B9099" text-anchor="end">${pts[pts.length-1][0]}</text></svg></div>`;
  }).join('');
}

// ---------------------------------------------------------------- search (and "+ Compare", which borrows it)
function wireSearch(){
  const q = document.getElementById('q'), box = document.getElementById('results');
  const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9 ]+/g, ' ').trim();
  let sel = -1, hits = [];
  function show(){
    const v = norm(q.value);
    if (!v) { box.hidden = true; return; }
    hits = IDX.coaches.filter(c => norm(c.name).includes(v) && !(addMode && COACH && c.id === COACH.id)).sort((a, b) => (norm(b.name).startsWith(v) - norm(a.name).startsWith(v)) || (b.all_g - a.all_g)).slice(0, 12);
    box.innerHTML = (addMode ? '<div class="res"><span class="rs">adding a coach to compare — Esc to cancel</span></div>' : '') + hits.map((c, i) => `<div class="res${i === sel ? ' on' : ''}" data-i="${i}"><span class="hf">${faceHTML(c.id, null, c.name)}</span><span class="rn">${esc(c.name)}</span><span class="rs">${c.hc ? `${c.all_w}–${c.all_l}, ${c.all_seasons} seasons` : 'assistant'}${c.first ? ` · ${c.first.slice(0,4)}–${(c.last||'').slice(0,4)}` : ''}</span></div>`).join('') || '<div class="res"><span class="rs">no coach by that name</span></div>';
    box.hidden = false;
    box.querySelectorAll('.res[data-i]').forEach(r => r.addEventListener('mousedown', () => go(+r.dataset.i)));
  }
  function go(i){
    const c = hits[i]; if (!c) return; box.hidden = true; q.value = '';
    if (addMode) { leaveAdd(); addCompare(c.id); return; }
    location.hash = 'c=' + c.id;
  }
  q.addEventListener('input', () => { sel = -1; show(); });
  q.addEventListener('keydown', e => { if (e.key === 'ArrowDown') { sel = Math.min(hits.length - 1, sel + 1); show(); } else if (e.key === 'ArrowUp') { sel = Math.max(0, sel - 1); show(); } else if (e.key === 'Enter') go(Math.max(0, sel)); else if (e.key === 'Escape') { box.hidden = true; leaveAdd(); } });
  q.addEventListener('blur', () => setTimeout(() => { box.hidden = true; }, 150));
}
function enterAdd(){ addMode = true; const q = document.getElementById('q'); q.placeholder = 'Add a coach'; q.classList.add('adding'); q.focus(); }
function leaveAdd(){ addMode = false; const q = document.getElementById('q'); q.placeholder = 'Find a coach'; q.classList.remove('adding'); }
