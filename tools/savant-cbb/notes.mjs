// Check for what Adam's notes of Dec 29, 2026 added to CBB Savant: the All-Savant teams cut two ways at once, the Player of the Year, ages that
// are stand-ins, how far luck can move an on/off, one game against his usual, the splits cut from the game log, the words about the NCAA's
// quadrants, the stat search, and the site header in the page's own color. Each number is worked out a second way, by other code or by hand.
//
//   node --test tools/savant-cbb/notes.mjs        (part of check:savant-cbb and check:savant)
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { createServer } from 'node:http'
import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'
import '../../public/savant-cbb.js'

const M = globalThis.SavantCBB, C = M.COL
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const CBB = path.join(ROOT, 'public', 'cbb')
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))).toString('utf8'))
const seasons = readdirSync(path.join(CBB, 's')).map((f) => f.slice(0, 7)).sort()
const current = read('index').current
const docs = new Map(seasons.map((s) => [s, read('s/' + s)]))
const near = (a, b, by, why) => assert.ok(Math.abs(a - b) <= by, `${why}: ${a} against ${b}`)
/* a function of the page's own, by name, run here rather than copied */
const fn = (name) => { const i = html.indexOf(`\nfunction ${name}(`); assert.ok(i > 0, name); return html.slice(i + 1, html.indexOf('\n}', i) + 2) }

/* ---------- the All-Savant teams and the Player of the Year ---------- */
test('the teams of one conference, one class, or both at once: the best men left at each position, counted a second way', () => {
  let teams = 0
  for (const s of seasons.slice(-5)) {
    const d = docs.get(s), P = d.players, T = M.allAmericans(d), left = M.positionSeasons(d).rows
    assert.deepEqual(T.cut().map((t) => t.map((r) => r.i)), T.national.map((t) => t.map((r) => r.i)), `${s}: no cut is the country`)
    for (const conf of ['7', '2', '26', null]) for (const cls of ['Fr', 'So', 'Jr', 'Sr', null]) {
      const men = left.filter((r) => (!conf || String(P[r.i][C.conf]) === conf) && (!cls || P[r.i][C.cls] === cls)), used = new Set()
      T.cut(conf, cls).forEach((t, k) => {
        assert.ok(t.length <= 5 && new Set(t.map((r) => r.i)).size === t.length && t.every((r) => men.includes(r) || men.some((m) => m.i === r.i)), `${s} ${conf} ${cls}`)
        for (const [pos, n] of [[['Guard'], 2], [['Wing', 'Forward'], 2], [['Center'], 1]]) {
          const best = men.filter((m) => !used.has(m.i) && pos.includes(P[m.i][C.pos])).sort((a, b) => b.total - a.total).slice(0, n).map((m) => m.total)
          assert.deepEqual(t.filter((r) => !r.filled && pos.includes(r.pos)).slice(0, best.length).map((r) => r.total), best, `${s} ${conf} ${cls} team ${k + 1}: ${pos}`)
        }
        t.forEach((r) => used.add(r.i)); teams++
      })
    }
  }
  console.log(`${teams} teams, by conference and class`)
})

test('by hand: a second team only where it has five men at their own positions', () => {
  const men = [['g0', 'Guard', 9], ['g1', 'Guard', 8], ['w0', 'Wing', 7], ['w1', 'Wing', 6], ['c0', 'Center', 5], ['g2', 'Guard', 4], ['g3', 'Guard', 3]]
  const d = { season: '2020-21', players: men.map((m, i) => { const p = []; p[C.id] = String(i); p[C.name] = m[0]; p[C.pos] = m[1]; p[C.qual] = true; p[C.conf] = i === 1 ? '2' : '1'; p[C.cls] = i % 2 ? 'Jr' : 'Fr'; return p }), values: { prtg: { r: men.map((m) => m[2]) }, value: { r: men.map(() => 0) } }, samples: { poss: men.map(() => 1000) } }
  const nm = (t) => t.map((r) => men[r.i][0]).join(' '), cut = M.allAmericans(d).cut
  assert.deepEqual(cut().map(nm), ['g0 g1 w0 w1 c0'], 'two guards left: no second team')
  assert.deepEqual(cut('1').map(nm), ['g0 g2 w0 w1 c0'], 'g1 plays in another league')
  assert.deepEqual(cut('1', 'Fr').map((t) => t.map((r) => r.i).sort().join()), ['0,2,4,6'], 'freshmen of one league: the four there are')
  const poy = (...a) => men[M.playerOfYear(d, ...a).i][0]
  assert.equal(poy(), 'g0'); assert.equal(poy('2'), 'g1'); assert.equal(poy(null, 'Jr'), 'g1')
  assert.equal(M.playerOfYear(d, '9'), null, 'nobody there: no award')
})

test('the Player of the Year is the most Savant value in the country, and the winners the page has named stay named', () => {
  for (const s of seasons) {
    const d = docs.get(s), P = d.players, V = d.values, poss = d.samples.poss_g || d.samples.poss, best = { v: -1e9 }
    P.forEach((p, i) => { if (!p[C.qual] || V.prtg.r[i] === null || !(poss[i] > 0)) return; const v = (V.prtg.r[i] - ((d.rparts.recruiting || [])[i] || 0)) * poss[i] / 100; if (v > best.v) Object.assign(best, { v, i }) })
    const w = M.topSeasons(d, 1)?.rows[0], y = M.playerOfYear(d)
    if (w.i !== best.i) near(w.total, best.v, best.v * 0.12, `${s} ${P[w.i][C.name]} against ${P[best.i][C.name]}`)   // full-game possessions are not raw ones: blowouts are evened out
    assert.equal(w.total, Math.max(...M.topSeasons(d, 1e5).rows.map((r) => r.total)), s)
    assert.ok(y.i === w.i || (y.total >= 0.97 * w.total && y.rate > w.rate), `${s}: the award goes to the top total, or to a better rate within 3% of it`)
  }
})

test('one Player of the Year, a close season goes to the better man per possession, and only a near-perfect tie is shared', () => {
  // by hand: [rate, possessions]. 97 of 100 is close and 96.9 is not; no close call where the top total is not above zero
  const made = (L) => ({ season: '2025-26', players: L.map((_, i) => { const p = []; p[C.id] = String(i); p[C.qual] = true; return p }), values: { prtg: { r: L.map((m) => m[0]) } }, samples: { poss: L.map((m) => m[1]) } })
  const won = (L) => { const w = M.playerOfYear(made(L)); return [w.i, w.close && w.close.map((r) => r.i)] }
  assert.equal(M.POY_CLOSE, 0.03)
  assert.deepEqual(won([[10, 1000], [20, 485]]), [1, [0, 1]], 'close, and better per possession')
  assert.deepEqual(won([[10, 1000], [19, 510]]), [0, null], '96.9: not close')
  assert.deepEqual(won([[10, 1000], [9.8, 1000]]), [0, [0, 1]], 'close, and the top total is better anyway')
  assert.deepEqual(won([[10, 1000], [20, 485], [15, 660]]), [1, [0, 2, 1]], 'three of them')
  assert.deepEqual(won([[-1, 1000], [-1.01, 1000]]), [0, null])
  // shared: .9 apart is, 1.0 is not; it is the winner a man has to be level with; and under 3% comes first, so 10 and 9.5 points are not a tie
  const both = (L) => M.playerOfYear(made(L)).shared.map((r) => r.i)
  assert.equal(M.POY_TIE, 1)
  assert.deepEqual([both([[10, 1000], [9.91, 1000]]), both([[10, 1000], [9.9, 1000]])], [[0, 1], [0]])
  assert.deepEqual([both([[10, 1000], [9.95, 1000], [20, 490]]), both([[1, 1000], [0.95, 1000]])], [[2], [0]])
  // every finished season: who won it, and who was close
  const WON = {
    '2009-10': 'Jon Scheyer', '2010-11': 'Kemba Walker', '2011-12': 'Anthony Davis', '2012-13': 'Trey Burke', '2013-14': 'Shabazz Napier', '2014-15': 'Frank Kaminsky', '2015-16': 'Kay Felder', '2016-17': 'Lonzo Ball', '2017-18': 'Trae Young',
    '2018-19': 'Zion Williamson: Cassius Winston, Zion Williamson', '2019-20': 'Luka Garza', '2020-21': 'Luka Garza: Luka Garza, Evan Mobley', '2021-22': 'Keegan Murray and Oscar Tshiebwe: Keegan Murray, Oscar Tshiebwe',
    '2022-23': 'Zach Edey: Zach Edey, Markquis Nowell, Trayce Jackson-Davis', '2023-24': 'Zach Edey', '2024-25': 'Johni Broome', '2025-26': 'Cameron Boozer',
  }
  for (const [s, say] of Object.entries(WON)) {
    const d = docs.get(s), w = M.playerOfYear(d), nm = (r) => d.players[r.i][C.name]
    assert.equal(w.shared.map(nm).join(' and ') + (w.close ? ': ' + w.close.map(nm).join(', ') : ''), say, s)
  }
  const z = M.playerOfYear(docs.get('2018-19'))
  near(z.close[0].total, 300.4, 0.05); near(z.total, 297.8, 0.05); near(z.rate, 14.92, 0.005); near(z.close[0].rate, 12.65, 0.005); assert.equal(z.gp, 33, 'Zion has all 33 of his games')
})

test('Schedule is shaded in every team table: red for the toughest, blue for the easiest', () => {
  assert.match(html, /sos:\['sos','Schedule','sg',1,/)
  assert.equal(M.TEAM_RANKS.sos, 'high', 'a harder schedule ranks first, and first is red')
  assert.ok(html.includes('For schedule, red is tough and blue is easy.'))
})

/* ---------- ages ---------- */
test('an age that is a stand-in is not shown as his age', () => {
  assert.deepEqual([[19.3, '2025-26'], [19.31, '2025-26'], [19.3, '2010-11'], [null, '2025-26']].map(([a, s]) => { const p = []; p[C.age] = a; return M.ageOf(p, s) }), [null, 19.31, 19.3, null])
  /* the .30s, men born on October 15: about 1 in 100 through 2017-18, as on any day, then 9% in 2018-19 and 71% by 2025-26 */
  for (const s of seasons.filter((x) => docs.get(x).players.some((p) => p[C.age] !== null))) {
    const a = docs.get(s).players.map((p) => p[C.age]).filter((x) => x !== null && x !== undefined), part = {}
    for (const x of a) { const k = Math.round((x % 1) * 100); part[k] = (part[k] || 0) + 1 }
    const share = (part[30] || 0) / a.length
    if (s > '2017-18') assert.ok(share > 0.05, `${s}: ${Math.round(100 * share)}% are stand-ins; if this fails the source has real dates again, and ageOf should let them through`)
    else assert.ok(share < 0.03, `${s}: ${Math.round(100 * share)}%`)
  }
  assert.ok(html.includes('ageLine(p,sn,rows)') && html.includes('Not on file'))
})

test('a rough age is only for men with no birthday on file, by hand', () => {
  const man = (cls, age, s, career) => { const p = []; p[C.cls] = cls; p[C.age] = age; return M.roughAge(p, s, career) }
  const was = (...rows) => rows.map(([s, c]) => ({ s, c }))
  assert.equal(man('Fr', null, '2026-27', []), 19, 'a freshman')
  assert.equal(man('Fr', null, '2026-27', undefined), 19, 'his career not loaded')
  assert.equal(man('Sr', null, '2026-27', was(['2026-27', 'Sr'])), 22, 'a senior, first season here')
  assert.equal(man('So', null, '2026-27', was(['2024-25', 'Fr'], ['2025-26', 'Fr'], ['2026-27', 'So'])), 21, 'a redshirt: third year, not second')
  assert.equal(man('Sr', null, '2026-27', was(['2026-27', 'Sr'], ['2021-22', 'Fr'], ['2023-24', 'So'])), 24, 'sixth year, rows in any order')
  assert.equal(man('Fr', null, '2022-23', was(['2022-23', 'Fr'], ['2026-27', 'Sr'])), 19, 'an old season is not read from later ones')
  assert.equal(man('Jr', 22.3, '2026-27', was(['2026-27', 'Jr'])), 22, "T-Rank's stand-in counts a year his class does not")
  assert.equal(man('Fr', 21.62, '2026-27', []), null, 'a real age is never roughed')
  assert.equal(man(null, null, '2026-27', []), null, 'no class, no age: nothing to go on')
  // the card: the real one is asked for first and has no icon; a rough one says About, and its icon says how it was guessed, from his own record
  const card = new Function('M', `const ord=(n)=>n+(['th','st','nd','rd'][n%100>10&&n%100<14?0:n%10]||'th');${fn('ageLine')};return ageLine`)(M)
  const him = (cls, age) => { const p = []; p[C.cls] = cls; p[C.age] = age; return p }
  assert.equal(card(him('Fr', 21.62), '2026-27', []), '21.6')
  assert.equal(card(him(null, null), '2026-27', []), 'Not on file')
  const fresh = card(him('Fr', null), '2026-27', []), sixth = card(him('Sr', null), '2026-27', was(['2021-22', 'Fr'], ['2026-27', 'Sr']))
  assert.match(fresh, /^About 19<button [^>]*aria-controls="agex"[^>]*><wce-i>i<\/wce-i><\/button><small id="agex" hidden><b class="in1">It’s a guess: 19 as a freshman, and a year older each season after\.<\/b>This looks like his 1st year\./)
  assert.match(sixth, /^About 24<button .*his 6th year\./)
  // the i is drawn, not typed: a letter sits where its font puts it, off the middle of its circle (Adam, Dec 30, 2026: "It's like not even centered")
  assert.ok(!/>i<\/button>/.test(html) && html.split('<wce-i>i</wce-i></button>').length === 3, 'both icons use the shared drawing')
  assert.match(readFileSync(path.join(ROOT, 'public', 'wce-why.js'), 'utf8'), /customElements\.define\('wce-i'/)
  // `.kv dd small` is a block, which beats the hidden attribute: without this rule the explanation is always open
  assert.ok(html.includes('.kv dd small[hidden]{display:none}'))
  // it is his class again, so nothing may rank, filter or compare by it
  const code = readFileSync(path.join(ROOT, 'public', 'savant-cbb.js'), 'utf8')
  assert.equal(code.split('roughAge').length - 1, 2, 'savant-cbb.js: defined and exported, used in no pool or stat')
  assert.equal(html.split('M.roughAge(').length - 1, 1, 'the page: one line of the profile')
})

test('the rough age against every birthday on file: within a year for 94%, worked out again by other code', () => {
  const YEAR = { Fr: 0, So: 1, Jr: 2, Sr: 3, Gr: 4 }, first = new Map(), career = new Map(), men = new Set()
  let n = 0, near1 = 0, same = 0, young = 0, old = 0
  for (const s of seasons) {
    const y = +s.slice(0, 4), by = { n: 0, near1: 0 }
    for (const p of docs.get(s).players) {
      const id = p[C.id], c = p[C.cls]
      if (c in YEAR) { if (!first.has(id)) first.set(id, y - YEAR[c]); career.set(id, [...(career.get(id) || []), { s, c }]) }
      const real = p[C.age]
      if (s < '2021-22' || real === null || real === undefined || Math.round(real * 100) % 100 === 30 || !(c in YEAR)) continue
      // by other code: the earliest freshman year his record allows, then 19 plus the years since
      const mine = 19 + Math.min(7, y - Math.min(first.get(id), y - YEAR[c]))
      const q = [...p]; q[C.age] = null
      assert.equal(M.roughAge(q, s, career.get(id)), mine, `${s} ${p[C.name]}`)
      const off = mine - Math.floor(real)
      n++; by.n++; men.add(id)
      if (off === 0) same++
      if (Math.abs(off) <= 1) { near1++; by.near1++ }
      if (off <= -2) young++
      if (off >= 2) old++
    }
    if (by.n) assert.ok(by.near1 / by.n > 0.9, `${s}: ${(100 * by.near1 / by.n).toFixed(1)}% of ${by.n}`)
  }
  assert.ok(n > 11000 && men.size > 4000, `${n} seasons, ${men.size} men`)
  const said = +html.match(/it’s within a year (\d+)% of the time/)[1]
  near(100 * near1 / n, said, 1, 'the share the card gives')
  near(100 * same / n, 53, 2, 'the same age')
  assert.ok(young > 4 * old, 'a miss is nearly always an older man')
  console.log(`# rough age: ${n} seasons of ${men.size} men, same ${(100 * same / n).toFixed(1)}%, within a year ${(100 * near1 / n).toFixed(1)}%, he is 2+ older ${(100 * young / n).toFixed(1)}%, 2+ younger ${(100 * old / n).toFixed(1)}%`)
})

/* ---------- on and off the floor ---------- */
test('on/off on the card is the on/off in the table, added up again from the fives', () => {
  let n = 0
  const d = docs.get(current), at = new Map(d.players.map((p, i) => [p[C.id], i]))
  for (const t of readdirSync(path.join(CBB, 't', current)).slice(0, 60)) {
    const T = read(`t/${current}/${t.slice(0, -8)}`); if (!T.fives || !T.fives.length) continue
    T.roster.forEach((r, ix) => {
      const i = at.get(r[0]), pub = i === undefined ? null : d.values.onoff.r[i]; if (pub === null) return
      const on = M.withWithout(T.fives, [ix], []), off = M.withWithout(T.fives, [], [ix]); if (on.net === null || off.net === null) return
      near(on.net - off.net, pub, 0.16, `${T.name} ${r[1]}`); n++
    })
  }
  assert.ok(n > 400, `${n} men`)
})

test('how far luck moves an on/off: the formula, and whole games drawn again', () => {
  near(M.onOffMargin(487, 210), 1.645 * 117 * Math.sqrt(2 / 487 + 2 / 210), 0.01, 'Ethan Brown, by hand'); assert.equal(Math.round(M.onOffMargin(487, 210)), 22)
  assert.equal(M.onOffMargin(500, 0), null, 'never sat: nothing to compare')
  const pts = [], ratio = []
  let seed = 7
  const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648 }
  for (const f of readdirSync(path.join(CBB, 'pos', '2025-26')).filter((_, k) => k % 30 === 0)) {
    const D = read(`pos/2025-26/${f.slice(0, -8)}`), k = Object.fromEntries(D.cols.map((c, i) => [c, i])), rows = D.rows.filter((r) => !r[k.garbage]), men = new Map()
    for (const r of rows) { pts.push(r[k.pts]); for (const e of r[k.five]) men.set(e, (men.get(e) || 0) + 1) }
    /* offense only, on against off: two of the four averages, so the width is the formula's over the square root of two */
    for (const e of [...men].sort((a, b) => b[1] - a[1]).slice(2, 7).map((x) => x[0])) {
      const G = new Map()
      for (const r of rows) { const g = G.get(r[k.gid]) || G.set(r[k.gid], [0, 0, 0, 0]).get(r[k.gid]), w = r[k.five].includes(e) ? 0 : 2; g[w] += r[k.pts]; g[w + 1]++ }
      const L = [...G.values()].filter((g) => g[1]), tot = (X) => X.reduce((a, g) => a.map((x, i) => x + g[i]), [0, 0, 0, 0]), T = tot(L); if (T[3] < 150) continue
      const v = []; for (let b = 0; b < 120; b++) { const t = tot(L.map(() => L[Math.floor(rnd() * L.length)])); v.push(100 * (t[0] / t[1] - t[2] / t[3])) }
      const m = v.reduce((a, b) => a + b, 0) / v.length, sd = Math.sqrt(v.reduce((a, b) => a + (b - m) ** 2, 0) / v.length)
      ratio.push(1.645 * sd / (M.onOffMargin(T[1], T[3]) / Math.SQRT2))
    }
  }
  const mean = pts.reduce((a, b) => a + b, 0) / pts.length, sd = Math.sqrt(pts.reduce((a, b) => a + (b - mean) ** 2, 0) / pts.length)
  near(sd, 1.17, 0.015, `points on one possession, ${pts.length} of them`)
  const mid = ratio.sort((a, b) => a - b)[ratio.length >> 1]
  console.log(`one possession: ${mean.toFixed(3)} points, give or take ${sd.toFixed(3)}; games drawn again for ${ratio.length} men: ${mid.toFixed(2)} of the formula's width`)
  assert.ok(ratio.length > 30 && mid > 0.88 && mid < 1.12, `${mid}`)
})

test('on/off has no percentile bar and no place in best and worst, and its list says what it is worth', () => {
  assert.ok(html.includes('function shaky(s){return /^(onoff|oc_)/.test(s.key);}'))
  assert.ok(/s\.group!=='Impact'/.test(html) && html.includes('Mostly luck over one season'))
})

/* ---------- the game log ---------- */
/* a team's log as the page reads it */
const logOf = (T, ix) => (T.log[String(ix)] || []).map((g) => ({ gid: g[0], opp: g[2], home: g[3], neutral: g[4], pf: g[5], pa: g[6], min: g[7], pts: g[8], fgm: g[9], fga: g[10], m3: g[11], a3: g[12], ftm: g[13], fta: g[14], reb: g[15], ast: g[16], tov: g[17], stl: g[18], blk: g[19], pfl: g[20], start: g[21], nd: g[22], post: g[23] }))
const logMore = new Function('M', `${html.match(/\nfunction teamVal\(.*\n/)[0]}${html.match(/\nfunction oneBox\(.*\n/)[0]}${fn('teamPlaces')}\n${fn('logMore')}\nreturn logMore`)(M)

test('by hand: one game against the average of the others, never against itself', () => {
  const g = (pts, fga, fta, x) => ({ min: 30, pts, fgm: 0, fga, m3: 0, a3: 0, ftm: 0, fta, reb: 5, ast: 2, tov: 1, stl: 1, blk: 0, pfl: 2, counts: true, ...x })
  const L = [g(10, 10, 0), g(20, 10, 0), g(30, 20, 0), g(90, 1, 0, { counts: false }), g(40, 20, 0)], A = M.against(L, L[4]), by = Object.fromEntries(A.map((r) => [r.key, r]))
  assert.deepEqual([by.pts.v, by.pts.usual, by.pts.diff, by.pts.games], [40, 20, 20, 3], 'the 90 against a team outside D1 is in no average')
  assert.deepEqual([by.ts.v, by.ts.usual], [100, 75], 'true shooting: 60 points on 40 shots, added up and not averaged')
  assert.equal(by.reb.diff, 0); assert.equal(by.tov.kind, 'low'); assert.equal(by.min.kind, 'context')
  assert.equal(M.against(L.slice(0, 3), L[0]), null, 'two other games are not a usual')
})

test('every man of 40 teams in four seasons: the log adds up to the pipeline’s own line for all his games, and every cut adds up to the log', () => {
  let men = 0, cuts = 0, off = 0
  for (const s of [current, '2024-25', '2019-20', '2010-11']) {
  const tb = read('teams/' + s), P = Object.fromEntries(docs.get(s).players.map((p) => [p[C.id], p])), box = docs.get(s).tier === 'box'
  for (const t of readdirSync(path.join(CBB, 't', s)).filter((_, k) => k % 9 === 0)) {
    const T = read(`t/${s}/${t.slice(0, -8)}`)
    T.roster.forEach((r, ix) => {
      const L = logMore(logOf(T, ix), T, tb, box), on = L.filter((g) => g.counts); if (!on.length || !P[r[0]]) return
      if (on.length !== P[r[0]][C.gp]) { off++; assert.ok(on.length - P[r[0]][C.gp] === 1 && on.some((g) => !g.min), `${s} ${T.name} ${r[1]}: ${on.length} games in the log, ${P[r[0]][C.gp]} in the table`); return }
      const all = M.logRow('', on), py = T.splits[String(ix)]?.garbage?.[0]
      if (py) { assert.equal(all.g, py[1], `${T.name} ${r[1]} games`); near(all.min, py[2], 1, `${r[1]} minutes`); for (const [k, j] of [['ts', 5], ['efg', 6], ['fg3', 7]]) if (py[j] !== null) near(all[k], py[j], 0.06, `${T.name} ${r[1]} ${k}`); men++ }
      const S = M.logSplits(L)
      for (const [k, rows] of Object.entries(S)) {
        const tot = rows.at(-1); assert.equal(tot.name, 'All his games'); assert.equal(tot.g, on.length)
        if (['result', 'margin', 'start'].includes(k)) { assert.equal(rows.slice(0, -1).reduce((a, x) => a + x.g, 0), on.length, `${r[1]} ${k}: every game once`); near(rows.slice(0, -1).reduce((a, x) => a + (x.pts || 0) * x.min / 40, 0), on.reduce((a, g) => a + g.pts, 0), 0.01, `${r[1]} ${k}: his points`) }
        else assert.ok(k === 'form' || rows.slice(0, -1).reduce((a, x) => a + x.g, 0) <= on.length, `${r[1]} ${k}`)
        assert.ok(rows.length >= 2); cuts++
      }
      if (on.length > 3) {
        const g = on[1], A = M.against(L, g), rest = on.filter((x) => x !== g), y = A.find((x) => x.key === 'pts')
        near(y.usual * rest.length + g.pts, on.reduce((a, x) => a + x.pts, 0), 1e-6, `${r[1]}: the usual and this game make his season`)
      }
    })
  }
  }
  console.log(`${men} men's logs against the pipeline, ${cuts} cuts, ${off} with one more game of no minutes in the log`)
  assert.ok(men > 800 && off < 10)
})

test('days off count from the team’s own last game, and the opponent’s defense is its place that season', () => {
  const T = { one_box: ['c'], results: [['b', '2026-11-05', '2'], ['a', '2026-11-03', '1'], ['c', '2026-11-06', '3']] }, tb = { teams: [{ id: '1', adjd: 90 }, { id: '2', adjd: 100 }, { id: '3', adjd: 95 }] }
  const L = logMore([{ gid: 'a', opp: '1', min: 20 }, { gid: 'b', opp: '2', min: 20 }, { gid: 'c', opp: '3', min: 20 }, { gid: 'b', opp: '2', min: 0 }], T, tb, true)
  assert.deepEqual(L.map((g) => [g.days, g.dfn, g.counts]), [[null, 1, true], [2, 3, true], [1, 2, false], [2, 3, false]], 'the first has none; the best defense is 1st; one box or no minutes counts nowhere')
})

test('what the page says about quadrants is what the pipeline cuts by', () => {
  const py = readFileSync(path.join(ROOT, 'pipeline', 'college', 'build.py'), 'utf8'), q = Object.fromEntries([...py.match(/QUADS = \{(.*)\}/)[1].matchAll(/"(\w+)": \((\d+),/g)].map((m) => [m[1], m[2]]))
  assert.ok(html.includes(`Quad 1 is the hardest: a top ${q.home} team at home, a top ${q.neutral} team on a neutral floor or a top ${q.away} team away`))
  assert.ok(html.includes('Quad is short for quadrant, not quarter.'))
})

/* ---------- finding a stat, and the way around ---------- */
test('a stat can be typed: by its name, by what people call it, and every stat finds itself first', () => {
  const REG = M.withValueWords(read('registry'))
  const src = html.slice(html.indexOf('var SAID='), html.indexOf('\n}', html.indexOf('\nfunction findStats(')) + 2)
  const OWN = html.match(/OWNLIST=(\[[^\]]*\])/)[1].replace(/'/g, '"')
  const find = new Function('REG', 'OWNLIST', 'fold', 'shaky', `${src}\nreturn findStats`)(REG, JSON.parse(OWN), (s) => String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''), (s) => /^(onoff|oc_)/.test(s.key))
  const all = find('')
  assert.equal(all.length, REG.stats.length - JSON.parse(OWN).filter((k) => REG.stats.some((s) => s.key === k)).length); assert.ok(!/^(onoff|oc_)/.test(all[0].key), 'on/off is last, not first')
  for (const s of all) assert.equal(find(s.label)[0].key, s.key, s.label)
  for (const [q, k] of [['3p%', 'fg3'], ['ppg', 'pts'], ['ts%', 'ts'], ['orb', 'orb_pct'], ['usage', 'usg'], ['apg', 'ast'], ['free throw %', 'ft'], ['dunk', 'dunk70'], ['blocks', 'blk_pct']]) assert.ok(find(q).slice(0, 4).some((s) => s.key === k), `“${q}” finds ${k}: ${find(q).slice(0, 4).map((s) => s.key)}`)
  assert.equal(find('zzz').length, 0)
})

test('the sections always show their names, and nothing collapses', () => {
  const nav = html.slice(html.indexOf('<nav class="nav"'), html.indexOf('</nav>', html.indexOf('<nav class="nav"')))
  assert.deepEqual([...nav.matchAll(/<\/svg>\s*(?:<span>)?([A-Z][a-z]+)/g)].map((m) => m[1]), ['Home', 'Leaders', 'Teams', 'Predictions', 'Compare'])
  assert.ok(!html.includes('cbs-nav') && !/id="collapse"/.test(html))
})

test('the way back: menus, open rows and the place on the page, from a trail that outlives a reload', () => {
  for (const k of ['season', 'rkey', 'rpos', 'rcls', 'rconf', 'lstat', 'lmin', 'rmore', 'tsort', 'tconf', 'tmore']) assert.ok(html.match(/CUTS=(\[[^\]]*\])/)[1].includes(`'${k}'`), k)
  assert.ok(html.includes("sessionStorage.setItem('cbb-trail'") && html.includes("history.scrollRestoration='manual'"))
  assert.equal(html.match(/backPill\('#/g).length >= 3, true, 'a player, a team and Why it matters each have the button')
})

/* ---------- the header takes the page's color ---------- */
test('the header reads the page’s background, and its words can be read on every one of them', () => {
  const src = readFileSync(path.join(ROOT, 'public', 'wce-nav.js'), 'utf8'), body = src.slice(src.indexOf('WceNav.prototype._tint = function () {') + 'WceNav.prototype._tint = '.length, src.indexOf('WceNav.prototype._paint = function'))
  const run = (bg) => { const el = { v: {}, dark: false, style: { setProperty: (k, v) => { el.v[k] = v } }, setAttribute: () => { el.dark = true }, removeAttribute: () => { el.dark = false } }
    new Function('document', 'getComputedStyle', `return ${body.trim()}`)({ body: 'b', documentElement: 'h' }, (e) => ({ backgroundColor: e === 'b' ? bg : 'rgba(0, 0, 0, 0)' })).call(el); return el }
  const lum = (c) => { const l = c.map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4 }); return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2] }
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)), con = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05) }
  const dark = src.match(/:host\(\[data-dark\]\) \.bar\{--ink:(#\w+);--muted:(#\w+)/).slice(1), light = src.match(/--ink:(#\w+);--muted:(#\w+);--faint/).slice(1)
  const pages = { NBA: [236, 235, 232], CBB: [238, 241, 245], NFL: [29, 107, 58], CFB: [11, 23, 48], International: [7, 15, 23], UFC: [11, 11, 11], Lab: [255, 255, 255] }
  for (const [n, rgb] of Object.entries(pages)) {
    const el = run(`rgb(${rgb.join(', ')})`)
    assert.equal(el.v['--paper'], `rgb(${rgb.join(',')})`, n); assert.equal(el.dark, ['NFL', 'CFB', 'International', 'UFC'].includes(n), n)
    for (const ink of el.dark ? dark : light) assert.ok(con(hex(ink), rgb) >= 4.5, `${n}: ${ink} at ${con(hex(ink), rgb).toFixed(1)} to 1`)
  }
  assert.deepEqual(run('rgba(0, 0, 0, 0)').v, {}, 'a page with no color of its own keeps the cream')
  assert.ok(readFileSync(path.join(ROOT, 'src/lab/lab.css'), 'utf8').includes('body:has(.lab) { --wce-nav-bg: #fff; }'))
})

test('the Teams tab shows Schedule beside our ratings on a phone, as Home does (Adam, Dec 31, 2026)', () => {
  const src = readFileSync(new URL('./page-src/05i-teams.js', import.meta.url), 'utf8'), css = readFileSync(new URL('./page-src/03i-profile.css', import.meta.url), 'utf8')
  const { TV, BESIDE } = new Function(src.slice(src.indexOf('var TV={'), src.indexOf('/* a cell as it prints */')) + ';return {TV,BESIDE}')()
  const phone = (v) => TV.teams.flatMap(([, ks], i) => ks.filter((k) => i === v || BESIDE[k] === v))
  const home = html.match(/var cols=(\['net'[^\]]*\]),at=\{\}/)[1]
  assert.deepEqual(phone(0), JSON.parse(home.replace(/'/g, '"')), 'the first view is the four columns Home shows, in its order')
  assert.deepEqual(phone(1), ['sos', 'luck', 'tempo'], 'and Schedule stays with luck and pace too')
  assert.ok(css.includes('.tt.on0 :is(th,td).g1.b0{display:table-cell}'), 'the column is let through on that view')
})

test('a roster’s bars are the page’s own red and blue ones, on the percentile his own page shows (Adam, Dec 31, 2026)', () => {
  const src = readFileSync(new URL('./page-src/05a-page.js', import.meta.url), 'utf8'), fn = src.slice(src.indexOf('rbar=function(i,k,who)'), src.indexOf(',few0='))
  assert.ok(/return M\.ok\(x\.pct\)\?bar\(x,/.test(fn) && fn.includes("poolName:'all'"), 'drawn by bar(), against all of D1')
  assert.ok(src.includes('percentiles among all D1 players who qualify, at any position'), 'and the card names that pool')
  const R = read('registry'), d = read('s/2026-27'); M.withSeasonValue(d)
  const o = { adj: true, gt: false, per: 70, poolName: 'all' }, qual = d.players.map((p, i) => i).filter((i) => d.players[i][C.qual])
  for (const k of ['prtg', 'value']) {
    const s = R.stats.find((x) => x.key === k), c = d.values[k].r, V = qual.map((i) => c[i]).filter((v) => v != null)
    for (const i of qual.filter((_, n) => n % 97 === 0)) {
      const want = Math.max(1, Math.min(99, Math.round(100 * (V.filter((v) => v < c[i]).length + V.filter((v) => v === c[i]).length / 2) / V.length)))
      assert.equal(M.row(d, R, s, i, o).pct, want, `${k}: ${d.players[i][C.name]}`)
    }
  }
})

/* ---------- a team's page on a phone (Adam, Jan 1, 2027: "I don't like that I have to scroll sideways") ---------- */
/* Measured in a real Chrome, which GitHub's machines have: the page itself, in frames as wide as phones, for the teams with the longest names. */
const CHROME = [process.env.CHROME_PATH, '/usr/bin/google-chrome', '/opt/pw-browsers/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'].find((f) => f && existsSync(f))
test('no table on a team page and no search result runs off a phone, however long a name is', { skip: !CHROME && !process.env.CI ? 'no Chrome on this machine' : false, timeout: 120000 }, async () => {
  assert.ok(CHROME, 'this test needs Chrome')
  const longest = docs.get(current).players.filter((p) => p[C.team]).sort((a, b) => b[1].length - a[1].length)[0]
  const teams = [['96', '2017-18'], ['2711', '2023-24'], ['16', '2019-20'], [String(longest[C.team]), current]]   // Gilgeous-Alexander, De La Cruz Monegro, Mauriohooho-Le'afa
  const cases = teams.flatMap(([t, sn]) => [320, 390].map((w) => ({ t, sn, w })))
  /* and the search box over it (Adam, Jan 1, 2027: "the name goes off the tile"): the longest names, schools and single words on the site */
  const { players, teams: schools } = read('search'), school = new Map(schools.map((t) => [t[0], t[1]]))
  const top = (list, size) => [...list].sort((a, b) => size(b) - size(a)).slice(0, 12), word = (x) => Math.max(...x.split(/[\s-]/).map((y) => y.length))
  const asks = [...new Set(['Jaren Jackson', ...[(p) => p[1].length, (p) => word(p[1]), (p) => p[1].length + (school.get(p[2]) || '').length].flatMap((f) => top(players, f).map((p) => p[1])), ...[(t) => t[1].length, (t) => word(t[1])].flatMap((f) => top(schools, f).map((t) => t[1]))])]
  const harness = `<!doctype html><body><script>
var cases=${JSON.stringify(cases)},asks=${JSON.stringify(asks)};
function search(d){var q=d.getElementById('q'),res=d.getElementById('res'),n=0,off=[];
  asks.forEach(function(t){q.value=t;q.dispatchEvent(new d.defaultView.Event('input',{bubbles:true}));var R=res.getBoundingClientRect().right,a=res.querySelectorAll('a');if(!a.length)off.push(t+': not found');
    [].forEach.call(a,function(x){var g=d.createRange();g.selectNodeContents(x);n++;var o=g.getBoundingClientRect().right-R;if(o>0)off.push(x.textContent+' +'+Math.round(o));});});
  q.value='';res.hidden=true;return {n:n,off:off};}
Promise.all(cases.map(function(c){return new Promise(function(done){
  var f=document.createElement('iframe');f.style.cssText='border:0;height:900px;width:'+c.w+'px';f.src='/cbb-savant#team-'+c.t+'/'+c.sn;document.body.appendChild(f);
  var t0=Date.now(),iv=setInterval(function(){var d=f.contentDocument,late=Date.now()-t0>60000;if(!d||!d.querySelector('.rob')&&!late)return;clearInterval(iv);setTimeout(function(){
    d.querySelector('wce-nav').style.display='none';   // the site's own menu is not this page's, and it needs its real font, which this test does not load, to fit 320
    done({w:c.w,t:c.t,search:search(d),bars:d.querySelectorAll('.rob').length,names:d.querySelectorAll('tr:has(.rob) .who a').length,page:d.documentElement.scrollWidth-d.documentElement.clientWidth,screen:d.documentElement.clientWidth,
      wide:[].slice.call(d.querySelectorAll('.twrap')).filter(function(x){return x.clientWidth&&x.scrollWidth>x.clientWidth+1;}).map(function(x){return x.textContent.slice(0,40)+' +'+(x.scrollWidth-x.clientWidth);})});},800);},200);
});})).then(function(r){return fetch('/done',{method:'POST',body:JSON.stringify(r)});});
</script>`
  let got; const result = new Promise((ok) => { got = ok })
  const srv = createServer((q, r) => {
    let p = decodeURIComponent(q.url.split('?')[0])
    if (p === '/harness') { r.setHeader('content-type', 'text/html'); return r.end(harness) }
    if (p === '/done') { let b = ''; q.on('data', (x) => { b += x }); return q.on('end', () => { r.end(); got(JSON.parse(b)) }) }
    if (p === '/cbb-savant') p = '/college-basketball-savant.html'
    const f = path.join(ROOT, 'public', p), gz = !existsSync(f) && existsSync(f + '.gz')
    if (!path.extname(p) || (!gz && !existsSync(f))) { r.statusCode = 404; return r.end() }
    if (gz) r.setHeader('content-encoding', 'gzip')
    r.setHeader('content-type', { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.svg': 'image/svg+xml' }[path.extname(p)] || 'application/octet-stream')
    r.end(readFileSync(gz ? f + '.gz' : f))
  })
  await new Promise((ok) => srv.listen(0, '127.0.0.1', ok))
  const dir = mkdtempSync(path.join(tmpdir(), 'cbb-layout-'))
  const chrome = spawn(CHROME, ['--headless=new', '--hide-scrollbars', '--no-sandbox', '--disable-gpu', '--no-first-run', '--window-size=1600,1200', '--user-data-dir=' + dir,
    '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', `http://127.0.0.1:${srv.address().port}/harness`], { stdio: 'ignore' })
  try {
    const gone = new Promise((_, no) => { chrome.on('error', no); chrome.on('exit', (c) => no(new Error('Chrome stopped: ' + c))); setTimeout(() => no(new Error('no answer from the page in 90 seconds')), 90000).unref() })
    const r = await Promise.race([result, gone])
    assert.equal(r.length, cases.length)
    for (const x of r) {
      assert.equal(x.screen, x.w, 'as wide as the phone: a desktop scrollbar takes no room')
      assert.ok(x.bars > 10 && x.names > 7, `team ${x.t} at ${x.w}: the roster is there (${x.bars} bars, ${x.names} names)`)
      assert.deepEqual(x.wide, [], `team ${x.t} at ${x.w} wide: these run off the screen`)
      assert.ok(x.page <= 0, `team ${x.t} at ${x.w}: the page itself is ${x.page} too wide`)
      assert.ok(x.search.n >= asks.length, `the search box answers (${x.search.n} results for ${asks.length} names)`)
      assert.deepEqual(x.search.off, [], `at ${x.w} wide: these search results run off their tile`)
    }
  } finally {
    chrome.removeAllListeners('exit'); const over = new Promise((ok) => chrome.once('exit', ok)); chrome.kill(); await over; srv.closeAllConnections(); srv.close()
    try { rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }) } catch { /* Chrome's last writes: the machine's temporary folder is cleared anyway */ }
  }
})

test('a player with no college photo gets his team\'s logo, never initials, and never a photo from a later job', () => {
  const line = (name) => { const i = html.indexOf(`\nfunction ${name}(`); assert.ok(i > 0, name); return html.slice(i + 1, html.indexOf('\n', i + 1)) }
  const staff = html.match(/\nvar STAFF=(\{[^}]*\});/)[1]
  const { head, noStaff } = new Function('C', 'esc', `var STAFF=${staff};${line('teamMark')}${line('head')}${line('noStaff')}return {head:head,noStaff:noStaff};`)(C, String)
  const d = structuredClone(docs.get('2010-11')), P = d.players
  assert.ok(P.some((p) => p[C.head]), 'the season file still flags the coaches\' photos')
  noStaff(d)
  assert.ok(html.includes('if(sn)noStaff(d);return sn?M.withSeasonValue('), 'done to every season the page opens')
  assert.equal(P.filter((p) => p[C.head]).length, 0, 'ESPN has no college photo of anyone who left by 2011')
  for (const p of P) { const h = head(p); assert.ok(h.includes(`/teamlogos/ncaa/500/${p[C.team]}.png`) && !/headshots|class="hs ib"/.test(h), p[1]) }
  const now = docs.get(current).players.find((p) => p[C.head])
  assert.match(head(now), new RegExp(`headshots/mens-college-basketball/players/full/${now[C.id]}\\.png" data-t="${now[C.team]}"`))   // the logo takes over if it fails to load
  assert.ok(!/class="hs ib"/.test(html), 'no initials badge left in the page')
})
