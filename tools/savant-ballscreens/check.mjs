// tools/savant-ballscreens/check.mjs: the NBA's Ball Screen Actions on NBA Savant (ball_screens.py).
//
//   node --test tools/savant-ballscreens/check.mjs      (npm run check:savant-ballscreens; part of check:savant)
//
// 1. The math and the gate: test_ball_screens.py (real Denver rows, the second calculation, hand-worked
//    cases, and every failure path: nothing published, the alarm raised, the reason written).
// 2. The page knows every stat: each ball-screen key in ext_config is in the page's CFG and EXPL, the
//    card has its Ball screens panel (XPANELS, XRENDER, x_bs), and the team page has its block and tm_bs.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const page = readFileSync(path.join(ROOT, 'public/basketball-savant.html'), 'utf8')
const teams = readFileSync(path.join(ROOT, 'public/savant-teams.js'), 'utf8')

test('ball_screens.py: real rows, second calculation, hand-worked cases, failure paths', () => {
  execFileSync('python3', ['-W', 'ignore', path.join(ROOT, 'tools/savant-ballscreens/test_ball_screens.py')], { stdio: 'pipe' })
})

test('every ball-screen stat is on the page with its explainer', () => {
  const keys = JSON.parse(execFileSync('python3', ['-c',
    'import sys,json;sys.path.insert(0,"pipeline/basketball");import ball_screens as B;print(json.dumps(B.KEYS))'], { cwd: ROOT, encoding: 'utf8' }))
  assert.equal(keys.length, 18)
  const i = page.indexOf('const CFG  = ') + 'const CFG  = '.length
  const cfg = JSON.parse(page.slice(i, page.indexOf('\n};', i) + 2))
  for (const k of keys) {
    const m = cfg.metrics.find((x) => x.key === k)
    assert.ok(m, `${k} in CFG`)
    assert.ok(m.ext && m.first === '2025-26' && m.win === false, `${k}: ext, first 2025-26, season totals only`)
    assert.ok(new RegExp(`^ ${k}:\\{"what"`, 'm').test(page), `${k} has an explainer`)
  }
  for (const k of ['x_bs', 'tm_bs']) assert.ok(new RegExp(`^ ${k}:\\{"what"`, 'm').test(page), `${k} explainer`)
  assert.match(page, /\['bs','Ball screens'\]/)
  assert.match(page, /^ {2}bs:function\(d\)\{/m)
})

test('the team page shows the block and ranks it', () => {
  assert.match(teams, /xk\('Ball screens','tm_bs'\)/)
  assert.match(teams, /bs_d_ppp:1/)
  assert.match(teams, /t\.bs&&t\.bs\.why\) h\+=/)      // the NBA's team table is behind: the reason, no numbers (B510)
  assert.match(teams, /\['Ball screens',\[\['Ball screens \/ 100 poss','bs_o_per100'/)
})
