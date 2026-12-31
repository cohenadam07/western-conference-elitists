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
  OKC: 'Oklahoma City', ORL: 'Orlando', PHI: 'Philadelphia', PHO: 'Phoenix', POR: 'Portland', SAC: 'Sacramento', SAS: 'San Antonio', TOR: 'Toronto', UTA: 'Utah', WAS: 'Washington',
  NJN: 'New Jersey', SEA: 'Seattle', VAN: 'Vancouver', KCK: 'Kansas City', SDC: 'San Diego', NOH: 'New Orleans', NOK: 'New Orleans', WSB: 'Washington', CHH: 'Charlotte' };
// the club a team under an older name is today, as the data files it (its first Charlotte years are New Orleans's)
const CLUB = { NJN: 'BKN', SEA: 'OKC', VAN: 'MEM', KCK: 'SAC', SDC: 'LAC', NOH: 'NOP', NOK: 'NOP', WSB: 'WAS', CHH: 'NOP' };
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
const code3 = (t) => ({ BRK: 'BKN', CHO: 'CHA', PHO: 'PHX' }[t] || t), club = (t) => CLUB[t] || code3(t);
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
const info1 = (k) => (EXPL[k] ? `<button class="ib" type="button" data-x="${k}" aria-expanded="false" aria-label="What is ${esc(EXPL[k].title)}?"><wce-i>i</wce-i></button>` : '');
function openExpl(btn) {
  const pop = $('expl'), k = btn.dataset.x, e = EXPL[k];
  if (!pop.hidden && pop.dataset.k === k) { closeExpl(); return; }
  document.querySelectorAll('.ib[aria-expanded="true"]').forEach((b) => b.setAttribute('aria-expanded', 'false'));
  pop.dataset.k = k;
  pop.innerHTML = `<div class="xh">${esc(e.title)}<button class="xx" type="button" aria-label="Close">×</button></div><p class="tl">${esc(e.tldr)}</p><p><b>What it is.</b> ${esc(e.what)}</p><p><b>How it's calculated.</b> ${esc(e.how)}</p><p><b>The data.</b> ${esc(e.data)}</p><p><b>Limits.</b> ${esc(e.limits)}</p>`;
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
// a player's NBA Savant card, on the season it is about when there is one (the year it ends)
const pl = (id, name, y) => (id ? `<a class="pl" href="${SAVANT}${encodeURIComponent(id)}${y ? `&s=${seasonOf(y)}` : ''}">${esc(name)}</a>` : esc(name));
const endYear = (d) => +d.slice(0, 4) + (+d.slice(5, 7) >= 7 ? 1 : 0);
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
const STATE = { home: { metric: 'blended', how: 'turned_out', p: 50, n: 25 }, sk: 25, cs: 40 };
const lam = () => IDX.meta.titles.lambda;
const lamAt = (p) => lam() * p / (100 - p);
// how a GM is graded (Adam, Dec 29 2026): his moves as our models projected them the day he made them (at_time: no result in it),
// what his teams did and became (turned_out), or the score everywhere else. [wins added in points, titles added]
// How it aged ("In hindsight" until Dec 30, 2026: Adam's name for it) comes first and is what every number on a GM's page is, unless it says otherwise (Adam, Dec 29 2026)
const VIEWS = { turned_out: ['How it aged', 'gva_turned_out', 'titles_turned_out'], at_time: ['At the time', 'moves_then', 'titles_then'], both: ['Blended', 'gva', 'titles_added'] };
const halves = () => !!IDX.boards.all[0].turned_out;          // files from before the first refresh of 2.0.1 have only the blend
const HOW0 = () => (halves() ? 'turned_out' : 'both');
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
// one board for the front page and Leaders. A wide screen has a column for each number; a phone puts them beside the name
function boardTable(rows, n, which, st) {
  const m = st.metric, p = st.p, V = rows.map((r) => score(r, m, p, st.how)), lo = Math.min(0, ...V), hi = Math.max(0, ...V);
  // his best and worst move as the chosen view grades them (Adam, Dec 30 2026), in all three
  const [, k, kt] = VIEWS[st.how], of = (r) => (r.moves && r.moves[st.how]) || [], said = rows.some((r) => of(r).some(Boolean)), mv = (x, l) => (x ? `<span><i>${l}</i> ${esc(clip(x, 74))}</span>` : '');
  return `<thead><tr><th>Front office</th><th class="bar"><span class="sr">Score</span></th><th>Wins added ${info1(k)}</th><th>Titles added ${info1(kt)}</th><th class="won">Titles won, of expected ${info1('titles_expected')}</th>${said ? `<th class="bw">Best and worst move, ${st.how === 'at_time' ? 'on the day' : st.how === 'both' ? 'blended' : 'so far'}</th>` : ''}</tr></thead><tbody>` +
    rows.slice(0, n).map((r, i) => { const [g, t] = parts(r, st.how); return `<tr class="link" data-g="${esc(r.file)}"><td>${who(r, i + 1, true)}</td><td class="bar">${dbar(V[i], lo, hi)}</td><td class="sc${m === 'titles' ? ' dim' : ''}">${sgn(g)}<i> wins</i></td><td class="sc s2${m === 'points' ? ' dim' : ''}">${tt(t)}<i> titles</i></td>` +
      `<td class="won">${tw(r.titles_won)} <span class="of">of ${tn(r.titles_expected)}</span></td>${said ? `<td class="bw">${mv(of(r)[0], 'Best')}${mv(of(r)[1], 'Worst')}</td>` : ''}</tr>`; }).join('');
}
const jobs = (t) => t.replace(/\bspell(s?)\b/g, 'job$1');       // the data's word is spell; the page says job
const poolOf = (which) => jobs(which === 'active' ? IDX.meta.pool_active : IDX.meta.pool_all);
function ranked(which, st) {
  return IDX.boards[which].filter((r) => parts(r, st.how)).sort((a, b) => score(b, st.metric, st.p, st.how) - score(a, st.metric, st.p, st.how));
}
// one GM job's place among all of them, and among those in office, graded one way: { n, of, r }
const sameJob = (r, file, s) => r.file === file && r.team === s.team && r.start === s.start;
function standing(file, s, how, which = 'all', metric = 'blended') {
  const L = ranked(which, { metric, how, p: 50 }), i = L.findIndex((r) => sameJob(r, file, s));
  return i < 0 ? null : { n: i + 1, of: L.length, r: L[i], pct: Math.round(100 * (L.length - 1 - i) / Math.max(1, L.length - 1)) };
}
// a card's own numbers in hindsight, the way the page counts (the blend, on files without the halves)
function seen(s, k = '0.05') {
  const h = halves() && s.gm_value_added_turned_out != null, q = h ? '_turned_out' : '';
  return { h, gva: s['gm_value_added' + q][k], titles: s['titles_added' + q], left: s['left' + q][k], inherited: s['inherited' + q][k],
    tLeft: h ? 2 * s.titles_left - s.titles_left_at_time : s.titles_left, tInh: h ? 2 * s.titles_inherited - s.titles_inherited_at_time : s.titles_inherited };      // the files give the blend and the day's half: the blend is their average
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
  return `${which === 'active' ? 'GMs in charge now' : cap1(poolOf(which))}, ranked by ${what}${st.how === 'turned_out' ? ' as it all aged' : ''}, against an average GM in the same chair. Zero is average. Payroll above or below the average team's counts, and luck in the draft is taken out. Titles, seasons ${IDX.meta.titles.seasons}.`;
}
// what the switch means, under it: the question it answers, then what goes into the answer (Adam, Dec 29 2026: "clearer")
function howNote(k, which) {
  const { how, metric } = STATE[k], now = which === 'active', won = metric === 'points' ? 'games' : metric === 'titles' ? 'titles' : 'games and titles';
  $(k + 'How').hidden = $(k + 'How').parentNode.hidden = !halves();
  const [q, t] = how === 'at_time' ? ['Was each move smart the day he made it?', 'Every trade, pick and contract, scored on what our models projected that day. How it worked out does not count.']
    : how === 'turned_out' ? ['How has it all aged?', `The ${won} his teams won, plus what became of the players and picks he ${now ? 'has' : 'left'}, against those he was handed. How it looked at the time does not count.`]
      : ['Did he win, and is the roster better?', `The ${won} his teams won, plus the players and picks he ${now ? 'has' : 'left'} against those he was handed. The roster is judged half on the day, half on how it aged.`];
  $(k + 'HowNote').innerHTML = `<b>${q}</b> ${t}`;
}
const seasonOf = (y) => `${+y - 1}-${String(y).slice(2)}`;
const place = (v) => v == null ? '—' : v < 0.0005 ? '0%' : v < 0.01 ? 'under 1%' : `${Math.round(100 * v)}%`;
// the last season played out; a later one is the model's projection, drawn hatched
const playedTo = () => +IDX.meta.titles.seasons.slice(-7, -3) + 1;
function home(which) {
  which = which || document.querySelector('#homeSeg [aria-pressed="true"]').dataset.v;
  const st = STATE.home, rows = ranked(which, st), n = which === 'active' ? rows.length : Math.min(st.n, rows.length);
  howNote('home', which); blendNote('home');
  $('homePool').textContent = poolLine(which, st);
  $('homeBoard').innerHTML = `<table class="t board">${boardTable(rows, n, which, st)}${n === rows.length ? unrankedRows(which) : ''}</tbody></table>${n < rows.length ? `<button class="more" type="button" id="homeMore">Show all ${rows.length}</button>` : ''}`;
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
// the last one to run a team whose job is open: { team, since } from the index, or nothing
const jobOpen = (s) => (s.active || !s.end ? null : (IDX.meta.open_vacancies || []).find((v) => code3(v.team) === code3(s.team) && Date.parse(v.since) - Date.parse(s.end) === 864e5));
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
  const open = jobOpen(s);
  $('goneNote').hidden = !open;
  $('goneNote').innerHTML = open ? `<b>${esc(g.name)} is no longer in office.</b> ${esc(TEAM[code3(s.team)])} has had no GM since ${longDay(open.since)}, ${open.since.slice(0, 4)}.` : '';
  $('spellChips').hidden = g.spells.length < 2;
  $('spellChips').innerHTML = g.spells.length > 1 ? g.spells.map((x, i) => `<button class="chip" aria-pressed="${i === SPELL}" data-i="${i}">${esc(x.team_name || x.team)} ${span(x)}</button>`).join('') : '';
  const H = HOW0(), at = standing(CURFILE, s, H), now = s.active ? standing(CURFILE, s, H, 'active') : null, V = seen(s);
  const two = (l, v, m, k) => `<div class="pl2"><div><span>${l} ${info(k)}</span><b>${v}</b></div>${track(standing(CURFILE, s, H, 'all', m).pct)}</div>`;
  const other = !at || !V.h ? '' : `<p class="alts">${['at_time', 'both'].map((h) => { const o = standing(CURFILE, s, h, now ? 'active' : 'all'); return `<span><i>${VIEWS[h][0]}</i> ${o ? ord(o.n) : 'not ranked'}</span>`; }).join('')}</p>`;
  $('place').innerHTML = s.pct_blended == null || !at ? `<b>Not ranked</b><p>${esc(cap1(s.rank_note || 'nothing to rank'))}.</p>`
    : `<b>${now ? `${ord(now.n)} <span>of ${now.of} in office${V.h ? ', on how it aged' : ''}</span>` : `${ord(at.n)} <span>of ${at.of} since 1979-80${V.h ? ', on how it aged' : ''}</span>`}</b>${other}<p>${now ? `${ord(at.n)} of ${at.of} GM jobs since 1979-80${s.short ? `, on ${shortFor(s)}` : ''}` : 'Every GM job, on wins and titles together'}</p>` +
      `<div class="pl2s">${two('Wins added', sgn(V.gva), 'points', V.h ? 'gva_turned_out' : 'gva')}${two('Titles added', tt(V.titles), 'titles', V.h ? 'titles_turned_out' : 'titles_added')}</div><p class="pp">Percentiles ${info('pct')} are against those ${at.of} jobs.</p>`;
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
  ({ over: () => { timeline(s); skills(s); }, draft: () => draftChart(s), trades: () => tradeChart(s), roster: () => { classOutlook(); const b = $('yearBars'); b.scrollLeft = b.scrollWidth; }, whatif: () => whatIf(s) }[TAB] || (() => {}))();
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
// numbered by how much each moved his score, up or down (Adam, Dec 29 2026)
const pull = (m) => Math.abs(m.points + lam() * m.titles);
const pinned = (s) => { const T = s.top_moves; return !T ? [] : [...T.best.map((m) => ({ ...m, up: true })), ...T.worst].sort((a, b) => pull(b) - pull(a)); };
function bestWorst(s) {
  const T = s.top_moves, L = pinned(s), no = (m) => L.findIndex((x) => x.date === m.date && x.label === m.label) + 1;
  $('bwPanel').hidden = !L.length;
  if (!L.length) return;
  const row = (m, up) => `<div class="mv"><span class="pin${up ? '' : ' dn'}">${no(m)}</span><div>${esc(clip(m.short || m.label, 170))}<span class="ts">${yr(m.date)}${Math.abs(Math.round(m.ahead)) ? `. Forecast ahead: ${sgn(m.ahead)} wins` : ''}</span></div><b class="v ${sgcls(m.points)}">${sgn(m.points)}<i>wins</i><span class="t2">${tt(m.titles)}<i>titles</i></span></b></div>`;
  const col = (h, X, up, none) => `<div><h3 class="sh">${h}</h3>${X.slice().sort((a, b) => pull(b) - pull(a)).map((m) => row(m, up)).join('') || `<p class="cap">${none}</p>`}</div>`;
  $('bw').innerHTML = col('Best', T.best, true, 'No move has helped yet.') + col('Worst', T.worst, false, 'No move has hurt.');
  $('bwNote').innerHTML = `Number 1 moved his score the most, up or down, on wins and titles together. The same numbers are on the chart of the whole tenure. Each move is judged by itself, on what it has brought so far. ${info('whatif')} <a class="pl" href="#g=${encodeURIComponent(CURFILE)}&tab=whatif" data-tabgo="whatif">Take a move out and see his rank</a>`;
}
// each part, running, to the total: [name, value, what it is, explainer], and the total the same way
function waterfall(parts, f, tot) {
  let c = 0; const seg = parts.map((p) => { const a = c; c += p[1]; return [a, c]; });
  const lo = Math.min(0, ...seg.flat()), hi = Math.max(0, ...seg.flat()), x = (v) => (v - lo) / ((hi - lo) || 1) * 100;
  const bar = (a, b, cls) => `<div class="trk"><u style="left:${x(0)}%"></u><i class="${cls}" style="left:${x(Math.min(a, b))}%;width:${Math.max(0.4, Math.abs(b - a) / ((hi - lo) || 1) * 100)}%"></i></div>`;
  return parts.map((p, i) => `<div class="x"><div>${p[0]} ${info(p[3])}<span class="ts">${p[2]}</span></div>${bar(...seg[i], p[1] < 0 ? 'neg' : '')}<div class="rv">${f(p[1])}</div></div>`).join('') +
    `<div class="x tot"><div>${tot[0]} ${info(tot[2])}<span class="ts">${tot[3]}</span></div>${bar(0, c, '')}<div class="rv">${f(tot[1])}</div></div>`;
}
function over(s) {
  const n = last(CUR.name), K = '0.05', V = seen(s), inh = V.inherited, lef = V.left, prod = s.produced_margin_adj, luck = s.pick_luck ? s.pick_luck[K] : 0, spent = s.payroll || 0, gva = V.gva;
  const ts = s.titles_won ? `won ${tw(s.titles_won)} title${s.titles_won === 1 ? '' : 's'}` : 'won no title';
  const say = [`${s.active ? 'Has won' : 'Won'} <b>${num(Math.abs(prod))} ${prod >= 0 ? 'more' : 'fewer'} games</b> than an average team would have.`,
    !s.titles_won && s.titles_expected != null && s.titles_expected < 0.05 ? '<b>Won no title</b>, and none of his teams had a real chance at one.' : `${cap1(ts).replace(/^Won (.*)$/, '<b>Won $1</b>')}, against ${s.titles_expected == null ? '—' : s.titles_expected.toFixed(1)} expected.`,
    `Took over players and picks worth <b>${num(inh)} wins</b>, and ${s.active ? 'now holds' : 'handed on'} <b>${num(lef)}</b>.`,
    ...(s.pick_luck_most && Math.abs(luck) >= 10 * PPW() ? [`Luck in the draft, mostly ${esc(s.pick_luck_most.player)}, ${luck > 0 ? 'brought' : 'cost'} <b>${num(Math.abs(luck))} wins</b>. They are left out of the score.`] : []),
    ...(Math.abs(spent) >= 10 * PPW() ? [`Signed contracts that cost ${spent > 0 ? 'more' : 'less'} than the league’s average. That ${spent > 0 ? 'takes' : 'adds'} <b>${num(Math.abs(spent))} wins</b>.`] : [])];
  $('lead').innerHTML = say.map((x) => `<li>${x}</li>`).join('');
  $('inhNote').innerHTML = s.inherited_note ? `${esc(s.inherited_note)} ${info('inherited')}` : '';
  $('inhNote').hidden = !s.inherited_note;
  $('report').innerHTML = (s.report_parts || [['', s.report]]).map(([h, x]) => `<div>${h ? `<h4>${esc(h)}</h4>` : ''}<p>${esc(x)}</p></div>`).join('');
  bestWorst(s); penalty(s); setting(s); SRN = 8; seasons(s);
  const parts = [['On the floor while he ran it', prod, 'wins above an average team, with some opponents’ shooting luck taken out', 'produced'], [s.active ? 'What the team holds today' : 'What he left behind', lef, 'players and picks, ten seasons ahead', 'left'], ['What he took over', -inh, 'players and picks on day one, counted against', 'inherited'],
    ...(s.pick_luck ? [['Luck in the draft', -luck, wins(luck) === '0' ? 'none to speak of, either way' : `${luck >= 0 ? 'the lottery, and picks anyone would have made' : 'lost in the lottery or on picks anyone would have made'}${s.pick_luck_most ? `, mostly ${esc(s.pick_luck_most.player)}` : ''}: ${luck >= 0 ? 'taken out' : 'given back'}`, 'pick_luck']] : []),
    ...(Object.keys(s.payroll_by_season || {}).length ? [['Payroll', -spent, `${spent >= 0 ? 'contracts he signed, above the league’s average: the wins that money should buy, charged' : 'contracts he signed, below the league’s average: the wins that money usually buys, credited'}`, 'payroll']] : [])];
  $('sum').innerHTML = waterfall(parts, sgn, ['Wins added', gva, V.h ? 'gva_turned_out' : 'gva', `${sgn(gva / Math.max(s.seasons, 0.25))} a season over ${s.seasons.toFixed(1)} seasons`]);
  const od = s.on_the_day;
  $('gvaTiles').innerHTML = (od && od.moves ? fact('His moves, at the time', sgn(od.points), `${MADE.filter(([q]) => od.by[q]).map(([q, l]) => `${l.toLowerCase()} ${sgn(od.by[q])}`).join(', ')}${od.ranked ? '' : `; ${Math.round(100 * od.not_projected / od.moves)}% of his moves came before there are projections`}`, 'moves_then') : '') + fact('On what players did', sgn(s.gm_value_added_player[K]), 'wins, from player value instead of the team’s margin', 'player_line') +
    (!V.h ? '' : fact('Blended', sgn(s.gm_value_added[K]), `what he took over and left judged half on the day, half on how it aged: took over ${num(s.inherited[K])}, left ${num(s.left[K])}`, 'gva')) +
    (s.gm_value_added_at_time == null ? '' : fact('With both rosters as projected', sgn(s.gm_value_added_at_time[K]), `took over ${num(s.inherited_at_time[K])}, left ${num(s.left_at_time[K])}`, 'gva_at_time'));
  $('rates').innerHTML = `<h4>Wins added, by discount a year ${info('rates')}</h4><div class="rates">${[['0.0', '0%'], ['0.05', '5%, used'], ['0.1', '10%'], ['0.2', '20%']].map(([k, l]) => `<div${k === K ? ' class="on"' : ''}><span>${l}</span><b>${sgn(seen(s, k).gva)}</b></div>`).join('')}</div>`;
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
  const c = s.context, n = c && c.stars_before;
  $('setPanel').hidden = !c;
  if (!c) return;
  // a place among the teams, best on the right
  const line = (l, rank, of, sub) => `<div class="cw"><div><b>${l}</b><span class="ts">${sub}</span></div><div class="pips" aria-hidden="true">${Array.from({ length: of }, (_, i) => `<i${of - i === rank ? ' class="on"' : ''}></i>`).join('')}<span>Smallest</span><span>Largest</span></div><div class="rv">${ord(rank)}<span class="ts">of ${of}</span></div></div>`;
  const m = Math.max(n || 0, c.stars_average || 0, 1), b = (l, v, k) => `<div class="cb"><span>${l}</span><i class="${k}" style="width:${(70 * v / m).toFixed(1)}%"></i><b>${v}</b></div>`;
  $('setTiles').innerHTML = (c.market_rank ? line('Market', c.market_rank, c.market_of, `${c.tv_homes.toFixed(1)} million TV homes`) : '<div class="cw"><div><b>Market</b><span class="ts">not measured by Nielsen</span></div></div>') +
    (c.worth_rank ? line('Team worth', c.worth_rank, 30, `$${c.worth.toFixed(c.worth % 1 ? 1 : 0)} billion, ${c.as_of.slice(0, 4)}`) : '') +
    (n != null ? `<div class="cw"><div><b>Stars it had signed</b><span class="ts">top free agents from other teams, ${c.stars_from - 1} to ${c.stars_to}, before him</span></div><div>${b('This team', n, 'on')}${b('Average team', c.stars_average, '')}</div><div class="rv"></div></div>` : '');
}
// the titles: three figures, what each season's team was worth, then how titles added is put together (all on how it aged)
function titles(s) {
  const V = seen(s), E = s.title_seasons || Object.entries(s.title_chances || {}).filter(([y]) => +y <= playedTo()).map(([y, q]) => [+y, q, false, 1]);
  const top = E.slice().sort((a, b) => b[1] - a[1])[0], cups = E.filter((e) => e[2]), M = Math.max(0.2, ...E.map((e) => e[1]));
  $('titleNote').textContent = !s.title_chances ? 'Title chances begin in 1979-80.' : top && top[1] >= 0.01 ? `The best team was ${seasonOf(top[0])}, with a ${place(top[1])} chance of the title before the season’s luck.` : 'No season with a real title chance.';
  const big = (v, l, k) => `<div><b>${v}</b><span>${l} ${info(k)}</span></div>`;
  $('titleTiles').innerHTML = big(tw(s.titles_won), s.titles_won === 1 ? 'title won' : 'titles won', 'titles_won') + big(tn(s.titles_expected), 'expected from those teams', 'titles_expected') + big(tt(V.titles), 'added against an average GM', V.h ? 'titles_turned_out' : 'titles_added');
  $('titleBars').innerHTML = E.length ? `<div class="tcols${E.length > 9 ? ' many' : ''}">${E.map(([y, q, won, sh]) => `<div class="${won ? 'won' : ''}${top[0] === y ? ' hi' : ''}${y > playedTo() ? ' now' : ''}"><em>${q >= 0.005 ? place(q) : ''}</em><i style="height:${Math.max(2, 110 * q / M).toFixed(0)}px"></i><span>${E.length > 9 ? `’${String(y).slice(2)}` : seasonOf(y)}</span>${E.some((e) => e[3] < 0.995) ? `<span class="sh1">${sh < 0.995 ? place(sh) : '&nbsp;'}</span>` : ''}</div>`).join('')}</div><p class="cap">Each column is that season’s chance of the title${E.some((e) => e[0] > playedTo()) ? '; the hatched one is this season, as projected, and not in the figures above' : ''}.${cups.length ? ' <i class="cup"></i> The team won it.' : s.title_seasons ? ' None of these teams won it.' : ''}${E.some((e) => e[3] < 0.995) ? ' A small percentage under a year is his share of that season.' : ''}</p>` : '';
  const pl0 = V.h && s.pick_luck ? V.tLeft - V.tInh + s.titles_produced_above_average - V.titles : null;
  $('titleSum').innerHTML = V.titles == null ? '' : waterfall([['While he ran it', s.titles_produced_above_average, 'above an average team, half as won, half as expected', 'titles_produced'], [s.active ? 'What the team holds today' : 'What he left behind', V.tLeft, 'ten seasons ahead', 'titles_left'], ['What he took over', -V.tInh, 'counted against', 'titles_left'],
    ...(pl0 != null && Math.abs(pl0) >= 0.005 ? [['Luck in the draft', -pl0, pl0 > 0 ? 'taken out' : 'given back', 'pick_luck']] : [])], tt, ['Titles added', V.titles, V.h ? 'titles_turned_out' : 'titles_added', 'how it aged']);
  luckRows(s);
}
// luck, each kind against every ranked job's
function luckRows(s) {
  const L = (s.detail || {}).luck || {}, X = IDX.luck || {}, ll = s.lottery_luck, w = (v, a, b) => (v == null ? 'Not measured' : +wins(v) === 0 && wins(v) === '0' ? 'Even' : `${wins(v)} wins ${v > 0 ? a : b}`);
  const R = [['Playoffs', s.playoff_luck, X.playoff, s.playoff_luck == null ? 'Not measured' : Math.abs(s.playoff_luck) < 0.005 ? 'As many titles as expected' : `${tn(s.playoff_luck)} titles ${s.playoff_luck > 0 ? 'more' : 'fewer'} than his teams should have won`, 'Half counts', 'playoff_luck', tt],
    ['Lottery', ll ? ll['0.05'] : L.lottery, ll && X.lottery, w(ll ? ll['0.05'] : L.lottery, 'from picks that landed higher than his record earned', 'lost to picks that landed lower than his record earned'), 'Taken out', 'lottery', sgn],
    ...(ll ? [['Obvious picks', s.pick_luck['0.05'] - ll['0.05'], X.obvious, w(s.pick_luck['0.05'] - ll['0.05'], 'from picks any GM would have made', 'lost on picks any GM would have made'), 'Taken out', 'pick_luck', sgn]] : []),
    ['Injuries', L.games_missed_value == null ? null : -Math.abs(L.games_missed_value), X.missed, L.games_missed_value == null ? 'Not measured' : `${num(Math.abs(L.games_missed_value))} wins lost while players were out`, 'Shown only', 'games_missed', sgn],
    ['How moves broke', L.grade_gap, X.grades, w(L.grade_gap, 'more than his moves promised on the day', 'less than his moves promised on the day'), 'Shown only', 'grade_gap', sgn]].filter((r) => r[1] != null);
  $('luck').innerHTML = R.map(([l, v, xs, t, how, k, f]) => { const p = xs && xs.length > 19 ? Math.round(100 * xs.filter((z) => z < v).length / xs.length) : null;
    return `<div class="strip"><div><div class="name">${l} ${info(k)}</div><div class="tag">${t}</div></div>${strip(xs, v)}<div class="rv">${f(v)}<div class="ts">${how}</div></div>${p == null ? '' : `<div class="lk">Luckier than ${p}% of ranked jobs</div>`}</div>`; }).join('') + '<div class="lkends"><span>Unlucky</span><span>Lucky</span></div>';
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
    h += `<g class="pinm" data-m="${i}" style="cursor:pointer"><line x1="${X}" x2="${X}" y1="${Y}" y2="${y(at(d.date))}" stroke="${INK}"/><circle cx="${X}" cy="${Y}" r="11.5" fill="${d.up ? NAVY : '#80602A'}" stroke="#fff" stroke-width="2"/><text x="${X}" y="${Y + 4}" text-anchor="middle" style="fill:#fff;font-weight:600">${i + 1}</text></g>`;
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
// how it looked that day against how it turned out: one dot each, good calls right, good results up. A dot's card says both
function scatter(id, P, h, pick, label) {
  const mx = Math.max(...P.map((p) => Math.abs(p.a)), 1) * 1.1, my = Math.max(...P.map((p) => Math.abs(p.o)), 1) * 1.1, m = Math.max(mx, my);
  return zoomChart(id, { label, h, hs: 420, x: { ...rootAxis(mx) }, y: { ...rootAxis(my), pad: 40 }, corners: ['Looked good, worked', 'Looked bad, worked', 'Looked bad, was bad', 'Looked good, went wrong'], note: width($(id)) < 600 ? '' : 'Scroll with Ctrl to zoom, drag to move, arrow keys too', pick,
    pts: P.map((p) => ({ ...p, x: p.a, y: p.o, c: p.dim ? '#B9C0CA' : p.o < 0 ? NEG : NAVY, w: p.w == null ? Math.hypot(p.a / mx, p.o / my) : p.w })),
    tip: (p) => `<div class="zh">${tipFace(p.face)}<div><b>${esc(p.h)}</b><span class="ts">${esc(p.s)}</span></div></div>${twoBars(p.a, p.o, m, p.unit || '')}${p.go ? `<a class="zg" href="#${p.go}">${esc(p.gt)}</a>` : ''}` });
}

// ---------------------------------------------------------------- the tabs
const slotOf = (d) => +(d.label.match(/ at No\. (\d+)/) || [])[1];
const pickName = (d) => d.label.replace(/^Drafted /, '').replace(/ at No\. \d+.*/, '');
const picksOf = (s) => inSpell(s).filter((d) => d.type === 'draft' && slotOf(d));
// the years being looked at: none is every draft, one is a class, two are the ends of a stretch
let DY = [], DFOR = '';
const inYears = (d) => !DY.length || (+yr(d.date) >= DY[0] && +yr(d.date) <= DY[DY.length - 1]);
const boardRank = (d) => (d.consensus_rank != null ? `the boards had him ${ord(d.consensus_rank)}` : d.best_available != null ? 'not on the boards' : '');
const headOf = (id) => (nbaId(id) ? `<span class="fc"><img src="${FACE(id)}" alt="" loading="lazy" onerror="this.remove()"></span>` : '<span class="fc"></span>');      // (no photo: a plain silhouette)
const pickLine = (d) => `<div class="mv pk">${headOf(d.player_id)}<div><b>${d.player_id ? pl(d.player_id, pickName(d), +yr(d.date) + 1) : esc(pickName(d))}</b><span class="ts">${[`No. ${slotOf(d)}, ${yr(d.date)}`, boardRank(d), d.age ? `${d.age} years old` : ''].filter(Boolean).join(' · ')}</span>${feats(d.did)}</div>${d.turned_out == null ? '<span class="ts">Too early</span>' : `<b class="v ${sgcls(d.turned_out)}">${sgn(d.turned_out)}</b>`}</div>`;
// what a man did for the team after the move (highlights, page_extras.py): [what, seasons, 1 if the first of his career]
const FEAT = { title: ['Won the title', 'Won titles'], finals: ['Reached the Finals'], conf: ['Reached the conference finals'], mvp: ['MVP'], fmvp: ['Finals MVP'], dpoy: ['Defensive Player of the Year'], allnba: ['All-NBA'], as: ['All-Star'], roy: ['Rookie of the Year'] };
const feats = (F) => (!(F || []).length ? '' : `<span class="feats">${F.map(([k, Y, first]) => `<span class="ft${k === 'title' ? ' ti' : ''}">${first ? 'First ' : ''}${FEAT[k][Y.length > 1 ? 1 : 0] || FEAT[k][0]} <i>${Y.length > 3 ? `${Y.length} times, ${Y[0]} to ${Y[Y.length - 1]}` : Y.join(', ')}</i></span>`).join('')}</span>`);
function draftTab(s) {
  const me = `${CURFILE}|${s.team}|${s.start}`; if (DFOR !== me) { DFOR = me; DY = []; }
  const D = picksOf(s), J = D.filter((d) => d.turned_out != null), dr = s.detail.drafting || {}, good = J.filter((d) => d.turned_out > 0).length, wait = D.length - J.length;
  $('draftLead').innerHTML = !D.length ? '<li>No draft picks credited in this job.</li>' : [`<b>${D.length} pick${D.length === 1 ? '' : 's'}.</b>${wait ? ` ${wait === D.length ? 'All' : wait} from ${D.filter((d) => d.turned_out == null).map((d) => yr(d.date)).filter((y, i, L) => L.indexOf(y) === i).join(' and ')} ${wait === 1 ? 'is' : 'are'} too recent to judge.` : ''}`,
    J.length ? `<b>${good} of the other ${J.length}</b> did better than their slot usually brings${wait ? '' : ''}. Most picks do not: a few stars carry the average.`.replace('of the other', wait ? 'of the other' : 'of the') : '',
    J.length ? `Together they brought <b>${sgn(J.reduce((a, d) => a + d.turned_out * d.weight, 0))} wins</b> against their slots${dr.over_field == null ? '' : `, and ${sgn(dr.over_field)} against the next five players on the board each time`}.` : ''].filter(Boolean).map((x) => `<li>${x}</li>`).join('');
  $('draftChart').hidden = J.length < 2;
  classBars(s); draftLists(s);
  const pass = (dr.passed_on || []).map((x) => ({ ...x, n: x.counts == null ? x.by : x.counts }));
  $('passedPanel').hidden = !pass.length;
  $('passed').innerHTML = pass.map((x) => { const g = x.their_slot - x.slot; return `<div class="mv yr"><span class="y">${x.year}</span><div>Took <b>${esc(x.took)}</b> at No. ${x.slot}. <b>${esc(x.passed_on)}</b> went No. ${x.their_slot}.<span class="ts">${x.counts == null ? '' : `He came to ${num(x.by)} wins more. ${g === 1 ? 'The very next team took him' : `${g - 1} other team${g === 2 ? '' : 's'} passed too`}, so ${Math.round(100 * x.counts / x.by)}% of that counts.`}</span></div><b class="v neg">−${num(x.n)}</b></div>`; }).join('');
  draftStyle(s);
}
// what each draft brought, up or down from its slots; a tap filters everything below
function classBars(s) {
  const D = picksOf(s), Y = [...new Set(D.map((d) => +yr(d.date)))].sort(), of = (y) => D.filter((d) => +yr(d.date) === y);
  const V = Y.map((y) => { const L = of(y).filter((d) => d.turned_out != null); return L.length ? L.reduce((a, d) => a + d.turned_out, 0) : null; }), up = Math.max(0, ...V), dn = Math.max(0, ...V.map((v) => -(v || 0))), m = up + dn || 1, H = 120;
  $('classBars').parentNode.hidden = Y.length < 2;
  $('classBars').innerHTML = Y.map((y, i) => { const v = V[i], n = of(y).length, on = !DY.length || (y >= DY[0] && y <= DY[DY.length - 1]); return `<button type="button" data-y="${y}" aria-pressed="${!!DY.length && on}" class="${on ? '' : 'off'}" aria-label="${y}: ${n} pick${n === 1 ? '' : 's'}, ${v == null ? 'too early to judge' : `${sgn(v)} wins`}"><span class="cbx" style="height:${H + 34}px"><em style="${v >= 0 ? `bottom:${17 + (dn + Math.max(0, v || 0)) / m * H}px` : `top:${17 + (up - v) / m * H}px`}">${v == null ? '?' : sgn(v)}</em><i class="${v < 0 ? 'neg' : ''}" style="${v < 0 ? `top:${17 + up / m * H}px` : `bottom:${17 + dn / m * H}px`};height:${v == null ? 0 : Math.max(2, Math.abs(v) / m * H)}px"></i><u style="top:${17 + up / m * H}px"></u></span><b>${Y.length > 8 ? `’${String(y).slice(2)}` : y}</b></button>`; }).join('');
  $('classAll').hidden = !DY.length;
  $('classSay').innerHTML = classSay(s, of);
}
function classSay(s, of) {
  if (!DY.length) return 'Tap a year to see that draft. Tap a second year for the stretch between them.';
  const L = picksOf(s).filter(inYears), J = L.filter((d) => d.turned_out != null), sum = J.reduce((a, d) => a + d.turned_out, 0), one = DY.length === 1, c = one && (s.draft_classes || {})[DY[0]];
  return `<b>${one ? DY[0] : `${DY[0]} to ${DY[1]}`}</b>: ${L.length} pick${L.length === 1 ? '' : 's'}${J.length ? `, ${sgn(sum)} wins against their slots` : ', too early to judge'}.${c ? ` ${ord(c[1])} best of ${c[2]} teams that drafted that year, and ${ord(c[3])} of ${whole(c[4])} classes since 1980.` : ''}${one ? ' Tap another year for the stretch.' : ''}`;
}
function draftLists(s) {
  const L = picksOf(s).filter(inYears), by = L.filter((d) => d.turned_out != null).sort((a, b) => b.turned_out - a.turned_out), all = DY.length && L.length <= 12;
  $('pickLists').parentNode.hidden = !L.length || (!all && !by.length);
  $('pickLists').className = all ? '' : 'two';
  $('pickLists').innerHTML = all ? `<h3 class="sh">${DY.length === 1 ? `The ${DY[0]} class` : `Every pick, ${DY[0]} to ${DY[1]}`}</h3><div class="two">${L.slice().sort((a, b) => (yr(a.date) === yr(b.date) ? slotOf(a) - slotOf(b) : a.date < b.date ? -1 : 1)).map(pickLine).join('')}</div>`
    : `<div><h3 class="sh">Best picks</h3>${by.filter((d) => d.turned_out > 0).slice(0, 6).map(pickLine).join('') || '<p class="cap">None yet.</p>'}</div><div><h3 class="sh">Costliest picks</h3>${by.filter((d) => d.turned_out < 0).slice(-6).reverse().map(pickLine).join('') || '<p class="cap">None yet.</p>'}</div>`;
}
function pickYear(y) {
  const s = CUR.spells[SPELL];
  DY = y == null ? [] : DY.length === 1 && DY[0] !== y ? [DY[0], y].sort((a, b) => a - b) : DY.length === 1 ? [] : [y];
  classBars(s); draftLists(s); if (ZC.dc && ZC.dc.o.pts[0].d) ZC.dc.only((p) => inYears(p.d));
  const b = y != null && $('classBars').querySelector(`[data-y="${y}"]`); if (b) b.focus({ preventScroll: true });
}
function draftChart(s) {
  const D = picksOf(s).filter((d) => d.turned_out != null);
  if (D.length < 2) return reachChart(s);
  const hi = Math.max(...D.map((d) => d.turned_out), 100) * 1.08, lo = Math.min(...D.map((d) => d.turned_out), -100) * 1.12, nice = [0, 100, 50, 25, 10, 5, 2, 1, 0.5].flatMap((q) => (q ? Array.from({ length: Math.ceil(Math.max(hi, -lo) / (q * PPW())) }, (_, i) => [(i + 1) * q * PPW(), -(i + 1) * q * PPW()]).flat() : [0]));
  zoomChart('dc', { label: 'Every pick, by slot', h: 460, hs: 400, note: '', x: { f: (q) => 0.01 + 0.97 * (Math.min(q, 60) - 1) / 59, ticks: [1, 60, 30, 10, 20, 40, 50, 5, 15, 25, 35, 45, 55, ...Array.from({ length: 60 }, (_, i) => i + 1)], fmt: (q) => `No. ${q}` }, y: { f: (v) => (v - lo) / (hi - lo), ticks: nice, fmt: (v) => (v ? sgn(v) : 'slot'), base: 0 },
    pts: D.map((d) => ({ x: slotOf(d), y: d.turned_out, n: pickName(d), face: nbaId(d.player_id), c: d.turned_out < 0 ? NEG : NAVY, w: Math.abs(d.turned_out), d })),
    tip: ({ d }) => `<div class="zh">${tipFace(d.player_id)}<div><b>${esc(pickName(d))}</b><span class="ts">No. ${slotOf(d)}, ${yr(d.date)}${boardRank(d) ? `; ${boardRank(d)}` : ''}</span></div></div><span class="zv ${sgcls(d.turned_out)}">${sgn(d.turned_out)} wins <i>against the slot</i></span>${d.turned_out_field == null ? '' : `<span class="ts">${sgn(d.turned_out_field)} against the next five taken</span>`}` });
  if (DY.length) ZC.dc.only((p) => inYears(p.d));
  reachChart(s);
}
// against the boards: how far above or below his consensus place each man went, and what came of it
const onBoard = (s) => picksOf(s).filter((d) => d.turned_out != null && d.consensus_rank != null);
function reachChart(s) {
  const D = onBoard(s); if (D.length < 4) return;
  const mx = Math.max(...D.map((d) => Math.abs(d.consensus_rank - slotOf(d))), 10) * 1.1, my = Math.max(...D.map((d) => Math.abs(d.turned_out)), 100) * 1.1, T = [0, 5, 10, 20, 40, 60, 1, 2, 3, 15, 30, 50].flatMap((v) => (v && v <= mx ? [v, -v] : v ? [] : [0]));
  zoomChart('rc', { label: 'Picks above and below the consensus board, against how they turned out', h: 440, hs: 390, note: '', corners: ['Reached, and it worked', 'Fell to him, and it worked', 'Fell to him, and missed', 'Reached, and missed'], x: { f: (v) => 0.5 + 0.5 * Math.sign(v) * Math.sqrt(Math.abs(v) / mx), ticks: T, base: 0, fmt: (v) => (v ? `${Math.abs(v)} ${v > 0 ? 'early' : 'late'}` : 'As ranked') }, y: { ...rootAxis(my), pad: 40 },
    pts: D.map((d) => ({ x: d.consensus_rank - slotOf(d), y: d.turned_out, n: pickName(d), face: nbaId(d.player_id), c: d.turned_out < 0 ? NEG : NAVY, w: Math.abs(d.turned_out), d })),
    tip: ({ d }) => { const g = d.consensus_rank - slotOf(d); return `<div class="zh">${tipFace(d.player_id)}<div><b>${esc(pickName(d))}</b><span class="ts">No. ${slotOf(d)}, ${yr(d.date)}; ${boardRank(d)}</span></div></div><span class="zv ${sgcls(d.turned_out)}">${sgn(d.turned_out)} wins <i>against the slot</i></span><span class="ts">${g ? `${Math.abs(g)} place${Math.abs(g) === 1 ? '' : 's'} ${g > 0 ? 'earlier' : 'later'} than the boards` : 'Right where the boards had him'}</span>`; } });
}

const tradesOf = (s) => inSpell(s).filter((d) => d.type === 'trade' || d.type === 'sign-and-trade');
// championships won with a player the move brought in: a fact beside the grade (the pieces' own lines carry it where the file has them)
const wonWith = (d) => {
  if ((d.in || []).some((a) => (a.did || []).some((f) => f[0] === 'title'))) return '';
  const by = new Map();                       // seasons grouped by who was there
  for (const [y, names] of d.won || []) { const n = names.join(' and '); by.set(n, [...(by.get(n) || []), y]); }
  const t = [...by].map(([n, ys], i) => `${ys.length === 1 ? `${i ? 'the' : 'Won the'} ${ys[0]} title` : `${i ? 'the' : 'Won the'} ${ys.slice(0, -1).join(', ')} and ${ys[ys.length - 1]} titles`} with ${esc(n)}`);
  return t.length ? `<span class="champ">${t.join('; ')}</span>` : '';
};
// one piece of a trade: the player, or the pick and who it became, with what he gave the team that got him
function tradePiece(a, q, mine) {
  const y = endYear(q.date), m = a.kind === 'pick' && a.label.match(/^(\d{4}) round-(\d) pick.*? -> (.+?) \(#(\d+), ([A-Z]{3})\)/), id = a.player_id || a.became_id;
  const from = (a.label.match(/\(([A-Z]{3}) own\)/) || [])[1], nm = m ? `${m[1]} ${m[2] === '1' ? 'first' : 'second'}${from ? (mine.some((x) => club(x) === club(from)) ? ', own' : ` from ${team(from)}`) : ''}` : a.kind === 'player' ? '' : clean(a.label, mine);
  const by = m && club(m[5]) !== club(q.team) ? `, taken by ${team(m[5])}` : '';
  return `<li>${a.kind === 'player' || id ? headOf(id) : '<span></span>'}<div>${m ? `<b>${esc(nm)}</b> <span class="bec">(${pl(a.became_id, m[3], +m[1] + 1)}, No. ${m[4]}${by})</span>` : a.kind === 'player' ? `<b>${pl(a.player_id, a.label, y)}</b>` : `<b>${esc(nm)}</b>`}${feats(a.did)}</div>${a.v == null ? '' : `<span class="pv">${num(a.v)}</span>`}</li>`;
}
function tradeSide(h, L, q, mine) {
  const real = L.filter((a) => ['player', 'pick', 'swap'].includes(a.kind)), rest = [...new Set(L.filter((a) => !real.includes(a)).map((a) => (a.kind === 'cash' ? 'cash' : a.kind === 'exception' ? 'a trade exception' : clean(a.label, mine))))], N = 5, sum = real.every((a) => a.v != null) ? real.reduce((t, a) => t + a.v, 0) : null;
  const li = (a) => tradePiece(a, q, mine);
  return `<div class="sd"><p class="sdh"><b>${h}</b>${sum == null ? '' : `<span>${num(sum)} wins</span>`}</p><ul>${real.slice(0, N).map(li).join('')}</ul>${real.length > N ? `<details class="mr"><summary>${real.length - N} more</summary><ul>${real.slice(N).map(li).join('')}</ul></details>` : ''}${rest.length ? `<p class="ts">${real.length ? 'Also ' : ''}${esc(listed(rest))}</p>` : real.length ? '' : '<p class="ts">Nothing on file</p>'}</div>`;
}
const mineOf = (s) => [s.team, ...String(s.team_era || '').split(/[^A-Z]+/)].filter(Boolean).map(code3);
function tradeCard(q) {
  const mine = mineOf(CUR.spells[SPELL]);
  const f = (l, v, x) => `<span><i>${l}</i> <b class="${sgcls(v)}">${x || sgn(v)}</b></span>`;
  return `<article class="trd"><header><div><span class="ts">${mon(q.date)}</span><h4>${esc(tradeName(q.label, 90))}</h4></div><b class="v ${sgcls(q.turned_out)}">${sgn(q.turned_out)}<i>wins, how it aged</i></b></header>
    <p class="tm">${f('At the time', q.at_time)}${Math.abs(q.titles_turned_out || 0) >= 0.05 ? f('Titles', q.titles_turned_out, tt(q.titles_turned_out)) : ''}${q.after_pay == null ? '' : f('After pay', q.after_pay)}</p>${wonWith(q)}
    <div class="sds">${tradeSide('Received', q.in || [], q, mine)}${tradeSide('Sent', q.out || [], q, mine)}</div></article>`;
}
const tradeName = (l, n = 38) => { const m = l.match(/^Traded (.*?) for (.*)$/); if (!m) return clip(l, n); const f = (q) => { const x = q.split(', ')[0]; return n > 60 ? x : x.replace(/ \(.*/, ''); }; return clip(`${f(m[1])} for ${f(m[2])}`, n); };
function tradeTab(s) {
  const D = tradesOf(s).filter((d) => d.at_time != null && d.turned_out != null), all = tradesOf(s).length, d = s.detail.trades || {}, by = D.slice().sort((a, b) => b.turned_out - a.turned_out);
  $('tradeLead').innerHTML = (!all ? ['No trades credited in this job.'] : [`<b>${all} trade${all === 1 ? '' : 's'}</b>${D.length === all ? '' : D.length ? `, ${D.length} of them with a grade both ways` : ', none with both grades yet'}.`, ...(D.length ? [`<b>${D.filter((q) => q.at_time > 0).length}</b> looked good on the day. <b>${D.filter((q) => q.turned_out > 0).length}</b> came out ahead.`] : [])]).map((x) => `<li>${x}</li>`).join('');
  $('tradeChart').hidden = D.length < 3;
  const P = tradesOf(s).filter((q) => q.after_pay != null), add = (k) => P.reduce((a, q) => a + (q[k] || 0) * q.weight, 0);
  $('payTiles').innerHTML = P.length ? fact('After pay, at the time', sgn(add('after_pay_at_time')), `${P.length} of ${all} trades, from July 2005`, 'after_pay') + fact('After pay, turned out', sgn(add('after_pay')), 'value beyond what the salaries would have bought', 'after_pay') : '';
  $('tradeLists').innerHTML = `<div><h3 class="sh">Paid off</h3>${by.filter((q) => q.turned_out > 0).slice(0, 5).map(tradeCard).join('') || '<p class="cap">None yet.</p>'}</div><div><h3 class="sh">Cost the team</h3>${by.filter((q) => q.turned_out < 0).slice(-5).reverse().map(tradeCard).join('') || '<p class="cap">None yet.</p>'}</div>`;
  const w = d.by_window || {}, b = d.buying_vs_selling || {};
  const R = [['Deadline', w.deadline], ['Offseason', w.offseason], ['Rest of the season', w.other], null, ['When buying', b.buying], ['When selling', b.selling], ...(d.best_partner ? [null, [`Best against ${esc(team(d.best_partner[0]))}`, d.best_partner[1]], [`Worst against ${esc(team(d.worst_partner[0]))}`, d.worst_partner[1]]] : [])], m = Math.max(...R.filter(Boolean).map((r) => Math.abs(r[1] || 0)), 1);
  $('windows').innerHTML = d.n ? `<h3 class="sh">When, and with whom</h3> ${info('windows')}<p class="sub">Every trade added up, on how it aged, in wins.</p>${R.map((r) => (r ? `<div class="wn"><span>${r[0]}</span><div class="dv"><i class="${r[1] < 0 ? 'neg' : ''}" style="${r[1] < 0 ? 'right' : 'left'}:50%;width:${Math.max(0.6, 50 * Math.abs(r[1] || 0) / m)}%"></i></div><b>${sgn(r[1])}</b></div>` : '<div class="wg"></div>')).join('')}` : '';
  $('tradeOne').innerHTML = '';
}
function tradeChart(s) {
  const D = tradesOf(s).filter((d) => d.at_time != null && d.turned_out != null);
  if (D.length < 3) return;
  scatter('ts', D.map((d) => ({ a: d.at_time, o: d.turned_out, n: tradeName(d.label), h: tradeName(d.label), s: mon(d.date), face: leadFace(d), d })), 520, (p) => { $('tradeOne').innerHTML = p ? tradeCard(p.d) : ''; }, 'Every trade, at the time against how it turned out');
}
// the man a trade is known by: the piece that mattered most as it turned out (lead, from the build), or the first man in it
const nbaId = (v) => (/^\d+$/.test(v) ? v : null);      // a man with only a Basketball-Reference id has no photo or page of ours
const leadFace = (d) => { if (d.lead) return nbaId(d.lead.player_id); const x = [...(d.in || []), ...(d.out || [])].find((q) => q.player_id || q.became_id) || {}; return nbaId(x.player_id || x.became_id); };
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
  rosterYears(s);
  $('inhDay').textContent = onDay(s.lists_on.inherited);
  $('inh').innerHTML = (s.active ? '<p class="cap">What each player and pick has produced since that day, plus what is still projected. A player he was handed who became a star counts against him in full, not as his own find.</p>' : '') + lst(s.inherited_list);
  $('activePanel').hidden = !(s.active && s.cap_outlook && s.cap_outlook.length);
  $('capOut').innerHTML = s.active ? bill(s.cap_outlook) : '';
  ledger(s);
  const cm = capMan(s.cap_management, s.tax_line), tl = taxLine(s.tax_line), bk = payYears(s.books, s.tax_line);
  $('capPanel').hidden = s.value_per_dollar == null && !cm && !tl && !bk;
  $('capLead').innerHTML = (s.tax_line ? s.tax_line.text : []).map((x) => `<li>${esc(x)}</li>`).join('') + (s.tax_line && s.tax_line.text.length ? '' : cm);
  $('capTiles').innerHTML = (s.value_per_dollar == null ? '' : fact('Value for money', vpd(s.value_per_dollar), 'wins for each $10M of payroll', 'value_per_dollar') + fact('Payroll', money(s.payroll_per_season), 'a season, by share of the job', 'cap_management') +
    fact('Tax paid', money(s.tax_paid), 'by share of the job', 'tax_line') + fact('Dead money', money(s.dead_money), 'on the cap, by share of the job', 'cap_management')) + (s.cap_management && s.cap_management.unused_cap_space_per_season != null ? fact('Cap space left unused', money(s.cap_management.unused_cap_space_per_season), 'a season', 'cap_management') : '');
  $('capman').innerHTML = bk + tl;
}
// every first and second of the next seven drafts the team holds, has sent away or has lost, and the swaps (pickledger.py)
const RD = { 1: ['first', 'firsts'], 2: ['second', 'seconds'] };
// the roster each season he ran the team, at midseason: tap a year. Its columns are what the books were worth, by how each piece came
let RY = null;
function rosterYears(s) {
  const R = s.rosters || []; $('yearPanel').hidden = R.length < 2;
  if (R.length < 2) return;
  if (!R.some((r) => r.y === RY)) RY = R[R.length - 1].y;
  const r = R.find((x) => x.y === RY), m = Math.max(...R.map((x) => x.value), 1), H = 120, l0 = Math.max(...r.list.map((a) => a[2]), 1), D = new Map(MIX.map((x) => [x[0], x]));
  $('yearBars').innerHTML = R.map((x) => `<button type="button" data-y="${x.y}" aria-pressed="${x.y === RY}" aria-label="${seasonOf(x.y)}: ${num(x.value)} wins on the books"><span class="stk" style="height:${H + 18}px"><em>${num(x.value)}</em>${MIX.filter(([k]) => x.mix[k] > 0).reverse().map(([k, , c]) => `<i style="height:${(H * x.mix[k] / m).toFixed(1)}px;--c:${c}"></i>`).join('')}</span><b>${R.length > 8 ? `’${String(x.y).slice(2)}` : `<s>${seasonOf(x.y).slice(0, 2)}</s>${seasonOf(x.y).slice(2)}`}</b></button>`).join('');
  $('yearKey').innerHTML = MIX.filter(([k]) => R.some((x) => x.mix[k] > 0)).map(([, l, c]) => `<span><i style="--c:${c}"></i>${l}</span>`).join('');
  $('yearH').textContent = `The ${seasonOf(r.y)} roster`;
  $('yearSub').textContent = `${r.value && s.shared ? 'The whole team\'s, not his share. ' : ''}${/-02-01$/.test(r.date) ? 'At midseason' : `As of ${mon(r.date)}`}. The dozen players worth the most, ten seasons ahead as it turned out or is projected, in wins.`;
  $('yearList').innerHTML = r.list.map(([id, n, v, how, y]) => `<div class="yp">${headOf(id)}<div><b>${id ? pl(id, n, r.y) : esc(n)}</b><span class="ts">${esc(HOW[how] || HOW.other)}${y && how !== 'other' ? `, ${y}` : ''}</span><i class="b" style="width:${Math.max(0, 100 * v / l0).toFixed(1)}%;--c:${(D.get(how) || D.get('other'))[2]}"></i></div><b class="rv">${num(v)}</b></div>`).join('');
}
// payroll against the lines, season by season: how far over or under each one
const LINES = [['cap', 'Cap'], ['tax', 'Luxury tax'], ['first_apron', 'First apron'], ['second_apron', 'Second apron']];
const usd0 = (v) => `$${(Math.abs(v) / 1e6).toFixed(1)}M`;
function bill(rows) {
  if (!rows || !rows.length) return '';
  // a salary still to come: the figures are what is on file, marked "at least", and the mark opens to whose it is
  const why = (r) => r.missing.map((m) => `${m.player}: ${m.short || 'salary not yet reported'}.`).join(' ');
  const tot = (r) => (r.incomplete ? r.at_least : r.total), hi = Math.max(...rows.flatMap((r) => [r.total_with_options || tot(r), r.lines.second_apron || 0])) * 1.04, x = (v) => (100 * v / hi).toFixed(2);
  return `<p class="sub">Commitments on file, this season and the next two ${info('cap')}</p><div class="bills">` + rows.map((r) => {
    const opt = (r.total_with_options || tot(r)) - tot(r), L = LINES.filter(([k]) => r.lines[k]);
    return `<div class="by"><p class="bh"><b>${r.season}</b><span>${r.incomplete ? tip(why(r), `<i class="ring"></i>at least ${money(tot(r))}`, 'wait') : money(tot(r))} committed${opt ? `, ${money(opt)} more in options` : ''}${r.dead_money ? `, ${money(r.dead_money)} of it dead money` : ''}</span></p>
      <div class="gauge"><i style="width:${x(tot(r))}%"></i>${opt ? `<i class="op" style="left:${x(tot(r))}%;width:${x(opt)}%"></i>` : ''}${L.map(([k, l]) => `<u class="${k}" style="left:${x(r.lines[k])}%"></u>`).join('')}</div>
      ${L.length ? `<div class="dist">${L.map(([k, l]) => { const v = tot(r) - r.lines[k]; return `<div class="${v > 0 ? 'ov' : ''}"><span><i class="${k}"></i>${l}</span><b>${r.incomplete ? (v > 0 ? 'at least ' : 'at most ') : ''}${usd0(v)} ${v > 0 ? 'over' : 'under'}</b><span class="ts">${money(r.lines[k])}</span></div>`; }).join('')}</div>` : '<p class="cap">The lines for that season are not set yet.</p>'}</div>`; }).join('') +
    `</div><p class="cap">${rows.some((r) => r.incomplete) ? 'A circle marks a season with a salary not reported yet: tap it for whose. Its distances are against what is on file. ' : ''}${esc(cap1(rows[0].note))}.${rows.filter((r) => r.lines.status === 'projected').map((r) => ` ${r.season} lines are projected: ${esc(r.lines.basis)} (reported ${r.lines.reported}).`).join('')}</p>`;
}
// each past season's payroll against that season's own lines, all as a share of the cap so years can be compared
function payYears(B, t) {
  if (!B || B.length < 2) return '';
  const hi = Math.max(...B.map((b) => Math.max(b.pay, b.tax || 0, b.apron2 || 0) / b.cap)) * 1.06, H = 130, h = (v) => (H * v / hi).toFixed(1);
  const tax = new Map(((t || {}).seasons || []).map((q) => [q.season, q.tax])), paid = (b) => (tax.get(b.season) == null ? b.bill : tax.get(b.season)) || 0;
  return `<h3 class="sh">Payroll, season by season</h3><p class="sub">As a share of that season's cap. The lines are the cap, the luxury tax and, since there have been aprons, the aprons. Seasons he paid the tax are gold, with the bill.</p><div class="pys${B.length > 7 ? ' many' : ''}">${B.map((b) => `<div class="py${paid(b) ? ' tx' : ''}"><span class="pyb" style="height:${H + 16}px"><em>${Math.round(100 * b.pay / b.cap)}%</em><i style="height:${h(b.pay / b.cap)}px"></i><u class="cap" style="bottom:${h(1)}px"></u>${[['tax', b.tax], ['first_apron', b.apron1], ['second_apron', b.apron2]].filter((q) => q[1]).map(([k, v]) => `<u class="${k}" style="bottom:${h(v / b.cap)}px"></u>`).join('')}</span><b>${B.length > 7 ? `’${b.season.slice(-2)}` : `<s>${b.season.slice(0, 2)}</s>${b.season.slice(2)}`}</b>${paid(b) ? `<span class="tb">${usd0(paid(b))}</span>` : ''}</div>`).join('')}</div>
    <div class="key lk4">${[['cap', 'Cap'], ['tax', 'Luxury tax'], ['first_apron', 'First apron'], ['second_apron', 'Second apron']].filter(([k]) => k === 'cap' || k === 'tax' || B.some((b) => b[k === 'first_apron' ? 'apron1' : 'apron2'])).map(([k, l]) => `<span><u class="${k}"></u>${l}</span>`).join('')}</div><p class="cap">Only seasons with every salary on file are drawn.</p>`;
}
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
  const open = jobOpen(s), P = (s.active || open) && s.pick_ledger, mine = code3(s.team);
  $('picksPanel').hidden = !P;
  if (!P) return;
  $('pickGone').hidden = !open;
  $('pickGone').innerHTML = open ? `<b>${esc(CUR.name)} is no longer in office.</b> These are ${esc(TEAM[mine])}’s picks today. They stay here until the team names a GM, then move to that GM’s page, and they count for nothing in the grades here.` : '';
  const of = (k, r) => P.rows.filter((x) => k.includes(x.kind) && x.round === r).length, held = ['own', 'from'], n = (k, w) => `${k || 'no'} ${w[k === 1 ? 0 : 1]}`, years = [...new Set(P.rows.map((r) => r.year))];
  const away = ['owed', 'taken'], a1 = P.rows.filter((r) => away.includes(r.kind) && r.round === 1 && (r.kind === 'owed' || r.team === mine)).length, a2 = of(['owed'], 2);
  $('pickLead').textContent = `On the books for the next seven drafts: ${n(of(held, 1), RD[1])} and ${n(of(held, 2), RD[2])}, worth ${num(P.held)} wins, ${ord(P.rank)} of ${P.of} teams. Of its own seven of each, ${n(7 - a1, RD[1])} and ${n(7 - a2, RD[2])} are left.`;
  const V = [1, 2].map((q) => Math.max(...P.rows.filter((r) => r.round === q).map((r) => r.value || 0), 1)), ours = (r) => held.includes(r.kind) || r.kind === 'swap';
  // one column a draft: what the team holds above the line, what it sent or could lose below it
  $('picks').innerHTML = [1, 2].map((q) => { const R = P.rows.map((r, i) => [r, i]).filter(([r]) => r.round === q), tile = ([r, i]) => `<button type="button" class="tk${ours(r) ? '' : ' out'}${r.kind === 'swap' || r.kind === 'swap against' ? ' sw' : ''}" data-i="${i}" aria-pressed="false" aria-label="${r.year}, ${esc(team(r.team))}, ${r.kind}${r.value == null ? '' : `, ${num(r.value)} wins`}" style="min-height:${44 + Math.round(38 * Math.max(0, r.value || 0) / V[q - 1])}px">${mark({ team: r.team, team_name: NOW_NAME[code3(r.team)] })}<span>${r.kind === 'swap' || r.kind === 'swap against' ? 'swap ' : ''}${r.value == null ? '' : num(r.value)}</span></button>`;
    return `<div data-r="${q}"><div class="tl7">${years.map((y) => { const Y = R.filter(([r]) => r.year === y), A = Y.filter(([r]) => ours(r)).sort((a, b) => (a[0].value || 0) - (b[0].value || 0)), O = Y.filter(([r]) => !ours(r)); return `<div class="t7"><div class="up">${A.map(tile).join('') || '<span class="none">none</span>'}</div><h4>${years.length > 1 ? `<span class="fy">${y}</span><span class="sy">’${String(y).slice(2)}</span>` : y}</h4><div class="dn">${O.map(tile).join('')}</div></div>`; }).join('')}</div></div>`; }).join('');
  $('picks')._rows = P.rows; $('picks')._max = V; $('pickOne').innerHTML = '';
  $('pickAll').innerHTML = [1, 2].map((q) => { const R = P.rows.filter((r) => r.round === q); return `<div data-r="${q}"><h3 class="sh">${cap1(RD[q][1])}</h3>${years.map((y) => { const Y = R.filter((r) => r.year === y); return Y.length ? `<div class="yrs"><h4>${y}</h4><div>${Y.map((r) => pickRow(r, V[q - 1], mine)).join('')}</div></div>` : ''; }).join('')}</div>`; }).join('');
  pickRound(pressed('pickSeg'));
}
const pickRound = (v) => { $('picks').dataset.show = v; $('pickOne').innerHTML = ''; $('picks').querySelectorAll('[aria-pressed="true"]').forEach((b) => b.setAttribute('aria-pressed', 'false')); };
function onePick(b) {
  const r = $('picks')._rows[+b.dataset.i], on = b.getAttribute('aria-pressed') !== 'true';
  $('picks').querySelectorAll('.tk').forEach((x) => x.setAttribute('aria-pressed', on && x === b));
  $('pickOne').innerHTML = on ? `<h3 class="sh">${r.year} ${RD[r.round][0]}</h3>${pickRow(r, $('picks')._max[r.round - 1], code3(CUR.spells[SPELL].team)).replace('<details class="pk', '<details open class="pk')}` : '';
}
function styleTab(s) {
  const M = IDX.meta.habits, H = s.habits, st = s.detail.style;
  $('habitNote').textContent = !M ? 'Arrives with the next refresh of the data.' : `How much, not how well. Each is a number a season, set against what the league did in the same seasons. Percentiles are against ${M.spells} GM jobs of two or more finished seasons since 1979-80, through ${M.through}.`;
  $('habits').innerHTML = !M ? '' : !H ? '<p class="cap">Needs two finished seasons in charge.</p>' : Object.entries(M.kinds).map(([k, l]) => { const h = H[k]; return `<div class="row"><div><div class="name">${esc(l)}</div><div class="tag">CONTEXT · league ${h.league.toFixed(1)} a season</div></div><div class="track"><div class="fill" style="width:${Math.max(h.pct, 1)}%;background:#7C8796"></div><span class="pnum${h.pct < 24 ? ' out' : ''}" style="${h.pct < 24 ? `left:calc(${Math.max(h.pct, 1)}% + 8px)` : `right:calc(${100 - h.pct}% + 9px)`}">${ord(h.pct)}</span></div><div class="rv">${h.rate.toFixed(1)}<div class="ts">a season</div></div></div>`; }).join('');
  const Q = IDX.meta.roster_style || {}, rs = s.roster_style || {}, unit = (v, u) => (u === 'years' ? v.toFixed(1) : `${Math.round(v)}%`);
  $('teamStyle').hidden = !Object.keys(rs).length;
  $('teamHabits').innerHTML = Object.entries(Q).filter(([k]) => rs[k]).map(([k, [l, u, note]]) => { const h = rs[k]; return `<div class="row"><div><div class="name">${esc(l)}</div><div class="tag">CONTEXT · league ${unit(h.league, u)}${note ? ` · ${esc(note)}` : ''}</div></div><div class="track"><div class="fill" style="width:${Math.max(h.pct, 1)}%;background:#7C8796"></div><span class="pnum${h.pct < 24 ? ' out' : ''}" style="${h.pct < 24 ? `left:calc(${Math.max(h.pct, 1)}% + 8px)` : `right:calc(${100 - h.pct}% + 9px)`}">${ord(h.pct)}</span></div><div class="rv">${unit(h.v, u)}<div class="ts">${u === 'years' ? 'years' : u === '%' ? 'of minutes' : 'of the cap'}</div></div></div>`; }).join('');
  const hold = (s.detail.holding || {}).biggest || [];
  $('styleNote').innerHTML = `${st ? `<b>Pace</b> ${info('style')} ${st.decisions_per_season} decisions of every kind a season${st.age_acquired ? `; players acquired by trade averaged ${st.age_acquired} years old` : ''}. ` : ''}${hold.length ? `<br><b>Young players held</b> ${info('holding')} ${hold.map((x) => `${esc(x.player)} ${sgn(x.turned_out)}`).join(', ')}.` : ''}<br><b>Style belongs to the job more than the person.</b> Among GMs who ran two or more teams, none of these habits carried over reliably to the next job.`;
}
// the luxury tax and the aprons, in taxline.py's own sentences, and the moves that changed a bill most
function taxLine(t) {
  if (!t || !t.moves.length) return '';
  const m = Math.max(...t.moves.map((q) => Math.abs(q.tax)), 1);
  return `<h3 class="sh">The moves that changed a tax bill most ${info('move_tax')}</h3><div class="txm">${t.moves.map((q) => `<div class="wn tm3"><span>${esc(clip(q.label, 90))}<span class="ts">${mon(q.date)}, on the ${q.season} bill</span></span><div class="lb1"><i class="${q.tax < 0 ? 'less' : ''}" style="width:${Math.max(1, 100 * Math.abs(q.tax) / m)}%"></i></div><b>${q.tax > 0 ? '+' : '−'}${money(Math.abs(q.tax))}</b></div>`).join('')}</div>`;
}
function capMan(c, t) {
  if (!c) return '';
  const n = (x) => (Math.round(x * 10) / 10).toString();
  const span = c.seasons.length > 1 ? `${c.seasons[0]} to ${c.seasons[c.seasons.length - 1]}` : c.seasons[0];
  return `<li>${span}, ${c.seasons.length} season${c.seasons.length === 1 ? '' : 's'} with every salary on file: over the tax in ${n(c.seasons_over_tax)}, over the first apron in ${n(c.seasons_over_first_apron)}, over the second in ${n(c.seasons_over_second_apron)}, by his share of each. Luxury tax ${money(c.tax_paid)}.</li>`;
}
// how he drafts: against the boards, the positions and ages he takes, and what he passes on the best man for
const shares = (L) => { const m = Math.max(...L.flatMap((r) => [r[1], r[2]]), 0.01); return L.map(([g, a, b]) => `<div class="sr2"><span>${esc(g)}</span><div class="srb"><i style="width:${100 * a / m}%"></i><u style="left:${100 * b / m}%"></u></div><b>${Math.round(100 * a)}%<em>${Math.round(100 * b)}%</em></b></div>`).join(''); };
function draftStyle(s) {
  const ds = s.detail.draft_style, mx = s.draft_mix || {}, B = onBoard(s), early = B.filter((d) => d.consensus_rank > slotOf(d)), late = B.filter((d) => d.consensus_rank < slotOf(d)), av = (L) => (L.length ? L.reduce((a, d) => a + d.turned_out, 0) / L.length : null);
  $('reachBox').hidden = B.length < 4;
  if (B.length >= 4) $('reachSay').innerHTML = [[early, 'earlier than the boards had them'], [late, 'later than the boards had them']].filter(([L]) => L.length).map(([L, x]) => `<li>Took <b>${L.length} of ${B.length}</b> ${x}: ${sgn(av(L))} wins a pick against the slot.</li>`).join('');
  $('mixBox').innerHTML = [['pos', 'Positions'], ['age', 'Ages']].filter(([k]) => mx[k]).map(([k, h]) => `<div><h3 class="sh">${h}</h3>${shares(mx[k])}</div>`).join('');
  $('mixNote').hidden = !mx.pos && !mx.age;
  const K = ds ? [['Took the best player on the boards', ds.talent], ['Passed on him for a position the roster lacked', ds.fit], ['Passed on him for another reason', ds.other]].filter(([, x]) => x && x.n) : [], n = K.reduce((a, [, x]) => a + x.n, 0), m = Math.max(...K.map(([, x]) => Math.abs(x.value_over_slot || 0)), 1);
  $('dstylePanel').hidden = n < 8 && !mx.pos && B.length < 4;
  $('whyBox').innerHTML = K.length && n >= 8 ? `<h3 class="sh">Best player, or best fit?</h3> ${info('fit')}<div class="whys">${K.map(([l, x]) => `<div class="wy"><div><b>${l}</b><span class="ts">${x.n} of ${n} picks${x.minutes_per_season_for_team == null ? '' : `, ${whole(x.minutes_per_season_for_team)} minutes a season for the team`}</span></div><div class="dv"><i class="${x.value_over_slot < 0 ? 'neg' : ''}" style="${x.value_over_slot < 0 ? 'right' : 'left'}:50%;width:${Math.max(0.6, 50 * Math.abs(x.value_over_slot || 0) / m)}%"></i></div><b class="v ${sgcls(x.value_over_slot)}">${sgn(x.value_over_slot)}<i>wins a pick</i></b></div>`).join('')}</div><p class="cap">What the roster lacked is our reading of its minutes by position, not what the front office said.${ds.hit_rate == null ? '' : ` When he passed on the best man left, the pick beat the average of the next five on the board ${Math.round(100 * ds.hit_rate)}% of the time ${info('deviation')}.`}</p>` : '';
}
// ---- what became of a move: each thing he got, followed until it left the team, and what came back for it
const mon = (d) => `${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+d.slice(5, 7) - 1]} ${d.slice(0, 4)}`;
const kidsOf = (n) => (n.trade && n.trade.got) || [];
const all = (n) => [n, ...kidsOf(n).flatMap(all)];
const deep = (L) => Math.max(0, ...L.map((n) => 1 + (small(n) ? 0 : deep(kidsOf(n)))));      // how many boxes long the longest line is
const best = (n) => Math.max(...all(n).map((x) => Math.abs(x.points || 0) + (x.here ? 1 : 0)));
const small = (n) => best(n) < 20 && !all(n).some((x) => x.here);     // under 20 points anywhere down the line, and nothing left of it
const inOrder = (L) => L.slice().sort((a, b) => best(b) - best(a));
const plain = (n) => (n.follow != null ? follow(n.follow, n.name) : n.player_id ? pl(n.player_id, n.name) : esc(n.name));
const listed = (L) => (L.length > 1 ? `${L.slice(0, -1).join(', ')} and ${L[L.length - 1]}` : L[0] || '');
// one link: who or what it was, when, what it gave, and how it left. The links that came back for it hang off it, to its right (below it on a phone)
function piece(n, end) {
  const t = n.trade, y0 = n.from.slice(0, 4), y1 = (n.to || '').slice(0, 4), K = kidsOf(n);
  const when = n.here ? `since ${y0}` : !y1 || y1 === y0 ? y0 : `${y0} to ${y1}`;
  const also = t ? t.with.filter((w) => !/^(cash|exception|cons)/.test(w)) : [];
  const how = n.here ? `<span class="hw here">${n.kind === 'player' ? 'Still on the team' : 'Still owned'}</span>` : t ? `<span class="hw">Traded to ${esc(t.to)}, ${mon(t.date)}${also.length ? `, with ${esc(also.length > 3 ? `${also.slice(0, 2).join(', ')} and ${also.length - 2} more` : listed(also))}` : ''}${end && t.date > end ? ' (by the next front office)' : ''}${K.length ? '' : t.told ? ', in a trade shown on this page' : ''}${t.more || ''}</span>` : n.fate ? `<span class="hw">${esc(cap1(n.fate))}</span>` : '';
  return `<li><div class="nd${n.here ? ' on' : ''}${K.length ? ' go' : ''}">${n.kind === 'player' ? headOf(n.player_id) : ''}<div><span class="pn">${n.follow != null ? plain(n) : n.player_id ? pl(n.player_id, n.name, endYear(n.from)) : esc(n.name)}</span>${n.kind === 'player' && sgn(n.points) !== '0' ? `<b class="v ${sgcls(n.points)}">${sgn(n.points)}</b>` : ''}<span class="ts">${[n.who ? `for the ${esc(n.who)}` : '', n.via ? esc(n.via) : '', when].filter(Boolean).join(' · ')}</span>${how}</div></div>${K.length ? pieces(K, end) : ''}</li>`;
}
function pieces(L, end) {
  const real = L.filter((n) => ['player', 'pick', 'swap'].includes(n.kind)), big = inOrder(real.filter((n) => !small(n))), rest = real.filter(small);
  const less = rest.length ? `<li class="less"><div class="nd">${big.length ? 'Also ' : ''}${listed(rest.map(plain))}: little or nothing</div></li>` : '';
  return `<ul class="ch-t">${big.map((n) => piece(n, end)).join('')}${less || (big.length ? '' : '<li class="less"><div class="nd">Nothing that played</div></li>')}</ul>`;
}
function stands(T, end) {
  const left = [...new Set(T.got.flatMap(all).filter((n) => n.here).map((n) => n.name))];
  return left.length ? `Still with the team from it: ${left.length > 6 ? `${left.slice(0, 5).map(esc).join(', ')} and ${left.length - 5} more` : listed(left.map(esc))}.` : 'Nothing from it is left on the team.';
}
function moves(s) {
  const end = s.active ? null : s.end;
  $('moves').innerHTML = s.big_moves.length ? s.big_moves.map((m, i) => {
    const T = m.trail, gave = T && T.gave.length, tot = T ? T.got.flatMap(all).reduce((a, n) => a + (n.kind === 'player' ? n.points || 0 : 0), 0) : 0;
    const f = (l, v) => (v == null ? '' : `<span><i>${l}</i> <b class="${sgcls(v)}">${sgn(v)}</b></span>`);
    const root = gave ? `<div class="nd rt"><div class="fcs">${T.gave.slice(0, 3).filter((g) => nbaId(g.player_id)).map((g) => headOf(g.player_id)).join('')}</div><div><span class="ts">${mon(m.date)}. Gave up</span><span class="pn">${T.gave.map((g) => (g.player_id ? pl(g.player_id, g.name, endYear(m.date)) : esc(g.name))).join(', ')}</span></div></div>` : `<div class="nd rt"><div><span class="ts">${mon(m.date)}</span><span class="pn">${esc(m.label.replace(/^Drafted /, 'Drafted '))}</span></div></div>`;
    return `<details class="mvc"${i ? '' : ' open'}><summary><span><b>${gave ? `What ${esc(T.gave[0].name)}${T.gave.length > 1 ? ` and ${T.gave.length - 1} more` : ''} turned into` : esc(m.label)}</b><span class="ts">${mon(m.date)}${m.weight < 1 ? ` · his share ${Math.round(m.weight * 100)}%` : ''}</span></span><b class="v ${sgcls(m.turned_out)}">${m.turned_out == null ? '—' : sgn(m.turned_out)}<i>wins</i></b></summary>
    <p class="tm">${f('At the time', m.at_time)}${f('How it aged', m.turned_out)}${f('After pay', m.after_pay)}${T ? `<span><i>Everything down the line gave the team</i> <b class="${sgcls(tot)}">${sgn(tot)}</b></span>` : ''}</p>${wonWith(m)}
    ${T ? `<div class="ch-r${deep(T.got) > 3 ? ' far' : ''}" style="--n:${Math.max(1, deep(T.got))}"><div class="ch-0">${root}</div>${pieces(T.got, end)}</div><p class="cap">${stands(T, end)}</p>` : ''}</details>`;
  }).join('') : '<p class="cap">No trades or drafts credited to him.</p>';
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
// one person at a time: who he worked under, who worked under him, and who worked under those. Tap a name to move to it
function links() {
  const P = new Map(IDX.people.map((p) => [p.name, p])), pairs = new Map(), up = new Map(), down = new Map();
  // the first link of a pair at a team. junior_id, senior_id: two people share a name
  IDX.tree.forEach((e) => { if (e.junior_id) P.set(e.junior, IDX.people.find((p) => p.id === e.junior_id)); if (e.senior_id) P.set(e.senior, IDX.people.find((p) => p.id === e.senior_id)); const k = `${e.junior}|${e.senior}|${e.team}`, o = pairs.get(k); if (!o || e.from < o.from) pairs.set(k, e); });
  const put = (m, k, o, e) => { const q = m.get(k) || new Map(); q.set(o, [...(q.get(o) || []), e].sort((x, y) => (x.from < y.from ? -1 : 1))); m.set(k, q); };
  pairs.forEach((e) => { put(down, e.senior, e.junior, e); put(up, e.junior, e.senior, e); });
  const under = (n) => [...(down.get(n) || new Map())], ran = (n) => under(n).filter(([j]) => P.has(j));
  const line = (n, seen = new Set([n])) => { under(n).forEach(([j]) => { if (!seen.has(j)) { seen.add(j); line(j, seen); } }); return seen; };
  const list = [...down.keys()].map((n) => ({ n, direct: ran(n).length, all: [...line(n)].filter((j) => j !== n && P.has(j)).length })).sort((x, y) => y.direct - x.direct || y.all - x.all || (x.n < y.n ? -1 : 1));
  return { P, up, under, ran, list, names: [...new Set([...down.keys(), ...up.keys()])] };
}
let FAM = null, FAMI = null, FAMN = 12;
function treeTab() {
  FAM = FAM || links();
  const { P, up, under, ran, list, names } = FAM, q = fold($('treeFind').value.trim());
  const pic = (n) => { const p = P.get(n); return p && p.spells.length ? mark(p.spells[p.spells.length - 1]) : '<span class="nologo"></span>'; };
  const jobs = (n) => (P.get(n) ? P.get(n).spells.map((s) => `${esc(s.team_name || s.team)}, ${s.end && yr(s.start) === yr(s.end) ? yr(s.end) : span(s)}`).join('<br>') : '');
  const how = (E) => E.map((t) => `<span class="ts">${esc(cap1(t.how))}, ${esc(team(t.team))}, from ${yr(t.from)} · <a href="${esc(t.source)}" rel="noopener">source</a></span>`).join('');
  const chip = (n) => `<button type="button" class="pchip" data-n="${esc(n)}">${pic(n)}<span>${esc(n)}</span></button>`;
  const shown = q ? names.filter((n) => fold(n).includes(q)).map((n) => list.find((x) => x.n === n) || { n, direct: 0, all: 0 }).sort((x, y) => y.direct - x.direct || (x.n < y.n ? -1 : 1)) : list.filter((x) => x.direct);
  if (!FAMI || (q && !shown.some((x) => x.n === FAMI))) FAMI = shown.length ? shown[0].n : FAMI;
  $('treeFams').innerHTML = shown.slice(0, FAMN).map((x) => `<button type="button" class="fmc" data-n="${esc(x.n)}" aria-pressed="${x.n === FAMI}">${pic(x.n)}<span><b>${esc(x.n)}</b><span class="ts">${x.direct ? `${x.direct} ran a team${x.all > x.direct ? `, ${x.all} down the line` : ''}` : 'nobody under him ran a team'}</span></span></button>`).join('');
  $('treeMore').hidden = shown.length <= FAMN; $('treeMore').textContent = `Show all ${shown.length}`;
  if (!shown.length) { $('treeList').innerHTML = '<p class="cap">No link on file for that name.</p>'; return; }
  const n = FAMI, U = [...(up.get(n) || new Map())], A = ran(n).sort((x, y) => (x[1][0].from < y[1][0].from ? -1 : 1)), B = under(n).filter(([j]) => !P.has(j));
  $('treeList').innerHTML = `${U.length ? `<div class="tup"><h4>Worked under</h4>${U.map(([s, E]) => `<div class="upr">${chip(s)}<div>${how(E)}</div></div>`).join('')}</div>` : ''}
    <div class="tme">${pic(n)}<div><b>${P.has(n) ? gmLink(P.get(n).file, n) : esc(n)}</b><span>${P.has(n) ? `Ran the ${jobs(n)}` : 'Has not run a team'}</span></div></div>
    ${A.length ? `<div class="tdn"><h4>Worked under ${esc(n)}, and ran a team</h4><ul>${A.map(([j, E]) => { const K = ran(j).map(([k]) => k).filter((k) => k !== n); return `<li><div class="tj">${pic(j)}<div><button type="button" class="pn" data-n="${esc(j)}">${esc(j)}</button><span class="hw">Ran the ${jobs(j)}</span>${how(E)}</div></div>${K.length ? `<div class="tk2"><span class="ts">And under ${esc(j.split(' ').slice(-1)[0])}</span><div>${K.map(chip).join('')}</div></div>` : ''}</li>`; }).join('')}</ul></div>` : ''}
    ${B.length ? `<p class="tno"><b>${A.length ? 'Also worked' : 'Worked'} under ${esc(n)}, and ${B.length > 1 ? 'have' : 'has'} not run a team.</b> ${B.map(([j, E]) => `${esc(j)} (<a href="${esc(E[0].source)}" rel="noopener">${esc(team(E[0].team))} ${yr(E[0].from)}</a>)`).join(', ')}</p>` : ''}${!A.length && !B.length ? '<p class="cap">Nobody on file worked under this GM.</p>' : ''}`;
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
  if (/^leaders([-=]|$)/.test(h)) { view('leaders'); return leaders(h.slice(7)); }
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
  const rm = e.target.closest('.rm');
  if (rm) { const on = rm.closest('tr').classList.toggle('open'); rm.setAttribute('aria-expanded', on); rm.textContent = on ? 'Fewer numbers' : 'All the numbers'; return; }
  const cb = e.target.closest('#classBars button');
  if (cb) return pickYear(+cb.dataset.y);
  if (e.target.closest('#classAll')) return pickYear(null);
  const yb = e.target.closest('#yearBars button');
  if (yb) { RY = +yb.dataset.y; rosterYears(CUR.spells[SPELL]); $('yearBars').querySelector(`[data-y="${RY}"]`).focus({ preventScroll: true }); return; }
  const tk = e.target.closest('#picks .tk');
  if (tk) return onePick(tk);
  const fm = e.target.closest('.fmc');
  if (fm) { FAMI = fm.dataset.n; treeTab(); $('treeFams').querySelector('[aria-pressed="true"]').focus({ preventScroll: true }); return; }
  const tp = e.target.closest('#treeList [data-n]');
  if (tp) { FAMI = tp.dataset.n; $('treeFind').value = ''; treeTab(); const h = $('treeList').querySelector('.tme'); h.tabIndex = -1; h.focus({ preventScroll: true }); $('treeList').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); return; }
  if (e.target.closest('#treeMore')) { FAMN = Infinity; return treeTab(); }
  if (e.target.closest('#srMore')) { SRN = Infinity; seasons(CUR.spells[SPELL]); }
  if (e.target.closest('#logNext')) { LOGN += logStep(); log(); }
  if (e.target.closest('#homeMore')) { STATE.home.n = Infinity; home(); }
  if (!e.target.closest('.chartwrap')) document.querySelectorAll('.tip:not(#webTip)').forEach((x) => { x.hidden = true; });
});
if (window.wceLoad) wceLoad.plan(['/gms/index.json', ...(/^#g=/.test(location.hash) ? [`/gms/g/${location.hash.slice(3).split('&')[0]}.json`] : /^#web/.test(location.hash) ? ['/gms/web.json'] : [])]);
load('index.json').then((idx) => {
  IDX = idx; if (!halves()) { STATE.home.how = 'both'; $('homeHow').querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.v === 'both')); }
  $('ver').textContent = $('footVer').textContent = 'v' + idx.meta.version;
  $('through').textContent = `Decisions through ${idx.meta.through}.`;
  teamGrid();
  wiStart(); seg('homeSeg', () => home()); leadersStart(); seg('pickSeg', pickRound);
  controls('home', () => home());
  $('treeFind').addEventListener('input', treeTab);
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
