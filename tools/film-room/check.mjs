// The Film Room preview: its plays still add up, and the page keeps YouTube's rules.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
const read = (f) => readFileSync(new URL(`../../${f}`, import.meta.url), 'utf8')
const d = JSON.parse(read('public/film-room/401920685.json')), page = read('public/film-room.html')
const man = (name) => d.men.findIndex((m) => m[2] === name)
const line = (i) => {
  const mine = d.plays.filter((p) => p.p === i), fg = mine.filter((p) => p.k === 'fg'), ft = mine.filter((p) => p.k === 'ft')
  const sum = (a, f) => a.reduce((n, p) => n + f(p), 0)
  return [sum(mine, (p) => p.pts || 0), sum(fg, (p) => p.m), fg.length, sum(fg, (p) => (p.v === 3 ? p.m : 0)), fg.filter((p) => p.v === 3).length,
    sum(ft, (p) => p.pts), sum(ft, (p) => p.fta), mine.filter((p) => p.k === 'reb').length, d.plays.filter((p) => p.a === i).length]
}

test('three box-score lines, copied by hand from ESPN: points, FG, 3PT, FT, rebounds, assists', () => {
  assert.deepEqual(line(man('Braylon Mullins')), [23, 5, 12, 3, 8, 10, 11, 4, 0])
  assert.deepEqual(line(man('Silas Demary Jr.')), [21, 7, 17, 2, 4, 5, 7, 7, 4])
  assert.deepEqual(line(man('J.P. Estrella')), [19, 6, 7, 0, 1, 7, 8, 9, 3])
})

test('every number a reader taps has that many plays behind it', () => {
  d.men.forEach((m, i) => assert.deepEqual(line(i), d.box[i].slice(0, 9), m[2]))
})

test('both teams: points make the final, and fives of five cover 40 minutes', () => {
  for (const t of [0, 1]) {
    assert.equal(d.plays.filter((p) => d.men[p.p][1] === t).reduce((n, p) => n + (p.pts || 0), 0), d.final[t])
    const u = d.units.filter((x) => x[0] === t)
    assert.equal(u.reduce((n, x) => n + x[2], 0), 2400)
    assert.equal(u.reduce((n, x) => n + x[3], 0), d.final[t])
    assert.ok(u.every((x) => x[1].length === 5))
  }
})

test('a five\'s score is the sum of the clips its row plays', () => {
  for (const [t, five, , us, them] of d.units) {
    const got = [0, 0]
    for (const p of d.plays) if (p.pts && p.on[t].join() === five.join()) got[d.men[p.p][1] === t ? 0 : 1] += p.pts
    assert.deepEqual(got, [us, them], five.map((i) => d.men[i][3]).join(', '))
  }
})

test('real time runs forward and the first guess stays inside the video', () => {
  d.plays.forEach((p, i) => { const v = p.t + d.guess[p.s]; assert.ok(v > 0 && v < d.video.length && (!i || p.t >= d.plays[i - 1].t), p.d) })
  assert.equal(d.guess.length, d.half.length)
})

// The first version squeezed every stoppage to fit YouTube's automatic chapters, and every clip was off.
test('inside a stretch real time keeps pace with the game clock, so one reading times it', () => {
  let near = 0, all = 0
  d.line.forEach((l, i) => {
    const q = d.line[i - 1]
    if (!q || q[3] !== l[3] || q[0] !== l[0]) return
    assert.ok(l[2] - q[2] - (q[1] - l[1]) > -9, `the clock outran real time at ${l}`)
    all++; near += Math.abs(l[2] - q[2] - (q[1] - l[1])) <= 3
  })
  assert.ok(near / all > 0.55, `${near} of ${all}`)
})

test('the score at five moments in two game stories (AP, Field Level Media)', () => {
  const at = (h, c) => d.plays.filter((p) => p.pts && (p.h < h || (p.h === h && p.c >= c))).at(-1).sc
  assert.deepEqual(at(1, 389), [27, 25])  // Gayle's three-point play, 6:29
  assert.deepEqual(at(1, 0), [43, 30])    // halftime
  assert.deepEqual(at(2, 565), [64, 55])  // 9:25 left
  assert.deepEqual(at(2, 228), [78, 66])  // Estrella's tip-in, 3:48
  assert.deepEqual(at(2, 18), [83, 75])   // Gayle's layup, 18 seconds left
  assert.match(d.plays.find((p) => p.h === 1 && p.c === 36 && p.pts).d, /Landrew makes 25-foot three/)
  assert.match(d.plays.find((p) => p.h === 1 && p.c === 294 && p.k === 'ft').d, /McKenney at the line: 0 of 2/)
})

test("the demo's four stories play what their words say", () => {
  const [mullins, cadeau, five, close] = d.tour, at = (s) => s.plays.map((i) => d.plays[i])
  const pts = (s, t) => at(s).reduce((n, p) => n + (d.men[p.p][1] === t ? p.pts || 0 : 0), 0)
  assert.match(mullins.title, /his 23$/)
  assert.match(mullins.note, /^5 of 12 from the field, 10 of 11 at the line/)
  assert.equal(pts(mullins, 0), 23)
  assert.match(cadeau.note, /^8 misses and 5 turnovers/)
  assert.equal(cadeau.plays.length, 13)
  assert.match(five.title, /22 to 15$/)
  assert.deepEqual([pts(five, 0), pts(five, 1)], [22, 15])
  assert.deepEqual([pts(close, 0), pts(close, 1)], [85 - 78, 77 - 64]) // it was 78 to 64 with 4:00 left
})

test('a hand-checked time belongs to one clip, inside the video', () => {
  const keys = d.plays.map((p) => [p.h, p.c, p.k, d.men[p.p][0]].join(':'))
  assert.equal(new Set(keys).size, keys.length)
  for (const [k, v] of Object.entries(d.pins)) assert.ok(keys.includes(k) && v > 0 && v < d.video.length, k)
})

test('the page stays private and leaves the YouTube player alone', () => {
  assert.match(page, /name="robots" content="noindex,nofollow"/)
  assert.match(page, /Private demo/)
  assert.match(page, /youtube\.com\/t\/terms/)
  assert.match(page, /policies\.google\.com\/privacy/)
  assert.match(page, /www\.youtube\.com\/iframe_api/)
  assert.doesNotMatch(page, /<video|googlevideo|no-referrer|controls:0/)
  assert.doesNotMatch(page, /\u2014/)
  for (const f of ['src/App.jsx', 'public/wce-nav.js', 'vercel.json']) assert.ok(!read(f).includes('film-room'), `${f} links to the preview`)
})
