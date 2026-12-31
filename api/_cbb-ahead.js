// api/_cbb-ahead.js — CBB Savant's looks ahead, as answers: March odds, the wins a team needs, NBA chances, real three-point shooting,
// risers and the best single games. One tool, cbb_season_ahead, with a choice of view.
//
// It reads the files the pages read (public/cbb/next/, research/cbb-next/pack.py) and orders, rounds and hides what the pages do
// (tools/savant-cbb/page-src/05j-next.js, 05k-stakes.js). How far each number can be trusted is said in the pages' own words.
// tools/savant-cbb/season-ahead.mjs holds every view to the page's own functions.
//
// Not a function itself: Vercel skips api files that start with an underscore.

import { z } from 'zod'
import { READ_ONLY, SavantError, day } from './_core.js'
import { kit, playerUrl, teamUrl } from './_cbb.js'
import { MORE_LISTS, MORE_RUN } from './_cbb-more.js'

const { roleSplit, roleArg, C, PAGE, SOURCE, files, index, seasonDoc, findPlayer, findTeam, tname, confId, confName, confNames, clsOf, signed1 } = kit
const next = (f) => files.load(`next/${f}.json`)
const VERDICT = 'The model\'s view, not a verdict.'

/** A chance as the pages write it: never 0% or 100%, because no one is certain. */
export const pct = (v) => (v == null ? 'not on file' : v >= 99.5 ? '>99%' : v < 0.5 ? '<1%' : `${Math.round(v)}%`)
/** An NBA chance: never surer than its test, so everyone from 90 up is tied. */
export const pro = (v) => (v == null || v < 0.5 ? '<1%' : v >= 90 ? '90%+' : `${Math.round(v)}%`)
const f1 = (v) => (v == null ? 'not on file' : Number(v).toFixed(1))
const many = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`
const objs = (cols, rows) => rows.map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i]])))
/** Places with ties: rows sorted best first, the same number shares a place. */
const places = (rows, of) => { let at = 1; return rows.map((r, i) => (i && of(rows[i - 1]) === of(r) ? at : (at = i + 1))) }

export const LISTS = {
  march: ['title', 'final_four', 'sweet_16', 'makes_it', 'finish_first', 'win_league_tournament', 'wins_above_bubble', 'wins_needed'],
  nba: ['lasts', 'plays'],
  shooters: ['best', 'due_to_cool', 'due_to_heat_up'],
  risers: ['jumps', 'freshman_steals', 'top_recruits', 'recruit_worth'],
  best_games: ['season', 'week', 'march', 'all_time'],
  ...MORE_LISTS,
}
const MARCH_KEY = { title: 'title', final_four: 'f4', sweet_16: 's16', makes_it: 'in', finish_first: 'league_first', win_league_tournament: 'league_title', wins_above_bubble: 'wab', wins_needed: 'in' }
const MARCH_WORD = { title: 'chance to win the title', final_four: 'chance to make the Final Four', sweet_16: 'chance to make the Sweet 16', makes_it: 'chance to make the NCAA tournament', finish_first: 'chance to finish first in the league', win_league_tournament: 'chance to win the league tournament', wins_above_bubble: 'wins above bubble', wins_needed: 'on the bubble (25% to 75% to get in): the wins they need' }

// ---- March: every team's odds, and the wins that get it in ----
const MARCH_NOTES = (D) => [
  `The rest of the season played out ${D.sims.toLocaleString('en-US')} times with WCE's predictions, through ${day(D.through)}. Records count Division I opponents only.`,
  'Tested from December 29 of eight past seasons: teams given a 9% chance made the field 8% of the time, 39% was 47%, 60% was 62%, 91% was 92%. Teams given about 78% got in 68% of the time.',
  'Trust the odds of making it most. Eight champions is too few to prove the title odds, and seeds are a rough guide this early.',
  `It doesn't read injury news. ${VERDICT}`,
]
const NEED_NOTE = 'Coin flip is the first total of wins over D1 teams, before the league tournament, that gets them in at least half the time; safe is the first that does 9 times in 10. "any" means every likely total does, "none" that no likely total does.'
const need = (t, k) => (!t ? null : t[k] == null ? 'none' : t[k] === t.lo ? 'any' : t[k])
const barred = (r) => r.in === 0 && r.league_title > 0
/** Seed lines as the page gives them out: teams at 50% or better, in order of average seed, four to a line. */
export function seedLines(rows) {
  const line = new Map()
  rows.filter((r) => r.in >= 50 && r.seed).sort((a, b) => a.seed - b.seed).forEach((r, i) => line.set(r.id, 1 + Math.floor(i / 4)))
  return line
}
async function march({ list, team, conference, limit }) {
  const [D, W, d, idx] = await Promise.all([next('march'), next('wins').catch(() => null), files.load('search.json'), index()])
  const s = D.season, wins = W && W.season === s ? W.teams : {}, rows = objs(D.cols, D.rows), line = seedLines(rows)
  const T = await files.load(`teams/${s}.json`), byId = new Map(T.teams.map((t) => [t.id, t])), name = new Map(d.teams.map((t) => [t[0], t[1]]))
  const row = (r) => {
    const t = barred(r) ? null : wins[r.id], conf = byId.get(r.id)?.conf, w = Math.round(r.league_w)
    return {
      id: r.id, name: name.get(r.id) || r.id, conference: confName(conf, s) || 'Independent', record: `${r.now_w}-${r.now_l}`,
      makes_it: pct(r.in), sweet_16: pct(r.s16), final_four: pct(r.f4), title: pct(r.title),
      ...(line.has(r.id) ? { seed: line.get(r.id) } : {}), ...(barred(r) ? { cannot_play_in_it: true } : {}),
      ...(r.league_games ? { league: { projected_record: `${w}-${r.league_games - w}`, average_finish: r.league_finish, finish_first: pct(r.league_first), win_tournament: pct(r.league_title) } } : {}),
      wins_above_bubble: r.wab, wins_above_bubble_rank: r.wab_rank,
      ...(t ? { projected_wins: Math.round(t.proj), wins_needed: { coin_flip: need(t, 'n50'), safe: need(t, 'n90') } } : {}), url: teamUrl(r.id, s),
    }
  }
  const words = (x) => `${x.name} (${x.conference}) ${x.record}${x.seed ? `, ${x.seed} seed` : ''}`
  const needs = (x) => (x.wins_needed ? `headed for ${x.projected_wins} wins; coin flip ${x.wins_needed.coin_flip}, safe ${x.wins_needed.safe}` : 'wins needed not on file')
  const bar = 'Mercyhurst, New Haven, West Florida and West Georgia are still moving up from Division II: they can win their league but can\'t play in the NCAA tournament this season.'
  if (team) {
    const [id] = await findTeam(team), r = rows.find((x) => x.id === id)
    if (!r) throw new SavantError(`${await tname(id)} has no March odds for ${s}.`)
    const x = row(r), B = await next('big-games').catch(() => null)
    const games = B && B.season === s && B.teams[id] && !x.cannot_play_in_it ? objs(B.team_cols, B.teams[id]).map((g) => ({ date: g.date, opponent: name.get(g.opp) || g.opp, site: g.site < 0 ? 'away' : g.site ? 'home' : 'neutral', chance_to_win: pct(g.win_chance), makes_it_with_a_win: pct(g.if_win), makes_it_with_a_loss: pct(g.if_loss) })) : []
    const notes = [...MARCH_NOTES(D), ...(x.wins_needed ? [NEED_NOTE] : []), ...(x.cannot_play_in_it ? [bar] : [])]
    const text = [`${words(x)}, ${s}, through ${day(D.through)}.`,
      x.cannot_play_in_it ? 'They can\'t play in the NCAA tournament this season.' : `NCAA tournament ${x.makes_it}, Sweet 16 ${x.sweet_16}, Final Four ${x.final_four}, title ${x.title}.`,
      x.league ? `${x.conference}: projected ${x.league.projected_record}, ${x.league.finish_first} to finish first, ${x.league.win_tournament} to win the tournament.` : 'No conference race.',
      `${x.cannot_play_in_it ? '' : `Wins they need: ${needs(x)}. `}Wins above bubble ${signed1(x.wins_above_bubble)} (${x.wins_above_bubble_rank} of ${rows.length}).`,
      ...(games.length ? ['Their biggest games left (chance to make the NCAA tournament after each; they are close, so the order means little):', ...games.map((g) => `${g.date} ${g.site === 'away' ? 'at' : 'vs'} ${g.opponent}${g.site === 'neutral' ? ' (neutral)' : ''}: ${g.chance_to_win} to win; ${g.makes_it_with_a_win} with a win, ${g.makes_it_with_a_loss} with a loss`)] : []), ...notes, x.url]
    return { text, structured: { season: s, through: D.through, team: x, biggest_games: games, notes, url: x.url } }
  }
  const key = MARCH_KEY[list], cid = conference ? confId(conference) : null
  if (conference && !cid) throw new SavantError(`No conference matches "${conference}". Try one of: ${confNames(s)}.`)
  const all = rows.slice().sort((a, b) => b[key] - a[key] || b.in - a.in), at = places(all, (r) => r[key])
  const pool = all.map((r, i) => ({ r, rank: at[i] })).filter(({ r }) => (!cid || String(byId.get(r.id)?.conf) === cid) && (list !== 'wins_needed' || (r.in >= 25 && r.in <= 75)))
  // a league's race is ranked inside the league
  const race = cid && /^league/.test(key), own = race ? places(pool.map((x) => x.r), (r) => r[key]) : null
  const out = pool.slice(0, limit).map(({ r, rank }, i) => ({ rank: race ? own[i] : rank, ...row(r) }))
  const say = { title: (x) => x.title, final_four: (x) => x.final_four, sweet_16: (x) => x.sweet_16, makes_it: (x) => x.makes_it, finish_first: (x) => `${x.league?.finish_first || 'no league'}, projected ${x.league?.projected_record}`, win_league_tournament: (x) => x.league?.win_tournament || 'no league', wins_above_bubble: (x) => signed1(x.wins_above_bubble), wins_needed: (x) => `${x.makes_it} to get in; ${needs(x)}` }[list]
  const notes = [...MARCH_NOTES(D), ...(list === 'wins_needed' ? [NEED_NOTE] : []), ...(out.some((x) => x.cannot_play_in_it) ? [bar] : []), ...(list === 'wins_above_bubble' ? ['Wins above bubble: how many more wins than an ordinary bubble team would have against the same opponents in the same places. It says who gets in, not who wins once they are there.'] : [])]
  const url = `${PAGE}#predictions/march${{ wins_needed: '/wins', wins_above_bubble: '/resume', finish_first: '/league', win_league_tournament: '/league' }[list] || ''}`
  return { text: [`${s}, ${MARCH_WORD[list]}${cid ? `, ${confName(cid, s)}` : ''}: ${out.length} of ${pool.length} teams. Rank is ${list === 'wins_needed' ? 'by chance to get in, ' : ''}in ${race ? 'the league' : 'all of D1'}.`, ...out.map((x) => `${x.rank}. ${words(x)}: ${say(x)}${x.cannot_play_in_it ? ' (can\'t play in the NCAA tournament this season)' : ''}`), ...notes, url], structured: { season: s, through: D.through, teams: out, of: pool.length, notes, url, ...(idx.current !== s ? { current_season: idx.current } : {}) } }
}

// ---- the men on the lists, as the page's rows name them ----
async function people(s) {
  const d = await seasonDoc(s), at = new Map(d.players.map((p, i) => [p[C.id], i]))
  const who = async (id, hash) => { const p = d.players[at.get(id)]; return { id, name: p[C.name], team: await tname(p[C.team]), position: p[C.pos], class: clsOf(p), url: `${playerUrl(id, s)}${hash ? `/${hash}` : ''}` } }
  return { d, at, who, of: (id) => d.players[at.get(id)] }
}
async function scope(s, { team, conference, role }, d) {
  const cid = conference ? confId(conference) : null
  if (conference && !cid) throw new SavantError(`No conference matches "${conference}". Try one of: ${confNames(s)}.`)
  const tid = team ? (await findTeam(team))[0] : null
  const ro = await roleSplit(s, d, role), row = (x) => (ro ? { ...x, ...ro.started(x.id) } : x)
  return { ok: (p) => (!cid || String(p[C.conf]) === cid) && (!tid || p[C.team] === tid) && (!ro || ro.has(p[C.id])), row, notes: ro ? [ro.note] : [], say: [cid && confName(cid, s), tid && await tname(tid), role && (role === 'bench' ? 'bench players' : 'starters')].filter(Boolean).map((x) => `, ${x}`).join('') }
}
const person = (x) => `${x.name}, ${x.team} (${x.class ? `${x.class} ` : ''}${x.position || 'position not on file'}${x.of_games ? `, started ${x.started} of ${x.of_games}` : ''})`

// ---- NBA chances ----
const NBA_NOTES = (D) => [
  `Plays = at least one NBA minute within eight seasons; lasts = 1,000 or more. Through ${day(D.through)}. He needs 20 minutes against Division I teams.`,
  'Tested each spring from 2018 to 2024: of the 100 players it liked most each year, 71 played in the NBA. Around Christmas it is 66 of 100. Above 90% the past groups are too small to tell players apart, so they tie at 90%+.',
  `It has no wingspan, injuries or scouting. ${VERDICT}`,
]
async function nba({ list, team, player, conference, role, limit }) {
  const D = await next('players'), s = D.season, P = await people(s), N = D.players
  const chance = (x) => ({ plays: pro(x[0]), lasts: pro(x[1]) })
  if (player) {
    const [id] = await findPlayer(player, s)
    if (!P.at.has(id)) throw new SavantError(`${player} has not played in ${s}, so there is no look ahead.`)
    const x = N[id] || {}, who = await P.who(id, 'next'), enough = P.of(id)[C.min] >= 20, now = P.d.values.prtg?.r[P.at.get(id)] ?? null
    const ch = enough ? chance(x.nba || [0, 0]) : null
    const nx = x.next ? { player_rating_now: now, player_rating_next_season: x.next[0], likely_low: x.next[1], likely_high: x.next[2] } : null
    const st = x.start && x.start[1] <= 100 ? { rank: x.start[1], class: ['', 'freshman', 'sophomore', 'junior', 'senior'][x.start[0]], of: D.class_pool[x.start[0]] } : null
    const F = x.form, five = F ? { points: { before: F[3], last_five: F[4], expect: +(F[3] + F[5]).toFixed(1) }, minutes: { before: F[0], last_five: F[1], expect: +(F[0] + F[2]).toFixed(1) } } : null
    const notes = [...NBA_NOTES(D), ...(nx ? ['Next season is his player rating if he comes back to college: about 8 in 10 players who came back landed inside the band.'] : []), ...(st ? ['The start is his rating on box scores alone at this point of a season, among his class since 2009-10 (2011-12 and 2012-13 not tracked).'] : []), ...(five ? ['Last five: about half of a jump in points lasts, and most of a jump in minutes. A hot three-point stretch does not: the hottest shooters go right back to average.'] : [])]
    return { text: [`${person(who)}, ${s}.`, ch ? `NBA: ${ch.plays} to play, ${ch.lasts} to last.` : 'NBA: he needs 20 minutes against Division I teams first.', ...(nx ? [`Player rating now ${signed1(now)}; next season, if he's back, ${signed1(nx.player_rating_next_season)} (likely ${signed1(nx.likely_low)} to ${signed1(nx.likely_high)}).`] : []), ...(st ? [`His start is number ${st.rank} of ${st.of.toLocaleString('en-US')} ${st.class} seasons.`] : []), ...(five ? [`His last five games: ${five.points.last_five} points a game after ${five.points.before} before them, so expect about ${five.points.expect} from here; minutes ${five.minutes.last_five} after ${five.minutes.before}, expect ${five.minutes.expect}.`] : []), ...notes, who.url], structured: { season: s, through: D.through, player: { ...who, nba: ch, next_season: nx, start: st, last_five: five }, notes, url: who.url } }
  }
  const k = list === 'plays' ? 0 : 1, pr = P.d.values.prtg?.r || [], cap = (v) => (v >= 90 ? 90 : v), sc = await scope(s, { team, conference, role }, P.d)
  const L = P.d.players.map((p, i) => ({ p, i, x: N[p[C.id]]?.nba })).filter((o) => o.x).sort((a, b) => b.x[k] - a.x[k] || b.x[1 - k] - a.x[1 - k] || (pr[b.i] || -99) - (pr[a.i] || -99))
  L.forEach((o, i) => { o.rank = i && cap(L[i - 1].x[k]) === 90 && cap(o.x[k]) === 90 ? L[i - 1].rank : i + 1 })
  const pool = L.filter((o) => sc.ok(o.p)), out = []
  for (const o of pool.slice(0, limit)) out.push(sc.row({ rank: o.rank, ...(await P.who(o.p[C.id], 'next')), ...chance(o.x) }))
  const notes = [...sc.notes, ...NBA_NOTES(D)], url = `${PAGE}#nba-chances`
  return { text: [`${s}, chance to ${k ? 'last in the NBA (1,000 or more minutes)' : 'play in the NBA (even one minute)'}${sc.say}: ${out.length} of ${pool.length} players. Rank is in all of D1.`, ...out.map((x) => `${x.rank}. ${person(x)}: ${k ? `${x.lasts} to last, ${x.plays} to play` : `${x.plays} to play, ${x.lasts} to last`}`), ...notes, url], structured: { season: s, through: D.through, players: out, of: pool.length, notes, url } }
}

// ---- real three-point shooting ----
async function shooters({ list, team, player, conference, role, limit }) {
  const D = await next('shooters'), s = D.season, P = await people(s), rows = objs(D.cols, D.players)
  const line = async (r) => ({ ...(await P.who(r.id, 'shooting')), made: r.three_made, tries: r.three_tries, so_far_pct: Math.round(1000 * r.three_made / r.three_tries) / 10, from_here_pct: r.three_real, likely_low: r.three_low, likely_high: r.three_high, ...(r.ft_tries ? { free_throws: `${r.ft_made} of ${r.ft_tries}` } : {}) })
  const notes = [`What he would make from here, from his free throws, his earlier seasons, how he plays and this season. D1 opponents only, through ${day(D.through)}. The average D1 player shoots ${f1(D.league.threes)}%.`, 'Tested on nine seasons: by Christmas a man\'s own percentage missed where he really was by 7.4 points, ours by 1.8. A month of threes is still partly luck, so what he makes will bounce around more.', VERDICT]
  const say = (x) => `${x.made} of ${x.tries} so far (${f1(x.so_far_pct)}%), ${f1(x.from_here_pct)}% from here (likely ${f1(x.likely_low)} to ${f1(x.likely_high)})`
  if (player) {
    const [id, nm] = await findPlayer(player, s), r = rows.find((x) => x.id === id)
    if (!r || r.three_real == null || !P.at.has(id)) throw new SavantError(`${nm} needs ${D.floor.threes} three-point tries against D1 teams in ${s} first.`)
    const x = await line(r)
    return { text: [`${person(x)}, ${s}: ${say(x)}.`, ...notes, x.url], structured: { season: s, through: D.through, player: x, notes, url: x.url } }
  }
  const floor = list === 'best' ? D.floor.threes : 40, sc = await scope(s, { team, conference, role }, P.d), raw = (r) => 100 * r.three_made / r.three_tries, gap = (r) => raw(r) - r.three_real
  const pool = rows.filter((r) => P.at.has(r.id) && r.three_real != null && r.three_tries >= floor).sort((a, b) => (list === 'best' ? b.three_real - a.three_real : list === 'due_to_cool' ? gap(b) - gap(a) : gap(a) - gap(b))).map((r, i) => ({ r, rank: i + 1 })).filter(({ r }) => sc.ok(P.of(r.id)))
  const out = []
  for (const { r, rank } of pool.slice(0, limit)) out.push(sc.row({ rank, ...(await line(r)) }))
  notes.unshift(`At least ${floor} three-point tries.`, ...sc.notes)
  const url = `${PAGE}#risers`
  return { text: [`${s}, ${{ best: 'the best three-point shooters, really', due_to_cool: 'shooting better than they are', due_to_heat_up: 'better shooters than it looks' }[list]}${sc.say}: ${out.length} of ${pool.length} players. Rank is in all of D1.`, ...out.map((x) => `${x.rank}. ${person(x)}: ${say(x)}`), ...notes, url], structured: { season: s, through: D.through, players: out, of: pool.length, notes, url } }
}

// ---- risers ----
async function worth() {
  const W = await next('recruits'), url = `${PAGE}#risers`, bands = W.bands.map((b) => ({ ranked: b.band.replace('-', ' to ').replace('+', ' and up'), start_as_freshmen_pct: b.starts.pct, start_range: b.starts.ci, freshmen: b.starts.n, reach_the_nba_pct: b.nba.pct, nba_range: b.nba.ci, careers: b.nba.n }))
  const notes = [`Of every 100 who played Division I. Starting: freshmen of ${W.freshman_year_classes}. The NBA: ${W.career_classes}. The range is what luck allows.`]
  return { text: ['What a recruit is worth, by where he was ranked:', ...bands.map((b) => `${b.ranked}: ${b.start_as_freshmen_pct}% start as freshmen (${b.start_range.join(' to ')}), ${b.reach_the_nba_pct}% reach the NBA (${b.nba_range.join(' to ')})`), ...notes, url], structured: { season: null, through: W.through, recruits: bands, notes, url } }
}
async function risers({ list, team, player, conference, role, limit, season }) {
  if (list === 'recruit_worth') return worth()
  const R = await next('risers'), past = season && season !== R.season ? (await next('freshmen-past')).classes : null, s = past ? season : R.season
  if (past && !past[s]) throw new SavantError(`Freshman classes on file: ${[...Object.keys(past).sort(), R.season].join(', ')}.`)
  const P = await people(s), url = `${PAGE}#risers`
  const J = objs(R.improved.cols, R.improved.players).filter((r) => P.at.has(r.id)).map((r, i) => ({ ...r, rank: i + 1 }))
  // a recruit our own list left out has his rank in ESPN's (next_ranks.py), as on the page
  const K = await next('ranks').catch(() => null)
  const F = objs(R.fresh.cols, past ? past[s].players : R.fresh.players).filter((r) => P.at.has(r.id)).map((r) => { const x = K && K.men[r.id]; return r.recruit_rank || !x || !x[0] || (x[3] && x[3] !== +s.slice(0, 4)) ? r : { ...r, recruit_rank: x[0] } })
  const jump = async (r) => ({ rank: r.rank, ...(await P.who(r.id)), rating_last_season: r.page_last, rating_now: r.page_now, better_than_expected: r.gain_over_expected, points_last_season: r.ppg_last, points_now: r.ppg, ...(r.old_team !== r.team ? { from: await tname(r.old_team) } : {}) })
  const fresh = async (r) => ({ ...(await P.who(r.id)), recruiting_rank: r.recruit_rank || null, [past ? 'freshman_rank' : 'freshman_rank_now']: r.class_rank, savant_value: r.savant_value, ...(past ? { played_in_the_nba: !!r.nba } : {}) })
  const sayJ = (x) => `player rating ${signed1(x.rating_last_season)} last season to ${signed1(x.rating_now)}, ${signed1(x.better_than_expected)} on what we expected; ${f1(x.points_last_season)} to ${f1(x.points_now)} points a game${x.from ? ` (from ${x.from})` : ''}`
  const sayF = (x) => `${x.recruiting_rank ? `number ${x.recruiting_rank} recruit` : 'not a ranked recruit'}, ${past ? `finished as the number ${x.freshman_rank} freshman` : `number ${x.freshman_rank_now} freshman now`} by Savant value (${f1(x.savant_value)})${x.played_in_the_nba ? ', played in the NBA' : ''}`
  const through = `Through ${day(R.through)}.`
  const jn = [`The gain is how much better he is on pace to finish than players with his rating, minutes, size and class usually come back, in points per 100 possessions, with the lucky part of a hot start taken off. ${through} He needs 300 minutes last season and 40% of his team's minutes now: ${R.improved.of.toLocaleString('en-US')} players.`, `It is early, and the order will move: about 8 of the 25 names here at Christmas were still in the top 25 at the end. ${VERDICT}`]
  const fn = [`Freshmen are ranked by Savant value, which leaves recruiting rank out and counts playing time, among ${(past ? past[s].of : R.fresh.of).toLocaleString('en-US')} freshmen. ${past ? 'A freshman is in his first season on file.' : through}`, `${past ? '' : 'Since 2017-18, 74% of a Christmas top 25 finished in it. '}${VERDICT}`]
  if (player) {
    const [id, nm] = await findPlayer(player, s), j = J.find((r) => r.id === id), f = F.find((r) => r.id === id)
    if (!j && !f) throw new SavantError(`${nm} is on neither list in ${s}: a jump needs 300 minutes last season and 40% of his team's minutes now, and the freshman list is for men in their first season on file.`)
    const x = j ? await jump(j) : await fresh(f), notes = j ? jn : fn
    return { text: [`${person(x)}, ${s}: ${j ? `number ${j.rank} on the list of jumps; ${sayJ(x)}` : sayF(x)}.`, ...notes, x.url], structured: { season: s, through: R.through, player: x, notes, url: x.url } }
  }
  const sc = await scope(s, { team, conference, role }, P.d), out = []
  if (list === 'jumps') {
    const pool = J.filter((r) => sc.ok(P.of(r.id)))
    for (const r of pool.slice(0, limit)) out.push(sc.row(await jump(r)))
    return { text: [`${s}, the biggest jumps from last season${sc.say}: ${out.length} of ${pool.length} players.${sc.say ? ' Places are from the whole list.' : ''}`, ...out.map((x) => `${x.rank}. ${person(x)}: ${sayJ(x)}`), ...sc.notes, ...jn, url], structured: { season: s, through: R.through, players: out, of: pool.length, notes: [...sc.notes, ...jn], url } }
  }
  const steals = list === 'freshman_steals'
  const all = steals ? F.filter((r) => r.class_rank <= 50 && (r.recruit_rank == null || r.recruit_rank > 50)) : F.filter((r) => r.recruit_rank && r.recruit_rank <= 25).sort((a, b) => a.recruit_rank - b.recruit_rank)
  const pool = all.map((r, i) => ({ r, rank: steals ? i + 1 : r.recruit_rank })).filter(({ r }) => sc.ok(P.of(r.id)))
  for (const { r, rank } of pool.slice(0, limit)) out.push(sc.row({ rank, ...(await fresh(r)) }))
  const gone = steals ? [] : Array.from({ length: 25 }, (_, i) => i + 1).filter((q) => !all.some((r) => r.recruit_rank === q))
  const notes = [...sc.notes, ...(steals ? [`A steal is a top 50 freshman${past ? '' : ' now'} who was not a top 50 recruit.`] : gone.length ? [`Not listed: recruit${gone.length > 1 ? 's' : ''} number ${gone.join(', ')}, who ${past ? 'did not play for a D1 team that season' : `${gone.length > 1 ? 'have' : 'has'} not played for a D1 team yet`} or cannot be found in a box score.`] : []), ...fn]
  return { text: [`${s}, ${steals ? 'freshmen the recruiting rankings missed' : 'the top 25 recruits, in order of their ranking'}${sc.say}: ${out.length} of ${pool.length} players.${steals && sc.say ? ' Places are from the whole list.' : ''}`, ...out.map((x) => `${x.rank}. ${person(x)}: ${sayF(x)}`), ...notes, url], structured: { season: s, through: past ? P.d.through : R.through, players: out, of: pool.length, notes, url } }
}

// ---- the best single games ----
async function bestGames({ list, season, role, limit }) {
  const [D, idx] = await Promise.all([next('best-games'), index()]), years = idx.seasons.map((x) => x.season)
  if (season && !years.includes(season)) throw new SavantError(`CBB Savant has ${years.join(', ')}. ${season} is not on file.`)
  const yr = season || (list === 'march' || list === 'all_time' ? null : idx.current), past = yr && yr !== idx.current ? await next(`best-games-of-${yr}`) : null
  if (past && list === 'week') throw new SavantError('The last seven days are this season\'s: leave the season out.')
  if (season && list === 'all_time') throw new SavantError('all_time is every season together: leave the season out, or ask for that season\'s list.')
  // here a man's role is that night's, and the file holds each list for both (next_refresh.py by_role)
  const key = role === 'bench' ? 'bench' : 'start', F = past || D, G = role ? F.roles?.[key] : F
  if (!G) throw new SavantError(`Starters and bench can't be told apart in ${yr || 'these games'}: too many box scores don't name the starters.`)
  const raw = past ? G[list === 'march' ? 'march' : 'all'] : list === 'week' ? G.week : list === 'all_time' ? G.all : list === 'march' ? (yr ? G.march.filter((r) => r[D.cols.indexOf('season')] === yr) : G.march) : G.season
  const rows = objs(D.cols, raw), out = []
  for (const [i, g] of rows.slice(0, limit).entries()) out.push({ rank: i + 1, score: g.score, player: g.player, id: g.player_id, team: await tname(g.team_id), opponent: await tname(g.opponent_id), site: g.site < 0 ? 'away' : g.site ? 'home' : 'neutral', date: g.date, season: g.season, points: g.pts, rebounds: g.reb, assists: g.ast, steals: g.stl, blocks: g.blk, turnovers: g.tov, minutes: g.min, result: `${g.team_pts > g.opp_pts ? 'W' : 'L'} ${g.team_pts}-${g.opp_pts}`, url: `${playerUrl(g.player_id, g.season)}/games` })
  const what = list === 'week' ? `the last seven days, through ${day(D.through)}` : `${yr || 'every season on file'}${list === 'march' ? ', conference and NCAA tournaments' : ''}${yr === idx.current ? `, through ${day(D.through)}` : ''}`, only = role ? `, only games he ${role === 'bench' ? 'came off the bench' : 'started'}` : ''
  const notes = ['Points better than an average D1 player that night, from his box score, adjusted for who he played and where. It cannot see most defense. One night is what happened, not how good he is: the player ratings say that.', ...(yr ? [] : [`${D.scored.toLocaleString('en-US')} box scores since 2009-10; 2011-12 and 2012-13 are not tracked.${role ? ' Starters are on file from 2013-14 on.' : ''}`]), ...(rows.length ? [] : [list === 'march' && yr === idx.current ? 'No March games yet this season.' : `No March games on file for ${yr}.`])]
  const url = `${PAGE}#best-games`
  return { text: [`The best single games, ${what}${only}: ${out.length} of the top ${rows.length}.`, ...out.map((x) => `${x.rank}. ${x.score.toFixed(1)}: ${x.player}, ${x.team} ${x.site === 'away' ? 'at' : 'vs'} ${x.opponent}, ${x.date}: ${many(x.points, 'point')}, ${many(x.rebounds, 'rebound')}, ${many(x.assists, 'assist')}, ${many(x.steals, 'steal')}, ${many(x.blocks, 'block')}, ${x.result}`), ...notes, url], structured: { season: yr, through: D.through, games: out, of: rows.length, notes, url } }
}

const RUN = { march, nba, shooters, risers, best_games: bestGames, ...MORE_RUN }
// what else a view takes; the rest is refused, so an answer never leaves out something that was asked for
const PLAYERS = ['nba', 'shooters', 'risers', 'best_games'], WILD = ['wildest', 'comebacks'], FRESH = ['freshman_steals', 'top_recruits']
async function ahead(a) {
  const { view, season, team, player, conference } = a, lists = LISTS[view], list = lists.length ? a.list || lists[0] : null
  if (list && !lists.includes(list)) throw new SavantError(`"${list}" is not a ${view} list. Choose one of: ${lists.join(', ')}.`)
  if (view === 'march' && player) throw new SavantError('March odds are for teams: give a team.')
  if (view === 'games' && player) throw new SavantError('Games are for teams: give a team.')
  if (view === 'best_games' && (team || player || conference)) throw new SavantError('The best games are one list for all of D1. For one man\'s games use cbb_player_splits.')
  if (a.role && !PLAYERS.includes(view)) throw new SavantError('Starters or bench is for the lists of players.')
  if (a.date && !(view === 'games' && /^(upcoming|closest)$/.test(list))) throw new SavantError('A date is for the games to come: view games, list upcoming or closest.')
  const current = (await index()).current
  if (season && season !== current && view !== 'best_games' && !WILD.includes(list) && !(FRESH.includes(list) && !player)) throw new SavantError(`This is worked out for ${current} only.`)
  const r = await RUN[view]({ ...a, list })
  return { text: r.text.join('\n'), structured: { view, ...(!list || (team && view === 'march') || player ? {} : { list }), ...r.structured, source: SOURCE } }
}

const open = z.object({}).passthrough()
export const tools = [{
  name: 'cbb_season_ahead',
  run: ahead,
  config: {
    title: 'College basketball: the season ahead',
    description: 'This men\'s college season\'s forecasts and lists. games: our pick for each upcoming game, the games with most at stake, wildest games, comebacks. march: each team\'s NCAA tournament, title and league odds, and the wins it needs. nba: chance to play or last in the NBA; one player: rating next season, will his last five games last. shooters: what he will really shoot from three. risers: biggest jumps, freshmen the rankings missed. best_games: best single games. lead: is a lead safe. other_league: a player\'s numbers in another conference. accuracy: our record.',
    inputSchema: {
      view: z.enum(Object.keys(LISTS)).describe('Which one.'),
      list: z.string().trim().max(30).optional().describe(Object.entries(LISTS).filter(([, v]) => v.length).map(([k, v]) => `${k}: ${v.join(', ')}`).join('. ') + '. Default: the first.'),
      team: z.string().trim().min(1).max(60).optional().describe('One team; for lead, the one ahead.'), player: z.string().trim().min(2).max(80).optional().describe('One player.'), conference: z.string().trim().min(2).max(40).optional().describe('Only this conference; for other_league, the new one.'), role: roleArg,
      season: z.string().regex(/^\d{4}-\d{2}$/).optional().describe('best_games, wildest, comebacks and freshman lists only.'), date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().describe('Upcoming games on this day.'), limit: z.number().int().min(1).max(50).default(10).describe('Rows to return.'),
      opponent: z.string().trim().min(1).max(60).optional().describe('lead: the other team.'), lead: z.number().int().min(1).max(25).optional().describe('Points ahead.'), seconds_left: z.number().int().min(10).max(1200).optional().describe('Left in the game.'), has_ball: z.boolean().optional().describe('The team ahead has it.'), site: z.enum(['home', 'neutral', 'away']).optional().describe('For the team ahead.'),
    },
    outputSchema: { view: z.string(), list: z.string().optional(), season: z.string().nullable(), current_season: z.string().optional(), through: z.string(), date: z.string().optional(), days_on_file: z.array(z.string()).optional(), at_stake: z.string().optional(), conference: z.string().optional(), team: open.optional(), biggest_games: z.array(open).optional(), teams: z.array(open).optional(), player: open.optional(), players: z.array(open).optional(), games: z.array(open).optional(), recruits: z.array(open).optional(), lead: open.optional(), records: z.array(open).optional(), side_by_side: z.array(open).optional(), by_chance: z.array(open).optional(), of: z.number().optional(), notes: z.array(z.string()), url: z.string(), source: z.string() },
    annotations: { title: 'College basketball: the season ahead', ...READ_ONLY },
  },
}]
