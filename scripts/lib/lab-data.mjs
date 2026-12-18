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

import '../../public/savant-cbb.js'
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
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
  { name: 'High-usage efficiency', rank: 'ts', cols: ['usg', 'pts', 'ts', 'tov'], min: 28 },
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
        filters: ['team', 'pos', 'age', 'exp', 'min', 'window'],
        minStat: { key: 'mpg', label: 'Min minutes a game' },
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
    in_progress: api.weekPlaying != null,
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
// per 70 possessions. RAPM ranks only players over the page's on-court floor; anyone under it
// is listed in `xp` (out of the pool, no percentile) and `lo` (hatched).

const CBB_UNITS = { per: 'per70', pct1: 'pct1', num1: 'num1', num2: 'num2', sgn1: 'snum' }
const CLASS_YEAR = { Fr: 1, So: 2, Jr: 3, Sr: 4, Gr: 5 }

export function buildCbbLab({ publicDir }) {
  const root = path.join(publicDir, 'cbb')
  if (!existsSync(path.join(root, 'index.json.gz'))) throw new Error('public/cbb/index.json.gz is missing')
  const M = globalThis.SavantCBB
  const C = M.COL
  const idx = readJson(path.join(root, 'index.json.gz'))
  const reg = readJson(path.join(root, 'registry.json.gz'))
  const search = readJson(path.join(root, 'search.json.gz'))
  const school = Object.fromEntries(search.teams.map((t) => [String(t[0]), t[1]]))
  const CONFS = { 1: 'America East', 2: 'ACC', 3: 'A-10', 4: 'Big East', 5: 'Big Sky', 6: 'Big South', 7: 'Big Ten', 8: 'Big 12', 9: 'Big West', 10: 'CAA', 11: 'CUSA', 12: 'Ivy', 13: 'MAAC', 14: 'MAC', 16: 'MEAC', 18: 'MVC', 19: 'NEC', 20: 'OVC', 21: 'Pac-12', 22: 'Patriot', 23: 'SEC', 24: 'SoCon', 25: 'Southland', 26: 'SWAC', 27: 'Sun Belt', 29: 'WCC', 30: 'WAC', 44: 'Mountain West', 45: 'Horizon', 46: 'ASUN', 49: 'Summit', 62: 'American' }
  const stats = reg.stats.map((s) => ({
    key: s.key, label: s.label, group: s.group, sub: '', unit: CBB_UNITS[s.unit] || s.unit, lower: !!s.lower,
    since: s.start, thr: s.k || 0, ctx: s.kind === 'context',
    what: s.what || '', formula: s.formula || '', source: s.source || '', sample: s.note || '',
  }))
  const byKey = new Map(reg.stats.map((s) => [s.key, s]))
  const seasons = idx.seasons.map((s) => s.season).sort().reverse()
  const files = {}
  const info = {}
  for (const season of seasons) {
    const doc = readJson(path.join(root, 's', `${season}.json.gz`))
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
      if (st.key.startsWith('rapm') && reg.rapm_min && nArr) {
        const under = []
        for (let i = 0; i < n; i++) if (out[i] != null && !((nArr[i] || 0) >= reg.rapm_min)) under.push(i)
        if (under.length) { xp[st.key] = under; lo[st.key] = under }
      } else if (st.k && nArr) {
        const under = []
        for (let i = 0; i < n; i++) if (out[i] != null && M.ok(nArr[i]) && +nArr[i] < st.k) under.push(i)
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
      age: P.map((r) => (M.ok(r[C.age]) ? Math.round(r[C.age] * 10) / 10 : null)),
      exp: P.map((r) => CLASS_YEAR[r[C.cls]] || null),
      q: P.map((r) => (r[C.qual] ? 1 : 0)),
      gp: P.map((r) => num(r[C.gp])),
      min: P.map((r) => num(r[C.min])),
      v,
      lo,
      xp,
      est,
    }
    info[season] = { rows: n, qualified: P.filter((r) => r[C.qual]).length, in_progress: inProg }
  }
  const has = (k) => byKey.has(k)
  const presets = [
    { name: 'Best players', rank: 'value', cols: ['bi', 'pts', 'ts', 'ast', 'reb'] },
    { name: 'Most impact (RAPM)', rank: 'rapm', cols: ['rapm_o', 'rapm_d', 'onoff', 'bi', 'value'] },
    { name: 'Shot makers', rank: 'shotmk', cols: ['ts', 'rim_fg', 'mid_fg', 'fg3', 'ft'] },
    { name: 'Pure shooters', rank: 'fg3', cols: ['tpar', 'c3_fg', 'ab3_fg', 'ft', 'uast70'] },
    { name: 'Playmakers', rank: 'ast_pct', cols: ['ast', 'ast_to', 'tov_pct', 'usg'] },
    { name: 'Rim protectors', rank: 'blk_pct', cols: ['drb_pct', 'stl_pct', 'pf', 'bi'], pos: 'Big' },
    { name: 'Freshmen', rank: 'value', cols: ['bi', 'pts', 'ts', 'usg'], expMax: 1 },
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
        positions: ['Guard', 'Wing', 'Big'],
        bases: [['pos', 'His position'], ['league', 'All of D1'], ['cohort', 'Your filters']],
        pool: 'qualified D1 players',
        qualify: `Qualified: ${Math.round((reg.qual_min_share || 0.3) * 100)}% of his team's minutes. RAPM ranks only players with ${reg.rapm_min}+ on-court possessions.`,
        groups: reg.groups,
        filters: ['team', 'conf', 'pos', 'age', 'exp', 'min'],
        expLabel: 'Year in school (1 = freshman)',
        minStat: { key: 'mpg', label: 'Min minutes per game' },
        link: '/cbb-savant#player-{id}/{season}',
        stats,
        presets,
        charts: [['ts', 'usg', 'Who scores efficiently on a big load?'], ['rapm_o', 'rapm_d', 'Who helps on both ends?'], ['ast_pct', 'tov_pct', 'Who creates without giving it away?']].filter((c) => has(c[0]) && has(c[1])),
        defaults: { rank: 'value', cols: ['bi', 'pts', 'ts', 'ast', 'reb', 'usg'].filter(has) },
      },
    },
    source: 'CBB Savant: ESPN box scores and play-by-play, opponent-adjusted by WCE, per 70 possessions, garbage time out.',
  }
  return { meta, files }
}

// ---- writing --------------------------------------------------------------------------

export const LAB_SPORTS = [
  ['nba', buildNbaLab],
  ['cbb', buildCbbLab],
  ['nfl', buildNflLab],
  ['ufc', buildUfcLab],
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
