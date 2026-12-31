// CBB Savant's Predictions tab (page-src/05c-predictions.js) and the file it reads (public/cbb/predictions/now.json.gz).
//
//   node --test tools/savant-cbb/predictions.mjs        (npm run check:cbb-predictions, after the ledger's own tests)
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync } from 'node:zlib'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const src = readFileSync(path.join(HERE, 'page-src/05c-predictions.js'), 'utf8') + readFileSync(path.join(HERE, 'page-src/05e-accuracy.js'), 'utf8')
const page = readFileSync(path.join(HERE, '../../public/college-basketball-savant.html'), 'utf8')
const file = (f) => JSON.parse(gunzipSync(readFileSync(path.join(HERE, `../../public/cbb/predictions/${f}.json.gz`))))
const D = file('now'), INDEX = file('accuracy')

// the tab's own functions, with the page helpers they call
const P = (doc) =>
  new Function('document', 'esc', 'hex', 'teamLink', 'PDdoc', `var pending=[];${src};PD=PDdoc;return {pWhy,pCard,pScore,pBy,acGames,acSum,acBeside,acSaid,acIn,acWeeks,acThrees,acRecord,acStrip,acPage,acSides,acRivalSays,acRivals,rivals:(r,k)=>{AR=r;AC.riv=k||null;AC.rk=null},sources:(ix)=>{AI=ix;return acSources()},source:(ix,src)=>{AI=ix;AC.src=src;return acSource()}}`)(
    { addEventListener() {} }, (s) => String(s ?? ''), (h) => [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)), (id) => doc.teams[id].s, doc)

test('the tab is on the page: nav, route, script', () => {
  for (const s of ['href="#predictions" data-k="predictions"', 'p=vPredictions(', 'function vPredictions(sub)']) assert.ok(page.includes(s), s)
})

test('every game and every result has both its teams, and adds up', () => {
  for (const g of [...D.up, ...D.rec, ...(D.replay?.rec || [])]) for (const t of [g.h, g.a]) assert.ok(D.teams[t]?.s && D.teams[t].rk, `team ${t}`)
  for (const g of D.up) {
    assert.ok(Math.abs(g.hp - g.ap - g.m) < 0.11, `${g.gid}: ${g.hp} - ${g.ap} is not ${g.m}`)
    assert.ok(g.w >= 0 && g.w <= 100 && (g.m === 0 || g.w === 50 || g.w > 50 === g.m > 0), `${g.gid}: ${g.w}% for a margin of ${g.m}`)
    assert.ok(g.n ? g.hc === 0 : g.hc > 0 && g.hc < 10, `${g.gid}: home court ${g.hc}`)
    assert.ok(g.sd > 9 && g.sd < 14, `${g.gid}: a typical miss of ${g.sd}`)
  }
  for (const t of Object.values(D.teams)) assert.ok([t.rk, t.o, t.d].every((r) => r >= 1 && r <= D.n_teams), t.s)
})

test('the reasons a reader sees add up to the margin a reader sees', () => {
  const { pWhy } = P(D)
  for (const g of D.up) {
    const signed = (v) => (v === 'Even' || v === 'Neutral floor' ? 0 : (v.startsWith(D.teams[g.h].s + ' by ') ? 1 : -1) * Number(v.split(' by ').pop()))
    const dd = [...pWhy(g).split('</dl>')[0].matchAll(/<dd[^>]*>(.*?)<\/dd>/g)].map((x) => signed(x[1]))
    const total = dd.pop()
    assert.ok(Math.abs(dd.reduce((a, b) => a + b, 0) - total) < 0.06, `${g.gid}: ${dd} is not ${total}`)
  }
})

test('the shown score has the shown winner, and is never a tie', () => {
  const { pScore } = P(D)
  for (const g of [...D.up, { m: 0.2, hp: 70.1, ap: 69.9 }, { m: -0.2, hp: 69.9, ap: 70.1 }]) {
    const [h, a] = pScore(g)
    assert.ok(h !== a && (g.m === 0 || h > a === g.m > 0), JSON.stringify([g.m, h, a]))
  }
})

// ---------- how accurate (page-src/05e-accuracy.js) ----------
const near = (a, b, d, what) => assert.ok(Math.abs(a - b) <= d, `${what}: ${a} against ${b}`)
const rms = (v) => Math.sqrt(v.reduce((a, x) => a + x * x, 0) / v.length)

test('by hand: three games, every chart', () => {
  // Home said by 5 at 67%, wins by 9: right, 4 off. Away said by 2 (home 43%), wins by 4: right, 2 off. Home said by 1 at 53%, loses by 6: wrong, 7 off.
  const doc = { season: '2026-27', kind: 'locked', teams: [['1', 'Aa', 'A'], ['2', 'Bb', 'B']], days: ['2026-11-03', '2026-11-09'], d: [0, 1, 1], h: [0, 0, 1], a: [1, 1, 0], n: [0, 0, 1],
    m: [50, -20, 10], w: [670, 430, 530], hp: [80, 60, 70], ap: [71, 64, 76], l: [30, 10, -10], h3: [10, 5, 5], h3a: [20, 20, 20], a3: [5, 10, 9], a3a: [20, 20, 20] }
  const A = P(D), G = A.acGames([doc]), S = A.acSum(G), B = A.acBeside(G)
  near(S.won, 200 / 3, 1e-9, 'winners'); near(S.miss, Math.sqrt((16 + 4 + 49) / 3), 1e-9, 'typical miss'); assert.equal(S.half, 4)
  assert.deepEqual(B.rows.map((r) => +r[1].toFixed(3)), [rms([9, 4, 6]), rms([9 - 2.5, -4 - 2.5, -6]), rms([4, 2, 7]), rms([6, 5, 5])].map((v) => +v.toFixed(3)), 'even, home by 2.5, ours, the line')
  assert.deepEqual([A.acIn(G, 4).us, A.acIn(G, 5).line].map(Math.round), [67, 67])
  assert.deepEqual([A.acSaid(G, 55).n, A.acSaid(G, 55).won, A.acSaid(G, 67).n, A.acSaid(G, 80).n], [2, 50, 1, 0], '57% and 53% sit within 2.5 of 55%')
  assert.deepEqual([G.g[1].p, G.g[1].by, G.g[1].won], [57, 4, true])
})

test('each file, against its own list entry, by other arithmetic', () => {
  const A = P(D)
  assert.ok(INDEX.files.length >= 4)
  for (const f of INDEX.files) {
    const d = file(f.f), S = A.acSum(A.acGames([d])), miss = rms(d.m.map((m, i) => m / 10 - (d.hp[i] - d.ap[i]))), right = d.w.filter((w, i) => (w > 500 || (w === 500 && d.m[i] > 0)) === d.hp[i] > d.ap[i] && !(w === 500 && d.m[i] === 0)).length
    assert.equal(d.m.length, f.n); near(S.miss, miss, 1e-9, f.f); near(miss, f.miss, 0.006, f.f); assert.equal(right, f.won, f.f); near(S.won, (100 * f.won) / f.picks, 1e-9, f.f)
  }
})

test('the three seasons say what COLLEGE-BASKETBALL-SAVANT.md says', () => {
  const A = P(D), G = A.acGames(['2023-24', '2024-25', '2025-26'].map((s) => file(`games-replay-${s}`))), S = A.acSum(G)
  assert.equal(S.n, 17242); near(S.miss, 11.25, 0.006, 'miss'); near(S.won, 73.0, 0.06, 'winners'); near(A.acBeside(G).rows[2][1], 11.92, 0.006, 'ratings alone')
  assert.equal(G.lined, 0, 'lines on a few of the games are left out of the whole list')
  const T = A.acThrees(G); assert.equal(T.g.reduce((a, q) => a + q.n, 0), T.n); assert.ok(T.g[4].hot - T.g[4].cold > 10 && T.g[0].hot - T.g[0].cold < 3)
  const W = A.acWeeks(G); assert.equal(W.reduce((a, w) => a + w.n, 0), S.n); near(Math.sqrt(W.reduce((a, w) => a + w.n * w.us * w.us, 0) / S.n), S.miss, 1e-9, 'the weeks add up')
})

test('a replayed game is never shown as part of the record', () => {
  assert.ok(src.includes('Past seasons</b> were tested after the fact') && src.includes("(PD.score.n?'Locked before tip. ':'Replayed. ')"))
  if (D.score.n) assert.ok(D.score.n <= D.score.locked, 'more games graded than were ever locked')
  const A = P(D), live = { f: 'games-locked-2026-27', season: '2026-27', kind: 'locked', first: '2026-12-28', last: '2027-01-09', won: 1, picks: 2, miss: 9 }
  // beside the replays only: the real record passed 100 games on Dec 30, 2026, and with it in the list the 99 below were never the record
  const replays = INDEX.files.filter((f) => f.kind === 'replay')
  assert.equal(A.source({ files: [{ ...live, n: 99 }, ...replays] }).k, 'all', 'under 100 games the page opens on the replay')
  assert.equal(A.source({ files: [{ ...live, n: 100 }, ...replays] }).k, live.f, 'then on the record')
  const real = INDEX.files.find((f) => f.kind === 'locked')
  if (real) assert.equal(A.source(INDEX).k, real.n >= 100 ? real.f : 'all', 'the published list opens by the same rule')
  for (const s of A.sources({ files: [{ ...live, n: 100 }, ...replays] })) {
    assert.equal(new Set(s.f.map((f) => f.kind)).size, 1, `${s.l} mixes the record and a replay`)
    assert.ok(s.locked ? s.l.includes('public record') : s.l.includes('(replay)'), s.l)
  }
})

// ---------- other sites beside us (rivals.json) ----------
test('other sites: the comparison never claims more than its numbers', () => {
  const A = P(D), R = file('rivals'), pub = R.published
  const [three, season] = [A.acSides(R).find((s) => s.k === 'pub'), A.acSides(R).find((s) => s.x)]
  assert.deepEqual(three.rows.map((r) => r.k), ['us', 'evanmiya', 'kenpom', 'torvik'])
  assert.equal(A.acRivalSays(three), 'On past games, closer than EvanMiya, KenPom and Torvik')
  const says = (us, espn, line, n = 500) => A.acRivalSays(A.acSides({ published: pub, live: [{ f: 'x', kind: 'locked', first: '2026-12-28', last: '2027-01-09', n, us, espn, line }] }).find((s) => s.k === 'x'))
  assert.equal(says(11.5, 11.8, 11.3), 'Closer than ESPN. The betting line is closer still')
  assert.equal(says(11.2, 11.8, 11.3), 'Closer than the betting line and ESPN')
  assert.equal(says(11.9, 11.8, 11.3), 'The betting line and ESPN are closer so far')
  assert.equal(says(11.3, 11.3, 11.3), 'Dead level')
  assert.equal(says(11.2, 11.8, 11.3, 99), 'Us against the others: too early to judge')
  for (const x of R.live) {
    const f = INDEX.files.find((t) => t.f === x.f)
    assert.ok(x.n <= f.n && x.of <= f.n && x.n >= 0.9 * x.of, x.f)
    if (x.n >= 100) near(x.us, f.miss, 0.1, `${x.f}: ours on the shared games, and on all of them`)
  }
  near(season.us, season.x.us, 0, 'the page shows the file')
})

test('other sites: a replay says so, and the record opens first once it has 100 games', () => {
  const A = P(D), R = file('rivals'), live = { f: 'games-locked-2026-27', kind: 'locked', first: '2026-12-28', last: '2027-01-09', us: 11, espn: 12, line: 11 }
  const seg = 'function seg(a,o,v){return o.map(function(q){return q[1]+(q[0]===v?"*":"")}).join("|")}'
  const B = new Function('document', 'esc', 'R', `var pending=[];${seg};${src};return function(r,k){AR=r;AC.riv=k;return acRivals()}`)({ addEventListener() {} }, (s) => String(s ?? ''), R)
  assert.ok(B(R, 'pub').includes('Ours come from a model built later') && B(R, 'pub').includes('As of Oct 6, 2026') && !B(R, 'pub').includes('before tip.'))
  const rep = R.live.find((x) => x.kind === 'replay')
  if (rep) assert.ok(B({ ...R, live: [rep] }, rep.f).includes('Ours come from a model built later'))
  assert.ok(B({ ...R, live: [{ ...live, n: 100 }] }, live.f).includes('Every pick here was made before tip.'))
  assert.equal(A.acSides({ ...R, live: [{ ...live, n: 99 }] })[0].k, 'pub'); assert.equal(A.acSides({ ...R, live: [{ ...live, n: 100 }] })[0].k, live.f)
  assert.equal(B(null), '', 'no file, no comparison')
})
