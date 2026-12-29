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

// The second demo: a real, openly licensed game that software tagged from its own film (open_game.py, align/).
const o = JSON.parse(read('public/film-room/gettysburg-2017.json')), open = read('public/film-demo.html')
const o2017 = o, o15 = JSON.parse(read('public/film-room/gettysburg-2015.json'))
const who = (name, o_ = o) => o_.men.findIndex((m) => m[2] === name)
const row = (i, o_ = o) => {
  const mine = o_.plays.filter((p) => p.p === i), k = (x) => mine.filter((p) => p.k === x), sum = (a, f) => a.reduce((n, p) => n + f(p), 0)
  const fg = k('fg'), three = fg.filter((p) => p.v === 3), ft = k('ft')
  return [sum(mine, (p) => p.pts || 0), sum(fg, (p) => p.m), fg.length, sum(three, (p) => p.m), three.length, sum(ft, (p) => p.pts), sum(ft, (p) => p.fta),
    k('reb').length, o_.plays.filter((p) => p.a === i).length, k('stl').length, k('blk').length, k('tov').length]
}

test('open game: three lines copied by hand from the official box score, then all 18 players', () => {
  assert.deepEqual(row(who('Helen Roberts')), [19, 5, 13, 3, 7, 6, 6, 1, 2, 1, 0, 2])
  assert.deepEqual(row(who('Emma Dorshimer')).slice(0, 7), [17, 6, 13, 3, 8, 2, 2])
  assert.deepEqual(row(who('Kassidy Lesher')).slice(0, 8), [16, 6, 8, 0, 0, 4, 5, 12])
  o.men.forEach((m, i) => assert.deepEqual(row(i), o.box[i], m[2]))
  for (const t of [0, 1]) assert.equal(o.men.reduce((n, m, i) => n + (m[1] === t ? row(i)[0] : 0), 0), o.final[t])
  assert.deepEqual(o.final, [58, 51])
})

test('second open game: three lines copied by hand from its box score, then all 23 players', () => {
  assert.deepEqual(row(who('Kevin Gladstone', o15), o15), [19, 8, 9, 1, 1, 2, 2, 3, 1, 1, 1, 0])
  assert.deepEqual(row(who('Sean Gordon', o15), o15), [12, 5, 8, 2, 2, 0, 0, 5, 6, 2, 0, 3])
  assert.deepEqual(row(who('Cedric Moune', o15), o15), [10, 3, 7, 0, 0, 4, 5, 7, 0, 2, 1, 2])
  o15.men.forEach((m, i) => assert.deepEqual(row(i, o15), o15.box[i], m[2]))
  for (const t of [0, 1]) assert.equal(o15.men.reduce((n, m, i) => n + (m[1] === t ? row(i, o15)[0] : 0), 0), o15.final[t])
  assert.deepEqual([o15.final, o15.men.length], [[62, 76], 23])
})

for (const [o, end] of [[o2017, 4160], [o15, 4096]]) test(`${o.id}: clips run forward, sit inside the film, and the page counts them honestly`, () => {
  const film = o.plays.filter((p) => p.t !== undefined)
  assert.deepEqual(o.count, [o.plays.length, film.length, film.filter((p) => p.ok).length])
  assert.ok(film.every((p) => p.t > 0 && p.t < end && (p.u === undefined || p.u >= p.t)))
  film.forEach((p, i) => assert.ok(!i || p.t >= film[i - 1].t - 20, `${p.d} is before the play ahead of it`))
  for (const s of o.tour) assert.ok(s.plays.length && s.plays.every((i) => o.plays[i].t !== undefined), s.title)
})

// When the ball reaches the rim, read off frames of the film by eye, not by the software. The last basket is one the official
// log has 10 seconds early (it went in at 2880): the late score shows that, so the clip has to be marked unsure.
const SEEN = [[2, 546, 1178.7], [3, 388, 2184.1], [4, 408, 3155.4], [4, 268, 3408.3]]
test('open game: four plays land where the eye sees them, and a wrong log time is flagged', () => {
  const at = (q, c, k) => o.plays.find((p) => p.q === q && p.c === c && p.k === k)
  for (const [q, c, seen] of SEEN) assert.ok(Math.abs(at(q, c, 'fg').t - seen) <= 2, `Q${q} ${c}: ${at(q, c, 'fg').t} against ${seen}`)
  assert.equal(at(4, 563, 'fg').ok, 0, 'a basket the score contradicts must not be called sure')
})

// The same by eye in the second game, on frames of the file the page plays.
const SEEN15 = [[1, 442, 1131.6], [1, 215, 1491.3], [1, 20, 1789], [2, 411, 3269.8], [2, 244, 3560.1]]
test('second open game: five baskets land where the eye sees them', () => {
  for (const [q, c, seen] of SEEN15) {
    const p = o15.plays.find((p) => p.q === q && p.c === c && p.k === 'fg' && p.m)
    assert.ok(Math.abs(p.t - seen) <= 1.5, `${q} ${c}: ${p.t} against ${seen}`)
  }
})

test('the page offers exactly the games it has data for, each credited', () => {
  const ids = [...open.matchAll(/\['([a-z]+-\d{4})','/g)].map((m) => m[1])
  assert.deepEqual(ids, ['gettysburg-2017', 'gettysburg-2015'])
  for (const id of ids) {
    const g = JSON.parse(read(`public/film-room/${id}.json`))
    assert.equal(g.id, id)
    assert.equal(g.video.licence, 'CC BY-ND 3.0')
    assert.match(g.video.src, /^https:\/\/archive\.org\/download\//)
    assert.doesNotMatch(JSON.stringify(g), /\u2014/)
  }
})

test('open game: the page is private, credits the film and plays it unchanged', () => {
  assert.match(open, /name="robots" content="noindex,nofollow"/)
  assert.match(open, /Private demo/)
  assert.equal(o.video.licence, 'CC BY-ND 3.0')
  assert.match(o.video.by, /Community Media/)
  assert.match(o.video.src, /^https:\/\/archive\.org\/download\//)
  assert.doesNotMatch(open + JSON.stringify(o), /\u2014/)
  assert.doesNotMatch(open, /playbackRate|drawImage/)
  for (const f of ['src/App.jsx', 'public/wce-nav.js', 'vercel.json']) assert.ok(!read(f).includes('film-demo'), `${f} links to the demo`)
})
