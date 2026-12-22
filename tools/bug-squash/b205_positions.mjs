// tools/bug-squash/b205_positions.mjs — B205: text that still said NBA Savant's position groups are Guard, Wing and Big
// after 2.12.0 (Dec 18 2026) moved them to Guard, Wing, Forward and Center.
//
//   node --test tools/bug-squash/b205_positions.mjs     (part of npm run check:bug-squash)
//
// Root cause: 2.12.0 changed the data, the pipeline and the tools, and nothing tied the words to the data, so a list
// typed into prose stayed as it was. The groups here are read from the newest season's own rows: a fifth group, or a
// renamed one, fails every place below until its words follow. The connector's skills are held the same way by
// tools/savant-mcp/skills.mjs. CBB, international and draft pages keep Guard, Wing, Big and are not checked here.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { nbaGroups, positionLists } from './positions.mjs'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const read = (f) => readFileSync(path.join(ROOT, f), 'utf8')
const GROUPS = nbaGroups(ROOT)

// Every list of three or more position groups in this text must be the product's own.
function holds(text, where, { least = 1 } = {}) {
  const found = positionLists(text)
  assert.ok(found.length >= least, `${where}: no list of the position groups found, so nothing was checked`)
  for (const x of found) assert.deepEqual(x.groups, GROUPS, `${where} says "${x.text}"; NBA Savant's groups are ${GROUPS.join(', ')}`)
}

test('the finder reads the lists people write, and nothing shorter', () => {
  assert.deepEqual(positionLists('(guards, wings or bigs)').map((x) => x.groups), [['Big', 'Guard', 'Wing']])
  assert.deepEqual(positionLists('the same Guard/Wing/Forward/Center').map((x) => x.groups), [['Center', 'Forward', 'Guard', 'Wing']])
  assert.deepEqual(positionLists('two guards, two wings and a big; Forward or Center; guards, forwards and centers'), [])
})

test('NBA Savant\'s search page and link previews name its groups', async () => {
  const { TOOLS } = await import(path.join(ROOT, 'scripts/lib/seo-content.mjs'))
  holds(JSON.stringify(TOOLS['basketball-savant.html']), 'scripts/lib/seo-content.mjs, NBA Savant')
})

test('every explainer on NBA Savant\'s page names its groups', () => {
  const page = read('public/basketball-savant.html')
  const i = page.indexOf('const EXPL={')
  holds(page.slice(i, page.indexOf('\n};', i)), 'public/basketball-savant.html explainers', { least: 2 })
})

test('how Savant value is calculated names its groups', () => {
  holds(read('tools/savant-value/HOW-ITS-CALCULATED.md'), 'tools/savant-value/HOW-ITS-CALCULATED.md')
})

test('Dynasty Exchange has a word for every group, and its modes cover them under the names the API gives', async () => {
  const src = read('src/pages/DynastySwipe.jsx')
  const words = new Function(`return ${src.match(/const POS_WORD = (\{[^}]*\})/)[1]}`)()
  for (const g of GROUPS) assert.ok(words[g], `POS_WORD has no word for ${g}: its cards read "vs position"`)
  const modes = new Function(`return ${src.match(/export const SWIPE_MODES = (\[[\s\S]*?\n\])/)[1]}`)()
  const { MODES } = await import(path.join(ROOT, 'api/_dynasty-swipe.js'))
  for (const [k, label] of modes) assert.equal(label, MODES[k].label, `mode ${k}`)
  for (const g of GROUPS) assert.ok(['guard', 'wing', 'big'].some((k) => MODES[k].test([g, 0, 25])), `no position mode deals a ${g}`)
})
