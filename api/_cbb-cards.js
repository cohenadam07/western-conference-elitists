// api/_cbb-cards.js — the cards of a CBB Savant team page that the new pages added, for cbb_team_profile: what the rating is made of, how
// the portal class is doing, who the defense slows down, who has beaten them, the old teams they play like, and what the gym is worth.
//
// The same files, the same order and the same cut-offs as the page (tools/savant-cbb/page-src/05j-next.js madeOf and likeOf, 05k-stakes.js
// portalOf, 05t-night.js slowCard and beatCard); tools/savant-cbb/season-ahead.mjs runs those beside this. Only what a season has is said:
// the rating's parts are for every season, the gym is one number since 2009-10, and the rest is worked out for the season being played.
//
// Not a function itself: Vercel skips api files that start with an underscore.

const num = (v) => typeof v === 'number' && Number.isFinite(v)
const signed = (v) => `${v > 0 ? '+' : ''}${v.toFixed(1)}`
const r1 = (v) => (num(v) ? Math.round(v * 10) / 10 : null)
const objs = (cols, rows) => rows.map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i]])))
const ordinal = (n) => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : { 1: 'st', 2: 'nd', 3: 'rd' }[n % 10] || 'th'}`
export const POSITIONS = ['Guards', 'Wings', 'Forwards', 'Centers']
const LIKE = { efg: ['both shoot well', 'both shoot poorly'], tov: ['both turn it over', 'both take care of the ball'], orb: ['both crash the boards', 'neither crashes the boards'], ftr: ['both live at the line', 'neither gets to the line'], oefg: ['both let opponents shoot well', 'both make opponents miss'], otov: ['both force turnovers', 'neither forces turnovers'], drb: ['both finish on the defensive glass', 'both give up second chances'], oftr: ['both foul a lot', 'neither fouls much'], tempo: ['both play fast', 'both play slow'], r3: ['both live on threes', 'neither takes many threes'], or3: ['both give up threes', 'both run opponents off the line'], ht: ['both are tall', 'both are small'], exp: ['both are old', 'both are young'], gap: ['both lean on one star', 'both spread it around'] }
const FINISH = { FF: 'played in the First Four', R64: 'lost in the first round', R32: 'reached the second round', S16: 'reached the Sweet 16', E8: 'reached the Elite Eight', F4: 'reached the Final Four', NC: 'reached the title game', CH: 'won the title' }
const MIX = [['ht', 'average height', (v) => `${Math.floor(v / 12)}'${(v % 12).toFixed(1)}"`, 'tallest', 'shortest'], ['exp', 'experience', (v) => `${v.toFixed(1)} years`, 'oldest', 'youngest'], ['ret', 'back from last season', (v) => `${Math.round(v)}%`, 'most', 'least'], ['new_tr', 'new from another D1 school', (v) => `${Math.round(v)}%`, 'most', 'least'], ['fr', 'freshmen', (v) => `${Math.round(v)}%`, 'most', 'least'], ['oth', 'JUCO, D2 or overseas', (v) => `${Math.round(v)}%`, 'most', 'least']]

/** Each man's rating times his share of the minutes. Under five games the men and the rating can be 15 apart, so nothing is said. */
export function madeOf(Y, r, nameOf) {
  const t = Y && Y.teams[r.id], K = Y && Object.fromEntries(Y.cols.map((c, i) => [c, i]))
  if (!t || !num(t[K.men]) || r.w + r.l < 5) return null
  const top = (t[K.parts] || []).filter((q) => nameOf(q[0])).sort((a, b) => (r.net < -3 ? 1 : -1) * (a[1] - b[1])).slice(0, 5)
  const rest = t[K.men] - top.reduce((s, q) => s + q[1], 0), left = r.net - t[K.men]
  const mix = MIX.filter(([k]) => num(t[K[k]])).map(([k, label, say, hi, lo]) => {
    const v = t[K[k]], all = Object.values(Y.teams).map((x) => x[K[k]]).filter(num), up = 1 + all.filter((x) => x > v).length, down = 1 + all.filter((x) => x < v).length, low = up > all.length / 2, n = low ? down : up
    return { what: label, value: say(v), rank: n, of: all.length, place: n > all.length / 3 ? 'about average' : `${n === 1 ? '' : `${ordinal(n)} `}${low ? lo : hi} of ${all.length}` }
  })
  return { net: r.net, players: top.map((q) => ({ id: q[0], name: nameOf(q[0]), points: q[1] })), everyone_else: r1(rest), ...(Math.abs(left) > 2 ? { not_explained_by_the_men: r1(left) } : {}), roster_mix: mix }
}

/** What the men from other D1 schools did there, what was expected of them here, and what they have given. */
export function portalOf(D, r, s, nameOf, team) {
  const t = D && D.season === s && D.teams[r.id], x = t && t.in
  if (!x || !t.men || !t.men.length) return null
  const men = objs(D.men_cols, t.men).filter((m) => nameOf(m.id) && m.points != null).sort((a, b) => b.points - a.points)
  return { at_their_old_schools: x.old, expected_here: x.exp, so_far: x.add, players_from_other_d1_schools: x.n, players: men.map((m) => ({ id: m.id, name: nameOf(m.id), from: team(m.from_team), expected: m.expected_points, so_far: m.points })) }
}

/** How far a defense moves what each position usually gets: so far, and what we expect next time, for the same minutes. */
export function slowsDown(D, id) {
  const r = D && D.teams[id]
  if (!r) return null
  const all = Object.values(D.teams), hard = (v, f) => 1 + all.filter((t) => f(t) < v).length
  return { through: D.through, positions: POSITIONS.map((q, i) => ({ position: q, nights: r.n[i], scoring_so_far_pct: r.pts[0][i], predicted_scoring_pct: r.pts[1][i], predicted_shots_pct: r.fga[1][i], rank_hardest_to_score_on: hard(r.pts[1][i], (t) => t.pts[1][i]), of: all.length })), predicted_true_shooting_pct: r.ts[1] }
}
/** The biggest nights against them, against each man's own usual. */
export function beatThem(D, id, nameOf, team) {
  const r = D && D.teams[id]
  if (!r || !r.up || !r.up[1]) return null
  return { nights_above_their_usual_pct: Math.round(100 * r.up[0] / r.up[1]), nights: r.up[1], average_d1_team_pct: Math.round(D.up), best_nights: objs(D.best, r.best).filter((b) => nameOf(b.player_id)).map((b) => ({ id: b.player_id, name: nameOf(b.player_id), team: team(b.team_id), date: b.date, points: b.pts, rebounds: b.reb, assists: b.ast, usual_game_score: b.usual, game_score: b.score, result: `${b.team_pts > b.opp_pts ? 'W' : 'L'} ${b.team_pts}-${b.opp_pts}` })) }
}
/** The old teams they play most like. For fun: the page says it was tested and says nothing about March. */
export function likeTeams(W, id, s) {
  const w = W && W.season === s && W.teams[id]
  if (!w) return null
  return { nobody_very_close: w[0][6] > 3.2, teams: w.map((q) => ({ season: q[0], id: q[1], name: q[2], because: q[4].slice(0, 2).map((a) => LIKE[a[0]][a[1] === '+' ? 0 : 1]), finish: FINISH[q[3]] || (q[3] ? q[3] : q[0] === '2019-20' ? 'no tournament was played' : 'missed the tournament') })) }
}
export function homeCourt(H, id) {
  const e = H && H.teams[id]
  if (!e) return null
  return { points: e[0], give_or_take: e[1], home_games: e[2], average_d1_school: H.average, verdict: e[3] === 'above' ? 'one of the toughest places to play' : e[3] === 'below' ? 'one of the easiest places to play' : e[0] >= H.average + 0.8 ? 'probably tougher than most' : e[0] <= H.average - 0.8 ? 'probably easier than most' : 'about average' }
}

const usual = (v) => { const n = Math.round(v); return n ? `${Math.abs(n)}% ${n < 0 ? 'less' : 'more'} than usual` : 'about as usual' }
/** Every card a team has that season: {text: lines, structured: fields, notes}. A file that will not load leaves its card out. */
export async function teamCards({ load, tname, id, s, current, r, nameOf, anyName }) {
  const get = (f) => load(`next/${f}.json`).catch(() => null), now = s === current
  const [Y, H, P, D, W] = await Promise.all([get(`made-${s}`), get('home'), now ? get('portal') : null, now ? get('matchups') : null, now ? get('twins') : null])
  const need = new Set([...(P && P.teams[id] && P.teams[id].men ? objs(P.men_cols, P.teams[id].men).map((m) => m.from_team) : []), ...(D && D.teams[id] ? objs(D.best, D.teams[id].best).map((b) => b.team_id) : [])]), names = new Map(await Promise.all([...need].map(async (x) => [x, await tname(x)])))
  const team = (x) => names.get(x), made = madeOf(Y, r, nameOf), portal = portalOf(P, r, s, anyName, team), slow = slowsDown(D, id), beat = beatThem(D, id, anyName, team), like = likeTeams(W, id, s), home = homeCourt(H, id)
  const text = [], notes = []
  if (made) {
    text.push(`Where the ${signed(made.net)} comes from: ${made.players.map((p) => `${p.name} ${signed(p.points)}`).join(', ')}, everyone else ${signed(made.everyone_else)}${made.not_explained_by_the_men != null ? `, not explained by the men ${signed(made.not_explained_by_the_men)}` : ''}.`)
    if (made.roster_mix.length) text.push(`Who plays: ${made.roster_mix.map((x) => `${x.what} ${x.value} (${x.place})`).join(', ')}.`)
    notes.push('made_of: each man\'s player rating times his share of the minutes; about three teams in four land within 2 points of the team\'s rating. The roster mix is in shares of the minutes, and none of it says who will improve or win in March once you know how good a team is.')
  }
  if (portal) {
    text.push(`The portal class: ${portal.players_from_other_d1_schools} from other D1 schools, ${signed(portal.so_far)} so far, ${signed(portal.expected_here)} expected, ${signed(portal.at_their_old_schools)} at their old schools. ${portal.players.slice(0, 5).map((m) => `${m.name} (${m.from}) ${signed(m.so_far)}, expected ${signed(m.expected)}`).join('; ')}.`)
    notes.push('portal_class: points added to the team\'s rating, how good each man is times how much he plays; zero is an average D1 player. Beating expectation one year says nothing about a school\'s next class.')
  }
  if (slow) {
    text.push(`Who they slow down, next time out, for the same minutes: ${slow.positions.map((q) => `${q.position.toLowerCase()} score ${usual(q.predicted_scoring_pct)} (${ordinal(q.rank_hardest_to_score_on)} hardest of ${q.of}${q.scoring_so_far_pct == null ? '' : `; so far ${usual(q.scoring_so_far_pct)}`})`).join(', ')}.`)
    notes.push('slows_down: against what each player usually gets. The forecast sits closer to zero than what has happened, because a few nights are mostly luck. No defense tested makes one position miss more than another.')
  }
  if (beat && beat.best_nights.length) {
    text.push(`Best nights against them: ${beat.best_nights.slice(0, 3).map((b) => `${b.name}, ${b.team}, ${b.points} points on ${b.date} (game score ${b.game_score.toFixed(1)}, usually ${b.usual_game_score.toFixed(1)})`).join('; ')}.`)
    notes.push('best_nights_against_them: a big night does not mean he has their number; over 15 seasons, men who had one were back to about their usual the next time the teams met.')
  }
  if (like) {
    text.push(`They play most like: ${like.teams.map((q) => `${q.season} ${q.name} (${q.because.join(', ')}; ${q.finish})`).join('; ')}.${like.nobody_very_close ? ' Nobody is very close.' : ''}`)
    notes.push('plays_like: for fun. It was tested, and what the old team did says nothing about March.')
  }
  if (home) {
    text.push(`Home court is worth ${home.points.toFixed(1)} points (give or take ${home.give_or_take.toFixed(1)}; the average D1 school ${home.average_d1_school.toFixed(1)}): ${home.verdict}.`)
    notes.push('home_court: from home games since 2009-10 that were expected to be close. It is home against away, so a team that travels badly looks tougher at home.')
  }
  return { text, notes, structured: { ...(made ? { made_of: made } : {}), ...(portal ? { portal_class: portal } : {}), ...(slow ? { slows_down: slow } : {}), ...(beat ? { best_nights_against_them: beat } : {}), ...(like ? { plays_like: like } : {}), ...(home ? { home_court: home } : {}) } }
}
