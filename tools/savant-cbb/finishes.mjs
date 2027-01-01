// Check for how a finished season ended (a team's "How they finished" card) and the awards on a player's Accolades card.
// The page's own functions run here on the files it reads (page-src/05v-past.js, and wonCard in 05t-night.js).
//
//   node --test tools/savant-cbb/finishes.mjs        (part of check:savant-cbb and check:savant)
import test from 'node:test'
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { gunzipSync } from 'node:zlib'
import '../../public/savant-cbb.js'

const ROOT = path.resolve(import.meta.dirname, '../..'), CBB = path.join(ROOT, 'public', 'cbb'), M = globalThis.SavantCBB, C = M.COL
const html = readFileSync(path.join(ROOT, 'public', 'college-basketball-savant.html'), 'utf8')
const read = (p) => JSON.parse(gunzipSync(readFileSync(path.join(CBB, p + '.json.gz'))))
const IDX = read('index'), over = IDX.seasons.filter((s) => s.season !== IDX.current || s.final).map((s) => s.season)
const TEAMS = Object.fromEntries(read('search').teams.map((t) => [t[0], { name: t[1], conf: t[3] }]))
const line = (start) => { const i = html.indexOf('\n' + start); assert.ok(i > 0, start); return html.slice(i + 1, html.indexOf('\n', i + 1)) }
const fn = (name) => { const i = html.indexOf(`\nfunction ${name}(`), one = line(`function ${name}(`); assert.ok(i > 0, name); return one.endsWith('}') ? one : html.slice(i + 1, html.indexOf('\n}', i) + 2) }
const P = { TEAMS, IDX, C, S: { season: IDX.current } }
vm.runInNewContext([...['var CONF=', 'var CONF27=', 'var NROUND=', 'var LROUND=', 'var REAL=', 'var VOTERS=', 'var WON=', 'var GAMES_FROM='].map(line), ...['esc', 'ord', 'confName', 'seasonOver', 'gameLink', 'leagueThen', 'pastOpp', 'pastGame', 'finishRows', 'titlesOf', 'finishCard', 'realName', 'wonCard'].map(fn), 'function wonNow(){return NOW;}var NOW=[];'].join('\n'), P)
const text = (h) => h.replace(/<\/(dt|dd|div|li|h\d|p|b|small)>/g, '|').replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/\|+/g, '|').replace(/\|$/, '')
const card = (id, s, F = read('finish/' + s)) => text(P.finishCard(F, id, s))

test('six seasons read by hand: what the card says, word for word', () => {
  const say = {
    '150 2014-15': '|National champions|Record|35–4|ACC|2nd of 15|15–3 in conference|ACC tournament|Lost in the semifinals|Lost to Notre Dame 64–74|NCAA tournament|National champions|No. 1 seed. Beat Wisconsin 68–63 in the final',
    '258 2017-18': '|ACC regular season champions|ACC tournament champions|Record|31–3|ACC|1st of 15|17–1 in conference|ACC tournament|Won it|Beat North Carolina 71–63 in the final|NCAA tournament|Round of 64|No. 1 seed. Lost to UMBC 54–74',
    '2305 2017-18': '|Final Four|Big 12 regular season champions|Big 12 tournament champions|Record|31–8|Big 12|1st of 10|13–5 in conference|Big 12 tournament|Won it|Beat West Virginia 81–70 in the final|NCAA tournament|Final Four|No. 1 seed. Lost to Villanova 79–95|Vacated later|15 wins|The NCAA took them away afterward. Official record: 16–8',
    '2670 2020-21': '|Record|19–7|A-10|2nd of 14|10–4 in conference|A-10 tournament|Lost in the final|Lost to St. Bonaventure 65–74|NCAA tournament|Made the field|No. 10 seed. Its first game was called off over COVID-19 tests',
    '150 2019-20': '|Record|25–6|ACC|Tied for 2nd of 15|15–5 in conference|ACC tournament|Called off|COVID-19 stopped it in March|NCAA tournament|Called off|COVID-19 ended the season in March',
    '235 2020-21': '|NIT champions|Record|20–8|American|3rd of 11|11–4 in conference|American tournament|Lost in the semifinals|Lost to Houston 74–76|NCAA tournament|Did not make it|NIT|Won it|Beat Mississippi State 77–64 in the final',
  }
  for (const [k, want] of Object.entries(say)) { const [id, s] = k.split(' '); assert.equal(card(id, s), `How they finished|${s}, every game counted${want}`, k) }
})

test('every finished season has its file, and every team on the site has a card that reads whole', () => {
  let n = 0
  for (const s of over) {
    assert.ok(existsSync(path.join(CBB, 'finish', s + '.json.gz')), `${s} is over and has no finish file: python3 pipeline/college/finishes.py pull ${s}`)
    const F = read('finish/' + s), all = Object.entries(F.teams), has = (t) => all.filter(([id]) => P.titlesOf(F.teams[id], s).some((x) => x[0] === t)).length, off = s === '2019-20'
    for (const t of read('teams/' + s).teams) {
      const c = card(t.id, s, F); assert.ok(c, `${s} ${t.id} ${t.name}`); n++
      assert.doesNotMatch(c, /undefined|NaN|null|\[object/, `${s} ${t.name}`)
      const [w, l] = F.teams[t.id].o; assert.ok(w >= t.w && l >= t.l, `${s} ${t.name}: ${w}-${l} with every game, ${t.w}-${t.l} against D1`)
    }
    assert.deepEqual([has('National champions'), has('Final Four')], off ? [0, 0] : [1, 3], s)
    // each league: somebody first, and everybody level with him says so
    const first = {}; for (const [, x] of all) if (x.c && x.c[3] === 1) (first[x.c[0]] ||= []).push(x.c[4])
    for (const [id, L] of Object.entries(first)) assert.deepEqual([...new Set(L)], [L.length], `${s} league ${id}`)
    for (const [, x] of all) if (x.c) assert.ok(first[x.c[0]], `${s} league ${x.c[0]} has a first place`)
  }
  assert.ok(n > 5000, String(n))
})

test('a season in progress, a missing file or a team with no row shows no card, never an empty one', () => {
  assert.equal(P.finishCard(null, '150', '2014-15'), ''); assert.equal(P.finishCard({ teams: {} }, '150', '2014-15'), '')
  if (!IDX.seasons.find((s) => s.season === IDX.current).final) assert.ok(!existsSync(path.join(CBB, 'finish', IDX.current + '.json.gz')))
  assert.match(html, /!tab&&seasonOver\(sn\)\?load\('finish\/'\+sn\+'\.json'\)/)
})

const A = read('accolades'), W = read('awards'), won = (id, s, a = A, w = W) => { const p = []; p[C.id] = id; return P.wonCard({ players: [p] }, 0, s, a, w) }
test('real awards and our own picks never share a heading, and every one of ours says All-Savant', () => {
  const vote = Object.keys(P.REAL), ours = Object.keys(P.WON)
  assert.deepEqual(vote.filter((k) => ours.includes(k)), [])
  for (const k of ours) assert.match(P.WON[k], /^All-Savant /, k)
  for (const k of vote) assert.doesNotMatch(P.REAL[k], /Savant/, k)
  let both = 0
  for (const id of new Set([...Object.keys(A.men), ...Object.keys(W.men)])) {
    const h = won(id, over.at(-1)), [voted, mine = ''] = h.includes('<h3>Awards he won') ? h.split('<h3>Our All-Savant picks') : ['', h]
    assert.doesNotMatch(h, /undefined|null/, id)
    assert.doesNotMatch(voted, /Savant/, id)
    for (const m of mine.matchAll(/<li[^>]*>([^<]*)/g)) assert.match(m[1], /^All-Savant /, id)
    if (voted && mine) both++
  }
  assert.ok(both > 100, String(both))
})

test('four players read by hand', () => {
  assert.equal(text(won('4600663', '2023-24', { men: {}, seasons: [] })), 'Accolades|Awards he won|National awards, picked by voters.|2023-24|National Player of the Year (AP, Naismith, Wooden, NABC, USBWA)|Consensus All-American, 1st team|Kareem Abdul-Jabbar Award, top center|Pete Newell Big Man of the Year|2022-23|National Player of the Year (AP, Naismith, Wooden, NABC, USBWA)|Consensus All-American, 1st team|Kareem Abdul-Jabbar Award, top center|Pete Newell Big Man of the Year')
  const who = (name, s) => String(read('s/' + s).players.find((p) => p[C.name] === name)[C.id]), has = (name, s, ...L) => { const t = text(won(who(name, s), s)); for (const x of L) assert.ok(t.includes(x), `${name}: ${x}`) }
  has('Zion Williamson', '2018-19', 'National Player of the Year (AP, Naismith, Wooden, NABC, USBWA)', 'USBWA Freshman of the Year', 'Karl Malone Award, top power forward', 'AP All-American, 1st team')
  has('Tyus Jones', '2014-15', 'Final Four Most Outstanding Player')
  has('Jared Butler', '2020-21', 'Final Four Most Outstanding Player', 'Consensus All-American, 1st team')
  assert.equal(won('0', '2023-24'), '', 'nothing won, no card')
  assert.ok(!won('4600663', '2023-24', A, null).includes('Player of the Year ('), 'the awards file missing: the rest of the card still shows')
})

test('every finished season has its awards: one Player of the Year at least, ten consensus All-Americans, one Most Outstanding Player', () => {
  for (const s of over) {
    assert.ok(W.seasons.includes(s), `${s} is over and has no awards: add it to tools/savant-cbb/awards-src.json and run awards.mjs`)
    const L = Object.values(W.men).flat().filter((x) => x[0] === s), n = (k) => L.filter((x) => x[1] === k).length
    assert.ok(n('poy') >= 1 && L.filter((x) => x[1] === 'poy' && x[2].includes('ap')).length === 1, s)
    assert.ok(n('con1') >= 5 && n('con2') >= 5, s); assert.equal(n('mop'), s === '2019-20' ? 0 : 1, s)
  }
})

const run = promisify(execFile)
test('both files are what their sources say, and every season ended the way CBB Coaching Savant has it', { timeout: 120000 }, async () => {
  await Promise.all([run('node', [path.join(ROOT, 'tools/savant-cbb/awards.mjs'), '--check']), run('python3', ['-W', 'ignore', path.join(ROOT, 'pipeline/college/finishes.py'), '--check']), run('python3', ['-W', 'ignore', path.join(ROOT, 'tools/savant-cbb/finishes_check.py')])])
})
