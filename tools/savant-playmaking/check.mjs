// tools/savant-playmaking/check.mjs: "Shots he sets up" on NBA Savant (pipeline/basketball/playmaking.py).
//
//   node --test tools/savant-playmaking/check.mjs      (npm run check:savant-playmaking; part of check:savant)
//
// 1. The math, the openness labels, the gate and every failure path: test_playmaking.py.
// 2. The published files hold together, counted again here from the per-player files: rows, pool, ranks, kinds.
// 3. The page has the section, the four leaderboard stats and their explainers.
// 4. The section itself (savant-playmaking.js), run on real files: ranked, small sample, too few, openness missing or old.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const DIR = path.join(ROOT, 'public/savant-ext/playmaking')
const json = (f) => JSON.parse(readFileSync(path.join(DIR, f), 'utf8'))
const page = readFileSync(path.join(ROOT, 'public/basketball-savant.html'), 'utf8')
const code = readFileSync(path.join(ROOT, 'public/savant-playmaking.js'), 'utf8')
const idx = json('index.json')
const row = (id) => Object.fromEntries(idx.cols.map((c, i) => [c, idx.players[id][i]]))

test('playmaking.py: hand-worked cases, openness labels, every failure path', () => {
  execFileSync('python3', ['-W', 'ignore', path.join(ROOT, 'tools/savant-playmaking/test_playmaking.py')], { stdio: 'pipe' })
})

test('the published files agree with each other', () => {
  const ids = Object.keys(idx.players)
  assert.deepEqual(readdirSync(path.join(DIR, 'p')).map((f) => f.replace('.json', '')).sort(), [...ids].sort())
  let n = 0, sum = 0, good = 0
  for (const id of ids) {
    const p = json(`p/${id}.json`), r = row(id)
    assert.equal(p.n, r.n, id)
    assert.equal(p.mates.reduce((t, m) => t + m[2], 0), p.n, id)
    assert.equal(Object.values(p.kinds).reduce((t, k) => t + k[0], 0), p.n, id)
    n += p.n; sum += p.n * r.look; good += p.n * r.good
    if (p.shots.length === p.n) {                 // his good looks counted again off the map, at the map's own rounding
      const near = p.shots.filter((s) => Math.abs(s[3] / 100 - idx.lg.shot) <= .0051).length
      assert.ok(Math.abs(p.shots.filter((s) => s[3] / 100 > idx.lg.shot).length - r.good * p.n) <= near + .1, id)
    }
    assert.equal(r.rank != null, r.n >= idx.pool.min && idx.pool.ranked, id)
  }
  assert.equal(n, idx.lg.n)
  assert.ok(Math.abs(sum / n - idx.lg.look) < 2e-4 && Math.abs(good / n - idx.lg.good) < 2e-4)
  const pool = ids.filter((id) => row(id).n >= idx.pool.min)
  assert.equal(pool.length, idx.pool.n)
  for (const id of pool) assert.equal(row(id).rank, 1 + pool.filter((x) => row(x).good > row(id).good).length, id)
})

test('the page: the section, the four stats and their explainers', () => {
  assert.match(page, /<div class="col pmk" id="pmk" hidden><\/div>/)
  assert.match(page, /<script src="savant-playmaking\.js\?v=\d+"><\/script>/)
  assert.match(page, /if\(window\.pmkCard\) window\.pmkCard\(\)/)
  const i = page.indexOf('const CFG  = ') + 'const CFG  = '.length
  const cfg = JSON.parse(page.slice(i, page.indexOf('\n};', i) + 2))
  for (const k of ['pmgood', 'pmlook', 'pmgain', 'pmopen']) {
    const m = cfg.metrics.find((x) => x.key === k)
    assert.ok(m && m.ext && m.first === '2026-27' && m.win === false && m.scope === 'board', k)
    assert.ok(new RegExp(`^ ${k}:\\{"what"`, 'm').test(page), `${k} has an explainer`)
  }
})

/* the section, drawn for one man with the page's few functions stood in for */
async function draw(id, name, index = idx) {
  const el = { hidden: true, innerHTML: '', querySelector: () => ({}), querySelectorAll: () => [] }
  const win = {}
  const fetch = async (u) => ({ ok: true, json: async () => JSON.parse(JSON.stringify(u.includes('index.json') ? index : json(u.split('playmaking/')[1].split('?')[0]))) })
  new Function('window', 'document', 'fetch', 'cur', 'curId', 'curSeason', 'colorAt', 'headURL', code)(win, { getElementById: () => el }, fetch, { name }, id, idx.season, () => 'red', () => 'x.png')
  win.pmkCard()
  for (let i = 0; i < 20; i++) await new Promise((r) => setTimeout(r, 1))
  return { hidden: el.hidden, text: el.innerHTML.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ') }
}
const pick = (f) => Object.keys(idx.players).find((id) => f(row(id)))

test('a ranked passer: his share, his rank, his pool and his range', async () => {
  const id = pick((r) => r.rank === 1), r = row(id), { text } = await draw(id, 'Test Passer')
  assert.match(text, new RegExp(`High-value shots ${Math.round(r.good * 100)}% `))
  assert.match(text, new RegExp(`1st of ${idx.pool.n} passers with 100\\+ assists, ${idx.season}\\. Likely range \\d+% to \\d+%`))
  assert.match(text, /Open shooters \d+% Average for his kinds of shots \d+%/); assert.match(text, /High-value doesn’t mean open/)
  assert.match(text, /Percentile among the/)
  assert.doesNotMatch(text, /undefined|NaN|null|—/)
})

test('the teammates he sets up most, in order, with the numbers in his file', async () => {
  const id = pick((r) => r.rank === 1), top = json(`p/${id}.json`).mates.slice(0, 5), { text } = await draw(id, 'Test Passer')
  assert.ok(top.every((m, i) => !i || top[i - 1][2] >= m[2]))
  for (const m of top) assert.ok(text.includes(`${m[1].replace(/&/g, '&amp;')} ${m[2]} ${m[3].toFixed(2)} ${m[4].toFixed(2)}`), m[1])
  assert.match(text, /Take one real assist: /)      // the one worked example, behind the i
})

test('25 to 99 assists: a small sample, no rank and no percentile', async () => {
  const { text } = await draw(pick((r) => r.n > 40 && r.n < 99), 'Test Passer')
  assert.match(text, /Small sample/); assert.match(text, /needs 100 to be ranked/)
  assert.doesNotMatch(text, /Percentile among|\d+(st|nd|rd|th) of|undefined|NaN|null/)
})

test('under 25 assists: where they went, and no grade', async () => {
  const { text } = await draw(pick((r) => r.n > 3 && r.n < 25), 'Test Passer')
  assert.match(text, /too few to say how good his passes were/); assert.match(text, /What it can’t tell you/)
  assert.doesNotMatch(text, /High-value shots|points a shot|Percentile among|undefined|NaN|null/)
})

test('openness that has not been read says so, and is never a zero', async () => {
  const id = pick((r) => r.rank === 1), { text } = await draw(id, 'Test Passer', { ...idx, open: null })
  assert.match(text, /Open shooters Not tracked yet/); assert.match(text, /How open his shooters were Not tracked yet/)
  assert.doesNotMatch(text, /% open|\d% Average for his kinds|His is/)
})

test('another season, or a man with no assists: no section', async () => {
  assert.equal((await draw('1', 'Nobody')).hidden, true)
  assert.equal((await draw(Object.keys(idx.players)[0], 'Test Passer', { ...idx, season: '2025-26' })).hidden, true)
})
