// pipeline/dataroom/parquet_sources.mjs — where parquet.mjs reads each table's rows: the same rows
// savant_data serves, read through the connector's own code (api/_dataroom.js readTable) so the
// Parquet copy and the JSON cannot drift apart.
//
// A small file server inside this process stands in for the site and for the release: public/ is
// served the way Vercel serves it (x.json from x.json.gz) and the release-asset tables from
// DATAROOM_HOSTED (default out/dataroom, where the Data Room's builds and publish.sh keep them).
// SAVANT_API_ORIGIN / DATAROOM_ASSETS point the connector at it, as tools/dataroom/check.mjs does.
//
// College basketball's player_games, units and possessions are kept per team-season on the site,
// so their Parquet season is every team's rows together, with `team_id` and `team` in front.
//
// A release-hosted season this run did not build (Dec 2026, bug squash reply 10): the cloud holds only the season it
// built, but a schema change (parquet.mjs --widen) or a backfill reads every season. Such a season is downloaded under
// the name the catalog gives it (pipeline/dataroom/fetch.py) and held to the catalog's sha256 before it is read; one
// that cannot be fetched, or does not match, stops the read, so the build stops before anything is written or uploaded.

import { execFile } from 'node:child_process'
import { createHash } from 'node:crypto'
import http from 'node:http'
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { promisify } from 'node:util'
import { gunzipSync } from 'node:zlib'
import { MORE, savantApiDir } from './analysis_tables.mjs'
import { INTL } from './intl_tables.mjs'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const PUB = path.join(ROOT, 'public')
const HOSTED = path.resolve(ROOT, process.env.DATAROOM_HOSTED || 'out/dataroom')

// A hosted file as the connector asks for it: <sport>-<table>-<season>.json.gz, or since Dec 4 2026 with its version,
// <sport>-<table>-<season>.<12 hex>.json.gz (the catalog's `asset`, pipeline/dataroom/push.sh). Either way this run's
// own build of that season is the one served: the catalog names it only once this run has uploaded those bytes.
export const HOSTED_ASSET = /^\/assets\/([a-z]+)-([a-z_]+)-([0-9-]+)(?:\.[0-9a-f]{12})?\.json\.gz$/

// Published seasons fetched for this process, into a folder of its own (removed when it exits). A season is served
// from here only after its bytes matched the catalog's sha256, here as well as in fetch.py.
let fetchedDir = null
const checked = new Map()   // "sport table season" -> the fetched file, once checked
const run = promisify(execFile)
const sha256 = (b) => createHash('sha256').update(b).digest('hex')
const builtFile = (sport, table, season) => path.join(HOSTED, sport, table, `${season}.json.gz`)
export async function ensurePublished(sport, table, season) {
  if (existsSync(builtFile(sport, table, season))) return builtFile(sport, table, season)   // this run's own build
  const key = `${sport} ${table} ${season}`
  if (checked.has(key)) return checked.get(key)
  const want = (((catalog().sports[sport] || {})[table] || {}).seasons || {})[season]
  if (!want || !want.sha256) throw new Error(`${key}: not built by this run, and the catalog names no published file with a checksum to fetch`)
  if (!fetchedDir) {
    fetchedDir = mkdtempSync(path.join(os.tmpdir(), 'wce-dr-published-'))
    const clean = () => rmSync(fetchedDir, { recursive: true, force: true })
    process.on('exit', clean)
    for (const [sig, n] of [['SIGINT', 130], ['SIGTERM', 143]]) process.once(sig, () => { clean(); process.exit(n) })   // a killed run too
  }
  const f = path.join(fetchedDir, `${sport}-${table}-${season}.json.gz`)
  try {
    await run('python3', [path.join(ROOT, 'pipeline/dataroom/fetch.py'), sport, table, fetchedDir, season], { timeout: 20 * 60 * 1000, maxBuffer: 1 << 24 })   // fetch.py: three tries of up to 5 minutes
  } catch (e) {
    const why = String(e.stderr || e.message || e).trim().split('\n').filter(Boolean).pop() || 'failed'
    throw new Error(`${key}: the published file could not be fetched and checked against the catalog (${why.slice(0, 240)})`)
  }
  if (!existsSync(f) || sha256(readFileSync(f)) !== want.sha256) throw new Error(`${key}: the fetched file is not the one the catalog names (sha256 differs)`)
  checked.set(key, f)
  return f
}

let started = null
function start() {
  if (started) return started
  const server = http.createServer(async (req, res) => {
    const url = decodeURIComponent(req.url.split('?')[0])
    // Each answer closes its connection. The reader keeps idle connections for reuse, and a run that blocks for longer
    // than the server keeps one open (a plan run with spawnSync, minutes in the cloud) came back to a connection the
    // server had closed: its next read failed at once with "fetch failed" (dataroom_stale.mjs, the Bug checks run on
    // Node 22, Dec 19 2026). A new connection to this process costs nothing.
    const send = (code, body, type = 'application/json') => { res.writeHead(code, { 'content-type': type, connection: 'close' }); res.end(body) }
    if (url.startsWith('/savant-api/basketball/')) {
      // the per-season files the site build makes (scripts/lib/savant-api.mjs), built here from public/
      let f
      try { f = path.join(await savantApiDir(), url) } catch (e) { return send(500, String(e && e.message), 'text/plain') }
      if (existsSync(f)) return send(200, readFileSync(f))
      if (existsSync(f + '.gz')) return send(200, gunzipSync(readFileSync(f + '.gz')))
      return send(404, 'Not Found', 'text/plain')
    }
    const m = url.match(HOSTED_ASSET)
    if (m) {
      // this run's build of the season, else the published file, fetched and checked (ensurePublished)
      let f
      try { f = await ensurePublished(m[1], m[2], m[3]) } catch (e) { console.error(`::warning::${e.message}`); return send(502, e.message, 'text/plain') }
      return send(200, readFileSync(f), 'application/octet-stream')
    }
    const p = path.join(PUB, url)
    if (!p.startsWith(PUB)) return send(404, '')
    if (existsSync(p + '.gz')) return send(200, gunzipSync(readFileSync(p + '.gz')))
    if (existsSync(p) && p.endsWith('.json')) return send(200, readFileSync(p))
    send(404, 'Not Found', 'text/plain')
  })
  started = new Promise((resolve) => server.listen(0, '127.0.0.1', async () => {
    server.unref()
    const port = server.address().port
    process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${port}`
    process.env.DATAROOM_ASSETS = `http://127.0.0.1:${port}/assets`
    const D = await import('../../api/_dataroom.js')
    const CB = await import('../../api/_cbb.js')
    resolve({ D, CB })
  }))
  return started
}

const catalog = () => JSON.parse(gunzipSync(readFileSync(path.join(PUB, 'dataroom/catalog.json.gz'))).toString('utf8'))
const PER_TEAM = new Set(['player_games', 'units', 'possessions'])

// Tables only the analysis engine reads (not in the Data Room catalog, so savant_data and
// savant_dictionary are unchanged): what a study needs that the Data Room's rows do not carry.
//   nba.player_seasons   NBA Savant's own player-seasons: position (Guard / Wing / Forward / Center, as the page
//                        assigns it), the page's qualified flag, team, age, experience and the per-game line.
//                        It is what lets a stability study take its prior within position, as
//                        settle_points.py does, and lets SQL use the page's own qualification. Since Nov
//                        2026 it also carries the two matchup-difficulty stats side by side (mtch and
//                        mtchc with its three parts and its sample), so an AI can compare them; the
//                        columns the bio line does not explain carry a dictionary entry each.
// Read once a process: nba.player_seasons reads savant-data.json (75 MB) for every season, and the publish plan reads
// every past season to hold it to the manifest (parquet.mjs sourceChanged). The files do not change under a run.
const jsonCache = new Map()
const readJson = (rel) => { if (!jsonCache.has(rel)) jsonCache.set(rel, JSON.parse(readFileSync(path.join(PUB, rel), 'utf8'))); return jsonCache.get(rel) }
const readOnce = (rel) => JSON.parse(readFileSync(path.join(PUB, rel), 'utf8'))   // one season's file: not kept
const extSeason = (season) => { try { return readOnce(`savant-ext/s/${season}.json`) } catch { return null } }
const MAT = 'NBA.com stats (stats.nba.com) matchup data (LeagueSeasonMatchups: who guarded whom, partial possessions)'
const MTCHC_FORMULA = 'average threat of the players he guarded, weighted by matchup possessions; threat = mean of three parts (Scoring: Points / 75 and points above league-average efficiency; Creation: Assist %, potential assists / 75, assist points created / 75, time of possession / 75; Overall: Offensive BPM and, from 2025-26, on-ball gravity, net of Scoring), each z-scored within the season against 500+ minute players and shrunk toward average by minutes / (minutes + k)'
const PBP = 'ESPN play-by-play (who was on the floor for every possession), regular season, garbage time included; NBA Savant (pipeline/basketball/rapm.py)'
const RAPM_IS = 'points per 100 possessions against the league\'s average possession, from one ridge regression over every stretch with the same ten players on the floor: each player pulled toward the average player by 1,500 possessions on offense and 3,000 on defense, home court taken out, threes and free throws counted at the shooter\'s own rate that season'
const R3 = 'this season at full weight, last season at half, the one before at a quarter'
const RAPM_CAVEAT = 'Read it with its range (the _moe column): two players whose ranges overlap a lot are not clearly different, and players who almost always share the floor are hard to tell apart. A game is left out when its play-by-play misses the final score by more than 2 points or has more than two minutes with nothing logged.'
const rapmDict = (k, name, over, first, low) => ({
  [k]: { definition: `${name}: ${RAPM_IS}; ${over}. ${/^o/.test(k) ? 'The offensive half.' : /^d/.test(k) ? 'The defensive half: positive means fewer points allowed.' : 'Offense plus defense.'}`, unit: 'points per 100 possessions', source: PBP, first_season: first, caveat: `${RAPM_CAVEAT} ${low}` },
  [`${k}_moe`]: { definition: `Half the width of the 90% range for his true ${name}: the range is ${k} plus or minus this.`, unit: 'points per 100 possessions', source: PBP, first_season: first, caveat: 'The model\'s own error, 1.645 standard errors: it holds if the model is right.' },
})
const RAPM_KEYS = ['rapm3', 'orapm3', 'drapm3', 'rapm1', 'orapm1', 'drapm1']
const DICTIONARY = {
  ...rapmDict('rapm3', '3-year RAPM', R3, '2005-06', 'Low sample under 4,000 possessions (rapm3_poss).'),
  ...rapmDict('orapm3', '3-year RAPM on offense', R3, '2005-06', 'Low sample under 3,000 offensive possessions.'),
  ...rapmDict('drapm3', '3-year RAPM on defense', R3, '2005-06', 'Low sample under 7,000 defensive possessions.'),
  ...rapmDict('rapm1', 'Season RAPM', 'this season alone', '2003-04', 'Low sample under 3,000 possessions (rapm1_poss); the 3-year number is the steadier one.'),
  ...rapmDict('orapm1', 'Season RAPM on offense', 'this season alone', '2003-04', 'Low sample under 2,100 offensive possessions.'),
  ...rapmDict('drapm1', 'Season RAPM on defense', 'this season alone', '2003-04', 'Always a low sample: it needs about 7,000 defensive possessions and nobody plays that many in a season.'),
  rapm3_poss: { definition: 'Possessions behind 3-year RAPM: the average of his offensive and defensive possessions over the three seasons, unweighted.', unit: 'possessions', source: PBP, first_season: '2005-06', caveat: 'Only games that pass the play-by-play checks.' },
  rapm1_poss: { definition: 'Possessions behind Season RAPM: the average of his offensive and defensive possessions this season.', unit: 'possessions', source: PBP, first_season: '2003-04', caveat: 'Only games that pass the play-by-play checks.' },
  mtch: { definition: 'Matchup difficulty: the scoring level of the players he guarded, the possession-weighted average of their season points per game.', unit: 'points per game', source: MAT, first_season: '2017-18', caveat: 'Context for his defense, not a measure of it. 2024-25 and 2025-26 are rebuilt from the NBA\'s revised matchup tables (Nov 2026). Hatched on the page under 530 matchup possessions.' },
  mtchc: { definition: `Matchup difficulty (creation-weighted): the ${MTCHC_FORMULA}.`, unit: 'average z-score (0 = a league-average assignment; qualified defenders run about -0.1 to +0.4)', source: `${MAT}; threat inputs are NBA Savant's own stats`, first_season: '2017-18', caveat: 'Describes how hard his assignments are, not how well he defends them. Bigs who guard scoring bigs rank lower because bigs create less: compare bigs with bigs. Low sample under 560 matchup possessions; settles around 1,600. mtchc = (mtchc_score + mtchc_create + mtchc_overall) / 3.' },
  mtchc_score: { definition: 'The Scoring part of mtchc: the possession-weighted average Scoring part (Points / 75 and points above league-average efficiency) of the players he guarded.', unit: 'average z-score', source: MAT, first_season: '2017-18', caveat: 'Low sample under 600 matchup possessions.' },
  mtchc_create: { definition: 'The Creation part of mtchc: the possession-weighted average Creation part (Assist %, potential assists, assist points created, time of possession) of the players he guarded.', unit: 'average z-score', source: MAT, first_season: '2017-18', caveat: 'Time of possession is left out of 2024-25 and 2025-26, when the NBA published it broken. Assist points created are left out of 2024-25, whose free-throw assists are missing. Low sample under 500 matchup possessions.' },
  mtchc_overall: { definition: 'The Overall part of mtchc: the possession-weighted average Overall part (Offensive BPM and on-ball gravity, net of Scoring) of the players he guarded. Here so the total can be rebuilt from its parts; it is not on the page.', unit: 'average z-score', source: `${MAT}; OBPM from Basketball Reference; gravity from NBA.com Inside the Game, 2025-26 on`, first_season: '2017-18', caveat: 'Settles slowly: low sample under 1,200 matchup possessions.' },
  mhunt: { definition: 'Isolation targeting vs expected: Synergy isolation possessions he defended minus the isolations the players he guarded would produce (their own isolation rate across the season, pulled toward players like him, times the possessions he guarded them, scaled each season so the league adds up), per 100 matchup possessions. Positive: isolated more than his assignments explain (hunted); negative: avoided.', unit: 'isolations per 100 matchup possessions, vs expected', source: `NBA.com stats (stats.nba.com) Synergy play types (isolation, offense and defense) and ${MAT}`, first_season: '2017-18', caveat: 'A context stat, not a rating: stable season to season, but in our testing it does not predict better team defense (if anything, more-hunted defenders had slightly better on/off). Not in 2023-24 (the NBA\'s isolation-defense table is missing 35 regular defenders). In a season in progress it stays empty until no more than 10% of qualified defenders are missing from that table (pipeline/basketball/hunt.py GATE). mhunt_note "floor": under Synergy\'s 10-isolation floor, valued at 9 faced, so the real number is at most this; "not_tracked": left out of Synergy\'s isolation table, no value. Low sample under 1,100 matchup possessions; settles around 3,000.' },
  mhunt_faced: { definition: 'Synergy isolation possessions he defended per 100 matchup possessions (9 for a defender under Synergy\'s 10-isolation floor).', unit: 'isolations per 100 matchup possessions', source: 'NBA.com stats (stats.nba.com) Synergy play types (isolation defense)', first_season: '2017-18', caveat: 'mhunt = mhunt_faced − mhunt_exp. Not in 2023-24, nor in a season in progress until Synergy\'s isolation table covers 90% of qualified defenders. Low sample under 1,400 matchup possessions.' },
  mhunt_exp: { definition: 'The isolations the players he guarded would produce per 100 of his matchup possessions, from how often they isolate everyone.', unit: 'isolations per 100 matchup possessions', source: `NBA.com stats (stats.nba.com) Synergy play types (isolation offense) and ${MAT}`, first_season: '2017-18', caveat: 'Not in 2023-24, nor in a season in progress until Synergy\'s isolation table covers 90% of qualified defenders. Low sample under 500 matchup possessions.' },
  mhunt_note: { definition: 'Why mhunt is a bound or missing for this player-season: "floor" (under Synergy\'s 10-isolation floor, valued at its bound) or "not_tracked" (not in Synergy\'s isolation table). Null otherwise.', unit: 'text', source: 'NBA Savant (pipeline/basketball/hunt.py)', first_season: '2017-18', caveat: 'Set only where it applies.' },
  matchup_poss: { definition: 'Matchup possessions: the partial possessions he spent guarding someone, the sample behind mtch and mtchc.', unit: 'possessions', source: MAT, first_season: '2017-18', caveat: 'A possession is shared among the defenders who guarded the ball handler or shooter, so the partial possessions add up to five per team possession.' },
}
export const EXTRA = {
  'nba.player_seasons': {
    row: 'player-season (NBA Savant)',
    note: "NBA Savant's player-seasons as the page holds them (public/savant-data.json and savant-current.json): pos is the page's position group (Guard, Wing, Forward or Center; three groups, with Big for both, until NBA Savant 2.12.0 in Dec 2026), qualified the page's flag (20+ games at 15+ minutes), and ppg/rpg/apg/mpg its per-game line. mtch, mtchc, its three parts and matchup_poss are the page's matchup-difficulty stats, and mhunt, its two parts and mhunt_note its isolation targeting (a context stat), 2017-18 on (null before, and for a player who guarded no one). rapm3 is 3-year RAPM (2005-06 on) and rapm1 Season RAPM (2003-04 on), with their halves (orapm, drapm), 90% ranges (_moe) and possessions (_poss). The dictionary defines each. Join to nba.player_games on season and player_id.",
    dictionary: DICTIONARY,
    seasons: async () => {
      const d = readJson('savant-data.json'), c = readJson('savant-current.json')
      return [...new Set([...d.seasons.filter((s) => d.data[s]), ...c.seasons.filter((s) => c.data[s])])].sort()
    },
    read: async (season) => {
      const d = readJson('savant-data.json'), c = readJson('savant-current.json')
      const src = (c.data[season] || d.data[season])
      const ext = extSeason(season)
      const at = ext ? Object.fromEntries(['mtchc', 'mtchc_score', 'mtchc_create', 'mtchc_overall', 'mhunt', 'mhunt_faced', 'mhunt_exp', ...RAPM_KEYS, ...RAPM_KEYS.map((k) => `${k}_moe`)].map((k) => [k, ext.keys.indexOf(k)])) : {}
      const cell = (p, k) => { const r = ext && (ext.players[String(p.id)] || {}).season; const c = r && at[k] >= 0 ? r[at[k]] : null; return c || null }
      const columns = ['player_id', 'player', 'team', 'pos', 'age', 'exp', 'qualified', 'ppg', 'rpg', 'apg', 'mpg', 'mtch', 'mtchc', 'mtchc_score', 'mtchc_create', 'mtchc_overall', 'matchup_poss', 'mhunt', 'mhunt_faced', 'mhunt_exp', 'mhunt_note',
        ...RAPM_KEYS.flatMap((k) => [k, `${k}_moe`]), 'rapm3_poss', 'rapm1_poss']
      const rows = (src.players || []).map((p) => [p.id, p.name, p.team ?? null, p.pos ?? null, p.age ?? null, p.exp ?? null, p.qualified === true, p.line?.ppg ?? null, p.line?.rpg ?? null, p.line?.apg ?? null, p.line?.mpg ?? null,
        p.m?.mtch?.season?.v ?? null, cell(p, 'mtchc')?.[0] ?? null, cell(p, 'mtchc_score')?.[0] ?? null, cell(p, 'mtchc_create')?.[0] ?? null, cell(p, 'mtchc_overall')?.[0] ?? null,
        cell(p, 'mtchc')?.[1] ?? p.m?.mtch?.season?.n ?? null,
        cell(p, 'mhunt')?.[0] ?? null, cell(p, 'mhunt_faced')?.[0] ?? null, cell(p, 'mhunt_exp')?.[0] ?? null, cell(p, 'mhunt')?.[2] ?? null,
        ...RAPM_KEYS.flatMap((k) => [cell(p, k)?.[0] ?? null, cell(p, `${k}_moe`)?.[0] ?? null]), cell(p, 'rapm3')?.[1] ?? null, cell(p, 'rapm1')?.[1] ?? null])
      return { columns, rows, through: (c.data[season] && c.through) || null }
    },
  },
}

Object.assign(EXTRA, MORE(start))
// International Savant (pipeline/dataroom/intl_tables.mjs): six intl.* tables from public/intl/, every league in one file a season.
Object.assign(EXTRA, INTL())

export const SOURCES = { ...Object.fromEntries(Object.entries(catalog().sports).flatMap(([s, tt]) => Object.keys(tt).map((t) => [`${s}.${t}`, true]))), ...Object.fromEntries(Object.keys(EXTRA).map((k) => [k, true])) }

// The JSON a season of a site table is copied from, as a checksum of its contents (not of the gzip): how a later
// run sees that a past season's file changed under the same row count (a GM Savant rebuild re-grades every season).
// null where the rows are not one file on the site (release-hosted tables, CBB Savant's per-team files, EXTRA).
export function sourceSha(sport, table, season) {
  const e = (catalog().sports[sport] || {})[table]
  if (!e || e.hosting !== 'site' || !['gms', 'contracts', 'bcs', 'cbcs'].includes(e.source) || EXTRA[`${sport}.${table}`]) return null
  const base = path.join(PUB, e.source, 'data', table.replace(/^coaching_/, ''), `${season}.json`)
  const f = existsSync(base + '.gz') ? base + '.gz' : existsSync(base) ? base : null
  if (!f) return null
  const b = readFileSync(f)
  return createHash('sha256').update(f.endsWith('.gz') ? gunzipSync(b) : b).digest('hex')
}

// Ids kept as text because most are too long for a number to hold exactly (B397: ESPN's 18-digit college football play
// ids). The builder stores them as VARCHAR, and orders by them as the whole numbers they spell (parquet.mjs).
export const TEXT_IDS = { 'cfb.plays': ['play_id'] }

// Whether a table's seasons live in the release (not on the site, not built here from other tables).
export const releaseHosted = (sport, table) => !EXTRA[`${sport}.${table}`] && ((catalog().sports[sport] || {})[table] || {}).hosting === 'release'

// The same for a season of a release-hosted table (B487): the catalog names each published file with its checksum, so a
// season whose file was replaced shows without a download. null for every other table, and where the catalog has none.
export function releaseSha(sport, table, season) {
  if (!releaseHosted(sport, table)) return null
  return ((((catalog().sports[sport] || {})[table] || {}).seasons || {})[season] || {}).sha256 || null
}

export function sourceFor(sport, table) {
  if (EXTRA[`${sport}.${table}`]) return EXTRA[`${sport}.${table}`]
  const entry = (catalog().sports[sport] || {})[table]
  if (!entry) throw new Error(`No Data Room table ${sport}.${table}. Tables: ${Object.keys(SOURCES).join(', ')}`)
  const seasons = async () => Object.keys(entry.seasons || {}).sort()
  if (sport === 'cbb' && PER_TEAM.has(table)) {
    return {
      seasons,
      async read(season) {
        const { D, CB } = await start()
        const teams = await CB.teamList()
        let columns = null
        const rows = []
        let through = null
        for (const [id, name] of teams) {
          let t
          try { t = await D.readTable(sport, table, season, id) } catch { continue }   // no file for that team-season
          if (!columns) columns = ['team_id', 'team', ...t.columns]
          for (const r of t.rows) rows.push([id, name, ...r])
          if (t.through && (!through || t.through > through)) through = t.through
        }
        if (!columns) throw new Error(`cbb ${table} ${season}: no team files`)
        return { columns, rows, through }
      },
    }
  }
  const textIds = TEXT_IDS[`${sport}.${table}`]
  return {
    seasons,
    ...(textIds ? { types: Object.fromEntries(textIds.map((c) => [c, 'VARCHAR'])) } : {}),
    async read(season) {
      const { D } = await start()
      // fetched and checked before the read (a download is not raced against the reader's 15-second wait)
      if (entry.hosting === 'release') await ensurePublished(sport, table, season)
      const t = await D.readTable(sport, table, season)
      return { columns: t.columns, rows: t.rows, through: t.through || null }
    },
  }
}
