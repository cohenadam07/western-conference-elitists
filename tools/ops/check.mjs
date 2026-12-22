// OPERATIONS.md states numbers and rules that live in code. Each test reads both and fails when they part.
// (Dec 9 2026: the first draft said a hand commit "starts nothing", that every committing run starts a Deploy batch
// look, that exit 2 means a held transaction, and that a stand-in id is "e" plus the ESPN id. None was true.)
//   node --test tools/ops/check.mjs        (npm run check:ops)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const read = (...p) => readFileSync(path.join(ROOT, ...p), 'utf8')
const OPS = read('OPERATIONS.md')
const WF = path.join(ROOT, '.github', 'workflows')
const flows = readdirSync(WF).filter(f => f.endsWith('.yml')).map(f => {
  const src = readFileSync(path.join(WF, f), 'utf8')
  return { file: f, src, name: (src.match(/^name:\s*(.+)$/m) || [])[1]?.trim().replace(/^['"]|['"]$/g, '') }
})
const flow = name => flows.find(w => w.name === name)
const one = (src, re, what) => { const m = src.match(re); assert.ok(m, `not found: ${what}`); return m[1] }

test('the numbers OPERATIONS.md gives are the code\'s', () => {
  const batch = read('.github', 'scripts', 'deploy_batch.py')
  const pairs = [
    ['GAP_H', one(batch, /^GAP_H = (\d+)/m, 'GAP_H'), one(OPS, /`GAP_H = (\d+)`/, 'GAP_H in OPERATIONS.md')],
    ['QUIET', one(batch, /^QUIET = \((\d+, \d+)\)/m, 'QUIET').replace(', ', '-'), one(OPS, /none from (\d+ to \d+) am ET/, 'QUIET in OPERATIONS.md').replace(' to ', '-')],
    ['WATCH_MINUTES', one(read('.github', 'workflows', 'deploy-batch.yml'), /WATCH_MINUTES: '(\d+)'/, 'WATCH_MINUTES'), one(OPS, /`WATCH_MINUTES` \((\d+)\)/, 'WATCH_MINUTES in OPERATIONS.md')],
    ['WARN_H', one(read('pipeline', 'basketball', 'gm', 'gm_update.py'), /^WARN_H = (\d+)/m, 'WARN_H'), one(OPS, /more than (\d+) hours\*\* \(`WARN_H`\)/, 'WARN_H in OPERATIONS.md')],
    ['STALE_DAYS', one(read('pipeline', 'basketball', 'gm', 'tenures.py'), /^STALE_DAYS = (\d+)/m, 'STALE_DAYS'), one(OPS, /more than (\d+) days behind the games\*\* \(`tenures.STALE_DAYS`\)/, 'STALE_DAYS in OPERATIONS.md')],
    ['RED_AFTER_DAYS', one(read('pipeline', 'basketball', 'contracts', 'complete.py'), /^RED_AFTER_DAYS = (\d+)/m, 'RED_AFTER_DAYS'),
      { third: '3', second: '2', fourth: '4' }[one(OPS, /red from the (\w+) day \(`RED_AFTER_DAYS`\)/, 'RED_AFTER_DAYS in OPERATIONS.md')]],
    ['MIN_FREE_GB (Mac)', one(read('pipeline', 'basketball', 'gm', 'peak.py'), /'MIN_FREE_GB', '(\d+)'/, 'peak.py floor'), one(OPS, /The default floor is (\d+) GB/, 'floor in OPERATIONS.md')],
    ['MIN_FREE_GB (cloud)', one(read('pipeline', 'basketball', 'gm', 'gm_cloud_run.sh'), /MIN_FREE_GB=\$\{MIN_FREE_GB:-(\d+)\}/, 'cloud floor'), one(OPS, /`MIN_FREE_GB=(\d+)` \(`gm_cloud_run.sh`/, 'cloud floor in OPERATIONS.md')],
    ['peak.py exit', one(read('pipeline', 'basketball', 'gm', 'peak.py'), /sys\.exit\((\d+)\)/, 'peak.py exit'), one(OPS, /`peak.py` exits (\d+)/, 'exit in OPERATIONS.md')],
  ]
  for (const [k, code, doc] of pairs) assert.equal(doc, code, `${k}: OPERATIONS.md says ${doc}, the code ${code}`)
})

test('exit 2 has the causes OPERATIONS.md lists, and a failed step is exit 1', () => {
  const up = read('pipeline', 'basketball', 'gm', 'gm_update.py')
  const block = up.slice(up.indexOf('warn = []'), up.indexOf('sys.exit(2)'))
  const causes = (block.match(/warn(?:\.append|\s*\+=)/g) || []).length
  assert.equal(causes, 3, `gm_update.py now has ${causes} reasons to exit 2: update OPERATIONS.md section 3`)
  for (const s of ['`WARN_H`', '`tenures.STALE_DAYS`', '`open_vacancies`']) assert.ok(OPS.includes(s), `OPERATIONS.md does not name ${s}`)
  assert.match(up, /if r\.returncode:\s*\n\s*raise SystemExit/, 'gm_update.run no longer turns a failed step into exit 1')
  assert.match(read('pipeline', 'basketball', 'gm', 'run_chain.sh'), /FAILED \$step[^\n]*exit 1/, 'run_chain.sh no longer exits 1 on a failed step')
})

test('the committing runs that start no Deploy batch look are the ones OPERATIONS.md names', () => {
  const db = flow('Deploy batch')
  const listed = new Set([...one(db.src, /workflow_run:\s*\n\s*workflows:\s*\n((?:\s*- .+\n)+)/, 'workflow_run list').matchAll(/- (.+)/g)].map(m => m[1].trim()))
  for (const n of listed) assert.ok(flow(n), `Deploy batch listens for "${n}", which is no workflow's name`)
  const writers = flows.filter(w => /contents: write/.test(w.src) && w.name !== 'Deploy batch').map(w => w.name)
  const unlisted = writers.filter(n => !listed.has(n)).sort()
  const para = OPS.slice(OPS.indexOf('Most product runs that commit data'), OPS.indexOf('What follows from this'))
  const named = writers.filter(n => para.replace(/\s+/g, ' ').includes(n)).sort()
  assert.deepEqual(named, unlisted, 'OPERATIONS.md section 1 names a different set of committing runs outside Deploy batch\'s list')
})

test('every push-path exclusion comes after the pattern it excludes from, and the table names it', () => {
  for (const w of flows) {
    const m = w.src.match(/\n  push:\s*\n(?:\s+branches:.*\n)?\s+paths:\s*\n((?:\s+- .+\n)+)/)
    if (!m) continue
    const pats = [...m[1].matchAll(/- '([^']+)'/g)].map(x => x[1])
    pats.forEach((p, i) => {
      if (!p.startsWith('!')) return
      const target = p.slice(1)
      const covers = q => !q.startsWith('!') && (q === target || (q.endsWith('/**') && target.startsWith(q.slice(0, -2))))
      assert.ok(pats.slice(0, i).some(covers), `${w.file}: '${p}' comes before any pattern that matches it, so it excludes nothing`)
      assert.ok(!pats.slice(i + 1).some(covers), `${w.file}: a pattern after '${p}' matches the file again`)
      if (w.name === 'Basketball Savant cloud refresh') {
        const row = OPS.split('\n').find(l => l.startsWith('| Basketball Savant cloud refresh'))
        assert.ok(row && row.includes(target.replace('pipeline/basketball/', '').split('/').slice(-2).join('/')), `the push table does not name the exclusion ${target}`)
      }
    })
  }
})

test('a stand-in id is what OPERATIONS.md says', () => {
  const cr = read('pipeline', 'basketball', 'cloud_refresh.py')
  assert.match(cr, /def is_standin\(pid\):[\s\S]{0,80}return int\(pid\) < 0/, 'is_standin no longer tests for a negative id')
  assert.ok(OPS.includes('his ESPN id with a minus sign'), 'OPERATIONS.md no longer describes the stand-in id')
})
