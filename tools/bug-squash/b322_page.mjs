// B322 and B323: what the NBA Savant card says when play types miss a new team's games, and when a season has no
// month chart. The functions are cut from the page itself.
//   node --test tools/bug-squash/b322_page.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const page = readFileSync(new URL('../../public/basketball-savant.html', import.meta.url), 'utf8')
const cut = (name) => {
  const m = page.match(new RegExp(`\\nfunction ${name}\\([\\s\\S]*?\\n}\\n`))
  assert.ok(m, `${name} is not in the page`)
  return m[0]
}

test('B322: a traded man\'s panel names the games it covers and the ones it does not', () => {
  const note = new Function(`${cut('ptGamesNote')} return ptGamesNote`)()
  assert.equal(note([['NOP', 9, 9], ['PHX', 0, 6]], 3), 'Play types cover his 9 games with NOP; the NBA has not added his 6 PHX games yet.')
  assert.equal(note([['MEM', 12, 20]], 3), 'Play types cover 12 of his 20 games; the NBA has not added the rest yet.')
  assert.equal(note([['LAC', 24, 24], ['DEN', 0, 3]], 3), '')      // 3 behind: the feed's usual lag
  assert.equal(note([['DEN', 27, 27]], 3), '')
  assert.equal(note(undefined, 3), '')                              // a file from before this
  assert.equal(note([['NOP', 9, 9], ['PHX', 0, 6]], undefined), '') // a finished season has no cutoffs
})

test('B322: the panel prints it', () => {
  assert.match(cut('renderPlayTypes'), /ptGamesNote\(cur\.ptg,meta\.short_games\)/)
})

test('B323: no month chart says why', () => {
  const say = new Function(`${page.match(/\nconst MONTHS_FROM=.*\n/)[0]}${cut('rcNoMonths')} return rcNoMonths`)()
  assert.match(say('Nikola Jokić', '2026-27', '2026-27'), /^Month charts are not built yet for 2026-27, the season in progress\./)
  assert.equal(say('LeBron James', '2008-09', '2026-27'), 'Month charts start in 2011-12.')
  assert.equal(say('A Player', '2024-25', '2026-27'), 'No month-by-month data for A Player in 2024-25.')
})

test('B323: the first season in the message is the first on file', () => {
  const index = JSON.parse(readFileSync(new URL('../../public/months/index.json', import.meta.url), 'utf8'))
  assert.equal(Object.values(index).flat().sort()[0], page.match(/MONTHS_FROM='([^']+)'/)[1])
})
