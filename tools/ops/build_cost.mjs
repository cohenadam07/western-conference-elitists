// What a Vercel build costs, held: merges that change nothing on the site aren't built (and lose no data), and the
// build's side work gives the same files as doing the jobs in turn. Part of npm run check:ops. Nothing here is online.
//
//   node --test tools/ops/build_cost.mjs
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import test, { after } from 'node:test'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'
import { compressData } from '../../scripts/lib/compress-data.mjs'
import { sideJob, startSideWork } from '../../scripts/lib/side-work.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const temps = []
const temp = () => { const d = mkdtempSync(path.join(tmpdir(), 'wce-cost-')); temps.push(d); return d }
after(() => { for (const d of temps) rmSync(d, { recursive: true, force: true }) })

// ---- which commits are built ---------------------------------------------------------------

const GITHUB = 'noreply@github.com', ADAM = 'person@example.com', BOT = 'bot@wcehoops.com'
function repo() {
  const dir = temp()
  const git = (args, env = {}) => execFileSync('git', args, { cwd: dir, encoding: 'utf8', env: { ...process.env, GIT_CONFIG_GLOBAL: '/dev/null', ...env } }).trim()
  git(['init', '-q', '-b', 'main'])
  for (const f of ['scripts/vercel-ignore.sh', '.github/scripts/site_change.sh']) { mkdirSync(path.join(dir, path.dirname(f)), { recursive: true }); cpSync(path.join(ROOT, f), path.join(dir, f)) }
  writeFileSync(path.join(dir, 'package.json'), '{}')
  let n = 0
  const commit = (subject, files, { author = ADAM, committer = GITHUB } = {}) => {
    for (const f of files) { mkdirSync(path.join(dir, path.dirname(f)), { recursive: true }); writeFileSync(path.join(dir, f), `${++n}`) }
    git(['add', '-A'])
    git(['-c', 'commit.gpgsign=false', 'commit', '-q', '--allow-empty', '-m', subject], { GIT_AUTHOR_NAME: 'a', GIT_AUTHOR_EMAIL: author, GIT_COMMITTER_NAME: 'c', GIT_COMMITTER_EMAIL: committer })
    return git(['rev-parse', 'HEAD'])
  }
  const vercel = (cwd = dir) => spawnSync('bash', ['scripts/vercel-ignore.sh'], { cwd, encoding: 'utf8', env: { ...process.env, VERCEL_ENV: 'production' } }).status === 0 ? 'skip' : 'build'
  commit('start', [], { committer: ADAM })
  return { dir, git, commit, vercel }
}

test('a merge that changes nothing on the site is not built; everything else still is', () => {
  const r = repo()
  const says = (want, why, ...c) => { r.commit(...c); assert.equal(r.vercel(), want, why) }
  says('skip', 'pipelines, tests, workflows and notes', 'Merge #1', ['pipeline/a/b.py', 'tools/x/check.mjs', '.github/workflows/w.yml', 'audit/ledger.json', 'OPERATIONS.md'])
  for (const f of ['public/a.json', 'src/App.jsx', 'api/mcp.js', 'scripts/lib/x.mjs', 'vercel.json', 'package.json', 'index.html', 'connector-skills/a/SKILL.md', 'data/x.json', 'something-new/x'])
    says('build', `${f} is, or may be, the site`, 'Merge #2', ['pipeline/a/b.py', f])
  says('build', "the Lab's payrolls live under pipeline/", 'Merge #3', ['pipeline/basketball/contracts/data/2026-27.json'])
  says('build', 'a push from a computer may carry earlier commits that change the site', 'Tests', ['tools/x/check.mjs'], { committer: ADAM })
  says('build', 'an empty commit asks for a build', 'ship it', [])
  says('build', '[deploy] always builds', '[deploy] tests', ['tools/x/check.mjs'])
  says('skip', "a bot's data waits for the batch", 'data', ['public/a.json'], { author: BOT, committer: BOT })
})

test('when a shallow copy hides what a merge changed, it is built', () => {
  const r = repo(), shallow = path.join(temp(), 'c')
  r.commit('Merge #1', ['pipeline/a/b.py'])
  execFileSync('git', ['clone', '-q', '--depth=1', `file://${r.dir}`, shallow])
  assert.equal(r.vercel(), 'skip')
  assert.equal(r.vercel(shallow), 'build')
})

test('data waiting behind a merge that was not built still counts as waiting, from the last real build', () => {
  const r = repo(), bot = { author: BOT, committer: BOT }
  const built = r.commit('Merge #1', ['src/App.jsx'])
  const one = r.commit('Football Savant: refresh', ['public/a.json'], bot)
  r.commit('Merge #2', ['pipeline/a/b.py'])
  const two = r.commit('Basketball Savant: refresh', ['public/b.json'], bot)
  const ask = () => JSON.parse(execFileSync('python3', ['-c', `import sys, json
sys.path.insert(0, ${JSON.stringify(path.join(ROOT, '.github', 'scripts'))})
import deploy_batch as D
p, last = D.waiting('HEAD')
print(json.dumps({'waiting': [c['sha'] for c in p], 'last': last and last['sha']}))`], { cwd: r.dir, encoding: 'utf8' }))
  assert.deepEqual(ask(), { waiting: [two, one], last: built })
  const site = r.commit('Merge #3', ['src/App.jsx'])
  assert.deepEqual(ask(), { waiting: [], last: site }, 'a merge that is built ships what waited')
  r.commit('Merge #4', ['tools/x/check.mjs'])
  assert.deepEqual(ask(), { waiting: [], last: site }, 'a skipped merge alone starts no deploy')
})

test('the site reads nothing from the folders a skipped merge may touch, but the ones the rule names', () => {
  const rule = readFileSync(path.join(ROOT, '.github/scripts/site_change.sh'), 'utf8')
  const folders = rule.match(/^NOT_SITE='\^\((.+)\)'$/m)[1].split('|').filter((x) => x.endsWith('/')).map((x) => x.replaceAll('\\', '').slice(0, -1))
  assert.ok(folders.includes('pipeline') && folders.includes('tools'), 'the rule could not be read')
  const files = ['vite.config.js', 'index.html', 'postcss.config.js']
  const walk = (d) => { for (const e of readdirSync(path.join(ROOT, d), { withFileTypes: true })) e.isDirectory() ? walk(`${d}/${e.name}`) : /\.(mjs|js|jsx|cjs|css)$/.test(e.name) && files.push(`${d}/${e.name}`) }
  for (const d of ['src', 'api', 'scripts']) walk(d)
  const name = folders.map((f) => f.replace('.', '\\.')).join('|')
  // a folder named as a path part ('..', 'pipeline', ...) or a relative path into it ('../../tools/...')
  const reads = new RegExp(`(?:\\.\\.|root|ROOT|cwd\\(\\))['"\`]?\\s*,\\s*['"\`](${name})\\b|['"\`](?:\\.\\.?/)+(${name})/`)
  const found = files.flatMap((f) => readFileSync(path.join(ROOT, f), 'utf8').split('\n').filter((l) => reads.test(l) && !/^\s*(\/\/|\*)/.test(l)).map((l) => `${f}: ${l.trim()}`))
  assert.deepEqual(found, ["scripts/lib/lab-contracts.mjs: const dir = path.join(publicDir, '..', 'pipeline', 'basketball', 'contracts', 'data')"],
    'the site now reads a folder that merges may skip: name it in SITE_TOO (.github/scripts/site_change.sh) and here')
  assert.match(rule, /^SITE_TOO='\^pipeline\/basketball\/contracts\/data\/'$/m)
  assert.ok(existsSync(path.join(ROOT, 'pipeline/basketball/contracts/data')))
})

// ---- the side work --------------------------------------------------------------------------

const mute = { log() {}, warn() {} }
const page = () => {
  const dist = temp(), body = JSON.stringify({ a: 'x'.repeat(5000), n: [1, 2, 3] })
  for (const f of ['savant-data.json', 'shots/12.json', 'shots/not-a-player.json']) { mkdirSync(path.join(dist, path.dirname(f)), { recursive: true }); writeFileSync(path.join(dist, f), body) }
  return { dist, body }
}
const listing = (d) => readdirSync(d, { recursive: true, withFileTypes: true }).filter((e) => e.isFile()).map((e) => { const p = path.join(e.parentPath, e.name); return [path.relative(d, p), readFileSync(p).toString('base64')] }).sort()

test('a job done by the worker leaves the same files as the job done in turn', async () => {
  const a = page(), b = page()
  startSideWork({ publicDir: a.dist, dist: a.dist, jobs: ['compress'] })
  const got = await sideJob(a.dist, 'compress', mute)
  assert.deepEqual(got, compressData(b.dist))
  assert.equal(got.length, 2)
  assert.deepEqual(listing(a.dist), listing(b.dist))
  assert.equal(gunzipSync(readFileSync(path.join(a.dist, 'savant-data.json.gz'))).toString(), a.body)
})

test('a worker that dies, or never started, hands its jobs back; a job that fails says why', async () => {
  const said = [], keep = console.warn
  console.warn = (s) => said.push(s)
  try {
    const { dist } = page(), dead = path.join(dist, 'dead.mjs')
    writeFileSync(dead, "import { parentPort } from 'node:worker_threads'\nparentPort.postMessage({ job: 'contract', value: 7, lines: [['log', 'hello']] })\nparentPort.postMessage({ job: 'lab', error: 'bad data' })\nsetTimeout(() => { throw new Error('out of memory') }, 50)\n")
    startSideWork({ publicDir: dist, dist, file: dead })
    const lines = []
    assert.equal(await sideJob(dist, 'contract', { log: (s) => lines.push(s) }), 7)
    assert.deepEqual(lines, ['hello'])
    await assert.rejects(sideJob(dist, 'lab', mute), /bad data/)
    assert.equal(await sideJob(dist, 'compress', mute), null, 'null means: do it on the main thread')
    assert.match(said.join(), /out of memory/)
    startSideWork({ publicDir: dist, dist, file: path.join(dist, 'missing.mjs') })
    assert.equal(await sideJob(dist, 'compress', mute), null)
    assert.equal(await sideJob('/nowhere', 'compress', mute), null)
  } finally { console.warn = keep }
})
