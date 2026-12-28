// This season's title chance: the plain average of our simulation and the betting markets', with both beneath it (Adam, Dec 27
// and 28 2026: 20% for Boston was too bold). For show only: no grade, rank or what-if reads the average or the markets' figure.
// /contract-value/market.json is written once a day by contract_value/market.py for the Value tab, and this page reads the same
// file; without it only ours shows.
let MARKET;        // undefined until asked for, null when there is none
// The same rules as marketOdds() and titleNow() in public/savant-paid.js, word for word in what they decide (tools/savant-gm/market.mjs
// runs both): this season's board, no more than three days old, with this team on it; and half ours, half theirs.
function marketOdds(M, team, season, now) {
  const day = M && M.teams && M.season === season && Date.parse(M.day + 'T00:00:00Z'), v = day ? M.teams[team] : null;
  return v == null || !(now - day < 4 * 864e5) ? null : { odds: v, day: M.day, books: M.books, source: M.source, url: M.url };
}
function titleNow(ours, M, team, season, now) {
  if (ours == null) return null;
  const m = marketOdds(M, team, season, now);
  return { odds: m ? (ours + m.odds) / 2 : ours, ours, market: m };
}
// the seasons' title chances as the page shows them: the one being played as above, and only for the man in charge now
function titleShown(s) {
  return Object.entries(s.title_chances || {}).map(([y, q]) => [y, +y > playedTo() && s.active ? titleNow(q, MARKET, code3(s.team), seasonOf(y), Date.now()).odds : q]);
}
function nowOdds(s, back) {
  const Y = Object.keys(s.title_chances || {}).find((y) => +y > playedTo()), ours = s.active && Y ? s.title_chances[Y] : null;
  const n = titleNow(ours, MARKET, code3(s.team), seasonOf(Y), Date.now()), m = n && n.market, top = n ? Math.max(n.ours, m ? m.odds : 0) : 0;
  const day = m && new Date(m.day + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  const row = (k, v, c) => `<div class="no-r"><span>${k}</span><span class="no-t"><i class="${c}" style="width:${(100 * v / Math.max(0.25, top)).toFixed(1)}%"></i></span><b>${place(v)}</b></div>`;
  document.querySelectorAll('.nowodds').forEach((el) => {
    el.hidden = top < 0.005;
    el.innerHTML = el.hidden ? '' : `<h3 class="sh">${esc(team(s.team))}'s title chance, ${seasonOf(Y)}</h3><p class="no-b"><b>${place(n.odds)}</b> <span>${m ? 'The average of our simulation and the betting markets.' : 'From our simulation of the season.'}</span></p>${m ? row('Our simulation', n.ours, 'us') + row(`Betting markets, ${day}`, m.odds, 'mk') +
      `<details class="fold"><summary>About the betting number</summary><p>The middle of ${esc(m.books.join(', ').replace(/, ([^,]*)$/, ' and $1'))} on ${day}, with the bookmakers' cut taken out, from <a href="${esc(m.url)}" target="_blank" rel="noopener">${esc(m.source)}</a>. Our simulation does not use it, and no grade or rank here does.</p></details>` : ''}`;
  });
  document.querySelectorAll('.nowsim').forEach((el) => { el.hidden = !m || top < 0.005; });      // the what-if chart is ours alone
  if (ours == null || MARKET !== undefined || back) return;
  fetch('/contract-value/market.json').then((r) => (r.ok ? r.json() : null)).catch(() => null).then((M) => { MARKET = M; if (!CUR) return; nowOdds(CUR.spells[SPELL], true); if (M && TAB === 'over') timeline(CUR.spells[SPELL]); });
}
