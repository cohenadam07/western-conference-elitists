// B127 (Dec 2026): a past season's Parquet copy is held to its source, and one that no longer holds it is written again.
//     node --test tools/bug-squash/dataroom_stale.mjs          (part of npm run check:bug-squash)
//
// Until Dec 18 2026 a past season of a table without a file checksum of its own (NBA Savant's player_stats and
// player_seasons, nba.games, CBB Savant's and International Savant's tables) was written to Parquet once and never
// again. NBA Savant 2.12.0 moved every season to four positions; the Data Room's finished seasons kept the old three
// and the position percentiles that went with them (savant_sql: Dirk Nowitzki 2015-16 a Wing, 68th in true shooting
// among wings; the page: a Forward, 56th), and nba.games kept no spread or total before 2026-27. Measured that night:
// 47 of 48 NBA seasons in both tables, 24 of nba.games, 2 of cbb.player_stats, 26 of intl.player_stats.
//
// The plan (pipeline/dataroom/parquet_publish.sh) now reads each such past season from its source and holds its rows
// to the manifest's checksum (parquet.mjs sourceChanged). These hold that on a copy of the manifest where the oldest,
// one middle and the newest past season of nba.player_seasons and nba.games (and one of ufc.fights) are planted stale
// and every other one is made current, so the result does not depend on what the published manifest holds today.
// A plan that dies (out of memory, an exception) used to read as "no tables": nothing written, a success checked in.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { gunzipSync } from 'node:zlib'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const P = await import('../../pipeline/dataroom/parquet.mjs')
const S = await import('../../pipeline/dataroom/parquet_sources.mjs')

// The rows a season holds now and their checksum, worked out here (not with storedRows) as the writer stores them.
async function now(key, entry, season, change) {
  const [sport, table] = key.split('.')
  const t = await S.sourceFor(sport, table).read(season)
  const names = entry.columns.map(([c]) => c), lead = entry.own_season ? [] : [season]
  const rows = t.rows.map((r) => [...lead, ...names.map((c) => { const v = r[t.columns.indexOf(c)]; return v === undefined ? null : v })])
  if (change) change(rows, names)
  const kinds = [...(entry.own_season ? [] : ['VARCHAR']), ...entry.columns.map(([, k]) => k)]
  return { rows: rows.length, sha256: P.checksum(kinds, rows) }
}
// The entry with the columns its source has now. A pull request that adds a column to a table (RAPM to
// nba.player_seasons, Dec 2026) comes before the publish that takes it in (--widen, on the first run after the merge),
// so until then the published manifest lacks it, and every season is rightly due. These tests are about seasons that
// went stale, so their copy of the manifest holds today's columns too; a missing column has its own case below.
async function columnsNow(key, entry, seasons) {
  const [sport, table] = key.split('.'), has = new Set(entry.columns.map(([c]) => c)), kinds = {}
  for (const s of seasons) {
    const t = await S.sourceFor(sport, table).read(s)
    P.inferKinds(t.columns, t.rows, kinds)
  }
  return { ...entry, columns: [...entry.columns, ...Object.keys(kinds).filter((c) => !has.has(c) && !(c === 'season' && !entry.own_season)).map((c) => [c, kinds[c]])] }
}
const cat = JSON.parse(gunzipSync(readFileSync(path.join(ROOT, 'public/dataroom/catalog.json.gz'))))
// The plan is minutes at most, so a run past PLAN_MINUTES is stopped, and says it timed out: spawnSync answers a stopped run
// with a null exit code, which read on GitHub as "null !== 0" and named nothing (B412).
// DR_START_MAIN: push.sh, which the script sources, asks origin for main when it is not told where the run started. In a pull
// request's one-commit checkout that download is main's whole history, several GB: 4 to 6 minutes of every check, and past 10
// on Dec 22 2026 the first plan was stopped and the next began it again. Only a real publish compares that commit; a dry run
// stops long before, so the plan and everything held here are the same without it.
const PLAN_MINUTES = 10
const HEAD = spawnSync('git', ['rev-parse', 'HEAD'], { cwd: ROOT, encoding: 'utf8' }).stdout.trim()
const finished = (r, what, ms) => {
  if (r.error && r.error.code === 'ETIMEDOUT') assert.fail(`${what} timed out: stopped after ${ms / 60000} minutes, so nothing was checked. What it had said:\n${r.stdout}${r.stderr}`)
  assert.ifError(r.error)
  return r
}
const plan = (sport, file, env = {}) => finished(spawnSync('bash', ['pipeline/dataroom/parquet_publish.sh', sport], { cwd: ROOT, encoding: 'utf8', timeout: PLAN_MINUTES * 60000,
  env: { ...process.env, DR_START_MAIN: HEAD, PARQUET_DRY_RUN: '1', PARQUET_PLAN_MANIFEST: file, ...env } }), `the ${sport} plan`, PLAN_MINUTES * 60000)

test('a plan that is stopped for time says it timed out', () => {
  const r = spawnSync('bash', ['-c', 'echo started; sleep 20'], { encoding: 'utf8', timeout: 300 })
  assert.equal(r.status, null)
  assert.throws(() => finished(r, 'the made-up plan', 300), /the made-up plan timed out: stopped after 0\.005 minutes[^]*started/)
})

test('on a pull request, a plan downloads nothing from main', () => {
  const dir = mkdtempSync(path.join(os.tmpdir(), 'b412-'))
  try {
    // a git that writes down what it is asked, and answers nothing a fetch would
    const said = path.join(dir, 'git.log'), file = path.join(dir, 'parquet.json.gz')
    writeFileSync(path.join(dir, 'git'), `#!/bin/bash\necho "$*" >> "${said}"\nexit 1\n`, { mode: 0o755 })
    writeFileSync(said, '')
    writeFileSync(file, 'not a manifest')
    const env = { GITHUB_ACTIONS: 'true', GITHUB_REF: 'refs/pull/1/merge', GITHUB_ENV: '', PATH: `${dir}:${process.env.PATH}` }
    assert.match(plan('ufc', file, env).stdout, /the ufc plan failed/)   // it went as far as the plan
    assert.doesNotMatch(readFileSync(said, 'utf8'), /fetch|pull|clone/)
    plan('ufc', file, { ...env, DR_START_MAIN: '' })                      // without it, push.sh does ask: the stand-in would show it
    assert.match(readFileSync(said, 'utf8'), /^fetch -q origin main$/m)
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

test('sourceChanged: a season holding its source is unchanged; another value or row count is not', async () => {
  const man = P.readManifest(), key = 'nba.player_seasons', s = '1999-00'
  const entry = await columnsNow(key, man.tables[key], [s])
  const fresh = await now(key, entry, s)
  const at = (held) => ({ ...entry, seasons: { ...entry.seasons, [s]: { ...entry.seasons[s], ...held } } })
  assert.equal(await P.sourceChanged('nba', 'player_seasons', s, at(fresh)), null)
  const pi = entry.columns.findIndex(([c]) => c === 'pos') + 1
  const old = await now(key, entry, s, (rows) => { rows[0][pi] = rows[0][pi] === 'Wing' ? 'Guard' : 'Wing' })
  assert.equal(await P.sourceChanged('nba', 'player_seasons', s, at(old)), 'its values differ from its source')
  assert.match(await P.sourceChanged('nba', 'player_seasons', s, at({ ...fresh, rows: fresh.rows + 1 })), /^\d+ rows held, \d+ in its source$/)
  assert.equal(await P.sourceChanged('nba', 'player_seasons', s, at({ sha256: undefined })), null, 'no checksum held: nothing to hold it to')
  const less = { ...at(fresh), columns: entry.columns.filter(([c]) => c !== 'pos') }
  Object.assign(less.seasons[s], await now(key, less, s))
  assert.equal(await P.sourceChanged('nba', 'player_seasons', s, less), 'its source has columns the stored schema lacks: pos', 'a column the schema lacks is a change too')
})

test('sourceChanged: a table that keeps its own season column is held without one prepended', async () => {
  const man = P.readManifest(), key = 'nba.cap_thresholds', entry = man.tables[key]
  assert.ok(entry && entry.own_season, `${key} keeps its own season column`)
  const s = Object.keys(entry.seasons)[0]
  const e = { ...entry, seasons: { ...entry.seasons, [s]: { ...entry.seasons[s], ...(await now(key, entry, s)) } } }
  assert.equal(await P.sourceChanged('nba', 'cap_thresholds', s, e), null)
})

test('the plan writes again the past seasons that no longer hold their source, and only those', async () => {
  const man = P.readManifest()
  const plant = { 'nba.player_seasons': ['first', '1999-00', 'last'], 'nba.games': ['first', '2010-11', 'last'] }
  const cur = {}, want = {}
  for (const [key, which] of Object.entries(plant)) {
    const entry = man.tables[key] = await columnsNow(key, man.tables[key], Object.keys(man.tables[key].seasons)), t = key.split('.')[1]
    const all = (S.EXTRA[key] ? await S.EXTRA[key].seasons() : Object.keys(cat.sports.nba[t].seasons)).sort()
    cur[key] = all[all.length - 1]   // the plan's season in progress: the newest the catalog lists, held or not
    const past = Object.keys(entry.seasons).filter((s) => s !== cur[key]).sort()
    want[key] = which.map((w) => (w === 'first' ? past[0] : w === 'last' ? past[past.length - 1] : w))
    for (const s of past) Object.assign(entry.seasons[s], await now(key, entry, s))   // every past season current
    for (const s0 of want[key]) {
      if (key === 'nba.player_seasons') {
        const pi = entry.columns.findIndex(([c]) => c === 'pos') + 1
        Object.assign(entry.seasons[s0], await now(key, entry, s0, (rows) => { rows[0][pi] = rows[0][pi] === 'Wing' ? 'Guard' : 'Wing' }))
      } else entry.seasons[s0].rows += 1
    }
    if (entry.seasons[cur[key]]) entry.seasons[cur[key]].rows += 1   // written anyway, and no past season
  }
  const dir = mkdtempSync(path.join(os.tmpdir(), 'b127-'))
  try {
    const file = path.join(dir, 'parquet.json.gz')
    P.writeManifest(man, file)
    const r = plan('nba', file), out = r.stdout
    assert.equal(r.status, 0, r.stderr)
    for (const key of Object.keys(plant)) {
      const line = out.split('\n').find((l) => l.startsWith(`  ${key}: `))
      assert.ok(line, `${key} is planned:\n${out}`)
      assert.deepEqual(line.slice(key.length + 4).trim().split(' '), [...want[key], cur[key]].sort(), `${key}: the planted seasons and the season in progress, nothing else`)
    }
    const ps = want['nba.player_seasons'], g = want['nba.games']
    assert.ok(out.includes(`nba.player_seasons: 3 (${ps[0]} to ${ps[2]}), first: its values differ from its source`), out)
    assert.match(out, new RegExp(`nba\\.games: 3 \\(${g[0]} to ${g[2]}\\), first: \\d+ rows held, \\d+ in its source`))
    const [, n, changed] = out.match(/nba past seasons to write again: (\d+) \((\d+) changed/) || []
    assert.ok(+changed >= 6 && +n >= +changed, `the changed seasons go first: ${n} to write again, ${changed} changed`)
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

test('every table of a sport is held to its source, not only the analysis-only ones', async () => {
  const man = P.readManifest(), key = 'ufc.fights', entry = man.tables[key]
  const past = Object.keys(entry.seasons).sort().slice(0, -1), s0 = past.includes('2010') ? '2010' : past[0]
  for (const s of past) Object.assign(entry.seasons[s], await now(key, entry, s))
  entry.seasons[s0].rows += 1
  const dir = mkdtempSync(path.join(os.tmpdir(), 'b127-'))
  try {
    const file = path.join(dir, 'parquet.json.gz')
    P.writeManifest(man, file)
    const r = plan('ufc', file)
    assert.equal(r.status, 0, r.stderr)
    assert.match(r.stdout, new RegExp(`ufc\\.fights: 1 \\(${s0}\\), first: \\d+ rows held`), r.stdout)
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

test('a plan that dies says so, instead of reading as nothing to write', () => {
  const dir = mkdtempSync(path.join(os.tmpdir(), 'b127-'))
  try {
    const file = path.join(dir, 'parquet.json.gz')
    writeFileSync(file, 'not a manifest')   // readManifest throws: the plan dies before it prints a line
    const r = plan('ufc', file)
    assert.equal(r.status, 0)
    assert.match(r.stdout, /::warning::Parquet: the ufc plan failed \(.+\); nothing was written/, r.stdout)
    assert.doesNotMatch(r.stdout, /^ {2}ufc\./m)
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

// Not run for real: on code without the guard that would be a real publish. The guard is the first thing after
// DRY_RUN is set, before the check-in trap, the install and the plan.
test('the plan refuses another manifest outside the dry run, before it does anything', async () => {
  const sh = readFileSync(path.join(ROOT, 'pipeline/dataroom/parquet_publish.sh'), 'utf8')
  const guard = sh.indexOf('if [ -n "${PARQUET_PLAN_MANIFEST:-}" ] && [ "$DRY_RUN" != 1 ]; then')
  assert.ok(guard > 0 && guard > sh.indexOf('DRY_RUN="${PARQUET_DRY_RUN:-}"'), 'the guard follows DRY_RUN')
  for (const later of ['trap finish EXIT', 'npm ci', 'PLAN=$(']) assert.ok(guard < sh.indexOf(later), `the guard comes before ${later}`)
  const lines = sh.split('\n'), two = [lines.find((l) => l.startsWith('DRY_RUN="${PARQUET_DRY_RUN:-}"')), lines.find((l) => l.startsWith('if [ -n "${PARQUET_PLAN_MANIFEST:-}" ]'))]
  for (const dry of [undefined, 'build', ' 1', 'yes', '1']) {
    const env = { ...process.env, PARQUET_PLAN_MANIFEST: '/nonexistent' }; delete env.PARQUET_DRY_RUN
    if (dry !== undefined) env.PARQUET_DRY_RUN = dry
    const r = spawnSync('bash', ['-c', two.join('\n') + '\necho went on'], { encoding: 'utf8', env })
    if (dry === '1') assert.equal(r.stdout.trim(), 'went on')
    else { assert.equal(r.status, 2, `PARQUET_DRY_RUN=${dry}`); assert.doesNotMatch(r.stdout, /went on/) }
  }
})

// A cousin found the same night: an analysis-only table's description (row, note, dictionary) was set only when its
// manifest entry was made, so a fix to it in its source never reached savant_sql (nba.player_stats lacked the rebound
// chance counting note, cbb.player_seasons the age caveat). A write now takes it from the source. Run for real, on
// cbb.pro_links (one small file, into a scratch folder); the manifest is put back whatever happens.
test('a write takes an analysis-only table\'s description from its source', async () => {
  const MAN = path.join(ROOT, 'public/dataroom/parquet.json.gz'), keep = readFileSync(MAN)
  const dir = mkdtempSync(path.join(os.tmpdir(), 'b127-'))
  try {
    const man = P.readManifest(), e = man.tables['cbb.pro_links'], col = Object.keys(e.dictionary)[0]
    e.note = 'stale note'; e.row = 'stale row'; e.dictionary[col] = { definition: 'stale' }
    P.writeManifest(man)
    const r = spawnSync('node', ['pipeline/dataroom/parquet.mjs', 'cbb', 'pro_links', 'all', '--out', dir], { cwd: ROOT, encoding: 'utf8', timeout: 300000 })
    assert.equal(r.status, 0, r.stderr)
    const after = P.readManifest().tables['cbb.pro_links'], src = S.EXTRA['cbb.pro_links']
    assert.equal(after.note, src.note)
    assert.equal(after.row, src.row)
    assert.deepEqual(after.dictionary, src.dictionary)
  } finally { writeFileSync(MAN, keep); rmSync(dir, { recursive: true, force: true }) }
})

// B487 (Dec 23 2026): a release-hosted table's past season (plays, shots, NBA and NFL player-games) was skipped by all of
// the above, and the log did not say so. College football's 2014-2025 plays were published again and savant_sql went on
// answering from the old ones. The catalog names each published file with its checksum, so a replaced one shows without
// a download; a copy from before the manifest kept that checksum is held to its source once, a few a run.
const planCfb = (change, env) => {
  const man = P.readManifest(), e = man.tables['cfb.plays'], c = cat.sports.cfb.plays.seasons
  const past = Object.keys(c).sort().slice(0, -1)
  for (const s of past) Object.assign(e.seasons[s], { rows: c[s].rows, src_sha: c[s].sha256 })   // every copy made from the file the catalog names
  change(e.seasons, past)
  const dir = mkdtempSync(path.join(os.tmpdir(), 'b487-'))
  try {
    const file = path.join(dir, 'parquet.json.gz')
    P.writeManifest(man, file)
    const r = plan('cfb', file, env)
    assert.equal(r.status, 0, r.stderr)
    const line = r.stdout.split('\n').find((l) => l.startsWith('  cfb.plays: '))
    assert.ok(line, r.stdout)
    return { out: r.stdout, past, cur: Object.keys(c).sort().at(-1), seasons: line.slice('  cfb.plays: '.length).trim().split(' ') }
  } finally { rmSync(dir, { recursive: true, force: true }) }
}

test('a release-hosted past season whose published file was replaced is written again, and only that one', () => {
  const none = planCfb(() => {}, { PARQUET_RELEASE_LOOKS: '0' })
  assert.deepEqual(none.seasons, [none.cur])
  const one = planCfb((ss) => { ss['2018'].src_sha = 'f'.repeat(64) }, { PARQUET_RELEASE_LOOKS: '0' })
  assert.deepEqual(one.seasons, ['2018', one.cur])
  assert.match(one.out, /cfb\.plays: 1 \(2018\), first: its published file was replaced/)
})

test('as on Dec 23 2026: copies with no checksum of their file and another row count are all written again', () => {
  const r = planCfb((ss, past) => { for (const s of past) { delete ss[s].src_sha; ss[s].rows += 1 } }, { PARQUET_RELEASE_LOOKS: '0' })
  assert.deepEqual(r.seasons, [...r.past, r.cur])
})

test('B587: the check that downloads a published season signs in to GitHub', () => {
  const y = readFileSync(path.join(ROOT, '.github/workflows/bug-checks.yml'), 'utf8'), at = y.indexOf('run: npm run check:bug-squash')
  assert.ok(at > 0)
  assert.match(y.slice(y.lastIndexOf('- name:', at), at), /^ {10}GH_TOKEN: \$\{\{ github\.token \}\}$/m)
})

test('a copy never held to its source is held to it once, newest first, within the cap', async () => {
  const man = P.readManifest(), key = 'cfb.plays', s = Object.keys(cat.sports.cfb.plays.seasons).sort().at(-2)
  const fresh = await now(key, man.tables[key], s)                     // one real download
  const right = planCfb((ss, past) => { for (const x of past) delete ss[x].src_sha; Object.assign(ss[s], fresh) }, { PARQUET_RELEASE_LOOKS: '1' })
  assert.deepEqual(right.seasons, [right.cur], 'right: nothing is written for it')
  assert.match(right.out, /held to their source for the first time, and right: 1$/m)
  assert.match(right.out, new RegExp(`left for the next runs: cfb\\.plays ${right.past.length - 1}$`, 'm'), 'and the rest are named, not passed over in silence')
  const wrong = planCfb((ss) => { delete ss[s].src_sha; Object.assign(ss[s], fresh, { sha256: '0'.repeat(64) }) }, { PARQUET_RELEASE_LOOKS: '1' })
  assert.deepEqual(wrong.seasons, [s, wrong.cur])
  assert.match(wrong.out, /first: its values differ from its source/)
})

test('the workflow gives these tests a token, so the one real download is not refused as anonymous', () => {
  const y = readFileSync(path.join(ROOT, '.github/workflows/bug-checks.yml'), 'utf8')
  const step = y.split(/\n(?= {6}- )/).filter((x) => /^\s*run: npm run check:bug-squash$/m.test(x))
  assert.equal(step.length, 1)
  assert.match(step[0], /^ {8}env:\n {10}GH_TOKEN: \$\{\{ github\.token \}\}$/m)
})

test('no first look is started once the run has spent its seconds on them, and the log names what is left', () => {
  const none = planCfb((ss, past) => { for (const x of past) delete ss[x].src_sha }, { PARQUET_RELEASE_LOOK_SECONDS: '0' })
  assert.deepEqual(none.seasons, [none.cur])
  assert.doesNotMatch(none.out, /for the first time/)
  assert.match(none.out, new RegExp(`left for the next runs: cfb\\.plays ${none.past.length}$`, 'm'))
})

test('a season just held to its source keeps the checksum of its file, and nothing else of its entry moves', () => {
  const sh = readFileSync(path.join(ROOT, 'pipeline/dataroom/parquet_publish.sh'), 'utf8')
  const block = sh.slice(sh.indexOf('keep_seen() {'), sh.indexOf('while read -r t seasons; do\n  [ -n "$t" ] || continue\n  [ "${REFUSED')) + 'keep_seen plays; keep_seen games'
  assert.match(block, /writeManifest\(m\)/)
  const MAN = path.join(ROOT, 'public/dataroom/parquet.json.gz'), keep = readFileSync(MAN)
  try {
    const before = P.readManifest(), r = spawnSync('bash', ['-c', `warn() { echo "warned $*"; }\n${block}`], { cwd: ROOT, encoding: 'utf8', env: { ...process.env, SPORT: 'cfb', SEEN: `plays 2015 ${'a'.repeat(64)}\nplays 2016 ${'b'.repeat(64)}` } })
    assert.equal(r.status, 0, r.stderr); assert.equal(r.stdout, '')
    before.tables['cfb.plays'].seasons['2015'].src_sha = 'a'.repeat(64); before.tables['cfb.plays'].seasons['2016'].src_sha = 'b'.repeat(64)
    assert.deepEqual(P.readManifest().tables, before.tables)
  } finally { writeFileSync(MAN, keep) }
})

test('releaseSha: the published file\'s checksum for a release-hosted table, and nothing for any other', () => {
  assert.equal(S.releaseSha('cfb', 'plays', '2018'), cat.sports.cfb.plays.seasons['2018'].sha256)
  for (const [sp, t, s] of [['cfb', 'games', '2018'], ['nba', 'player_seasons', '1999-00'], ['cfb', 'plays', '1950']]) assert.equal(S.releaseSha(sp, t, s), null)
})
