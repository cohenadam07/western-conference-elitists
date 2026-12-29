// ---------------------------------------------------------------- two front offices, side by side
// #compare=<gm>,<gm>: any two people, each as <file> or, for a job that is not the one his page opens on, <file>@<team>-<first day>.
// The same rows for both, from the two cards (/gms/g/*.json). Navy is the left one and gold the right, on every line.
let VS = [];
const mainJob = (g) => { const i = g.spells.findIndex((s) => s.active); return i < 0 ? g.spells.length - 1 : i; };
const jobKey = (s) => `${s.team}-${s.start}`;
const vsPart = (x) => x.file + (x.i === mainJob(x.g) ? '' : `@${jobKey(x.s)}`);
const vsHash = (a, b) => `#compare=${a},${b}`;
// who stands next to a job on the board it belongs to: those in office with each other, everyone else all-time
function beside(file, key) {
  const row = (r) => r.file === file && (!key || jobKey(r) === key), act = IDX.boards.active, B = act.some(row) ? act : IDX.boards.all, i = B.findIndex(row);
  const other = (r) => r && r.file !== file && r;
  return (other(B[i + 1]) || other(B[i - 1]) || B.find((r) => r.file !== file)).file;
}
function compare(q) {
  let [a, b] = q.split(',').map((x) => decodeURIComponent(x || ''));
  if (!a) a = IDX.boards.active[0].file;
  if (!b) b = beside(...a.split('@'));
  const one = (p) => { const [file, key] = p.split('@'); return load(`g/${file}.json`).then((g) => { let i = key ? g.spells.findIndex((s) => jobKey(s) === key) : -1; if (i < 0) i = mainJob(g); return { file, g, i, s: g.spells[i] }; }); };
  return covered('head bars*2', 'Loading both front offices', Promise.all([one(a), one(b)])).then((v) => { if (location.hash.slice(1, 8) !== 'compare') return; VS = v; versus(); })
    .catch(() => { VS = []; $('vsHeads').innerHTML = `<p class="cap vx">Those two could not be loaded. <a href="#compare">Start again</a>.</p>`; $('vsBar').hidden = true; $('vsRows').innerHTML = ''; });
}
// one skill a season over every job, with a line for each of the two
function strip2(xs, u, v) {
  if (!xs || xs.length < 20) return '';
  const q = (p) => xs[Math.floor(p * (xs.length - 1))], V = [u, v].filter((z) => z != null), lo = Math.min(q(0.02), 0, ...V), hi = Math.max(q(0.98), 0, ...V), x = (z) => (1 + 98 * (z - lo) / ((hi - lo) || 1)).toFixed(2);
  const ln = (z, a, b, st) => `<line x1="${x(z)}" x2="${x(z)}" y1="${a}" y2="${b}" vector-effect="non-scaling-stroke" ${st}/>`;
  return `<svg viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true">${xs.filter((z) => z >= lo && z <= hi).map((z) => ln(z, 9, 23, 'stroke="#8A93A0" stroke-opacity=".4"')).join('')}${ln(0, 3, 29, 'stroke="#191B1F" stroke-opacity=".55" stroke-dasharray="2 2"')}` +
    `${v == null ? '' : ln(v, 1, 31, `stroke="${PICKS}" stroke-width="6"`)}${u == null ? '' : ln(u, 1, 31, `stroke="${NAVY}" stroke-width="6"`)}</svg>`;
}
// after pay: the sum on the Trades tab, for one job
function afterPay(x) {
  const D = x.g.decisions.filter((d) => d.team === x.s.team && d.date >= (x.s.credited_from || x.s.start) && (!x.s.end || d.date <= x.s.end) && /^(trade|sign-and-trade)$/.test(d.type)), P = D.filter((d) => d.after_pay != null);
  return P.length ? { v: P.reduce((a, d) => a + d.after_pay * d.weight, 0), n: P.length } : null;
}
function versus() {
  const [A, B] = VS, K = '0.05', S = VS.map((x) => x.s), n = S.map((s) => Math.max(s.seasons, 0.5)), X = IDX.spread || {};
  const names = last(A.g.name) === last(B.g.name) ? [A.g.name, B.g.name] : [last(A.g.name), last(B.g.name)];
  document.title = `${A.g.name} and ${B.g.name}, side by side — NBA GM Savant — WCE Hoops`;
  $('vsHeads').innerHTML = VS.map((x, k) => `<div class="vh"><div class="vm">${mark(x.s)}</div><h2 class="vn"><a href="#g=${encodeURIComponent(x.file)}">${esc(x.g.name)}</a></h2>
    ${x.g.spells.length > 1 ? `<label><span class="sr">Which job</span><select class="vj" data-k="${k}">${x.g.spells.map((s, i) => `<option value="${i}"${i === x.i ? ' selected' : ''}>${esc(code3(s.team))} ${span(s)}</option>`).join('')}</select></label>` : `<p class="vt">${esc(x.s.team_name || team(x.s.team))}, <span class="nw">${span(x.s)}</span></p>`}
    <button class="chip" type="button" data-vs="${k}" aria-expanded="false" aria-controls="vsFind">Change</button></div>`).join('');
  $('vsBar').hidden = false; $('vsBar').innerHTML = names.map((t) => `<b>${esc(t)}</b>`).join('');
  $('vsFind').hidden = true;
  // a row: its name, the two figures (the higher in bold where higher is better), one line under each, and what is drawn below
  const cell = (c, o, plain) => `<div class="vc${!plain && c && o && c.n != null && o.n != null && c.n > o.n && c.v !== o.v ? ' up' : ''}">${c && c.p != null ? track(c.p) : ''}<b class="rv">${c ? c.v : '—'}</b><span class="ts">${c && c.t ? c.t : ''}</span></div>`;
  const row = (name, k, c, { draw = '', plain = false } = {}) => `<div class="vr"><div class="name">${name} ${info(k)}</div><div class="v2">${cell(c[0], c[1], plain)}${cell(c[1], c[0], plain)}</div>${draw}</div>`;
  const each = (f) => VS.map((x, i) => f(x.s, i, x));
  const rank = (p, v, t) => (p == null ? { v: 'Not ranked', t: '' } : { p, n: p, v, t });
  const a = (v, i, all) => (v == null ? null : { n: v / n[i], v: sgn(v / n[i]), t: all ? all(v) : `${sgn(v)} in all` });
  const d = (s) => s.detail || {}, skill = (name, k, f, xs, t) => { const v = S.map(f); return row(name, k, v.map((q, i) => a(q, i, t && t(S[i]))), { draw: strip2(xs, ...v.map((q, i) => (q == null ? null : q / n[i]))) }); };
  const tr = (s) => (d(s).trades && d(s).trades.n ? d(s).trades : {}), many = (s) => (v) => `${sgn(v)} in all, ${tr(s).n} trade${tr(s).n === 1 ? '' : 's'}`;
  const atTime = ((IDX.skills.trades || { rows: [] }).rows).filter((r) => r.at_time != null && r.seasons >= 2).map((r) => r.at_time / r.seasons).sort((p, q) => p - q);
  const pay = VS.map(afterPay);
  const done = (s) => (s.season_ranks || []).filter((r) => !r.so_far), c = (s) => s.context || {};
  const top10 = each((s) => { const L = done(s); return L.length ? { n: L.filter((r) => r.rank <= 10).length / L.length, v: `${L.filter((r) => r.rank <= 10).length} of ${L.length}`, t: ((q) => `best ${ord(q.rank)}, ${seasonOf(q.season)}`)(L.reduce((p, r) => (r.rank <= p.rank ? r : p))) } : { v: '—', t: 'no finished season' }; });
  const G = [
    ['Where the jobs rank', `Percentiles are against ${poolOf('all')}. The top line ranks the two together.`,
      row(halves() ? 'Rank, in hindsight' : 'Rank', 'blended', each((s, i, x) => { const q = standing(x.file, s, HOW0()); return q ? { n: -q.n, v: ord(q.n), t: `of ${q.of} GM jobs` } : { v: 'Not ranked', t: '' }; })) +
      row('Wins added', halves() ? 'gva_turned_out' : 'gva', each((s, i, x) => rank((standing(x.file, s, HOW0(), 'all', 'points') || {}).pct, sgn(seen(s).gva), `${sgn(seen(s).gva / Math.max(s.seasons, 0.25))} a season`))) +
      row('Titles added', halves() ? 'titles_turned_out' : 'titles_added', each((s, i, x) => rank((standing(x.file, s, HOW0(), 'all', 'titles') || {}).pct, tt(seen(s).titles), ''))) +
      (halves() ? row('Rank, blended', 'gva', each((s, i, x) => { const q = standing(x.file, s, 'both'); return q ? { n: -q.n, v: ord(q.n), t: `of ${q.of} GM jobs` } : { v: 'Not ranked', t: '' }; })) + row('Rank, at the time', 'moves_then', each((s, i, x) => { const q = standing(x.file, s, 'at_time'); return q ? { n: -q.n, v: ord(q.n), t: `of ${q.of} that can be ranked` } : { v: 'Not ranked', t: 'too many moves before projections begin' }; })) : '') +
      (each((s) => s.on_the_day).every((o) => o) ? row('His moves, at the time', 'moves_then', each((s) => (s.on_the_day.ranked ? { n: s.on_the_day.points, v: sgn(s.on_the_day.points), t: 'as projected that day' } : { v: '—', t: 'too many before projections begin' }))) : '') +
      row('Seasons in the top ten', 'season_rank', top10)],
    ['Where the value came from', 'Wins a season. On the lines, each grey mark is one GM job of two or more seasons and the dashes are zero.',
      skill('Drafting', 'drafting', (s) => (d(s).drafting && d(s).drafting.picks ? d(s).drafting.over_slot : null), X.drafting, (s) => (v) => `${sgn(v)} in all, ${d(s).drafting.picks} pick${d(s).drafting.picks === 1 ? '' : 's'}`) +
      skill('Trades, at the time', 'trades_at', (s) => tr(s).at_time, atTime, many) + skill('Trades, turned out', 'trades_out', (s) => tr(s).turned_out, X.trades, many) +
      row('Trades, after pay', 'after_pay', pay.map((p, i) => p && a(p.v, i, (v) => `${sgn(v)} in all, ${p.n} trades from July 2005`) || { v: '—', t: 'counted from July 2005' })) +
      skill('Free agency', 'fa', (s) => (d(s).free_agency ? d(s).free_agency.stars + d(s).free_agency.role : null), X.fa)],
    ['Titles', '', row('Titles won', 'titles_won', each((s) => ({ n: s.titles_won, v: tw(s.titles_won), t: `of ${tn(s.titles_expected)} expected` }))) +
      row('Playoff luck', 'playoff_luck', each((s) => ({ v: tt(s.playoff_luck), t: 'won minus expected' })), { plain: true })],
    ['What the job came with', 'For context. None of it is in the grade but the roster and picks, which are counted against wins added.',
      row('Seasons in charge', 'per_season', each((s) => ({ v: s.seasons.toFixed(1), t: s.active ? 'so far' : '' })), { plain: true }) +
      row('Roster and picks on day one', 'inherited', each((s) => ({ v: num(s.inherited[K]), t: 'wins, ten seasons ahead' })), { plain: true }) +
      row('Market', 'context', each((s) => ({ v: c(s).market_rank ? ord(c(s).market_rank) : '—', t: c(s).market_rank ? `largest of ${c(s).market_of}` : 'not measured by Nielsen' })), { plain: true }) +
      row('Stars signed before', 'context', each((s) => ({ v: c(s).stars_before == null ? '—' : c(s).stars_before, t: c(s).stars_before == null ? 'counted for jobs from 2001-02 on' : `average team ${c(s).stars_average}` })), { plain: true })],
  ];
  $('vsRows').innerHTML = G.map(([h, sub, rows]) => `<h3 class="sh">${h}</h3>${sub ? `<p class="sub">${sub}</p>` : ''}${rows}`).join('');
  $('vsNote').textContent = `The higher of the two is in bold where higher is better.${S[0].active === S[1].active ? '' : ' One job is finished; the other is still going and counts what has happened so far, with the seasons ahead on projection. The at the time row puts both on projection.'}${S.some((s) => s.short) ? ' A job under two finished seasons can still move a long way.' : ''}`;
}
function vsStart() {
  search('vsq', 'vsRes', (f) => { const k = +$('vsFind').dataset.k; location.hash = vsHash(...VS.map((x, i) => (i === k ? f : vsPart(x)))); });
  $('vsHeads').addEventListener('click', (e) => {
    const b = e.target.closest('[data-vs]'); if (!b) return;
    const box = $('vsFind'), open = box.hidden || box.dataset.k !== b.dataset.vs;
    box.hidden = !open; box.dataset.k = b.dataset.vs;
    $('vsHeads').querySelectorAll('[data-vs]').forEach((x) => x.setAttribute('aria-expanded', open && x === b));
    if (open) { $('vsq').placeholder = `Someone in place of ${last(VS[+b.dataset.vs].g.name)}`; $('vsq').focus(); }
  });
  $('vsHeads').addEventListener('change', (e) => { const j = e.target.closest('.vj'); if (!j) return; const k = +j.dataset.k; location.hash = vsHash(...VS.map((x, i) => vsPart(i === k ? { ...x, i: +j.value, s: x.g.spells[+j.value] } : x))); });
}
