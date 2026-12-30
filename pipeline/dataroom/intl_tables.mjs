// pipeline/dataroom/intl_tables.mjs — International Savant's tables for the analysis engine (savant_sql /
// savant_analyze), added Dec 2026. Like the tables in analysis_tables.mjs they are analysis-only: in the Parquet
// manifest, not the Data Room catalog, so savant_data and savant_dictionary are unchanged. Every row is read from
// the files the page already serves under public/intl/ (the contract: pipeline/intl/README.md, "Public data
// contract"), so a number here is the number on the card.
//
//   intl.games          one row per game: league, phase, both teams, the score
//   intl.player_games   one row per player-game: the box line from each team file's game logs
//   intl.player_seasons one row per player, league and season: bio (age, never a birthdate), volume, the
//                       qualified flag, his position pool, and his NBA / CBB Savant ids where linked
//   intl.player_stats   one row per player, league, season and stat: raw, schedule-adjusted and with-garbage-time
//                       values, the sample and settle point, and the four percentiles with the position pool named
//   intl.units          one row per listed lineup (2 to 5 men) per team-season, from the team files' lineups;
//                       a season appears once its team files carry lineups (none do yet, Dec 2, 2026)
//   intl.movers         one row per player and season on each side (EuroLeague, EuroCup, Next Gen, NBA, D1) for
//                       every player with seasons in two or more of them: the translation layer's training set
//
// One Parquet file per season holds every league of that season (a `league` column, sorted first so a filter on
// it skips row groups); movers is one file (season = 'all', its own season column per row). Leagues and seasons
// come only from public/intl/index.json.gz: nothing here names a league or a season, so a season the build adds
// (the history arrives over a day) is a new file on the next run of parquet_publish.sh intl.
//
// WCE-derived numbers only, as the page holds them: no play-by-play row, no shot row, no birthdate (age only), no
// image URL. Tall stat table on purpose (as nba.player_stats, cbb.player_stats): a new stat is a new row, never a
// new column, so a refresh can never fail the stored schema.
//
// INTL_PUBLIC (default public/intl) points the readers at another copy of the files, for the checks.

import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const DIR = () => path.resolve(ROOT, process.env.INTL_PUBLIC || 'public/intl')
const has = (rel) => existsSync(path.join(DIR(), `${rel}.json.gz`))
const gz = (rel) => JSON.parse(gunzipSync(readFileSync(path.join(DIR(), `${rel}.json.gz`))).toString('utf8'))
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null)
const day = (s) => (s ? String(s).slice(0, 10) : null)
const newer = (a, b) => (!a ? b || null : !b ? a : a > b ? a : b)

// ---- the index: leagues and seasons ------------------------------------------------------------
export const index = () => gz('index')
const leagues = () => index().leagues || []
// Every season any league lists, oldest first, where that league-season has `file` on disk.
function seasonsWith(file) {
  const out = new Set()
  for (const L of leagues()) for (const s of L.seasons || []) if (has(`${L.key}/${s.season}/${file}`)) out.add(s.season)
  return [...out].sort()
}
// The leagues that list `season` and have `file` for it, with the index's row for that league-season.
function leagueSeasons(season, file) {
  const out = []
  for (const L of leagues()) {
    const row = (L.seasons || []).find((s) => s.season === season)
    if (row && has(`${L.key}/${season}/${file}`)) out.push({ L, row })
  }
  if (!out.length) throw new Error(`intl ${season}: no league has ${file} for that season`)
  return out
}
const teamCodes = (league, season) => {
  const d = path.join(DIR(), league, season, 'team')
  return existsSync(d) ? readdirSync(d).filter((f) => f.endsWith('.json.gz')).map((f) => f.slice(0, -8)).sort() : []
}
const teamNames = (league, season) => {
  try { return new Map((gz(`${league}/${season}/teams`).teams || []).map((t) => [t.team, t.name ?? null])) } catch { return new Map() }
}
const playersOf = (league, season) => gz(`${league}/${season}/players`)

// ---- intl.games ----------------------------------------------------------------------------------
function readGames(season) {
  const columns = ['league', 'game_id', 'date', 'phase', 'phase_name', 'home', 'home_name', 'away', 'away_name', 'home_pts', 'away_pts', 'neutral']
  const rows = []
  let through = null
  for (const { L, row } of leagueSeasons(season, 'games')) {
    const g = gz(`${L.key}/${season}/games`)
    const C = Object.fromEntries(g.cols.map((c, i) => [c, i]))
    const at = (r, c) => (C[c] === undefined || r[C[c]] === undefined ? null : r[C[c]])
    const names = teamNames(L.key, season)
    for (const r of g.games) {
      const ph = at(r, 'phase')
      rows.push([L.key, at(r, 'gid'), day(at(r, 'date')), ph, (L.phases || {})[ph] ?? null, at(r, 'home'), names.get(at(r, 'home')) ?? null,
        at(r, 'away'), names.get(at(r, 'away')) ?? null, num(at(r, 'hs')), num(at(r, 'as')), at(r, 'neutral') == null ? null : !!at(r, 'neutral')])
      through = newer(through, day(at(r, 'date')))
    }
    through = newer(through, day(row.through))
  }
  return { columns, rows, through }
}

// ---- intl.player_games ---------------------------------------------------------------------------
const LOG = { gid: 'game_id', opp: 'opponent', pm: 'plus_minus' }
function readPlayerGames(season) {
  const base = ['league', 'game_id', 'date', 'team', 'team_name', 'opponent', 'home', 'player_id', 'player', 'pos']
  let stats = null
  const rows = []
  let through = null
  for (const { L } of leagueSeasons(season, 'players')) {
    const names = teamNames(L.key, season)
    const who = new Map((playersOf(L.key, season).players || []).map((p) => [p.id, p]))
    for (const team of teamCodes(L.key, season)) {
      const t = gz(`${L.key}/${season}/team/${team}`)
      const cols = t.log_cols || []
      const C = Object.fromEntries(cols.map((c, i) => [c, i]))
      // the box columns: every log column the base does not already carry, in the file's order
      const box = cols.filter((c) => !['gid', 'date', 'opp', 'home'].includes(c))
      if (!stats) stats = box
      const extra = box.filter((c) => !stats.includes(c))
      if (extra.length) stats = [...stats, ...extra]
      for (const [pid, games] of Object.entries(t.logs || {})) {
        const p = who.get(pid) || {}
        for (const g of games) {
          const at = (c) => (C[c] === undefined || g[C[c]] === undefined ? null : g[C[c]])
          rows.push({ head: [L.key, at('gid'), day(at('date')), team, names.get(team) ?? null, at('opp'), at('home') == null ? null : !!at('home'), pid, p.name ?? null, p.pos ?? null], at })
          through = newer(through, day(at('date')))
        }
      }
    }
  }
  if (!stats) throw new Error(`intl player_games ${season}: no team files`)
  const columns = [...base, ...stats.map((c) => LOG[c] || c)]
  return { columns, rows: rows.map((r) => [...r.head, ...stats.map((c) => num(r.at(c)))]), through }
}

// ---- intl.player_seasons and intl.player_stats ---------------------------------------------------
// A pool label with the player's position in it, as the page and the connector word it (build.py, api/_intl.js).
const posPool = (pools, pos) => {
  const p = (pools || {}).pos || {}
  const widened = !!(pos && p.widened && pos in p.widened)
  const label = (widened ? p.widened_label : p.label) || null
  return { label: label && pos ? label.replace('{pos}', pos.toLowerCase()) : label, widened, n: widened ? num(((pools.all || {}).n || {}).all) : num((p.n || {})[pos]) }
}
function readPlayerSeasons(season) {
  const columns = ['league', 'player_id', 'player', 'team', 'teams', 'pos', 'listed_pos', 'nat', 'nat_name', 'age', 'height_cm', 'weight_kg', 'minor',
    'gp', 'gs', 'min', 'min_no_garbage', 'poss', 'qualified', 'pos_pool', 'pos_pool_n', 'pos_pool_widened', 'nba_player_id', 'cbb_player_id', 'draft_id', 'tier', 'adjust_method']
  const rows = []
  let through = null
  for (const { L, row } of leagueSeasons(season, 'players')) {
    const d = playersOf(L.key, season)
    for (const p of d.players || []) {
      const pool = posPool(d.pools, p.pos)
      const ln = p.links || {}
      rows.push([L.key, p.id, p.name ?? null, p.team ?? null, Array.isArray(p.teams) ? p.teams : null, p.pos ?? null, p.listed ?? null, p.nat ?? null, p.nat_name ?? null,
        num(p.age), num(p.ht), num(p.wt), !!p.minor, num(p.gp), num(p.gs), num(p.min_all ?? p.min), num(p.min), num(p.poss), p.q === true,
        pool.label, pool.n, pool.widened, ln.nba == null ? null : String(ln.nba), ln.cbb == null ? null : String(ln.cbb), ln.draft ?? null, d.tier ?? null, d.adjust_method ?? null])
    }
    through = newer(through, day(row.through))
  }
  return { columns, rows, through }
}

const UNIT = { per: 'per possession', pct1: 'percent', sgn1: 'see definition (signed)', num1: 'number', num2: 'number' }
function readPlayerStats(season) {
  const reg = Object.fromEntries((gz('registry').stats || []).map((s) => [s.key, s]))
  const columns = ['league', 'player_id', 'player', 'team', 'pos', 'qualified', 'stat', 'label', 'stat_group', 'kind', 'unit', 'lower_better', 'family',
    'raw', 'adjusted', 'with_garbage', 'sample', 'sample_of', 'settle_k', 'low_sample', 'likely',
    'pct_pos', 'pct_pos_raw', 'pct_all', 'pct_age', 'pct_pos_pool', 'definition']
  const rows = []
  let through = null
  for (const { L, row } of leagueSeasons(season, 'players')) {
    const d = playersOf(L.key, season)
    const keys = d.stats || []
    const settle = d.settle || {}
    for (const p of d.players || []) {
      const pool = posPool(d.pools, p.pos).label
      const pc = p.pc || {}
      keys.forEach((key, i) => {
        if (d.tracked && d.tracked[key] === false) return            // not tracked that season: no row, never a zero
        const raw = num((p.raw || [])[i]), adj = num((p.adj || [])[i]), gt = num((p.gt || [])[i])
        if (raw === null && adj === null && gt === null) return
        const st = reg[key] || {}
        const n = num((p.n || [])[i])
        const k = num(settle[st.settle] ?? settle[key] ?? null)
        rows.push([L.key, p.id, p.name ?? null, p.team ?? null, p.pos ?? null, p.q === true, key, st.label ?? key, st.group ?? null, st.kind ?? null,
          UNIT[st.unit] ?? st.unit ?? null, st.kind === 'context' ? null : !!st.lower, st.family ?? null,
          raw, adj, gt, n, st.n ?? null, k, k != null && n != null && n < k, num((p.likely || [])[i]),
          num((pc.pos || [])[i]), num((pc.raw || [])[i]), num((pc.all || [])[i]), num((pc.age || [])[i]), pool, st.what ?? null])
      })
    }
    through = newer(through, day(row.through))
  }
  return { columns, rows, through }
}

// ---- intl.units ----------------------------------------------------------------------------------
// The team files' `lineups` (pipeline/intl/lineups.py: {cols, k, lineups: {"5": [row], ...}}), null until the
// lineup build publishes them. Ids are put in the players.json form (the "el" prefix) whatever the file holds.
const lineupCache = new Map()
function lineupsOf(league, season) {
  const key = `${DIR()}|${league}|${season}`
  if (!lineupCache.has(key)) {
    const out = []
    for (const team of teamCodes(league, season)) {
      const t = gz(`${league}/${season}/team/${team}`)
      if (t.lineups && typeof t.lineups === 'object' && t.lineups.lineups) out.push([team, t.lineups])
    }
    lineupCache.set(key, out)
  }
  return lineupCache.get(key)
}
function unitSeasons() {
  const out = new Set()
  for (const L of leagues()) for (const s of L.seasons || []) if (!out.has(s.season) && lineupsOf(L.key, s.season).length) out.add(s.season)
  return [...out].sort()
}
function readUnits(season) {
  const columns = ['league', 'team', 'team_name', 'size', 'unit_id', 'p1', 'p2', 'p3', 'p4', 'p5', 'players', 'poss', 'opp_poss', 'min', 'gp', 'ortg', 'drtg', 'net', 'net_luck_adj', 'net_est', 'k']
  const rows = []
  let through = null
  for (const { L, row } of leagueSeasons(season, 'players')) {
    const teams = lineupsOf(L.key, season)
    if (!teams.length) continue
    const names = teamNames(L.key, season)
    const ps = playersOf(L.key, season).players || []
    const name = new Map(ps.map((p) => [p.id, p.name]))
    const bare = new Map(ps.map((p) => [String(p.id).replace(/^[a-z]+/, ''), p.id]))
    // the players file's id prefix ("el"), taken from its own ids: a man in a lineup with no box line still gets it
    const pre = ps.length ? (String(ps[0].id).match(/^[a-z]+/) || [''])[0] : ''
    const idOf = (x) => { const v = String(x).trim(); return name.has(v) ? v : bare.get(v) ?? (/^[a-z]/.test(v) ? v : pre + v) }
    for (const [team, doc] of teams) {
      const C = Object.fromEntries((doc.cols || []).map((c, i) => [c, i]))
      for (const [size, list] of Object.entries(doc.lineups || {})) {
        for (const r of list || []) {
          const at = (c) => (C[c] === undefined || r[C[c]] === undefined ? null : r[C[c]])
          const ids = (at('ids') || []).map(idOf).sort()
          rows.push([L.key, team, names.get(team) ?? null, Number(size), ids.join('-'), ids[0] ?? null, ids[1] ?? null, ids[2] ?? null, ids[3] ?? null, ids[4] ?? null,
            ids.map((x) => name.get(x) ?? x).join(' / '), num(at('poss')), num(at('oposs')), num(at('min')), num(at('gp')), num(at('ortg')), num(at('drtg')),
            num(at('net')), num(at('adj')), num(at('est')), num((doc.k || {})[size])])
        }
      }
    }
    through = newer(through, day(row.through))
  }
  if (!rows.length) throw new Error(`intl units ${season}: no team file carries lineups`)
  return { columns, rows, through }
}

// ---- intl.movers ---------------------------------------------------------------------------------
const MOVER_STATS = ['pts', 'ast', 'reb', 'ts', 'usg', 'fg3', 'ft', 'tov_pct', 'ast_pct', 'orb_pct', 'drb_pct', 'stl_pct', 'blk_pct', 'tpar', 'ftr']
function readMovers() {
  const m = gz('movers')
  const columns = ['player_id', 'player', 'nba_player_id', 'cbb_player_id', 'league', 'season', 'team', 'gp', 'min', 'mpg', 'poss', ...MOVER_STATS]
  const rows = []
  for (const p of m.players || []) {
    const ln = p.links || {}
    for (const [dom, sides] of Object.entries(p.sides || {})) {
      for (const s of sides || []) {
        rows.push([p.id, p.name ?? null, ln.nba == null ? null : String(ln.nba), ln.cbb == null ? null : String(ln.cbb), dom, s.season ?? null, s.team == null ? null : String(s.team),
          num(s.gp), num(s.min), num(s.mpg), num(s.poss ?? (dom === 'nba' ? s.n : null)), ...MOVER_STATS.map((k) => num(s[k]))])
      }
    }
  }
  return { columns, rows, through: day(index().through) }
}

// ---- definitions ---------------------------------------------------------------------------------
const SRC = 'International Savant (WCE), from each league\'s public game data (EuroLeague\'s engine: box score, play-by-play, shot locations; the ABA League\'s game pages: box score, play-by-play, no shot locations); derived numbers only'
const def = (definition, unit, first_season, caveat = null, source = SRC) => ({ definition, unit, source, first_season, ...(caveat ? { caveat } : {}) })
// "EuroLeague 2000-01, EuroCup 2002-03": each league's first season of a data family, from the index.
const firsts = (field) => leagues().map((L) => `${L.name} ${L[field] || '?'}`).join(', ')
const NOT_BETTING = 'Not for betting: Sportradar holds EuroLeague betting-data rights through 2031, and nothing from International Savant may feed a betting feature.'
const JOIN = 'Ids: player_id is International Savant\'s ("el" + EuroLeague\'s person code; "ab" + the ABA League\'s for a man only there), team a club code that can repeat across leagues, so join on league, season and the id.'

function dictionaries() {
  const BOX = firsts('box_from'), PBP = firsts('pbp_from')
  const common = {
    league: def('The competition\'s key in public/intl/index.json (euroleague, eurocup, aba, nextgen ...). SELECT DISTINCT league, season lists what is held.', 'text', BOX),
    player_id: def('International Savant\'s player id: "el" + EuroLeague\'s person code, or "ab" + the ABA League\'s for a man only there. The same man keeps it across leagues and seasons.', 'id', BOX),
    player: def('Display name, as the page shows it.', 'text', BOX),
    team: def('Club code for the season (the league\'s own). A code can mean different clubs in different leagues: join on league too.', 'code', BOX),
    team_name: def('Club name for that season.', 'text', BOX),
    pos: def('Guard, Wing or Big, as International Savant assigns it (its own model, not the listed position).', 'text', BOX),
    qualified: def('In the percentile pools: enough games and a large enough share of his team\'s minutes for that league-season.', 'flag', BOX, 'Next Gen tournaments are short, so its games bar is lower.'),
    game_id: def('The league\'s game code for the league-season (e.g. E2026_1, ABA26_1); joins intl.games and intl.player_games.', 'id', BOX),
    date: def('Game date (local).', 'date', BOX),
  }
  return {
    'intl.games': {
      ...common,
      phase: def('Phase code: RS regular season, PI play-in, PO playoffs, FF Final Four, TS/E Top 16, QF, SF, F (by league; phase_name spells it out).', 'code', BOX),
      phase_name: def('The phase in words, from the league\'s entry in the index.', 'text', BOX),
      home: def('Home club code.', 'code', BOX), home_name: def('Home club name.', 'text', BOX),
      away: def('Away club code.', 'code', BOX), away_name: def('Away club name.', 'text', BOX),
      home_pts: def('Home final score.', 'points', BOX), away_pts: def('Away final score.', 'points', BOX),
      neutral: def('Played at a neutral site (a Final Four, a Next Gen tournament).', 'flag', BOX),
    },
    'intl.player_games': {
      ...common,
      opponent: def('Opponent club code.', 'code', BOX),
      home: def('His team was at home.', 'flag', BOX),
      min: def('Minutes played.', 'minutes', BOX, 'Null where the box has him playing with no minutes and the play-by-play cannot say how long.'),
      pts: def('Points.', 'count', BOX), reb: def('Rebounds.', 'count', BOX), ast: def('Assists.', 'count', BOX, 'FIBA also credits an assist on a foul that leads to made free throws; the box counts those as the league does.'),
      stl: def('Steals.', 'count', BOX), blk: def('Blocks.', 'count', BOX), tov: def('Turnovers.', 'count', BOX),
      fgm: def('Field goals made.', 'count', BOX), fga: def('Field goals attempted.', 'count', BOX),
      fg3m: def('Threes made.', 'count', BOX), fg3a: def('Threes attempted.', 'count', BOX),
      ftm: def('Free throws made.', 'count', BOX), fta: def('Free throws attempted.', 'count', BOX),
      pf: def('Personal fouls, technical and unsportsmanlike variants included (as the official box counts them).', 'count', BOX),
      poss: def('His team\'s offensive possessions while he was on the floor.', 'possessions', PBP, 'Counted from the play-by-play\'s substitutions where it exists; estimated from the box before that, and in a game whose play-by-play cannot be cut into possessions (more than 10% off the box formula).'),
      plus_minus: def('Point margin while he was on the floor.', 'points', PBP, 'Null or unreliable where the play-by-play is missing.'),
      pir: def('The competition\'s own Performance Index Rating for the game, computed by WCE from the box (it matches the league\'s on every 2026-27 player-game).', 'index points', BOX),
    },
    'intl.player_seasons': {
      ...common,
      team: def('His main club that season (most minutes).', 'code', BOX),
      teams: def('Every club he played for in that league-season, as a JSON array.', 'JSON array of codes', BOX),
      listed_pos: def('The position the league lists.', 'text', BOX),
      nat: def('Nationality, FIBA three-letter code.', 'code', BOX), nat_name: def('Nationality in words.', 'text', BOX),
      age: def('Age on Feb 1 of the season\'s second calendar year, from the birthdate the league publishes (the birthdate itself is never here).', 'years', BOX, 'Null where no birthdate is known or the published one is impossible for the competition (placeholder dates are withheld, not shown).'),
      height_cm: def('Listed height.', 'cm', BOX), weight_kg: def('Listed weight.', 'kg', BOX, 'Often missing.'),
      minor: def('Under 18 (or, in a youth competition, no birthdate known): the page shows no photo.', 'flag', BOX),
      gp: def('Games played.', 'count', BOX), gs: def('Games started.', 'count', BOX), min: def('Minutes played, garbage time and all, as the box has them.', 'minutes', BOX, 'Over the games whose minutes are known; null when none are.'),
      min_no_garbage: def('Minutes with garbage time out: goes with poss, for per-40 rates (value x poss / min_no_garbage x 40).', 'minutes', BOX, 'Equal to min in seasons without play-by-play, where garbage time cannot be told.'),
      poss: def('Offensive possessions on the floor, garbage time out: the sample behind per-possession stats.', 'possessions', BOX, 'Estimated from the box in seasons without play-by-play.'),
      pos_pool: def('The pool his position percentiles (intl.player_stats.pct_pos) are against, in words, e.g. "vs EuroLeague guards, schedule-adjusted, 2026-27". Pools never mix leagues or seasons.', 'text', BOX),
      pos_pool_n: def('Qualified players in that pool.', 'count', BOX),
      pos_pool_widened: def('Too few qualified players at his position, so his position percentiles are against all positions.', 'flag', BOX),
      nba_player_id: def('His NBA Savant id (nba tables\' player_id, as text: CAST to join the BIGINT tables) where International Savant links him.', 'id', BOX, 'Absent is not proof he never played in the NBA: links are only made when sure.', 'International Savant links (pipeline/intl/links.py: matched, never guessed)'),
      cbb_player_id: def('His CBB Savant id (cbb tables\' player_id) where linked.', 'id', BOX, 'As nba_player_id.', 'International Savant links'),
      draft_id: def('His Draft Savant prospect key where linked.', 'text', BOX, null, 'International Savant links'),
      tier: def('"full": play-by-play, lineups and shot locations; otherwise box-score stats only.', 'text', BOX),
      adjust_method: def('How the season\'s schedule adjustment was made (chosen by a held-out test of players who changed leagues).', 'text', BOX),
    },
    'intl.player_stats': {
      ...common,
      stat: def('The stat\'s key, as the intl_ tools take it. SELECT DISTINCT stat, label, stat_group, unit, definition FROM intl.player_stats WHERE season = \'2026-27\'.', 'text', BOX),
      label: def('The stat\'s name on the card.', 'text', BOX), stat_group: def('Card group: Impact, Scoring, Shooting, Playmaking, Rebounding, Defense, Context.', 'text', BOX),
      kind: def('"skill" (has a better direction) or "context" (how much, not how good).', 'text', BOX),
      unit: def('The unit of raw, adjusted, with_garbage and likely: "per possession" (multiply by 75 for the page\'s per 75, by 100 for per 100), "percent" (0-100), "number", or "see definition" (signed numbers: RAPM and on/off are points per 100 possessions, shotmk FG% points).', 'text', BOX),
      lower_better: def('True when lower is the better mark; null for a context stat.', 'flag', BOX),
      family: def('The data it needs: box (box score), pbp (play-by-play), court (clean lineups from the play-by-play), shots (shot locations). A season without that family has no rows for the stat.', 'text', BOX),
      raw: def('The value for the season, garbage time out.', 'see unit', BOX),
      adjusted: def('Schedule-adjusted value (for the opponents he faced), where the stat has one: what the page ranks by default.', 'see unit', BOX, 'Null for stats that are not adjusted.'),
      with_garbage: def('The value with garbage time included.', 'see unit', PBP, 'Null where there is no play-by-play to find garbage time.'),
      sample: def('The stat\'s sample (sample_of names it: possessions, attempts, rebound chances ...).', 'count', BOX),
      sample_of: def('What sample counts, as the registry names it (poss, n_fga, n_fg3a, on_poss ...).', 'text', BOX),
      settle_k: def('The sample at which the stat settles in this competition (half signal, half noise).', 'same as sample', BOX, 'Null where the settle points are not in the files yet (2026-27 at first build): then low_sample is false for every row and each sample must be read with care.'),
      low_sample: def('sample below settle_k: the hatched bar on the page.', 'flag', BOX, 'False where settle_k is null.'),
      likely: def('Where a low-sample value is likely to settle (shrunk toward his position\'s average, or for 3P% toward a prior from FT% and three-point rate).', 'see unit', BOX, 'Only for low-sample values.'),
      pct_pos: def('Percentile against the pool in pct_pos_pool (same league, season and position, schedule-adjusted), 0-100, higher is better (flipped for lower-is-better stats).', 'percentile', BOX, 'Never average percentiles, and never compare them across leagues: each belongs to its pool.'),
      pct_pos_raw: def('The same position pool, unadjusted values (the page\'s thin tick).', 'percentile', BOX),
      pct_all: def('Percentile against every qualified player in the league-season, schedule-adjusted.', 'percentile', BOX),
      pct_age: def('Percentile against qualified players of the same age (within half a year) in the league-season, or every season of the competition where that pool is under 20.', 'percentile', BOX, 'Null where no pool is big enough or his age is unknown.'),
      pct_pos_pool: def('pct_pos\'s pool in words.', 'text', BOX),
      definition: def('What the stat measures, from the stat registry (public/intl/registry.json).', 'text', BOX),
    },
    'intl.units': {
      ...common,
      team: def('Club code.', 'code', PBP),
      size: def('Men in the unit: 5 (lineups), 4, 3, 2 (pairs).', 'count', PBP),
      unit_id: def('Its player ids, sorted, joined by "-".', 'id', PBP),
      p1: def('First player id of the unit (sorted). p1 to p5: WHERE \'el003469\' IN (p1, p2, p3, p4, p5).', 'id', PBP, 'Almost every id has a row in intl.player_seasons; one that does not is a man the lineup build saw on the floor with no box line that season (one in 2026-27 EuroCup, Dec 2026): players then shows his id.'), p2: def('Second player id.', 'id', PBP), p3: def('Third player id (null for a pair).', 'id', PBP),
      p4: def('Fourth player id (5- and 4-man units).', 'id', PBP), p5: def('Fifth player id (lineups).', 'id', PBP),
      players: def('The names, in p1-p5 order.', 'text', PBP),
      poss: def('Own offensive possessions together.', 'possessions', PBP), opp_poss: def('Opponent possessions together.', 'possessions', PBP),
      min: def('Minutes together.', 'minutes', PBP), gp: def('Games together.', 'count', PBP),
      ortg: def('Points scored per 100 possessions.', 'per 100 possessions', PBP), drtg: def('Points allowed per 100 possessions.', 'per 100 possessions', PBP),
      net: def('ortg - drtg.', 'per 100 possessions', PBP),
      net_luck_adj: def('Net with opponents\' 3P% and FT% set to the competition-season\'s averages (NBA Savant\'s Lineups adjustment).', 'per 100 possessions', PBP),
      net_est: def('net_luck_adj pulled toward the team\'s own by k possessions: (poss x net_luck_adj + k x team) / (poss + k).', 'per 100 possessions', PBP),
      k: def('The k possessions used in net_est for this unit size.', 'possessions', PBP),
    },
    'intl.movers': {
      player_id: common.player_id, player: common.player,
      nba_player_id: def('NBA Savant id where linked (text).', 'id', 'all', null, 'International Savant links'),
      cbb_player_id: def('CBB Savant id where linked.', 'id', 'all', null, 'International Savant links'),
      league: def('The side: euroleague, eurocup, aba, nextgen (International Savant), nba (NBA Savant), d1 (CBB Savant).', 'text', 'all'),
      season: def('That side\'s season, as its product labels it (\'2025-26\').', 'season', 'all', 'This is the row\'s own season; the file is season = \'all\' for the table, so filter on this column.'),
      team: def('Team that season: a club code (international), an NBA abbreviation, or an ESPN team id (D1).', 'text', 'all'),
      gp: def('Games (international and D1 sides).', 'count', 'all'), min: def('Minutes (international and D1).', 'minutes', 'all'), mpg: def('Minutes per game (NBA side).', 'minutes', 'all'),
      poss: def('Possessions on the floor: International Savant\'s count, or NBA Savant\'s sample for points per 75 on the NBA side.', 'possessions', 'all', 'Null on the D1 side.'),
      pts: def('Points per possession (x75 for per 75).', 'per possession', 'all'), ast: def('Assists per possession.', 'per possession', 'all'), reb: def('Rebounds per possession.', 'per possession', 'all'),
      ts: def('True shooting %.', 'percent', 'all'), usg: def('Usage %.', 'percent', 'all'), fg3: def('3P%.', 'percent', 'all'), ft: def('FT%.', 'percent', 'all'),
      tov_pct: def('Turnover % (international and D1).', 'percent', 'all'), ast_pct: def('Assist % (international and D1).', 'percent', 'all'),
      orb_pct: def('Offensive rebound % (international and D1).', 'percent', 'all'), drb_pct: def('Defensive rebound % (international and D1).', 'percent', 'all'),
      stl_pct: def('Steal %.', 'percent', 'all'), blk_pct: def('Block %.', 'percent', 'all'), tpar: def('Three-point attempt rate (threes per 100 shots).', 'percent', 'all'), ftr: def('Free throws per 100 shots.', 'percent', 'all'),
    },
  }
}
const dictFor = (key) => dictionaries()[key]

// Stated types: a count can be whole in one season and fractional in another (possessions estimated from the box
// before play-by-play), and settle points arrive with a later build. Without these the first season's values
// would fix a type a later season cannot fit.
const T = (dbl, int = []) => Object.fromEntries([...dbl.map((c) => [c, 'DOUBLE']), ...int.map((c) => [c, 'BIGINT'])])
const TYPES = {
  'intl.games': T([], ['home_pts', 'away_pts']),
  'intl.player_games': T(['min', 'poss', 'plus_minus', 'pir'], ['pts', 'reb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'pf']),
  'intl.player_seasons': T(['age', 'height_cm', 'weight_kg', 'min', 'min_no_garbage', 'poss'], ['gp', 'gs', 'pos_pool_n']),
  'intl.player_stats': T(['raw', 'adjusted', 'with_garbage', 'sample', 'settle_k', 'likely', 'pct_pos', 'pct_pos_raw', 'pct_all', 'pct_age']),
  'intl.units': T(['poss', 'opp_poss', 'min', 'ortg', 'drtg', 'net', 'net_luck_adj', 'net_est', 'k'], ['size', 'gp']),
  'intl.movers': T(['gp', 'min', 'mpg', 'poss', ...MOVER_STATS]),
}

export const INTL = () => ({
  'intl.games': {
    row: 'game (international club basketball)',
    note: `One row per game of every league International Savant publishes (EuroLeague, EuroCup, ABA League, Next Gen U18), one Parquet file per season with every league in it: filter on league. Final scores and phase; join intl.player_games on league, season and game_id. ${NOT_BETTING}`,
    sort: ['league', 'date', 'game_id'],
    seasons: async () => seasonsWith('games'),
    read: async (season) => readGames(season),
    types: TYPES['intl.games'],
    get dictionary() { return dictFor('intl.games') },
  },
  'intl.player_games': {
    row: 'player-game (international box line)',
    note: `One row per player per game, from each team file's game log: the full-game box line (garbage time in), possessions on the floor and plus-minus where the play-by-play exists, and the league's PIR. ${JOIN} Season rates and percentiles are in intl.player_stats (garbage time out there). ${NOT_BETTING}`,
    sort: ['league', 'date', 'team', 'player_id'],
    seasons: async () => seasonsWith('players'),
    read: async (season) => readPlayerGames(season),
    types: TYPES['intl.player_games'],
    get dictionary() { return dictFor('intl.player_games') },
  },
  'intl.player_seasons': {
    row: 'player-league-season (International Savant)',
    note: `One row per player, league and season as International Savant holds it: club, position group, nationality, age (never a birthdate), size, games, minutes, possessions, the qualified flag, the pool his position percentiles are against, and his NBA Savant, CBB Savant and Draft Savant ids where linked (join nba.player_seasons on CAST(nba_player_id AS BIGINT) = player_id, cbb.player_seasons on cbb_player_id = player_id). A player in two leagues has two rows. ${JOIN}`,
    sort: ['league', 'team', 'player_id'],
    seasons: async () => seasonsWith('players'),
    read: async (season) => readPlayerSeasons(season),
    types: TYPES['intl.player_seasons'],
    get dictionary() { return dictFor('intl.player_seasons') },
  },
  'intl.player_stats': {
    row: 'player-league-season-stat (every International Savant card stat)',
    note: 'One row per player, league, season and stat: the raw value (garbage time out), the schedule-adjusted value the page ranks by default, the value with garbage time, the sample and settle point, and the four percentiles (position pool, named in pct_pos_pool; the same pool raw; all positions; same age). Per-possession stats are stored per possession: x75 for the page\'s per 75. A stat with no row was not tracked that season (box-only seasons have no play-by-play, lineup or shot stats) or has no value for him: never a zero. Percentiles are within one league and season: never compare them across leagues (that waits for the translation layer). stat keys: SELECT DISTINCT stat, label, stat_group, unit FROM intl.player_stats WHERE season = \'2026-27\'.',
    sort: ['league', 'stat', 'team', 'player_id'],
    seasons: async () => seasonsWith('players'),
    read: async (season) => readPlayerStats(season),
    types: TYPES['intl.player_stats'],
    get dictionary() { return dictFor('intl.player_stats') },
  },
  'intl.units': {
    row: 'lineup, team-season (2 to 5 men)',
    note: 'One row per listed unit of a team-season: fives, fours, threes and pairs, with possessions, ratings per 100, the luck-adjusted net (opponents\' 3P% and FT% at the competition\'s averages) and the estimate pulled toward the team by k possessions, as NBA Savant\'s Lineups tab computes them. Only what the team file lists: a unit needs 20 (fives), 30, 40 or 50 (pairs) possessions together, and at most the top 40 (60 pairs) by possessions are kept, so this is not every unit. Seasons with play-by-play only; garbage time in. Find a player\'s units with WHERE \'<player_id>\' IN (p1, p2, p3, p4, p5).',
    sort: ['league', 'team', 'size'],
    seasons: async () => unitSeasons(),
    read: async (season) => readUnits(season),
    types: TYPES['intl.units'],
    get dictionary() { return dictFor('intl.units') },
  },
  'intl.movers': {
    row: 'player-side-season (players in two or more of EuroLeague, EuroCup, the ABA League, Next Gen, NBA, D1)',
    note: 'One row per player and season on each side he played (league: euroleague, eurocup, aba, nextgen, nba, d1), for every player with seasons in two or more: per-possession rates and percentages from each product\'s own published numbers (International Savant raw, garbage time out; NBA Savant; CBB Savant). The training set for the translation layer: rates are not translated between leagues here. One file (season = \'all\'): each row\'s season is its own column. Join on player_id to intl.player_seasons, nba_player_id to nba tables (CAST), cbb_player_id to cbb tables.',
    sort: ['player_id', 'league', 'season'],
    seasons: async () => (has('movers') ? ['all'] : []),
    read: async () => readMovers(),
    types: TYPES['intl.movers'],
    get dictionary() { return dictFor('intl.movers') },
  },
})
