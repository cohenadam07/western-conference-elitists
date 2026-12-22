// B373: the fantasy week starts on Monday, and the week's earlier games are shown but never counted as still to come.
// The schedule is made up, in the shape projections.py team_games() writes (tests_b372.py checks that side): it starts
// on the Monday of last week. The page's functions are cut from public/savant-fantasy.js.
//   node --test tools/bug-squash/b373_week.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { makeModel } from '../../api/_fantasy.js'

const TODAY = '2026-12-22' // a Tuesday
const PAST = [['2026-12-15', 'YYY', 1], ['2026-12-21', 'YYY', 0]]
const AHEAD = [['2026-12-23', 'ZZZ', 1], ['2026-12-26', 'YYY', 0], ['2026-12-27', 'ZZZ', 0], ['2027-01-02', 'YYY', 1]]
const proj = (games) => ({
  log_cols: [], sched: { XXX: games },
  players: { 1: { name: 'A Player', team: 'XXX', pos: 'Guard', gp_rate: 0.5, status: null, log: [], ros: {}, pre: {}, y3: [] } },
})

const src = readFileSync(new URL('../../public/savant-fantasy.js', import.meta.url), 'utf8')
const cut = (name) => { // one line, or down to the closing brace at the margin
  const line = src.match(new RegExp(`\\nfunction ${name}\\(.*`)); assert.ok(line, name)
  return /\{$/.test(line[0]) ? src.slice(line.index, src.indexOf('\n}\n', line.index) + 3) : line[0] + '\n'
}
function page(d) {
  let first = null
  for (const s of Object.values(d.sched)) if (s.length && (!first || s[0][0] < first)) first = s[0][0]
  const P = { data: { ...d, firstGame: first } }
  return new Function('P', 'todayET', ['addDays', 'dow', 'weekBounds', 'teamGames'].map(cut).join('\n') + '; return { weekBounds, teamGames }')(P, () => TODAY)
}

for (const [where, model] of [['the page', page], ['the connector', (d) => makeModel(d, TODAY)]]) {
  test(`${where}: the week is Monday to Sunday`, () => {
    assert.deepEqual(model(proj([...PAST, ...AHEAD])).weekBounds(), ['2026-12-21', '2026-12-27'])
  })
  test(`${where}: a game already played is never counted as still to come`, () => {
    const now = model(proj([...PAST, ...AHEAD])), before = model(proj(AHEAD)), p = { team: 'XXX' }
    for (const w of ['week', 'next7', 'ros']) {
      const got = now.teamGames(p, w)
      assert.ok(got.length && got.every((g) => g[0] >= TODAY), w)
      assert.deepEqual(got, before.teamGames(p, w), w)
    }
  })
}

test('the All-Star break: a week with no games stays this week', () => {
  const m = makeModel(proj([['2026-12-15', 'YYY', 1], ['2027-01-02', 'YYY', 1]]), TODAY)
  assert.deepEqual(m.weekBounds(), ['2026-12-21', '2026-12-27'])
  assert.deepEqual(m.teamGames({ team: 'XXX' }, 'week'), [])
})

test('the connector: the Lock-In plan shows the week\'s played game and advises only on the rest', () => {
  const m = makeModel(proj([...PAST, ...AHEAD]), TODAY)
  const plan = m.lockPlan(m.byId.get(1), {}, null, null)
  assert.deepEqual(plan.all.map((g) => g[0]), ['2026-12-21', '2026-12-23', '2026-12-26', '2026-12-27'])
  assert.deepEqual(plan.future.map((g) => g[0]), ['2026-12-23', '2026-12-26', '2026-12-27'])
})
