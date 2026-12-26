/* savant-contract.js — the Contract tab on NBA Savant's player card (Contract tab, Module 5).
   The card gets two tabs, Profile (the card as it was) and Contract. The Contract tab fetches one small file per
   player (/contracts/p/<nba id>.json, built by pipeline/basketball/contracts/build_tab.py) when it is opened.
   Every salary shows how it was verified; tapping the tag shows its sources. Every rule sentence names its CBA
   section; tapping it shows the rule. Nothing here estimates: a number not on file says "not available". */
(function () {
  'use strict';
  var CACHE = {}, META = null, open = false, shownFor = null, askedFor = null;
  var TAGLAB = {cba: 'set by the CBA', rule_confirmed: 'rule-confirmed', two_source: 'two sources', rule_supported: 'rule-supported',
    hand_checked: 'hand-checked', auto_switched: 'updated after a move', reported: 'one source', disputed: 'disputed', not_available: 'not available'};
  var GOOD = {cba: 1, rule_confirmed: 1, two_source: 1, rule_supported: 1, hand_checked: 1, auto_switched: 1};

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
  function cite(rules) {
    if (!rules || !rules.length) return '';
    return '<div class="ct-rule-body">' + rules.map(function (r) {
      return '<div><b>' + esc(r.cba) + ' CBA, ' + esc(r.section) + (r.page ? ', p.' + esc(r.page) : '') + '.</b> ' + esc(r.plain)
        + (META && META.cba_links && safeUrl(META.cba_links[r.cba]) ? ' <a href="' + esc(META.cba_links[r.cba] + (r.page ? '#page=' + r.page : '')) + '" target="_blank" rel="noopener">the ' + esc(r.cba) + ' agreement</a>' : '') + '</div>';
    }).join('') + '</div>';
  }
  function ruleBtn(rules) {
    if (!rules || !rules.length) return '';
    var r = rules[0];
    return '<button type="button" class="ct-rule" aria-expanded="false">' + esc(r.cba) + ' CBA ' + esc(r.section.split(';')[0]) + '</button>' + cite(rules);
  }
  function tag(row, now) {
    var t = row.tag || 'not_available', lab = TAGLAB[t] || t;
    // nothing to verify yet: the ring for a season being played or still to come, plain words for one that is past
    if (t === 'not_available') return '<button type="button" class="ct-wait" aria-expanded="false">' + (now ? RING : '') + '<span>' + (now ? 'not yet reported' : 'not available') + '</span></button>';
    if (t === 'disputed' && row.marker === 'flag') lab = 'disputed: sources far apart';
    var cls = 'ct-tag ' + (GOOD[t] ? 'ct-tag-ok' : t === 'disputed' ? (row.marker === 'flag' ? 'ct-tag-flag' : 'ct-tag-q') : 'ct-tag-one');
    return '<button type="button" class="' + cls + '" aria-expanded="false" title="How this number was verified">' + esc(lab) + '</button>';
  }
  function srcBody(row) {
    var h = '<div class="ct-src">';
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
  function head(t, sub) { return '<h3 class="ct-h">' + esc(t) + (sub ? ' <span class="ct-hsub">' + esc(sub) + '</span>' : '') + '</h3>'; }

  // ---------------------------------------------------------------- sections
  // why his own salary is missing: the line his team's flag gives for him, or that no source lists it
  function own(d) {
    var mine = ((d.team_line || {}).missing || []).filter(function (m) { return m.player === d.name; });
    return mine.length ? missingLines(mine).replace(/^<div><b>.*?<\/b> (.)/, function (x, c) { return '<div>' + c.toUpperCase(); }) : '<div>No source lists this salary yet.</div>';
  }
  function headline(d) {
    var c = d.current;
    if (!c) return '<div class="ct-none">No NBA contract on file for ' + esc(d.season) + '. His salary history is below.</div>';
    var fa = c.free_agent || {}, tiles = [];
    function tile(lab, val, sub) { tiles.push('<div class="ct-tile"><div class="ct-tl">' + esc(lab) + '</div><div class="ct-tv">' + (val || na()) + '</div>' + (sub ? '<div class="ct-ts">' + sub + '</div>' : '') + '</div>'); }
    if (c.type === 'two-way') {
      tile('This season', 'two-way', c.two_way_pay ? esc($m(c.two_way_pay)) + ' two-way pay; not counted in Team Salary' : 'not counted in Team Salary');
    } else {
      tile('This season', c.salary == null ? waiting('not yet reported', own(d)) : esc($m(c.salary)), esc(c.team_name || c.team));
      // without a salary there is no share, rank or money left to show: those tiles wait with it
      if (c.salary != null) tile('Share of the cap', esc(pct(c.share_of_cap)), 'of ' + esc($short(c.cap)) + ', ' + esc(d.season));
      if (c.salary != null) tile('League rank', c.rank_league ? esc(ord(c.rank_league[0])) : null, c.rank_league ? 'of ' + c.rank_league[1] + ' salaries' : '');
      if (c.salary != null) tile('At his position', c.rank_position ? esc(ord(c.rank_position[0])) : null, c.rank_position ? 'of ' + c.rank_position[1] + ' ' + esc(c.rank_position[2].toLowerCase()) + 's' : '');
    }
    if (c.years_left != null) tile('Left on the deal', c.years_left + (c.years_left === 1 ? ' season' : ' seasons'), c.dollars_left != null ? esc($m(c.dollars_left)) + ', options included' : '');
    tile('Free agent', fa.summer ? esc(fa.summer) : null, (fa.type ? esc(fa.type) : '') + (fa.earlier ? '<br>or ' + esc(fa.earlier.summer) + ' if ' + esc(fa.earlier['if']) : ''));
    return '<div class="ct-tiles">' + tiles.join('') + '</div>';
  }

  // a season whose cap is not set: the reported league projection, labelled projected, and the 10%-a-year ceiling
  function projCell(p) {
    return '<span title="' + esc('Cap projected at ' + $m(p.cap) + ' (' + p.basis + ', reported ' + niceDate(p.reported) + '); the CBA caps growth at 10% a year, so at most ' + $m(p.ceiling)) + '">'
      + esc(pct(p.share)) + ' <span class="ct-lab">projected</span></span><div class="ct-faint">at the 10% ceiling (' + esc($short(p.ceiling)) + '): '
      + esc(pct(p.share_at_ceiling)) + ' · ' + (safeUrl(p.source) ? '<a href="' + esc(p.source) + '" target="_blank" rel="noopener">source</a>' : '') + ', ' + esc(niceDate(p.reported)) + '</div>';
  }
  // a league ruling that changed his contract (Gary Trent Jr., Dec 19 2026)
  function ruling(d) {
    var r = d.ruling;
    return r ? '<ul class="ct-sent"><li>' + esc(r.short) + '.' + (safeUrl(r.url) ? ' <a href="' + esc(r.url) + '" target="_blank" rel="noopener">source</a>' : '') + '</li></ul>' : '';
  }
  function years(d) {
    if (!d.years.length) return '';
    var rows = d.years.map(function (y, i) {
      var opt = y.option ? esc(y.option) + ' option' + (y.option_status && y.option_status.indexOf('exercised') === 0 ? ', exercised'
        : y.option_deadline ? ', decide by ' + esc(niceDate(y.option_deadline.date)) : '') : '—';
      var lab = y.two_way ? 'two-way' : y.dead_money ? 'dead money' : '';
      return '<tr><th scope="row">' + esc(y.season) + '</th><td class="n">' + (y.two_way ? (y.two_way_pay ? esc($m(y.two_way_pay)) + ' pay' : na()) : (y.salary != null ? esc($m(y.salary)) : '<span class="ct-dash">' + RING + '<span class="ct-sr">not yet reported</span></span>')) + '</td>'
        + '<td class="n">' + (y.share_of_cap != null ? esc(pct(y.share_of_cap)) : y.two_way || (y.cap_set && y.salary == null) ? '<span class="ct-dash">—</span>' : y.share_projected ? projCell(y.share_projected) : '<span class="ct-na" title="The NBA sets each season\'s cap the summer before">cap not set yet</span>') + '</td>'
        + '<td>' + opt + (y.option_deadline ? ' ' + ruleBtn(y.option_deadline.rules) : '') + '</td>'
        + '<td>' + (y.guarantee ? esc(y.guarantee) : '<span class="ct-faint">not stated</span>') + (lab ? ' <span class="ct-lab">' + lab + '</span>' : '') + '</td>'
        + '<td>' + tag(y, true) + srcBody(y) + '</td></tr>';
    }).join('');
    return head('Year by year', 'from ' + d.season) + '<div class="ct-scroll"><table class="ct-t"><thead><tr><th>Season</th><th class="n">Salary</th><th class="n">Share of cap</th><th>Option</th><th>Guarantee</th><th>Verified</th></tr></thead><tbody>'
      + rows + '</tbody></table></div>';
  }

  function apron(d) {
    var L = d.team_line;
    if (!L && !d.apron.length) return '';
    var h = head('Apron implications', d.season);
    if (L && META) {
      var c = META.cap, lines = [['cap', c.salary_cap], ['tax', c.tax_level], ['1st apron', c.first_apron], ['2nd apron', c.second_apron]];
      // a salary still to come: the bar stops at what is on file and trails off, hatched like any small sample here
      var inc = !!L.incomplete, ts = inc ? L.at_least : L.team_salary;
      var top = Math.max(c.second_apron * 1.08, ts * 1.04), lo = c.salary_cap * 0.7;
      var x = function (v) { return Math.max(0, Math.min(100, 100 * (v - lo) / (top - lo))); };
      h += '<div class="ct-line"><div class="ct-line-lab"><b>' + esc(L.team_name || L.team) + '</b>: ' + (inc ? 'at least ' : '') + esc($m(ts)) + ' Team Salary, '
        + esc(inc ? ATLEAST[L.at_least_line] || L.at_least_line : L.line) + (L.hard_cap ? '; hard-capped at the ' + esc(L.hard_cap.line) : '')
        + (inc ? ' ' + waiting(L.missing.length === 1 ? 'one figure to come' : L.missing.length + ' figures to come', missingLines(L.missing)) : '') + '</div>'
        + '<div class="ct-bar" role="img" aria-label="' + esc(L.team_name || L.team) + ' Team Salary ' + (inc ? 'at least ' : '') + esc($m(ts)) + ' against the cap, tax line and aprons">'
        + lines.map(function (l, i) { return '<span class="ct-tick' + (i === 2 ? ' ct-tick-up' : '') + '" style="left:' + x(l[1]) + '%"><span>' + l[0] + '<br>' + esc($short(l[1])) + '</span></span>'; }).join('')
        + '<span class="ct-fill' + (inc ? ' ct-fill-open' : '') + '" style="width:' + x(ts) + '%"></span>' + (inc ? '<span class="ct-more" style="left:' + x(ts) + '%"></span>' : '') + '</div></div>';
    }
    h += '<ul class="ct-sent">' + d.apron.map(function (s) {
      return '<li' + (s.pending ? ' class="ct-pend"' : '') + '>' + esc(s.text) + (s.note ? ' <span class="ct-faint">(' + esc(s.note) + ')</span>' : '') + ' ' + ruleBtn(s.rules) + '</li>';
    }).join('') + '</ul>';
    return h;
  }

  function extension(d) {
    var e = d.extension;
    if (!e) return '';
    if (e.status === 'not available') return head('Extension eligibility') + '<div class="ct-ext"><div class="ct-na">' + esc((e.reason || 'his contract\u2019s terms are not on file').replace(/^./, function (x) { return x.toUpperCase(); })) + '.</div></div>' + nextSummer(d);
    var h = head('Extension eligibility') + '<div class="ct-ext"><div class="ct-status ct-st-' + (e.status === 'eligible now' ? 'ok' : e.status === 'not eligible' ? 'no' : 'wait') + '">'
      + esc(e.status) + '</div>';
    if (e.reason) h += '<div>' + esc(e.reason) + '.</div>';
    if (e.window) h += '<div>Window: opens ' + esc(niceDate(e.window.opens) || e.window.opens) + '; closes ' + esc(/^\d{4}-/.test(e.window.closes || '') ? niceDate(e.window.closes) : (e.window.closes || 'not available')) + '.'
      + (e.window.offseason_only_before ? ' Until ' + esc(niceDate(e.window.offseason_only_before)) + ', only in the off-season (July 1 to the day before the regular season).' : '') + '</div>';
    var yc = d.current && d.current.yos_check;
    if (yc && yc.agrees === false) h += '<div class="ct-faint">Years of service: ' + yc.estimated + ' by our count, but his minimum salary is the ' + yc.minimum_says.join(' or ') + '-year amount; the minimum is the better guide.</div>';
    if (e.max_seasons_from_signing) h += '<div>Most he could sign for: ' + e.max_seasons_from_signing + ' seasons from signing'
      + (e.first_year_max ? ', a first year of up to ' + esc($m(e.first_year_max)) : '') + '.</div>';
    if (e.first_year) h += '<div>' + esc(e.first_year.text) + '.</div>';
    if (e.note) h += '<div class="ct-faint">' + esc(e.note) + '.</div>';
    if (e.higher_max && e.higher_max.meets != null) h += '<div>Higher maximum (Higher Max Criteria, through ' + esc(e.higher_max.through) + '): '
      + (e.higher_max.meets ? '<b>meets them</b>' : 'does not meet them') + ' <span class="ct-faint">(' + esc(e.higher_max.basis) + ')</span> ' + ruleBtn(e.higher_max.rules) + '</div>';
    h += ruleBtn(e.rules) + '</div>';
    return h + nextSummer(d);
  }
  function nextSummer(d) {
    var f = d.free_agency, h = '';
    if (f) {
      h += head('Next summer') + '<div class="ct-ext"><div>Free agent in ' + esc(f.summer) + ': ' + esc(f.type) + '. ' + ruleBtn(f.rules) + '</div>';
      if (f.team_rights) h += '<div>His team holds <b>' + esc(f.team_rights.rights) + '</b> rights (' + f.team_rights.seasons + ' seasons; ' + esc(f.team_rights.basis) + '). ' + ruleBtn(f.team_rights.rules) + '</div>';
      h += '<div class="ct-faint">' + esc(f.basis) + '.</div></div>';
    }
    return h;
  }

  function dead(d) {
    var pend = d.dead_money_pending || [];
    if (!d.dead_money_elsewhere.length && !pend.length) return '';
    var ruled = d.dead_money_elsewhere.some(function (x) { return x.why; });
    return head('Dead money', ruled ? 'counts on the cap after he is gone' : 'still paid after a waiver') + '<ul class="ct-sent">' + d.dead_money_elsewhere.map(function (x) {
      return '<li>' + esc(x.team_name || x.team) + ': ' + x.years.map(function (y) { return esc(y.season) + ' ' + esc($m(y.salary)); }).join(', ') + ' ' + tag(x.years[0]) + srcBody(x.years[0]) + (x.why ? ' <span class="ct-faint">(' + esc(x.why) + ')</span>' : '') + '</li>';
    }).join('') + pend.map(function (x) {
      return '<li>' + esc(x.team_name || x.team) + ': ' + esc(d.season) + ' ' + waiting('not yet reported', '<div>' + esc(x.short.charAt(0).toUpperCase() + x.short.slice(1)) + '.</div>') + '</li>';
    }).join('') + '</ul>';
  }

  function contracts(d) {
    if (!d.contracts.length) return '';
    // three columns, so nothing hides off the side of a phone
    return head('Contracts', 'signings on file') + '<div class="ct-scroll"><table class="ct-t" style="min-width:0"><thead><tr><th>Deal</th><th class="n">Seasons</th><th class="n">Total</th></tr></thead><tbody>'
      + d.contracts.map(function (c) {
        var when = c.signed ? 'signed ' + niceDate(c.signed) : c.signed_in ? 'signed in ' + c.signed_in : 'signing date not on file';
        return '<tr><th scope="row" style="white-space:normal;font-family:inherit">' + (c.team ? esc(c.team_name || c.team) : na()) + '<span class="ct-faint" style="display:block;font-weight:400">' + esc(String(c.type).replace(/_/g, ' ')) + ', <span style="white-space:nowrap">' + esc(when) + '</span></span></th>'
          + '<td class="n">' + (c.years || na()) + (c.start ? '<span class="ct-faint" style="display:block">from ' + esc(c.start) + '</span>' : '') + '</td><td class="n" title="' + esc(c.total_basis) + '">' + (c.total ? esc($m(c.total)) : na()) + '</td></tr>';
      }).join('') + '</tbody></table></div><div class="ct-faint ct-foot">Current contracts as reported. Earlier ones count the seasons they ran and add up the pay on file, on every team a trade took them to. Extensions signed since July 2019 have their own line; before that, a deal and a later extension can show as one.</div>';
  }

  function history(d) {
    var by = {};
    d.history.forEach(function (r) { (by[r.season] = by[r.season] || []).push(r); });
    var seasons = {};
    (d.played || []).forEach(function (p) { seasons[p[0]] = 1; });
    Object.keys(by).forEach(function (s) { seasons[s] = 1; });
    var list = Object.keys(seasons).sort().reverse();
    if (!list.length) return '';
    var cs = (typeof curSeason !== 'undefined') ? curSeason : null;
    var rows = list.map(function (s) {
      var rs = by[s];
      if (!rs) return '<tr><th scope="row">' + esc(s) + '</th><td colspan="4">' + na(d.first_verified_season && s < d.first_verified_season ? 'not available (before his first verified season)' : 'not available') + '</td></tr>';
      return rs.map(function (r, i) {
        var lab = r.dead_money ? 'dead money' : r.amnesty ? 'amnestied: not counted' : r.excluded ? 'not counted (career-ending)' : r.partial ? 'partial' : r.partial_list ? 'partial list' : '';
        return '<tr' + (s === cs ? ' class="ct-cur"' : '') + '><th scope="row">' + (i ? '' : esc(s)) + '</th><td>' + esc(r.team_name || r.team_code || r.team) + '</td>'
          + '<td class="n">' + (r.salary != null ? esc($m(r.salary)) : na()) + '</td><td class="n">' + (r.share_of_cap != null ? esc(pct(r.share_of_cap)) : '—') + '</td>'
          + '<td>' + (lab ? '<span class="ct-lab">' + esc(lab) + '</span> ' : '') + tag(r) + srcBody(r) + '</td></tr>';
      }).join('');
    }).join('');
    return head('Salary history', d.first_verified_season ? 'verified from ' + d.first_verified_season : '') + '<div class="ct-scroll"><table class="ct-t"><thead><tr><th>Season</th><th>Team</th><th class="n">Salary</th><th class="n">Share of cap</th><th>Verified</th></tr></thead><tbody>'
      + rows + '</tbody></table></div>';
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
  function cardName(d) { return (typeof cur !== 'undefined' && cur && String(cur.id) === String(d.id) && cur.name) ? cur.name : d.name; }
  var NOTE = '';
  function draw(d) {
    var el = panel();
    if (!el) return;
    el.innerHTML = NOTE + head('Contract', cardName(d)) + headline(d) + ruling(d) + years(d) + apron(d) + extension(d) + dead(d) + contracts(d) + history(d) + credit();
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
      if (!d) { el.innerHTML = head('Contract') + '<div class="ct-none">No salary on file for this player. Salaries are verified from 1984-85; earlier seasons are not available.</div>' + credit(); return; }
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
    var t = e.target.closest ? e.target.closest('#ptabProfile, #ptabContract, .ct-tag, .ct-rule, .ct-wait') : null;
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
