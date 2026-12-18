// WCE Lab rolling charts: windows over a player's games, worked out in the browser from the
// compact per-game files scripts/lib/lab-games.mjs writes. Pure functions, no React, so
// tools/lab/check.mjs can test them against a second, plain implementation.
//
// A window always holds whole games, ending at one game and reaching back:
//   g     his last N games
//   fga   the fewest recent games that hold his last N shot attempts (field-goal attempts)
//   min   the fewest recent games that hold his last N minutes
//   days  every game he played in the last N days, counting the day of the game
// A window is "full" once it reaches its size; only full windows are drawn.
//
// Window values are totals over the window, never averages of game averages: true shooting is
// sum of points / (2 x (sum of FGA + 0.44 x sum of FTA)), points a game is sum of points / games,
// per 36 is sum x 36 / sum of minutes.

import { loadJson, miss } from './engine.js'

export const ROLL_SPORTS = ['nba']
export const loadRollIndex = (sport) => loadJson(`/lab-data/${sport}/roll/index.json`)
export const loadRollSeason = (sport, season) => loadJson(`/lab-data/${sport}/roll/${season}.json.gz`)

// Hollinger's Game Score, per game
export const gameScore = (r) => r.pts + 0.4 * r.fgm - 0.7 * r.fga - 0.4 * (r.fta - r.ftm) + 0.7 * r.oreb + 0.3 * r.dreb + r.stl + 0.7 * r.ast + 0.7 * r.blk - 0.4 * r.pf - r.tov

const pct = (a, b) => (b > 0 ? (100 * a) / b : null)
// kind count: a box-score total, shown a game, per 36 minutes or per 100 possessions (per: false
// keeps it a game). kind rate: worked out on the window's totals; minDen is the floor under which a
// window is drawn as a small window (dashed) and never a peak. needs: columns a season may not
// have (the shot chart; fouls drawn and assisted makes are not in every season): a window that
// lacks them is not drawn, never read as zero.
const SHOT = ['sh']
const C = (key, label, col, group, more = {}) => ({ key, label, kind: 'count', col, unit: 'f1', group, ...more })
const R = (key, label, group, minDen, den, f, more = {}) => ({ key, label, kind: 'rate', unit: 'p1', group, minDen, den, f, ...more })
// NBA.com tracking and hustle, saved game by game from 2026-27 (stat.track): games without the
// stat's columns are skipped, so a window holds his last N tracked games (see rollWindows).
// T(...cols) names the columns a stat reads.
const T = (...cols) => ({ needs: cols, track: true })
export const ROLL_GROUPS = [
  ['score', 'Scoring and shooting'], ['shot', 'Shot profile (from the shot chart)'],
  ['trshot', 'Shot creation (NBA tracking)'], ['drive', 'Drives and touches (NBA tracking)'], ['play', 'Playmaking'],
  ['reb', 'Rebounding'], ['def', 'Defense'], ['hustle', 'Hustle (NBA tracking)'], ['move', 'Movement (NBA tracking)'], ['role', 'Role and impact'],
]
export const ROLL_STATS = {
  nba: [
    C('pts', 'Points', 'pts', 'score'),
    R('ts', 'True shooting %', 'score', 40, (s) => s.fga + 0.44 * s.fta, (s) => (s.fga + 0.44 * s.fta > 0 ? (100 * s.pts) / (2 * (s.fga + 0.44 * s.fta)) : null), { what: 'Points / (2 x (FGA + 0.44 x FTA)), over the whole window.' }),
    R('efg', 'Effective FG %', 'score', 40, (s) => s.fga, (s) => pct(s.fgm + 0.5 * s.fg3m, s.fga), { what: '(FGM + 0.5 x 3PM) / FGA, over the whole window.' }),
    R('fg', 'Field goal %', 'score', 40, (s) => s.fga, (s) => pct(s.fgm, s.fga)),
    R('fg3', '3-point %', 'score', 20, (s) => s.fg3a, (s) => pct(s.fg3m, s.fg3a)),
    R('ft', 'Free throw %', 'score', 15, (s) => s.fta, (s) => pct(s.ftm, s.fta)),
    R('pps', 'Points per shot', 'score', 40, (s) => s.fga, (s) => (s.fga > 0 ? s.pts / s.fga : null), { unit: 'f2', what: 'Points / field-goal attempts (free throws included in the points).' }),
    C('fgm', 'Field goals made', 'fgm', 'score'),
    C('fga', 'Shot attempts (FGA)', 'fga', 'score'),
    C('fg3m', '3-pointers made', 'fg3m', 'score'),
    C('fg3a', '3-point attempts', 'fg3a', 'score'),
    C('ftm', 'Free throws made', 'ftm', 'score'),
    C('fta', 'Free-throw attempts', 'fta', 'score'),
    R('fg3r', '3-point attempt rate', 'score', 40, (s) => s.fga, (s) => pct(s.fg3a, s.fga), { what: 'Share of his field-goal attempts that were threes.' }),
    R('ftr', 'Free-throw rate', 'score', 40, (s) => s.fga, (s) => (s.fga > 0 ? s.fta / s.fga : null), { unit: 'f2', what: 'Free-throw attempts per field-goal attempt.' }),
    C('pfd', 'Fouls drawn', 'pfd', 'score', { needs: ['pfd'] }),

    R('rim', 'At the rim FG %', 'shot', 15, (s) => s.ra_a, (s) => pct(s.ra_m, s.ra_a), { needs: SHOT, what: 'Restricted area (within 4 feet), from the NBA shot chart.' }),
    R('rimr', 'Share of shots at the rim', 'shot', 40, (s) => s.sh, (s) => pct(s.ra_a, s.sh), { needs: SHOT }),
    C('rima', 'Shots at the rim', 'ra_a', 'shot', { needs: SHOT }),
    R('paint', 'Paint (non-rim) FG %', 'shot', 15, (s) => s.pt_a, (s) => pct(s.pt_m, s.pt_a), { needs: SHOT, what: 'In the paint outside the restricted area.' }),
    R('paintr', 'Share of shots in the paint (non-rim)', 'shot', 40, (s) => s.sh, (s) => pct(s.pt_a, s.sh), { needs: SHOT }),
    R('mid', 'Mid-range FG %', 'shot', 15, (s) => s.mr_a, (s) => pct(s.mr_m, s.mr_a), { needs: SHOT }),
    R('midr', 'Share of shots from mid-range', 'shot', 40, (s) => s.sh, (s) => pct(s.mr_a, s.sh), { needs: SHOT }),
    R('c3', 'Corner 3 %', 'shot', 10, (s) => s.c3_a, (s) => pct(s.c3_m, s.c3_a), { needs: SHOT }),
    R('c3r', 'Share of shots from the corners', 'shot', 40, (s) => s.sh, (s) => pct(s.c3_a, s.sh), { needs: SHOT }),
    R('ab3', 'Above-the-break 3 %', 'shot', 20, (s) => s.ab_a, (s) => pct(s.ab_m, s.ab_a), { needs: SHOT }),
    R('dist', 'Average shot distance', 'shot', 40, (s) => s.sh, (s) => (s.sh > 0 ? s.dist / s.sh : null), { needs: SHOT, unit: 'ft1', what: 'Mean distance of his field-goal attempts, in feet, from the shot chart.' }),
    R('pu', 'Pull-up FG %', 'shot', 15, (s) => s.pu_a, (s) => pct(s.pu_m, s.pu_a), { needs: SHOT, what: "Shots the NBA's play-by-play calls pull-up jumpers." }),
    R('pur', 'Share of shots that are pull-ups', 'shot', 40, (s) => s.sh, (s) => pct(s.pu_a, s.sh), { needs: SHOT }),
    R('flt', 'Floater FG %', 'shot', 10, (s) => s.fl_a, (s) => pct(s.fl_m, s.fl_a), { needs: SHOT, what: "Shots the play-by-play calls floaters." }),
    C('dunk', 'Dunks', 'dk_m', 'shot', { needs: SHOT }),
    R('astd', 'Share of makes assisted', 'shot', 15, (s) => s.as_m + s.ua_m, (s) => pct(s.as_m, s.as_m + s.ua_m), { needs: ['as_m'], what: 'Made field goals a teammate assisted. Recorded from 2026-27 on.' }),

    R('cs3', 'Catch-and-shoot 3 %', 'trshot', 20, (s) => s.cs_fg3a, (s) => pct(s.cs_fg3m, s.cs_fg3a), { ...T('cs_fg3a'), what: 'Threes he took within two seconds of catching the ball, with no dribble (NBA tracking).' }),
    C('cs3a', 'Catch-and-shoot 3s tried', 'cs_fg3a', 'trshot', T('cs_fg3a')),
    R('csefg', 'Catch-and-shoot eFG %', 'trshot', 20, (s) => s.cs_fga, (s) => pct(s.cs_fgm + 0.5 * s.cs_fg3m, s.cs_fga), T('cs_fga', 'cs_fg3m')),
    C('cspts', 'Catch-and-shoot points', 'cs_pts', 'trshot', T('cs_pts')),
    R('pu3t', 'Pull-up 3 %', 'trshot', 15, (s) => s.pu_fg3a, (s) => pct(s.pu_fg3m, s.pu_fg3a), { ...T('pu_fg3a'), what: 'Threes he took off the dribble (NBA tracking: one or more dribbles before the shot).' }),
    R('puefg', 'Pull-up eFG %', 'trshot', 20, (s) => s.pu_fga, (s) => pct(s.pu_fgm + 0.5 * s.pu_fg3m, s.pu_fga), T('pu_fga', 'pu_fg3m')),
    C('pufga', 'Pull-up jumpers', 'pu_fga', 'trshot', T('pu_fga')),
    C('pupts', 'Pull-up points', 'pu_pts', 'trshot', T('pu_pts')),
    R('postfg', 'Post-up FG %', 'trshot', 10, (s) => s.post_fga, (s) => pct(s.post_fgm, s.post_fga), { ...T('post_fga'), what: 'Field goals on his post touches (NBA tracking).' }),

    C('drives', 'Drives', 'drives', 'drive', { ...T('drives'), what: 'Touches that start 20 or more feet from the hoop and are dribbled inside 10 feet (NBA tracking).' }),
    C('drpts', 'Points on drives', 'drive_pts', 'drive', T('drive_pts')),
    R('drfg', 'FG % on drives', 'drive', 15, (s) => s.drive_fga, (s) => pct(s.drive_fgm, s.drive_fga), T('drive_fga')),
    R('drppd', 'Points per drive', 'drive', 20, (s) => s.drives, (s) => (s.drives > 0 ? s.drive_pts / s.drives : null), { ...T('drives', 'drive_pts'), unit: 'f2' }),
    R('drpass', 'Pass-out rate on drives', 'drive', 20, (s) => s.drives, (s) => pct(s.drive_passes, s.drives), T('drives', 'drive_passes')),
    C('touches', 'Touches', 'touches', 'drive', T('touches')),
    C('fctouch', 'Front-court touches', 'fc_touches', 'drive', T('fc_touches')),
    C('top', 'Time of possession (minutes)', 'poss_min', 'drive', { ...T('poss_min'), what: 'Minutes he held the ball (NBA tracking, to 0.1 a game).' }),
    R('sectouch', 'Seconds per touch', 'drive', 100, (s) => s.touches, (s) => (s.touches > 0 ? s.touch_sec / s.touches : null), { ...T('touches', 'touch_sec'), unit: 'f2', what: "How long he holds it each touch. Each game's value is NBA.com's average (to 0.01) times his touches." }),
    R('dribtouch', 'Dribbles per touch', 'drive', 100, (s) => s.touches, (s) => (s.touches > 0 ? s.dribbles / s.touches : null), { ...T('touches', 'dribbles'), unit: 'f2', what: "Each game's value is NBA.com's average (to 0.01) times his touches." }),
    R('ptstouch', 'Points per touch', 'drive', 100, (s) => s.touches, (s) => (s.touches > 0 ? s.pts / s.touches : null), { ...T('touches'), unit: 'f2' }),
    C('painttouch', 'Paint touches', 'paint_touches', 'drive', T('paint_touches')),
    C('posttouch', 'Post touches', 'post_touches', 'drive', T('post_touches')),
    C('elbowtouch', 'Elbow touches', 'elbow_touches', 'drive', T('elbow_touches')),
    R('ptspaint', 'Points per paint touch', 'drive', 20, (s) => s.paint_touches, (s) => (s.paint_touches > 0 ? s.paint_pts / s.paint_touches : null), { ...T('paint_touches', 'paint_pts'), unit: 'f2' }),

    C('ast', 'Assists', 'ast', 'play'),
    C('tov', 'Turnovers', 'tov', 'play', { lower: true }),
    R('astto', 'Assists per turnover', 'play', 10, (s) => s.ast + s.tov, (s) => (s.tov > 0 ? s.ast / s.tov : null), { unit: 'f2' }),
    C('potast', 'Potential assists', 'pot_ast', 'play', { ...T('pot_ast'), what: 'His passes that led to a shot that would have been an assist if it went in, plus his assists (NBA tracking).' }),
    C('astpts', 'Points created by assists', 'ast_pts', 'play', T('ast_pts')),
    C('secast', 'Secondary assists', 'sec_ast', 'play', { ...T('sec_ast'), what: 'The pass before the assist ("hockey assists", NBA tracking).' }),
    C('passes', 'Passes made', 'passes', 'play', T('passes')),
    R('astconv', 'Potential assists converted', 'play', 20, (s) => s.pot_ast, (s) => pct(s.ast, s.pot_ast), { ...T('pot_ast'), what: 'Assists / potential assists: how often his teammates made the shot.' }),
    R('astpass', 'Assists per 100 passes', 'play', 100, (s) => s.passes, (s) => pct(s.ast, s.passes), { ...T('passes'), unit: 'f1' }),
    C('scrast', 'Screen assists', 'screen_ast', 'play', { ...T('screen_ast'), what: 'Screens that led straight to a teammate\'s made shot (NBA hustle).' }),
    C('scrpts', 'Screen-assist points', 'screen_ast_pts', 'play', T('screen_ast_pts')),

    C('reb', 'Rebounds', 'reb', 'reb'),
    C('oreb', 'Offensive rebounds', 'oreb', 'reb'),
    C('dreb', 'Defensive rebounds', 'dreb', 'reb'),
    C('rebch', 'Rebound chances', 'reb_ch', 'reb', { ...T('reb_ch'), what: 'Times he was within 3.5 feet of a rebound (NBA tracking).' }),
    R('rebchp', 'Rebound chance %', 'reb', 30, (s) => s.reb_ch, (s) => pct(s.reb, s.reb_ch), { ...T('reb_ch'), what: 'Rebounds / rebound chances.' }),
    R('orebchp', 'Offensive rebound chance %', 'reb', 10, (s) => s.oreb_ch, (s) => pct(s.oreb, s.oreb_ch), T('oreb_ch')),
    C('creb', 'Contested rebounds', 'creb', 'reb', { ...T('oreb_contest', 'dreb_contest'), what: 'Rebounds with an opponent within 3.5 feet (NBA tracking).' }),
    C('boxouts', 'Box-outs', 'box_outs', 'reb', T('box_outs')),

    C('stl', 'Steals', 'stl', 'def'),
    C('blk', 'Blocks', 'blk', 'def'),
    C('stocks', 'Steals + blocks', 'stocks', 'def'),
    C('pf', 'Personal fouls', 'pf', 'def', { lower: true }),
    C('blka', 'His shots blocked', 'blka', 'def', { lower: true }),
    R('rimdfg', 'Rim FG % allowed', 'def', 20, (s) => s.rim_dfga, (s) => pct(s.rim_dfgm, s.rim_dfga), { ...T('rim_dfga'), lower: true, what: 'Opponents\' shooting within 6 feet of the rim when he was defending it (NBA tracking). Lower is better.' }),
    C('rimdfga', 'Rim shots defended', 'rim_dfga', 'def', T('rim_dfga')),

    C('deflect', 'Deflections', 'deflections', 'hustle', T('deflections')),
    C('contests', 'Shots contested', 'contests', 'hustle', T('contests')),
    C('contests3', '3s contested', 'contests_3', 'hustle', T('contests_3')),
    C('charges', 'Charges drawn', 'charges', 'hustle', T('charges')),
    C('loose', 'Loose balls recovered', 'loose_balls', 'hustle', T('loose_balls')),

    C('miles', 'Miles run', 'miles', 'move', { ...T('feet'), unit: 'f2', what: 'Distance he covered on the court (NBA tracking).' }),
    R('mph', 'Average speed (mph)', 'move', 100, (s) => s.min, (s) => (s.min > 0 ? (s.feet / 5280) / (s.min / 60) : null), { ...T('feet'), unit: 'f2', what: 'Miles run / hours played.' }),

    C('gmsc', 'Game Score', 'gs', 'role', { per: false, what: "John Hollinger's one-number box score: PTS + 0.4 FGM - 0.7 FGA - 0.4 (FTA - FTM) + 0.7 OREB + 0.3 DREB + STL + 0.7 AST + 0.7 BLK - 0.4 PF - TOV, averaged over the window's games." }),
    C('fp', 'Fantasy points (DraftKings)', 'fp', 'role', { what: 'DraftKings NBA scoring: PTS + 0.5 x 3PM + 1.25 x REB + 1.5 x AST + 2 x STL + 2 x BLK - 0.5 x TOV, + 1.5 for a double-double and + 3 for a triple-double.' }),
    R('usg', 'Usage rate', 'role', 100, (s) => s.min, (s) => (s.min > 0 ? s.usgm / s.min : null), { what: "Share of his team's plays he used while on the floor (the NBA box-score estimate), each game weighted by his minutes." }),
    C('pm', 'Plus-minus', 'pm', 'role', { unit: 's1', what: 'The score margin while he was on the floor, from the NBA box score.' }),
    R('win', 'Team win %', 'role', 1, () => 1, (s, n) => pct(s.win, n), { what: 'Share of the games in the window his team won.' }),
    R('dd', 'Double-double rate', 'role', 1, () => 1, (s, n) => pct(s.dd2, n), { what: 'Share of the games in the window with 10 or more in two of points, rebounds, assists, steals and blocks.' }),
    R('td', 'Triple-double rate', 'role', 1, () => 1, (s, n) => pct(s.td3, n)),
    C('min', 'Minutes', 'min', 'role', { per: false }),
    C('poss', 'Possessions played', 'poss', 'role', { per: false, what: 'His on-court possessions, a box-score estimate.' }),
  ],
}
export const ROLL_WINDOWS = [
  ['g', 'games', [5, 10, 15, 20, 30], 10],
  ['fga', 'shots', [50, 100, 200, 300, 500], 100],
  ['min', 'minutes', [150, 300, 500, 750, 1000], 300],
  ['days', 'days', [7, 14, 30, 45, 60], 30],
]
export const FMT = {
  f1: (v) => (miss(v) ? '—' : v.toFixed(1)),
  f2: (v) => (miss(v) ? '—' : v.toFixed(2)),
  s1: (v) => (miss(v) ? '—' : (v > 0 ? '+' : '') + v.toFixed(1)),
  p1: (v) => (miss(v) ? '—' : v.toFixed(1) + '%'),
  ft1: (v) => (miss(v) ? '—' : v.toFixed(1) + ' ft'),
}
// columns every window sums
const SUM = ['min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'oreb', 'dreb', 'reb', 'ast', 'stl', 'blk', 'stocks', 'tov', 'pf', 'pm', 'gs', 'fp', 'usgm', 'poss', 'blka', 'pfd', 'win', 'dd2', 'td3',
  'sh', 'ra_a', 'ra_m', 'pt_a', 'pt_m', 'mr_a', 'mr_m', 'c3_a', 'c3_m', 'ab_a', 'ab_m', 'dist', 'dk_a', 'dk_m', 'pu_a', 'pu_m', 'fl_a', 'fl_m', 'as_m', 'ua_m',
  'drives', 'drive_fgm', 'drive_fga', 'drive_pts', 'drive_passes', 'touches', 'fc_touches', 'poss_min', 'dribbles', 'touch_sec',
  'elbow_touches', 'post_touches', 'paint_touches', 'paint_pts', 'post_fgm', 'post_fga', 'cs_fgm', 'cs_fga', 'cs_fg3m', 'cs_fg3a', 'cs_pts',
  'pu_fgm', 'pu_fga', 'pu_fg3m', 'pu_fg3a', 'pu_pts', 'rim_dfgm', 'rim_dfga', 'oreb_ch', 'reb_ch', 'creb', 'box_outs',
  'passes', 'pot_ast', 'ast_pts', 'sec_ast', 'screen_ast', 'screen_ast_pts', 'deflections', 'contests', 'contests_3', 'charges', 'loose_balls', 'feet', 'miles']
// DraftKings NBA classic scoring
export const fantasy = (r) => r.pts + 0.5 * r.fg3m + 1.25 * (r.oreb + r.dreb) + 1.5 * r.ast + 2 * r.stl + 2 * r.blk - 0.5 * r.tov + 1.5 * r.dd2 + 3 * r.td3

// one season file -> game objects per player, with a calendar day number for each game
export const dayNum = (iso) => Math.round(Date.parse(iso + 'T00:00:00Z') / 86400000)
export function unpack(file) {
  const C = Object.fromEntries(file.cols.map((c, i) => [c, i]))
  return file.g.map((rows) => rows.map((r) => {
    const o = { date: file.dates[r[C.d]], team: file.teams[r[C.t]], opp: file.teams[r[C.o]], home: !!r[C.h], season: file.season }
    // a blank stays blank (null): a window that needs it is not drawn
    for (const c of file.cols.slice(4)) o[c] = r[C[c]]
    o.reb = o.oreb + o.dreb
    o.stocks = o.stl + o.blk
    o.gs = gameScore(o)
    if (o.usg != null) o.usgm = o.usg * o.min
    if (o.dd2 != null) o.fp = fantasy(o)
    if (o.feet != null) o.miles = o.feet / 5280
    if (o.oreb_contest != null && o.dreb_contest != null) o.creb = o.oreb_contest + o.dreb_contest
    o.day = dayNum(o.date)
    return o
  }))
}

export function statValue(stat, s, n, per) {
  if (!n) return null
  if (stat.kind === 'rate') return stat.f(s, n)
  if (per === '36' && stat.per !== false) return s.min > 0 ? (s[stat.col] * 36) / s.min : null
  if (per === '100' && stat.per !== false) return s.poss > 0 ? (s[stat.col] * 100) / s.poss : null
  return s[stat.col] / n
}
// the columns a stat reads that a game may lack
const needCols = (stat) => stat.needs || []

// Every window of one player's games (in date order). Returns one point per game that ends a
// full window: { e: end index, s: start index, n: games, v, low, sums }.
export function rollWindows(games, stat, win, per) {
  // NBA tracking stats skip the games NBA.com has none of that table for (a whole game the cameras
  // missed, or a table that leaves him out, which NBA.com's own season numbers do not count as a
  // game either): a window holds his last N tracked games. Indexes come back in his full game list.
  if (stat.track) {
    const keep = []
    games.forEach((g, i) => { if (!stat.needs.some((c) => g[c] == null)) keep.push(i) })
    if (keep.length < games.length) {
      return rollWindows(keep.map((i) => games[i]), { ...stat, track: false }, win, per).map((p) => ({ ...p, e: keep[p.e], s: keep[p.s] }))
    }
  }
  const N = games.length
  const P = {}
  for (const c of SUM) { const a = new Float64Array(N + 1); for (let i = 0; i < N; i++) a[i + 1] = a[i] + (games[i][c] || 0); P[c] = a }
  // games missing a column the stat needs: a window holding one is not drawn
  const need = needCols(stat)
  const gap = new Int32Array(N + 1)
  for (let i = 0; i < N; i++) gap[i + 1] = gap[i] + (need.some((c) => games[i][c] == null) ? 1 : 0)
  const out = []
  let s = 0
  for (let e = 0; e < N; e++) {
    let full
    if (win.by === 'g') { s = e - win.n + 1; full = s >= 0 }
    else if (win.by === 'days') {
      while (games[s].day <= games[e].day - win.n) s++
      full = games[e].day - games[0].day >= win.n - 1
    } else {
      // the latest start that still holds n of the column: P[e+1] - P[s] >= n
      const col = P[win.by], want = col[e + 1] - win.n
      if (want < -1e-9) { full = false } else {
        let lo = 0, hi = e
        while (lo < hi) { const m = (lo + hi + 1) >> 1; if (col[m] <= want + 1e-9) lo = m; else hi = m - 1 }
        s = lo; full = true
      }
    }
    if (!full) continue
    if (gap[e + 1] - gap[s] > 0) continue
    const sums = {}
    for (const c of SUM) sums[c] = P[c][e + 1] - P[c][s]
    const n = e - s + 1
    const v = statValue(stat, sums, n, per)
    if (miss(v)) continue
    out.push({ e, s, n, v, sums, low: stat.kind === 'rate' && stat.den(sums) < stat.minDen })
  }
  return out
}

// The player's own level over everything loaded, the same formula over all his games.
export function baseline(games, stat, per) {
  const need = needCols(stat)
  games = games.filter((g) => !need.some((c) => g[c] == null))
  const s = {}
  for (const c of SUM) s[c] = games.reduce((a, g) => a + (g[c] || 0), 0)
  return statValue(stat, s, games.length, per)
}

// Hot and cold: a full window in the best fifth of his own windows over the span is hot, the
// worst fifth cold (lower-is-better stats flipped). Needs 10 or more windows; otherwise none.
export function hotCold(points, lower) {
  const vals = points.filter((p) => !p.low).map((p) => p.v).sort((a, b) => a - b)
  if (vals.length < 10) return { hi: null, lo: null }
  // a fifth of his windows, rounded up, at each end (ties at the edge come along)
  const k = Math.ceil(vals.length / 5)
  const p20 = vals[k - 1], p80 = vals[vals.length - k]
  if (!(p80 > p20)) return { hi: null, lo: null }
  return lower ? { hot: (v) => v <= p20, cold: (v) => v >= p80, p20, p80 } : { hot: (v) => v >= p80, cold: (v) => v <= p20, p20, p80 }
}

// Best and worst full windows, small windows left out.
export function peaks(points, lower) {
  let best = null, worst = null
  for (const p of points) {
    if (p.low) continue
    if (!best || (lower ? p.v < best.v : p.v > best.v)) best = p
    if (!worst || (lower ? p.v > worst.v : p.v < worst.v)) worst = p
  }
  return { best, worst }
}

// The league line for rates and per-36 numbers: every player's games in that season up to and
// including each date, the same formula. Not drawn for per-game counts, which depend on role.
export function leagueLine(allGames, stat, per) {
  if (stat.kind === 'count' && !(per !== 'g' && stat.per !== false)) return null
  if (['win', 'dd', 'td'].includes(stat.key)) return null
  const need = needCols(stat)
  const bySeason = new Map()
  for (const games of allGames) for (const g of games) {
    if (need.some((c) => g[c] == null)) continue
    let m = bySeason.get(g.season); if (!m) bySeason.set(g.season, (m = new Map()))
    let d = m.get(g.date); if (!d) m.set(g.date, (d = Object.fromEntries(SUM.map((c) => [c, 0]))))
    for (const c of SUM) d[c] += g[c] || 0
    d._n = (d._n || 0) + 1
  }
  const out = []
  for (const [season, m] of [...bySeason.entries()].sort()) {
    const run = Object.fromEntries(SUM.map((c) => [c, 0])); let n = 0
    for (const date of [...m.keys()].sort()) {
      const d = m.get(date)
      for (const c of SUM) run[c] += d[c]
      n += d._n
      out.push({ season, date, v: statValue(stat, run, n, per) })
    }
  }
  return out
}
