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
// what each game row keeps, after date, team, opponent and home
export const ROLL_COLS = ['min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'pf', 'pm']
const SOURCE_COL = { pm: 'plus_minus' }
export const ROLL_SPORTS = {
  nba: { table: 'player_games', seasons: 10, entity: 'player' },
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
  const need = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'home', ...ROLL_COLS.map((c) => SOURCE_COL[c] || c)]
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
      const v = r[I[SOURCE_COL[c] || c]]
      // a blank box-score cell would read as 0 in a window, so the season is not published
      if (v == null || v === '') throw new Error(`blank ${c} for ${r[I.player]} on ${r[I.date]}`)
      const n = +v
      if (!Number.isFinite(n)) throw new Error(`bad ${c} ${v}`)
      return c === 'min' ? Math.round(n * 100) / 100 : n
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
  }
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
        const gz = gzipSync(Buffer.from(JSON.stringify(pack)), { level: 9 })
        mkdirSync(path.join(labDir, 'roll'), { recursive: true })
        writeFileSync(path.join(labDir, 'roll', `${season}.json.gz`), gz)
        bytes += gz.length
        done.push({ season, through: pack.through, players: pack.id.length, games: doc.rows.length, edge: chk.edge || 0 })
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
