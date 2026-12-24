const BASE = '/cbcs';
const SAVANT = '/cbb-savant#player-';
const CBB = '/cbb-savant';
const CAUSES = ['absence','blowout','foul','choice'], CAUSE_C = {absence:'#8B9099', blowout:'#C2C0B6', foul:'#C2A263', choice:'#BC3A2C'}, CAUSE_L = {absence:'absence', blowout:'blowout', foul:'foul trouble', choice:"the coach's choice"};
const ROUND_L = {FF:'lost in the First Four', R64:'lost in the round of 64', R32:'lost in the round of 32', S16:'lost in the Sweet 16', E8:'lost in the Elite Eight', F4:'lost in the Final Four', NC:'lost the title game', CH:'won the national title', NOGAME:'no game (no contest)'};
const ROUND_TIER = {FF:1, R64:1, R32:2, S16:3, E8:4, F4:5, NC:6, CH:7, NOGAME:0};
const CMP_COLORS = ['#22395A', '#C2A263', '#BC3A2C'];
// the tabs of a coach's page, and the rows each panel shows; the last tab lists every stat by group, so nothing depends
// on this list being complete.
const TABS = [['overview', 'Overview'], ['system', 'System'], ['rotation', 'Rotation'], ['game', 'In game'], ['roster', 'Roster'], ['players', 'Players'], ['march', 'March'], ['tree', 'Coaching tree'], ['all', 'Every number']];
const ROWS = {
  results: ['winpct', 'net', 'w_roster', 'net_roster', 'w_spread', 'ats', 'ortg', 'drtg', 'close_pct'],
  offense: ['pace', 'sec_poss', 'early', 'trans', 'fg3r', 'c3', 'mid', 'rim', 'ast_pct', 'orb_pct', 'crash_cost', 'ftr', 'tov_pct', 'ppp_made', 'ppp_dreb', 'ppp_stl'],
  defense: ['press', 'o_fg3r', 'o_rim', 'o_mid', 'o_tov', 'stl100', 'pf100', 'o_ftr', 'drb_pct', 'o_trans', 'o_efg'],
  subs: ['spell', 'first_sub', 'fives_g', 'h2_starters', 'all_bench', 'stagger2', 'late_swaps', 'sit_h1', 'after_loss'],
  minutes: ['depth10', 'top7share', 'starters_min', 'fresh_share', 'stability', 'chosen_dev', 'closes_near', 'closes_best', 'left_table', 'overplay', 'fresh_rise', 'transfer_rise'],
  timeouts: ['to_g', 'to_run', 'to_media', 'unused', 'run_stop'],
  ato: ['ato', 'ato_vs', 'ato_late', 'ato_d'],
  late: ['two41', 'eoh', 'foul_up3', 'chase', 'clutch_net', 'halftime'],
  challenges: ['ch_g', 'ch_success'],
  situations: ['gap_q1', 'gap_fav', 'gap_road', 'gap_conf', 'gap_trail', 'gap_missing', 'tempo_ctl', 'nc_sos'],
  roster: ['ret_min', 'tr_min', 'hs_min', 'juco_min', 'intl_min', 'experience', 'retention', 'portal_hit', 'class_rank', 'recruit_hit'],
  resources: ['spend_pct', 'w_resources'],
  development: ['dev', 'dev_young', 'dev_hs', 'dev_tr'],
  march: ['ncaa_rate', 't_seed', 't_prob', 'gap_march'],
};
// the front page's questions; any other stat is in the picker beside them
const QUESTIONS = [['w_roster', 'Wins above the roster'], ['pace', 'Fastest'], ['fg3r', 'Most threes'], ['press', 'Presses most'], ['tr_min', 'Lives in the portal'], ['dev', 'Develops players'], ['depth10', 'Deepest benches'], ['to_g', 'Most timeouts'], ['t_seed', 'Beats the seed']];
let IDX = null, HEADS = null, BOARD = null, COACH = null, TFILE = null, TCACHE = {}, STATS = {}, CMPC = {}, cmp = [], addMode = false;
let state = {mode:'career', base:'played', kind:'RS', game:null, season:null, allCauses:false, arcOpen:false, tab:'overview'};
let ask = {key:'w_roster', span:'career', flip:false, conf:''};

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const miss = v => v === null || v === undefined || Number.isNaN(v);
// fmt(code, v) prints a number; fmt(stat, v) prints it with the stat's unit ("1.16 PPP", "+7.1 per 100", "No. 49")
function fmt(unit, v){
  if (unit && typeof unit === 'object'){
    const s = unit, t = fmt(s.unit, v);
    return t === '—' || !s.u || s.u === '%' ? t : t + ' ' + s.u;
  }
  if (miss(v)) return '—';
  v = +v;
  switch (unit){
    case 'rank': return 'No. ' + Math.round(v);
    case 'pctile': return ord(Math.round(v)) + ' percentile';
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
// a tendency ("how much") bar takes the theme's tendency colour (tools/themes/<sport>/tokens.css)
const muchColor = () => getComputedStyle(document.documentElement).getPropertyValue('--tend').trim() || '#8C8579';
const ord = n => { const s = ['th','st','nd','rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); };
const QN = ['1st','2nd','3rd','4th'];
const teamName = (k) => IDX.teams[k]?.name || k;
const teamColor = k => IDX.teams[k]?.color ? '#' + IDX.teams[k].color : '#22395A';
const fetchJSON = async (p) => { const r = await (window.wceLoad ? wceLoad.fetch : fetch)(p, {cache:'no-cache'}); if (!r.ok) throw new Error(p + ' ' + r.status); return r.json(); };
const nameOf = id => (IDX.tree.nodes[id]?.name) || (IDX.coaches.find(c => c.id === id)?.name) || id;
// the surname, never a suffix (CBB Savant's surname(), savant-cbb.js): "Patrick Ngongba II" is Ngongba, not II
const LAST_SUFFIX = /^(jr|sr|ii|iii|iv|v)\.?$/i;
// "Wesley Cardet, Jr." is Cardet, not "Cardet," (Dec 2026)
const last = n => { const w = String(n || '').trim().split(/\s+/); while (w.length > 1 && LAST_SUFFIX.test(w[w.length - 1])) w.pop(); return (w[w.length - 1] || '').replace(/,+$/, ''); };
// a chart's or a unit's labels: surnames, with a first initial where two in the same set share one, and the
// whole first name where the initials match too (CBB Savant's unitNames, savant-cbb.js): Duke 2025-26 has
// Cameron and Cayden Boozer, so "Cameron Boozer, Cayden Boozer", never "Boozer, Boozer"
const shortNames = names => {
  const ln = names.map(last), fn = names.map(n => String(n || '').trim().split(/\s+/)[0] || '');
  const k = i => ln[i].toLowerCase(), ki = i => k(i) + '|' + (fn[i][0] || '').toLowerCase(), cnt = f => { const c = {}; names.forEach((_, i) => { c[f(i)] = (c[f(i)] || 0) + 1; }); return c; };
  const bs = cnt(k), bi = cnt(ki);
  return names.map((n, i) => bs[k(i)] < 2 || !fn[i] || fn[i] === ln[i] ? ln[i] : bi[ki(i)] < 2 ? fn[i][0] + '. ' + ln[i] : fn[i] + ' ' + ln[i]);
};
// a label function for one chart: each name shortened against every other name on it
const labeler = names => { const s = shortNames(names), m = new Map(); names.forEach((n, i) => m.set(n, s[i])); return n => m.has(n) ? m.get(n) : last(n); };
const initials = nm => String(nm || '').split(' ').map(s => s[0] || '').slice(0, 2).join('').toUpperCase();

// ---- the picture beside a coach's name. No college coach photos are licensed to us, so it is his school's logo from
// ESPN, on white over a line in the school's colour; if the logo will not load, his initials on that colour.
// cbcs/heads.json says which school a coach had in a season; with no year, his latest.
const startYear = season => { const y = parseInt(String(season || ''), 10); return isNaN(y) ? null : y; };
function headEntry(id, year){ const L = HEADS?.p?.[id]; if (!L) return null; const y = year == null ? 9999 : year; let e = null; for (const x of L) { if (x[0] <= y) e = x; else break; } return e || L[0]; }
const _lum = hex => { const h = String(hex || '').replace('#', ''); const c = [0, 2, 4].map(i => { const v = parseInt(h.substr(i, 2), 16) / 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
// a team's two colours, and an ink for initials on the first: the second where it reads, white or near-black where it doesn't
function teamPair(t){
  const k = HEADS?.alias?.[t] || t, e = HEADS?.teams?.[k];
  const a = e ? e[0] : (IDX?.teams?.[k]?.color || '#22395A'), b = e ? e[1] : '#C2A263';
  const la = _lum(a), lb = _lum(b), cr = (Math.max(la, lb) + .05) / (Math.min(la, lb) + .05);
  return [a, b, cr >= 3 ? b : (la > .35 ? '#1A1A1A' : '#FFFFFF')];
}
function faceHTML(id, year, name, big){
  const e = headEntry(id, year), team = e?.[3], c = team ? teamPair(team) : null, ini = `<b>${esc(initials(name))}</b>`;
  const st = c ? `--tc:${c[0]};--tc2:${c[1]};--tc3:${c[2]}` : '', px = big ? 240 : 96;
  return `<span class="face badge" style="${st}" aria-hidden="true">${ini}${/^\d+$/.test(team || '') ? `<img src="https://a.espncdn.com/combiner/i?img=/i/teamlogos/ncaa/500/${team}.png&w=${px}&h=${px}" alt="" loading="lazy" onerror="this.remove()">` : ''}</span>`;
}
const CW = (max) => Math.max(340, Math.min(max || 1000, (document.getElementById('coach')?.clientWidth || 1000) - 40));
// links: a coach to his page here, a player to his CBB Savant card. An ESPN-only id ("e123")
// has no card, so it stays plain text.
const coachLink = (id, name) => id ? `<a class="cl" href="#c=${encodeURIComponent(id)}">${esc(name ?? nameOf(id))}</a>` : esc(name);
// a player links to his CBB Savant card for the season in view
const curSeason = () => (state && state.mode && state.mode !== 'career') ? state.mode : (state?.season || IDX?.meta?.current);
const playerLink = (pid, name, season) => (pid != null && /^\d+$/.test(String(pid))) ? `<a class="pl" href="${SAVANT}${pid}/${season || curSeason()}" title="his CBB Savant card">${esc(name)}</a>` : esc(name);
const svgCoach = (id, x, y, text, attrs='') => `<a href="#c=${encodeURIComponent(id)}"><text x="${x}" y="${y}" ${attrs}>${esc(text)}</text></a>`;
const svgPlayer = (pid, x, y, text, attrs='') => /^\d+$/.test(String(pid)) ? `<a href="${SAVANT}${pid}/${curSeason()}"><text x="${x}" y="${y}" ${attrs}>${esc(text)}</text></a>` : `<text x="${x}" y="${y}" ${attrs}>${esc(text)}</text>`;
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
  const where = d.early ? `early read: where he would land among the ${d.pool} ${d.season ? `ranked coaches of ${d.season}` : 'ranked careers'}. He is not in that pool yet, so this can move a lot` : d.pool ? (d.season ? `percentile among ${d.pool} coaches of ${d.season}` : `percentile among ${d.pool} coaches, career`) : (d.season ? `not ranked in ${d.season}` : 'not ranked');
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
  document.querySelectorAll('.nav a[data-tab]').forEach(t => { if (t.dataset.tab === view) t.setAttribute('aria-current', 'page'); else t.removeAttribute('aria-current'); });
}
function route(){
  const h = decodeURIComponent(location.hash.slice(1));
  hideTip();
  if (h.startsWith('c=')) return openCoach(h.slice(2).split('&')[0], h);
  if (h === 'tree' || h.startsWith('tree=')) return openTree(h.startsWith('tree=') ? h.slice(5) : null);
  if (h === 'leaders') {
    document.body.className = 'view-leaders anim';
    document.title = 'Leaders — CBB Coaching Savant';
    syncTabs('leaders');
    window.scrollTo(0, 0);
    return;
  }
  // the front page; #q=<stat>[&now][&flip] is one question on it
  const was = document.body.classList.contains('view-home'), q = /^q=([a-z0-9_]+)/.exec(h);
  ask = {key: q && STATS[q[1]] ? q[1] : 'w_roster', span: /&now\b/.test(h) ? 'now' : 'career', flip: /&flip\b/.test(h), conf: /&conf=([^&]+)/.exec(h)?.[1] || ''};
  document.body.className = 'view-home anim';
  document.title = 'CBB Coaching Savant — WCE Hoops';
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
  document.getElementById('srcpill').textContent = `Live data: ${IDX.meta.seasons.length} seasons, ${m.current} through ${(m.through || m.generated).slice(5, 10).replace('-', '/')}.`;
  document.getElementById('verchip').textContent = `Version ${m.version}.`;
  renderHome();
  wireSearch();
  window.addEventListener('hashchange', route);
  await route();
  if (window.wceLoad) wceLoad.ready();
}
function init(){ start().catch(e => { console.error(e); if (window.wceLoad) wceLoad.fail(); }); }
// ---------------------------------------------------------------- home
function pairText(pr){
  if (!pr) return 'The lineup pairings were not tested in this build.';
  const names = {hub_stretch:'hub big + stretch big', rimprot_stretch:'rim protector + stretch big', spacer_stopper:'spacer + stopper', two_noshoot_bigs:'two bigs where neither shoots'};
  const used = Object.entries(pr.replicated).filter(([k, v]) => v.replicates).map(([k]) => k);
  const rows = Object.keys(names).map(k => { const d = pr.results.discovery_even[k], r = pr.results.replication_odd[k]; return `${names[k]} ${signed(d.coef)} then ${signed(r.coef)}`; }).join('; ');
  return `The four pairings the lineup fit study found were retested on ${pr.n_units.toLocaleString()} units, ${pr.seasons[0]} to ${pr.seasons[1]}, with team-season fixed effects and errors clustered by team-season, discovered on even seasons and replicated on odd (${rows}). ${used.length ? `Used in the projection, at the pooled coefficient, because it keeps its sign in both halves and the pooled estimate clears p < .05: ${used.map(k => `${names[k]} (${signed(pr.replicated[k].coef)} per 100)`).join(', ')}. The other three flip sign or do not clear, and are left out.` : 'None replicated across the two halves, so the projection stays talent only; spacer + stopper kept its sign in both and is the one worth watching.'}`;
}
// the front page's board: this season's coaches on one stat, the first five as cards, the rest on bars
const barHTML = (p, col, white) => `<div class="track"><div class="tick" style="left:25%"></div><div class="tick mid" style="left:50%"></div><div class="tick" style="left:75%"></div><div class="fill" style="width:${Math.max(p, 1.5)}%;background:${col}"><div class="hatch"></div></div><div class="pnum" style="${pnumAt(p)}${white ? ';color:#fff' : ''}">${p}</div></div>`;

// ---------------------------------------------------------------- search (and "+ Compare", which borrows it)
function wireSearch(){
  const q = document.getElementById('q'), box = document.getElementById('results');
  const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9 ]+/g, ' ').trim();
  let sel = -1, hits = [];
  function show(){
    const v = norm(q.value);
    if (!v) { box.hidden = true; return; }
    hits = IDX.coaches.filter(c => norm(c.name).includes(v) && !(addMode && COACH && c.id === COACH.id)).sort((a, b) => (norm(b.name).startsWith(v) - norm(a.name).startsWith(v)) || (b.all_g - a.all_g)).slice(0, 12);
    box.innerHTML = (addMode ? '<div class="res"><span class="rs">adding a coach to compare — Esc to cancel</span></div>' : '') + hits.map((c, i) => `<div class="res${i === sel ? ' on' : ''}" data-i="${i}"><span class="hf">${faceHTML(c.id, null, c.name)}</span><span class="rn">${esc(c.name)}</span><span class="rs">${c.hc ? recLine(c) : 'assistant'}${c.first ? ` · ${c.first.slice(0,4)}–${(c.last||'').slice(0,4)}` : ''}</span></div>`).join('') || '<div class="res"><span class="rs">no coach by that name</span></div>';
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

// B129 (Dec 2026): a head coach's W–L adds up only the seasons with a record on file (all_rec_seasons, from the
// index); until then the search box, the tree and the statline read Ray Meyer 0–0 over 42 seasons and Jay Wright
// 519–197 over 28 (his 7 at Hofstra have none). An index written before the count reads as it did.
function recLine(r){
  const n = r.all_seasons, k = r.all_rec_seasons, s = `${n} season${n === 1 ? '' : 's'}`;
  return k === 0 ? `${s}, no record on file` : k != null && k < n ? `${r.all_w}–${r.all_l} in ${k} of ${s}` : `${r.all_w}–${r.all_l}, ${s}`;
}
