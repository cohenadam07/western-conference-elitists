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
//     w:  { l10: { v, lo }, ... }      latest season only: the rolling windows
//     role[], gs[], gg[], or roleWhy   starter or bench, games started of games counted (lab-roles.mjs) }
//
// Percentiles are NOT stored. The Lab ranks every number against the pool the reader picks
// (qualified league, position, or the filtered cohort) with the pages' own midrank rule, and
// `npm run check:lab` proves its league and position percentiles equal the published ones for
// every player-season on file.
//
// Nothing here is committed and nothing here fails the build: a sport that cannot be read is
// left out of that deploy and the log says so.

import '../../public/savant-cbb.js'
import '../../public/savant-cfb.js'
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync, gzipSync } from 'node:zlib'
import { readPageConfig } from './savant-api.mjs'

import { addNbaMoney, teamMoney, MONEY_GROUP, TEAM_MONEY, TEAM_SOURCE } from './lab-contracts.mjs'
import { addLabFaces } from './lab-faces.mjs'
import { cbbRoles, nbaRoles, nbaTeamGames } from './lab-roles.mjs'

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
  { name: 'Rim protectors', rank: 'blk', cols: ['blk', 'dreb', 'stl', 'bpm'], pos: 'Center' },
  { name: '3-and-D wings', rank: 'tp3', cols: ['tp3', 'tp3a', 'stl', 'dreb', 'bpm'], pos: 'Wing' },
  { name: 'Savant value', rank: 'sv', cols: ['sv100', 'bpm', 'ts', 'usg', 'ast'] },
  { name: 'Young risers', rank: 'sv', cols: ['sv100', 'pts', 'ts', 'usg'], ageMax: 23 },
  { name: 'High-usage efficiency', rank: 'ts', cols: ['usg', 'pts', 'ts', 'tov'], min: 28 },
  { name: 'Glass cleaners', rank: 'reb75', cols: ['reb75', 'dreb', 'oreb', 'blk'] },
  { name: 'Shots he sets up', rank: 'pmgood', cols: ['pmlook', 'pmgain', 'pmopen', 'ast', 'ast75'] },
  { name: 'Pick-and-roll', rank: 'bsh75', cols: ['bshppp', 'bshrej', 'bss75', 'bssppp', 'bssroll'] },
]

// Scatter starting points: [x, y, title]
const NBA_CHARTS = [
  ['usg', 'ts', 'Who scores a lot and does it efficiently?'],
  ['ast', 'tov', 'Who creates without giving it away?'],
  ['tp3a', 'tp3', 'Who shoots threes often and makes them?'],
  ['blk', 'stl', 'Who wrecks plays at both levels?'],
  ['ast', 'pmgood', 'Who creates the most, and are the shots worth it?'],
  ['bsh75', 'bshppp', 'Who runs the most pick-and-roll, and does it work?'],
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
export function packNbaSeason({ season, api, ext, stats, latest, games }) {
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
    ...nbaRoles({ season, ids: col((p) => String(p.id)), gp: col((p) => num(p.gp)), ext, games, live: !!api.in_progress }),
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

export function buildNbaLab({ publicDir, dist, warn = console.warn }) {
  const apiRoot = path.join(dist, 'savant-api/basketball/v1')
  if (!existsSync(path.join(apiRoot, 'meta.json'))) throw new Error('savant-api/basketball was not written')
  const apiMeta = readJson(path.join(apiRoot, 'meta.json'))
  const config = readPageConfig(readFileSync(path.join(publicDir, 'basketball-savant.html'), 'utf8'))
  const { cfg } = config
  const stats = nbaStats(cfg, apiMeta)
  const seasons = apiMeta.seasons
  const files = {}
  const info = {}
  const games = nbaTeamGames(publicDir)
  for (const season of seasons) {
    const api = readJson(path.join(apiRoot, 'seasons', `${season}.json.gz`))
    if (apiMeta.current && apiMeta.current.season === season) api.through = apiMeta.current.through
    const xf = path.join(publicDir, 'savant-ext/s', `${season}.json`)
    const ext = existsSync(xf) ? readJson(xf) : null
    const body = packNbaSeason({ season, api, ext, stats, latest: season === seasons[0], games: games[season] })
    if (body.roleOff) warn(`  lab-data/nba: ${body.roleWhy} (${body.roleOff.starts} starts, ${body.roleOff.want} expected)`)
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
        positions: ['Guard', 'Wing', 'Forward', 'Center'],
        posNoun: { Guard: 'guards', Wing: 'wings', Forward: 'forwards', Center: 'centers' },
        pool: 'qualified NBA players',
        qualify: `Qualified: ${cfg.qualify.min_mpg}+ minutes a game and ${cfg.qualify.min_gp}+ games (pro-rated while a season is in progress).`,
        groups: { ctx: 'Context', off: 'Offense', reb: 'Rebounding', def: 'Defense', val: 'Value' },
        filters: ['team', 'pos', 'role', 'age', 'exp', 'min', 'window'],
        minStat: { key: 'mpg', label: 'Min minutes a game' },
        link: '/nba-savant?p={id}',
        stats,
        presets: [...NBA_PRESETS],
        charts: [...NBA_CHARTS],
        defaults: { rank: 'sv', cols: ['pts', 'ts', 'usg', 'ast', 'reb75', 'bpm'] },
      },
    },
    source: 'NBA.com stats (stats.nba.com), Basketball Reference before 1996-97, and WCE\'s Savant value model.',
  }
  try { addNbaMoney({ publicDir, config, entity: meta.entities.player, files }) } catch (e) { warn(`  lab-data/nba: salaries SKIPPED, ${e.message}`) }
  return { meta, files }
}

// ---- NFL ------------------------------------------------------------------------------
//
// NFL Savant ranks a player only against his own position, so the Lab does too: every NFL view
// is one position at a time, and the pools are that position (qualified) or the reader's filters.

// NFL Savant prints a few units its own way (football-savant.html fmt()): the Lab names them apart.
const NFL_UNITS = { num1: 'f1', num2: 'f2', num3: 'f3', sgn1: 'fs1', sgn3: 'fs3', sec: 'fsec', lb: 'flb', num0: 'num0', pct1: 'pct1', inch: 'inch', ftin: 'ftin' }

const NFL_CHART_Q = {
  QB: 'Who adds the most per dropback, and how accurately?',
  RB: 'Who gains value per carry, and how often does it work?',
  WR: 'Who produces per snap, and per target?',
  TE: 'Who produces per snap, and per target?',
  ED: 'Who gets home most, per snap?',
  DI: 'Who gets home most, per snap?',
  LB: 'Who makes plays, and who makes them behind the line?',
  CB: 'Who allows the fewest yards, and the fewest catches?',
  S: 'Who allows the fewest yards, and the fewest catches?',
  K: 'Who beats expectation, and who simply makes them?',
  P: 'Who nets the most, and pins them deepest?',
}

function nflStats(apiMeta) {
  return apiMeta.metrics.map((m) => ({
    key: m.key,
    label: m.label,
    group: m.group,
    sub: m.sub || '',
    unit: NFL_UNITS[m.unit] || m.unit,
    lower: !!m.lowerIsBetter,
    since: String(m.since),
    thr: m.lowSampleBelow || 0,
    ctx: m.layer === 'context',
    positions: m.positions,
    what: m.what || '',
    formula: m.formula || '',
    source: '',
    sample: m.lowSampleBelow ? `Small sample under ${m.lowSampleBelow} ${apiMeta.denoms[m.den] || m.den}.` : '',
  }))
}

export function packNflSeason({ season, api, stats }) {
  const rows = api.players
  const n = rows.length
  const col = (f) => rows.map(f)
  const want = new Set(stats.map((s) => s.key))
  const v = {}
  const lo = {}
  const est = {}
  const put = (obj, k, i, x) => { (obj[k] || (obj[k] = new Array(n).fill(null)))[i] = x }
  rows.forEach((p, i) => {
    for (const src of [p.m, p.xm]) for (const [k, c] of Object.entries(src || {})) if (want.has(k)) put(v, k, i, num(c[0]))
    for (const k of [...(p.low || []), ...(p.xlow || [])]) (lo[k] || (lo[k] = [])).push(i)
    for (const src of [p.settle, p.xsettle]) for (const [k, c] of Object.entries(src || {})) if (want.has(k)) put(est, k, i, num(c[0]))
  })
  const wh = {}
  for (const k of api.notYet || []) { wh[k] = 'Published once the season is over, from the play-by-play lineups.'; delete v[k] }
  return {
    schema: LAB_SCHEMA,
    sport: 'nfl',
    entity: 'player',
    season,
    through: api.week ? `week ${api.week}` : null,
    in_progress: api.week != null, // set only while the season is being played; weekPlaying is empty between weeks (B535)
    id: col((p) => String(p.id)),
    name: col((p) => p.name),
    team: col((p) => p.team || ''),
    pos: col((p) => p.pos),
    age: col((p) => num(p.age)),
    exp: col((p) => num(p.exp)),
    q: col((p) => (p.qualified ? 1 : 0)),
    gp: col((p) => (p.d ? num(p.d.g) : null)),
    min: col(() => null),
    v,
    lo,
    ...(Object.keys(est).length ? { est } : {}),
    ...(Object.keys(wh).length ? { wh } : {}),
  }
}

export function buildNflLab({ dist }) {
  const apiRoot = path.join(dist, 'savant-api/football/v1')
  if (!existsSync(path.join(apiRoot, 'meta.json'))) throw new Error('savant-api/football was not written')
  const apiMeta = readJson(path.join(apiRoot, 'meta.json'))
  const stats = nflStats(apiMeta)
  const keys = new Set(stats.map((s) => s.key))
  const seasons = apiMeta.seasons
  const files = {}
  const info = {}
  for (const season of seasons) {
    const api = readJson(path.join(apiRoot, 'seasons', `${season}.json.gz`))
    api.weekPlaying = apiMeta.live && apiMeta.live.season === season ? apiMeta.live.weekPlaying : null
    const body = packNflSeason({ season, api, stats })
    files[`player/${season}.json.gz`] = body
    info[season] = { rows: body.id.length, qualified: body.q.reduce((a, b) => a + b, 0), in_progress: body.in_progress, ...(body.through ? { through: body.through } : {}) }
  }
  const positions = Object.keys(apiMeta.positions)
  const byPos = {}
  for (const pos of positions) {
    const hl = apiMeta.positions[pos].headline.filter((k) => keys.has(k))
    byPos[pos] = { rank: 'sav', cols: hl.slice(0, 6), chart: hl.length > 1 ? [hl[0], hl[1], NFL_CHART_Q[pos] || ''] : null }
  }
  const presets = [
    { name: 'Best QBs', pos: 'QB', rank: 'sav', cols: byPos.QB.cols },
    { name: 'Most efficient backs', pos: 'RB', rank: 'epacar', cols: byPos.RB.cols },
    { name: 'Top receivers', pos: 'WR', rank: 'sav', cols: byPos.WR.cols },
    { name: 'Pass rushers', pos: 'ED', rank: 'prsssnap', cols: byPos.ED.cols },
    { name: 'Lockdown corners', pos: 'CB', rank: 'ycs', cols: byPos.CB.cols },
    { name: 'Best tight ends', pos: 'TE', rank: 'sav', cols: byPos.TE.cols },
    { name: 'Young QBs', pos: 'QB', rank: 'sav', cols: byPos.QB.cols, ageMax: 25 },
  ].filter((p) => keys.has(p.rank))
  const open = seasons.find((s) => info[s].qualified >= 100) || seasons[0]
  const meta = {
    schema: LAB_SCHEMA,
    sport: 'nfl',
    name: 'NFL',
    product: 'NFL Savant',
    page: '/nfl-savant',
    generated: apiMeta.generated,
    through: apiMeta.through || null,
    entities: {
      player: {
        label: 'Players',
        noun: 'player',
        sizeLabel: 'Games played',
        seasons,
        info,
        open,
        windows: [],
        windowLabels: {},
        positions,
        posLabels: Object.fromEntries(positions.map((p) => [p, apiMeta.positions[p].label])),
        posNoun: Object.fromEntries(positions.map((p) => [p, apiMeta.positions[p].peers])),
        posRequired: true,
        bases: [['pos', 'His position'], ['cohort', 'Your filters']],
        pool: 'qualified players at his position',
        qualify: 'Qualified: ' + positions.filter((p) => !/^O[TGC]$/.test(p)).map((p) => `${p} ${apiMeta.positions[p].qualify.min}+ ${apiMeta.positions[p].qualify.word}`).join(', ') + '.',
        groups: apiMeta.groups,
        filters: ['team', 'pos', 'age', 'exp', 'min'],
        minStat: { key: 'g', label: 'Min games' },
        link: '/nfl-savant#p={id}&s={season}',
        stats,
        presets,
        charts: [],
        byPos,
        defaults: { pos: 'QB', rank: 'sav', cols: byPos.QB.cols },
      },
    },
    source: `${apiMeta.source}, and WCE's Savant value.`,
  }
  return { meta, files }
}

// ---- UFC ------------------------------------------------------------------------------
//
// UFC Savant has no seasons: it ranks fighters over a window (UFC career, last 5, last 3
// fights) against a baseline (active fighters, or everyone in UFC history) and a cohort (his
// division, or every fighter of his sex). The Lab keeps one file per window and baseline; a
// file's `q` is the page's pool (qualified, and active for the active baseline), `pos` his
// division in that window, and `grp` his sex, which is the "everyone" cohort.

const UFC_UNITS = { num1: 'f1', num2: 'f2', sgn2: 'us2', pct0: 'pct0', pct1: 'pct1', num0: 'num0', mins: 'mins', sgnm: 'sgnm', inch: 'uin', ftin: 'ftin' }

export function buildUfcLab({ dist }) {
  const apiRoot = path.join(dist, 'savant-api/ufc/v1')
  if (!existsSync(path.join(apiRoot, 'meta.json'))) throw new Error('savant-api/ufc was not written')
  const apiMeta = readJson(path.join(apiRoot, 'meta.json'))
  const cells = apiMeta.cells
  const byKey = new Map([...apiMeta.metrics, ...(apiMeta.boardMetrics || [])].map((m) => [m.key, m]))
  const stats = cells.filter((k) => byKey.has(k)).map((k) => {
    const m = byKey.get(k)
    const ex = m.explain || {}
    return {
      key: k, label: m.label, group: m.group, sub: m.sub || '', unit: UFC_UNITS[m.unit] || m.unit, lower: !!m.lowerIsBetter,
      since: String(m.since), thr: m.lowSampleBelow || 0, ctx: m.layer === 'context',
      what: ex.w || '', formula: ex.f || '', source: '', sample: ex.y || '',
    }
  })
  const sexOf = Object.fromEntries(apiMeta.divisions.map((d) => [d.key, d.sex]))
  const fighters = []
  for (const f of readdirSync(path.join(apiRoot, 'fighters')).filter((x) => x.endsWith('.json.gz')).sort()) {
    fighters.push(...Object.values(readJson(path.join(apiRoot, 'fighters', f)).fighters))
  }
  fighters.sort((a, b) => (a.o ?? 1e9) - (b.o ?? 1e9) || String(a.id).localeCompare(String(b.id)))
  const windows = Object.keys(apiMeta.windows)
  const files = {}
  const info = {}
  const seasons = []
  const seasonLabels = {}
  for (const base of ['active', 'all']) {
    for (const win of windows) {
      const key = `${base}-${win}`
      seasons.push(key)
      seasonLabels[key] = `${apiMeta.windows[win]} · ${base === 'active' ? 'active fighters' : 'all-time'}`
      const rows = fighters.filter((f) => f.w && f.w[win] && (base === 'all' || f.active))
      const n = rows.length
      const v = {}
      const lo = {}
      rows.forEach((f, i) => {
        const w = f.w[win]
        cells.forEach((k, j) => {
          const c = w.c[j]
          if (!c || miss(c[0]) || !byKey.has(k)) return
          ;(v[k] || (v[k] = new Array(n).fill(null)))[i] = +c[0]
        })
        for (const k of Object.keys(w.low || {})) (lo[k] || (lo[k] = [])).push(i)
      })
      files[`player/${key}.json.gz`] = {
        schema: LAB_SCHEMA, sport: 'ufc', entity: 'player', season: key, through: apiMeta.latest || null, in_progress: false,
        id: rows.map((f) => String(f.id)),
        name: rows.map((f) => f.name),
        team: rows.map((f) => (Array.isArray(f.ufc) ? f.ufc.slice(0, f.ufc[2] ? 3 : 2).join('-') + ' UFC' : '')),
        pos: rows.map((f) => f.w[win].div),
        grp: rows.map((f) => sexOf[f.w[win].div] || 'M'),
        age: rows.map((f) => num(f.age)),
        exp: rows.map((f) => num(f.w[win].n)),
        q: rows.map((f) => (f.w[win].qualified && (base === 'all' || f.active) ? 1 : 0)),
        gp: rows.map((f) => num(f.w[win].n)),
        min: rows.map((f) => num(f.w[win].dm)),
        v,
        lo,
      }
      info[key] = { rows: n, qualified: files[`player/${key}.json.gz`].q.reduce((a, b) => a + b, 0), in_progress: false }
    }
  }
  const divs = apiMeta.divisions.filter((d) => d.key !== 'OPEN')
  const has = (k) => stats.some((s) => s.key === k)
  const presets = [
    { name: 'Best strikers', rank: 'diff', cols: ['slpm', 'sapm', 'sacc', 'sdef', 'kd15'] },
    { name: 'Wrestlers', rank: 'td15', cols: ['tdacc', 'ctrl15', 'ctrldiff', 'tddef'] },
    { name: 'Finishers', rank: 'finrate', cols: ['kowin', 'subwin', 'r1fin', 'winpct'] },
    { name: 'Hardest to finish', rank: 'finloss', cols: ['koloss100', 'sdef', 'tddef', 'decrate'] },
    { name: 'Highest rated', rank: 'elo', cols: ['winpct', 'sos', 'diff', 'finrate'] },
    { name: 'Late-fight engines', rank: 'fade', cols: ['r1out', 'r2out', 'r3out', 'pace'] },
  ].filter((p) => has(p.rank)).map((p) => ({ ...p, cols: p.cols.filter(has) }))
  const meta = {
    schema: LAB_SCHEMA,
    sport: 'ufc',
    name: 'UFC',
    product: 'UFC Savant',
    page: '/ufc-savant',
    generated: apiMeta.generated,
    through: apiMeta.latest || null,
    entities: {
      player: {
        label: 'Fighters',
        noun: 'fighter',
        sizeLabel: 'Cage minutes',
        seasons,
        seasonLabels,
        seasonWord: 'Window',
        noRange: true,
        chartTypes: ['scatter', 'bars', 'swarm'],
        info,
        open: 'active-career',
        windows: [],
        windowLabels: {},
        positions: divs.map((d) => d.key),
        posLabels: Object.fromEntries(divs.map((d) => [d.key, d.label])),
        posNoun: Object.fromEntries(divs.map((d) => [d.key, d.label.toLowerCase() + 's'])),
        posWord: 'Division',
        bases: [['pos', 'His division'], ['league', 'Every fighter of his sex'], ['cohort', 'Your filters']],
        pool: 'qualified fighters of his sex',
        qualify: `Qualified: ${apiMeta.qualify.career[0]}+ UFC fights and ${apiMeta.qualify.career[1]}+ minutes in the window; the active baseline also needs a fight since ${apiMeta.activeCut}.`,
        groups: apiMeta.groupLabels || apiMeta.groups,
        filters: ['pos', 'age', 'min'],
        minStat: { key: 'n', label: 'Min fights' },
        expLabel: 'Fights in window',
        link: '/ufc-savant#f={id}',
        stats,
        presets,
        charts: [['slpm', 'sapm', 'Who lands the most, and absorbs the least?'], ['td15', 'tddef', 'Who takes it down, and who keeps it standing?'], ['sacc', 'sdef', 'Who hits and does not get hit?']].filter((c) => has(c[0]) && has(c[1])),
        defaults: { rank: 'elo', cols: ['winpct', 'diff', 'td15', 'finrate', 'sos'].filter(has) },
      },
    },
    source: 'UFC Stats (ufcstats.com) fight records, and WCE\'s Savant rating.',
  }
  return { meta, files }
}

// ---- CBB ------------------------------------------------------------------------------
//
// CBB Savant ships its own season files (public/cbb/s/<season>.json.gz) and does its
// arithmetic in public/savant-cbb.js, shared by the page and the connector. The Lab takes the
// card's default view: opponent-adjusted where a stat has an adjustment, garbage time out,
// per 70 possessions. RAPM and the on/off splits rank only players over the card's on-court floor
// (reg.rapm_min, or the stat's own `floor`); anyone under it is listed in `xp` (out of the pool, no percentile) and `lo` (hatched).

const CBB_UNITS = { per: 'per70', pct1: 'pct1', num1: 'num1', num2: 'num2', sgn1: 'snum', lb: 'flb' }
const CLASS_YEAR = { Fr: 1, So: 2, Jr: 3, Sr: 4, Gr: 5 }

const CBB_CONFS = { 1: 'America East', 2: 'ACC', 3: 'A-10', 4: 'Big East', 5: 'Big Sky', 6: 'Big South', 7: 'Big Ten', 8: 'Big 12', 9: 'Big West', 10: 'CAA', 11: 'CUSA', 12: 'Ivy', 13: 'MAAC', 14: 'MAC', 16: 'MEAC', 18: 'MVC', 19: 'NEC', 20: 'OVC', 21: 'Pac-12', 22: 'Patriot', 23: 'SEC', 24: 'SoCon', 25: 'Southland', 26: 'SWAC', 27: 'Sun Belt', 29: 'WCC', 30: 'WAC', 44: 'Mountain West', 45: 'Horizon', 46: 'ASUN', 49: 'Summit', 57: 'Great West', 62: 'American' }

export function buildCbbLab({ publicDir }) {
  const root = path.join(publicDir, 'cbb')
  if (!existsSync(path.join(root, 'index.json.gz'))) throw new Error('public/cbb/index.json.gz is missing')
  const M = globalThis.SavantCBB
  const C = M.COL
  const idx = readJson(path.join(root, 'index.json.gz'))
  const reg = M.withValueWords(readJson(path.join(root, 'registry.json.gz')))
  const search = readJson(path.join(root, 'search.json.gz'))
  const school = Object.fromEntries(search.teams.map((t) => [String(t[0]), t[1]]))
  const CONFS = CBB_CONFS
  const stats = reg.stats.map((s) => ({
    key: s.key, label: s.label, group: s.group, sub: '', unit: CBB_UNITS[s.unit] || s.unit, lower: !!s.lower,
    since: s.start, thr: s.k || 0, ctx: s.kind === 'context',
    what: s.what || '', formula: s.formula || '', source: s.source || '', sample: s.note || '',
    ...(s.pool === 'all' ? { pool: 'league' } : {}), // the player rating: against all of D1 whatever pool is picked, as on the card
  }))
  const byKey = new Map(reg.stats.map((s) => [s.key, s]))
  const seasons = idx.seasons.map((s) => s.season).sort().reverse()
  const files = {}
  const info = {}
  const posSeen = new Set()
  for (const season of seasons) {
    const doc = M.withSeasonValue(readJson(path.join(root, 's', `${season}.json.gz`)))
    const P = doc.players
    const n = P.length
    const inProg = season === idx.current && !/-0[4-9]-/.test(doc.through || '')
    const v = {}
    const lo = {}
    const xp = {}
    const est = {}
    for (const st of reg.stats) {
      if (season < st.start) continue
      const col = M.column(doc, st.key, { adj: true, gt: false })
      if (!col) continue
      const out = new Array(n).fill(null)
      let any = false
      for (let i = 0; i < n; i++) if (M.ok(col[i])) { out[i] = +col[i]; any = true }
      if (!any) continue
      v[st.key] = out
      const nArr = st.sample ? doc.samples[st.sample] : null
      const floor = st.floor || (st.key.startsWith('rapm') ? reg.rapm_min : 0)
      if (floor && nArr) {
        const under = []
        for (let i = 0; i < n; i++) if (out[i] != null && !((nArr[i] || 0) >= floor)) under.push(i)
        if (under.length) { xp[st.key] = under; lo[st.key] = under }
      }
      const kArr = st.settle_sample ? doc.samples[st.settle_sample] : nArr
      if (st.k && kArr) {
        const out0 = new Set(xp[st.key] || [])
        const under = []
        for (let i = 0; i < n; i++) if (out[i] != null && (out0.has(i) || (M.ok(kArr[i]) && +kArr[i] < st.k))) under.push(i)
        if (under.length) lo[st.key] = under
        if (inProg) {
          // the page's settle estimate, prior from his position's qualified players
          const e = new Array(n).fill(null)
          const poolIds = {}
          for (let i = 0; i < n; i++) {
            if (out[i] == null) continue
            const pos = P[i][C.pos]
            const ids = poolIds[pos] || (poolIds[pos] = M.pool(doc, reg, i, 'pos').ids)
            const l = M.likely(doc, reg, st, i, ids, { adj: true, gt: false })
            if (l != null) e[i] = Math.round(l * 1e4) / 1e4
          }
          if (e.some((x) => x != null)) est[st.key] = e
        }
      }
    }
    const mpg = P.map((r) => (M.ok(r[C.min]) && r[C.gp] ? Math.round((r[C.min] / r[C.gp]) * 10) / 10 : null))
    v.mpg = mpg
    files[`player/${season}.json.gz`] = {
      schema: LAB_SCHEMA, sport: 'cbb', entity: 'player', season, through: doc.through || null, in_progress: inProg,
      id: P.map((r) => String(r[C.id])),
      name: P.map((r) => r[C.name]),
      team: P.map((r) => school[String(r[C.team])] || 'Non-D1'),
      conf: P.map((r) => CONFS[r[C.conf]] || ''),
      pos: P.map((r) => r[C.pos] || ''),
      hk: P.map((r) => (r[C.head] ? String(r[C.id]) : null)), // the card's photo flag (ESPN id)
      // real birthdays only: T-Rank's stand-ins (ageOf) are his class again. So no age filter here; year in school does that job
      age: P.map((r) => { const a = M.ageOf(r, season); return a === null ? null : Math.round(a * 10) / 10 }),
      exp: P.map((r) => CLASS_YEAR[r[C.cls]] || null),
      q: P.map((r) => (r[C.qual] ? 1 : 0)),
      gp: P.map((r) => num(r[C.gp])),
      min: P.map((r) => num(r[C.min])),
      ...cbbRoles({ root, season, rows: P.map((r) => ({ id: r[C.id], gp: r[C.gp], gs: r[C.gs], q: r[C.qual] })) }),
      v,
      lo,
      xp,
      est,
    }
    for (const r of P) if (r[C.pos]) posSeen.add(r[C.pos])
    info[season] = { rows: n, qualified: P.filter((r) => r[C.qual]).length, in_progress: inProg }
  }
  const has = (k) => byKey.has(k)
  // four groups since Dec 2026; a table from before that has Big for the last two
  const positions = ['Guard', 'Wing', 'Forward', 'Center', 'Big'].filter((p) => posSeen.has(p))
  const presets = [
    { name: 'Best seasons', rank: 'value', cols: ['prtg', 'pts', 'ts', 'ast', 'reb'] },
    { name: 'Best players', rank: 'prtg', cols: ['prtg_o', 'prtg_d', 'value', 'pts', 'ts'] },
    { name: 'Most impact (RAPM)', rank: 'rapm', cols: ['rapm_o', 'rapm_d', 'onoff', 'bi', 'value'] },
    { name: 'Shot makers', rank: 'shotmk', cols: ['ts', 'rim_fg', 'mid_fg', 'fg3', 'ft'] },
    { name: 'Pure shooters', rank: 'fg3', cols: ['tpar', 'c3_fg', 'ab3_fg', 'ft', 'uast70'] },
    { name: 'Playmakers', rank: 'ast_pct', cols: ['ast', 'ast_to', 'tov_pct', 'usg'] },
    { name: 'Rim protectors', rank: 'blk_pct', cols: ['drb_pct', 'stl_pct', 'pf', 'bi'], pos: posSeen.has('Center') ? 'Center' : 'Big' },
    { name: 'Freshmen', rank: 'value', cols: ['prtg', 'pts', 'ts', 'usg'], expMax: 1 },
  ].filter((p) => has(p.rank)).map((p) => ({ ...p, cols: p.cols.filter(has) }))
  const meta = {
    schema: LAB_SCHEMA,
    sport: 'cbb',
    name: 'College hoops',
    product: 'CBB Savant',
    page: '/cbb-savant',
    generated: idx.generated,
    through: (idx.seasons.find((s) => s.season === idx.current) || {}).through || null,
    entities: {
      player: {
        label: 'Players',
        noun: 'player',
        seasons,
        info,
        open: idx.default_season && seasons.includes(idx.default_season) ? idx.default_season : seasons[0],
        windows: [],
        windowLabels: {},
        positions,
        bases: [['pos', 'His position'], ['league', 'All of D1'], ['cohort', 'Your filters']],
        pool: 'qualified D1 players',
        qualify: `Qualified: ${Math.round((reg.qual_min_share || 0.3) * 100)}% of his team's minutes. RAPM ranks only players with ${reg.rapm_min}+ on-court possessions.`,
        groups: reg.groups,
        filters: ['team', 'conf', 'pos', 'role', 'exp', 'min'],
        expLabel: 'Year in school (1 = freshman)',
        minStat: { key: 'mpg', label: 'Min minutes per game' },
        link: '/cbb-savant#player-{id}/{season}',
        stats,
        presets,
        charts: [['ts', 'usg', 'Who scores efficiently on a big load?'], ['rapm_o', 'rapm_d', 'Who helps on both ends?'], ['ast_pct', 'tov_pct', 'Who creates without giving it away?']].filter((c) => has(c[0]) && has(c[1])),
        defaults: { rank: 'value', cols: ['prtg', 'pts', 'ts', 'ast', 'reb', 'usg'].filter(has) },
      },
    },
    source: 'CBB Savant: ESPN box scores and play-by-play, opponent-adjusted by WCE, per 70 possessions, garbage time out.',
  }
  return { meta, files }
}

// ---- CFB ------------------------------------------------------------------------------
//
// CFB Savant ranks a player only within his slot (QB, RB, ... P), as NFL Savant does, through
// public/savant-cfb.js. Two page rules the Lab copies in the data:
//  - a slot with too few qualified players that season widens to its wider group (EDGE and IDL
//    to defensive linemen, CB and S to defensive backs): `pg` holds the group each row ranks in;
//  - return stats rank every player whose returns reach the bar, whatever his slot: those
//    players get a second row with position RET, carrying only the return stats.

const CFB_UNITS = { epa: 'sg3', pct1: 'pct1', pct2: 'pct2', per100: 'num2', num1: 'num1', num2: 'num2', sgn1: 'sg1', sgn2: 'sg2', wpa: 'sg2', tot: 'sg1', tot0: 'num0' }
const CFB_CLASS = { FR: 1, SO: 2, JR: 3, SR: 4, GR: 5 }

export function buildCfbLab({ publicDir }) {
  const root = path.join(publicDir, 'cfb')
  if (!existsSync(path.join(root, 'index.json.gz'))) throw new Error('public/cfb/index.json.gz is missing')
  const M = globalThis.SavantCFB
  const C = M.COL
  const idx = readJson(path.join(root, 'index.json.gz'))
  const reg = readJson(path.join(root, 'registry.json.gz'))
  const slots = reg.slots.filter((s) => reg.stats.some((x) => x.slots.includes(s)))
  const positions = [...slots, 'RET']
  const stats = [
    { key: 'sav', label: 'Savant value', group: 'Value', sub: '', unit: 'sg1', lower: false, since: String(idx.first_season), thr: 0, ctx: false, positions: slots,
      what: 'Points he added over a replacement player at his slot: (his shrunk rate − the replacement rate) × his volume.', formula: '(rate − replacement) × volume', source: 'ESPN play-by-play, valued by WCE', sample: '' },
    ...reg.stats.map((s) => ({
      key: s.key, label: s.label, group: s.group, sub: s.cgroup || '', unit: CFB_UNITS[s.unit] || s.unit, lower: !!s.lower,
      since: String(s.start), thr: s.k || 0, ctx: s.verdict === 'context', positions: s.slots,
      what: s.what || '', formula: s.formula || '', source: s.source || '', sample: s.note || '',
    })),
  ]
  const retStats = reg.stats.filter((s) => s.slots.includes('RET'))
  const seasons = idx.seasons.map((s) => s.season).sort((a, b) => b - a).map(String)
  const files = {}
  const info = {}
  for (const season of seasons) {
    const doc = readJson(path.join(root, 's', `${season}.json.gz`))
    const P = doc.players
    const inProg = doc.final === false
    const ret = M.retPool(doc, reg)
    const retRows = ret.ids
    const n0 = P.length
    const rowsOf = [...P.map((_, i) => i), ...retRows]          // source row for each Lab row
    const n = rowsOf.length
    const isRet = (r) => r >= n0
    // the group each slot ranks in this season (the page's pool(), widened or not)
    const groupOf = {}
    for (let i = 0; i < n0; i++) {
      const slot = P[i][C.slot]
      if (groupOf[slot] !== undefined) continue
      const pl = M.pool(doc, reg, i, 'pos')
      groupOf[slot] = pl.name === 'wide' ? reg.wider[slot] : slot
    }
    const v = {}
    const lo = {}
    const est = {}
    for (const st of reg.stats) {
      if (!M.tracked(st, doc.season)) continue
      const forRet = st.slots.includes('RET')
      const out = new Array(n).fill(null)
      let any = false
      for (let r = 0; r < n; r++) {
        if (forRet !== isRet(r)) continue
        const i = rowsOf[r]
        if (!forRet && !st.slots.includes(P[i][C.slot])) continue
        const x = M.val(doc, st.key, i, { adj: true, gt: false })
        if (x !== null) { out[r] = x; any = true }
      }
      if (!any) continue
      v[st.key] = out
      if (st.k && st.sample) {
        const under = []
        const e = new Array(n).fill(null)
        const poolIds = {}
        for (let r = 0; r < n; r++) {
          if (out[r] == null) continue
          const i = rowsOf[r]
          const ns = M.sample(doc, st.sample, i, false)
          if (ns !== null && ns < st.k) under.push(r)
          if (inProg) {
            const pk = forRet ? 'RET' : P[i][C.slot]
            const ids = poolIds[pk] || (poolIds[pk] = forRet ? ret.ids : M.pool(doc, reg, i, 'pos').ids)
            const l = M.likely(doc, st, i, ids, { adj: true, gt: false })
            if (l != null) e[r] = Math.round(l * 1e5) / 1e5
          }
        }
        if (under.length) lo[st.key] = under
        if (e.some((x) => x != null)) est[st.key] = e
      }
    }
    v.sav = rowsOf.map((i, r) => (isRet(r) || !M.ok(doc.value.v[i]) ? null : +doc.value.v[i]))
    const retSet = new Set(retRows)
    const teamOf = (i) => doc.teams[String(P[i][C.team])] || null
    files[`player/${season}.json.gz`] = {
      schema: LAB_SCHEMA, sport: 'cfb', entity: 'player', season, through: doc.through || null, in_progress: inProg,
      id: rowsOf.map((i) => String(P[i][C.id])),
      name: rowsOf.map((i) => P[i][C.name]),
      team: rowsOf.map((i) => (teamOf(i) ? teamOf(i)[0] : 'Non-FBS')),
      conf: rowsOf.map((i) => (teamOf(i) ? teamOf(i)[2] : '')),
      pos: rowsOf.map((i, r) => (isRet(r) ? 'RET' : P[i][C.slot])),
      pg: rowsOf.map((i, r) => (isRet(r) ? 'RET' : groupOf[P[i][C.slot]])),
      hk: rowsOf.map((i) => (P[i][C.head] ? String(P[i][C.id]) : null)), // the card's photo flag (ESPN id)
      poolDefs: Object.fromEntries(Object.entries(reg.wider_name).filter(([g]) => Object.values(groupOf).includes(g)).map(([g]) => [g, Object.keys(reg.wider).filter((s) => reg.wider[s] === g)])),
      age: rowsOf.map(() => null),
      exp: rowsOf.map((i) => CFB_CLASS[String(P[i][C.cls]).toUpperCase()] || null),
      q: rowsOf.map((i, r) => (isRet(r) ? (retSet.has(i) ? 1 : 0) : P[i][C.qual] ? 1 : 0)),
      gp: rowsOf.map((i) => num(P[i][C.gp])),
      min: rowsOf.map(() => null),
      v,
      lo,
      est,
    }
    info[season] = { rows: n, qualified: P.filter((r) => r[C.qual]).length, in_progress: inProg }
  }
  const has = new Set(stats.map((s) => s.key))
  const hl = (slot) => {
    const h = reg.headline || {}, pfx = { EDGE: 'dl', IDL: 'dl', LB: 'lb' }[slot]
    const keys = slot === 'CB' || slot === 'S' ? h.DB : pfx ? (h.D || []).map((k) => k.replace('{p}', pfx)) : h[slot]
    return (keys || []).filter((k) => has.has(k))
  }
  const byPos = {}
  for (const pos of positions) {
    const cols = hl(pos)
    const own = stats.filter((s) => s.positions.includes(pos) && !s.ctx).map((s) => s.key)
    const c = cols.length ? cols : own.slice(0, 5)
    byPos[pos] = { rank: pos === 'RET' ? c[0] : 'sav', cols: pos === 'RET' ? c.slice(1, 6) : c.slice(0, 6), chart: c.length > 1 ? [c[0], c[1], ''] : null }
  }
  const posNoun = { ...reg.slot_name, RET: 'returners' }
  const presets = [
    { name: 'Best QBs', pos: 'QB', rank: 'sav', cols: byPos.QB.cols },
    { name: 'Best running backs', pos: 'RB', rank: 'sav', cols: byPos.RB.cols },
    { name: 'Best receivers', pos: 'WR', rank: 'sav', cols: byPos.WR.cols },
    { name: 'Edge rushers', pos: 'EDGE', rank: 'sav', cols: byPos.EDGE.cols },
    { name: 'Corners', pos: 'CB', rank: 'sav', cols: byPos.CB.cols },
    { name: 'Return men', pos: 'RET', rank: byPos.RET.rank, cols: byPos.RET.cols },
  ].filter((p) => byPos[p.pos] && has.has(p.rank))
  const meta = {
    schema: LAB_SCHEMA,
    sport: 'cfb',
    name: 'College football',
    product: 'CFB Savant',
    page: '/cfb-savant',
    generated: idx.generated || null,
    through: (idx.seasons.find((s) => s.season === idx.current) || {}).through || null,
    entities: {
      player: {
        label: 'Players',
        noun: 'player',
        sizeLabel: 'Games played',
        seasons,
        info,
        open: String(idx.default_season || seasons[0]),
        windows: [],
        windowLabels: {},
        positions,
        posLabels: Object.fromEntries(positions.map((p) => [p, p === 'RET' ? 'Returners' : p])),
        posNoun,
        posRequired: true,
        bases: [['pos', 'His position'], ['cohort', 'Your filters']],
        pool: 'qualified FBS players at his position',
        qualify: 'Qualified: ' + Object.entries(reg.qual).map(([s, q]) => `${s} ${q[1]}+ ${q[0]}`).join(', ') + ' (scaled to the season so far). A thin position widens to its wider group, as on the cards.',
        groups: reg.groups,
        filters: ['team', 'conf', 'pos', 'exp'],
        expLabel: 'Year in school (1 = freshman)',
        link: '/cfb-savant#player-{id}/{season}',
        stats,
        presets,
        charts: [],
        byPos,
        defaults: { pos: 'QB', rank: 'sav', cols: byPos.QB.cols },
      },
    },
    source: 'CFB Savant: ESPN play-by-play, FBS-vs-FBS games only, opponent-adjusted by WCE, garbage time out.',
  }
  return { meta, files }
}

// ---- International ------------------------------------------------------------------------
//
// International Savant: one entity per competition (EuroLeague, EuroCup, ABA League, Next Gen U18), each
// season its own pool. Values are the card's default: schedule-adjusted where the stat has an
// adjustment, garbage time out, per-possession stats per 75. Percentiles follow the page's
// own rule (Python's round, half to even, not held to 1..99: `rule: 'rhe'`). A thin position
// widens to every qualified player, and a player with no position ranks against everyone.

const INTL_UNITS = { per: 'per75', pct1: 'pct1', num1: 'num1', num2: 'num2', sgn1: 'snum' }

export function buildIntlLab({ publicDir }) {
  const root = path.join(publicDir, 'intl')
  if (!existsSync(path.join(root, 'index.json.gz'))) throw new Error('public/intl/index.json.gz is missing')
  const idx = readJson(path.join(root, 'index.json.gz'))
  const reg = readJson(path.join(root, 'registry.json.gz'))
  const files = {}
  const entities = {}
  for (const L of idx.leagues.filter((l) => l.publish)) {
    const every = reg.stats.map((s) => ({
      key: s.key, label: s.key === 'pir' && L.pir_label ? L.pir_label : s.label, group: s.group, sub: '', unit: INTL_UNITS[s.unit] || s.unit, lower: !!s.lower,
      since: s.family === 'box' ? L.box_from : L.pbp_from || L.box_from, thr: 0, ctx: s.kind === 'context',
      what: s.what || '', formula: s.formula || '', source: s.source || '', sample: s.sample || '',
    }))
    const seasons = L.seasons.map((s) => s.season).filter((s) => existsSync(path.join(root, L.key, s, 'players.json.gz'))).sort().reverse()
    const info = {}
    for (const season of seasons) {
      const doc = readJson(path.join(root, L.key, season, 'players.json.gz'))
      const P = doc.players
      const n = P.length
      const widened = ((doc.pools || {}).pos || {}).widened || {}
      const v = {}
      const lo = {}
      const est = {}
      const pc = { pos: {}, league: {} }
      reg.stats.forEach((st) => {
        const j = doc.stats.indexOf(st.key)
        if (j < 0 || !doc.tracked[st.key]) return
        const out = new Array(n).fill(null)
        const e = new Array(n).fill(null)
        const under = []
        const k = doc.settle ? (doc.settle[st.settle] ?? doc.settle[st.key] ?? null) : null
        let any = false
        P.forEach((p, i) => {
          const x = p.adj[j] ?? p.raw[j]
          const ns = p.n[j]
          if (x == null || ns === 0) return
          out[i] = x
          any = true
          if (k != null && ns != null && ns < k) { under.push(i); if (p.likely[j] != null) e[i] = p.likely[j] }
        })
        if (!any) return
        v[st.key] = out
        if (under.length) lo[st.key] = under
        if (e.some((x) => x != null)) est[st.key] = e
        // the page reads its stored percentiles for these two pools; the pipeline ranked full
        // precision values, the file keeps 6 decimals, so recomputing can split a near-tie
        pc.pos[st.key] = P.map((p, i) => (out[i] == null ? null : (p.pc[p.pos ? 'pos' : 'all'] || [])[j] ?? null))
        pc.league[st.key] = P.map((p, i) => (out[i] == null ? null : (p.pc.all || [])[j] ?? null))
      })
      const inProg = season === L.seasons.map((s) => s.season).sort().reverse()[0] && !(L.seasons.find((s) => s.season === season) || {}).final
      files[`${L.key}/${season}.json.gz`] = {
        schema: LAB_SCHEMA, sport: 'intl', entity: L.key, season, through: (L.seasons.find((s) => s.season === season) || {}).through || null, in_progress: !!inProg,
        rule: 'rhe',
        pc,
        id: P.map((p) => String(p.id)),
        name: P.map((p) => p.name),
        team: P.map((p) => p.team || ''),
        conf: P.map((p) => p.nat_name || ''),
        pos: P.map((p) => p.pos || ''),
        pg: P.map((p) => (!p.pos || Object.prototype.hasOwnProperty.call(widened, p.pos) ? '*' : p.pos)),
        poolDefs: { '*': ['*'] },
        img: L.minors ? undefined : P.map((p) => (typeof p.img === 'string' && /^https:\/\//.test(p.img) ? p.img : null)),
        age: P.map((p) => (p.age == null ? null : Math.round(p.age * 10) / 10)),
        exp: P.map(() => null),
        q: P.map((p) => (p.q ? 1 : 0)),
        gp: P.map((p) => num(p.gp)),
        min: P.map((p) => num(p.min)),
        v: { ...v, mpg: P.map((p) => (p.gp ? Math.round((p.min / p.gp) * 10) / 10 : null)) },
        lo,
        est,
      }
      info[season] = { rows: n, qualified: P.filter((p) => p.q).length, in_progress: !!inProg }
    }
    // a stat this league has in no season (the ABA League's shot locations) is not offered for it
    const held = new Set(Object.keys(files).filter((f) => f.startsWith(`${L.key}/`)).flatMap((f) => Object.keys(files[f].v)))
    const stats = every.filter((s) => held.has(s.key))
    const has = (k) => stats.some((s) => s.key === k)
    entities[L.key] = {
      label: L.name,
      noun: 'player',
      sizeLabel: 'Minutes played',
      seasons,
      info,
      open: seasons[0],
      windows: [],
      windowLabels: {},
      positions: ['Guard', 'Wing', 'Big'],
      bases: [['pos', 'His position'], ['league', `All of the ${L.short || L.name}`], ['cohort', 'Your filters']],
      pool: `qualified ${L.name} players`,
      qualify: `Each season of ${L.name} is its own pool, as on International Savant; a thin position widens to every qualified player.`,
      groups: reg.groups,
      filters: ['team', 'conf', 'pos', 'age', 'min'],
      confLabel: 'Country',
      minStat: { key: 'mpg', label: 'Min minutes per game' },
      link: `/international-savant?league=${L.key}&season={season}&p={id}`,
      stats,
      presets: [
        { name: 'Best players', rank: 'bi', cols: ['pts', 'ts', 'ast', 'reb', 'usg'] },
        { name: 'Most impact (RAPM)', rank: 'rapm', cols: ['rapm_o', 'rapm_d', 'onoff', 'bi'] },
        { name: 'Shot makers', rank: 'shotmk', cols: ['ts', 'rim_fg', 'fg3', 'ft'] },
        { name: 'Playmakers', rank: 'ast_pct', cols: ['ast', 'ast_to', 'tov_pct', 'usg'] },
        { name: 'Rim protectors', rank: 'blk_pct', cols: ['drb_pct', 'stl_pct', 'pf'], pos: 'Big' },
        { name: 'Young players', rank: 'bi', cols: ['pts', 'ts', 'usg', 'ast'], ageMax: 22 },
      ].filter((p) => has(p.rank)).map((p) => ({ ...p, cols: p.cols.filter(has) })),
      charts: [['ts', 'usg', 'Who scores efficiently on a big load?'], ['rapm_o', 'rapm_d', 'Who helps on both ends?'], ['ast_pct', 'tov_pct', 'Who creates without giving it away?']].filter((c) => has(c[0]) && has(c[1])),
      defaults: { rank: 'bi', cols: ['pts', 'ts', 'ast', 'reb', 'usg', 'pir'].filter(has) },
    }
  }
  const meta = {
    schema: LAB_SCHEMA,
    sport: 'intl',
    name: 'International basketball',
    product: 'International Savant',
    page: '/international-savant',
    generated: idx.built || null,
    through: idx.through || null,
    entities,
    source: idx.credit || 'EuroLeague public data, derived by WCE.',
  }
  return { meta, files }
}

// ---- Coaches (NBA Coaching Savant, CBB Coaching Savant) ------------------------------------
//
// Both coaching products publish one file per coach with every coach-team-season: values
// as [value, sample] and the season's percentiles, already worked out among that season's
// head coaches (ranked) or, early in a season, among those with enough games so far
// (live_pct). The Lab uses those stored percentiles for the league pool, as the cards do
// (seasonPct() in the page source), and ranks "Your filters" itself with the same rule.

const COACH_UNITS = { pct1: 'pct1', sgn1: 'snum', sgn2: 'sg2', num1: 'num1', num2: 'num2', num0: 'num0' }

function buildCoachEntity({ dir, ext, link, who, product, teamName }) {
  const idx = readJson(path.join(dir, `index.json${ext}`))
  const stats = idx.stats.map((s) => ({
    key: s.key, label: s.label, group: (idx.group_labels && idx.group_labels[s.group]) || s.group, sub: s.sub || '', unit: COACH_UNITS[s.unit] || s.unit, lower: !!s.lower,
    since: s.first || '', thr: s.thr || 0, ctx: s.kind === 'much',
    what: s.what || '', formula: s.formula || '', source: s.source || '', sample: s.sample || '',
  }))
  const rows = {}
  for (const c of idx.coaches) {
    const f = path.join(dir, 'c', `${c.id}.json${ext}`)
    if (!existsSync(f)) continue
    const doc = readJson(f)
    const born = doc.bio && doc.bio.born ? Date.parse(doc.bio.born) : null
    let before = 0
    for (const s of (doc.seasons || []).slice().sort((a, b) => (a.season < b.season ? -1 : 1))) {
      if (!s.values) { before++; continue }
      // the page's seasonPct(): live percentiles while a season is young, if he has any yet
      const live = !s.ranked && s.live_pct && Object.keys(s.live_pct).length > 0
      const pc = live ? s.live_pct : s.ranked ? s.pct || {} : {}
      const yr = parseInt(s.season, 10)
      ;(rows[s.season] || (rows[s.season] = [])).push({
        id: doc.id, name: doc.name, team: teamName ? teamName(s.team) : s.team, g: s.g, w: s.w, l: s.l,
        q: s.ranked || !!live, live: !!live, in_progress: !!s.in_progress, values: s.values, pc,
        age: born ? Math.round(((Date.UTC(yr, 10, 1) - born) / 31557600000) * 10) / 10 : null, exp: before + 1,
      })
      before++
    }
  }
  const seasons = Object.keys(rows).sort().reverse()
  const files = {}
  const info = {}
  for (const season of seasons) {
    const R = rows[season].sort((a, b) => b.g - a.g || a.name.localeCompare(b.name))
    const n = R.length
    const v = {}, lo = {}, xp = {}, pc = { league: {} }
    for (const st of stats) {
      const out = R.map((r) => (r.values[st.key] && !miss(r.values[st.key][0]) ? +r.values[st.key][0] : null))
      if (!out.some((x) => x != null)) continue
      v[st.key] = out
      pc.league[st.key] = R.map((r, i) => (out[i] == null ? null : r.pc[st.key] ?? null))
      // under the stat's settle sample a coach is not ranked on it (a quarter of it early in a
      // season), as season_percentiles() in the coaching pipeline: out of the pool, hatched
      const under = []
      R.forEach((r, i) => {
        const s = r.values[st.key]
        const need = r.live ? Math.max(1, Math.floor(st.thr / 4)) : st.thr
        if (out[i] != null && (s[1] == null || s[1] < need)) under.push(i)
      })
      if (under.length) { lo[st.key] = under; xp[st.key] = under }
    }
    v.g = R.map((r) => r.g)
    files[`coach/${season}.json.gz`] = {
      schema: LAB_SCHEMA, entity: 'coach', season, through: null, in_progress: R.some((r) => r.in_progress),
      id: R.map((r) => r.id), name: R.map((r) => r.name), team: R.map((r) => r.team), pos: R.map(() => ''),
      age: R.map((r) => r.age), exp: R.map((r) => r.exp), q: R.map((r) => (r.q ? 1 : 0)), gp: R.map((r) => r.g), min: R.map((r) => r.g),
      rec: R.map((r) => `${r.w}-${r.l}`), rule: 'rhe99', v, lo, xp, pc,
    }
    info[season] = { rows: n, qualified: R.filter((r) => r.q).length, in_progress: files[`coach/${season}.json.gz`].in_progress }
  }
  const has = (k) => stats.some((s) => s.key === k)
  const firstHas = (...ks) => ks.filter(has)
  const entity = {
    label: 'Coaches',
    noun: 'coach',
    sizeLabel: 'Games coached',
    seasons,
    info,
    open: seasons.find((s) => info[s].qualified >= 10) || seasons[0],
    windows: [],
    windowLabels: {},
    bases: [['league', `${who} that season`], ['cohort', 'Your filters']],
    pool: `${who} that season`,
    product,
    source: 'listed under each stat (pick a stat to see it).',
    qualify: `Ranked: ${idx.meta.rules.min_season_games}+ games with the team that season${idx.meta.rules.min_live_games ? ` (${idx.meta.rules.min_live_games}+ early in a season)` : ' (a season in progress is ranked the way the cards rank it)'}. Grey bars are tendencies (how much, not how good).`,
    groups: idx.groups.map((g) => (idx.group_labels && idx.group_labels[g]) || g),
    filters: ['team', 'age', 'exp', 'min'],
    expLabel: 'Season as a head coach (1 = first)',
    minStat: { key: 'g', label: 'Min games' },
    link,
    stats,
    presets: [
      { name: 'Best coaches', rank: firstHas('w_talent', 'w_roster')[0] || 'winpct', cols: firstHas('winpct', 'net', 'w_market', 'w_resources', 'w_spread', 'clutch_net') },
      { name: 'Best in close games', rank: 'close_pct', cols: firstHas('clutch_net', 'ato', 'halftime', 'run_stop') },
      { name: 'Out of timeouts', rank: 'ato', cols: firstHas('ato_vs', 'ato_late', 'to_g', 'run_stop') },
      { name: 'Deepest rotations', rank: 'depth10', cols: firstHas('starters_min', 'top5share', 'top7share', 'stability') },
      { name: 'Fastest teams', rank: 'pace', cols: firstHas('early', 'trans', 'fg3r', 'rim') },
      { name: 'Player development', rank: firstHas('aging', 'fresh_rise', 'transfer_rise')[0] || 'winpct', cols: firstHas('aging_young', 'youth_share', 'rookie_share', 'fresh_share') },
    ].filter((p) => has(p.rank)).map((p) => ({ ...p, cols: p.cols.filter((k) => k !== p.rank).slice(0, 5) })),
    charts: [['ortg', 'drtg', 'Whose teams score, and whose stop people?'], [firstHas('w_talent', 'w_roster')[0], 'winpct', 'Who wins more than his roster says?'], ['pace', 'fg3r', 'Who plays fast, and who shoots threes?']].filter((c) => has(c[0]) && has(c[1])),
    defaults: { rank: 'winpct', cols: firstHas('net', 'w_talent', 'w_roster', 'w_market', 'close_pct', 'ato', 'depth10').slice(0, 6) },
  }
  return { entity, files }
}

export function buildNbaCoaches({ publicDir }) {
  return buildCoachEntity({ dir: path.join(publicDir, 'bcs'), ext: '', who: 'NBA head coaches', product: 'NBA Coaching Savant', link: '/nba-coaching-savant#c={id}' })
}
export function buildCbbCoaches({ publicDir }) {
  const search = readJson(path.join(publicDir, 'cbb', 'search.json.gz'))
  const school = Object.fromEntries(search.teams.map((x) => [String(x[0]), x[1]]))
  return buildCoachEntity({ dir: path.join(publicDir, 'cbcs'), ext: '.gz', who: 'D1 head coaches', product: 'CBB Coaching Savant', link: '/cbb-coaching-savant#c={id}', teamName: (t) => school[String(t)] || String(t) })
}

// ---- NFL Coaching Savant ---------------------------------------------------------------
//
// Two entities, both from the connector files savant-api-coaching.mjs writes from the page's
// data (dist/savant-api/coaching/v1), with the page's own stored percentiles:
//   coach   head coaches' careers since 1999, against the head coaches with 3+ seasons
//           (fourth-down stats: 48+ games in the model's seasons). A coach under the line
//           is listed with his record and has no percentile, as on the page.
//   caller  play-callers' unit seasons from 2018: one row per team, side and caller, ranked
//           against that season's units on the same side with enough snaps.
const NFL_COACH_UNITS = { pct1: 'pct1', num0: 'num0', num1: 'f1', num2: 'f2', sgn1: 'fs1', sgn2: 'us2', sgn3: 'fs3', sec: 'sec' }
const nflCoachStat = (m, extra) => ({
  key: m.key, label: m.label, group: m.group, sub: '', unit: NFL_COACH_UNITS[m.unit] || m.unit, lower: !!m.lowerIsBetter,
  since: m.since ? String(m.since) : '', thr: 0, what: m.what || '', formula: '', source: '', sample: '', ...extra,
})

export function buildNflCoaches({ dist }) {
  const dir = path.join(dist, 'savant-api', 'coaching', 'v1')
  const meta = readJson(path.join(dir, 'meta.json'))
  const people = readJson(path.join(dir, 'profiles', 'all.json.gz')).people
  const stats = meta.metrics.map((m) => nflCoachStat(m, { ctx: m.group === 'Style', source: meta.source }))
  // a coach the page does not rank still shows his record (the profile's own fields)
  const plain = { winpct: 'winpct', waa: 'waa', pw: 'pw' }
  const R = Object.values(people).filter((x) => x.hc).map((x) => ({ name: x.name, hc: x.hc }))
    .sort((a, b) => (b.hc.w + b.hc.l + b.hc.t) - (a.hc.w + a.hc.l + a.hc.t) || a.name.localeCompare(b.name))
  const v = {}, xp = {}, pc = { league: {} }
  for (const st of stats) {
    const out = R.map((r) => {
      const m = r.hc.m[st.key]
      if (m && !miss(m[0])) return +m[0]
      if (!r.hc.qualified && plain[st.key] && !miss(r.hc[plain[st.key]])) return +r.hc[plain[st.key]]
      return null
    })
    if (!out.some((x) => x != null)) continue
    v[st.key] = out
    pc.league[st.key] = R.map((r) => (r.hc.m[st.key] ? r.hc.m[st.key][1] ?? null : null))
    // a value with no stored percentile is outside the stat's pool (not ranked, as on the page)
    const out2 = R.map((r, i) => i).filter((i) => out[i] != null && pc.league[st.key][i] == null)
    if (out2.length) xp[st.key] = out2
  }
  const g = R.map((r) => r.hc.w + r.hc.l + r.hc.t)
  v.g = g
  const file = {
    schema: LAB_SCHEMA, sport: 'nfl', entity: 'coach', season: 'career', through: meta.through || null, in_progress: false,
    id: R.map((r) => r.name), name: R.map((r) => r.name), team: R.map((r) => r.hc.teams.join('/')), pos: R.map(() => ''),
    age: R.map(() => null), exp: R.map((r) => r.hc.seasons), q: R.map((r) => (r.hc.qualified ? 1 : 0)), gp: g, min: g,
    rec: R.map((r) => `${r.hc.w}-${r.hc.l}${r.hc.t ? '-' + r.hc.t : ''}`), v, xp, pc,
  }
  const has = (k) => stats.some((s) => s.key === k)
  const firstHas = (...ks) => ks.filter(has)
  const entity = {
    label: 'Head coaches',
    noun: 'coach',
    product: meta.name,
    source: meta.source + '.',
    sizeLabel: 'Games coached',
    seasons: ['career'],
    seasonLabels: { career: `Career, ${meta.firstSeason} on` },
    poolWhen: false,
    seasonWord: 'Span',
    noRange: true,
    chartTypes: ['scatter', 'bars', 'swarm'],
    info: { career: { rows: R.length, qualified: R.filter((r) => r.hc.qualified).length, in_progress: false } },
    open: 'career',
    windows: [],
    windowLabels: {},
    bases: [['league', `Head coaches with ${meta.rules.minSeasons}+ seasons`], ['cohort', 'Your filters']],
    pool: `head coaches with ${meta.rules.minSeasons}+ seasons since ${meta.firstSeason}`,
    qualify: `Ranked: ${meta.rules.minSeasons}+ seasons as a head coach since ${meta.firstSeason}; fourth-down stats need ${meta.rules.d4MinGames}+ games from ${meta.rules.d4From}. Coaches under the line show their record, unranked. Grey bars are tendencies (how much, not how good).`,
    groups: meta.groups,
    filters: ['exp', 'min'],
    expLabel: 'Seasons as a head coach',
    minStat: { key: 'g', label: 'Min games' },
    link: '/nfl-coaching-savant#c={id}',
    stats,
    presets: [
      { name: 'Best coaches', rank: 'waa', cols: firstHas('winpct', 'porate', 'pw', 'mov_oe', 'off_epa', 'def_epa') },
      { name: 'Best offences', rank: 'off_epa', cols: firstHas('winpct', 'pass_rate', 'proe', 'early_pass', 'sec_play') },
      { name: 'Best defences', rank: 'def_epa', cols: firstHas('winpct', 'waa', 'st_epa') },
      { name: 'Fourth-down aggression', rank: 'go_oe', cols: firstHas('go_rate', 'd4_follow', 'd4_follow_p', 'd4_lost_g', 'd4_rash') },
      { name: 'Pass-happy', rank: 'proe', cols: firstHas('pass_rate', 'early_pass', 'shotgun', 'nohuddle', 'sec_play') },
    ].filter((p) => has(p.rank)).map((p) => ({ ...p, cols: p.cols.filter((k) => k !== p.rank).slice(0, 5) })),
    charts: [['off_epa', 'def_epa', 'Whose offences score, and whose defences stop people?'], ['proe', 'go_oe', 'Who throws more, and who goes for it?'], ['waa', 'winpct', 'Who beats the market?']].filter((c) => has(c[0]) && has(c[1])),
    defaults: { rank: 'winpct', cols: firstHas('waa', 'porate', 'pw', 'off_epa', 'def_epa', 'proe') },
  }
  return { entity, files: { 'coach/career.json.gz': file } }
}

export function buildNflCallers({ dist }) {
  const dir = path.join(dist, 'savant-api', 'coaching', 'v1')
  const meta = readJson(path.join(dir, 'meta.json'))
  const oKeys = new Set(meta.unitMetrics.O.map((m) => m.key))
  // a defensive stat that shares a key with an offensive one (pass_epa, success...) is its own
  // stat here: it means the other thing and runs the other way
  const dKey = (k) => (oKeys.has(k) ? 'd_' + k : k)
  const stats = [
    ...meta.unitMetrics.O.map((m) => ({ ...nflCoachStat(m, { ctx: !!m.style, positions: ['OFF'] }), group: 'Offence: ' + m.group })),
    ...meta.unitMetrics.D.map((m) => ({ ...nflCoachStat(m, { ctx: !!m.style, positions: ['DEF'] }), key: dKey(m.key), group: 'Defence: ' + m.group })),
  ]
  const srcKey = (st) => (st.positions[0] === 'DEF' && st.key.startsWith('d_') && oKeys.has(st.key.slice(2)) ? st.key.slice(2) : st.key)
  const seasons = meta.rules.unitSeasons.map(String).sort().reverse()
  const files = {}, info = {}
  const seen = {}
  const all = {}
  for (const s of seasons.slice().reverse()) {
    const f = path.join(dir, 'units', `${s}.json.gz`)
    if (!existsSync(f)) continue
    const doc = readJson(f)
    const U = Object.values(doc.units).sort((a, b) => (a.side < b.side ? -1 : a.side > b.side ? 1 : b.plays - a.plays))
    // season number as a play-caller on that side, counted from the first unit season
    const exp = U.map((u) => {
      const k = u.caller + '|' + u.side
      if (!seen[k] || seen[k].last !== s) seen[k] = { n: (seen[k] ? seen[k].n : 0) + 1, last: s }
      return seen[k].n
    })
    const v = {}, pc = { pos: {} }
    for (const st of stats) {
      const sk = srcKey(st), side = st.positions[0] === 'DEF' ? 'D' : 'O'
      const out = U.map((u) => (u.side === side && u.m[sk] && !miss(u.m[sk][0]) ? +u.m[sk][0] : null))
      if (!out.some((x) => x != null)) continue
      v[st.key] = out
      pc.pos[st.key] = U.map((u, i) => (out[i] == null ? null : u.m[sk][1] ?? null))
    }
    v.plays = U.map((u) => u.plays)
    all[s] = {
      schema: LAB_SCHEMA, sport: 'nfl', entity: 'caller', season: s, through: doc.week ? `Week ${doc.week}` : null, in_progress: doc.week != null,
      id: U.map((u) => u.caller), name: U.map((u) => u.caller + (u.sure ? '' : ' (?)')), team: U.map((u) => u.team), pos: U.map((u) => (u.side === 'D' ? 'DEF' : 'OFF')),
      age: U.map(() => null), exp, q: U.map((u) => (u.small ? 0 : 1)), gp: U.map((u) => u.games), min: U.map((u) => u.plays), v, pc,
    }
    info[s] = { rows: U.length, qualified: U.filter((u) => !u.small).length, in_progress: doc.week != null }
  }
  for (const s of seasons) if (all[s]) files[`caller/${s}.json.gz`] = all[s]
  const live = seasons.filter((s) => all[s])
  const has = (k) => stats.some((x) => x.key === k)
  const pick = (...ks) => ks.filter(has)
  const byPos = {
    OFF: { rank: 'off_epa', cols: pick('pass_epa', 'run_epa', 'success', 'explosive', 'proe', 'motion'), chart: ['pass_epa', 'run_epa', 'Who can throw it, and who can run it?'] },
    DEF: { rank: 'def_epa', cols: pick('d_pass_epa', 'd_run_epa', 'd_success', 'pressure', 'blitz', 'man'), chart: ['d_pass_epa', 'd_run_epa', 'Who stops the pass, and who stops the run?'] },
  }
  const entity = {
    label: 'Play-callers',
    noun: 'play-caller',
    product: meta.name,
    source: meta.source + '.',
    sizeLabel: 'Snaps',
    seasons: live,
    info,
    open: info[live[0]].in_progress && info[live[0]].qualified < 20 && live[1] ? live[1] : live[0],
    windows: [],
    windowLabels: {},
    positions: ['OFF', 'DEF'],
    posLabels: { OFF: 'Offence', DEF: 'Defence' },
    posNoun: { OFF: 'offensive play-callers', DEF: 'defensive play-callers' },
    posWord: 'Side',
    posRequired: true,
    bases: [['pos', 'That season, same side'], ['cohort', 'Your filters']],
    pool: "that season's play-callers on the same side",
    qualify: 'Ranked: units with enough snaps to rank, against the same season and side. A name marked (?) is a play-caller the record does not confirm. Grey bars are tendencies (how much, not how good).',
    groups: [...meta.unitGroups.O.map((g) => 'Offence: ' + g), ...meta.unitGroups.D.map((g) => 'Defence: ' + g)],
    filters: ['team', 'pos', 'exp', 'min'],
    expLabel: 'Season calling plays on that side, from 2018 (1 = first)',
    minStat: { key: 'plays', label: 'Min snaps' },
    link: '/nfl-coaching-savant#c={id}',
    stats,
    presets: [
      { name: 'Best offences', pos: 'OFF', rank: 'off_epa', cols: byPos.OFF.cols },
      { name: 'Pass-happy', pos: 'OFF', rank: 'proe', cols: pick('pass_rate', 'early_proe', 'sec_play', 'nohuddle', 'off_epa') },
      { name: 'Motion and play-action', pos: 'OFF', rank: 'motion', cols: pick('pa', 'rpo', 'screen', 'pass_epa', 'off_epa') },
      { name: 'Best defences', pos: 'DEF', rank: 'def_epa', cols: byPos.DEF.cols },
      { name: 'Blitz-heavy', pos: 'DEF', rank: 'blitz', cols: pick('pressure', 'rush5', 'c0', 'man', 'def_epa') },
      { name: 'Man coverage', pos: 'DEF', rank: 'man', cols: pick('c1', 'c0', 'two_high', 'd_pass_epa', 'def_epa') },
    ].filter((p) => has(p.rank)),
    charts: [],
    byPos,
    defaults: { pos: 'OFF', rank: 'off_epa', cols: byPos.OFF.cols },
  }
  return { entity, files }
}

// ---- NBA GM Savant ------------------------------------------------------------------------
//
// One row per spell in charge of a team (public/gms/g/<file>.json.gz), every spell since
// 1979-80 in one pool. The page ranks GM Value Added, the title blend and expected titles
// added against the ranked spells (anyone in charge for a game or a move) with its own rule, the
// share of the pool strictly below over n - 1, 0 to 100 (`rule: 'below'`); those are stored
// and passed through. Every other number on the card is ranked here the same way against the
// same spells. A spell with neither is not ranked, as on the page.
const GM_STATS = [
  ['gva', 'GM Value Added', 'GM Value Added', 'gsgn', 'Savant points added against an average GM in his seat: what his teams produced (luck-adjusted), plus what he left minus what he inherited. 5% a year discount; projected while still in office.', (s) => s.gm_value_added && s.gm_value_added['0.05'], 'pct_all'],
  ['per_season', 'Per season', 'GM Value Added', 'gsgn', 'GM Value Added divided by his seasons in charge.', (s) => s.gm_value_added_per_season],
  ['produced', 'Produced', 'GM Value Added', 'gsgn', "The team's luck-adjusted margin while he ran it, above an average team.", (s) => s.produced_margin_adj],
  ['left', 'Left behind', 'GM Value Added', 'gnum', 'What the roster and picks he left were worth over the next ten seasons (projected while still in office).', (s) => s.left && s.left['0.05']],
  ['inherited', 'Inherited', 'GM Value Added', 'gnum', 'What the roster and picks he took over were worth over the next ten seasons.', (s) => s.inherited && s.inherited['0.05']],
  ['player_line', 'Player-value line', 'GM Value Added', 'gsgn', 'GM Value Added with production counted as Savant player value instead of team margin.', (s) => s.gm_value_added_player && s.gm_value_added_player['0.05']],
  ['at_time', 'At the time', 'GM Value Added', 'gsgn', 'GM Value Added with only what was known on each day: inherited and left valued as projected then. Not shown for a GM still in office (it is his headline).', (s) => (s.active ? null : s.gm_value_added_at_time && s.gm_value_added_at_time['0.05'])],
  ['blended', 'Blended', 'Titles', 'gsgn', 'GM Value Added and expected titles added on one scale (one title is worth a fixed number of points).', (s) => s.blended, 'pct_blended'],
  ['titles_added', 'Expected titles added', 'Titles', 'us2', 'Title chances added above an average GM, plus titles left minus titles inherited.', (s) => s.titles_added, 'pct_titles'],
  ['titles_produced', 'Title chances while he ran it', 'Titles', 'us2', 'Title chances above an average team while he was in charge.', (s) => s.titles_produced_above_average],
  ['titles_won', 'Titles won', 'Titles', 'num2', 'Titles won, his share of each title season.', (s) => s.titles_won],
  ['titles_expected', 'Expected titles', 'Titles', 'num2', 'The titles the model expected from the same seasons.', (s) => s.titles_expected],
  ['playoff_luck', 'Playoff luck', 'Titles', 'us2', 'Titles won minus expected titles.', (s) => s.playoff_luck],
  ['drafting', 'Drafting', 'Decisions', 'gsgn', 'Value of his picks against what their slots usually produce, as they turned out.', (s) => s.detail && s.detail.drafting ? s.detail.drafting.over_slot : null],
  ['second_round', 'Second-round finds', 'Decisions', 'gsgn', 'Value found after pick 30.', (s) => s.detail && s.detail.drafting ? s.detail.drafting.second_round_finds : null],
  ['undrafted', 'Undrafted finds', 'Decisions', 'gsgn', 'Undrafted signings that worked.', (s) => s.detail && s.detail.undrafted_finds],
  ['trades', 'Trades, as they turned out', 'Decisions', 'gsgn', 'His trades, valued as they turned out.', (s) => s.detail && s.detail.trades ? s.detail.trades.turned_out : null],
  ['trades_at', 'Trades, at the time', 'Decisions', 'gsgn', 'His trades, valued with only what was known that day.', (s) => s.detail && s.detail.trades ? s.detail.trades.at_time : null],
  ['fa', 'Free agency', 'Decisions', 'gsgn', 'New free-agent signings, stars and role players.', (s) => s.detail && s.detail.free_agency && s.detail.free_agency.stars != null && s.detail.free_agency.role != null ? s.detail.free_agency.stars + s.detail.free_agency.role : null],
  ['role', 'Role players', 'Decisions', 'gsgn', 'Two-ways, 10-days, Exhibit 10s and second-rounders.', (s) => s.detail && s.detail.role_players],
  ['development', 'Development', 'Decisions', 'gsgn', 'Players beating their projection after he got them; shared with the coach.', (s) => s.detail && s.detail.development ? s.detail.development.value_over_projection : null],
  ['holding', 'Holding young players', 'Decisions', 'gsgn', 'Windows he kept a young player through, against an average GM. Not added to GM Value Added.', (s) => s.detail && s.detail.holding ? s.detail.holding.turned_out : null],
  ['coach_hiring', 'Coach hiring and firing', 'Decisions', 'gsgn', 'His coaching hires and firings, scored from 2002-03.', (s) => s.detail && s.detail.coach_hiring],
  ['re_signing', 'Re-signing and extensions', 'Decisions', 'gsgn', 'The value of players kept. Its own scale; may reflect the stars he had.', (s) => s.detail && s.detail.re_signing],
  ['decisions_season', 'Decisions a season', 'Decisions', 'num1', 'Graded moves a season: trades, picks, signings, waivers and coach changes.', (s) => s.detail && s.detail.style ? s.detail.style.decisions_per_season : null],
  ['lottery', 'Lottery luck', 'Luck', 'gsgn', 'His own picks against their lottery odds.', (s) => s.detail && s.detail.luck ? s.detail.luck.lottery : null],
  ['games_missed', 'Games missed', 'Luck', 'gnum', "Value lost to his players' absences.", (s) => s.detail && s.detail.luck ? s.detail.luck.games_missed_value : null],
  ['grade_gap', 'Grade gap', 'Luck', 'gsgn', 'How it turned out minus how it looked at the time.', (s) => s.detail && s.detail.luck ? s.detail.luck.grade_gap : null],
  ['value_per_dollar', 'Value per dollar', 'Money', 'fs1', 'Points per $1M of payroll.', (s) => s.value_per_dollar],
  ['payroll', 'Payroll a season', 'Money', 'money', 'Payroll a season, his share.', (s) => s.payroll_per_season, null, true],
  ['tax_paid', 'Tax paid', 'Money', 'money', 'Luxury tax paid, his share.', (s) => s.tax_paid, null, true],
  ['dead_money', 'Dead money', 'Money', 'money', 'Dead money on the cap, his share.', (s) => s.dead_money, null, true],
]

export function buildNbaGms({ publicDir }) {
  const dir = path.join(publicDir, 'gms')
  const idx = readJson(path.join(dir, 'index.json.gz'))
  const rows = []
  for (const p of idx.people) {
    const g = readJson(path.join(dir, 'g', `${p.file}.json.gz`))
    for (const s of g.spells) rows.push({ file: p.file, name: g.name, s, era: s.team_era || s.team })
  }
  rows.sort((a, b) => (b.s.ranked - a.s.ranked) || ((b.s.gm_value_added || {})['0.05'] || 0) - ((a.s.gm_value_added || {})['0.05'] || 0) || a.name.localeCompare(b.name))
  const v = {}, pc = { league: {} }
  const stats = []
  for (const [key, label, group, unit, what, get, stored, ctx] of GM_STATS) {
    const out = rows.map((r) => { const x = get(r.s); return miss(x) ? null : +x })
    if (!out.some((x) => x != null)) continue
    stats.push({ key, label, group, sub: '', unit, lower: false, since: '', thr: 0, ctx: !!ctx, what, formula: '', source: 'NBA GM Savant', sample: '' })
    v[key] = out
    if (stored) pc.league[key] = rows.map((r, i) => (out[i] == null ? null : r.s[stored] ?? null))
  }
  v.seasons = rows.map((r) => r.s.seasons)
  const yr = (d) => (d ? d.slice(0, 4) : '')
  const file = {
    schema: LAB_SCHEMA, sport: 'nba', entity: 'gm', season: 'all', through: idx.meta.through || null, in_progress: false,
    id: rows.map((r) => r.file), name: rows.map((r) => r.name), team: rows.map((r) => r.era), pos: rows.map((r) => (r.s.active ? 'Active' : 'Former')),
    age: rows.map(() => null), exp: rows.map((r) => Math.round(r.s.seasons * 10) / 10), q: rows.map((r) => (r.s.ranked ? 1 : 0)),
    gp: rows.map((r) => r.s.seasons), min: rows.map((r) => r.s.n_decisions ?? null),
    rec: rows.map((r) => `${yr(r.s.start)}–${r.s.end ? yr(r.s.end) : 'now'}`), rule: 'below', v, pc,
  }
  const has = (k) => stats.some((s) => s.key === k)
  const pick = (...ks) => ks.filter(has)
  const entity = {
    label: 'GMs',
    noun: 'GM',
    product: 'NBA GM Savant',
    source: 'NBA GM Savant: every transaction since 1979-80, valued in Savant points.',
    sizeLabel: 'Decisions',
    seasons: ['all'],
    seasonLabels: { all: 'Every spell, 1979-80 on' },
    poolWhen: false,
    seasonWord: 'Span',
    noRange: true,
    chartTypes: ['scatter', 'bars', 'swarm'],
    info: { all: { rows: rows.length, qualified: rows.filter((r) => r.s.ranked).length, in_progress: false } },
    open: 'all',
    windows: [],
    windowLabels: {},
    positions: ['Active', 'Former'],
    posLabels: { Active: 'In office', Former: 'Former' },
    posNoun: { Active: 'GMs in office', Former: 'former GMs' },
    posWord: 'Status',
    bases: [['league', 'Every ranked spell'], ['cohort', 'Your filters']],
    pool: 'every ranked GM spell since 1979-80',
    qualify: 'Ranked: everyone in charge for a game or a move, on what he has done so far. Percentiles are the share of ranked spells below him (0 to 100), as on the GM cards. One row per spell with a team. Grey bars are money (how much, not how good).',
    groups: ['GM Value Added', 'Titles', 'Decisions', 'Luck', 'Money'],
    filters: ['team', 'pos', 'exp', 'min'],
    expLabel: 'Seasons in charge',
    minStat: { key: 'seasons', label: 'Min seasons' },
    link: '/nba-gm-savant#g={id}',
    stats,
    presets: [
      { name: 'Best GMs', rank: 'gva', cols: pick('per_season', 'blended', 'titles_added', 'produced', 'left') },
      { name: 'Best drafters', rank: 'drafting', cols: pick('second_round', 'undrafted', 'development', 'gva') },
      { name: 'Best traders', rank: 'trades', cols: pick('trades_at', 'fa', 'role', 'gva') },
      { name: 'Title builders', rank: 'titles_added', cols: pick('titles_produced', 'titles_won', 'titles_expected', 'playoff_luck', 'blended') },
      { name: 'Luckiest', rank: 'grade_gap', cols: pick('lottery', 'playoff_luck', 'games_missed', 'gva') },
      { name: 'Money', rank: 'value_per_dollar', cols: pick('payroll', 'tax_paid', 'dead_money', 'gva') },
    ].filter((p) => has(p.rank)).map((p) => ({ ...p, cols: p.cols.filter((k) => k !== p.rank).slice(0, 5) })),
    charts: [['inherited', 'left', 'Who left the team better than he found it?'], ['trades', 'drafting', 'Who wins trades, and who wins the draft?'], ['gva', 'titles_added', 'Points against titles']].filter((c) => has(c[0]) && has(c[1])),
    defaults: { rank: 'gva', cols: pick('per_season', 'blended', 'titles_added', 'drafting', 'trades', 'fa') },
  }
  return { entity, files: { 'gm/all.json.gz': file } }
}

// ---- NBA teams ----------------------------------------------------------------------------
//
// The Teams tab of NBA Savant (public/savant-teams.json, finished seasons from 2018-19, and
// savant-teams-current.json). The team pages rank each stat among that season's teams and draw
// the bar at 100 x (n - rank) / (n - 1), ties sharing the better rank; the Lab uses that same
// number as the percentile (`rule: 'rank'`). Context stats rank 1st = most, with no colour.
const BS_SINCE = '2025-26'
const NBA_TEAM_STATS = [
  ['Record', [['Win %', 'wpct', 'hi', 'pct3', 'Wins divided by games.'], ['Net rating', 'net', 'hi', 'sg1', 'Points scored minus allowed per 100 possessions.'], ['Luck-adj net', 'adjnet', 'hi', 'sg1', 'Net rating with opponent three-point and free-throw shooting set to league average.'], ['Pythagorean wins', 'pythw', 'hi', 'num1', 'Wins expected from points scored and allowed.'], ['Expected wins', 'xw', 'hi', 'num1', 'Wins expected from the luck-adjusted margin.'], ['Opponent shooting luck', 'luck', 'ctx', 'sg1', 'How much opponent three-point and free-throw shooting moved the margin (context: 1st = luckiest).']]],
  ['Offense', [['ORtg', 'ortg', 'hi', 'num1', 'Points per 100 possessions.'], ['True shooting', 'ts', 'hi', 'x100', 'Points per shooting possession, as a percentage.'], ['eFG%', 'efg', 'hi', 'x100', 'Field-goal percentage with threes worth 1.5.'], ['TOV%', 'tov', 'lo', 'x100', 'Turnovers per 100 plays.'], ['ORB%', 'orb', 'hi', 'x100', 'Share of its own misses it rebounds.'], ['FT rate', 'ftr', 'hi', 'x100', 'Free throws made per field-goal attempt.'], ['3P%', 'fg3', 'hi', 'x100', 'Three-point percentage.'], ['FT%', 'ft', 'hi', 'x100', 'Free-throw percentage.'], ['AST/TO', 'ast_to', 'hi', 'num2', 'Assists per turnover.'], ['3PA rate', 'fg3r', 'ctx', 'x100', 'Share of shots from three (context: 1st = most threes).'], ['Assisted share', 'astpct', 'ctx', 'x100', 'Share of made shots assisted (context).']]],
  ['Defense', [['DRtg', 'drtg', 'lo', 'num1', 'Points allowed per 100 possessions.'], ['Luck-adj DRtg', 'adjd', 'lo', 'num1', 'Defensive rating with opponent three-point and free-throw shooting set to league average.'], ['Opp eFG%', 'oefg', 'lo', 'x100', "Opponents' effective field-goal percentage."], ['Opp TOV%', 'otov', 'hi', 'x100', 'Turnovers forced per 100 opponent plays.'], ['DRB%', 'drb', 'hi', 'x100', "Share of opponents' misses it rebounds."], ['Opp FT rate', 'oftr', 'lo', 'x100', 'Opponent free throws made per field-goal attempt.'], ['Opp 3P%', 'ofg3', 'ctx', 'x100', 'Opponent three-point percentage (context: mostly luck).'], ['Opp FT%', 'oft', 'ctx', 'x100', 'Opponent free-throw percentage (context: luck).']]],
  ['Pace', [['Pace', 'pace', 'ctx', 'num1', 'Possessions per 48 minutes (context: 1st = fastest).'], ['Possessions', 'poss', 'ctx', 'gnum', 'Possessions played (context).']]],
  // The NBA's Ball Screen Actions (ball screens and handoffs), 2025-26 on: the team page's
  // Ball screens block (t.bs, written by pipeline/basketball/ball_screens.py team_block).
  // Shares are a percent of that side's screens.
  ['Ball screens', [
    ['Ball screens / 100 poss', 'bs_o_per100', 'ctx', 'num1', 'Ball screens and handoffs it ran per 100 of its possessions (context: 1st = most).', BS_SINCE],
    ['Ball-screen pts / poss', 'bs_o_ppp', 'hi', 'num2', 'Points per possession on its ball screens and handoffs.', BS_SINCE],
    ['Screens rejected', 'bs_o_rej', 'ctx', 'pct1', 'Share of its ball screens where the handler went away from the screen (context).', BS_SINCE],
    ['Re-screens', 'bs_o_rs', 'ctx', 'pct1', 'Share of its ball screens that were set a second time (context).', BS_SINCE],
    ['Screener rolls', 'bs_o_roll', 'ctx', 'pct1', 'Share of its ball screens where the screener rolled to the rim (context).', BS_SINCE],
    ['Screener pops', 'bs_o_pop', 'ctx', 'pct1', 'Share of its ball screens where the screener popped out (context).', BS_SINCE],
    ['Screener slips', 'bs_o_slip', 'ctx', 'pct1', 'Share of its ball screens where the screener slipped before contact (context).', BS_SINCE],
    ['Screener ghosts', 'bs_o_ghost', 'ctx', 'pct1', 'Share of its ball screens where the screener faked the screen and left (context).', BS_SINCE],
    ['Ball screens faced / 100 poss', 'bs_d_per100', 'ctx', 'num1', 'Ball screens and handoffs it defended per 100 opponent possessions (context: 1st = most).', BS_SINCE],
    ['Ball-screen pts / poss allowed', 'bs_d_ppp', 'lo', 'num2', 'Points per possession it allowed on ball screens and handoffs.', BS_SINCE],
    ['Over the screen', 'bs_d_over', 'ctx', 'pct1', 'Share of screens where the ball handler\'s defender went over the screen (context).', BS_SINCE],
    ['Under the screen', 'bs_d_under', 'ctx', 'pct1', 'Share of screens where the ball handler\'s defender went under the screen (context).', BS_SINCE],
    ['Switches on the ball', 'bs_d_swb', 'ctx', 'pct1', 'Share of screens where the ball handler\'s defender switched (context).', BS_SINCE],
    ['Drop coverage', 'bs_d_drop', 'ctx', 'pct1', 'Share of screens where the screener\'s defender dropped back (context).', BS_SINCE],
    ['Up to touch', 'bs_d_touch', 'ctx', 'pct1', 'Share of screens where the screener\'s defender came up to touch the screen, as the NBA tags it (context).', BS_SINCE],
    ['Show', 'bs_d_show', 'ctx', 'pct1', 'Share of screens where the screener\'s defender showed high and recovered (context).', BS_SINCE],
    ['Contain', 'bs_d_contain', 'ctx', 'pct1', 'Share of screens the NBA tags as contain coverage by the screener\'s defender (context).', BS_SINCE],
    ['Blitzes', 'bs_d_blitz', 'ctx', 'pct1', 'Share of screens where both defenders trapped the ball (context).', BS_SINCE],
    ['Switches off the screener', 'bs_d_sws', 'ctx', 'pct1', 'Share of screens where the screener\'s defender switched onto the ball (context).', BS_SINCE],
  ]],
]
const nbaTeamVal = (t, k) => {
  const ff = t.ff || {}
  if (k === 'wpct') return t.gp ? t.w / t.gp : null
  if (k === 'drb') return miss(ff.oorb) ? null : 1 - ff.oorb
  if (['efg', 'tov', 'orb', 'ftr', 'oefg', 'otov', 'oftr'].includes(k)) return ff[k]
  // ball screens, as savant-teams.js getv(): bs_o_ppp = t.bs.o.ppp
  if (k.startsWith('bs_')) { const side = t.bs && t.bs[k[3]]; return side ? side[k.slice(5)] : null }
  return t[k]
}

export function buildNbaTeams({ publicDir, warn = console.warn }) {
  const past = readJson(path.join(publicDir, 'savant-teams.json'))
  const curF = path.join(publicDir, 'savant-teams-current.json')
  const cur = existsSync(curF) ? readJson(curF) : null
  const bySeason = { ...past.data }
  if (cur) for (const s of cur.seasons) bySeason[s] = cur.data[s]
  const seasons = Object.keys(bySeason).filter((s) => bySeason[s] && bySeason[s].teams && bySeason[s].teams.length).sort().reverse()
  const stats = NBA_TEAM_STATS.flatMap(([group, rows]) => rows.map(([label, key, dir, unit, what, since]) => ({
    key, label, group, sub: '', unit, lower: dir === 'lo', since: since || '', thr: 0, ctx: dir === 'ctx', what, formula: '',
    source: since ? 'NBA.com Ball Screen Actions (stats.nba.com ballscreensteam) through NBA Savant (Teams tab)' : 'NBA Savant Teams tab (NBA.com team stats)', sample: '',
  })))
  const files = {}, info = {}
  const live = cur ? cur.seasons : []
  let money = {}
  try {
    money = teamMoney({ publicDir, seasons, records: Object.fromEntries(seasons.map((s) => [s, Object.fromEntries(bySeason[s].teams.map((t) => [t.abbr, t]))])) })
    for (const { since, ...m } of TEAM_MONEY) stats.push({ ...m, group: MONEY_GROUP, sub: '', lower: m.key === 'payperwin', since: since === 'live' ? live[0] || '' : '', thr: 0, ctx: true, source: TEAM_SOURCE, sample: '' })
  } catch (e) { warn(`  lab-data/nba/team: payrolls SKIPPED, ${e.message}`) }
  for (const s of seasons) {
    const T = bySeason[s].teams.slice().sort((a, b) => a.abbr.localeCompare(b.abbr))
    const v = {}
    for (const st of stats) {
      const out = T.map((t) => { const x = st.group === MONEY_GROUP ? money[s][t.abbr] && money[s][t.abbr][st.key] : nbaTeamVal(t, st.key); return miss(x) ? null : +x })
      if (out.some((x) => x != null)) v[st.key] = out
    }
    v.gp = T.map((t) => t.gp)
    files[`team/${s}.json.gz`] = {
      schema: LAB_SCHEMA, sport: 'nba', entity: 'team', season: s, through: live.includes(s) ? cur.through || null : null, in_progress: live.includes(s),
      id: T.map((t) => t.abbr), name: T.map((t) => t.name), team: T.map((t) => t.abbr), pos: T.map(() => ''),
      age: T.map(() => null), exp: T.map(() => null), q: T.map(() => 1), gp: T.map((t) => t.gp), min: T.map((t) => t.poss ?? null),
      rec: T.map((t) => `${t.w}-${t.l}`), rule: 'rank', v,
    }
    info[s] = { rows: T.length, qualified: T.length, in_progress: live.includes(s) }
  }
  const entity = {
    label: 'Teams',
    noun: 'team',
    product: 'NBA Savant',
    source: 'NBA.com team stats through NBA Savant (Teams tab), 2018-19 on.',
    sizeLabel: 'Possessions',
    seasons,
    info,
    open: seasons[0],
    windows: [],
    windowLabels: {},
    bases: [['league', 'The 30 teams that season'], ['cohort', 'Your filters']],
    pool: 'the teams that season',
    qualify: 'Every team ranks. The percentile is the bar on the team pages: 100 x (teams - rank) / (teams - 1), ties sharing the better rank. Grey bars are context (1st = most, not good or bad).',
    groups: [...NBA_TEAM_STATS.map((g) => g[0]), ...(stats.some((x) => x.group === MONEY_GROUP) ? [MONEY_GROUP] : [])],
    filters: ['team'],
    minStat: null,
    link: '/nba-savant#team={id}&s={season}',
    stats,
    presets: [
      { name: 'Best teams', rank: 'net', cols: ['wpct', 'adjnet', 'ortg', 'drtg', 'xw'] },
      { name: 'Best offenses', rank: 'ortg', cols: ['ts', 'efg', 'tov', 'orb', 'ftr'] },
      { name: 'Best defenses', rank: 'drtg', cols: ['adjd', 'oefg', 'otov', 'drb', 'oftr'] },
      { name: 'Luckiest', rank: 'luck', cols: ['net', 'adjnet', 'ofg3', 'oft', 'wpct'] },
      { name: 'Fastest', rank: 'pace', cols: ['fg3r', 'ortg', 'drtg', 'net'] },
      { name: 'Pick-and-roll', rank: 'bs_o_ppp', cols: ['bs_o_per100', 'bs_o_roll', 'bs_o_pop', 'bs_d_ppp', 'bs_d_drop'] },
    ],
    charts: [['ortg', 'drtg', 'Who scores, and who stops people?'], ['net', 'adjnet', 'Who has been lucky?'], ['fg3r', 'pace', 'Who plays fast, and who shoots threes?'], ['bs_o_ppp', 'bs_d_ppp', 'Who wins the pick-and-roll at both ends?']],
    defaults: { rank: 'net', cols: ['wpct', 'adjnet', 'ortg', 'drtg', 'pace', 'ts'] },
  }
  return { entity, files }
}

// ---- CBB teams ----------------------------------------------------------------------------
//
// CBB Savant's team tables (public/cbb/teams/<season>.json.gz): WCE's adjusted ratings, the market,
// BPI and the four factors and shot diet, D1 games. The page ranks every one with savant-cbb.js
// teamRank() (1 + the D1 teams with a better value; "most" stats rank 1st = most, no colour); the
// Lab's percentile is that rank on a 0 to 100 scale, 100 x (teams - rank) / (teams - 1) (`rule: 'rank'`).
const CBB_TEAM_STATS = [
  ['Ratings', [['net', 'Net rating', 'sg1', 'Points scored minus allowed per 100 possessions against an average D1 team on a neutral floor: WCE’s adjusted rating.'], ['adjo', 'Adjusted offense', 'num1', 'Points per 100 possessions, adjusted for opponents.'], ['adjd', 'Adjusted defense', 'num1', 'Points allowed per 100 possessions, adjusted for opponents.'], ['market', 'Market rating', 'sg1', 'The rating the closing spreads imply, points against an average D1 team.'], ['bpi', 'BPI', 'sg1', "ESPN's Basketball Power Index, as a reference."], ['sos', 'Schedule', 'sg1', 'Average net rating of the D1 opponents played (1st = hardest).'], ['luck', 'Luck', 'sg1', 'Wins above or below what the game-by-game ratings expected (1st = luckiest).'], ['tempo', 'Pace', 'num1', 'Possessions per 40 minutes (1st = fastest).']]],
  ['Offense', [['efg', 'eFG%', 'num1', 'Field-goal percentage with threes worth 1.5.'], ['tov', 'TOV%', 'num1', 'Turnovers per 100 possessions.'], ['orb', 'OReb%', 'num1', 'Share of its own misses it rebounds.'], ['ftr', 'FT rate', 'num1', 'Free-throw attempts per field-goal attempt.'], ['rim', 'Rim share', 'num1', 'Share of shots at the rim.'], ['mid', 'Midrange share', 'num1', 'Share of shots from midrange.'], ['three', 'Three share', 'num1', 'Share of shots from three.']]],
  ['Defense', [['oefg', 'Opp eFG%', 'num1', "Opponents' effective field-goal percentage."], ['otov', 'Opp TOV%', 'num1', 'Turnovers forced per 100 opponent possessions.'], ['oorb', 'Opp OReb%', 'num1', "Opponents' offensive rebound rate (100 minus its defensive rebound rate)."], ['oftr', 'Opp FT rate', 'num1', 'Opponent free-throw attempts per field-goal attempt.'], ['orim', 'Opp rim share', 'num1', "Share of opponents' shots at the rim."], ['omid', 'Opp midrange share', 'num1', "Share of opponents' shots from midrange."], ['othree', 'Opp three share', 'num1', "Share of opponents' shots from three."]]],
]

export function buildCbbTeams({ publicDir }) {
  const M = globalThis.SavantCBB
  const root = path.join(publicDir, 'cbb')
  const idx = readJson(path.join(root, 'index.json.gz'))
  const seasons = idx.seasons.map((s) => s.season).filter((s) => existsSync(path.join(root, 'teams', `${s}.json.gz`))).sort().reverse()
  const stats = CBB_TEAM_STATS.flatMap(([group, rows]) => rows.filter(([k]) => M.TEAM_RANKS[k]).map(([key, label, unit, what]) => ({
    key, label, group, sub: '', unit, lower: M.TEAM_RANKS[key] === 'low', since: '', thr: 0, ctx: M.TEAM_RANKS[key] === 'most', what, formula: '', source: 'CBB Savant team tables (ESPN box scores, D1 games; WCE ratings)', sample: '',
  })))
  const files = {}, info = {}
  for (const s of seasons) {
    const tb = readJson(path.join(root, 'teams', `${s}.json.gz`))
    const T = tb.teams.slice().sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999) || a.name.localeCompare(b.name))
    const v = {}
    for (const st of stats) {
      // the page's own reading of each stat (oorb from the defensive rebound rate)
      const out = T.map((r) => { const x = M.teamRank({ teams: [r] }, r, st.key).value; return x == null ? null : +x })
      if (out.some((x) => x != null)) v[st.key] = out
    }
    const inProg = s === idx.current
    const through = (idx.seasons.find((x) => x.season === s) || {}).through || null
    files[`team/${s}.json.gz`] = {
      schema: LAB_SCHEMA, sport: 'cbb', entity: 'team', season: s, through: inProg ? through : null, in_progress: inProg,
      id: T.map((r) => String(r.id)), name: T.map((r) => r.full || r.name), team: T.map((r) => r.abbr || r.name), conf: T.map((r) => CBB_CONFS[r.conf] || ''), pos: T.map(() => ''),
      age: T.map(() => null), exp: T.map(() => null), q: T.map(() => 1), gp: T.map((r) => r.gp ?? null), min: T.map((r) => r.gp ?? null),
      rec: T.map((r) => `${r.w}-${r.l}`), rule: 'rank', v,
    }
    info[s] = { rows: T.length, qualified: T.length, in_progress: inProg }
  }
  const entity = {
    label: 'Teams',
    noun: 'team',
    product: 'CBB Savant',
    source: 'CBB Savant: ESPN box scores, D1 games only; WCE’s adjusted ratings; closing spreads for the market rating; ESPN’s BPI.',
    sizeLabel: 'Games',
    seasons,
    info,
    open: seasons[0],
    windows: [],
    windowLabels: {},
    bases: [['league', 'All of D1 that season'], ['cohort', 'Your filters']],
    pool: 'the D1 teams that season',
    qualify: 'Every D1 team ranks, as on the team pages (1 + the teams with a better value). The percentile is that rank on a 0 to 100 scale: 100 x (teams - rank) / (teams - 1). Grey bars are style or luck (1st = most, not good or bad).',
    groups: CBB_TEAM_STATS.map((g) => g[0]),
    filters: ['team', 'conf', 'min'],
    minStat: null,
    link: '/cbb-savant#team-{id}/{season}',
    stats,
    presets: [
      { name: 'Best teams', rank: 'net', cols: ['adjo', 'adjd', 'market', 'bpi', 'sos'] },
      { name: 'Best offenses', rank: 'adjo', cols: ['efg', 'tov', 'orb', 'ftr', 'three'] },
      { name: 'Best defenses', rank: 'adjd', cols: ['oefg', 'otov', 'oorb', 'oftr', 'orim'] },
      { name: 'Luckiest', rank: 'luck', cols: ['net', 'market', 'sos'] },
      { name: 'Fastest', rank: 'tempo', cols: ['three', 'rim', 'adjo', 'net'] },
    ],
    charts: [['adjo', 'adjd', 'Who scores, and who stops people?'], ['net', 'market', 'Does the market agree?'], ['three', 'tempo', 'Who plays fast, and who shoots threes?']],
    defaults: { rank: 'net', cols: ['adjo', 'adjd', 'market', 'tempo', 'sos', 'luck'] },
  }
  return { entity, files }
}

// ---- NFL teams ----------------------------------------------------------------------------
//
// NFL Savant's team totals (the connector's season files, `teams`): each stat is
// [value, rank, of, percentile], the percentile 100 x (of - rank) / (of - 1); stored and passed
// through, and the Lab's own `rule: 'rank'` recomputes it.
export function buildNflTeams({ dist }) {
  const api = path.join(dist, 'savant-api', 'football', 'v1')
  const meta = readJson(path.join(api, 'meta.json'))
  const stats = meta.teamStats.map((m) => {
    const g = /^(Offense|Defense): /.exec(m.label)
    return { key: m.key, label: g ? m.label.slice(g[0].length).replace(/^./, (c) => c.toUpperCase()) : m.label, group: g ? g[1] : 'Team', sub: '', unit: NFL_UNITS[m.unit] || m.unit, lower: !!m.lowerIsBetter, since: '', thr: 0, ctx: false, what: m.label + (m.lowerIsBetter ? ' (lower is better).' : '.'), formula: '', source: meta.source, sample: '' }
  })
  const files = {}, info = {}, seasons = []
  for (const s of meta.seasons.map(String).sort().reverse()) {
    const f = path.join(api, 'seasons', `${s}.json.gz`)
    if (!existsSync(f)) continue
    const doc = readJson(f)
    const codes = Object.keys(doc.teams || {}).sort()
    if (!codes.length) continue
    const T = codes.map((c) => doc.teams[c])
    const v = {}, pc = { league: {} }
    for (const st of stats) {
      const out = T.map((t) => (t.stats && t.stats[st.key] && !miss(t.stats[st.key][0]) ? +t.stats[st.key][0] : null))
      if (!out.some((x) => x != null)) continue
      v[st.key] = out
      pc.league[st.key] = T.map((t, i) => (out[i] == null ? null : t.stats[st.key][3] ?? null))
    }
    const era = (c) => { const e = (meta.era || {})[c]; return e && +s < e[0] ? e[2] : (meta.teamNames || {})[c] || c }
    seasons.push(s)
    files[`team/${s}.json.gz`] = {
      schema: LAB_SCHEMA, sport: 'nfl', entity: 'team', season: s, through: doc.week ? `Week ${doc.week}` : null, in_progress: !!doc.week,
      id: codes, name: codes.map(era), team: codes.map((c) => { const e = (meta.era || {})[c]; return e && +s < e[0] ? e[1] : c }), pos: codes.map(() => ''),
      age: codes.map(() => null), exp: codes.map(() => null), q: codes.map(() => 1), gp: T.map((t) => t.g ?? null), min: T.map((t) => t.g ?? null),
      rec: T.map((t) => (t.rec ? `${t.rec[0]}-${t.rec[1]}${t.rec[2] ? '-' + t.rec[2] : ''}` : '')), rule: 'rank', v, pc,
    }
    info[s] = { rows: codes.length, qualified: codes.length, in_progress: !!doc.week }
  }
  const entity = {
    label: 'Teams',
    noun: 'team',
    product: 'NFL Savant',
    source: meta.source + '.',
    sizeLabel: 'Games',
    seasons,
    info,
    open: seasons[0],
    windows: [],
    windowLabels: {},
    bases: [['league', 'The 32 teams that season'], ['cohort', 'Your filters']],
    pool: 'the teams that season',
    qualify: 'Every team ranks, as on the team pages. The percentile is the rank on a 0 to 100 scale: 100 x (teams - rank) / (teams - 1). Kneel-downs and spikes are left out; a scramble counts as a pass play. For the schedule stats, 1st is the hardest slate.',
    groups: ['Team', 'Offense', 'Defense'],
    filters: ['team'],
    minStat: null,
    link: '/nfl-savant#t={id}&s={season}',
    stats,
    presets: [
      { name: 'Best teams', rank: 'net', cols: ['o_epa', 'd_epa', 'o_succ', 'd_succ', 'so'] },
      { name: 'Best offenses', rank: 'o_epa', cols: ['o_pepa', 'o_repa', 'o_succ', 'o_d3', 'o_x20'] },
      { name: 'Best defenses', rank: 'd_epa', cols: ['d_pepa', 'd_repa', 'd_succ', 'd_sk', 'd_to'] },
      { name: 'Pass defense by target', rank: 'd_pepa', cols: ['d_wr', 'd_te', 'd_rbt', 'd_sk', 'd_hit'] },
    ].map((p) => ({ ...p, cols: p.cols.filter((k) => stats.some((s) => s.key === k)) })).filter((p) => stats.some((s) => s.key === p.rank)),
    charts: [['o_epa', 'd_epa', 'Who moves the ball, and who stops it?'], ['o_pepa', 'o_repa', 'Who can pass, and who can run?']],
    defaults: { rank: 'net', cols: ['o_epa', 'd_epa', 'o_succ', 'd_succ', 'o_pepa', 'd_pepa'] },
  }
  return { entity, files }
}

// ---- CFB teams ----------------------------------------------------------------------------
//
// CFB Savant's team tables (public/cfb/teams/<season>.json.gz), FBS-vs-FBS games, garbage time
// out: every team stat in the registry, opponent-adjusted where it has an adjustment (the card's
// default), with the page's own percentile (savant-cfb.js teamRow: midrank among the FBS teams
// with a value, held to 1..99), which is the Lab's default rule.
export function buildCfbTeams({ publicDir }) {
  const M = globalThis.SavantCFB
  const root = path.join(publicDir, 'cfb')
  const reg = readJson(path.join(root, 'registry.json.gz'))
  const idx = readJson(path.join(root, 'index.json.gz'))
  const stats = [
    { key: 'rating', label: 'Power rating', group: 'Ratings', sub: '', unit: 'sg1', lower: false, since: '', thr: 0, ctx: false, what: 'Points per game against an average FBS team: WCE’s own rating.', formula: '', source: 'CFB Savant', sample: '' },
    ...reg.team_stats.map((s) => ({ key: s.key, label: s.label, group: s.group, sub: '', unit: CFB_UNITS[s.unit] || s.unit, lower: !!s.lower, since: s.start ? String(s.start) : '', thr: 0, ctx: s.verdict === 'context' || s.verdict === 'luck', what: s.what || '', formula: '', source: 'CFB Savant: ESPN play-by-play, FBS-vs-FBS games, garbage time out', sample: s.verdict === 'luck' ? 'Luck: it barely repeats.' : '' })),
  ]
  const seasons = readdirSync(path.join(root, 'teams')).map((f) => f.replace('.json.gz', '')).filter((s) => /^\d{4}$/.test(s)).sort().reverse()
  const files = {}, info = {}
  for (const s of seasons) {
    const D = readJson(path.join(root, 'teams', `${s}.json.gz`))
    const T = Object.fromEntries(D.cols.map((c, i) => [c, i]))
    const order = D.teams.map((_, i) => i).sort((a, b) => (D.teams[a][T.rating_rank] ?? 999) - (D.teams[b][T.rating_rank] ?? 999))
    const v = {}
    for (const st of stats) {
      const out = st.key === 'rating' ? order.map((i) => (miss(D.teams[i][T.rating]) ? null : +D.teams[i][T.rating]))
        : order.map((i) => { const r = M.teamRow(D, st, i, true); return r ? r.value : null })
      if (out.some((x) => x != null)) v[st.key] = out
    }
    const inProg = String(s) === String(idx.current) && !D.final
    files[`team/${s}.json.gz`] = {
      schema: LAB_SCHEMA, sport: 'cfb', entity: 'team', season: s, through: inProg ? D.through || null : null, in_progress: inProg,
      id: order.map((i) => String(D.teams[i][T.id])), name: order.map((i) => D.teams[i][T.school]), team: order.map((i) => D.teams[i][T.abbr]), conf: order.map((i) => D.teams[i][T.conf] || ''), pos: order.map(() => ''),
      age: order.map(() => null), exp: order.map(() => null), q: order.map(() => 1), gp: order.map((i) => D.teams[i][T.games] ?? null), min: order.map((i) => D.teams[i][T.games] ?? null),
      rec: order.map((i) => `${D.teams[i][T.w]}-${D.teams[i][T.l]}`), v,
    }
    info[s] = { rows: order.length, qualified: order.length, in_progress: inProg }
  }
  const has = (k) => stats.some((s) => s.key === k)
  const pick = (...ks) => ks.filter(has)
  const entity = {
    label: 'Teams',
    noun: 'team',
    product: 'CFB Savant',
    source: 'CFB Savant: ESPN play-by-play, FBS-vs-FBS games only, opponent-adjusted by WCE, garbage time out.',
    sizeLabel: 'Games',
    seasons,
    info,
    open: seasons[0],
    windows: [],
    windowLabels: {},
    bases: [['league', 'All of FBS that season'], ['cohort', 'Your filters']],
    pool: 'the FBS teams that season',
    qualify: 'Every FBS team ranks. Opponent-adjusted where the stat has an adjustment, as the team pages show by default. Grey bars are context or luck.',
    groups: ['Ratings', ...reg.team_groups],
    filters: ['team', 'conf'],
    minStat: null,
    link: '/cfb-savant#team-{id}/{season}',
    stats,
    presets: [
      { name: 'Best teams', rank: 'rating', cols: pick('off_epa', 'def_epa', 'off_sr', 'def_sr', 'st_epa') },
      { name: 'Best offenses', rank: 'off_epa', cols: pick('off_epa_db', 'off_epa_rush', 'off_sr', 'off_expl_rate', 'off_ppo') },
      { name: 'Best defenses', rank: 'def_epa', cols: pick('def_epa_db', 'def_epa_rush', 'def_sr', 'def_havoc', 'def_ppo') },
      { name: 'Turnover luck', rank: 'to_margin', cols: pick('giveaways', 'takeaways', 'fum_rec', 'int_made') },
      { name: 'Fourth downs', rank: 'fd4_goe', cols: pick('fd4_follow', 'fd4_eplost', 'two_rate', 'two_conv') },
    ].filter((p) => has(p.rank)),
    charts: [['off_epa', 'def_epa', 'Who moves the ball, and who stops it?'], ['proe', 'pace', 'Who throws more, and who plays fast?']].filter((c) => has(c[0]) && has(c[1])),
    defaults: { rank: 'rating', cols: pick('off_epa', 'def_epa', 'off_sr', 'def_sr', 'st_epa', 'to_margin') },
  }
  return { entity, files }
}

// ---- International teams ------------------------------------------------------------------
//
// International Savant's team tables (public/intl/<league>/<season>/teams.json.gz), one entity per
// competition: WCE's schedule-adjusted ratings, the four factors and shot diet. Ranked within the
// competition-season as the page and the connector rank them (1 + the teams with a better value),
// on a 0 to 100 scale (`rule: 'rank'`).
const INTL_TEAM_STATS = [
  ['Ratings', [['net', 'Adjusted net', 'sg1', 'hi', 'Points per 100 possessions above an average team in the competition, schedule-adjusted.'], ['adjo', 'Adjusted offense', 'num1', 'hi', 'Points scored per 100 possessions, schedule-adjusted.'], ['adjd', 'Adjusted defense', 'num1', 'lo', 'Points allowed per 100 possessions, schedule-adjusted.'], ['ortg', 'Offensive rating', 'num1', 'hi', 'Points scored per 100 possessions.'], ['drtg', 'Defensive rating', 'num1', 'lo', 'Points allowed per 100 possessions.'], ['tempo', 'Pace', 'num1', 'ctx', 'Possessions per 40 minutes (context).'], ['sos', 'Schedule', 'sg1', 'ctx', "Opponents' average net rating (context: 1st = hardest)."], ['luck', 'Luck', 'sg1', 'ctx', 'Wins above or below what the margins expected (context).']]],
  ['Four factors', [['efg', 'eFG%', 'num1', 'hi', 'Field-goal percentage with threes worth 1.5.'], ['tov', 'TOV%', 'num1', 'lo', 'Turnovers per 100 possessions.'], ['orb', 'OReb%', 'num1', 'hi', 'Share of its own misses it rebounds.'], ['ftr', 'FT rate', 'num1', 'hi', 'Free-throw attempts per field-goal attempt.'], ['oefg', 'Opp eFG%', 'num1', 'lo', "Opponents' effective field-goal percentage."], ['otov', 'Opp TOV%', 'num1', 'hi', 'Turnovers forced per 100 opponent possessions.'], ['drb', 'DReb%', 'num1', 'hi', "Share of opponents' misses it rebounds."], ['oftr', 'Opp FT rate', 'num1', 'lo', 'Opponent free-throw attempts per field-goal attempt.']]],
  ['Shot diet', [['rim', 'Rim share', 'num1', 'ctx', 'Share of shots at the rim.'], ['smid', 'Short midrange share', 'num1', 'ctx', 'Share of shots from short midrange.'], ['lmid', 'Long midrange share', 'num1', 'ctx', 'Share of shots from long midrange.'], ['c3', 'Corner three share', 'num1', 'ctx', 'Share of shots from the corners.'], ['ab3', 'Above-the-break three share', 'num1', 'ctx', 'Share of shots from above the break.']]],
]
const intlTeamVal = (r, k) => (r.four && k in r.four ? r.four[k] : r.diet && k in r.diet ? r.diet[k] : r[k])

export function buildIntlTeams({ publicDir }) {
  const root = path.join(publicDir, 'intl')
  const idx = readJson(path.join(root, 'index.json.gz'))
  const stats = INTL_TEAM_STATS.flatMap(([group, rows]) => rows.map(([key, label, unit, dir, what]) => ({
    key, label, group, sub: '', unit, lower: dir === 'lo', since: '', thr: 0, ctx: dir === 'ctx', what, formula: '', source: 'International Savant team tables', sample: '',
  })))
  const files = {}, entities = {}
  for (const L of idx.leagues.filter((l) => l.publish)) {
    const seasons = L.seasons.map((s) => s.season).filter((s) => existsSync(path.join(root, L.key, s, 'teams.json.gz'))).sort().reverse()
    if (!seasons.length) continue
    const info = {}
    for (const s of seasons) {
      const doc = readJson(path.join(root, L.key, s, 'teams.json.gz'))
      const T = doc.teams.slice().sort((a, b) => (b.net ?? -999) - (a.net ?? -999))
      const v = {}
      for (const st of stats) {
        const out = T.map((r) => { const x = intlTeamVal(r, st.key); return miss(x) ? null : +x })
        if (out.some((x) => x != null)) v[st.key] = out
      }
      const row = L.seasons.find((x) => x.season === s) || {}
      const inProg = s === L.seasons.map((x) => x.season).sort().reverse()[0] && !row.final
      files[`${L.key}_team/${s}.json.gz`] = {
        schema: LAB_SCHEMA, sport: 'intl', entity: `${L.key}_team`, season: s, through: row.through || null, in_progress: inProg,
        id: T.map((r) => r.team), name: T.map((r) => r.name), team: T.map((r) => r.abbr || r.team), pos: T.map(() => ''),
        age: T.map(() => null), exp: T.map(() => null), q: T.map(() => 1), gp: T.map((r) => r.gp ?? null), min: T.map((r) => r.gp ?? null),
        rec: T.map((r) => `${r.w}-${r.l}`), rule: 'rank', v,
      }
      info[s] = { rows: T.length, qualified: T.length, in_progress: inProg }
    }
    const held = new Set(Object.keys(files).filter((f) => f.startsWith(`${L.key}_team/`)).flatMap((f) => Object.keys(files[f].v)))
    const mine = stats.filter((st) => held.has(st.key)), has = (k) => held.has(k)
    entities[`${L.key}_team`] = {
      label: `${L.name} teams`,
      noun: 'team',
      product: 'International Savant',
      source: 'International Savant: the competitions’ own play-by-play and box scores, schedule-adjusted by WCE.',
      sizeLabel: 'Games',
      seasons,
      info,
      open: seasons[0],
      windows: [],
      windowLabels: {},
      bases: [['league', `All of the ${L.name} that season`], ['cohort', 'Your filters']],
      pool: `the ${L.name} teams that season`,
      qualify: 'Every team ranks, as on the team pages (1 + the teams with a better value). The percentile is that rank on a 0 to 100 scale: 100 x (teams - rank) / (teams - 1). Grey bars are context (1st = most).',
      groups: INTL_TEAM_STATS.map((g) => g[0]).filter((g) => mine.some((st) => st.group === g)),
      filters: ['team'],
      minStat: null,
      link: `/international-savant?league=${L.key}&season={season}&team={id}`,
      stats: mine,
      presets: [
        { name: 'Best teams', rank: 'net', cols: ['adjo', 'adjd', 'ortg', 'drtg', 'sos'] },
        { name: 'Best offenses', rank: 'adjo', cols: ['efg', 'tov', 'orb', 'ftr', 'rim'] },
        { name: 'Best defenses', rank: 'adjd', cols: ['oefg', 'otov', 'drb', 'oftr'] },
        { name: 'Luckiest', rank: 'luck', cols: ['net', 'ortg', 'drtg'] },
      ].filter((q) => has(q.rank)).map((q) => ({ ...q, cols: q.cols.filter(has) })),
      charts: [['adjo', 'adjd', 'Who scores, and who stops people?'], ['ab3', 'rim', 'Threes or the rim?']].filter((c) => has(c[0]) && has(c[1])),
      defaults: { rank: 'net', cols: ['adjo', 'adjd', 'tempo', 'efg', 'oefg', 'luck'].filter(has) },
    }
  }
  return { entities, files }
}

// Extra entities hang off a sport already built; one that fails is left out, the sport stays.
const LAB_EXTRAS = { intl: [['teams', buildIntlTeams]], cfb: [['team', buildCfbTeams]], nba: [['team', buildNbaTeams], ['coach', buildNbaCoaches], ['gm', buildNbaGms]], cbb: [['team', buildCbbTeams], ['coach', buildCbbCoaches]], nfl: [['team', buildNflTeams], ['coach', buildNflCoaches], ['caller', buildNflCallers]] }

// ---- writing --------------------------------------------------------------------------

export const LAB_SPORTS = [
  ['nba', buildNbaLab],
  ['cbb', buildCbbLab],
  ['nfl', buildNflLab],
  ['cfb', buildCfbLab],
  ['ufc', buildUfcLab],
  ['intl', buildIntlLab],
]

// The sports built from public/ alone. The others read the connector files this build wrote into dist/ a moment earlier.
// The build does these beside the rest of its work (side-work.mjs).
export const LAB_ALONE = ['cbb', 'cfb', 'intl']

// One sport's files. Returns its line for the index and its size, or null when it could not be read (logged, never fatal).
export function writeLabSport(sport, { publicDir, dist, log = console.log, warn = console.warn }) {
  const build = LAB_SPORTS.find(([s]) => s === sport)[1]
  try {
    const { meta, files } = build({ publicDir, dist })
    for (const [key, extra] of LAB_EXTRAS[sport] || []) {
      try {
        const x = extra({ publicDir, dist })
        // one builder may add several entities (International: one team table per competition)
        if (x.entities) Object.assign(meta.entities, x.entities)
        else meta.entities[key] = x.entity
        for (const [name, body] of Object.entries(x.files)) files[name] = { ...body, sport }
      } catch (e) {
        warn(`  lab-data/${sport}/${key}: SKIPPED, not written — ${e.message}`)
      }
    }
    try { addLabFaces({ sport, meta, files, publicDir }) } catch (e) { warn(`  lab-data/${sport}: photos SKIPPED — ${e.message}`) }
    const dir = path.join(dist, LAB_BASE, sport)
    rmSync(dir, { recursive: true, force: true })
    const out = [['meta.json', Buffer.from(JSON.stringify(meta))]]
    for (const [name, body] of Object.entries(files)) out.push([name, gzipSync(Buffer.from(JSON.stringify(body)), { level: 9 })])
    let bytes = 0
    for (const [name, buf] of out) {
      mkdirSync(path.dirname(path.join(dir, name)), { recursive: true })
      writeFileSync(path.join(dir, name), buf)
      bytes += buf.length
    }
    log(`  lab-data/${sport}: ${out.length} files`)
    return {
      bytes,
      entry: {
        sport,
        name: meta.name,
        product: meta.product,
        page: meta.page,
        entities: Object.fromEntries(Object.entries(meta.entities).map(([k, e]) => [k, { label: e.label, seasons: e.seasons.length, open: e.open }])),
      },
    }
  } catch (e) {
    warn(`  lab-data/${sport}: SKIPPED, not written — ${e.message}`)
    return null
  }
}

// `ready`: sports already written into dist/ by the side work, as { sport: what writeLabSport returned }.
export function writeLabData({ publicDir, dist, log = console.log, warn = console.warn, ready = {} }) {
  const root = path.join(dist, LAB_BASE)
  if (!Object.keys(ready).length) rmSync(root, { recursive: true, force: true })
  const index = { schema: LAB_SCHEMA, sports: [] }
  let bytes = 0
  for (const [sport] of LAB_SPORTS) {
    const r = sport in ready ? ready[sport] : writeLabSport(sport, { publicDir, dist, log, warn })
    if (!r) continue
    index.sports.push(r.entry)
    bytes += r.bytes
  }
  mkdirSync(root, { recursive: true })
  writeFileSync(path.join(root, 'index.json'), JSON.stringify(index))
  log(`  lab-data: ${(bytes / 1048576).toFixed(1)} MB on disk`)
  return index
}
