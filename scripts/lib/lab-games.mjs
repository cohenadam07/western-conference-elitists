// WCE Lab rolling charts (/lab, chart type "Rolling"): every player-game of the newest seasons,
// packed small for the browser, which works out the rolling windows itself.
//
// Source: the Data Room's published player_games tables. They are GitHub release assets (too big
// for git), and public/dataroom/catalog.json.gz names each season's file, its sha256 and its row
// count. The build downloads the seasons it needs (a cache keyed by the checksum keeps a season
// that has not changed), holds each to the catalog's checksum and row count, and checks every
// player's games and minutes against the season line NBA Savant shows (the Lab's own player
// file, written just before this step). A season that fails a check or cannot be downloaded is
// left out of that deploy and logged SKIPPED; the Lab then says rolling charts are not available
// for it. Nothing here is fatal to the build.
//
// Output: dist/lab-data/<sport>/roll/index.json and roll/<season>.json.gz.

import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'

export const RELEASES = 'https://github.com/cohenadam07/western-conference-elitists/releases/download'
export const ROLL_SCHEMA = 1
// what each game row keeps, after date, team, opponent and home: the box score, then (when the
// season's shot chart is published and agrees with the box score) the shot chart summed per game
export const ROLL_COLS = ['min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'pf', 'pm', 'usg', 'poss', 'blka', 'pfd', 'win', 'dd2', 'td3']
const SOURCE_COL = { pm: 'plus_minus' }
// columns a source may leave blank: fouls drawn are not in the season in progress (ESPN's feed)
const NULLABLE = new Set(['pfd'])
// from the shot chart, per player-game: every attempt (sh) and makes by zone and type, the sum of
// shot distances, and assisted or unassisted makes (only where the season records assists)
export const SHOT_COLS = ['sh', 'ra_a', 'ra_m', 'pt_a', 'pt_m', 'mr_a', 'mr_m', 'c3_a', 'c3_m', 'ab_a', 'ab_m', 'dist', 'dk_a', 'dk_m', 'pu_a', 'pu_m', 'fl_a', 'fl_m', 'as_m', 'ua_m']
const ZONE = { 'Restricted Area': 'ra', 'In The Paint (Non-RA)': 'pt', 'Mid-Range': 'mr', 'Left Corner 3': 'c3', 'Right Corner 3': 'c3', 'Above the Break 3': 'ab' }
// NBA.com tracking and hustle, game by game (the Mac saves each day: pipeline/basketball/tracking_games.py;
// the cloud publishes it as nba.tracking_games). The names are the bundle's own columns.
export const TRACK_COLS = ['drives', 'drive_fgm', 'drive_fga', 'drive_ftm', 'drive_fta', 'drive_pts', 'drive_passes', 'drive_ast', 'drive_tov', 'drive_pf',
  'passes', 'passes_recv', 'pot_ast', 'ast_pts', 'sec_ast', 'ft_ast', 'touches', 'fc_touches', 'poss_min', 'dribbles',
  'touch_sec', 'elbow_touches', 'post_touches', 'paint_touches', 'elbow_pts', 'post_pts', 'paint_pts', 'post_fgm', 'post_fga', 'paint_fgm',
  'paint_fga', 'cs_fgm', 'cs_fga', 'cs_fg3m', 'cs_fg3a', 'cs_pts', 'pu_fgm', 'pu_fga', 'pu_fg3m', 'pu_fg3a',
  'pu_pts', 'rim_dfgm', 'rim_dfga', 'oreb_ch', 'dreb_ch', 'reb_ch', 'oreb_contest', 'dreb_contest', 'reb_ch_defer', 'feet',
  'miles_off', 'miles_def', 'speed', 'speed_off', 'speed_def', 'contests', 'contests_2', 'contests_3', 'deflections', 'charges',
  'screen_ast', 'screen_ast_pts', 'loose_balls', 'loose_balls_off', 'loose_balls_def', 'box_outs', 'box_outs_off', 'box_outs_def']
export const ROLL_SPORTS = {
  nba: { table: 'player_games', shots: 'shots', tracking: 'tracking_games', seasons: 10, entity: 'player' },
}

const sha256 = (b) => createHash('sha256').update(b).digest('hex')
const readJson = (f) => { const b = readFileSync(f); return JSON.parse((b[0] === 0x1f && b[1] === 0x8b ? gunzipSync(b) : b).toString('utf8')) }

// One published season, as bytes that match the catalog. Cached under its checksum.
export async function fetchPublished({ sport, table, season, entry, cacheDir, fetchImpl = fetch, tries = 3 }) {
  if (!entry || !/^[0-9a-f]{64}$/.test(entry.sha256 || '')) throw new Error(`${sport} ${table} ${season}: the catalog names no checksum`)
  const cached = cacheDir && path.join(cacheDir, `${entry.sha256}.json.gz`)
  if (cached && existsSync(cached)) {
    const b = readFileSync(cached)
    if (sha256(b) === entry.sha256) return b
  }
  const name = entry.asset || `${sport}-${table}-${season}.json.gz`
  const url = `${RELEASES}/${entry.release || 'dataroom'}/${name}`
  let last
  for (let k = 0; k < tries; k++) {
    try {
      const res = await fetchImpl(url, { redirect: 'follow', signal: AbortSignal.timeout(60000) })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const b = Buffer.from(await res.arrayBuffer())
      if (sha256(b) !== entry.sha256) throw new Error('does not match the catalog checksum')
      if (cached) { mkdirSync(cacheDir, { recursive: true }); writeFileSync(cached, b) }
      return b
    } catch (e) {
      last = e
    }
  }
  throw new Error(`${name}: ${last && last.message}`)
}

// The published table -> one compact season: players in name order, each with his games in date
// order as [date index, team index, opponent index, home, ...ROLL_COLS].
export function packRollSeason({ sport, season, doc, entry }) {
  if (!doc || doc.schema !== 1 || !Array.isArray(doc.columns) || !Array.isArray(doc.rows)) throw new Error('unexpected file shape')
  if (doc.season !== season) throw new Error(`file says season ${doc.season}`)
  if (entry && entry.rows != null && doc.rows.length !== entry.rows) throw new Error(`${doc.rows.length} rows, the catalog says ${entry.rows}`)
  const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
  const need = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'home', 'result', ...ROLL_COLS.filter((c) => c !== 'win').map((c) => SOURCE_COL[c] || c)]
  const gone = need.filter((c) => !(c in I))
  if (gone.length) throw new Error(`missing columns: ${gone.join(', ')}`)
  const dates = [...new Set(doc.rows.map((r) => r[I.date]))].sort()
  const teams = [...new Set(doc.rows.flatMap((r) => [r[I.team], r[I.opponent]]))].sort()
  const di = new Map(dates.map((d, i) => [d, i])), ti = new Map(teams.map((t, i) => [t, i]))
  const by = new Map()
  const seen = new Set()
  for (const r of doc.rows) {
    const id = String(r[I.player_id])
    const key = id + '|' + r[I.game_id]
    if (seen.has(key)) throw new Error(`player ${id} twice in game ${r[I.game_id]}`)
    seen.add(key)
    if (!/^\d{4}-\d{2}-\d{2}$/.test(r[I.date])) throw new Error(`bad date ${r[I.date]}`)
    let p = by.get(id)
    if (!p) by.set(id, (p = { id, name: r[I.player], rows: [] }))
    p.name = r[I.player] || p.name
    p.rows.push(r)
  }
  const players = [...by.values()].sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id))
  const g = players.map((p) => p.rows
    .sort((a, b) => (a[I.date] < b[I.date] ? -1 : a[I.date] > b[I.date] ? 1 : String(a[I.game_id]).localeCompare(String(b[I.game_id]))))
    .map((r) => [di.get(r[I.date]), ti.get(r[I.team]), ti.get(r[I.opponent]), r[I.home] ? 1 : 0, ...ROLL_COLS.map((c) => {
      if (c === 'win') { if (r[I.result] !== 'W' && r[I.result] !== 'L') throw new Error(`result ${r[I.result]} for ${r[I.player]} on ${r[I.date]}`); return r[I.result] === 'W' ? 1 : 0 }
      const v = r[I[SOURCE_COL[c] || c]]
      if ((v == null || v === '') && NULLABLE.has(c)) return null
      // usage is undefined in a game with no minutes; it is weighted by minutes, so 0 changes nothing
      if ((v == null || v === '') && c === 'usg' && !+r[I.min]) return 0
      // a blank box-score cell would read as 0 in a window, so the season is not published
      if (v == null || v === '') throw new Error(`blank ${c} for ${r[I.player]} on ${r[I.date]}`)
      const n = +v
      if (!Number.isFinite(n)) throw new Error(`bad ${c} ${v}`)
      return c === 'min' || c === 'poss' || c === 'usg' ? Math.round(n * 100) / 100 : n
    })]))
  return {
    schema: ROLL_SCHEMA,
    sport,
    season,
    through: doc.through || dates[dates.length - 1] || null,
    cols: ['d', 't', 'o', 'h', ...ROLL_COLS],
    dates,
    teams,
    id: players.map((p) => p.id),
    name: players.map((p) => p.name),
    g,
    // the box score's game ids, for joining the shot chart; not written out
    _gid: players.map((p) => p.rows.map((r) => String(r[I.game_id]))),
  }
}

// The shot chart summed per player-game and joined to the packed season. Every shot must belong to
// a game in the box score, and the chart's attempts, makes, threes tried and threes made must equal
// the box score's: exactly in a finished season; in the season in progress (ESPN's play-by-play
// against its own box score) at most 1% of player-games may disagree; the shot-chart stats then
// follow the chart, and the count is kept and shown. Returns the pack with the shot columns, or throws.
export function addShots(pack, doc, { inProgress } = {}) {
  if (!doc || doc.schema !== 1 || !Array.isArray(doc.rows)) throw new Error('unexpected shot file shape')
  if (doc.season !== pack.season) throw new Error(`shot file says season ${doc.season}`)
  const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
  const gone = ['game_id', 'player_id', 'date', 'made', 'value', 'action', 'zone', 'distance', 'assisted'].filter((c) => !(c in I))
  if (gone.length) throw new Error(`shot file is missing ${gone.join(', ')}`)
  const assists = doc.rows.some((r) => r[I.made] && r[I.assisted] != null)
  const at = new Map()   // "player|game" -> sums
  for (const r of doc.rows) {
    const k = r[I.player_id] + '|' + r[I.game_id]
    let a = at.get(k)
    if (!a) at.set(k, (a = { ...Object.fromEntries(SHOT_COLS.map((c) => [c, 0])), m: 0, t3: 0, m3: 0, date: r[I.date] }))
    const made = r[I.made] ? 1 : 0, act = String(r[I.action] || '')
    a.sh++; a.m += made
    if (r[I.value] === 3) { a.t3++; a.m3 += made }
    const z = ZONE[r[I.zone]]
    if (z) { a[z + '_a']++; a[z + '_m'] += made }
    a.dist += +r[I.distance] || 0
    if (/Dunk/i.test(act)) { a.dk_a++; a.dk_m += made }
    if (/Pull-?up/i.test(act)) { a.pu_a++; a.pu_m += made }
    if (/Float/i.test(act)) { a.fl_a++; a.fl_m += made }
    if (made && assists) { if (r[I.assisted] === 1) a.as_m++; else if (r[I.assisted] === 0) a.ua_m++; else throw new Error(`a made shot with no assist record on ${r[I.date]}`) }
  }
  // the box score's game ids, from the published player_games, ride along in pack._gid
  const C = Object.fromEntries(pack.cols.map((c, i) => [c, i]))
  let off = 0, games = 0
  const used = new Set()
  const g = pack.g.map((rows, i) => rows.map((r, j) => {
    games++
    const k = pack.id[i] + '|' + pack._gid[i][j]
    used.add(k)
    const a = at.get(k) || { ...Object.fromEntries(SHOT_COLS.map((c) => [c, 0])), m: 0, t3: 0, m3: 0 }
    const d = [a.sh - r[C.fga], a.m - r[C.fgm], a.t3 - r[C.fg3a], a.m3 - r[C.fg3m]]
    if (d.some((x) => x !== 0)) {
      if (!inProgress) throw new Error(`${pack.name[i]} on ${pack.dates[r[C.d]]}: shot chart ${a.sh}/${a.m}, 3s ${a.t3}/${a.m3}; box score ${r[C.fga]}/${r[C.fgm]}, ${r[C.fg3a]}/${r[C.fg3m]}`)
      off++
    }
    return [...r, ...SHOT_COLS.map((c) => (c === 'as_m' || c === 'ua_m') && !assists ? null : c === 'dist' ? Math.round(a.dist * 10) / 10 : a[c])]
  }))
  const stray = [...at.keys()].filter((k) => !used.has(k))
  if (stray.length) throw new Error(`${stray.length} player-games in the shot chart are not in the box score (${stray.slice(0, 2).join(', ')})`)
  if (off > games * 0.01) throw new Error(`the shot chart and the box score disagree on ${off} of ${games} player-games`)
  return { ...pack, cols: [...pack.cols, ...SHOT_COLS], g, shots: { through: doc.through || null, off, assists } }
}

// Tracking and hustle joined to the packed season by player and game. Every tracking row must belong
// to a player-game in the box score. A player-game with no tracking row (or after the tracking table's
// date) gets nulls, never zeros: a window that includes it is not drawn for a tracking stat. More
// than 2% of player-games through the tracking date without a row and the season ships without it.
export function addTracking(pack, doc) {
  if (!doc || doc.schema !== 1 || doc.table !== 'tracking_games' || !Array.isArray(doc.rows)) throw new Error('unexpected tracking file shape')
  if (doc.season !== pack.season) throw new Error(`tracking file says season ${doc.season}`)
  const I = Object.fromEntries(doc.columns.map((c, i) => [c, i]))
  const gone = ['game_id', 'player_id', 'date', ...TRACK_COLS].filter((c) => !(c in I))
  if (gone.length) throw new Error(`tracking file is missing ${gone.join(', ')}`)
  const at = new Map()
  for (const r of doc.rows) {
    const k = r[I.player_id] + '|' + r[I.game_id]
    if (at.has(k)) throw new Error(`two tracking rows for ${k}`)
    at.set(k, r)
  }
  const through = doc.through
  const C = Object.fromEntries(pack.cols.map((c, i) => [c, i]))
  let missing = 0, covered = 0
  const used = new Set()
  const g = pack.g.map((rows, i) => rows.map((r, j) => {
    const k = pack.id[i] + '|' + pack._gid[i][j]
    const t = at.get(k)
    const inRange = pack.dates[r[C.d]] <= through
    if (inRange) covered++
    if (!t) {
      if (inRange) missing++
      return [...r, ...TRACK_COLS.map(() => null)]
    }
    used.add(k)
    return [...r, ...TRACK_COLS.map((c) => {
      const v = t[I[c]]
      if (v == null || v === '') return null
      const n = +v
      if (!Number.isFinite(n)) throw new Error(`bad ${c} ${v}`)
      return Math.round(n * 100) / 100
    })]
  }))
  const stray = [...at.keys()].filter((k) => !used.has(k))
  if (stray.length) throw new Error(`${stray.length} tracking rows are not in the box score (${stray.slice(0, 2).join(', ')})`)
  if (missing > covered * 0.02) throw new Error(`${missing} of ${covered} player-games through ${through} have no tracking row`)
  return { ...pack, cols: [...pack.cols, ...TRACK_COLS], g, tracking: { through, missing } }
}

// Every player's games and minutes against the season line the Savant page shows. A season in
// progress may be one game day apart (the two refresh at different times): a player who differs
// only by games on the newest date in either file passes, and that is counted.
export function checkAgainstSeason(pack, lab) {
  if (!lab || !Array.isArray(lab.id)) return { ok: false, problems: ['no Lab season file to check against'] }
  const C = Object.fromEntries(pack.cols.map((c, i) => [c, i]))
  const ix = new Map(pack.id.map((id, i) => [id, i]))
  const last = pack.dates.length - 1
  const problems = []
  let edge = 0
  lab.id.forEach((id, i) => {
    const j = ix.get(String(id))
    const games = j == null ? [] : pack.g[j]
    const gp = games.length, min = games.reduce((a, r) => a + (r[C.min] || 0), 0)
    const want = lab.gp[i], wantMin = lab.min ? lab.min[i] : null
    const same = (n, m) => n === want && (wantMin == null || Math.abs(m - wantMin) <= 1)
    if (same(gp, min)) return
    if (lab.in_progress) {
      const before = games.filter((r) => r[C.d] < last)
      if (same(before.length, before.reduce((a, r) => a + (r[C.min] || 0), 0))) { edge++; return }
    }
    problems.push(`${lab.name[i]}: ${gp} games, ${min.toFixed(1)} min here; the page says ${want}, ${wantMin}`)
  })
  const labIds = new Set(lab.id.map(String))
  const extra = pack.id.filter((id) => !labIds.has(id))
  if (extra.length && !lab.in_progress) problems.push(`${extra.length} players not on the page (${extra.slice(0, 3).join(', ')})`)
  return { ok: problems.length === 0, problems, edge, players: lab.id.length }
}

// A copy of an unpublished table for a pull-request preview (the Data Room publishes only from main).
// Never read by a production build.
function previewFile(sport, table, season) {
  if (process.env.VERCEL_ENV === 'production') return null
  const p = path.join(process.cwd(), '.lab-preview', `${sport}-${table}-${season}.json.gz`)
  return existsSync(p) ? p : null
}

export async function writeLabGames({ publicDir, dist, log = console.log, warn = console.warn, fetchImpl = fetch, cacheDir, sports = ROLL_SPORTS }) {
  cacheDir = cacheDir || process.env.LAB_ROLL_CACHE || path.join(process.cwd(), 'node_modules/.cache/wce-lab-roll')
  let catalog
  try { catalog = readJson(path.join(publicDir, 'dataroom/catalog.json.gz')) } catch (e) { warn(`  lab-roll: SKIPPED, no Data Room catalog — ${e.message}`); return null }
  const out = {}
  for (const [sport, src] of Object.entries(sports)) {
    const labDir = path.join(dist, 'lab-data', sport)
    if (!existsSync(path.join(labDir, 'meta.json'))) { warn(`  lab-roll/${sport}: SKIPPED, the Lab has no ${sport} files`); continue }
    const seasons = Object.keys(((catalog.sports[sport] || {})[src.table] || {}).seasons || {}).sort().reverse().slice(0, src.seasons)
    const done = [], skipped = {}
    let bytes = 0
    for (const season of seasons) {
      const entry = catalog.sports[sport][src.table].seasons[season]
      try {
        const buf = await fetchPublished({ sport, table: src.table, season, entry, cacheDir, fetchImpl })
        const doc = JSON.parse(gunzipSync(buf).toString('utf8'))
        const pack = packRollSeason({ sport, season, doc, entry })
        const labFile = path.join(labDir, src.entity, `${season}.json.gz`)
        const chk = checkAgainstSeason(pack, existsSync(labFile) ? readJson(labFile) : null)
        if (!chk.ok) throw new Error(`does not match the ${sport} page: ${chk.problems.slice(0, 3).join('; ')}${chk.problems.length > 3 ? ` (+${chk.problems.length - 3} more)` : ''}`)
        if (pack.season === seasons[0] && readJson(labFile).in_progress) pack.in_progress = true
        // the shot chart, when it is published and agrees with the box score; without it the
        // season still ships, its shot-chart stats shown as not available
        let out = pack
        let shotNote = null
        const sEntry = src.shots && (((catalog.sports[sport] || {})[src.shots] || {}).seasons || {})[season]
        if (sEntry) {
          try {
            const sbuf = await fetchPublished({ sport, table: src.shots, season, entry: sEntry, cacheDir, fetchImpl })
            out = addShots(pack, JSON.parse(gunzipSync(sbuf).toString('utf8')), { inProgress: !!pack.in_progress })
          } catch (e) {
            shotNote = e.message
            warn(`  lab-roll/${sport} ${season}: shot chart SKIPPED — ${e.message}`)
          }
        } else if (src.shots) shotNote = 'no published shot chart'
        // tracking and hustle, for the seasons the Mac has saved game by game
        let trackNote = null
        if (src.tracking) {
          const tEntry = (((catalog.sports[sport] || {})[src.tracking] || {}).seasons || {})[season]
          const preview = previewFile(sport, src.tracking, season)
          if (tEntry || preview) {
            try {
              const tbuf = tEntry ? await fetchPublished({ sport, table: src.tracking, season, entry: tEntry, cacheDir, fetchImpl }) : readFileSync(preview)
              out = addTracking(out, JSON.parse(gunzipSync(tbuf).toString('utf8')))
              if (!tEntry) out.tracking.preview = true
            } catch (e) {
              trackNote = e.message
              warn(`  lab-roll/${sport} ${season}: tracking SKIPPED — ${e.message}`)
            }
          }
        }
        delete out._gid
        const gz = gzipSync(Buffer.from(JSON.stringify(out)), { level: 9 })
        mkdirSync(path.join(labDir, 'roll'), { recursive: true })
        writeFileSync(path.join(labDir, 'roll', `${season}.json.gz`), gz)
        bytes += gz.length
        done.push({ season, through: pack.through, players: pack.id.length, games: doc.rows.length, edge: chk.edge || 0, shots: out.shots ? { off: out.shots.off, assists: out.shots.assists } : null, tracking: out.tracking || null, ...(shotNote ? { shotNote } : {}), ...(trackNote ? { trackNote } : {}) })
      } catch (e) {
        skipped[season] = e.message
        warn(`  lab-roll/${sport} ${season}: SKIPPED — ${e.message}`)
      }
    }
    if (!done.length) continue
    const index = { schema: ROLL_SCHEMA, sport, seasons: done.map((d) => d.season), info: Object.fromEntries(done.map((d) => [d.season, d])), skipped, source: `WCE Data Room ${sport}.${src.table}` }
    writeFileSync(path.join(labDir, 'roll', 'index.json'), JSON.stringify(index))
    out[sport] = index
    log(`  lab-roll/${sport}: ${done.length} seasons, ${(bytes / 1048576).toFixed(1)} MB${Object.keys(skipped).length ? `, ${Object.keys(skipped).length} skipped` : ''}`)
  }
  return out
}
