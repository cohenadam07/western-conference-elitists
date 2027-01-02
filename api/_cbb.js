// api/_cbb.js — CBB Savant, as answers. One section of the AI connector (api/mcp.js).
//
// It reads the page's own files under /cbb/ (pipeline/college/build.py) and does its arithmetic
// with public/savant-cbb.js, the same copy the page runs, so an answer is the number on the card.
//
// What an answer always says: which pool a percentile is from; when a sample is low; "not tracked"
// (with the season it starts) rather than a zero; the data date; a link to the page. Birthdates,
// Torvik fields and CBBD rows are not in these files, so nothing here can serve them.
//
// Not a function itself: Vercel skips api files that start with an underscore.

import { z } from 'zod'
import { READ_ONLY, SITE, SavantError, ageTenths, day, makeLoader, miss, ordinal, prepare, rank, topTier } from './_core.js'
import { teamCards } from './_cbb-cards.js'
import { CBB_VALUE_SHORT, RATING_KEYS, RATING_SHORT, ratingNotes, valueNotes } from './_value-guide.js'
import '../public/savant-cbb.js'

const M = globalThis.SavantCBB
const C = M.COL
const files = makeLoader('cbb', { what: 'CBB Savant', maxCached: 40, shape: (b) => b && typeof b === 'object' && (b.stats || b.seasons || b.players || b.teams || b.roster || b.rows || Object.keys(b).length) })
const PAGE = `${SITE}/cbb-savant`
const SOURCE = 'CBB Savant, Western Conference Elitists (wcehoops.com)'
const SEASON_RE = /^\d{4}-\d{2}$/
export const POOLS = ['position', 'all', 'high_major', 'conference', 'same_class', 'same_age']
const POOLKEY = { position: 'pos', all: 'all', high_major: 'hm', conference: 'conf', same_class: 'cls', same_age: 'age' }
const TABLES = ['games', 'player_games', 'units', 'possessions']
const SPLIT_COLS = ['games', 'minutes', 'possessions', 'pts_per_poss', 'ts', 'efg', 'fg3', 'ast_per_poss', 'reb_per_poss', 'tov_pct', 'usg', 'stl_pct', 'blk_pct']

const reg = async () => M.withValueWords(await files.load('registry.json'))
const index = () => files.load('index.json')
const search = () => files.load('search.json')
// B224 (Dec 2026): an adjusted value with no raw value is no value. Seasons finished before the pipeline's fix still
// hold them until each is rebuilt (Zach Edey 2023-24: 34.1% from three, 54th percentile, on no attempts), so they are
// taken out as the file is read, as noGhosts() does on the page.
const clean = new WeakSet()
export function noGhosts(doc) {
  if (!doc || clean.has(doc)) return doc
  clean.add(doc)
  for (const v of Object.values(doc.values || {})) {
    for (const [raw, adj] of [['r', 'a'], ['rg', 'ag']]) {
      const r = v[raw], a = v[adj]
      if (r && a) for (let i = 0; i < a.length; i++) if (r[i] == null) a[i] = null
    }
  }
  return doc
}
// The men in their fifth year of college or later, as the page marks them (05a-page.js markYears): years/<season>.json counts the seasons
// he has been in college, and he is listed as a senior or a graduate. Percentile pools still go by the listed class, as on the page.
export function markYears(d, Y) {
  const men = Y && Y.men
  if (men) d.players.forEach((p) => { const n = men[p[C.id]]; if (n && (p[C.cls] === 'Sr' || p[C.cls] === 'Gr')) p.nth = n })
  return d
}
const yearsDoc = (s) => files.load(`years/${s}.json`).catch(() => null)
const nthOf = (cls, n) => (n && (cls === 'Sr' || cls === 'Gr') ? `${n}th year` : cls)
const clsOf = (p) => nthOf(p[C.cls], p.nth)
// Savant value and its words are the page's: the published files still store the older number (savant-cbb.js withSeasonValue).
// An age made up from his class (T-Rank's October 15 stand-in, savant-cbb.js ageOf) is no age: it is taken out here, so no answer and no
// same-age pool can use it. p.filed keeps what the file had, for the rough age.
const real = new WeakSet()
async function seasonDoc(s) {
  const [raw, Y] = await Promise.all([files.load(`s/${s}.json`), yearsDoc(s)])
  const d = markYears(M.withSeasonValue(noGhosts(raw)), Y)
  if (!real.has(d)) { real.add(d); for (const p of d.players) { p.filed = p[C.age]; p[C.age] = M.ageOf(p, s) } }
  return d
}
/** His age on Feb 1 as the page gives it: {age} where his birthday is on file, {about} where it is guessed from his years in college, or neither. */
export function agesOf(p, s, rows) {
  const row = p.slice(); if (p.filed !== undefined) row[C.age] = p.filed
  const age = M.ageOf(row, s)
  return { age: age ?? null, about: age == null ? M.roughAge(row, s, rows || []) : null }
}
const ABOUT_AGE = 'His birthday is not on file, so his age is a guess: 19 as a freshman and a year older each season after. Where the birthday is known, that is within a year 94% of the time.'
const teamsDoc = (s) => files.load(`teams/${s}.json`)
const teamDoc = (s, t) => files.load(`t/${s}/${t}.json`)
const career = (id) => files.load(`p/${String(id).slice(-2)}.json`)
const ctxDoc = (s, t) => files.load(`ctx/${s}/${t}.json`)
const ctxLeague = (s) => files.load(`ctx/${s}/league.json`)
const possDoc = (s, t) => files.load(`pos/${s}/${t}.json`)
// CBB Coaching Savant's two files the College Savant page reads (1.4.0): the head coach of
// record per team-season, and each player's coaches whose systems used players most like him. Optional: if
// they cannot be read, the answer says so and everything else stands.
const cbcs = makeLoader('cbcs', { what: 'CBB Coaching Savant', maxCached: 4, shape: (b) => b && typeof b === 'object' && (b.ts || b.rows) })
const CBCS_PAGE = `${SITE}/cbb-coaching-savant`
const coachUrl = (id, s) => `${CBCS_PAGE}#c=${encodeURIComponent(id)}${s ? `&season=${s}` : ''}`
async function headCoaches(team, s) {
  const L = await cbcs.load('links.json').catch(() => null)
  if (!L) return null
  return (L.ts[`${team}|${s}`] || []).map(([id, name, interim]) => ({ id, name, interim: !!interim, url: coachUrl(id, s) }))
}
async function coachesLikeHim(id) {
  const F = await cbcs.load('player-fits.json').catch(() => null)
  if (!F) return null
  return { label: F.label, coaches: (F.rows[id] || []).map(([c, match]) => ({ id: c, name: F.names[c] || c, match, url: coachUrl(c) })) }
}
export const playerUrl = (id, s) => `${PAGE}#player-${id}${s ? `/${s}` : ''}`
export const teamUrl = (id, s) => `${PAGE}#team-${id}${s ? `/${s}` : ''}`

async function pickSeason(season) {
  const idx = await index()
  const s = season || idx.default_season
  if (!idx.seasons.some((x) => x.season === s)) throw new SavantError(`CBB Savant has ${idx.seasons.map((x) => x.season).join(', ')}. ${s} is not on file yet.`)
  return { s, idx, row: idx.seasons.find((x) => x.season === s) }
}

async function findPlayer(q, season) {
  const d = await search()
  const direct = d.players.find((p) => p[0] === q)
  if (direct) return direct
  const rows = prepare(d.players.map((p) => ({ p, name: p[1] })))
  const hits = topTier(rank(rows, q, (a, b) => String(b.p[3]).localeCompare(a.p[3]) || b.p[5] - a.p[5]))
  if (!hits.length) throw new SavantError(`No men's D1 player found for "${q}". Try cbb_search_players.`)
  if (season && hits.length > 1) {          // two men can share a name: take the one who played that season, the better one if both did
    const doc = await seasonDoc(season)
    const val = (doc.values.value || {}).r || []
    const mins = new Map(doc.players.map((x, i) => [x[C.id], val[i] ?? x[C.min] ?? 0]))   // the better of them
    const inS = hits.filter((h) => mins.has(h.p[0])).sort((a, b) => mins.get(b.p[0]) - mins.get(a.p[0]))
    if (inS.length) return inS[0].p
  }
  return hits[0].p
}
async function findTeam(q) {
  const d = await search()
  const hit = d.teams.find((t) => t[0] === q)
  if (hit) return hit
  // A team answers to its short name ("Oklahoma"), its full name with the mascot ("Oklahoma
  // Sooners", from the newest season's ratings) and its code ("OU").
  const code = String(q).trim().toUpperCase()
  const byCode = d.teams.filter((t) => String(t[2]).toUpperCase() === code)
  if (byCode.length === 1) return byCode[0]
  const full = await fullNames()
  const rows = d.teams.map((t) => ({ t, name: t[1] })).concat(d.teams.filter((t) => full.has(t[0])).map((t) => ({ t, name: full.get(t[0]) })))
  const hits = topTier(rank(prepare(rows), q))
  if (!hits.length) throw new SavantError(`No D1 team found for "${q}".`)
  return hits[0].t
}
let FULL = null
async function fullNames() {              // team id -> "Oklahoma Sooners", from the last full season and the current one (a team that hasn't played yet isn't in the current file)
  if (FULL) return FULL
  const idx = await index()
  const docs = await Promise.all([...new Set([idx.default_season, idx.current])].map((s) => teamsDoc(s).catch(() => ({ teams: [] }))))
  FULL = new Map(docs.flatMap((t) => (t.teams || []).filter((r) => r.full).map((r) => [r.id, r.full])))
  return FULL
}
const tname = async (id) => { const d = await search(); return (d.teams.find((t) => t[0] === id) || [])[1] || 'Non-D1' }
const HIGH_MAJOR = new Set(['2', '4', '7', '8', '21', '23'])         // ACC, Big East, Big Ten, Big 12, Pac-12 while it played, SEC
const confId = (q) => {
  const low = (x) => String(x).toLowerCase().replace(/[^a-z0-9]/g, ''), k = low(q), names = [...Object.entries(CONFS), ...Object.entries(CONF27)]
  return (names.find(([, n]) => low(n) === k) || names.find(([, n]) => low(n).includes(k)) || [null])[0]
}
// A conference's name in the season asked, as the page has it: two took new names for 2026-27 (05a-page.js confName)
const confName = (id, s) => (s >= '2026-27' && CONF27[id]) || CONFS[id] || null
const confNames = (s) => Object.keys(CONFS).map((c) => confName(c, s)).join(', ')
const fullDate = (s, md) => (String(md).length === 5 ? `${+md.slice(0, 2) >= 7 ? s.slice(0, 4) : `20${s.slice(5)}`}-${md}` : md)    // a log's "11-03" in its season
async function prevSeason(s) { const idx = await index(); const all = idx.seasons.map((x) => x.season).sort(); const k = all.indexOf(s); return k > 0 ? all[k - 1] : null }
async function lastTeams(s) {                       // player id -> team id, the season before
  const ps = await prevSeason(s)
  if (!ps) return null
  const d = await seasonDoc(ps)
  return new Map(d.players.map((x) => [x[C.id], x[C.team]]))
}

// ---- answers --------------------------------------------------------------------------
// B59 (Dec 2026): the RAPM note for the season asked. A finished season's said it "firms up as the season goes"
// (Cameron Boozer, 2025-26). index.json says which seasons are over (final); an index from before it said so
// counts every season but the newest as over, and a registry without the finished text keeps the early one.
async function rapmNote(s, R) {
  const idx = await index()
  const e = idx.seasons.find((x) => x.season === s) || {}
  const done = e.final != null ? e.final : s !== idx.current
  return (done && R.rapm_final) || R.rapm_early
}

// B222 (Dec 2026): `value` in the unit the answer states. The files keep points, assists, rebounds and fouls per possession;
// the answer says per 70 (or 100), and `value` gave .4 for a man shown at 28.0.
const inUnit = (st, v, per = 70) => (miss(v) ? null : st.unit === 'per' ? +(v * per).toFixed(4) : +v)

const OPPONENTS_IN = 'the opponents on the floor are already accounted for'
const RATING_IN = 'built from opponent-adjusted stats and team ratings'
const ADJUSTED_WITHIN = { value: 'built from the player rating, which is opponent-adjusted', rapm: OPPONENTS_IN, rapm_o: OPPONENTS_IN, rapm_d: OPPONENTS_IN, prtg: RATING_IN, prtg_o: RATING_IN, prtg_d: RATING_IN }
function statLine(s, r, R, note, per) {
  const b = { key: s.key, label: s.label, group: s.group, context: s.kind === 'context', lower_is_better: s.lower, tracked: r.tracked }
  if (s.key.startsWith('rapm')) b.early = note
  if (s.pool === 'all') b.pool = 'all D1 players, whatever pool was asked for'
  if (!r.tracked) return { ...b, value: null, percentile: null, note: r.reason }
  if (r.fixed && r.fixed.gt) b.garbage_time = r.fixed.gt === 'in' ? 'always in: the garbage-time setting does not change it' : 'always out: the garbage-time setting does not change it'
  // B568 (Dec 2026): Savant value is built from opponent-adjusted stats and RAPM solves for the opponents on the floor, but
  // having no adjusted column of their own they were called "not opponent-adjusted".
  if (r.fixed && r.fixed.adj) b.adjusted = `${ADJUSTED_WITHIN[s.key] || 'not opponent-adjusted'}: the Adjusted setting does not change it`
  if (r.low) return { ...b, value: inUnit(s, r.value, per), shown: r.shown, percentile: null, low_sample: true, sample: r.n, note: 'low sample' }
  const sides = r.sides ? { on_floor_possessions: r.sides.on, off_floor_possessions: r.sides.off } : {}
  return { ...b, value: inUnit(s, r.value, per), shown: r.shown, percentile: r.pct, before_adjustment: r.raw, sample: r.n, ...sides, low_sample: r.settling, likely_to_settle_at: r.likelyShown }
}

async function searchPlayers({ query, limit }) {
  const d = await search()
  const hits = rank(prepare(d.players.map((p) => ({ p, name: p[1] }))), query, (a, b) => String(b.p[3]).localeCompare(a.p[3]))
  const out = []
  for (const h of hits.slice(0, limit)) { const p = h.row.p; out.push({ id: p[0], name: p[1], team: await tname(p[2]), team_id: p[2], latest_season: p[3], position: p[4], url: playerUrl(p[0]) }) }
  return { text: out.length ? out.map((p) => `${p.name}, ${p.team}, ${p.latest_season} (id ${p.id})`).join('\n') : `No match for "${query}".`, structured: { query, total: hits.length, count: out.length, players: out } }
}

// Savant value with its place in the country, and the same number against his own position (savant-cbb.js places). Everyone has a
// value; only a qualified player has a place.
const signed1 = (v) => `${+v >= 0.05 ? '+' : +v <= -0.05 ? '\u2212' : ''}${Math.abs(v).toFixed(1)}`
function valueOf(d, i, at = M.places(d)) {
  const v = (M.seasonValue(d) || [])[i], zero = M.positionAverages(d)?.[d.players[i][C.pos]], w = at(i), pool = M.POS_WORD[d.players[i][C.pos]]
  if (!v) return null
  return {
    value: v.total, rate: v.rate, games: v.gp, possessions: v.poss, full_game_possessions: v.full,
    games_back: v.gp - (d.players[i][C.gp] || 0),      // games the season's table leaves out because the other team's box score is broken
    national_rank: w.top ? { rank: w.top.rank, of: w.top.of, pool: `qualified D1 players, ${d.season}` } : null,
    position_value: zero === undefined ? null : Math.round((v.rate - zero) * v.full / 10) / 10, position_average: zero ?? null,
    position_rank: w.pos ? { rank: w.pos.posRank, of: w.pos.of, position: pool, pool: `qualified D1 ${pool}, ${d.season}` } : null,
  }
}
function valueText(v, pos, season) {
  const one = String(pos || 'player').toLowerCase()
  return `Savant value: ${v.value.toFixed(1)} points over an average D1 player${v.national_rank ? `, ${ordinal(v.national_rank.rank)} of ${v.national_rank.of} qualified D1 players in ${season}` : ', not qualified for a rank'}. That is ${signed1(v.rate)} per 100 possessions (his player rating without its recruiting part) over ${Math.round(v.full_game_possessions)} possessions${v.games_back ? `, counting ${v.games_back} game${v.games_back === 1 ? '' : 's'} his rating and other stats leave out because the box score is incomplete` : ''}.`
    + (v.position_value == null ? '' : ` Against an average D1 ${one}: ${v.position_value.toFixed(1)}${v.position_rank ? `, ${ordinal(v.position_rank.rank)} of ${v.position_rank.of} ${v.position_rank.position}` : ''}.`)
}

// The player rating with its rank (the Player ratings page's own rule, savant-cbb.js ratingRank) and what it is made of.
const RATING_PART = { stocks: 'steals and blocks', team: "his team's strength", minutes: 'role and minutes', recruiting: 'recruiting stars' }
function ratingOf(d, R, i) {
  const at = (key) => { const v = d.values[key] && d.values[key].r[i]; return miss(v) ? null : +v }
  const rating = at('prtg'), st = R.stats.find((x) => x.key === 'prtg')
  if (rating == null || !st) return null
  const k = M.ratingRank(d, i), gp = M.unsettled(d, st, i)
  return { rating, offense: at('prtg_o'), defense: at('prtg_d'), rank: k ? { ...k, pool: `D1 players on at least half their team's minutes, ${d.season}` } : null, unsettled: gp != null, games: d.players[i][C.gp], parts: d.rparts ? Object.fromEntries(Object.entries(d.rparts).map(([key, v]) => [key, v[i]])) : null }
}
function ratingText(v, season) {
  const parts = Object.entries(v.parts || {}).filter(([, x]) => !miss(x) && Math.abs(x) >= 0.05).sort((a, b) => b[1] - a[1]).map(([key, x]) => `${RATING_PART[key] || key} ${signed1(x)}`)
  return `Player rating: ${signed1(v.rating)} points per 100 possessions against an average D1 player at any position (offense ${signed1(v.offense)}, defense ${signed1(v.defense)}), ${v.rank ? `${ordinal(v.rank.rank)} of ${v.rank.of} D1 players on at least half their team's minutes in ${season}` : "no national rank (that takes half his team's minutes)"}.${v.unsettled ? ` UNSETTLED: ${v.games} game${v.games === 1 ? '' : 's'}, and it takes 10.` : ''}${parts.length ? ` Made of ${parts.join(', ')}.` : ''}`
}

// What he has won, as the page's Accolades card says it (05t-night.js WON, wonNow): finished seasons from accolades.json, the season in
// progress worked out here by the same rules. The AP's teams are its voters' and are named as theirs. A conference's award says All-Savant here too: away from the page, "Big Ten Player of
// the Year" would read as the league's own.
export const WON = { p: 'All-Savant Player of the Year', n1: 'All-Savant 1st team', n2: 'All-Savant 2nd team', n3: 'All-Savant 3rd team', fp: 'All-Savant Freshman of the Year', f: 'All-Savant Freshman team', cp: 'All-Savant % Player of the Year', ps: 'All-Savant Co-Player of the Year', fps: 'All-Savant Co-Freshman of the Year', cps: 'All-Savant % Co-Player of the Year', c1: 'All-Savant % 1st team', c2: 'All-Savant % 2nd team', c3: 'All-Savant % 3rd team', a1: 'AP All-American, 1st team', a2: 'AP All-American, 2nd team', a3: 'AP All-American, 3rd team' }
export function wonNow(d, i) {
  const t = M.allAmericans(d), out = [], p = d.players[i], c = p[C.conf], is = (r) => r.i === i
  if (!t) return out
  const won = (k, w, ...conf) => { if (w && w.shared.some(is)) out.push([k + (w.shared.length > 1 ? 's' : ''), ...conf]) }
  won('p', M.playerOfYear(d))
  const n = t.national.findIndex((five) => five.some(is))
  if (n >= 0) out.push([`n${n + 1}`])
  if (p[C.cls] === 'Fr') { won('fp', M.playerOfYear(d, null, 'Fr')); if ((t.cut(null, 'Fr')[0] || []).some(is)) out.push(['f']) }
  if (c) { won('cp', M.playerOfYear(d, c), c); t.cut(c, null).forEach((five, k) => { if (five.some(is)) out.push([`c${k + 1}`, c]) }) }
  return out
}
async function honoursOf(d, i, s) {
  const [A, idx] = await Promise.all([files.load('accolades.json').catch(() => null), index()])
  if (!A) return null
  const list = [...(A.men[d.players[i][C.id]] || [])], now = s === idx.current && !A.seasons.includes(s) ? wonNow(d, i).map((x) => [s, ...x]) : []
  const over = (idx.seasons.find((x) => x.season === s) || {}).final
  return [...list, ...now].sort((a, b) => (a[0] < b[0] ? 1 : a[0] > b[0] ? -1 : 0)).map(([season, key, conf]) => ({ season, key, label: WON[key].replace('%', confName(conf, season) || 'Independent'), ...(season === s && now.length && !over ? { so_far: true } : {}), ...(key[0] === 'a' ? { voted_by: 'AP' } : {}) }))
}

async function profile({ player, season, pool, adjusted, garbage_time, per, group }) {
  const p = await findPlayer(player, season)
  const { s } = await pickSeason(season || p[3])
  const [R, d] = await Promise.all([reg(), seasonDoc(s)])
  const i = d.players.findIndex((x) => x[C.id] === p[0])
  if (i < 0) throw new SavantError(`${p[1]} has no line in ${s}. Try cbb_player_career.`)
  const pl = d.players[i]
  const o = { poolName: POOLKEY[pool], adj: adjusted, gt: garbage_time, per }
  const note = await rapmNote(s, R)
  const rows = R.stats.filter((x) => group === 'all' || x.group.toLowerCase() === group).map((x) => statLine(x, M.row(d, R, x, i, o), R, note, per))
  const pp = M.pool(d, R, i, POOLKEY[pool])
  const label = M.poolLabel(pp, pl, { adj: adjusted, season: s, conf: confName(pl[C.conf], s) })
  const team = await tname(pl[C.team])
  const hon = await honoursOf(d, i, s)
  const val = valueOf(d, i), rating = ratingOf(d, R, i), sched = M.schedule(d, i), conf_ = M.confidence(d, i)
  const T_ = await teamDoc(s, pl[C.team]).catch(() => null)
  const qr = T_ ? ((T_.splits[String(T_.roster.findIndex((r) => r[0] === pl[C.id]))] || {}).quality || []) : []
  const quality = qr.map((r) => ({ split: r[0], ...Object.fromEntries(SPLIT_COLS.map((c, k) => [c, r[k + 1]])) }))
  const cr = await career(pl[C.id]).then((x) => x[pl[C.id]]).catch(() => null)
  const years = agesOf(pl, s, cr && cr.r)
  const cs = cr ? (cr.r.find((r) => r.s === s && r.t === pl[C.team]) || cr.r.find((r) => r.s === s)) : null
  const comps = cs ? (cs.cmp || []).map((x) => ({ id: x[0], name: x[1], season: x[2], match: Math.round(x[4] * 100), url: playerUrl(x[0], x[2]) })) : []
  const like = await coachesLikeHim(pl[C.id])
  const lines = [`${pl[C.name]}, ${team}, ${s}. ${pl[C.pos] || 'position unknown'}, ${clsOf(pl) || 'class not on file'}, ${years.age != null ? `age ${ageTenths(years.age).toFixed(1)} on Feb 1` : years.about != null ? `about ${years.about} years old (${ABOUT_AGE[0].toLowerCase()}${ABOUT_AGE.slice(1, -1)})` : 'age not on file'}.`, `Percentiles ${label} (${pp.ids.length} players).${pp.widened ? ` ${pp.widened}.` : ''} Rates per ${per} possessions.`]
  for (const r of rows) lines.push(r.tracked ? `${r.label}${r.context ? ' (context)' : ''}: ${r.shown ?? '—'}${r.percentile == null ? (r.note ? ` (${r.note})` : '') : `, ${ordinal(r.percentile)} percentile${r.pool ? ' of all D1 players' : ''}`}${r.likely_to_settle_at ? `, likely to settle at ${r.likely_to_settle_at}` : ''}${r.on_floor_possessions != null ? ` (${r.on_floor_possessions} possessions on the floor, ${r.off_floor_possessions} off)` : ''}` : `${r.label}: ${r.note}`)
  if (rows.some((r) => r.early)) lines.push(`RAPM: ${note}`)
  if (rating) lines.push(ratingText(rating, s), RATING_SHORT)
  if (val) lines.push(valueText(val, pl[C.pos], s), CBB_VALUE_SHORT)
  if (sched) lines.push(`${sched.text}.`)
  if (conf_) lines.push(`Adjustment confidence: ${conf_.text}.`)
  if ((pl[C.gp] || 0) < 5 && s === (await index()).seasons.map((x) => x.season).sort().slice(-1)[0]) lines.splice(2, 0, `EARLY SEASON: ${pl[C.gp] || 0} game${pl[C.gp] === 1 ? '' : 's'} played. Percentiles this early are noise; judge him on last season until about 10 games.`)
  if (comps.length) lines.push(`Nearest comparable player-seasons (match out of 100, as on the page; same position, about the same age): ${comps.map((x) => `${x.name} ${x.season} (${x.match})`).join(', ')}.`)
  if (hon === null) lines.push('Accolades could not be read just now.')
  else if (hon.length) lines.push(`Accolades (All-Savant goes by Savant value, no votes; AP All-Americans are picked by the AP's voters): ${hon.map((h) => `${h.label} ${h.season}${h.so_far ? ' so far' : ''}`).join(', ')}.`)
  if (like && like.coaches.length) lines.push(`Coaches who used players like him (CBB Coaching Savant, match out of 100, as on the page): ${like.coaches.map((c) => `${c.name} (${c.match ?? '—'})`).join(', ')}. ${like.label} Detail: cbb_coaching_fit.`)
  else if (!like) lines.push('Coaches who used players like him: CBB Coaching Savant could not be read just now.')
  if (d.tier === 'box') lines.push(`${s} is a box-score season: shot zones, lineups, on/off and RAPM are not tracked.`)
  lines.push(`Data through ${day(d.through)}. ${playerUrl(pl[C.id], s)}`)
  return { text: lines.join('\n'), structured: { player: { id: pl[C.id], name: pl[C.name], team, team_id: pl[C.team], position: pl[C.pos], class: clsOf(pl), age_feb_1: years.age, ...(years.about != null ? { age_about: years.about } : {}), height_in: pl[C.ht], weight_lb: pl[C.wt], hometown: pl[C.home], recruit: pl[C.rrank] ? { stars: pl[C.stars], rank: pl[C.rrank], high_school: pl[C.hs] } : null, games: pl[C.gp], minutes: pl[C.min], qualified: !!pl[C.qual], url: playerUrl(pl[C.id], s) }, season: s, tier: d.tier || 'full', pool: { name: label, players: pp.ids.length, widened: pp.widened }, per, stats: rows, player_rating: rating, savant_value: val, honours: hon || [], schedule_strength: sched, adjustment_confidence: conf_, quality_splits: quality, comps, coaches_like_him: like, notes: [rating && RATING_SHORT, rating && rating.unsettled && `The player rating is unsettled: ${rating.games} game${rating.games === 1 ? '' : 's'}, and it takes 10.`, val && CBB_VALUE_SHORT, years.about != null && ABOUT_AGE, hon === null && 'Accolades could not be read just now.'].filter(Boolean), data_through: day(d.through), source: SOURCE } }
}

// His player rating, Savant value and All-Savant team for every season, as the page's Career tab has them. The site's build writes them small
// (scripts/lib/cbb-careers.mjs, men with two seasons or more); without that file the same lines are made here from the season tables.
async function careerLines(id, seasons, R) {
  const built = await files.load(`career/${String(id).slice(-2)}.json`).then((f) => (f.men || {})[id]).catch(() => null)
  const prtg = R.stats.find((x) => x.key === 'prtg'), out = {}
  for (const s of new Set(seasons)) {
    if (built && built[s]) { out[s] = built[s]; continue }
    const d = await seasonDoc(s).catch(() => null), i = d ? d.players.findIndex((x) => x[C.id] === id) : -1
    if (i >= 0 && prtg) out[s] = M.careerRows(d, prtg)(i)
  }
  return out
}

async function playerCareer({ player }) {
  const p = await findPlayer(player)
  const c = (await career(p[0]))[p[0]]
  const R = await reg()
  const by = Object.fromEntries(R.stats.map((s) => [s.key, s]))
  const listed = c.r.map((r) => r.s)
  const [lines_, Y] = await Promise.all([careerLines(p[0], listed, R), Promise.all(c.r.map((r) => (r.c === 'Sr' || r.c === 'Gr' ? yearsDoc(r.s) : null)))])
  const seasons = []
  for (const [k, r] of c.r.entries()) {
    const v = { ...r.v }, L = lines_[r.s]
    delete v.value; delete v.prtg          // the career file still holds the older Savant value; both numbers are given below with their national ranks
    seasons.push({
      season: r.s, team: await tname(r.t), team_id: r.t, position: r.p, class: nthOf(r.c, Y[k] && (Y[k].men || {})[p[0]]), games: r.g, minutes: r.m, transferred: seasons.length > 0 && seasons[seasons.length - 1].team_id !== r.t,
      player_rating: L && L[0] != null ? { rating: L[0], rank: L[1] || null, unsettled: L[4] != null } : null, savant_value: L && L[2] != null ? { value: L[2], national_rank: L[3] || null } : null, all_savant_team: (L && L[5]) || null,
      stats: Object.fromEntries(Object.entries(v).map(([key, x]) => [key, { value: inUnit(by[key], x[0]), shown: M.display(by[key], x[0], 70), percentile: x[1] }])), comps: (r.cmp || []).map((x) => ({ id: x[0], name: x[1], season: x[2], match: Math.round(x[4] * 100) })),
    })
  }
  const RANKS = "Player rating ranks men on at least half their team's minutes; Savant value ranks qualified men. Both are national."
  const lines = [`${c.b[0]}: ${seasons.map((s) => `${s.season} ${s.team}${s.transferred ? ' (transfer)' : ''}`).join('; ')}. Percentiles vs D1 at position, per season, adjusted where the stat has it. ${RANKS}`]
  for (const s of seasons) {
    const own = [s.player_rating && `player rating ${signed1(s.player_rating.rating)}${s.player_rating.rank ? ` (${ordinal(s.player_rating.rank)})` : ''}${s.player_rating.unsettled ? ', unsettled' : ''}`, s.savant_value && `Savant value ${s.savant_value.value.toFixed(1)}${s.savant_value.national_rank ? ` (${ordinal(s.savant_value.national_rank)})` : ''}`, s.all_savant_team && `All-Savant ${ordinal(s.all_savant_team)} team`]
    lines.push(`${s.season}${s.class ? `, ${s.class}` : ''}: ${[`${s.games} games`, ...own, ...Object.entries(s.stats).filter(([, v]) => v.percentile != null).map(([k, v]) => `${by[k].label} ${v.shown} (${ordinal(v.percentile)})`)].filter(Boolean).join(', ')}`)
    if (s.comps.length) lines.push(`  Nearest comparable player-seasons (match out of 100): ${s.comps.map((x) => `${x.name} ${x.season} (${x.match})`).join(', ')}`)
  }
  lines.push(playerUrl(p[0]))
  return { text: lines.join('\n'), structured: { player: { id: p[0], name: c.b[0], url: playerUrl(p[0]) }, pool: `vs D1 at position, adjusted where the stat has it, same season. ${RANKS}`, seasons } }
}

async function playerSplits({ player, season }) {
  const p = await findPlayer(player, season)
  const { s } = await pickSeason(season || p[3])
  const d = await seasonDoc(s)
  const row = d.players.find((x) => x[C.id] === p[0])
  if (!row) throw new SavantError(`${p[1]} has no line in ${s}.`)
  const T = await teamDoc(s, row[C.team])
  const ix = T.roster.findIndex((r) => r[0] === p[0])
  const sp = T.splits[String(ix)] || {}
  const splits = Object.fromEntries(Object.entries(sp).map(([k, rows]) => [k, rows.map((r) => ({ split: r[0], ...Object.fromEntries(SPLIT_COLS.map((c, i) => [c, r[i + 1]])) }))]))
  const names = new Map((await search()).teams.map((t) => [t[0], t[1]]))
  const games = (T.log[String(ix)] || []).map((g) => ({ gid: g[0], date: fullDate(s, g[1]), opponent_id: g[2], opponent: g[22] ? 'Non-D1' : names.get(g[2]) || 'Non-D1', home: !!g[3], neutral: !!g[4], team_pts: g[5], opp_pts: g[6], min: g[7], pts: g[8], fgm: g[9], fga: g[10], fg3m: g[11], fg3a: g[12], ftm: g[13], fta: g[14], reb: g[15], ast: g[16], tov: g[17], stl: g[18], blk: g[19], pf: g[20], non_d1: !!g[22], postseason: !!g[23] }))
  const rule = `D1 opponents; no percentiles on splits; NET quads ${sp.quad ? 'by venue' : 'not tracked this season'}`
  const notes = [`${rule}.`]
  const lines = [`${row[C.name]}, ${s} splits (${rule}).`]
  for (const [k, rows] of Object.entries(splits)) lines.push(`${k}: ${rows.map((r) => `${r.split} ${r.games}g, ${(r.pts_per_poss * 70).toFixed(1)} pts/70, ${r.ts == null ? 'no shots' : `${r.ts}% TS`}`).join('; ')}`)
  const cx = await ctxDoc(s, row[C.team]).catch(() => null)
  const me = cx && cx.pbp ? (cx.players || {})[row[C.id]] : null
  const context = me ? {
    shot_clock: Object.fromEntries(Object.entries(me.clock || {}).map(([k, v]) => [k, { fga: v[0], fgm: v[1], efg: v[0] ? Math.round(500 * v[2] / v[0]) / 10 : null }])),
    clutch_shooting: me.clutch_fg ? { fga: me.clutch_fg[0], fgm: me.clutch_fg[1], efg: me.clutch_fg[0] ? Math.round(500 * me.clutch_fg[2] / me.clutch_fg[0]) / 10 : null } : null,
    clutch_on_floor: me.clutch_on ? { own_poss: me.clutch_on[0], own_pts: me.clutch_on[1], opp_poss: me.clutch_on[2], opp_pts: me.clutch_on[3], net_per_100: me.clutch_on[0] && me.clutch_on[2] ? Math.round(10 * (100 * me.clutch_on[1] / me.clutch_on[0] - 100 * me.clutch_on[3] / me.clutch_on[2])) / 10 : null } : null,
    after_timeout: me.ato_fg ? { fga: me.ato_fg[0], fgm: me.ato_fg[1] } : null,
  } : null
  if (context) {
    notes.push('shot_clock is estimated from when each possession began; clutch is the last 5 minutes within 5.')
    if (context.clutch_shooting && context.clutch_shooting.fga < 20) notes.push(`Clutch shooting is a small sample: ${context.clutch_shooting.fga} attempts.`)
    lines.push(`Shot clock (estimated from possession start): ${Object.entries(context.shot_clock).map(([k, v]) => `${CLOCK_LABEL[k]} ${v.fga} FGA, ${v.efg ?? '—'}% eFG`).join('; ')}.`)
    if (context.clutch_shooting) lines.push(`Clutch (last 5 min within 5): ${context.clutch_shooting.fgm}/${context.clutch_shooting.fga} FG${context.clutch_on_floor && context.clutch_on_floor.net_per_100 != null ? `; team ${context.clutch_on_floor.net_per_100 > 0 ? '+' : ''}${context.clutch_on_floor.net_per_100} per 100 with him on the floor over ${context.clutch_on_floor.own_poss + context.clutch_on_floor.opp_poss} possessions` : ''}${context.clutch_shooting.fga < 20 ? ' (small sample)' : ''}.`)
  }
  if (games.length) lines.push(`Game log (${games.length}): ${games.slice(-8).map((g) => `${g.date} ${g.home ? 'vs' : g.neutral ? 'vs' : 'at'} ${g.opponent} ${g.pts} pts, ${g.min} min`).join('; ')}${games.length > 8 ? '; the full log is in games' : ''}.`)
  lines.push(playerUrl(p[0], s))
  return { text: lines.join('\n'), structured: { player: { id: row[C.id], name: row[C.name], url: playerUrl(row[C.id], s) }, season: s, splits, context, games, notes, data_through: day(d.through) } }
}

// Starters or the bench, as the pages' own menu has it (connector 3.18.0): who is which comes from the file every build makes from the
// starting five in each game log (scripts/lib/cbb-roles.mjs). A man in neither list has too many games whose box score doesn't name them.
export const ROLES = ['starters', 'bench']
const ROLE_WORDS = { starters: 'Starters started at least half of their games.', bench: 'Bench means he came off the bench in more games than he started.' }
async function roleSplit(s, d, role) {
  if (!role) return null
  const R = await files.load(`roles/${s}.json`).catch(() => null)
  if (!R || !R.start) throw new SavantError(R && R.why ? `Starters and bench can't be told apart in ${s}: ${R.why[0].toLowerCase()}${R.why.slice(1)}` : `Which players start is not on file for ${s} right now.`)
  const men = role === 'bench' ? R.bench : R.start, out = d.players.filter((p) => p[C.qual] && !R.start[p[C.id]] && !R.bench[p[C.id]]).length
  return { role, has: (id) => !!men[id], started: (id) => (men[id] ? { started: men[id][0], of_games: men[id][1] } : {}), say: (x) => (x.of_games ? `, started ${x.started} of ${x.of_games}` : ''), note: `${ROLE_WORDS[role]}${out ? ` ${out.toLocaleString('en-US')} ${out === 1 ? 'player is' : 'players are'} left out: too many of their box scores don't name the starters.` : ''}` }
}

async function leaderboard({ stat, season, position, min_possessions, min_sample, offset = 0, adjusted, garbage_time, per, limit, conference, level, class: cls, team, transfers_only, returning_only, role }) {
  const R = await reg()
  const st = R.stats.find((x) => x.key === stat)
  if (!st) throw new SavantError(`Unknown stat "${stat}". savant_dictionary (sport cbb, table stats) lists them.`)
  const { s } = await pickSeason(season)
  const d = await seasonDoc(s)
  const c = M.column(d, st.key, { adj: adjusted, gt: garbage_time })
  // B218 (Dec 2026): the page's own rule (savant-cbb.js row()): a season before the stat's start did not track it, even where
  // the file has a column for it. Shots at the rim read 0.0 for all 3,340 players of 2015-16, ranked first to last.
  if (s < st.start) throw new SavantError(`${st.label} is not tracked in ${s}; from ${st.start}.`)
  if (!d.values[st.key]) throw new SavantError(`${st.label} is not in the ${s} numbers yet; it comes with the season's next update.`)
  if (!c || !c.some((v) => !miss(v))) throw new SavantError(`${st.label} is not tracked in ${s}.`)
  const cid = conference ? confId(conference) : null
  if (conference && !cid) throw new SavantError(`No conference matches "${conference}". Try one of: ${confNames(s)}.`)
  const tid = team ? (await findTeam(team))[0] : null
  const before = transfers_only || returning_only ? await lastTeams(s) : null
  if ((transfers_only || returning_only) && !before) throw new SavantError(`${s} is the first season on file, so transfers can't be told apart.`)
  const ro = await roleSplit(s, d, role)
  // Big was a group of its own until Dec 2026; asking for it now gives the two it became
  const groups = position === 'Big' ? ['Forward', 'Center', 'Big'] : [position]
  const ids = []
  /* B102/B107: the samples that go with the toggle, and nobody ranked on a rate with no attempts behind it
     (a "63.3% on 0 2PA" row was an opponent-adjusted value with an empty sample under it). */
  const smp = (name) => (garbage_time && d.samples[name + '_g']) || d.samples[name] || []
  const possA = smp('poss'), ownA = st.sample ? M.samples(d, st, st.sample, garbage_time) || [] : null
  /* 1.7.0: a stat with its own floor counts that floor's unit, not the one it settles on */
  const ownUnit = st.floor_unit || st.sample_unit
  /* The player rating is ranked as the site's Player ratings page ranks it: men on at least half their team's minutes, no
     possession floor. A list of one team shows all its players. */
  const isRating = RATING_KEYS.includes(st.key), half = isRating && !tid
  /* And Savant value as the page's list ranks it: every qualified man, ties sharing a rank. Asking for a floor of possessions replaces that. */
  const isValue = st.key === 'value', listed = isValue && !tid && min_possessions === undefined
  min_possessions = min_possessions ?? (isRating || isValue ? 0 : 300)
  for (let i = 0; i < d.players.length; i++) {
    if (miss(c[i]) || (possA[i] || 0) < min_possessions) continue
    if (half && !M.rated(d, i, st.key)) continue
    if (listed && !d.players[i][C.qual]) continue
    if (ownA && !((ownA[i] || 0) > 0)) continue
    if (min_sample && ownA && (ownA[i] || 0) < min_sample) continue
    if (position !== 'all' && !groups.includes(d.players[i][C.pos])) continue
    const P = d.players[i]
    if (cid && String(P[C.conf]) !== cid) continue
    if (level === 'high_major' && !HIGH_MAJOR.has(String(P[C.conf]))) continue
    if (level === 'mid_major' && HIGH_MAJOR.has(String(P[C.conf]))) continue
    if (cls && (P.nth ? '5th' : P[C.cls]) !== cls) continue      // as the page's class buttons: a man past his fourth year is under 5th only
    if (tid && P[C.team] !== tid) continue
    if (ro && !ro.has(P[C.id])) continue
    if (transfers_only && !(before.has(P[C.id]) && before.get(P[C.id]) !== P[C.team])) continue
    if (returning_only && before.get(P[C.id]) !== P[C.team]) continue
    if (st.key.startsWith('rapm') && (d.samples.rapm_n[i] || 0) < R.rapm_min) continue
    if (st.floor && ((ownA && ownA[i]) || 0) < st.floor) continue
    ids.push(i)
  }
  ids.sort((a, b) => (st.lower ? c[a] - c[b] : c[b] - c[a]) || (isValue ? (String(d.players[a][C.id]) < String(d.players[b][C.id]) ? -1 : 1) : 0))
  const rows = []
  for (const [k0, i] of ids.slice(offset, offset + limit).entries()) {
    const k = k0 + offset
    const p = d.players[i]
    const r = M.row(d, R, st, i, { poolName: position === 'all' ? 'all' : 'pos', adj: adjusted, gt: garbage_time, per })
    rows.push({ rank: 1 + (isValue ? ids.findIndex((j) => c[j] === c[i]) : k), id: p[C.id], name: p[C.name], team: await tname(p[C.team]), conference: confName(p[C.conf], s), class: clsOf(p), ...(before ? { last_season_team: before.has(p[C.id]) ? await tname(before.get(p[C.id])) : null } : {}), position: p[C.pos], ...(ro ? ro.started(p[C.id]) : {}), ...(st.sample && ownUnit && ownA ? { sample: ownA[i], sample_unit: ownUnit } : {}), value: inUnit(st, c[i], per), shown: M.display(st, c[i], per), percentile: r.pct ?? null, ...(isRating ? { minutes_share: d.values.min_share?.r[i] ?? null, unsettled: M.unsettled(d, st, i) != null } : {}), url: playerUrl(p[C.id], s) })
  }
  const unit = st.unit === 'per' ? ` per ${per} possessions` : ''
  const pool = `${st.pool === 'all' && position !== 'all' ? `${position} only, percentiles vs all D1 players` : `vs D1 ${position === 'all' ? 'players' : position === 'Big' ? 'forwards and centers, each at his own position' : `${position.toLowerCase()}s`}`}, ${adjusted && M.hasAdj(d, st.key) ? 'opponent-adjusted' : M.hasAdj(d, st.key) ? 'raw' : ADJUSTED_WITHIN[st.key] || 'as computed (no separate opponent-adjusted version)'}, ${s}`
  const early = st.key.startsWith('rapm') ? await rapmNote(s, R) : null
  const about = [...(ro ? [ro.note] : []), ...(st.key === 'value' ? valueNotes('cbb') : isRating ? ratingNotes() : [])]
  const floor = half ? `players on at least half their team's minutes${min_possessions ? `, min ${min_possessions} possessions` : ''}` : isValue && !min_possessions ? tid ? 'every player with a value' : `qualified players (at least ${Math.round(R.qual_min_share * 100)}% of their team's minutes)` : `min ${min_possessions} possessions`
  const only = [cid && confName(cid, s), level && level !== 'all' && level.replace('_', '-'), cls === '5th' ? '5th year or later' : cls, tid && (await tname(tid)), transfers_only && 'transfers (new school this season)', returning_only && 'returning to the same school', ro && (role === 'bench' ? 'bench players' : 'starters')].filter(Boolean)
  return { text: [`${st.label}${unit} leaders, ${pool}, ${floor}${min_sample && ownUnit ? `, min ${min_sample} ${ownUnit}` : ''}${only.length ? `; only ${only.join(', ')}` : ''} (${ids.length} players)${only.length ? '. Percentiles stay against the full pool' : ''}:`, ...rows.map((r) => `${r.rank}. ${r.name}, ${r.team} (${r.conference || 'D1'}, ${r.class || '?'}${r.last_season_team && r.last_season_team !== r.team ? `, from ${r.last_season_team}` : ''}${ro ? ro.say(r) : ''}): ${r.shown}${r.sample != null ? ` on ${Math.round(r.sample)} ${r.sample_unit}` : ''}${r.percentile == null ? '' : `, ${ordinal(r.percentile)} percentile`}${r.unsettled ? ', unsettled' : ''}`), ...(early ? [`RAPM: ${early}`] : []), ...about, `Data through ${day(d.through)}. ${PAGE}#${isValue ? 'savant-value' : st.key === 'prtg' ? 'ratings' : `leaders/${st.key}`}`].join('\n'), structured: { stat: st.key, label: st.label, ...(unit ? { per } : {}), season: s, pool, players: ids.length, offset, ...(offset + rows.length < ids.length ? { next_offset: offset + rows.length } : {}), rows, data_through: day(d.through), ...(early ? { early } : {}), ...(about.length ? { notes: about } : {}) } }
}

const CONFS = { 1: 'America East', 2: 'ACC', 3: 'A-10', 4: 'Big East', 5: 'Big Sky', 6: 'Big South', 7: 'Big Ten', 8: 'Big 12', 9: 'Big West', 10: 'CAA', 11: 'CUSA', 12: 'Ivy', 13: 'MAAC', 14: 'MAC', 16: 'MEAC', 18: 'MVC', 19: 'NEC', 20: 'OVC', 21: 'Pac-12', 22: 'Patriot', 23: 'SEC', 24: 'SoCon', 25: 'Southland', 26: 'SWAC', 27: 'Sun Belt', 29: 'WCC', 30: 'WAC', 44: 'Mountain West', 45: 'Horizon', 46: 'ASUN', 49: 'Summit', 57: 'Great West', 62: 'American' }
const CONF27 = { 13: 'Metro', 30: 'UAC' }
export const ALL_SAVANT = ['first', 'second', 'third', 'conference', 'freshman', 'player_of_the_year']

// The All-Savant teams and Player of the Year, by the page's own rules (savant-cbb.js allAmericans, playerOfYear): the country, or one conference.
const NATIONAL = { first: 0, second: 1, third: 2 }
const POY_RULE = `The most Savant value, points over an average D1 player, at any position. When others are within ${Math.round(100 * M.POY_CLOSE)}% of the top total, it goes to whoever of them was better per possession; it is shared only when that man and another of them are less than a point apart.`
async function allSavant({ season, team, conference, role }) {
  const { s, idx } = await pickSeason(season)
  const d = await seasonDoc(s), t = M.allAmericans(d), P = d.players
  if (!t) throw new SavantError(`${s} has no player ratings, so no teams.`)
  if (team === 'conference' && !conference) throw new SavantError(`Name a conference: ${Object.keys(t.conference).map((c) => confName(c, s) || c).join(', ')}.`)
  const cid = conference ? confId(conference) : null
  if (conference && !(cid && t.conference[cid])) throw new SavantError(`No conference matches "${conference}" in ${s}.`)
  const poy = team === 'player_of_the_year', who = `All-Savant ${cid ? `${confName(cid, s)} ` : ''}${role === 'bench' ? 'Bench ' : role ? 'Starters ' : ''}`, zero = t.zero
  // starters only or the bench only: the page picks its teams from those men alone (05g-seasons.js vAllSavant)
  const ro = await roleSplit(s, d, role), fr = team === 'freshman', from = ro ? (p) => ro.has(p[C.id]) && (!fr || (p[C.cls] === 'Fr' && !p.nth)) : fr ? 'Fr' : null
  const w = poy || fr ? M.playerOfYear(d, cid, from) : null
  const rows = poy ? (w ? w.shared : null) : fr ? t.cut(cid, from)[0] : cid || ro ? t.cut(cid, from)[NATIONAL[team] || 0] : t.national[NATIONAL[team]]
  const label = poy ? `${who}${w && w.shared.length > 1 ? 'Co-Players' : 'Player'} of the Year` : `${who}${team === 'freshman' ? 'Freshman' : team === 'conference' ? 'first' : team} team`
  if (!rows || !rows.length) throw new SavantError(`${label}: there is none in ${s}, not enough qualified players${cid ? ' in the conference' : ''}.`)
  const all = M.seasonValue(d)
  const man = (i) => ({ id: P[i][C.id], name: P[i][C.name], savant_value: all[i].total, rate: all[i].rate })
  const players = []
  for (const r of rows) {
    const p = P[r.i]
    players.push({ id: p[C.id], name: p[C.name], team: await tname(p[C.team]), team_id: p[C.team], position: p[C.pos], class: clsOf(p), ...(ro ? ro.started(p[C.id]) : {}), ...(poy ? { rate: all[r.i].rate } : { position_value: r.total, position_rank: r.posRank }), savant_value: all[r.i].total, filled_seat: !!r.filled, url: playerUrl(p[C.id], s) })
  }
  const close = poy && w.close ? w.close.map((r) => man(r.i)) : null, fresh = team === 'freshman' && w ? w.shared.map((r) => man(r.i)) : null
  const final = !!(idx.seasons.find((x) => x.season === s) || {}).final
  const status = final ? 'final' : `standing so far, through ${day(d.through)}`
  const basis = `${poy ? POY_RULE : 'Picked by Savant value against an average D1 player at his own position.'} No votes${poy ? '' : "; these are not the AP's teams"}. The model's view, not a verdict.`
  const lines = [`${label}, ${s} (${status}). ${basis}`, ...players.map((p) => `${p.position}: ${p.name}, ${p.team}${ro ? ro.say(p) : ''}, ${(p.position_value ?? p.savant_value).toFixed(1)}${poy ? ` (${signed1(p.rate)} per 100 possessions)` : ` (Savant value ${p.savant_value.toFixed(1)})`}${p.filled_seat ? ' (filled seat: nobody left at the position)' : ''}`)]
  if (close) lines.push(`Within ${Math.round(100 * M.POY_CLOSE)}% of the top total: ${close.map((x) => `${x.name} ${x.savant_value.toFixed(1)} (${signed1(x.rate)} per 100)`).join(', ')}. A gap that small is too close to call by the total alone.`)
  if (fresh) lines.push(`${who}${fresh.length > 1 ? 'Co-Freshmen' : 'Freshman'} of the Year: ${fresh.map((x) => `${x.name}, Savant value ${x.savant_value.toFixed(1)}`).join('; ')}.`)
  const about = [...(ro ? [ro.note] : []), ...valueNotes('cbb')]
  lines.push(...about, `${PAGE}#all-savant`)
  return { text: lines.join('\n'), structured: { season: s, team, ...(cid ? { conference: confName(cid, s) } : {}), label, final, so_far: !final, players, ...(close ? { close } : {}), ...(fresh ? { freshman_of_the_year: fresh } : {}), notes: [...(final ? [] : [`${status[0].toUpperCase()}${status.slice(1)}.`]), basis, ...about], position_averages: zero, default_season: idx.default_season } }
}

// best-first direction for each rankable team column (true = lower is better for the team)
const TEAM_SORTS = { net: false, adjo: false, adjd: true, market: false, bpi: false, luck: false, sos: false, tempo: false, efg: false, oefg: true, tov: true, otov: false, orb: false, drb: false, ftr: false, oftr: true, rim: false, mid: false, three: false, orim: false, omid: false, othree: false }
const TEAM_LABEL = { net: 'adjusted net', adjo: 'adjusted offense', adjd: 'adjusted defense (lower is better)', market: 'the market', bpi: 'BPI', luck: 'luck (wins above expected)', sos: 'strength of schedule', tempo: 'pace', efg: 'eFG%', oefg: 'eFG% allowed (lower is better)', tov: 'turnover rate (lower is better)', otov: 'turnovers forced', orb: 'offensive rebound %', drb: 'defensive rebound %', ftr: 'free-throw rate', oftr: 'free-throw rate allowed (lower is better)', rim: 'share of shots at the rim', mid: 'paint and mid-range: share of shots that are twos away from the rim', three: 'share of shots from three', orim: 'share of opponent shots at the rim', omid: 'paint and mid-range allowed: share of opponent shots that are twos away from the rim', othree: 'share of opponent shots from three' }
async function teamRankings({ season, limit, sort, conference, level, ascending }) {
  const { s } = await pickSeason(season)
  const t = await teamsDoc(s)
  const cid = conference ? confId(conference) : null
  if (conference && !cid) throw new SavantError(`No conference matches "${conference}". Try one of: ${confNames(s)}.`)
  const low = TEAM_SORTS[sort]
  if (!t.teams.some((r) => r[sort] != null)) {      // B218: say so, and from when; it ranked nobody "among all 0"
    let first = null
    for (const x of (await index()).seasons.map((x) => x.season).sort()) {
      const doc = await teamsDoc(x).catch(() => null)
      if (doc && doc.teams.some((r) => r[sort] != null)) { first = x; break }
    }
    const what = TEAM_LABEL[sort].split(/ \(|: /)[0]
    throw new SavantError(`${what[0].toUpperCase()}${what.slice(1)} is not tracked in ${s}${first && first > s ? `; from ${first}` : ''}.`)
  }
  const best = t.teams.filter((r) => r[sort] != null).slice().sort((a, b) => (low ? a[sort] - b[sort] : b[sort] - a[sort]))
  const d1 = new Map(best.map((r, i) => [r.id, 1 + best.filter((x) => (low ? x[sort] < r[sort] : x[sort] > r[sort])).length]))
  const all = ascending ? best.slice().reverse() : best
  const pool = all.filter((r) => (!cid || String(r.conf) === cid) && (level !== 'high_major' || HIGH_MAJOR.has(String(r.conf))) && (level !== 'mid_major' || !HIGH_MAJOR.has(String(r.conf))))
  const rows = pool.slice(0, limit)
  const scope = [cid && confName(cid, s), level && level !== 'all' && level.replace('_', '-')].filter(Boolean).join(', ')
  return { text: [`D1 teams, ${s}, by ${TEAM_LABEL[sort]}, ${ascending ? 'worst' : 'best'} first${scope ? `; only ${scope} (${pool.length} teams)` : ''}. "D1 rank" is among all ${all.length}:`, ...rows.map((r, i) => `${i + 1}. ${r.name} (${confName(r.conf, s) || 'D1'}) ${r.w}-${r.l}: ${TEAM_LABEL[sort].split(' (')[0]} ${r[sort]} (D1 rank ${d1.get(r.id)}); net ${r.net}, off ${r.adjo}, def ${r.adjd}`), `${PAGE}#teams`].join('\n'), structured: { season: s, sort, conference: cid ? confName(cid, s) : null, level: level || 'all', teams: rows.map((r) => ({ ...r, conference: confName(r.conf, s), d1_rank: d1.get(r.id) })) } }
}

async function teamProfile({ team, season }) {
  const t = await findTeam(team)
  const { s } = await pickSeason(season)
  const [tb, T, d] = await Promise.all([teamsDoc(s), teamDoc(s, t[0]), seasonDoc(s).catch(() => null)])
  const r = tb.teams.find((x) => x.id === t[0])
  if (!r) throw new SavantError(`${t[1]} has no line in ${s}.`)
  // each man's Savant value with its place in the country, as the page's roster shows it, and his place at his position
  const byId = {}, at = d && M.places(d), all = d && M.seasonValue(d)
  if (d) d.players.forEach((p, i) => { byId[p[M.COL.id]] = i })
  const roster = T.roster.map((x) => {
    const i = d ? byId[x[0]] : undefined, V = i === undefined ? null : all && all[i], w = V && at(i), pool = M.POS_WORD[x[2]]
    return { id: x[0], name: x[1], position: x[2], class: i === undefined ? x[3] : clsOf(d.players[i]), minutes: x[4], savant_value: V ? V.total : null,
      national_rank: w && w.top ? { rank: w.top.rank, of: w.top.of, pool: `qualified D1 players, ${s}` } : null,
      position_rank: w && w.pos ? { rank: w.pos.posRank, of: w.pos.of, position: pool, pool: `qualified D1 ${pool}, ${s}` } : null,
      savant_value_note: V && !w.top ? 'under the qualifier: a value but no rank' : null }
  })
  // 1.5.0: a D1 rank on every team stat, from the page's own rule (savant-cbb.js teamRanks)
  const RK = M.teamRanks(tb, r)
  const allRanks = Object.fromEntries(Object.entries(RK).map(([k, x]) => [k, { value: x.value, rank: x.rank, of: x.of, first_is: x.dir === 'high' || x.dir === 'low' ? (x.word || 'best') : (x.word === 'most' ? 'most' : x.word) }]))
  const rkw = (k) => (RK[k] && RK[k].rank ? `${ordinal(RK[k].rank)}${RK[k].word ? ` ${RK[k].word}` : ''} of ${RK[k].of}` : 'not ranked')
  const results = []
  for (const g of T.results) results.push({ gid: g[0], date: g[1], opponent_id: g[2], opponent: g[7] ? 'Non-D1' : await tname(g[2]), home: !!g[3], neutral: !!g[4], pts: g[5], opp_pts: g[6], non_d1: !!g[7], postseason: !!g[8], ot: g[9] })
  const offRank = 1 + tb.teams.filter((x) => x.adjo > r.adjo).length, defRank = 1 + tb.teams.filter((x) => x.adjd < r.adjd).length
  // D1 rank of each factor, 1 = best for this team (higher own eFG, lower eFG allowed, ...)
  const LOW = { oefg: 1, tov: 1, ftr: 0, oftr: 1, orb: 0, drb: 0, otov: 0, efg: 0 }
  const fr = (k) => (r[k] == null ? null : 1 + tb.teams.filter((x) => x[k] != null && (LOW[k] ? x[k] < r[k] : x[k] > r[k])).length)
  const n = tb.teams.length
  const ranks = Object.fromEntries(Object.keys(LOW).map((k) => [k, fr(k)]))
  const rk = (k) => (ranks[k] ? ` (${ordinal(ranks[k])})` : '')
  const last = results.slice(-5).map((g) => `${g.pts > g.opp_pts ? 'W' : 'L'} ${g.pts}-${g.opp_pts} ${g.neutral ? 'vs' : g.home ? 'vs' : 'at'} ${g.opponent}`)
  const earlyTeam = (r.gp || 0) < 5 && s === (await index()).seasons.map((x) => x.season).sort().slice(-1)[0]
  const hc = await headCoaches(t[0], s)
  const hcLine = hc === null ? 'Head coach: CBB Coaching Savant could not be read just now.' : hc.length ? `Head coach: ${hc.map((c) => `${c.name}${c.interim ? ' (interim)' : ''}`).join(', ')} (CBB Coaching Savant's head coach of record; cbb_get_coach_profile for his record and style).` : null
  const early = earlyTeam ? [`EARLY SEASON: ${r.gp} game${r.gp === 1 ? '' : 's'} played. Ratings and ranks this early are mostly noise; use last season for judgments.`] : []
  // the cards the new pages added (connector 3.18.0); the page names its roster in the first and the season's men in the others
  const on = new Map(T.roster.map((x) => [x[0], x[1]])), cards = await teamCards({ load: files.load, tname, id: t[0], s, current: (await index()).current, r, nameOf: (x) => on.get(x), anyName: (x) => (byId[x] === undefined ? undefined : d.players[byId[x]][C.name]) })
  const notes = [...early, CBB_VALUE_SHORT, ...cards.notes, ...(r.netrank == null ? [`NCAA NET rank: not tracked in ${s}.`] : []), ...(hc === null ? [hcLine] : [])]
  return { text: [...early, `${r.full || r.name} (${confName(r.conf, s) || r.conf}), ${s}: ${r.w}-${r.l} vs D1, ranked ${ordinal(r.rank)}. Net ${r.net}, offense ${r.adjo}, defense ${r.adjd}, pace ${r.tempo}. The market: ${r.market ?? 'no line'}. BPI ${r.bpi ?? '—'}. NCAA NET rank ${r.netrank ?? 'not tracked'}. Luck ${r.luck} (${rkw('luck')}). Schedule: opponents' average net ${r.sos} (${rkw('sos')}).`, `D1 ranks of ${tb.teams.length}: net ${rkw('net')}, offense ${rkw('adjo')}, defense ${rkw('adjd')}, pace ${rkw('tempo')}, market ${rkw('market')}, BPI ${rkw('bpi')}.`, ...(hcLine ? [hcLine] : []), `Offense ranks ${ordinal(offRank)} and defense ${ordinal(defRank)} of ${tb.teams.length} D1 teams.`, `Four factors with D1 rank of ${n} (1st = best for this team). Offense: eFG ${r.efg}%${rk('efg')}, turnover rate ${r.tov}%${rk('tov')}, offensive rebounding ${r.orb}%${rk('orb')}, free-throw rate ${r.ftr}${rk('ftr')}. Defense: eFG allowed ${r.oefg}%${rk('oefg')}, turnovers forced ${r.otov}%${rk('otov')}, defensive rebounding ${r.drb}%${rk('drb')}, free-throw rate allowed ${r.oftr}${rk('oftr')}.`, r.rim == null && r.three == null ? `Shot diet: not tracked in ${s}.` : `Shot diet, share of shots taken / allowed (D1 rank, 1st = most): rim ${pc(r.rim)} (${rkw('rim')}) / ${pc(r.orim)} (${rkw('orim')}), paint and mid-range (every two away from the rim) ${pc(r.mid)} (${rkw('mid')}) / ${pc(r.omid)} (${rkw('omid')}), three ${pc(r.three)} (${rkw('three')}) / ${pc(r.othree)} (${rkw('othree')}).`, `Roster by minutes, with Savant value and its rank among qualified D1 players in ${s}: ${roster.slice(0, 8).map((x) => `${x.name}${x.savant_value != null ? ` (${x.savant_value}${x.national_rank ? `, ${ordinal(x.national_rank.rank)} of ${x.national_rank.of}` : ', not qualified'})` : ''}`).join(', ')}.`, CBB_VALUE_SHORT, ...((await index()).seasons.find((x) => x.season === s && x.context === 'full') ? ['Play context (possession starts, transition, after timeouts, clutch, shot clock) is in cbb_play_context; shot charts in cbb_shot_chart; the rotation in cbb_rotation.'] : []), ...(last.length ? [`Latest results: ${last.join('; ')}.`] : []), ...cards.text, ...cards.notes, teamUrl(t[0], s)].join('\n'), structured: { team: { ...r, conference: confName(r.conf, s) || null, off_rank: offRank, def_rank: defRank, factor_ranks: ranks, sos_rank: RK.sos.rank, ranks: allRanks, ranks_pool: `the ${tb.teams.length} D1 teams, ${s}` }, season: s, head_coach: hc, roster, results, notes, url: teamUrl(t[0], s), ...cards.structured } }
}

const pc = (x) => (x == null ? 'not tracked' : `${x}%`)
const r1 = (x) => (x == null ? null : Math.round(x * 10) / 10)
function pickIdx(T, names, t, s) {
  return (names || []).map((n) => {
    const q = String(n).toLowerCase()
    const hits = T.roster.map((r, i) => [r, i]).filter(([r]) => r[1].toLowerCase() === q || r[0] === n)
    const i = hits.length ? hits[0][1] : T.roster.findIndex((r) => r[1].toLowerCase().includes(q))
    if (i < 0) throw new SavantError(`${n} is not on ${t[1]}'s ${s} roster.`)
    return i
  })
}

// "With Cameron Boozer, without nobody" (B59, Dec 2026): a side nobody asked for is left out.
function withWithout(withNames, without) {
  const w = (withNames || []).join(', '), wo = (without || []).join(', ')
  return w && wo ? `With ${w}, without ${wo}` : w ? `With ${w} on the floor` : `Without ${wo} on the floor`
}

async function lineups({ team, season, size, with: withNames, without }) {
  const t = await findTeam(team)
  const { s, row } = await pickSeason(season)
  const none = `Lineups are not tracked in ${s}: they start in 2024-25.`
  if (!row.court) return { text: none, structured: { team: t[1], season: s, tracked: false, notes: [none], units: [], with_without: null } }
  const T = await teamDoc(s, t[0])
  const name = (i) => (T.roster[i] || [])[1] || '?'
  const wi = pickIdx(T, withNames, t, s), wo = pickIdx(T, without, t, s)
  const units = (T.units[String(size)] || []).filter((u) => wi.every((i) => u.ids.includes(i)) && !wo.some((i) => u.ids.includes(i))).slice(0, 20).map((u) => ({ players: u.ids.map(name), possessions: u.poss, minutes: u.min, ortg: u.ortg, drtg: u.drtg, net: u.net, luck_adjusted: u.adj, shrunk: u.est }))
  const w = M.withWithout(T.fives, wi, wo)
  const cv = M.coverage(T)        // B57: how much of the season these lineups are
  const filtered = wi.length || wo.length
  const rest = filtered ? (() => {
    const t = { sec: 0, p: 0, q: 0, pts: 0, opts: 0 }
    for (const f of T.fives) {
      if (wi.every((i) => f[0].includes(i)) && !wo.some((i) => f[0].includes(i))) continue
      t.sec += f[1]; t.p += f[2]; t.q += f[3]; t.pts += f[4]; t.opts += f[5]
    }
    const ortg = t.p ? 100 * t.pts / t.p : null, drtg = t.q ? 100 * t.opts / t.q : null
    return { minutes: t.sec / 60, possessions: t.p, ortg, drtg, net: ortg === null || drtg === null ? null : ortg - drtg }
  })() : null
  const rule = `min ${size === 5 ? 30 : 60} possessions, D1 games only, as on/off, garbage time out; net per 100; shrunk pulls small samples toward the team`
  const lines = [`${t[1]} ${s}, ${size}-man units (${rule}). From ${cv.games} of ${cv.d1_games} D1 games, the ones whose play-by-play places all ten: ${Math.round(cv.minutes).toLocaleString('en-US')} of ${cv.d1_minutes.toLocaleString('en-US')} minutes${cv.share == null ? '' : ` (${Math.round(100 * cv.share)}%)`}, garbage time out.`, ...units.slice(0, 8).map((u) => `${u.players.join(', ')}: ${u.possessions} poss, net ${u.net}, shrunk ${u.shrunk}`)]
  if (filtered) lines.push(`${withWithout(withNames, without)}: ${Math.round(w.poss)} possessions, offense ${w.ortg === null ? '—' : w.ortg.toFixed(1)}, defense ${w.drtg === null ? '—' : w.drtg.toFixed(1)}, net ${w.net === null ? '—' : w.net.toFixed(1)} per 100. The rest of the time: ${Math.round(rest.possessions)} possessions, net ${rest.net === null ? '—' : rest.net.toFixed(1)}. Raw, not luck-adjusted; the units above are the ones matching the filter.`)
  lines.push(teamUrl(t[0], s))
  return { text: lines.join('\n'), structured: { team: t[1], season: s, tracked: true, size, notes: [`${size}-man units: ${rule}.`, 'coverage: the D1 games whose play-by-play places all ten players.', ...(filtered ? ['with_without is raw, not luck-adjusted.'] : [])], coverage: { games: cv.games, d1_games: cv.d1_games, minutes: r1(cv.minutes), d1_minutes: cv.d1_minutes, share: cv.share == null ? null : Math.round(1000 * cv.share) / 1000 }, units, with_without: { with: withNames || [], without: without || [], minutes: r1(w.min), possessions: Math.round(w.poss), ortg: r1(w.ortg), drtg: r1(w.drtg), net: r1(w.net), rest_of_the_time: rest && { minutes: r1(rest.minutes), possessions: Math.round(rest.possessions), ortg: r1(rest.ortg), drtg: r1(rest.drtg), net: r1(rest.net) }, luck_adjusted: false } } }
}

async function game({ game_id, season }) {
  const { s } = await pickSeason(season)
  const d = await files.load(`games/${s}.json`)
  const ix = Object.fromEntries(d.cols.map((c, i) => [c, i]))
  const r = d.rows.find((x) => x[0] === game_id)
  if (!r) throw new SavantError(`No game ${game_id} in ${s}. Game ids come from cbb_team_profile's results.`)
  const g = Object.fromEntries(d.cols.map((c, i) => [c, r[i]]))
  g.home_team = await tname(g.home); g.away_team = await tname(g.away)
  return { text: `${g.date}: ${g.away_team} ${g.away_pts}, ${g.home_team} ${g.home_pts}${g.ot ? ` (${g.ot} OT)` : ''}${g.neutral ? ', neutral site' : ''}${g.postseason ? ', postseason' : ''}.${miss(r[ix.home_spread]) ? '' : ` Home spread ${r[ix.home_spread]}.`}`, structured: { game: g, season: s } }
}

const OPS = { eq: (a, b) => a === b, gte: (a, b) => a >= b, lte: (a, b) => a <= b, gt: (a, b) => a > b, lt: (a, b) => a < b, contains: (a, b) => String(a).includes(String(b)) }

// A Data Room table's every row for a season (and team, where the rows are kept per team-season),
// with names and dates joined in: what savant_data (api/_dataroom.js) filters, sorts and pages.
// Split out of data() (Nov 2026), which keeps its own filters for the parity check against it.
export const CBB_TABLES = TABLES
// A five's names in one string (units.players, possessions.five): "; " between them, because a name can hold a
// comma ("Wesley Cardet, Jr.": with ", " 79 of Providence's 2024-25 units read as six players, B52, Dec 2026).
export const NAMES = '; '
export async function cbbTable({ table, season, team }) {
  if (!TABLES.includes(table)) throw new SavantError(`No college basketball table "${table}". Tables: ${TABLES.join(', ')}.`)
  const { s } = await pickSeason(season)
  let cols, rows
  const names = new Map((await search()).teams.map((t) => [t[0], t[1]]))
  if (table === 'games') {
    const d = await files.load(`games/${s}.json`); const h = d.cols.indexOf('home'), a = d.cols.indexOf('away')
    const tid = team ? (await findTeam(team))[0] : null
    cols = [...d.cols, 'home_team', 'away_team']; rows = d.rows.filter((r) => !tid || r[h] === tid || r[a] === tid).map((r) => [...r, names.get(r[h]) || 'Non-D1', names.get(r[a]) || 'Non-D1'])
  } else {
    if (!team) throw new SavantError(`${table} needs a team: the rows are kept per team-season.`)
    const t = await findTeam(team)
    const T = await teamDoc(s, t[0])
    if (table === 'possessions') {
      const pd = await possDoc(s, t[0]).catch(() => { throw new SavantError(`The possessions table starts in 2025-26.`) })
      const nm = new Map(T.roster.map((r) => [r[0], r[1]]))
      const fi = pd.cols.indexOf('five'), oi = pd.cols.indexOf('opp_five'), op = pd.cols.indexOf('opp')
      // B80 (Dec 2026): a game whose lineups failed their check (games.lineup_ok 0) can leave a possession's five
      // with three or four known; every lineup number leaves those games out, and each row now says which it is.
      // (the team file's results carry it, last: pipeline/college/build.py)
      const lineupOk = new Map(T.results.map((g) => [String(g[0]), g[10]]))
      // (no ids column here, unlike units: a million rows a season, and a second string each ran the Data Room's
      // Parquet build out of a 2 GB heap; the names now split cleanly, and units.player_ids maps them to ids)
      const gi = pd.cols.indexOf('gid')
      cols = [...pd.cols.slice(0, op + 1), 'opp_team', ...pd.cols.slice(op + 1), 'lineup_ok']
      // each row made at its final length: a splice or push on a copied row grows its store by half again, and on a
      // million rows a season that ran the Parquet build out of heap
      rows = pd.rows.map((r) => {
        const x = new Array(r.length + 2)
        for (let j = 0, k = 0; j < r.length; j++) {
          x[k++] = j === fi ? (r[j] || []).map((e) => nm.get(e) || e).join(NAMES) : j === oi ? (r[j] || []).length : r[j]
          if (j === op) x[k++] = names.get(r[op]) || 'Non-D1'
        }
        x[r.length + 1] = lineupOk.get(String(r[gi])) ?? null
        return x
      })
    } else if (table === 'units') {
      cols = ['players', 'seconds', 'poss', 'opp_poss', 'pts', 'opp_pts', 'opp_fg3a', 'opp_fg3m', 'opp_fta', 'opp_ftm', 'player_ids']
      rows = T.fives.map((f) => [f[0].map((i) => T.roster[i][1]).join(NAMES), ...f.slice(1), f[0].map((i) => T.roster[i][0]).join(NAMES)])
    } else {
      cols = ['player_id', 'player', 'gid', 'date', 'opponent_id', 'opponent', 'home', 'neutral', 'team_pts', 'opp_pts', 'min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'reb', 'ast', 'tov', 'stl', 'blk', 'pf', 'starter', 'non_d1', 'postseason']
      rows = []
      for (const [k, list] of Object.entries(T.log)) for (const g of list) rows.push([T.roster[k][0], T.roster[k][1], g[0], fullDate(s, g[1]), g[2], g[22] ? 'Non-D1' : names.get(g[2]) || 'Non-D1', ...g.slice(3)])
    }
  }
  return { s, cols, rows }
}

// The tool cbb_data answered with until savant_data replaced it; kept for the parity check
// (tools/dataroom/check.mjs) and nothing else.
export async function data({ table, season, team, filters, columns, offset = 0, limit = 100, sort, descending }) {
  const t = await cbbTable({ table, season, team })
  const s = t.s, cols = t.cols
  let rows = t.rows
  const ix = Object.fromEntries(cols.map((c, i) => [c, i]))
  for (const f of filters || []) { if (!(f.column in ix)) throw new SavantError(`No column ${f.column} in ${table}.`); rows = rows.filter((r) => OPS[f.op](r[ix[f.column]], f.value)) }
  if (sort) { if (!(sort in ix)) throw new SavantError(`No column ${sort} in ${table}.`); const k = ix[sort]; rows = rows.slice().sort((a, b) => (a[k] == null) - (b[k] == null) || (a[k] < b[k] ? -1 : a[k] > b[k] ? 1 : 0) * (descending ? -1 : 1)) }
  const total = rows.length
  const want = columns && columns.length ? columns : cols
  const bad = want.filter((c) => !(c in ix)); if (bad.length) throw new SavantError(`No column ${bad.join(', ')} in ${table}. Columns: ${cols.join(', ')}.`)
  const page = rows.slice(offset, offset + limit).map((r) => Object.fromEntries(want.map((c) => [c, r[ix[c]]])))
  return { text: `${table}, ${s}: ${total} rows match; ${page.length} returned from ${offset}${offset + page.length < total ? ` (next offset ${offset + page.length})` : ''}. Columns: ${want.join(', ')}. All numbers are WCE-derived.\n${page.slice(0, 40).map((r) => JSON.stringify(want.map((c) => r[c]))).join('\n')}${page.length > 40 ? '\n… the rest are in rows' : ''}`, structured: { table, season: s, total, offset, count: page.length, columns: want, rows: page } }
}

// ---- the schedule: ESPN's team schedule, read live (finals, and games still to play) ----------
const ESPN_SCHED = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/teams'
const schedCache = new Map()
async function espnSchedule(teamId, s) {
  const key = `${teamId}|${s}`, hit = schedCache.get(key)
  if (hit && Date.now() - hit.at < 10 * 60 * 1000) return hit.v
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), 6000)
  try {
    const res = await fetch(`${ESPN_SCHED}/${encodeURIComponent(teamId)}/schedule?season=${+s.slice(0, 4) + 1}`, { signal: ctl.signal, headers: { accept: 'application/json' } })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const v = await res.json()
    schedCache.set(key, { at: Date.now(), v })
    if (schedCache.size > 200) schedCache.delete(schedCache.keys().next().value)
    return v
  } finally { clearTimeout(timer) }
}

async function schedule({ team, season, upcoming_only }) {
  const t = await findTeam(team)
  const idx = await index()
  const s = season || idx.seasons.map((x) => x.season).sort().slice(-1)[0]
  if (!SEASON_RE.test(s)) throw new SavantError(`Season looks like "2026-27".`)
  let raw
  try { raw = await espnSchedule(t[0], s) } catch (e) { throw new SavantError(`The schedule could not be read just now (${e.message}). Played games are in cbb_team_profile's results.`) }
  const [ratings, names] = await Promise.all([teamsDoc(s).catch(() => null), search()])
  const rk = new Map((ratings ? ratings.teams : []).map((r) => [r.id, r]))
  const known = new Set(names.teams.map((x) => x[0]))
  const games = (raw.events || []).map((e) => {
    const c = (e.competitions || [])[0] || {}
    const me = (c.competitors || []).find((x) => String(x.team && x.team.id) === t[0]) || {}
    const op = (c.competitors || []).find((x) => x !== me) || {}
    const oid = String((op.team || {}).id || '')
    const done = !!(((c.status || {}).type || {}).completed)
    const score = (x) => (x.score && typeof x.score === 'object' ? +x.score.value : x.score == null ? null : +x.score)
    const r = rk.get(oid)
    return { gid: String(e.id), date: e.date ? new Date(e.date).toLocaleDateString('en-CA', { timeZone: 'America/New_York' }) : null, tipoff_utc: e.date || null, opponent: (op.team || {}).displayName || (op.team || {}).location || 'TBD', opponent_id: oid || null, d1: known.has(oid), home: me.homeAway === 'home' && !c.neutralSite, neutral: !!c.neutralSite, venue: (c.venue || {}).fullName || null, completed: done, result: done ? (score(me) > score(op) ? 'W' : 'L') : null, pts: done ? score(me) : null, opp_pts: done ? score(op) : null, opponent_rank: r ? r.rank : null, opponent_net: r ? r.net : null }
  })
  const list = upcoming_only ? games.filter((g) => !g.completed) : games
  const ratedNote = ratings ? `Dates are US Eastern. Opponent rank and net are our ${s} ratings, which are early until about 10 games.` : ''
  const lines = [`${t[1]} schedule, ${s} (${games.filter((g) => g.completed).length} played, ${games.filter((g) => !g.completed).length} to play). ${ratedNote}`]
  for (const g of list.slice(0, 40)) lines.push(`${g.date} ${g.home ? 'vs' : g.neutral ? 'vs (neutral)' : 'at'} ${g.opponent}${g.opponent_rank ? ` (our #${g.opponent_rank})` : g.d1 ? '' : ' (non-D1)'}${g.completed ? `: ${g.result} ${g.pts}-${g.opp_pts}` : ''}`)
  lines.push(`Source: ESPN schedule, read live. ${teamUrl(t[0], s)}`)
  return { text: lines.join('\n'), structured: { team: t[1], team_id: t[0], season: s, games: list, source: 'ESPN schedule (live)' } }
}

// ---- play context (pipeline/college/context.py): possession starts, transition, after timeouts,
// clutch, the shot clock (estimated), shot charts and rotation maps. 2025-26 on; 2023-24 and
// 2024-25 have rotation maps only.
const KIND_LABEL = { made: 'after a made basket', dreb: 'after a defensive rebound', steal: 'after a steal', tov: 'after a dead-ball turnover', ft: 'after made free throws', period: 'at the start of a half', other: 'start not logged' }
const CLOCK_LABEL = { early: '0-10 s', mid: '10-20 s', late: '20+ s' }
const ppp = (x) => (x && x[0] ? x[1] / x[0] : null)
const f2 = (x) => (x == null ? '—' : x.toFixed(2))
async function contextSeasons() { const idx = await index(); return idx.seasons.filter((x) => x.context).map((x) => [x.season, x.context]) }
async function pickContext(season, need = 'full') {
  const have = await contextSeasons()
  const ok = have.filter(([, c]) => need === 'rotation' || c === 'full').map(([s]) => s).sort()
  const s = season || ok.slice(-1)[0]
  if (!ok.includes(s)) throw new SavantError(`Play context ${need === 'rotation' ? 'and rotation maps are' : 'is'} on file for ${ok.join(', ') || 'no season yet'}${need === 'full' ? ' (2023-24 and 2024-25 have rotation maps only)' : ''}.`)
  return s
}
const RANK_LABEL = { transition_ppp: 'transition points per possession', transition_share: 'share of live-ball possessions run in transition', transition_ppp_allowed: 'transition points allowed per possession (lower is better)', ato_ppp: 'points per possession after own timeouts', clutch_net: 'clutch net per 100 possessions', early_share: 'share of shots in the first 10 seconds', late_efg: 'eFG% on shots 20+ seconds in' }
const rk = (r) => (r ? ` (${ordinal(r[1])} of ${r[2]})` : '')

async function playContext({ team, season }) {
  const t = await findTeam(team)
  const s = await pickContext(season)
  const [d, L] = await Promise.all([ctxDoc(s, t[0]), ctxLeague(s)])
  const R = d.ranks || {}
  const lp = ppp(L.poss)
  const kinds = Object.keys(KIND_LABEL).filter((k) => k !== 'other')
  const starts = kinds.map((k) => ({ start: k, label: KIND_LABEL[k], own_poss: d.starts.own[k][0], own_ppp: ppp(d.starts.own[k]), opp_poss: d.starts.opp[k][0], opp_ppp: ppp(d.starts.opp[k]), d1_ppp: ppp(L.starts[k]) }))
  const clock = Object.keys(CLOCK_LABEL).map((k) => ({ bucket: k, label: CLOCK_LABEL[k], fga: d.clock.own[k][0], efg: d.clock.own[k][0] ? 50 * d.clock.own[k][2] / d.clock.own[k][0] : null, opp_fga: d.clock.opp[k][0], opp_efg: d.clock.opp[k][0] ? 50 * d.clock.opp[k][2] / d.clock.opp[k][0] : null, d1_efg: L.clock[k][0] ? 50 * L.clock[k][2] / L.clock[k][0] : null }))
  const clutch = { own_poss: d.clutch.own[0], own_ppp: ppp(d.clutch.own), opp_poss: d.clutch.opp[0], opp_ppp: ppp(d.clutch.opp), games: d.clutch.games, net_per_100: R.clutch_net ? R.clutch_net[0] : null }
  const notes = ['Garbage time is out. Ranks are among D1 teams, 1st = best for the team.',
    'Judge each start against its own D1 average (d1_ppp in its row), not the overall one: possessions after a steal score well above the rest everywhere.',
    'transition: a live-ball start with the first action within 8 seconds.',
    "after_timeout: the team's own timeouts, not media timeouts or the opponent's; the first action is a shot or a turnover.",
    `clutch: the last 5 minutes within 5${R.clutch_net ? '' : '; too few possessions to rank'}.`,
    'shot_clock is estimated from when each possession began; the feed has no shot clock.']
  const lines = [`${t[1]} ${s} play context (garbage time out; through ${day(d.through)}). D1 average ${f2(lp)} points per possession. Ranks are among D1 teams, 1st = best for the team.`,
    `Possession starts, own points per possession (allowed; D1 average for that start): ${starts.map((x) => `${x.label} ${f2(x.own_ppp)} on ${x.own_poss} (allowed ${f2(x.opp_ppp)}; D1 ${f2(x.d1_ppp)})`).join('; ')}. Judge each start against its own D1 average, not the overall one: possessions after a steal score well above the rest everywhere.`,
    `Transition (a live-ball start, first action within 8 s): ${d.transition.own[0]} possessions, ${f2(ppp(d.transition.own))} per possession${rk(R.transition_ppp)}; ${d.transition.own[2] ? Math.round(100 * d.transition.own[0] / d.transition.own[2]) : 0}% of live-ball possessions${rk(R.transition_share)}; allowed ${f2(ppp(d.transition.opp))}${rk(R.transition_ppp_allowed)}.`,
    `After own timeouts (the team's own timeouts, not media timeouts or the opponent's; first action a shot or a turnover): ${d.ato[0]} possessions, ${f2(ppp(d.ato))} per possession${rk(R.ato_ppp)} (D1 ${f2(ppp(L.ato))}).`,
    `Clutch (last 5 minutes within 5, ${d.clutch.games} games): offense ${f2(clutch.own_ppp)} on ${clutch.own_poss}, defense ${f2(clutch.opp_ppp)} on ${clutch.opp_poss}${R.clutch_net ? `, net ${R.clutch_net[0] > 0 ? '+' : ''}${R.clutch_net[0].toFixed(1)} per 100${rk(R.clutch_net)}` : ' (too few possessions to rank)'}.`,
    `Shot clock (estimated from when each possession began; the feed has no shot clock): ${clock.map((x) => `${x.label} ${x.fga} FGA at ${x.efg == null ? '—' : x.efg.toFixed(1)}% eFG (D1 ${x.d1_efg == null ? '—' : x.d1_efg.toFixed(1)}%)`).join('; ')}.`,
    teamUrl(t[0], s)]
  return { text: lines.join('\n'), structured: { team: t[1], season: s, through: d.through, possessions: { own: d.poss[0], own_pts: d.poss[1], opp: d.poss[2], opp_pts: d.poss[3] }, d1_ppp: lp, starts, transition: { own: d.transition.own, opp: d.transition.opp, columns: ['possessions', 'points', 'live-ball possessions'] }, after_timeout: { possessions: d.ato[0], ppp: ppp(d.ato), d1_ppp: ppp(L.ato) }, clutch, shot_clock: clock, ranks: R, notes, url: teamUrl(t[0], s) } }
}

// shot areas from 2-ft bins: approximate at the edges
function area(c, r) {
  const x = c * 2 + 1, y = r * 2 - 1, dx = x - 25, d = Math.hypot(dx, y)
  if (y <= 8 && Math.abs(dx) >= 21.5) return dx < 0 ? 'corner_3_left' : 'corner_3_right'
  if (d >= 22.1) return 'above_break_3'
  if (d < 4) return 'rim'
  if (Math.abs(dx) <= 6 && y <= 13.75) return 'paint'
  return d < 15 ? 'short_mid' : 'long_mid'
}
const AREA_LABEL = { rim: 'at the rim (within 4 ft)', paint: 'paint, outside 4 ft', short_mid: 'short midrange', long_mid: 'long two', corner_3_left: 'left corner three', corner_3_right: 'right corner three', above_break_3: 'above-the-break three' }
function areas(bins) {
  const out = Object.fromEntries(Object.keys(AREA_LABEL).map((k) => [k, [0, 0]]))
  for (const [c, r, a, m] of bins || []) { const k = area(c, r); out[k][0] += a; out[k][1] += m }
  return out
}

async function shotChart({ player, team, season, side }) {
  if (!player && !team) throw new SavantError('Name a player or a team.')
  const s = await pickContext(season)
  const L = await ctxLeague(s)
  const lg = areas(L.bins)
  let who, bins, url, tid
  if (player) {
    const p = await findPlayer(player, s)
    const d = await seasonDoc(s)
    const row = d.players.find((x) => x[C.id] === p[0])
    if (!row) throw new SavantError(`${p[1]} has no line in ${s}.`)
    tid = row[C.team]
    const doc = await ctxDoc(s, tid)
    const me = (doc.players || {})[p[0]]
    if (!me || !me.fga) throw new SavantError(`${row[C.name]} has no field-goal attempts on file in ${s}.`)
    who = `${row[C.name]} (${await tname(tid)})`; bins = me.shots; url = playerUrl(p[0], s)
  } else {
    const t = await findTeam(team); tid = t[0]
    const doc = await ctxDoc(s, tid)
    bins = side === 'allowed' ? doc.shots.opp : doc.shots.own
    who = `${t[1]}${side === 'allowed' ? ', shots allowed' : ''}`; url = teamUrl(tid, s)
  }
  const a = areas(bins), tot = Object.values(a).reduce((n, v) => n + v[0], 0)
  const rows = Object.entries(a).map(([k, [att, made]]) => ({ area: k, label: AREA_LABEL[k], ...(att < 25 ? { small_sample: true } : {}), fga: att, fgm: made, share: tot ? Math.round(1000 * att / tot) / 10 : 0, fg_pct: att ? Math.round(1000 * made / att) / 10 : null, d1_fg_pct: lg[k][0] ? Math.round(1000 * lg[k][1] / lg[k][0]) / 10 : null, d1_share: Math.round(1000 * lg[k][0] / Object.values(lg).reduce((n, v) => n + v[0], 0)) / 10 }))
  const edges = 'Areas are read from 2-ft squares, so edges are approximate.'
  const lines = [`${who} shot chart, ${s}: ${tot} located field-goal attempts, garbage time out. ${edges}`,
    ...rows.filter((r) => r.fga).map((r) => `${r.label}: ${r.fga} FGA (${r.share}% of shots; D1 ${r.d1_share}%), ${r.fg_pct}% (D1 ${r.d1_fg_pct}%)${r.fga < 25 ? ', small sample' : ''}`),
    url]
  return { text: lines.join('\n'), structured: { who, season: s, fga: tot, notes: [`Located field-goal attempts, garbage time out. ${edges}`, 'An area with small_sample has under 25 attempts.'], areas: rows, bins, bin_feet: 2, bin_origin: { x: 0, y: -2 }, hoop: { x: 25, y: 0 }, url } }
}

async function rotationMap({ team, season }) {
  const t = await findTeam(team)
  const s = await pickContext(season, 'rotation')
  const [d, sd] = await Promise.all([ctxDoc(s, t[0]), seasonDoc(s)])
  const nm = new Map(sd.players.map((x) => [x[C.id], x[C.name]]))
  const rows = Object.entries(d.rotation || {}).map(([e, arr]) => {
    const mpg = arr.reduce((n, v) => n + v, 0)
    const windows = []
    let st = null
    arr.forEach((v, m) => { if (v >= 0.5 && st === null) st = m; if ((v < 0.5 || m === arr.length - 1) && st !== null) { windows.push([st, v >= 0.5 && m === arr.length - 1 ? m + 1 : m]); st = null } })
    return { id: e, name: nm.get(e) || e, minutes_per_game: Math.round(mpg * 10) / 10, usual_windows: windows.map(([a, b]) => `${a}-${b}`), by_minute: arr }
  }).sort((a, b) => b.minutes_per_game - a.minutes_per_game)
  // under 8 games a usual window is a guess: about two in five would not hold to the season's end (Nov 6 2026)
  const early = (d.games || 0) < 8
  // the games the map leaves out and why (context.py left_out, the lineup gate per side, Nov 2026)
  const g = d.games || 0, total = d.games_total ?? g
  const left = (d.left_out || []).map((x) => ({ gid: x.gid, date: x.date, opponent: x.opp_name || x.opp, why: x.reason || 'lineup data incomplete' }))
  const leftLine = left.length ? ` ${left.map((x) => `${x.date} vs ${x.opponent} left out: ${x.why}`).join('; ')}.` : ''
  const lines = [`${t[1]} rotation, ${s}: based on ${g}${total > g ? ` of ${total}` : ''} game${(total > g ? total : g) === 1 ? '' : 's'}${total > g ? '' : ' with clean lineups'}, regulation only; includes non-D1 games.${leftLine} Usual windows are game minutes where he was on the floor in at least half of games${early ? ' (EARLY: under 8 games they are a guess; read who plays, not his script, and ask for last season\'s map to scout)' : ''}:`,
    ...rows.slice(0, 12).map((r) => `${r.name}: ${r.minutes_per_game} min a game; usually on ${r.usual_windows.join(', ') || 'no fixed window'}`), teamUrl(t[0], s)]
  return { text: lines.join('\n'), structured: { team: t[1], season: s, games: g, games_total: total, notes: ['Regulation only; includes non-D1 games. usual_windows are game minutes where he was on the floor in at least half of games.', ...(early ? ["EARLY: under 8 games the usual windows are a guess; read who plays, not his script, and ask for last season's map to scout."] : [])], left_out: left, includes_non_d1: true, windows_settled: !early, players: rows } }
}

const TEAM_FIELDS = {
  rank: 'WCE rank by adjusted net among D1 teams', net: 'adjusted offense minus adjusted defense, points per 100 possessions', adjo: 'adjusted offensive efficiency, points scored per 100 possessions vs an average D1 defense', adjd: 'adjusted defensive efficiency, points allowed per 100 vs an average D1 offense (lower is better)',
  tempo: 'possessions per 40 minutes', luck: 'wins vs D1 minus the wins our game-by-game ratings expected (site included); positive = luckier, so expected wins = w minus luck', sos: 'strength of schedule: the average adjusted net of the D1 opponents played', market: 'the betting market\'s rating, from closing lines', bpi: 'ESPN BPI, for reference', netrank: 'the NCAA NET rank, for reference',
  efg: 'effective FG%: (FGM + 0.5 × 3PM) ÷ FGA', oefg: 'eFG% allowed (lower is better)', tov: 'turnovers per 100 plays (lower is better)', otov: 'opponent turnovers per 100 plays (forced)', orb: 'share of own misses rebounded', drb: 'share of opponent misses rebounded', ftr: 'FTA ÷ FGA', oftr: 'opponent FTA ÷ FGA (lower is better)',
  rim: 'share of own shots at the rim', mid: 'paint and mid-range: share of own shots that are twos away from the rim', three: 'share of own shots from three', orim: 'share of opponent shots at the rim', omid: 'paint and mid-range allowed: share of opponent shots that are twos away from the rim', othree: 'share of opponent shots from three',
  w: 'wins vs D1', l: 'losses vs D1', cw: 'conference wins', cl: 'conference losses', gp: 'games vs D1', conf: 'conference id (conference gives the name)',
}

export async function dictionary() {
  const R = await reg()
  const stats = R.stats.map((s) => ({ key: s.key, label: s.label, group: s.group, context: s.kind === 'context', lower_is_better: s.lower, what: s.what, formula: s.formula, source: s.source, from: s.start, settles_at: s.k, sample_unit: s.sample_unit }))
  const team_fields = TEAM_FIELDS
  return { text: `CBB Savant ${R.version}: ${stats.length} player stats, ${Object.keys(team_fields).length} team fields. Tables: ${TABLES.join(', ')}.`, structured: { version: R.version, stats, team_fields, tables: TABLES, qualified: `${R.qual_min_share * 100}% of team minutes`, pools: POOLS } }
}

// ---- the tools ------------------------------------------------------------------------
const season = z.string().regex(SEASON_RE).optional().describe('Default: the newest with full pools.')
const open = z.object({}).passthrough()
const who = z.string().trim().min(2).max(80).describe('Player name or ESPN id, e.g. "Cameron Boozer".')
const school = z.string().trim().min(1).max(60).describe('Team name or ESPN team id, e.g. "Duke".')
const opts = { pool: z.enum(POOLS).default('position').describe('Percentile pool.'), adjusted: z.boolean().default(true).describe('Opponent-adjusted where the stat has it.'), garbage_time: z.boolean().default(false).describe('Include garbage time.'), per: z.union([z.literal(70), z.literal(100)]).default(70).describe('Rates per 70 or per 100 possessions.') }
const roleArg = z.enum(ROLES).optional().describe('Starters or bench players only.')
// what the text half says about how to read the numbers, for an app that shows the model only the structured half (B206)
const notesOut = z.array(z.string()).optional()
const tool = (name, title, description, inputSchema, outputSchema, run) => ({ name, config: { title, description, inputSchema, outputSchema, annotations: { title, ...READ_ONLY } }, run })

export const tools = [
  tool('cbb_search_players', 'Search men\'s college players', 'Find men\'s Division I players in CBB Savant by name, 2009-10 on (2011-12 and 2012-13 are not on the site). Tolerates accents and small typos.', { query: z.string().trim().min(2).max(80).describe('Player name or part of one.'), limit: z.number().int().min(1).max(25).default(10).describe('Most matches to return.') }, { query: z.string(), total: z.number().int(), count: z.number().int(), players: z.array(open) }, searchPlayers),
  tool('cbb_get_player_profile', 'Get a college player\'s Savant profile', 'One men\'s D1 player-season: percentile bars by group (impact, scoring, shooting, playmaking, rebounding, defense, context), each with pool, sample and settle estimate; player rating (how good) and Savant value (season total), each with its rank and parts; honours, schedule strength, adjustment confidence, opponent-quality splits, nearest comparable player-seasons and coaches who used players like him. Before 2022-23, box score only. Default pool: opponent-adjusted, D1 at his position, same season.', { player: who, season, ...opts, group: z.enum(['all', 'impact', 'scoring', 'shooting', 'playmaking', 'rebounding', 'defense', 'context']).default('all').describe('Which group of stats.') }, { player: open, season: z.string(), tier: z.string(), pool: open, per: z.number(), stats: z.array(open), player_rating: open.nullable(), savant_value: open.nullable(), honours: z.array(open), schedule_strength: open.nullable(), adjustment_confidence: open.nullable(), quality_splits: z.array(open), comps: z.array(open), coaches_like_him: open.nullable(), notes: notesOut, data_through: z.string(), source: z.string() }, profile),
  tool('cbb_player_career', 'Get a college player\'s career', 'Every season on file across schools, transfers marked, with percentiles per season and nearest comparable players.', { player: who }, { player: open, pool: z.string(), seasons: z.array(open) }, playerCareer),
  tool('cbb_player_splits', 'Get a college player\'s splits', 'Home, road and neutral; conference; opponent quality (vs our top 50, top 100, NCAA tournament teams and the AP top 25 of the week); Quad 1-4 where NET is on file; month; garbage time; postseason flagged; and the game log with opponent names and dates.', { player: who, season }, { player: open, season: z.string(), splits: open, context: open.nullable(), games: z.array(open), data_through: z.string(), notes: notesOut }, playerSplits),
  tool('cbb_leaderboard', 'CBB Savant leaders', 'Leaders in any stat (keys: savant_dictionary cbb stats). For the best players use prtg, the player rating; for the most valuable seasons use value. Filtered by position, sample, conference, high/mid-major, class, team, transfers or returners.', { stat: z.string().min(1).max(20).default('bi').describe('Stat key.'), season, position: z.enum(['all', 'Guard', 'Wing', 'Forward', 'Center', 'Big']).default('all').describe('Big = Forward and Center.'), min_possessions: z.number().int().min(0).max(3000).optional().describe('Minimum possessions. Default 300; for prtg, half his team\'s minutes instead; for value, qualified men.'), min_sample: z.number().int().min(0).max(5000).optional().describe('Minimum of the stat\'s own sample (for 3-point %, attempts). Each row says its sample.'), offset: z.number().int().min(0).max(10000).default(0).describe('Rows to skip.'), adjusted: opts.adjusted, garbage_time: opts.garbage_time, per: opts.per, limit: z.number().int().min(1).max(100).default(25).describe('Rows to return.'), conference: z.string().trim().min(2).max(40).optional().describe('Only this conference, e.g. "SEC".'), level: z.enum(['all', 'high_major', 'mid_major']).default('all').describe('high_major = ACC, Big East, Big Ten, Big 12, SEC (Pac-12 while it played).'), class: z.enum(['Fr', 'So', 'Jr', 'Sr', '5th', 'Gr']).optional().describe('Only this class (5th = fifth year or later).'), team: school.optional().describe('Only this team.'), transfers_only: z.boolean().default(false).describe('New school this season.'), returning_only: z.boolean().default(false).describe('Same school as last season.'), role: roleArg }, { stat: z.string(), label: z.string(), per: z.number().optional().describe('A rate: value is per this many possessions.'), season: z.string(), pool: z.string(), players: z.number().int(), offset: z.number().int().optional(), next_offset: z.number().int().optional(), rows: z.array(open), notes: notesOut, data_through: z.string(), early: z.string().optional() }, leaderboard),
  tool('cbb_team_profile', 'Get a D1 team\'s profile', 'A team-season: ratings, the market\'s view, BPI and NET as reference, four factors, shot diet, luck, schedule, each with its D1 rank (the pool named), head coach, the roster with each man\'s Savant value and its ranks (country, position), results, what the rating is made of, the portal class, who they slow down, home court.', { team: school, season }, { team: open, season: z.string(), head_coach: z.array(open).nullable(), roster: z.array(open), results: z.array(open), url: z.string(), notes: notesOut, made_of: open.optional(), portal_class: open.optional(), slows_down: open.optional(), best_nights_against_them: open.optional(), plays_like: open.optional(), home_court: open.optional() }, teamProfile),
  tool('cbb_team_rankings', 'Rank D1 teams', 'Rank D1 teams by any rating, four factor (own or allowed) or shot share, best first, with each row\'s D1 rank. Filter by conference or high/mid-major.', { season, sort: z.enum(Object.keys(TEAM_SORTS)).default('net').describe('Column; o-prefixed ones are opponents\' (savant_dictionary cbb stats, team_fields).'), ascending: z.boolean().default(false).describe('Reverse the order (worst first).'), conference: z.string().trim().min(2).max(40).optional().describe('Only this conference, e.g. "SEC".'), level: z.enum(['all', 'high_major', 'mid_major']).default('all').describe('As in cbb_leaderboard.'), limit: z.number().int().min(1).max(370).default(25).describe('Teams to return.') }, { season: z.string(), sort: z.string(), conference: z.string().nullable(), level: z.string(), teams: z.array(open) }, teamRankings),
  tool('cbb_lineups', 'Get a D1 team\'s lineups', '2- to 5-man units, luck- and sample-adjusted, and With/Without for any players (units matching it, plus the rest of the time), and how much of the season they cover: only D1 games whose play-by-play places all ten count. From 2024-25.', { team: school, season, size: z.number().int().min(2).max(5).default(5).describe('Players in the unit.'), with: z.array(z.string()).max(4).optional().describe('Players on the floor.'), without: z.array(z.string()).max(4).optional().describe('Players off the floor.') }, { team: z.string(), season: z.string(), tracked: z.boolean(), size: z.number().optional(), coverage: open.optional(), units: z.array(open), with_without: open.nullable(), notes: notesOut }, lineups),
  tool('cbb_all_savant_team', 'College All-Savant Teams', 'WCE\'s All-Savant Teams, by Savant value against his position, no votes (not the AP\'s), 2009-10 on (not 2011-12 or 2012-13): 1st, 2nd and 3rd teams of 2 guards, 2 wings or forwards and a center, freshmen, and the Player of the Year (rule in the answer), for the country or one conference.', { season, team: z.enum(ALL_SAVANT).default('first').describe('Which team.'), conference: z.string().trim().min(2).max(40).optional().describe('Only this conference; needed for "conference", its 1st team.'), role: roleArg }, { season: z.string(), team: z.string(), label: z.string(), final: z.boolean(), so_far: z.boolean(), conference: z.string().optional(), players: z.array(open), close: z.array(open).optional(), freshman_of_the_year: z.array(open).optional(), position_averages: open, default_season: z.string(), notes: notesOut }, allSavant),
  tool('cbb_game', 'Get a college game', 'One men\'s college game by ESPN event id: the score, site, overtime, closing line and data-quality flags.', { game_id: z.string().regex(/^\d+$/).describe('ESPN event id.'), season }, { game: open, season: z.string() }, game),
  tool('cbb_schedule', 'Get a D1 team\'s schedule', 'A team\'s season schedule, played and still to play, with site and our opponent rating. Live from ESPN.', { team: school, season, upcoming_only: z.boolean().default(false).describe('Only games still to play.') }, { team: z.string(), team_id: z.string(), season: z.string(), games: z.array(open), source: z.string() }, schedule),
  tool('cbb_play_context', 'A D1 team\'s play context', 'Possession starts with points per possession (own and allowed), transition, after own timeouts, clutch and the shot clock (estimated), each ranked in D1. 2025-26 on.', { team: school, season }, { team: z.string(), season: z.string(), through: z.string().nullable(), possessions: open, d1_ppp: z.number().nullable(), starts: z.array(open), transition: open, after_timeout: open, clutch: open, shot_clock: z.array(open), ranks: open, url: z.string(), notes: notesOut }, playContext),
  tool('cbb_shot_chart', 'A college shot chart', 'Where a player or team shoots (or allows shots) and how well, by court area against D1, plus the 2-ft bins. 2025-26 on.', { player: who.optional(), team: school.optional(), season, side: z.enum(['own', 'allowed']).default('own').describe('For a team: its shots or opponents\'.') }, { who: z.string(), season: z.string(), fga: z.number(), areas: z.array(open), bins: z.array(z.array(z.number())), bin_feet: z.number(), bin_origin: open, hoop: open, url: z.string(), notes: notesOut }, shotChart),
  tool('cbb_rotation', 'A D1 team\'s rotation map', 'Who is on the floor in each minute of regulation, as a share of games, with each player\'s usual windows. 2023-24 on.', { team: school, season }, { team: z.string(), season: z.string(), games: z.number().nullable(), games_total: z.number().nullable().optional(), includes_non_d1: z.boolean().optional(), left_out: z.array(open).optional(), windows_settled: z.boolean().optional(), players: z.array(open), notes: notesOut }, rotationMap),
]

// What api/_cbb-ahead.js (the season ahead) shares with this section
export const kit = { roleSplit, roleArg, M, C, PAGE, SOURCE, files, index, seasonDoc, findPlayer, findTeam, tname, confId, confName, confNames, clsOf, signed1 }

// Every team as [id, name] (pipeline/dataroom/parquet.mjs reads each team-season's tables).
export const teamList = async () => (await search()).teams.map((t) => [t[0], t[1]])
