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
  // The rank is taken before `good` is rounded for the page, so two men who print the same `good` may hold either of the
  // places they share, and no other (B668: 0.5984 twice, ranked 51 and 52).
  for (const id of pool) {
    const { rank, good } = row(id), above = pool.filter((x) => row(x).good > good).length, level = pool.filter((x) => row(x).good === good).length
    assert.ok(rank > above && rank <= above + level, `${id}: ranked ${rank}, belongs in ${above + 1} to ${above + level}`)
  }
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
async function draw(id, name, index = idx, colorAt = () => 'red') {
  const el = { hidden: true, innerHTML: '', querySelector: () => ({}), querySelectorAll: () => [] }
  const win = {}
  const fetch = async (u) => ({ ok: true, json: async () => JSON.parse(JSON.stringify(u.includes('index.json') ? index : json(u.split('playmaking/')[1].split('?')[0]))) })
  new Function('window', 'document', 'fetch', 'cur', 'curId', 'curSeason', 'colorAt', 'headURL', code)(win, { getElementById: () => el }, fetch, { name }, id, idx.season, colorAt, () => 'x.png')
  win.pmkCard()
  for (let i = 0; i < 20; i++) await new Promise((r) => setTimeout(r, 1))
  return { hidden: el.hidden, html: el.innerHTML, text: el.innerHTML.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ') }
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

test('his most common setups, counted again off the map, shot by shot', () => {
  let seen = 0
  for (const id of Object.keys(idx.players)) {
    const p = json(`p/${id}.json`), by = {}
    if (p.shots.length !== p.n) continue
    for (const [, , m, pts, k] of p.shots) {
      const o = by[`${m}|${k}`] ||= { n: 0, pts: 0 }
      o.n++; o.pts += pts / 100
    }
    for (const [m, k, n, look, yes, no] of p.pairs) {
      const o = by[`${m}|${k}`]
      assert.equal(o.n, n, id); assert.ok(yes + no <= n, id); assert.ok(Math.abs(o.pts / o.n - look) < .0052, id); seen++
    }
    const want = Object.values(by).map((o) => o.n).filter((n) => n >= 3).sort((a, b) => b - a).slice(0, 5)
    assert.deepEqual(p.pairs.map((x) => x[2]), want, id)
  }
  assert.ok(seen > 1000)
})

// The repo and the site are public and the NBA's defender counts are not ours to publish (Adam, Dec 30 2026: "keep them
// private"). Only a passer's season totals are, so no shot may carry how open it was.
test('nothing published says how open any one shot was', () => {
  const lob = idx.kinds.indexOf('lob')
  assert.deepEqual(Object.keys(idx.open).sort(), ['days', 'missing', 'through', 'untracked']); assert.equal(typeof idx.open.days, 'number')
  for (const id of Object.keys(idx.players)) {
    const p = json(`p/${id}.json`)
    for (const s of p.shots) assert.equal(s.length, 5, id)
    for (const e of p.ex) assert.deepEqual(Object.keys(e), ['tag', 'p', 'd', 'q', 'k', 'v', 's', 'l', 'c'], id)
    if (p.open) assert.deepEqual(Object.keys(p.open).sort(), ['kinds', 'mix', 'read', 'settled', 'share'], id)
    if (p.n < 25) assert.equal(p.open, null, id)
    for (const v of Object.values(p.open?.kinds || {})) assert.equal(typeof v, 'number', id)
    assert.ok(p.pairs.every((x) => x[1] !== lob || (x[4] === 0 && x[5] === 0)), id)
  }
  const raw = execFileSync('git', ['ls-files', 'pipeline', 'public', 'research', 'data', 'tools'], { cwd: ROOT, maxBuffer: 1 << 28 }).toString().split('\n')
  assert.deepEqual(raw.filter((f) => /openness/i.test(f)), ['pipeline/basketball/openness_days.py'])
})

test('the setups on a card are the ones in his file', async () => {
  const id = pick((r) => r.rank === 1), p = json(`p/${id}.json`), { text } = await draw(id, 'Test Passer')
  for (const [m, k, n, look, yes, no] of p.pairs) {
    const open = idx.kinds[k] === 'lob' ? '' : `${yes} of ${yes + no} `      // no open count on lobs and dunks
    assert.match(text, new RegExp(`${p.mates[m][1].replace(/[.]/g, '\\.')} [A-Z][a-z ]+ ${n} ${open}${look.toFixed(2)}`))
  }
  assert.match(text, /Open only counts shots we’re sure about\./)
  assert.match(text, /Take one real assist: /)      // the one worked example, behind the i
})

test('the map: each shot is colored against that shooter’s own usual shot, not the league’s', async () => {
  const id = pick((r) => r.rank === 1), p = json(`p/${id}.json`), { html, text } = await draw(id, 'Test Passer', idx, (v) => `c${v.toFixed(3)}`)
  const got = [...html.matchAll(/<circle cx="(-?\d+)" cy="(-?\d+)" r="\d" fill="c([\d.]+)"/g)].map((m) => [+m[1], +m[2], +m[3]])
  // worked again: 0.50 under his usual shot is the bluest (0), his usual is gray (50), 0.70 over it is the reddest (100)
  const want = p.shots.map(([x, y, m, pts]) => { const gap = pts / 100 - p.mates[m][4]; return [x, -y, Math.min(100, Math.max(0, gap < 0 ? 50 + 100 * gap : 50 + gap / .014))] })
  assert.equal(got.length, p.shots.length)
  got.forEach((g, i) => assert.ok(g[0] === want[i][0] && Math.abs(g[1] - want[i][1]) < 1e-9 && Math.abs(g[2] - want[i][2]) < .002, `${g} / ${want[i]}`))
  assert.ok(got.some((g) => g[2] < 50) && got.some((g) => g[2] > 50))
  assert.match(text, /Gray is a usual shot for that shooter\. Red is better than usual for him, blue is worse\./)
  assert.doesNotMatch(text, /Red is a high-value shot|average NBA shot\. Red/)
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
