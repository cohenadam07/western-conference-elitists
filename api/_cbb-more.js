// api/_cbb-more.js — the rest of what CBB Savant's new pages answer, for cbb_season_ahead: the games to come and our pick for each, the
// games with the most at stake, the wildest ones, whether a lead is safe, a player in another league, and how accurate the picks are.
//
// It reads the files the pages read (public/cbb/predictions/, public/cbb/next/) and orders, rounds and words them as the pages do
// (tools/savant-cbb/page-src/05c-predictions.js, 05e-accuracy.js, 05j-next.js, 05k-stakes.js, 05l-game.js). The two sums a page does in
// the browser, a lead's chance and a player's line in another league, are written again here; tools/savant-cbb/season-ahead.mjs runs the
// page's own beside them.
//
// Not a function itself: Vercel skips api files that start with an underscore.

import { SavantError, day } from './_core.js'
import { kit, playerUrl } from './_cbb.js'

const { C, PAGE, files, index, seasonDoc, findPlayer, findTeam, tname, confId, confName, clsOf, signed1 } = kit
const next = (f) => files.load(`next/${f}.json`)
const VERDICT = 'The model\'s view, not a verdict.'
const big = (n) => n.toLocaleString('en-US')
const objs = (cols, rows) => rows.map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i]])))
const clamp = (v, a, b) => Math.max(a, Math.min(b, v))
const pct = (v) => (v == null ? 'not on file' : v >= 99.5 ? '>99%' : v < 0.5 ? '<1%' : `${Math.round(v)}%`)

export const MORE_LISTS = {
  games: ['upcoming', 'closest', 'big_games', 'big_league_games', 'wildest', 'comebacks'],
  lead: [], other_league: [], accuracy: [],
}
export const GAMES_FROM = '2025-26'     // the first season whose possessions are on file, as on the page

// ---- the games to come: our score and chance for each (05c-predictions.js) ----
const ET = 'America/New_York'
const etDay = (s) => new Date(s).toLocaleDateString('en-CA', { timeZone: ET })
const etTime = (s) => `${new Date(s).toLocaleTimeString('en-US', { timeZone: ET, hour: 'numeric', minute: '2-digit' })} ET`
/** Whole numbers, never a tie: the favorite keeps the point. */
export function score(g) {
  let h = Math.round(g.hp), a = Math.round(g.ap)
  if (h === a) { if (g.m > 0) { h = Math.ceil(g.hp); a = h - 1 } else { a = Math.ceil(g.ap); h = a - 1 } }
  return [h, a]
}
async function upcoming({ list, team, conference, date, limit }) {
  const P = await files.load('predictions/now.json'), T = P.teams, s = P.season, tid = team ? (await findTeam(team))[0] : null
  const by = (m, g) => (Math.abs(m) < 0.05 ? 'even' : `${T[m > 0 ? g.h : g.a].s} by ${Math.abs(m).toFixed(1)}`)
  let cid = null, conf = null
  if (conference) { cid = confId(conference); conf = new Map((await files.load(`teams/${s}.json`)).teams.map((t) => [t.id, String(t.conf)])); if (!cid || ![...conf.values()].includes(cid)) throw new SavantError(`No conference matches "${conference}" in ${s}.`) }
  const days = [...new Set(P.up.map((g) => etDay(g.start)))].sort(), today = etDay(Date.now())
  if (date && !days.includes(date)) throw new SavantError(days.length ? `Games are predicted a few days out. On file: ${days.join(', ')}.` : 'No games between two Division I teams in the next few days.')
  // one team: every game of its own on file. Otherwise a day, the first that is not over, as the page opens
  const on = date || (tid ? null : days.find((d) => d >= today) || days.at(-1)), net = (g) => T[g.h].net + T[g.a].net
  const L = P.up.filter((g) => (!on || etDay(g.start) === on) && (!tid || g.h === tid || g.a === tid) && (!cid || conf.get(g.h) === cid || conf.get(g.a) === cid))
  L.sort(tid ? (a, b) => (a.start < b.start ? -1 : a.start > b.start ? 1 : 0) : list === 'closest' ? (a, b) => Math.abs(a.m) - Math.abs(b.m) : (a, b) => net(b) - net(a))
  const side = (id, pts) => ({ id, name: T[id].s, record: `${T[id].w}-${T[id].l}`, rank: T[id].rk, predicted_points: pts })
  const games = L.slice(0, limit).map((g) => {
    const [h, a] = score(g), home = g.m > 0
    return { game_id: g.gid, date: etDay(g.start), tip: etTime(g.start), away: side(g.a, a), home: side(g.h, h), neutral: !!g.n, ...(g.tv.length ? { tv: g.tv[0] } : {}), favorite: T[home ? g.h : g.a].s, favored_by: Math.round(10 * Math.abs(g.m)) / 10, favorite_chance: `${clamp(Math.round(home ? g.w : 100 - g.w), 50, 99)}%`, locked: Date.parse(g.start) - P.lock * 6e4 < Date.now(),
      why: { team_strength: by(g.m - g.hc - g.who - g.rest, g), home_court_and_travel: g.n ? 'neutral floor' : by(g.hc, g), ...(Math.abs(g.who) >= 0.05 ? { who_has_been_playing: by(g.who, g) } : {}), ...(Math.abs(g.rest) >= 0.05 ? { second_game_in_two_days: by(g.rest, g) } : {}) },
      two_in_three_land_between: [by(g.m - g.sd, g), by(g.m + g.sd, g)] }
  })
  const A = P.score, notes = [`The number beside a team is where WCE's predictive rating ranks it among ${P.n_teams} D1 teams, not the AP poll. Records count D1 opponents. Games against teams outside Division I are not predicted.`,
    `Each pick locks an hour before tip. It uses results, home court, travel and who has played lately. It does not read injury news and never uses the betting line. Made from results through ${day(P.through)}.`,
    ...(A.n >= 100 ? [`The public record so far: ${Math.round(A.win)}% of winners picked right over ${big(A.n)} games locked before tip; a typical miss on the margin is ${A.us.toFixed(1)} points, the closing betting line's ${A.line.toFixed(1)}. ${VERDICT}`] : [VERDICT])]
  const url = `${PAGE}#predictions`, what = `${tid ? `${await tname(tid)}'s games` : on}${conference ? `, ${confName(cid, s)}` : ''}`
  const say = (g) => `${tid ? `${g.date}, ` : ''}${g.tip}: ${g.away.name} (${g.away.record}, number ${g.away.rank}) ${g.neutral ? 'vs' : 'at'} ${g.home.name} (${g.home.record}, number ${g.home.rank}). ${g.favorite} by ${g.favored_by.toFixed(1)}, ${g.favorite_chance} to win, about ${g.favorite === g.home.name ? `${g.home.predicted_points}-${g.away.predicted_points}` : `${g.away.predicted_points}-${g.home.predicted_points}`}. Two in three like it finish between ${g.two_in_three_land_between.join(' and ')}.${g.locked ? ' Locked.' : ''}`
  return { text: [`WCE's picks, ${what}: ${games.length} of ${L.length} games${tid ? '' : list === 'closest' ? ', closest first' : ', best teams first'}.`, ...(games.length ? games.map(say) : [tid ? 'No game against a Division I team in the next few days.' : 'None.']), ...notes, url], structured: { season: s, through: P.through, ...(on ? { date: on } : {}), days_on_file: days, games, of: L.length, notes, url } }
}

// ---- the games with the most at stake (05k-stakes.js vBig) ----
async function stakes({ list, team, conference, limit }) {
  if (team) throw new SavantError('For one team\'s biggest games use view march with the team.')
  const D = await next('big-games'), league = list === 'big_league_games', out = [], word = league ? 'finish first in the league' : 'make the NCAA tournament'
  let L = objs(D.cols, D[league ? 'league' : 'field'])
  if (conference) { const cid = confId(conference), conf = new Map((await files.load(`teams/${D.season}.json`)).teams.map((t) => [t.id, String(t.conf)])); if (!cid || ![...conf.values()].includes(cid)) throw new SavantError(`No conference matches "${conference}" in ${D.season}.`); L = L.filter((r) => conf.get(r.home) === cid || conf.get(r.away) === cid) }
  for (const r of L.slice(0, limit)) {
    const side = async (k) => ({ name: await tname(r[k === 'h' ? 'home' : 'away']), id: r[k === 'h' ? 'home' : 'away'], chance_to_win: `${Math.round(k === 'h' ? r.home_win : 100 - r.home_win)}%`, now: pct(r[`${k}_now`]), with_a_win: pct(r[`${k}_win`]), with_a_loss: pct(r[`${k}_loss`]) })
    out.push({ game_id: r.gid, date: r.date, neutral: !!r.neutral, away: await side('a'), home: await side('h') })
  }
  const notes = [`From the same ${big(D.runs)} played-out seasons as the March odds, split by who wins the game. Ranked by how far the result should move both teams, so an upset nobody expects isn't on top. Results through ${day(D.through)}.`, 'Checked on 50,120 past team games: a result we said was worth 10 points of odds was worth about 11; for finishing first in the league, about 9.', `For a team on the bubble every game is worth nearly the same, about 14 points between a win and a loss. It doesn't read injury news. ${VERDICT}`]
  const url = `${PAGE}#predictions/big-games`, one = (x) => `${x.name} ${x.now} now, ${x.with_a_win} with a win, ${x.with_a_loss} with a loss`
  return { text: [`The biggest games, ${D.window[0]} to ${D.window[1]}, by the chance to ${word}: ${out.length} of ${L.length}.`, ...out.map((g, i) => `${i + 1}. ${g.date}, ${g.away.name} ${g.neutral ? 'vs' : 'at'} ${g.home.name} (${g.home.name} ${g.home.chance_to_win} to win): ${one(g.away)}; ${one(g.home)}.`), ...notes, url], structured: { season: D.season, through: D.through, at_stake: word, games: out, of: L.length, notes, url } }
}

// ---- the wildest games and the comebacks (05l-game.js vWild) ----
const clock = (g) => { const start = g.left > 1200 ? g.left - 1200 : g.left, s = Math.round(start), c = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; return g.period === 1 && start >= 1200 ? 'at the tip' : g.period === 2 && start >= 1200 ? 'at half time' : `with ${c}${g.period === 1 ? ' left in the first half' : g.period === 2 ? ' left' : g.period === 3 ? ' left in overtime' : ` left in overtime ${g.period - 2}`}` }
const low = (v) => (v > 99.9 ? '>99.9%' : v < 0.1 ? '<0.1%' : v < 1 || v > 99 ? `${v.toFixed(1)}%` : `${Math.round(v)}%`)
async function wild({ list, season, team, conference, limit }) {
  if (team || conference) throw new SavantError('The wildest games and comebacks are one list for all of D1.')
  const idx = await index(), s = season || idx.current, have = idx.seasons.map((x) => x.season).filter((x) => x >= GAMES_FROM).sort()
  if (!have.includes(s)) throw new SavantError(`Every possession is on file for ${have.join(' and ')}, not ${s}.`)
  const D = await next(`wild-${s}`), back = list === 'comebacks', out = []
  for (const [i, g] of objs(D.cols, back ? D.comebacks : D.wildest).slice(0, limit).entries()) {
    const hw = g.hp > g.ap
    out.push({ rank: i + 1, game_id: g.gid, date: g.date, winner: await tname(hw ? g.home : g.away), loser: await tname(hw ? g.away : g.home), score: `${Math.max(g.hp, g.ap)}-${Math.min(g.hp, g.ap)}`, overtimes: g.ot, ...(back ? { lowest_chance: low(g.low), down: g.down, when: clock(g) } : { swings: g.drama, lead_changes: g.changes }), url: `${PAGE}#game-${s}/${g.gid}` })
  }
  const notes = ['After every possession each team\'s chance to win is worked out from the score, the time, the ball and WCE\'s prediction before the game.', back ? `Of ${big(D.under5[1])} winners, ${big(D.under5[0])} were under 5% at some point. The list leaves out long shots who only fell behind early: it takes a hole that would leave even an equal team under 10%.` : `Swings adds up every move of those odds: 1.0 is one trip from no chance to certain, and a normal game has ${D.typical.toFixed(1)}. Overtime games get more, because they get more time.`,
    `${big(D.games)} of ${big(D.of)} games${s === idx.current ? `, through ${day(D.through)}` : ''}; the rest are left out because their play-by-play doesn't add up to the final score.`]
  const url = `${PAGE}#predictions/big-games/${back ? 'comebacks' : 'wild'}`
  return { text: [`${s}, ${back ? 'the biggest comebacks, by the winner\'s chance at its lowest' : 'the wildest games, by how far the odds swung'}: ${out.length} of ${back ? D.comebacks.length : D.wildest.length}.`, ...out.map((g) => `${g.rank}. ${g.winner} ${g.score.split('-')[0]}, ${g.loser} ${g.score.split('-')[1]}, ${g.date}${g.overtimes ? ` (${g.overtimes > 1 ? `${g.overtimes} overtimes` : 'overtime'})` : ''}: ${back ? `${g.lowest_chance}, down ${g.down} ${g.when}` : `${g.swings.toFixed(1)} swings, ${g.lead_changes} lead changes`}`), ...notes, url], structured: { season: s, through: D.through, games: out, of: back ? D.comebacks.length : D.wildest.length, notes, url } }
}

// ---- is a lead safe: the page's own sum, done again (05l-game.js phi, phiInv, playedOut, winChance) ----
function phi(z) {
  const x = Math.abs(z) / Math.SQRT2, t = 1 / (1 + x / 2), r = t * Math.exp(-x * x - 1.26551223 + t * (1.00002368 + t * (0.37409196 + t * (0.09678418 + t * (-0.18628806 + t * (0.27886807 + t * (-1.13520398 + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))))
  return z > 0 ? 1 - r / 2 : r / 2
}
/** The point the normal curve has p below it: halving, because it only has to agree with the page's to four decimals. */
function phiInv(p) { let lo = -9, hi = 9; for (let i = 0; i < 60; i++) { const m = (lo + hi) / 2; if (phi(m) < p) lo = m; else hi = m } return (lo + hi) / 2 }
function playedOut(D, m, left, ball, mu) {
  const k = D.end[0].length / 31
  const has = (m2, mu2) => { const x = clamp((mu2 - D.mus[0]) / D.mus[1], 0, k - 1), i = Math.min(Math.floor(x), k - 2), R = D.end[clamp(Math.round(left), 1, D.end.length) - 1], j = (clamp(m2, -15, 15) + 15) * k + i; return (R[j] * (1 - x + i) + R[j + 1] * (x - i)) / 1000 }
  const a = has(m, mu), b = 1 - has(-m, -mu)
  return ball > 0 ? a : ball < 0 ? b : (a + b) / 2
}
export function winChance(D, m, left, ball, mu) {
  const q = D.q, T = left / 2400, z = (m + q[2] * ball + q[3] * mu * T ** q[4]) / Math.sqrt(q[0] * q[0] + q[1] * q[1] * T), w = Math.abs(m) <= 15 ? clamp((120 - left) / 90, 0, 1) : 0
  return phi(w ? (1 - w) * z + w * phiInv(clamp(playedOut(D, m, left, ball, mu), 0.0005, 0.9995)) : z)
}
async function lead({ team, opponent, lead: m, seconds_left: t, has_ball, site }) {
  if (!m || !t) throw new SavantError('Give the lead in points and the seconds left (300 is five minutes).')
  if (!!team !== !!opponent) throw new SavantError('Name both teams, or neither for two teams just as good.')
  const [D, W] = await Promise.all([next('lead'), next('march')]), pts = new Map(W.rows.map((r) => [r[W.cols.indexOf('id')], r[W.cols.indexOf('pts')]]))
  const a = team ? (await findTeam(team))[0] : null, b = opponent ? (await findTeam(opponent))[0] : null
  if (a && a === b) throw new SavantError('Pick two different teams.')
  for (const x of [a, b]) if (x && !pts.has(x)) throw new SavantError(`${await tname(x)} has no rating this season.`)
  const at = site === 'home' ? 1 : site === 'away' ? -1 : 0, ball = has_ball == null ? 0 : has_ball ? 1 : -1, mu = a ? pts.get(a) - pts.get(b) + at * W.home_pts : 0
  const f = (x) => winChance(D, x, t, ball, mu), p = f(m); let safe = 1; while (safe < 60 && Math.round(100 * f(safe)) < 95) safe++
  const [x0, x1] = [D.trips.filter((x) => x[0] >= t).at(-1) || D.trips[0], D.trips.find((x) => x[0] <= t) || D.trips.at(-1)], trips = x0[0] === x1[0] ? x0[1] : x1[1] + (x0[1] - x1[1]) * (t - x1[0]) / (x0[0] - x1[0])
  const real = D.rows.find((x) => x[0] === t && x[1] === m), pc = Math.round(100 * p), c = `${Math.floor(t / 60)}:${String(t % 60).padStart(2, '0')}`, A = a ? await tname(a) : 'the team ahead', B = b ? await tname(b) : 'a team just as good'
  const verdict = pc >= 95 ? 'Safe. Not certain.' : pc >= 80 ? 'Good, not safe.' : pc >= 50 ? 'Anyone\'s game.' : 'Up, but not favored.', chance = low(100 * p)
  const out = { team: A, opponent: B, lead: m, seconds_left: t, ball: ball ? (ball > 0 ? 'the team ahead' : 'the team behind') : 'not said, so halfway between', ...(a ? { site: at ? site : 'neutral', our_margin_before_the_game: Math.round(10 * mu) / 10 } : {}), chance_to_win: chance, verdict, lead_that_is_95_percent_safe: safe, possessions_left_each: Math.round(trips), ...(real && real[2] >= 10 ? { real_games: { teams: real[2], won: real[3] } } : {}) }
  const notes = [`Built on ${big(D.games[0] + D.games[1])} games of ${D.seasons.join(' and ')}. Tested by learning on one season and scoring the other: leads called 65% safe held 66% of the time, 85% held 85%, 93% held 93%.`, 'It counts how good the teams are, the site, the lead, the time and the ball. It can\'t see fouls to give, the bonus, timeouts, foul trouble or injuries.']
  const url = `${PAGE}#predictions/big-games/lead`
  return { text: [`Up ${m} with ${t === 1200 ? 'a half' : c} left${ball ? `, ${ball > 0 ? 'with the ball' : 'the other team has the ball'}` : ''}: ${A} ${chance} to win against ${B}. ${verdict} It takes ${safe} to be 95% safe.`, ...(trips >= 2 ? [`Each side has about ${Math.round(trips)} more possessions. To win, they'd have to outscore ${a ? A : 'the leader'} by ${((m + 1) / trips).toFixed(1)} points on every one; a normal possession is worth ${D.trip}.`] : []), ...(a ? [Math.abs(mu) < 0.5 ? 'Before the tip, a coin flip.' : `Before the tip, WCE's pick is ${mu > 0 ? A : B} by ${Math.abs(mu).toFixed(1)}.`] : []), ...(out.real_games ? [`In real games, teams up ${m} then won ${big(real[3])} of ${big(real[2])}, whoever they played.`] : []), ...notes, url], structured: { season: W.season, through: D.through, lead: out, notes, url } }
}

// ---- what he would do in another league (05j-next.js translate): the page's sum, done again ----
const SHOW = { mpg: ['minutes', 1], ppg: ['points', 1], rpg: ['rebounds', 1], apg: ['assists', 1], usg: ['usage %', 0], ts: ['true shooting %', 0], fg3: ['three-point %', 0], prtg: ['player rating', 1] }
const dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0), num = (v) => typeof v === 'number' && Number.isFinite(v)
export function translate(T, m, to) {
  const all = {}
  for (const [w, Q] of T.parts) { const o = translateOne(T, Q, m, to); for (const s of T.show) all[s] = o[s].map((v, i) => (all[s] ? all[s][i] : 0) + w * v) }
  return all
}
function translateOne(T, Q, m, to) {
  const [spot, height, cls, level, team, x5, now, n, last, nLast, rating] = m, P = ['Wing', 'Forward', 'Center'].map((k) => (spot === k ? 1 : 0))
  const h = ((num(height) ? height : 77) - 77) / 3, fr = cls === 'Fr' ? 1 : 0, so = cls === 'So' ? 1 : 0, C0 = level / 10, T0 = (team - level) / 10, C1 = to / 10, who = [1, ...P, h, fr, so, C0, T0], dC = C1 - C0, dT = -T0
  const size = (L, s) => (L ? L[T.samples.indexOf(s)] : null)
  const pull = (s, q, sm) => { const i = T.show.indexOf(s), a = s === 'prtg' ? rating : now[i], b = last && last[i], na = num(a) ? size(n, sm) || 0 : 0, nb = num(b) ? (size(nLast, sm) || 0) * q.w : 0; return (na * (a || 0) + nb * (b || 0) + q.k * dot(q.mu, who)) / (na + nb + q.k) }
  const r = pull('prtg', Q._rating, 'poss'), out = {}
  for (const s of T.show) {
    const q = Q[s], v = pull(s, q, q.sample), x = [1, v, ...P, h, fr, so, C0, T0, x5, ...(s === 'prtg' ? [] : [r]), 1, v, 0, dC, dT, dC, dT, dC * v, dT * v]
    const y = dot(q.b, x), sd = Math.max(q.floor, dot(q.rng, [1, y, 1 / Math.sqrt((size(n, q.sample) || 0) + 20), Math.abs(dC)])), [a, b] = q.lim || [-99, 199]
    out[s] = [y, y + q.q[0] * sd, y + q.q[1] * sd].map((z) => clamp(z, a, b))
  }
  return out
}
async function otherLeague({ player, conference }) {
  if (!player || !conference) throw new SavantError('Name a player and a conference.')
  const T = await next('translate'), s = (await index()).current, [id, nm] = await findPlayer(player, s), cid = confId(conference), d = await seasonDoc(s), p = d.players.find((x) => x[C.id] === id), m = T.men[id]
  if (!cid || T.leagues[cid] == null) throw new SavantError(`No conference matches "${conference}" in ${s}.`)
  if (p && !m && /^(Sr|Gr)$/.test(p[C.cls])) throw new SavantError(`${nm} is in his last college season, and this is for players with a season left to move.`)
  if (!p || !m || !num(m[3]) || !num(m[4])) throw new SavantError(`${nm} needs 100 minutes against D1 teams in ${s} first.`)
  if (String(p[C.conf]) === cid) throw new SavantError(`${nm} already plays in the ${confName(cid, s)}.`)
  const o = translate(T, m, T.leagues[cid]), to = confName(cid, s), stats = T.show.map((k, i) => { const [label, dp] = SHOW[k], r = (v) => (num(v) ? +v.toFixed(dp) : null); return { stat: label, now: r(m[6][i]), there: r(o[k][0]), likely_low: r(o[k][1]), likely_high: r(o[k][2]) } })
  const say = (k, v) => (v == null ? 'not on file' : k === 'player rating' ? signed1(v) : v.toFixed(Object.values(SHOW).find((x) => x[0] === k)[1])), x = { id, name: p[C.name], team: await tname(p[C.team]), conference: confName(p[C.conf], s), position: p[C.pos], class: clsOf(p) || null, url: `${playerUrl(id, s)}/next` }
  const notes = ['On a typical team there. Learned from more than 5,000 players who changed schools, and it leans on his last season too. It is the average for men who did move, including some who hardly played: if nobody at that level wants him, expect less.', `It doesn't use his recruiting rank, so its player rating can differ from his page's. Through ${day(T.through)}. ${VERDICT}`]
  return { text: [`${x.name}, ${x.team} (${x.conference}), on a typical ${to} team, ${s}:`, ...stats.map((k) => `${k.stat}: ${say(k.stat, k.now)} now, ${say(k.stat, k.there)} there (likely ${say(k.stat, k.likely_low)} to ${say(k.stat, k.likely_high)})`), ...notes, x.url], structured: { season: s, through: T.through, conference: to, player: { ...x, there: stats }, notes, url: x.url } }
}

// ---- how accurate the picks are (05e-accuracy.js): our record, and the same games by others ----
const WHO = { us: 'WCE', line: 'closing betting line', espn: 'ESPN BPI', evanmiya: 'EvanMiya', kenpom: 'KenPom', torvik: 'Torvik' }
async function accuracy() {
  const [A, R, P] = await Promise.all([files.load('predictions/accuracy.json'), files.load('predictions/rivals.json').catch(() => null), files.load('predictions/now.json')])
  const records = A.files.map((f) => ({ season: f.season, kind: f.kind === 'locked' ? 'locked before tip, the public record' : 'replay: a model built later, using only what was known each morning', games: f.n, first: f.first, last: f.last, winners_picked_pct: Math.round(1000 * f.won / f.picks) / 10, typical_miss: f.miss }))
  const sides = R ? [...R.live.map((x) => ({ games: x.n, first: x.first, last: x.last, kind: x.kind === 'locked' ? 'locked before tip' : 'replay', rows: [['us', x.us], ['espn', x.espn], ['line', x.line]] })), { games: R.published.n, first: R.published.first, last: R.published.last, kind: `a test ${R.published.by} published ${R.published.on}, beside our replay of the same seasons`, source: R.published.url, rows: [['us', R.published.us], ...R.published.rows.map((x) => [x.k, x.miss])] }].map((x) => ({ ...x, rows: x.rows.filter((r) => r[1] != null).sort((a, b) => a[1] - b[1]).map(([k, v]) => ({ who: WHO[k], typical_miss: v })) })) : []
  const cal = (P.score.n >= 100 ? P.score : P.replay.score).cal.map((c) => ({ given: `${c.lo} to ${c.hi}%`, games: c.n, said_pct: c.said, won_pct: c.won }))
  const notes = ['Typical miss: points off the final margin (the root of the average squared miss). Lower is better; college games swing, and even the betting line misses by 11 or 12.', 'Locked picks were made before tip and are the real record. A replay is a test on past games, so it proves less.', ...(R ? ['ESPN and the betting line are on the same games as ours. The KenPom and Torvik numbers were read off EvanMiya\'s charts, good to about a hundredth, on about the same games.'] : [])]
  const url = `${PAGE}#predictions/accuracy`
  return { text: ['How accurate WCE\'s college picks are.', ...records.map((r) => `${r.season}, ${r.first} to ${r.last} (${r.kind}): ${r.winners_picked_pct.toFixed(1)}% of winners over ${big(r.games)} games, typical miss ${r.typical_miss.toFixed(2)}`), ...sides.map((x) => `Side by side, ${big(x.games)} games, ${x.first} to ${x.last} (${x.kind}): ${x.rows.map((r) => `${r.who} ${r.typical_miss.toFixed(2)}`).join(', ')}`), `When we gave the favorite a chance, ${P.score.n >= 100 ? 'locked games' : 'this season\'s replay'}: ${cal.map((c) => `${c.given}, won ${c.won_pct}% of ${c.games}`).join('; ')}`, ...notes, url], structured: { season: P.season, through: P.through, records, side_by_side: sides, by_chance: cal, notes, url } }
}

export const MORE_RUN = { games: (a) => (/^(upcoming|closest)$/.test(a.list) ? upcoming(a) : /^big/.test(a.list) ? stakes(a) : wild(a)), lead, other_league: otherLeague, accuracy }
