// api/_basketball.js — NBA Savant, as answers. One section of the AI connector
// (api/mcp.js): it knows basketball, the connector only speaks the protocol.
//
// It reads the small files the build writes under /savant-api/basketball/v1/ (see
// scripts/lib/savant-api.mjs): a glossary, a player index, and one file per season in which
// every stat already carries its league and position percentile. Nothing is computed here
// that the page computes — percentiles are read, never re-derived — so an answer from this
// file is the number on the player's card. Loading, caching and name matching are shared
// with the other sections and live in api/_core.js.
//
// WHAT AN ANSWER ALWAYS SAYS
//   - which pool a percentile is from: the league, or his position ("vs. guards")
//   - when a stat is on too small a sample to trust (the page hatches those bars)
//   - when the season did not track a stat at all, rather than showing a zero
//   - where the card is: basketball-savant.html?p=<id>
//
// ONE DELIBERATE DIFFERENCE FROM THE PAGE: signed stats print without a percent sign. The
// page's signed format appends "%" to all of them, which is right for the two FG% diffs and
// wrong for Box Plus/Minus ("+14.2%"). A sign and a number is true for every one of them.
//
// Not a function itself: Vercel skips api files that start with an underscore.

import { z } from 'zod'
import { READ_ONLY, SITE, SavantError, ageTenths, day, makeLoader, miss, ordinal, prepare, rank, signed, thousands, topTier } from './_core.js'
import { RANGE_SHORT, rangeOf, rangeText, AGE_POOLS, NEUTRAL_TEXT, NOTE_TEXT, agePercentile, agePoolInfo, extFor, loadAgeIndex, loadAgePool, wholeAge } from './_basketball-ext.js'
import { contractBlock, contractOf } from './_contract.js'
import { valueLine } from './_value.js'
import { VALUE_SHORT, valueNotes } from './_value-guide.js'

// B221 (Dec 2026): a man is 29 until his birthday. Ages were rounded to a tenth, so 29.95 read "30". His age on a date by
// the calendar: whole years completed, and tenths that are cut, not rounded.
export function ageOn(birthdate, date) {
  const [y, m, d] = String(birthdate).split('-').map(Number), at = new Date(date)
  const turned = (n) => Date.UTC(y + n, m - 1, d)
  let whole = at.getUTCFullYear() - y
  if (turned(whole) > at.getTime()) whole--
  return { whole, tenths: ageTenths(whole + (at.getTime() - turned(whole)) / (turned(whole + 1) - turned(whole))) }
}

const files = makeLoader('savant-api/basketball/v1', { what: 'NBA Savant' })

export const GROUPS = { context: 'ctx', offense: 'off', rebounding: 'reb', defense: 'def', value: 'val' }
const GROUP_ORDER = ['ctx', 'off', 'reb', 'def', 'val']
const PEERS = { Guard: 'guards', Wing: 'wings', Forward: 'forwards', Center: 'centers', Big: 'bigs' }
const WINDOW_TEXT = { season: 'full season', l10: 'last 10 games', l25: 'last 25 games', l75: 'last 75 games' }

const loadMeta = () => files.load('meta.json')
const loadSeason = (season) => files.load(`seasons/${season}.json`)

// The player index, with each name prepared for matching once per load.
const prepared = new WeakMap()
async function loadPlayers() {
  const file = await files.load('players.json')
  let rows = prepared.get(file)
  if (!rows) { rows = prepare(file.players); prepared.set(file, rows) }
  return rows
}

const startYear = (season) => +String(season).slice(0, 4)

// Among equally good name matches: the more recent player, then the longer career.
const recent = (a, b) => startYear(b.to) - startYear(a.to) || b.seasons - a.seasons

// ---- small formatting helpers ----------------------------------------------------------

export const cardUrl = (id) => `${SITE}/nba-savant?p=${encodeURIComponent(id)}`

const tier = (p) => (p >= 82 ? 'elite' : p >= 62 ? 'high' : p >= 40 ? 'avg' : 'low') // the page's word()
const feetInches = (n) => { const t = Math.round(n), f = Math.floor(t / 12); return `${f}'${t - f * 12}"` }

// A stat's value the way the page prints it (its fmt()), with the exceptions in the header:
// signed stats carry no "%", and the composite stats print their number without a tier word
// because both percentiles are stated beside it. Self-creation is the one stat the page
// shows as a word only; it does here too, from the league percentile, as on the default view.
export function display(unit, v, leaguePct) {
  if (miss(v)) return '—'
  switch (unit) {
    case 'pct3': return '.' + String(Math.round(v * 1000)).padStart(3, '0')
    case 'pct1': return (+v).toFixed(1) + '%'
    case 'num1': return (+v).toFixed(1)
    case 'num2': return (+v).toFixed(2)
    case 'num3': return (v < 0 ? '−' : '') + Math.abs(+v).toFixed(3).replace(/^0/, '')
    case 'num0': return String(Math.round(v))
    case 'sgn': return signed(v)
    case 'snum': return signed(v)
    case 'word': return leaguePct == null ? '—' : tier(leaguePct)
    case 'wnum': return (+v).toFixed(1)
    case 'wsgn': return signed(+v)
    case 'ftin': return feetInches(v)
    case 'lb': return `${Math.round(v)} lb`
    case 'sec': return (+v).toFixed(1) + 's'
    case 'inch': return (+v).toFixed(1) + '"'
    default: return String(v)
  }
}

// ---- seasons -------------------------------------------------------------------------

// "2025-26" and "2025-2026" are a season. A bare year is not: "2026" means 2025-26 to
// Basketball Reference and 2026-27 to the league office, so it is refused with both spelled out.
function parseSeason(input, meta) {
  if (input == null || input === '') return null
  const s = String(input).trim().replace(/[‐-―/]/g, '-')
  let m = s.match(/^(\d{4})-(\d{2}|\d{4})$/)
  if (m) {
    const y = +m[1]
    const season = `${y}-${String((y + 1) % 100).padStart(2, '0')}`
    if (+m[2] % 100 !== (y + 1) % 100) throw new SavantError(`"${input}" is not a season. A season spans two years, written like ${season}.`)
    if (!meta.seasons.includes(season)) {
      throw new SavantError(`NBA Savant has no ${season} season. It covers ${meta.seasons[meta.seasons.length - 1]} through ${meta.seasons[0]}.`)
    }
    return season
  }
  m = s.match(/^(\d{4})$/)
  if (m) {
    const y = +m[1]
    const two = (n) => String(n % 100).padStart(2, '0')
    throw new SavantError(`"${input}" is ambiguous. Give the season as two years: ${y - 1}-${two(y)} (ended in ${y}) or ${y}-${two(y + 1)} (began in ${y}).`)
  }
  throw new SavantError(`"${input}" is not a season. Write it like ${meta.latestSeason}.`)
}

const inSpan = (row, season) => startYear(season) >= startYear(row.from) && startYear(season) <= startYear(row.to)
const span = (row) => (row.from === row.to ? row.from : `${row.from} to ${row.to}`)
const candidateLine = (row) => `${row.name} (id ${row.id}): ${row.pos}, ${span(row)}, last team ${row.team}`

// ---- finding the player ----------------------------------------------------------------

// An id ("203999", "br:anderjj01") or a name. An id that moved (meta.moved_ids: a career once split at 1996-97,
// "br:ewingpa01" now 121) finds the player under his id. A name has to land on one player; when it lands on several
// (namesakes), the season is used to choose, and failing that the candidates are listed so the caller can pick by id.
async function resolvePlayer(input, season) {
  const rows = await loadPlayers()
  const raw = String(input || '').trim()
  if (!raw) throw new SavantError('Give a player name or id.')

  const byId = rows.find((r) => String(r.id) === raw)
  if (byId) return byId
  const moved = ((await loadMeta()).moved_ids || {})[raw.toLowerCase()]
  const movedTo = moved != null && rows.find((r) => String(r.id) === String(moved))
  if (movedTo) return movedTo
  if (/^-?\d+$/.test(raw) || /^br:/i.test(raw)) {
    throw new SavantError(`No player has the id "${raw}". Search by name with nba_search_players.`)
  }

  const ranked = rank(rows, raw, recent)
  if (!ranked.length) throw new SavantError(`No player matches "${raw}". Check the spelling, or search with nba_search_players.`)

  const top = ranked[0].score
  let best = topTier(ranked)
  if (best.length > 1 && season) {
    const there = best.filter((r) => inSpan(r, season))
    if (there.length === 1) return there[0]
    if (there.length > 1) best = there
  }
  // One clear answer: the only player at the top, matched on whole words or a prefix. A name
  // that matches only as a near spelling never resolves on its own, even alone: it may be
  // someone who is not in the data, one letter away from someone who is.
  if (best.length === 1 && top >= 60) return best[0]

  const list = (best.length > 1 ? best : ranked.slice(0, 6).map((r) => r.row)).slice(0, 8)
  const why = best.length > 1 ? `${best.length} players match "${raw}"` : `"${raw}" is not an exact match`
  const tip = best.length > 1 && !season ? '\nGiving the season also settles it when only one of them played that year.' : ''
  throw new SavantError(`${why}. Call again with one of these ids:\n${list.map((r) => `- ${candidateLine(r)}`).join('\n')}${tip}`)
}

// ---- search --------------------------------------------------------------------------

export async function searchPlayers({ query, limit = 10 }) {
  const rows = await loadPlayers()
  const ranked = rank(rows, query, recent)
  const shown = ranked.slice(0, limit).map(({ row }) => ({
    id: String(row.id),
    name: row.name,
    position: row.pos,
    team: row.team,
    first_season: row.from,
    last_season: row.to,
    seasons: row.seasons,
    url: cardUrl(row.id),
  }))

  const structured = { query, total: ranked.length, count: shown.length, players: shown }
  if (!shown.length) {
    return { structured, text: `No player in NBA Savant matches "${query}". It covers every player with stats since 1979-80. Check the spelling or try the last name alone.` }
  }
  const head = ranked.length === 1 ? `1 player matches "${query}":` : `${ranked.length} players match "${query}"${ranked.length > shown.length ? `, showing the first ${shown.length}` : ''}:`
  const lines = shown.map((p, i) =>
    `${i + 1}. ${p.name} (id ${p.id}): ${p.position}, ${p.first_season === p.last_season ? p.first_season : `${p.first_season} to ${p.last_season}`}, ${p.seasons} season${p.seasons === 1 ? '' : 's'}, last team ${p.team}. ${p.url}`)
  // Say so when one man is listed twice, so the caller does not read it as two players.
  const names = shown.map((p) => p.name)
  const twice = names.some((n, i) => names.indexOf(n) !== i)
  const note = twice
    ? '\nThe same name can be two different players: each has his own id.'
    : ''
  return { structured, text: `${head}\n${lines.join('\n')}${note}` }
}

// ---- profile -------------------------------------------------------------------------

export async function playerProfile({ player, season, window = 'season', group = 'all', pool: poolArg = 'standard' }) {
  const meta = await loadMeta()
  const wanted = parseSeason(season, meta)
  const who = await resolvePlayer(player, wanted)
  const seasonId = wanted || who.to
  const file = await loadSeason(seasonId)
  const row = file.players.find((p) => String(p.id) === String(who.id))
  if (!row) {
    const where = inSpan(who, seasonId)
      ? `${who.name} has no stats in ${seasonId}; he may not have played that season.`
      : `${who.name} was not in the league in ${seasonId}.`
    throw new SavantError(`${where} NBA Savant has him from ${span(who)}.`)
  }

  let src = row
  if (window !== 'season') {
    if (!file.windows.includes(window)) {
      throw new SavantError(`The ${WINDOW_TEXT[window]} view exists only for ${meta.latestSeason}, the latest season. Ask for the full season of ${seasonId} instead.`)
    }
    src = row.w && row.w[window]
    if (!src) throw new SavantError(`${row.name} has no ${WINDOW_TEXT[window]} numbers in ${seasonId}. Ask for the full season instead.`)
  }

  const groupKey = group === 'all' ? null : GROUPS[group]
  const peers = PEERS[row.pos] || 'his position'
  const low = new Set(src.low || [])
  // The same-age pools (savant-ext/age/): named, and ranked, only when asked for.
  const ageMode = AGE_POOLS[poolArg] || null
  const age = ageMode ? wholeAge(row, seasonId) : null
  const ageIndex = ageMode ? await loadAgeIndex() : null
  const ageInfo = ageMode ? agePoolInfo(ageIndex, age, row.pos, ageMode) : null
  const ageDoc = ageInfo ? await loadAgePool(age) : null
  // Why there is no same-age percentile, when there is none (B89: a pool that failed to load read as "too few")
  const ageWhy = !ageMode ? null : !ageIndex ? 'not_loaded' : age == null ? 'age_unknown' : !ageInfo ? 'too_few' : !ageDoc ? 'not_loaded' : null
  // Season in progress, full season only: where a small-sample number is likely to settle.
  const settle = (window === 'season' && row.settle) || {}
  const stats = []
  const notTracked = []
  const withheld = []
  const seasonOnly = []
  // The October 2026 additions (meta.metrics[].ext): from savant-ext/, ranked as the page ranks them.
  const wantExt = meta.metrics.some((m) => m.ext && (!groupKey || m.group === groupKey))
  const ext = wantExt ? await extFor(file, row.id, window, meta.metrics.filter((m) => m.ext)) : null
  for (const m of meta.metrics) {
    if (groupKey && m.group !== groupKey) continue
    if (startYear(seasonId) < startYear(m.since)) { notTracked.push({ key: m.key, label: m.label, since: m.since }); continue }
    // B215 (Dec 2026): a stat with no rolling window is left out of a last-10/25/75 answer and named in the notes. Its window
    // cell, where it has one, holds the season's number, and was shown as his last ten games.
    if (window !== 'season' && m.season_only) { if (m.ext || row.m[m.key]) seasonOnly.push(m); continue }
    const xc = m.ext ? (ext && ext.cells[m.key]) : null
    const cell = m.ext ? xc : src.m[m.key]
    if (!cell && m.ext && ext && ext.withheld && ext.withheld[m.key]) withheld.push({ key: m.key, label: m.label, reason: ext.withheld[m.key] })
    // a player-level note with no value (hunt.py "not_tracked"): say why, as for a withheld stat
    if (m.ext && xc && xc[0] == null) { if (xc[4]) withheld.push({ key: m.key, label: m.label, reason: NOTE_TEXT[xc[4]] || xc[4] }); continue }
    if (!cell) continue
    const inPool = ageDoc ? agePercentile(ageDoc, ageIndex, m.key, row.pos, ageMode, cell[0], m.lowerIsBetter) : null
    stats.push({
      key: m.key,
      label: m.label,
      group: meta.groups[m.group] || m.group,
      subgroup: m.sub || null,
      value: cell[0],
      display: display(m.unit, cell[0], cell[1]),
      league_percentile: cell[1],
      position_percentile: cell[2],
      ...(inPool ? { pool_percentile: inPool[0], pool_size: inPool[1] } : {}),
      lower_is_better: m.lowerIsBetter,
      low_sample: m.ext ? (xc[3] != null && !!m.lowSampleBelow && xc[3] < m.lowSampleBelow) : low.has(m.key),
      ...(m.ext ? { added: true } : {}),
      ...(m.neutral ? { neutral: true } : {}),
      ...(m.ext && xc[4] === 'floor' ? { at_most: true, note: NOTE_TEXT.floor } : {}),
      ...(m.band && rangeOf(xc[0], xc[5]) ? { range_90: rangeOf(xc[0], xc[5]) } : {}),
      ...(m.settle && (m.ext ? (xc[3] != null && !!m.lowSampleBelow && xc[3] < m.lowSampleBelow) : low.has(m.key))
        ? { settles_around: { sample: m.settle.last, unit: m.settle.unit, hatched_under: m.settle.mean, measured: m.settle.how } } : {}),
      ...(settle[m.key] ? { likely_to_settle: { value: settle[m.key][0], display: display(m.unit, settle[m.key][0], settle[m.key][1]), league_percentile: settle[m.key][1], position_percentile: settle[m.key][2] } } : {}),
    })
  }

  const pool = file.qualified || {}
  const ageThen = wholeAge(row, seasonId)
  const ageFeb = row.birthdate ? ageOn(row.birthdate, `${+seasonId.slice(0, 4) + 1}-02-01`) : null
  const ageNow = file.in_progress && row.birthdate ? ageOn(row.birthdate, Date.now()) : null
  const structured = {
    player: {
      id: String(row.id),
      name: row.name,
      team: row.team,
      position: row.pos,
      age: ageThen,
      ...(ageFeb ? { age_exact: ageFeb.tenths } : {}),
      age_as_of: row.birthdate ? `February 1, ${+seasonId.slice(0, 4) + 1}` : null,
      ...(file.in_progress && row.birthdate ? { age_today: ageNow.tenths } : {}),
      experience: row.exp ?? null,
      qualified: row.qualified,
      games: row.gp,
      minutes: row.min,
    },
    season: seasonId,
    window,
    per_game: row.line
      ? { points: row.line.ppg ?? null, rebounds: row.line.rpg ?? null, assists: row.line.apg ?? null, turnovers: row.line.tpg ?? null, minutes: row.line.mpg ?? null }
      : null,
    pools: {
      league: pool.league ?? null, position: pool[row.pos] ?? null, position_label: peers,
      ...(ageMode ? { selected: ageInfo && ageDoc ? { pool: poolArg, age, size: ageInfo.n, label: ageInfo.label } : null } : {}),
      ...(ageWhy ? { selected_missing: ageWhy } : {}),
    },
    stats,
    not_tracked: notTracked,
    ...(withheld.length ? { withheld } : {}),
    notes: [],
    url: cardUrl(row.id),
    data_as_of: day(meta.through || meta.generated),
    source: 'NBA Savant, Western Conference Elitists (wcehoops.com)',
  }

  // Savant value and the All-Savant Team (full season only; savant-value.js on the page).
  const sv = window === 'season' && row.sv && meta.savant_value ? savantValueOf(row, file, meta) : null
  if (sv) {
    structured.savant_value = sv
    structured.notes.push(`${VALUE_SHORT} Missed games cost him.${sv.all_savant_team && !sv.all_savant_final ? ' His All-Savant place is so far; it becomes an honour when the season ends.' : ''}`)
  }

  // ---- the same thing in words ----
  const L = []
  L.push(`${row.name} (${row.team}, ${row.pos}), ${seasonId}, ${WINDOW_TEXT[window]}`)
  const facts = []
  if (ageThen != null) facts.push(ageNow ? `age ${ageNow.whole} today (${ageNow.tenths.toFixed(1)}), ${ageThen} on February 1` : ageFeb ? `age ${ageThen} (${ageFeb.tenths.toFixed(1)} on February 1)` : `age ${ageThen}`)
  if (row.gp != null) facts.push(`${row.gp} games`)
  if (row.min != null) facts.push(`${thousands(row.min)} minutes`)
  if (facts.length) L.push(`${facts.join(', ').replace(/^a/, 'A')} in ${seasonId}.`)
  if (row.line) {
    const l = row.line
    const one = (v) => (miss(v) ? '\u2014' : (+v).toFixed(1))
    L.push(`Per game${window === 'season' ? '' : ' (full season)'}: ${one(l.ppg)} points, ${one(l.rpg)} rebounds, ${one(l.apg)} assists, ${one(l.tpg)} turnovers, ${one(l.mpg)} minutes.`)
  }
  L.push('')
  // The caveats. They go into the text and, as notes, into the structured result, so a
  // client that only passes one of the two along still carries them. Where the text writes a stat
  // in its own shorthand (B207), its caveat is worded for that shorthand; the notes name the fields.
  const notes = structured.notes
  const threeWay = !!(ageInfo && ageDoc)
  L.push(`Each stat reads: value (league percentile / vs. ${peers} percentile${threeWay ? ' / same-age percentile' : ''}). The pools are the ${pool.league ?? ''} qualified players in ${seasonId} and the ${pool[row.pos] ?? ''} qualified ${peers}.${window === 'season' ? '' : ` Both compare his ${WINDOW_TEXT[window]} with everyone else's.`} Higher is always the better mark: stats tagged "lower is better" are flipped already.`)
  notes.push(`Each stat shows two percentiles. "league" is against all ${pool.league ?? ''} qualified players in ${seasonId}; "vs. ${peers}" is against the ${pool[row.pos] ?? ''} qualified ${peers}.${window === 'season' ? '' : ` Both compare his ${WINDOW_TEXT[window]} with everyone else's.`} A higher percentile is always the better mark: stats tagged "lower is better" are already flipped.`)
  if (ageMode) {
    const minimums = `The minimums are ${ageIndex ? ageIndex.min_age : 30} for same age and ${ageIndex ? ageIndex.min_age_pos : 50} for same age and position.`
    notes.push({
      not_loaded: `No same-age percentile: the same-age pools could not be loaded just now. That is a data or network problem, not his age; the league and position percentiles are unaffected. Ask again shortly.`,
      age_unknown: `No same-age percentile: his age on February 1, ${parseInt(seasonId, 10) + 1} is not on record.`,
      too_few: `No same-age percentile: too few qualified player-seasons at his age${age == null ? '' : ` (${age})`} to rank him. ${minimums}`,
    }[ageWhy] || `pool_percentile is ${ageInfo.label}: qualified player-seasons at his whole-year age on February 1, finished seasons only. A stat with under ${ageIndex.min_stat} values in that pool has no percentile.`)
    L.push(ageWhy ? notes[notes.length - 1] : `Same age is ${ageInfo.label}: qualified player-seasons at his whole-year age on February 1, finished seasons only; no percentile under ${ageIndex.min_stat} values.`)
  }
  if (seasonOnly.length) {
    const core = seasonOnly.filter((m) => !m.ext).map((m) => m.label), more = seasonOnly.length - core.length
    const left = `Full-season numbers only, so left out of the ${WINDOW_TEXT[window]}: ${[...core, ...(more ? [`${more} of the added stats`] : [])].join(', ')}. Ask for the full season to see them.`
    notes.push(left)
    L.push(left)
  }
  if (file.in_progress) {
    notes.push(`${seasonId} is still being played${file.through ? ` (data through ${file.through})` : ''}. Early-season rates rest on small samples and move a lot; the "low sample" tags mark the ones not to lean on yet.`)
    L.push(`${seasonId} is still being played${file.through ? ` (data through ${file.through})` : ''}: early rates move a lot, so do not lean on the ones tagged "low sample" yet.`)
    if ((pool.league ?? 0) < 30) {
      notes.push(`Only ${pool.league ?? 0} players have played enough to qualify so far, too few for percentiles to mean anything. For a percentile view, ask for the previous season.`)
      L.push(notes[notes.length - 1])
    }
  }
  if (!row.qualified) {
    const q = file.qualify || meta.qualify || {}
    notes.push(`He did not qualify for those pools${q.min_mpg && q.min_gp ? ` (${q.min_mpg}+ minutes per game and ${q.min_gp}+ games${file.qualify ? ', pro-rated to the games played so far' : ''})` : ''}, so his percentiles rank a small sample against qualified players. Treat them with caution.`)
    L.push(`He did not qualify for those pools${q.min_mpg && q.min_gp ? ` (${q.min_mpg}+ minutes per game and ${q.min_gp}+ games${file.qualify ? ', pro-rated to games so far' : ''})` : ''}: his percentiles rank a small sample against qualified players, so treat them with caution.`)
  }

  let heading = null
  for (const key of GROUP_ORDER) {
    for (const s of stats.filter((x) => x.group === (meta.groups[key] || key) && !x.added)) {
      const h = s.subgroup && s.subgroup !== s.group ? `${s.group}: ${s.subgroup}` : s.group
      if (h !== heading) { L.push('', h); heading = h }
      // The pools are named once, above: naming them on every line cost a third of the card's stats (B207).
      const pcts = (x, third) => `(${[x.league_percentile, x.position_percentile, ...(third ? [x.pool_percentile] : [])].map((p) => p ?? 'n/a').join('/')})`
      const tags = [s.lower_is_better ? 'lower is better' : null, s.low_sample ? (s.settles_around ? `low sample: settles around ${s.settles_around.sample.toLocaleString('en-US')} ${s.settles_around.unit}` : 'low sample') : null].filter(Boolean)
      const st = s.likely_to_settle
      const toward = st ? `; likely ${st.display} ${pcts(st)}` : ''
      L.push(`- ${s.label}: ${s.display} ${pcts(s, threeWay)}${toward}${tags.length ? ` [${tags.join(', ')}]` : ''}`)
    }
  }
  // The additions, one line per section under its group's name, so a full profile stays readable:
  // "Label value (league pct/position pct)", * for a low sample, ^ for a context stat.
  const added = stats.filter((x) => x.added)
  if (added.length) {
    const pp = (p) => (p == null ? '–' : String(p))
    L.push('', `More stats (value, then league / vs. ${peers} percentile; * = low sample${added.some((x) => x.neutral) ? '; ^ = context, no better direction' : ''}):`)
    for (const key of GROUP_ORDER) {
      const g = meta.groups[key] || key
      if (added.some((x) => x.group === g)) L.push(g)
      const subs = [...new Set(added.filter((x) => x.group === g).map((x) => x.subgroup))]
      for (const sub of subs) {
        const xs = added.filter((x) => x.group === g && x.subgroup === sub)
        L.push(`- ${sub}: ${xs.map((x) => `${x.label} ${x.at_most ? 'at most ' : ''}${x.display}${rangeText(x.range_90)} (${x.at_most ? '≤' : ''}${pp(x.league_percentile)}/${x.at_most ? '≤' : ''}${pp(x.position_percentile)})${x.low_sample ? '*' : ''}${x.neutral ? '^' : ''}`).join('; ')}`)
      }
    }
  }
  if (added.some((x) => x.range_90)) L.push(RANGE_SHORT)
  if (!stats.length) L.push('', 'No stats in this group for that season.')
  if (ext && !ext.available) {
    notes.push(`The ${seasonId} additions (tracking, hustle, matchup, foul, clutch and consistency stats beyond the card's core) could not be loaded right now, or do not reach this season; the card's core stats above are complete.`)
    L.push('', notes[notes.length - 1])
  } else if (ext && ext.window_missing) {
    notes.push(`The additions are full-season numbers for ${seasonId}; ask for the full season to see them.`)
    L.push('', notes[notes.length - 1])
  } else if (stats.some((x) => x.added)) {
    notes.push('Stats marked added: true are the October 2026 additions. They are ranked the same way: against that season\'s qualified players with a value, league-wide and at his position.')
  }
  if (stats.some((s) => s.low_sample)) {
    notes.push('"low sample" means the stat sits below its settle point: with this little sample, more of the number is noise than him. settles_around gives the sample each stat needs, measured on our own seasons (within seasons where the history allows it, otherwise season to season, calibrated against the within-season method).')
    L.push('', '"low sample" (or *): below the stat\'s settle point, so more of the number is noise than him. "settles around" is the sample it needs, measured on our own seasons (within seasons where the history allows, else season to season).')
  }
  if (stats.some((s) => s.likely_to_settle)) {
    notes.push('"likely to settle near" is where a number on a small sample is headed: his number so far blended with his position\'s average, moved toward his own last season, weighted by how much sample the stat needs (measured on 16 seasons). Quote his actual number as what he has done, and this as the better guess at what it will be.')
    L.push('', '"likely": where a small-sample number is likely to settle. It blends his number so far with his position\'s average, moved toward his own last season, weighted by the sample the stat needs (measured on 16 seasons). Quote his actual number as what he has done, "likely" as the better guess at what it will be.')
  }
  if (notTracked.length) L.push('', `Not tracked in ${seasonId}: ${notTracked.map((m) => `${m.label} (since ${m.since})`).join(', ')}.`)
  if (withheld.length) {
    // stats that share a reason are listed together, so the reason is said once
    const byReason = new Map()
    for (const m of withheld) byReason.set(m.reason, [...(byReason.get(m.reason) || []), m.label])
    L.push('', `Not shown in ${seasonId}: ${[...byReason].map(([reason, labels]) => `${labels.join(', ')} (${reason})`).join('; ')}`)
  }
  if (sv) L.push('', savantValueText(row, sv, seasonId, peers))
  // The league's honours that season, as the card's chips show them (accolades())
  if (row.aw && row.aw.length && meta.awards) {
    const word = (c) => (meta.awards.labels || {})[c] || (meta.awards.short || {})[c] || c
    structured.league_honours = row.aw.map((c) => ({ code: c, award: word(c) }))
    L.push('', `League honours, ${seasonId}: ${structured.league_honours.map((h) => h.award).join(', ')}.`)
  }

  // Season facts the card shows under the bars. Latest season, players over the minutes floor.
  if (window === 'season' && group === 'all') {
    const dims = (meta.weakness && meta.weakness.dims) || {}
    const lowMatch = meta.weakness && meta.weakness.low_match
    const floor = (meta.weakness && meta.weakness.min_minutes) || 500
    const names = (list) => list.map((c) => `${c.name} (${c.team}, ${c.score}%)`).join(', ')
    const extra = []
    if (row.comps) {
      structured.comps = row.comps.map((c) => ({ id: String(c.id), name: c.name, team: c.team, match: c.score }))
      extra.push(`Statistical comps, the closest profiles by usage, shooting, playmaking, rebounding and rim protection among players with ${floor}+ minutes (% match): ${names(row.comps)}.`)
    }
    if (row.wflaws) {
      structured.weakest = row.wflaws.map((f) => ({ key: f.k, label: dims[f.k] || f.k, percentile: f.pct }))
      // These are ranked among peers with 500+ minutes, not among qualified players, so a
      // number here can sit a point or two off the same stat's "vs." percentile above.
      const pool500 = `${peers} with ${floor}+ minutes`
      notes.push(`"Where he ranks worst" is ranked among ${pool500}, a slightly different pool from the stat percentiles, so the two can differ by a few points.`)
      extra.push(`Where he ranks worst (percentile among ${pool500}): ${row.wflaws.map((f) => `${dims[f.k] || f.k} (${ordinal(f.pct)})`).join(', ')}. That pool differs slightly from the one above, so the two can differ by a few points.`)
    }
    if (row.wcomps) {
      structured.weakness_comps = row.wcomps.map((c) => ({ id: String(c.id), name: c.name, team: c.team, match: c.score }))
      const best = Math.max(...row.wcomps.map((c) => c.score))
      const thin = lowMatch != null && best <= lowMatch
      extra.push(`Weakness comps, the players who share his flaws (% match): ${names(row.wcomps)}.${thin ? ` That is a low match: nobody in ${seasonId} really shares this weakness profile.` : ''}`)
    }
    if (row.guard) {
      const g = row.guard
      const four = g.f != null
      structured.defensive_matchups = four ? { guards: g.g, wings: g.w, forwards: g.f, centers: g.c, possessions: g.poss ?? null } : { guards: g.g, wings: g.w, bigs: g.b, possessions: g.poss ?? null }
      const shares = four ? `guards ${Math.round(g.g)}%, wings ${Math.round(g.w)}%, forwards ${Math.round(g.f)}%, centers ${Math.round(g.c)}%` : `guards ${Math.round(g.g)}%, wings ${Math.round(g.w)}%, bigs ${Math.round(g.b)}%`
      extra.push(`Who he guards, by share of his defensive matchups: ${shares}${g.poss != null ? ` (${thousands(g.poss)} matchup possessions)` : ''}.`)
    }
    if (row.role && ['Forward', 'Center', 'Big'].includes(row.pos)) {
      const r = row.role
      structured.defensive_role = { perimeter_assignment_rate: r.perim ?? null, rim_contest_rate: r.contest ?? null, rim_fg_allowed_vs_expected: r.rimpm ?? null, possessions: r.poss ?? null, shots_defended: r.dfga ?? null }
      const bits = []
      if (!miss(r.perim)) bits.push(`Perimeter Assignment Rate ${(+r.perim).toFixed(1)}%`)
      if (!miss(r.contest)) bits.push(`Rim Contest Rate ${(+r.contest).toFixed(1)}%`)
      if (!miss(r.rimpm)) bits.push(`Rim FG% Allowed vs Expected ${signed(r.rimpm)} (lower is better)`)
      if (bits.length) extra.push(`Inferred defensive role: ${bits.join(', ')}. It reflects role, not ability: team scheme drives much of it, and matchup data is least reliable during switches.`)
    }
    if (extra.length) L.push('', ...extra)
  }

  if (group === 'all' || group === 'context') {
    const cb = contractBlock(await contractOf(row.id), { season: seasonId })
    if (cb.structured) { structured.contract = cb.structured; L.push('', ...cb.lines) }
    if (cb.note) { structured.notes.push(cb.note); L.push('', cb.note) }
    // what his play and a new deal are worth, in one line, with where the meanings are (api/_value.js)
    const worth = await valueLine(row.id, seasonId)
    if (worth) { structured.contract_value = worth.structured; L.push(worth.text) }
  }
  L.push('', `Card: ${structured.url}`, `Source: ${structured.source}. Data as of ${structured.data_as_of}.`)
  return { structured, text: L.join('\n') }
}

// ---- Savant value and the All-Savant Team -----------------------------------------------

const ONE = { Guard: 'guard', Wing: 'wing', Forward: 'forward', Center: 'center', Big: 'big' }
const TEAM_WORD = ['1st', '2nd']
const SLOT_WORD = { G: 'guard', F: 'forward', C: 'center' }
// The slot a pick filled: 'G' | 'F' | 'C' through 2022-23, null from 2023-24 (positionless).
const slotOf = (file, t, i) => ((file.all_savant_slots || [])[t] || [])[i] ?? null
const sgn = (v) => (v > 0 ? '+' : v < 0 ? '\u2212' : '') + Math.abs(v)
const sgnInt = (v) => sgn(Math.round(v)).replace(/\d+/, (d) => (+d).toLocaleString('en-US'))
const sgn1 = (v) => (v >= 0.05 ? '+' : v <= -0.05 ? '\u2212' : '') + Math.abs(v).toFixed(1)

function savantValueOf(row, file, meta) {
  const [value, rate, rank, parts] = row.sv
  const keys = meta.savant_value.parts
  const onTeam = (file.all_savant || []).findIndex((t) => t.some((id) => String(id) === String(row.id)))
  const at = onTeam >= 0 ? file.all_savant[onTeam].findIndex((id) => String(id) === String(row.id)) : -1
  return {
    points_over_replacement: value,
    per_100_vs_average: rate,
    position_rank: rank,
    qualified_at_position: (file.value_count || {})[row.pos] ?? null,
    parts_per_100: Object.fromEntries(keys.map((k, i) => [k.key, parts[i]])),
    all_savant_team: onTeam >= 0 ? TEAM_WORD[onTeam] : null,
    all_savant_slot: onTeam >= 0 ? slotOf(file, onTeam, at) : null,
    // An honour once the season is over (the page's rule: a full 82 played); a standing before.
    all_savant_final: !(file.in_progress && seasonGames(file) < 82),
  }
}

function savantValueText(row, sv, season, peers) {
  const one = ONE[row.pos] || 'player'
  const parts = Object.entries(sv.parts_per_100).sort((a, b) => b[1] - a[1])
    .map(([k, v]) => `${PART_LABEL[k] || k} ${sgn1(v)}`)
  return `Savant value: ${sgnInt(sv.points_over_replacement)} points over a replacement ${one} in ${season} `
    + `(${sgn1(sv.per_100_vs_average)} per 100 possessions vs. an average ${one})`
    + (sv.position_rank ? `, ${ordinal(sv.position_rank)} of ${sv.qualified_at_position} qualified ${peers}` : ', not qualified')
    + (sv.all_savant_team
      ? (sv.all_savant_final ? `. All-Savant ${sv.all_savant_team} Team${sv.all_savant_slot ? ` (${SLOT_WORD[sv.all_savant_slot]})` : ''}.` : `. On the All-Savant ${sv.all_savant_team} Team so far; it becomes an honour when the season ends.`)
      : '.')
    + ` By part, per 100: ${parts.join(', ')}. It is a season total, so missed games cost him: the most valuable seasons, not the best players.`
}
const PART_LABEL = { scoring: 'scoring', playmaking: 'playmaking', rebounding: 'rebounding', defense: 'defense', floor: 'on-floor impact' }

// The season the team is shown for when none is asked: the newest with two full teams, the
// season in progress included from the night it can name them (the page's rule).
function seasonGames(file) {
  const most = {}
  for (const p of file.players) if (p.team && (p.gp || 0) > (most[p.team] || 0)) most[p.team] = p.gp
  const g = Object.values(most).sort((a, b) => a - b)
  return g.length ? g[Math.floor(g.length / 2)] : 0
}

export async function allSavantTeam({ season, team = 'both' }) {
  const meta = await loadMeta()
  if (!meta.savant_value) throw new SavantError('The All-Savant Team is not in this build of NBA Savant yet.')
  let seasonId = parseSeason(season, meta)
  let file
  const notes = []
  const full = (f) => Array.isArray(f.all_savant) && f.all_savant.length === 2 && f.all_savant.every((t) => t.length === 5)
  if (!seasonId) {
    // The page's rule: the newest season with two full teams, the one in progress included.
    for (const s of meta.seasons) {
      const f = await loadSeason(s)
      if (!full(f)) continue
      seasonId = s
      file = f
      break
    }
    if (!seasonId) throw new SavantError('No season has a full All-Savant Team yet.')
  } else file = await loadSeason(seasonId)
  if (!file.all_savant) throw new SavantError(`No All-Savant Team for ${seasonId}.`)
  const byId = new Map(file.players.map((p) => [String(p.id), p]))
  const want = team === '1' ? [0] : team === '2' ? [1] : [0, 1]
  const teams = want.map((t) => ({
    team: TEAM_WORD[t],
    players: (file.all_savant[t] || []).map((id, i) => {
      const p = byId.get(String(id))
      return {
        id: String(id), name: p.name, team: p.team, slot: slotOf(file, t, i), position: p.pos, games: p.gp ?? null,
        points_over_replacement: p.sv[0], per_100_vs_average: p.sv[1],
        url: cardUrl(id),
      }
    }),
  }))
  if (file.in_progress) notes.push(`${seasonId} is still being played${file.through ? ` (data through ${file.through})` : ''}. The value is a season total, so the team moves as games pile up.`)
  const rule = file.all_savant_rule || null
  notes.push('A player makes one team only. Each value is measured against a replacement player at his NBA Savant position (Guard, Wing, Forward or Center), whatever slot he fills.', ...valueNotes('nba'))
  const structured = {
    season: seasonId,
    in_progress: !!file.in_progress,
    positionless: !(file.all_savant_slots || [[]]).flat().some(Boolean),
    rule,
    teams,
    method: meta.savant_value.what,
    notes,
    url: `${SITE}/nba-savant`,
    data_as_of: day(meta.through || meta.generated),
    source: 'NBA Savant, Western Conference Elitists (wcehoops.com)',
  }
  const L = [`The All-Savant Team, ${seasonId}${file.in_progress && file.through ? ` (through ${file.through})` : ''}`]
  for (const t of teams) {
    L.push('', `${t.team} team:`)
    for (const x of t.players) {
      L.push(`- ${x.slot ? `${x.slot}:` : `${t.players.indexOf(x) + 1}.`} ${x.name} (${x.team}${x.games ? `, ${x.games} games` : ''}), ${sgnInt(x.points_over_replacement)} points over a replacement ${ONE[x.position]} (${sgn1(x.per_100_vs_average)} per 100 vs. an average ${ONE[x.position]}). ${x.url}`)
    }
  }
  L.push('', ...(rule ? [`Rule for ${seasonId}: ${rule}`] : []), meta.savant_value.what, ...notes, '', `Page: ${structured.url}`, `Source: ${structured.source}. Data as of ${structured.data_as_of}.`)
  return { structured, text: L.join('\n') }
}

// ---- the tools -----------------------------------------------------------------------

const pct = z.number().int().min(1).max(99).nullable()
const comp = z.object({ id: z.string(), name: z.string(), team: z.string(), match: z.number() })

// What api/mcp.js registers: { name, config, run }. run returns { text, structured }.
export const tools = [
  {
    name: 'nba_search_players',
    config: {
      title: 'Search NBA players',
      description:
        'Find NBA players in NBA Savant by name: everyone with stats from 1979-80 to the latest season. Each match: id, position, latest team, first and last season, card link. One id per player for his whole career.',
      inputSchema: {
        query: z.string().trim().min(2).max(80).describe('Player name or part of one, e.g. "Jokic", "LeBron James", "Gilgeous".'),
        limit: z.number().int().min(1).max(25).default(10).describe('Most matches to return.'),
      },
      outputSchema: {
        query: z.string(),
        total: z.number().int().describe('How many players matched in all.'),
        count: z.number().int().describe('How many are returned here.'),
        players: z.array(z.object({
          id: z.string().describe('Player id, for nba_get_player_profile.'),
          name: z.string(),
          position: z.string().describe('Guard, Wing, Forward or Center, in his most recent season.'),
          team: z.string().describe('Team in his most recent season.'),
          first_season: z.string(),
          last_season: z.string(),
          seasons: z.number().int().describe('Number of seasons with stats.'),
          url: z.string().describe('His NBA Savant card.'),
        })),
      },
      annotations: { title: 'Search NBA players', ...READ_ONLY },
    },
    run: ({ query, limit }) => searchPlayers({ query, limit }),
  },
  {
    name: 'nba_get_player_profile',
    config: {
      title: 'Get an NBA player\'s Savant profile',
      description:
        'One NBA player\'s NBA Savant card for one season, 1979-80 on (default: his latest): per-game line and ~200 stats, each with two percentiles, vs qualified players league-wide and at his position (guards, wings, forwards or centers): shooting and shot profile, creation, tracking (drives, touches, passing), hustle, matchups, fouls, rebounding, defense, measurements, consistency and value (BPM, win probability added), and his contract (salary, share of the cap, apron and extension lines; each salary tagged by how it was verified). For his latest season also his last 10, 25 or 75 games, comps and who he guards. Untracked stats are listed as not tracked. Links his card.',
      inputSchema: {
        player: z.string().trim().min(1).max(80).describe('Player id from nba_search_players (e.g. "203999") or a full name.'),
        season: z.string().trim().max(12).optional().describe('Season written as two years, e.g. "2025-26". Omit for his most recent season.'),
        window: z.enum(['season', 'l10', 'l25', 'l75']).default('season').describe('"season" (default) or his last 10, 25 or 75 games (latest season only).'),
        group: z.enum(['all', ...Object.keys(GROUPS)]).default('all').describe('"all" (default) or one group. context: minutes, availability, body and athleticism; rebounding: rebound rates and tracking; value: BPM, win shares, VORP, on/off and similar.'),
        pool: z.enum(['standard', 'same_age', 'same_age_position']).default('standard').describe('"same_age" adds a third percentile, vs every qualified player-season at his age on February 1 (1996-97 on, finished seasons); "same_age_position" also at his position.'),
      },
      outputSchema: {
        player: z.object({
          id: z.string(),
          name: z.string(),
          team: z.string(),
          position: z.string().describe('Guard, Wing, Forward or Center that season.'),
          age: z.number().nullable().describe('Whole years completed.'),
          age_exact: z.number().optional().describe('The same age in tenths, cut and never rounded up.'),
          age_as_of: z.string().nullable().describe('The date age is measured on: February 1 of the season, the Basketball-Reference convention. Null where only a whole age is on record (before 1996-97).'),
          age_today: z.number().optional().describe('His age today in tenths, cut and never rounded up. Only while the season is in progress.'),
          experience: z.number().nullable().describe('Years of NBA experience.'),
          qualified: z.boolean().describe('Whether he is in the percentile pools that season.'),
          games: z.number().nullable(),
          minutes: z.number().nullable(),
        }),
        season: z.string(),
        contract: z.record(z.string(), z.any()).optional().describe('His contract now (salary, share of the cap, years left, options, free agency), his team\'s apron line and what it means for him, extension eligibility, and that season\'s salary, each tagged by how it was verified.'),
        contract_value: z.record(z.string(), z.any()).optional(),
        window: z.string().describe('season, l10, l25 or l75.'),
        per_game: z.object({
          points: z.number().nullable(),
          rebounds: z.number().nullable(),
          assists: z.number().nullable(),
          turnovers: z.number().nullable(),
          minutes: z.number().nullable(),
        }).nullable().describe('Full-season per-game line.'),
        pools: z.object({
          league: z.number().nullable().describe('Qualified players that season.'),
          position: z.number().nullable().describe('Qualified players at his position that season.'),
          position_label: z.string().describe('guards, wings, forwards or centers.'),
          selected: z.object({
            pool: z.string(),
            age: z.number().describe('His whole-year age on February 1 of the season.'),
            size: z.number().describe('Qualified player-seasons in the pool.'),
            label: z.string().describe('The pool in words. Say it with any number from it.'),
          }).nullable().optional().describe('The same-age pool, when one was asked for. Null when there is none to rank him in: selected_missing says why.'),
          selected_missing: z.enum(['too_few', 'not_loaded', 'age_unknown']).optional().describe('Why a same-age pool that was asked for is missing: too_few (under the pool\'s minimum of player-seasons at his age), not_loaded (the pools could not be loaded just now; ask again shortly), age_unknown (his age on February 1 is not on record).'),
        }),
        stats: z.array(z.object({
          key: z.string(),
          label: z.string(),
          group: z.string(),
          subgroup: z.string().nullable(),
          value: z.number().describe('Raw value.'),
          display: z.string().describe('The value as the site prints it.'),
          league_percentile: pct.describe('Against all qualified players that season. Higher is better.'),
          position_percentile: pct.describe('Against qualified players at his position. Higher is better.'),
          pool_percentile: pct.optional().describe('Against the same-age pool in pools.selected. Null where this stat has under 20 values in it.'),
          pool_size: z.number().optional().describe('How many values of this stat the same-age pool holds. Stats tracked for part of the history have fewer.'),
          lower_is_better: z.boolean().describe('True when a lower raw value is better. The percentiles are already flipped.'),
          low_sample: z.boolean().describe('True when the stat is below its stabilization threshold.'),
          likely_to_settle: z.object({
            value: z.number(),
            display: z.string(),
            league_percentile: pct,
            position_percentile: pct,
          }).optional().describe('Season in progress only, while his sample is smaller than the stat needs: where the number is likely to settle, and its percentiles among everyone\'s same estimate.'),
          settles_around: z.object({
            sample: z.number().describe('The sample at which his own record and a prior with his last season count equally.'),
            unit: z.string().describe('What the sample counts: possessions, field-goal attempts, games...'),
            hatched_under: z.number().describe('Below this (the low_sample line), more of the number is noise than him.'),
            measured: z.string().describe('"within seasons" or "season to season" (calibrated against the within-season method).'),
          }).optional().describe('Only on low-sample stats: how much sample the stat needs before it settles.'),
          added: z.boolean().optional().describe('True for the October 2026 additions (tracking, hustle, matchups, fouls, clutch, consistency, win probability), ranked the same way.'),
          neutral: z.boolean().optional().describe('A context stat with no better direction (Isolation targeting): a higher percentile means more of it, not better.'),
          at_most: z.boolean().optional().describe('The value is a bound (under Synergy\'s 10-isolation floor): his real number and percentile are at most these.'),
          note: z.string().optional().describe('Why the value is a bound.'),
          range_90: z.record(z.string(), z.number()).optional().describe('RAPM only: the 90% range for his true value.'),
        })),
        not_tracked: z.array(z.object({ key: z.string(), label: z.string(), since: z.string() })).describe('Stats that season did not track.'),
        withheld: z.array(z.object({ key: z.string(), label: z.string(), reason: z.string() })).optional().describe('Stats the season should have but nobody has a value for, with the reason (e.g. the NBA published none).'),
        notes: z.array(z.string()).describe('How to read the numbers: what the pools are, and any caution that applies to this player.'),
        comps: z.array(comp).optional().describe('Closest statistical profiles, among players with 500+ minutes.'),
        weakest: z.array(z.object({ key: z.string(), label: z.string(), percentile: z.number() })).optional().describe('Where he ranks worst among players at his position with 500+ minutes.'),
        weakness_comps: z.array(comp).optional().describe('Players who share his flaws.'),
        defensive_matchups: z.object({ guards: z.number(), wings: z.number(), forwards: z.number().optional(), centers: z.number().optional(), bigs: z.number().optional(), possessions: z.number().nullable() }).optional().describe('Share of his defensive matchups by position guarded, in percent.'),
        defensive_role: z.object({
          perimeter_assignment_rate: z.number().nullable(),
          rim_contest_rate: z.number().nullable(),
          rim_fg_allowed_vs_expected: z.number().nullable(),
          possessions: z.number().nullable(),
          shots_defended: z.number().nullable(),
        }).optional().describe('Forwards and centers only (bigs before the four groups). Reflects role, not ability.'),
        league_honours: z.array(z.object({ code: z.string(), award: z.string() })).optional().describe('The league\'s honours that season: MVP, All-NBA, All-Defensive, All-Star, All-Rookie, Champion and the rest.'),
        savant_value: z.object({
          points_over_replacement: z.number().describe('Points he added that season above a replacement-level player at his position.'),
          per_100_vs_average: z.number().describe('Points per 100 possessions vs. an average player at his position.'),
          position_rank: z.number().int().nullable().describe('Rank by value among qualified players at his position; null if not qualified.'),
          qualified_at_position: z.number().int().nullable(),
          parts_per_100: z.record(z.string(), z.number()).describe('Scoring, playmaking, rebounding, defense, on-floor impact, per 100 vs. an average player at his position.'),
          all_savant_team: z.string().nullable().describe('"1st" or "2nd" when he is on the All-Savant Team that season.'),
          all_savant_slot: z.enum(['G', 'F', 'C']).nullable().optional().describe('The slot he filled on that team through 2022-23 (guard, forward or center, as All-NBA was picked); null from 2023-24, when the team is positionless as All-NBA is.'),
          all_savant_final: z.boolean().describe('True once the season is over, when the All-Savant Team is an honour; false while it is a standing.'),
        }).optional().describe('Full season only: Savant value, the number the All-Savant Team is picked on.'),
        url: z.string().describe('His NBA Savant card.'),
        data_as_of: z.string(),
        source: z.string(),
      },
      annotations: { title: 'Get an NBA player\'s Savant profile', ...READ_ONLY },
    },
    run: ({ player, season, window, group, pool }) => playerProfile({ player, season, window, group, pool }),
  },
  {
    name: 'nba_all_savant_team',
    config: {
      title: 'Get the All-Savant Team',
      description:
        'NBA Savant\'s All-Savant Team for one season, 1979-80 on: an All-NBA 1st and 2nd team by the numbers alone, under the era\'s All-NBA rules (2 guards, 2 forwards, a center through 2022-23, a slot open to anyone with 30% of his minutes there; positionless from 2023-24, with no 65-game minimum since missed games already cost value). Picked by Savant value among qualified players: points added above a replacement-level player at his position, from his own box stats and luck-adjusted on/off, over the possessions he played. Each pick with value, team, games and card link. Default: the newest season, or the last full one during a new season\'s first 10 games.',
      inputSchema: {
        season: z.string().trim().max(12).optional().describe('Season written as two years, e.g. "2025-26". Omit for the current team.'),
        team: z.enum(['1', '2', 'both']).default('both').describe('"1" for the 1st team, "2" for the 2nd, "both" (default).'),
      },
      outputSchema: {
        season: z.string(),
        in_progress: z.boolean().describe('True while that season is still being played.'),
        positionless: z.boolean().describe('True from 2023-24, when the team (like All-NBA) has no positions.'),
        rule: z.string().nullable().describe('The rule that season\'s team was picked under, in words.'),
        teams: z.array(z.object({
          team: z.string().describe('"1st" or "2nd".'),
          players: z.array(z.object({
            id: z.string(),
            name: z.string(),
            team: z.string(),
            slot: z.enum(['G', 'F', 'C']).nullable().describe('The slot he filled: guard, forward or center through 2022-23; null from 2023-24 (positionless, listed by value).'),
            position: z.string().describe('His NBA Savant position (Guard, Wing, Forward or Center), the one his value is measured against.'),
            games: z.number().nullable(),
            points_over_replacement: z.number(),
            per_100_vs_average: z.number(),
            url: z.string(),
          })),
        })),
        method: z.string(),
        notes: z.array(z.string()),
        url: z.string(),
        data_as_of: z.string(),
        source: z.string(),
      },
      annotations: { title: 'Get the All-Savant Team', ...READ_ONLY },
    },
    run: ({ season, team }) => allSavantTeam({ season, team }),
  },
]

// For the other basketball sections (api/_basketball-lists.js): the same files, loader,
// cache and way of finding a player and a season.
export { files, loadMeta, loadSeason, loadPlayers, resolvePlayer, parseSeason, PEERS, WINDOW_TEXT, startYear, inSpan, recent }
