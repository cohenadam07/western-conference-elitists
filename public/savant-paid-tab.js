/* savant-paid-tab.js: the Value tab on NBA Savant's player card, and the leaderboard's per-$1M view.
   Profile is the play, Contract is the money, Value puts one over the other. Every number is worked out here, in the
   browser, by savant-paid.js from the files the page already has: the season's stats, the season's salaries
   (/contracts/s/<season>.json) and the price of a point (/contract-value/model.json). It is a separate tab because the
   Contract tab promises that nothing on it is estimated, and what a season was worth is an estimate. */
(function () {
  'use strict';
  if (typeof METRICS === 'undefined' || !window.SavantPaid) return;
  var SP = window.SavantPaid, MODEL = null, FORE, HOME, MARKET, SAL = {}, DONE = {}, VALUES = {}, CON = {};
  var open = false, drawn = null, arrive = false,      // arrive: a link straight to this tab, which on a phone starts at the tabs
    UI = {inj: 'on', yr: '0', view: 'per', pool: 'peer', group: 'main', q: '', subs: {}, tab: 'deal', pick: null};
  var MAIN = ['pts', 'reb75', 'ast75', 'stk75', 'mpg', 'tp3', 'bpm', 'vorp', 'ws48'];
  var KNOWN = ['pts', 'reb75', 'ast75', 'stl', 'blk', 'tp3', 'tp2', 'ft', 'mpg', 'potast', 'ppaint', 'bpm', 'vorp', 'ws48'];      // the stats a fan knows, for his highest and lowest
  var GROUPS = [['main', 'Main'], ['off', 'Offense'], ['reb', 'Rebounding'], ['def', 'Defense'], ['val', 'Impact'], ['ctx', 'Role and body']];

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); }
  function by(id) { return document.getElementById(id); }
  function neg(t) { return String(t).replace('-', '−'); }
  function $M(v, d) { var a = Math.abs(v) / 1e6; if (!a) return '$0'; if (a >= 999.5) return (v < 0 ? '−' : '') + '$' + (a / 1e3).toFixed(2) + 'B'; if (a < 1) return (v < 0 ? '−' : '') + '$' + Math.round(a * 1e3) + 'K'; return (v < 0 ? '−' : '') + '$' + a.toFixed(d == null ? 1 : d) + 'M'; }
  function $each(v) { return v >= 999500 ? '$' + (v / 1e6).toFixed(1) + 'M' : v >= 1e4 ? '$' + Math.round(v / 1e3) + 'K' : '$' + Math.round(v).toLocaleString('en-US'); }
  function amount(x) { var a = Math.abs(x); return neg(a >= 100 ? Math.round(x).toLocaleString('en-US') : a >= 1 || x === 0 ? x.toFixed(a ? 1 : 0) : a >= 0.005 ? x.toFixed(2) : '0'); }
  // black or white on a bar, whichever reads better: at least 4.5 to 1 on every colour the bars take
  function ink(rgb) {
    var L = rgb.match(/\d+/g).slice(0, 3).reduce(function (s, c, i) { c /= 255; return s + [0.2126, 0.7152, 0.0722][i] * (c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)); }, 0);
    return 1.05 / (L + 0.05) >= (L + 0.05) / 0.05 ? '#fff' : '#000';
  }
  // the card's own formatting, with a true minus and no "-0.00"
  function show(m, v, p) {
    return String(fmt(m.unit === 'word' ? 'pct1' : m.unit, v, p)).replace(/^-(0(\.0+)?%?)$/, '$1').replace(/^-/, '−');
  }
  function get(url) { return (window.wceLoad ? wceLoad.fetch : fetch)(url).then(function (r) { if (r.status === 404) return null; if (!r.ok) throw new Error(url + ' ' + r.status); return r.json(); }); }
  function live(s) { return !!(DATA.current && DATA.current.season === s); }
  function rowsOf(s) { return (DATA.data[s] || {players: []}).players; }
  function nameOf(id) { var e = PIDX[id]; return e ? e.ref.name : 'A player who has not played yet'; }
  function last(n) { var p = String(n).split(' '); return p.length > 1 ? p.slice(1).join(' ') : n; }
  function label(m) { return m.label; }
  function cap1(t) { return t.charAt(0).toUpperCase() + t.slice(1); }

  // ------------------------------------------------------------------ loading and working out a season
  function needModel() { return MODEL ? Promise.resolve(MODEL) : get('/contract-value/model.json').then(function (m) { if (!m) throw new Error('model'); return (MODEL = m); }); }
  function needSal(s) { if (!(s in SAL)) SAL[s] = get('/contracts/s/' + s + '.json').then(function (j) { return (SAL[s] = j); }, function (e) { delete SAL[s]; throw e; }); return Promise.resolve(SAL[s]); }
  // RAPM, games started and teammates: things worth reads that the card's own file doesn't carry (contract_value/mix.py)
  var COURT = {};
  function needCourt(s) { if (s < '2005-06') return Promise.resolve(null); if (!(s in COURT)) COURT[s] = get('/contract-value/court/' + s + '.json').then(function (j) { return (COURT[s] = j); }, function (e) { delete COURT[s]; throw e; }); return Promise.resolve(COURT[s]); }
  // what each player would be worth on a new deal (contract_value/forecast.py); null when it can't be had, and the rest shows without it
  function needFore() { return FORE !== undefined ? Promise.resolve(FORE) : get('/contract-value/forecast.json').then(function (f) { return (FORE = f); }, function () { return null; }); }
  // each team's title chance tonight, with and without its players
  function needHome() { return HOME !== undefined ? Promise.resolve(HOME) : get('/contract-value/own.json').then(function (f) { return (HOME = f); }, function () { return null; }); }
  // and the betting markets' chance for his team: half of the title chance shown (savant-paid.js titleNow), and nothing else
  function needMarket() { return MARKET !== undefined ? Promise.resolve(MARKET) : get('/contract-value/market.json').then(function (f) { return (MARKET = f); }, function () { return null; }); }
  function homes(S) { if (S && S.live && HOME && HOME.teams) SP.homeTitles(S, HOME); }
  // what every number means, in the words WCE Lab and the AI connector use too; the tab doesn't wait more than 2 seconds for them
  var WORDS;
  function needWords() {
    return WORDS || (WORDS = new Promise(function (ok) {
      var e = document.createElement('script'); e.src = 'savant-paid-guide.js?v=1'; e.onload = ok; e.onerror = function () { WORDS = null; ok(); };
      setTimeout(ok, 2000);
      document.head.appendChild(e);
    }));
  }
  function words() { return window.SavantPaidGuide || null; }
  function usage(k) {
    var G = words(), g = G && G.per(k, {label: k});
    return g ? '<p><i>Use it for</i>' + esc(g.use) + '</p><p><i>What it can’t say</i>' + esc(g.not) + (g.also ? ' ' + esc(g.also) : '') + '</p>' : '';
  }
  function dealable() { return !!(FORE && FORE.players && live(FORE.season)); }
  function valuesOf(s) {
    if (!VALUES[s]) VALUES[s] = VALUE_MODEL && window.SavantValue ? SavantValue.season(rowsOf(s), VALUE_MODEL, astPosOf) : null;
    return VALUES[s];
  }
  // the three seasons before this one, for a season under way (savant-paid.js withPast)
  function pastOf(s) {
    if (!VALUE_MODEL || !window.SavantValue) return null;
    var y = +s.slice(0, 4), a = [1, 2, 3].map(function (i) { var q = (y - i) + '-' + String((y - i + 1) % 100).padStart(2, '0'); return {season: q, players: rowsOf(q)}; });
    return {seasons: a, value: function (rows) { return SavantValue.season(rows, VALUE_MODEL, astPosOf); }, posOf: astPosOf};
  }
  // the nightly check failed on this season's numbers (contract_value/gate.py): none are shown until it passes
  function held(s) { return !!(MODEL && MODEL.hold && MODEL.hold.season === s); }
  var HELD = 'These numbers failed a check overnight, so they are held back until they pass.';
  /* One season, worked out once. null when no salaries are on file for it, or its numbers are held back. */
  function work(s) {
    if (s in DONE) return Promise.resolve(DONE[s]);
    return Promise.all([needModel(), needSal(s), needCourt(s)]).then(function (g) {
      if (!(s in DONE)) DONE[s] = !held(s) && g[1] && Object.keys(g[1].players).length ? SP.season({season: s, players: rowsOf(s), sal: g[1], model: g[0], live: live(s), value: g[0].seasons[s] ? valuesOf(s) : null, court: g[2], past: live(s) ? pastOf(s) : null}) : null;
      return DONE[s];
    });
  }
  // the More stats arrive after the card: anything worked out before then is worked out again
  function fresh(S) { var r = extReady(S.season); if (S.ext !== r) { S.ext = r; S._t = {}; } return S; }
  function contract(id) { if (!(id in CON)) CON[id] = get('/contracts/p/' + id + '.json').then(function (d) { return (CON[id] = d); }, function (e) { delete CON[id]; throw e; }); return Promise.resolve(CON[id]); }
  function kindOf(s, id) { var d = CON[id], e = PIDX[id]; return SP.kindOf(MODEL, s, id, d && !d.then && d.current && d.season === s ? d.current.type : null, e && e.oldest); }

  // ------------------------------------------------------------------ pieces
  function head(t) { return '<h3 class="ct-h">' + esc(t) + '</h3>'; }
  function card(cls, body) { return '<section class="pv-card ' + cls + '">' + body + '</section>'; }
  /* What the tab has to say is in plain sight: a question, a sentence, a picture (Adam, Dec 27, 2026: "approach it like a user who knows nothing",
     then "it still needs to be more intuitive ... there's too many drop downs"). One line on each tab opens (more), with the numbers and how they
     are worked out, and nothing inside it opens again but a stat's own explainer (tools/savant-paid/page.mjs counts them). ask: a question with its answer. part: a heading and
     what goes under it, inside a line that opens. What a reader opens stays open from player to player. */
  function ask(key, q, body) { return body ? '<section class="pv-card pv-q" id="pvAsk_' + key + '"><h3>' + q + '</h3>' + body + '</section>' : ''; }
  function more(key, title, body, first) {
    return body ? '<details class="pv-card pv-more" id="pvMore_' + key + '" data-sub="more|' + key + '"' + (('more|' + key in UI.subs ? UI.subs['more|' + key] : first) ? ' open' : '') + '><summary>' + title + '</summary>' + body + '</details>' : '';
  }
  function part(key, cls, title, value, body) {
    return body ? '<section class="pv-part ' + cls + '" id="pvSec_' + key + '"><h3><span>' + title + '</span>' + (value ? '<b' + (/^−/.test(value) ? ' class="neg"' : '') + '>' + value + '</b>' : '') + '</h3>' + body + '</section>' : '';
  }
  function face(id, px) { return '<span class="pv-face" style="width:' + px + 'px;height:' + px + 'px"><img src="' + esc(headURL(id)) + '" alt="" loading="lazy" onerror="this.remove()"></span>'; }
  function money(lab, v, max, cls, d) {
    return '<div class="pv-m ' + cls + '"><div class="pv-l"><span>' + lab + '</span><b>' + $M(v, d) + '</b></div><div class="pv-t"><i style="width:' + Math.max(v > 0 ? 1 : 0, 100 * v / max).toFixed(2) + '%"></i></div></div>';
  }
  function few(r) { return r.gp < 0.6 * r.g; }       // too much of his season missed to say he played like anything
  function fullFirst(r) { return r.live && r.gp && r.full != null && !r.fullLow; }
  function line(r, v) {        // named, because a link to this tab opens below his name on a phone
    var P = last(nameOf(r.id)) + ': paid ' + $M(r.dollars), x = r.live ? 'playing like' : 'played like', a = r.worth * r.cap, b = (r.worthVorp == null ? r.worth : r.worthVorp) * r.cap;
    if (!r.gp) return P + '. He ' + (r.live ? 'has not played yet.' : 'did not play.');
    if (few(r)) return P + '. He ' + (r.live ? 'has played ' : 'played ') + r.gp + ' of ' + r.g + ' games.';
    // under way, the season as he is playing it, on all 82 games for everyone: missed games are on the bar below (Adam, Dec 24, 2026: "we probably want it more per game")
    if (fullFirst(r)) return P + ', ' + x + ' ' + $M(r.full * r.cap) + ' over a full season.';
    if (v === 'apart') return P + ', ' + x + ' ' + $M(Math.min(a, b)) + ' to ' + $M(Math.max(a, b)) + '.';
    return P + ', ' + x + ' ' + $M(a) + '.';
  }

  /* The first thing on the tab: one label, where it sits between overpaid and underpaid, and the two numbers behind it (Adam, Dec 27, 2026). */
  function callCard(S, r) {
    var off = healed(), c = SP.call(S, FORE, r.id, off, MODEL), nm = last(nameOf(r.id)), C = S.cap, B = SP.CALL;
    if (!c) return {top: '', why: ''};
    var whose = nm + (/s$/.test(nm) ? '’' : '’s'), what = c.whole ? whose + ' contract' : S.live ? whose + ' contract, this season' : whose + ' ' + S.season + ' season';
    if (c.early) return {why: '', top: card('pv-call', '<p class="pv-cw">' + esc(what) + '</p><p class="pv-cl">Too early to say</p><p class="pv-pool">He ' + (S.live ? 'has played ' : 'played ') + (r.gp || 'none') + ' of ' + r.g + ' games, too few to set against his pay.</p>')};
    var at = c.end ? (c.end > 0 ? 3 : -3) : c.step, tone = c.step > 0 ? 'up' : c.step < 0 ? 'down' : 'even', k = kindOf(S.season, r.id), n = [];
    var h = '<p class="pv-cw">' + esc(what) + (c.whole ? ', through ' + c.to : '') + (off ? ', injuries ignored' : '') + '</p><p class="pv-cl ' + tone + '">' + c.label + '</p>'
      + '<div class="pv-cs" role="img" aria-label="' + (c.step ? c.size : 'Fair value') + ', on a scale from heavily overpaid to heavily underpaid">' + [-3, -2, -1, 0, 1, 2, 3].map(function (i) { return '<i class="s' + (i + 3) + (i === at ? ' on' : '') + '"></i>'; }).join('') + '</div><div class="pv-ck" aria-hidden="true"><span>Overpaid</span><span>Fair</span><span>Underpaid</span></div>';
    n.push((c.end ? c.size + ': worth' : 'Worth') + ' about <b>' + $M(c.worth, 0) + '</b>' + (c.whole ? ' a season through <span class="pv-nb">' + c.to + '</span>' : '') + ', paid <b>' + $M(c.pay, 0) + '</b>.');
    if (c.rank) n.push('Ranks <b>' + ordinal(c.rank) + '</b> of ' + c.of + (S.live ? ' contracts.' : ' that season.'));
    if (c.turned) n.push('An option on his deal cancels out that gap, so it reads as fair.');
    if (c.whole && !off && c.now != null && c.now !== c.step) n.push('This season alone: <b>' + SP.CALLED[c.now].toLowerCase() + '</b>.');
    if (c.close) n.push('It’s a close call: the gap is inside the model’s usual miss.');
    if (S.live && dealable() && SP.thin(FORE, r.id)) n.push('<b>Low sample</b>, so expect it to move.');
    var top = Math.max(c.worth, c.pay), a = c.whole ? ' a season' : '';
    h += money('Paid' + a, c.pay, top, 'pv-paid', 0) + money('Worth' + a, c.worth, top, 'pv-worth', 0) + '<p class="pv-ln"><b>Worth</b> is what his play should cost a team trying to win a title.<wce-why k="nba.worth"></wce-why></p>';
    var tags = [c.close ? 'Close call' : '', S.live && dealable() && SP.thin(FORE, r.id) ? '<b>Low sample</b>' : ''].filter(Boolean);
    if (tags.length) h += '<p class="pv-tag">' + tags.map(function (x) { return '<span>' + x + '</span>'; }).join('') + '</p>';
    var amt = function (x) { return $M(x * C); }, T = c.whole && FORE.tested && FORE.tested.span, Q = T && T.labels, past = '';
    if (Q) {
      var less = function (a) { return a.reduce(function (z, i) { return z + Q[i][0] * Q[i][1]; }, 0) / a.reduce(function (z, i) { return z + Q[i][0]; }, 0); }, wrong = (Q['1'][0] * Q['1'][1] + Q['-1'][0] * (1 - Q['-1'][1])) / (Q['1'][0] + Q['-1'][0]);
      past = '<p class="pv-pool"><b>How they held up.</b> We put the same labels on ' + T.all.contracts.toLocaleString('en-US') + ' past contracts, using only what was known then. ' + pc(less(['-3'])) + ' of the heavily overpaid players went on to be worth less than their pay, and ' + pc(1 - less(['3'])) + ' of the heavily underpaid were worth more. A “slightly” is much softer: about 1 in ' + Math.round(1 / wrong) + ' went the other way.</p>';
    }
    return {top: card('pv-call', h), why: '<p class="pv-ct">' + n.join(' ') + '</p><p class="pv-pool">The labels compare what he should be worth with what he is paid, ' + (c.whole ? 'a season, over every season left on his contract' : 'over a full season') + '. <b>Fair value</b> is a gap under ' + pc(B[0]) + ' of the cap (' + amt(B[0]) + '). <b>Slightly</b> is up to ' + pc(B[1]) + ' (' + amt(B[1]) + '), and <b>heavily</b> starts at ' + pc(B[2]) + ' (' + amt(B[2]) + '). The top and bottom five are the contracts that give their teams the most and the least in all.'
      + (k === 'rookie' || k === 'minimum' ? ' He is on a ' + k + ' deal, where the league sets the pay, so most of these read as underpaid once a player is good.' : '') + ' It is the model’s view of the price for a contender, not of what teams usually pay.</p>' + past};
  }
  /* ------------------------------------------------------------ the four tabs: each question, answered in a sentence and a picture */
  function hasS(n) { return esc(n) + (/s$/.test(n) ? '’' : '’s'); }
  /* Paid against worth, one pair of bars a season. `fore`: a season still to come, so its worth is striped. */
  function pairs(a) {
    var max = Math.max.apply(null, a.map(function (y) { return Math.max(y.pay, y.worth); }).concat(1)), W = function (v) { return Math.max(v > 0 ? 1 : 0, 78 * v / max).toFixed(1); };
    return '<div class="pv-key"><span><i class="k p"></i>Paid</span><span><i class="k"></i>Worth</span>' + (a.some(function (y) { return y.fore; }) ? '<span><i class="k f"></i>Our forecast</span>' : '') + '</div><div class="pv-pairs">' + a.map(function (y) {
      return '<div class="r"><span>' + y.lab + (y.note ? '<small>' + y.note + '</small>' : '') + '</span><div role="img" aria-label="paid ' + $M(y.pay, 0) + ', worth ' + $M(y.worth, 0) + '"><p><i class="p" style="width:' + W(y.pay) + '%"></i><b>' + $M(y.pay, 0) + '</b></p><p><i' + (y.fore ? ' class="f"' : '') + ' style="width:' + W(y.worth) + '%"></i><b>' + $M(y.worth, 0) + '</b></p></div></div>';
    }).join('') + '</div>';
  }
  /* The pairs in one sentence. A gap under 3% of the cap reads as about even. */
  function saying(a, cap, was) {
    var paid = was ? 'he was paid' : 'he’s paid', wor = was ? 'he was worth' : 'he’s worth';
    var T = 0.03 * cap, up = a.filter(function (y) { return y.worth - y.pay >= T; }), dn = a.filter(function (y) { return y.worth - y.pay <= -T; }), n = a.length;
    var on = function (z) { var i = a.indexOf(z[0]), s = z.map(function (y) { return y.season; }); return s.length > 2 && z.every(function (y, k) { return y === a[i + k]; }) ? s[0] + ' to ' + s[s.length - 1] : s.length > 1 ? s.slice(0, -1).join(', ') + ' and ' + s[s.length - 1] : s[0]; };
    var end = n > 1 ? ' in every season left' : '';
    if (up.length === n) return 'Worth more than ' + paid + end + '.';
    if (dn.length === n) return 'Paid more than ' + wor + end + '.';
    if (!up.length && !dn.length) return 'Paid about what ' + wor + end + '.';
    return (up.length ? 'Worth more than ' + paid + ' in ' + on(up) + '.' : '') + (dn.length ? (up.length ? ' ' : '') + 'Paid more than ' + wor + ' in ' + on(dn) + '.' : '') + (up.length + dn.length < n ? ' About even otherwise.' : '');
  }
  function dealFront(S, r) {
    var d = wholeOf(S, r.id, healed()), C = S.cap, c, a;
    if (d && !d.none && d.n > 1) {
      a = d.years.map(function (y, i) {      // this season at the pace of a whole one, as in the exact numbers
        return {season: y.season, lab: y.season, note: d.ext && y.season === d.ext.from ? 'extension starts' : {p: 'his option', t: 'team option', m: 'both must agree'}[y.who] || (i ? '' : 'games left'), pay: y.pay / (y.rest || 1), worth: y.worth / (y.rest || 1), fore: i > 0};
      });
      return '<p class="pv-say1">' + saying(a, C) + '</p>' + pairs(a) + '<div class="pv-sum"><span>Added up from today' + (d.years.some(function (y) { return y.who; }) ? ', options counted' : '') + '</span><b class="' + (d.net < 0 ? 'neg' : '') + '">' + (Math.abs(d.net) < 5e5 ? 'Even' : $M(Math.abs(d.net)) + (d.net < 0 ? ' behind' : ' ahead')) + '</b></div>';
    }
    c = SP.call(S, FORE, r.id, healed(), MODEL);
    if (!r.gp && !healed()) return '<p class="pv-say1">He ' + (S.live ? 'hasn’t played yet' : 'didn’t play') + ', and was paid ' + $M(r.dollars, 0) + '.</p>';
    a = [{season: S.season, lab: S.season, note: c && !c.early ? 'over 82 games' : r.gp + ' of ' + r.g + ' games', pay: r.pay * C, worth: c && !c.early ? c.worth : r.worth * C}];
    return '<p class="pv-say1">' + (c && c.early ? 'Too few games to say yet.' : saying(a, C, !S.live)) + '</p>' + pairs(a);
  }
  /* Everyone's points added a game, best first. */
  function ladder(S) {
    return S._ladder || (S._ladder = Object.keys(S.rows).map(function (k) { return S.rows[k]; }).filter(function (x) { return x.level && x.level.rank; }).sort(function (a, b) { return a.level.rank - b.level.rank; }));
  }
  function goodFront(S, r) {
    var g = r.level, A = ladder(S); if (!g || !r.title || r.worth == null || r.pay < MODEL.floor || !A.length) return '';
    var pos = esc(String(astPosOf(r.p) || 'player').toLowerCase()), nm = last(nameOf(r.id)), now = S.live, x = Math.abs(g.game);
    var h = '<p class="pv-say1">' + (x < 0.05 ? 'His team ' + (now ? 'is' : 'was') + ' about as good with him as with an average ' + pos + '.' : 'His team ' + (now ? 'is' : 'was') + ' about <b>' + x.toFixed(1) + ' points a game ' + (g.game > 0 ? 'better' : 'worse') + '</b> with him than with an average ' + pos + '.') + '</p>';
    // how many players sit at each level, half a point at a time, and which bar is his
    var v = A.map(function (q) { return q.level.game; }), B = function (z) { return Math.floor(z * 2); }, lo = Math.min(B(Math.min.apply(null, v)), B(g.game)), hi = Math.max(B(Math.max.apply(null, v)), B(g.game)), n = [], i;
    for (i = lo; i <= hi; i++) n.push(v.filter(function (z) { return B(z) === i; }).length);
    var top = Math.max.apply(null, n), at = B(g.game) - lo, w = 100 / n.length, mid = (at + 0.5) * w;
    h += '<div class="pv-hist" role="img" aria-label="' + (g.rank ? ordinal(g.rank) + ' of ' + g.of + ' regulars' : 'Too few minutes to rank') + '"><em style="' + (mid > 70 ? 'right:' + (100 - mid - w / 2).toFixed(1) + '%' : mid < 30 ? 'left:' + (mid - w / 2).toFixed(1) + '%' : 'left:' + mid.toFixed(1) + '%;transform:translateX(-50%)') + '">' + esc(nm) + (g.rank ? ', ' + ordinal(g.rank) + ' of ' + g.of : '') + '</em><div>'
      + n.map(function (q, k) { return '<i' + (k === at ? ' class="me"' : '') + ' style="height:' + (k === at ? Math.max(100 * q / top, 12) : q ? Math.max(100 * q / top, 2) : 0).toFixed(1) + '%"></i>'; }).join('') + '</div><u style="left:' + (-lo * w).toFixed(1) + '%"></u></div><div class="pv-hl"><span>Worse</span><span class="z" style="left:' + (-lo * w).toFixed(1) + '%">Average</span><span>Better</span></div>'
      + '<p class="pv-ln">Taller bar: more players at that level. ' + (g.rank ? 'Everyone who plays regular minutes, ' + esc(S.season) + '.' : 'He has too few minutes to rank.') + '</p>';
    if (g.rank) {      // names a fan knows, to place him by
      var s = Math.max(0, Math.min(A.length - 5, g.rank - 3));
      h += '<h4 class="pv-h4">Players at his level</h4><div class="pv-near">' + A.slice(s, s + 5).map(function (q) { return '<button type="button" data-go="' + esc(q.id) + '"' + (q === r || !PIDX[q.id] ? ' disabled' : '') + (q === r ? ' class="me"' : '') + '>' + face(q.id, 48) + '<b>' + ordinal(q.level.rank) + '</b><span>' + esc(last(nameOf(q.id))) + '</span></button>'; }).join('') + '</div>';
    }
    return h;
  }
  /* A hundred seasons as a hundred squares, then his own team. */
  function titleFront(S, r) {
    var g = r.level, t = r.title; if (!g || !t || r.worth == null || r.pay < MODEL.floor) return '';
    var pos = esc(String(astPosOf(r.p) || 'player').toLowerCase()), a = Math.round(100 * t.base), b = Math.max(0, Math.round(100 * (t.base + t.odds))), o = S.live && r.home, h, k = [], i;
    for (i = 0; i < 100; i++) k.push('<i class="' + (i < Math.min(a, b) ? 'a' : i < b ? 'b' : i < a ? 'c' : '') + '"></i>');
    h = '<p class="pv-say1">Put him on a strong team and it wins the title about <b>' + b + ' times in 100</b>. With an average ' + pos + ' instead, ' + a + '.</p><div class="pv-waf" role="img" aria-label="' + b + ' titles in 100 with him, ' + a + ' with an average ' + pos + '">' + k.join('') + '</div>'
      + '<div class="pv-key"><span><i class="k p"></i>With an average ' + pos + '</span>' + (b === a ? '' : '<span><i class="k' + (b < a ? ' c' : '') + '"></i>' + Math.abs(b - a) + (b > a ? ' more' : ' fewer') + ' with him</span>') + '</div>';
    if (!o) return h;
    var n = SP.titleNow(o.now, MARKET, o.team, S.season, Date.now()), T = esc(cap1(SP.CITY[o.team] || o.team)), mk = n.market; if (n.odds < 0.005) return h;
    var max = Math.max(o.now, mk ? mk.odds : 0, 0.25), bar_ = function (lab, v, cls) { return '<div class="pv-m pv-two ' + cls + '"><div class="pv-l"><span>' + lab + '</span><b>' + share(100 * v) + '</b></div><div class="pv-t"><i style="width:' + Math.max(1, 100 * v / max).toFixed(2) + '%"></i></div></div>'; };
    return h + '<h4 class="pv-h4 pv-gap">' + hasS(T) + ' title chance this season<wce-why k="nba.homeodds"></wce-why></h4><div class="pv-n" id="pvOdds"><b>' + share(100 * n.odds) + '</b><span>' + (mk ? 'halfway between these two' : 'from our simulation of the season') + '</span></div>'
      + (mk ? bar_('Our simulation', o.now, 'pv-worth') + bar_('Betting markets, ' + dayOf(mk.day), mk.odds, 'pv-mkt') : '')
      + (o.gone || o.now < 0.005 ? '' : '<p class="pv-ln">Without him, our simulation gives ' + T + ' <b>' + share(100 * o.without) + '</b>.</p>');
  }
  /* What one of each came to, against the middle player paid like him. The counts and percentiles are the ones in the full list. */
  var PRICES = [['pts', 'A point'], ['reb75', 'A rebound'], ['ast75', 'An assist'], ['stk75', 'A steal or block'], ['tp3', 'A made three'], ['mpg', 'A minute']];
  function prices(S, r) {
    var o = SP.peers(S, r.id);
    return PRICES.map(function (q) {
      var x = SP.statPer(S, q[0], r.id); if (!x) return null;
      // nobody's price is left out: a man with none of it paid without limit, so he sits at the dear end
      var all = o.map(function (y) { return SP.statPer(S, q[0], y.id); }).filter(Boolean).map(function (y) { return y.each == null ? Infinity : y.each; }).sort(function (a, b) { return a - b; }), n = all.length, m = n ? (n % 2 ? all[(n - 1) / 2] : (all[n / 2 - 1] + all[n / 2]) / 2) : null;
      return {name: q[1], each: x.each, usual: n >= 8 && isFinite(m) ? m : null, p: x.peer, thin: r.gp < Math.min(10, 0.35 * r.g)};
    }).filter(Boolean);
  }
  function statsFront(S, r) {
    if (!S.ranks || !r.gp) return '';
    var a = prices(S, r), rk = a.filter(function (x) { return x.p != null; }).sort(function (x, y) { return y.p - x.p; }); if (rk.length < 3) return '';
    var o = SP.peers(S, r.id).map(function (x) { return x.dollars; }), lc = function (s) { return s.replace(/^(A|An) /, '') + 's'; };
    rk = rk.filter(function (x) { return x.name !== 'A minute'; });
    var best = rk[0], low = rk[rk.length - 1];
    var name = function (x) { return {'A steal or block': 'steals and blocks', 'A made three': 'threes'}[x.name] || lc(x.name); };
    return '<p class="pv-say1">For the money, he gives the most in <b>' + name(best) + '</b> and the least in <b>' + name(low) + '</b>.</p><div class="pv-pr">' + a.map(function (x) {
      return '<div class="r"><div class="pv-l"><span>' + x.name + '</span><span><b>' + (x.each ? $each(x.each) : 'none yet') + '</b>' + (x.usual ? '<small>usually ' + $each(x.usual) + '</small>' : '') + '</span></div>' + bar(x.p, {hatch: x.thin}) + '</div>';
    }).join('') + '</div><p class="pv-ln">What each one cost his team' + (S.live ? ' so far this season' : ' in ' + esc(S.season)) + '. “Usually” is the middle of the ' + o.length + ' players paid closest to him, ' + $M(Math.min.apply(null, o), 0) + ' to ' + $M(Math.max.apply(null, o), 0) + '. Bar: percentile against them, so fuller is a better price.' + (a.some(function (x) { return x.thin; }) ? ' Striped bars: a small sample.' : '') + '</p>';
  }
  /* Him and the players paid like him, by worth over all 82 games: the same number the best and worst lists give. Whoever has played too little for that is left out; if
     that is him, everyone is ranked on the season as it went. */
  function likeFront(S, r) {
    if (r.worth == null || !S.ranks) return '';
    var H = healed() ? SP.healthy(S, FORE) : null, all82 = H ? H.by[r.id] != null : r.full != null && !r.fullLow, V = function (x) { return !all82 ? x.worth : H ? H.by[x.id] : x.fullLow ? null : x.full; };
    var o = SP.peers(S, r.id).concat([r]).filter(function (x) { return V(x) != null; }).sort(function (a, b) { return V(b) - V(a); }), at = o.indexOf(r), a = o.map(function (x) { return x.dollars; }), max = V(o[0]), show_ = {}, was = -1;
    if (o.length < 2) return '';
    [0, 1, 2, at - 1, at, at + 1].forEach(function (i) { if (i >= 0 && i < o.length) show_[i] = 1; });
    return '<p class="pv-say1">He ' + (S.live ? 'ranks' : 'ranked') + ' <b>' + ordinal(at + 1) + ' of ' + o.length + '</b> players paid about the same, by what they' + (S.live ? '’re worth this season' : ' were worth') + '.</p>' + Object.keys(show_).map(Number).sort(function (x, y) { return x - y; }).map(function (i) {
      var x = o[i], gap = i > was + 1 ? '<p class="pv-dots" aria-hidden="true">· · ·</p>' : ''; was = i;
      return gap + '<button type="button" class="pv-rk' + (x === r ? ' me' : '') + '" data-go="' + esc(x.id) + '"' + (x === r || !PIDX[x.id] ? ' disabled' : '') + '><span class="k">' + (i + 1) + '</span>' + face(x.id, 40) + '<span class="n">' + esc(nameOf(x.id)) + '<i><u style="width:' + Math.max(1, 100 * V(x) / max).toFixed(1) + '%"></u></i></span><b>' + $M(V(x) * S.cap, 0) + '</b></button>';
    }).join('') + '<p class="pv-ln">Everyone paid ' + $M(Math.min.apply(null, a), 0) + ' to ' + $M(Math.max.apply(null, a), 0) + ', ' + esc(S.season) + ', ' + (all82 ? 'over 82 games each' : 'missed games counted') + '.</p>';
  }
  var TABS = [['deal', 'Deal'], ['player', 'Player'], ['stats', 'Stats'], ['league', 'League']];
  function tabbed(S, r, P) {
    var t = UI.tab, was = !S.live, y = esc(S.season);
    var full = 'See the full math', front = statsFront(S, r);
    var B = {
      deal: ask('deal', was ? 'Was he worth the money in ' + y + '?' : 'Is he worth the money?', dealFront(S, r) + P.inj) + ask('next', 'What would a new deal be worth?<wce-why k="nba.deal"></wce-why>', P.next.top) + ask('past', was ? 'What about his other seasons?' : 'Has he been worth it before?', P.past)
        + more('deal', full, part('call', '', 'Why this label', '', P.call.why) + P.healed + P.whole + P.year + P.next.math + '<div id="pvPast"></div><div id="pvNext"></div>' + P.how.deal),
      player: ask('good', (was ? 'How good was he?' : 'How good is he?') + '<wce-why k="nba.addpg"></wce-why>', P.good && goodFront(S, r)) + ask('title', (was ? 'Could he help win a title?' : 'Can he help win a title?') + '<wce-why k="nba.titleodds"></wce-why>', P.title && titleFront(S, r)) + more('player', full, P.good && P.good + P.title + P.how.player) || '<section class="pv-card"><p class="pv-none">Too little to rate him on this season.</p></section>',
      stats: ask('stats', (was ? 'What did the money buy?' : 'What does the money buy?') + '<wce-why k="nba.per1m"></wce-why>', front || (r.gp ? '' : P.stats)) + (r.gp ? more('stats', 'See every stat', P.stats + P.how.stats, !front) : ''),
      league: ask('like', was ? 'How did he compare?' : 'How does he compare?', likeFront(S, r)) + ask('list', 'Who has the best and worst deals?<wce-why k="nba.dealedge"></wce-why>', P.list) + more('league', full, P.like && P.like + P.listhow + P.how.league)
    };
    return '<div class="pv-split"><div class="pv-col">' + P.call.top + '</div><div class="pv-col"><div class="pv-tabs" role="tablist" aria-label="Value">' + TABS.map(function (x) { return '<button type="button" role="tab" id="pvTab_' + x[0] + '" data-vt="' + x[0] + '" aria-controls="pvPane_' + x[0] + '" aria-selected="' + (x[0] === t) + '" tabindex="' + (x[0] === t ? 0 : -1) + '">' + x[1] + '</button>'; }).join('') + '</div>'
      + TABS.map(function (x) { return '<div class="pv-col" role="tabpanel" id="pvPane_' + x[0] + '" aria-labelledby="pvTab_' + x[0] + '"' + (x[0] === t ? '' : ' hidden') + '>' + B[x[0]] + '</div>'; }).join('') + '</div></div>';
  }
  function turn(k, focus) {
    UI.tab = k;
    TABS.forEach(function (x) { var b = by('pvTab_' + x[0]), p = by('pvPane_' + x[0]), on = x[0] === k; if (!b) return; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; p.hidden = !on; if (on && focus) b.focus({preventScroll: true}); });
    if (k === 'league') dots();
    toTop(by('pvPane_' + k));      // deep in a long tab, the next one starts at its top
  }
  /* Bring this back under the tab bar when its top has gone up past it. */
  function toTop(el) {
    var bar_ = panel().querySelector('.pv-tabs');
    if (bar_ && el.getBoundingClientRect().top < bar_.getBoundingClientRect().bottom - 4) window.scrollTo(0, window.scrollY + el.getBoundingClientRect().top - bar_.offsetHeight - 80);
  }
  /* The dots are drawn to the width they have, so again once they can be seen. */
  function dots() { var w = now(), S = w && DONE[w.s], r = S && S.rows[w.id]; if (r && r.worth != null) drawScatter(S, r); }
  /* This season with injuries off: his pay, what it would be worth on 82 games, and what it is worth as it went. */
  function healedCard(S, r) {
    var H = SP.healthy(S, FORE), w = H && H.by[r.id], C = S.cap, max, p = FORE.players[r.id];
    if (w == null) return '';
    max = Math.max(r.pay, w, r.worth) * C;
    return part('year', 'pv-o1', 'This season, over 82 games', gain((w - r.pay) * C), money('Paid', r.pay * C, max, 'pv-paid') + money('Worth, injuries ignored', w * C, max, 'pv-worth') + money('Worth, injuries counted', r.worth * C, max, 'pv-alone')
      + '<p class="pv-lead">' + esc(last(nameOf(r.id))) + ': paid ' + $M(r.dollars) + ', worth ' + $M(w * C) + ' if nobody had been hurt.</p><p class="pv-pool">' + (H.next[r.id] ? 'He has not played this season, so this is what he should be worth next season.' : 'On 82 games at ' + Math.max(r.min / r.games82, p.well.n).toFixed(0) + ' minutes, playing as well as he does now. He has played ' + r.gp + ' of ' + r.g + '.')
      + ' Everyone else gets 82 games too, and the league is still worth what it is paid. So a player who has not missed any comes out a little lower. The model’s view, not a verdict.</p>');
  }
  /* What this season leaves out: everything after it. */
  function onlyNow(S, r) {
    var d = wholeOf(S, r.id); if (!d || d.none || d.n < 2) return '';
    return '<b>One season of his contract.</b> Over all ' + d.n + ' seasons left he is <b>' + gain(d.net) + '</b> to his team, and he ranks ' + ordinal(d.rank) + ' of ' + SP.wholeDeals(S, FORE).list.length + ' for what he’s paid.' + (kindOf(S.season, r.id) === 'rookie' ? ' That is where a young player’s upside counts.' : '');
  }
  function verdictCard(S, r) {
    if (healed()) { var z = healedCard(S, r); if (z) return z; }
    var C = S.cap, v = SP.reading(r, MODEL, S.live), max = Math.max(r.pay, r.worth, r.full || 0, r.worthVorp || 0, r.gp ? r.alone.worth : 0) * C, n = [], k = kindOf(S.season, r.id);
    var miss = r.g - r.gp, now = S.live;
    r.cap = C; r.live = now;
    if (now && onlyNow(S, r)) n.push(onlyNow(S, r));
    if (r.gp && !few(r) && v === 'apart') {
      var up = r.worth > r.pay && r.worthVorp > r.pay, down = r.worth < r.pay && r.worthVorp < r.pay;
      n.push((up || down ? '<b>Both methods put him ' + (up ? 'above' : 'below') + ' his pay, but not by the same amount.</b>' : '<b>Our two methods disagree on him.</b>')
        + ' Worth also reads how his teams have done with him on the floor. VORP reads only the box score.' + (up || down ? '' : ' Trust neither alone.'));
    }
    if (r.gp && !few(r) && v === 'even') n.push('<b>Too close to call.</b> A ' + $M(Math.abs(r.worth - r.pay) * C) + ' gap is smaller than the model’s usual miss for a player at this level, about ' + $M(SP.usualMiss(r.worth, MODEL, S.live) * C) + '.');
    if (r.likely && r.gp) n.push('Worth is likely between <b>' + $M(r.likely[0] * C) + '</b> and <b>' + $M(r.likely[1] * C) + '</b>, from how far players usually land from this rating a season later.');
    if (r.gp) n.push('<b>Priced for a contender.</b> At this price the players of the best teams add up to the first apron. A quarter of it is how much likelier he makes a title, where a star’s points cost more than the same points spread over three good players. The rest is wins, where every point costs the same. Teams often pay more than this for average players in big minutes.');
    if (r.rank && r.gp) n.push('<b>' + ordinal(r.rank) + ' of ' + S.pool.length + '</b> in worth minus pay.');
    if (now && r.gp && r.mix) {
      // under way: he is priced on the season as it should end, the games so far and a guess at the rest
      n.push('He has played ' + r.gp + ' of ' + r.g + ' games. Worth prices him on about <b>' + Math.round(r.games82) + ' of 82</b> by the end.');
    } else if (r.gp && miss > 0 && r.gp < 0.8 * r.g) n.push('He ' + (now ? 'has missed' : 'missed') + ' ' + miss + ' of ' + r.g + ' games, and missed games count against worth, because the salary is paid either way.');
    if (r.full != null) n.push('<b>Worth over a full season</b> puts him, and everyone else, on all 82 games at the level and minutes he plays.' + (r.full < r.worth - 1e-9 ? ' He misses fewer games than most, so everyone else gains more from it and he comes out under his worth.' : '') + (r.fullLow ? ' <b>Low sample:</b> he ' + (now ? 'has played ' : 'played ') + r.gp + ' of ' + r.g + ' games.' : ''));
    if (k === 'rookie') n.push('On a <b>rookie deal</b>. The league sets that pay by draft slot, so good young players nearly always play above it.');
    if (k === 'minimum') n.push('On a <b>minimum deal</b>. The league sets that pay by years of service.');
    if (r.pay < MODEL.floor) n.push('Less than a full season’s minimum salary, so he is left out of the league ranks here.');
    // the maximum was set off a different cap figure before 2017-18
    if (r.worth > 0.35 && S.season >= '2017-18') n.push('That worth is above where a new contract can start: 35% of the cap (' + $M(0.35 * C) + ') for veterans of about 10 years, or 5% more than a player’s last salary if that is higher.');
    var d = CON[r.id], h = d && !d.then ? (d.history || []).concat(d.years || []).filter(function (y) { return y.season === S.season; }) : [];
    if (h.some(function (y) { return y.tag === 'disputed'; })) n.push('Our sources disagree on this salary, so read the gap loosely.');
    var both = r.mix ? r.mix[0] < 1 : !!r.gp && Math.abs(r.alone.worth - r.worth) * C >= 1e5;
    var over = r.full != null && !r.fullLow ? r.full : r.worth;
    return part('year', 'pv-o1', now ? 'This season' + (r.full != null && !r.fullLow ? ', over 82 games' : ' so far') : 'That season', r.gp ? gain((over - r.pay) * C) : '', money('Paid', r.pay * C, max, 'pv-paid')
      + (fullFirst(r) ? money('Worth over a full season', r.full * C, max, 'pv-worth') + money('Worth, games missed counted', r.worth * C, max, 'pv-alone')
        : money('Worth', r.worth * C, max, 'pv-worth') + (r.full != null ? money('Worth over a full season', r.full * C, max, 'pv-alone') : ''))
      + '<p class="pv-lead">' + esc(line(r, v)) + '</p>'
        + (r.worthVorp != null ? money('Worth, by VORP alone (box score)', r.worthVorp * C, max, 'pv-vorp') : '')
        + (both ? money('On this season alone', r.alone.worth * C, max, 'pv-alone') : '')
        + (now && r.gp ? '<p class="pv-pool">' + (r.mix && both ? mixText(S, r) : 'Through his team’s ' + r.g + ' games, at a full-season rate. ' + (r.mix ? 'He has no earlier NBA season to lean on, so this moves a lot. ' : 'These numbers still move a lot. ')) + 'The model’s view, not a verdict.</p>' : '<p class="pv-pool">The model’s view, not a verdict.</p>')
        + (n.length ? '<ul class="pv-notes"><li>' + n.join('</li><li>') + '</li></ul>' : '') + made(S, r));
  }
  /* How good he is, with the pay left out: points added a game he plays (savant-paid.js level), then what that would do for a
     contender's title odds (title). Each with its likely range. */
  function goodCard(S, r) {
    var g = r.level, t = r.title; if (!g || !t || r.worth == null || r.pay < MODEL.floor) return '';
    var pos = String(astPosOf(r.p) || 'player').toLowerCase(), an = /^[aeiou]/.test(pos) ? 'an ' : 'a ', lo = -5, hi = 10;
    var X = function (v) { return (100 * (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)).toFixed(1); }, P = SP.PARTS, k = g.minutes / 48;
    var h = '<p class="pv-ln">Points added a game' + (g.rank ? ', <b>' + ordinal(g.rank) + ' of ' + g.of + '</b>' : '. Too few minutes to rank') + '</p>'
      + '<div class="pv-rng" role="img" aria-label="Likely between ' + plus1(g.lo) + ' and ' + plus1(g.hi) + '"><i style="left:' + X(0) + '%"></i><u style="left:' + X(g.lo) + '%;width:' + (X(g.hi) - X(g.lo)).toFixed(1) + '%"></u><q style="left:' + X(g.game) + '%"></q></div>'
      + '<div class="pv-rl"><span>likely ' + plus1(g.lo) + ' to ' + plus1(g.hi) + '</span><span>line: average ' + esc(pos) + '</span></div>'
      + '<p class="pv-pool">What his team gains in a game he plays, over ' + an + esc(pos) + ' of average quality in the same ' + g.minutes.toFixed(0) + ' minutes. Games he misses don’t count against him here.' + (few(r) ? ' He ' + (S.live ? 'has played ' : 'played ') + r.gp + ' of ' + r.g + ' games, so this leans on his past seasons.' : '') + '</p>';
    var big = astPosOf(r.p) === 'Center', N = {box: ['His box score', 'This season and his last three, less each year back. BPM and Savant value'], more: ['His lineups beyond it', 'How his teams did with him on the floor, past what the box scores of all ten men said' + (big ? ', and how opponents shoot when he is the one defending' : '')], starts: ['Games started', 'What his coach sees that the rest doesn’t']};
    h += '<h4 class="pv-h4">What it is made of</h4><ul class="pv-why pv-made">' + P.map(function (x) { return '<li><span>' + N[x][0] + '<small>' + N[x][1] + '</small></span><b>' + plus1(r.of[x] * k) + '</b></li>'; }).join('')
      + '</ul><p class="pv-pool">Points a game against the average ' + esc(pos) + '. His lineups count only for what the box scores don’t already say, so nothing is in here twice.</p>';
    return part('good', 'pv-good', 'How good he is', '', h);
  }
  /* What he does for a title: a contender with him and without him, then his own team. */
  function titleCard(S, r) {
    var g = r.level, t = r.title; if (!g || !t || r.worth == null || r.pay < MODEL.floor) return '';
    var pos = esc(String(astPosOf(r.p) || 'player').toLowerCase()), to = t.base + t.odds;
    return part('title', 'pv-title', 'What he does for a title', '', '<div class="pv-crown"><div class="pv-l"><span>Championship value</span><b>' + points(t.odds) + '</b></div><p class="pv-pool">' + ordinal(t.rank) + ' of ' + t.of + '. Put him on a contender in an average ' + pos + '’s place and its chance of a title goes from ' + Math.round(100 * t.base) + '% to about <b>' + share(100 * to) + '</b>, likely between ' + share(100 * (t.base + t.lo)) + ' and ' + share(100 * (t.base + t.hi)) + '. Missed games lower this one.</p></div>' + homeLine(S, r));
  }
  /* His own team's title chance this season, kept apart from championship value: that one puts everybody on the same contender. */
  function homeLine(S, r) {
    if (S.live && HOME && HOME.hold) return '<p class="pv-pool">His own team’s title chance failed a check overnight, so it is held back until it passes.</p>';
    var o = S.live && r.home; if (!o) return '';
    var T = esc(cap1(SP.CITY[o.team] || o.team)), pc = function (x) { return share(100 * x); }, day = o.back && dayOf(o.back), n = SP.titleNow(o.now, MARKET, o.team, S.season, Date.now()), mk = n.market;
    var h = '<div class="pv-crown pv-home"><div class="pv-l"><span>' + T + (/s$/.test(T) ? '’' : '’s') + ' title chance this season</span><b>' + pc(n.odds) + '</b></div><p class="pv-pool">'
      + (mk ? 'The plain average of two numbers. <b>Our simulation: ' + pc(o.now) + '.</b> <b>Betting markets: ' + pc(mk.odds) + '</b>, the middle of ' + esc(mk.books.join(', ')) + ' on ' + dayOf(mk.day) + ', with the bookmakers’ cut taken out, from <a href="' + esc(mk.url) + '" target="_blank" rel="noopener">' + esc(mk.source) + '</a>. The markets are in this one number only, and in none of his others.</p><p class="pv-pool">' : '');
    if (o.gone) return h + 'He is listed out for the season, so none of it is his.</p></div>';
    return h + (o.now < 0.005 ? 'Too low for one player to change much.' : 'What he adds is our simulation alone: ' + pc(o.now) + ' with him, about <b>' + pc(o.without) + '</b> without him the rest of the way. That is ' + points(o.odds) + ' he adds' + (o.rank ? ', ' + ordinal(o.rank) + ' in the league' : '') + ', likely ' + plus1(100 * o.lo) + ' to ' + plus1(100 * o.hi) + '.')
      + (day ? ' He is out now and counted from ' + day + ', the day ESPN lists.' : '') + (o.now < 0.005 ? '' : ' This one depends on his team: a star on a bad team adds almost nothing here.') + '</p></div>';
  }
  function dayOf(d) { return new Date(d + 'T12:00:00').toLocaleDateString('en-US', {month: 'short', day: 'numeric'}); }
  function share(v) { var n = Math.round(v); return n < 1 ? 'under 1%' : n + '%'; }
  function plus1(v) { var x = v.toFixed(1); return (+x > 0 ? '+' : +x < 0 ? '−' : '') + x.replace('-', ''); }
  function points(x) { return plus1(100 * x) + ' pts'; }
  /* What his worth is made of: an average player in his minutes, the three parts of how good he is, then titles in place of wins. */
  function made(S, r) {
    var m = SP.madeOf(S, r); if (!m) return '';
    var pos = String(astPosOf(r.p) || 'player').toLowerCase(), u = (r.load || 0) / MODEL.free.load, N = {box: ['His box score', 'This season and his last three'], more: ['His lineups beyond it', 'What the box scores of the ten men on the floor don’t explain' + (pos === 'center' ? ', and how opponents shoot when he is the one defending' : '')], starts: ['Games started', 'What his coach sees that the rest doesn’t'],
      load: ['The offense he carries', u > 0 ? 'Counts as ' + u.toFixed(1) + ' points of usage over the average ' + esc(pos) + '. Extra shots count only as far as he makes them' : 'No more than the average ' + esc(pos) + '’s, as far as he makes his shots. That costs him nothing'],
      less: ['Minutes under the average', 'They count for less the further he is under it, and for nothing from ' + MODEL.free.under + ' points per 100 down']};
    var li = function (name, note, v, sign) { return '<li><span>' + name + '<small>' + note + '</small></span><b>' + (sign && v > 0 ? '+' : '') + $M(v * S.cap) + '</b></li>'; };
    return '<h4 class="pv-h4">What his worth is made of</h4><ul class="pv-why pv-made">' + li('An average ' + esc(pos), 'In his minutes', m.average)
      + m.parts.filter(function (x) { return x.k !== 'less' || x.v < 0; }).map(function (x) { return li(N[x.k][0], N[x.k][1], x.v, true); }).join('') + (m.titles == null ? '' : li('Priced by championships', m.titles > 0 ? 'His points are stacked in one player, and only five can play' : 'Points like his are easier to find, so they swing a title less', m.titles, true)) + '</ul><p class="pv-pool">The parts of his rating are against the average ' + esc(pos) + ', every point at one price. '
      + (m.floor ? 'They add up to less than the lowest full-season minimum, so he is held at that.' : 'They add up to his worth.') + '</p>';
  }
  // how much of his worth each season is, while the season is under way
  function mixText(S, r) {
    var a = r.mix.slice(1).map(function (x, i) { return [i ? S.past[i] : 'last season', Math.round(100 * x)]; }).filter(function (x) { return x[1] >= 1; });
    return 'Worth counts his past seasons too, because ' + r.g + ' games are too few to settle a shooting percentage. The evidence on him is <b>' + Math.max(1, Math.round(100 * r.mix[0])) + '% this season</b>'
      + a.map(function (x, i) { return (i === a.length - 1 && a.length > 1 ? ' and ' : ', ') + x[1] + '% ' + esc(x[0]); }).join('') + '. ';
  }
  /* Injuries off (Adam: "what would Jalen Williams be if not for the injury?"): every dollar on the tab as if nobody had lost a game hurt in three seasons. */
  function canSwitch() { return dealable() && !!FORE.well; }
  function healed() { return UI.inj === 'off' && canSwitch(); }
  function injuryCard(S, r) {
    if (!canSwitch() || !S || !S.live || r.worth == null || !FORE.players[r.id]) return '';
    var on = healed();
    return '<div class="pv-inj' + (on ? ' off' : '') + '" id="pvInj"><button type="button" class="pv-sw" role="switch" aria-checked="' + on + '" data-pv="inj" data-v="' + (on ? 'on' : 'off') + '"><span>Ignore injuries<small>As if nobody in the league had been hurt</small></span><i></i></button></div>';
  }
  function healedHow(S, r) {
    if (!healed() || !S || !S.live || r.worth == null || !FORE.players[r.id]) return '';
    var p = FORE.players[r.id], W = FORE.well.back;
    return part('inj', 'pv-o0', 'What if nobody had been hurt?', '', '<p class="pv-pool">Every player gets all 82 games this season, at the minutes he had been getting: <b>' + p.well.n.toFixed(0) + ' a game</b> for him. How good he is when he plays stays the same.</p><p class="pv-pool"><b>How close is that to what happens?</b> ' + W[0][0] + ' times since ' + esc(FORE.well.from) + ', a regular lost a third of a season or more to injury and was then healthy. With injuries counted, the forecast had those players '
        + [0, 1, 2].map(function (i) { return W[i][1].toFixed(1); }).join(', ').replace(/, ([^,]*)$/, ' and $1') + ' minutes a game too low one, two and three seasons later. With injuries ignored it was still low, by ' + [0, 1, 2].map(function (i) { return W[i][2].toFixed(1); }).join(', ').replace(/, ([^,]*)$/, ' and $1')
        + '. That is only the ones who got healthy, so read this as what he is worth if he does.</p>');
  }
  /* Everything left on his contract, against what he should be worth over the same seasons (savant-paid.js wholeDeal). */
  function wholeOf(S, id, well) { return S && S.live && dealable() && FORE.terms ? SP.wholeDeals(S, FORE, well).by[id] || null : null; }
  function gain(v) { return (v >= 0 ? '+' : '') + $M(v); }
  function span(a, b) { return a === b ? a : a + ' to ' + b; }
  function odds(p) { var n = Math.round(100 * p); return n < 1 ? 'under 1%' : n > 99 ? 'over 99%' : n + '%'; }
  function decides(y) {
    if (y.who === 'm') return 'Both sides must agree to this one, so it counts as nothing.';
    if (y.who === 'p') return 'His option. He stays only if he would not be worth more elsewhere: ' + odds(y.stays) + ' likely.' + (y.owed ? ' The team can then let him go for ' + $M(y.owed) + '.' : '');
    if (y.owed) return 'Only ' + $M(y.owed) + ' is guaranteed. The chance his team wants the rest: ' + odds(y.stays) + '.';
    return (y.owed === 0 ? 'Not guaranteed' : 'Team option') + ', so it can only help the team: ' + odds(y.stays) + ' likely to keep him.';
  }
  /* A flag over any price that rests more on the average player than on him. */
  function lowNote(id) {
    if (!dealable() || !SP.thin(FORE, id)) return '';
    return '<p class="pv-low"><b>Low sample</b> His own NBA play is ' + (FORE.players[id].own || 'under 1') + '% of the evidence here. The rest is the average player at his position, so expect this to move.</p>';
  }
  function wholeCard(S, r) {
    var off = healed(), d = wholeOf(S, r.id, off), nm = last(nameOf(r.id)), was = off && wholeOf(S, r.id);
    if (!d || d.n < 2) return '';
    if (d.none) return part('whole', 'pv-o0', 'Every season left', '', '<p class="pv-pool">He has ' + d.n + ' seasons left and too little NBA time lately to forecast, so only this season is priced.</p>');
    var all = SP.wholeDeals(S, FORE, off).list.length, near = Math.abs(d.net) < d.miss, k = kindOf(S.season, r.id), n = [], L = d.like;
    var top = Math.max(d.pay, d.worth), h = '<p class="pv-lead">' + esc(nm) + ': worth ' + $M(d.worth, 0) + ' of the ' + $M(d.pay, 0) + ' left on his contract.</p>';
    if (d.worth > d.pay) h = '<p class="pv-lead">' + esc(nm) + ': ' + $M(d.pay, 0) + ' left on his contract, worth ' + $M(d.worth, 0) + '.</p>';
    var w = off ? '<p class="pv-was"><b>Injuries ignored.</b> With them counted: <span class="pv-nb">' + gain(was.net) + '</span>, worth ' + $M(was.worth, 0) + '.' + (d.next ? ' He has not played this season, so this one is taken at what next season would be worth.' : '') + '</p>' : '';
    h += lowNote(r.id) + '<p class="pv-net"><b class="' + (d.net < 0 ? 'neg' : '') + '">' + gain(d.net) + '</b><span>to his team' + (L ? ', <b style="font:inherit;font-weight:600;color:inherit">' + ordinal(L.rank) + ' of ' + L.of + '</b> paid like him' : '') + '</span></p>'
      + '<p class="pv-pool">Worth <b>' + Math.round(100 * d.worth / d.pay) + '%</b> of what he is paid: about ' + $M(d.worth / d.span, 0) + ' a season against ' + $M(d.pay / d.span, 0) + '.' + (L ? ' Paid like him means ' + $M(L.lo, 0) + ' to ' + $M(L.hi, 0) + ' a season.' : '') + (d.rank ? ' That much pay usually gets ' + $M(d.gets, 0) + ', so he ranks <b>' + ordinal(d.rank) + '</b> of all ' + all + ' contracts.' : '') + '</p>';
    w += money('Left to pay from today', d.pay, top, 'pv-paid') + money('Worth over the same games', d.worth, top, 'pv-worth');
    if (d.ext) h += '<ul class="pv-parts">' + [['The deal he is on', d.now], ['His extension, not started yet', d.ext]].map(function (x) {
      return '<li><span>' + x[0] + '<small>' + span(x[1].from, x[1].to) + ': pays ' + $M(x[1].pay) + ', worth ' + $M(x[1].worth) + '</small></span><b>' + gain(x[1].net) + '</b></li>';
    }).join('') + '</ul>';
    var capOf = function (v) { return (100 * v / S.cap).toFixed(1) + '%'; };
    var placeIn = function (i) { var Y = SP.oneSeason(S, FORE, i, off), q = Y.by[r.id]; return q ? ' <b>' + ordinal(q.rank) + '</b> of ' + Y.list.length + ' contracts that season' + (i ? '' : ', over 82 games') + '.' : ''; };
    var max = Math.max.apply(null, d.years.map(function (y) { return Math.max(Math.max(y.pay, y.worth) / (y.rest || 1), y.hi || 0); })) * 1.04, X = function (v) { return (100 * v / max).toFixed(2); };
    h += '<p class="pv-pool">In today’s dollars. Salaries rise with the cap, so each season is read as a share of its own cap: 35% of the cap counts the same now or in 2030. Of this season, only the ' + pc(d.years[0].rest) + ' still to play counts. The contract itself says ' + $M(d.salary, 0) + ', all of this season in it.</p>';
    var picks = d.years.filter(function (y) { return y.who; }), seasons = picks.map(function (y) { return y.season; });
    if (picks.length && Math.abs(d.net - (d.worth - d.pay)) >= 1e6) w += '<p class="pv-ln">The two bars are ' + $M(Math.abs(d.worth - d.pay)) + ' apart. The ' + (picks.length > 1 ? 'options in ' + seasons.slice(0, -1).join(', ') + ' and ' + seasons[picks.length - 1] + ' make' : 'option in ' + seasons[0] + ' makes') + ' it <b>' + gain(d.net) + '</b>.</p>';
    w += '<h4 class="pv-h4">Season by season, share of the cap</h4><div class="pv-key"><span><i class="p"></i>Pay</span><span><i></i>Worth</span>' + (d.years[1].hi ? '<span><i class="r"></i>Likely</span>' : '') + '<span class="e">Counts for</span></div>' + d.years.map(function (z, i) {
      // the rest of this season is drawn at its pace for a whole one, so it can be set beside the others; what it counts for is the rest alone
      var y = z.rest ? Object.assign({}, z, {pay: z.pay / z.rest, worth: z.worth / z.rest}) : z, a = Math.min(y.pay, y.worth), g = y.worth < y.pay;
      return '<div class="pv-yr pv-dy">' + (d.ext && y.season === d.ext.from ? '<span class="t">Extension starts</span>' : '') + '<span>' + y.season + '</span><span class="d" role="img" aria-label="' + (y.rest ? 'the rest of it, at a full-season pace, ' : '') + 'pays ' + capOf(y.pay) + ' of the cap, worth ' + capOf(y.worth) + (y.hi ? ', likely ' + capOf(y.lo) + ' to ' + capOf(y.hi) : '') + '">' + (y.hi ? '<em style="left:' + X(y.lo) + '%;width:' + X(y.hi - y.lo) + '%"></em>' : '') + '<u class="' + (g ? 'neg' : '') + '" style="left:' + X(a) + '%;width:' + X(Math.abs(y.worth - y.pay)) + '%"></u><s style="left:' + X(y.pay) + '%"></s><q style="left:' + X(y.worth) + '%"></q></span><span class="g">' + gain(y.counts) + '</span>'
        + '<small>Pays <b>' + capOf(y.pay) + '</b> (' + $M(y.salary) + '), worth <b>' + capOf(y.worth) + '</b>' + (y.hi ? ', likely ' + Math.round(100 * y.lo / S.cap) + ' to ' + pc(y.hi / S.cap) : '') + '.' + (y.rest ? ' Only the ' + pc(y.rest) + ' left of it counts.' : '') + placeIn(i) + (y.who ? ' ' + decides(y) : '') + '</small></div>';
    }).join('');
    if (d.years[1].hi) n.push('<b>Likely</b> is where 8 in 10 past players forecast like him ended up in a season that far off. Worth is the best single guess inside it.');
    n.push(off ? '<b>No missed games at all.</b> This season is priced on 82 games for everyone, and so is every season after it. His pay is what it is.' : '<b>No missed games ahead.</b> Every season after this one is priced as if he, and everyone else, can play, because nobody can say who will get hurt. So staying healthy stands out less there than it does this season. <b>Games already missed don’t count here,</b> and neither does money already paid: they are gone whatever happens next. For the rest of this season he is priced on the games he should play, from how often he has played so far.');
    if (near) n.push('<b>Too close to call.</b> This is smaller than the model’s usual miss over that many seasons, about ' + $M(d.miss) + '.');
    n.push('Of past players forecast like him, 1 in 10 were worth under <b>' + $M(d.later.lo) + '</b> over the ' + (d.n > 2 ? d.n - 1 + ' seasons' : 'season') + ' after this one, and 1 in 10 over <b>' + $M(d.later.hi) + '</b>. The forecast is ' + $M(d.later.worth) + '.');
    if (d.unsure) n.push('Our sources disagree on whether ' + $M(d.unsure) + ' of this is guaranteed. It is counted as guaranteed.');
    if (k === 'rookie' || k === 'minimum') n.push((k === 'rookie' ? 'He is on a <b>rookie deal</b>' : 'He is on a <b>minimum deal</b>') + ', where the league sets the pay' + (d.ext ? '. His extension is where a team set it.' : ', so most of these come out ahead.'));
    return part('whole', 'pv-o0', 'Every season left on his contract', '', '<div id="pvWhole">' + w + h + '<ul class="pv-notes"><li>' + n.join('</li><li>') + '</li></ul></div>');
  }
  function wholeHow() {
    var T = FORE.tested.span, g = (100 * FORE.grow).toFixed(1);
    return '<h4 class="pv-h4">How a whole contract is priced</h4>'
      + '<p class="pv-pool"><b>Each season left</b> is priced on what he should be by then: his level and his minutes, with age, room to grow and the chance he is out of the league in them. No missed games are forecast for anyone: past injuries said too little about later ones. So a player who is hurt often is priced here as if he can play, and his injuries are yours to weigh. The rest of this season uses his worth below, for the games he should still play.' + ' Then each season is priced by championships, the same way as worth: a star is what makes a contender, so his points cost more. For players under 28 the seasons after the next one are then moved a little, to what young players said to be worth that much went on to be worth: the good ones got further than a forecast expects. To set what a title chance costs in these seasons, nobody counts for more than the most the league lets him be paid: what the best are worth beyond that is money left for everyone else.' + '</p>'
      + '<p class="pv-pool"><b>The cap grows</b> from ' + $M(FORE.caps[0], 0) + ' in ' + esc(FORE.cap.season) + (FORE.cap.set ? '' : ', the league’s own projection,') + ' by the same ' + g + '% every year after it. That part is our assumption. Pay and worth are both read as a share of the cap in their own season, so a contract does not look worse only because salaries go up. If the cap grows slower than that, a set salary takes up more of it.</p>'
      + '<p class="pv-pool"><b>Paid like him</b> is the ' + SP.PEERS + ' or so contracts that pay closest to his a season, ranked on what each gives or costs a season. His place in the whole league uses the same group: what he gives beyond his pay, less what they give on average, over every season left.</p>'
      + '<p class="pv-pool"><b>Options</b> count for whoever holds them. A team option can only help the team and a player option can only cost it. The choice is made later, so each is priced over how far forecasts like his usually move by then. That is why an option season can count for something other than worth minus pay.</p>'
      + '<p class="pv-pool"><b>Games already played</b> are left out, this season’s too, because nobody can get them back. The number starts today.</p>'
      + '<p class="pv-pool"><b>Next to GM Savant.</b> This is what the deal is worth from today. GM Savant grades the same deal on what was known the day it was signed, so the two can disagree, most of all on the very best players.</p>'
      + '<p class="pv-pool"><b>How it did before.</b> We priced ' + T.all.contracts.toLocaleString('en-US') + ' past contracts with seasons still to go (' + esc(T.from) + ' to ' + esc(T.to) + ') and compared them with what the players went on to be worth. Its misses were ' + Math.round(100 * (1 - T.all.said[1] / T.all.flat[1])) + '% smaller than assuming each player would stay as he was, and of the 10 contracts it had lowest each summer, ' + pc(T.each_summer.said.worst_10_below_zero) + ' did come out below zero. The model’s view, not a verdict.</p>';
  }
  /* The league's contracts on one ladder: the five best, him, the five worst. This season by itself, everyone by the same rule, or every season
     left. The Leaderboard Builder has the rest of them. */
  function listCard(S, r) {
    if (!dealable() || !S.live || !FORE.terms || r.worth == null || SP.oneSeason(S, FORE, 0).list.length < 10) return '';
    return '<div class="pv-seg pv-two" role="group" aria-label="Which seasons">' + seg('yr', '0', 'This season') + seg('yr', 'all', 'All years left') + '</div><div id="pvList">' + listBody(S, r) + '</div>';
  }
  function listOf(S) { return UI.yr === 'all' ? SP.wholeDeals(S, FORE, healed()) : SP.oneSeason(S, FORE, 0, healed()); }
  function listBody(S, r) {
    var all = UI.yr === 'all', Y = listOf(S), ids = Y.list, n = ids.length, at = ids.indexOf(r.id), k = Math.min(5, Math.floor(n / 2)), show_ = {}, was = -1, i;
    for (i = 0; i < k; i++) show_[i] = show_[n - 1 - i] = 1;
    if (at >= 0) show_[at] = 1;
    var d = Y.by[r.id], say = at < 0 ? 'He isn’t ranked: too few games.' : last(nameOf(r.id)) + ' is <b>' + ordinal(at + 1) + ' of ' + n + '</b>. He’s worth <b>' + $M(d.worth / (d.span || 1), 0) + '</b>' + (all ? ' a season' : '') + '. That much pay usually gets <b>' + $M(d.gets, 0) + '</b>.';
    return '<p class="pv-say1">' + say + '</p>' + Object.keys(show_).map(Number).sort(function (a, b) { return a - b; }).map(function (i) {
      var id = ids[i], x = Y.by[id], me = id === r.id, gap = i > was + 1 ? '<p class="pv-dots" aria-hidden="true">· · ·</p>' : '', a = all ? x.span : 1; was = i;
      return gap + '<button type="button" class="pv-peer' + (me ? ' me' : '') + '" data-go="' + esc(id) + '"' + (me || !PIDX[id] ? ' disabled' : '') + '><span class="k">' + (i + 1) + '</span>' + face(id, 36) + '<span>' + esc(nameOf(id)) + '<br><small>' + ['paid ' + $M(x.pay / a, 0), all ? 'to ' + x.to.slice(0, 2) + x.to.slice(5) : '', SP.thin(FORE, id) ? 'low sample' : ''].filter(Boolean).join(', ') + '</small></span><span class="m"><b class="' + (x.worth / a < x.gets ? 'neg' : '') + '">worth ' + $M(x.worth / a, 0) + '</b><br>usually ' + $M(x.gets, 0) + '</span></button>';
    }).join('') + '<p class="pv-ln">“Usually” is what that pay gets a team. ' + (all ? 'Dollars are a season. The rank counts every season left.' : esc(S.season) + ', over 82 games each.') + '</p>';
  }
  function listHow(S, r) {
    if (!listCard(S, r)) return '';
    var off = healed();
    return part('list', 'pv-o3', 'How the best and worst list works', '', '<p class="pv-pool"><b>The order</b> is what each contract gives beyond its pay, less what the ' + SP.PEERS + ' or so contracts closest in pay give on average. Most contracts give less than they cost, and the biggest give up the most. So a star worth what he’s paid is a rare deal, while a man on the minimum who gives nothing is a common one. By plain worth minus pay the star would rank behind him, because the minimum is all that man can lose.</p><p class="pv-pool"><b>This season</b> is what each contract gives or costs its team this season alone: how he is playing now, over 82 games, less this season’s salary. Nothing from later years is in it. Rookies are priced like everyone else. ' + (off ? '' : 'Missed games are not held against anyone, and men under a quarter of their team’s games are left out. ') + SP.oneSeason(S, FORE, 0, off).list.length + ' contracts.</p>'
      + '<p class="pv-pool"><b>All years left</b> is from today to each contract’s last season, options and extensions counted, in today’s dollars. It adds up every season left, so a long contract can rank higher or lower than a short one that is as good a season. ' + SP.wholeDeals(S, FORE, off).list.length + ' contracts.</p>'
      + (off ? '<p class="pv-pool"><b>Injuries ignored:</b> as if nobody had been hurt, so the ones who were move up.</p>' : '') + '<p class="pv-pool">The Leaderboard Builder has every contract, under “Best contracts” and “Worst contracts”.</p>');
  }
  function relist() {
    var w = now(), S = w && DONE[w.s], r = S && S.rows[w.id], el = by('pvList');
    if (!r || !el) return;
    el.innerHTML = listBody(S, r);
    panel().querySelectorAll('[data-pv=yr]').forEach(function (b) { b.setAttribute('aria-pressed', String(UI.yr === b.dataset.v)); });
  }
  /* What he would be worth on a new deal from next season on. The season under way only. */
  var LOOKS = {sh3: 'tp3', sh2: 'tp2', ft: 'ft', a3: 'tp3a', usg: 'usg', ast: 'ast', tov75: 'tov75', oreb: 'oreb', dreb: 'dreb', stl: 'stl', blk: 'blk', onoff: 'onoffadj', mpg: 'mpg'};
  var YEARS = 3;      // the length the sentence and the math are about
  function dealCard(id, d) {
    var none = {top: '', math: ''};
    if (FORE && FORE.hold) return {top: '<p class="pv-pool">This forecast failed a check overnight, so it is held back until it passes.</p>', math: ''};
    if (FORE && FORE.wait) return {top: '<p class="pv-pool">What he would be worth on a new deal starts once teams have played ' + SP.MIN_GAMES + ' games.</p>', math: ''};
    if (!dealable() || !SP.newDeal(FORE, id, 1)) return none;
    return {top: '<div id="pvDealTop">' + dealTop(id) + '</div>', math: part('deal', 'pv-o0', 'A new deal, season by season', '', '<div id="pvDeal">' + dealBody(id, d) + '</div>' + dealHow(id))};
  }
  /* What he would be worth a year on a new deal of every length, with the range he is likely to land in. */
  function dealTop(id) {
    var off = healed(), a = [1, 2, 3, 4, 5].map(function (n) { return SP.newDeal(FORE, id, n, off); }), q = a[YEARS - 1], low = function (x) { return x.worth < 1.25 * MODEL.floor; };
    var max = Math.max.apply(null, a.map(function (x) { return x.hi; }).concat(0.05)) * 1.04, X = function (v) { return (100 * Math.min(1, v / max)).toFixed(2); };
    return '<p class="pv-say1">' + (low(q) ? '<b>About the minimum</b>' : 'About <b>' + $M(q.dollars, 0) + ' a year</b>') + ' on a new ' + YEARS + '-year deal.</p>' + (off ? '<p class="pv-was"><b>Injuries ignored.</b> With them counted: about ' + $M(SP.newDeal(FORE, id, YEARS).dollars) + ' a year.</p>' : '')
      + '<div class="pv-key"><span><i></i>Our price</span><span><i class="r"></i>Likely, 8 in 10</span></div>' + a.map(function (x, i) {
        return '<div class="pv-yr pv-len"><span>' + (i + 1) + (i ? ' years' : ' year') + '</span><span class="d" role="img" aria-label="' + $M(x.dollars, 0) + ' a year, likely ' + $M(x.from, 0) + ' to ' + $M(x.to, 0) + '"><em style="left:' + X(x.lo) + '%;width:' + (X(x.hi) - X(x.lo)).toFixed(2) + '%"></em><q style="left:' + X(x.worth) + '%"></q></span><span class="g">' + (low(x) ? 'minimum' : $M(x.dollars, 0)) + '</span></div>';
      }).join('');
  }
  function dealOdds(id) {
    var n = YEARS, q = SP.newDeal(FORE, id, n, healed()), none = q.lo < MODEL.floor;
    return '<p class="pv-pool">Of past players forecast like this, 1 in 10 ended up ' + (none ? 'worth less than a minimum salary' : 'worth less than <b>' + $M(q.from) + '</b>' + (n > 1 ? ' a year' : '')) + ', and 1 in 10 more than <b>' + $M(q.to) + '</b>. The model’s view, not a verdict.</p>';
  }
  /* What he has missed, from the injury reports. None of it is in his price but the season after a tear: the long absences of the last three seasons, then the short knee, back and Achilles ones. */
  function outs(p) {
    var y = +FORE.season.slice(0, 4), t = (p.out || []).map(function (x) {
      if (x[0] == null) return 'short absences with the knee, back or Achilles, ' + x[2] + ' games in three seasons';
      return x[1] + ', ' + x[2] + ' games ' + (x[0] === y ? 'this season' : x[0] === y - 1 ? 'last season' : 'in ' + x[0] + '-' + String((x[0] + 1) % 100).padStart(2, '0'));
    }).join('; ');
    if (p.rep) t += (t ? '. ' : '') + 'He lost 40% or more of two of his last three seasons to injury. ' + FORE.tested.games[2] + ' regulars like that played ' + FORE.tested.games[3] + ' games the next season, other regulars ' + FORE.tested.games[4] + '. That is not in his price';
    if (p['if'].health[0]) t += (t ? '. ' : '') + 'Players are usually a little below themselves the season after a torn ACL, Achilles or knee tendon';
    if (p.torn) t += '. A tear like his takes about a year, so he may miss ' + (p.torn[1] >= 0.995 ? 'all' : Math.max(1, Math.round(100 * p.torn[1])) + '%') + ' of next season. That is not in his price either';
    return esc(t.charAt(0).toUpperCase() + t.slice(1));
  }
  /* The kinds of long absence that players have come back from further off this forecast than luck, for the season it was most off. */
  function leaning(p) {
    var y = +FORE.season.slice(0, 4), x = (p.out || []).filter(function (x) { return x[0] >= y - 1 && FORE.leans && FORE.leans[x[1]]; })[0], v = x && FORE.leans[x[1]];
    return v ? ' One caution: ' + v[0] + ' regulars who missed 20 games or more in a row with ' + (/^(broken|sore|knee|torn)/.test(x[1]) ? 'a ' : '') + esc(x[1]) + ' played ' + most(v[1]) + ' minutes a game than this expects, ' + ['', 'the next season', 'two seasons on', 'three seasons on'][v[2]] + '. It is not in his price.' : '';
  }
  function most(x) { return Math.abs(x).toFixed(1) + (x < 0 ? ' fewer' : ' more'); }
  function afterOne(t) {        // [men, minutes a game past the forecast, its standard error] a season ahead: a gap inside its error is not a gap
    var by = (t[0][1] + t[1][1]) / 2;
    if (Math.abs(by) <= (t[0][2] + t[1][2]) / 2) return 'they played about the minutes this forecast said, so nothing is added or taken off for it.';
    return 'they played about ' + most(by) + ' minutes a game than this forecast said. That is a small group, so it is not in his price. Read the price as possibly a little ' + (by < 0 ? 'high' : 'low') + '.';
  }
  /* What each long absence of his did to the players who had it before him, at his age and at any age. */
  function before(p) {
    var y = +FORE.season.slice(0, 4), mine = {};
    (p.out || []).forEach(function (x) {
      var t = x[0] != null && FORE.after && FORE.after[x[1]], k = t && t.all && JSON.stringify(t.all);
      if (!k) return;
      var q = mine[k] = mine[k] || {t: t, what: x[1], games: 0, from: x[0]};
      q.games += x[2]; q.from = Math.min(q.from, x[0]);      // a tear can cost the end of one season and the start of the next
    });
    var all = Object.keys(mine).map(function (k) { return mine[k]; }).sort(function (a, b) { return b.games - a.games; }).slice(0, 2);
    if (!all.length) return '';
    return '<div class="pv-before"><h4 class="pv-h4">What his ' + (all.length > 1 ? 'injuries' : 'injury') + ' did to players before him</h4>' + all.map(function (q) {
      var a = p.age - (y - q.from), age = a < 25 ? 'under 25' : a < 29 ? '25 to 28' : '29 or older', own = q.t[age], b = own || q.t.all, n = b[0][0];
      var tr = function (name, t) { return '<tr><th scope="row">' + name + '<small>' + t[0][0] + ' players</small></th>' + t.map(function (c) { var v = Math.round(100 * c[1]); return '<td>' + (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v) + '%</td>'; }).join('') + '</tr>'; };
      return '<p class="pv-ln"><b>' + esc(cap1(q.what) + (/^(torn|broken|sore)|surgery|sprain|clot|illness/.test(q.what) ? '' : ' injury')) + '</b></p><table class="pv-look"><thead><tr><th scope="col">Hurt at</th><th scope="col">Next season</th><th scope="col">Second</th><th scope="col">Third</th></tr></thead><tbody>'
        + (own ? tr(age, own) : '') + tr('Any age', q.t.all) + '</tbody></table><p class="pv-pool">By the third season ' + Math.round(100 * b[2][2]) + '% of ' + (own ? 'the players hurt ' + (age === 'under 25' ? '' : 'at ') + age : 'them') + ' were in the league, against ' + Math.round(100 * b[2][3]) + '% of healthy players like them.' + (n < 20 ? ' ' + n + ' players is a small group, so read it loosely.' : '') + '</p>';
    }).join('') + '<p class="pv-pool">Total minutes in the seasons after, against the 20 healthy players most like each of them in age, minutes and level the year before. Everyone here missed 20 games or more in a row and had been playing 15 minutes a game. This is here to read. The only part of it in his price is playing a little below himself the season after a torn ACL, Achilles or knee tendon.</p></div>';
  }
  function dealBody(id, d) {
    var n = YEARS, off = healed(), q = SP.newDeal(FORE, id, n, off), p = q.player, C = FORE.cap.cap, y0 = +FORE.from.slice(0, 4), h = '';
    var ss = p.w.map(function (w, i) {
      var s = (y0 + i) + '-' + String((y0 + i + 1) % 100).padStart(2, '0');
      return {s: s, w: w * FORE.caps[i], z: SP.likely(FORE, w, i + 1), c: FORE.caps[i], min: Math.round(p.m[i])};
    });
    var max = Math.max.apply(null, ss.map(function (x) { return x.z ? x.z.hi * x.c : x.w; })) * 1.04, X = function (v) { return (100 * v / max).toFixed(2); };
    h += '<div class="pv-key"><span><i></i>Worth</span>' + (ss[0].z ? '<span><i class="r"></i>Likely, 8 in 10</span>' : '') + '</div>' + ss.map(function (x, i) {
      return '<div class="pv-yr pv-dy"><span>' + x.s + '</span><span class="d" role="img" aria-label="worth ' + $M(x.w) + (x.z ? ', likely ' + $M(x.z.lo * x.c) + ' to ' + $M(x.z.hi * x.c) : '') + '">' + (x.z ? '<em style="left:' + X(x.z.lo * x.c) + '%;width:' + X((x.z.hi - x.z.lo) * x.c) + '%"></em>' : '') + '<q style="left:' + X(x.w) + '%"></q></span><span class="g">' + $M(x.w) + '</span>'
        + '<small>' + (x.min < 4 ? 'Likely to play little or not at all' : 'About ' + x.min + ' minutes a game') + (x.z ? '. Likely ' + $M(x.z.lo * x.c) + ' to ' + $M(x.z.hi * x.c) : '') + '</small></div>';
    }).join('');
    var top = h; h = lowNote(id) + dealOdds(id);
    if (q.worth > 0.35) h += '<p class="pv-pool">His price is above where a new contract can start: 35% of the cap (' + $M(0.35 * C) + '), or 5% more than his last salary if that is higher.</p>';
    var end = '<p class="pv-pool">Each season is priced at the cap it will be played under: ' + (FORE.cap.set ? '' : 'a projected ') + $M(C, 0) + ' in ' + esc(FORE.cap.season) + ', then ' + (100 * FORE.grow).toFixed(1) + '% more every year.</p>';
    if (off) return top + h + '<p class="pv-pool"><b>If he had not been hurt.</b> His minutes here are the ones he had been getting, with the games he lost in the last three seasons played. How good he is comes from the games he did play. Turn “Ignore injuries” off to see what moves his number.</p>' + end;
    var e = PIDX[id], me = e && (rowsOf(FORE.season).filter(function (x) { return String(x.id) === id; })[0] || e.ref), pick = p.pick, by = q.byDollars, rows = [];
    var add = function (k, name, note, only) { var v = by[k]; if (Math.abs(v) >= 1e6 && (!only || v < 0)) rows.push([v, name, note]); };
    add('age', 'Age', Math.floor(p.age) + ' now, against the same player at 27');
    add('floor', 'Beyond his box score', 'How his team does with him on the floor, teammates and opponents held equal (RAPM), against players with stats like his');
    add('health', 'Coming back from a tear', outs(p), true);
    add('playoffs', 'Playoff minutes', 'How his minutes changed when the playoffs started, over his last three. Coaches who trust a player in May keep playing him')
    add('titles', 'Priced by championships', by.titles > 0 ? 'His points swing a title more than the same points spread over three good players' : 'Players at this level are easier to find, so they swing a title less than they add wins');
    add('height', 'Height', (me && me.m && me.m.height ? esc(show(byKey('height'), me.m.height.season.v, null)) : 'his') + ', against the average ' + esc(me && me.pos ? me.pos.toLowerCase() : 'player at his position'));
    add('draft', 'Draft slot', (pick ? 'No. ' + pick : 'undrafted') + ', against a No. 30 pick. It stops counting after his third season');
    rows.sort(function (a, b) { return Math.abs(b[0]) - Math.abs(a[0]); });
    h += '<p class="pv-pool"><b>No missed games.</b> Every season here is priced as if he can play, and so is everyone else’s. ' + ((p.out || []).length && by.health > -1e6 ? 'What he has missed lately: ' + outs(p).replace(/^./, function (c) { return c.toLowerCase(); }) + '. ' : '') + leaning(p) + '</p>';
    if (rows.length) top += '<h4 class="pv-h4">What moves his price on a ' + n + '-year deal, a year</h4><ul class="pv-why">' + rows.map(function (x) { return '<li><span>' + x[1] + '<small>' + x[2] + '</small></span><b>' + (x[0] > 0 ? '+' : '') + $M(x[0]) + '</b></li>'; }).join('') + '</ul>';
    if (p.lost) h += '<p class="pv-pool"><b>Missing a season, at his age.</b> ' + FORE.lost[0][0] + ' good young regulars before him lost most of a season. In their first and second seasons after, ' + afterOne(FORE.lost) + '</p>';
    var V = FORE.moves, by3 = SP.newDeal(FORE, id, 3);
    if (V && by3.worth > 0.03) h += '<p class="pv-pool"><b>If a new team signs him.</b> ' + V['new'] + ' players who signed with a new team since ' + V.from.slice(0, 4) + ' were worth about ' + $M(-V.gap * C) + ' a year less over three seasons than players at the same price and age who re-signed. Either their own teams knew something or the fit didn’t travel. It is not in his price.</p>';
    return top + h + end;
  }
  function dealHow(id) {
    var p = FORE.players[id], T = FORE.tested, me = rowsOf(FORE.season).filter(function (x) { return String(x.id) === id; })[0];
    var rows = FORE.stats.map(function (k, i) {
      var x = p.s[i], m = byKey(LOOKS[k]), c = me && me.m[LOOKS[k]] && me.m[LOOKS[k]].season;
      return m && x[2] != null ? '<tr><th scope="row">' + esc(m.label) + '</th><td>' + (c && c.v != null && x[2] ? esc(show(m, c.v, null)) : '–') + '</td><td><b>' + esc(show(m, x[0], null)) + '</b></td><td>' + x[2] + '%</td></tr>' : '';
    }).join('');
    return before(p) + (rows ? '<h4 class="pv-h4">How much each season counts</h4><p class="pv-pool">A full season counts for more than a short one. Each stat has its own answer to two questions: how big a sample it takes before what he did says more about him than luck does, and how much of it lasts from one year to the next. “Expected” is for next season. The seasons after it lean more on his whole record. All of them lean toward the average at his position until there is enough evidence.</p>'
      + '<table class="pv-look"><thead><tr><th scope="col">Stat</th><th scope="col">This season</th><th scope="col">Expected</th><th scope="col">Evidence from this season</th></tr></thead><tbody>' + rows + '</tbody></table>' : '');
  }
  function dealPriced() {
    var T = FORE.tested;
    return '<h4 class="pv-h4">What a new deal is priced on</h4><ul class="pv-notes pv-priced">'
      + ['<b>How good he will be.</b> His settled stats, how many threes, shots and free throws he takes, and how much his coaches play him.',
        T.short ? '<b>Big samples over small ones.</b> A short season moves the forecast less than a full one, by how much luck is in each stat. We checked ' + T.short[0] + ' players whose short season was a point or more worse than the full one before it. The next season they landed in between, ' + Math.abs(T.short[3]).toFixed(1) + ' points per 100 ' + (T.short[3] < 0 ? 'below' : 'above') + ' the average at their position. The short season had said ' + Math.abs(T.short[1]).toFixed(1) + ' below, the full one ' + T.short[2].toFixed(1) + ' above, and the forecast ' + Math.abs(T.short[4]).toFixed(1) + ' ' + (T.short[4] < 0 ? 'below' : 'above') + '.' : '',
        T.every ? '<b>Every stat, every season.</b> The other stats we have on him count too, ' + T.every[0] + ' of them: shot types, passing, hustle, defense at the rim, matchups and the rest, each over every season on file since 1996-97 and refreshed every night. One by one almost none of them says anything new, so each gets a small say. Together they brought team results closer in ' + T.every[1] + ' of ' + T.every[2] + ' tests on seasons not seen before, and minutes in ' + T.every[5] + ' of ' + T.every[6] + '. A stat too new to have been tested, such as gravity, joins once it has seven finished seasons.' : '',
        '<b>What he does for his team.</b> RAPM on offense and on defense: how many points the team gains with him on the floor, whoever else is out there. It picks up screens, spacing, passing that leads to the assist, and defense that never shows in a box score. It covers three seasons. When he missed much of them it has less to go on, and that part is filled with what players with his box score usually do and half of what he did beyond it before, not with zero.',
        '<b>Where he is headed.</b> Age, season by season. Draft slot counts for three seasons, less each time. After that, what he has done in the NBA already says everything his slot could.',
        '<b>Room to grow.</b> Growth is not a straight line. Players jump at 19 to 21, slow by 23 and are level by about 25, and a big jump one year is partly given back the next. So this reads his age, usage, minutes and level, and his best season of the last three, not only the latest. It is gone at 27. Players who washed out of the league are counted at zero, so it is not learned from the survivors alone.',
        '<b>Upside.</b> Young players in small roles are the hardest to call, both ways. A good surprise is worth more than a bad one costs, because titles come from stars and nobody is priced below a minimum player. So a wide range makes the later seasons worth more. First and second-year players are also read apart from everyone else: the ones who hardly play yet usually gain minutes, and so do high picks who already have a role.',
        '<b>Players most like him.</b> A third of next season’s price comes from a second model, and less of each season after it, where there are fewer past players to learn from. It sorts every player since ' + esc(T.from) + ' by all of the above and reads what the ones most like him went on to be worth. It picks up what a straight line can’t in how a player’s age, shooting and size go together. The two together came closer than the first alone in ' + T.trees.everyone.reduce(function (t, v) { return t + v[4]; }, 0) + ' of ' + T.trees.everyone.reduce(function (t, v) { return t + v[5]; }, 0) + ' tests on seasons neither had seen.',
        '<b>Getting older.</b> The very good last longer. Past 30 the best players have kept most of what age usually takes, in how good they are and in how much they play, and everyone else has lost a bit more than usual, so that is how they are priced. A birthday never makes anyone worth more. For stars of 30 and up, four seasons out, this and the players most like him made the misses ' + Math.round(100 * (1 - T.aging['stars 30 and up'][3][3] / T.aging['stars 30 and up'][3][1])) + '% smaller.',
        '<b>Championships and wins.</b> Each season is put on a contender. Half of its price is how much likelier a title gets: only five men play, so one great player is worth more than three good ones with the same points between them. The other half is wins, where every point costs the same. The price of a title is the one teams have paid on the open market, the same in every season. On ' + T.titles.all.deals.toLocaleString('en-US') + ' signings since ' + esc(T.titles.from) + ' it missed by ' + (100 * T.titles.all.miss).toFixed(1) + '% of the cap on average, against ' + (100 * T.titles.all.miss_by_wins).toFixed(1) + '% by wins alone, and was closer in ' + T.titles.all.better_in + ' of ' + T.titles.all.summers + ' summers. A forecast can miss either way, so each season is the average of everything he may turn out to be, not just the middle.',
        '<b>How much of it is him.</b> The fewer possessions he has played, the closer his numbers sit to the average at his position. Under half his own play, the price is marked low sample.',
        '<b>His size.</b> Height, and every stat is read against players at his position.',
        '<b>How much he will play.</b> His minutes in the games he could play over three seasons, age, weight, and the chance he is out of the league by then. A star who lost a season to injury is still read as the proven player he is, and a good young regular gets half of that: players under 27 who lost a third of a season or more went on to play more than we used to say. Nobody is priced as if he will play 40 minutes a game: past 34, only part of what the numbers say counts, because that is all past stars played. Whether his coaches played him more or less in his last three playoffs counts too: it says how much they will play him later.',
        '<b>Missed games are not forecast.</b> Across ' + T.games[0].toLocaleString('en-US') + ' regulars’ seasons, the games a player had missed explained ' + Math.round(100 * T.games[1]) + '% of the differences in games played the next season, and nothing by the fourth. So every season ahead is what he is worth when he can play, for him and for everyone. It was learned from what past players did in the games they could play. The one injury effect kept is that players run a little below themselves the season after a torn ACL, Achilles or knee tendon.',
        '<b>The market.</b> How far an average starter is above a player any team can have, what carrying the offense adds, and next season’s cap.'].filter(Boolean).map(function (t) { return '<li>' + t + '</li>'; }).join('')
      + '<li><b>Why three past seasons.</b> We tried none to eight. One past season makes this season’s worth miss by about 7% less than none, two take off a little more, and a third or more changes almost nothing. The stats behind a new deal go back up to eight, each season counted by how big its sample is.</li>'
      + '<li><b>Tested and left out.</b> College stats, one-year trends, shooting luck, changes in role and contract years told us nothing more that held up on seasons we kept back. Stars lasting longer than they used to: in the games they could play, stars of 27 to 29 since 2017 have kept a little more of their value three seasons on than the ones before them. That is 14 players, too few to build on yet.'
      + ' Skills that gain in the playoffs, such as rebounding and attacking weak defenders, are real but too small to call before a playoff run: pricing them made no forecast better. A bonus for rare types, like centers who shoot threes, made the forecasts worse: there are few of them, but they have not helped teams win more than their other numbers say.</li>'
      + '<li><b>Stars and winning.</b> We checked ' + T.titles.games.toLocaleString('en-US') + ' games for a bonus on top, in points. There is none: a point from a star wins as much as a point from anyone else, in the playoffs too. A star is worth more because so many of them come from one man.</li>'
      + '<li><b>Fit with teammates.</b> What he does for the men beside him is already in RAPM. We checked every five-man lineup since 2003-04 for anything beyond that. Two lead ball-handlers together score about 1 point per 100 less than their separate numbers say. Two non-shooters cost nothing extra we could measure, though three in a playoff game look costly, on very few minutes. That belongs to a lineup, not to one man, and counting it did not improve forecasts for players who changed teams, so it is not in his price.</li>'
      + '<li><b>Left out,</b> because we have no reliable data: medical reports, and money he brings in off the court.</li></ul>'
      + '<p class="pv-pool"><b>How it tested.</b> Every season since ' + esc(T.from) + ' was forecast using only what was known the summer before. Given who played, it guessed all ' + T.teams.teams + ' teams’ point margins to within ' + T.teams.miss.toFixed(1) + ' points per 100 possessions, against ' + T.bpm.miss.toFixed(1) + ' for BPM alone. On ' + T.deals[0].toLocaleString('en-US') + ' real contracts, with no maximum or minimum deals, half its first-year prices were within ' + (100 * T.deals[1]).toFixed(1) + '% of the cap (about ' + $M(T.deals[1] * FORE.cap.cap) + ') of what the player signed for. It prices stars about ' + (100 * T.stars).toFixed(0) + '% of the cap higher than teams have paid the ones who signed for less than the maximum.' + ' On the ' + T.titles.at_the_maximum.deals + ' who signed for the maximum, pricing by championships cut the average miss from ' + (100 * T.titles.at_the_maximum.miss_by_wins).toFixed(1) + '% of the cap to ' + (100 * T.titles.at_the_maximum.miss).toFixed(1) + '%.' + '</p></details>';
  }
  function payCard(S, r) {      // before 2005-06: what he was paid, and why no worth
    var share = (100 * r.pay).toFixed(1) + '% of the cap';
    return card('pv-o1', '<p class="pv-lead">' + esc(last(nameOf(r.id))) + ': paid ' + $M(r.dollars) + ', ' + share + '.</p><p class="pv-pool">' + (S.season < MODEL.priced_from ? 'We estimate worth from ' + esc(MODEL.priced_from)
      + ' on. Older contract records are too patchy to set a fair price for a point.' : S.early ? 'Worth starts once every team has played ' + SP.MIN_GAMES + ' games. Until then a hot week would decide it.'
      : S.price ? 'What his play was worth could not be loaded. Reload the page to try again.' : 'What a point costs has not been set for ' + esc(S.season) + ' yet, so there is no worth.') + (S.ranks ? '' : ' Only ' + S.pool.length + ' salaries are on file for ' + esc(S.season) + ', too few to rank him either.') + '</p>');
  }

  // a stat's row: name, number, bar. `neutral` bars carry no good or bad colour
  function bar(p, o) {
    if (p == null) return '';
    var c = o.neutral ? 'rgb(142,146,152)' : colorAt(p);
    return '<div class="pv-bar' + (o.hatch ? ' un' : '') + '"><i style="width:' + p + '%;background-color:' + c + '"></i><em style="' + (p > 12 ? 'right:' + (100 - p) + '%;margin-right:7px;color:' + ink(c) : 'left:' + p + '%;margin-left:7px') + '">' + p + '</em></div>';
  }
  function row(key, name, small, val, barHtml, says) {
    return '<div class="pv-row" data-k="' + key + '"><button type="button" class="pv-rl" aria-expanded="false"><span class="pv-n">' + esc(name) + (small ? ' <small>' + small + '</small>' : '') + '</span><b>' + val + '</b></button>'
      + barHtml + '<div class="pv-say" hidden>' + says + '</div></div>';
  }
  // what a stat is and where it comes from; the card's lines on its ◆ mark and its hatching don't apply here
  function about(k) {
    var e = EXPL[k];
    if (!e || typeof e === 'string') return e ? '<p>' + esc(e) + '</p>' : '';
    return '<p>' + esc(e.what) + '</p><p><i>How it’s calculated</i>' + esc(e.formula) + '</p><p><i>Source</i>' + esc(e.source) + '</p>';
  }
  function statCount(S, r, m) {
    var sp = SP.spec(m.key), x = SP.statPer(S, m.key, r.id);
    if (!x) return '';
    var p = UI.pool === 'peer' ? x.peer : x.league, few = r.gp < Math.min(10, 0.35 * r.g), nm = cap1(sp.what);
    var each = sp.one && x.each ? $each(x.each) + ' ' + sp.one : '';      // "$30K a point"; VORP has no unit of its own
    if (m.key === 'vorp' && each) each = $each(x.each) + ' per 1.0';
    var says = '<p>' + esc(nm) + ': <b>' + (x.rough ? 'about ' : '') + amount(x.total) + '</b> ' + (S.live ? 'so far' : 'in ' + esc(S.season)) + ', for ' + $M(r.paid * x.cover) + (S.live ? ' paid ' + (x.cover < 0.97 ? 'over those games' : 'so far') : '') + '.'
      + (x.total < 0 ? ' Below zero he cost points rather than bought them, so losses rank behind every gain, by their size.' : '')
      + (x.cover < 0.97 ? ' The tracking tables cover ' + Math.round(100 * x.cover) + '% of his season' + (S.live ? ' so far' : '') + ', so this is set against that share of his pay.' : '')
      + (SP.SHORT.stats.indexOf(m.key) >= 0 && SP.SHORT.seasons.indexOf(S.season) >= 0 && !words() ? ' Some games’ play-by-play is missing this season, so the count runs short.' : '')
      + (sp.bad && !words() ? ' More of these is not better, so the bar has no color.' : '') + (x.rough ? ' The rate behind it is rounded, so the count is close, not exact.' : '')
      + (m.key === 'drv' && SP.driveRatio(S) > 1.05 ? ' The NBA’s table of how drives ended holds ' + Math.round(100 * (SP.driveRatio(S) - 1)) + '% more drives than this for the season, so those stats are left out.' : '')
      + '</p><div class="pv-src">' + usage(m.key) + '<p>Worked out from <b>' + esc(m.label) + '</b> on his Profile.</p>' + about(m.key) + '</div>';
    return row(m.key, nm, each, (x.rough ? '<span title="close, not exact: the rate behind it is rounded">~</span>' : '') + amount(x.per), bar(p, {neutral: sp.bad || m.neutral, hatch: few}), says);
  }
  /* His number less the usual one, both as the card rounds them, so the three on a row always add up. */
  var PLACES = {num0: 0, ftin: 0, lb: 0, num2: 2, num3: 3, pct3: 3}, AFTER = {pct1: '%', word: '%', sgn: '%', ftin: '"', inch: '"', sec: 's', lb: ' lb'};
  function apart(m, v, usual) {
    var n = m.unit in PLACES ? PLACES[m.unit] : 1, at = function (x) { return Math.round(+(+x).toFixed(n) * Math.pow(10, n)); }, d = at(v) - at(usual);
    return d ? (d < 0 ? '−' : '+') + (Math.abs(d) / Math.pow(10, n)).toFixed(n) + (AFTER[m.unit] || '') : 'same';
  }
  /* A stat that isn't a count (a height, a percentage, an average). Nothing to divide by dollars, so his pay is counted the other way: how far
     he is from what players paid like him usually have. "I'd like to be able to have the contract adjusted numbers for every single stat
     available on his profile" (Adam, Dec 28, 2026). His regular stats show the number itself. */
  function statRate(S, r, m, tagged) {
    var all = tagged && UI.pool === 'league', x = SP.statFor(S, m, r.id, all);
    if (!x) return '';
    var n = smpl(r.p, m.key, 'season'), thin = m.thr && n != null && n < m.thr, sp = SP.spec(m.key), his = esc(show(m, x.v, tagged ? null : x.peer));
    var usual = x.usual == null ? '' : 'usually ' + esc(show(m, x.usual, null)), gap = tagged && usual;
    var why = !tagged || !sp ? '' : sp.kind === 'same' ? 'The count behind it, ' + esc(SP.spec(sp.what).what) + ', has its own row per $1M. This one is a rate' : sp.kind === 'rate' ? esc(SP.WHY[sp.what]) : 'The league’s table behind this one is too incomplete this season to count from';
    var says = '<p>' + (gap ? 'He has <b>' + his + '</b>. ' : '') + (x.usual == null ? 'Too few players paid like him have this number to compare.' : 'The middle player of the ' + x.n + ' paid closest to him with this stat has ' + usual.slice(8) + '.')
      + (why ? ' ' + why + ', so it can’t be split by dollars. ' + (gap ? 'The big number is the gap between the two. ' : '') + 'The bar ranks him ' + (all ? 'against every qualified player on a full salary.' : 'against them.') : '')
      + (m.lower ? ' Lower is better, so the bar is flipped.' : '') + '</p><div class="pv-src">' + about(m.key) + '</div>';
    return row(m.key, m.label, gap ? his + ', ' + usual : usual, gap ? esc(apart(m, x.v, x.usual)) : his, bar(x.peer, {neutral: m.neutral, hatch: thin}), says);
  }
  function statRow(S, r, m) {
    if (UI.view === 'rate') return statRate(S, r, m, false);
    return (SP.counts(m.key) && statCount(S, r, m)) || (SP.spec(m.key) ? statRate(S, r, m, true) : '');
  }
  function list() { return METRICS.filter(function (m) { return !m.ct && !m.pv && SP.STATS[m.key]; }); }

  function best(S, r) {
    if (UI.view === 'rate' || !S.ranks) return '';
    var a = [];
    KNOWN.forEach(function (k) {
      var x = SP.statPer(S, k, r.id), p = x && x[UI.pool];
      if (p != null) a.push([SP.spec(k).what, p]);
    });
    if (a.length < 8) return '';
    a.sort(function (x, y) { return y[1] - x[1]; });
    var t = function (z) { return z.map(function (q) { return esc(q[0]) + ' <b>' + q[1] + '</b>'; }).join(', '); };
    return '<ul class="pv-best"><li><span>His best percentiles for the pay</span>' + t(a.slice(0, 3)) + '</li><li><span>His lowest percentiles for the pay</span>' + t(a.slice(-3).reverse()) + '</li></ul>';
  }

  function statsBody(S, r) {
    var q = UI.q.trim().toLowerCase(), all = list(), ext = extReady(S.season), out = '';
    if (!r.gp) return '<p class="pv-none">He ' + (S.live ? 'has not played yet' : 'did not play') + ', so there is nothing to count or rank.</p>';
    var tell = '<p class="pv-none">Nothing on file here for ' + esc(S.season) + '. The league did not track these yet, or not for him.</p>';
    if (q) {
      var hit = all.filter(function (m) { var sp = SP.spec(m.key); return (m.label + ' ' + sp.what + ' ' + m.sub).toLowerCase().indexOf(q) >= 0; });
      out = hit.map(function (m) { return statRow(S, r, m); }).join('');
      return out || '<p class="pv-none">No stat by that name for this season.</p>';
    }
    if (UI.group === 'main') return best(S, r) + (MAIN.map(function (k) { return statRow(S, r, byKey(k)); }).join('') || tell);
    var subs = [], bySub = {};
    all.forEach(function (m) { if (m.group !== UI.group) return; if (!bySub[m.sub]) { bySub[m.sub] = []; subs.push(m.sub); } bySub[m.sub].push(m); });
    subs.forEach(function (s, i) {
      var h = bySub[s].map(function (m) { return statRow(S, r, m); }).filter(Boolean);
      if (!h.length) return;
      out += '<h4 class="pv-h4">' + esc(s) + '</h4>' + h.join('');
    });
    return (out || (extKnown(S.season) ? tell : '')) + (ext || extKnown(S.season) ? '' : '<wce-loading kind="rows" size="sm" label="Loading the rest of his stats">Loading the rest of the stats…</wce-loading>');
  }
  function seg(name, v, t) { return '<button type="button" data-pv="' + name + '" data-v="' + v + '" aria-pressed="' + (UI[name] === v) + '">' + t + '</button>'; }
  function poolText(S, r, body) {
    if (!r.gp) return '';
    if (!S.ranks) return 'Too few ' + esc(S.season) + ' salaries are on file to rank him, so these are his numbers alone.';
    var o = SP.peers(S, r.id), a = o.map(function (x) { return x.dollars; });
    var range = $M(Math.min.apply(null, a)) + ' to ' + $M(Math.max.apply(null, a));
    var few = body.indexOf('pv-bar un') >= 0 ? ' Striped bars: a small sample.' : '';
    if (UI.view === 'rate') return 'His regular numbers, ranked against about 40 qualified players paid closest to him, ' + esc(S.season) + '.' + few;
    return 'Bar: percentile against ' + (UI.pool === 'peer' ? 'the ' + o.length + ' players paid closest to him, ' + range + ', ' + esc(S.season) + '.'
      : 'all ' + S.pool.length + ' full salaries, ' + esc(S.season) + '.') + few;
  }
  function poolMore(S, r, body) {
    return UI.view === 'rate' || !r.gp || !S.ranks ? '' : 'The big number is how much each $1M bought.' + (UI.pool === 'league' ? ' Minimum and rookie deals fill the top because they cost so little.' : '') + (S.live ? ' This season only, with pay counted so far, so a cold start shows here.' : '')
      + (/<small>[^<]*usually/.test(body) ? ' Stats marked “usually” can’t be split by dollars, so the big number is how far he is from players paid like him.' : '');
  }
  function heading() { return UI.view === 'rate' ? 'His stats, against players paid like him' : 'What each $1M buys'; }
  function statsCard(S, r) {
    var body = statsBody(S, r);
    if (!r.gp) return '<div class="pv-o2" id="pvStats">' + body + '</div>';
    var tell = poolMore(S, r, body);
    return '<div class="pv-o2"><p class="pv-h4" id="pvHead">' + heading() + '</p><div class="pv-seg" role="group" aria-label="How to read the stats">' + seg('view', 'per', 'Per $1M paid') + seg('view', 'rate', 'His regular stats') + '</div>'
      + '<div class="pv-seg pv-small" role="group" aria-label="Compare with" id="pvPool"' + (UI.view === 'rate' ? ' hidden' : '') + '>' + seg('pool', 'peer', 'Paid like him') + seg('pool', 'league', 'Whole league') + '</div>'
      + '<div class="pv-find"><input type="search" id="pvQ" placeholder="Find any stat" aria-label="Find any stat" autocomplete="off" value="' + esc(UI.q) + '"></div>'
      + '<div class="pv-chips" role="group" aria-label="Stat group">' + GROUPS.map(function (g) { return seg('group', g[0], g[1]); }).join('') + '</div>'
      + '<p class="pv-ln" id="pvPoolText">' + poolText(S, r, body) + '</p><div id="pvStats">' + body + '</div><p class="pv-ln" id="pvPoolMore">' + tell + '</p></div>';
  }

  function scatterCard(S, r) {
    if (r.worth == null || !S.pool.length) return '';
    return '<h4 class="pv-h4">The whole league</h4><p class="pv-ln">Above the line, worth beats pay. Navy: paid like him. Tap a dot.</p>'
      + '<svg id="pvSc" height="360" role="img" aria-label="Pay against worth for ' + S.pool.length + ' salaries, ' + esc(S.season) + '"></svg><div class="pv-pick" id="pvPick" aria-live="polite"></div>';
  }
  function topCard(S, r) {
    if (r.worth == null) return '';
    var near = SP.peers(S, r.id), o = near.concat([r]).sort(function (a, b) { return b.worth - a.worth; }), at = o.indexOf(r) + 1;
    var a = near.map(function (x) { return x.dollars; });
    var one = function (x, k) { return '<button type="button" class="pv-peer' + (x === r ? ' me' : '') + '" data-go="' + esc(x.id) + '"' + (x === r || !PIDX[x.id] ? ' disabled' : '') + '><span class="k">' + k + '</span>' + face(x.id, 36) + '<span>' + esc(nameOf(x.id)) + '</span><span class="m">paid ' + $M(x.dollars) + '<br><b>worth ' + $M(x.worth * S.cap) + '</b></span></button>'; };
    return part('like', 'pv-o4', 'Players paid like him, missed games counted', '', '<p class="pv-ln">' + $M(Math.min.apply(null, a)) + ' to ' + $M(Math.max.apply(null, a)) + ', ranked by worth, ' + esc(S.season) + '.</p>'
      + o.slice(0, 5).map(function (x, i) { return one(x, i + 1); }).join('') + (at > 5 ? one(r, at) : '') + scatterCard(S, r));
  }

  /* Every season from his first to his last that has a price, in this season's cap dollars. Loads in the background. */
  function careerCard() { return '<div id="pvCareer"><p class="pv-none">Working out his other seasons…</p></div>'; }
  function career(id) {
    var e = PIDX[id], all = DATA.seasons.filter(function (s) { return s >= MODEL.priced_from && s >= e.oldest; }).sort();
    return Promise.all(all.map(work)).then(function (Ss) {
      return Ss.filter(function (S) { return S && S.rows[id] && S.rows[id].worth != null; }).map(function (S) { return {S: S, r: S.rows[id]}; });
    });
  }
  function careerBody(Y, capNow, now) {      // the last five in sight, and every one of them for the math
    if (!Y.length) return ['<p class="pv-none">No season with both a salary and a price.</p>', ''];
    var max = Math.max.apply(null, Y.map(function (y) { return Math.max(y.r.pay, y.r.worth); })) * 1.04, X = function (v) { return (100 * v / max).toFixed(2); };
    var full = Y.filter(function (y) { return !y.S.live; }), sum = function (k) { return full.reduce(function (t, y) { return t + y.r[k]; }, 0) * capNow; };
    if (!full.length) return ['<p class="pv-say1">This is his first season with a price.</p>', ''];
    var a = full.slice(-5).map(function (y) { return {lab: y.S.season, pay: y.r.pay * capNow, worth: y.r.worth * capNow, note: y.r.min ? '' : 'did not play'}; });
    return ['<p class="pv-say1">' + (full.length > 1 ? 'Over ' + full.length + ' finished seasons' : 'In ' + full[0].S.season) + ' he was paid <b>' + $M(sum('pay'), 0) + '</b> and worth <b>' + $M(sum('worth'), 0) + '</b>.</p>' + pairs(a) + '<p class="pv-ln">In today’s dollars: every season scaled to the ' + esc(now) + ' cap. Missed games count against worth.</p>',
      part('past', 'pv-o5', 'Every season so far', '', (full.length ? '<p class="pv-ln">Paid <b>' + $M(sum('pay'), 0) + '</b>, worth <b>' + $M(sum('worth'), 0) + '</b> over ' + full.length + ' finished season' + (full.length > 1 ? 's' : '') + ', in today’s cap.</p>' : '')
      + '<div class="pv-key"><span><i class="p"></i>Paid</span><span><i></i>Worth</span><span class="e">Worth minus pay</span></div>'
      + Y.slice().reverse().map(function (y) {
        var g = y.r.worth - y.r.pay, a = Math.min(y.r.pay, y.r.worth);
        return '<div class="pv-yr"' + (y.S.season === curSeason ? ' aria-current="true"' : '') + '><span>' + esc(y.S.season) + '</span><span class="d" role="img" aria-label="paid ' + $M(y.r.pay * capNow) + ', worth ' + $M(y.r.worth * capNow) + '"><u class="' + (g < 0 ? 'neg' : '') + '" style="left:' + X(a) + '%;width:' + X(Math.abs(g)) + '%"></u><s style="left:' + X(y.r.pay) + '%"></s><q style="left:' + X(y.r.worth) + '%"></q></span><span class="g">' + (g >= 0 ? '+' : '−') + $M(Math.abs(g) * capNow) + '</span></div>';
      }).join('') + '<p class="pv-pool">' + (Y.some(function (y) { return y.S.live; }) ? 'This season’s worth leans on his last three too. ' : '') + 'Every season is scaled to the ' + esc(now) + ' cap of ' + $M(capNow, 0) + ', so old salaries compare fairly. Missed games count against worth here.</p>')];
  }
  /* What his play has to be worth for next season's salary to come out even. Only on the season under way. */
  function nextBody(Y, d) {
    var lastF = Y.filter(function (y) { return !y.S.live; }).slice(-1)[0], now = Y.slice(-1)[0];
    var y = d && (d.years || []).filter(function (x) { return x.season > d.season && x.salary && !x.two_way && !x.dead_money; })[0];
    var F = DONE[MODEL.last_finished];
    if (!y || !F || !now || !now.S.live || +y.season.slice(0, 4) !== +d.season.slice(0, 4) + 1) return '';
    var capN = y.cap || (y.share_projected || {}).cap;
    if (!capN) return '';
    var share = y.salary / capN, need = SP.needs(MODEL.free, MODEL.titles, share), rs = Y.slice(-3).filter(function (z) { return z.r.level; });
    var h = '', words_ = '<p class="pv-pool">His ' + esc(y.season) + ' salary is <b>' + $M(y.salary) + '</b>' + (!y.option || /^exercised/.test(y.option_status || '') ? '' : y.option === 'team' ? ' if the team picks up its option' : y.option === 'player' ? ' if he picks up his option' : ' (' + esc(y.option) + ' option)') + ', ' + (100 * share).toFixed(0) + '% of a ' + (y.cap_set ? '' : 'projected ') + $M(capN, 0) + ' cap. '
      + 'Playing ' + SP.STARTER + ' minutes a night all season, that takes ' + (need == null ? 'more than any one player can do for a title.' : need > 0.05 ? 'about <b>' + plus1(need) + ' points a game</b> over an average player.' : need > -0.05 ? 'an average player.' : 'a player about <b>' + (-need).toFixed(1) + ' points a game</b> under average.') + '</p>';
    if (need > 0.05 && rs.length) {
      var top = Math.max.apply(null, [need, 1].concat(rs.map(function (z) { return z.r.level.game; }))) * 1.12;
      h += '<div class="pv-need">' + rs.map(function (z) {
        var v = z.r.level.game, w = 100 * Math.max(0, v) / top;
        return '<div class="r"><span>' + esc(z.S.season) + '</span><div class="pv-t"><i style="width:' + Math.max(v > 0 ? 1 : 0, w).toFixed(2) + '%"></i><u style="left:' + (100 * need / top).toFixed(2) + '%"></u><em style="' + (w > 20 ? 'left:8px;color:#fff' : 'left:' + w.toFixed(2) + '%;margin-left:7px') + '">' + plus1(v) + '</em></div></div>';
      }).join('') + '</div><p class="pv-ln">Red line: what he needs. Bars: points added a game.</p>';
    }
    return part('need', 'pv-o6', 'What he must do to earn next season', '', h + words_);
  }
  function pc(x) { return Math.round(100 * x) + '%'; }
  /* How each number is worked out, on the tab that shows it. */
  function howOf(S, r) {
    var p = S.price, T = MODEL.tested;
    if (!p || r.worth == null) return {deal: '', player: '', stats: '', league: ''};
    var wrap = function (key, h) { return part('how' + key, 'pv-how', 'How it is worked out', '', h); }, now = S.live && dealable(), stats_, player, deal;
    stats_ = '<p><b>Per $1M.</b> Each stat is turned back into a season total and divided by his salary' + (S.live ? ', counting the part paid so far (' + r.g + ' of his team’s 82 games)' : '') + '. A height, a speed or an average can’t be divided that way, so his is set against what players paid like him usually have: the big number is the gap. Every stat on his Profile is here, one way or the other. “His regular stats” shows the number itself.</p>'
      + '<p><b>Paid like him</b> means about 40 of the closest salaries, by ratio: more when salaries tie. The whole league means every salary of at least 0.77% of the cap, about a full season at the minimum.</p>';
    player = '<p><b>How good he is.</b> One rating, in two steps. It starts from his box score: BPM and Savant value, on offense and on defense, this season and his last three. Then it looks at every stretch he was on the floor, this season and the five before it (each one back counts half), and asks how far the score ran past what the box scores of all ten men said it should. He gets his share of that, held back until there are enough possessions to believe it. So a player gets no extra credit for good teammates, and nothing is counted twice. Luck comes out first: threes and free throws by either team, and half of how opponents happened to shoot on twos away from the rim, which a defense does little about. For a center it also counts how opponents shoot when he is the one defending, against how those same shooters usually do. The share of games he starts adds a little. How much offense and defense count was learned from what happened the season after, never from pay. Given who played, this came within ' + MODEL.mix.tested.teams.toFixed(1) + ' points per 100 possessions of a team’s margin the next season, against ' + MODEL.mix.tested.alone.toFixed(1) + ' for Savant value alone, and it was closer in ' + MODEL.mix.tested.better + ' of ' + MODEL.mix.tested.seasons + ' seasons. We tried all 196 stats we have, a separate rating for the best players, different weights at each position, curves, and machine learning on top of it. Shots defended, for centers, was the one that reliably helped. A player who changes teams is judged the same way, and those who left very good teams did no worse than the rest.</p><p><b>The likely range</b> holds 8 in 10 players: how far they have landed from this rating a season later, after taking out what luck alone would do. Two players whose ranges mostly overlap are close to even.</p>';
    deal = '<p><b>Worth</b> starts from the goal, which is a championship. His full season goes on a contender in place of a player any team can have for nothing. A quarter of the price is how much likelier a title gets: a great player gains there, because only five men play and nobody can put six good ones out there at once. The rest is wins, where every point costs the same. We tried each mix on ' + MODEL.free.games.toLocaleString('en-US') + ' playoff games, the champions and every team’s season since ' + esc(MODEL.priced_from) + '. A player who missed games gets the share of it he played.</p><p><b>The price</b> is a contender’s, and it is the same in every season: a sure title costs ' + Math.round(100 * MODEL.free.price) + '% of the cap. At that price the players of the three best teams of a season add up to the first apron on average, the line a contender can’t pass without losing some of the ways to add a player. It is not set so the league adds up to its pay, because part of every payroll goes to missed games and to minutes that don’t help. In ' + esc(S.season) + ' the league’s worth comes to ' + pc(S.all.reduce(function (t, x) { return t + (x.worth || 0); }, 0) / S.all.reduce(function (t, x) { return t + x.pay; }, 0)) + ' of its pay.</p><p><b>What a minute is worth</b> depends on who plays it. An average starter is ' + MODEL.free.points + ' points a game above a player any team can have for nothing, and anything from ' + MODEL.free.lo + ' to ' + MODEL.free.hi + ' does about as well. Contracts would put him 6 above, because teams pay for minutes whoever plays them, and bad teams most of all. Winning says he isn’t: 6 explains playoff games, champions and seasons less well. Under the average his minutes count for less and less, and from ' + MODEL.free.under + ' points per 100 under it for nothing. When 1,761 regulars sat out games since 2008-09, the men behind them played 1.2 per 100 under average. The 341 men signed for the minimum were expected at 1.5 under. And 2 under is what VORP calls a replacement. So one who is well under the average and plays 40 a night is worth little for it: his team does about as well without him.</p><p><b>Carrying the offense</b> adds ' + MODEL.free.load.toFixed(2) + ' of a point a game for each point his usage is over the average at his position, as far as he makes his shots: it fades as his true shooting falls under the average there and is gone three points under it. Using less costs nothing. Winning says it is small, and inside what winning allows we took what ' + MODEL.free.deals.toLocaleString('en-US') + ' contracts since 2006 suit best.</p><p><b>It is not what players sign for.</b> The average gap to a player’s next salary is ' + (100 * MODEL.free.miss).toFixed(1) + '% of the cap, against ' + (100 * MODEL.free.by_wins).toFixed(1) + '% for pricing by wins with teams’ own price for a minute. Teams pay average players in big minutes more than this, bad teams most of all.</p>';
    player += (S.past ? '<p><b>The season under way.</b> A few months say little about shooting, so his box scores count his last three seasons too. A possession now counts in full, one last season ' + pc(MODEL.past.rate[0]) + ', two seasons ago ' + pc(MODEL.past.rate[1]) + ' and three ago ' + pc(MODEL.past.rate[2]) + '. The games he has played count as they were. The ones left are a guess, from how many he has played so far, how far along the season is and his age. Games he missed last season don’t count against him. We tested this on past seasons stopped after ' + MODEL.past.tested.games + ' games: counting past seasons, its miss on the rest of the year was ' + Math.round(100 * (1 - MODEL.past.tested.with_past / MODEL.past.tested.alone)) + '% smaller (' + esc(MODEL.past.tested.from) + ' to ' + esc(MODEL.past.tested.to) + '). Once a season ends his minutes are what they were, and how good he is still reads the seasons before it. The per-$1M counts are always one season.</p>' : '')
      + '<p><b>Championship value.</b> The same rating, asked a different question: what would he do for a team trying to win a title? First his minutes in a playoff game, learned from everyone in a playoff team’s rotation since 2004-05. Then the points he would add over an average player at his position in them, and what those points do to the title odds of a contender: the eight strongest teams in each season from ' + esc(MODEL.titles.seasons[0]) + ' to ' + esc(MODEL.titles.seasons[1]) + ', with every season replayed 10,000 times. Worth uses the same title odds. This one leaves money out, starts from an average player and not a fill-in, and gives the best players the extra minutes they play in the playoffs. 17 of the 21 champions from 2005-06 to 2025-26 had one of that season’s ten best by this number.</p>'
      + (S.live && r.home ? '<p><b>His own team’s title chance.</b> The number shown is halfway between two: our simulation and what betting markets say that day. On the 17 champions since 2009-10, about Jan 1, the average did as well as our simulation and a little better than the bookmakers. If there is no market number from the last three days, ours stands alone. What he adds to it is our simulation only, and nothing about his worth uses the markets. The simulation plays the rest of the schedule and the playoffs ' + HOME.runs.toLocaleString('en-US') + ' times. A team is as good as its point margin so far, who and where it played taken out and a blowout counted as 25, leaning on last season’s ratings of its players while games are few. Players who missed time and are back count in full, and players listed out count from the day ESPN lists. In the playoffs depth counts for less and a team’s best player for more, as it has in 401 series since 1997. Then the same season again without him: across 50,536 past games, a team’s margin fell by about nine tenths of what his rating says, plus a little for his minutes, when a player sat. Near zero on a team out of the race, however good he is.</p>' : '');
    deal += '<p><b>How far to trust it.</b> How far an average starter is above a free player is an estimate. Contracts fit anything from ' + MODEL.free.lo + ' to ' + MODEL.free.hi + ' points a game, and that alone would put him anywhere from ' + $M(r.lo * S.cap) + ' to ' + $M(r.hi * S.cap) + '. The method matters more, which is why VORP sits beside it.</p>'
      + '<p>We checked it against ' + T.deals.toLocaleString('en-US') + ' negotiated contracts since 2006, with no minimum or maximum deals. Last season’s worth, as a share of the cap, landed within 2.5 points of the new salary’s share ' + Math.round(100 * T.within) + '% of the time. Guessing his old salary’s share does that ' + Math.round(100 * T.old) + '% of the time. For players worth over 10% of the cap the typical miss was ' + (100 * T.big).toFixed(0) + ' points.</p>'
      + '<p>Missed games count against worth, because the salary is paid either way. Salaries are the ones on the Contract tab.</p>' + (now ? wholeHow() + dealPriced() : '');
    return {deal: wrap('deal', meanings(['worth', 'worthvorp', 'worthfull'].concat(S.past ? ['worthnow'] : [], ['surplus'], now ? ['dealnet', 'dealedge', 'dealnetwell', 'deal3'] : [])) + deal),
      player: wrap('player', meanings(['addpg', 'titleodds'].concat(S.live && HOME && HOME.teams ? ['homeodds'] : [])) + player), stats: wrap('stats', stats_), league: rules()};
  }
  /* A number in plain words: what it is, what to use it for, what it can't say. */
  function meanings(ks) {
    var G = words();
    return !G ? '' : ks.map(function (k) {
      var m = G.MONEY[k];
      return '<p><b>' + esc(k === 'deal3' ? 'A new deal' : m.label) + '.</b> ' + esc(m.what.replace(' ' + G.VIEW, '')) + ' <b>Use it for:</b> ' + esc(m.use.charAt(0).toLowerCase() + m.use.slice(1)) + ' <b>It can’t say:</b> ' + esc(m.not.charAt(0).toLowerCase() + m.not.slice(1)) + '</p>';
    }).join('');
  }
  function rules() { var G = words(); return !G ? '' : part('rules', 'pv-how', 'Before you compare two players', '', G.RULES.map(function (x) { return '<p><b>' + esc(x[0]) + '.</b> ' + esc(x[1]) + '</p>'; }).join('')); }

  function drawScatter(S, r) {
    var sv = by('pvSc'); if (!sv) return;
    var W = sv.clientWidth || 320, H = 360, l = 34, b = 34, t = 12, R = 10, C = S.cap / 1e6, near = {};
    SP.peers(S, r.id).forEach(function (x) { near[x.id] = 1; });
    var D = S.pool.indexOf(r) < 0 ? S.pool.concat([r]) : S.pool;
    var mx = Math.max.apply(null, D.map(function (d) { return d.pay * C; })) * 1.04, my = Math.max.apply(null, D.map(function (d) { return d.worth * C; })) * 1.06;
    var x = function (v) { return l + (W - l - R) * v / mx; }, y = function (v) { return H - b - (H - b - t) * v / my; };
    var step = function (m) { var s = [1, 2, 5, 10, 20, 25, 50].filter(function (q) { return m / q <= 6; })[0] || 50, a = []; for (var i = 0; i <= m; i += s) a.push(i); return a; };
    var h = step(my).map(function (v) { return '<line x1="' + l + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '" class="g"/><text x="' + (l - 6) + '" y="' + (y(v) + 4) + '" text-anchor="end">' + v + '</text>'; }).join('')
      + step(mx).map(function (v) { return '<text x="' + x(v) + '" y="' + (H - b + 17) + '" text-anchor="middle">' + v + '</text>'; }).join('');
    var m = Math.min(mx, my);
    h += '<line x1="' + x(0) + '" y1="' + y(0) + '" x2="' + x(m) + '" y2="' + y(m) + '" class="even"/><text x="' + (W - R) + '" y="' + (H - 3) + '" text-anchor="end">paid, $M</text><text x="' + (l + 4) + '" y="' + (t + 6) + '">worth, $M</text>';
    D.forEach(function (d) { if (d !== r) h += '<circle cx="' + x(d.pay * C).toFixed(1) + '" cy="' + y(d.worth * C).toFixed(1) + '" r="' + (near[d.id] ? 4 : 3) + '" class="' + (near[d.id] ? 'n' : 'o') + '"/>'; });
    h += '<g id="pvSel"></g><circle cx="' + x(r.pay * C) + '" cy="' + y(r.worth * C) + '" r="7.5" class="me"/>';
    var lab = function (d, cls) { var nm = last(nameOf(d.id)), e = x(d.pay * C) + 18 + nm.length * 7.4 > W; return '<text x="' + (x(d.pay * C) + (e ? -11 : 11)) + '" y="' + (y(d.worth * C) + 4) + '" text-anchor="' + (e ? 'end' : 'start') + '" class="' + cls + '">' + esc(nm) + '</text>'; };
    h += D.slice().sort(function (p, q) { return (q.worth - q.pay) - (p.worth - p.pay); }).slice(0, 2).filter(function (d) { return d !== r && Math.hypot(x(d.pay * C) - x(r.pay * C), y(d.worth * C) - y(r.worth * C)) > 26; }).map(function (d) { return lab(d, 'l'); }).join('') + lab(r, 'lm');
    sv.setAttribute('viewBox', '0 0 ' + W + ' ' + H); sv.innerHTML = h;
    var say = function (d) {
      by('pvPick').innerHTML = face(d.id, 40) + '<span><b>' + esc(nameOf(d.id)) + '</b><br>paid ' + $M(d.dollars) + ', worth ' + $M(d.worth * S.cap) + '</span>' + (d === r || !PIDX[d.id] ? '' : '<button type="button" data-go="' + esc(d.id) + '">Open</button>');
    };
    say(r);
    sv.onclick = function (e) {
      var q = sv.getBoundingClientRect(), px = e.clientX - q.left, py = e.clientY - q.top, hit = null, z = 900;
      D.forEach(function (d) { var u = Math.pow(x(d.pay * C) - px, 2) + Math.pow(y(d.worth * C) - py, 2); if (u < z) { z = u; hit = d; } });
      if (hit) { by('pvSel').innerHTML = '<circle cx="' + x(hit.pay * C) + '" cy="' + y(hit.worth * C) + '" r="9" class="ring"/>'; say(hit); }
    };
  }

  // ------------------------------------------------------------------ the tab
  function panel() { return by('vtab'); }
  function wide() { return window.innerWidth >= 900; }      // two columns, or one in reading order
  function now() { return cur && cur.id != null ? {id: String(cur.id), s: curSeason} : null; }
  function same(w) { var n = now(); return open && n && n.id === w.id && n.s === w.s; }
  function seasonsFor(id) { var e = PIDX[id]; return e ? DATA.seasons.filter(function (s) { return inSpan(e.ref.id, s); }) : []; }      // the years he missed too: he was paid
  // the season picker sits at the end of the tab row: the card's own controls are hidden here
  function seasons(id, s) {
    var el = by('pvSeason');
    if (el) el.innerHTML = seasonsFor(id).map(function (x) { return '<option' + (x === s ? ' selected' : '') + '>' + esc(x) + '</option>'; }).join('');
  }
  function draw() {
    var el = panel(), w = now();
    if (!el || !w) return;
    drawn = w;
    seasons(w.id, w.s);
    if (!DONE[w.s] || CON[w.id] === undefined || CON[w.id] && CON[w.id].then) el.innerHTML = '<wce-loading kind="title tiles rows" size="sm" label="Loading his pay and his play">Loading pay and play…</wce-loading>';
    Promise.all([work(w.s), contract(w.id).catch(function () { return null; }), live(w.s) ? needFore() : null, needWords(), live(w.s) ? needHome() : null, live(w.s) ? needMarket() : null]).then(function (g) {
      if (!same(w)) return;
      var S = g[0], r = S && S.rows[w.id];
      if (held(w.s)) { el.innerHTML = card('pv-o1', '<p class="pv-lead">Held back for now.</p><p class="pv-pool">' + HELD + ' The Contract tab has his salary.</p>'); return; }
      var deal = live(w.s) ? dealCard(w.id, g[1]) : {top: '', math: ''}, whole = r && S.live ? wholeCard(S, r) : '', list_ = r && S.live ? listCard(S, r) : '', inj = r ? injuryCard(S, r) : '';
      if (!r) {
        el.innerHTML = ask('next', 'What would a new deal be worth?<wce-why k="nba.deal"></wce-why>', deal.top) + more('deal', 'See the full math', deal.math) + card('pv-o1', '<p class="pv-lead">No salary on file for ' + esc(w.s) + '.</p><p class="pv-pool">' + (S ? 'A two-way or short deal does not count on the cap, and older seasons have gaps. ' : '') + 'Without what he was paid there is nothing to divide by. The Contract tab lists the seasons on file.</p>');
        return;
      }
      fresh(S); homes(S);
      var priced = r.worth != null;
      var good = goodCard(S, r), one = priced ? verdictCard(S, r) : payCard(S, r), st = statsCard(S, r);
      el.innerHTML = '<p class="pv-none" id="pvAlone" hidden>Value shows one player at a time. Open Profile to compare.</p>' + (priced ? tabbed(S, r, {call: callCard(S, r), inj: inj, whole: whole, year: one, next: deal, past: careerCard(), good: good, title: titleCard(S, r), stats: st, like: topCard(S, r), list: list_, listhow: r && S.live ? listHow(S, r) : '', healed: healedHow(S, r), how: howOf(S, r)})
        : '<div class="pv-col">' + one + (r.gp ? more('stats', 'See every stat', st, true) : card('pv-q', st)) + '</div>')
        + '<p class="pv-foot">Salaries as on the Contract tab. Stats: NBA Savant' + (S.live && DATA.current.through ? ', through ' + new Date(DATA.current.through + 'T12:00:00').toLocaleDateString('en-US', {month: 'short', day: 'numeric', year: 'numeric'}) : '') + '.</p>';
      alone();
      if (arrive) { arrive = false; if (!wide()) document.querySelector('.ptabs').scrollIntoView(); }
      if (priced) {
        drawScatter(S, r);
        career(w.id).then(function (Y) {
          if (!same(w) || !by('pvCareer')) return;
          var cap = DONE[DATA.seasons[0]] || S;
          return work(DATA.seasons[0]).then(function (T) {
            if (!same(w) || !by('pvCareer')) return;
            var b = careerBody(Y, (T || cap).cap, (T || cap).season); by('pvCareer').innerHTML = b[0]; by('pvPast').innerHTML = b[1];
            if (S.live) return work(MODEL.last_finished).then(function () { var h = same(w) && nextBody(Y, g[1]); if (h && by('pvNext')) by('pvNext').innerHTML = h; });
          });
        }).catch(function () { if (same(w) && by('pvCareer')) by('pvCareer').innerHTML = '<p class="pv-none">His other seasons could not be loaded. Try again in a moment.</p>'; });
      }
      if (!extKnown(w.s)) extLoad(w.s).then(function () { if (same(w)) { fresh(S); stats(); } });
    }).catch(function (e) { if (same(w)) el.innerHTML = '<p class="pv-none">Pay could not be loaded. Try again in a moment.</p>'; });
  }
  // the card can compare players; this tab can't
  function alone() { var e = by('pvAlone'); if (e) e.hidden = !(typeof cmp !== 'undefined' && cmp.length); }
  function stats() {          // only the stat list changed
    var w = now(), S = w && DONE[w.s], r = S && S.rows[w.id], el = by('pvStats');
    if (!r || !el) return;
    el.innerHTML = statsBody(S, r);
    if (!r.gp) return;
    by('pvPoolText').innerHTML = poolText(S, r, el.innerHTML); by('pvPoolMore').innerHTML = poolMore(S, r, el.innerHTML);
    by('pvPool').hidden = UI.view === 'rate';
    by('pvHead').textContent = heading();
    panel().querySelectorAll('[data-pv]').forEach(function (b) { b.setAttribute('aria-pressed', String(UI[b.dataset.pv] === b.dataset.v)); });
  }
  function mark() {
    document.body.classList.toggle('pv-open', open);
    var a = by('ptabProfile'), b = by('ptabContract'), v = by('ptabValue'), el = panel(), ct = document.body.classList.contains('ct-open');
    if (v) v.setAttribute('aria-selected', String(open));
    if (a) a.setAttribute('aria-selected', String(!open && !ct));
    if (b) b.setAttribute('aria-selected', String(!open && ct));
    if (el) el.hidden = !open;
    address();
  }
  /* The address follows the tab, so a copied link or a reload opens this player's Value card. */
  function address() {
    try {
      if (location.hash && location.hash !== '#p' || document.body.classList.contains('home-open') || document.body.classList.contains('lb-open')) return;
      var q = new URLSearchParams(location.search), w = now(), was = q.toString();
      if (open) q.set('tab', 'value'); else if (q.get('tab') === 'value') q.delete('tab');
      if (w && (open || q.has('p'))) { q.set('p', w.id); if (w.s === DATA.seasons[0]) q.delete('s'); else if (open || q.has('s')) q.set('s', w.s); }
      if (q.toString() !== was) history.replaceState(history.state, '', location.pathname + (q.toString() ? '?' + q : '') + location.hash);
    } catch (err) { /* the tab works without it */ }
  }
  function setOpen(on) {
    if (on && window.svContract) window.svContract.close();
    open = !!on; mark();
    if (open && typeof DATA !== 'undefined' && DATA) draw();
  }

  document.addEventListener('click', function (e) {
    var t = e.target.closest ? e.target.closest('#ptabProfile, #ptabContract, #ptabValue, #vtab [data-pv], #vtab [data-go], #vtab [data-vt], #vtab [data-sub] > summary, #vtab button.pv-rl') : null;
    if (!t) return;
    if (t.id === 'ptabValue') return setOpen(true);
    if (t.dataset.vt) return turn(t.dataset.vt);
    if (t.id) { if (open) { open = false; mark(); } return; }          // the other two tabs open themselves
    if (t.dataset.go) { selectPlayer(asId(t.dataset.go)); window.scrollTo(0, 0); return; }
    if (t.tagName === 'SUMMARY') { UI.subs[t.parentNode.dataset.sub] = !t.parentNode.open; return; }       // the browser opens it next
    if (t.dataset.pv === 'inj') { UI.inj = t.dataset.v; draw(); return void setTimeout(function () { var b = panel().querySelector('[data-pv=inj]'); if (b) b.focus({preventScroll: true}); }, 50); }
    if (t.dataset.pv === 'yr') { UI.yr = t.dataset.v; return relist(); }
    if (t.dataset.pv) { UI[t.dataset.pv] = t.dataset.v; if (t.dataset.pv === 'group') { UI.q = ''; by('pvQ').value = ''; } return stats(); }
    var s = t.parentNode.querySelector('.pv-say'), on = s.hidden;
    s.hidden = !on; t.setAttribute('aria-expanded', String(on));
  });
  document.addEventListener('keydown', function (e) {
    var b = e.target.closest && e.target.closest('#vtab [data-vt]'), d = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (!b || !d) return;
    var i = TABS.map(function (x) { return x[0]; }).indexOf(b.dataset.vt); e.preventDefault(); turn(TABS[(i + d + TABS.length) % TABS.length][0], true);
  });
  document.addEventListener('input', function (e) { if (e.target.id === 'pvQ') { UI.q = e.target.value; stats(); } });
  document.addEventListener('change', function (e) { if (e.target.id === 'pvSeason') setSeason(e.target.value); });
  document.addEventListener('toggle', function (e) { var d = e.target; if (!d.dataset || !d.dataset.sub) return;
    if (d.open && d.dataset.sub === 'more|league') dots();
    if (!d.open) toTop(d);      // closed from deep inside it
  }, true);
  var width = window.innerWidth;
  window.addEventListener('resize', function () { if (!open || window.innerWidth === width) return; var was = width >= 900; width = window.innerWidth; if (was !== wide()) return draw(); var w = now(), S = w && DONE[w.s], r = S && S.rows[w.id]; if (r && r.worth != null) drawScatter(S, r); });
  // follow the card: a new player or season redraws the tab while it is open
  var _render = window.render;
  window.render = function () {
    var x = _render.apply(this, arguments);
    try { var w = now(); if (open && w && (!drawn || drawn.id !== w.id || drawn.s !== w.s)) draw(); address(); alone(); } catch (err) { /* the card renders regardless */ }
    return x;
  };
  window.svValue = {open: function () { setOpen(true); }, close: function () { setOpen(false); }};
  try { if (new URLSearchParams(location.search).get('tab') === 'value') { arrive = true; setOpen(true); } } catch (err) { /* old browsers: the Profile tab */ }

  // ------------------------------------------------------------------ the leaderboard
  /* Worth columns, the four most people need first (Adam, Dec 27, 2026: "which one should I look at?"), and a third way to show any board: per $1M of pay. A stat that can't be divided
     keeps its own number. */
  [{key: 'dealedge', label: 'Whole contract, against others paid like him', unit: 'usds', group: 'Contract', sub: 'Start here', scope: 'board', ct: true, pv: true, everyone: true},
    {key: 'yearedge', label: 'This season, against others paid like him', unit: 'usds', group: 'Contract', sub: 'Start here', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'worthfull', label: 'Worth over a full season', unit: 'usd', group: 'Contract', sub: 'Start here', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'addpg', label: 'Points added per game', unit: 'snum', group: 'Contract', sub: 'Start here', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'worth', label: 'Worth, missed games counted', unit: 'usd', group: 'Contract', sub: 'More worth numbers', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'yearnet', label: 'This season, worth minus pay', unit: 'usds', group: 'Contract', sub: 'More worth numbers', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'surplus', label: 'Worth minus pay, missed games counted', unit: 'usds', group: 'Contract', sub: 'More worth numbers', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'worthnow', label: 'Worth on this season’s stats only', unit: 'usd', group: 'Contract', sub: 'More worth numbers', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'titleodds', label: 'Championship value', unit: 'snum', group: 'Contract', sub: 'More worth numbers', scope: 'board', first: '2005-06', ct: true, pv: true},
    {key: 'homeodds', label: 'Title chance he adds to his team', unit: 'snum', group: 'Contract', sub: 'More worth numbers', scope: 'board', ct: true, pv: true},
    {key: 'worthwell', label: 'Worth this season, injuries ignored', unit: 'usd', group: 'Contract', sub: 'More worth numbers', scope: 'board', ct: true, pv: true, everyone: true},
    {key: 'dealnet', label: 'Whole contract, worth minus pay', unit: 'usds', group: 'Contract', sub: 'More on whole contracts', scope: 'board', ct: true, pv: true, everyone: true},
    {key: 'dealworth', label: 'Whole contract, worth', unit: 'usd', group: 'Contract', sub: 'More on whole contracts', scope: 'board', ct: true, pv: true, everyone: true},
    {key: 'dealedgewell', label: 'Whole contract against others paid like him, injuries ignored', unit: 'usds', group: 'Contract', sub: 'More on whole contracts', scope: 'board', ct: true, pv: true, everyone: true},
    {key: 'dealnetwell', label: 'Whole contract, injuries ignored', unit: 'usds', group: 'Contract', sub: 'More on whole contracts', scope: 'board', ct: true, pv: true, everyone: true},
    {key: 'extnet', label: 'Extension not started, worth minus pay', unit: 'usds', group: 'Contract', sub: 'More on whole contracts', scope: 'board', ct: true, pv: true, everyone: true},
    {key: 'moneyleft', label: 'Money left on his deal', unit: 'usd', group: 'Contract', sub: 'More on whole contracts', scope: 'board', ct: true, pv: true, neutral: true, everyone: true},
    {key: 'yrsleft', label: 'Years left', unit: 'num0', group: 'Contract', sub: 'More on whole contracts', scope: 'board', ct: true, pv: true, neutral: true, everyone: true},
    {key: 'deal1', label: 'Worth next season', unit: 'usd', group: 'Contract', sub: 'New deal', scope: 'board', ct: true, pv: true},
    {key: 'deal3', label: 'New 3-year deal, a year', unit: 'usd', group: 'Contract', sub: 'New deal', scope: 'board', ct: true, pv: true}].forEach(function (m) { if (!byKey(m.key)) METRICS.push(m); });
  if (typeof LB_PRESETS !== 'undefined') {
    LB_PRESETS.push({name: 'How good, per game', rankKey: 'addpg', cols: ['titleodds', 'worthfull', 'mpg', 'usg', 'bpm'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Worth over a full season', rankKey: 'worthfull', cols: ['worth', 'salary', 'addpg', 'mpg', 'avail'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Best contracts, this season', rankKey: 'yearedge', cols: ['worthfull', 'salary', 'yearnet', 'yrsleft'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Worst contracts, this season', rankKey: 'yearedge', rev: true, cols: ['worthfull', 'salary', 'yearnet', 'yrsleft'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Best contracts', rankKey: 'dealedge', cols: ['moneyleft', 'dealworth', 'dealnet', 'yrsleft'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Worst contracts', rankKey: 'dealedge', rev: true, cols: ['moneyleft', 'dealworth', 'dealnet', 'yrsleft'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Best contracts, injuries ignored', rankKey: 'dealedgewell', cols: ['dealedge', 'dealnetwell', 'moneyleft', 'yrsleft'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Worst contracts, injuries ignored', rankKey: 'dealedgewell', rev: true, cols: ['dealedge', 'dealnetwell', 'moneyleft', 'yrsleft'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Championship value', rankKey: 'titleodds', cols: ['worthfull', 'salary', 'mpg', 'usg', 'bpm'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'His own team’s title chance', rankKey: 'homeodds', cols: ['titleodds', 'addpg', 'mpg', 'usg', 'bpm'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Worth on a new deal', rankKey: 'deal3', cols: ['deal1', 'salary', 'bpm', 'mpg', 'pts'], pos: 'All', display: 'value', window: 'season'});
    LB_PRESETS.push({name: 'Points per $1M', rankKey: 'pts', cols: ['salary', 'reb75', 'ast75', 'stk75', 'tp3'], pos: 'All', display: 'per', window: 'season'});
  }
  function used() { return [LB.rankKey].concat(LB.cols); }
  function priced(k) { return k === 'worth' || k === 'surplus' || k === 'yearnet' || k === 'yearedge' || k === 'worthnow' || k === 'worthfull' || k === 'titleodds' || k === 'addpg' || k === 'homeodds'; }
  function needs() { return LB.display === 'per' || used().some(priced) || deals(); }
  var AHEAD = {deal1: 1, deal3: 1, dealedge: 2, dealnet: 2, dealedgewell: 2, dealnetwell: 2, worthwell: 2, dealworth: 2, moneyleft: 2, yrsleft: 2, extnet: 2};
  function deals() { return used().some(function (k) { return AHEAD[k]; }); }
  function wholes() { return used().some(function (k) { return AHEAD[k] === 2; }); }
  var MARKED = {};
  function board() { return DONE[LB.season]; }
  function markBoard(S) {        // worth and surplus as the board's own columns
    if (!S || MARKED[S.season]) return;
    MARKED[S.season] = 1;
    homes(S);
    if (S.live && dealable()) rowsOf(S.season).forEach(function (p) {
      [1, 3].forEach(function (n) { var q = SP.newDeal(FORE, String(p.id), n); if (q) p.m['deal' + n] = {season: {v: q.dollars, n: null}}; });
      var d = wholeOf(S, String(p.id)); if (!d || d.none) return;
      p.m.dealedge = {season: {v: d.edge, n: null}}; p.m.dealnet = {season: {v: d.net, n: null}}; p.m.dealworth = {season: {v: d.worth, n: null}}; p.m.moneyleft = {season: {v: d.salary, n: null}}; p.m.yrsleft = {season: {v: d.n, n: null}};
      if (d.ext) p.m.extnet = {season: {v: d.ext.net, n: null}};
      var h = wholeOf(S, String(p.id), true);
      if (h && !h.none) { p.m.dealedgewell = {season: {v: h.edge, n: null}}; p.m.dealnetwell = {season: {v: h.net, n: null}}; p.m.worthwell = {season: {v: h.year, n: null}}; }
    });
    var year = S.pool.some(function (r) { return r.worth != null; }) ? SP.oneSeason(S, S.live ? FORE : null, 0).by : {};
    S.all.forEach(function (r) { if (r.p && r.worth != null && r.pay >= MODEL.floor) { r.p.m.worth = {season: {v: r.worth * S.cap, n: null}}; r.p.m.worthnow = {season: {v: (r.alone || r).worth * S.cap, n: null}}; if (r.full != null && !r.fullLow) { r.p.m.worthfull = {season: {v: r.full * S.cap, n: null}}; r.p.m.yearnet = {season: {v: (r.full - r.pay) * S.cap, n: null}}; if (year[r.id]) r.p.m.yearedge = {season: {v: year[r.id].edge, n: null}}; } r.p.m.surplus = {season: {v: (r.worth - r.pay) * S.cap, n: null}}; if (r.title) r.p.m.titleodds = {season: {v: 100 * r.title.odds, n: null}}; if (r.level && r.level.rank) r.p.m.addpg = {season: {v: r.level.game, n: null}}; if (r.home && r.home.rank) r.p.m.homeodds = {season: {v: 100 * r.home.odds, n: null}}; } });
  }
  // the board's hint line is the page's; this adds what worth is while a worth column is up
  function explain() {
    var h = by('lbHint');
    if (h && used().indexOf('titleodds') >= 0) h.textContent += ' Championship value is how many points a contender’s title chance would rise with him in an average player’s place.';
    if (h && used().indexOf('homeodds') >= 0) h.textContent += ' Title chance he adds to his team is how many points of its chance this season would go without him, so it is near zero for anyone on a team that is not in the race. This season only.';
    if (h && used().indexOf('addpg') >= 0) h.textContent += ' Points added per game is what his team gains in a game he plays, over an average player at his position. Missed games don’t count against it. Neighbors are close: see the likely range on his card.';
    if (h && used().indexOf('worthfull') >= 0) h.textContent += ' Worth over a full season puts everyone on all 82 games at the level and minutes he plays. Men under a quarter of their team’s games are left out.';
    if (h && used().some(function (k) { return k === 'dealedge' || k === 'yearedge' || k === 'dealedgewell'; })) h.textContent += ' Against others paid like him is how much more (or less) his team gets, beyond his pay, than teams get on average from the ' + SP.PEERS + ' or so contracts closest to his in pay.';
    if (h && used().indexOf('yearnet') >= 0) h.textContent += ' This season, worth minus pay is what he is worth over a full season at how he is playing, less this season’s salary. Nothing from later seasons is in it, so rookies are priced on what they are now.';
    if (h && used().some(priced)) h.textContent += ' Worth is the price at which he helps a contender fit its roster under the cap, not what teams usually pay.' + (live(LB.season) ? ' While the season is under way it counts his last three too, at less weight.' : '') + ' Salaries under a full season’s minimum are left out. The model’s view, not a verdict.';
    if (h && dealable() && live(LB.season) && (used().indexOf('dealnetwell') >= 0 || used().indexOf('dealedgewell') >= 0 || used().indexOf('worthwell') >= 0)) h.textContent += ' Injuries ignored is a what-if: as if nobody had lost a game hurt in three seasons, with all 82 games this season for everyone. How good each man is when he plays stays the same.';
    if (h && deals()) h.textContent += !(dealable() && live(LB.season)) ? ' Contracts and new deals are priced for the season under way only.' : (wholes() ? ' A whole contract is everything left on it from today, the rest of this season included: what he should be worth less what it pays, each as a share of that season’s cap and put in today’s dollars, with options counted for whoever holds them and extensions that have not started counted too. Money left is what the contract says.' : '') + (used().some(function (k) { return AHEAD[k] === 1; }) ? ' A new deal is priced on what he should do in the seasons after this one.' : '') + ' The model’s view, not a verdict.';
  }
  var _lb = window.lbRender;
  window.lbRender = function () {
    var self = this, args = arguments, s = LB.season;
    if (needs() && s in DONE && !DONE[s]) { var h0 = by('lbTable'); if (h0) h0.innerHTML = '<tr><td class="lb-empty">' + (held(s) ? HELD : 'No salaries are on file for ' + esc(s) + '. They start in 1984-85.') + '</td></tr>'; lbSyncURL(); return; }
    if (!needs() || s in DONE) { if (needs()) { markBoard(DONE[s]); if (DONE[s]) fresh(DONE[s]); } var x = _lb.apply(self, args); explain(); return x; }
    var host = by('lbTable'); if (host) host.innerHTML = '<tr><td class="lb-empty"><wce-loading kind="rows" size="sm" label="Loading ' + esc(s) + ' salaries">Loading ' + esc(s) + ' salaries…</wce-loading></td></tr>';
    Promise.all([work(s), live(s) ? needFore() : null, live(s) ? needHome() : null]).then(function () { if (LB.season === s) window.lbRender(); }, function () { if (LB.season === s && host) host.innerHTML = '<tr><td class="lb-empty">Salaries could not be loaded. Try again in a moment.</td></tr>'; });
  };
  // the ranks here and on the card leave out less than a full season's minimum: $30K for a week tops everything
  function cellOf(p, k) { var S = board(), r = S && S.rows[p.id]; if (!r || r.pay < MODEL.floor) return null; var x = SP.perMillion(S, k).by[p.id]; return x || null; }
  window.svPaid = {
    counts: function (k) { return SP.counts(root(k)); },
    label: function (m) { var k = root(m.key); return SP.counts(k) ? cap1(SP.spec(k).what) + ' per $1M' : m.label; },
    val: function (p, k) { var x = cellOf(p, root(k)); return x ? x.per : null; },
    order: function (p, k) { var x = cellOf(p, root(k)); return x ? x.order : null; },
    bad: function (k) { return !!(SP.spec(root(k)) || {}).bad; },
    fmt: amount
  };
  // a percentage whose count is another stat's (assist % is counted by assists) reads that stat
  function root(k) { var sp = SP.spec(k); return sp && sp.kind === 'same' ? sp.what : k; }
})();
