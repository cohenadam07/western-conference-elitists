/* Shots he sets up: how good the shots behind a passer's assists were, for the player who took them.

   One section on every NBA player card, under his shot chart. The numbers come from
   pipeline/basketball/playmaking.py, once a night after the last game:
     savant-ext/playmaking/index.json     the league, the pool and one row per passer (rank, percentiles)
     savant-ext/playmaking/p/<id>.json    one passer: his kinds of shot, teammates, examples and map
   What it needs from the page (basketball-savant.html): cur, curId, curSeason, colorAt, headURL and <div id="pmk">.

   Three sizes, by assists: 100 and up he is ranked; 25 to 99 the same numbers with "small sample" and no rank;
   under 25 the map and the counts, no grade at all. The limits are the pipeline's (POOL, SHOW). */
(function () {
  'use strict';
  var SHOW = 25, SETTLE = { good: 85, look: 85, gain: 185 };
  var IDX = null, P = {}, pick = {}, tab = 'set';
  var KIND = { rim: 'Shots at the rim', lob: 'Lobs and dunks', set3: 'Set threes', off3: 'Threes on the move', paint: 'Short shots in the paint', mid: 'Midrange' };
  var ONE = { rim: 'Shot at the rim', lob: 'Lob or dunk', set3: 'Set three', off3: 'Three on the move', paint: 'Short shot in the paint', mid: 'Midrange shot' };
  var ROOM = { 0: 'a defender within 2 feet', 1: 'a defender 2 to 4 feet away', 2: 'a defender 4 to 6 feet away', 3: 'nobody within 6 feet', 8: 'a defender within 4 feet', 9: 'nobody within 4 feet' };

  function get(u, live) {
    return (window.wceLoad ? wceLoad.fetch : fetch)('savant-ext/playmaking/' + u, { cache: live ? 'no-cache' : 'default' })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }
  function esc(t) { return String(t == null ? '' : t).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'); }
  function pc(v) { return Math.round(v * 100) + '%'; }
  function f2(v) { return v.toFixed(2); }
  function sg(v) { var t = Math.abs(v).toFixed(2); return t === '0.00' ? '0.00' : (v < 0 ? '−' : '+') + t; }
  function last(n) { var a = String(n || '').split(' '), s = a.pop(); return /^(jr|sr|ii|iii|iv)\.?$/i.test(s) && a.length ? a.pop() + ' ' + s : s; }
  function poss(n) { return n + (/s$/i.test(n) ? '’' : '’s'); }
  function ord(n) { var t = n % 100, u = n % 10; return n + (t > 10 && t < 14 ? 'th' : u === 1 ? 'st' : u === 2 ? 'nd' : u === 3 ? 'rd' : 'th'); }
  function day(d) { var m = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' '); return m[+d.slice(5, 7) - 1] + ' ' + (+d.slice(8, 10)); }
  function plural(n, w) { return n + ' ' + w + (n === 1 ? '' : 's'); }

  // The row a passer has in the index, by name. Null for a man with no assists.
  function row(id) {
    var r = IDX && IDX.players && IDX.players[id], o = {};
    if (!r) return null;
    IDX.cols.forEach(function (c, i) { o[c] = r[i]; });
    return o;
  }
  function size(n) { return n >= IDX.pool.min ? 'ranked' : n >= SHOW ? 'small' : 'few'; }

  // The map's color: this shot against what that shooter's own average shot is worth (Adam, Dec 30 2026). Gray is his usual
  // shot, red is better than usual for him, blue is worse. The high-value count is a different question: it uses the NBA's average.
  var LOW = .5, HIGH = .7;
  function tint(gap) { return colorAt(100 * Math.max(0, Math.min(1, gap < 0 ? .5 + .5 * gap / LOW : .5 + .5 * gap / HIGH))); }

  var LINES = '<g class="pmk-l"><path d="M-250 52.5H250M-80 52.5V-137.5H80V52.5M-60-137.5A60 60 0 0 1 60-137.5M-220 52.5V-89.5A237.5 237.5 0 0 1 220-89.5V52.5M-30 12.5H30M-40 0A40 40 0 0 1 40 0"/><circle r="7.5"/></g>';
  function court(d, who) {
    var list = d.shots.filter(function (s) { return who == null || s[2] === who; });
    var top = d.shots.reduce(function (t, s) { return Math.max(t, s[1]); }, 270) + 14;      // as tall as his longest shot
    return '<svg class="shot-svg pmk-court" viewBox="-259 ' + (-top) + ' 518 ' + (top + 56) + '" role="img" aria-label="' + esc((who == null ? 'All teammates' : d.mates[who][1]) + ': where the ' + list.length + ' baskets were scored') + '">' + LINES
      + list.map(function (s) { return '<circle cx="' + s[0] + '" cy="' + (-s[1]) + '" r="' + (list.length < 60 ? 9 : 7) + '" fill="' + tint(s[3] / 100 - d.mates[s[2]][4]) + '" stroke="#fff" stroke-width="1.5" opacity=".9"/>'; }).join('') + '</svg>';
  }
  function said(d, who, name) {
    if (who == null) {
      var usual = d.mates.reduce(function (t, m) { return t + m[2] * m[4]; }, 0) / d.n, look = d.mates.reduce(function (t, m) { return t + m[2] * m[3]; }, 0) / d.n;
      return '<b>' + d.n + '</b> assists in ' + plural(d.g, 'game') + (d.n < SHOW ? '.' : ', worth <b>' + f2(look) + '</b> points a shot. Those shooters’ usual shots are worth ' + f2(usual) + '.');
    }
    var m = d.mates[who];
    return '<b>' + m[2] + '</b> ' + (m[2] === 1 ? 'assist' : 'assists') + ' to ' + esc(m[1]) + ', worth <b>' + f2(m[3]) + '</b> points a shot. His usual shot is worth ' + f2(m[4]) + '.' + (m[2] < SHOW ? ' Small sample.' : '');
  }

  function step(name, hint, v) { return '<div class="pmk-k"><div><span>' + name + '<small>' + hint + '</small></span><b>' + pc(v) + '</b></div>' + navy(v * 100) + '</div>'; }
  // The profile's own bar: navy for a plain share, the league's place as a black line.
  function navy(w, mark) { return '<div class="track"><div class="fill" data-w="' + w + '" style="width:' + w + '%;background:var(--navy)"></div>' + (mark == null ? '' : '<div class="pmk-lg" style="left:' + mark + '%"></div>') + '</div>'; }
  // How a shot's worth is worked out, on one real assist: the one where the shooter changed the odds most in his favor.
  function example(d) {
    var e = (d.ex || []).find(function (x) { return x.tag === 'up'; }) || (d.ex || [])[0]; if (!e) return '';
    var m = d.mates.find(function (x) { return x[0] === e.p; }), who = m ? m[1] : 'the shooter', pts = e.v * e.c;
    return '<p>Every shot starts with the chance it goes in. Take one real assist: ' + esc(who) + ', ' + ONE[e.k].toLowerCase() + ', ' + day(e.d) + '.</p>'
      + step('The spot', 'Average NBA player, from right there', e.s) + step('+ the kind of shot', ONE[e.k], e.l) + step('+ the shooter', 'What ' + esc(last(who)) + ' makes on shots like this', e.c)
      + '<p class="pmk-res"><b>' + f2(pts) + '</b> points: a ' + pc(e.c) + ' chance on a ' + e.v + '-pointer. ' + (pts > IDX.lg.shot ? 'Above' : 'Below') + ' the average NBA shot (' + f2(IDX.lg.shot) + '), so ' + (pts > IDX.lg.shot ? 'it counts as' : 'it is not') + ' a high-value shot.</p>';
  }
  // His most common setups: which teammate on which kind of shot. "Open" counts only shots the NBA's ranges settle, and is
  // left off lobs and dunks: a defender is always near the rim, so it says nothing there (Adam, Dec 30 2026).
  function setups(d) {
    if (!d.pairs || !d.pairs.length) return '';
    var seen = function (p) { return IDX.kinds[p[1]] === 'lob' ? 0 : p[4] + p[5]; }, on = IDX.open && d.pairs.some(seen);
    return '<h3 class="group-h">His most common setups</h3><p class="pmk-sub">Which teammate he finds, on which kind of shot.</p>' + (on ? '<p class="pmk-one" id="pmk-sure" hidden>Open only counts shots we’re sure about.</p>' : '')
      + '<table class="pt-table xp-table pmk-tb"><thead><tr><th scope="col">Setup</th><th scope="col">Assists</th>' + (on ? '<th scope="col">Open' + eye('pmk-sure', 'Why the open count can be lower than his assists') + '</th>' : '') + '<th scope="col">Points</th></tr></thead><tbody>'
      + d.pairs.map(function (p) { var k = seen(p); return '<tr><th scope="row">' + esc(d.mates[p[0]][1]) + '<small>' + KIND[IDX.kinds[p[1]]] + '</small></th><td><b>' + p[2] + '</b></td>' + (on ? '<td>' + (k ? p[4] + ' of ' + k : IDX.kinds[p[1]] === 'lob' ? '' : '<small>not tracked</small>') + '</td>' : '') + '<td>' + f2(p[3]) + '</td></tr>'; }).join('')
      + '</tbody></table><p class="pmk-sub">Points: what one shot is worth for that player.</p>';
  }
  function eye(id, label) { return ' <button type="button" class="pmk-i" aria-expanded="false" aria-controls="' + id + '" aria-label="' + label + '">i</button>'; }
  function bar(key, name, value, pct, n) {
    var soft = n < (SETTLE[key] || 0);
    return '<div class="pmk-k"><div><span>' + name + (key === 'good' ? '' : ' <wce-why k="nba.pm' + key + '"></wce-why>') + '</span><b>' + value + '</b></div><div class="track"><div class="tick" style="left:25%"></div><div class="tick mid" style="left:50%"></div><div class="tick" style="left:75%"></div>'
      + '<div class="fill' + (soft ? ' soft' : '') + '" data-w="' + pct + '" style="width:' + pct + '%;background-color:' + colorAt(pct) + '"></div><div class="pnum" style="left:' + pct + '%;transform:translate(' + (pct > 90 ? 'calc(-100% - 6px)' : '6px') + ',-50%)">' + pct + '</div></div>'
      + (soft ? '<small>Still settling: half luck until about ' + SETTLE[key] + ' assists.</small>' : '') + '</div>';
  }
  function edge(d) {
    var w = d.steps, l = IDX.lg.steps, best = null;
    [['where he finds people', 1], ['the kinds of shots he sets up', 2], ['who he passes to', 3]].forEach(function (x) {
      var v = (w[x[1]] - w[x[1] - 1]) - (l[x[1]] - l[x[1] - 1]);
      if (!best || Math.abs(v) > Math.abs(best[1])) best = [x[0], v];
    });
    if (Math.abs(best[1]) < .02) return 'Close to the average passer on all three.';
    return best[1] > 0 ? 'What helps him most against the average passer is ' + best[0] + '.' : 'What costs him most against the average passer is ' + best[0] + '.';
  }

  function duo(name, v, avg, mark, what) {
    return '<div><p class="pmk-n">' + name + '</p><p class="pmk-big">' + pc(v) + '</p>' + navy(v * 100, avg * 100) + '<p class="pmk-mark">' + mark + '</p><p class="pmk-sub">' + what + '</p></div>';
  }
  function head(d, r, sz, name) {
    var g = IDX.lg.good, t;
    if (sz === 'few') return '<p class="pmk-lead">' + esc(name) + ' has ' + plural(d.n, 'assist') + ' this season.</p><p class="pmk-sub">That is too few to say how good his passes were. Here is where they went.</p>';
    // The two numbers a reader mixes up, side by side: what the shot was worth, and how much room the shooter had.
    var o = IDX.open && d.open && d.open.share != null ? d.open : null, lk = IDX.lg.kinds, ok = IDX.lg.openk;
    t = '<div class="pmk-duo">' + duo('High-value shots', r.good, g, 'NBA average ' + pc(g), 'of his assists were worth more than an average NBA shot (' + f2(IDX.lg.shot) + ' points)')
      + (o ? duo('Open shooters', o.share, o.mix, 'Average for his kinds of shots ' + pc(o.mix), 'of his assists went to a man with nobody within 4 feet')
        : '<div><p class="pmk-n">Open shooters</p><p class="pmk-sub">Not tracked yet.</p></div>') + '</div>'
      + (o && ok ? '<p class="pmk-not"><b>High-value doesn’t mean open.</b> Lobs and dunks are worth ' + f2(lk.lob[1]) + ' points, but only ' + pc(ok.lob) + ' are open. Set threes are ' + pc(ok.set3) + ' open, but worth ' + f2(lk.set3[1]) + '.</p>' : '');
    if (sz === 'small') return t + '<p class="pmk-sub"><span class="pmk-tag">Small sample</span> ' + plural(d.n, 'assist') + '. He needs ' + IDX.pool.min + ' to be ranked, so read this as early.</p>';
    if (sz === 'early') return t + '<p class="pmk-sub">Nobody is ranked yet: too few passers have ' + IDX.pool.min + ' assists this season.</p>';
    return t + '<p class="pmk-sub">High-value shots: ' + ord(r.rank) + ' of ' + IDX.pool.n + ' passers with ' + IDX.pool.min + '+ assists, ' + esc(IDX.season) + '. Likely range ' + pc(d.rng[0]) + ' to ' + pc(d.rng[1]) + ', so passers near him are too close to call.</p>';
  }
  function kinds(d) {
    var top = ['set3', 'rim', 'lob'], share = 0, ls = 0, max = 0, lk = IDX.lg.kinds;
    top.forEach(function (k) { share += (d.kinds[k] || [0])[0] / d.n; ls += lk[k][0]; });
    IDX.kinds.forEach(function (k) { max = Math.max(max, lk[k][0], (d.kinds[k] || [0])[0] / d.n); });
    return '<h3 class="group-h">The kinds of shots</h3><p class="pmk-say2"><b>' + pc(share) + '</b> of his assists become set threes, shots at the rim, or lobs and dunks. The league is at <b>' + pc(ls) + '</b>.</p>'
      + IDX.kinds.slice().sort(function (a, b) { return (d.kinds[b] || [0])[0] - (d.kinds[a] || [0])[0]; }).map(function (k) {
        var x = d.kinds[k] || [0], s = x[0] / d.n;
        return '<div class="pmk-k"><div><span>' + KIND[k] + '</span><b>' + pc(s) + '</b></div>' + navy(94 * s / max, 94 * lk[k][0] / max) + '<div class="pmk-sub"><span>League ' + pc(lk[k][0]) + '</span><span>' + (x[0] ? f2(x[1]) + ' points' + (k !== 'lob' && IDX.open && d.open && d.open.kinds && d.open.kinds[k] != null ? ', ' + pc(d.open.kinds[k]) + ' open' : '') : 'none yet') + '</span></div></div>';
      }).join('') + '<p class="pmk-sub">The black line is the league.</p>';
  }
  function open(d, r, sz) {
    var o = IDX.open, h = '<h3 class="group-h">How open his shooters were <wce-why k="nba.pmopen"></wce-why></h3>', late;
    if (!o || !d.open || d.open.share == null) return h + '<p class="pmk-sub">Not tracked yet. The NBA’s defender distances have not been read for his games.</p>';
    late = o.through < IDX.through || (o.missing && o.missing.length);
    var gap = Math.round(100 * d.open.share) - Math.round(100 * d.open.mix);
    return h + '<p class="pmk-say2">A passer’s number depends on the shots he sets up. For this mix, the average is <b>' + pc(d.open.mix) + '</b>. His is <b>' + pc(d.open.share) + '</b>.</p>'
      + '<p class="pmk-sub">' + (sz === 'ranked' ? (Math.abs(gap) < 5 ? 'That is about average. ' : gap > 0 ? 'He finds open men more than most. ' : 'His shooters are guarded closer than most. ') : '')
      + 'Across the NBA, ' + pc(IDX.lg.openk.set3) + ' of assisted set threes are open, and only ' + pc(IDX.lg.openk.rim) + ' of assisted shots at the rim.</p>'
      + '<p class="pmk-sub">The NBA gives a range, not feet. ' + d.open.settled + ' of ' + d.open.read + ' could be settled exactly; the rest count by their odds.'
      + (d.n > d.open.read ? ' ' + (d.n - d.open.read) + ' more ' + (d.n - d.open.read === 1 ? 'is' : 'are') + ' not tracked.' : '')
      + (late ? ' Read through ' + day(o.through) + (o.missing && o.missing.length ? ', ' + plural(o.missing.length, 'day') + ' missing' : '') + '.' : '') + '</p>';
  }
  function sums(d, name) {
    var w = d.steps, l = IDX.lg.steps;
    var how = example(d);
    return '<h3 class="group-h">Where the points come from' + (how ? eye('pmk-how', 'How we work this out') : '') + '</h3>' + (how ? '<div class="pmk-one" id="pmk-how" hidden>' + how + '</div>' : '') + '<p class="pmk-sub">What the average shot he sets up is worth, in three steps</p><div class="pmk-row"><span></span><span><b>' + esc(last(name)) + '</b><i>League</i></span></div>'
      + [['An average NBA shot', f2(w[0]), f2(l[0])], ['+ his spots', sg(w[1] - w[0]), sg(l[1] - l[0])], ['+ his kinds of shots', sg(w[2] - w[1]), sg(l[2] - l[1])], ['+ his shooters', sg(w[3] - w[2]), sg(l[3] - l[2])], ['Average shot he sets up', f2(w[3]), f2(l[3])]]
        .map(function (r, i) { return '<div class="pmk-row' + (i === 4 ? ' tot' : '') + '"><span>' + r[0] + '</span><span><b>' + r[1] + '</b><i>' + r[2] + '</i></span></div>'; }).join('') + '<p class="pmk-sub">' + edge(d) + '</p>';
  }
  function ranks(d, r) {
    return '<h3 class="group-h">Against other passers</h3><p class="pmk-sub">Percentile among the ' + IDX.pool.n + ' NBA passers with ' + IDX.pool.min + '+ assists, ' + esc(IDX.season) + '</p>'
      + bar('good', 'High-value shots', pc(r.good) + ' of assists', r.pgood, r.n) + bar('look', 'Value per shot', f2(r.look) + ' points', r.plook, r.n) + bar('gain', 'Better than the shooters’ usual shot', sg(r.gain) + ' points', r.pgain, r.n);
  }
  function limits() {
    return '<h3 class="group-h">What it can’t tell you</h3><p class="pmk-sub"><b>Good passes that were missed.</b> The passer is only named when the shot goes in, so every shot here was made. Passers on misses are not tracked yet.</p>'
      + '<p class="pmk-sub"><b>Whether space changed the odds.</b> What a shot is worth comes from the spot, the kind of shot and the shooter. How open he was is shown beside it, not mixed in.</p>'
      + '<p class="pmk-sub">The model’s view, not a verdict. Through ' + day(IDX.through) + '. Sources: ESPN play-by-play, NBA.com shot and defender ranges.</p>';
  }

  function draw(el, d, r) {
    var name = cur.name, sz = size(d.n) === 'ranked' && r.rank == null ? 'early' : size(d.n), who = pick[d.id] === undefined ? null : pick[d.id];
    var h = '<h2 class="col-h">Shots he sets up <wce-why k="nba.pmgood"></wce-why></h2>' + head(d, r, sz, name)
      + '<h3 class="group-h">Who he finds, and where</h3><p class="pmk-sub">Every basket he assisted. Tap a teammate.</p><div class="pmk-chips"><button type="button" data-m="" aria-pressed="' + (who == null) + '">All</button>'
      + d.mates.map(function (m, j) { return '<button type="button" data-m="' + j + '" aria-pressed="' + (who === j) + '"><img alt="" loading="lazy" src="' + headURL(m[0]) + '" onerror="this.remove()">' + esc(last(m[1])) + ' ' + m[2] + '</button>'; }).join('') + '</div>'
      + '<div class="pmk-say" aria-live="polite">' + said(d, who) + '</div><div class="shot-wrap">' + court(d, who)
      + '<div class="shot-side"><div class="shot-legtitle">Points above or below that shooter’s usual shot</div><div class="shot-legbar eff"></div><div class="shot-legends"><span>−' + f2(LOW) + '</span><span>his usual</span><span>+' + f2(HIGH) + '</span></div>'
      + '<p class="pmk-sub">Gray is a usual shot for that shooter. Red is better than usual for him, blue is worse.</p></div></div>';
    // The rest sits behind the same pills as Breakdowns, one at a time, so the section is no longer than its neighbors.
    var parts = sz === 'few' ? [] : [['set', 'Setups', setups(d)], ['kinds', 'Kinds of shots', kinds(d)], ['open', 'How open', open(d, r, sz)], ['sums', 'Where the points come from', sums(d, name)], ['rank', 'Against other passers', sz === 'ranked' ? ranks(d, r) : '']];
    parts = parts.concat([['cant', 'What it can’t tell you', limits()]]).filter(function (p) { return p[2]; });
    if (!parts.some(function (p) { return p[0] === tab; })) tab = parts[0][0];
    if (parts.length > 1) h += '<div class="pmk-tabs" role="tablist" aria-label="More on the shots he sets up">' + parts.map(function (p) { return '<button type="button" role="tab" id="pmkt-' + p[0] + '" data-t="' + p[0] + '" aria-controls="pmkp-' + p[0] + '" aria-selected="' + (p[0] === tab) + '">' + p[1] + '</button>'; }).join('') + '</div>';
    h += parts.map(function (p) { return '<div class="pmk-p"' + (parts.length > 1 ? ' role="tabpanel" aria-labelledby="pmkt-' + p[0] + '"' : '') + ' id="pmkp-' + p[0] + '"' + (p[0] === tab ? '' : ' hidden') + '>' + p[2] + '</div>'; }).join('');
    el.innerHTML = h;
    el.querySelector('.pmk-chips').onclick = function (e) {
      var b = e.target.closest('button'); if (!b) return;
      who = pick[d.id] = b.dataset.m === '' ? null : +b.dataset.m;
      el.querySelectorAll('.pmk-chips button').forEach(function (x) { x.setAttribute('aria-pressed', x === b); });
      el.querySelector('.pmk-say').innerHTML = said(d, who); el.querySelector('.pmk-court').outerHTML = court(d, who);
    };
    el.querySelectorAll('.pmk-tabs button').forEach(function (b) {
      b.onclick = function () {
        tab = b.dataset.t;
        el.querySelectorAll('.pmk-tabs button').forEach(function (x) { x.setAttribute('aria-selected', x === b); });
        el.querySelectorAll('.pmk-p').forEach(function (x) { x.hidden = x.id !== 'pmkp-' + tab; });
      };
    });
    el.querySelectorAll('.pmk-i').forEach(function (b) {
      b.onclick = function () {
        var box = document.getElementById(b.getAttribute('aria-controls')), show = box.hidden;
        box.hidden = !show; b.setAttribute('aria-expanded', show);
      };
    });
  }

  function render() {
    var el = document.getElementById('pmk'); if (!el) return;
    if (IDX === null) { IDX = 'loading'; get('index.json', 1).then(function (j) { IDX = j || 'missing'; render(); }); }
    var ok = IDX && IDX.players && cur && IDX.season === curSeason, id = curId, r = ok ? row(id) : null;
    if (!r) { el.hidden = true; el.innerHTML = ''; return; }
    el.hidden = false;
    if (P[id] === undefined) {
      P[id] = 'loading';
      get('p/' + id + '.json?d=' + IDX.through, 0).then(function (j) { P[id] = j || 'missing'; if (curId === id) render(); });
    }
    if (P[id] === 'loading') { el.innerHTML = '<h2 class="col-h">Shots he sets up</h2><wce-loading size="sm" kind="court" label="Loading his assists">Loading…</wce-loading>'; return; }
    if (P[id] === 'missing') { el.innerHTML = '<h2 class="col-h">Shots he sets up</h2><p class="pmk-sub">His assists could not be loaded. Try again in a minute.</p>'; delete P[id]; return; }
    draw(el, P[id], r);
  }
  window.pmkCard = render;
})();
