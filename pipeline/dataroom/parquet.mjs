#!/usr/bin/env node
// pipeline/dataroom/parquet.mjs — Parquet copies of the Data Room's tables, for the analysis engine
// (savant_sql / savant_analyze, api/_sql.js; research/analysis/BUILD.md §2).
//
//   node pipeline/dataroom/parquet.mjs <sport> <table> [season ...] [--all | --widen] [--out out/parquet]
//
// The JSON files stay exactly as they are (savant_data reads them); this writes a second copy of
// each season, one Parquet file per sport, table and season, sorted so the usual filters skip the
// most data (date first, then team, then player), statistics on, ~64k-row groups, zstd.
//
// THE ROWS ARE THE JSON'S ROWS. Each season is read the way savant_data reads it (the same file, or
// for the older site tables the same loader), so the copy cannot drift from what the connector
// already serves; a `season` column is added in front. After writing, the file is read back and
// checked against the JSON: the same row count, then the same checksum of the sorted rows
// (checksum() below). A season that fails is not kept.
//
// TYPES. One schema per table, shared by every season (the engine's view is a UNION ALL of the
// seasons, so their columns must line up). It lives in public/dataroom/parquet.json.gz with each
// season's rows, bytes and newest date, and is inferred once over every season (--all) and then
// held: a refresh of one season writes to the stored schema, and a value that does not fit it
// fails that season loudly instead of quietly changing a type.
//   integers -> BIGINT, other numbers -> DOUBLE, true/false -> BOOLEAN, YYYY-MM-DD -> DATE,
//   arrays and objects -> VARCHAR holding their JSON, anything else (or a mix) -> VARCHAR.
//
// --widen: the same, but if a season asked for has a column the schema lacks, or values in a column the schema has
// only ever seen empty, the whole table is inferred again and every season rewritten (as --all does). New columns can
// arrive that way on a refresh (GM Savant 1.1.0 added three and filled eight); a value of another type still fails.
// Since Dec 2026 (bug squash reply 10) that rewrite is held to what it was for. Every table: a column that had a type
// keeps it (re-inferring every season could otherwise turn BIGINT into DOUBLE or VARCHAR and store the old seasons
// anew in it), and none is dropped. A release-hosted table (nba.shots, the cloud reads its past seasons back from the
// release, parquet_sources.mjs fetches and checks them): the seasons it adds come out as they went in, the same rows
// and the same values in every column they had (the checksum the manifest holds, over the columns as they were
// stored). A table built from the site's own files is rewritten from them, as before: they are what the site serves,
// and a rebuild of them (the coaching rebuild) is a refresh. Otherwise nothing is written. And it is all or nothing:
// if any season fails, every file of the table this run wrote is removed and the manifest is left as it was, so
// nothing is uploaded and the old files stay.
//
// RELEASES. A season's manifest entry names the GitHub release its file is on when that is not "dataroom" (GitHub
// holds 1,000 files a release; the first filled up on Nov 30, 2026), and since Dec 4 2026 the file itself (`asset`):
// every new version of a season is a new name, <sport>-<table>-<season>.<first 12 hex of its sha256>.parquet, uploaded
// to PARQUET_RELEASE before the commit that names it (pipeline/dataroom/push.sh), so an upload never changes what a
// reader of the live manifest gets. A season whose bytes did not change keeps its name and release; one written
// before Dec 4 has no `asset` and is still read under its old name, parquetName().
//
// LONG IDS (B397, Dec 2026). A whole number past 2^53 is rounded the moment JavaScript reads it, so two plays could
// share one id. One is refused, in any column: its source must write it as text (pipeline/dataroom/common.py refuses to
// write it too). When a source states a column is text (src.types) and the season written holds it as text, but the
// stored schema still has a number, --widen changes that one column's type on purpose: every season is written again,
// under the same guards as any other widen, the old values held to the new ones as the numbers they were stored as.
//
// Disk and memory: one season at a time, written and checked, then dropped.

import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, renameSync, rmSync, statSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'
import { DuckDBInstance } from '@duckdb/node-api'
import { SOURCES, TEXT_IDS, releaseHosted, releaseSha, sourceFor, sourceSha } from './parquet_sources.mjs'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const MANIFEST = path.join(ROOT, 'public/dataroom/parquet.json.gz')
const ROW_GROUP = 65536
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/

// Sort keys per table: season is the file; then date, team, player, and whatever keeps a game's
// plays in order. Columns a table lacks are skipped.
export const SORT = {
  'nfl.plays': ['date', 'posteam', 'game_id', 'play_id'],
  'nfl.player_games': ['date', 'team', 'player_id'],
  'nfl.games': ['date', 'team'],
  'nba.player_games': ['date', 'team', 'player_id'],
  'nba.shots': ['date', 'team', 'player_id', 'game_id', 'event_id'],
  'cfb.plays': ['date', 'offense_id', 'game_id', 'play_id'],
  'cfb.games': ['date', 'team_id'],
  'ufc.fights': ['date', 'fighter_id', 'fight_id'],
  'ufc.rounds': ['date', 'fighter_id', 'fight_id', 'round'],
}
const DEFAULT_SORT = ['date', 'game_date', 'team', 'team_id', 'player_id', 'coach_id', 'gid', 'game_id']

// ---- types ---------------------------------------------------------------------------------------
const kindOf = (v) => {
  if (v === null || v === undefined) return null
  if (typeof v === 'boolean') return 'BOOLEAN'
  if (typeof v === 'number') return Number.isInteger(v) && Math.abs(v) <= Number.MAX_SAFE_INTEGER ? 'BIGINT' : 'DOUBLE'
  if (typeof v === 'string') return DATE_RE.test(v) ? 'DATE' : 'VARCHAR'
  return 'JSON'
}
// Two kinds meeting in one column: numbers widen to DOUBLE, everything else to VARCHAR.
function widen(a, b) {
  if (!a) return b
  if (!b || a === b) return a
  if ((a === 'BIGINT' && b === 'DOUBLE') || (a === 'DOUBLE' && b === 'BIGINT')) return 'DOUBLE'
  if (a === 'JSON' || b === 'JSON') return 'JSON'
  return 'VARCHAR'
}
export function inferKinds(columns, rows, kinds = {}) {
  for (let j = 0; j < columns.length; j++) {
    let k = kinds[columns[j]] || null
    for (let i = 0; i < rows.length; i++) { const v = rows[i][j]; if (v !== null && v !== undefined) k = widen(k, kindOf(v)) }
    kinds[columns[j]] = k
  }
  return kinds
}
// The SQL type a kind is stored as. A column that is null in every season is VARCHAR (it says so in
// the dictionary: e.g. NBA shots `assisted`).
export const sqlType = (k) => (k === 'JSON' || !k ? 'VARCHAR' : k)

// ---- the checksum both sides are held to --------------------------------------------------------
// Every value is written as text by its stored kind, so a JSON 3 and a Parquet BIGINT 3 agree, a
// DOUBLE is compared at full precision (JS's shortest round-trip form on both sides), and a JSON
// array is compared as the JSON the column stores. Rows are sorted as text, then hashed.
export function canon(kind, v) {
  if (v === null || v === undefined) return '\u0000'
  switch (kind) {
    case 'BIGINT': return typeof v === 'bigint' ? v.toString() : String(Math.trunc(Number(v))) === String(v) ? String(v) : `!${v}`
    case 'DOUBLE': return String(Number(v))
    case 'BOOLEAN': return v === true || v === 'true' ? 't' : 'f'
    case 'DATE': return String(v).slice(0, 10)
    case 'JSON': return typeof v === 'string' ? v : JSON.stringify(v)
    default: return typeof v === 'string' ? v : typeof v === 'object' ? JSON.stringify(v) : String(v)
  }
}
// lead: a value each row starts with that the rows do not hold (the season a write prepends); conv: each value
// as read (a Parquet value to JS). Both give the checksum of the rows as written without a copy of them: a copy of
// a season's million possessions, twice over, ran the build out of a 2 GB heap (Dec 18 2026).
export function checksum(kinds, rows, { lead, conv } = {}) {
  const has = lead !== undefined, o = has ? 1 : 0, first = has ? canon(kinds[0], lead) + '\u0001' : ''
  const lines = rows.map((r) => first + r.map((v, j) => canon(kinds[j + o], conv ? conv(v) : v)).join('\u0001'))
  lines.sort()
  const h = createHash('sha256')
  for (const l of lines) h.update(l).update('\n')
  return h.digest('hex')
}

// A season's rows as its source has them now, in the stored columns and order, with the season in front where the
// table adds it, and the kinds they are stored as: what a write stores, and what the manifest's sha256 is over.
export function storedKinds(entry) {
  const K = Object.fromEntries(entry.columns), k = entry.columns.map(([c]) => K[c])
  return entry.own_season ? k : ['VARCHAR', ...k]
}
export function storedRows(entry, season, t) {
  const ix = entry.columns.map(([c]) => t.columns.indexOf(c))
  return t.rows.map((r) => { const x = ix.map((i) => (i < 0 ? null : r[i] === undefined ? null : r[i])); return entry.own_season ? x : [season, ...x] })
}

// Whether a season's Parquet copy still holds what its source holds now: null if it does (or its entry has no
// checksum to hold it to), else why not. The plan (parquet_publish.sh) asks it of every past season of a table
// whose source has no file checksum of its own (sourceSha). Until Dec 2026 nothing did: a past season was written
// once, so when NBA Savant moved to four positions (2.12.0) every finished season in the Data Room kept the old
// three and their position percentiles (Dirk Nowitzki 2015-16 a Wing, 68th in true shooting among wings; the page:
// a Forward, 56th), nba.games kept no spread or total before 2026-27, and CBB's shot-making kept 484 rows the page
// had dropped (B127).
export async function sourceChanged(sport, table, season, entry) {
  const held = entry && entry.seasons[season]
  if (!held || !held.sha256) return null
  const t = await sourceFor(sport, table).read(season)
  const names = entry.columns.map(([c]) => c)
  const extra = t.columns.filter((c) => !names.includes(c) && !(c === 'season' && !entry.own_season))
  if (extra.length) return `its source has columns the stored schema lacks: ${extra.join(', ')}`   // a write with --widen takes them in
  const rows = storedRows(entry, season, t)
  if (rows.length !== held.rows) return `${held.rows} rows held, ${rows.length} in its source`
  return checksum(storedKinds(entry), rows) === held.sha256 ? null : 'its values differ from its source'
}

// ---- writing one season ------------------------------------------------------------------------
const q = (name) => `"${String(name).replace(/"/g, '""')}"`

function append(appender, kind, v) {
  if (v === null || v === undefined) return appender.appendNull()
  switch (kind) {
    case 'BIGINT': return appender.appendBigInt(BigInt(v))
    case 'DOUBLE': return appender.appendDouble(Number(v))
    case 'BOOLEAN': return appender.appendBoolean(Boolean(v))
    case 'DATE': return appender.appendVarchar(String(v)) // cast on insert (the staging column is VARCHAR)
    case 'JSON': return appender.appendVarchar(typeof v === 'string' ? v : JSON.stringify(v))
    default: return appender.appendVarchar(typeof v === 'string' ? v : typeof v === 'object' ? JSON.stringify(v) : String(v))
  }
}

// A whole number JavaScript cannot hold exactly: it was rounded when the JSON was read.
const rounded = (v) => typeof v === 'number' && Number.isInteger(v) && !Number.isSafeInteger(v)

// Check a value fits the stored kind before it is written (a refresh must not change a type).
function fits(kind, v) {
  if (v === null || v === undefined) return true
  const k = kindOf(v)
  if (k === kind) return true
  if (kind === 'DOUBLE' && k === 'BIGINT') return true
  if (kind === 'VARCHAR' || kind === 'JSON') return true   // text holds anything (arrays as their JSON)
  return false
}

export async function writeSeason(con, { sport, table, season, columns, rows, kinds, out, prepend = true, sort = null }) {
  const key = `${sport}.${table}`
  const all = prepend ? ['season', ...columns] : columns.slice()
  const k = prepend ? ['VARCHAR', ...columns.map((c) => kinds[c])] : columns.map((c) => kinds[c])
  for (let j = 0; j < columns.length; j++) {
    const kind = kinds[columns[j]]
    for (let i = 0; i < rows.length; i++) if (rounded(rows[i][j])) throw new Error(`${key} ${season}: column ${columns[j]} holds a whole number over 2^53 (${rows[i][j]}), already rounded. Its source must write it as text.`)
    for (let i = 0; i < rows.length; i++) if (!fits(kind || 'VARCHAR', rows[i][j])) throw new Error(`${key} ${season}: column ${columns[j]} holds ${JSON.stringify(rows[i][j])}, which is not ${kind}. Widen the stored schema (--all) on purpose.`)
  }
  await con.run('DROP TABLE IF EXISTS stage')
  // Staging columns: DATE goes in as text and is cast when copied out.
  await con.run(`CREATE TABLE stage (${all.map((c, j) => `${q(c)} ${k[j] === 'DATE' ? 'VARCHAR' : sqlType(k[j])}`).join(', ')})`)
  const ap = await con.createAppender('stage')
  const o = prepend ? 1 : 0
  for (const r of rows) {
    if (prepend) ap.appendVarchar(season)
    for (let j = 0; j < columns.length; j++) append(ap, k[j + o], r[j])
    ap.endRow()
  }
  ap.closeSync()
  const sortCols = (sort || SORT[key] || DEFAULT_SORT).filter((c) => columns.includes(c))
  // an id kept as text sorts as the whole number it spells: shorter first, then digit by digit
  const by = (c) => ((TEXT_IDS[key] || []).includes(c) && kinds[c] === 'VARCHAR' ? `length(${q(c)}), ${q(c)}` : q(c))
  const select = all.map((c, j) => (k[j] === 'DATE' ? `CAST(${q(c)} AS DATE) AS ${q(c)}` : q(c))).join(', ')
  mkdirSync(path.dirname(out), { recursive: true })
  const tmp = `${out}.tmp`
  await con.run(`COPY (SELECT ${select} FROM stage${sortCols.length ? ` ORDER BY ${sortCols.map(by).join(', ')}` : ''}) TO '${tmp.replace(/'/g, "''")}' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE ${ROW_GROUP})`)
  await con.run('DROP TABLE stage')

  // Read it back and hold it to the JSON (the JSON's checksum first, so its lines are gone before the read).
  const a = checksum(k, rows, prepend ? { lead: season } : {})
  const back = await con.runAndReadAll(`SELECT * FROM read_parquet('${tmp.replace(/'/g, "''")}')`)
  const got = back.getRows()
  if (got.length !== rows.length) { rmSync(tmp); throw new Error(`${key} ${season}: ${got.length} rows read back, ${rows.length} in the JSON`) }
  const toJs = (v) => (v && typeof v === 'object' && typeof v.toString === 'function' && !(Array.isArray(v)) ? v.toString() : v)
  const b = checksum(k, got, { conv: toJs })
  if (a !== b) { rmSync(tmp); throw new Error(`${key} ${season}: the read-back checksum differs from the JSON's`) }
  // Each column's compressed size, for the engine's scan budget (api/_sql.js planBytes).
  const sizes = await con.runAndReadAll(`SELECT path_in_schema, sum(total_compressed_size) FROM parquet_metadata('${tmp.replace(/'/g, "''")}') GROUP BY 1`)
  const colBytes = Object.fromEntries(sizes.getRows().map(([c, b]) => [String(c), Number(b)]))
  renameSync(tmp, out)
  return { rows: rows.length, bytes: statSync(out).size, sha256: a, colBytes, fileSha: createHash('sha256').update(readFileSync(out)).digest('hex') }
}

// ---- the manifest ----------------------------------------------------------------------------
export function readManifest(file = MANIFEST) {
  if (!existsSync(file)) return { schema: 1, note: 'Parquet copies of the Data Room tables, for savant_sql and savant_analyze. Written by pipeline/dataroom/parquet.mjs.', tables: {} }
  return JSON.parse(gunzipSync(readFileSync(file)).toString('utf8'))
}
export function writeManifest(m, file = MANIFEST) {
  const sorted = { ...m, tables: Object.fromEntries(Object.entries(m.tables).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => [k, { ...v, seasons: Object.fromEntries(Object.entries(v.seasons).sort(([a], [b]) => a.localeCompare(b))) }])) }
  writeFileSync(file, gzipSync(Buffer.from(JSON.stringify(sorted)), { level: 9 }))
}
export const parquetName = (sport, table, season) => `${sport}-${table}-${season}.parquet`
// a season's file in the release: its own name since Dec 4 2026, the old fixed name before
export const versionedName = (sport, table, season, fileSha) => `${sport}-${table}-${season}.${fileSha.slice(0, 12)}.parquet`
export const assetOf = (sport, table, season, e) => (e && e.asset) || parquetName(sport, table, season)

// ---- the command -------------------------------------------------------------------------------
async function main() {
  const argv = process.argv.slice(2)
  const flag = (n) => { const i = argv.indexOf(n); if (i < 0) return null; const v = argv[i + 1]; argv.splice(i, 2); return v }
  const out = path.resolve(ROOT, flag('--out') || 'out/parquet')
  let all = argv.includes('--all'); if (all) argv.splice(argv.indexOf('--all'), 1)
  const grow = argv.includes('--widen'); if (grow) argv.splice(argv.indexOf('--widen'), 1)
  const held = (flag('--hold') || '').split(',').filter(Boolean)   // seasons named below that a schema change still holds (holdWidened)
  const verify = argv.includes('--verify'); if (verify) argv.splice(argv.indexOf('--verify'), 1)
  if (verify) return verifyAll(argv, out)
  const [sport, table, ...only] = argv
  if (!sport || !table) { console.error(`usage: parquet.mjs <sport> <table> [season ...] [--all]\ntables: ${Object.keys(SOURCES).join(', ')}`); process.exit(2) }
  const key = `${sport}.${table}`
  const src = sourceFor(sport, table)
  const manifest = readManifest()
  let seasons = only.length ? only : await src.seasons()
  const db = await DuckDBInstance.create(':memory:', { threads: '2', memory_limit: '2GB' })
  const con = await db.connect()

  let entry = manifest.tables[key]
  const prev = entry?.seasons || {}
  const before = entry ? JSON.parse(JSON.stringify(entry)) : null   // the schema and seasons as stored, for the widen's guard
  const asked = new Set(only.filter((s) => !held.includes(s)))   // the seasons named, less --hold; with none named, none (every season the change adds is held)
  let widened = false
  if (grow && entry && !all) {
    const has = Object.fromEntries(entry.columns)
    for (const s of seasons) {
      const t = await src.read(s)
      const local = inferKinds(t.columns, t.rows)
      const grown = t.columns.filter((c) => c !== 'season' && (!(c in has) || (!has[c] && local[c])))
      const text = t.columns.filter((c) => has[c] && has[c] !== 'VARCHAR' && local[c] === 'VARCHAR' && src.types && src.types[c] === 'VARCHAR')
      if (grown.length || text.length) { console.log(`${key}: ${[grown.length ? `new or newly filled columns ${grown.join(', ')}` : '', text.length ? `now stored as text: ${text.join(', ')}` : ''].filter(Boolean).join('; ')}; every season is written again`); all = true; widened = true; seasons = [...new Set([...(await src.seasons()), ...seasons])].sort(); break }
    }
  }
  if (all || !entry) {
    // Infer the schema over every season the source has, one season in memory at a time.
    const kinds = {}
    let columns = null
    for (const s of await src.seasons()) {
      const t = await src.read(s)
      if (!columns) columns = t.columns.slice()
      for (const c of t.columns) if (!columns.includes(c)) columns.push(c)
      const local = inferKinds(t.columns, t.rows)
      for (const [c, v] of Object.entries(local)) kinds[c] = widen(kinds[c] || null, v)
    }
    // A table with its own season column: where it always equals the file's season it is dropped (the
    // added `season` is the same value); where it varies (coaching_programs, one file of every season)
    // it is kept as the season and nothing is added.
    let ownSeason = false
    if (columns.includes('season')) {
      for (const s of await src.seasons()) {
        const t = await src.read(s); const i = t.columns.indexOf('season')
        if (t.rows.some((r) => String(r[i]) !== s)) { ownSeason = true; break }
      }
      if (!ownSeason) columns = columns.filter((c) => c !== 'season')
      else kinds.season = 'VARCHAR'
    }
    // A source may state a column's type (src.types: intl.*, where a count is whole in one season and fractional
    // in another, or a column is empty until a later build fills it); the rest are inferred.
    entry = { columns: columns.map((c) => [c, (src.types && src.types[c]) || kinds[c] || null]), own_season: ownSeason, ...(src.row ? { analysis_only: true, row: src.row, note: src.note, ...(src.dictionary ? { dictionary: src.dictionary } : {}) } : {}), sort: (src.sort || SORT[key] || DEFAULT_SORT).filter((c) => columns.includes(c)), seasons: all ? {} : (entry?.seasons || {}) }
    manifest.tables[key] = entry
  } else if (src.row) {
    // An analysis-only table's description is its source's, on every write. It was set only when the entry was made
    // (or on --all), so a description fixed in its source never reached savant_sql: in Dec 2026 nba.player_stats
    // lacked the rebound chance counting note, cbb.player_seasons the age caveat, and both NBA tables still said
    // Guard, Wing, Big (B127). The sort is not refreshed: it is how the stored files are ordered.
    Object.assign(entry, { analysis_only: true, row: src.row, note: src.note })
    if (src.dictionary) entry.dictionary = src.dictionary
    else delete entry.dictionary
  }
  const kinds = Object.fromEntries(entry.columns)
  const names = entry.columns.map(([c]) => c)
  if (widened) {
    const stated = (c) => src.types && src.types[c] === 'VARCHAR' && kinds[c] === 'VARCHAR'   // a source that says a column is text
    const moved = before.columns.filter(([c, k]) => k && kinds[c] !== k && !stated(c)).map(([c, k]) => `${c} from ${k} to ${kinds[c] || 'no column'}`)
    if (moved.length) throw new Error(`${key}: the schema change would store ${moved.join(', ')}, and every season with it; nothing was written, and the manifest is as it was (a new type for a column is a rewrite of its own: --all)`)
    if (releaseHosted(sport, table)) {
      const guard = holdWidened(before, { seasons, asked })
      for (const s of guard.list) {
        const t = await src.read(s)
        const why = guard.check(s, t)
        if (why) throw new Error(`${key} ${s}: ${why}; the schema change stopped before anything was written, and the manifest is as it was. If that season's published file was replaced on purpose, write its Parquet first by naming it (a season named is not held)`)
      }
      console.log(`${key}: ${guard.list.length} season${guard.list.length === 1 ? '' : 's'} the schema change adds hold the same rows and values in the columns they had`)
    }
  }
  let bad = 0, firstBad = null
  const wrote = []
  for (const s of seasons) {
    const t = await src.read(s)
    // Same columns, in the stored order (a column a season lacks is null there).
    const ix = names.map((c) => t.columns.indexOf(c))
    const extra = t.columns.filter((c) => !names.includes(c) && !(c === 'season' && !entry.own_season))
    if (extra.length) { console.error(`::warning::${key} ${s}: columns not in the stored schema: ${extra.join(', ')} (run with --all)`); bad++; continue }
    const si = t.columns.indexOf('season')
    if (!entry.own_season && si >= 0 && t.rows.some((r) => String(r[si]) !== s)) { console.error(`::warning::${key} ${s}: its season column no longer always equals ${s} (run with --all)`); bad++; continue }
    const rows = t.rows.map((r) => ix.map((i) => (i < 0 ? null : r[i] === undefined ? null : r[i])))
    try {
      const r = await writeSeason(con, { sport, table, season: s, columns: names, rows, kinds, out: path.join(out, parquetName(sport, table, s)), prepend: !entry.own_season, sort: src.sort || null })
      wrote.push(path.join(out, parquetName(sport, table, s)))
      let through = null
      const di = names.indexOf('date')
      if (di >= 0) for (const row of rows) if (row[di] && (!through || row[di] > through)) through = row[di]
      const same = prev[s] && prev[s].file_sha256 === r.fileSha
      const release = same ? prev[s].release : process.env.PARQUET_RELEASE && process.env.PARQUET_RELEASE !== 'dataroom' ? process.env.PARQUET_RELEASE : undefined
      const asset = same ? prev[s].asset : versionedName(sport, table, s, r.fileSha)
      const src_sha = sourceSha(sport, table, s) || releaseSha(sport, table, s)
      entry.seasons[s] = { rows: r.rows, bytes: r.bytes, sha256: r.sha256, file_sha256: r.fileSha, through: t.through || through || null, col_bytes: r.colBytes, ...(src_sha ? { src_sha } : {}), ...(asset ? { asset } : {}), ...(release ? { release } : {}) }
      console.log(`${key} ${s}: ${r.rows} rows, ${(r.bytes / 1e6).toFixed(2)} MB, checksum ok`)
    } catch (e) { console.error(`::warning::${e.message}`); firstBad ??= e.message; bad++ }
  }
  if (widened && bad) {
    // all or nothing: a half-rewritten table would mix two schemas, and the seasons that failed would drop out
    for (const f of wrote) rmSync(f, { force: true })
    console.error(`::warning::${key}: the schema change failed on ${bad} season${bad === 1 ? '' : 's'}; nothing was kept, and the manifest is as it was${firstBad ? `. The first: ${firstBad}` : ''}`)
    con.closeSync?.()
    process.exitCode = 1
    return
  }
  writeManifest(manifest)
  con.closeSync?.()
  if (bad) process.exitCode = 1
}

// The seasons of a release-hosted table a schema change (--widen) rewrites only because the schema changed: every
// season it adds that the manifest holds (a season named on the command line is written on purpose and not held, unless
// --hold lists it: parquet_publish.sh names the past seasons whose published file changed, and nobody chose those).
// check(season, table) says why a season may not be rewritten, or null: the same row count, and the same checksum over
// the columns it had, in their stored order and kinds, as the manifest's.
export function holdWidened(before, { seasons, asked }) {
  const names = before.columns.map(([c]) => c), kinds = Object.fromEntries(before.columns)
  const k = before.own_season ? names.map((c) => kinds[c]) : ['VARCHAR', ...names.map((c) => kinds[c])]
  const list = seasons.filter((s) => !asked.has(s) && before.seasons[s])
  const check = (s, t) => {
    const p = before.seasons[s]
    const ix = names.map((c) => t.columns.indexOf(c))
    const rows = t.rows.map((r) => { const x = ix.map((i) => (i < 0 ? null : r[i] === undefined ? null : r[i])); return before.own_season ? x : [s, ...x] })
    if (rows.length !== p.rows) return `it would be rewritten with ${rows.length} rows, and it has ${p.rows}`
    if (!p.sha256) return 'the manifest holds no checksum for it, so its values could not be held to what they were'
    if (checksum(k, rows) !== p.sha256) return 'its values in the columns it had would change (the checksum over them differs from the manifest\'s)'
    return null
  }
  return { list, check }
}

// --verify [sport table]: every season's Parquet file read back and held to its JSON as it is now (the row
// count, then the checksum of the sorted rows) and to the manifest. Nothing is written.
async function verifyAll(argv, out) {
  const manifest = readManifest()
  const keys = argv.length >= 2 ? [`${argv[0]}.${argv[1]}`] : Object.keys(manifest.tables)
  const db = await DuckDBInstance.create(':memory:', { threads: '2', memory_limit: '2GB' })
  const con = await db.connect()
  let bad = 0, n = 0
  for (const key of keys) {
    const [sport, table] = key.split('.')
    const entry = manifest.tables[key]
    const src = sourceFor(sport, table)
    const kinds = storedKinds(entry)
    let ok = 0
    for (const s of Object.keys(entry.seasons).sort()) {
      n++
      const rows = storedRows(entry, s, await src.read(s))
      const file = path.join(out, parquetName(sport, table, s)).replace(/'/g, "''")
      const back = (await con.runAndReadAll(`SELECT * FROM read_parquet('${file}')`)).getRows().map((r) => r.map((v) => (v && typeof v === 'object' && !Array.isArray(v) && typeof v.toString === 'function' ? v.toString() : v)))
      const a = checksum(kinds, rows), b = checksum(kinds, back)
      const why = back.length !== rows.length ? `${back.length} Parquet rows, ${rows.length} JSON rows` : a !== b ? 'checksums differ' : a !== entry.seasons[s].sha256 ? 'the JSON has changed since the Parquet was written (rewrite it)' : null
      if (why) { bad++; console.error(`::warning::${key} ${s}: ${why}`) } else ok++
    }
    console.log(`${key}: ${ok} of ${Object.keys(entry.seasons).length} seasons identical`)
  }
  console.log(`${n - bad} of ${n} season files identical to their JSON`)
  if (bad) process.exitCode = 1
}

if (import.meta.url === `file://${process.argv[1]}`) main().catch((e) => { console.error(e); process.exit(1) })
