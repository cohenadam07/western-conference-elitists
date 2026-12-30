// api/_intl.js — International Savant, as answers. One section of the AI connector (api/mcp.js).
//
// It reads the page's own files under /intl/ (pipeline/intl/build.py; the contract is
// pipeline/intl/README.md, "Public data contract") off the live site, so an answer is the number on
// the card. Leagues and seasons come only from /intl/index.json: nothing here names a league, so a
// league the registry adds shows up in every tool with no change to this file.
//
// What an answer always says: which pool a percentile is from (pools are within one competition and
// one season; comparing leagues comes with the translation layer); when a sample is below its settle
// point; "not tracked" (with why) rather than a zero; the data date; a link to the page. The files
// hold ages, never birthdates, and WCE-derived numbers only (rates, percentiles, ratings, WCE zones,
// binned shot charts): no play-by-play or shot rows exist here to serve. An under-18 ("minor") never
// gets an image URL.
//
// Percentiles come worked out in the files. A tool works one out itself only where the page does it
// in the browser (garbage time included, and raw values against all positions), with the contract's
// function: share below plus half the ties, x100, rounded half to even as the pipeline's Python
// rounds, flipped for lower-is-better stats, over the qualified players of the same pool.
// tools/savant-intl/check.mjs recomputes every such number from the public files.
//
// Not a function itself: Vercel skips api files that start with an underscore.

import { createHash } from 'node:crypto'
import { z } from 'zod'
import { READ_ONLY, SITE, SavantError, ageTenths, day, makeLoader, norm, ordinal, prepare, rank, topTier } from './_core.js'
import { cardUrl as nbaUrl } from './_basketball.js'
import { playerUrl as cbbUrl } from './_cbb.js'

const files = makeLoader('intl', { what: 'International Savant', maxCached: 48, shape: (b) => b && typeof b === 'object' && !Array.isArray(b) })
const PAGE = `${SITE}/international-savant`
const SOURCE = 'International Savant, Western Conference Elitists (wcehoops.com)'
const SEASON_RE = /^\d{4}-\d{2}$/
const SHARDS_DEFAULT = 64
// Attempts a shot-zone stat needs before it stops reading as a small sample (B305). Measured, not chosen: the files'
// other settle points come from pipeline/intl/settle.py, and this is the same method on the zones
// (python3 pipeline/intl/settle.py zones, seasons through 2025-26). Used only where the file has no settle point.
// EuroCup corner threes (650 pairs) and Next Gen long twos (1,442) never settle on their own, so those are the EuroLeague's.
const ZONE_SETTLE = {
  euroleague: { rim_fg: 94.4, smid_fg: 141.3, lmid_fg: 100.0, c3_fg: 89.1, ab3_fg: 398.1, rim_freq: 15.8, mid_freq: 18.8 },
  eurocup: { rim_fg: 70.8, smid_fg: 266.1, lmid_fg: 42.2, c3_fg: 89.1, ab3_fg: 75.0, rim_freq: 23.7, mid_freq: 29.9 },
  nextgen: { rim_fg: 63.1, smid_fg: 105.9, lmid_fg: 100.0, c3_fg: 37.6, ab3_fg: 595.7, rim_freq: 22.4, mid_freq: 15.8 },
}
const MODES = ['adjusted', 'raw', 'with_garbage_time']
const PERS = [75, 100, 40]
const ZONE_STAT = (z) => `${z}_fg`          // the registry's zone stats are <zone>_fg: their labels name the zones

const index = () => files.load('index.json')
const registry = () => files.load('registry.json')
const people = () => files.load('people.json')
const countries = () => files.load('countries.json')
const front = () => files.load('front.json')
const playersDoc = (lg, s) => files.load(`${lg}/${s}/players.json`)
const teamsDoc = (lg, s) => files.load(`${lg}/${s}/teams.json`)
const gamesDoc = (lg, s) => files.load(`${lg}/${s}/games.json`)
// A team's plus-minuses add up to five times its margin, so a game where every man has 0 was never tracked (the feed
// before 2012-13): null, never 0 (B617).
export function realPM(d) {
  const i = ((d && d.log_cols) || []).indexOf('pm')
  if (i < 0) return d
  const rows = Object.values(d.logs || {}).flat()
  const has = new Set(rows.filter((r) => r[i]).map((r) => r[0]))
  for (const r of rows) if (!has.has(r[0])) r[i] = null
  return d
}
const teamDoc = (lg, s, t) => files.load(`${lg}/${s}/team/${t}.json`).then(realPM)
export const shardOf = (id, n = SHARDS_DEFAULT) => parseInt(createHash('md5').update(String(id)).digest('hex').slice(0, 4), 16) % n
async function career(id) {
  const idx = await index()
  const n = (idx.files && idx.files.careers_shards) || SHARDS_DEFAULT
  const doc = await files.load(`careers/${String(shardOf(id, n)).padStart(2, '0')}.json`)
  return doc[id] || null
}

// The page's address, in its own keys (page-src 05a-core.js STATE_KEYS): ?league=&season=&p=<id>, &team=<code>,
// ?view=leaders&stat=, ?view=teams, ?country=<code>; and the card's controls pool, per, adj=0, gt=1.
export function pageUrl(q = {}) {
  const u = new URLSearchParams()
  for (const k of ['view', 'league', 'season', 'p', 'team', 'country', 'stat', 'pool', 'per', 'adj', 'gt']) if (q[k] != null && q[k] !== '') u.set(k, q[k])
  const s = u.toString()
  return s ? `${PAGE}?${s}` : PAGE
}

// ---- the contract's arithmetic ----------------------------------------------------------------
// Python's round(): half to even. The pipeline writes its percentiles with it, so a tie on .5 lands
// where the file's would.
export function roundHalfEven(x) {
  const f = Math.floor(x), d = x - f
  if (Math.abs(d - 0.5) < 1e-9) return f % 2 === 0 ? f : f + 1
  return Math.round(x)
}
// Share of the pool below plus half the ties, x100, rounded; flipped when lower is better.
export function percentile(values, v, lower = false) {
  if (v == null || !values.length) return null
  let less = 0, eq = 0
  for (const x of values) { if (x < v) less++; else if (x === v) eq++ }
  const p = 100 * (less + 0.5 * eq) / values.length
  return roundHalfEven(lower ? 100 - p : p)
}
// A per-possession stat shown per 75 or per 100 possessions, or per 40 minutes at his own pace.
export function scaled(st, v, per, poss, min) {
  if (v == null) return null
  if (st.unit !== 'per') return v
  if (per === 40) return min > 0 && poss != null ? v * poss / min * 40 : null
  return v * per
}
const r2 = (x) => (x == null ? null : Math.round(x * 100) / 100)
const r1 = (x) => (x == null ? null : Math.round(x * 10) / 10)
export function shown(st, v) {
  if (v == null) return null
  if (st.unit === 'pct1') return `${v.toFixed(1)}%`
  if (st.unit === 'sgn1') return `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(1)}`
  if (st.unit === 'num2') return v.toFixed(2)
  return v.toFixed(1)
}
// Minutes played. min goes with poss, garbage time out, and only sets the per 40 rates (files before B302 have min alone).
const minutes = (x) => x.min_all ?? x.min
const record = (r) => `${r.w}-${r.l}${r.d ? `-${r.d}` : ''}`          // a third number is draws
const num = (x) => (typeof x === 'number' && Number.isFinite(x) ? x : null)
const perWord = (per) => (per === 40 ? 'per 40 minutes' : `per ${per} possessions`)
// His other WCE pages, matched by pipeline/intl/links.py (never a guess; unmatched stays unlinked).
function linksOf(l) {
  const out = {}
  const rule = (l && l.rule) || {}
  if (l && l.nba != null) out.nba_savant = { id: l.nba, url: nbaUrl(l.nba), tool: 'nba_get_player_profile', matched_by: rule.nba || null }
  if (l && l.cbb != null) out.cbb_savant = { id: l.cbb, url: cbbUrl(l.cbb), tool: 'cbb_get_player_profile', matched_by: rule.cbb || null }
  if (l && l.draft != null) out.draft_savant = { id: l.draft, tool: 'nba_draft_get_prospect_profile', matched_by: rule.draft || null }
  return out
}
const linksText = (L) => Object.entries(L).map(([k, v]) => `${k.replace('_', ' ')} (${v.url || `${v.tool}, id ${v.id}`})`).join(', ')
const ftIn = (cm) => { if (!cm) return null; const t = Math.round(cm / 2.54); return `${Math.floor(t / 12)}-${t % 12}` }

// ---- leagues and seasons, from index.json only ----------------------------------------------------
const seasonsOf = (L) => (L.seasons || []).slice().sort((a, b) => b.season.localeCompare(a.season))
async function pickLeague(q, { needSeasons = true } = {}) {
  const idx = await index()
  const all = idx.leagues || []
  if (!q) {
    const withData = all.filter((l) => !needSeasons || (l.seasons || []).length).sort((a, b) => (a.tier ?? 9) - (b.tier ?? 9))
    if (!withData.length) throw new SavantError('International Savant has no published seasons yet.')
    return withData[0]
  }
  const k = norm(q).replace(/ /g, '')
  const hit = all.find((l) => [l.key, l.name, l.short].some((x) => norm(x).replace(/ /g, '') === k)) || all.find((l) => norm(l.name).replace(/ /g, '').startsWith(k))
  if (!hit) throw new SavantError(`International Savant covers ${all.map((l) => `${l.name} (${l.key})`).join(', ')}. No league matches "${q}".`)
  return hit
}
function pickSeason(L, s) {
  const ss = seasonsOf(L)
  if (!ss.length) throw new SavantError(`${L.name} has no published season yet.`)
  if (!s) return ss[0]
  const row = ss.find((x) => x.season === s)
  if (!row) throw new SavantError(`${L.name} has ${ss.map((x) => x.season).join(', ')} on file. ${s} is not.`)
  return row
}
const through = (row) => day(row.through)
const withinOne = (L, s) => `Percentiles are within one competition (${L.name}, ${s}); comparing leagues comes with the translation layer.`

// ---- people -------------------------------------------------------------------------------------
const PC = { id: 0, name: 1, iso: 2, league: 3, season: 4, team: 5, minor: 6, pos: 7, leagues: 8 }
async function peopleRows() {
  const d = await people()
  const ix = Object.fromEntries((d.cols || Object.keys(PC)).map((c, i) => [c, i]))
  return d.people.map((r) => ({ id: r[ix.id], name: r[ix.name], iso: r[ix.iso], league: r[ix.league], season: r[ix.season], team: r[ix.team], minor: !!r[ix.minor], pos: r[ix.pos], leagues: r[ix.leagues] || [] }))
}
async function nameOf() { return new Map((await peopleRows()).map((p) => [p.id, p])) }
async function findPerson(q, { league } = {}) {
  const rows = await peopleRows()
  const id = String(q).trim(), kept = ((await people()).moved || {})[id] || id      // a retired id opens the man it became
  const direct = rows.find((p) => p.id === kept)
  if (direct) return direct
  const ranked = rank(prepare(rows), q, (a, b) => String(b.season).localeCompare(String(a.season)))
  let hits = topTier(ranked)
  if (!hits.length || ranked[0].score < 60) {
    const near = ranked.slice(0, 5).map((h) => `${h.row.name} (${h.row.id})`)
    throw new SavantError(`No International Savant player matches "${q}"${near.length ? `. Closest: ${near.join(', ')}` : ''}. Try intl_search_players.`)
  }
  if (hits.length > 1 && league) { const f = hits.filter((h) => h.leagues.includes(league)); if (f.length) hits = f }
  if (hits.length > 1) throw new SavantError(`${hits.length} players match "${q}": ${hits.map((h) => `${h.name}, ${h.team}, ${h.league} ${h.season} (id ${h.id})`).join('; ')}. Ask again with the id.`)
  return hits[0]
}
// The season of his to open: the one asked for, else his newest (the one he played most in, if two).
async function hisSeason(P, leagueQ, season) {
  const c = await career(P.id)
  const idx = await index()
  const L0 = leagueQ ? await pickLeague(leagueQ, { needSeasons: false }) : null
  let ss = (c ? c.seasons : [{ league: P.league, season: P.season, min: 0 }]).filter((s) => (!L0 || s.league === L0.key) && (!season || s.season === season))
  if (!ss.length) {
    const had = (c ? c.seasons : []).map((s) => `${s.league} ${s.season}`).join(', ')
    throw new SavantError(`${P.name} has no ${L0 ? L0.name : ''} line${season ? ` in ${season}` : ''}. On file: ${had || 'nothing'}.`)
  }
  const newest = ss.map((s) => s.season).sort().slice(-1)[0]
  ss = ss.filter((s) => s.season === newest).sort((a, b) => (b.min || 0) - (a.min || 0))
  const L = idx.leagues.find((l) => l.key === ss[0].league)
  if (!L) throw new SavantError(`${ss[0].league} is not a published league.`)
  return { L, row: pickSeason(L, ss[0].season), car: c }
}
async function teamNames(lg, s) {
  const t = await teamsDoc(lg, s).catch(() => ({ teams: [] }))
  return new Map((t.teams || []).map((r) => [r.team, r.name || r.short || r.team]))
}

// ---- one player-season's stats, as the card shows them ------------------------------------------
// The value for a mode, the percentile and its pool (from the file where the file has it, worked out
// as the page does where it does not), the sample against the settle point, "not tracked" apart.
// The page's controls, as one object: pool pos|all|age, adjusted or not, garbage time in or out
// (tools/savant-intl/page-src/05c-player.js mode()). raw values on the position pool are its "raw" pool.
const modeWord = { adjusted: 'schedule-adjusted', raw: 'raw', with_garbage_time: 'raw, garbage time included' }
const pageMode = (pool, mode) => ({ pool: pool === 'position' ? 'pos' : pool, adj: mode === 'adjusted', gt: mode === 'with_garbage_time' })
const MIN_POOL = 20                              // spec §11: no pool under 20 (pipeline/intl/config.py MIN_POOL)
export const widened = (doc, b) => !b || Object.prototype.hasOwnProperty.call(((doc.pools || {}).pos || {}).widened || {}, b)
// The qualified players a percentile is worked out against, as the page picks them; null when a
// same-age pool is under the floor.
export function poolMembers(doc, P, pool) {
  const q = doc.players.filter((x) => x.q)
  if (pool === 'all') return q
  if (pool === 'age') { if (P.age == null) return null; const a = q.filter((x) => x.age != null && Math.abs(x.age - P.age) <= 0.5); return a.length >= MIN_POOL ? a : null }
  return widened(doc, P.pos) ? q : q.filter((x) => x.pos === P.pos)
}
// The pool's name, worded as the page words it (05c-player.js poolLabel).
// A stat with no adjusted version is ranked raw whatever the mode, and says so (B306).
const hasAdjusted = (doc, i) => doc.players.some((x) => x.adj[i] != null)
export function poolLabel(doc, P, m, adjusted = true) {
  const pools = doc.pools || {}
  let lb
  if (m.pool === 'all' || (m.pool === 'pos' && !P.pos)) lb = (pools.all || {}).label
  else if (m.pool === 'age') lb = `${(pools.age || {}).label}, ${doc.season}`
  else if (widened(doc, P.pos)) lb = (pools.pos || {}).widened_label
  else lb = (pools[m.adj ? 'pos' : 'raw'] || {}).label
  lb = String(lb || '').replace(/\{pos\}/g, String(P.pos || 'player').toLowerCase())
  if (!m.adj || !adjusted) lb = lb.replace('schedule-adjusted', 'raw')
  if (m.gt) lb = lb.replace(', raw', ', raw with garbage time')
  return lb
}
// Which of the file's percentiles answers a mode, if one does (05c-player.js storedKey). One
// difference: a player with no position bucket is ranked against all positions, which is what the
// contract says his position pool is (the files' pc.pos carries that for one stat only; the check
// tools/savant-intl/check.mjs holds the files to it).
function storedKey(m, P) {
  if (m.gt) return null
  if (m.pool === 'pos' && !P.pos) return m.adj ? 'all' : null
  if (m.pool === 'pos') return m.adj ? 'pos' : 'raw'
  if (m.adj) return m.pool
  return null
}
const valueOf = (x, i, mode) => (mode === 'raw' ? x.raw[i] : mode === 'with_garbage_time' ? x.gt[i] : (x.adj[i] ?? x.raw[i]))

export function statRow(ctx, st) {
  const { L, doc, P, pool, mode, per } = ctx
  const m = pageMode(pool, mode)
  const i = doc.stats.indexOf(st.key)
  const label = st.key === 'pir' && L.pir_label ? L.pir_label : st.label
  const base = { key: st.key, label, group: st.group, context: st.kind === 'context', lower_is_better: !!st.lower }
  const fam = st.family
  const notTracked = (since) => ({ ...base, tracked: false, value: null, shown: null, percentile: null, note: `not tracked in ${doc.season}${since}` })
  if (i < 0 || !doc.tracked[st.key]) {
    const from = fam === 'box' ? L.box_from : L.pbp_from
    const why = (st.key === 'fd' && (doc.drops || []).find((d) => /^fouls drawn/i.test(d))) || (doc.drops || []).find((d) => (fam === 'pbp' && /play-by-play stats/i.test(d)) || (fam === 'court' && /lineup|on\/off|RAPM/i.test(d)) || (fam === 'shots' && /shot/i.test(d)) || /box scores only/i.test(d))
    return notTracked(why ? ` (${why})` : from ? ` (${fam === 'box' ? 'box scores' : 'play-by-play'} from ${from})` : '')
  }
  if (m.gt && !(doc.families || {}).pbp) {
    const why = (doc.drops || []).find((d) => /play-by-play stats/i.test(d))
    return notTracked(` with garbage time (it needs play-by-play${why ? `; ${why}` : `, from ${L.pbp_from}`})`)
  }
  const v = valueOf(P, i, mode)
  const n = num(P.n[i])
  const adjusted = hasAdjusted(doc, i)
  const kSettle = doc.settle ? (doc.settle[st.settle] ?? doc.settle[st.key] ?? (ZONE_SETTLE[L.key] || {})[st.key] ?? null) : null
  const low = kSettle != null && n != null && n < kSettle
  // On/off's settle point is beyond the measuring grid and beyond any season: said as "beyond", not "at".
  const beyond = kSettle != null && (doc.settle_beyond || []).includes(st.settle ?? st.key)
  const out = { ...base, tracked: true, value: r2(scaled(st, v, per, P.poss, P.min)), shown: shown(st, scaled(st, v, per, P.poss, P.min)), sample: n, settle_point: kSettle, ...(beyond ? { settle_point_is_floor: true } : {}), low_sample: low, schedule_adjusted: m.adj && P.adj[i] != null }
  if (low && P.likely[i] != null) { out.likely_to_settle_at = r2(scaled(st, P.likely[i], per, P.poss, P.min)); out.likely_shown = shown(st, scaled(st, P.likely[i], per, P.poss, P.min)) }
  // A rate on no sample is not a zero: the file can carry 0 over 0 attempts.
  if (n === 0) return { ...out, value: null, shown: null, percentile: null, note: 'no sample' }
  if (v == null) {
    const none = !doc.players.some((x) => valueOf(x, i, mode) != null)
    return { ...out, percentile: null, note: none ? `not computed yet for ${doc.season}` : n ? 'no value (sample too small)' : 'no value' }
  }
  const k = storedKey(m, P)
  let pc, poolN = null, computed = false
  if (k) {
    pc = P.pc[k] ? P.pc[k][i] : null
    if (k === 'pos' || k === 'raw') poolN = widened(doc, P.pos) ? ((doc.pools.all || {}).n || {}).all ?? null : ((doc.pools.pos || {}).n || {})[P.pos] ?? null
    else if (k === 'all') poolN = ((doc.pools.all || {}).n || {}).all ?? null
  } else {
    const members = poolMembers(doc, P, m.pool)
    if (!members) return { ...out, percentile: null, pool: poolLabel(doc, P, m, adjusted), note: 'fewer than 20 qualified players his age (±0.5) this season' }
    const dist = members.map((x) => valueOf(x, i, mode)).filter((x) => x != null)
    pc = percentile(dist, v, st.lower); poolN = dist.length; computed = true
  }
  if (typeof pc !== 'number') return { ...out, percentile: null, pool: poolLabel(doc, P, m, adjusted), note: m.pool === 'age' ? 'the same-age pool is not built for this stat yet' : 'no percentile in the file' }
  const before = m.pool === 'pos' && m.adj && P.pos && P.adj[i] != null && typeof P.pc.raw[i] === 'number' ? P.pc.raw[i] : null
  return { ...out, percentile: pc, pool: poolLabel(doc, P, m, adjusted), pool_players: poolN, ...(before != null ? { before_adjustment: before } : {}), ...(computed ? { worked_out_as_the_page_does: true } : {}) }
}

function statText(r) {
  if (!r.tracked) return `${r.label}: ${r.note}`
  const bits = [`${r.label}${r.context ? ' (context)' : ''}: ${r.shown ?? '—'}`]
  if (r.percentile != null) bits.push(`, ${ordinal(r.percentile)} percentile`)
  else if (r.note) bits.push(` (${r.note})`)
  if (r.sample != null) bits.push(` [n ${r.sample}${r.low_sample ? `, LOW SAMPLE (settles ${r.settle_point_is_floor ? 'beyond' : 'at'} ${r.settle_point})${r.likely_shown ? `, likely to settle at ${r.likely_shown}` : ''}` : ''}]`)
  return bits.join('')
}

async function loadPlayer(player, league, season) {
  if (season && !SEASON_RE.test(season)) throw new SavantError('Season looks like "2026-27".')
  const P0 = await findPerson(player, { league: league ? (await pickLeague(league, { needSeasons: false })).key : null })
  const { L, row, car } = await hisSeason(P0, league, season)
  const doc = await playersDoc(L.key, row.season)
  const P = doc.players.find((x) => x.id === P0.id)
  if (!P) throw new SavantError(`${P0.name} has no ${L.name} line in ${row.season}.`)
  return { P0, L, row, doc, P, car }
}

// ---- the tools ------------------------------------------------------------------------------------
async function leagues({ league }) {
  const idx = await index()
  const ls = league ? [await pickLeague(league, { needSeasons: false })] : idx.leagues
  const F = await front().catch(() => null)
  const names = await nameOf()
  const out = []
  const lines = [`International Savant ${idx.version}: ${idx.leagues.length} competitions, built ${day(idx.built)}, data through ${day(idx.through)}. Rates per ${idx.per_display} possessions (per 100 and per 40 minutes on request). Under-18s have ages but no images.`]
  for (const L of ls) {
    const ss = seasonsOf(L)
    const fr = F && F.leagues ? F.leagues[L.key] : null
    const week = fr && fr.week ? { season: fr.season, round: fr.round ? fr.round.round ?? null : null, games: fr.round ? fr.round.games ?? null : null, from: fr.week[0], to: fr.week[1], leaders: Object.fromEntries(Object.entries(fr.leaders || {}).map(([k, rows]) => [k, rows.map(([id, v, gp]) => ({ id, name: (names.get(id) || {}).name || id, per_game: v, games: gp }))])), top_teams: (fr.top_teams || []).map(([t, net, w, l]) => ({ team: t, net, w, l })) } : null
    out.push({ key: L.key, name: L.name, short: L.short, level: L.level, tier: L.tier, minors: !!L.minors, box_from: L.box_from, pbp_from: L.pbp_from, pools: L.pools, terms: L.terms, seasons: ss.map((s) => ({ season: s.season, tier: s.tier, families: s.families, games: s.games, through: s.through, players: s.players, qualified: s.qualified, teams: s.teams, drops: s.drops, pool_n: s.pool_n })), latest_round: week, url: pageUrl({ league: L.key }) })
    const fam = (s) => Object.entries(s.families || {}).filter(([, v]) => v).map(([k]) => k).join('/') || 'none'
    lines.push(`${L.name} (${L.key}; ${L.level}${L.minors ? '; players under 18' : ''}): box scores from ${L.box_from || '—'}, play-by-play from ${L.pbp_from || '—'}. ${ss.length ? `${ss.length} season${ss.length === 1 ? '' : 's'} on file: ${ss.slice(0, 8).map((s) => `${s.season} (${fam(s)}; ${s.games} games, through ${day(s.through)}; ${s.qualified} of ${s.players} players qualified${(s.drops || []).length ? `; dropped: ${s.drops.join('; ')}` : ''})`).join(', ')}${ss.length > 8 ? `, and ${ss.length - 8} earlier (in structured)` : ''}.` : 'No season published yet.'}`)
    if (week) lines.push(`  Latest round${week.round != null ? ` (${typeof week.round === 'number' ? 'round ' : ''}${week.round})` : ''}, ${week.from === week.to ? week.from : `${week.from} to ${week.to}`}, per game: ${Object.entries(week.leaders).map(([k, rows]) => `${k === 'pir' ? L.pir_label || 'PIR' : k} ${rows.slice(0, 3).map((r) => `${r.name} ${r.per_game}`).join(', ')}`).join('; ')}. Top teams by adjusted net: ${week.top_teams.map((t) => `${t.team} ${t.net > 0 ? '+' : ''}${t.net} (${t.w}-${t.l})`).join(', ')}.`)
  }
  const families = 'Families: box = box-score rates; pbp = play-by-play (assisted makes, garbage time); court = lineups, on/off, RAPM; shots = WCE shot zones and charts. A family a season lacks is not tracked, never zero.'
  lines.push(families, pageUrl())
  return { text: lines.join('\n'), structured: { version: idx.version, built: idx.built, through: idx.through, per_display: idx.per_display, leagues: out, notes: [families], countries: (idx.countries || []).length, source: SOURCE } }
}

async function searchPlayers({ query, league, limit = 10 }) {
  const rows = await peopleRows()
  const L = league ? await pickLeague(league, { needSeasons: false }) : null
  const ranked = rank(prepare(rows.filter((p) => !L || p.leagues.includes(L.key))), query, (a, b) => String(b.season).localeCompare(String(a.season)))
  const idx = await index()
  const lname = new Map(idx.leagues.map((l) => [l.key, l.name]))
  const shared = new Map()
  for (const h of ranked) shared.set(norm(h.row.name), (shared.get(norm(h.row.name)) || 0) + 1)
  const out = []
  for (const h of ranked.slice(0, limit)) {
    const p = h.row
    const tn = await teamNames(p.league, p.season)
    out.push({ id: p.id, name: p.name, team: tn.get(p.team) || p.team, team_code: p.team, latest: { league: p.league, league_name: lname.get(p.league) || p.league, season: p.season }, leagues: p.leagues.map((k) => lname.get(k) || k), position: p.pos, nationality_iso: p.iso, under_18: p.minor, shares_name: (shared.get(norm(p.name)) || 0) > 1, url: pageUrl({ league: p.league, season: p.season, p: p.id }) })
  }
  const text = out.length ? out.map((p) => `${p.name}${p.shares_name ? ' (shares the name: use the id)' : ''}, ${p.team}, ${p.latest.league_name} ${p.latest.season}${p.position ? `, ${p.position}` : ''}${p.under_18 ? ', under 18' : ''} (id ${p.id})`).join('\n') : `No International Savant player matches "${query}".`
  return { text: `${text}\n${pageUrl()}`, structured: { query, total: ranked.length, count: out.length, players: out } }
}

async function profile({ player, league, season, pool, values, per, group }) {
  if (!PERS.includes(per)) throw new SavantError('per is 75, 100 or 40 (minutes).')
  const { L, row, doc, P } = await loadPlayer(player, league, season)
  if (!(L.pools || []).includes(pool)) throw new SavantError(`${L.name} has the pools ${(L.pools || []).join(', ')}.`)
  const R = await registry()
  const groups = (R.groups || []).map((g) => g.toLowerCase())
  const g = String(group || 'all').toLowerCase()
  if (g !== 'all' && !groups.includes(g)) throw new SavantError(`group is all or one of: ${groups.join(', ')}.`)
  const ctx = { L, doc, P, pool, mode: values, per }
  const stats = R.stats.filter((s) => g === 'all' || s.group.toLowerCase() === g).map((s) => statRow(ctx, s))
  const tn = await teamNames(L.key, row.season)
  const team = tn.get(P.team) || P.team
  const labels = [...new Set(stats.map((s) => s.pool).filter(Boolean))]
  const settleKnown = Object.values(doc.settle || {}).some((k) => k != null)
  const url = pageUrl({ league: L.key, season: row.season, p: P.id, pool: pool === 'position' ? null : pool, per: per === 75 ? null : per, adj: values === 'raw' ? 0 : null, gt: values === 'with_garbage_time' ? 1 : null })
  const head = `${P.name}, ${team}, ${L.name} ${row.season}. ${P.pos || 'no position bucket'}${P.listed ? ` (listed ${P.listed})` : ''}; ${P.nat_name || P.nat || 'nationality unknown'}; ${P.age == null ? 'age not available' : `age ${ageTenths(P.age).toFixed(1)} on Feb 1 of the season`}; ${P.ht ? `${P.ht} cm (${ftIn(P.ht)})` : 'height unknown'}${P.wt ? `, ${P.wt} kg` : ''}. ${P.gp} game${P.gp === 1 ? '' : 's'} (${P.gs == null ? 'starts not tracked' : `${P.gs} start${P.gs === 1 ? '' : 's'}`}), ${minutes(P) == null ? 'minutes not listed in the box score' : `${minutes(P)} minutes${P.gp_min != null ? ` in the ${P.gp_min} with minutes listed` : ''}, ${P.poss} possessions${P.min_all != null ? ' outside garbage time' : ''}`}${P.q ? '' : '; NOT QUALIFIED for the pools (needs 25% of team minutes and enough games), so his percentiles say where he would sit'}.`
  const lines = [head, `Percentiles ${labels.length === 1 ? labels[0] : `by pool: ${labels.join(' | ')}`}. ${withinOne(L, row.season)} Rates ${perWord(per)}; values ${modeWord[values]}${values === 'adjusted' ? ' where the stat has it' : ''}.`]
  const notes = [withinOne(L, row.season)]
  if (P.min_all != null) notes.push('His possessions are counted outside garbage time; his minutes are all he played.')
  if (!P.q) notes.push('NOT QUALIFIED for the pools (needs 25% of team minutes and enough games), so his percentiles say where he would sit.')
  if (!settleKnown) { notes.push(`Settle points for ${L.name} ${row.season} are not in the files yet, so no stat is marked low-sample: read each n with care.`); lines.push(notes[notes.length - 1]) }
  for (const r of stats) lines.push(statText(r))
  if ((doc.drops || []).length) lines.push(`Dropped this season: ${doc.drops.join('; ')}.`)
  const links = linksOf(P.links)
  if (Object.keys(links).length) lines.push(`Also on: ${linksText(links)}.`)
  lines.push(`Data through ${through(row)}. ${url}`)
  return {
    text: lines.join('\n'),
    structured: {
      player: { id: P.id, name: P.name, team, team_code: P.team, teams: P.teams, league: L.key, league_name: L.name, season: row.season, position: P.pos, listed_position: P.listed, nationality: P.nat, nationality_iso: P.iso, nationality_name: P.nat_name, age_feb_1: P.age, height_cm: P.ht, weight_kg: P.wt, under_18: !!P.minor, image: P.minor ? null : (P.img || null), games: P.gp, starts: P.gs, minutes: minutes(P), games_with_minutes: P.gp_min ?? P.gp, possessions: P.poss, qualified: !!P.q, links, url },
      pool: { name: pool, labels, within: `one competition and season (${L.name}, ${row.season})` }, values, per, settle_points_known: settleKnown, notes, stats, drops: doc.drops || [], data_through: through(row), source: SOURCE,
    },
  }
}

async function playerCareer({ player, per }) {
  if (!PERS.includes(per)) throw new SavantError('per is 75, 100 or 40 (minutes).')
  const P0 = await findPerson(player)
  const c = await career(P0.id)
  if (!c) throw new SavantError(`${P0.name} has no career file yet.`)
  const [R, idx] = await Promise.all([registry(), index()])
  const by = Object.fromEntries(R.stats.map((s) => [s.key, s]))
  const lg = new Map(idx.leagues.map((l) => [l.key, l]))
  const seasons = []
  for (const s of c.seasons) {
    const L = lg.get(s.league) || { name: s.league, seasons: [] }
    const srow = (L.seasons || []).find((x) => x.season === s.season) || {}
    const nb = s.pos ? (srow.pool_n || {})[s.pos] : null
    // The careers file carries each season's default-pool percentile; its pool, named as players.json names it.
    const poolLabel = s.pos && nb >= 20 ? `vs ${L.name} ${s.pos.toLowerCase()}s, schedule-adjusted, ${s.season}` : `vs all ${L.name} players${s.pos ? ` (too few ${s.pos.toLowerCase()}s)` : ''}, schedule-adjusted, ${s.season}`
    const tn = await teamNames(s.league, s.season)
    const stats = {}
    for (const k of Object.keys(s.pc || {}).concat(['pir']).filter((k, i, a) => a.indexOf(k) === i)) {
      const st = by[k]
      if (!st || !(k in s)) continue
      const v = scaled(st, s[k], per, s.poss, s.min)
      stats[k] = { label: k === 'pir' && L.pir_label ? L.pir_label : st.label, value: r2(v), shown: shown(st, v), percentile: k === 'pir' ? null : (s.pc || {})[k] ?? null }
    }
    seasons.push({ league: s.league, league_name: L.name, season: s.season, team: tn.get(s.team) || s.team, team_code: s.team, position: s.pos, age_feb_1: s.age, games: s.gp, minutes: minutes(s), possessions: s.poss, qualified: !!s.q, pool: poolLabel, stats, url: pageUrl({ league: s.league, season: s.season, p: P0.id }) })
  }
  const within = `Each season's percentiles are within that competition and season (pool named per season), schedule-adjusted where the stat has it; rates ${perWord(per)}. Comparing across leagues comes with the translation layer.`
  const lines = [`${c.name}${c.minor ? ' (under 18)' : ''}, ${c.nat || ''}: ${seasons.length} competition-season${seasons.length === 1 ? '' : 's'}. ${within}`]
  for (const s of seasons) lines.push(`${s.season} ${s.league_name}, ${s.team}: ${s.games} games, ${s.minutes} min${s.qualified ? '' : ' (not qualified)'}; ${Object.values(s.stats).map((x) => `${x.label} ${x.shown ?? '—'}${x.percentile != null ? ` (${ordinal(x.percentile)})` : ''}`).join(', ')}. Pool: ${s.pool}.`)
  const links = linksOf(c.links)
  if (Object.keys(links).length) lines.push(`Also on: ${linksText(links)}.`)
  lines.push(`Data through ${day(idx.through)}. ${pageUrl({ league: seasons.length ? seasons[seasons.length - 1].league : null, season: seasons.length ? seasons[seasons.length - 1].season : null, p: P0.id })}`)
  return { text: lines.join('\n'), structured: { player: { id: P0.id, name: c.name, nationality: c.nat, nationality_iso: c.iso, under_18: !!c.minor, links }, per, seasons, notes: [within], data_through: day(idx.through), source: SOURCE } }
}

const SPLIT_LABEL = { home: 'home', away: 'away', regular: 'regular season', second: 'second stage', playin: 'play-in', playoffs: 'playoffs', finalfour: 'Final Four', vs_top_half: 'vs top-half teams (by adjusted net)' }
async function playerSplits({ player, league, season, per }) {
  if (!PERS.includes(per)) throw new SavantError('per is 75, 100 or 40 (minutes).')
  const { L, row, P } = await loadPlayer(player, league, season)
  const R = await registry()
  const by = Object.fromEntries(R.stats.map((s) => [s.key, s]))
  const tn = await teamNames(L.key, row.season)
  const splits = {}, games = [], zones = {}, bins = []
  for (const t of P.teams || [P.team]) {
    const T = await teamDoc(L.key, row.season, t).catch(() => null)
    if (!T) continue
    for (const [k, v] of Object.entries((T.splits || {})[P.id] || {})) {
      const name = SPLIT_LABEL[k] || (k.startsWith('m') ? `month ${k.slice(1)}` : k)
      const key = (P.teams || []).length > 1 ? `${name} (${t})` : name
      const o = { games: v.gp, minutes: v.min, possessions: v.poss }
      for (const [sk, sv] of Object.entries(v)) {
        if (['gp', 'min', 'poss'].includes(sk) || !by[sk]) continue
        const x = scaled(by[sk], sv, per, v.poss, v.min)
        o[sk] = r2(x)
      }
      splits[key] = o
    }
    const cols = T.log_cols || []
    for (const g of (T.logs || {})[P.id] || []) {
      const o = Object.fromEntries(cols.map((c, i) => [c, g[i]]))
      games.push({ ...o, team: t, opponent: tn.get(o.opp) || o.opp, home: !!o.home })
    }
    const ch = (T.charts || {})[P.id]
    if (ch) {
      for (const [z, [a, m]] of Object.entries(ch.z || {})) { zones[z] = zones[z] || [0, 0]; zones[z][0] += a; zones[z][1] += m }
      for (const b of ch.bins || []) bins.push(b)
    }
  }
  games.sort((a, b) => String(a.date).localeCompare(String(b.date)))
  const tot = Object.values(zones).reduce((n, v) => n + v[0], 0)
  const zoneRows = Object.entries(zones).map(([z, [a, m]]) => ({ zone: z, label: (by[ZONE_STAT(z)] || {}).label || z, fga: a, fgm: m, fg_pct: a ? r1(100 * m / a) : null, share: tot ? r1(100 * a / tot) : 0, ...(a < 20 ? { small_sample: true } : {}) }))
  const notes = [`No percentiles on splits; rates ${perWord(per)}; garbage time included.`]
  const lines = [`${P.name}, ${L.name} ${row.season} splits (no percentiles on splits; rates ${perWord(per)}; garbage time included):`]
  for (const [k, o] of Object.entries(splits)) lines.push(`${k}: ${o.games} g, ${o.minutes} min, pts ${o.pts ?? '—'}, TS ${o.ts ?? '—'}%, 3P ${o.fg3 ?? '—'}%, ast ${o.ast ?? '—'}, reb ${o.reb ?? '—'}, usage ${o.usg ?? '—'}%${o.onoff != null ? `, on/off ${o.onoff > 0 ? '+' : ''}${o.onoff}` : ''}`)
  if (zoneRows.length) lines.push(`Shot zones (WCE zones on FIBA geometry, ${tot} located attempts): ${zoneRows.map((r) => `${r.label} ${r.fgm}/${r.fga} (${r.share}% of shots)${r.fga < 20 ? ' small sample' : ''}`).join('; ')}. The page draws these from ${row.season} bins of ${(await teamDoc(L.key, row.season, P.team).catch(() => ({}))).grid_cm || '?'} cm squares (in structured).`)
  else { notes.push(`Shot zones: ${row.families && row.families.shots ? 'no located attempts' : `not tracked in ${row.season}`}.`); lines.push(notes[notes.length - 1]) }
  if (games.length) lines.push(`Game log (${games.length}): ${games.slice(-8).map((g) => `${g.date} ${g.home ? 'vs' : 'at'} ${g.opponent}: ${g.pts} pts, ${g.reb} reb, ${g.ast} ast in ${g.min == null ? 'unrecorded minutes' : `${g.min} min`}${g.pm != null ? `, ${g.pm > 0 ? '+' : ''}${g.pm}` : ''}`).join('; ')}${games.length > 8 ? '; the full log is in games' : ''}.`)
  lines.push(`Data through ${through(row)}. ${pageUrl({ league: L.key, season: row.season, p: P.id })}`)
  return { text: lines.join('\n'), structured: { player: { id: P.id, name: P.name, under_18: !!P.minor, url: pageUrl({ league: L.key, season: row.season, p: P.id }) }, league: L.key, season: row.season, per, splits, zones: zoneRows, notes, bins: { cols: ['bx', 'by', 'fga', 'fgm'], rows: bins }, games, data_through: through(row) } }
}

async function leaderboard({ stat, league, season, position, values = 'adjusted', per, min_sample, limit, offset = 0 }) {
  if (!PERS.includes(per)) throw new SavantError('per is 75, 100 or 40 (minutes).')
  const R = await registry()
  const st = R.stats.find((x) => x.key === stat) || R.stats.find((x) => norm(x.label) === norm(stat))
  if (!st) throw new SavantError(`Unknown stat "${stat}". Keys: ${R.stats.map((x) => x.key).join(', ')}.`)
  const L = await pickLeague(league)
  const row = pickSeason(L, season)
  const doc = await playersDoc(L.key, row.season)
  const i = doc.stats.indexOf(st.key)
  if (i < 0 || !doc.tracked[st.key]) throw new SavantError(`${st.label} is not tracked in ${L.name} ${row.season}${(doc.drops || []).length ? ` (${doc.drops.join('; ')})` : ''}.`)
  const pool = position === 'all' ? 'all' : 'position'
  const list = doc.players.filter((x) => valueOf(x, i, values) != null && (min_sample == null ? x.q : (x.n[i] || 0) >= min_sample) && (position === 'all' || x.pos === position))
  list.sort((a, b) => (st.lower ? valueOf(a, i, values) - valueOf(b, i, values) : valueOf(b, i, values) - valueOf(a, i, values)))
  const tn = await teamNames(L.key, row.season)
  const label = st.key === 'pir' && L.pir_label ? L.pir_label : st.label
  const rows = list.slice(offset, offset + limit).map((P, k) => {
    const r = statRow({ L, doc, P, pool, mode: values, per }, st)
    return { rank: offset + k + 1, id: P.id, name: P.name, team: tn.get(P.team) || P.team, position: P.pos, under_18: !!P.minor, value: r.value, shown: r.shown, sample: r.sample, low_sample: r.low_sample, percentile: r.percentile, pool: r.pool, qualified: !!P.q, url: pageUrl({ league: L.key, season: row.season, p: P.id }) }
  })
  const pools = [...new Set(rows.map((r) => r.pool).filter(Boolean))]
  const head = `${label} leaders, ${L.name} ${row.season}, ${position === 'all' ? 'all positions' : `${position}s`}, ${values === 'adjusted' && !hasAdjusted(doc, i) ? 'raw (no schedule-adjusted version of this stat)' : modeWord[values]}${st.unit === 'per' ? `, ${perWord(per)}` : ''}; ${min_sample == null ? 'qualified players only' : `every player with a sample of ${min_sample} or more (qualified or not)`} (${list.length} players). Percentiles ${pools.length === 1 ? pools[0] : `by pool: ${pools.join(' | ')}`}. ${withinOne(L, row.season)}`
  return { text: [head, ...rows.map((r) => `${r.rank}. ${r.name}, ${r.team}${r.position ? ` (${r.position})` : ''}: ${r.shown}${r.sample != null ? ` on n ${r.sample}` : ''}${r.low_sample ? ' (low sample)' : ''}${r.percentile != null ? `, ${ordinal(r.percentile)} percentile` : ''}`), `Data through ${through(row)}. ${pageUrl({ view: 'leaders', league: L.key, season: row.season, stat: st.key })}`].join('\n'), structured: { stat: st.key, label, league: L.key, season: row.season, position, values, per, players: list.length, notes: [min_sample == null ? 'Qualified players only.' : `Every player with a sample of ${min_sample} or more (qualified or not).`, withinOne(L, row.season)], offset, ...(offset + rows.length < list.length ? { next_offset: offset + rows.length } : {}), rows, data_through: through(row) } }
}

// best-first direction for each rankable team column (true = lower is better for the team)
const TEAM_LOW = { net: false, adjo: false, adjd: true, ortg: false, drtg: true, tempo: false, sos: false, luck: false, efg: false, tov: true, orb: false, ftr: false, oefg: true, otov: false, drb: false, oftr: true }
const teamVal = (r, k) => (k in (r.four || {}) ? r.four[k] : k in (r.diet || {}) ? r.diet[k] : r[k])
async function findTeam(q, league, season) {
  const idx = await index()
  const ls = league ? [await pickLeague(league)] : idx.leagues.filter((l) => (l.seasons || []).length).sort((a, b) => (a.tier ?? 9) - (b.tier ?? 9))
  const k = norm(q)
  const found = []
  for (const L of ls) {
    let row
    try { row = pickSeason(L, season) } catch (e) { if (league) throw e; continue }
    const t = await teamsDoc(L.key, row.season)
    const hit = t.teams.find((r) => [r.team, r.abbr].some((x) => norm(x) === k)) || t.teams.find((r) => [r.name, r.short].some((x) => norm(x) === k)) || t.teams.find((r) => [r.name, r.short].some((x) => norm(x).includes(k)))
    if (hit) found.push({ L, row, t, r: hit })
  }
  if (!found.length) throw new SavantError(`No ${league ? '' : 'International Savant '}team matches "${q}"${season ? ` in ${season}` : ''}. Teams are named as the league names them, or by code (e.g. from intl_team_rankings).`)
  return { ...found[0], others: found.slice(1).map((f) => `${f.r.name} (${f.L.name})`) }
}

// B526: a man's games for THIS club, which the roster row holds beside his minutes; his season row counts every club he played for.
// Files built before the row had them give the whole season under his last club, minutes and games alike.
export const clubGames = (gp, p) => gp ?? p.gp ?? null

async function teamProfile({ team, league, season }) {
  const { L, row, t, r, others } = await findTeam(team, league, season)
  const doc = await playersDoc(L.key, row.season).catch(() => null)
  const byId = new Map(doc ? doc.players.map((p) => [p.id, p]) : [])
  const n = t.teams.length
  const rankOf = (k) => { const v = teamVal(r, k); if (v == null) return null; return 1 + t.teams.filter((x) => teamVal(x, k) != null && (TEAM_LOW[k] ? teamVal(x, k) < v : teamVal(x, k) > v)).length }
  const ranks = Object.fromEntries(Object.keys(TEAM_LOW).map((k) => [k, { value: teamVal(r, k), rank: rankOf(k) }]))
  const rk = (k) => (ranks[k].rank ? ` (${ordinal(ranks[k].rank)})` : '')
  const roster = (r.roster || []).map(([id, min, gp]) => { const p = byId.get(id) || {}; return { id, name: p.name || id, position: p.pos || null, minutes: min, games: clubGames(gp, p), qualified: !!p.q, under_18: !!p.minor, url: pageUrl({ league: L.key, season: row.season, p: id }) } })
  const g = await gamesDoc(L.key, row.season).catch(() => ({ cols: [], games: [] }))
  const gi = Object.fromEntries((g.cols || []).map((c, i) => [c, i]))
  const tn = new Map(t.teams.map((x) => [x.team, x.name]))
  const results = (g.games || []).filter((x) => x[gi.home] === r.team || x[gi.away] === r.team).map((x) => { const home = x[gi.home] === r.team; const opp = home ? x[gi.away] : x[gi.home]; const pts = home ? x[gi.hs] : x[gi.as], op = home ? x[gi.as] : x[gi.hs]; return { gid: x[gi.gid], date: x[gi.date], phase: (L.phases || {})[x[gi.phase]] || x[gi.phase], opponent: tn.get(opp) || opp, opponent_code: opp, home, neutral: !!x[gi.neutral], pts, opp_pts: op, result: pts > op ? 'W' : pts < op ? 'L' : 'T' } })
  const f = r.four || {}, d = r.diet || {}
  const url = pageUrl({ league: L.key, season: row.season, team: r.team })
  const zl = async (z) => ((await registry()).stats.find((s) => s.key === ZONE_STAT(z)) || {}).label || z
  const diet = []
  for (const [z, v] of Object.entries(d)) diet.push(`${await zl(z)} ${v}%`)
  const noZones = 'Shot diet: shot zones are not tracked this season.'
  const check = t.test ? [`Rating check (held-out margins, ${t.test.n} games): mean absolute error ${t.test.mae_adj} vs ${t.test.mae_net} for plain net rating.`] : []
  const also = others.length ? [`Also matched: ${others.join(', ')}; pass league to choose.`] : []
  const notes = ['Ratings are per 100 possessions with home court fitted; ranks: 1st = best for the team.', ...(diet.length ? [] : [noZones]), ...check, ...also]
  const lines = [`${r.name} (${r.team}), ${L.name} ${row.season}: ${record(r)}. WCE ratings per 100 possessions, home court fitted: adjusted net ${r.net}${rk('net')}, offense ${r.adjo}${rk('adjo')}, defense ${r.adjd}${rk('adjd')}; raw offense ${r.ortg}, defense ${r.drtg}; pace ${r.tempo} per 40${rk('tempo')}; schedule ${r.sos}${rk('sos')}; luck ${r.luck}. Ranks are among the ${n} ${L.name} teams of ${row.season}, 1st = best for the team.`,
    `Four factors. Offense: eFG ${f.efg}%${rk('efg')}, turnovers ${f.tov}%${rk('tov')}, offensive rebounding ${f.orb}%${rk('orb')}, free-throw rate ${f.ftr}${rk('ftr')}. Defense: eFG allowed ${f.oefg}%${rk('oefg')}, turnovers forced ${f.otov}%${rk('otov')}, defensive rebounding ${f.drb}%${rk('drb')}, free-throw rate allowed ${f.oftr}${rk('oftr')}.`,
    diet.length ? `Shot diet (share of located shots, WCE zones): ${diet.join(', ')}.` : noZones,
    `Roster by minutes: ${roster.slice(0, 10).map((x) => `${x.name}${x.position ? ` (${x.position})` : ''} ${x.minutes}`).join(', ')}.`,
    ...(results.length ? [`Latest: ${results.slice(-5).map((x) => `${x.result} ${x.pts}-${x.opp_pts} ${x.home ? 'vs' : 'at'} ${x.opponent} (${x.gid})`).join('; ')}.`] : []),
    ...check, ...also,
    `Data through ${through(row)}. ${url}`]
  return { text: lines.join('\n'), structured: { team: { code: r.team, name: r.name, short: r.short, league: L.key, league_name: L.name, season: row.season, games: r.gp, w: r.w, l: r.l, ...(r.d ? { d: r.d } : {}), adjo: r.adjo, adjd: r.adjd, net: r.net, ortg: r.ortg, drtg: r.drtg, tempo: r.tempo, sos: r.sos, luck: r.luck, four: r.four, diet: r.diet, url }, ranks, ranks_pool: `the ${n} ${L.name} teams, ${row.season}`, home_court_per100: t.home_per100 ?? null, roster, results, notes, data_through: through(row) } }
}

async function teamRankings({ league, season, sort, ascending = false, limit = 100 }) {
  const L = await pickLeague(league)
  const row = pickSeason(L, season)
  const t = await teamsDoc(L.key, row.season)
  const low = TEAM_LOW[sort]
  const best = t.teams.filter((r) => teamVal(r, sort) != null).slice().sort((a, b) => (low ? teamVal(a, sort) - teamVal(b, sort) : teamVal(b, sort) - teamVal(a, sort)))
  const list = (ascending ? best.slice().reverse() : best).slice(0, limit)
  const rows = list.map((r) => ({ rank: 1 + best.filter((x) => (low ? teamVal(x, sort) < teamVal(r, sort) : teamVal(x, sort) > teamVal(r, sort))).length, code: r.team, name: r.name, w: r.w, l: r.l, ...(r.d ? { d: r.d } : {}), value: teamVal(r, sort), net: r.net, adjo: r.adjo, adjd: r.adjd, tempo: r.tempo, url: pageUrl({ league: L.key, season: row.season, team: r.team }) }))
  return { text: [`${L.name} teams, ${row.season}, by ${sort}${low ? ' (lower is better)' : ''}, ${ascending ? 'worst' : 'best'} first; rank is among all ${t.teams.length}:`, ...rows.map((r) => `${r.rank}. ${r.name} (${r.code}) ${record(r)}: ${sort === 'net' ? `net ${r.net}` : `${sort} ${r.value}; net ${r.net}`}${sort === 'adjo' ? '' : `, off ${r.adjo}`}${sort === 'adjd' ? '' : `, def ${r.adjd}`}`), `Data through ${through(row)}. ${pageUrl({ view: 'teams', league: L.key, season: row.season })}`].join('\n'), structured: { league: L.key, season: row.season, sort, teams: rows, of: t.teams.length, data_through: through(row) } }
}

// pipeline/intl/lineups.py's team doc: units by size (cols), each man's on/off, With/Without for every
// pair of regulars (ww_cols), the pair matrix. Its ids are the source's person codes; the team file's
// game logs are keyed by the WCE id that ends in that code, so that is how a code is named.
export function lineupView(lu, T, names, { size, withIds = [], withoutIds = [] }) {
  const wce = Object.keys((T && T.logs) || {})
  const idOf = (code) => wce.find((w) => w === code || w.endsWith(String(code))) || String(code)
  const nm = (code) => (names.get(idOf(code)) || {}).name || String(code)
  const col = Object.fromEntries((lu.cols || []).map((c, i) => [c, i]))
  const units = ((lu.lineups || {})[String(size)] || []).filter((u) => { const ids = u[col.ids].map(idOf); return withIds.every((i) => ids.includes(i)) && !withoutIds.some((i) => ids.includes(i)) }).slice(0, 20)
    .map((u) => ({ players: u[col.ids].map(nm), ids: u[col.ids].map(idOf), possessions: u[col.poss], opp_possessions: u[col.oposs], minutes: u[col.min], games: u[col.gp], ortg: u[col.ortg], drtg: u[col.drtg], net: u[col.net], luck_adjusted: u[col.adj], shrunk: u[col.est] }))
  const onoff = (lu.onoff || []).map((r) => ({ id: idOf(r[0]), name: nm(r[0]), on_poss: r[1], on_net: r[2], on_luck_adjusted: r[3], off_poss: r[4], off_net: r[5], off_luck_adjusted: r[6], luck_adjusted_diff: r[7] }))
  let ww = null
  const W = withIds, O = withoutIds
  if (W.length + O.length === 1) {
    const r = onoff.find((x) => x.id === (W[0] || O[0]))
    if (r) ww = W.length ? { cell: 'on', possessions: r.on_poss, net: r.on_net, luck_adjusted: r.on_luck_adjusted } : { cell: 'off', possessions: r.off_poss, net: r.off_net, luck_adjusted: r.off_luck_adjusted }
  } else if (W.length + O.length === 2) {
    const wc = Object.fromEntries((lu.ww_cols || []).map((c, i) => [c, i]))
    const [x, y] = [...W, ...O]
    const row = (lu.ww || []).find((r) => { const a = idOf(r[wc.a]), b = idOf(r[wc.b]); return (a === x && b === y) || (a === y && b === x) })
    if (row) {
      const aIs = idOf(row[wc.a])
      const onA = W.includes(aIs), onB = W.includes(idOf(row[wc.b]))
      const cell = onA && onB ? 'both' : onA ? 'a' : onB ? 'b' : 'none'
      ww = { cell: { both: 'both on', a: `only ${nm(row[wc.a])}`, b: `only ${nm(row[wc.b])}`, none: 'neither' }[cell], possessions: row[wc[`${cell}_poss`]], net: row[wc[`${cell}_net`]], luck_adjusted: row[wc[`${cell}_adj`]] }
    } else ww = { note: 'that pair is not among the regulars With/Without covers' }
  } else if (W.length + O.length > 2) ww = { note: 'With/Without covers one player or a pair; the units above match the whole filter' }
  return { units, onoff, ww, shrink_k: lu.k || null, league_rates: lu.lg || null, team_line: lu.team_line || null, idOf, nm }
}

async function lineups({ team, league, season, size, with: withNames, without }) {
  if ((withNames || []).length + (without || []).length > 8) throw new SavantError('Name at most four players on and four off.')
  const { L, row, r } = await findTeam(team, league, season)
  const url = pageUrl({ league: L.key, season: row.season, team: r.team })
  const none = `Lineups are not tracked for ${L.name} ${row.season}${(row.drops || []).length ? ` (${row.drops.join('; ')})` : ` (play-by-play from ${L.pbp_from})`}.`
  if (!(row.families || {}).court) return { text: `${none} ${url}`, structured: { notes: [none], team: r.name, league: L.key, season: row.season, built: false, tracked: false, units: [], with_without: null } }
  const T = await teamDoc(L.key, row.season, r.team)
  const lu = T.lineups
  const unbuilt = `${r.name}'s lineups are not built yet for ${L.name} ${row.season}. Team ratings are in intl_team_profile.`
  if (!lu) return { text: `${unbuilt} ${url}`, structured: { notes: [unbuilt], team: r.name, league: L.key, season: row.season, built: false, tracked: true, units: [], with_without: null } }
  const names = await nameOf()
  const men = Object.keys(T.logs || {})
  const pick = (list) => (list || []).map((q) => { const k = norm(q); const id = men.find((x) => x === q || norm((names.get(x) || {}).name) === k) || men.find((x) => norm((names.get(x) || {}).name).includes(k)); if (!id) throw new SavantError(`${q} did not play for ${r.name} in ${row.season}.`); return id })
  const V = lineupView(lu, T, names, { size, withIds: pick(withNames), withoutIds: pick(without) })
  const ww = V.ww ? { with: withNames || [], without: without || [], ...V.ww } : null
  const rule = "net per 100, garbage time out; luck-adjusted sets opponents' 3P% and FT% to the league's; shrunk pulls small samples toward the team"
  const settle = 'on/off does not settle inside a season, so read it as what happened, not how good a player is'
  const lines = [`${r.name}, ${L.name} ${row.season}, ${size}-man units, ${lu.games} games with clean lineups (${rule}):`, ...V.units.slice(0, 8).map((u) => `${u.players.join(', ')}: ${u.possessions} poss, net ${u.net}, luck-adjusted ${u.luck_adjusted}, shrunk ${u.shrunk}`)]
  if (!V.units.length) lines.push(`No ${size}-man units${(withNames || []).length || (without || []).length ? ' match that filter' : ''}.`)
  if (ww) lines.push(ww.note ? `With/Without: ${ww.note}.` : `With ${ww.with.join(', ') || 'anyone'}, without ${ww.without.join(', ') || 'nobody'} (${ww.cell}): ${ww.possessions} possessions, net ${ww.net}, luck-adjusted ${ww.luck_adjusted} per 100.`)
  lines.push(`On/off, luck-adjusted net per 100 on / off (difference; ${settle}): ${V.onoff.slice(0, 8).map((o) => `${o.name} ${o.on_luck_adjusted}/${o.off_luck_adjusted} (${o.luck_adjusted_diff > 0 ? "+" : ""}${o.luck_adjusted_diff})`).join(', ')}.`, `Data through ${through(row)}. ${url}`)
  return { text: lines.join('\n'), structured: { team: r.name, league: L.key, season: row.season, built: true, tracked: true, size, notes: [`Units: ${rule}.`, `Players: ${settle}.`], games: lu.games, units: V.units, with_without: ww, onoff: V.onoff, shrink_k: V.shrink_k, team_line: V.team_line } }
}

async function game({ game_id, league, season }) {   // league and season narrow the search when given
  const idx = await index()
  const ls = league ? [await pickLeague(league)] : idx.leagues
  // the id carries its year: E2026_82 (season 2026-27), or a Next Gen tournament's two digits, JTR26_1,
  // which can be either half of a season (an autumn tournament or a winter one)
  // the ABA League's has one digit before 2010: ABA9_6 is 2009-10
  const id = String(game_id)
  const m4 = id.match(/^[A-Z]+(\d{4})_/), m2 = id.match(/(\d{1,2})_\d+$/)
  const lab = (y) => `${y}-${String(y + 1).slice(-2)}`
  const y = m4 ? +m4[1] : m2 ? 2000 + +m2[1] : null      // Next Gen's J2008 is the 2007-08 final, so both
  const hints = y ? [lab(y), lab(y - 1)] : []
  const tries = []
  for (const L of ls) for (const s of seasonsOf(L)) if (!season || s.season === season) tries.push({ L, s })
  tries.sort((a, b) => hints.includes(b.s.season) - hints.includes(a.s.season))
  let hit = null
  for (const { L, s } of tries.slice(0, 12)) {
    const g = await gamesDoc(L.key, s.season).catch(() => null)
    const x = g && g.games.find((r) => r[0] === game_id)
    if (x) { hit = { L, s, g, x }; break }
  }
  if (!hit) throw new SavantError(`No game ${game_id}${season ? ` in ${season}` : ''}. Game ids are in intl_team_profile's results.`)
  const { L, s, g, x } = hit
  const G = Object.fromEntries(g.cols.map((c, i) => [c, x[i]]))
  const tn = await teamNames(L.key, s.season)
  const names = await nameOf()
  const box = {}
  for (const side of ['home', 'away']) {
    const T = await teamDoc(L.key, s.season, G[side]).catch(() => null)
    const cols = (T && T.log_cols) || []
    const players = []
    for (const [pid, rows] of Object.entries((T && T.logs) || {})) for (const r of rows) if (r[0] === game_id) players.push({ id: pid, name: (names.get(pid) || {}).name || pid, ...Object.fromEntries(cols.slice(1).map((c, i) => [c, r[i + 1]])) })
    players.sort((a, b) => (b.min || 0) - (a.min || 0))
    box[side] = { team: tn.get(G[side]) || G[side], code: G[side], players }
  }
  const pts = (p) => p.reduce((n, r) => n + (r.pts || 0), 0)
  const line = (b) => `${b.team}: ${b.players.slice(0, 6).map((p) => `${p.name} ${p.pts} pts, ${p.reb} reb, ${p.ast} ast, ${p.min == null ? 'minutes not recorded' : `${p.min} min`}${p.pm != null ? `, ${p.pm > 0 ? '+' : ''}${p.pm}` : ''}${p.pir != null ? `, PIR ${p.pir}` : ''}`).join('; ')}`
  const text = [`${G.date} ${(L.phases || {})[G.phase] || G.phase || ''}, ${L.name} ${s.season}: ${box.away.team} ${G.as} at ${box.home.team} ${G.hs}${G.neutral ? ' (neutral site)' : ''}. Box lines from WCE's rebuild (possessions, plus-minus; PIR is ${L.pir_label || 'the league\'s rating'}):`, line(box.home), line(box.away), ...(pts(box.home.players) !== G.hs || pts(box.away.players) !== G.as ? ['(Player points do not sum to the final score in the logs: a player line may be missing.)'] : []), `${pageUrl({ league: L.key, season: s.season, team: G.home })}`].join('\n')
  return { text, structured: { game: { id: game_id, league: L.key, season: s.season, date: G.date, phase: (L.phases || {})[G.phase] || G.phase, home: box.home.team, away: box.away.team, home_pts: G.hs, away_pts: G.as, neutral: !!G.neutral }, box, log_cols: Object.keys((box.home.players[0] || box.away.players[0] || {})), data_through: through(s) } }
}

async function country({ country: q, league, season, limit = 60 }) {   // league and season filter when given
  const idx = await index()
  const list = idx.countries || []
  if (!q) return { text: [`Players by nationality across ${idx.leagues.map((l) => l.name).join(', ')} (every season on file):`, list.slice(0, 40).map((c) => `${c.code} ${c.n}`).join(', '), pageUrl()].join('\n'), structured: { countries: list.map((c) => ({ code: c.code, iso: c.iso, players: c.n })) } }
  // names from the newest season of every league (players.json carries nat_name)
  const nm = new Map()
  for (const L of idx.leagues) { const s = seasonsOf(L)[0]; if (!s) continue; const d = await playersDoc(L.key, s.season).catch(() => null); for (const p of (d ? d.players : [])) if (p.nat && p.nat_name) nm.set(p.nat, p.nat_name) }
  const k = norm(q)
  const c = list.find((x) => norm(x.code) === k || norm(x.iso) === k || norm(nm.get(x.code)) === k) || list.find((x) => norm(nm.get(x.code)).startsWith(k))
  if (!c) throw new SavantError(`No nationality matches "${q}". Use a country name, an IOC-style code (FRA) or an ISO code (fr).`)
  const C = (await countries())[c.code] || { players: [] }
  const L0 = league ? await pickLeague(league, { needSeasons: false }) : null
  const names = await nameOf()
  const by = new Map()
  for (const [pid, lg, s, t] of C.players) {
    if ((L0 && lg !== L0.key) || (season && s !== season)) continue
    const e = by.get(pid) || { id: pid, name: (names.get(pid) || {}).name || pid, under_18: !!(names.get(pid) || {}).minor, seasons: [] }
    e.seasons.push({ league: lg, season: s, team: t })
    by.set(pid, e)
  }
  const rows = [...by.values()].map((e) => ({ ...e, latest: e.seasons.map((x) => x.season).sort().slice(-1)[0] })).sort((a, b) => b.latest.localeCompare(a.latest) || a.name.localeCompare(b.name))
  const lname = new Map(idx.leagues.map((l) => [l.key, l.name]))
  const out = rows.slice(0, limit).map((e) => ({ ...e, seasons: e.seasons.map((x) => ({ ...x, league_name: lname.get(x.league) || x.league })), url: pageUrl({ league: e.seasons[e.seasons.length - 1].league, season: e.seasons[e.seasons.length - 1].season, p: e.id }) }))
  const name = nm.get(c.code) || c.code
  return { text: [`${name} (${c.code}): ${rows.length} player${rows.length === 1 ? '' : 's'}${L0 ? ` in ${L0.name}` : ' across every league'}${season ? `, ${season}` : ''}, newest first:`, ...out.map((e) => `${e.name}${e.under_18 ? ' (under 18)' : ''}: ${e.seasons.map((x) => `${x.league_name} ${x.season} ${x.team}`).join(', ')} (id ${e.id})`), `Data through ${day(idx.through)}. ${pageUrl({ country: c.code })}`].join('\n'), structured: { country: { code: c.code, iso: c.iso, name }, players: rows.length, count: out.length, rows: out, data_through: day(idx.through) } }
}

// ---- declarations -----------------------------------------------------------------------------------
// The listing is paid for in every conversation, so descriptions and inputs are short.
// Every conversation with the connector pays for these names, descriptions and inputs, so they are
// short; seasons and per are checked at run time rather than spelled out in the schema.
const season = z.string().optional().describe('Default: newest.')
const leagueArg = z.string().optional().describe('League key or name.')
const who = z.string().trim().max(80).describe('Name or id.')
const club = z.string().trim().max(60).describe('Team name or code.')
const per = z.number().default(75).describe('75, 100, or 40 (minutes).')
const values = z.enum(MODES).default('adjusted').describe('Schedule-adjusted, raw, or raw with garbage time.')
const open = z.object({}).passthrough()
// what the text half says about how to read the numbers, for an app that shows the model only the structured half (B206)
const notesOut = z.array(z.string()).optional()
const tool = (name, title, description, inputSchema, outputSchema, run) => ({ name, config: { title, description, inputSchema, outputSchema, annotations: { title, ...READ_ONLY } }, run: (a) => { if (a && a.season != null && !SEASON_RE.test(a.season)) throw new SavantError('Season looks like "2026-27".'); return run(a) } })

export const tools = [
  tool('intl_leagues', 'International Savant coverage', 'International Savant\'s leagues (EuroLeague, EuroCup, Next Gen U18, any added since): seasons, what each tracks, data dates, drops; the latest round\'s leaders.', { league: leagueArg }, { version: z.string(), built: z.string(), through: z.string().nullable(), per_display: z.number(), leagues: z.array(open), countries: z.number(), source: z.string(), notes: notesOut }, leagues),
  tool('intl_search_players', 'Search international players', 'Find International Savant players by name (accents and punctuation ignored); shared names come back flagged, each with an id.', { query: z.string().trim().max(80).describe('Name or part of one.') }, { query: z.string(), total: z.number().int(), count: z.number().int(), players: z.array(open) }, searchPlayers),
  tool('intl_get_player_profile', 'International player profile', 'One player-season by stat group: value, percentile with its pool (default: same competition, season and position, schedule-adjusted), sample, settle flag; not tracked apart from zero. Age, never birthdate.', { player: who, league: leagueArg, season, pool: z.enum(['position', 'all', 'age']).default('position').describe('Percentile pool.'), values, per, group: z.string().max(20).default('all').describe('all or a group.') }, { player: open, pool: open, values: z.string(), per: z.number(), settle_points_known: z.boolean(), stats: z.array(open), drops: z.array(z.string()), data_through: z.string(), source: z.string(), notes: notesOut }, profile),
  tool('intl_player_career', 'International player career', 'Every competition-season of one player, with default-pool percentiles and the pool named; links to his NBA, college and draft pages.', { player: who, per }, { player: open, per: z.number(), seasons: z.array(open), data_through: z.string(), source: z.string(), notes: notesOut }, playerCareer),
  tool('intl_player_splits', 'International player splits', 'One player-season\'s splits (home/away, phase, month, vs top-half teams), shot zones with the binned chart, and the game log.', { player: who, season, per }, { player: open, league: z.string(), season: z.string(), per: z.number(), splits: open, zones: z.array(open), bins: open, games: z.array(open), data_through: z.string(), notes: notesOut }, playerSplits),
  tool('intl_leaderboard', 'International Savant leaders', 'Leaders in any stat (the keys in intl_get_player_profile) for one competition-season, each row with its percentile and pool.', { stat: z.string().max(40).default('pts').describe('Stat key.'), league: leagueArg, season, position: z.enum(['all', 'Guard', 'Wing', 'Big']).default('all').describe('Bucket.'), per, min_sample: z.number().optional().describe('Default: qualified only.'), limit: z.number().int().min(1).max(100).default(25).describe('Rows.') }, { stat: z.string(), label: z.string(), league: z.string(), season: z.string(), position: z.string(), values: z.string(), per: z.number(), players: z.number().int(), offset: z.number().int(), next_offset: z.number().int().optional(), rows: z.array(open), data_through: z.string(), notes: notesOut }, leaderboard),
  tool('intl_team_profile', 'International team profile', 'A team-season: WCE adjusted ratings, four factors, pace, schedule, luck, shot diet, each ranked within its league; roster; results with game ids.', { team: club, league: leagueArg, season }, { team: open, ranks: open, ranks_pool: z.string(), home_court_per100: z.number().nullable(), roster: z.array(open), results: z.array(open), data_through: z.string(), notes: notesOut }, teamProfile),
  tool('intl_team_rankings', 'Rank international teams', 'Every team of one league-season ranked by a WCE rating (adjusted net, offense, defense, pace, schedule, luck) or four factor, own or allowed.', { league: leagueArg, season, sort: z.enum(Object.keys(TEAM_LOW)).default('net').describe('Column; o- = allowed.') }, { league: z.string(), season: z.string(), sort: z.string(), teams: z.array(open), of: z.number().int(), data_through: z.string() }, teamRankings),
  tool('intl_lineups', 'International team lineups', 'A team-season\'s 2- to 5-man units (net per 100, luck-adjusted, shrunk), on/off, and With/Without for a player or a pair.', { team: club, league: leagueArg, season, size: z.number().int().min(2).max(5).default(5).describe('Unit size.'), with: z.array(z.string()).optional().describe('On the floor.'), without: z.array(z.string()).optional().describe('Off the floor.') }, { team: z.string(), league: z.string(), season: z.string(), built: z.boolean(), tracked: z.boolean(), size: z.number().optional(), games: z.number().optional(), units: z.array(open), with_without: open.nullable(), onoff: z.array(open).optional(), shrink_k: open.nullable().optional(), team_line: z.array(z.number()).nullable().optional(), notes: notesOut }, lineups),
  tool('intl_game', 'International game', 'One game by id (from intl_team_profile): score, phase and each player\'s WCE box line (possessions, plus-minus, PIR).', { game_id: z.string().max(30).describe('Game id.') }, { game: open, box: open, log_cols: z.array(z.string()), data_through: z.string() }, game),
  tool('intl_country', 'International players by country', 'Players of one nationality across every league and season on file, newest first; with no country, the count for each nationality.', { country: z.string().max(40).optional().describe('Name, FRA or fr.') }, { country: open.optional(), countries: z.array(open).optional(), players: z.number().int().optional(), count: z.number().int().optional(), rows: z.array(open).optional(), data_through: z.string().optional() }, country),
]
