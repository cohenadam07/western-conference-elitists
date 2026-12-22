/* savant-paid.js: the numbers behind NBA Savant's Value tab and the leaderboard's per-$1M view. No page code here.

   Two questions, answered from files the page already has:
     1. What did each $1M of his pay buy? Every stat on the card that counts something (points, threes made, drives,
        makes saved at the rim) is turned back into a season total and divided by his salary. A stat that doesn't add
        up over a season (a height, a speed, an average distance) can't be divided; it is ranked against the players
        paid like him instead, and the tab says so. STATS below says which is which, for every stat, and in words.
     2. What was his play worth? Points above replacement (Savant value) at the price teams have paid for a point,
        plus a price per minute set so the whole league's worth adds up to the whole league's pay.

   tools/savant-paid/check.mjs holds it to a second calculation in Python (tools/savant-paid/second.py), to the
   league totals, to hand-worked players, and requires an entry here for every stat on the card. */
(function (root) {
  'use strict';

  /* key: [kind, what it counts, one of them]. Kinds, with v = the stat's value and n = its own sample:
       p75    a rate per 75 possessions: v x n / 75
       pg     a per-game number: v x games
       n      the sample itself (minutes played, games played)
       sum    already a season total
       pct    a share of n things: v% x n              pmin  a share of his minutes: v% x minutes
       x      an average over n things: v x n           x100  a rate per 100 of n: v x n / 100
       pts    an effective FG%: 2 x v% x n, in points
       over   points per n above the league's rate on the same attempts (w = points per attempt)
       r48    a rate per 48 minutes: v x minutes / 48
       p100   points per 100 possessions: v x possessions / 100
       save   opponents' FG% against him under what they usually make: -v% x n
       plays  shots, trips to the line and turnovers    ato   assists minus turnovers
       same   the same count as another stat (the key), so it is not repeated
       rate   doesn't add up over a season; `what` says why
     bad: a count of something a team doesn't want. More per dollar is not better, so it carries no colour. */
  var STATS = {
    // ---- the card
    mpg: ['n', 'minutes', 'a minute', {of: 'minshare'}], minshare: ['same', 'mpg'], avail: ['n', 'games played', 'a game'],
    height: ['rate', 'body'], length: ['rate', 'body'], reach: ['rate', 'body'], strength: ['rate', 'body'], lateral: ['rate', 'body'], vert: ['rate', 'body'],
    ts: ['over', 'points above average shooting', 'a point', {w: 2}], efg: ['over', 'points above average from the field', 'a point', {w: 2}],
    pps: ['same', 'pts'], syn: ['rate', 'score'],
    tp3: ['pct', 'threes made', 'a three'], tp2: ['pct', 'twos made', 'a two'], ft: ['pct', 'free throws made', 'a free throw'],
    xefg: ['pts', 'points his shots should produce', 'a point'], shotmk: ['pts', 'points above what his shots should produce', 'a point'], ddiff: ['rate', 'average'],
    tp3a: ['n', 'threes taken', 'a try', {of: 'tp3'}], tp3r: ['same', 'tp3a'], fta: ['n', 'free throws taken', 'a try', {of: 'ft'}], ftr: ['same', 'fta'],
    p3pt: ['pct', 'points from threes', 'a point'], ppaint: ['pct', 'points in the paint', 'a point'],
    pts: ['p75', 'points', 'a point'], usg: ['plays', 'plays used', 'a play'],
    selfcr: ['pct', 'shots with a defender within 4 feet', 'a shot'], uast: ['pct', 'unassisted makes', 'a make'], uast3: ['pct', 'unassisted threes made', 'a three'],
    drv: ['p75', 'drives', 'a drive'], grav: ['rate', 'score'],
    ast: ['same', 'ast75'], ast75: ['p75', 'assists', 'an assist'], potast: ['p75', 'potential assists', 'a potential assist'],
    asttov: ['ato', 'assists beyond his turnovers', 'an assist'], tov: ['same', 'tov75'], tov75: ['p75', 'turnovers', null, {bad: 1}],
    reb75: ['p75', 'rebounds', 'a rebound'], oreb: ['rate', 'share'], dreb: ['rate', 'share'],
    stl: ['p75', 'steals', 'a steal'], blk: ['p75', 'blocks', 'a block'], stk75: ['p75', 'steals and blocks', 'a steal or block'],
    stlpct: ['same', 'stl'], blkpct: ['same', 'blk'], defl: ['p75', 'deflections', 'a deflection'],
    rim: ['save', 'makes saved at the rim', 'a save'], oppfg: ['save', 'makes saved on his matchups', 'a save'], mtch: ['rate', 'average'],
    per: ['r48', 'PER points (his PER for every 48 minutes)', 'a point'], gmsc: ['pg', 'Game Score points', 'a point'], ws48: ['r48', 'win shares', 'a win share'],
    bpm: ['p100', 'points above average, by BPM', 'a point'], obpm: ['p100', 'points above average on offense, by BPM', 'a point'], dbpm: ['p100', 'points above average on defense, by BPM', 'a point'],
    vorp: ['sum', 'VORP', 'for one'], onoff: ['p100', 'points better with him on than off', 'a point'], onoffadj: ['p100', 'points better with him on than off, luck taken out', 'a point'],
    // ---- playing time, share of team, consistency
    startp: ['pct', 'starts', 'a start'], stint: ['rate', 'average'], closep: ['pct', 'close games he finished', 'a game'], q4sh: ['pmin', 'fourth-quarter minutes', 'a minute'],
    tmpts: ['same', 'pts'], tmast: ['same', 'ast75'], tmreb: ['same', 'reb75'], tmblk: ['same', 'blk'],
    minsd: ['rate', 'spread'], gssd: ['rate', 'spread'], boom: ['pct', 'boom games', 'a boom game'], bust: ['pct', 'bust games', null, {bad: 1}], floor: ['rate', 'spread'], ceil: ['rate', 'spread'],
    svert: ['rate', 'body'], sprint: ['rate', 'body'], bench: ['rate', 'body'], handl: ['rate', 'body'], handw: ['rate', 'body'], bfat: ['rate', 'body'],
    mi48: ['r48', 'miles run', 'a mile'], spdo: ['rate', 'average'], spdd: ['rate', 'average'],
    // ---- shot profile
    rimfreq: ['pct', 'shots at the rim', 'a shot'], rimfg: ['pct', 'makes at the rim', 'a make'], pntfreq: ['pct', 'short mid-range shots', 'a shot'], pntfg: ['pct', 'short mid-range makes', 'a make'],
    midfreq: ['pct', 'mid-range shots', 'a shot'], midfg: ['pct', 'mid-range makes', 'a make'], c3rate: ['pct', 'corner threes taken', 'a try'], c3pct: ['pct', 'corner threes made', 'a three'],
    ab3pct: ['pct', 'above-the-break threes made', 'a three'], sdist: ['rate', 'average'], dunk75: ['p75', 'dunks', 'a dunk'], ast_rim: ['pct', 'assisted makes at the rim', 'a make'],
    blka: ['pct', 'shots he had blocked', null, {bad: 1}], trfreq: ['pct', 'transition shots', 'a shot'], trefg: ['pts', 'points on transition shots', 'a point'],
    // ---- shot types
    pu_fga: ['p75', 'pull-up shots', 'a shot'], pu_3pa: ['p75', 'pull-up threes taken', 'a try'], pu_efg: ['pts', 'points on pull-ups', 'a point'], pu_3p: ['pct', 'pull-up threes made', 'a three'],
    cs_3pa: ['p75', 'catch-and-shoot threes taken', 'a try'], cs_3p: ['pct', 'catch-and-shoot threes made', 'a three'], cs_efg: ['pts', 'points on catch-and-shoots', 'a point'],
    pushare: ['same', 'pu_fga'], ltc_freq: ['pct', 'late-clock shots', 'a shot'], ltc_efg: ['pts', 'points on late-clock shots', 'a point'],
    wo3p: ['pct', 'wide-open threes made', 'a three'], op3p: ['pct', 'open threes made', 'a three'], tg3p: ['pct', 'contested threes made', 'a three'],
    nxfg: ['pct', 'makes the NBA model expects', 'a make'], nfgx: ['pct', 'makes above the NBA model', 'a make'], n3px: ['pct', 'threes above the NBA model', 'a three'], ndd: ['rate', 'average'], ndp: ['rate', 'average'],
    // ---- scoring sources
    pmr: ['pct', 'mid-range points', 'a point'], pft: ['same', 'ft'], pfb: ['same', 'fbp75'], fbp75: ['p75', 'fast-break points', 'a point'], ptov75: ['p75', 'points off turnovers', 'a point'], scp75: ['p75', 'second-chance points', 'a point'],
    // ---- touches, drives, passes
    tch75: ['p75', 'touches', 'a touch'], fct75: ['p75', 'front-court touches', 'a touch'], top75: ['p75', 'minutes with the ball', 'a minute'], spt: ['same', 'top75'], dpt: ['x', 'dribbles', 'a dribble'], ppt: ['same', 'pts'],
    elb75: ['p75', 'elbow touches', 'a touch'], post75: ['p75', 'post touches', 'a touch'], pnt75: ['p75', 'paint touches', 'a touch'], postpts: ['x', 'points on post touches', 'a point'], elbpts: ['x', 'points on elbow touches', 'a point'],
    drvpts: ['x', 'points on drives', 'a point'], drvfg: ['pct', 'makes on drives', 'a make'], drvft: ['pct', 'free throws from drives', 'a free throw'], drvpass: ['pct', 'passes out of drives', 'a pass'], drvast: ['pct', 'assists on drives', 'an assist'], drvtov: ['pct', 'turnovers on drives', null, {bad: 1}],
    pass75: ['p75', 'passes', 'a pass'], secast75: ['p75', 'secondary assists', 'an assist'], ftast75: ['p75', 'free-throw assists', 'an assist'], astpts75: ['p75', 'points from his assists, by tracking', 'a point'],
    astpass: ['pct', 'assists of every kind', 'an assist'], astconv: ['same', 'ast75'], ptsc75: ['p75', 'points scored or assisted', 'a point'], pga75: ['p75', 'points from his assists', 'a point'],
    gravall: ['rate', 'score'], gravonp: ['rate', 'score'], gravoni: ['rate', 'score'], gravoffi: ['rate', 'score'],
    // ---- screens
    scrast75: ['p75', 'screen assists', 'a screen assist'], scrpts75: ['p75', 'points from his screens', 'a point'],
    bsh75: ['p75', 'ball screens used', 'a screen'], bshppp: ['x', 'points off his ball screens', 'a point'], bshrej: ['pct', 'screens rejected', 'a rejection'], bshrs: ['pct', 're-screens', 'a re-screen'],
    bss75: ['p75', 'ball screens set', 'a screen'], bssppp: ['x', 'points off screens he set', 'a point'], bssroll: ['pct', 'rolls', 'a roll'], bsspop: ['pct', 'pops', 'a pop'], bssslip: ['pct', 'slips', 'a slip'], bssghost: ['pct', 'ghost screens', 'a ghost screen'],
    // ---- fouls and turnovers
    pfd75: ['p75', 'fouls drawn', 'a foul drawn'], sfd75: ['p75', 'shooting fouls drawn', 'a foul drawn'], and1_75: ['p75', 'and-ones', 'an and-one'], and1r: ['same', 'and1_75'],
    tovbp75: ['p75', 'bad-pass turnovers', null, {bad: 1}], tovlb75: ['p75', 'lost-ball turnovers', null, {bad: 1}], offf75: ['p75', 'offensive fouls', null, {bad: 1}], livetov: ['pct', 'live-ball turnovers', null, {bad: 1}],
    onoffo: ['p100', 'points better on offense with him on', 'a point'],
    // ---- rebounding
    pb75: ['p75', 'putback tries', 'a try'], crebp: ['same', 'creb75'], creb75: ['p75', 'contested rebounds', 'a rebound'], rebch75: ['p75', 'rebound chances', 'a chance'], rebconv: ['same', 'reb75'], rebadj: ['same', 'reb75'],
    rebdef75: ['p75', 'rebounds left to a teammate', 'a rebound'], rebdist: ['rate', 'average'], box75: ['p75', 'box outs', 'a box out'], boxtm: ['pct', 'box outs his team rebounded', 'a rebound'],
    // ---- defense
    stlint: ['pct', 'passes picked off', 'a steal'], blkret: ['pct', 'blocks his team kept', 'a block'],
    dfgall: ['save', 'makes saved on every shot he defended', 'a save'], dfg3: ['save', 'threes saved', 'a save'], dfg2: ['save', 'twos saved', 'a save'], dfg10: ['save', 'makes saved inside 10 feet', 'a save'], dfg15: ['save', 'makes saved beyond 15 feet', 'a save'],
    rimc75: ['p75', 'shots defended at the rim', 'a shot'], cont75: ['p75', 'shots contested', 'a contest'], cont3_75: ['p75', 'threes contested', 'a contest'],
    mtchc: ['rate', 'average'], vers: ['rate', 'score'], mtov: ['x100', 'turnovers by the men he guarded', 'a turnover'], msfl: ['x100', 'shooting fouls on his matchups', null, {bad: 1}], swr: ['x100', 'switches', 'a switch'],
    mhunt: ['x100', 'isolations against him beyond the usual', null], mhunt_faced: ['x100', 'isolations defended', 'an isolation'], mhunt_exp: ['x100', 'isolations his matchups usually run', 'an isolation'], mtchc_score: ['rate', 'average'], mtchc_create: ['rate', 'average'],
    bsdhppp: ['x', 'points allowed guarding the ball handler', null, {bad: 1}], bsdhov: ['pct', 'screens fought over', 'a screen'], bsdhun: ['pct', 'screens gone under', 'a screen'], bsdhsw: ['pct', 'switches on the ball', 'a switch'],
    bsdsppp: ['x', 'points allowed guarding the screener', null, {bad: 1}], bsdsdrop: ['pct', 'drops', 'a drop'], bsdssw: ['pct', 'switches off the screener', 'a switch'], bsdsbl: ['pct', 'blitzes', 'a blitz'],
    offd75: ['p75', 'offensive fouls drawn', 'a foul drawn'], chg75: ['p75', 'charges drawn', 'a charge'], lbr75: ['p75', 'loose balls recovered', 'a loose ball'],
    pf75: ['p75', 'fouls', null, {bad: 1}], sfc75: ['p75', 'shooting fouls', null, {bad: 1}], ftrbl: ['pct', 'games in foul trouble', null, {bad: 1}], tech: ['sum', 'technicals', null, {bad: 1}],
    onoffd: ['save100', 'points better on defense with him on', 'a point'],
    // ---- win probability and leverage
    wpa: ['sum', 'wins added', 'a win'], lev: ['pg', 'leverage points', null], levo: ['pg', 'leverage points on offense', null], levd: ['pg', 'leverage points on defense', null], levob: ['pg', 'leverage points guarding the ball', null],
    levsh: ['pg', 'leverage points from shooting', null], levcr: ['pg', 'leverage points from creation', null], levrb: ['pg', 'leverage points from rebounds', null], levto: ['pg', 'leverage points lost to turnovers', null]
  };
  var WHY = {
    body: 'A body measure', score: 'A score, not a count', average: 'An average', share: 'A share of the chances on the floor', spread: 'A spread from game to game'
  };
  // the counts that can fall below zero: under average is a loss, not a purchase
  var SIGNED = {ts: 1, efg: 1, shotmk: 1, asttov: 1, rim: 1, oppfg: 1, bpm: 1, obpm: 1, dbpm: 1, vorp: 1, ws48: 1, onoff: 1, onoffadj: 1, nfgx: 1, n3px: 1, onoffo: 1, onoffd: 1, dfgall: 1, dfg3: 1, dfg2: 1, dfg10: 1, dfg15: 1, mhunt: 1, wpa: 1, gmsc: 1, lev: 1, levo: 1, levd: 1, levob: 1, levsh: 1, levcr: 1, levrb: 1, levto: 1, per: 1};
  /* A percentage of nothing has no value on the card (no threes taken, no three-point %), but the count is known: none.
     Each stat below names the one that proves the same feed tracked him; without it the stat stays "not tracked". */
  var NONE_IF = {tp3: 'tp3a', tp3a: 'tp3a', p3pt: 'pts', ft: 'fta', fta: 'fta', tp2: 'pts', uast3: 'uast', rimfg: 'rimfreq', pntfg: 'rimfreq', midfg: 'rimfreq', c3rate: 'rimfreq', c3pct: 'rimfreq', ab3pct: 'rimfreq',
    closep: 'stint', trefg: 'trfreq', pu_3pa: 'pu_fga', pu_efg: 'pu_fga', pu_3p: 'pu_fga', cs_3pa: 'pu_fga', cs_3p: 'pu_fga', cs_efg: 'pu_fga', ltc_freq: 'pu_fga', ltc_efg: 'pu_fga', wo3p: 'pu_fga', op3p: 'pu_fga', tg3p: 'pu_fga',
    postpts: 'post75', elbpts: 'elb75', drvpts: 'drv', drvfg: 'drv', drvft: 'drv', drvpass: 'drv', drvast: 'drv', drvtov: 'drv', boxtm: 'box75', stlint: 'stl', blkret: 'blk',
    bsh75: 'bss75', bshppp: 'bss75', bshrej: 'bss75', bshrs: 'bss75', bss75: 'bsh75', bssppp: 'bsh75', bssroll: 'bsh75', bsspop: 'bsh75', bssslip: 'bsh75', bssghost: 'bsh75',
    bsdhppp: 'bsdsppp', bsdhov: 'bsdsppp', bsdhun: 'bsdsppp', bsdhsw: 'bsdsppp', bsdsppp: 'bsdhppp', bsdsdrop: 'bsdhppp', bsdssw: 'bsdhppp', bsdsbl: 'bsdhppp'};
  var OPEN3 = {wo3p: ['op3p', 'tg3p'], op3p: ['wo3p', 'tg3p'], tg3p: ['wo3p', 'op3p']};
  var PEERS = 40;            // how many of the closest salaries make "paid like him"
  var MIN_POOL = 200;        // salaries on file before a season can rank anybody (1986-87 has 49, 1994-95 has 10)
  var MIN_RANK = 10;         // players with a number before a percentile means anything

  function cell(p, k) { var c = p && p.m && p.m[k] && p.m[k].season; return c || null; }
  function num(v) { return typeof v === 'number' && isFinite(v) ? v : null; }
  function V(p, k) { var c = cell(p, k); return c ? num(c.v) : null; }
  function N(p, k) { var c = cell(p, k); return c ? num(c.n) : null; }
  function minutes(p) { return N(p, 'minshare'); }
  function games(p) { return N(p, 'avail'); }
  function poss(p) { return N(p, 'pts'); }
  function spec(k) { var s = STATS[k]; return s ? {key: k, kind: s[0], what: s[1], one: s[2] || null, of: (s[3] || {}).of, w: (s[3] || {}).w, bad: !!(s[3] || {}).bad, signed: !!SIGNED[k]} : null; }
  function counts(k) { var s = STATS[k]; return !!s && s[0] !== 'rate' && s[0] !== 'same'; }
  // a share as a fraction: the two shooting stats the card keeps as 0.614 are already one
  function frac(k, v) { return k === 'ts' || k === 'efg' || k === 'xefg' ? v : v / 100; }

  /* The league's own rate on a shooting stat: every attempt counted once. */
  function leagueRate(players, k) {
    var s = 0, d = 0;
    players.forEach(function (p) { var v = V(p, k), n = N(p, k); if (v != null && n) { s += v * n; d += n; } });
    return d ? s / d : null;
  }

  /* A player's season total of stat k, or null where the stat has no number for him. `lg` holds the league rates. */
  function total(p, k, lg) {
    var t = figure(p, k, lg), z = NONE_IF[k];
    if (t != null || !z || V(p, z) == null || (cell(p, k) || {}).note) return t;
    // steals and blocks come from the box score, how they ended from the play-by-play: no split with steals on file is a gap
    if ((k === 'stlint' || k === 'blkret') && figure(p, z, lg) >= 0.5) return null;
    // none of his threes were this open only if the other two kinds account for all of them
    if (OPEN3[k] && OPEN3[k].reduce(function (s, x) { return s + (N(p, x) || 0); }, 0) < 0.9 * (N(p, 'tp3') || 0)) return null;
    return 0;
  }
  function figure(p, k, lg) {
    var s = STATS[k];
    if (!s) return null;
    var o = s[3] || {}, v = V(p, k), n = N(p, k), m;
    switch (s[0]) {
      case 'p75': return v == null || n == null ? null : v * n / 75;
      case 'pg': n = games(p); return v == null || n == null ? null : v * n;
      case 'n': return N(p, o.of || k);
      case 'sum': return v;
      case 'pct': return v == null || n == null ? null : frac(k, v) * n;
      case 'pmin': m = minutes(p); return v == null || m == null ? null : v / 100 * m;
      case 'x': return v == null || n == null ? null : v * n;
      case 'x100': return v == null || n == null ? null : v * n / 100;
      case 'pts': return v == null || n == null ? null : 2 * frac(k, v) * n;
      case 'over': return v == null || n == null || lg[k] == null ? null : o.w * (v - lg[k]) * n;
      case 'r48': m = minutes(p); return v == null || m == null ? null : v * m / 48;
      case 'p100': n = poss(p); return v == null || n == null ? null : v * n / 100;
      case 'save100': n = poss(p); return v == null || n == null ? null : -v * n / 100;
      case 'save': return v == null || n == null ? null : -v / 100 * n;
      case 'plays': n = N(p, 'ts'); m = total(p, 'tov75', lg); return n == null || m == null ? null : n + m;
      case 'ato': n = total(p, 'ast75', lg); m = total(p, 'tov75', lg); return n == null || m == null ? null : n - m;
    }
    return null;
  }

  /* How a per-$1M number is ordered: more for the money first. Below zero nothing was bought, and dividing a loss by
     more pay would make it look smaller, so losses rank behind every gain, by the size of the loss itself. */
  function order(t, pay) { return t == null ? null : Math.round((t >= 0 ? t / pay : t) * 1e9) / 1e9; }   // so equal is equal: no tie broken by the last bit

  function pctOf(v, pool) {
    if (v == null) return null;
    var lo = 0, eq = 0, n = 0;
    for (var i = 0; i < pool.length; i++) { if (pool[i] == null) continue; n++; if (pool[i] < v) lo++; else if (pool[i] === v) eq++; }
    if (n < MIN_RANK) return null;
    return Math.max(1, Math.min(99, Math.round(100 * (lo + eq / 2) / n)));
  }
  function median(a) {
    a = a.filter(function (x) { return x != null; }).sort(function (x, y) { return x - y; });
    if (!a.length) return null;
    var h = a.length >> 1;
    return a.length % 2 ? a[h] : (a[h - 1] + a[h]) / 2;
  }

  /* Games each team has played so far, from availability (his games / his team's games): the most common answer
     among the team's players, so a man traded in midseason can't set it. */
  function teamGames(players) {
    var by = {}, out = {}, all = [];
    players.forEach(function (p) {
      var a = V(p, 'avail'), g = games(p);
      if (!a || !g || !p.team) return;
      var t = Math.round(100 * g / a); (by[p.team] = by[p.team] || {})[t] = (by[p.team][t] || 0) + 1;
    });
    Object.keys(by).forEach(function (t) {
      out[t] = +Object.keys(by[t]).sort(function (a, b) { return by[t][b] - by[t][a] || b - a; })[0]; all.push(out[t]);
    });
    out._ = median(all);
    return out;
  }

  /* The rate a minute is worth, so that everyone's worth adds up to everyone's pay. Each man's worth is
     max(floor, c x minutes + b x value) if he played and 0 if he didn't; the sum rises with c, so halve the gap. */
  function balance(rows, b, floor) {
    var tot = 0, lo = 0, hi = 1e-3, i;
    rows.forEach(function (r) { tot += r.pay; });
    function w(r, c) { return r.min > 0 ? Math.max(floor, c * r.min + b * r.val) : 0; }
    for (i = 0; i < 60; i++) {
      var c = (lo + hi) / 2, s = 0;
      for (var j = 0; j < rows.length; j++) s += w(rows[j], c);
      if (s < tot) lo = c; else hi = c;
    }
    return {c: hi, w: function (r) { return w(r, hi); }};
  }

  /* Everything about one season.
       players  the season's rows (DATA.data[season].players)     sal   /contracts/s/<season>.json
       model    /contract-value/model.json                        live  true while the season is being played
       value    SavantValue.season(...), or null: no worth then, per-$1M only */
  function season(opt) {
    var s = opt.season, sal = opt.sal, model = opt.model, live = !!opt.live, cap = sal.cap;
    var byId = {}, tg = live ? teamGames(opt.players) : null, full = (model.games || {})[s] || 82;
    opt.players.forEach(function (p) { byId[p.id] = p; });
    var P = model.seasons[s] || null, rows = [], R = {};
    Object.keys(sal.players).forEach(function (id) {
      var dollars = sal.players[id][0], p = byId[id] || null;
      if (!(dollars > 0)) return;
      var g = live ? (p && tg[p.team]) || tg._ : full, v = p && opt.value ? opt.value.get(p.id) : null;
      var k = 82 / g, r = {id: String(id), p: p, dollars: dollars, pay: dollars / cap, g: g, gp: p ? games(p) || 0 : 0,
        // paid so far: a season under way has paid the part of the salary its games stand for
        paid: dollars * (live ? Math.min(1, g / 82) : 1),
        min: p ? (minutes(p) || 0) * k : 0, val: v && P ? v.value * P.era * k : 0, raw: v ? v.value : null, vorp: p ? V(p, 'vorp') : null};
      rows.push(r); R[r.id] = r;
    });
    var pool = rows.filter(function (r) { return r.pay >= model.floor; });
    var out = {season: s, cap: cap, live: live, rows: R, all: rows, pool: pool, ranks: pool.length >= MIN_POOL, price: P, games: full, lg: {}, players: opt.players,
      through: live ? tg._ : null, _t: {}, _d: {}, _peers: {}};
    ['ts', 'efg'].forEach(function (k) { out.lg[k] = leagueRate(opt.players, k); });
    if (P && opt.value && out.ranks) {
      var b = balance(rows, P.price, model.floor);
      rows.forEach(function (r) { r.worth = b.w(r); });
      out.minute = b.c;
      // how far the price itself could move his number: the same sum at the low and high end of the price
      [['lo', P.lo], ['hi', P.hi]].forEach(function (e) { var x = balance(rows, e[1], model.floor); rows.forEach(function (r) { r[e[0]] = x.w(r); }); });
      rows.forEach(function (r) { var z = [r.lo, r.hi, r.worth]; r.lo = Math.min.apply(null, z); r.hi = Math.max.apply(null, z); });
      // the second opinion: VORP, spread the way Savant value is spread, at the same price
      var have = opt.players.filter(function (p) { return V(p, 'vorp') != null && opt.value.get(p.id); });
      var sd = function (a) { var m = a.reduce(function (x, y) { return x + y; }, 0) / a.length; return Math.sqrt(a.reduce(function (x, y) { return x + (y - m) * (y - m); }, 0) / a.length); };
      var k = have.length ? sd(have.map(function (p) { return opt.value.get(p.id).value; })) / sd(have.map(function (p) { return V(p, 'vorp'); })) : null;
      if (k) {
        var alt = rows.map(function (r) { return {pay: r.pay, min: r.min, val: r.vorp != null ? r.vorp * k * P.era * 82 / r.g : r.val}; });
        var bv = balance(alt, P.price, model.floor);
        rows.forEach(function (r, i) { r.worthVorp = bv.w(alt[i]); });
      }
      // the same gap is the same rank (two men on one salary, both worth the floor)
      var gap = function (r) { return Math.round((r.worth - r.pay) * 1e9); }, was = null;
      pool.slice().sort(function (x, y) { return gap(y) - gap(x); }).forEach(function (r, i) { r.rank = was && gap(was) === gap(r) ? was.rank : i + 1; was = r; });
    }
    return out;
  }

  /* The salaries closest to his, by ratio (so $2M to $3M is as far as $20M to $30M), ties at the edge included. */
  function peers(S, id) {
    if (S._peers[id]) return S._peers[id];
    var me = S.rows[id];
    if (!me || !S.ranks) return [];
    var d = function (r) { return Math.abs(Math.log(r.pay / me.pay)); };
    var o = S.pool.filter(function (r) { return r !== me; }).sort(function (a, b) { return d(a) - d(b); });
    var edge = d(o[Math.min(PEERS, o.length) - 1]) + 1e-9;
    return (S._peers[id] = o.filter(function (r) { return d(r) <= edge; }));
  }

  /* Everyone's season total of stat k and what it comes to per $1M paid. A man who was paid and never played bought
     nothing: zero, not "not tracked". A man who played and has no number is not tracked. */
  function perMillion(S, k) {
    if (S._t[k]) return S._t[k];
    var out = {any: false, by: {}};
    if (counts(k)) {
      S.all.forEach(function (r) {
        var t = r.p && r.gp ? total(r.p, k, S.lg) : 0;
        if (r.p && r.gp && t != null) out.any = true;
        out.by[r.id] = {total: t, per: t == null ? null : t / (r.paid / 1e6), order: order(t, r.paid / 1e6)};
      });
      if (!out.any) out.by = {};
    }
    return (S._t[k] = out);
  }

  // The card's rates are rounded (0.3 dunks per 75), so a small count rebuilt from one is close, not exact: true when half
  // the last digit shown could move it by 8% or more.
  function rough(S, k, p, t) {
    if (!p || (STATS[k][0] !== 'p75' && STATS[k][0] !== 'x' && STATS[k][0] !== 'pg' && STATS[k][0] !== 'r48')) return false;
    var d = S._d[k];
    if (d == null) d = S._d[k] = S.players.reduce(function (m, q) { var v = V(q, k), s = v == null ? '' : String(v), i = s.indexOf('.'); return i < 0 ? m : Math.max(m, s.length - i - 1); }, 0);
    var v = V(p, k);
    return v != null && 0.5 * Math.pow(10, -d) >= 0.08 * Math.abs(v) && (v !== 0 || STATS[k][0] === 'p75') && (t !== 0 || v === 0);
  }

  /* One stat for one player: his count, per $1M, the cost of one, and where that ranks among players paid like him and
     in the whole league. */
  function statPer(S, k, id) {
    var T = perMillion(S, k), me = T.by[id];
    if (!T.any || !me || me.total == null) return null;
    var get = function (r) { return T.by[r.id].order; };
    return {total: me.total, per: me.per, rough: rough(S, k, S.rows[id].p, me.total), each: me.per > 0 ? 1e6 / me.per : null,
      peer: S.ranks ? pctOf(me.order, peers(S, id).map(get)) : null,
      league: S.ranks ? pctOf(me.order, S.pool.filter(function (r) { return r.id !== id; }).map(get)) : null};
  }

  /* The stat as the card shows it, against what players paid like him give: the middle one of them, and his percentile.
     The pool is the 40 closest salaries among qualified players with the stat. */
  function statFor(S, m, id) {
    var me = S.rows[id], v = me && me.p ? V(me.p, m.key) : null;
    if (v == null || !S.ranks) return v == null ? null : {v: v, usual: null, peer: null, n: 0};
    var d = function (r) { return Math.abs(Math.log(r.pay / me.pay)); };
    var o = S.pool.filter(function (r) { return r !== me && r.p && r.p.qualified && V(r.p, m.key) != null; }).sort(function (a, b) { return d(a) - d(b); });
    if (o.length > PEERS) { var edge = d(o[PEERS - 1]) + 1e-9; o = o.filter(function (r) { return d(r) <= edge; }); }
    var vals = o.map(function (r) { return V(r.p, m.key); }), p = pctOf(v, vals);
    return {v: v, usual: vals.length >= MIN_RANK ? median(vals) : null, peer: p == null ? null : m.lower ? 100 - p : p, n: vals.length};
  }

  /* Do the two methods tell the same story? Gaps inside the model's usual miss count as even. */
  function verdict(r, model) {
    var s = function (w) { var x = w - r.pay; return x > model.miss ? 1 : x < -model.miss ? -1 : 0; };
    if (r.worth == null) return null;
    if (r.worthVorp == null) return s(r.worth);
    return s(r.worth) === s(r.worthVorp) ? s(r.worth) : 'split';
  }

  var api = {STATS: STATS, NONE_IF: NONE_IF, SIGNED: SIGNED, WHY: WHY, PEERS: PEERS, MIN_POOL: MIN_POOL, spec: spec, counts: counts, total: total, season: season, peers: peers, perMillion: perMillion,
    statPer: statPer, statFor: statFor, verdict: verdict, median: median, pctOf: pctOf, order: order, teamGames: teamGames};
  root.SavantPaid = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
