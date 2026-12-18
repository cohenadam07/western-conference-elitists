// WCE Lab: the files behind the Leaderboard and Chart Builder at /lab.
//
// The Lab is one builder for every Savant. It never works a stat out for itself: every value it
// shows is one a Savant page already publishes, read from the files those pages (or the
// connector's slicers in savant-api*.mjs, which are checked against the pages) already write.
// What this file does is reshape them into one small, column-shaped format the Lab can read for
// any sport, so a reader downloads a few hundred KB for a season instead of a 60-70 MB archive.
//
//   dist/lab-data/index.json                         every sport and what it offers
//   dist/lab-data/<sport>/meta.json                  stat list, positions, presets, seasons
//   dist/lab-data/<sport>/<entity>/<season>.json.gz  one season: one array per column
//
// A season file:
//   { schema, sport, entity, season, through, in_progress,
//     id[], name[], team[], pos[], age[], exp[], q[], gp[], min[],   one entry per row
//     v:  { key: [value | null] }      the published value; null = no value (never zero)
//     lo: { key: [row, ...] }          rows under the stat's settle point (the page hatches them)
//     est:{ key: [value | null] }      season in progress: where a small sample is likely to settle
//     nt: { key: { row: note } }       per-cell notes the page prints (Synergy floors)
//     wh: { key: reason }              stats the page withholds this season, with its words
//     w:  { l10: { v, lo }, ... }      latest season only: the rolling windows }
//
// Percentiles are NOT stored. The Lab ranks every number against the pool the reader picks
// (qualified league, position, or the filtered cohort) with the pages' own midrank rule, and
// `npm run check:lab` proves its league and position percentiles equal the published ones for
// every player-season on file.
//
// Nothing here is committed and nothing here fails the build: a sport that cannot be read is
// left out of that deploy and the log says so.

import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'
import { readPageConfig } from './savant-api.mjs'

export const LAB_BASE = 'lab-data'
export const LAB_SCHEMA = 1

const miss = (v) => v == null || (typeof v === 'number' && !Number.isFinite(v))
const num = (v) => (miss(v) ? null : +v)
const readJson = (f) => {
  const buf = readFileSync(f)
  return JSON.parse((buf[0] === 0x1f && buf[1] === 0x8b ? gunzipSync(buf) : buf).toString('utf8'))
}

// ---- NBA ------------------------------------------------------------------------------

// One-tap starting points. Every key must exist in the stat list (check:lab proves it).
const NBA_PRESETS = [
  { name: 'Best shooters', rank: 'ts', cols: ['ts', 'efg', 'tp3', 'tp3a', 'ft'] },
  { name: 'Top playmakers', rank: 'ast', cols: ['ast', 'usg', 'asttov', 'tov', 'ts'] },
  { name: 'Rim protectors', rank: 'blk', cols: ['blk', 'dreb', 'stl', 'bpm'], pos: 'Big' },
  { name: '3-and-D wings', rank: 'tp3', cols: ['tp3', 'tp3a', 'stl', 'dreb', 'bpm'], pos: 'Wing' },
  { name: 'Savant value', rank: 'sv', cols: ['sv100', 'bpm', 'ts', 'usg', 'ast'] },
  { name: 'Young risers', rank: 'sv', cols: ['sv100', 'pts', 'ts', 'usg'], ageMax: 23 },
  { name: 'High-usage efficiency', rank: 'ts', cols: ['usg', 'pts', 'ts', 'tov'], minMpg: 28 },
  { name: 'Glass cleaners', rank: 'reb75', cols: ['reb75', 'dreb', 'oreb', 'blk'] },
]

// Scatter starting points: [x, y, title]
const NBA_CHARTS = [
  ['usg', 'ts', 'Who scores a lot and does it efficiently?'],
  ['ast', 'tov', 'Who creates without giving it away?'],
  ['tp3a', 'tp3', 'Who shoots threes often and makes them?'],
  ['blk', 'stl', 'Who wrecks plays at both levels?'],
]

const SV_STATS = [
  { key: 'sv', label: 'Savant value', group: 'val', sub: 'Savant value', unit: 'num0', lower: false, since: '1979-80',
    what: 'Points he added to his team that season above a replacement-level player at his position, on the stats that are his own and the possessions he played. Missed games cost him.',
    formula: 'Value = (rate − 25th-percentile qualified rate at his position) × possessions ÷ 100', source: 'WCE Savant value model (savant-value.js), on NBA Savant\'s season rows.' },
  { key: 'sv100', label: 'Savant value per 100', group: 'val', sub: 'Savant value', unit: 'num1', lower: false, since: '1979-80',
    what: 'Points per 100 possessions he adds versus an average player at his position. The rate behind Savant value.',
    formula: 'Rate = points per 100 vs. an average player at his position', source: 'WCE Savant value model (savant-value.js).' },
]

function nbaStats(cfg, apiMeta) {
  const byKey = new Map(apiMeta.metrics.map((m) => [m.key, m]))
  const out = cfg.metrics.map((m) => {
    const a = byKey.get(m.key) || {}
    const ex = a.explain || {}
    return {
      key: m.key,
      label: m.label,
      group: m.group,
      sub: m.sub || '',
      unit: m.unit,
      lower: !!m.lower,
      since: m.first || m.since,
      thr: m.thr || 0,
      // A context stat (layer context, or flagged neutral) is "how much", not good or bad.
      ctx: m.layer === 'context' || !!m.neutral,
      ext: !!m.ext,
      ...(m.ext && !m.win ? { seasonOnly: true } : {}),
      what: typeof ex === 'string' ? ex : ex.what || '',
      formula: ex.formula || '',
      source: ex.source || '',
      sample: ex.sample || '',
    }
  })
  for (const s of SV_STATS) out.push({ thr: 0, ctx: false, ext: false, sample: '', ...s })
  return out
}

// Pack one season of NBA rows into columns.
export function packNbaSeason({ season, api, ext, stats, latest }) {
  const rows = api.players
  const n = rows.length
  const col = (f) => rows.map(f)
  const v = {}
  const lo = {}
  const est = {}
  const nt = {}
  const want = new Set(stats.map((s) => s.key))
  const put = (obj, k, i, x) => { (obj[k] || (obj[k] = new Array(n).fill(null)))[i] = x }
  const thr = Object.fromEntries(stats.map((s) => [s.key, s.thr || 0]))

  rows.forEach((p, i) => {
    for (const [k, cell] of Object.entries(p.m || {})) if (want.has(k)) put(v, k, i, num(cell[0]))
    for (const k of p.low || []) (lo[k] || (lo[k] = [])).push(i)
    for (const [k, cell] of Object.entries(p.settle || {})) put(est, k, i, num(cell[0]))
    if (p.sv) { put(v, 'sv', i, num(p.sv[0])); put(v, 'sv100', i, num(p.sv[1])) }
  })

  // The October 2026 additions: [value, sample, note?] per key, full season. A cell under the
  // stat's threshold is low sample, the page's same test.
  let wh = {}
  if (ext && Array.isArray(ext.keys) && ext.players) {
    wh = ext.withheld || {}
    const keys = ext.keys
    rows.forEach((p, i) => {
      const r = ext.players[p.id] && ext.players[p.id].season
      if (!r) return
      keys.forEach((k, j) => {
        const c = r[j]
        if (!c || !want.has(k) || miss(c[0])) return
        put(v, k, i, +c[0])
        if (thr[k] && c[1] != null && c[1] < thr[k]) (lo[k] || (lo[k] = [])).push(i)
        if (c[2]) (nt[k] || (nt[k] = {}))[i] = c[2]
      })
    })
  }
  for (const k of Object.keys(wh)) delete v[k]

  const body = {
    schema: LAB_SCHEMA,
    sport: 'nba',
    entity: 'player',
    season,
    through: api.through || null,
    in_progress: !!api.in_progress,
    id: col((p) => String(p.id)),
    name: col((p) => p.name),
    team: col((p) => p.team || ''),
    pos: col((p) => p.pos),
    age: col((p) => num(p.age)),
    exp: col((p) => num(p.exp)),
    q: col((p) => (p.qualified ? 1 : 0)),
    gp: col((p) => num(p.gp)),
    min: col((p) => num(p.min)),
    v,
    lo,
    ...(Object.keys(est).length ? { est } : {}),
    ...(Object.keys(nt).length ? { nt } : {}),
    ...(Object.keys(wh).length ? { wh } : {}),
  }
  if (latest) {
    const w = {}
    for (const win of api.windows || []) {
      if (win === 'season') continue
      const wv = {}
      const wlo = {}
      rows.forEach((p, i) => {
        const b = p.w && p.w[win]
        if (!b) return
        for (const [k, cell] of Object.entries(b.m || {})) if (want.has(k)) (wv[k] || (wv[k] = new Array(n).fill(null)))[i] = num(cell[0])
        for (const k of b.low || []) (wlo[k] || (wlo[k] = [])).push(i)
      })
      if (Object.keys(wv).length) w[win] = { v: wv, lo: wlo }
    }
    if (Object.keys(w).length) body.w = w
  }
  return body
}

export function buildNbaLab({ publicDir, dist }) {
  const apiRoot = path.join(dist, 'savant-api/basketball/v1')
  if (!existsSync(path.join(apiRoot, 'meta.json'))) throw new Error('savant-api/basketball was not written')
  const apiMeta = readJson(path.join(apiRoot, 'meta.json'))
  const { cfg } = readPageConfig(readFileSync(path.join(publicDir, 'basketball-savant.html'), 'utf8'))
  const stats = nbaStats(cfg, apiMeta)
  const seasons = apiMeta.seasons
  const files = {}
  const info = {}
  for (const season of seasons) {
    const api = readJson(path.join(apiRoot, 'seasons', `${season}.json.gz`))
    if (apiMeta.current && apiMeta.current.season === season) api.through = apiMeta.current.through
    const xf = path.join(publicDir, 'savant-ext/s', `${season}.json`)
    const ext = existsSync(xf) ? readJson(xf) : null
    const body = packNbaSeason({ season, api, ext, stats, latest: season === seasons[0] })
    files[`player/${season}.json.gz`] = body
    info[season] = { rows: body.id.length, qualified: body.q.reduce((a, b) => a + b, 0), in_progress: body.in_progress, ...(body.through ? { through: body.through } : {}) }
  }
  // The season the page opens on: the newest with 30+ qualified players (the page's defaultSeason).
  const open = seasons.find((s) => info[s].qualified >= 30) || seasons[0]
  const meta = {
    schema: LAB_SCHEMA,
    sport: 'nba',
    name: 'NBA',
    product: 'NBA Savant',
    page: '/nba-savant',
    generated: apiMeta.generated,
    through: apiMeta.through || null,
    entities: {
      player: {
        label: 'Players',
        noun: 'player',
        seasons,
        info,
        open,
        windows: Object.keys(apiMeta.windows || {}).filter((w) => w !== 'season'),
        windowLabels: apiMeta.windows,
        positions: ['Guard', 'Wing', 'Big'],
        posNoun: { Guard: 'guards', Wing: 'wings', Big: 'bigs' },
        pool: 'qualified NBA players',
        qualify: `Qualified: ${cfg.qualify.min_mpg}+ minutes a game and ${cfg.qualify.min_gp}+ games (pro-rated while a season is in progress).`,
        groups: { ctx: 'Context', off: 'Offense', reb: 'Rebounding', def: 'Defense', val: 'Value' },
        filters: ['team', 'pos', 'age', 'exp', 'mpg', 'window'],
        link: '/nba-savant?p={id}',
        stats,
        presets: NBA_PRESETS,
        charts: NBA_CHARTS,
        defaults: { rank: 'sv', cols: ['pts', 'ts', 'usg', 'ast', 'reb75', 'bpm'] },
      },
    },
    source: 'NBA.com stats (stats.nba.com), Basketball Reference before 1996-97, and WCE\'s Savant value model.',
  }
  return { meta, files }
}

// ---- writing --------------------------------------------------------------------------

export const LAB_SPORTS = [
  ['nba', buildNbaLab],
]

export function writeLabData({ publicDir, dist, log = console.log, warn = console.warn }) {
  const root = path.join(dist, LAB_BASE)
  rmSync(root, { recursive: true, force: true })
  const index = { schema: LAB_SCHEMA, sports: [] }
  let bytes = 0
  for (const [sport, build] of LAB_SPORTS) {
    try {
      const { meta, files } = build({ publicDir, dist })
      const dir = path.join(root, sport)
      const out = [['meta.json', Buffer.from(JSON.stringify(meta))]]
      for (const [name, body] of Object.entries(files)) out.push([name, gzipSync(Buffer.from(JSON.stringify(body)), { level: 9 })])
      for (const [name, buf] of out) {
        mkdirSync(path.dirname(path.join(dir, name)), { recursive: true })
        writeFileSync(path.join(dir, name), buf)
        bytes += buf.length
      }
      index.sports.push({
        sport,
        name: meta.name,
        product: meta.product,
        page: meta.page,
        entities: Object.fromEntries(Object.entries(meta.entities).map(([k, e]) => [k, { label: e.label, seasons: e.seasons.length, open: e.open }])),
      })
      log(`  lab-data/${sport}: ${out.length} files`)
    } catch (e) {
      warn(`  lab-data/${sport}: SKIPPED, not written — ${e.message}`)
    }
  }
  mkdirSync(root, { recursive: true })
  writeFileSync(path.join(root, 'index.json'), JSON.stringify(index))
  log(`  lab-data: ${(bytes / 1048576).toFixed(1)} MB on disk`)
  return index
}
