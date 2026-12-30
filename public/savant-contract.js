/* savant-contract.js — the Contract tab on NBA Savant's player card (Contract tab, Module 5).
   The card gets two tabs, Profile (the card as it was) and Contract. The Contract tab fetches one small file per
   player (/contracts/p/<nba id>.json, built by pipeline/basketball/contracts/build_tab.py) when it is opened.
   Laid out to be read on a phone (Adam, Dec 28, 2026): the deal in one line and three numbers, then each question with its
   answer, one row a season, nothing that scrolls sideways. Tapping a season shows where its number comes from. The CBA rules
   behind a sentence are in the one line at the bottom that opens. Nothing here estimates: a number not on file says so. */
(function () {
  'use strict';
  var CACHE = {}, META = null, open = false, shownFor = null, askedFor = null;
  var TAGLAB = {cba: 'set by the CBA', rule_confirmed: 'rule-confirmed', two_source: 'two sources', rule_supported: 'rule-supported',
    hand_checked: 'hand-checked', auto_switched: 'updated after a move', reported: 'one source', disputed: 'disputed', not_available: 'not available'};

  function safeUrl(u) { return /^(https?:\/\/|\/)/.test(String(u || '')) ? u : null; }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function $m(v) { return v == null ? null : '$' + Math.round(v).toLocaleString('en-US'); }
  function $short(v) { if (v == null) return null; var a = Math.abs(v); return (v < 0 ? '−' : '') + (a >= 1e6 ? '$' + (a / 1e6).toFixed(a >= 1e8 ? 0 : 1) + 'M' : '$' + Math.round(a / 1e3) + 'K'); }
  function pct(v) { return v == null ? null : (100 * v).toFixed(1) + '%'; }
  function ord(n) { var s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); }
  function na(t) { return '<span class="ct-na">' + esc(t || 'not available') + '</span>'; }
  // a number we are waiting on: a hollow ring and a few quiet words; tapping them says what for. One treatment everywhere
  // (the same ring on GM Savant's cap outlook), never a box or a warning color: the number is late, nothing is broken.
  var RING = '<i class="ct-ring" aria-hidden="true"></i>';
  function waiting(label, bodyHtml) {
    return '<button type="button" class="ct-wait" aria-expanded="false">' + RING + '<span>' + esc(label) + '</span></button><div class="ct-src">' + bodyHtml + '</div>';
  }
  function missingLines(list) {
    return list.map(function (m) {
      return '<div><b>' + esc(m.player) + ':</b> ' + esc(m.short || m.reason || 'salary not yet reported') + '.' + (m.since && !/^waived/.test(m.short || '') ? ' <span class="ct-faint">Missing since ' + esc(niceDate(m.since)) + '.</span>' : '') + '</div>';
    }).join('');
  }
  // what the floor settles, then what it leaves open
  var ATLEAST = {'over the cap': 'over the cap, the tax line not settled yet', taxpayer: 'over the tax, the first apron not settled yet',
    'first apron': 'over the first apron, the second not settled yet', 'second apron': 'over the second apron', 'under the cap': 'cap position not settled yet'};
  function niceDate(d) {
    if (!d) return null; var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(d); if (!m) return d;
    return ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m[2] - 1] + ' ' + (+m[3]) + ', ' + m[1];
  }
  function srcBody(row, first) {
    var h = '<div class="ct-src">' + (first || '');
    if (row.figure_basis) h += '<div><b>This number:</b> ' + esc(row.figure_basis) + '.</div>';
    if (row.reason) h += '<div><b>Why it differs from a listed figure:</b> ' + esc(row.reason) + '.</div>';
    if (row.note) h += '<div>' + esc(row.note) + '.</div>';
    if (row.partial) h += '<div><b>Partial:</b> ' + esc(row.partial) + '.</div>';
    (row.sources || []).forEach(function (s) {
      h += '<div>' + esc(s.source) + ': ' + (s.value == null ? 'no figure' : esc($m(s.value)))
        + (safeUrl(s.url) ? ' · <a href="' + esc(s.url) + '" target="_blank" rel="noopener">source</a>' : '') + '</div>';
    });
    if (!(row.sources || []).length) h += '<div>No source lists this salary' + (row.tag === 'not_available' && row.option !== undefined ? ' yet' : '') + '.</div>';
    if (row.tag === 'not_available') return h + (row.checked ? '<div class="ct-faint">Checked ' + esc(niceDate(row.checked)) + '.</div>' : '') + '</div>';
    h += '<div class="ct-faint">' + esc(TAGLAB[row.tag] || row.tag) + (META && META.tags[row.tag] ? ': ' + esc(META.tags[row.tag]) : '')
      + (row.checked ? ' · checked ' + esc(niceDate(row.checked)) : '') + '</div></div>';
    return h;
  }
  // ---------------------------------------------------------------- small parts
  function $nice(v) { return v == null ? null : $short(v).replace(/\.0M$/, 'M'); }
  function up1(t) { t = String(t || ''); return t.charAt(0).toUpperCase() + t.slice(1); }
  function count(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }
  function card(cls, title, body) { return body ? '<section class="ct-card ' + cls + '">' + (title ? '<h3>' + title + '</h3>' : '') + body + '</section>' : ''; }
  // the team's mark: its logo, or its letters where the logo would be another era's (Seattle is not Oklahoma City)
  var OLD = {SEA: 1, NJN: 1, VAN: 1, WSB: 1, KCK: 1, NOH: 1, NOK: 1, CHH: 1, SDC: 1}, SAME = {BRK: 'BKN', CHO: 'CHA', PHO: 'PHX'};
  function mark(code) {
    code = String(code || ''); var c = SAME[code] || code, n = typeof NBA_TEAM_ID !== 'undefined' && !OLD[code] ? NBA_TEAM_ID[c] : null;
    return '<span class="ct-mk" aria-hidden="true"><i>' + esc(c) + '</i>' + (n ? '<img src="https://cdn.nba.com/logos/nba/' + n + '/primary/L/logo.svg" alt="" loading="lazy" onload="this.parentNode.classList.add(\'on\')" onerror="this.remove()">' : '') + '</span>';
  }
  function ageIn(season) { try { return typeof cur !== 'undefined' && cur && cur.birthdate ? rowAge(cur, season) : null; } catch (err) { return null; } }
  // the league's honors that season, as on his Profile; our own All-Savant teams stay there
  function honors(id, season) {
    if (typeof AWARDS === 'undefined' || !AWARDS || !AWARDS.players) return [];
    var got = (AWARDS.players[String(id)] || {})[season] || [];
    return (typeof ACC_ORDER !== 'undefined' ? ACC_ORDER.filter(function (c) { return got.indexOf(c) >= 0; }) : got).map(function (c) { return ACC_SHORT[c] || c; });
  }
  var KIND = {extension: 'Extension', rookie_scale: 'Rookie deal', veteran: 'Veteran contract', minimum: 'Minimum contract', 'two-way': 'Two-way contract', 'free agent': 'Free agent deal', 'multi-year': 'Multi-year deal',
    contract: 'Contract', '10-day': '10-day contract', 'exhibit 10': 'Training camp deal', 'rest of season': 'Rest of the season', rest_of_season: 'Rest of the season'};
  // CBA rules used by a sentence are kept for the list at the bottom, each once
  var USED = [];
  function use(rules) { (rules || []).forEach(function (r) { if (!USED.some(function (u) { return u.cba === r.cba && u.section === r.section && u.plain === r.plain; })) USED.push(r); }); }

  // one season: when, where, how much of it, and the exact number. The whole row opens its sources
  function season(d, y, o) {
    var bits = [], v = y.two_way ? y.two_way_pay : y.salary, age = o.age === false ? null : ageIn(y.season), sh = y.share_of_cap != null ? y.share_of_cap : null, est = sh == null && y.share_projected;
    if (est) sh = est.share;
    if (y.option && !(o.now && /^exercised/.test(y.option_status || ''))) bits.push(y.option_status && y.option_status.indexOf('exercised') === 0 ? up1(y.option) + ' option, picked up' : {player: 'His option', team: 'Team option', mutual: 'Option both must agree to'}[y.option] || up1(y.option) + ' option');
    if (o.starts === y.season) bits.push('Extension starts');
    if (y.guarantee) bits.push(up1(y.guarantee));
    if (y.two_way) bits.push('Two-way, not on the cap');
    if (y.dead_money) bits.push('Dead money');
    if (y.amnesty) bits.push('Amnestied: not on the cap');
    if (y.excluded) bits.push('Not on the cap (career-ending injury)');
    if (y.partial) bits.push('Part of the season');
    var hon = o.honors ? honors(d.id, y.season) : [], warn = y.tag === 'disputed' ? (y.marker === 'flag' ? 'Sources far apart' : 'Sources differ') : '';
    var note = (age != null && !o.again ? '<span>Age ' + age + '</span>' : '') + (bits.length ? '<span>' + esc(bits.join('. ')) + '</span>' : '') + (hon.length ? '<span class="h">' + esc(hon.slice(0, 2).join(', ') + (hon.length > 2 ? ' +' + (hon.length - 2) : '')) + '</span>' : '') + (warn ? '<span class="' + (y.marker === 'flag' ? 'w2' : 'w') + '">' + warn + '</span>' : '');
    var money = v != null ? esc($m(v)) : o.live ? RING + ' <span class="ct-na">not yet reported</span>' : na();
    var first = (hon.length > 2 ? '<div><b>That season:</b> ' + esc(hon.join(', ')) + '.</div>' : '')
      + (est ? '<div><b>Share of the cap:</b> ' + esc(pct(est.share)) + ' of a projected ' + esc($short(est.cap)) + ' cap. At most ' + esc($short(est.ceiling)) + ' under the 10% limit, which would make it ' + esc(pct(est.share_at_ceiling)) + '. Reported ' + esc(niceDate(est.reported)) + (safeUrl(est.source) ? ' · <a href="' + esc(est.source) + '" target="_blank" rel="noopener">source</a>' : '') + '.</div>' : '');
    if (est) use(est.rules);
    return '<div class="ct-yr' + (o.now ? ' now' : '') + '"><button type="button" class="ct-tap" aria-expanded="false"><b class="s">' + esc(o.again ? '' : y.season) + '</b>' + mark(y.team_code || y.team)
      + '<span class="b" aria-hidden="true">' + (v ? '<i' + (y.option && (y.option_status || '').indexOf('exercised') !== 0 ? ' class="o"' : '') + ' style="width:' + Math.max(1.5, 100 * v / o.max).toFixed(1) + '%"></i>' : '') + '</span>'
      + '<b class="m">' + money + '</b><span class="t">' + note + '</span><small>' + (sh != null && !y.two_way ? (est ? '~' : '') + esc(pct(sh)) + ' of cap' : v != null && !y.two_way && y.cap_set === false ? 'cap not set yet' : '') + '</small></button>' + srcBody(y, first) + '</div>';
  }
  function most(d) { return Math.max.apply(null, [].concat.apply([], [d.years, d.history].concat(d.dead_money_elsewhere.map(function (x) { return x.years; }))).map(function (y) { return y.salary || y.two_way_pay || 0; }).concat(1)); }

  // ---------------------------------------------------------------- the cards
  // why his own salary is missing: the line his team's flag gives for him, or that no source lists it
  function own(d) {
    var mine = ((d.team_line || {}).missing || []).filter(function (m) { return m.player === d.name; });
    return mine.length ? missingLines(mine).replace(/^<div><b>.*?<\/b> (.)/, function (x, c) { return '<div>' + c.toUpperCase(); }) : '<div>No source lists this salary yet.</div>';
  }
  // what another team still pays him this season, after a waiver. Seasons the league struck (`why`) are on a cap and never reach him
  function alsoNow(d) { return [].concat.apply([], d.dead_money_elsewhere.filter(function (x) { return !x.why; }).map(function (x) { return x.years.filter(function (y) { return y.season === d.season && y.salary != null; }); })); }
  // everything on file he has been paid, this season's included; dead money after a waiver was paid to him too
  function career(d) {
    var got = {}, sum = 0, c = d.current;
    d.history.forEach(function (r) { if (r.salary != null) { sum += r.salary; got[r.season] = 1; } });
    if (c && c.salary != null) { sum += c.salary; got[d.season] = 1; }
    alsoNow(d).forEach(function (y) { sum += y.salary; got[d.season] = 1; });
    var gone = (d.played || []).filter(function (p) { return !got[p[0]] && p[0] < d.season; }).length;
    return {sum: sum, n: Object.keys(got).length, gone: gone};
  }
  /* His deal's length and total: as reported, or added up from its seasons where every one of them is on file (a rookie deal, a deal signed for
     this season on, or an extension that has not started). Otherwise neither is said. */
  function deal(d) {
    var c = d.current, x = d.contracts.filter(function (q) { return q.current && q.signed === (c || {}).signed; })[0] || d.contracts.filter(function (q) { return q.current; })[0] || {}, out = {kind: KIND[(c || {}).type] || '', years: x.years, total: x.total}, m, a;
    if (x.start && x.start > d.season) out.starts = x.start;      // an extension has its own line and terms, so it says here when it starts (B502)
    if (!c || (x.years && x.total) || c.type === 'two-way') return out;
    m = d.extension && d.extension.status === 'already extended' && /(\d+) seasons?, starting (\d{4}-\d\d)/.exec(d.extension.reason || '');
    if (m) { out.starts = m[2]; a = d.years.filter(function (y) { return y.season >= m[2]; }); if (a.length !== +m[1]) a = []; }
    else if (c.type === 'rookie_scale' || (c.type === 'minimum' && x.start === d.season)) {
      a = d.history.filter(function (r) { return x.start && r.season >= x.start && !r.dead_money; }).concat(d.years);
      if (!x.start || a.length !== +d.years[d.years.length - 1].season.slice(0, 4) - x.start.slice(0, 4) + 1) a = [];
    }
    if (a && a.length && a.every(function (y) { return y.salary != null; })) { out.years = a.length; out.total = a.reduce(function (t, y) { return t + y.salary; }, 0); }
    return out;
  }
  function top(d) {
    var c = d.current, k = career(d), S = [], dl = deal(d), h;
    function stat(lab, val, sub) { S.push('<div><span>' + esc(lab) + '</span><b>' + val + '</b>' + (sub ? '<small>' + sub + '</small>' : '') + '</div>'); }
    if (!c) {
      if (k.n) stat('Career pay on file', esc($nice(k.sum)), count(k.n, 'season'));
      return card('ct-top', '', '<p class="ct-big">No contract this season</p><p class="ct-sub">Nothing on file for ' + esc(d.season) + '. What he was paid before is below.</p>' + (S.length ? '<div class="ct-three">' + S.join('') + '</div>' : ''));
    }
    h = '<p class="ct-team">' + mark(c.team) + esc(c.team_name || c.team) + '</p><p class="ct-big">' + (dl.years && dl.total ? esc(count(dl.years, 'year') + ', ' + $nice(dl.total)) : dl.kind ? esc(dl.kind) : c.salary != null ? esc($nice(c.salary)) + ' this season' : 'Under contract') + '</p>';
    var sub = [dl.years && dl.total ? dl.kind : '', c.signed ? 'signed ' + niceDate(c.signed) : '', dl.starts ? 'starts in ' + dl.starts : ''].filter(Boolean).join(', ');
    h += sub ? '<p class="ct-sub">' + esc(up1(sub)) + '</p>' : '';
    if (c.type === 'two-way') stat('This season', c.two_way_pay ? esc($nice(c.two_way_pay)) : 'two-way', 'not on the cap');
    else stat('This season', c.salary == null ? waiting('not yet reported', own(d)) : esc($nice(c.salary)), c.rank_league ? '#' + c.rank_league[0] + ' in the NBA' + (c.rank_position ? '<br>#' + c.rank_position[0] + ' ' + esc(c.rank_position[2].toLowerCase()) : '') : '');
    if (c.dollars_left != null) stat('Left on the deal', esc($nice(c.dollars_left)), c.years_left === 1 ? 'this season' : count(c.years_left, 'season') + ',<br>this one included');
    else if (c.years_left != null) stat('Left on the deal', count(c.years_left, 'season'), '');
    if (k.n) stat('Career pay', esc($nice(k.sum)), count(k.n, 'season') + '<br>on file');
    h += '<div class="ct-three">' + S.join('') + '</div>';
    if (c.salary != null && c.share_of_cap != null) h += '<div class="ct-share"><p><span>His share of the salary cap</span><b>' + esc(pct(c.share_of_cap)) + '</b></p><div class="ct-track" role="img" aria-label="' + esc(pct(c.share_of_cap)) + ' of the ' + esc($short(c.cap)) + ' cap"><i style="width:' + (100 * c.share_of_cap).toFixed(1) + '%"></i></div></div>';
    return card('ct-top', '', h);
  }
  // a league ruling that changed his contract (Gary Trent Jr., Dec 19 2026)
  function ruling(d) {
    var r = d.ruling;
    return r ? '<p class="ct-ln">' + esc(r.short) + '.' + (safeUrl(r.url) ? ' <a href="' + esc(r.url) + '" target="_blank" rel="noopener">source</a>' : '') + '</p>' : '';
  }
  function owed(d) {
    if (!d.years.length) return '';
    var c = d.current || {}, open_ = d.years.filter(function (y) { return y.option && (y.option_status || '').indexOf('exercised') !== 0; }), max = most(d), fa = c.free_agent || {};
    var who = function (k) { return open_.filter(function (y) { return y.option === k; }).map(function (y) { return y.season; }); }, say = [];
    var list = function (a) { return a.length > 1 ? a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1] : a[0]; };
    if (who('player').length) say.push(list(who('player')) + ' ' + (who('player').length > 1 ? 'are' : 'is') + ' his choice');
    if (who('team').length) say.push(list(who('team')) + ' ' + (who('team').length > 1 ? 'are' : 'is') + ' his team’s choice');
    if (who('mutual').length) say.push(list(who('mutual')) + ' needs both to agree');
    return card('ct-owed', 'What is he still owed?', '<p class="ct-say"><b>' + (d.years.length === 1 ? 'This is the last season' : count(d.years.length, 'season')) + '</b>' + (d.years.length === 1 ? ' of his contract.' : ' left, this one included.') + (say.length ? ' ' + esc(up1(say.join(', and '))) + '.' : '') + '</p>' + ruling(d)
      + d.years.map(function (y, i) { return season(d, y, {max: max, live: true, now: y.season === d.season, starts: deal(d).starts}); }).join('')
      + (c.dollars_left != null && d.years.length > 1 ? '<p class="ct-sum"><span>Total</span><b>' + esc($m(c.dollars_left)) + '</b></p>' : '')
      + '<p class="ct-ln">' + (open_.length ? 'Outlined bar: an option not decided yet. ' : '') + 'Tap a season for its sources.</p>');
  }
  function next(d) {
    var c = d.current || {}, e = d.extension, fa = c.free_agent, ev = [], h = [];
    d.years.forEach(function (y) {
      var o = y.option_deadline;
      if (!o || !y.option || (y.option_status || '').indexOf('exercised') === 0) return;
      use(o.rules);
      ev.push([o.date, niceDate(o.date), {player: 'He decides', team: 'His team decides', mutual: 'Both sides decide'}[y.option] || 'Option deadline', 'on his ' + y.season + ' option' + (y.salary != null ? ', ' + $nice(y.salary) : '') + '.']);
    });
    if (e) {
      use(e.rules);
      var st = e.status, from = /^eligible from (.+)$/.exec(st || ''), w = e.window || {}, up = e.max_seasons_from_signing ? 'Up to ' + count(e.max_seasons_from_signing, 'season') + ' from signing' + (e.first_year_max ? ', starting at up to ' + $nice(e.first_year_max) : '') + '.' : '';
      if (st === 'eligible now') ev.push(['', 'Now', 'He can sign an extension', up]);
      else if (st === 'eligible, in the off-season only') ev.push(['', 'Off-season', 'He can sign an extension', up]);
      else if (from) ev.push([from[1], niceDate(from[1]) || from[1], 'He can sign an extension', up]);
      else if (st === 'already extended') ev.push(['', 'Done', 'His extension is signed', e.reason ? up1(e.reason).replace(/\d{4}-\d\d-\d\d/g, niceDate) + '.' : '']);
      else if (st === 'not eligible') ev.push(['', 'Not now', 'No extension on this deal', e.reason ? up1(e.reason) + '.' : '']);
      else ev.push(['', 'Not known', 'Whether he can sign an extension', up1(e.reason || 'his contract’s terms are not on file') + '.']);
    }
    if (fa && fa.summer) {
      use(fa.rules);
      if (fa.earlier) ev.push([fa.earlier.summer + '-06-30', 'Summer ' + fa.earlier.summer, 'He could be a free agent', 'if ' + fa.earlier['if'] + '.']);
      ev.push([fa.summer + '-07-01', 'Summer ' + fa.summer, 'He is a free agent' + (fa.earlier ? ' otherwise' : ''), /^restricted/.test(fa.type || '') ? 'Restricted if his team makes a qualifying offer, so it can match any deal he signs.' : fa.type ? up1(fa.type) + ': he can sign with anyone.' : '']);
    }
    ev.sort(function (a, b) { return a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0; });
    return card('ct-next', 'What happens next?', ev.length ? '<ol class="ct-ev">' + ev.map(function (x) { return '<li><span>' + esc(x[1]) + '</span><p><b>' + esc(x[2]) + '</b>' + (x[3] ? (/^[A-Z]/.test(x[3]) ? '. ' : ' ') + esc(x[3]) : '') + '</p></li>'; }).join('') + '</ol>' : '');
  }
  function payroll(d) {
    var L = d.team_line, c = d.current || {}, h = '';
    d.apron.forEach(function (s) { use(s.rules); });
    if (L && META) {
      var C = META.cap, lines = [['Salary cap', C.salary_cap], ['Tax line', C.tax_level], ['First apron', C.first_apron], ['Second apron', C.second_apron]], nm = L.team_name || L.team;
      // a salary still to come: the bar stops at what is on file and trails off, hatched like any small sample here
      var inc = !!L.incomplete, ts = inc ? L.at_least : L.team_salary, max = Math.max(C.second_apron * 1.03, ts * 1.02), x = function (v) { return Math.max(0, Math.min(100, 100 * v / max)).toFixed(1); };
      var mine = c.salary != null && c.type !== 'two-way' ? c.salary : 0;
      h = '<p class="ct-say">' + esc(nm) + ': <b>' + (inc ? 'at least ' : '') + esc($nice(ts)) + '</b>, ' + esc(inc ? ATLEAST[L.at_least_line] || L.at_least_line : {taxpayer: 'over the tax line', 'first apron': 'over the first apron', 'second apron': 'over the second apron'}[L.line] || L.line) + '.' + (mine ? ' He is <b>' + Math.round(100 * mine / ts) + '%</b> of it.' : '') + '</p>'
        + (inc ? waiting(L.missing.length === 1 ? 'one figure to come' : L.missing.length + ' figures to come', missingLines(L.missing)) : '')
        + '<div class="ct-pay" role="img" aria-label="' + esc(nm) + ' Team Salary ' + (inc ? 'at least ' : '') + esc($m(ts)) + ' against the ' + esc($m(C.salary_cap)) + ' cap"><span class="cap" style="left:' + x(C.salary_cap) + '%">Cap</span><div><i class="all' + (inc ? ' open' : '') + '" style="width:' + x(ts) + '%"></i>' + (mine ? '<i class="his" style="width:' + x(mine) + '%"></i>' : '') + (inc ? '<i class="trail" style="left:' + x(ts) + '%"></i>' : '') + '<u style="left:' + x(C.salary_cap) + '%"></u></div></div>'
        + (mine ? '<p class="ct-key"><span><i class="his"></i>His salary</span><span><i></i>Everyone else</span></p>' : '')
        + lines.map(function (l) {
          var g = ts - l[1];
          return '<p class="ct-lv"><span>' + l[0] + ' <small>' + esc($nice(l[1])) + '</small></span><b class="' + (g > 0 ? 'over' : '') + '">' + (g > 0 ? (inc ? 'at least ' : '') + esc($short(g)) + ' over' : inc ? 'not settled yet' : esc($short(-g)) + ' under') + '</b></p>';
        }).join('');
    }
    if (d.apron.length) h += '<ul class="ct-sent">' + d.apron.map(function (s) { return '<li' + (s.pending ? ' class="ct-pend"' : '') + '>' + esc(String(s.text).replace(/\d{4}-\d\d-\d\d/g, niceDate)) + (s.note ? ' <span class="ct-faint">(' + esc(s.note) + ')</span>' : '') + '</li>'; }).join('') + '</ul>';
    return card('ct-team-pay', 'What does he mean for his team’s payroll?', h);
  }
  function dead(d) {
    var pend = d.dead_money_pending || [], max = most(d);
    if (!d.dead_money_elsewhere.length && !pend.length) return '';
    return card('ct-dead', 'What is left of an old deal?', d.dead_money_elsewhere.map(function (x) {
      return '<p class="ct-say">' + esc(x.team_name || x.team) + (x.why ? '. <span class="ct-faint">' + esc(up1(x.why)) + '.</span>' : ', after letting him go.') + '</p>' + x.years.map(function (y) { return season(d, y, {max: max, live: true, age: false}); }).join('');
    }).join('') + pend.map(function (x) {
      return '<p class="ct-say">' + esc(x.team_name || x.team) + ', ' + esc(d.season) + ': ' + waiting('not yet reported', '<div>' + esc(up1(x.short)) + '.</div>') + '</p>';
    }).join('') + '<p class="ct-ln">Dead money counts on a team’s cap though he no longer plays there.</p>');
  }
  function history(d) {
    var by = {}, all = {}, k = career(d), max = most(d), c = d.current;
    d.history.forEach(function (r) { (by[r.season] = by[r.season] || []).push(r); all[r.season] = 1; });
    (d.played || []).forEach(function (p) { if (p[0] !== d.season) all[p[0]] = 1; });
    var list = Object.keys(all).sort().reverse();
    if (!list.length) return '';
    var cs = typeof curSeason !== 'undefined' ? curSeason : null;
    return card('ct-paid', 'What has he been paid?', (k.n ? '<p class="ct-say"><b>' + esc($m(k.sum)) + '</b> over ' + count(k.n, 'season') + (c && c.salary != null || alsoNow(d).length ? ', this one included' : '') + '.' + (k.gone ? ' ' + count(k.gone, 'season') + ' he played ' + (k.gone > 1 ? 'are' : 'is') + ' not on file.' : '') + '</p>' : '')
      + (c && c.salary != null && d.years[0] && d.years[0].season === d.season ? season(d, d.years[0], {max: max, now: true, live: true}) : '') + alsoNow(d).map(function (y) { return season(d, y, {max: max, now: true, live: true, again: !!(c && c.salary != null)}); }).join('')
      + list.map(function (s) {
        if (!by[s]) return '<div class="ct-yr none"><p><b>' + esc(s) + '</b>' + na(d.first_verified_season && s < d.first_verified_season ? 'before his first salary on file' : 'not on file') + '</p></div>';
        return by[s].map(function (r, i) { return season(d, r, {max: max, honors: !i, again: i > 0, now: s === cs && s !== d.season}); }).join('');
      }).join('') + (k.n > 1 ? '<p class="ct-sum ct-all"><span>Total career earnings' + (k.gone ? ', seasons on file' : '') + '</span><b>$' + Math.round(k.sum).toLocaleString('en-US') + '</b></p>' : '')
      + '<p class="ct-ln">What counted on the cap each season. Bonuses can make another site’s total differ a little.</p>');
  }
  function deals(d) {
    if (!d.contracts.length) return '';
    return card('ct-deals', 'What has he signed?', d.contracts.map(function (x) {
      var mine = x.current && (!x.years || !x.total) && x.signed === (d.current || {}).signed ? deal(d) : x;
      var when = x.signed ? niceDate(x.signed) : x.signed_in || x.start || null;
      var on = x.signed ? (+x.signed.slice(5, 7) > 6 ? 0 : -1) + +x.signed.slice(0, 4) : x.signed_in ? +x.signed_in.slice(0, 4) : null;      // the season he signed in: an extension starts later
      if (when && on != null && x.start && +x.start.slice(0, 4) > on) when += ', from ' + x.start;
      return '<div class="ct-dl' + (x.current ? ' now' : '') + '">' + mark(x.team) + '<p><b>' + esc(KIND[x.type] || 'Contract') + '</b><small>' + (when ? esc(when) : 'date not on file') + '</small></p><p class="m"><b>' + (mine.total ? esc($nice(mine.total)) : '') + '</b><small>' + (mine.years ? count(mine.years, 'season') : '') + (mine.total || mine.years ? '' : 'terms not on file') + '</small></p></div>';
    }).join('') + '<p class="ct-ln">Signings on file. Before July 2019, a deal and a later extension can show as one.</p>');
  }

  // the one line that opens: the fine print, the CBA rules used above and the sources
  var MORE = false;
  function more(d) {
    var e = d.extension || {}, f = d.free_agency, t = [], yc = d.current && d.current.yos_check;
    if (e.window) t.push('Extension window: opens ' + esc(niceDate(e.window.opens) || e.window.opens) + '; closes ' + esc(/^\d{4}-/.test(e.window.closes || '') ? niceDate(e.window.closes) : (e.window.closes || 'not available')) + '.'
      + (e.window.offseason_only_before ? ' Until ' + esc(niceDate(e.window.offseason_only_before)) + ', only in the off-season (July 1 to the day before the regular season).' : ''));
    if (/^eligible/.test(e.status || '') && e.reason) t.push(esc(up1(e.reason).replace(/\d{4}-\d\d-\d\d/g, niceDate)) + '.');
    if (e.first_year) t.push(esc(e.first_year.text) + '.');
    if (e.note) t.push(esc(up1(e.note)) + '.');
    if (e.higher_max && e.higher_max.meets != null) { use(e.higher_max.rules); t.push('Higher maximum (Higher Max Criteria, through ' + esc(e.higher_max.through) + '): ' + (e.higher_max.meets ? '<b>meets them</b>' : 'does not meet them') + ' (' + esc(e.higher_max.basis) + ').'); }
    if (yc && yc.agrees === false) t.push('Years of service: ' + yc.estimated + ' by our count, but his minimum salary is the ' + yc.minimum_says.join(' or ') + '-year amount; the minimum is the better guide.');
    if (f) {
      use(f.rules); t.push('Free agent in ' + esc(f.summer) + ': ' + esc(f.type) + '. ' + esc(up1(f.basis)) + '.');
      if (f.team_rights) { use(f.team_rights.rules); t.push('His team holds <b>' + esc(f.team_rights.rights) + '</b> rights (' + count(f.team_rights.seasons, 'season') + '; ' + esc(f.team_rights.basis) + ').'); }
    }
    if (d.contracts.length) t.push('Current contracts are as reported, or the sum of their seasons where all of them are on file. Earlier ones count the seasons they ran and add up the pay on file, on every team a trade took them to. Extensions signed since July 2019 have their own line; before that, a deal and a later extension can show as one.');
    return '<details class="ct-card ct-more"' + (MORE ? ' open' : '') + '><summary>Rules and sources</summary>' + (t.length ? '<ul class="ct-sent">' + t.map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ul>' : '')
      + (USED.length ? '<h4>The CBA rules behind this page</h4>' + USED.map(function (r) {
        return '<p class="ct-rl"><b>' + esc(r.cba) + ' CBA, ' + esc(r.section) + (r.page ? ', p.' + esc(r.page) : '') + '.</b> ' + esc(r.plain)
          + (META && META.cba_links && safeUrl(META.cba_links[r.cba]) ? ' <a href="' + esc(META.cba_links[r.cba] + (r.page ? '#page=' + r.page : '')) + '" target="_blank" rel="noopener">the ' + esc(r.cba) + ' agreement</a>' : '') + '</p>';
      }).join('') : '') + credit() + '</details>';
  }

  function credit() {
    if (!META) return '';
    return '<div class="ct-credit">Salaries from ' + META.sources.slice(0, 3).map(function (s) { return safeUrl(s.url) ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.name) + '</a>' : esc(s.name); }).join(', ')
      + ', placed with GM Savant\'s transaction record; rules and thresholds from the NBA-NBPA CBAs and NBA releases (<a href="' + esc(META.thresholds) + '">every threshold and its source</a>). '
      + 'Years of service are counted from seasons he played or was under contract on a roster (waived pay and two-way contracts without games don\'t count). Data as of ' + esc(niceDate(META.as_of)) + '. Nothing is estimated: a salary not on file says so.</div>';
  }

  // ---------------------------------------------------------------- the tab
  function panel() { return document.getElementById('ctab'); }
  // The player the card SHOWS: `cur`, its row. `curId` is the one asked for, which can be a player with no card yet (no
  // games played): the card keeps the previous player then, and so does this tab, saying so.
  function shownId() { return (typeof cur !== 'undefined' && cur && cur.id != null) ? cur.id : (typeof curId !== 'undefined' ? curId : null); }
  function askedId() { return typeof curId !== 'undefined' ? curId : null; }
  var NOTE = '';
  function draw(d) {
    var el = panel();
    if (!el) return;
    USED = [];
    el.innerHTML = NOTE + '<div class="ct-grid">' + top(d) + '<div class="ct-col">' + owed(d) + next(d) + payroll(d) + dead(d) + '</div><div class="ct-col">' + history(d) + deals(d) + '</div>' + more(d) + '</div>';
  }
  function noCardNote(asked, shown) {
    NOTE = '';
    if (asked == null || String(asked) === String(shown)) return Promise.resolve();
    return fetch('/contracts/p/' + asked + '.json').then(function (r) { return r.ok ? r.json() : null; }).then(function (a) {
      var who = a ? esc(a.name) : 'This player';
      NOTE = '<div class="ct-none" role="note">' + who + ' has no NBA Savant card yet (no games played' + (a && a.current ? '; he is under contract with ' + esc(a.current.team_name || a.current.team) : '') + '). The card above, and this contract, are ' + esc(typeof cur !== 'undefined' && cur ? cur.name : 'another player') + '\u2019s.</div>';
    }).catch(function () {});
  }
  function load(id) {
    var el = panel();
    if (!el || id == null) return;
    var asked = askedId();
    shownFor = id;
    askedFor = asked;
    noCardNote(asked, id).then(function () { if (CACHE[id] && shownFor === id) draw(CACHE[id]); });
    if (CACHE[id]) { draw(CACHE[id]); return; }
    el.innerHTML = '<wce-loading kind="rows" size="sm" label="Loading his contract">Loading contract…</wce-loading>';
    var metaP = META ? Promise.resolve(META) : fetch('/contracts/meta.json').then(function (r) { return r.json(); }).then(function (m) { META = m; return m; });
    metaP.then(function () { return (window.wceLoad ? wceLoad.fetch : fetch)('/contracts/p/' + id + '.json'); }).then(function (r) {
      if (r.status === 404) return null;
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (d) {
      if (shownFor !== id) return;
      if (!d) { el.innerHTML = card('ct-top', '', '<p class="ct-big">No salary on file</p><p class="ct-sub">Salaries are verified from 1984-85. Earlier seasons are not available.</p>') + credit(); return; }
      CACHE[id] = d; draw(d);
    }).catch(function () { if (shownFor === id) el.innerHTML = '<div class="ct-none">The contract could not be loaded. Try again in a moment.</div>'; });
  }
  function setTab(contract) {
    open = !!contract;
    document.body.classList.toggle('ct-open', open);
    var a = document.getElementById('ptabProfile'), b = document.getElementById('ptabContract'), el = panel();
    if (a) a.setAttribute('aria-selected', String(!open));
    if (b) b.setAttribute('aria-selected', String(open));
    if (el) el.hidden = !open;
    if (open) load(shownId());
  }
  window.svContract = {open: function () { setTab(true); }, close: function () { setTab(false); }, load: load};
  // a link from a player page (?p=<id>&tab=contract) opens the card on its Contract tab
  try { if (new URLSearchParams(location.search).get('tab') === 'contract') setTab(true); } catch (err) { /* old browsers: the Profile tab */ }

  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('#ptabProfile, #ptabContract, .ct-tap, .ct-wait') : null;
    if (!t) return;
    if (t.id === 'ptabProfile') return setTab(false);
    if (t.id === 'ptabContract') return setTab(true);
    var body = t.nextElementSibling;
    if (!body) return;
    var on = t.getAttribute('aria-expanded') !== 'true';
    t.setAttribute('aria-expanded', String(on));
    body.classList.toggle('ct-show', on);
  });
  document.addEventListener('keydown', function (e) {
    if (!e.target || !e.target.matches || !e.target.matches('.ptabs [role="tab"]')) return;
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {      // every tab on the card, the Value tab's too
      e.preventDefault();
      var all = Array.prototype.slice.call(document.querySelectorAll('.ptabs [role="tab"]'));
      var b = all[(all.indexOf(e.target) + (e.key === 'ArrowRight' ? 1 : all.length - 1)) % all.length]; b.focus(); b.click();
    }
  });
  document.addEventListener('toggle', function (e) { if (e.target.classList && e.target.classList.contains('ct-more')) MORE = e.target.open; }, true);
  // follow the card: a new player (or season) reloads the tab while it is open
  var _render = window.render;
  if (typeof _render === 'function') {
    window.render = function () {
      var r = _render.apply(this, arguments);
      try { if (open && (shownId() !== shownFor || askedId() !== askedFor)) load(shownId()); } catch (err) { /* the card renders regardless */ }
      try { if (open && CACHE[shownId()]) draw(CACHE[shownId()]); } catch (err) { /* idem */ }
      return r;
    };
  }
})();

/* Leaderboard Builder: Salary and Share of cap, selectable as a column or the ranking, and a salary filter.
   The values come from /contracts/s/<season>.json (built by build_tab.py), fetched the first time the builder needs
   them for a season. They are context, not quality: the colour stays neutral. */
(function () {
  'use strict';
  if (typeof METRICS === 'undefined' || typeof LB === 'undefined') return;
  var DEF = [
    {key: 'salary', label: 'Salary', unit: 'usd', group: 'Contract', neutral: true, scope: 'board', first: '1984-85', ct: true},
    {key: 'capshare', label: 'Share of cap', unit: 'pct1', group: 'Contract', neutral: true, scope: 'board', first: '1984-85', ct: true}
  ];
  DEF.forEach(function (m) { if (!METRICS.some(function (x) { return x.key === m.key; })) METRICS.push(m); });
  var LOADED = {};
  function need() {
    return [LB.rankKey].concat(LB.cols).some(function (k) { return k === 'salary' || k === 'capshare'; }) || LB.salMin != null || LB.salMax != null;
  }
  function loadSeason(season) {
    if (LOADED[season]) return LOADED[season];
    LOADED[season] = fetch('/contracts/s/' + season + '.json').then(function (r) { return r.ok ? r.json() : null; }).then(function (j) {
      var rows = (DATA.data[season] || {players: []}).players, P = (j && j.players) || {};
      rows.forEach(function (p) {
        var v = P[p.id];
        p.m = p.m || {};
        if (v) { p.m.salary = {season: {v: v[0], n: null}}; p.m.capshare = {season: {v: v[1] == null ? null : 100 * v[1], n: null}}; }
      });
      return true;
    }).catch(function () { return false; });
    return LOADED[season];
  }
  var _render = window.lbRender;
  if (typeof _render === 'function') {
    window.lbRender = function () {
      if (need() && LOADED[LB.season] !== true) {
        var s = LB.season;
        loadSeason(s).then(function () { LOADED[s] = true; if (LB.season === s) window.lbRender(); });      // the whole chain: the Value tab adds its own line
        var host = document.getElementById('lbTable'); if (host) host.innerHTML = '<tr><td class="lb-empty">Loading ' + s + ' salaries…</td></tr>';
        return;
      }
      return _render.apply(this, arguments);
    };
  }
  var _elig = window.lbEligible;
  if (typeof _elig === 'function') {
    window.lbEligible = function () {
      var out = _elig.apply(this, arguments);
      if (LB.salMin == null && LB.salMax == null) return out;
      return out.filter(function (p) {
        var v = p.m && p.m.salary && p.m.salary.season ? p.m.salary.season.v : null;
        if (v == null) return false;
        if (LB.salMin != null && v < LB.salMin * 1e6) return false;
        if (LB.salMax != null && v > LB.salMax * 1e6) return false;
        return true;
      });
    };
  }
  // the filter sits beside Age and Experience
  var exp = document.getElementById('lbExpMin');
  var field = exp && exp.closest ? exp.closest('.lb-field') : null;
  if (field && !document.getElementById('lbSalMin')) {
    var f = document.createElement('div');
    f.className = 'lb-field adv';
    f.innerHTML = '<label>Salary ($M)</label><div style="display:flex;gap:6px"><input id="lbSalMin" type="number" min="0" step="0.5" placeholder="min" aria-label="Minimum salary in millions"><input id="lbSalMax" type="number" min="0" step="0.5" placeholder="max" aria-label="Maximum salary in millions"></div>';
    field.parentNode.insertBefore(f, field.nextSibling);
    ['lbSalMin', 'lbSalMax'].forEach(function (id) {
      document.getElementById(id).addEventListener('input', function () {
        var a = document.getElementById('lbSalMin').value, b = document.getElementById('lbSalMax').value;
        LB.salMin = a === '' ? null : +a; LB.salMax = b === '' ? null : +b;
        window.lbRender();
      });
    });
  }
})();
