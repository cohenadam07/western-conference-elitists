// B44, B79 (Dec 2026): the explainers on NBA Savant's page are the ones their source writes.
//     node --test tools/bug-squash/explainers.mjs          (part of npm run check:bug-squash)
//
// tools/savant-explainers/explainers.py writes every stat's explainer into public/basketball-savant.html (`const
// EXPL={...}`, one line a stat), and the connector's nba_leaderboard and profile read them from there. Nothing held
// the two together, and they drifted both ways. The page lacked what the source had: the transition stats still said
// "within 7 seconds of a steal or a defensive rebound" after the 10-second rule (B79), and rebound chance % lacked the
// note that the NBA changed how it counts rebound chances in 2024-25 and 2025-26 (B44: decided keep and label, the
// label never went live). The source lacked what the page had: NBA Savant 2.12.0 put the four positions into the
// page's position explainers by hand, so running the writer would have put "Guard, Wing or Big" back. Measured Dec 18
// 2026: five of 343 lines differed.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const page = readFileSync(path.join(ROOT, 'public/basketball-savant.html'), 'utf8')
const i = page.indexOf('const EXPL={'), j = page.indexOf('\n};', i) + 3
const onPage = page.slice(i, j)
const rendered = execFileSync('python3', ['-W', 'ignore', '-c', 'import sys; sys.path.insert(0, "tools/savant-explainers"); import explainers; sys.stdout.write(explainers.render())'],
  { cwd: ROOT, encoding: 'utf8', maxBuffer: 64 << 20 })
const lines = (s) => Object.fromEntries(s.split('\n').slice(1, -1).map((l) => [l.slice(1, l.indexOf(':')), l.replace(/,$/, '')]))

test('every explainer on the page is the one explainers.py writes, and none is missing either way', () => {
  const a = lines(onPage), b = lines(rendered)
  const differ = Object.keys({ ...a, ...b }).filter((k) => a[k] !== b[k])
  assert.deepEqual(differ, [], `differ (run python3 tools/savant-explainers/explainers.py, after putting any hand edit of the page into its source): ${differ.join(', ')}`)
  assert.equal(onPage, rendered)
})

test('the live explainers say what was decided: the counting change, the 10-second rule, four positions', () => {
  const a = lines(onPage)
  for (const k of ['rebconv', 'rebadj']) assert.match(a[k], /changed how it counts rebound chances twice/, k)
  assert.match(a.rebadj, /It can pass 100%: the NBA's tracking counts a few chances both as his rebound and as deferred/, 'B78')
  assert.match(a.trfreq, /within 10 seconds of the opponent's miss/)
  assert.doesNotMatch(a.trfreq, /within 7 seconds of his team winning the ball/)
  assert.match(a.tm_rpos, /Guard, Wing, Forward or Center/)
  assert.match(a.tm_posrank, /forwards against forwards, centers against centers/)
})
