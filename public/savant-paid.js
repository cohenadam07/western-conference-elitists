/* savant-paid.js: the numbers behind NBA Savant's Value tab and the leaderboard's per-$1M view. No page code here.

   Two questions, answered from files the page already has:
     1. What did each $1M of his pay buy? Every stat on the card that counts something (points, threes made, drives,
        makes saved at the rim) is turned back into a season total and divided by his salary. A stat that doesn't add
        up over a season (a height, a speed, an average distance) can't be divided; it is ranked against the players
        paid like him instead, and the tab says so. STATS below says which is which, for every stat, and in words.
     2. What was his play worth? Points above replacement (one rating: his box score, and what his lineups did beyond it, contract_value/mix.py) at the price teams have paid for a point,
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
       save   opponents' FG% against him under the usual (theirs, or the league's on the same shots): -v% x n
       share  v% of a count already here (`of`) or of another stat's sample (`nof`). For the play-by-play stats: a few old
              seasons are missing games, so their own sample runs short
       tr     points on transition shots
       plays  shots, trips to the line and turnovers    ato   assists minus turnovers
       same   the same count as another stat (the key), so it is not repeated
       rate   doesn't add up over a season; `what` says why
     bad: a count of something a team doesn't want. More per dollar is not better, so it carries no colour. */
  var STATS = {
    // ---- the card
    mpg: ['n', 'minutes', 'a minute', {of: 'minshare'}], minshare: ['same', 'mpg'], avail: ['n', 'games played', 'a game'],
    height: ['rate', 'body'], length: ['rate', 'body'], reach: ['rate', 'body'], strength: ['rate', 'body'], lateral: ['rate', 'test'], vert: ['rate', 'test'],
    ts: ['over', 'points above average shooting', 'a point', {w: 2}], efg: ['over', 'points above average from the field', 'a point', {w: 2}],
    pps: ['same', 'pts'], syn: ['rate', 'score'],
    tp3: ['pct', 'threes made', 'a three'], tp2: ['pct', 'twos made', 'a two'], ft: ['pct', 'free throws made', 'a free throw'],
    xefg: ['pts', 'points his shots should produce', 'a point'], shotmk: ['pts', 'points above what his shots should produce', 'a point'], ddiff: ['rate', 'average'],
    tp3a: ['n', 'threes taken', 'a try', {of: 'tp3'}], tp3r: ['same', 'tp3a'], fta: ['n', 'free throws taken', 'a try', {of: 'ft'}], ftr: ['same', 'fta'],
    p3pt: ['pct', 'points from threes', 'a point'], ppaint: ['pct', 'points in the paint', 'a point'],
    pts: ['p75', 'points', 'a point'], usg: ['plays', 'plays used', 'a play'],
    selfcr: ['n', 'shots with a defender within 4 feet', 'a shot'], uast: ['pct', 'unassisted makes', 'a make'], uast3: ['pct', 'unassisted threes made', 'a three'],
    drv: ['p75', 'drives', 'a drive'], grav: ['rate', 'score'],
    ast: ['same', 'ast75'], ast75: ['p75', 'assists', 'an assist'], potast: ['p75', 'potential assists', 'a potential assist'],
    asttov: ['ato', 'assists beyond his turnovers', 'an assist'], tov: ['same', 'tov75'], tov75: ['p75', 'turnovers', null, {bad: 1}],
    reb75: ['p75', 'rebounds', 'a rebound'], oreb: ['rate', 'share'], dreb: ['rate', 'share'],
    stl: ['p75', 'steals', 'a steal'], blk: ['p75', 'blocks', 'a block'], stk75: ['p75', 'steals and blocks', 'a steal or block'],
    stlpct: ['same', 'stl'], blkpct: ['same', 'blk'], defl: ['p75', 'deflections', 'a deflection', {since: '2016-17'}],
    rim: ['save', 'makes saved within 6 feet', 'a save'], oppfg: ['save', 'makes saved on his matchups', 'a save'], mtch: ['rate', 'average'],
    per: ['rate', 'score'], gmsc: ['pg', 'Game Score points', 'a point'], ws48: ['r48', 'win shares', 'a win share'],
    bpm: ['p100', 'points above average, by BPM', 'a point'], obpm: ['p100', 'points above average on offense, by BPM', 'a point'], dbpm: ['p100', 'points above average on defense, by BPM', 'a point'],
    vorp: ['sum', 'VORP', 'for one'], onoff: ['p100', 'points better with him on than off', 'a point'], onoffadj: ['p100', 'points better with him on than off, luck taken out', 'a point'],
    rapm1: ['p100', 'points added, by RAPM', 'a point'], orapm1: ['p100', 'points added on offense, by RAPM', 'a point'], drapm1: ['p100', 'points added on defense, by RAPM', 'a point'],
    rapm3: ['rate', 'years'], orapm3: ['rate', 'years'], drapm3: ['rate', 'years'],
    // ---- playing time, share of team, consistency
    startp: ['pct', 'starts', 'a start'], stint: ['rate', 'average'], closep: ['pct', 'close games he finished', 'a game'], q4sh: ['pmin', 'fourth-quarter minutes', 'a minute'],
    tmpts: ['same', 'pts'], tmast: ['same', 'ast75'], tmreb: ['same', 'reb75'], tmblk: ['same', 'blk'],
    minsd: ['rate', 'spread'], gssd: ['rate', 'spread'], boom: ['pct', 'boom games', 'a boom game'], bust: ['pct', 'bust games', null, {bad: 1}], floor: ['rate', 'level'], ceil: ['rate', 'level'],
    svert: ['rate', 'test'], sprint: ['rate', 'test'], bench: ['rate', 'test'], handl: ['rate', 'body'], handw: ['rate', 'body'], bfat: ['rate', 'body'],
    mi48: ['r48', 'miles covered', 'a mile'], spdo: ['rate', 'average'], spdd: ['rate', 'average'],
    // ---- shot profile
    rimfreq: ['pct', 'shots at the rim', 'a shot'], rimfg: ['pct', 'makes at the rim', 'a make'], pntfreq: ['pct', 'short mid-range shots', 'a shot'], pntfg: ['pct', 'short mid-range makes', 'a make'],
    midfreq: ['pct', 'mid-range shots', 'a shot'], midfg: ['pct', 'mid-range makes', 'a make'], c3rate: ['pct', 'corner threes taken', 'a try'], c3pct: ['pct', 'corner threes made', 'a three'],
    ab3pct: ['pct', 'above-the-break threes made', 'a three'], sdist: ['rate', 'average'], dunk75: ['p75', 'dunks', 'a dunk'], ast_rim: ['share', 'assisted makes at the rim', 'a make', {of: 'rimfg'}],
    blka: ['pct', 'shots he had blocked', null, {bad: 1}], trfreq: ['share', 'transition shots', 'a shot', {nof: 'efg'}], trefg: ['tr', 'points on transition shots', 'a point'],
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
    drvpts: ['x', 'points on drives', 'a point'], drvfg: ['pct', 'makes on drives', 'a make'], drvft: ['pct', 'free throws taken on drives', 'a free throw'], drvpass: ['pct', 'passes out of drives', 'a pass'], drvast: ['pct', 'assists on drives', 'an assist'], drvtov: ['pct', 'turnovers on drives', null, {bad: 1}],
    pass75: ['p75', 'passes', 'a pass'], secast75: ['p75', 'secondary assists', 'an assist'], ftast75: ['p75', 'free-throw assists', 'an assist'], astpts75: ['p75', 'points from his assists and the free throws they drew', 'a point'],
    astpass: ['pct', 'assists of every kind (secondary and free-throw too)', 'an assist'], astconv: ['same', 'ast75'], ptsc75: ['p75', 'points scored or assisted', 'a point'], pga75: ['p75', 'points from his assists', 'a point'],
    pmgood: ['rate', 'assists'], pmlook: ['rate', 'average'], pmgain: ['rate', 'average'], pmopen: ['rate', 'assists'],
    gravall: ['rate', 'score'], gravonp: ['rate', 'score'], gravoni: ['rate', 'score'], gravoffi: ['rate', 'score'],
    // ---- screens
    scrast75: ['p75', 'screen assists', 'a screen assist'], scrpts75: ['p75', 'points from his screens', 'a point'],
    bsh75: ['p75', 'ball screens used', 'a screen'], bshppp: ['rate', 'average'], bshrej: ['pct', 'screens rejected', 'a rejection'], bshrs: ['pct', 're-screens', 'a re-screen'],
    bss75: ['p75', 'ball screens set', 'a screen'], bssppp: ['rate', 'average'], bssroll: ['pct', 'rolls', 'a roll'], bsspop: ['pct', 'pops', 'a pop'], bssslip: ['pct', 'slips', 'a slip'], bssghost: ['pct', 'ghost screens', 'a ghost screen'],
    // ---- fouls and turnovers
    pfd75: ['p75', 'fouls drawn', 'a foul drawn'], sfd75: ['p75', 'shooting fouls drawn', 'a foul drawn'], and1_75: ['p75', 'and-ones', 'an and-one'], and1r: ['same', 'and1_75'],
    tovbp75: ['p75', 'bad-pass turnovers', null, {bad: 1}], tovlb75: ['p75', 'lost-ball turnovers', null, {bad: 1}], offf75: ['p75', 'offensive fouls', null, {bad: 1}], livetov: ['share', 'live-ball turnovers', null, {bad: 1, of: 'tov75'}],
    onoffo: ['p100', 'points better on offense with him on', 'a point'],
    // ---- rebounding
    pb75: ['p75', 'putback tries', 'a try'], crebp: ['same', 'creb75'], creb75: ['p75', 'contested rebounds', 'a rebound'], rebch75: ['p75', 'rebound chances', 'a chance'], rebconv: ['same', 'reb75'], rebadj: ['same', 'reb75'],
    rebdef75: ['p75', 'rebound chances left to a teammate', 'a chance'], rebdist: ['rate', 'average'], box75: ['p75', 'box outs', 'a box out'], boxtm: ['pct', 'box outs his team rebounded', 'a rebound'],
    // ---- defense
    stlint: ['share', 'passes picked off', 'a steal', {of: 'stl'}], blkret: ['share', 'blocks his team rebounded', 'a block', {of: 'blk'}],
    dfgall: ['save', 'makes saved on every shot he defended', 'a save'], dfg3: ['save', 'threes saved', 'a save'], dfg2: ['save', 'twos saved', 'a save'], dfg10: ['save', 'makes saved inside 10 feet', 'a save'], dfg15: ['save', 'makes saved beyond 15 feet', 'a save'],
    rimc75: ['p75', 'shots defended at the rim', 'a shot'], cont75: ['p75', 'shots contested', 'a contest'], cont3_75: ['p75', 'threes contested', 'a contest'],
    mtchc: ['rate', 'average'], vers: ['rate', 'score'], mtov: ['x100', 'turnovers by the men he guarded', 'a turnover'], msfl: ['x100', 'shooting fouls on his matchups', null, {bad: 1}], swr: ['x100', 'switches', 'a switch'],
    mhunt: ['x100', 'isolations against him beyond the usual', null], mhunt_faced: ['x100', 'isolations defended', 'an isolation'], mhunt_exp: ['x100', 'isolations his matchups usually run', 'an isolation'], mtchc_score: ['rate', 'average'], mtchc_create: ['rate', 'average'],
    bsdhppp: ['rate', 'average'], bsdhov: ['pct', 'screens fought over', 'a screen'], bsdhun: ['pct', 'screens gone under', 'a screen'], bsdhsw: ['pct', 'switches on the ball', 'a switch'],
    bsdsppp: ['rate', 'average'], bsdsdrop: ['pct', 'drops', 'a drop'], bsdssw: ['pct', 'switches off the screener', 'a switch'], bsdsbl: ['pct', 'blitzes', 'a blitz'],
    offd75: ['p75', 'offensive fouls drawn', 'a foul drawn'], chg75: ['p75', 'charges drawn', 'a charge'], lbr75: ['p75', 'loose balls recovered', 'a loose ball'],
    pf75: ['p75', 'fouls', null, {bad: 1}], sfc75: ['p75', 'shooting fouls', null, {bad: 1}], ftrbl: ['share', 'games with five or more fouls', null, {bad: 1, nof: 'avail'}], tech: ['sum', 'technicals', null, {bad: 1}],
    onoffd: ['save100', 'points better on defense with him on', 'a point'],
    // ---- win probability and leverage
    wpa: ['sum', 'win chance gained with him on the floor, in wins', null], lev: ['pg', 'leverage points', null], levo: ['pg', 'leverage points on offense', null], levd: ['pg', 'leverage points on defense', null], levob: ['pg', 'leverage points guarding the ball', null],
    levsh: ['pg', 'leverage points from shooting', null], levcr: ['pg', 'leverage points from creation', null], levrb: ['pg', 'leverage points from rebounds', null], levto: ['pg', 'leverage points from turnovers', null]
  };
  var WHY = {
    body: 'A body measure', score: 'A score, not a count', average: 'An average', assists: 'A share of his assists, not a count', share: 'A share of the chances on the floor', spread: 'A spread from game to game', level: 'The level of one kind of game, not a count', test: 'A workout test', years: 'Three seasons in one number, not a count of this season’s'
  };
  // the counts that can fall below zero: under average is a loss, not a purchase
  var SIGNED = {ts: 1, efg: 1, shotmk: 1, asttov: 1, rim: 1, oppfg: 1, bpm: 1, obpm: 1, dbpm: 1, vorp: 1, ws48: 1, onoff: 1, onoffadj: 1, rapm1: 1, orapm1: 1, drapm1: 1, nfgx: 1, n3px: 1, onoffo: 1, onoffd: 1, dfgall: 1, dfg3: 1, dfg2: 1, dfg10: 1, dfg15: 1, mhunt: 1, wpa: 1, gmsc: 1, lev: 1, levo: 1, levd: 1, levob: 1, levsh: 1, levcr: 1, levrb: 1, levto: 1};
  /* A percentage of nothing has no value on the card (no threes taken, no three-point %), but the count is known: none.
     Each stat below names the one that proves the same feed tracked him; without it the stat stays "not tracked". */
  var NONE_IF = {tp3: 'tp3a', tp3a: 'tp3a', p3pt: 'pts', ft: 'fta', fta: 'fta', tp2: 'pts', uast3: 'uast', rimfg: 'rimfreq', pntfg: 'rimfreq', midfg: 'rimfreq', c3rate: 'rimfreq', ast_rim: 'rimfreq', livetov: 'tov75', c3pct: 'rimfreq', ab3pct: 'rimfreq',
    closep: 'stint', trefg: 'trfreq', pu_3pa: 'pu_fga', pu_efg: 'pu_fga', pu_3p: 'pu_fga', cs_3pa: 'pu_fga', cs_3p: 'pu_fga', cs_efg: 'pu_fga', ltc_freq: 'pu_fga', ltc_efg: 'pu_fga', wo3p: 'pu_fga', op3p: 'pu_fga', tg3p: 'pu_fga',
    postpts: 'post75', elbpts: 'elb75', drvpts: 'drv', drvfg: 'drv', drvft: 'drv', drvpass: 'drv', drvast: 'drv', drvtov: 'drv', boxtm: 'box75', stlint: 'stl', blkret: 'blk',
    bsh75: 'bss75', bshrej: 'bss75', bshrs: 'bss75', bss75: 'bsh75', bssroll: 'bsh75', bsspop: 'bsh75', bssslip: 'bsh75', bssghost: 'bsh75',
    bsdhov: 'bsdsppp', bsdhun: 'bsdsppp', bsdhsw: 'bsdsppp', bsdsdrop: 'bsdhppp', bsdssw: 'bsdhppp', bsdsbl: 'bsdhppp'};
  // a share of something he did have, left blank: a gap in the source, not none (a drive with no shot is the exception)
  var PARENT = {postpts: 'post75', elbpts: 'elb75', drvpts: 'drv', drvft: 'drv', drvpass: 'drv', drvast: 'drv', drvtov: 'drv', boxtm: 'box75', stlint: 'stl', blkret: 'blk', ast_rim: 'rimfg', livetov: 'tov75', c3rate: 'tp3a'};
  /* The tracking tables can miss games (the season under way waits on some of them). A stat's own sample says how much of
     his season its table covers; these read it from the stat named. His pay is then counted over the same share. */
  var COVER = {pu_efg: 'pu_fga', pu_3p: 'pu_3pa', cs_3p: 'cs_3pa', cs_efg: 'cs_3pa', postpts: 'post75', elbpts: 'elb75', drvpts: 'drv', drvfg: 'drv', drvft: 'drv', drvpass: 'drv', drvast: 'drv', drvtov: 'drv', astpass: 'pass75', boxtm: 'box75', dpt: 'tch75'};
  var MIN_COVER = 0.25;      // less of his season than this and the stat is left out
  // play-by-play is missing for 8 games or more in these seasons (ledger: nba-play-by-play-coverage), and these stats are counted from it
  var SHORT = {seasons: ['2002-03', '2003-04', '2004-05', '2005-06', '2006-07'], stats: ['closep', 'tech', 'wpa']};
  /* How his drives ended comes from a table that, in 2024-25 and 2025-26, holds a third more drives than the card's own
     drive rate. Where the two differ by 5% league-wide, drives are counted from the card and their endings are left out. */
  var DRIVES = ['drvpts', 'drvfg', 'drvft', 'drvpass', 'drvast', 'drvtov'];
  var OPEN3 = {wo3p: ['op3p', 'tg3p'], op3p: ['wo3p', 'tg3p'], tg3p: ['wo3p', 'op3p']};
  var AREA3 = {c3pct: 'ab3pct', ab3pct: 'c3pct'};
  var PEERS = 40;            // how many of the closest salaries make "paid like him"
  var MIN_POOL = 200;        // salaries on file before a season can rank anybody (1986-87 has 49, 1994-95 has 10)
  var LEVEL_MIN = 800;   // minutes on an 82-game footing, past seasons counted: fewer and he is not ranked on how good he is
  var MIN_GAMES = 10;        // games every team must have played before a season under way has a worth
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

  /* Did anybody have this stat this season? A blank means "none" only where the stat was tracked and its file is in. */
  function tracked(S, k) {
    if (!(k in S._h)) { var a = (STATS[k][3] || {}).since; S._h[k] = !(a && S.season < a) && S.players.some(function (p) { return V(p, k) != null; }) && (DRIVES.indexOf(k) < 0 || drivesAgree(S)); }
    return S._h[k];
  }
  // how many drives the endings table holds for each one the drive rate does, or null where there is no table
  function driveRatio(S) {
    var a = 0, b = 0;
    S.players.forEach(function (p) { var v = V(p, 'drv'), n = N(p, 'drv'), m = N(p, 'drvpass'); if (v != null && n && m != null) { a += v * n / 75; b += m; } });
    return a > 0 && b > 0 ? b / a : null;
  }
  function drivesAgree(S) { var x = driveRatio(S); return x != null && Math.abs(x - 1) < 0.05; }
  /* A player's season total of stat k, or null where the stat has no number for him. */
  function total(p, k, S) {
    if (!tracked(S, k)) return null;
    var note = (cell(p, k) || {}).note, t = note ? null : figure(p, k, S), z = NONE_IF[k];      // a noted cell is a bound, not a count
    if (t != null || !z || V(p, z) == null || note) return t;
    if (PARENT[k] && total(p, PARENT[k], S) >= 0.5) return null;
    // none of his threes were this open only if the other two kinds account for all of them
    if (OPEN3[k] && OPEN3[k].reduce(function (s, x) { return s + (N(p, x) || 0); }, 0) < 0.9 * (N(p, 'tp3') || 0)) return null;
    // the same for corner threes and the rest: a shot chart that misses his makes can't say where they came from
    if (AREA3[k] && (figure(p, AREA3[k], S) || 0) < 0.9 * (figure(p, 'tp3', S) || 0)) return null;
    return 0;
  }
  function figure(p, k, S) {
    var s = STATS[k];
    if (!s) return null;
    var o = s[3] || {}, v = V(p, k), n = N(p, k), m, lg = S.lg;
    switch (s[0]) {
      case 'p75': return v == null || n == null ? null : v * n / 75;
      case 'pg': return v == null || n == null ? null : v * n;
      case 'n': return N(p, o.of || k);
      case 'sum': return v;
      case 'pct': return v == null || n == null ? null : frac(k, v) * n;
      case 'share': n = o.nof ? N(p, o.nof) : total(p, o.of, S); return v == null || n == null ? null : v / 100 * n;
      case 'tr': n = total(p, 'trfreq', S); return v == null || n == null ? null : 2 * v / 100 * n;
      case 'pmin': m = minutes(p); return v == null || m == null ? null : v / 100 * m;
      case 'x': return v == null || n == null ? null : v * n;
      case 'x100': return v == null || n == null ? null : v * n / 100;
      case 'pts': return v == null || n == null ? null : 2 * frac(k, v) * n;
      case 'over': return v == null || n == null || lg[k] == null ? null : o.w * (v - lg[k]) * n;
      case 'r48': m = minutes(p); return v == null || m == null ? null : v * m / 48;
      case 'p100': n = poss(p); return v == null || n == null ? null : v * n / 100;
      case 'save100': n = poss(p); return v == null || n == null ? null : -v * n / 100;
      case 'save': return v == null || n == null ? null : -v / 100 * n;
      case 'plays': n = N(p, 'ts'); m = total(p, 'tov75', S); return n == null || m == null ? null : n + m;
      case 'ato': n = total(p, 'ast75', S); m = total(p, 'tov75', S); return n == null || m == null ? null : n - m;
    }
    return null;
  }

  /* The share of his season this stat's table covers: 1 for the box score. */
  function cover(p, k) {
    if (OPEN3[k]) {      // the closest-defender table: the threes it holds, of the threes he took (a handful says nothing)
      var took = N(p, 'tp3') || 0, has = (N(p, k) || 0) + OPEN3[k].reduce(function (s, x) { return s + (N(p, x) || 0); }, 0);
      return took < 40 || !has ? 1 : Math.min(1, has / took);
    }
    var b = COVER[k] || k, kind = STATS[b][0], n = N(p, b), all = kind === 'pg' ? games(p) : poss(p);
    return (kind !== 'p75' && kind !== 'pg') || !n || !all ? 1 : Math.min(1, n / all);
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

  /* ---- The season under way, with his last three counted in -------------------------------------------------------
     A few months of shooting say little, so while a season is being played his worth is priced on this season and his
     past ones together. A possession now counts in full; one last season, two and three seasons ago counts model.past.rate
     of it (0.3, 0.12, 0.05). His playing time is what he has played, then a guess at the games left (seasonTime). Both were measured on twenty seasons of box scores
     (contract_value/past.py): what best guessed the rest of each player's season.

     Each stat is pooled before Savant value reads it, so its own luck adjustment sees the bigger sample. A past number
     enters as its distance from the average at his position that season, set on this season's average, so a league that
     shoots more threes doesn't pass for a player who does. */
  var POOLED = ['ts', 'usg', 'ast', 'tov75', 'oreb', 'dreb', 'stl', 'blk', 'tp3r', 'ftr'];
  // his shooting attempts per 100 possessions: what turns a shooting percentage into points
  function tries(p) { var a = V(p, 'pts'), b = V(p, 'ts'); return a == null || !b ? null : a * 100 / 75 / (2 * b); }
  function floorTime(p) {      // minutes on the floor, and his team's without him
    var on = N(p, 'onoffadj') || minutes(p) || 0, s = V(p, 'minshare');
    return on && s ? {on: on, off: Math.max(on / (s / 100) - on, 1)} : null;
  }
  function evidence(p, k) {     // [value, how much of it there is]
    if (k === 'tries' || k === 'bpm') return [k === 'bpm' ? V(p, k) : tries(p), poss(p) || 0];
    if (k !== 'onoffadj') return [V(p, k), N(p, k) || 0];
    var f = floorTime(p);
    return [V(p, k), f ? 1 / (1 / f.on + 1 / f.off) : 0];
  }
  function averages(players, posOf) {      // {position: {stat: its average}}
    var out = {};
    players.forEach(function (p) {
      var o = out[posOf(p)] = out[posOf(p)] || {};
      POOLED.concat(['tries', 'onoffadj', 'bpm']).forEach(function (k) {
        var e = evidence(p, k); if (e[0] == null || !e[1]) return;
        var c = o[k] = o[k] || [0, 0]; c[0] += e[0] * e[1]; c[1] += e[1];
      });
    });
    Object.keys(out).forEach(function (q) { Object.keys(out[q]).forEach(function (k) { out[q][k] = out[q][k][0] / out[q][k][1]; }); });
    return out;
  }
  /* This season's players with their past seasons pooled in: rows Savant value can read, and by player id the share of the
     evidence each season is (`mix`, this one first).
       past   [{season, players}], last season first; one with no players is skipped */
  function withPast(players, past, weights, posOf) {
    var mu = averages(players, posOf), mix = {}, H = past.map(function (h, i) {
      var by = {}; (h.players || []).forEach(function (p) { by[p.id] = p; });
      return {w: weights[i] || 0, by: by, mu: averages(h.players || [], posOf)};
    });
    var rows = players.map(function (p) {
      var pos = posOf(p), old = H.map(function (h) { return {w: h.w, p: h.by[p.id] || null, mu: h.mu[pos] || {}}; }).filter(function (h) { return h.p && h.w; }), got = {}, m = {};
      POOLED.concat(['tries', 'onoffadj', 'bpm']).forEach(function (k) {
        var e = evidence(p, k), n = e[0] == null ? 0 : e[1], s = n * (e[0] || 0), here = (mu[pos] || {})[k];
        old.forEach(function (h) {
          var x = evidence(h.p, k); if (x[0] == null || !x[1] || here == null || h.mu[k] == null) return;
          s += h.w * x[1] * (x[0] - h.mu[k] + here); n += h.w * x[1];
        });
        got[k] = n ? {v: s / n, n: n} : null;
      });
      POOLED.forEach(function (k) { if (got[k]) m[k] = {season: got[k]}; });
      if (got.bpm) m.bpm = {season: got.bpm};
      if (got.tries && got.ts) m.pts = {season: {v: got.tries.v * 2 * got.ts.v * 75 / 100, n: poss(p) || 0}};
      var f = floorTime(p) || {on: 0, off: 0}, on = f.on, off = f.off;
      old.forEach(function (h) { var x = floorTime(h.p); if (x) { on += h.w * x.on; off += h.w * x.off; } });
      if (on) { m.minshare = {season: {v: 100 * on / (on + off), n: on}}; if (got.onoffadj) m.onoffadj = {season: {v: got.onoffadj.v, n: on}}; }
      var a = [poss(p) || 0].concat(H.map(function (h) { return h.by[p.id] ? h.w * (poss(h.by[p.id]) || 0) : 0; })), all = a.reduce(function (x, y) { return x + y; }, 0);
      mix[p.id] = all ? a.map(function (x) { return x / all; }) : null;
      return {id: p.id, name: p.name, pos: p.pos, team: p.team, qualified: p.qualified, m: m};
    });
    return {players: rows, mix: mix};
  }

  /* How good each player is, points per 100 possessions (contract_value/mix.py): what his box scores say (this season and the
     three before it, less each year back), what his lineups did beyond that, and a little for the share of his games he
     started. Each is his distance from the average at his position (every possession counts); one he has none of counts as
     average. `repl` is the 25th percentile of the qualified players at his position, as in Savant value.
       val    SavantValue.season(...) on these players: his position and who qualifies
       court  {id: [box score, lineups beyond it, % started, and the first two again on this season alone]},
              /contract-value/court/<season>.json                                 alone  true to read those last two */
  var PARTS = ['box', 'more', 'starts'];
  function mixed(players, val, court, weights, alone) {
    var sum = {}, out = new Map(), rows = [], W = {box: 1, more: 1, starts: weights.starts};
    players.forEach(function (p) {
      var v = val.get(p.id), n = poss(p); if (!v || !n) return;
      var q = court[p.id] || [], x = {box: q[alone ? 3 : 0], more: q[alone ? 4 : 1], starts: q[2]}, g = sum[v.pos] = sum[v.pos] || {};
      PARTS.forEach(function (k) { if (x[k] == null) return; var c = g[k] = g[k] || [0, 0]; c[0] += n * x[k]; c[1] += n; });
      rows.push({id: p.id, v: v, n: n, x: x});
    });
    var by = {};
    rows.forEach(function (r) {
      var g = sum[r.v.pos], of = {}; r.rate = 0;
      PARTS.forEach(function (k) { of[k] = r.x[k] == null ? 0 : W[k] * (r.x[k] - g[k][0] / g[k][1]); r.rate += of[k]; });
      r.of = of; if (r.v.q) (by[r.v.pos] = by[r.v.pos] || []).push(r.rate);
    });
    Object.keys(by).forEach(function (k) { by[k].sort(function (a, b) { return a - b; }); });
    rows.forEach(function (r) {
      var a = by[r.v.pos] || [0], h = (a.length - 1) * 0.25, i = Math.floor(h), repl = a[i] + (h - i) * (a[Math.min(i + 1, a.length - 1)] - a[i]);
      out.set(r.id, {rate: r.rate, repl: repl, value: (r.rate - repl) * r.n / 100, of: r.of, pos: r.v.pos});
    });
    return out;
  }
  /* A contender's title chance with x points a game added, off the title model's curve (contract_value/title_value.py). */
  function chance(T, x) {
    var C = T.curve, z = Math.max(0, Math.min(C.length - 1, (C.length - 1) / 2 + x / T.step)), i = Math.min(Math.floor(z), C.length - 2);
    return C[i] + (z - i) * (C[i + 1] - C[i]);
  }
  /* What a season is worth (contract_value/title_price.py has the tests). His full season is put on a contender in place of a man any team can have for
     nothing. Part of the price (F.titles) is how much likelier a title gets, so the points of one great player are worth more than the same points spread over three good
     ones, because only five play. The rest is wins, where every point counts the same. One price for every season, a contender's: at it the players of the best teams add up to
     the first apron. A man who missed games gets the share of it he played.
       r      min, games82, how good he is (of): points per 100 over an average player at his position, and what the share of the offense he carries
              puts him further above a man any team can have (load): points a game over a starter's minutes, nothing for a man who carries little
       F      model.free. points: a game an average STARTER is above a man any team can have; under: points per 100 below the average where minutes stop counting
              (in between they count for less and less); titles: how much of the price is title chances; price: what a sure title would cost, a share of the cap */
  var STARTER = 34, EVEN = 2;
  /* What `over` points a game above a man any team can have are worth. The two parts are even EVEN points a game over an average starter. */
  function lifted(T, F, over) {
    if (!(over > 0)) return 0;
    var base = chance(T, -F.points);
    return F.price * (F.titles * (chance(T, over - F.points) - base) + (1 - F.titles) * over * (chance(T, EVEN) - base) / (F.points + EVEN));
  }
  /* Points a game above that man, for one who is `per` points per 100 over the average in this many minutes a game. */
  function above(F, per, minutes, load) {
    return minutes / STARTER * (per * STARTER / 48 + F.points * Math.max(0, Math.min(1, 1 + per / F.under)) + (load || 0));
  }
  function priced(rows, floor, T, F) {
    // d: this much better or worse, per 100. A few games are never stretched past what FULL_LEAST of them would be
    var at = function (r, d) {
      if (!(r.min > 0)) return 0;
      var n = Math.max(r.games82, FULL_LEAST);
      return Math.max(floor, r.games82 > 0 ? lifted(T, F, above(F, r.of ? good(r) + d : 0, r.min / n, r.load)) * n / 82 : 0);
    };
    return {k: F.price, worth: rows.map(function (r) { return at(r, 0); }), moved: function (j, d) { return at(rows[j], d); }};
  }
  /* The points a game over an average player that make a full season of STARTER minutes worth this share of the cap. null past what anyone could be. */
  function needs(F, T, share) {
    var lo = -F.under * STARTER / 48, hi = T.step * (T.curve.length - 1) / 2, worth = function (x) { return lifted(T, F, above(F, x * 48 / STARTER, STARTER)); };
    if (worth(hi) < share) return null;
    for (var i = 0; i < 60; i++) { var m = (lo + hi) / 2; if (worth(m) < share) lo = m; else hi = m; }
    return hi;
  }
  /* Worth over a full season: every man on all 82 games at the level and minutes he plays, at the same price. So
     it compares players with the missed games taken out, and it is never under his worth (but for a man traded into more than 82 games). Fewer than
     FULL_LEAST games (on an 82-game footing) are never stretched further than that many are. null when he has not played;
     `fullLow` when he has played under a quarter of his team's games: shown with a warning, never ranked. */
  var FULL_LEAST = 20.5;
  function fullSeason(rows, floor, T, F) {
    var all = rows.map(function (r) { var k = r.games82 > 0 ? 82 / Math.max(r.games82, FULL_LEAST) : 0; return {pay: r.pay, min: r.min * k, games82: k ? 82 : 0, of: r.of, load: r.load}; }), a = priced(all, floor, T, F);
    rows.forEach(function (r, i) { r.full = all[i].min > 0 ? a.worth[i] : null; r.fullLow = r.full != null && r.gp < 0.25 * r.g; });
  }
  /* Injuries off (Adam, Dec 24, 2026: "what would Jalen Williams be if not for the injury?"): what this season would be worth if nobody had lost
     a game hurt. Everyone is on all 82, at how good he is now, for the minutes a game he had been getting (F.players[id].well.n), at the
     same price. A man who has not played this season is taken at next season's (`next`). {by: {id: share of the cap}, next: {id: true}}
     null when there is no forecast to read those minutes from. Later seasons are F.players[id].well.w. */
  function healthy(S, F) {
    if (!S.live || !S.titles || !F || !F.players || F.season !== S.season) return null;
    if (S._well && S._well.F === F) return S._well;
    var of = function (r) { return F.players[r.id] && F.players[r.id].well; }, by = {}, next = {};
    var a = priced(S.all.map(function (r) {
      var q = of(r), m = r.games82 > 0 ? Math.max(r.min / r.games82, q ? q.n : 0) : 0;
      return {pay: r.pay, min: 82 * m, games82: m ? 82 : 0, of: r.of, load: r.load};
    }), S.floor, S.curve, S.market);
    S.all.forEach(function (r, i) { var q = of(r); if (r.games82 > 0) by[r.id] = a.worth[i]; else if (q) { by[r.id] = q.w[0]; next[r.id] = true; } });
    return (S._well = {F: F, by: by, next: next, price: a.k});
  }
  /* Price a season: worth, the same by wins (`wins`: every point at one price P, the price of a minute balancing the league), how far the
     one number set by hand could move it (lo, hi) and the second opinion (worthVorp: VORP in place of how good he is) for every salary. */
  function appraise(rows, P, model) {
    var F = model.free, T = model.titles, floor = model.floor, b = priced(rows, floor, T, F), w = balance(rows, P.price, floor);
    var ends = [F.lo, F.hi].map(function (x) { return priced(rows, floor, T, Object.assign({}, F, {points: x})).worth; });
    var out = rows.map(function (r, i) {
      var z = [b.worth[i], ends[0][i], ends[1][i]];
      return {worth: b.worth[i], wins: r.min > 0 ? Math.max(floor, w.c * r.min + P.price * r.val) : 0, lo: Math.min.apply(null, z), hi: Math.max.apply(null, z)};
    });
    if (rows.some(function (r) { return r.valVorp != null; })) {
      var bv = priced(rows.map(function (r) {
        return {pay: r.pay, min: r.min, games82: r.games82, load: r.load, of: r.of && r.valVorp != null && r.per ? {box: good(r) + (r.valVorp - r.val) / r.per, more: 0, starts: 0} : r.of};
      }), floor, T, F);
      out.forEach(function (o, i) { o.worthVorp = bv.worth[i]; });
    }
    return {b: b, c: w.c, out: out};
  }
  function good(r) { return PARTS.reduce(function (t, k) { return t + r.of[k]; }, 0); }
  /* Eight in ten men are within this of their rating a season later, points per 100 (company_check.py off()). */
  function swing(model) { return 1.2815515655446 * model.mix.off; }
  /* How good he is, a game: the points his team gains in a game he plays, over an average player at his position in the same minutes.
     lo and hi hold eight in ten. */
  function level(model, r) {
    if (!r.of || !(r.games82 > 0)) return null;
    var g = good(r), k = r.min / r.games82 / 48, w = swing(model);
    return {game: g * k, per100: g, minutes: 48 * k, lo: (g - w) * k, hi: (g + w) * k};
  }
  /* Championship value: how much likelier a contender would be to win the title with him in an average player's place
     (contract_value/title_value.py). His rating over the minutes he would play in a playoff game is points a game;
     the model's curve is a contender's title chance with that many points added. null when he has not played.
       odds   the change in title chance, a share (0.16 is 16 points)     points  what he adds a playoff game     minutes  he would play in one
       lo, hi the same if he is really as far off his rating as one man in ten is, each way */
  function title(model, r) {
    var T = model.titles; if (!T || !r.of || !(r.games82 > 0)) return null;
    var share = Math.min(1, r.games82 / 82), b = T.minutes, base = chance(T, 0);
    var at = function (g) {
      var mins = Math.max(0, Math.min(T.most, b[0] + b[1] * share + b[2] * share * r.min / r.games82 + b[3] * Math.max(-T.hold, Math.min(T.hold, g))));
      return {odds: chance(T, g * mins / 48) - base, points: g * mins / 48, minutes: mins, good: g, base: base};
    };
    var o = at(good(r)), w = swing(model); o.lo = at(o.good - w).odds; o.hi = at(o.good + w).odds;
    return o;
  }
  /* What he adds to HIS OWN team's title chance, this season, from tonight (contract_value/own_title.py). H is
     /contract-value/own.json: each team's odds as things stand, and again with so many points a game taken away. Taken away is
     what a team has lost when a man like him sat, over the minutes he plays. Championship value (title, above) is the same
     player on a contender instead. Sets r.home on every row, once: null with no games on his team's books,
     and while his team's chance doesn't count him yet (H.new: just traded, B623).
     A team's best man has a line of his own (first): in the playoffs he counts for more than his points, and the next man is no match.
       now, without  the team's chance as things stand, and with him out for the rest of it     odds  the difference
       lo, hi        the same at the ends of his likely range      back  the day he is due, when he is out now
       gone          out for the season: nothing of the chance is his */
  var CITY = {ATL: 'Atlanta', BKN: 'Brooklyn', BOS: 'Boston', CHA: 'Charlotte', CHI: 'Chicago', CLE: 'Cleveland', DAL: 'Dallas', DEN: 'Denver', DET: 'Detroit', GSW: 'Golden State', HOU: 'Houston', IND: 'Indiana', LAC: 'the Clippers', LAL: 'the Lakers', MEM: 'Memphis',
    MIA: 'Miami', MIL: 'Milwaukee', MIN: 'Minnesota', NOP: 'New Orleans', NYK: 'New York', OKC: 'Oklahoma City', ORL: 'Orlando', PHI: 'Philadelphia', PHX: 'Phoenix', POR: 'Portland', SAC: 'Sacramento', SAS: 'San Antonio', TOR: 'Toronto', UTA: 'Utah', WAS: 'Washington'};
  function justJoined(H, r) { return !!(H && H.new && r.p && r.p.team && H.new[r.id] === r.p.team); }
  function homeTitles(S, H) {
    if (S._home && S._home.H === H) return S._home;
    var by = {}, list = [], ok = H && H.teams && H.season === S.season;
    S.all.forEach(function (r) {
      var T = ok && r.level && r.p && H.teams[r.p.team], back = T && H.back[r.id], gone = back === null, mine = T && T.first && T.first.id === String(r.id), C = T && (mine ? T.first : T).without[back || ''];
      r.home = null; if (!T || (!gone && !C) || justJoined(H, r)) return;
      var left = function (game) {
        var x = Math.max(0, Math.min(C.length - 1, (H.game * game + H.minutes * r.level.minutes / 48 - H.from) / H.step)), i = Math.min(Math.floor(x), C.length - 2);
        return C[i] + (x - i) * (C[i + 1] - C[i]);
      };
      var o = r.home = {team: r.p.team, now: T.odds, gone: gone, back: back || null, without: gone ? T.odds : left(r.level.game), odds: 0, lo: 0, hi: 0};
      if (!gone) { o.odds = o.now - o.without; o.lo = o.now - left(r.level.lo); o.hi = o.now - left(r.level.hi); }
      by[r.id] = o; if (!gone && r.level.rank) list.push(r);
    });
    placed(list, function (r) { return r.home; }, 'odds');
    return (S._home = {H: H, by: by, n: list.length});
  }
  /* The betting markets' chance of the title for a team, to stand beside ours. titleNow is the only thing worked out from it. M is
     /contract-value/market.json (contract_value/market.py), now a time in ms. Null when it is another season's, or three days old. */
  function marketOdds(M, team, season, now) {
    var day = M && M.teams && M.season === season && Date.parse(M.day + 'T00:00:00Z'), v = day ? M.teams[team] : null;
    return v == null || !(now - day < 4 * 864e5) ? null : {odds: v, day: M.day, books: M.books, source: M.source, url: M.url};
  }
  /* The title chance to show for a team: halfway between ours (homeTitles' `now`) and the markets', or ours alone with no market number to
     trust. Half is set, not fitted (Adam, Dec 28, 2026, on 20% for Boston: "it seems pretty bold"). On the 17 champions since 2009-10 it did as
     well as ours. For showing only: what a player adds, his worth and every grade read ours. GM Savant shows the same number. */
  function titleNow(ours, M, team, season, now) {
    var market = marketOdds(M, team, season, now);
    return {odds: market ? (ours + market.odds) / 2 : ours, ours: ours, market: market};
  }
  /* Rank these rows' `of(row)[key]`, most first; a tie is a tie. */
  function placed(rows, of, key) {
    var a = rows.map(of).sort(function (x, y) { return y[key] - x[key]; });
    a.forEach(function (o, i) { o.rank = i && Math.abs(a[i - 1][key] - o[key]) < 1e-9 ? a[i - 1].rank : i + 1; o.of = a.length; });
  }
  function spreadOf(a) { var m = a.reduce(function (x, y) { return x + y; }, 0) / a.length; return Math.sqrt(a.reduce(function (x, y) { return x + (y - m) * (y - m); }, 0) / a.length); }

  /* Everything about one season.
       players  the season's rows (DATA.data[season].players)     sal   /contracts/s/<season>.json
       model    /contract-value/model.json                        live  true while the season is being played
       value    SavantValue.season(...), or null: no worth then, per-$1M only
       court    /contract-value/court/<season>.json: with none, no worth
       past     for a season under way: {seasons: [{season, players}] (last season first), value: rows -> SavantValue.season(rows), posOf}
     How good he is always counts the seasons before; `alone` keeps what this season says by itself. While the season is under
     way his minutes and games count them too. Once every game is played, those are what they were. */
  function season(opt) {
    var s = opt.season, sal = opt.sal, model = opt.model, live = !!opt.live, cap = sal.cap;
    // finished seasons are 82 games but for the short ones; 2019-20 stopped with teams anywhere from 63 to 75 games in
    var byId = {}, uneven = (model.uneven || []).indexOf(s) >= 0, tg = live || uneven ? teamGames(opt.players) : null, full = (model.games || {})[s] || 82;
    opt.players.forEach(function (p) { byId[p.id] = p; });
    var value = opt.value && opt.court && model.mix && model.titles ? mixed(opt.players, opt.value, opt.court, model.mix.weights, true) : null;
    var P = model.seasons[s] || null, rows = [], R = {};
    Object.keys(sal.players).forEach(function (id) {
      var dollars = sal.players[id][0], p = byId[id] || null;
      if (!(dollars > 0)) return;
      var g = tg ? (p && tg[p.team]) || tg._ || full : full, v = p && value ? value.get(p.id) : null;
      var k = 82 / g, gp = p ? games(p) || 0 : 0, r = {id: String(id), p: p, dollars: dollars, pay: dollars / cap, g: g, gp: gp,
        // paid so far: a season under way has paid the part of the salary its games stand for
        paid: dollars * (live ? Math.min(1, g / 82) : 1),
        min: p ? (minutes(p) || 0) * k : 0, val: v && P ? v.value * P.era * k : 0, raw: v ? v.value : null, of: v ? v.of : null, load: v ? model.free.load * ((opt.court[p.id] || [])[5] || 0) : 0, per: v && P ? (poss(p) || 0) / 100 * P.era * k : 0, vorp: p ? V(p, 'vorp') : null, games82: gp * k};
      rows.push(r); R[r.id] = r;
    });
    var pool = rows.filter(function (r) { return r.pay >= model.floor; });
    var out = {season: s, cap: cap, live: live, rows: R, all: rows, pool: pool, ranks: pool.length >= MIN_POOL, price: P, floor: model.floor, games: full, lg: {}, players: opt.players,
      through: live ? tg._ : null, _t: {}, _d: {}, _h: {}, _peers: {}};
    var each = live ? Object.keys(tg).filter(function (x) { return x !== '_'; }).map(function (x) { return tg[x]; }) : [];
    out.live = live && !(each.length && Math.min.apply(null, each) >= full);      // every game played: a finished season, whatever file it sits in
    out.early = live && (each.length < 30 || Math.min.apply(null, each) < MIN_GAMES);
    ['ts', 'efg'].forEach(function (k) { out.lg[k] = leagueRate(opt.players, k); });
    if (P && value && out.ranks && !out.early) {
      // the second opinion: VORP, spread the way the rating is, at the same price
      var have = opt.players.filter(function (p) { return V(p, 'vorp') != null && value.get(p.id); });
      var k = have.length ? spreadOf(have.map(function (p) { return value.get(p.id).value; })) / spreadOf(have.map(function (p) { return V(p, 'vorp'); })) : null;
      if (k) rows.forEach(function (r) { if (r.vorp != null) r.valVorp = r.vorp * k * P.era * 82 / r.g; });
      var a = appraise(rows, P, model), past = out.live && opt.past && model.past;
      rows.forEach(function (r, i) { r.alone = {worth: a.out[i].worth, worthVorp: a.out[i].worthVorp, min: r.min, val: r.val}; });
      if (past) {
        countPast(out, rows, opt, model, P);
        out.past = opt.past.seasons.map(function (h) { return h.season; });
      } else {
        // his minutes were what they were; how good he is still counts the seasons before
        var whole = mixed(opt.players, opt.value, opt.court, model.mix.weights), was = function (m) { return spreadOf(have.map(function (p) { return m.get(p.id).value; })); }, more = have.length ? was(whole) / was(value) : 1;
        rows.forEach(function (r) {
          var v = r.p && whole.get(r.p.id); if (v) { r.val = (v.rate - v.repl) * r.per; r.of = v.of; r.raw = v.value; }
          if (r.valVorp != null) r.valVorp *= more;
        });
      }
      a = appraise(rows, P, model);
      rows.forEach(function (r, i) { var o = a.out[i]; r.worth = o.worth; r.wins = o.wins; r.lo = o.lo; r.hi = o.hi; if (o.worthVorp != null) r.worthVorp = o.worthVorp; });
      out.minute = a.c; out.titles = {price: a.b.k, free: model.free.points}; out.market = model.free; out.curve = model.titles;
      fullSeason(rows, model.floor, model.titles, model.free);
      rows.forEach(function (r, i) {
        r.title = title(model, r); r.level = level(model, r);
        if (r.of && r.per) { var w = swing(model); r.likely = [a.b.moved(i, -w), a.b.moved(i, w)]; }
      });
      placed(rows.filter(function (r) { return r.title; }), function (r) { return r.title; }, 'odds');
      placed(rows.filter(function (r) { return r.level && r.min >= LEVEL_MIN; }), function (r) { return r.level; }, 'game');
      // the same gap is the same rank (two men on one salary, both worth the floor)
      var gap = function (r) { return Math.round((r.worth - r.pay) * 1e9); }, was = null;
      pool.slice().sort(function (x, y) { return gap(y) - gap(x); }).forEach(function (r, i) { r.rank = was && gap(was) === gap(r) ? was.rank : i + 1; was = r; });
    }
    return out;
  }
  /* His season as it should look when it is over, on 82 games: the games he has played as they were, then the ones left. He plays a
     share of those read from how much of this season he has played, how far along it is, and his age past 30, never from last season's injuries; his
     minutes a game move from last season's to this one's, `hold` games of it counting as much as all of last season (past.py). */
  function seasonTime(p, gp, g, min, full, last, per, past) {
    var now = Math.min(1, gp / g), part = Math.min(1, g / full), had = last ? Math.min(1, (games(last) || 0) * per / 82) : 0, was = had && minutes(last) || 0, B = past.rest, mpg = min / gp, seen = 82 * part * now;
    if (!was) had = 0;
    var x = [1, now, part, now * part, Math.max((p.age == null ? 27 : p.age) - 30, 0)], go = 0;
    x.forEach(function (v, i) { go += v * B[i]; });
    go = Math.max(0, Math.min(1, go));
    var then = had ? was / games(last) + seen / (seen + past.hold) * (mpg - was / games(last)) : mpg;
    return {games: 82 * (part * now + (1 - part) * go), min: 82 * (part * now * mpg + (1 - part) * go * then), left: 82 * (1 - part) * go};
  }
  /* Set each played man's minutes, points and VORP to what this season and his past ones say together. */
  function countPast(S, rows, opt, model, P) {
    var past = opt.past, posOf = past.posOf || function (p) { return p.pos; }, W = model.past.rate, full = (model.games || {})[S.season] || 82;
    var B = withPast(S.players, past.seasons, W, posOf), val = mixed(B.players, past.value(B.players), opt.court, model.mix.weights);
    var H = past.seasons.map(function (h) { var by = {}; (h.players || []).forEach(function (p) { by[p.id] = p; }); return {by: by, per: 82 / ((model.games || {})[h.season] || 82)}; });
    var A = [], Z = [];
    rows.forEach(function (r) {
      var v = r.p && r.gp ? val.get(r.p.id) : null, now = r.p ? minutes(r.p) : null;
      if (!v || !now) return;
      var one = r.vorp, m1 = now, t = seasonTime(r.p, r.gp, r.g, now, full, H[0] && H[0].by[r.id], H[0] && H[0].per, model.past);
      H.forEach(function (h, i) {
        var q = h.by[r.id]; if (!q) return;
        if (one != null && V(q, 'vorp') != null) { one += W[i] * V(q, 'vorp'); m1 += W[i] * (minutes(q) || 0); }
      });
      r.min = t.min; r.games82 = t.games; r.mix = B.mix[r.p.id]; r.of = v.of; r.per = (poss(r.p) || 0) / now * r.min / 100 * P.era;
      r.val = (v.rate - v.repl) * r.per;
      r.valVorp = one == null ? null : one / m1 * r.min;
      if (r.valVorp != null) { A.push(r.val); Z.push(r.valVorp); }
    });
    var k = A.length ? spreadOf(A) / spreadOf(Z) : 0;
    rows.forEach(function (r) { if (r.mix && r.valVorp != null) r.valVorp *= k; });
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
        var t = r.p && r.gp ? total(r.p, k, S) : 0, c = r.p && r.gp ? cover(r.p, k) : 1, pay = r.paid * c / 1e6;
        if (c < MIN_COVER) t = null;
        if (r.p && r.gp && t != null) out.any = true;
        out.by[r.id] = {total: t, per: t == null ? null : t / pay, order: order(t == null || t >= 0 ? t : t / c, pay), cover: c};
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
    return {total: me.total, per: me.per, cover: me.cover, rough: rough(S, k, S.rows[id].p, me.total), each: me.per > 0 ? 1e6 / me.per : null,
      peer: S.ranks ? pctOf(me.order, peers(S, id).map(get)) : null,
      league: S.ranks ? pctOf(me.order, S.pool.filter(function (r) { return r.id !== id; }).map(get)) : null};
  }

  /* The stat as the card shows it, against what players paid like him give: the middle one of them, and his percentile.
     The pool is the 40 closest salaries among qualified players with the stat, or all of them for `league`. */
  function statFor(S, m, id, league) {
    var me = S.rows[id], v = me && me.p ? V(me.p, m.key) : null;
    if (v == null || !S.ranks) return v == null ? null : {v: v, usual: null, peer: null, n: 0};
    var d = function (r) { return Math.abs(Math.log(r.pay / me.pay)); };
    var o = S.pool.filter(function (r) { return r !== me && r.p && r.p.qualified && V(r.p, m.key) != null; }).sort(function (a, b) { return d(a) - d(b); });
    var all = o;
    if (o.length > PEERS) { var edge = d(o[PEERS - 1]) + 1e-9; o = o.filter(function (r) { return d(r) <= edge; }); }
    var vals = o.map(function (r) { return V(r.p, m.key); }), p = pctOf(v, league ? all.map(function (r) { return V(r.p, m.key); }) : vals);
    return {v: v, usual: vals.length >= MIN_RANK ? median(vals) : null, peer: p == null ? null : m.lower ? 100 - p : p, n: vals.length};
  }

  /* What a worth is made of, as shares of the cap: an average player at his position in the same minutes, what each part of his rating
     adds or takes off at one price a point, then the share of the offense he carries (`load`) at that price and what his minutes lose for being under
     the average (`less`), then `titles`: what pricing half of it by championships instead of wins adds or takes off. They add up to his worth, unless it sits
     on the minimum (`floor`: then they add to less, and titles is null for a man no better than one any team can have). */
  function madeOf(S, r) {
    if (r.worth == null || !r.of || !(r.min > 0)) return null;
    var F = S.market, T = S.curve, n = Math.max(r.games82, FULL_LEAST), m = r.min / n, per = good(r), slope = (chance(T, EVEN) - chance(T, -F.points)) / (F.points + EVEN), over = above(F, per, m, r.load);
    var one = F.price * slope * n / 82, of = function (x) { return x * m / 48 * one; }, whole = F.points * m / STARTER * one, floor = r.worth <= S.floor + 1e-9;
    return {average: whole, parts: PARTS.map(function (k) { return {k: k, v: of(r.of[k])}; }).concat({k: 'load', v: (r.load || 0) * m / STARTER * one}, {k: 'less', v: whole * (Math.max(0, Math.min(1, 1 + per / F.under)) - 1)}),
      floor: floor, titles: over > 0 ? lifted(T, F, over) * n / 82 - over * one : null};
  }
  /* How far worth usually lands from the next contract a player signs, at his level of worth: the validation's own misses
     (contract_value/validate.py), read between its points. Bigger for better players. */
  function usualMiss(w, model, live) {      // `live`: a worth in the middle of a season, which misses by a little more
    var a = live && model.past ? model.past.misses : model.misses, i = 1;
    if (w <= a[0][0]) return a[0][1];
    while (i < a.length && a[i][0] < w) i++;
    if (i >= a.length) return a[a.length - 1][1];
    return a[i - 1][1] + (a[i][1] - a[i - 1][1]) * (w - a[i - 1][0]) / (a[i][0] - a[i - 1][0]);
  }
  /* How to read a worth: 'apart' when the two methods are more than 5% of the cap from each other, or on different sides
     of his pay and at least one of them by more than the usual miss; 'even' when the gap to his pay is inside the usual miss; else 'gap'. */
  function reading(r, model, live) {
    if (r.worth == null) return null;
    var side = function (w) { var m = usualMiss(w, model, live), x = w - r.pay; return x > m ? 1 : x < -m ? -1 : 0; };
    var v = r.worthVorp == null ? r.worth : r.worthVorp;
    var across = (r.worth - r.pay) * (v - r.pay) < 0 && (side(r.worth) || side(v));
    return Math.abs(r.worth - v) > 0.05 || across ? 'apart' : side(r.worth) ? 'gap' : 'even';
  }

  /* 'rookie', 'minimum' or '': the deals whose pay the league sets. A finished season is on file (contract_value/build.py).
     In the season under way it is read from his contract's `type` and the first season he played. */
  function kindOf(model, s, id, type, oldest) {
    var k = model.kinds[s], n = +id;
    if (k) return k.r.indexOf(n) >= 0 ? 'rookie' : k.m.indexOf(n) >= 0 ? 'minimum' : '';
    if (type === 'minimum') return 'minimum';
    if (type !== 'rookie_scale' && type !== 'extension') return '';
    /* A rookie deal runs four years: he is on one if he was last season and this is not the fifth (an extension can be
       signed a year before it starts, and the contract file names it early), or if this is his first. */
    var on = Object.keys(model.kinds).filter(function (q) { return model.kinds[q].r.indexOf(n) >= 0; });
    if (on.length) return on.length <= 3 && on.indexOf(model.last_finished) >= 0 ? 'rookie' : '';
    return type === 'rookie_scale' && oldest >= model.last_finished ? 'rookie' : '';
  }

  /* A new deal of `years` seasons, from next season on: what he would be worth a year, as a share of the cap, and how far
     such forecasts have missed: 1 in 10 landed under `lo`, 1 in 10 over `hi` (contract_value/forecast.py works out the
     seasons, forecast_fit.py the misses). null when he has no forecast. `dollars`, `from` and `to` are the same in money, a year:
     every season at the cap it will be played under (F.caps), so they grow the way real contracts do. */
  /* Low sample: less than half of his forecast is his own play, the rest being the average at his position. */
  var OWN = 50;
  function thin(F, id) { var p = F && F.players && F.players[id]; return !!p && p.own < OWN; }
  function newDeal(F, id, years, well) {
    var p = F && F.players && F.players[id];
    if (!p) return null;
    if (well) p = {w: p.well.w, m: p.well.m, 'if': {}, own: p.own, well: true};
    var mean = function (a) { return a.slice(0, years).reduce(function (t, v) { return t + v; }, 0) / years; };
    var w = mean(p.w), a = F.range[years], n = a.length - 1, i = 1, at = function (k) {
      if (w <= a[0][0]) return a[0][k];
      if (w >= a[n][0]) return a[n][k] * w / a[n][0];      // better than any of them: the same miss, in proportion
      return a[i - 1][k] + (a[i][k] - a[i - 1][k]) * (w - a[i - 1][0]) / (a[i][0] - a[i - 1][0]);
    };
    while (i < n && a[i][0] < w) i++;
    var by = {};
    Object.keys(p['if']).forEach(function (k) { by[k] = mean(p['if'][k]); });
    var lo = Math.min(at(1), w), hi = Math.max(at(2), w), d = dollarsOf(F, p.w, years), byD = {};
    Object.keys(p['if']).forEach(function (k) { byD[k] = dollarsOf(F, p['if'][k], years); });
    return {worth: w, lo: lo, hi: hi, dollars: d, from: d * lo / w, to: d * hi / w, by: by, byDollars: byD, miss: d * years * between(a, w, 4) / w, player: p};
  }
  /* One season, `ahead` of this one (1 to 5), forecast at `w`: eight in ten men forecast like that were worth between lo and hi, as shares of the cap. */
  function likely(F, w, ahead) { var a = F.each && F.each[ahead]; return a ? {lo: Math.min(between(a, w, 1), w), hi: Math.max(between(a, w, 2), w)} : null; }
  // shares of the cap, season by season, as dollars a year
  function dollarsOf(F, shares, years) { var t = 0, i; for (i = 0; i < years; i++) t += shares[i] * F.caps[i]; return t / years; }
  // a table's column k at x, read between its rows; past the last one, in proportion
  function between(a, x, k) {
    var i = 1, n = a.length - 1;
    if (x <= a[0][0]) return a[0][k];
    if (x >= a[n][0]) return a[n][k] * x / a[n][0];
    while (a[i][0] < x) i++;
    return a[i - 1][k] + (a[i][k] - a[i - 1][k]) * (x - a[i - 1][0]) / (a[i][0] - a[i - 1][0]);
  }

  // ---- the whole contract: every season left on it, an extension that has not started included
  function bell(z) { return Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI); }
  function under(z) {          // the share of a normal curve below z (the complementary error function, to about 1 part in 10 million)
    var x = Math.abs(z) / Math.SQRT2, t = 1 / (1 + 0.5 * x);
    var e = t * Math.exp(-x * x - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))));
    return z > 0 ? 1 - e / 2 : e / 2;
  }
  // the average of x, counted only when it is above zero, when x is known give or take `sd`
  function upside(x, sd) { return sd > 0 ? x * under(x / sd) + sd * bell(x / sd) : Math.max(x, 0); }
  /* How far his forecast for a season moves in `ahead` seasons of news (F.news), as a share of the cap. The square of it grows evenly
     between the seasons measured, from nothing today; past the last one it stays there. */
  function spread(F, w, ahead) {
    var at = function (h) { return h ? between(F.news[h], w, 1) : 0; }, top = Object.keys(F.news).length, h = Math.min(ahead, top), i = Math.floor(h), a = at(i), b = i < top ? at(i + 1) : a;
    return Math.sqrt(a * a + (h - i) * (b * b - a * a));
  }
  /* Everything left on his contract from today on, the rest of this season first, to the team that holds it. S: season(...) for the season under way;
     F: forecast.json. null when this season has no price for him; `none` when a later season has no forecast.
     Salaries and the cap rise together, so every season is read as a share of its own cap (Adam: "it should be how they move in percent
     with the cap") and put back in this season's dollars: 35% of any season's cap is the same money here.
       years   {season, cap, salary, pay, worth, rest, lo, hi, who, owed, counts, stays, ext}: `salary` is what the contract says, in that season's dollars,
               and `cap` is that season's cap. `rest`, on this season: the share of it his team has still to play, and only that much of its pay is in `pay`. Its
               `worth` is for the games he should still play. Games gone by and money paid are the same whoever holds him tomorrow. Everything else is in this season's dollars. `counts` is what the season adds or takes away. `lo` and `hi` hold eight in ten men forecast like him (not on this season).
               Worth minus pay, except when somebody can end it first:
                 "t" the team's option, or a season it can cancel: it keeps him only if he is worth the money, or owes `owed`
                 "p" his option: he stays only if he would not be worth more elsewhere, so it can only cost the team (at most `owed`, if set)
                 "m" both must agree: nothing
               The choice is made later, on what is known then, so it is priced over how far forecasts move by that summer. `stays`: how likely.
       pay, worth   all the seasons added up       net   what they count for, added up       salary   what the contract says, added up
       owed         what the team pays whatever happens, as the contract says it
       span         the seasons left, this one for its rest           year   what all of this season is worth, the games gone by in it
       now, ext     the same three for the deal he is on and for an extension that has not started
       miss         half of forecasts like it missed the seasons after this one by more than `miss`
     `well`: with injuries off, all of it: healthy() for this season, and what each later one is worth to a man who had not been hurt. `next`: he has
     not played this season, so it is taken at next season's.
     Seasons after this one are for a man who can play: no missed games are forecast for anyone. The rest of this one goes by the games he has been
     missing. */
  function wholeDeal(S, F, id, well) {
    var r = S.rows[id], t = F && F.terms && F.terms[id], p = F && F.players && F.players[id], H = well && healthy(S, F);
    if (!S.live || !r || r.worth == null || !F || !F.terms || (well && !H)) return null;
    var now = H ? H.by[id] : r.worth, later = p && (H ? p.well.w : p.w);
    if (now == null) return null;
    var rows = t ? t.y : [[r.dollars]], n = rows.length, y0 = +S.season.slice(0, 4), left = 1 - F.games / 82, x = t && t.x || 0;
    var rest = Math.max(r.g == null ? left : 1 - r.g / 82, 1e-6), goes = !H && F.gone && F.gone[id] ? 0 : H || !(r.games82 > 0) ? rest : Math.max(r.games82 - r.gp, 0) / r.games82;
    if (n > 1 && !p) return {none: true, n: n};
    var ys = rows.map(function (q, i) {
      var c = i ? F.caps[i - 1] : S.cap, k = S.cap / c, d = i ? q[0] : r.dollars, now_ = i ? 1 : rest, z = i ? likely(F, later[i - 1], i) : null;
      return {lo: z ? z.lo * S.cap : null, hi: z ? z.hi * S.cap : null, season: (y0 + i) + '-' + String((y0 + i + 1) % 100).padStart(2, '0'), cap: c, salary: d, pay: d * k * now_, worth: (i ? later[i - 1] : now * goes) * S.cap, rest: i ? null : rest, who: i && q[1] || '', due: i && q[2] != null ? q[2] : null, owed: i && q[2] != null ? q[2] * k : null, ext: !!x && i >= x};
    });
    for (var i = n - 1, V = 0, was; i >= 0; i--) {
      var y = ys[i], g = y.worth - y.pay + V, sd = y.who && y.who !== 'm' ? spread(F, y.worth / S.cap, i - 1 + left) * S.cap : 0, o = y.owed || 0;
      was = V;
      if (y.who === 't') { V = upside(g + o, sd) - o; y.stays = under((g + o) / sd); }
      else if (y.who === 'p') { V = y.owed == null ? -upside(-g, sd) : upside(g + o, sd) - o - upside(g, sd); y.stays = under(-g / sd); }
      else V = y.who === 'm' ? 0 : g;
      y.counts = V - was;
    }
    var sum = function (k, a) { return a.reduce(function (z, q) { return z + q[k]; }, 0); }, part = function (a) { return {n: a.length, from: a[0].season, to: a[a.length - 1].season, salary: sum('salary', a), pay: sum('pay', a), worth: sum('worth', a), net: sum('counts', a)}; };
    var out = part(ys);
    out.years = ys; out.span = n - 1 + rest; out.year = now * S.cap; out.options = ys.some(function (q) { return q.who; });
    out.owed = ys.reduce(function (z, q) { return z + (q.who ? q.due || 0 : q.salary); }, 0);
    if (x) { out.now = part(ys.slice(0, x)); out.ext = part(ys.slice(x)); }
    if (t && t.unsure) out.unsure = t.unsure;
    if (H && H.next[id]) out.next = true;
    if (n > 1) { var q = newDeal(F, id, n - 1, well); var k = S.cap * (n - 1); out.miss = q.miss / q.dollars * q.worth * S.cap; out.later = {worth: q.worth * k, lo: q.lo * k, hi: q.hi * k}; }
    return out;
  }
  /* What that much money usually gets. Each man's PEERS are the 40 whose pay a season is closest to his (by ratio, as peers() has it, ties at
     the edge included). `usual` is what they give their teams beyond their pay on average, a season, and `gets` what a salary like his is
     usually worth by that; `edge` is how much more than usual he gives, over all of his `span`; `rank` is his place by it. Ranked by dollars alone (until Dec 28, 2026) a man on the minimum could never
     lose more than the minimum, so Tatum, worth what he is paid, came 309th of 433, behind most of the league's benches: "not possible"
     (Adam). by: {id: {pay, worth, net, span?}}, all of them for `span` seasons, or one. Fills in like, usual, gets, edge and rank; returns the ids in order. */
  function against(by, list) {
    var of = list.map(function (id) { var d = by[id], n = d.span || 1; return {id: id, d: d, n: n, at: Math.log(d.pay / n), net: d.net / n, pay: d.pay / n}; });
    var line = of.slice().sort(function (a, b) { return a.at - b.at; });
    line.forEach(function (me, i) {
      var a = i - 1, b = i + 1, near = [], edge = Infinity;
      while (a >= 0 || b < line.length) {      // outward from him, the closer side first
        var l = a >= 0 ? me.at - line[a].at : Infinity, h = b < line.length ? line[b].at - me.at : Infinity, far = Math.min(l, h);
        if (far > edge) break;
        near.push(l <= h ? line[a--] : line[b++]);
        if (near.length === PEERS) edge = far + 1e-9;
      }
      var mean = function (k) { return near.length ? near.reduce(function (t, x) { return t + x[k]; }, 0) / near.length : me[k]; }, pays = near.map(function (x) { return x.pay; }).concat(me.pay);
      me.d.like = {rank: 1 + near.filter(function (x) { return x.net > me.net + 1; }).length, of: near.length + 1, lo: Math.min.apply(null, pays), hi: Math.max.apply(null, pays), ids: near.map(function (x) { return x.id; })};
      me.d.usual = mean('net'); me.d.gets = me.pay + me.d.usual; me.d.edge = (me.net - me.d.usual) * me.n;
    });
    var was = null, out = list.slice().sort(function (a, b) { return by[b].edge - by[a].edge || a - b; });
    out.forEach(function (id, i) { var d = by[id]; d.rank = was && Math.abs(was.edge - d.edge) < 1 ? was.rank : i + 1; was = d; });
    return out;
  }
  /* Every contract in the league, best to worst for what it pays: {by: {id: deal}, list: [ids]}. The pool is every salary of a full season's
     minimum or more this season whose later seasons can all be priced. against() has what `rank`, `edge`, `usual` and `like` are. */
  function wholeDeals(S, F, well) {
    var kept = well ? '_dealsWell' : '_deals';
    if (S[kept] && S[kept].F === F) return S[kept];
    var by = {}, list = [];
    S.pool.forEach(function (r) { var d = wholeDeal(S, F, r.id, well); if (d) { by[r.id] = d; if (!d.none) list.push(r.id); } });
    list = against(by, list);
    return (S[kept] = {F: F, by: by, list: list});
  }

  /* One season of every contract, by itself (Adam, Dec 24, 2026: "shouldn't we just value it like by year, like we do with everyone?"): what the player
     should be worth in it less what it pays, rookies priced like anyone else. ahead: 0 is this season, all 82 games of it for everyone at how they are playing, and
     1 to 5 the ones after it. Money is this season's: each season is a share of its own cap. An option does not change a season's own number (`who` says there is one).
     {season, list: [ids, best to worst for what they pay that season, as against() has it], by: {id: {pay, worth, net, usual, edge, rank, like, lo, hi, who}}}. Out of it: under a quarter of his team's games so far (this
     season), and seasons with no contract or no forecast. `well`: with injuries off. */
  function oneSeason(S, F, ahead, well) {
    var keep = S._each && S._each.F === F ? S._each : S._each = {F: F}, k = ahead + (well ? 'w' : ''), W = wholeDeals(S, F, well), H = well && healthy(S, F), y0 = +S.season.slice(0, 4) + ahead;
    if (keep[k]) return keep[k];
    var by = {}, list = [];
    S.pool.forEach(function (r) {
      var d = W.by[r.id], y = ahead && d && !d.none ? d.years[ahead] : null, v = H ? H.by[r.id] : r.fullLow ? null : r.full;
      if (ahead ? !y : v == null) return;
      var o = ahead ? {pay: y.pay, worth: y.worth, lo: y.lo, hi: y.hi, who: y.who} : {pay: r.pay * S.cap, worth: v * S.cap};
      o.net = o.worth - o.pay; by[r.id] = o; list.push(r.id);
    });
    list = against(by, list);
    return (keep[k] = {season: y0 + '-' + String((y0 + 1) % 100).padStart(2, '0'), by: by, list: list});
  }

  /* The one line at the top of the tab (Adam, Dec 27, 2026: "it should say at the top one verdict"): how far his worth is from his
     pay, a season, as a share of the cap. Within 2% is fair value, close to the model's usual miss; then slightly to 5%, and heavily
     from 10%. The five that give their teams the most for what they pay, and the five that give the least (against()), are said by name.
     With two seasons or more left it is the whole contract. With one, or for a finished season, it is that season over 82 games. */
  var CALL = [0.02, 0.05, 0.1], ENDS = 5;
  var CALLED = {'5': 'Top 5 value contract', '3': 'Heavily underpaid', '2': 'Underpaid', '1': 'Slightly underpaid', '0': 'Fair value', '-1': 'Slightly overpaid', '-2': 'Overpaid', '-3': 'Heavily overpaid', '-5': 'Bottom 5 value contract'};
  function step(gap) {
    var a = Math.abs(gap) + 1e-12, n = a < CALL[0] ? 0 : a < CALL[1] ? 1 : a < CALL[2] ? 2 : 3;
    return n && gap < 0 ? -n : n;
  }
  function call(S, F, id, well, model) {
    var r = S.rows[id], F_ = S.live ? F : null, W = S.live && F && F.terms ? wholeDeals(S, F, well) : null, d = W && W.by[id], o;
    if (!r || r.worth == null) return null;
    if (d && !d.none && d.n > 1) {
      var gap = (d.worth - d.pay) / d.span / S.cap;
      o = {whole: true, to: d.to, seasons: d.n, pay: d.pay / d.span, worth: d.worth / d.span, close: Math.abs(d.worth - d.pay) < d.miss};
      // when who can leave turns the whole thing around, it is neither
      o.turned = gap * d.net < 0; o.step = o.turned ? 0 : step(gap);
      if (!r.fullLow && r.full != null) o.now = step(r.full - r.pay);
    } else {
      var H = well && S.live && F ? healthy(S, F) : null, v = H ? H.by[id] : r.fullLow ? null : r.full;
      if (v == null) return {early: true};
      o = {whole: false, pay: r.pay * S.cap, worth: v * S.cap, step: step(v - r.pay), close: !!model && Math.abs(v - r.pay) < usualMiss(v, model, S.live)};
    }
    // his place: every contract, or for a finished season everyone's season
    var Y = S.live ? null : oneSeason(S, F_, 0), of = W ? W.list.length : Y ? Y.list.length : 0, q = W ? d && !d.none && d : Y && Y.by[id];
    if (q && q.rank) { o.rank = q.rank; o.of = of; if (of >= 10 * ENDS) { if (q.rank <= ENDS && o.step > 0) o.end = 5; if (q.rank > of - ENDS && o.step < 0) o.end = -5; } }
    o.close = o.close && !!o.step && !o.end; o.label = CALLED[o.end || o.step]; o.size = CALLED[o.step];
    return o;
  }

  var api = {CALL: CALL, CALLED: CALLED, step: step, call: call, STATS: STATS, PARTS: PARTS, newDeal: newDeal, likely: likely, OWN: OWN, thin: thin, wholeDeal: wholeDeal, wholeDeals: wholeDeals, oneSeason: oneSeason, NONE_IF: NONE_IF, SIGNED: SIGNED, WHY: WHY, PEERS: PEERS, MIN_POOL: MIN_POOL, spec: spec, counts: counts, total: total, season: season, peers: peers, perMillion: perMillion,
    marketOdds: marketOdds, justJoined: justJoined, titleNow: titleNow, statPer: statPer, rough: rough, kindOf: kindOf, statFor: statFor, reading: reading, usualMiss: usualMiss, madeOf: madeOf, mixed: mixed, fullSeason: fullSeason, healthy: healthy, priced: priced, chance: chance, needs: needs, STARTER: STARTER, title: title, homeTitles: homeTitles, CITY: CITY, level: level, LEVEL_MIN: LEVEL_MIN, swing: swing, withPast: withPast, seasonTime: seasonTime, cover: cover, tracked: tracked, driveRatio: driveRatio, SHORT: SHORT, MIN_GAMES: MIN_GAMES, median: median, pctOf: pctOf, order: order, teamGames: teamGames};
  root.SavantPaid = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
