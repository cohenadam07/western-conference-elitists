'use strict';
// NBA GM Savant — reads /gms/index.json and /gms/g/<gm>.json (pipeline/basketball/gm/build_page.py).
// Only the headline carries a percentile, always with its pool. Skills are what happened, in wins,
// with no percentile: none repeats (Method). Grades are the model's view, not a verdict.
const BASE = '/gms';
const SAVANT = '/nba-savant?p=';
const COACH = '/nba-coaching-savant#c=';
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// Every value in the data is in points; the page shows wins, one decimal under ten (points_per_win is measured, in the index).
const PPW = () => IDX.meta.points_per_win;
const wins = (v) => { const w = Math.abs(v) / PPW(); return w >= 9.95 ? Math.round(w).toLocaleString('en-US') : w < 0.05 ? '0' : w.toFixed(1); };
const sgn = (v) => { if (v == null) return '—'; const w = wins(v); return (w === '0' ? '' : v > 0 ? '+' : '−') + w; };
const num = (v) => (v == null ? '—' : (v < 0 && wins(v) !== '0' ? '−' : '') + wins(v));
const whole = (v) => (v == null ? '—' : Math.round(v).toLocaleString('en-US'));
// a move, or a job, in both: "+12 wins, +0.30 titles"
const both = (p, t) => `${sgn(p)} wins, ${tt(t)} titles`;
const ord = (n) => (n == null ? '—' : n + ((n % 100 >= 11 && n % 100 <= 13) ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th')));
const yr = (d) => (d ? d.slice(0, 4) : 'today');
// titles: two decimals, three below a tenth (a single decision's share of a title is often small)
// titles, always to two decimals (expected titles, titles added, playoff luck): a sign only when the rounded value is not zero
const tt = (v) => { if (v == null) return '—'; const r = Math.abs(v).toFixed(2); return (+r === 0 ? '' : v > 0 ? '+' : '−') + r; };
const tn = (v) => (v == null ? '—' : Math.abs(v).toFixed(2));
// one decision's expected titles are small (most under 0.01): the log and the moves print them to three decimals, every row the same
const td3 = (v) => { if (v == null) return '—'; const r = Math.abs(v).toFixed(3); return (+r === 0 ? '' : v > 0 ? '+' : '−') + r; };
// titles won: whole when whole; a title shared within a season (a co-lead, or a season he took over midway) leaves a
// fraction, shown to one decimal with a marker whose tap says why
const tw = (v) => {
  if (v == null) return '—';
  if (Math.abs(v - Math.round(v)) < 0.005) return String(Math.round(v));
  return tip(`Shared credit: ${v.toFixed(2)} titles. At least one of his title seasons was shared (a co-lead, or a season he took over or left midway), and each GM gets his share of that title, the same split as the points.`, `${v.toFixed(1)}<sup class="shm" aria-hidden="true">*</sup>`, 'sh');
};
const span = (s) => `${yr(s.start)}–${s.end ? yr(s.end) : 'today'}`;
const cap1 = (t) => t.charAt(0).toUpperCase() + t.slice(1);
// (the NBA's codes since Dec 2026, B41; the old BRK CHO PHO kept for a cached file)
const TEAM = { ATL: 'Atlanta', BOS: 'Boston', BKN: 'Brooklyn', BRK: 'Brooklyn', CHI: 'Chicago', CHA: 'Charlotte', CHO: 'Charlotte', PHX: 'Phoenix', CLE: 'Cleveland', DAL: 'Dallas', DEN: 'Denver', DET: 'Detroit', GSW: 'Golden State',
  HOU: 'Houston', IND: 'Indiana', LAC: 'LA Clippers', LAL: 'LA Lakers', MEM: 'Memphis', MIA: 'Miami', MIL: 'Milwaukee', MIN: 'Minnesota', NOP: 'New Orleans', NYK: 'New York',
  OKC: 'Oklahoma City', ORL: 'Orlando', PHI: 'Philadelphia', PHO: 'Phoenix', POR: 'Portland', SAC: 'Sacramento', SAS: 'San Antonio', TOR: 'Toronto', UTA: 'Utah', WAS: 'Washington' };
const team = (t) => TEAM[t] || t;
function pctColor(p) {
  const lo = [28, 78, 134], mid = [194, 192, 182], hi = [188, 58, 44];
  const t = Math.max(0, Math.min(100, p)) / 100, [a, b, u] = t < 0.5 ? [lo, mid, t / 0.5] : [mid, hi, (t - 0.5) / 0.5];
  return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * u)).join(',')})`;
}

// ---------------------------------------------------------------- marks and bars
// The league's own marks, for the clubs that still go by the name; a team under an older name (Seattle, New Jersey) gets its letters.
const NBA_ID = { ATL: 37, BOS: 38, CLE: 39, NOP: 40, CHI: 41, DAL: 42, DEN: 43, GSW: 44, HOU: 45, LAC: 46, LAL: 47, MIA: 48, MIL: 49, MIN: 50, BKN: 51, NYK: 52, ORL: 53, IND: 54, PHI: 55, PHX: 56, POR: 57, SAC: 58, SAS: 59, OKC: 60, TOR: 61, UTA: 62, MEM: 63, WAS: 64, DET: 65, CHA: 66 };
const NOW_NAME = { ATL: 'Hawks', BOS: 'Celtics', CLE: 'Cavaliers', NOP: 'Pelicans', CHI: 'Bulls', DAL: 'Mavericks', DEN: 'Nuggets', GSW: 'Warriors', HOU: 'Rockets', LAC: 'Clippers', LAL: 'Lakers', MIA: 'Heat', MIL: 'Bucks', MIN: 'Timberwolves', BKN: 'Brooklyn Nets', NYK: 'Knicks',
  ORL: 'Magic', IND: 'Pacers', PHI: '76ers', PHX: 'Suns', POR: 'Trail Blazers', SAC: 'Sacramento Kings', SAS: 'Spurs', OKC: 'Thunder', TOR: 'Raptors', UTA: 'Utah Jazz', MEM: 'Memphis Grizzlies', WAS: 'Wizards', DET: 'Pistons', CHA: 'Hornets' };
const code3 = (t) => ({ BRK: 'BKN', CHO: 'CHA', PHO: 'PHX' }[t] || t);
const logoUrl = (t) => `https://cdn.nba.com/logos/nba/16106127${NBA_ID[t]}/primary/L/logo.svg`;
function mark(r) {
  const t = code3(r.team), n = r.team_name || '', era = String(r.team_era || t).split('/').pop();
  const shield = `<span class="shield" aria-hidden="true">${esc(era)}</span>`;
  return NBA_ID[t] && n.includes(NOW_NAME[t]) && !(t === 'CHA' && r.end && r.end < '2003') ? `<img class="logo" src="${logoUrl(t)}" alt="" loading="lazy" data-code="${esc(t)}">` : shield;
}
// a logo that does not load becomes the team's letters, never a broken image
document.addEventListener('error', (e) => { const i = e.target; if (i.tagName === 'IMG' && i.dataset.code) { const s = document.createElement('span'); s.className = 'shield'; s.textContent = i.dataset.code; i.replaceWith(s); } }, true);
// a thick bar, filled to the percentile and colored by it, the number on the bar
const track = (p, t, c) => `<div class="track"><div class="fill${c || ''}" style="width:${Math.max(p, 1)}%;background-color:${pctColor(p)}"></div><span class="pnum${p < 24 || (p > 30 && p < 72) ? ' out' : ''}" style="${p < 24 ? `left:calc(${Math.max(p, 1)}% + 8px)` : `right:calc(${100 - p}% + 9px)`}">${t || ord(p)}</span></div>`;
const sgcls = (v) => (v == null ? '' : v < 0 ? 'neg' : 'pos');
// tap-to-open explainers (EXPL is page/explainers.json, inlined by assemble.py)
const info = (k) => (EXPL[k] ? `${info1(k)}<wce-why k="gm.${k}"></wce-why>` : '');
// the "i" alone, for the headings of the board: its title already carries the light bulb, and three more made it wider than its panel
const info1 = (k) => (EXPL[k] ? `<button class="ib" type="button" data-x="${k}" aria-expanded="false" aria-label="What is ${esc(EXPL[k].title)}?">i</button>` : '');
function openExpl(btn) {
  const pop = $('expl'), k = btn.dataset.x, e = EXPL[k];
  if (!pop.hidden && pop.dataset.k === k) { closeExpl(); return; }
  document.querySelectorAll('.ib[aria-expanded="true"]').forEach((b) => b.setAttribute('aria-expanded', 'false'));
  pop.dataset.k = k;
  pop.innerHTML = `<div class="xh">${esc(e.title)}<button class="xx" type="button" aria-label="Close">×</button></div><p><b>What it is.</b> ${esc(e.what)}</p><p><b>How it's calculated.</b> ${esc(e.how)}</p><p><b>The data.</b> ${esc(e.data)}</p><p><b>Limits.</b> ${esc(e.limits)}</p>`;
  pop.hidden = false; btn.setAttribute('aria-expanded', 'true');
  const r = btn.getBoundingClientRect(), W = Math.min(360, window.innerWidth - 24);
  pop.style.width = W + 'px';
  pop.style.left = Math.max(12, Math.min(window.innerWidth - W - 12, r.left + window.scrollX - 20)) + 'px';
  pop.style.top = (r.bottom + window.scrollY + 6) + 'px';
  pop.querySelector('.xx').focus();
}
// tap-to-read details (a grade's model, a low-confidence reason, a frozen date): a button, so a phone can open it
const tip = (text, inner, cls = '') => (text ? `<button class="tipb ${cls}" type="button" data-tip="${esc(text)}">${inner}</button>` : inner);
function openTip(btn) {
  const pop = $('expl'), k = 'tip:' + btn.dataset.tip;
  if (!pop.hidden && pop.dataset.k === k) { closeExpl(); return; }
  pop.dataset.k = k;
  pop.innerHTML = `<div class="xh">${btn.classList.contains('wait') ? 'Figure to come' : 'Details'}<button class="xx" type="button" aria-label="Close">×</button></div><p>${esc(btn.dataset.tip)}</p>`;
  pop.hidden = false;
  const r = btn.getBoundingClientRect(), W = Math.min(320, window.innerWidth - 24);
  pop.style.width = W + 'px';
  pop.style.left = Math.max(12, Math.min(window.innerWidth - W - 12, r.left + window.scrollX - 20)) + 'px';
  pop.style.top = (r.bottom + window.scrollY + 6) + 'px';
  pop.querySelector('.xx').focus();
}
function closeExpl() { const pop = $('expl'); pop.hidden = true; document.querySelectorAll('.ib[aria-expanded="true"]').forEach((b) => { b.setAttribute('aria-expanded', 'false'); }); }
const pl = (id, name) => (id ? `<a class="pl" href="${SAVANT}${encodeURIComponent(id)}">${esc(name)}</a>` : esc(name));
const gmLink = (file, name) => `<a class="gl" href="#g=${encodeURIComponent(file)}">${esc(name)}</a>`;
const money = (v) => (v == null ? '—' : `$${(v / 1e6).toFixed(1)}M`);
const vpd = (v) => (v == null ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v * 10 / PPW()).toFixed(1)}`);      // wins for each $10M

let IDX = null, CUR = null, CURFILE = null, SPELL = 0, LOGTYPE = 'all', TAB = 'over';
const cache = {};
// the shared loader (public/wce-load.js): a cover for the time a front office's file takes to arrive
const covered = (kind, label, wait) => { const off = window.wceLoad ? wceLoad.cover(kind, label, Math.max(60, document.querySelector('.sv-tabs').getBoundingClientRect().bottom) + 'px') : () => {}; return wait.finally(off); };
const load = (p) => (cache[p] = cache[p] || (window.wceLoad ? wceLoad.fetch : fetch)(`${BASE}/${p}`).then((r) => { if (!r.ok) throw new Error(`${p}: ${r.status}`); return r.json(); }));

// ---------------------------------------------------------------- home and leaders
// Ranked by the blend at the default: points + lambda x expected titles added, lambda set so each accounts for half of
// the spread across every GM spell. The slider runs from wins only (0) through the default (50) to titles only (100):
// lambda(p) = lambda x p / (100 - p).
const STATE = { home: { metric: 'blended', how: 'both', p: 50, n: 25 }, lb: { metric: 'blended', how: 'both', p: 50, n: 30 }, sk: 15, cs: 40 };
const lam = () => IDX.meta.titles.lambda;
const lamAt = (p) => lam() * p / (100 - p);
// how a GM is graded (Adam, Dec 29 2026): his moves as our models projected them the day he made them (at_time: no result in it),
// what his teams did and became (turned_out), or the score everywhere else. [wins added in points, titles added]
const VIEWS = { both: ['Overall', 'gva', 'titles_added'], at_time: ['At the time', 'moves_then', 'titles_then'], turned_out: ['In hindsight', 'gva_turned_out', 'titles_turned_out'] };
const parts = (r, how) => (how === 'both' ? [r.gva, r.titles_added] : r[how]);
function score(r, metric, p, how) {
  const [g, t] = parts(r, how);
  if (metric === 'points') return g;
  if (metric === 'titles' || p >= 100) return t;
  return g + lamAt(p) * t;
}
const shown = (v, metric, p) => (metric === 'titles' || (metric === 'blended' && p >= 100) ? tt(v) : sgn(v));
// a job under two finished seasons is ranked on what it has done so far, and says how long that is
const shortFor = (r) => r.seasons < 0.05 ? 'days' : `${r.seasons.toFixed(1)} seasons${r.active ? ' so far' : ''}`;
// the front office cell every board shares: place, logo, name, team and years
const who = (r, i, won) => `<div class="who"><span class="rk">${i}</span>${mark(r)}<span>${gmLink(r.file, r.name)}<span class="ts">${esc(r.team_name || r.team)}, <span class="nw">${span(r)}</span>${won ? ` <span class="nw wn">· ${titlesWon(r)}</span>` : ''}${r.short ? ` <span class="nw short">· ${shortFor(r)}</span>` : ''}</span></span></div>`;
// his score against the ones shown: right of the line is better than an average GM, left is worse
const dbar = (v, lo, hi) => { const x = (z) => 100 * (z - lo) / ((hi - lo) || 1), a = x(Math.min(0, v)), b = x(Math.max(0, v)); return `<div class="dv sb"><u style="left:${x(0)}%"></u><i class="${v < 0 ? 'neg' : ''}" style="left:${a}%;width:${Math.max(0.6, b - a)}%"></i></div>`; };
const titlesWon = (r) => (r.titles_won ? `${tw(r.titles_won)} title${r.titles_won === 1 ? '' : 's'}` : 'no titles');
const MADE = [['draft', 'Draft'], ['trades', 'Trades'], ['signings', 'Signings'], ['kept', 'Re-signings']];      // his moves at the time, by kind
// where each GM is the other two ways, in the same list
function elsewhere(which, st) {
  const at = Object.keys(VIEWS).filter((h) => h !== st.how).map((h) => [VIEWS[h][0], new Map(ranked(which, { ...st, how: h }).map((r, i) => [r, i + 1]))]);
  return (r) => at.map(([l, o]) => `<span><i>${l}</i> ${o.get(r) ? ord(o.get(r)) : 'not ranked'}</span>`).join('') + (st.how === 'at_time' ? `<span class="made">${MADE.map(([q, l]) => `${l} ${sgn(r.at_by[q])}`).join(' · ')}</span>` : '');
}
// one board for the front page and Leaders. A wide screen has a column for each number; a phone puts them beside the name
function boardTable(rows, n, which, st) {
  const m = st.metric, p = st.p, half = st.how !== 'both', V = rows.map((r) => score(r, m, p, st.how)), lo = Math.min(0, ...V), hi = Math.max(0, ...V);
  const [, k, kt] = VIEWS[st.how], said = !half && rows.some((r) => r.best || r.worst), mv = (r, q, l) => (r[q] ? `<span><i>${l}</i> ${esc(clip(r[q], 74))}</span>` : ''), other = half && elsewhere(which, st);
  return `<thead><tr><th>Front office</th><th class="bar"><span class="sr">Score</span></th><th>Wins added ${info1(k)}</th><th>Titles added ${info1(kt)}</th><th class="won">Titles won, of expected ${info1('titles_expected')}</th>${half ? '<th class="bw">Rank the other ways</th>' : said ? '<th class="bw">Best and worst move</th>' : ''}</tr></thead><tbody>` +
    rows.slice(0, n).map((r, i) => { const [g, t] = parts(r, st.how); return `<tr class="link" data-g="${esc(r.file)}"><td>${who(r, i + 1, true)}</td><td class="bar">${dbar(V[i], lo, hi)}</td><td class="sc${m === 'titles' ? ' dim' : ''}">${sgn(g)}<i> wins</i></td><td class="sc s2${m === 'points' ? ' dim' : ''}">${tt(t)}<i> titles</i></td>` +
      `<td class="won">${tw(r.titles_won)} <span class="of">of ${tn(r.titles_expected)}</span></td>${half ? `<td class="bw alt">${other(r)}</td>` : said ? `<td class="bw">${mv(r, 'best', 'Best')}${mv(r, 'worst', 'Worst')}</td>` : ''}</tr>`; }).join('');
}
const jobs = (t) => t.replace(/\bspell(s?)\b/g, 'job$1');       // the data's word is spell; the page says job
const poolOf = (which) => jobs(which === 'active' ? IDX.meta.pool_active : IDX.meta.pool_all);
function ranked(which, st) {
  return IDX.boards[which].filter((r) => parts(r, st.how)).sort((a, b) => score(b, st.metric, st.p, st.how) - score(a, st.metric, st.p, st.how));
}
function blendNote(k) {
  const st = STATE[k];
  $(k + 'BlendCtl').hidden = st.metric !== 'blended';
  const p = st.p;
  $(k + 'BlendNote').textContent = p <= 0 ? 'Ranked by wins added alone.' : p >= 100 ? 'Ranked by titles added alone.'
    : `One title counts as ${whole(lamAt(p) / PPW())} wins${p === 50 ? ' (the default: wins and titles each make half of the spread)' : ` (default ${whole(lam() / PPW())})`}.`;
}
function poolLine(which, st) {
  const what = st.metric === 'points' ? 'wins added' : st.metric === 'titles' ? 'titles added' : 'wins and titles together';
  const blind = IDX.boards[which].length - ranked(which, st).length;
  if (st.how === 'at_time') return `${which === 'active' ? 'GMs in charge now' : cap1(poolOf(which))}, ranked by ${what} projected at the time, against an average GM making the same kinds of moves.${blind ? ` ${blind} jobs are not ranked: they made no graded move, or too many before our projections begin in the late 1980s.` : ''} Drafts before 2008 go by who was left on the board. Titles won and expected, seasons ${IDX.meta.titles.seasons}.`;
  return `${which === 'active' ? 'GMs in charge now' : cap1(poolOf(which))}, ranked by ${what}, ${st.how === 'turned_out' ? 'in hindsight, ' : ''}against an average GM in the same chair. Zero is average. Payroll above or below the average team's counts, and luck in the draft is taken out. Titles, seasons ${IDX.meta.titles.seasons}.`;
}
// what the switch means, under it: the question it answers, then what goes into the answer (Adam, Dec 29 2026: "clearer")
function howNote(k, which) {
  const { how, metric } = STATE[k], now = which === 'active', won = metric === 'points' ? 'games' : metric === 'titles' ? 'titles' : 'games and titles';
  $(k + 'How').hidden = $(k + 'How').parentNode.hidden = !IDX.boards.all[0].turned_out;          // files from before the first refresh of 2.0.1 have no halves
  const [q, t] = how === 'at_time' ? ['Was each move smart the day he made it?', 'Every trade, pick and contract, scored on what our models projected that day. How it worked out does not count.']
    : how === 'turned_out' ? ['How did it all turn out?', `The ${won} his teams won, plus what became of the players and picks he ${now ? 'has' : 'left'}, against those he was handed. How it looked at the time does not count.`]
      : ['Did he win, and is the roster better?', `The ${won} his teams won, plus the players and picks he ${now ? 'has' : 'left'} against those he was handed. The roster is judged half on the day, half in hindsight.`];
  $(k + 'HowNote').innerHTML = `<b>${q}</b> ${t}`;
}
const seasonOf = (y) => `${+y - 1}-${String(y).slice(2)}`;
const place = (v) => v == null ? '—' : v < 0.0005 ? '0%' : v < 0.01 ? 'under 1%' : `${Math.round(100 * v)}%`;
// the last season played out; a later one is the model's projection, drawn hatched
const playedTo = () => +IDX.meta.titles.seasons.slice(-7, -3) + 1;
function home(which) {
  which = which || document.querySelector('#homeSeg [aria-pressed="true"]').dataset.v;
  const st = STATE.home, rows = ranked(which, st), n = which === 'active' ? rows.length : Math.min(st.n, rows.length);
  howNote('home', which);
  $('homePool').textContent = poolLine(which, st);
  $('homeBoard').innerHTML = `<table class="t board">${boardTable(rows, n, which, st)}</tbody></table>${n < rows.length ? `<button class="more" type="button" id="homeMore">Show all ${rows.length}</button>` : ''}`;
}
function teamGrid() {
  const now = {};
  IDX.people.forEach((p) => p.spells.forEach((s) => { if (s.active) (now[code3(s.team)] = now[code3(s.team)] || []).push({ ...s, file: p.file, name: p.name }); }));
  $('teams').innerHTML = Object.keys(NBA_ID).sort((a, b) => TEAM[a].localeCompare(TEAM[b])).map((t) => {
    const r = (now[t] || [])[0];
    if (r) return `<a href="#g=${encodeURIComponent(r.file)}" aria-label="${esc(TEAM[t])}: ${esc(r.name)}">${mark(r)}</a>`;
    // nobody in charge (the Bucks, Dec 22 2026): the team stays, and opens the front office it had last
    const p = IDX.people.flatMap((q) => q.spells.filter((s) => s.end && code3(s.team) === t).map((s) => ({ ...s, file: q.file, name: q.name }))).sort((x, y) => (x.end < y.end ? 1 : -1))[0];
    return p ? `<a href="#g=${encodeURIComponent(p.file)}" aria-label="${esc(TEAM[t])}: job open, last run by ${esc(p.name)}">${mark(p)}</a>` : '';
  }).join('');
  // a mouse or the keyboard on a team names who runs it, in the line underneath
  const note = $('teamNote'), rest = note.textContent, say = (e) => { const a = e.target.closest('a'); note.textContent = a ? a.getAttribute('aria-label') : rest; };
  ['mouseover', 'focusin'].forEach((ev) => $('teams').addEventListener(ev, say));
  ['mouseleave', 'focusout'].forEach((ev) => $('teams').addEventListener(ev, () => { note.textContent = rest; }));
}
// Leaders has three views, each with its own address: #leaders, #leaders-skills, #leaders-trades
const LV = ['rank', 'skills', 'trades'];
const pressed = (id) => document.querySelector(`#${id} [aria-pressed="true"]`).dataset.v;
function leaders(v) {
  v = LV.includes(v) ? v : 'rank';
  LV.forEach((k) => { $('l-' + k).hidden = k !== v; });
  $('ltabs').querySelectorAll('button').forEach((b) => b.setAttribute('aria-selected', b.dataset.v === v));
  ({ rank: rankings, skills: skillView, trades: calls })[v]();
}
function rankings() {
  const which = pressed('lbSeg'), st = STATE.lb, rows = ranked(which, st);
  blendNote('lb'); howNote('lb', which);
  $('lbPool').textContent = poolLine(which, st);
  const all = rows.length <= st.n;
  $('lb').innerHTML = boardTable(rows, st.n, which, st) + (all ? unrankedRows(which) : '') + '</tbody>';
  $('lbMore').hidden = all;
  $('lbMore').textContent = `Show all ${rows.length}`;
}
const SKILL_X = { drafting: 'drafting', 'second-round finds': 'second_round', 'deviation success': 'deviation', 'fit picks': 'fit', holding: 'holding', trades: 'trades_out', 'free agency': 'fa', 'role players': 'role', 're-signing and extensions': 'resign', 'coach hiring': 'coach', 'free agency against cost': 'cost_fa', 're-signing against cost': 'cost_resign' };
function skillView() {
  const sel = $('skillSel');
  if (!sel.options.length) sel.innerHTML = Object.entries(IDX.skills).map(([k, s]) => `<option value="${esc(k)}">${esc(s.label)}</option>`).join('');
  const s = IDX.skills[sel.value], now = pressed('skWho') === 'active', worst = pressed('skEnd') === 'worst';
  const rows = s.rows.filter((r) => !now || r.active), max = Math.max(...rows.map((r) => Math.abs(r.value)), 1), n = STATE.sk;
  if (worst) rows.reverse();
  $('skillNote').innerHTML = `${esc(cap1(s.verdict))} ${info(SKILL_X[sel.value])}. Wins, as it turned out, weighted by share of the credit; ${rows.length} GM jobs${now ? ', in office now' : ''}.`;
  $('skillBoard').innerHTML = rows.slice(0, n).map((r, i) => `<div class="lr" data-g="${esc(r.file)}">${who(r, i + 1)}<b class="v">${sgn(r.value)}</b><div class="lbar"><i class="${r.value < 0 ? 'neg' : ''}" style="width:${Math.max(0.5, Math.abs(r.value) / max * 100)}%"></i></div></div>`).join('');
  $('skMore').hidden = rows.length <= n; $('skMore').textContent = `Show all ${rows.length}`;
}
// every GM's trades in one job, a season: at the time against how they turned out (needs the 2.0.0 files)
function calls() {
  const rows = (IDX.skills.trades || { rows: [] }).rows.filter((r) => r.n >= 20 && r.at_time != null);
  $('callsNote').textContent = !rows.length ? 'Arrives with the next refresh of the data.' : `Wins a season from every trade in one job. Coloured dots are in office now: navy came out ahead, gold behind. Distances are square roots, so the middle can be read. ${rows.length} jobs with 20 or more trades, seasons to come at today's projection.`;
  if (!rows.length) return;
  const J = rows.map((r) => ({ ...r, a: r.at_time / r.seasons, o: r.value / r.seasons }));
  const P = J.map((r) => ({ a: r.a, o: r.o, n: r.name, t: `<b>${esc(r.name)}</b>, ${esc(r.team_name || r.team)}<br>${r.n} trades`, dim: !r.active })).sort((a, b) => b.dim - a.dim);
  const far = P.slice().sort((a, b) => Math.hypot(b.o, b.a) - Math.hypot(a.o, a.a)), small = width($('cs')) < 600;
  scatter('cs', P, small ? far.filter((p) => !p.dim).slice(0, 5) : [...new Set([...far.slice(0, 7), ...far.filter((p) => !p.dim).slice(0, 8)])], ' a season');
  const L = J.filter((r) => pressed('csWho') === 'all' || r.active).sort((a, b) => b.o - a.o), m = Math.max(...L.map((r) => Math.max(Math.abs(r.a), Math.abs(r.o))), 1);
  const bar = (l, v) => `<div class="db"><span>${l}</span><div class="dv"><i class="${v < 0 ? 'neg' : ''}" style="${v < 0 ? 'right' : 'left'}:50%;width:${Math.max(0.4, Math.abs(v) / m * 50)}%"></i></div><b>${sgn(v)}</b></div>`;
  $('callsList').innerHTML = L.slice(0, STATE.cs).map((r, i) => `<div class="lr two-b" data-g="${esc(r.file)}">${who(r, i + 1)}<div class="dbs">${bar('On the day', r.a)}${bar('Turned out', r.o)}</div></div>`).join('');
  $('csMore').hidden = L.length <= STATE.cs; $('csMore').textContent = `Show all ${L.length}`;
}
// in charge with no games and no moves: named under the ranked ones, nothing to rank
function unrankedRows(which) {
  const un = (IDX.unranked || []).filter((r) => which !== 'active' || r.active);
  if (!un.length) return '';
  return `<tr class="gap"><td colspan="9">Not ranked<span class="ts">In charge between seasons, with no games and no moves (${un.length}).</span></td></tr>` +
    un.map((r) => `<tr class="link nr" data-g="${esc(r.file)}"><td>${who(r, '')}</td><td class="bar early"><span class="ts">${esc(cap1(r.rank_note || ''))}</span></td><td class="sc"></td></tr>`).join('');
}
function controls(k, redraw) {
  $(k + 'Metric').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; $(k + 'Metric').querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', x === b)); STATE[k].metric = b.dataset.v; redraw(); });
  $(k + 'How').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; $(k + 'How').querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', x === b)); STATE[k].how = b.dataset.v; redraw(); });
  if ($(k + 'Blend')) $(k + 'Blend').addEventListener('input', (e) => { STATE[k].p = +e.target.value; redraw(); });
}

// ---------------------------------------------------------------- one GM
const TABS = [['over', 'Overview'], ['draft', 'Draft'], ['trades', 'Trades'], ['roster', 'Roster'], ['style', 'Style'], ['whatif', 'What if'], ['log', 'All moves']];
function show(file, tab) {
  TAB = TABS.some((t) => t[0] === tab) ? tab : 'over';
  if (CUR && CURFILE === file) { view('card'); return pane(); }
  return covered('head tabs bars*2 chart', 'Loading every move he made', load(`g/${file}.json`)).then((g) => { CUR = g; CURFILE = file; SPELL = g.spells.findIndex((s) => s.active); if (SPELL < 0) SPELL = g.spells.length - 1; LOGTYPE = 'all'; card(); })
    .catch((e) => { view('card'); CUR = CURFILE = null; ['ini', 'meta', 'photoCredit', 'place', 'ctabs'].forEach((k) => { $(k).innerHTML = ''; }); $('spellChips').hidden = true; document.querySelectorAll('.pane').forEach((p) => { p.hidden = true; }); $('name').textContent = 'Not found'; $('missing').hidden = false; $('missing').textContent = `That front office could not be loaded (${e.message}). Search for a GM or a team above.`; });
}
const fact = (l, v, sub, k) => `<div class="tile"><div class="tl">${l} ${info(k)}</div><div class="tv">${v}</div><div class="ts">${sub}</div></div>`;
const last = (n) => { const w = n.replace(/ (Jr\.|Sr\.|II|III|IV)$/, '').split(' '); return w[w.length - 1]; };
const inSpell = (s) => CUR.decisions.filter((d) => d.team === s.team && d.date >= (s.credited_from || s.start) && (!s.end || d.date <= s.end));
const width = (el) => el.clientWidth || (el.parentNode && el.parentNode.clientWidth) || 900;
function card() {
  const g = CUR, s = g.spells[SPELL];
  view('card');
  document.title = `${g.name} — NBA GM Savant — WCE Hoops`;
  $('name').textContent = g.name; $('missing').hidden = true;
  const ph = (IDX.people.find((p) => p.file === CURFILE) || {}).photo;
  $('ini').innerHTML = ph ? `<img class="face" src="${esc(ph.src)}" alt="${esc(g.name)}">` : mark(s);
  $('ini').classList.toggle('hasphoto', !!ph);
  $('photoCredit').textContent = ph && ph.credit ? `Photo: ${ph.credit}` : '';
  $('meta').innerHTML = `<b>${esc(s.team_name || team(s.team))}</b>, ${span(s)} · ${s.seasons.toFixed(1)} seasons${s.early_era ? ' · early era' : ''}${g.coach_id ? ` · also a head coach: <a class="pl" href="${COACH}${encodeURIComponent(g.coach_id)}">NBA Coaching Savant</a>` : ''}`;
  $('spellChips').hidden = g.spells.length < 2;
  $('spellChips').innerHTML = g.spells.length > 1 ? g.spells.map((x, i) => `<button class="chip" aria-pressed="${i === SPELL}" data-i="${i}">${esc(x.team_name || x.team)} ${span(x)}</button>`).join('') : '';
  const B = IDX.boards.all, at = B.findIndex((r) => r.file === CURFILE && r.team === s.team && r.start === s.start);
  const A = IDX.boards.active, now = s.active ? A.findIndex((r) => r.file === CURFILE && r.team === s.team && r.start === s.start) + 1 : 0, two = (l, v, p, k) => `<div class="pl2"><div><span>${l} ${info(k)}</span><b>${v}</b></div>${track(p)}</div>`;
  $('place').innerHTML = s.pct_blended == null || at < 0 ? `<b>Not ranked</b><p>${esc(cap1(s.rank_note || 'nothing to rank'))}.</p>`
    : `<b>${now ? `${ord(now)} <span>of ${A.length} in office</span>` : `${ord(at + 1)} <span>of ${B.length} since 1979-80</span>`}</b><p>${now ? `${ord(at + 1)} of ${B.length} GM jobs since 1979-80${s.short ? `, on ${shortFor(s)}` : ''}` : 'Every GM job, on wins and titles together'}</p>` +
      `<div class="pl2s">${two('Wins added', sgn(s.gm_value_added['0.05']), s.pct_all, 'gva')}${two('Titles added', tt(s.titles_added), s.pct_titles, 'titles_added')}</div><p class="pp">Percentiles ${info('pct')} are against those ${B.length} jobs.</p>`;
  $('place').innerHTML += `<a class="chip cmp" href="${vsHash(CURFILE + (SPELL === mainJob(g) ? '' : `@${jobKey(s)}`), '')}">Compare with another GM</a>`;
  $('ctabs').innerHTML = TABS.map(([k, l]) => `<button type="button" role="tab" id="t-${k}" aria-controls="p-${k}" data-tab="${k}">${l}</button>`).join('');
  over(s); titles(s); skills(s); draftTab(s); tradeTab(s); roster(s); styleTab(s); moves(s); nowOdds(s); log();
  pane();
  window.scrollTo({ top: 0, behavior: 'auto' });
}
// one tab open at a time; its charts are drawn when it opens, at the width it has then
function pane() {
  const s = CUR.spells[SPELL];
  TABS.forEach(([k]) => { $('p-' + k).hidden = k !== TAB; const b = $('t-' + k); b.setAttribute('aria-selected', k === TAB); b.tabIndex = k === TAB ? 0 : -1; });
  document.querySelectorAll('.tip').forEach((t) => { t.hidden = true; });
  ({ over: () => { timeline(s); skills(s); }, draft: () => draftChart(s), trades: () => tradeChart(s), roster: classOutlook, whatif: () => whatIf(s) }[TAB] || (() => {}))();
}
// a league ruling: what it took, line by line, then what the player it was about gave the team
function penalty(s) {
  const P = s.penalties || [], usd = (v) => `$${(v / 1e6).toFixed(1).replace(/\.0$/, '')} million`;
  const line = (a, b, v) => `<div class="bl"><div>${esc(a)}${b ? `<span class="ts">${esc(b)}</span>` : ''}</div><b class="v ${sgcls(v)}">${sgn(v)}</b></div>`;
  $('penPanel').hidden = !P.length;
  $('pen').innerHTML = P.map((p) => {
    const d = p.dead_cap, g = p.gave_seasons;
    return `<p class="lead">${esc(p.label)}. It cost about ${num(Math.abs(p.grade))} wins, spread over the years ahead.</p><p class="cap">${esc(p.what)}</p>
    <div class="bill">${p.picks.map((x) => line(x.label, '', -x.value)).join('')}${d.length ? line('Cap room with no player', `${usd(d.reduce((t, x) => t + x.pay, 0))}, ${d[0].season} to ${d[d.length - 1].season}`, -p.dead_value) : ''}<div class="bl tot"><div>What it cost</div><b class="v neg">${sgn(p.grade)}</b></div>
    ${line(`What ${p.player_name} gave the team`, `${g[0]} to ${g[g.length - 1]}`, p.gave_total)}</div>
    <p class="cap">Also a ${usd(p.fine)} fine. Suspended: ${esc(p.suspended)}. ${esc(p.responsible)} His wins added already count the picks, which left the team's books that day${d.length ? ', but not the cap room' : ''}. ${p.sources.map((u, i) => `<a href="${esc(u)}" rel="noopener">Source${p.sources.length > 1 ? ` ${i + 1}` : ''}</a>`).join(', ')}.</p>`;
  }).join('');
}
// his best and worst moves by what has happened, each alone, with the forecast apart (whatif.py, top). The numbers are on the tenure chart too
const pinned = (s) => { const T = s.top_moves; return !T ? [] : [...T.best.map((m) => ({ ...m, up: true })), ...T.worst].sort((a, b) => (a.date < b.date ? -1 : 1)); };
function bestWorst(s) {
  const T = s.top_moves, L = pinned(s), no = (m) => L.findIndex((x) => x.date === m.date && x.label === m.label) + 1;
  $('bwPanel').hidden = !L.length;
  if (!L.length) return;
  const row = (m) => `<div class="mv"><span class="pin">${no(m)}</span><div>${esc(clip(m.short || m.label, 170))}<span class="ts">${yr(m.date)}${Math.abs(Math.round(m.ahead)) ? `. Forecast ahead: ${sgn(m.ahead)} wins` : ''}</span></div><b class="v ${sgcls(m.points)}">${sgn(m.points)}<i>wins</i><span class="t2">${tt(m.titles)}<i>titles</i></span></b></div>`;
  const col = (h, X, none) => `<div><h3 class="sh">${h}</h3>${X.map(row).join('') || `<p class="cap">${none}</p>`}</div>`;
  $('bw').innerHTML = col('Best', T.best, 'No move has helped yet.') + col('Worst', T.worst, 'No move has hurt.');
  $('bwNote').innerHTML = `What each move has brought so far, by itself: wins beyond what the players’ pay would buy, and titles by who played in the playoffs. ${info('whatif')} <a class="pl" href="#g=${encodeURIComponent(CURFILE)}&tab=whatif" data-tabgo="whatif">Take a move out, with all that came of it, and see his rank</a>`;
}
function over(s) {
  const n = last(CUR.name), K = '0.05', inh = s.inherited[K], lef = s.left[K], prod = s.produced_margin_adj, luck = s.pick_luck ? s.pick_luck[K] : 0, spent = s.payroll || 0, gva = s.gm_value_added[K];
  const ts = s.titles_won ? `won ${tw(s.titles_won)} title${s.titles_won === 1 ? '' : 's'}` : 'won no title';
  $('lead').innerHTML = `${esc(n)}’s teams${s.active ? ' have' : ''} won ${num(Math.abs(prod))} ${prod >= 0 ? 'more' : 'fewer'} games than an average team would have, and ${ts} against ${s.titles_expected == null ? '—' : s.titles_expected.toFixed(1)} expected. ${esc(n)} took over players and picks worth ${num(inh)} wins and ${s.active ? 'now holds' : 'handed on'} ${num(lef)}.${s.pick_luck_most && Math.abs(luck) >= 10 * PPW() ? ` Luck in the draft, mostly ${esc(s.pick_luck_most.player)}, ${luck > 0 ? 'brought' : 'cost'} him ${num(Math.abs(luck))} wins, which are left out of his score.` : ''}${Math.abs(spent) >= 10 * PPW() ? ` The contracts he signed cost ${spent > 0 ? 'more' : 'less'} than the league’s average, which ${spent > 0 ? 'takes' : 'adds'} ${num(Math.abs(spent))}.` : ''}`;
  $('inhNote').innerHTML = s.inherited_note ? `${esc(s.inherited_note)} ${info('inherited')}` : '';
  $('inhNote').hidden = !s.inherited_note;
  $('report').textContent = s.report;
  bestWorst(s); penalty(s); setting(s); SRN = 8; seasons(s);
  // each part, running, to the total
  const parts = [['On the floor while he ran it', prod, 'wins above an average team, with some opponents’ shooting luck taken out', 'produced'], [s.active ? 'What the team holds today' : 'What he left behind', lef, 'players and picks, ten seasons ahead', 'left'], ['What he took over', -inh, 'players and picks on day one, counted against', 'inherited'],
    ...(s.pick_luck ? [['Luck in the draft', -luck, `${luck >= 0 ? 'the lottery, and picks anyone would have made' : 'lost in the lottery or on picks anyone would have made'}${s.pick_luck_most ? `, mostly ${esc(s.pick_luck_most.player)}` : ''}: ${luck >= 0 ? 'taken out' : 'given back'}`, 'pick_luck']] : []),
    ...(Object.keys(s.payroll_by_season || {}).length ? [['Payroll', -spent, `${spent >= 0 ? 'contracts he signed, above the league’s average: the wins that money should buy, charged' : 'contracts he signed, below the league’s average: the wins that money usually buys, credited'}`, 'payroll']] : [])];
  let c = 0; const seg = parts.map((p) => { const a = c; c += p[1]; return [a, c]; });
  const lo = Math.min(0, ...seg.flat()), hi = Math.max(0, ...seg.flat()), x = (v) => (v - lo) / ((hi - lo) || 1) * 100;
  const bar = (a, b, cls) => `<div class="trk"><u style="left:${x(0)}%"></u><i class="${cls}" style="left:${x(Math.min(a, b))}%;width:${Math.max(0.4, Math.abs(b - a) / ((hi - lo) || 1) * 100)}%"></i></div>`;
  $('sum').innerHTML = parts.map((p, i) => `<div class="x"><div>${p[0]} ${info(p[3])}<span class="ts">${p[2]}</span></div>${bar(...seg[i], p[1] < 0 ? 'neg' : '')}<div class="rv">${sgn(p[1])}</div></div>`).join('') +
    `<div class="x tot"><div>Wins added ${info('gva')}<span class="ts">${sgn(s.gm_value_added_per_season)} a season over ${s.seasons.toFixed(1)} seasons</span></div>${bar(0, c, '')}<div class="rv">${sgn(gva)}</div></div>`;
  const od = s.on_the_day;
  $('gvaTiles').innerHTML = (od && od.moves ? fact('His moves, at the time', sgn(od.points), `${MADE.filter(([q]) => od.by[q]).map(([q, l]) => `${l.toLowerCase()} ${sgn(od.by[q])}`).join(', ')}${od.ranked ? '' : `; ${Math.round(100 * od.not_projected / od.moves)}% of his moves came before there are projections`}`, 'moves_then') : '') + fact('On what players did', sgn(s.gm_value_added_player[K]), 'wins, from player value instead of the team’s margin', 'player_line') +
    (s.gm_value_added_at_time == null ? '' : fact('With both rosters as projected', sgn(s.gm_value_added_at_time[K]), `took over ${num(s.inherited_at_time[K])}, left ${num(s.left_at_time[K])}`, 'gva_at_time')) +
    (s.gm_value_added_turned_out == null ? '' : fact('All as it turned out', sgn(s.gm_value_added_turned_out[K]), `took over ${num(s.inherited_turned_out[K])}, left ${num(s.left_turned_out[K])}`, 'gva_turned_out'));
  $('rates').innerHTML = `<h4>Wins added, by discount a year ${info('rates')}</h4><div class="rates">${[['0.0', '0%'], ['0.05', '5%, used'], ['0.1', '10%'], ['0.2', '20%']].map(([k, l]) => `<div${k === K ? ' class="on"' : ''}><span>${l}</span><b>${sgn(s.gm_value_added[k])}</b></div>`).join('')}</div>`;
  const sp = s.splits.length ? `<p class="cap"><b>Shared credit.</b> ${info('shared')} ${s.splits.slice(0, 6).map((q) => `${q.from} to ${q.to}: ${q.people.map((p) => `${esc(p[0])} ${Math.round(p[1] * 100)}%`).join(', ')} (${esc(q.why)})`).join('; ')}${s.splits.length > 6 ? `; and ${s.splits.length - 6} more` : ''}.</p>` : '';
  const ov = s.leads_over.length ? `<p class="cap">Ran the team over ${s.leads_over.map(esc).join(', ')} (shown under this GM, not counted).</p>` : '';
  const und = (CUR.under || []).length ? `<p class="cap">Also worked under: ${CUR.under.map((u) => `${esc(u.under)} (${esc(u.team_name || u.team)} ${yr(u.from)}–${yr(u.to)}${u.title ? `, ${esc(u.title)}` : ''})`).join('; ')}.</p>` : '';
  $('splits').innerHTML = sp + ov + und;
}
// each season's value created, ranked among the teams that year (season_ranks.py)
let SRN = 8;
function seasons(s) {
  const L = (s.season_ranks || []).slice().reverse(), done = L.filter((r) => !r.so_far);
  $('srPanel').hidden = !L.length;
  if (!L.length) return;
  const top = done.filter((r) => r.rank <= 10).length, hi = done.length && done.reduce((a, b) => (b.rank < a.rank ? b : a)), bests = done.filter((r) => r.rank === hi.rank);
  $('srLead').textContent = !done.length ? 'No finished season yet.' : done.length === 1 ? `${ord(hi.rank)} of ${hi.of} in ${seasonOf(hi.season)}, the one finished season.` : `In the top ten in ${top} of ${done.length} finished seasons. ${bests.length > 1 ? `${ord(hi.rank)} ${bests.length === 2 ? 'twice' : `${['three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'][bests.length - 3] || bests.length} times`}, most recently in ${seasonOf(hi.season)}.` : `The best was ${seasonOf(hi.season)}, ${ord(hi.rank)} of ${hi.of}.`}`;
  const bar = (r) => track(Math.round(100 * (r.of - r.rank) / (r.of - 1)), ord(r.rank), r.so_far ? ' sofar' : '');
  $('sr').innerHTML = L.slice(0, SRN).map((r) => `<div class="srow"><div class="sy">${seasonOf(r.season)}</div>${bar(r)}<div class="rv">${sgn(r.value)}</div><div class="ts sn">${[r.so_far ? 'So far' : '', r.share < 0.995 ? `${place(r.share)} of the season` : ''].filter(Boolean).map((t) => `<b>${t}</b>. `).join('')}Floor ${ord(r.floor_rank)} (${sgn(r.floor)}), players and picks ${ord(r.books_rank)} (${sgn(r.books)})${r.payroll ? `, payroll ${sgn(-r.payroll)}` : ''}</div></div>`).join('');
  const more = L.length - SRN; $('srMore').hidden = more <= 0; $('srMore').textContent = `Show all ${L.length} seasons`;
}
// what the job came with besides the roster: shown for context, never in a grade
function setting(s) {
  const c = s.context, L = [], n = c && c.stars_before;
  $('setPanel').hidden = !c;
  if (!c) return;
  L.push(fact('Market', c.market_rank ? ord(c.market_rank) : '—', c.market_rank ? `largest of ${c.market_of} by TV homes (${c.tv_homes.toFixed(1)}M)` : 'not measured by Nielsen', 'context'));
  if (c.worth_rank) L.push(fact('Team worth', `$${c.worth.toFixed(c.worth % 1 ? 1 : 0)}B`, `${ord(c.worth_rank)} of 30, ${c.as_of.slice(0, 4)}`, 'context'));
  if (n != null) L.push(fact('Stars signed before', n, `top free agents from other teams, ${c.stars_from - 1} to ${c.stars_to}; the average team signed ${c.stars_average}`, 'context'));
  $('setTiles').innerHTML = L.join('');
}
function titles(s) {
  const best = Object.entries(s.title_chances || {}).filter(([y]) => +y <= playedTo()).sort((a, b) => b[1] - a[1])[0];
  $('titleNote').textContent = best && best[1] >= 0.01 ? `The best team was ${seasonOf(best[0])}, with a ${place(best[1])} chance of the title.` : 'No season with a real title chance.';
  if (!s.title_chances) $('titleNote').textContent = 'Title chances from 1979-80.';
  $('titleTiles').innerHTML = fact('Titles won', tw(s.titles_won), 'share of each title season', 'titles_won') + fact('Expected titles', tn(s.titles_expected), 'the same seasons, as the model rated them', 'titles_expected') +
    fact('Titles added', tt(s.titles_added), 'against an average GM: what he left and won, less what he took over and his luck in the draft', 'titles_added') + fact('While in charge', tt(s.titles_produced_above_average), 'above an average team, half as won, half as expected', 'titles_produced') +
    fact('Left behind', tn(s.titles_left), `${s.active ? 'projected' : 'half as it looked, half as it turned out'}, ten seasons`, 'titles_left') + fact('Inherited', tn(s.titles_inherited), 'half as it looked, half as it turned out, ten seasons', 'titles_left') +
    (s.titles_added_at_time == null ? '' : fact('With both rosters as projected', tt(s.titles_added_at_time), `inherited ${tn(s.titles_inherited_at_time)}, left ${tn(s.titles_left_at_time)}, as projected`, 'titles_at_time')) +
    (s.titles_added_turned_out == null ? '' : fact('As it turned out', tt(s.titles_added_turned_out), `inherited ${tn(s.titles_inherited_turned_out)}, left ${tn(s.titles_left_turned_out)}`, 'titles_turned_out'));
  const L = s.detail.luck || {};
  $('luck').innerHTML = fact('Playoff luck', tt(s.playoff_luck), 'titles won minus expected titles', 'playoff_luck') +
    (s.lottery_luck ? fact('Lottery', sgn(s.lottery_luck['0.05']), 'wins, from where his picks landed against his record', 'lottery') + fact('Obvious picks', sgn(s.pick_luck['0.05'] - s.lottery_luck['0.05']), 'wins, from picks any GM would have made', 'pick_luck') : fact('Lottery', sgn(L.lottery), 'wins, the team’s own pick against its odds', 'lottery')) +
    fact('Games missed', num(L.games_missed_value), 'wins lost while players were out', 'games_missed') + fact('Grade gap', sgn(L.grade_gap), 'wins, how his moves turned out less how they looked', 'grade_gap');
}
// one skill, a season, against every ranked job (IDX.spread; a file from before 2.0.0 has none, and shows the number alone)
function strip(xs, v) {
  if (!xs || xs.length < 20) return '<span></span>';
  const q = (p) => xs[Math.floor(p * (xs.length - 1))], lo = Math.min(q(0.02), 0), hi = Math.max(q(0.98), 0), x = (z) => (1 + 98 * Math.max(0, Math.min(1, (z - lo) / ((hi - lo) || 1)))).toFixed(2);
  const ln = (z, a, b, st) => `<line x1="${x(z)}" x2="${x(z)}" y1="${a}" y2="${b}" vector-effect="non-scaling-stroke" ${st}/>`;
  return `<svg viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true">${xs.map((z) => ln(z, 8, 24, 'stroke="#8A93A0" stroke-opacity=".42"')).join('')}${ln(0, 2, 30, 'stroke="#191B1F" stroke-opacity=".55" stroke-dasharray="2 2"')}${ln(v, 1, 31, `stroke="${v < 0 ? '#B48A3C' : '#22395A'}" stroke-width="6"`)}</svg>`;
}
function skills(s) {
  const d = s.detail;
  if (!d || !d.drafting) { $('skills').innerHTML = '<p class="cap">No graded decisions credited in this job.</p>'; return; }
  const n = Math.max(s.seasons, 0.5), X = IDX.spread || {};
  const rows = [
    ['Drafting', d.drafting.over_slot, `${d.drafting.picks} picks, against their slots`, 'drafting', 'drafting'],
    ['Second-round finds', d.drafting.second_round_finds, 'value found after pick 30', 'second_round', 'second_round'],
    ['Undrafted finds', d.undrafted_finds, 'undrafted signings that worked', 'undrafted', 'undrafted'],
    ['Trades', d.trades.turned_out, `${d.trades.n} trades; ${sgn(d.trades.at_time)} in all at the time`, 'trades_out', 'trades'],
    ['Free agency', d.free_agency.stars + d.free_agency.role, 'new signings', 'fa', 'fa'],
    ['Role players', d.role_players, 'two-ways, 10-days, second-rounders', 'role', 'role'],
    ['Development', d.development.value_over_projection, 'beating the projection; shared with the coach', 'development', 'development'],
    ['Holding young players', (d.holding || {}).turned_out, 'keeping one through a contract window', 'holding', 'holding'],
    ['Results under his coaches', s.end && s.end < '2002-07-01' ? null : d.coach_hiring, 'wins above talent, held close to zero for short stays; from 2002-03', 'coach', 'coach'],
    ['Re-signing and extensions', d.re_signing, 'may reflect the stars already there', 'resign', 'resign'],
  ].filter((r) => r[1] != null);
  const co = d.cost, cr = co ? [['Free agency against cost', co.fa, co.fa_at_time, co.fa_n, co.fa_pay, co.fa_biggest, 'cost_fa'], ['Re-signing and extensions against cost', co.resign, co.resign_at_time, co.resign_n, co.resign_pay, co.resign_biggest, 'cost_resign']].filter((r) => r[3]) : [];
  $('skills').innerHTML = rows.map((r) => `<div class="strip"><div><div class="name">${r[0]} ${info(r[3])}</div><div class="tag">${esc(r[2])}</div></div>${strip(X[r[4]], r[1] / n)}<div class="rv">${sgn(r[1] / n)}<div class="ts">${sgn(r[1])} in all</div></div></div>`).join('') +
    (cr.length ? `<h3 class="sh">Against what the deals cost, from 2005-06</h3>` + cr.map((r) => `<div class="lrow"><b class="rv" style="min-width:64px">${r[1] == null ? '—' : sgn(r[1])}</b><span><b>${r[0]}</b> ${info(r[6])}<span class="ts" style="display:block">${r[1] == null ? 'No deal has run out yet. ' : ''}${r[3]} deal${r[3] === 1 ? '' : 's'}, ${money(r[4])}; at signing ${sgn(r[2])}${r[5].length ? `. Biggest: ${r[5].map((x) => `${esc(x.player)} ${sgn(x.turned_out)}`).join(', ')}` : ''}.</span></span></div>`).join('') : '');
}

// ---------------------------------------------------------------- charts
const grid = '#E9E8E4', INK = '#191B1F', NAVY = '#22395A', PICKS = '#C2A263', NEG = '#B48A3C';
const clip = (t, n) => {        // never inside a name's brackets
  if (t.length <= n) return t;
  let c = t.slice(0, n - 1).replace(/[,\s]+\S*$/, '');
  if (c.lastIndexOf('(') > c.lastIndexOf(')')) c = c.slice(0, c.lastIndexOf('(')).trim();
  return `${c}…`;
};
function timeline(s) {
  const svg = $('port'), P = s.portfolio, W = Math.max(300, width(svg)), top = pinned(s), small = W < 600;
  if (!P || P.length < 2) { svg.innerHTML = ''; svg.setAttribute('height', 0); $('portLegend').innerHTML = '<span>Not enough history yet to draw.</span>'; return; }
  const E = titleShown(s), H = E.length ? 390 : 250, L = 48, R = 10, T = 30, B = 226;
  const t = (d) => Date.parse(d), a = t(P[0].date), z = Math.max(t(P[P.length - 1].date), E.length ? t(`${E[E.length - 1][0]}-06-30`) : 0), m = Math.max(...P.map((p) => p.value), 1) * 1.08;
  const x = (d) => L + (W - L - R) * (t(d) - a) / Math.max(1, z - a), y = (v) => B - v / m * (B - T);
  const area = (f, g) => 'M' + P.map((p) => `${x(p.date).toFixed(1)},${y(f(p)).toFixed(1)}`).join('L') + 'L' + P.slice().reverse().map((p) => `${x(p.date).toFixed(1)},${y(g(p)).toFixed(1)}`).join('L') + 'Z';
  const step = PPW() * ([5, 10, 25, 50, 100, 200].find((q) => m / PPW() / q <= 5) || 250);
  let h = '<defs><pattern id="pj" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="5" height="5" fill="#E9E8E4"/><rect width="2" height="5" fill="#7C8796"/></pattern></defs>';
  for (let v = 0; v < m; v += step) h += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${grid}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${num(v)}</text>`;
  h += `<path d="${area((p) => p.players, () => 0)}" fill="${NAVY}"/><path d="${area((p) => p.players + p.picks, (p) => p.players)}" fill="${PICKS}"/>`;
  if (E.length) {
    const M = Math.max(0.2, ...E.map((e) => e[1])), base = 366, bw = Math.max(4, Math.min(34, (W - L - R) / ((z - a) / 3.156e10) * 0.72)), big = E.reduce((p, q) => (q[1] > p[1] ? q : p));
    const every = Math.max(1, Math.ceil(E.length / ((W - L) / (small ? 34 : 58))));
    h += `<text class="k" x="${L}" y="264">Title chance</text><line x1="${L}" x2="${W - R}" y1="${base}" y2="${base}" stroke="#C9CBCE"/>`;
    E.forEach(([Y, q], i) => {
      const X = Math.max(L + bw / 2, Math.min(W - R - bw / 2, x(`${Y}-01-15`))), hh = Math.max(1.5, q / M * 78);
      h += `<rect x="${(X - bw / 2).toFixed(1)}" y="${base - hh}" width="${bw.toFixed(1)}" height="${hh}" rx="2" fill="${+Y > playedTo() ? 'url(#pj)' : q >= 0.1 ? NAVY : '#B9C0CA'}"/>`;
      if (i % every === 0) h += `<text x="${X}" y="${base + 18}" text-anchor="middle">${small || E.length > 12 ? `'${Y.slice(2)}` : seasonOf(Y)}</text>`;
      if (Y === big[0] && q >= 0.02) h += `<text class="k" x="${X}" y="${base - hh - 6}" text-anchor="middle">${place(q)}</text>`;
    });
  } else P.filter((_, i) => i % Math.ceil(P.length / 8) === 0).forEach((p) => { h += `<text x="${x(p.date)}" y="${B + 18}" text-anchor="middle">${yr(p.date)}</text>`; });
  h += P.map((p, i) => `<rect class="hit" x="${(x(p.date) - 7).toFixed(1)}" y="${T}" width="14" height="${B - T}" fill="transparent" data-p="${i}"/>`).join('');
  const at = (d) => P.reduce((r, p) => (p.date <= d ? p : r), P[0]).value;
  const pins = [];
  top.forEach((d, i) => {
    const X = Math.max(L + 12, Math.min(W - R - 12, x(d.date))); let Y = Math.max(14, y(at(d.date)) - 22);
    for (let k = 0; k < 8 && pins.some((q) => Math.hypot(q[0] - X, q[1] - Y) < 25); k++) Y = Y > 40 ? Y - 26 : Y + 26 * (k + 1);
    pins.push([X, Y]);
    h += `<g class="pinm" data-m="${i}" style="cursor:pointer"><line x1="${X}" x2="${X}" y1="${Y}" y2="${y(at(d.date))}" stroke="${INK}"/><circle cx="${X}" cy="${Y}" r="11.5" fill="${INK}" stroke="#fff" stroke-width="2"/><text x="${X}" y="${Y + 4}" text-anchor="middle" style="fill:#fff;font-weight:600">${i + 1}</text></g>`;
  });
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('height', H); svg.innerHTML = h;
  const tp = $('tip'), put = (X, html) => { tp.innerHTML = html; tp.hidden = false; tp.style.left = Math.max(0, Math.min(W - 250, X + 12)) + 'px'; tp.style.top = '40px'; };
  const pt = (r) => { const p = P[+r.dataset.p]; put(x(p.date), `<b>${p.date}</b><br>${num(p.value)} wins in all: players ${num(p.players)}, picks ${num(p.picks)}<br><span class="ts">${p.top.map(esc).join(', ')}</span>`); };
  const mv = (r) => { const d = top[+r.dataset.m]; put(x(d.date), `<b>${esc(d.date)}</b><br>${esc(clip(d.label, 160))}<br><span class="ts">To his score: ${both(d.points, d.titles)}</span>`); };
  svg.querySelectorAll('.hit').forEach((r) => { r.addEventListener('mouseenter', () => pt(r)); r.addEventListener('click', (e) => { e.stopPropagation(); pt(r); }); });
  svg.querySelectorAll('.pinm').forEach((r) => { r.addEventListener('mouseenter', () => mv(r)); r.addEventListener('click', (e) => { e.stopPropagation(); mv(r); }); });
  svg.onmouseleave = () => { tp.hidden = true; };
  $('portLegend').innerHTML = `<span><i style="--c:${NAVY}"></i>Players</span><span><i style="--c:${PICKS}"></i>Draft picks</span>${E.some((e) => +e[0] > playedTo()) ? '<span><i class="pj"></i>This season, projected</span>' : ''}`;
}
// names beside the points that matter, each where it covers no dot and no other name
function labels(L, W, H, D) {
  const box = []; let h = '';
  for (const [x, y, n] of L) {
    const w = n.length * 6.6;
    const at = [[10, 4], [-10 - w, 4], [-w / 2, -12], [-w / 2, 21], [8, -9], [8, 17], [-8 - w, -9], [-8 - w, 17], [10, -22], [10, 30], [-10 - w, -22], [-10 - w, 30]]
      .map(([a, b]) => [x + a, y + b]).filter(([X, Y]) => X > 0 && X + w < W && Y > 26 && Y < H - 18);
    const hits = ([X, Y]) => D.filter((d) => d[0] > X - 6 && d[0] < X + w + 6 && d[1] > Y - 17 && d[1] < Y + 7 && !(d[0] === x && d[1] === y)).length;
    const free = at.filter(([X, Y]) => !box.some((b) => X < b[1] + 6 && X + w > b[0] - 6 && Math.abs(b[2] - Y) < 15)).map((q) => [hits(q), q]);
    const best = free.find((f) => !f[0]) || free.sort((a, b) => a[0] - b[0])[0];
    if (!best || best[0] > 2) continue;                          // no room: the dot still says who it is
    const [X, Y] = best[1];
    box.push([X, X + w, Y]); h += `<text class="k halo" x="${X.toFixed(1)}" y="${Y.toFixed(1)}" pointer-events="none">${esc(n)}</text>`;
  }
  return h;
}
function dots(id, P, W) {      // a tap or a hover on a dot says what it is
  const svg = $(id), tp = document.querySelector(`.tip[data-for="${id}"]`);
  const on = (c) => { const p = P[+c.dataset.d]; tp.innerHTML = p.tip; tp.hidden = false; tp.style.left = Math.max(0, Math.min(W - 250, +c.getAttribute('cx') + 12)) + 'px'; tp.style.top = Math.max(0, +c.getAttribute('cy') + 14) + 'px'; };
  svg.querySelectorAll('.dot').forEach((c) => { c.addEventListener('mouseenter', () => on(c)); c.addEventListener('mouseleave', () => { tp.hidden = true; }); c.addEventListener('click', (e) => { e.stopPropagation(); on(c); }); });
}
// two grades against each other. Most trades are small and a few are huge, so distance from the middle is a square root
// (said in the note above each chart), with lines at round numbers
function scatter(id, P, labs, unit = '') {
  const svg = $(id), W = Math.max(300, width(svg)), H = +svg.getAttribute('height'), mx = Math.max(...P.map((p) => Math.abs(p.a)), 1) * 1.12, my = Math.max(...P.map((p) => Math.abs(p.o)), 1) * 1.12;
  const root = (v, m) => Math.sign(v) * Math.sqrt(Math.abs(v) / m), x = (v) => W / 2 + root(v, mx) * (W / 2 - 14), y = (v) => H / 2 - root(v, my) * (H / 2 - 30);
  const steps = (m) => { const all = [0.5, 1, 2, 5, 10, 25, 50, 100, 250].map((q) => q * PPW()).filter((q) => q < m * 0.9), out = []; for (const q of all.reverse()) if (!out.length || q <= out[out.length - 1] / 4) out.push(q); return out.slice(0, W < 600 ? 2 : 3); };
  let h = '';
  steps(mx).forEach((q) => [q, -q].forEach((v) => { h += `<line x1="${x(v).toFixed(1)}" x2="${x(v).toFixed(1)}" y1="22" y2="${H - 34}" stroke="${grid}"/><text x="${x(v).toFixed(1)}" y="${H - 21}" text-anchor="middle">${sgn(v)}</text>`; }));
  steps(my).forEach((q) => [q, -q].forEach((v) => { h += `<line x1="0" x2="${W}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="${grid}"/><text class="halo" x="2" y="${(y(v) - 4).toFixed(1)}">${sgn(v)}</text>`; }));
  h += `<line x1="0" x2="${W}" y1="${H / 2}" y2="${H / 2}" stroke="#8A93A0"/><line x1="${W / 2}" x2="${W / 2}" y1="20" y2="${H - 34}" stroke="#8A93A0"/>`;
  [[W - 2, 13, 'end', 'Looked good, worked'], [2, 13, 'start', 'Looked bad, worked'], [2, H - 4, 'start', 'Looked bad, was bad'], [W - 2, H - 4, 'end', 'Looked good, went wrong']].forEach((q) => { h += `<text class="k" x="${q[0]}" y="${q[1]}" text-anchor="${q[2]}">${q[3]}</text>`; });
  P.forEach((p, i) => { p.tip = `${p.t}<br><span class="ts">At the time ${sgn(p.a)}, turned out ${sgn(p.o)}${unit}</span>`; h += `<circle class="dot" cx="${x(p.a).toFixed(1)}" cy="${y(p.o).toFixed(1)}" r="${p.dim ? 5 : 6}" fill="${p.dim ? '#B9C0CA' : p.o < 0 ? NEG : NAVY}" fill-opacity=".9" stroke="#fff" stroke-width="1.5" data-d="${i}"/>`; });
  h += labels(labs.map((p) => [x(p.a), y(p.o), p.n]), W, H - 16, P.map((p) => [x(p.a), y(p.o)]));
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.innerHTML = h; dots(id, P, W);
}

// ---------------------------------------------------------------- the tabs
const slotOf = (d) => +(d.label.match(/ at No\. (\d+)/) || [])[1];
const pickName = (d) => d.label.replace(/^Drafted /, '').replace(/ at No\. \d+.*/, '');
const picksOf = (s) => inSpell(s).filter((d) => d.type === 'draft' && slotOf(d));
function draftTab(s) {
  const D = picksOf(s), J = D.filter((d) => d.turned_out != null), dr = s.detail.drafting || {}, good = J.filter((d) => d.turned_out > 0).length;
  $('draftLead').textContent = !D.length ? 'No draft picks credited in this job.' : `${D.length} pick${D.length === 1 ? '' : 's'}. ${J.length ? `${good} of the ${J.length} that can be judged beat what the slot usually produces, ${sgn(J.reduce((a, d) => a + d.turned_out * d.weight, 0))} wins in all.` : 'None can be judged yet.'}${dr.over_field == null ? '' : ` Against the next five players on the board, ${sgn(dr.over_field)}.`}`;
  $('draftChart').hidden = J.length < 2;
  const by = J.slice().sort((a, b) => b.turned_out - a.turned_out), row = (d) => `<div class="mv yr"><span class="y">${yr(d.date)}</span><div><b>${d.player_id ? pl(d.player_id, pickName(d)) : esc(pickName(d))}</b><span class="ts">No. ${slotOf(d)}. At the time: ${d.at_time == null ? 'no board' : sgn(d.at_time)}</span></div><b class="v ${sgcls(d.turned_out)}">${sgn(d.turned_out)}</b></div>`;
  $('pickLists').parentNode.hidden = !J.length;
  $('pickLists').innerHTML = `<div><h3 class="sh">Best picks</h3>${by.filter((d) => d.turned_out > 0).slice(0, 6).map(row).join('') || '<p class="cap">None yet.</p>'}</div><div><h3 class="sh">Costliest picks</h3>${by.filter((d) => d.turned_out < 0).slice(-6).reverse().map(row).join('') || '<p class="cap">None yet.</p>'}</div>`;
  const pass = dr.passed_on || [];
  $('passedPanel').hidden = !pass.length;
  $('passed').innerHTML = pass.map((x) => `<div class="mv yr"><span class="y">${x.year}</span><div>Took <b>${esc(x.took)}</b> at ${x.slot}. <b>${esc(x.passed_on)}</b> went ${ord(x.their_slot)}.</div><b class="v neg">−${num(x.by)}</b></div>`).join('');
  const st = draftStyle(s.detail.draft_style);
  $('dstylePanel').hidden = !st; $('dstyle').innerHTML = st ? `<p class="cap">${st}</p>` : '';
}
function draftChart(s) {
  const D = picksOf(s).filter((d) => d.turned_out != null);
  if (D.length < 2) return;
  const svg = $('dc'), W = Math.max(300, width(svg)), H = 360, L = 50, hi = Math.max(...D.map((d) => d.turned_out), 100) * 1.1, lo = Math.min(...D.map((d) => d.turned_out), -100) * 1.15, m = (hi - lo) / 2, x = (q) => L + 8 + (W - L - 20) * (q - 1) / 59, y = (v) => 24 + (hi - v) / (hi - lo) * (H - 64), small = W < 600;
  const step = PPW() * ([5, 10, 25, 50, 100].find((q) => m / PPW() / q <= 3) || 150); let h = '';
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) h += `<line x1="${L}" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="${v ? grid : '#8A93A0'}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v ? sgn(v) : 'slot'}</text>`;
  [1, 10, 20, 30, 40, 50, 60].forEach((q) => { h += `<text x="${x(q)}" y="${H - 8}" text-anchor="middle">${q === 1 ? 'Pick 1' : q}</text>`; });
  const P = D.map((d) => ({ tip: `<b>${esc(pickName(d))}</b>, No. ${slotOf(d)} in ${yr(d.date)}<br><span class="ts">${sgn(d.turned_out)} against the slot${d.turned_out_field == null ? '' : `, ${sgn(d.turned_out_field)} against the next five`}</span>` }));
  D.forEach((d, i) => { h += `<circle class="dot" cx="${x(Math.min(60, slotOf(d))).toFixed(1)}" cy="${y(d.turned_out).toFixed(1)}" r="6.5" fill="${d.turned_out < 0 ? NEG : NAVY}" fill-opacity=".9" stroke="#fff" stroke-width="1.5" data-d="${i}"/>`; });
  const by = D.slice().sort((a, b) => b.turned_out - a.turned_out), lab = [...new Set([...by.slice(0, small ? 3 : 6), ...by.slice(small ? -2 : -3)])];
  h += labels(lab.map((d) => [x(Math.min(60, slotOf(d))), y(d.turned_out), pickName(d)]), W, H, D.map((d) => [x(Math.min(60, slotOf(d))), y(d.turned_out)]));
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.innerHTML = h; dots('dc', P, W);
}
const tradesOf = (s) => inSpell(s).filter((d) => d.type === 'trade' || d.type === 'sign-and-trade');
// championships won with a player the move brought in: a fact beside the grade
const wonWith = (d) => {
  const by = new Map();                       // seasons grouped by who was there
  for (const [y, names] of d.won || []) { const n = names.join(' and '); by.set(n, [...(by.get(n) || []), y]); }
  const t = [...by].map(([n, ys], i) => `${ys.length === 1 ? `${i ? 'the' : 'Won the'} ${ys[0]} title` : `${i ? 'the' : 'Won the'} ${ys.slice(0, -1).join(', ')} and ${ys[ys.length - 1]} titles`} with ${esc(n)}`);
  return t.length ? `<span class="champ">${t.join('; ')}</span>` : '';
};
const tradeName = (l) => { const m = l.match(/^Traded (.*?) for (.*)$/); if (!m) return clip(l, 26); const f = (q) => q.split(', ')[0].replace(/ \(.*/, ''); return clip(`${f(m[1])} for ${f(m[2])}`, 38); };
function tradeTab(s) {
  const D = tradesOf(s).filter((d) => d.at_time != null && d.turned_out != null), all = tradesOf(s).length, d = s.detail.trades || {}, by = D.slice().sort((a, b) => b.turned_out - a.turned_out);
  $('tradeLead').textContent = !all ? 'No trades credited in this job.' : `${all} trade${all === 1 ? '' : 's'}${D.length ? `, ${D.length} with both grades. ${D.filter((q) => q.at_time > 0).length} looked good on the day; ${D.filter((q) => q.turned_out > 0).length} came out ahead.` : ', none with both grades.'}`;
  $('tradeChart').hidden = D.length < 3;
  const row = (q) => `<div class="mv yr"><span class="y">${yr(q.date)}</span><div>${esc(clip(q.label.replace(/^Traded /, ''), 170))}<span class="ts">At the time: ${sgn(q.at_time)}${Math.abs(q.titles_turned_out || 0) >= 0.1 ? `. Titles: ${td3(q.titles_turned_out)}` : ''}${q.after_pay == null ? '' : `<br>After pay, while the contracts ran: ${q.after_pay_at_time == null ? '' : `${sgn(q.after_pay_at_time)} at the time, `}${sgn(q.after_pay)} as it turned out`}</span>${wonWith(q)}</div><b class="v ${sgcls(q.turned_out)}">${sgn(q.turned_out)}</b></div>`;
  const P = tradesOf(s).filter((q) => q.after_pay != null), add = (k) => P.reduce((a, q) => a + (q[k] || 0) * q.weight, 0);
  $('payTiles').innerHTML = P.length ? fact('After pay, at the time', sgn(add('after_pay_at_time')), `${P.length} of ${all} trades, from July 2005`, 'after_pay') + fact('After pay, turned out', sgn(add('after_pay')), 'value beyond what the salaries would have bought', 'after_pay') : '';
  $('tradeLists').innerHTML = `<div><h3 class="sh">Paid off</h3>${by.filter((q) => q.turned_out > 0).slice(0, 5).map(row).join('') || '<p class="cap">None yet.</p>'}</div><div><h3 class="sh">Cost the team</h3>${by.filter((q) => q.turned_out < 0).slice(-5).reverse().map(row).join('') || '<p class="cap">None yet.</p>'}</div>`;
  const w = d.by_window || {}, b = d.buying_vs_selling || {};
  $('windows').innerHTML = d.n ? `<p class="cap" style="margin-top:18px"><b>By time of year</b> ${info('windows')} deadline ${sgn(w.deadline)}, offseason ${sgn(w.offseason)}, the rest of the season ${sgn(w.other)}. Buying ${sgn(b.buying)}, selling ${sgn(b.selling)}.${d.best_partner ? ` Best against ${esc(team(d.best_partner[0]))} (${sgn(d.best_partner[1])}), worst against ${esc(team(d.worst_partner[0]))} (${sgn(d.worst_partner[1])}).` : ''}</p>` : '';
}
function tradeChart(s) {
  const D = tradesOf(s).filter((d) => d.at_time != null && d.turned_out != null);
  if (D.length < 3) return;
  const P = D.map((d) => ({ a: d.at_time, o: d.turned_out, n: tradeName(d.label), t: `<b>${yr(d.date)}</b> ${esc(clip(d.label, 190))}` })).sort((a, b) => b.o - a.o);
  scatter('ts', P, width($('ts')) < 600 ? [P[0], P[P.length - 1]] : [...new Set([...P.slice(0, 3), ...P.slice(-3)])]);
}
const MIX = [['drafted', 'Drafted', '#22395A'], ['trade', 'Traded for', '#5F7FA8'], ['signed', 'Signed', '#A9BBD3'], ['picks', 'Future picks', '#C2A263'], ['other', 'Other', '#D3D1CB']];
const HOW = { drafted: 'Drafted', trade: 'By trade', signed: 'Signed', other: 'Already there when the record starts' };
// a pick in words: "2027 first, from Denver", "2007 first, own: became Kevin Durant (No. 2)"; any note on it kept as written
function clean(l, mine) {
  const t = l.replace(/ \(not yet conveyed\)/g, '').replace('round-1 pick', 'first').replace('round-2 pick', 'second');
  const m = t.match(/^(\d{4} (?:first|second))(?: \(([A-Z]{3}) own\))?(?: -> (.+?) \(#(\d+), [A-Z]{3}\))?(?: \[(.*)\])?$/);
  if (!m) return t;
  const note = (m[5] || '').split('; ').filter((n) => n && n !== `${m[2]} own`).join('; ');
  return m[1] + (m[2] ? (mine.includes(code3(m[2])) ? ', own' : `, from ${team(m[2])}`) : '') + (m[3] ? `: became ${m[3]} (No. ${m[4]})` : '') + (note ? ` (${note})` : '');
}
function roster(s) {
  const mine = [s.team, ...String(s.team_era || '').split(/[^A-Z]+/)].filter(Boolean).map(code3);
  // the day each list is valued: when charge of the team changed hands (an undated handover: the day the successor took sole charge)
  const onDay = (x) => !x ? 'Nothing changed hands.' : `Valued on ${x.date}${x.share < 0.999 ? `, ${Math.round(x.share * 100)}% of it credited here` : ''}${(x.others || []).map((o) => ` (and ${Math.round(o[1] * 100)}% on ${o[0]})`).join('')}, ten seasons ahead. The 20 most valuable.`;
  const years = (a) => (a.years_of_control == null ? '' : `${a.years_of_control} year${a.years_of_control === 1 ? '' : 's'} left`);
  const col = (a) => (MIX.find((m) => m[0] === (a.kind === 'pick' ? 'picks' : a.how || 'other')) || [])[2];
  const lst = (rows) => { const m = Math.max(...rows.map((a) => a.value), 1); return rows.length ? rows.map((a) => `<div class="as"><span>${a.player_id ? pl(a.player_id, a.label) : esc(clean(a.label, mine))}<span class="ts">${[a.how ? `${HOW[a.how]}, ${yr(a.since)}` : '', years(a)].filter(Boolean).join(' · ')}</span></span><i class="b" style="width:${Math.max(0, a.value) / m * 100}%;${a.how || a.kind === 'pick' ? `--c:${col(a)}` : ''}"></i><b class="rv">${num(a.value)}</b></div>`).join('') : '<p class="cap">Nothing of value on the books.</p>'; };
  $('builtH').textContent = s.active ? 'How this roster was built' : 'What was left behind';
  $('leftDay').textContent = s.active ? 'Players and picks on the books today, ten seasons ahead. The 20 most valuable are listed.' : onDay(s.lists_on.left);
  const mix = MIX.map((m) => [...m, (s.built || {})[m[0]] || 0]).filter((m) => m[3] > 0), tot = mix.reduce((a, m) => a + m[3], 0);
  $('mix').hidden = $('mixKey').hidden = $('builtLead').hidden = !tot;
  if (tot) {
    const top = mix.slice().sort((a, b) => b[3] - a[3])[0];
    $('builtLead').textContent = `${Math.round(100 * top[3] / tot)}% of the value ${s.active ? 'on the books' : 'left behind'} ${{ drafted: 'was drafted', trade: 'came by trade', signed: 'was signed', picks: s.active ? 'is in future picks' : 'was in future picks', other: 'was there before the record starts' }[top[0]]}.${s.roster_built == null ? '' : ` ${Math.round(100 * s.roster_built)}% of this season's minutes have gone to players who arrived under ${last(CUR.name)}.`}`;
    $('mix').innerHTML = mix.map((m) => `<i style="flex:${m[3]};--c:${m[2]}"></i>`).join('');
    $('mixKey').innerHTML = mix.map((m) => `<span><i style="--c:${m[2]}"></i>${m[1]} <b>${Math.round(100 * m[3] / tot)}%</b></span>`).join('');
  }
  $('left').innerHTML = lst(s.left_list);
  $('inhDay').textContent = onDay(s.lists_on.inherited);
  $('inh').innerHTML = (s.active ? '<p class="cap">What each player and pick has produced since that day, plus what is still projected. A player he was handed who became a star counts against him in full, not as his own find.</p>' : '') + lst(s.inherited_list);
  $('activePanel').hidden = !(s.active && s.cap_outlook && s.cap_outlook.length);
  $('capOut').innerHTML = s.active ? outlook(s.cap_outlook) : ''; if ($('billT')) cards('billT');
  ledger(s);
  const cm = capMan(s.cap_management, s.tax_line) + taxLine(s.tax_line);
  $('capPanel').hidden = s.value_per_dollar == null && !cm;
  $('capTiles').innerHTML = s.value_per_dollar == null ? '' : fact('Value for money', vpd(s.value_per_dollar), 'wins for each $10M of payroll', 'value_per_dollar') + fact('Payroll', money(s.payroll_per_season), 'a season, by share of the job', 'cap_management') +
    fact('Tax paid', money(s.tax_paid), 'by share of the job', 'tax_line') + fact('Dead money', money(s.dead_money), 'on the cap, by share of the job', 'cap_management');
  $('capman').innerHTML = cm;
}
// every first and second of the next seven drafts the team holds, has sent away or has lost, and the swaps (pickledger.py)
const RD = { 1: ['first', 'firsts'], 2: ['second', 'seconds'] };
const codes = (t) => t.replace(/\b[A-Z]{3}\b/g, (c) => TEAM[c] || c);
const capt = (t) => (t ? cap1(t) : '');
function pickRow(r, m, mine) {
  const who = r.team, [one, many] = RD[r.round], T = (c) => esc(team(c)), when = r.date ? mon(r.date) : '', had = r.kind === 'own' || r.kind === 'from';
  const name = { own: 'Own', from: T(who), owed: `Sent to ${T(who)}`, taken: who === mine ? 'Taken by the league' : `${T(who)}, taken by the league`, swap: `Right to swap with ${T(who)}`, 'swap against': `${T(who)} can swap` }[r.kind];
  const deal = r.deal && r.deal.length ? listed([...r.deal, ...(r.more ? [`${r.more} more`] : [])]) : '', got = r.kind === 'from' || r.kind === 'swap' || r.kind === 'own';
  const how = r.kind === 'taken' ? when : !r.date ? (r.kind === 'owed' ? 'No trade on file says how it left' : '') : r.kind === 'own' ? `Back since ${when}` : `${when}${deal ? `, for ${deal}` : ''}`;
  const pt = (d) => `${+d.slice(8, 10)} ${mon(d)}`.replace(/^(\d+) (\w+) /, '$2 $1, ');
  const more = [
    (r.terms || []).length ? `<p><b>Terms.</b> ${r.terms.length > 1 || !(r.lines || []).length ? `${esc(capt(codes(r.terms.join('; '))))}.` : ''}${(r.lines || []).length ? ` The trade line${r.lines.length > 1 ? 's say' : ' says'}: ${r.lines.map((x) => `“${esc(x[1])}” (${mon(x[0])})`).join('; ')}.` : ''}</p>` : had || r.kind === 'owed' ? (r.path && r.path.length ? '<p><b>Terms.</b> The trade line gives none, which is not a promise that there are none.</p>' : '') : '',
    r.kind === 'taken' ? `<p>${esc(cap1(r.why))}. <a href="${esc(r.source)}" rel="noopener">Source</a></p>` : '',
    (r.path || []).length ? `<p><b>How it moved.</b> ${r.path.map((x) => `${pt(x[0])}: ${T(x[1])} to ${T(x[2])}`).join('. ')}.${deal ? ` ${T(mine)} ${got ? 'sent' : 'got'} ${esc(deal)} in that deal.` : ''}</p>` : '',
    /^swap/.test(r.kind) ? `<p>${r.kind === 'swap' ? T(mine) : T(who)} can trade ${one}-round picks with ${r.kind === 'swap' ? T(who) : T(mine)} in ${r.year} if it wants the other one.${r.value == null ? ' Its terms are not clear, so it is worth nothing here.' : ` Worth ${num(Math.abs(r.value))} wins to ${r.kind === 'swap' ? T(mine) : T(who)}: what the better pick is expected to bring over its own.`}</p>` : '',
    r.sure === false ? `<p>The source does not say whose pick this is. It is counted as ${T(r.kind === 'owed' ? mine : who)}’s, the first team to send it.</p>` : '',
    r.value == null && (had || r.kind === 'owed') ? '<p>The model has no value for this pick yet.</p>' : '',
    r.tx && r.kind !== 'own' ? `<p><a class="gl" href="#web=${mine}&t=${encodeURIComponent(r.tx.slice(3))}">See the trade</a></p>` : ''].filter(Boolean).join('');
  const line = `${mark({ team: who, team_name: NOW_NAME[code3(who)] })}<span class="pw"><b>${name}</b>${(r.terms || []).length ? `<span class="pt">${esc(capt(codes(r.terms[0])))}</span>` : ''}${how ? `<span class="ts">${esc(clip(how, 74))}</span>` : ''}</span>` +
    `<i class="b${r.kind === 'owed' || r.kind === 'swap against' ? ' out' : ''}" style="width:${r.value == null ? 0 : Math.max(2, Math.abs(r.value) / m * 100)}%"></i><b class="rv">${r.value == null ? '' : num(r.value)}</b>`;
  return more ? `<details class="pk ${r.kind.replace(' ', '-')}"><summary>${line}</summary><div class="pd">${more}</div></details>` : `<div class="pk"><div class="ps">${line}</div></div>`;
}
function ledger(s) {
  const P = s.active && s.pick_ledger, mine = code3(s.team);
  $('picksPanel').hidden = !P;
  if (!P) return;
  const of = (k, r) => P.rows.filter((x) => k.includes(x.kind) && x.round === r).length, held = ['own', 'from'], n = (k, w) => `${k || 'no'} ${w[k === 1 ? 0 : 1]}`, years = [...new Set(P.rows.map((r) => r.year))];
  const away = ['owed', 'taken'], a1 = P.rows.filter((r) => away.includes(r.kind) && r.round === 1 && (r.kind === 'owed' || r.team === mine)).length, a2 = of(['owed'], 2);
  $('pickLead').textContent = `On the books for the next seven drafts: ${n(of(held, 1), RD[1])} and ${n(of(held, 2), RD[2])}, worth ${num(P.held)} wins, ${ord(P.rank)} of ${P.of} teams. Of its own seven of each, ${n(7 - a1, RD[1])} and ${n(7 - a2, RD[2])} are left.`;
  $('picks').innerHTML = [1, 2].map((q) => { const R = P.rows.filter((r) => r.round === q), m = Math.max(...R.map((r) => r.value || 0), 1);
    return `<div data-r="${q}"><h3 class="sh">${cap1(RD[q][1])}</h3>${years.map((y) => { const Y = R.filter((r) => r.year === y); return Y.length ? `<div class="yrs"><h4>${y}</h4><div>${Y.map((r) => pickRow(r, m, mine)).join('')}</div></div>` : ''; }).join('')}</div>`; }).join('');
  pickRound(pressed('pickSeg'));
}
const pickRound = (v) => { $('picks').dataset.show = v; };
function styleTab(s) {
  const M = IDX.meta.habits, H = s.habits, st = s.detail.style;
  $('habitNote').textContent = !M ? 'Arrives with the next refresh of the data.' : `How much, not how well. Each is a number a season, set against what the league did in the same seasons. Percentiles are against ${M.spells} GM jobs of two or more finished seasons since 1979-80, through ${M.through}.`;
  $('habits').innerHTML = !M ? '' : !H ? '<p class="cap">Needs two finished seasons in charge.</p>' : Object.entries(M.kinds).map(([k, l]) => { const h = H[k]; return `<div class="row"><div><div class="name">${esc(l)}</div><div class="tag">CONTEXT · league ${h.league.toFixed(1)} a season</div></div><div class="track"><div class="fill" style="width:${Math.max(h.pct, 1)}%;background:#7C8796"></div><span class="pnum${h.pct < 24 ? ' out' : ''}" style="${h.pct < 24 ? `left:calc(${Math.max(h.pct, 1)}% + 8px)` : `right:calc(${100 - h.pct}% + 9px)`}">${ord(h.pct)}</span></div><div class="rv">${h.rate.toFixed(1)}<div class="ts">a season</div></div></div>`; }).join('');
  const hold = (s.detail.holding || {}).biggest || [];
  $('styleNote').innerHTML = `${st ? `<b>Pace</b> ${info('style')} ${st.decisions_per_season} decisions of every kind a season${st.age_acquired ? `; players acquired by trade averaged ${st.age_acquired} years old` : ''}. ` : ''}${hold.length ? `<br><b>Young players held</b> ${info('holding')} ${hold.map((x) => `${esc(x.player)} ${sgn(x.turned_out)}`).join(', ')}.` : ''}<br><b>Style belongs to the job more than the person.</b> Among GMs who ran two or more teams, none of these habits carried over reliably to the next job.`;
}
// the luxury tax and the aprons, in taxline.py's own sentences, and the moves that changed a bill most
function taxLine(t) {
  if (!t) return '';
  const mv = (m) => `<tr><td>${esc(m.date)}</td><td class="dl">${esc(clip(m.label, 140))}</td><td>${m.season}</td><td>${m.tax > 0 ? '+' : '−'}${money(Math.abs(m.tax))}</td><td>${[m.low, m.high].map((v) => (v < 0 ? '−' : '+') + money(Math.abs(v))).join(' to ')}</td></tr>`;
  return `<p class="cap"><b>Luxury tax and aprons</b> ${info('tax_line')} ${t.text.map(esc).join(' ')}</p>` + (!t.moves.length ? '' :
    `<p class="sub">Moves that changed a tax bill most ${info('move_tax')}</p><div class="scroll"><table class="t cards"><tr><th>Date</th><th>Move</th><th>Bill</th><th>Tax it added</th><th>Range</th></tr>${t.moves.map(mv).join('')}</table></div>`);
}
function capMan(c, t) {
  if (!c) return '';
  const n = (x) => (Math.round(x * 10) / 10).toString();
  const span = c.seasons.length > 1 ? `${c.seasons[0]} to ${c.seasons[c.seasons.length - 1]}` : c.seasons[0];
  return `<p class="cap"><b>Cap management</b> ${info('cap_management')} ${span}, ${c.seasons.length} season${c.seasons.length === 1 ? '' : 's'} with every salary on file (${n(c.share_seasons)} by his share): ` +
    (t ? '' : `over the tax in ${n(c.seasons_over_tax)}, over the first apron in ${n(c.seasons_over_first_apron)}, over the second in ${n(c.seasons_over_second_apron)}; ` +
      `luxury tax ${money(c.tax_paid)}${c.tax_per_point != null ? ` (${money(c.tax_per_point)} for each point his teams were above average)` : ''}; `) +
    `dead money created ${money(c.dead_money_created)}; cap space left unused ${money(c.unused_cap_space_per_season)} a season.</p>`;
}
function outlook(rows) {
  if (!rows || !rows.length) return '';
  // a salary still to come: the figures are what is on file, marked "at least", and the mark opens to whose it is
  const why = (r) => r.missing.map((m) => `${m.player}: ${m.short || 'salary not yet reported'}.`).join(' ');
  const part = (r, k) => (r.incomplete && r.partial.includes(k) ? tip(why(r), `<i class="ring"></i>${r[k] ? `at least ${money(r[k])}` : 'not yet reported'}`, 'wait') : money(r[k]));
  const cell = (r) => r.incomplete ? tip(why(r), `<i class="ring"></i>${esc(r.status || 'not settled yet')}`, 'wait') : r.lines.status === 'not set yet' ? '<span class="na">lines not set yet</span>' : `${esc(r.status || '')}${r.cap_space ? `, ${money(r.cap_space)} of space` : ''}${r.over_tax_by ? `, ${money(r.over_tax_by)} over the tax` : ''}`;
  return `<p class="sub">Commitments on file, this season and the next two ${info('cap')}</p><div class="scroll"><table class="t bill cards" id="billT"><tr><th>Season</th><th>Committed</th><th>Dead money</th><th>Options</th><th>Cap</th><th>Where that stands</th><th>With options</th></tr>` +
    rows.map((r) => `<tr><td>${r.season}</td><td>${part(r, 'committed')}</td><td>${part(r, 'dead_money')}</td><td>${money(r.player_options + r.team_options + (r.mutual_options || 0))}</td>` +
      `<td>${r.lines.cap ? money(r.lines.cap) + (r.lines.status === 'projected' ? ' <span class="ts">projected</span>' : '') : '—'}</td><td>${cell(r)}</td><td>${r.incomplete ? tip(why(r), `<i class="ring"></i>${esc(r.status_with_options || 'not settled yet')}`, 'wait') : esc(r.status_with_options || '—')}</td></tr>`).join('') +
    `</table></div><p class="cap">${esc(rows[0].note[0].toUpperCase() + rows[0].note.slice(1))}.${rows.filter((r) => r.lines.status === 'projected').map((r) => ` ${r.season} lines are projected: ${esc(r.lines.basis)} (reported ${r.lines.reported}).`).join('')}</p>`;
}
function draftStyle(ds) {
  if (!ds) return '';
  const c = (k, x) => `${k} ${x.n}${x.n ? ` (${sgn(x.value_over_slot)} over the slot on average, ${x.minutes_per_season_for_team == null ? 'no minutes yet' : whole(x.minutes_per_season_for_team) + ' minutes a season for his team'})` : ''}`;
  return `Off the consensus board ${info('deviation')} on ${Math.round(100 * ds.deviation_rate)}% of ${ds.board_picks} board picks` +
    (ds.deviations ? `, ${ds.mean_reach > 0 ? 'reaching' : 'falling'} ${Math.abs(ds.mean_reach)} board places on average; those picks${ds.hit_rate == null ? ': too early to say how they did' : ` beat the average of the next five on the board ${Math.round(100 * ds.hit_rate)}% of the time, ${sgn(ds.deviation_value)} in all`}` : '') +
    `. ${info('fit')} Talent and fit, ${esc(ds.fit_label)}: ${c('talent picks', ds.talent)}; ${c('fit picks', ds.fit)}; ${c('other passes', ds.other)}.`;
}
// ---- what became of a move: each thing he got, followed until it left the team, and what came back for it
const mon = (d) => `${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+d.slice(5, 7) - 1]} ${d.slice(0, 4)}`;
const kidsOf = (n) => (n.trade && n.trade.got) || [];
const all = (n) => [n, ...kidsOf(n).flatMap(all)];
const best = (n) => Math.max(...all(n).map((x) => Math.abs(x.points || 0) + (x.here ? 1 : 0)));
const small = (n) => best(n) < 20 && !all(n).some((x) => x.here);     // under 20 points anywhere down the line, and nothing left of it
const inOrder = (L) => L.slice().sort((a, b) => best(b) - best(a));
const plain = (n) => (n.follow != null ? follow(n.follow, n.name) : n.player_id ? pl(n.player_id, n.name) : esc(n.name));
const listed = (L) => (L.length > 1 ? `${L.slice(0, -1).join(', ')} and ${L[L.length - 1]}` : L[0] || '');
let WHO = '';      // on a GM's card, the team he ran
function piece(n, end) {
  const t = n.trade, y0 = n.from.slice(0, 4), y1 = (n.to || '').slice(0, 4);
  const when = n.here ? `since ${y0}` : !y1 || y1 === y0 ? y0 : `${y0} to ${y1}`;
  const how = n.here ? `<b class="here">${n.kind === 'player' ? 'still on the team' : 'still owned'}</b>` : t ? (kidsOf(n).length ? '' : `traded to ${esc(t.to)}${t.told ? ', in a trade shown on this page' : ''}${t.more || ''}`) : esc(n.fate || '');
  const sub = [n.via ? `from the ${esc(n.via).replace(/^(the )?/, '')}` : '', when, how].filter(Boolean).join(' · ');
  return `<li><div class="pc"><div><span class="pn">${plain(n)}</span><span class="ts">${sub}</span></div>${n.kind === 'player' && sgn(n.points) !== '0' ? `<b class="v ${sgcls(n.points)}">${sgn(n.points)}${n.who || WHO ? `<i>for the ${esc(n.who || WHO)}</i>` : ''}</b>` : ''}</div>${kidsOf(n).length ? step(t, end) : ''}</li>`;
}
function step(t, end) {
  const also = t.with.filter((w) => !/^(cash|exception|cons)/.test(w));
  return `<div class="st"><p class="sh"><b>${mon(t.date)}</b> Traded to the ${esc(t.to)}${also.length ? ` with ${esc(listed(also))}` : ''}${end && t.date > end ? ' (by the next front office)' : ''}, for:</p>${pieces(t.got, end)}</div>`;
}
function pieces(L, end) {
  const real = L.filter((n) => ['player', 'pick', 'swap'].includes(n.kind)), big = inOrder(real.filter((n) => !small(n))), rest = real.filter(small);
  const less = rest.length ? `<li class="less">${big.length ? 'Also ' : ''}${listed(rest.map(plain))}: little or nothing for the team</li>` : '';
  return `<ul class="tl">${big.map((n) => piece(n, end)).join('')}${less || (big.length ? '' : '<li class="less">Nothing that played</li>')}</ul>`;
}
function stands(T, end) {
  const left = [...new Set(T.got.flatMap(all).filter((n) => n.here).map((n) => n.name))];
  return left.length ? `Still with the team from it: ${left.length > 6 ? `${left.slice(0, 5).map(esc).join(', ')} and ${left.length - 5} more` : listed(left.map(esc))}.` : 'Nothing from it is left on the team.';
}
function moves(s) {
  const end = s.active ? null : s.end;
  WHO = (s.team_name || team(s.team)).split(' / ').map((x) => x.match(/Trail Blazers$|\S+$/)[0]).filter((x, i, L) => L.indexOf(x) === i).join(' and ');
  $('moves').innerHTML = s.big_moves.length ? s.big_moves.map((m, i) => {
    const T = m.trail, g = (l, v) => `<div><span class="ts">${l}</span><b class="v ${sgcls(v)}">${v == null ? '—' : sgn(v)}</b></div>`;
    return `<div class="move"><p class="mh"><span class="md">${mon(m.date)}</span>${T && T.gave.length ? `Gave up ${listed(T.gave.map(plain))}` : esc(m.label)}</p>
    <div class="mg">${g(`At the time, for the ${esc(WHO)}`, m.at_time)}${g('How it turned out for them', m.turned_out)}${m.after_pay == null ? '' : g('After pay, while those contracts ran', m.after_pay)}${m.weight < 1 ? `<div><span class="ts">His share</span><b>${Math.round(m.weight * 100)}%</b></div>` : ''}</div>${wonWith(m)}
    ${T ? `<p class="cap">${stands(T, end)}</p><details class="follow"${i ? '' : ' open'}><summary>${T.gave.length ? 'What came back, and what became of it' : 'What came next'}</summary>${pieces(T.got, end)}</details>` : ''}</div>`;
  }).join('') : '<p class="cap">No trades or drafts credited to him.</p>'; WHO = '';
}
function boardNote(d) {
  if (d.class_factor) return `${esc(d.at_time_note || '')} ${info('class_value')}${d.turned_out_field == null ? '' : `; ${sgn(d.turned_out_field)} against the average of the next five ${info('field')}`}`;
  const f = d.turned_out_field == null ? '' : `; ${sgn(d.turned_out_field)} against the average of the next five (${esc(d.field_basis)}${(d.field || []).length ? `: ${d.field.map((x) => esc(x.player || x)).join(', ')}` : ''}) ${info('field')}`;
  if (d.best_available == null) return `${esc(d.grade_label || '')} ${info('board')}${f}`;
  const rk = (x) => (x == null ? 'not on the board' : `No. ${x}`);     // B36: a pick past the board has no rank
  return (d.easy_pick ? `took the consensus best available (${rk(d.consensus_rank)}${d.consensus_rank == null ? '' : ' on the board'}) ${info('easy_picks')}`
    : `consensus ${rk(d.consensus_rank)}; the best available was ${esc(d.best_available)} (${rk(d.best_available_rank)}) ${info('board')}`) + f;
}
// a phone gets a table as one card a row, each number under its own name; the rest of the row opens on a tap
function cards(id) {
  const [head, ...rows] = $(id).querySelectorAll('tr'), names = [...head.children].map((h) => { const c = h.cloneNode(true); c.querySelectorAll('.ib').forEach((b) => b.remove()); return c.textContent.trim(); });
  rows.forEach((tr) => [...tr.children].forEach((c, i) => { c.dataset.l = names[i]; if (/^—?$/.test(c.textContent.trim())) c.classList.add('none'); }));
}
const logStep = () => (window.innerWidth < 641 ? 40 : 400);
let LOGN = 0;
function log() {
  LOGN = Math.max(LOGN, logStep());
  const D = CUR.decisions, types = ['all', ...new Set(D.map((d) => d.type))];
  $('logFilter').innerHTML = types.map((k) => `<button class="chip" aria-pressed="${k === LOGTYPE}" data-t="${esc(k)}">${esc(k)} ${k === 'all' ? D.length : D.filter((d) => d.type === k).length}</button>`).join('');
  const rows = D.filter((d) => LOGTYPE === 'all' || d.type === LOGTYPE).slice().reverse();
  $('logSince').textContent = `${D.length} decisions`;
  const sal = D.some((d) => d.salary_cost != null);
  $('logNote').innerHTML = LOGTYPE === 'left in free agency' ? `Players whose rights ended and who signed elsewhere ${info('left_fa')}.` : '';
  $('logNote').hidden = !$('logNote').innerHTML;
  $('log').innerHTML = `<tr><th>Date</th><th>Team</th><th>Decision</th><th>At the time ${info('at_time')}</th><th>How it turned out ${info('turned_out')}</th><th>Titles, at the time ${info('dec_titles')}</th><th>Titles, turned out ${info('dec_titles')}</th><th>Wins and titles together ${info('dec_blended')}</th>${sal ? `<th>Cost</th><th>Cap hit</th><th>Wins per $10M</th><th>Dead money</th><th>Years under contract</th><th>Against cost, at signing ${info('cost_fa')}</th><th>Against cost, turned out ${info('cost_fa')}</th>` : ''}<th>His share ${info('share')}</th><th>Graded by ${info('graded_by')}</th></tr>` + rows.slice(0, LOGN).map((d) => `<tr>
    <td>${esc(d.date)}</td><td>${esc(d.team_name || d.team)}</td><td class="dl">${d.player_id && !d.label.includes(' traded ') ? pl(d.player_id, d.label) : esc(d.label.length > 140 ? d.label.slice(0, 137) + '…' : d.label)}${d.coach_id ? ` <a href="${COACH}${encodeURIComponent(d.coach_id)}">coach</a>` : ''}${d.type === 'left in free agency' ? ` ${info('left_fa')}` : ''}${d.type === 'draft' ? ` <span class="ts">${boardNote(d)}</span>` : ''}${d.low_confidence.length ? ` ${tip(d.low_confidence.join('; '), 'low confidence', 'lc')}${info('low_conf')}` : ''}<button class="rm" type="button" aria-expanded="false">All the numbers</button></td>
    <td>${tip(d.at_time_note || (d.models || []).join(', '), d.at_time == null ? '<span class="na">—</span>' : sgn(d.at_time))}</td><td>${d.turned_out == null && d.turned_out_note ? (d.turned_out_note.startsWith('too early') ? `<span class="na">too early</span>` : d.turned_out_note.startsWith('no grade of its own') ? tip(d.turned_out_note, `<span class="na">${/the pick$/.test(d.turned_out_note) ? 'with the pick' : 'with the trade'}</span>`) : tip(d.turned_out_note, '<span class="na">—</span>')) : sgn(d.turned_out)}</td><td class="tn">${td3(d.titles_at_time)}</td><td class="tn">${td3(d.titles_turned_out)}</td><td>${sgn(d.blended_turned_out)}</td>${sal ? `<td>${money(d.salary_cost)}</td><td>${money(d.cap_hit)}</td><td>${vpd(d.value_per_dollar)}</td><td>${money(d.dead_money)}</td><td>${d.years_of_control ?? '—'}</td><td>${d.cost_grade == null ? '—' : sgn(d.cost_grade)}</td><td>${d.cost_grade_turned_out == null ? '—' : sgn(d.cost_grade_turned_out)}</td>` : ''}<td>${d.weight < 1 ? Math.round(d.weight * 100) + '%' : ''}</td><td class="gb">${tip(`Graded by ${(d.models || []).join(', ') || 'no model'}; grade version ${d.grade_version || ''}${d.frozen_on ? `; frozen ${d.frozen_on}` : ''}`, esc((d.models || []).join(', ') || '—') + (d.frozen_on ? ` · frozen ${esc(d.frozen_on)}` : ''))}</td></tr>`).join('');
  cards('log'); $('logNext').hidden = rows.length <= LOGN; $('logNext').textContent = 'Show more';
  $('logMore').textContent = rows.length > LOGN ? `Showing the latest ${LOGN} of ${rows.length}. Every one is in the Data Room (nba gm_decisions).` : `Grades by ${CUR.decisions[0] ? CUR.decisions[0].grade_version : ''}; tap an at-the-time grade for the model that made it.`;
}

// ---------------------------------------------------------------- tree, method
// families: a boss, the people who worked under him, and the people who worked under them. Two bosses at once are one branch
function families() {
  const P = new Map(IDX.people.map((p) => [p.name, p])), ties = new Map(), units = new Map();
  // the first link of a pair at a team; two bosses are one branch only when he came under both on the same date. junior_id, senior_id: two people share a name
  const pairs = new Map();
  IDX.tree.forEach((e) => { if (e.junior_id) P.set(e.junior, IDX.people.find((p) => p.id === e.junior_id)); if (e.senior_id) P.set(e.senior, IDX.people.find((p) => p.id === e.senior_id)); const k = `${e.junior}|${e.senior}|${e.team}`, o = pairs.get(k); if (!o || e.from < o.from) pairs.set(k, e); });
  pairs.forEach((e) => { const k = `${e.junior}|${e.team}|${e.from}`, t = ties.get(k) || { ...e, bosses: [] }; t.bosses.push(e.senior); ties.set(k, t); });
  ties.forEach((t) => { const k = t.bosses.sort().join('|'); units.set(k, [...(units.get(k) || []), t]); });
  const under = (name) => [...units].filter(([k]) => k.split('|').includes(name)).flatMap(([, L]) => L);
  const grow = (t, seen) => ({ ...t, ran: P.has(t.junior), kids: seen.includes(t.junior) ? [] : under(t.junior).map((u) => grow(u, [...seen, t.junior])) });
  const count = (n) => new Set(n.flatMap(function f(x) { return [...(x.ran ? [x.junior] : []), ...x.kids.flatMap(f)]; })).size;
  const juniors = new Set(IDX.tree.map((e) => e.junior));
  return { P, list: [...units].filter(([k]) => !k.split('|').some((n) => juniors.has(n))).map(([k, L]) => { const kids = L.map((t) => grow(t, k.split('|'))); return { bosses: k.split('|'), kids, n: count(kids) }; }).sort((a, b) => b.n - a.n || b.kids.length - a.kids.length || (a.bosses[0] < b.bosses[0] ? -1 : 1)) };
}
let FAM = null;
function treeTab() {
  FAM = FAM || families();
  const { P, list } = FAM, q = $('treeFind').value.trim().toLowerCase();
  const who = (n) => (P.has(n) ? gmLink(P.get(n).file, n) : esc(n));
  const ran = (n) => (P.get(n) ? P.get(n).spells.map((s) => `${esc(s.team_name || s.team)} ${s.end && yr(s.start) === yr(s.end) ? yr(s.end) : span(s)}`).join(', ') : '');
  // one person, once: every job under this boss. Their own people are folded under a tap below the first line down (a search opens them all)
  const job = (t) => `<span class="ts">${esc(t.how[0].toUpperCase() + t.how.slice(1))}, ${esc(team(t.team))}, from ${yr(t.from)} · <a href="${esc(t.source)}" rel="noopener">source</a></span>`;
  const below = (t) => { const n = new Set(t.kids.map((x) => x.junior)).size, head = `Worked under ${esc(t.junior)}`; return q ? kids(t.kids, head) : `<details class="sub"><summary>${head}: ${n} ${n === 1 ? 'person' : 'people'}</summary>${kids(t.kids, '')}</details>`; };
  const kid = (J) => `<li><div class="pn">${who(J[0].junior)}</div>${J.map(job).join('')}${J[0].ran ? `<span class="ran">Ran the ${ran(J[0].junior)}</span>` : ''}${J[0].kids.length ? below(J[0]) : ''}</li>`;
  const kids = (L, head) => {
    const by = new Map();
    L.filter((t) => t.ran || t.kids.length).sort((a, b) => (a.from < b.from ? -1 : 1)).forEach((t) => by.set(t.junior, [...(by.get(t.junior) || []), t]));
    const A = [...by.values()], B = L.filter((t) => !by.has(t.junior));
    return `<div class="st">${head ? `<p class="sh">${head}</p>` : ''}<ul class="tl">${A.map(kid).join('')}${B.length ? `<li class="less">${A.length ? 'Also ' : ''}${B.map((t) => `${esc(t.junior)} (<a href="${esc(t.source)}" rel="noopener">${esc(team(t.team))} ${yr(t.from)}</a>)`).join(', ')}: ${B.length > 1 ? 'have' : 'has'} not run a team</li>` : ''}</ul></div>`;
  };
  const text = (f) => [...f.bosses, ...f.kids.flatMap(function g(t) { return [t.junior, ...t.kids.flatMap(g)]; })].join(' ').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const shown = list.filter((f) => !q || text(f).includes(q.normalize('NFD').replace(/[\u0300-\u036f]/g, ''))), main = shown.filter((f) => f.n), none = shown.filter((f) => !f.n);
  const fam = (f, open) => `<details class="fam"${open ? ' open' : ''}><summary><b>${esc(f.bosses.join(' and '))}</b><span class="ts">${f.n ? `${f.n} ${f.n === 1 ? 'person' : 'people'} below also ran a team` : `${f.kids.length} on staff, none ran a team`}</span></summary>
    ${f.bosses.map((b) => `<p class="ran">${f.bosses.length > 1 ? `${who(b)} ran` : 'Ran'} the ${ran(b)}${f.bosses.length > 1 ? '' : ` · ${gmLink(P.get(b).file, 'full page')}`}</p>`).join('')}${kids(f.kids, `Worked under ${esc(f.bosses.join(' and '))}`)}</details>`;
  $('treeList').innerHTML = !shown.length ? '<p class="cap">No link on file for that name.</p>' : `<div class="fams">${main.map((f, i) => fam(f, q || i < 2)).join('')}</div>` + (none.length ? (q ? none.map((f) => fam(f, true)).join('') : `<details class="fold"><summary>${none.length} more, whose staff never ran a team</summary><div class="fams">${none.map((f) => fam(f, false)).join('')}</div></details>`) : '');
}
function method() {
  $('notes').innerHTML = IDX.meta.notes.map(([k, v]) => `<div class="lrow"><span class="sen">${esc(k)}</span><span>${esc(v)}</span></div>`).join('');
  const log = (IDX.meta.changelog || []).slice().reverse().map(([v, d, t]) => `<div class="lrow"><span class="sen">v${esc(v)} <span class="ts">${d === 'coming' ? 'coming' : esc(d)}</span></span><span>${esc(t)}</span></div>`);
  $('changelog').innerHTML = log.slice(0, 2).join('') + (log.length > 2 ? `<details class="fold"><summary>Earlier versions</summary>${log.slice(2).join('')}</details>` : '');
  const T = ['date', 'oddeven', 'stakes', 'stake-weighted', 'spell'];
  $('rep').innerHTML = `<tr><th>Skill</th><th>Grade</th>${T.map((t) => `<th>${t}</th>`).join('')}<th>Verdict</th></tr>` + Object.entries(IDX.repeatability).map(([k, r]) => {
    const [sk, g] = k.split('|');
    return `<tr><td>${esc(sk)}</td><td>${g === 'at_time' ? 'at the time' : 'turned out'}</td>${T.map((t) => { const v = r[t] || {}; return `<td>${v.r == null ? '—' : tip(`95% ${v.lo.toFixed(2)} to ${v.hi.toFixed(2)}, ${v.people} people, smallest it can detect ${v.mde.toFixed(2)}`, (v.lo > 0 ? '<b>' : '') + v.r.toFixed(2) + (v.lo > 0 ? '</b>' : ''))}</td>`; }).join('')}<td class="dl">${esc(r.verdict)}</td></tr>`;
  }).join('');
  cards('rep');
}

// ---------------------------------------------------------------- shell
function view(v) {
  document.body.className = 'view-' + v;
  ['home', 'card', 'compare', 'leaders', 'web', 'tree', 'method'].forEach((k) => { $(k).hidden = k !== v; });
  const tab = { home: 'gms', card: 'gms', compare: 'gms' }[v] || v;
  document.querySelectorAll('.sv-tab').forEach((a) => a.classList.toggle('on', a.dataset.tab === tab));
}
function route() {
  const h = location.hash.slice(1);
  if (h.startsWith('g=')) { const [f, tab] = h.slice(2).split('&tab='); return show(decodeURIComponent(f), tab); }
  document.title = 'NBA GM Savant — WCE Hoops';
  if (/^leaders(-\w+)?$/.test(h)) { view('leaders'); return leaders(h.split('-')[1]); }
  if (/^web([=&]|$)/.test(h)) { view('web'); return webTab(h.slice(3)); }
  if (/^compare(=|$)/.test(h)) { view('compare'); window.scrollTo({ top: 0, behavior: 'auto' }); return compare(h.slice(8)); }
  if (h === 'tree') { view('tree'); return treeTab(); }
  if (h === 'method') { view('method'); return method(); }
  view('home'); home();
}
function seg(id, fn) {
  $(id).addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; $(id).querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', x === b)); fn(b.dataset.v); });
}
const fold = (t) => String(t).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
function search(qid, rid, pick) {
  const q = $(qid), res = $(rid);
  let on = -1;
  const open = (o) => { res.hidden = !o; if (rid === 'homeRes') $('hero').classList.toggle('searching', o); };
  const go = (f) => { open(false); q.value = ''; if (pick) pick(f); else location.hash = 'g=' + f; };
  const draw = () => {
    const s = fold(q.value.trim());
    if (!s) return open(false);
    const inTeam = (p) => p.spells.filter((x) => fold(`${x.team_name || ''} ${team(x.team)}`).includes(s));
    const hits = [...IDX.people.filter((p) => fold(p.name).includes(s)), ...IDX.people.filter((p) => !fold(p.name).includes(s) && inTeam(p).length).sort((a, b) => (inTeam(b)[0].end || '9').localeCompare(inTeam(a)[0].end || '9'))].slice(0, 12);
    res.innerHTML = hits.map((p, i) => { const l = inTeam(p)[0] || p.spells[p.spells.length - 1]; return `<div class="res${i === on ? ' on' : ''}" role="option" data-g="${esc(p.file)}">${mark(l)}<span><span class="rn">${esc(p.name)}</span><span class="rs">${p.spells.map((x) => `${esc(x.team_name || x.team)} ${span(x)}`).join(', ')}</span></span></div>`; }).join('') || '<div class="res"><span class="rs">No GM or team by that name.</span></div>';
    return open(true);
  };
  q.addEventListener('input', () => { on = -1; draw(); });
  q.addEventListener('keydown', (e) => {
    const items = res.querySelectorAll('.res[data-g]');
    if (e.key === 'ArrowDown') { on = Math.min(items.length - 1, on + 1); draw(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { on = Math.max(0, on - 1); draw(); e.preventDefault(); }
    else if (e.key === 'Enter' && items[Math.max(0, on)]) go(items[Math.max(0, on)].dataset.g);
    else if (e.key === 'Escape') open(false);
  });
  res.addEventListener('click', (e) => { const r = e.target.closest('[data-g]'); if (r) go(r.dataset.g); });
  document.addEventListener('click', (e) => { if (!res.hidden && !e.target.closest('.search')) open(false); });
}
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('expl').hidden) closeExpl(); });
document.addEventListener('click', (e) => {
  const ib = e.target.closest('.ib');
  if (ib) { e.preventDefault(); e.stopPropagation(); openExpl(ib); return; }
  const tb = e.target.closest('.tipb');
  if (tb) { e.preventDefault(); e.stopPropagation(); openTip(tb); return; }
  if (e.target.closest('.xx') || (!$('expl').hidden && !e.target.closest('#expl'))) closeExpl();
  const r = e.target.closest('tr.link[data-g],.lr[data-g]');
  if (r && !e.target.closest('a')) location.hash = 'g=' + r.dataset.g;
  const c = e.target.closest('#spellChips .chip');
  if (c) { SPELL = +c.dataset.i; card(); }
  const f = e.target.closest('#logFilter .chip');
  if (f) { LOGTYPE = f.dataset.t; LOGN = logStep(); log(); }
  const tg = e.target.closest('[data-tabgo]');
  if (tg) { e.preventDefault(); $(`t-${tg.dataset.tabgo}`).click(); window.scrollTo({ top: $('ctabs').offsetTop - 60, behavior: 'auto' }); return; }
  const t = e.target.closest('#ctabs button');
  if (t) { TAB = t.dataset.tab; history.replaceState(null, '', `#g=${CURFILE}${TAB === 'over' ? '' : `&tab=${TAB}`}`); pane(); }
  if (e.target.closest('#lbMore')) { STATE.lb.n = Infinity; rankings(); }
  const rm = e.target.closest('.rm');
  if (rm) { const on = rm.closest('tr').classList.toggle('open'); rm.setAttribute('aria-expanded', on); rm.textContent = on ? 'Fewer numbers' : 'All the numbers'; return; }
  if (e.target.closest('#srMore')) { SRN = Infinity; seasons(CUR.spells[SPELL]); }
  if (e.target.closest('#skMore')) { STATE.sk = Infinity; skillView(); }
  if (e.target.closest('#csMore')) { STATE.cs = Infinity; calls(); }
  if (e.target.closest('#logNext')) { LOGN += logStep(); log(); }
  if (e.target.closest('#homeMore')) { STATE.home.n = Infinity; home(); }
  if (!e.target.closest('.chartwrap')) document.querySelectorAll('.tip:not(#webTip)').forEach((x) => { x.hidden = true; });
});
if (window.wceLoad) wceLoad.plan(['/gms/index.json', ...(/^#g=/.test(location.hash) ? [`/gms/g/${location.hash.slice(3).split('&')[0]}.json`] : /^#web/.test(location.hash) ? ['/gms/web.json'] : [])]);
load('index.json').then((idx) => {
  IDX = idx;
  $('ver').textContent = $('footVer').textContent = 'v' + idx.meta.version;
  $('through').textContent = `Decisions through ${idx.meta.through}.`;
  teamGrid();
  wiStart(); seg('homeSeg', home); seg('lbSeg', rankings); seg('skWho', skillView); seg('skEnd', skillView); seg('csWho', calls); seg('pickSeg', pickRound);
  controls('home', () => home()); controls('lb', () => rankings());
  $('treeFind').addEventListener('input', treeTab);
  $('skillSel').addEventListener('change', () => { STATE.sk = 15; skillView(); });
  $('ltabs').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) location.hash = b.dataset.v === 'rank' ? 'leaders' : `leaders-${b.dataset.v}`; });
  search('q', 'res'); search('homeq', 'homeRes');
  $('ctabs').addEventListener('keydown', (e) => {
    const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!k) return;
    const n = TABS[(TABS.findIndex((t) => t[0] === TAB) + k + TABS.length) % TABS.length][0]; $('t-' + n).click(); $('t-' + n).focus();
  });
  let w0 = window.innerWidth;
  window.addEventListener('resize', () => { if (window.innerWidth === w0) return; w0 = window.innerWidth; if (!$('card').hidden && CUR) pane(); else if (!$('l-trades').hidden && !$('leaders').hidden) calls(); });
  webStart(); vsStart();
  window.addEventListener('hashchange', route);
  return Promise.resolve(route()).then(() => { if (window.wceLoad) wceLoad.ready(); });
}).catch((e) => { if (window.wceLoad) wceLoad.fail("NBA GM Savant's data could not be loaded. Try again in a minute."); $('homeBoard').innerHTML = `<p class="cap">NBA GM Savant's data could not be loaded (${esc(e.message)}). Try again in a minute.</p>`; });
