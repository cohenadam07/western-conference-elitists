// Check for the NFL Savant section of the AI connector: the files the build writes
// (scripts/lib/savant-api-football.mjs) and the tools that read them (api/_football.js).
//
//   node --test tools/savant-football/check.mjs
//
// The files exist so that a machine can quote the number a fan sees on an NFL Savant
// card. So the first question is not "does the slicer agree with itself" but "does it agree
// with the page". This lifts the page's own code out of public/football-savant.html —
// mergeData, prepData, poolVals, pctOf, panelWorthIt, and the functions that actually draw a
// card's bars (panelHTML, groupBlocks, barRow) — and runs it in a sandbox over the real data
// files. Every player-season's panels are rendered by the page's code, the percentile and the
// printed value are read off the HTML it produces, and both are compared with what the
// slicer wrote and with how the tool prints it. The all-time percentile, the profile score,
// the peak season and the pool sizes are compared the same way.
//
// Then the tools: every player-season's profile is fetched through api/_football.js from a
// local port and compared with the files; names are matched the way people type them; and
// the questions that cannot be answered come back saying what to try.
//
// If someone changes how the page ranks players, this fails until the slicer follows. If the
// page is restructured so a function can no longer be found, it fails with the name of the
// missing piece. Either way: fix the slicer or the section, do not relax the check.
//
// No network, no keys, no dependencies. It reads a 44 MB file and renders fifty thousand
// cards, so it takes a minute or so.

import { after, before, test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import http from 'node:http'
import { mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import vm from 'node:vm'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { z } from 'zod'
import { BASE, buildFootballApi, footballThrough, mergeData, readCoaching, writeFootballApi } from '../../scripts/lib/savant-api-football.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const PUBLIC = path.join(ROOT, 'public')
// bytes on disk; Vercel keeps ~40 deployments, so every MB costs 40. Raised from 15 MB in
// Oct 2026 for what the Leaderboard Builder, the team page and career mode need: off-card
// stats, team tables and rosters (about 1.5 MB) and the career files (about 4.5 MB).
const BUDGET = 23 * 1048576

const html = readFileSync(path.join(PUBLIC, 'football-savant.html'), 'utf8')
const commas = (n) => Number(n).toLocaleString('en-US')
const sha = (text) => createHash('sha256').update(text).digest('hex')

// MEMORY. The archive is 44 MB of JSON, and the built files are bigger still as objects, so
// this is careful about what it holds. Everything is loaded on first use rather than at the
// top of the file, so that the first test (writing to disk, which has to parse the archive
// again by itself) runs and finishes before any of it exists. And the built files are kept
// as the text that gets published, with one season parsed at a time.
let archive
let current
let json      // what the slicer builds, as published: { meta, players, seasons: { year: text } }
let meta      // meta.json, parsed
let index     // players.json, parsed
let metricOf
let page      // the page's own code, in a sandbox, over the same data
let seasons
function load() {
  if (json) return
  archive = JSON.parse(readFileSync(path.join(PUBLIC, 'football-savant-data.json'), 'utf8'))
  current = JSON.parse(readFileSync(path.join(PUBLIC, 'football-savant-current.json'), 'utf8'))
  // The slicer leaves its inputs alone, so the same parsed files then go to the page's own
  // mergeData, which does not.
  // `through` as the writer finds it (the newest game in the data, Nov 2026)
  const built = buildFootballApi({ data: archive, current, html, through: footballThrough(PUBLIC, current), coaching: readCoaching(PUBLIC) })
  json = {
    meta: JSON.stringify(built.meta),
    players: JSON.stringify(built.players),
    seasons: Object.fromEntries(Object.entries(built.seasons).map(([s, body]) => [s, JSON.stringify(body)])),
  }
  // Read back from the text, because that is what a reader gets (a -0 is a plain 0 in a file).
  meta = JSON.parse(json.meta)
  index = JSON.parse(json.players)
  metricOf = new Map(meta.metrics.map((m) => [m.key, m]))
  page = loadPage(archive, current)
  seasons = [...page.data.seasons] // a copy: arrays made inside the sandbox belong to another realm
}

// One season's file, parsed. The last two are kept; the tests walk season by season.
const parsed = []
function seasonFile(season) {
  let hit = parsed.find((x) => x.season === season)
  if (!hit) {
    assert.ok(json.seasons[season], `no season file for ${season}`)
    hit = { season, file: JSON.parse(json.seasons[season]) }
    parsed.unshift(hit)
    parsed.length = Math.min(parsed.length, 2)
  }
  return hit.file
}

// ---- lifting the page's code ---------------------------------------------------------

// Index of the bracket that closes the one at `open`, skipping strings, comments and regular
// expressions (the page's esc() has a quote inside one). A slash starts a regular expression
// when what came before it cannot end a value.
function closing(src, open) {
  const pairs = { '{': '}', '[': ']', '(': ')' }
  const stack = []
  let prev = ''
  for (let i = open; i < src.length; i++) {
    const ch = src[i]
    if (ch === '"' || ch === "'" || ch === '`') {
      for (i++; i < src.length && src[i] !== ch; i++) if (src[i] === '\\') i++
    } else if (ch === '/' && src[i + 1] === '/') {
      i = src.indexOf('\n', i)
      if (i < 0) break
      continue
    } else if (ch === '/' && src[i + 1] === '*') {
      i = src.indexOf('*/', i) + 1
      if (i < 1) break
      continue
    } else if (ch === '/' && '(,=:[!&|?{};'.includes(prev)) {
      for (let cls = false, j = i + 1; j < src.length; j++) {
        if (src[j] === '\\') j++
        else if (src[j] === '[') cls = true
        else if (src[j] === ']') cls = false
        else if (src[j] === '/' && !cls) { i = j; break }
      }
    } else if (pairs[ch]) stack.push(pairs[ch])
    else if (ch === stack[stack.length - 1]) { stack.pop(); if (!stack.length) return i }
    if (!/\s/.test(ch)) prev = src[i]
  }
  return -1
}

function grabFunction(name) {
  const at = html.search(new RegExp(`\\bfunction\\s+${name}\\s*\\(`))
  assert.ok(at >= 0, `the page no longer has function ${name}()`)
  const end = closing(html, html.indexOf('{', html.indexOf(')', at)))
  assert.ok(end > at, `could not read function ${name}() out of the page`)
  return html.slice(at, end + 1)
}

// `var NAME=<literal>;` — an object or array that may run over several lines.
function grabVar(name) {
  const at = html.search(new RegExp(`(^|\\n)var\\s+${name}\\s*=\\s*[{\\[]`))
  assert.ok(at >= 0, `the page no longer has var ${name}`)
  const open = at + html.slice(at).search(/[{[]/)
  const end = closing(html, open)
  assert.ok(end > open, `could not read var ${name} out of the page`)
  return `${html.slice(html.indexOf('var', at), end + 1)};`
}

// A whole line, found by how it starts. Used for the one-line state declarations, so the
// sandbox starts from the page's own defaults rather than from a copy of them.
function grabLine(start) {
  const at = html.indexOf(`\n${start}`)
  assert.ok(at >= 0, `the page no longer has a line starting "${start}"`)
  return html.slice(at + 1, html.indexOf('\n', at + 1))
}

const FUNCTIONS = [
  '_norm', 'nameAlts', 'miss', 'esc', 'prepData', 'seasonPlayers', 'rowFor', 'seasonsOf', 'yearOf', 'eraOK',
  'cohortKey', 'inCohort', 'bandOK', 'expBucket', 'isLive', 'isEst', 'estOn', 'baseMode', 'STATIC_ROW', 'poolVals',
  'eraOf', 'teamName', 'teamAbbr', 'isSupplemental', 'roleSpot', 'roleLabel',
  'formKey', 'formData', 'formPool', 'paceData', 'pacePool', 'posStat', 'posMean', 'regressed', 'estValue', 'estPool',
  'pctRaw', 'pctOf', 'mix', 'rampAt', 'colorAt', 'blockBar',
  'inFt', 'signed', 'fmt', 'ordinal', 'thrFor', 'sampleOf', 'isCareer', 'careerHigh', 'statBtn', 'barRow',
  'rowFor_metric', 'groupBlocks', 'notYet', 'panelHTML', 'commas', 'poolCount', 'profileScore',
  'careerArc', 'liveWeek', 'yr2', 'panelWorthIt', 'mergeData', 'posWord', 'searchHits',
  'teamGamesOf', 'heavyUse', 'hasValue', 'rankedAt', 'valueParts', 'valueWhy', 'allSavantTeams', 'astPick',
]

// The page's code and the globals it reads, wrapped so nothing leaks. Nothing here touches
// the document: the functions that draw a panel return HTML as a string.
const loadPage = (archiveData, currentData) => vm.runInNewContext(`(function (ARCHIVE, CURRENT) {
  ${grabLine('var SUPP_FIRST=')}
  ${grabLine('var DATA=null')}
  ${grabLine('var cur=null')}
  ${grabLine('var baseline=')}
  ${grabLine('var formWin=')}
  ${grabLine('var expRef=')}
  ${grabLine('var FORM=')}
  ${grabLine('var PACE=')}
  ${grabLine('var NO_CARRY=')}
  ${grabLine('var MEAN_CACHE=')}
  ${grabVar('ROLE_WORD')}
  ${grabVar('ROLE_OK')}
  ${grabLine('var ROLE_STARTERS=')}
  ${grabLine('var KNOWN_AS=')}
  ${grabLine('var AWARD_GROUP=')}
  ${grabLine('var ESTPOOL_CACHE=')}
  ${grabVar('NICK_GROUPS')}
  ${grabLine('var NICK=')}
  ${html.slice(html.indexOf('NICK_GROUPS.forEach('), html.indexOf('function nameAlts('))}
  ${grabLine('var cohortMode=')}
  ${grabLine('var bandOn=')}
  ${grabLine('var cmp=')}
  ${grabLine('var SEASON_HAS=')}
  ${grabLine('var POOL_CACHE=')}
  ${grabLine('var BLOCKS=')}
  ${grabLine('var CAREER=')}
  ${grabLine('var ARC_CACHE=')}
  ${grabLine('var PANEL_FLOOR=')}
  ${grabVar('SIDE')}
  ${grabVar('RAMP')}
  ${grabVar('STATLINE')}
  ${grabVar('CTOT')}
  ${grabVar('GAPS_BY_POS')}
  ${grabVar('COHORT_WORD')}
  ${grabVar('AST')}
  ${grabVar('AST_PEERS')}
  ${grabLine('var AST_RANK=')}
  ${grabVar('AX_PLAIN')}
  ${FUNCTIONS.map(grabFunction).join('\n  ')}
  // Career mode is out of scope; these are only ever reached through it.
  function careerRow() { throw new Error('career row asked for'); }
  function careerPool() { throw new Error('career pool asked for'); }
  var defaults = { baseline: baseline, cohortMode: cohortMode, bandOn: bandOn, compare: cmp.length };
  DATA = mergeData(ARCHIVE, CURRENT);
  prepData();
  return {
    data: DATA, cfg: CFG, defaults: defaults, cohortWord: COHORT_WORD, gaps: GAPS_BY_POS, floors: PANEL_FLOOR,
    mergeData: mergeData, miss: miss, fmt: fmt, pctOf: pctOf, poolCount: poolCount, notYet: notYet,
    panelWorthIt: panelWorthIt, seasonsOf: seasonsOf, names: NAMES,
    // One player-season on screen, the way selectPlayer()/setSeason() leave things.
    show: function (p, season) { cur = p; curId = p.id; curSeason = season; },
    panel: function (group, pos) { return panelHTML(group, pos, ''); },
    rankAgainst: function (v) { baseline = v; POOL_CACHE = {}; },
    pool: function (key, pos, season) { return poolVals(key, pos, season); },
    thrFor: thrFor, search: function (q) { return searchHits(q).map(function (e) { return e.name; }); },
    // The second mark on a hollow bar: [where the number is likely to settle, its percentile
    // among everyone's estimates], or null when the page draws none.
    settle: function (p, key, season) {
      // barRow()'s own test for drawing it: a hollow bar, in the one view the mark means something
      var m = MBY[key], e = (!sampleOf(p, m).ok && estOn(season)) ? regressed(p, m, season) : null;
      return e ? [e.v, pctOf(e.v, estPool(key, p.pos, season), m.lower)] : null;
    },
    // what the page calls his team that season, and what its depth-chart badge says
    isSupplemental: function (p) { return isSupplemental(p); },
    teamAbbr: function (t, season) { return t ? teamAbbr(t, String(season)) : null; },
    role: function (p, season) { curSeason = season; return roleLabel(p); },
    roleSpot: roleSpot, nickGroups: NICK_GROUPS, roleStarters: ROLE_STARTERS,
    score: function (id, season) { return profileScore(id, season); },
    // Savant value: the page's ranking at a position, and where one man's value came from
    ranked: function (season, pos) { return rankedAt(String(season), pos); },
    valueParts: function (p) { return valueParts(p); },
    // the landing page's All-Savant Team: [1st team, 2nd team], each { off, def, st, line }
    allSavant: function (season) { return allSavantTeams(String(season)); },
    arc: function (id) { return careerArc(id); },
  };
})`)(archiveData, currentData)

// What the page's panel HTML says, row by row.
// The tag is plain text, plus one <span> when the row is an in-season estimate ("est.").
const ROW = /<div class="row (un)?" data-k="([^"]+)"[^>]*>.*?<div class="tag">((?:[^<]|<span[^>]*>[^<]*<\/span>)*)<\/div>.*?<div class="pct">([^<]*)<\/div><div class="rv">([^<]*)<\/div>/g
const unesc = (s) => s.replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
function drawn(p, season) {
  page.show(p, season)
  const panels = (page.cfg.panels[p.pos] || ['ctx']).filter((g) => page.panelWorthIt(g, p, p.pos))
  const rows = []
  for (const g of panels) {
    for (const r of page.panel(g, p.pos).matchAll(ROW)) {
      rows.push({ key: r[2], low: r[1] === 'un', tag: r[3].replace(/<[^>]*>/g, ''), est: r[3].includes('class="esttag"'),
        pct: r[4] === '·' ? null : +r[4], shown: unesc(r[5]) })
    }
  }
  return { panels, rows }
}

// ---- 0. the files on disk -------------------------------------------------------------

// Runs first, and on its own: see load(). It keeps a fingerprint of every file it wrote; a
// later test holds them against what the slicer builds in memory.
let disk
test('the files are written to disk, gzipped where they should be, under the size budget', () => {
  const dist = mkdtempSync(path.join(os.tmpdir(), 'savant-football-'))
  try {
    const r = writeFootballApi({ publicDir: PUBLIC, dist })
    const root = path.join(dist, BASE)
    assert.deepEqual(readdirSync(root).sort(), ['careers', 'coaches.json', 'meta.json', 'players.json', 'seasons'])
    const written = readdirSync(path.join(root, 'seasons')).sort()
    for (const f of written) assert.match(f, /^\d{4}\.json\.gz$/, 'season file names must fit the rewrite pattern')
    const careers = readdirSync(path.join(root, 'careers')).sort()
    for (const f of careers) assert.match(f, /^([A-Z]{1,3}\.json\.gz|where\.json)$/, 'career file names must fit the rewrite pattern')
    assert.ok(careers.includes('where.json') && careers.includes('QB.json.gz'))
    disk = {
      meta: sha(readFileSync(path.join(root, 'meta.json'), 'utf8')),
      players: sha(readFileSync(path.join(root, 'players.json'), 'utf8')),
      seasons: Object.fromEntries(written.map((f) => [f.slice(0, 4), sha(gunzipSync(readFileSync(path.join(root, 'seasons', f))).toString('utf8'))])),
    }
    assert.equal(JSON.parse(readFileSync(path.join(root, 'meta.json'), 'utf8')).schema, 1)
    assert.equal(JSON.parse(readFileSync(path.join(root, 'players.json'), 'utf8')).schema, 1)
    // meta.json, players.json and coaches.json (2.3.1: every head coach of a team-season, for the page)
    assert.equal(r.files, written.length + careers.length + 3)
    const coaches = JSON.parse(readFileSync(path.join(root, 'coaches.json'), 'utf8'))
    assert.equal(coaches.schema, 1)
    assert.ok(Object.keys(coaches.seasons).length >= 28)
    assert.match(r.summary, /^[\d,]+ players, [\d,]+ player-seasons, \d+ seasons/)
    console.log(`      ${r.files} files, ${(r.raw / 1048576).toFixed(1)} MB of season data, ${(r.bytes / 1048576).toFixed(2)} MB on disk (budget ${BUDGET / 1048576} MB): ${r.summary}`)
    assert.ok(r.bytes < BUDGET, `the files grew to ${(r.bytes / 1048576).toFixed(1)} MB`)
    assert.ok(r.raw > r.bytes)
  } finally {
    rmSync(dist, { recursive: true, force: true })
  }
})

test('what was written to disk is what the slicer builds, file for file', (t) => {
  if (!disk) return t.skip('the disk test did not run')
  load()
  assert.equal(disk.meta, sha(json.meta), 'meta.json')
  assert.equal(disk.players, sha(json.players), 'players.json')
  assert.deepEqual(Object.keys(disk.seasons).sort(), [...seasons].sort())
  for (const s of seasons) {
    assert.ok(json.seasons[s].startsWith('{"schema":1,'), `seasons/${s}.json: every file carries the schema the loader asks for`)
    assert.equal(disk.seasons[s], sha(json.seasons[s]), `seasons/${s}.json`)
  }
})

// ---- 1. the page ---------------------------------------------------------------------

test('the page still works the way the slicer and the tools assume', () => {
  load()
  // The view a fan lands on: ranked against his position, in his season, no snap-share band.
  assert.deepEqual({ ...page.defaults }, { baseline: 'season', cohortMode: 'pos', bandOn: false, compare: 0 }, 'the page\'s default pool changed')
  // These rules live inline in render() and friends, not in a function that can be lifted, so
  // they are pinned by their text. If one changes, re-read that function before touching this.
  const pinned = [
    ['var pos=p.pos;', 'render() no longer ranks a player at the position on his own row'],
    ["var panels=(CFG.panels[pos]||['ctx']).filter(function(g){ return panelWorthIt(g,p,pos); });", 'how render() picks a card\'s panels changed'],
    ["var q='#p='+encodeURIComponent(curId)+'&s='+curSeason", 'the player link written by syncURL() changed'],
    ['if(!o.p||!PIDX[o.p]) return false;', 'how readURL() reads the player out of the link changed'],
    ['curSeason=(o.s&&(isCareer(o.s)||DATA.seasons.indexOf(o.s)>=0))?o.s:seasonsOf(o.p).slice(-1)[0];', 'how readURL() reads the season out of the link changed'],
    ["var tag=m.layer.toUpperCase()+(smp.ok?'':' · low sample');", 'the low-sample tag in barRow() changed'],
    ['if(!arc.pts.length||arc.pts.length<2){ btn.hidden=true; rail.hidden=true; return; }', 'when the career-arc button shows changed'],
    ["(mine&&mine.score!=null?Math.round(mine.score)+' this year':'this year unranked')", 'how the career-arc button prints the profile score changed'],
    ["'Some charting is published a season at a time, after it ends.'", 'the page\'s wording for stats not charted yet changed'],
    ["return 'Ranked against '+commas(poolCount(pos))+' qualified '+who+' '+when", 'the pool caption in cohortNote() changed'],
    ["? 'across every season each stat has existed'", 'the all-time pool caption in cohortNote() changed'],
    ['wk=top.week, wp=top.weekPlaying;', 'how the page reads the week of a season in progress changed'],
    [':((cur&&cur.comps)?cur.comps:null);', 'how renderComps() reads statistical comps changed'],
    ['fl=(cur&&cur.wflaws&&cur.wflaws.length)?cur.wflaws:null;', 'how renderWeak() reads "where he ranks worst" changed'],
    ['cs=(cur&&cur.wcomps&&cur.wcomps.length)?cur.wcomps:null;', 'how renderWeak() reads weakness comps changed'],
    [`var weak=best<=${meta.weakness.lowMatch};`, 'the low-match line under weakness comps changed'],
    // The facts in a profile's first lines, each read off the same field the card reads.
    ["var path=(p.tms&&p.tms.length>1)?p.tms:null;", 'how the card lists a traded player\'s teams changed'],
    ["if(p.exp!=null) meta.push(p.exp===0?'rookie':'year '+(p.exp+1));", 'how the card prints experience changed'],
    ["if(p.age) meta.push('age '+p.age);", 'how the card prints age changed'],
    ['var w=p.rec[0], l=p.rec[1], t=p.rec[2];', 'how the card reads the team record changed'],
    ["ordSuffix(a.r)+' in the NFL in ')+a.s+when)", 'how the card prints league ranks changed'],
    [":'Drafted '+(p.dy||'')+' — round '+p.dr+', pick '+(p.dp||'?'))+(p.dt?' by '+p.dt:''))", 'how the card prints the draft pick changed'],
    ["function isSupplemental(p){ return !!SUPP_FIRST[p.id]||(p.dr>1&&p.dp>0&&p.dp<=20); }", 'which picks the card calls supplemental changed'],
    ["esc(\"This week's injury report (week \"+p.inj.wk+'): '+p.inj.st", 'how the card prints the injury report changed'],
    ["cell('Height',inFt(m.ht)); cell('Weight',miss(m.wt)?'—':Math.round(m.wt));", 'how the card prints height and weight changed'],
    ["var title=smp.ok?'':('Only '+Math.round(smp.n)+' '+(CFG.denoms[m.den]||m.den)+' — below the '", 'what a low-sample bar says about its sample changed'],
  ]
  for (const [text, why] of pinned) assert.ok(html.includes(text), why)
})

test('the two data files are merged the way the page merges them', () => {
  load()
  assert.deepEqual(meta.seasons, [...seasons], 'season list')
  assert.equal(meta.latestSeason, seasons[0])
  const top = page.data.data[seasons[0]]
  assert.deepEqual(meta.live, top.week ? { season: seasons[0], week: top.week, weekPlaying: top.weekPlaying || null } : null, 'the season in progress')
  for (const s of seasons) {
    const block = page.data.data[s]
    assert.equal(seasonFile(s).week, block.week || null, `${s}: week`)
    assert.equal(seasonFile(s).players.length, block.players.length, `${s}: player count`)
    // The season in progress must be the twice-daily file's, not the archive's stale copy.
    const fromCurrent = current.data[s] === block
    assert.equal(seasonFile(s).generated, fromCurrent ? current.generated : archive.generated, `${s}: which file it came from`)
  }
  // Day to day the twice-daily file is the newer of the two and its season wins. For the
  // few hours between a full rebuild of the archive and the refresh that follows it, the
  // archive is the newer one and wins instead: that is the rule working, not a fault.
  const currentIsNewer = !archive.generated || !current.generated || current.generated >= archive.generated
  for (const s of Object.keys(current.data)) {
    const want = currentIsNewer || !archive.data[s]
    assert.equal(page.data.data[s] === current.data[s], want, `${s}: the ${want ? 'twice-daily file' : 'archive'} is the newer and should be the one on the page`)
  }
  assert.equal(meta.generated, currentIsNewer ? current.generated : archive.generated)

  // The same rule on small made-up files, including the cases the real ones do not reach.
  const cfgA = { ...archive.cfg, tag: 'A' }
  const cfgB = { ...archive.cfg, tag: 'B' }
  const a = (generated, cfg = cfgA) => ({ generated, cfg, data: { 2024: { players: [], tag: 'a24' }, 2025: { players: [], tag: 'a25' } } })
  const b = (generated, cfg = cfgB) => ({ generated, cfg, data: { 2025: { players: [], week: 3, tag: 'b25' }, 2026: { players: [], tag: 'b26' } } })
  const cases = [
    [a('2026-09-01'), b('2026-10-01')],   // the usual: the current file is newer
    [a('2026-10-01'), b('2026-09-01')],   // a stale current file must not paper over the archive
    [a('2026-10-01'), b('2026-10-01')],   // a tie goes to the current file
    [a(undefined), b('2026-09-01')],
    [a('2026-10-01'), b(undefined)],
    [a('2026-10-01', undefined), b('2026-09-01')],
    [a('2026-10-01'), null],
    [a('2026-10-01'), { generated: '2026-11-01' }],
  ]
  for (const [base, cur] of cases) {
    const mine = mergeData(base, cur)
    const theirs = page.mergeData(structuredClone(base), structuredClone(cur))
    const where = `${base.generated} + ${cur && cur.generated}`
    assert.deepEqual(mine.seasons, [...(theirs.seasons || Object.keys(theirs.data).sort((x, y) => +y - +x))], `${where}: seasons`)
    for (const s of mine.seasons) assert.equal(mine.data[s].tag, theirs.data[s].tag, `${where}: season ${s}`)
    assert.equal((mine.cfg || {}).tag, (theirs.cfg || {}).tag, `${where}: stat table`)
  }
})

test('every bar on every card matches the page: which stats, the value as printed, both percentiles, the low-sample mark', async () => {
  load()
  const { display } = await import('../../api/_football.js')
  let cards = 0
  let bars = 0
  let empty = 0
  let settled = 0
  page.rankAgainst('season')
  for (const season of seasons) {
    const file = seasonFile(season)
    const block = page.data.data[season]
    const rows = new Map(file.players.map((r) => [r.id, r]))
    for (const p of page.data.data[season].players) {
      const row = rows.get(p.id)
      const who = `${season} ${p.name} (${p.id})`
      assert.ok(row, `${who} is missing`)
      assert.equal(row.pos, p.pos, `${who}: position`)
      assert.equal(row.qualified, !!p.qualified, `${who}: qualified`)
      const card = drawn(p, season)
      cards++
      if (!card.rows.length) empty++
      // The same bars, in the same order, and nothing else.
      assert.deepEqual(Object.keys(row.m), card.rows.map((r) => r.key), `${who}: which bars the card has`)
      const off = (page.cfg.panels[p.pos] || ['ctx']).filter((g) => !card.panels.includes(g))
      assert.deepEqual(row.off || [], off, `${who}: panels the page leaves off`)
      for (const r of card.rows) {
        const cell = row.m[r.key]
        const m = metricOf.get(r.key)
        assert.equal(cell[0], p.m[r.key] + 0, `${who} ${r.key}: value`)   // + 0: the source has a few -0
        assert.equal(cell[1], r.pct, `${who} ${r.key}: percentile among ${p.pos} in ${season}`)
        assert.equal((row.low || []).includes(r.key), r.low, `${who} ${r.key}: low-sample mark`)
        assert.equal(r.tag.includes('low sample'), r.low, `${who} ${r.key}: the page's own tag and hollow bar disagree`)
        assert.equal(display(m.unit, cell[0]), r.shown, `${who} ${r.key}: the value as printed`)
        // The "est." tag, and the diamond on a hollow bar: where the number is likely to
        // settle and where that ranks among everyone's estimates. Season in progress only.
        assert.equal((row.est || []).includes(r.key), r.est, `${who} ${r.key}: the in-season estimate tag`)
        const lean = r.low ? page.settle(p, r.key, season) : null
        const mine = (row.settle || {})[r.key]
        if (lean) {
          assert.ok(mine, `${who} ${r.key}: the page marks where it is likely to settle and the file does not`)
          assert.equal(mine[0], lean[0], `${who} ${r.key}: likely to settle near ${lean[0]}, file says ${mine[0]}`)
          // and it prints as the page prints it, whatever the unit rounds to
          assert.equal(savant.display(metricOf.get(r.key).unit, mine[0]), page.fmt(metricOf.get(r.key).unit, lean[0]), `${who} ${r.key}: the estimate prints differently`)
          assert.equal(mine[1], lean[1], `${who} ${r.key}: where the estimate ranks`)
          settled++
        } else assert.equal(mine, undefined, `${who} ${r.key}: the file has an estimate the page does not draw`)
        if (!r.low) assert.equal(mine, undefined, `${who} ${r.key}: an estimate on a settled bar`)
        if (!block.week) assert.ok(!row.settle, `${who}: a finished season has nothing left to settle`)
        if (!block.week && !block.est) assert.ok(!row.est, `${who}: a season with its lineups published has no estimates`)
        bars++
      }
    }
  }

  // The same cards against the page's other baseline, "All-time".
  page.rankAgainst('all')
  let allTime = 0
  for (const season of seasons) {
    for (const row of seasonFile(season).players) {
      for (const key of Object.keys(row.m)) {
        const m = metricOf.get(key)
        const cell = row.m[key]
        assert.equal(cell[2], page.pctOf(cell[0], page.pool(key, row.pos, season), m.lowerIsBetter), `${season} ${row.name} ${key}: all-time percentile among ${row.pos}`)
        allTime++
      }
    }
  }
  page.rankAgainst('season')
  console.log(`      ${commas(cards)} cards rendered by the page's code; ${commas(bars)} bars compared (value, printed value, season percentile, low-sample mark) and ${commas(allTime)} all-time percentiles: ${commas(bars * 4 + allTime)} values; ${commas(settled)} "likely to settle" estimates`)
  if (meta.live) assert.ok(settled > 1000, 'a season is in progress and almost nothing carries an estimate')
  assert.ok(bars > 1000000, 'suspiciously few bars were compared')
  assert.equal(allTime, bars)
  assert.ok(empty < cards / 100, 'suspiciously many cards have no bars')
})

test('profile scores and peak seasons are the page\'s', () => {
  load()
  const rows = new Map(index.players.map((r) => [r[0], r]))
  const arcs = new Map()
  let peaks = 0
  for (const e of page.names) {
    const arc = page.arc(e.id)
    arcs.set(e.id, arc)
    assert.equal(rows.get(e.id)[7], arc.peak ? +arc.peak.season : 0, `${e.name}: peak season`)
    if (arc.peak) peaks++
  }
  let scored = 0
  for (const season of seasons) {
    for (const row of seasonFile(season).players) {
      const arc = arcs.get(row.id)
      const pt = arc.pts.find((x) => x.season === season)
      assert.equal(pt.score, page.score(row.id, season), `${season} ${row.name}: the arc and profileScore() disagree`)
      // The page prints the score on the career-arc button, which it hides for a one-season player.
      const expect = pt.score != null && arc.pts.length >= 2 ? Math.round(pt.score) : undefined
      assert.equal(row.score, expect, `${season} ${row.name}: profile score`)
      if (expect != null) scored++
    }
  }
  console.log(`      ${commas(scored)} profile scores and ${commas(peaks)} peak seasons compared`)
  assert.ok(scored > 20000)
})

test('a count nobody recorded is blank, not zero; a defensive back is ranked at the spot he played that season', () => {
  load()
  // The stat table has a zero for every man's tackles for loss in 2003-2011 and QB hits in
  // 2003-2005. A season where a count is zero for the whole league never recorded it.
  for (const season of seasons) {
    const front = page.data.data[season].players.filter((p) => ['ED', 'DI', 'LB'].includes(p.pos) && p.qualified)
    for (const key of ['tfl', 'hits', 'sk']) {
      const have = front.filter((p) => p.m[key] != null)
      if (!have.length) continue
      assert.ok(have.some((p) => p.m[key] > 0), `${season}: ${key} is zero for all ${have.length} front-seven regulars, which is a blank`)
    }
  }
  // The player file keeps one position per career, the latest. These are the seasons it got wrong.
  const at = (season, name) => page.data.data[season].players.filter((p) => p.name === name).map((p) => p.pos).join()
  for (const [season, name, pos] of [['2017', 'Jalen Ramsey', 'CB'], ['2019', 'Kareem Jackson', 'S'], ['2017', 'Kareem Jackson', 'CB'],
    ['2011', 'Charles Woodson', 'CB'], ['2012', 'Charles Woodson', 'S'], ['2003', 'Ronde Barber', 'CB'],
    ['2003', 'Donovin Darius', 'S'], ['2000', 'Sammy Knight', 'S'], ['2000', 'Ty Law', 'CB']]) {
    assert.equal(at(season, name), pos, `${season} ${name}`)
  }
})

test('Savant value: every qualified man from 2016 on has one, its parts are the page\'s, and the page ranks on it', () => {
  load()
  assert.ok(meta.value && meta.value.parts.QB.length >= 2, 'the glossary explains Savant value and its parts')
  let have = 0, parts = 0
  for (const season of seasons) {
    const file = seasonFile(season)
    const byId = new Map(page.data.data[season].players.map((p) => [p.id, p]))
    let qualified = 0, valued = 0
    for (const row of file.players) {
      const p = byId.get(row.id)
      if (row.qualified) qualified++
      if (!row.m.sav) {
        assert.equal(row.val, undefined, `${season} ${row.name}: parts with no value`)
        continue
      }
      assert.ok(row.qualified, `${season} ${row.name}: a Savant value on a man outside the pools`)
      valued++
      have++
      assert.equal(row.m.sav[0], p.m.sav, `${season} ${row.name}: Savant value`)
      // the page names the parts and sorts them; the file keeps them in the glossary's order
      const defs = meta.value.parts[meta.value.linemen[row.pos] || row.pos]
      const mine = (row.val || []).map((pts, i) => (pts == null ? null : [defs[i].label, pts])).filter(Boolean)
        .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      const theirs = [...page.valueParts(p)].map((x) => [x.label, x.pts]).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
      assert.deepEqual(mine, theirs, `${season} ${row.name}: where his Savant value came from`)
      parts += mine.length
    }
    // a lineman is valued only where a season has blocking numbers for him (2016 on), so
    // before that the page has no one to pick and falls back to the best line as a unit
    if (+season >= 2016) assert.ok(valued >= 0.99 * qualified, `${season}: ${valued} of ${qualified} qualified players have a Savant value`)
    else {
      const line = file.players.filter((r) => ['OT', 'OG', 'OC', 'OL'].includes(r.pos) && r.m.sav)
      assert.equal(line.length, 0, `${season}: ${line.length} linemen valued with no blocking numbers behind them`)
    }
    // the All-Savant Team and the home page read this ranking
    for (const pos of ['QB', 'WR', 'ED', 'CB']) {
      const ranked = [...page.ranked(season, pos)]
      assert.ok(ranked.length >= 8, `${season} ${pos}: only ${ranked.length} ranked`)
      for (let i = 0; i < ranked.length; i++) {
        assert.equal(ranked[i].raw, ranked[i].p.m.sav, `${season} ${pos}: ranked on something other than Savant value`)
        if (i) assert.ok(ranked[i - 1].raw >= ranked[i].raw, `${season} ${pos}: out of order`)
      }
    }
  }
  console.log(`      ${commas(have)} Savant values and ${commas(parts)} parts compared`)
  assert.ok(have > 25000)
})

test('the All-Savant Team, both teams, every season, is the one the page picks', () => {
  load()
  let picks = 0, lines = 0, returners = 0
  for (const season of seasons) {
    const mine = seasonFile(season).allSavant
    const theirs = page.allSavant(season)
    assert.equal(mine.length, 2, `${season}: two teams`)
    const seen = new Map()
    for (let t = 0; t < 2; t++) {
      for (const side of ['off', 'def', 'st']) {
        const a = mine[t][side]
        const b = [...theirs[t][side]]
        assert.deepEqual(a.map((x) => [x.slot, x.id, x.name, x.team]), b.map((x) => [x.slot, x.id, x.name, x.team]),
          `${season} ${t ? '2nd' : '1st'} team ${side}: the picks differ from the page's`)
        for (const x of a) {
          picks++
          if (x.by === 'value') {
            const row = seasonFile(season).players.find((r) => r.id === x.id)
            assert.ok(row && row.m.sav && row.m.sav[0] === x.v, `${season} ${x.name}: picked on a value his card does not show`)
          }
          if (x.by === 'returns') { returners++; assert.ok(x.returns && x.returns.n > 0, `${season} ${x.name}: returner with no returns`) }
          if (x.slot !== 'KR' && x.slot !== 'PR') {
            assert.ok(!seen.has(x.id), `${season} ${x.name}: on both teams`)
            seen.set(x.id, t)
          }
        }
      }
      const L = theirs[t].line
      if (L) {
        lines++
        assert.deepEqual([mine[t].line.team, mine[t].line.sack_rate, mine[t].line.hit_rate, mine[t].line.rush_success],
          [L.tm, L.sackr, L.hitr, L.runsr], `${season}: the line unit`)
      } else assert.equal(mine[t].line, null, `${season}: a line unit the page does not pick`)
    }
  }
  console.log(`      ${commas(picks)} All-Savant picks, ${lines} line units and ${returners} returners compared`)
  assert.ok(picks > 1250)
})

test('pool sizes and stats not charted yet are the page\'s', () => {
  load()
  const positions = Object.keys(page.cfg.posLabel)
  page.rankAgainst('season')
  for (const season of seasons) {
    page.show(page.data.data[season].players[0], season)
    for (const pos of positions) {
      assert.equal(seasonFile(season).pools[pos] || 0, page.poolCount(pos), `${season} ${pos}: pool size`)
      assert.equal(meta.pools[season][pos] || 0, page.poolCount(pos), `${season} ${pos}: pool size in meta`)
      // notYet(): tracked by the era, but nobody in the season has one.
      for (const g of page.cfg.panels[pos]) {
        const mine = meta.metrics.filter((m) => m.group === g && m.positions.includes(pos) && seasonFile(season).notYet.includes(m.key)).map((m) => m.label)
        assert.deepEqual(mine, [...page.notYet(g, pos, season)], `${season} ${pos} ${g}: not charted yet`)
      }
    }
  }
  page.rankAgainst('all')
  for (const pos of positions) assert.equal(meta.pools.all[pos] || 0, page.poolCount(pos), `${pos}: all-time pool size`)
  page.rankAgainst('season')

})

test('the glossary, the positions and the index are consistent with the page and the data', () => {
  load()
  assert.deepEqual(meta.metrics.map((m) => m.key), page.cfg.metrics.map((m) => m.key))
  for (const m of meta.metrics) {
    const src = page.cfg.metrics.find((x) => x.key === m.key)
    assert.equal(m.lowerIsBetter, !!src.lower)
    assert.equal(m.since, src.since)
    assert.equal(m.lowSampleBelow, src.thr || null)
    assert.deepEqual(m.lowSampleBelowByPosition, src.thrp ? { ...src.thrp } : null, `${m.key}: the sample line by position`)
    for (const pos of src.pos) assert.equal((m.lowSampleBelowByPosition || {})[pos] ?? m.lowSampleBelow, page.thrFor(src, pos) || null, `${m.key} ${pos}: the line the page uses`)
    assert.equal(m.estimateInSeason, !!src.est, `${m.key}: the in-season estimate flag`)
    assert.deepEqual(m.positions, [...src.pos])
    assert.ok(meta.units[m.unit], `unit "${m.unit}" has no description`)
    assert.ok(meta.groups[m.group], `group "${m.group}" has no label`)
    assert.ok(!m.den || meta.denoms[m.den], `denominator "${m.den}" has no word`)
  }
  for (const [pos, def] of Object.entries(meta.positions)) {
    assert.equal(def.label, page.cfg.posLabel[pos])
    assert.equal(def.peers, page.cohortWord[pos], `${pos}: the word for its pool`)
    assert.equal(def.cannotSee, page.gaps[pos] || null, `${pos}: what the page cannot see`)
    assert.deepEqual(def.panels, [...page.cfg.panels[pos]])
    assert.deepEqual([def.qualify.den, def.qualify.min], [...page.cfg.qualify[pos]])
  }
  assert.deepEqual(Object.keys(meta.positions), Object.keys(page.cfg.posLabel))
  assert.deepEqual(meta.panelFloor, JSON.parse(JSON.stringify(page.floors)))

  assert.deepEqual(index.cols, ['id', 'name', 'pos', 'team', 'from', 'to', 'seasons', 'peak', 'skip'])
  assert.equal(index.count, page.names.length)
  assert.equal(index.players.length, page.names.length)
  const rows = new Map(index.players.map((r) => [r[0], r]))
  for (const e of page.names) {
    const r = rows.get(e.id)
    assert.ok(r, `${e.name} is not in the index`)
    const mine = page.seasonsOf(e.id)
    const last = e.rows[mine[mine.length - 1]]
    assert.deepEqual([r[1], r[2], r[3]], [last.name, last.pos, last.team || null], `${e.name}: name, position and team of his last season`)
    assert.deepEqual([r[4], r[5], r[6]], [+mine[0], +mine[mine.length - 1], mine.length], `${e.name}: span`)
    const skip = []
    for (let y = +mine[0]; y <= +mine[mine.length - 1]; y++) if (!mine.includes(String(y))) skip.push(y)
    assert.deepEqual(r[8] || [], skip, `${e.name}: missed seasons`)
  }
})

// ---- 2. the tools --------------------------------------------------------------------

const listen = (server) => new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server.address().port)))

// The site's CDN: the three kinds of file, and the homepage for anything else (which is
// what the live catch-all rewrite does, with a 200).
let hits = 0
const cdn = http.createServer((req, res) => {
  hits++
  load()
  const p = decodeURIComponent(req.url).replace(`/${BASE}/`, '')
  const season = p.match(/^seasons\/(\d{4})\.json$/)
  const body = p === 'meta.json' ? json.meta : p === 'players.json' ? json.players : season ? json.seasons[season[1]] : null
  // connection: close, so that no idle socket is left for the next fetch to trip over. (The
  // big loop below goes seconds between fetches, and a kept-alive socket times out in five.)
  if (!body) { res.writeHead(200, { 'content-type': 'text/html', connection: 'close' }); return res.end('<!doctype html><title>WCE</title>') }
  res.writeHead(200, { 'content-type': 'application/json', connection: 'close' })
  res.end(body)
})

let savant
before(async () => {
  process.env.SAVANT_API_ORIGIN = `http://127.0.0.1:${await listen(cdn)}`
  savant = { ...(await import('../../api/_core.js')), ...(await import('../../api/_football.js')) }
})
after(() => cdn.close())

const tool = (name) => savant.tools.find((t) => t.name === name)
const failure = async (args) => {
  try { await savant.playerProfile(args) } catch (e) { return e }
  assert.fail(`${JSON.stringify(args)} should not have an answer`)
}
// A message for the person asking: no stack trace, no file path, no internal address.
const clean = (e, args) => {
  assert.ok(e instanceof savant.SavantError, `${JSON.stringify(args)}: ${e && e.stack}`)
  assert.doesNotMatch(e.message, /ECONNREFUSED|127\.0\.0\.1|localhost|\.m?js\b|\bat .+:\d+|undefined|\[object/, JSON.stringify(args))
  return e.message
}
const cardLink = (id, season) => `https://wcehoops.com/nfl-savant#p=${id}&s=${season}`

test('the section declares its three tools the way the connector expects', () => {
  load()
  assert.deepEqual(savant.tools.map((t) => t.name), ['nfl_search_players', 'nfl_get_player_profile', 'nfl_all_savant_team'])
  for (const t of savant.tools) {
    assert.equal(typeof t.run, 'function')
    assert.ok(t.config.title && t.config.annotations.title, `${t.name}: title`)
    assert.ok(t.config.description.length > 80, `${t.name}: description`)
    for (const k of ['readOnlyHint', 'destructiveHint', 'idempotentHint', 'openWorldHint']) {
      assert.equal(t.config.annotations[k], savant.READ_ONLY[k], `${t.name}: ${k}`)
    }
    for (const [k, shape] of Object.entries(t.config.inputSchema)) assert.ok(shape.description, `${t.name}.${k}: described`)
    assert.ok(Object.keys(t.config.outputSchema).length, `${t.name}: output schema`)
  }
  // What the descriptions and the `group` input promise has to stay true of the data.
  assert.equal(meta.seasons[meta.seasons.length - 1], '1999', 'the descriptions say 1999')
  assert.deepEqual(Object.values(savant.GROUPS).sort(), Object.keys(meta.groups).sort(), 'the group input and the page\'s panels differ')
  assert.deepEqual(meta.caveats.lineGames, { positions: ['OL', 'OT', 'OG', 'OC'], before: 2013 }, 'the lineman caution')

  // Inputs are bounded: sample inputs pass, out-of-range ones are refused by the schema.
  const search = z.object(tool('nfl_search_players').config.inputSchema)
  const profile = z.object(tool('nfl_get_player_profile').config.inputSchema)
  assert.deepEqual(search.parse({ query: '  Mahomes ' }), { query: 'Mahomes', limit: 10 })
  assert.deepEqual(profile.parse({ player: 'Lamar Jackson' }), { player: 'Lamar Jackson', group: 'all' })
  assert.deepEqual(profile.parse({ player: '00-0034796', season: '2024', group: 'rushing' }), { player: '00-0034796', season: '2024', group: 'rushing' })
  for (const g of Object.keys(savant.GROUPS)) assert.ok(profile.safeParse({ player: 'x', group: g }).success, g)
  for (const bad of [{ query: 'x' }, { query: 'a'.repeat(81) }, { query: 'Mahomes', limit: 0 }, { query: 'Mahomes', limit: 26 }, { query: 'Mahomes', limit: 2.5 }, {}]) {
    assert.ok(!search.safeParse(bad).success, JSON.stringify(bad))
  }
  for (const bad of [{ player: '' }, { player: 'a'.repeat(81) }, { player: 'x', group: 'defense' }, { player: 'x', season: '2024-2025-2026' }, { season: '2024' }]) {
    assert.ok(!profile.safeParse(bad).success, JSON.stringify(bad))
  }
})

test('a profile says what the files say, for every player in every season, and fits its declared shape', async () => {
  load()
  const shape = z.object(tool('nfl_get_player_profile').config.outputSchema).strict()
  const lineman = meta.caveats.lineGames
  let profiles = 0
  let cells = 0
  let longest = { length: 0 }
  for (const season of meta.seasons) {
    const file = seasonFile(season)
    const source = new Map(page.data.data[season].players.map((p) => [p.id, p]))
    for (const row of file.players) {
      const { structured: s, text } = await tool('nfl_get_player_profile').run({ player: row.id, season, group: 'all' })
      const who = `${season} ${row.name} (${row.id})`
      profiles++
      shape.parse(s)
      const pos = meta.positions[row.pos]
      assert.deepEqual([s.player.id, s.player.name, s.player.position_code, s.player.position, s.player.qualified, s.season],
        [row.id, row.name, row.pos, pos.label, row.qualified, season], who)
      assert.deepEqual(s.pools, { position_label: pos.peers, season: file.pools[row.pos] || 0, all_time: meta.pools.all[row.pos] || 0 }, `${who}: pools`)
      // Every bar in the file is in the profile, in the card's order, and nothing else is.
      assert.deepEqual(s.stats.map((x) => x.key), Object.keys(row.m), `${who}: stat list`)
      for (const x of s.stats) {
        const cell = row.m[x.key]
        const m = metricOf.get(x.key)
        const isLow = (row.low || []).includes(x.key)
        assert.deepEqual([x.value, x.season_percentile, x.all_time_percentile, x.low_sample, x.lower_is_better],
          [cell[0], cell[1], cell[2], isLow, m.lowerIsBetter], `${who} ${x.key}`)
        const need = (m.lowSampleBelowByPosition || {})[row.pos] ?? m.lowSampleBelow
        assert.deepEqual(x.sample, isLow ? { have: row.d[m.den], needed: need, of: meta.denoms[m.den] } : null, `${who} ${x.key}: sample`)
        assert.equal(x.estimate, (row.est || []).includes(x.key), `${who} ${x.key}: the estimate mark`)
        const lean = (row.settle || {})[x.key]
        assert.deepEqual(x.likely_to_settle, lean ? { value: lean[0], display: savant.display(m.unit, lean[0]), percentile: lean[1] } : null, `${who} ${x.key}: likely to settle`)
        cells++
      }
      const untracked = pos.panels.flatMap((g) => meta.metrics.filter((m) => m.group === g && m.positions.includes(row.pos) && +season < m.since).map((m) => m.key))
      assert.deepEqual(s.not_tracked.map((m) => m.key), untracked, `${who}: not tracked`)
      assert.ok(s.not_tracked.every((m) => !row.m[m.key]), `${who}: a stat is both shown and not tracked`)
      assert.equal(s.profile_score ? s.profile_score.score : undefined, row.score, `${who}: profile score`)

      // The facts in the first lines are the data's own, field for field.
      const p = source.get(row.id)
      // a team is called what the page calls it that season (OAK in 2003, LV in 2023)
      const called = (t) => page.teamAbbr(t, season)
      assert.deepEqual([s.player.team, s.player.age, s.player.experience, s.player.college], [called(p.team), p.age ?? null, p.exp ?? null, p.college || null], `${who}: team, age, experience, college`)
      assert.deepEqual(s.player.teams, (p.tms && p.tms.length > 1 ? p.tms : p.team ? [p.team] : []).map(called), `${who}: teams`)
      assert.deepEqual(s.player.draft, p.dr ? { round: p.dr, pick: p.dp ?? null, year: p.dy ?? null, team: p.dt ?? null, ...(page.isSupplemental(p) ? { supplemental: true } : {}) } : null, `${who}: draft`)
      assert.equal(s.player.undrafted, !p.dr && !!p.udfa, `${who}: undrafted`)
      assert.equal(s.player.height, row.m.ht ? page.fmt('ftin', p.m.ht) : null, `${who}: height`)
      assert.deepEqual(s.team_season, p.rec ? { wins: p.rec[0], losses: p.rec[1], ties: p.rec[2], result: p.po || null, coach: p.coach || null } : null, `${who}: team record`)
      assert.deepEqual(s.league_ranks, (p.acc || []).map((a) => ({ rank: a.r, stat: a.s })), `${who}: league ranks`)
      assert.deepEqual(s.injury, p.inj ? { status: p.inj.st, injury: p.inj.inj || null, week: p.inj.wk ?? null } : null, `${who}: injury report`)
      // The depth-chart badge is the page's: a line in the answer exactly when the page
      // shows a badge, naming the spot only where the page names it, and a place in line
      // only for a man the page says is listed behind the starters.
      const badge = page.role(p, season)
      assert.equal(!!s.player.depth_chart, !!badge, `${who}: a depth-chart line where the page has ${badge ? 'a' : 'no'} badge`)
      assert.equal(/^Depth chart: /m.test(text), !!badge, `${who}: the depth-chart line`)
      if (badge) {
        const spot = page.roleSpot(p)
        const behind = p.role[1] != null && p.role[1] > (page.roleStarters[p.role[0]] || 1)
        assert.deepEqual([s.player.depth_chart.spot, s.player.depth_chart.listed], [spot, behind ? p.role[1] : null], `${who}: depth-chart badge`)
        assert.ok(badge[1].toLowerCase().includes(s.player.depth_chart.at), `${who}: the badge says "${badge[1]}", the answer "${s.player.depth_chart.at}"`)
      }
      assert.equal(s.player.roster_status, p.st || null, `${who}: roster status`)
      assert.equal(/Roster status in the latest week/.test(text), !!p.st, `${who}: the roster status line`)
      assert.ok(s.sample.every((d) => meta.denomCore.includes(d.key)), `${who}: "built on" lists a count that belongs to a single row`)
      for (const d of s.sample) assert.deepEqual([d.value, d.label], [p.d[d.key], page.cfg.denoms[d.key]], `${who}: sample ${d.key}`)
      assert.equal(s.sample[0].key, 'g', `${who}: games come first`)

      // Comps and flaws are the page's own, names and all.
      assert.deepEqual((s.comps || []).map((c) => [c.id, c.name, c.team || '', c.match]), (p.comps || []).map((c) => [c.id, c.name, called(c.team) || '', c.score]), `${who}: comps`)
      assert.deepEqual((s.weakness_comps || []).map((c) => [c.id, c.name, c.team || '', c.match]), (p.wcomps || []).map((c) => [c.id, c.name, called(c.team) || '', c.score]), `${who}: weakness comps`)
      assert.deepEqual((s.weakest || []).map((f) => [f.key, f.percentile]), (p.wflaws || []).map((f) => [f.k, f.pct]), `${who}: where he ranks worst`)

      // The words carry the same thing: the pool by name, the link, and every caution.
      assert.equal(s.url, cardLink(row.id, season))
      assert.ok(text.includes(s.url), `${who}: the text links the card`)
      if (s.stats.length) assert.ok(text.includes(`vs. ${pos.peers}: `), `${who}: the text names the pool`)
      for (const note of s.notes) assert.ok(text.includes(note), `${who}: a note is missing from the text: ${note.slice(0, 60)}`)
      assert.ok(s.notes[0].includes(`qualified ${pos.peers} only`), `${who}: the first note names the pool`)
      assert.equal(/below the qualifying line/.test(text), !row.qualified, `${who}: the unqualified caution`)
      assert.equal(/still being played/.test(text), !!file.week, `${who}: the in-progress caution`)
      if (file.week) {
        assert.ok(text.split('\n')[0].includes(`through week ${file.week}`), `${who}: the first line says through which week`)
        assert.equal(s.in_progress.through_week, file.week)
      } else assert.equal(s.in_progress, null)
      assert.equal(/Caution for offensive linemen/.test(text), lineman.positions.includes(row.pos) && +season < lineman.before, `${who}: the lineman caution`)
      // Each mark is explained exactly when it is in the words: a tag on a full line, or
      // the ~ on a line given in brief. A note about a tag nobody can see is noise.
      assert.equal(/"low sample" marks/.test(text), /[[;] ?low sample: /.test(text), `${who}: the low-sample explanation`)
      assert.equal(/"likely to settle" is an estimate/.test(text), /[[;] ?likely to settle near /.test(text), `${who}: the likely-to-settle explanation`)
      const tagged = /[[;] ?estimate until the lineups are published/.test(text)
      const tilde = /, in brief: [^\n]*~/.test(text)
      assert.equal(/marks a stat worked out from snap counts/.test(text), tagged || tilde, `${who}: the estimate explanation`)
      if (!s.stats.some((x) => x.estimate)) assert.ok(!tagged && !tilde, `${who}: an estimate mark with no estimate`)
      // a returner's panel is "left off" only for a man with some returns and too few
      const returns = (p.d.kr || 0) + (p.d.pr || 0)
      assert.equal(/Left off his card[^\n]*Returns \(/.test(text), (row.off || []).includes('ret') && returns > 0, `${who}: the returns note (${returns} returns)`)
      if (/Left off his card[^\n]*Returns \(/.test(text)) assert.ok(text.includes(`Returns (${returns} return${returns === 1 ? '' : 's'};`), `${who}: the returns count`)
      if ((file.pools[row.pos] || 0) < 2) assert.ok(s.stats.every((x) => x.season_percentile == null) && /shown as n\/a/.test(text), `${who}: an empty pool`)
      if (text.length > longest.length) longest = { length: text.length, who }
    }
  }
  console.log(`      ${commas(profiles)} profiles, ${commas(cells)} stats; the longest answer is ${commas(longest.length)} characters (${longest.who})`)
  assert.equal(profiles, index.players.reduce((n, r) => n + r[6], 0))
  // A running back's card in a season being played is the longest there is: three panels,
  // about a hundred rows, most of them carrying a sample and an estimate.
  assert.ok(longest.length <= 12400, `an answer runs to ${longest.length} characters`)
})

test('the All-Savant Team tool returns the page\'s team for every season, and a profile carries the honour', async () => {
  load()
  const shape = z.object(tool('nfl_all_savant_team').config.outputSchema).strict()
  const input = z.object(tool('nfl_all_savant_team').config.inputSchema)
  assert.deepEqual(input.parse({}), { team: 'both' })
  for (const bad of [{ team: '3' }, { season: 'a'.repeat(13) }]) assert.ok(!input.safeParse(bad).success, JSON.stringify(bad))
  const SIDE = { off: 'offense', def: 'defense', st: 'special_teams' }
  let honours = 0
  for (const season of seasons) {
    const file = seasonFile(season)
    const theirs = page.allSavant(season)
    const { structured, text } = await savant.allSavantTeam({ season })
    shape.parse(structured)
    assert.equal(structured.season, season)
    assert.equal(!!structured.in_progress, !!file.week, `${season}: in progress`)
    for (let t = 0; t < 2; t++) {
      for (const [side, key] of Object.entries(SIDE)) {
        const got = structured.teams[t][key]
        const want = [...theirs[t][side]]
        assert.deepEqual(got.map((x) => [x.slot, x.id, x.name]), want.map((x) => [x.slot, x.id, x.name]), `${season} ${t ? '2nd' : '1st'} ${key}`)
        for (const x of got) {
          assert.ok(text.includes(`${x.slot} ${x.name} (`), `${season}: ${x.name} is in the words`)
          if (x.picked_on === 'savant_value') assert.ok(text.includes(`Savant value ${x.savant_value >= 0 ? '+' : '−'}`), `${season}: value in the words`)
        }
      }
    }
    // one team only
    const one = await savant.allSavantTeam({ season, team: '2' })
    assert.deepEqual(one.structured.teams.map((t) => t.team), ['2nd'])
    // a sample of profiles: everyone on the 1st team's offense and the returners carries the honour
    if (+season % 5 === 1 || season === seasons[0]) {
      for (const [t, team] of [[0, '1st'], [1, '2nd']]) {
        for (const x of [...theirs[t].off.slice(0, 3), ...theirs[t].st]) {
          if (!index.players.some((r) => r[0] === x.id)) continue
          const prof = await savant.playerProfile({ player: x.id, season, group: 'context' })
          assert.ok(prof.structured.all_savant, `${season} ${x.name}: no honour on his profile`)
          assert.ok(prof.structured.all_savant.spots.some((h) => h.team === team && h.slot === x.slot), `${season} ${x.name}: wrong honour`)
          assert.equal(prof.structured.all_savant.final, !file.week)
          assert.match(prof.text, file.week ? /On the All-Savant Team so far/ : /All-Savant Team, \d{4}: /)
          honours++
        }
      }
    }
  }
  // a man who is not on it has no honour
  const nobody = seasonFile('2024').players.find((r) => r.qualified && r.pos === 'QB' && !page.allSavant('2024').some((t) => [...t.off, ...t.def, ...t.st].some((x) => x.id === r.id)))
  assert.equal((await savant.playerProfile({ player: nobody.id, season: '2024', group: 'context' })).structured.all_savant, null)
  // the default is the latest season; an unknown one says what is covered
  assert.equal((await savant.allSavantTeam({})).structured.season, seasons[0])
  await assert.rejects(savant.allSavantTeam({ season: '1990' }), /covers 1999/)
  console.log(`      ${seasons.length} seasons of teams and ${honours} profile honours checked`)
})

test('a long card is shortened one section at a time, and never past the point of being useful', async (t) => {
  load()
  // The ceiling has to hold in week 1, when every row carries a sample and an estimate, and
  // not only in the week these files were built. So the ladder is walked to its last rung
  // for the busiest cards on file, as if the limit were zero.
  const season = meta.seasons[0]
  // A finished season's cards are short enough never to need it; there is nothing to walk.
  if (!seasonFile(season).week) return t.skip('no season is in progress')
  const busiest = [...seasonFile(season).players].sort((a, b) => Object.keys(b.m).length - Object.keys(a.m).length)
  const seenPos = new Set()
  let walked = 0
  for (const row of busiest) {
    if (seenPos.has(row.pos)) continue
    seenPos.add(row.pos)
    const pos = meta.positions[row.pos]
    const full = await savant.playerProfile({ player: row.id, season }, { long: 1e9 })
    const least = await savant.playerProfile({ player: row.id, season }, { long: 0, max: 0 })
    const who = `${season} ${row.name}`
    // nothing leaves the structured result, whatever happens to the words
    assert.deepEqual(least.structured.stats, full.structured.stats, `${who}: the stats changed`)
    // one section keeps its full lines, so the pool is still named and a row still shows its
    // form (checked below, where the card was long enough to be shortened at all)
    for (const note of least.structured.notes) assert.ok(least.text.includes(note), `${who}: a note is missing`)
    // every stat is still in the words, by its label
    for (const x of full.structured.stats) assert.ok(least.text.includes(x.label), `${who}: ${x.label} was dropped`)
    assert.ok(least.text.length <= 10000, `${who}: the shortest form still runs to ${least.text.length}`)
    assert.ok(least.text.length <= full.text.length)
    if (least.text.length < full.text.length) {
      assert.ok(least.text.includes(`vs. ${pos.peers}: `), `${who}: no section is left in full`)
      assert.ok(/, in brief: /.test(least.text) && least.text.includes('Sections marked "in brief"'), `${who}: brief sections are not explained`)
    }
    // and each rung in between only ever gets shorter
    let prev = full.text.length
    for (const max of [14000, 12400, 11000, 9500]) {
      const t = (await savant.playerProfile({ player: row.id, season }, { long: 0, max })).text.length
      assert.ok(t <= prev, `${who}: asking for less gave more (${t} after ${prev})`)
      assert.ok(t <= max || t === least.text.length, `${who}: ${t} characters with a ceiling of ${max}`)
      prev = t
    }
    walked++
  }
  assert.ok(walked >= 10, `only ${walked} positions walked`)
})

test('a group is one panel of the card, and a panel the position lacks is said to be lacking', async () => {
  load()
  const labelOf = Object.fromEntries(Object.entries(savant.GROUPS).map(([name, g]) => [name, meta.groups[g]]))
  let checked = 0
  for (const season of [meta.seasons[0], '2019', '2003']) {
    const seen = new Set()
    for (const row of seasonFile(season).players) {
      if (seen.has(row.pos)) continue
      seen.add(row.pos)
      const all = (await savant.playerProfile({ player: row.id, season })).structured
      for (const name of Object.keys(savant.GROUPS)) {
        const { structured: s, text } = await savant.playerProfile({ player: row.id, season, group: name })
        assert.deepEqual(s.stats, all.stats.filter((x) => x.group === labelOf[name]), `${season} ${row.name} ${name}`)
        assert.equal(s.comps, undefined, 'comps stay home when one panel is asked for')
        if (!meta.positions[row.pos].panels.includes(savant.GROUPS[name])) assert.match(text, /card has no .* panel\. It has: /)
        checked++
      }
    }
    assert.ok(seen.size >= 12, `${season}: only ${seen.size} positions were seen`)
  }
  assert.ok(checked > 400)
})

test('position is the one he played that season, and every team he played for is named', async () => {
  load()
  // A lineman who moved: ranked as a guard one year and a tackle another.
  const spots = new Map() // id -> the line spots he has qualified at
  for (const s of meta.seasons) {
    for (const p of seasonFile(s).players) {
      if (!p.qualified || (p.pos !== 'OG' && p.pos !== 'OT')) continue
      if (!spots.has(p.id)) spots.set(p.id, new Set())
      spots.get(p.id).add(p.pos)
    }
  }
  const moved = [...spots.keys()].find((id) => spots.get(id).size === 2)
  assert.ok(moved, 'no lineman in the data has qualified at both guard and tackle')
  const labels = new Set()
  for (const s of meta.seasons) {
    const row = seasonFile(s).players.find((p) => p.id === moved)
    if (!row) continue
    const { structured, text } = await savant.playerProfile({ player: moved, season: s, group: 'blocking' })
    assert.equal(structured.pools.position_label, meta.positions[row.pos].peers)
    assert.equal(structured.pools.season, seasonFile(s).pools[row.pos] || 0)
    if (structured.stats.length) assert.ok(text.includes(`vs. ${meta.positions[row.pos].peers}: `))
    labels.add(structured.pools.position_label)
  }
  assert.ok(labels.has('guards') && labels.has('offensive tackles'), [...labels].join(', '))

  // A man traded in season: the card names both clubs, in order.
  const traded = seasonFile('2025').players.find((p) => p.tms && p.tms.length > 1)
  const { structured, text } = await savant.playerProfile({ player: traded.id, season: '2025', group: 'context' })
  assert.deepEqual(structured.player.teams, traded.tms)
  assert.equal(structured.player.team, traded.team)
  assert.ok(text.split('\n')[0].includes(traded.tms.join(' → ')))
})

test('search finds players the way people type their names', async () => {
  load()
  const shape = z.object(tool('nfl_search_players').config.outputSchema).strict()
  const find = async (query, limit) => {
    const r = await tool('nfl_search_players').run({ query, limit })
    shape.parse(r.structured)
    return r
  }
  const first = async (query) => (await find(query)).structured.players[0]?.name
  assert.equal(await first('Patrick Mahomes'), 'Patrick Mahomes')
  assert.equal(await first('mahomes'), 'Patrick Mahomes')
  assert.equal(await first('TJ Watt'), 'T.J. Watt')                    // punctuation
  assert.equal(await first('jamarr chase'), "Ja'Marr Chase")           // apostrophe
  assert.equal(await first('amon ra st brown'), 'Amon-Ra St. Brown')   // hyphen and full stop
  assert.equal(await first('Audric Estime'), 'Audric Estimé')          // accent
  assert.equal(await first('AUDRIC ESTIMÉ'), 'Audric Estimé')
  assert.equal(await first('Patrick Mahommes'), 'Patrick Mahomes')     // typo
  assert.equal(await first('Jalen Hurtz'), 'Jalen Hurts')              // typo
  assert.equal(await first('Kenneth Murray Jr'), 'Kenneth Murray, Jr.') // a comma in the data
  // The first name people type, not the one the league files: the son is Pat Surtain II.
  assert.equal(await first('Patrick Surtain II'), 'Pat Surtain II')
  const surtain = (await find('Patrick Surtain')).structured.players.map((p) => p.name)
  assert.ok(surtain.includes('Pat Surtain II') && surtain.includes('Patrick Surtain'), 'both Surtains answer to "Patrick Surtain"')
  // The page's own search box agrees, with punctuation in or out.
  assert.deepEqual([...page.search('AJ Brown')].slice(0, 1), ['A.J. Brown'])
  assert.equal([...page.search('patrick surtain ii')][0], 'Pat Surtain II')
  // the name as typed comes first; the man who answers to it under another first name follows
  const both = [...page.search('Patrick Surtain')]
  assert.deepEqual([both[0], both.includes('Pat Surtain II')], ['Patrick Surtain', true])
  // a first name alone lists the men with that first name, not everyone it is short for
  assert.ok([...page.search('Drew')].every((n) => /^drew/i.test(n)), `"Drew" found ${[...page.search('Drew')].join(', ')}`)
  // spaces and hyphens are not part of a name
  assert.equal([...page.search('ja marr chase')][0], "Ja'Marr Chase")
  assert.equal([...page.search('amonra st brown')][0], 'Amon-Ra St. Brown')
  assert.ok([...page.search('Josh Allen')].includes('Josh Hines-Allen'), 'the edge rusher is filed under his hyphenated name')
  assert.equal(await first('A J Brown'), 'A.J. Brown')
  // the two lists of first names (the page's search box, the connector) are one list
  assert.deepEqual([...page.nickGroups].filter((g) => !/^[a-z]{2} [a-z] [a-z]$/.test(g)), [...savant.NICK_GROUPS])
  assert.equal([...page.search('dandre swift')][0], "D'Andre Swift")
  // A shared name comes back as separate men, most recent first, each with his own link.
  const jones = await find('Chris Jones')
  const same = jones.structured.players.filter((p) => p.name === 'Chris Jones')
  assert.ok(same.length >= 4)
  assert.equal(new Set(same.map((p) => p.id)).size, same.length)
  assert.equal(same[0].last_season, meta.latestSeason)
  assert.match(jones.text, /different men/)
  for (const p of jones.structured.players) {
    assert.equal(p.url, cardLink(p.id, p.last_season))
    assert.ok(jones.text.includes(p.url))
    const r = index.players.find((x) => x[0] === p.id)
    assert.deepEqual([p.name, p.position, p.team, +p.first_season, +p.last_season, p.seasons], [r[1], meta.positions[r[2]].label, r[3], r[4], r[5], r[6]])
  }
  const many = await find('smith', 7)
  assert.equal(many.structured.count, 7)
  assert.ok(many.structured.total > 7)
  assert.match(many.text, /showing the first 7/)
  const none = await find('zzzzqq')
  assert.equal(none.structured.total, 0)
  assert.match(none.text, /No player in NFL Savant matches/)
})

test('a shared name lists the candidates with their ids, and a season settles it where it can', async () => {
  load()
  const shared = clean(await failure({ player: 'Chris Jones' }), 'Chris Jones')
  assert.match(shared, /4 players match "Chris Jones"/)
  for (const id of ['00-0032762', '00-0034641', '00-0028664', '00-0030106']) assert.ok(shared.includes(`id ${id}`), id)
  assert.match(shared, /Interior D-line, 2016 to 2026, last team KC/)
  assert.match(shared, /Punter, 2011 to 2020, last team DAL/)
  assert.match(shared, /Giving the season also settles it/)
  // Only the punter had stats in 2012; only the defensive tackle in 2023.
  assert.equal((await savant.playerProfile({ player: 'Chris Jones', season: '2012', group: 'kicking' })).structured.player.id, '00-0028664')
  assert.equal((await savant.playerProfile({ player: 'Chris Jones', season: '2023', group: 'context' })).structured.player.id, '00-0032762')
  // Three of them played in 2019, so the season narrows the list but cannot choose.
  const three = clean(await failure({ player: 'Chris Jones', season: '2019' }), '2019')
  assert.match(three, /3 players with stats in 2019 match "Chris Jones"/)
  assert.ok(!three.includes('00-0030106'))
  // The quarterback and a cornerback of the same name: never quietly the famous one.
  const lamar = clean(await failure({ player: 'Lamar Jackson' }), 'Lamar Jackson')
  assert.match(lamar, /Quarterback/)
  assert.match(lamar, /Cornerback/)
  assert.equal((await savant.playerProfile({ player: 'Lamar Jackson', season: '2019', group: 'context' })).structured.player.position, 'Quarterback')
  // An id is never ambiguous, and a unique name needs no id.
  assert.equal((await savant.playerProfile({ player: '00-0034796', group: 'context' })).structured.player.name, 'Lamar Jackson')
  assert.equal((await savant.playerProfile({ player: 'patrick mahomes', group: 'context' })).structured.player.name, 'Patrick Mahomes')
  assert.equal((await savant.playerProfile({ player: 'Odell Beckham', season: '2014', group: 'context' })).structured.player.name, 'Odell Beckham Jr.')
  // "Patrick Surtain" is two men, father and son, and the son is filed as "Pat". The name
  // as typed is the father's and opens his card. Asked for in a season the father never
  // played, the answer says so and names the son with his id, rather than guessing. The
  // son's whole name, suffix and all, is specific enough to open his card outright.
  assert.equal((await savant.playerProfile({ player: 'Patrick Surtain', group: 'context' })).structured.player.name, 'Patrick Surtain')
  assert.equal((await savant.playerProfile({ player: 'Patrick Surtain', season: '2003', group: 'context' })).structured.player.name, 'Patrick Surtain')
  const wrongYear = (await failure({ player: 'Patrick Surtain', season: '2024' })).message
  assert.match(wrongYear, /Patrick Surtain has no stats in 2024/)
  assert.match(wrongYear, /If you meant Pat Surtain II \(id [0-9-]+\), call again with that id/)
  assert.equal((await savant.playerProfile({ player: 'Patrick Surtain II', group: 'context' })).structured.player.name, 'Pat Surtain II')
  // Another form of a first name is offered, never opened: a man who is not in the data
  // must not come back as his namesake. (Tony Dorsett retired in 1988; Anthony is his son.)
  const dorsett = (await failure({ player: 'Tony Dorsett' })).message
  assert.match(dorsett, /"Tony Dorsett" is not an exact match/)
  assert.match(dorsett, /Anthony Dorsett \(id /)
  // and it never crowds out the man who was asked for by the name he is filed under
  for (const [asked, got] of [['Tony Gonzalez', 'Tony Gonzalez'], ['Anthony Gonzalez', 'Anthony Gonzalez'], ['Zach Thomas', 'Zach Thomas'], ['Pat Surtain', 'Pat Surtain II']]) {
    assert.equal((await savant.playerProfile({ player: asked, group: 'context' })).structured.player.name, got, asked)
  }
  // A near spelling never opens a card on its own, even when only one man is close: he is
  // named with his id instead, because a name one letter off may belong to someone who is
  // not in the data. Search still finds him.
  const hurtz = clean(await failure({ player: 'Jalen Hurtz' }), 'Jalen Hurtz')
  assert.match(hurtz, /"Jalen Hurtz" is not an exact match\. Call again with one of these ids:\n- Jalen Hurts \(id /)
  assert.equal((await savant.searchPlayers({ query: 'Jalen Hurtz', limit: 5 })).structured.players[0].name, 'Jalen Hurts')
  const typo = clean(await failure({ player: 'Brandon Marshal' }), 'Brandon Marshal')
  assert.match(typo, /2 players match "Brandon Marshal"/)
  assert.match(typo, /Wide receiver, 2006 to 2018/)
  assert.match(typo, /Linebacker, 2012 to 2018/)
  // A surname alone is hundreds of men: a few are listed, and the rest are counted.
  const smith = clean(await failure({ player: 'Smith' }), 'Smith')
  assert.match(smith, /\d+ players match "Smith"/)
  assert.match(smith, /\(\d+ more not shown/)
  assert.ok(smith.length < 1500)
})

test('questions that cannot be answered say what to try', async () => {
  load()
  const mahomes = index.players.find((r) => r[1] === 'Patrick Mahomes')
  const gap = index.players.find((r) => r[8] && r[8].length)
  const cases = [
    [{ player: '99-9999999' }, /No player has the id "99-9999999"\. Search by name/],
    [{ player: '12345' }, /No player has the id/],
    [{ player: 'Qwertyuiop Asdfgh' }, /No player matches "Qwertyuiop Asdfgh"/],
    [{ player: 'Patrick Mahomes', season: '1998' }, /has no 1998 season\. It covers 1999 through/],
    [{ player: 'Patrick Mahomes', season: '2040' }, /has no 2040 season/],
    [{ player: 'Patrick Mahomes', season: 'last year' }, /is not an NFL season\. Give the year the season began/],
    [{ player: 'Patrick Mahomes', season: '2024-26' }, /is not an NFL season/],
    [{ player: 'Patrick Mahomes', season: String(mahomes[4] - 1) }, new RegExp(`has no stats in ${mahomes[4] - 1}; it is outside his years in the data\\. NFL Savant has him in ${mahomes[4]}-`)],
    [{ player: gap[0], season: String(gap[8][0]) }, /has no stats in \d{4}; he may not have played that season\. NFL Savant has him in /],
  ]
  for (const [args, expect] of cases) assert.match(clean(await failure(args), args), expect, JSON.stringify(args))
  // "2024-25" and "2024/25" are the 2024 season.
  for (const season of ['2024', '2024-25', '2024/25', '2024-2025', ' 2024 ']) {
    assert.equal((await savant.playerProfile({ player: 'Patrick Mahomes', season, group: 'context' })).structured.season, '2024', season)
  }
})

test('files are fetched once and reused; when the data is down the answer says so plainly', async () => {
  load()
  savant.clearCache()
  const start = hits
  await savant.playerProfile({ player: '00-0034796', season: '2024' })
  await savant.playerProfile({ player: '00-0034796', season: '2024', group: 'rushing' })
  await savant.searchPlayers({ query: 'lamar jackson' })
  assert.equal(hits - start, 3, 'meta, players and one season: three fetches for three calls')

  const origin = process.env.SAVANT_API_ORIGIN
  try {
    // A season file that is not there comes back as the homepage, with a 200.
    savant.clearCache()
    const real = json.seasons['2010']
    delete json.seasons['2010']
    const gone = await failure({ player: 'Peyton Manning', season: '2010' })
    json.seasons['2010'] = real
    assert.match(clean(gone, 'missing file'), /NFL Savant data could not be loaded right now/)

    // The whole origin is unreachable.
    savant.clearCache()
    process.env.SAVANT_API_ORIGIN = 'http://127.0.0.1:9'
    const down = await failure({ player: 'Lamar Jackson', season: '2024' })
    assert.match(clean(down, 'origin down'), /could not be loaded right now\. Try again in a minute\./)
    let search
    try { await savant.searchPlayers({ query: 'mahomes' }) } catch (e) { search = e }
    assert.match(clean(search, 'origin down, search'), /could not be loaded right now/)
  } finally {
    process.env.SAVANT_API_ORIGIN = origin
    savant.clearCache()
  }
  assert.equal((await savant.searchPlayers({ query: 'mahomes' })).structured.players[0].name, 'Patrick Mahomes')
})

test('the tools register with the MCP SDK and answer a real client, errors included', async () => {
  load()
  const { McpServer } = await import('@modelcontextprotocol/sdk/server/mcp.js')
  const { Client } = await import('@modelcontextprotocol/sdk/client/index.js')
  const { InMemoryTransport } = await import('@modelcontextprotocol/sdk/inMemory.js')
  // Registered the way api/mcp.js registers a section's tools.
  const server = new McpServer({ name: 'check', version: '0' })
  for (const t of savant.tools) {
    server.registerTool(t.name, t.config, async (args) => {
      try {
        const { text, structured } = await t.run(args)
        return { content: [{ type: 'text', text }], structuredContent: structured }
      } catch (err) {
        if (err instanceof savant.SavantError) return { isError: true, content: [{ type: 'text', text: err.message }] }
        throw err
      }
    })
  }
  const [a, b] = InMemoryTransport.createLinkedPair()
  const client = new Client({ name: 'check', version: '0' })
  await Promise.all([server.connect(a), client.connect(b)])
  try {
    const { tools } = await client.listTools()
    assert.deepEqual(tools.map((t) => t.name).sort(), ['nfl_all_savant_team', 'nfl_get_player_profile', 'nfl_search_players'])
    for (const t of tools) {
      assert.ok(t.name.length <= 64)
      assert.equal(t.annotations.readOnlyHint, true)
      assert.equal(t.inputSchema.type, 'object')
      assert.ok(t.outputSchema, `${t.name}: output schema`)
      for (const [k, prop] of Object.entries(t.inputSchema.properties)) assert.ok(prop.description, `${t.name}.${k}: described`)
    }
    // callTool validates structuredContent against the declared output schema.
    const found = await client.callTool({ name: 'nfl_search_players', arguments: { query: 'Lamar Jackson' } })
    assert.ok(!found.isError)
    assert.equal(found.structuredContent.players[0].url, cardLink('00-0034796', meta.latestSeason))
    const got = await client.callTool({ name: 'nfl_get_player_profile', arguments: { player: '00-0034796', season: '2019' } })
    assert.ok(!got.isError, got.content[0].text)
    assert.equal(got.structuredContent.player.position, 'Quarterback')
    assert.match(got.content[0].text, /EPA \/ dropback: [−.\d]+ \(vs\. quarterbacks: \d+(st|nd|rd|th) in 2019, \d+(st|nd|rd|th) all-time\)/)
    const team = await client.callTool({ name: 'nfl_all_savant_team', arguments: { season: '2010' } })
    assert.ok(!team.isError, team.content[0].text)
    assert.equal(team.structuredContent.teams.length, 2)
    assert.ok(team.structuredContent.teams[0].line_unit, 'before 2016 the line is a unit')
    const twins = await client.callTool({ name: 'nfl_get_player_profile', arguments: { player: 'Lamar Jackson' } })
    assert.ok(twins.isError)
    assert.equal(twins.structuredContent, undefined)
    const bad = await client.callTool({ name: 'nfl_get_player_profile', arguments: { player: 'Lamar Jackson', group: 'defense' } })
    assert.ok(bad.isError, 'an unknown group is refused by the schema')
  } finally {
    await client.close()
    await server.close()
  }
})
