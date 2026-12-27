// This season's title chance, ours and the betting markets', side by side (Adam, Dec 27 2026). The markets' figure is shown and
// used in nothing: no grade, rank or chart reads it. /contract-value/market.json is written once a day by
// contract_value/market.py for the Value tab, and this page reads the same file; without it only ours shows.
let MARKET;        // undefined until asked for, null when there is none
// The same rule as marketOdds() in public/savant-paid.js, word for word in what it decides (tools/savant-gm/market.mjs runs both):
// this season's board, no more than three days old, with this team on it.
function marketOdds(M, team, season, now) {
  const day = M && M.teams && M.season === season && Date.parse(M.day + 'T00:00:00Z'), v = day ? M.teams[team] : null;
  return v == null || !(now - day < 4 * 864e5) ? null : { odds: v, day: M.day, books: M.books, source: M.source, url: M.url };
}
function nowOdds(s, back) {
  const Y = Object.keys(s.title_chances || {}).find((y) => +y > playedTo()), ours = s.active && Y ? s.title_chances[Y] : null, at = document.querySelectorAll('.nowodds');
  const m = ours == null ? null : marketOdds(MARKET, code3(s.team), seasonOf(Y), Date.now()), top = Math.max(ours || 0, m ? m.odds : 0);
  const day = m && new Date(m.day + 'T12:00:00').toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  const row = (k, v, c) => `<div class="no-r"><span>${k}</span><span class="no-t"><i class="${c}" style="width:${(100 * v / Math.max(0.25, top)).toFixed(1)}%"></i></span><b>${place(v)}</b></div>`;
  at.forEach((el) => {
    el.hidden = top < 0.005;
    el.innerHTML = el.hidden ? '' : `<h3 class="sh">${esc(team(s.team))}'s title chance, ${seasonOf(Y)}</h3>${row('Our model', ours, 'us')}${m ? row(`Betting markets, ${day}`, m.odds, 'mk') +
      `<details class="fold"><summary>About the betting number</summary><p>The middle of ${esc(m.books.join(', ').replace(/, ([^,]*)$/, ' and $1'))} on ${day}, with the bookmakers' cut taken out, from <a href="${esc(m.url)}" target="_blank" rel="noopener">${esc(m.source)}</a>. Our number does not use theirs, and no grade or rank here does.</p></details>` : ''}`;
  });
  if (ours == null || MARKET !== undefined || back) return;
  fetch('/contract-value/market.json').then((r) => (r.ok ? r.json() : null)).catch(() => null).then((M) => { MARKET = M; if (CUR) nowOdds(CUR.spells[SPELL], true); });
}
