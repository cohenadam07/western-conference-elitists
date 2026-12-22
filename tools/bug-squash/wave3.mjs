// Checks for the Dec 8 2026 bug squash, wave 3, on the JavaScript side: NBA Coaching Savant's connector
// (api/_bcoaching.js) and page sources. Each fails on the bug it is named for. Offline, made-up coaches.
//
//   node --test tools/bug-squash/wave3.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { afterLossLine, careerPool, contextBlock, seasonLines, tempoControl } from '../../api/_bcoaching.js'
import { ordinal } from '../../api/_core.js'

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..')
const PAGE = (f) => readFileSync(path.join(ROOT, 'tools/savant-bcoaching/page-src', f), 'utf8')
const IDX = { meta: { rules: { min_season_games: 41, min_career_seasons: 3, min_career_games: 150 } } }

test('B16: after a loss vs a win is worded by its sign, never "−1.9 points more"', () => {
  assert.equal(afterLossLine(-1.9), 'After a loss the rotation ran 1.9 percentage points less off script than after a win.')
  assert.equal(afterLossLine(2.04), 'After a loss the rotation ran 2.0 percentage points more off script than after a win.')
  assert.equal(afterLossLine(0.02), 'After a loss the rotation ran as close to script as after a win.')
  for (const d of [-7, -0.4, 0.6, 3]) assert.doesNotMatch(afterLossLine(d), /[−-]\d/)
  // the page's tile says the same
  const src = PAGE('04-season.js')
  assert.match(src, /d > 0 \? 'more' : 'less'/)
  assert.doesNotMatch(src, /signed\(100 \* \(rot\.after_loss - rot\.after_win\)\)/)
})

test('B25: tempo control over seasons is Σxy ÷ Σx², bounded where a mean of ratios ran to 197%', () => {
  // two seasons: one with close usual paces and a wild ratio, one with far-apart paces and a sane one
  const S = [
    { splits: { tempo: { toward_own: 1.9, n: 40, sxx: 4, sxy: 7.6 } } },
    { splits: { tempo: { toward_own: 0.55, n: 42, sxx: 400, sxy: 220 } } },
  ]
  const t = tempoControl(S)
  assert.equal(+t.toFixed(4), +((7.6 + 220) / 404).toFixed(4))
  assert.ok(t > 0 && t < 1)
  // the old figure: games-weighted mean of the season figures
  assert.ok((1.9 * 40 + 0.55 * 42) / 82 > 1.2)
  // files from before the fix keep their old mean
  assert.equal(tempoControl([{ splits: { tempo: { toward_own: 0.5, n: 10 } } }]), 0.5)
  assert.equal(tempoControl([{ splits: {} }]), null)
  // the stat's window, as the card's career value (review F2): a 2001-02 season is outside tempo control's
  const W = [{ season: '2001-02', splits: { tempo: { toward_own: 0.9, n: 82, sxx: 900, sxy: 810 } } }, { season: '2003-04', splits: { tempo: { toward_own: 0.4, n: 82, sxx: 300, sxy: 120 } } }, { season: '2004-05', splits: { tempo: { toward_own: 0.2, n: 82, sxx: 100, sxy: 20 } } }]
  assert.equal(tempoControl(W, '2002-03'), 140 / 400)
  assert.equal(tempoControl(W), 950 / 1300)
  assert.match(PAGE('05-sections.js'), /s\.season >= \(STATS\.tempo_ctl\?\.first/)
  // the page uses the same sums
  assert.match(PAGE('05-sections.js'), /s\.splits\.tempo\.sxx/)
})

test('B25: a tempo figure under its settle point (41 games) says so, page and connector', () => {
  const idx = { ...IDX, stats: [{ key: 'tempo_ctl', thr: 41 }], league: {} }
  const season = (g, sxx, sxy) => ({ season: '2021-22', team: 'ATL', g, net: 0, splits: { tempo: { toward_own: sxy / sxx, n: g, sxx, sxy } } })
  const short = contextBlock(idx, { seasons: [season(25, 30, 12)] })
  assert.equal(short.structured.tempo_small_sample, true)
  assert.match(short.lines.at(-1), /40% .*\(25 games, under its settle point of 41: small sample\)/)
  const full = contextBlock(idx, { seasons: [season(82, 300, 150)] })
  assert.equal(full.structured.tempo_small_sample, false)
  assert.doesNotMatch(full.lines.at(-1), /small sample/)
  assert.match(PAGE('05-sections.js'), /under its settle point of \$\{tthr\}/)
})

test('B01/B08: the career pool says season by season', () => {
  const s = { first: '1996-97' }
  assert.match(careerPool(IDX, s, { first: '2002-03' }), /^head coaches with 3\+ seasons and 150\+ games 2002-03 on: his percentile within each season, averaged by games, ranked among them$/)
  assert.match(PAGE('03-coach.js'), /ranked careers, each placed within his own seasons first/)
  assert.match(PAGE('02-core.js'), /his place within each season, games-weighted.*ranked among them/)
})

test('B28: a career before 1996-97 has its seasons, from Basketball-Reference\'s records', () => {
  const p = {
    seasons: [],
    records: [
      { season: '1949-50', team: 'TRI', lg: 'NBA', g: 57, w: 28, l: 29, pg: 3, pw: 1, pl: 2 },
      { season: '1950-51', team: 'BOS', lg: 'NBA', g: 69, w: 39, l: 30, pg: 2, pw: 0, pl: 2 },
      { season: '1965-66', team: 'BOS', lg: 'NBA', g: 80, w: 54, l: 26, pg: 17, pw: 11, pl: 6, remarks: 'Won Finals' },
    ],
  }
  const { rows, lines } = seasonLines(IDX, p, false)
  assert.equal(rows.length, 3)
  assert.deepEqual(rows.map((r) => r.season), ['1965-66', '1950-51', '1949-50'])
  assert.equal(rows[0].source, 'Basketball-Reference season record')
  assert.equal(rows[0].playoff_record, '11–6')
  assert.ok(lines.includes('1965-66 BOS 54–26 · playoffs 11–6 · Won Finals'))
  assert.ok(lines.some((l) => l.startsWith('Seasons with no game-level data')))
  // a season the game-level data holds is not listed twice
  const q = { ...p, seasons: [{ season: '1965-66', team: 'BOS', g: 80, w: 54, l: 26, net: 6.1 }] }
  assert.equal(seasonLines(IDX, q, false).rows.filter((r) => r.season === '1965-66').length, 1)
})

test('B04: every ordinal the connector writes is the shared rule (2nd, 22nd, 92nd, 112th)', () => {
  assert.deepEqual([1, 2, 3, 11, 12, 13, 22, 92, 101, 112].map(ordinal), ['1st', '2nd', '3rd', '11th', '12th', '13th', '22nd', '92nd', '101st', '112th'])
  const p = { seasons: [{ season: '2025-26', team: 'SAS', g: 82, w: 62, l: 20, net: 8.2, rotation: { off_script: 0.2 }, pct: { stability: 2 } }] }
  assert.match(seasonLines(IDX, p, false).lines[1], /\(2nd of the season\)/)
  for (const f of ['api/_bcoaching.js', 'api/_basketball-ext.js']) assert.doesNotMatch(readFileSync(path.join(ROOT, f), 'utf8'), /\}th\b/, f)
})

test('B05: the arrival chart draws every season of the stint, not the first alone', () => {
  const src = PAGE('05-sections.js')
  assert.match(src, /for \(let j = 2; j <= last; j\+\+\) later \+= dot\(j/)
  assert.match(src, /his later seasons/)
})
