// B63 (Dec 2026): a percentile written as value + 'th' reads "1th", "2th", "3th", "21th". UFC Savant's
// "Where he can be beaten" banner did it for 3,022 of 13,659 weak spots, and NBA Savant's rolling-chart
// tooltip did it too. Every page has, or now has, an ordinal helper; this keeps a hand-typed "th" out.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..')
const PUB = path.join(ROOT, 'public')

// A value followed by a typed "th": '...'+x+'th...' or `${x}th`. The helpers themselves (which return
// n+'th' after checking 11-13) and fixed numbers in text ("25th percentile") are not this.
const TYPED = [/\+\s*['"]th\b/, /\$\{[^}]+\}th\b/]
const HELPER = /%\s*100|t\s*>=\s*11|11\s*&&|\(n%10\)|\[n%10\]|n%10\]/
// Axis ticks over fixed values that all take "th" (the coaching pages' percentile axes: 0th, 25th ... 100th).
const FIXED = /for \(const g of \[0, 25, 50, 75, 100\]\)/

function offenders(file) {
  const out = []
  readFileSync(file, 'utf8').split('\n').forEach((line, i) => {
    if (HELPER.test(line) || FIXED.test(line)) return
    if (TYPED.some((re) => re.test(line))) out.push(`${path.basename(file)}:${i + 1}`)
  })
  return out
}

// The GM page's draft line ("went 21th") is the contract work's to change (GM code belongs there); it is
// listed so a new one anywhere fails, and so this tells you to take it off the list once it is fixed.
const KNOWN = { 'gm-savant.html': 1 }

test('no page writes a percentile or rank as a number plus a typed "th"', () => {
  const files = readdirSync(PUB).filter((f) => f.endsWith('.html') || f.endsWith('.js')).map((f) => path.join(PUB, f))
  const found = {}
  for (const f of files) for (const o of offenders(f)) (found[o.split(':')[0]] ||= []).push(o)
  for (const [f, n] of Object.entries(KNOWN)) {
    assert.equal((found[f] || []).length, n, `${f}: the known typed "th" is fixed or moved; update KNOWN (${(found[f] || []).join(', ')})`)
    delete found[f]
  }
  assert.deepEqual(found, {}, 'a page types "th" after a value: use the page\'s ordinal helper')
})

function helper(file, name) {
  const src = readFileSync(path.join(PUB, file), 'utf8')
  const line = src.split('\n').find((l) => l.startsWith(`function ${name}(`))
  assert.ok(line, `${file}: no ${name}()`)
  return new Function(`${line}; return ${name}`)()
}

const CASES = [[1, '1st'], [2, '2nd'], [3, '3rd'], [4, '4th'], [11, '11th'], [12, '12th'], [13, '13th'], [21, '21st'], [22, '22nd'], [23, '23rd'], [99, '99th'], [101, '101st'], [111, '111th'], [2.6, '3rd']]

test('UFC Savant\'s weak-spot banner prints 1st, 2nd, 3rd, 21st', () => {
  const ordinal = helper('ufc-savant.html', 'ordinal')
  for (const [n, want] of CASES) assert.equal(ordinal(n), want, `ufc ordinal(${n})`)
  const src = readFileSync(path.join(PUB, 'ufc-savant.html'), 'utf8')
  const banner = src.split('\n').find((l) => l.includes('wk-flaw') && l.includes('flaws.map'))
  assert.ok(banner && banner.includes('ordinal(f.pct)'), 'the weak-spot banner no longer prints its percentile through ordinal()')
})

test('NBA Savant\'s rolling chart tooltip prints its percentile through ordinal()', () => {
  const ordinal = helper('basketball-savant.html', 'ordinal')
  for (const [n, want] of CASES) assert.equal(ordinal(n), want, `nba ordinal(${n})`)
  const src = readFileSync(path.join(PUB, 'basketball-savant.html'), 'utf8')
  const tip = src.split('\n').find((l) => l.includes(' pct)') && l.includes('p.pct!=null'))
  assert.ok(tip && tip.includes('ordinal(p.pct)'), 'the rolling chart tooltip no longer prints its percentile through ordinal()')
})
