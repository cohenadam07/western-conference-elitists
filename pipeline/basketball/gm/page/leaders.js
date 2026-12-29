// ---------------------------------------------------------------- leaders: the best at one thing at a time. The overall rankings are the front page's.
// #leaders shows every skill as a card; #leaders=<skill> is one list whole; #leaders-trades is the chart. Old addresses (#leaders-skills) still open.
// [key in IDX.skills, address, name, what it counts in one plain sentence, explainer]
const SKILLS = [
  ['drafting', 'drafting', 'Drafting', 'What his picks gave, beyond what their slots usually do.', 'drafting'],
  ['second-round finds', 'second-round', 'Second-round finds', 'Value found after pick 30. Misses there cost nothing here.', 'second_round'],
  ['trades', 'trading', 'Trading', 'What came back in his trades, less what he sent away.', 'trades_out'],
  ['free agency', 'signings', 'Signing players', 'What the players he signed gave the team before they left.', 'fa'],
  ['free agency against cost', 'signings-for-the-money', 'Signings for the money', 'What signings gave, beyond what their pay should buy. From 2005-06.', 'cost_fa'],
  ['re-signing and extensions', 'keeping', 'Keeping his own players', 'What the players he re-signed or extended went on to give.', 'resign'],
  ['re-signing against cost', 'keeping-for-the-money', 'Keeping players for the money', 'The same, beyond what their new pay should buy. From 2005-06.', 'cost_resign'],
  ['role players', 'role-players', 'Finding role players', 'Two-way, 10-day and Exhibit 10 signings, and second-round picks.', 'role'],
  ['coach hiring', 'coaches', 'Hiring coaches', 'Games won beyond the talent on the roster, under coaches he hired. Short stays are held close to zero.', 'coach'],
  ['holding', 'patience', 'Patience with young players', 'Keeping a young player where other GMs often traded him away and lost value.', 'holding'],
  ['deviation success', 'off-the-board', 'Going off the board', 'Passing on the best player available, against the next five on the board.', 'deviation'],
  ['fit picks', 'fit', 'Drafting for need', 'Passing on the best player available for a position the roster lacked.', 'fit'],
];
const skillOf = (slug) => SKILLS.find((k) => k[1] === slug && IDX.skills[k[0]]);
let SKILL = null;
const pressed = (id) => document.querySelector(`#${id} [aria-pressed="true"]`).dataset.v;
function leaders(h) {
  const v = /^-trades$/.test(h) ? 'trades' : 'skills';
  SKILL = h.startsWith('=') ? skillOf(decodeURIComponent(h.slice(1))) || null : null;
  $('l-skills').hidden = v !== 'skills'; $('l-trades').hidden = v !== 'trades';
  $('ltabs').querySelectorAll('button').forEach((b) => b.setAttribute('aria-selected', b.dataset.v === v));
  if (v === 'trades') return calls();
  STATE.sk = 25; return skillView();
}
const skillRows = (k, now) => IDX.skills[k].rows.filter((r) => !now || r.active);
const skillRow = (r, i, max) => `<div class="lr" data-g="${esc(r.file)}">${who(r, i + 1)}<b class="v">${sgn(r.value)}<i>wins</i></b><div class="lbar"><i class="${r.value < 0 ? 'neg' : ''}" style="width:${Math.max(0.5, Math.abs(r.value) / max * 100)}%"></i></div></div>`;
function skillView() {
  const now = pressed('skWho') === 'active';
  $('skGrid').hidden = !!SKILL; $('skOne').hidden = !SKILL;
  $('skNote').textContent = `Wins over ${now ? 'the job so far' : 'the whole job'}, as it turned out, weighted by his share of the credit. ${now ? 'GMs in charge now.' : 'Every GM job since 1979-80.'} No skill here has been shown to carry over from one job to the next, so read it as what happened.`;
  if (!SKILL) {
    $('skGrid').innerHTML = SKILLS.filter((k) => IDX.skills[k[0]]).map(([k, slug, name, what, x]) => {
      const L = skillRows(k, now), top = L.slice(0, 3), max = Math.max(...top.map((r) => Math.abs(r.value)), 1);
      return `<article class="skc"><h3>${name} ${info(x)}</h3><p>${what}</p>${top.map((r, i) => `<a class="skr" href="#g=${encodeURIComponent(r.file)}"><span class="rk">${i + 1}</span>${mark(r)}<span class="sn">${esc(r.name)}<i>${esc(team(r.team))}, ${span(r)}</i></span><b class="${sgcls(r.value)}">${sgn(r.value)}</b><u><s class="${r.value < 0 ? 'neg' : ''}" style="width:${Math.max(1, Math.abs(r.value) / max * 100)}%"></s></u></a>`).join('') || '<p class="cap">Nobody in office has one yet.</p>'}<a class="skm" href="#leaders=${slug}">All ${L.length}, best to worst</a></article>`;
    }).join('');
    return;
  }
  const [k, , name, what, x] = SKILL, rows = skillRows(k, now), worst = pressed('skEnd') === 'worst', max = Math.max(...rows.map((r) => Math.abs(r.value)), 1), n = STATE.sk;
  if (worst) rows.reverse();
  $('skName').innerHTML = `${name} ${info(x)}`; $('skWhat').textContent = `${what} ${rows.length} GM jobs.`;
  $('skillBoard').innerHTML = rows.slice(0, n).map((r, i) => skillRow(r, i, max)).join('');
  $('skMore').hidden = rows.length <= n; $('skMore').textContent = `Show all ${rows.length}`;
}
// every GM's trades in one job, a season: at the time against how they turned out (needs the 2.0.0 files)
function calls() {
  const rows = (IDX.skills.trades || { rows: [] }).rows.filter((r) => r.n >= 20 && r.at_time != null);
  $('callsNote').textContent = !rows.length ? 'Arrives with the next refresh of the data.' : `Wins a season from every trade in one job. Coloured dots are in office now: navy came out ahead, gold behind. Distances are square roots, so the middle can be read. ${rows.length} jobs with 20 or more trades, seasons to come at today's projection.`;
  if (!rows.length) return;
  const J = rows.map((r) => ({ ...r, a: r.at_time / r.seasons, o: r.value / r.seasons }));
  const far = (r) => Math.hypot(r.a, r.o) * (r.active ? 3 : 1);
  scatter('cs', J.map((r) => ({ a: r.a, o: r.o, n: r.name, h: r.name, s: `${r.team_name || r.team}, ${span(r)}, ${r.n} trades`, face: logoUrl(code3(r.team)), dim: !r.active, w: far(r), unit: ' a season', go: `g=${encodeURIComponent(r.file)}&tab=trades`, gt: 'See his trades' })), 520, null, "Each GM's trades, at the time against how they turned out");
  const L = J.filter((r) => pressed('csWho') === 'all' || r.active).sort((a, b) => b.o - a.o), m = Math.max(...L.map((r) => Math.max(Math.abs(r.a), Math.abs(r.o))), 1);
  const bar = (l, v) => `<div class="db"><span>${l}</span><div class="dv"><i class="${v < 0 ? 'neg' : ''}" style="${v < 0 ? 'right' : 'left'}:50%;width:${Math.max(0.4, Math.abs(v) / m * 50)}%"></i></div><b>${sgn(v)}</b></div>`;
  $('callsList').innerHTML = L.slice(0, STATE.cs).map((r, i) => `<div class="lr two-b" data-g="${esc(r.file)}">${who(r, i + 1)}<div class="dbs">${bar('At the time', r.a)}${bar('In hindsight', r.o)}</div></div>`).join('');
  $('csMore').hidden = L.length <= STATE.cs; $('csMore').textContent = `Show all ${L.length}`;
}
function leadersStart() {
  seg('skWho', () => skillView()); seg('skEnd', () => skillView()); seg('csWho', () => calls());
  $('ltabs').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) location.hash = b.dataset.v === 'trades' ? 'leaders-trades' : 'leaders'; });
  $('skMore').addEventListener('click', () => { STATE.sk = Infinity; skillView(); });
  $('csMore').addEventListener('click', () => { STATE.cs = Infinity; calls(); });
}
