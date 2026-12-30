/* npm run check:why: the "why you should care" icons (public/wce-why.js, WHY-CARE.md).
   Every stat we work out has an entry, every number in an entry still has its source, and no entry claims more than its test. */
import test from 'node:test'
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { SOURCES, CLAIMS, read } from './sources.mjs'
import { absences, ratings } from './nba_absences.mjs'
import { corr, pairs } from './nfl_repeat.mjs'
import { repeats } from './coach_repeat.mjs'
import { grade } from './ufc_rating.mjs'
import { against, lineups, teams } from './nba_teams.mjs'
import { pairs as nextSeason } from './team_luck.mjs'

/* the browser file, run with just enough of a browser to hand over its entries */
const win = { customElements: { get: () => null, define() {} } }
new Function('window', 'customElements', 'HTMLElement', 'document', read('public/wce-why.js'))(win, win.customElements, class {}, {})
const { entries, by } = win.wceWhy
const words = (e) => [e.name, e.ask, e.tldr, e.why, e.read, e.limit, e.proof.text, e.proof.title, e.proof.note, ...(e.proof.rows || []).flat().filter((x) => x !== 1), ...(e.more ? [e.more[1]] : [])].filter(Boolean).join(' | ')
export const numbers = (t) => [...new Set((t.match(/\b(?:19|20)\d\d-\d\d\b|[+]?\d[\d,]*(?:\.\d+)?|\.\d+/g) || []).map((n) => n.replace(/,/g, '')))]
const plain = (n) => String(n).replace(/,/g, '')
/* the card may round its source, never bend it */
const rounds = (shown, was) => { const d = (shown.split('.')[1] || '').length; return Math.abs(+shown - was) <= .5 * 10 ** -d + 1e-9 }

const NOT = JSON.parse(read('tools/why/not-ours.json'))
/* the {...} a page's script starts with */
function object(file, at) {
  const h = read(file), i = h.indexOf('{', h.search(at))
  let d = 0, q = 0, j = i
  for (; j < h.length; j++) { const c = h[j]; if (q) { if (c === '\\') j++; else if (c === '"') q = 0 } else if (c === '"') q = 1; else if (c === '{') d++; else if (c === '}' && !--d) break }
  return JSON.parse(h.slice(i, j + 1))
}
function keys(file) { const r = JSON.parse(read(file)); return [...r.stats, ...(r.team_stats || [])].map((s) => s.key) }
const STATS = {
  /* the player card, then the Teams and Lineups tabs (savant-teams.js), whose keys start with tm_ and lu_ */
  nba: [...object('public/basketball-savant.html', /const CFG\s*=/).metrics.map((m) => m.key), ...new Set(read('public/savant-teams.js').match(/\b(?:tm|lu)_\w+/g))],
  nfl: JSON.parse(read('public/football-savant-current.json')).cfg.metrics.map((m) => m.key),
  cbb: keys('public/cbb/registry.json.gz'),
  cfb: keys('public/cfb/registry.json.gz'),
  intl: keys('public/intl/registry.json.gz'),
  bcs: keys('public/bcs/index.json'),
  cbcs: keys('public/cbcs/index.json.gz'),
  nflc: [...new Set([...read('public/coaching-savant.html').matchAll(/\bU?M\('(\w+)',/g)].map((m) => m[1]))],
  gm: Object.keys(JSON.parse(read('pipeline/basketball/gm/page/explainers.json'))),
  draft: object('public/draft-savant.html', /const CFG\s*=/).metrics.map((m) => m.key),
  ufc: JSON.parse(read('public/ufc-savant-data.json')).cfg.metrics.map((m) => m.key)
}
/* icons that sit on a title or a legend, not on a stat */
const PLACES = ['nba.allsavant', 'nba.settle', 'nba.projections', 'nfl.allsavant', 'nfl.settle', 'cbb.settle', 'cbb.predictions',
  'cfb.value', 'cfb.allsavant', 'cfb.heisman', 'cfb.power', 'cfb.playoff', 'cfb.resume', 'cfb.adjust', 'cfb.faced', 'cfb.settle', 'intl.team', 'intl.settle', 'draft.signals']
const PAGES = { nba: ['public/basketball-savant.html', 'public/savant-fantasy.js'], nfl: ['public/football-savant.html'], cbb: ['public/college-basketball-savant.html'],
  cfb: ['public/college-football-savant.html'], intl: ['public/international-savant.html'], bcs: ['public/basketball-coaching-savant.html'], cbcs: ['public/college-basketball-coaching-savant.html'],
  nflc: ['public/coaching-savant.html'], gm: ['public/gm-savant.html'], draft: ['public/draft-savant.html'], ufc: ['public/ufc-savant.html'] }
/* the tabs drawn by a file of their own */
const TABS = { 'public/savant-teams.js': /k="nba\.'\+k\+'"/, 'src/pages/Lab.jsx': /<wce-why key=\{k\} k=\{k\} \/>/ }
/* how each page puts the icon on a row; one that is missing here fails */
const ROWS = { nba: /k="nba\.'\+m\.key/, nfl: /k="nfl\.'\+m\.key/, cbb: /k="cbb\.'\+r\.key/, cfb: /k="cfb\.'\+stat\.key/, intl: /k="intl\.'\+s\.key/, bcs: /k="bcs\.\$\{s\.key\}/, cbcs: /k="cbcs\.\$\{s\.key\}/,
  nflc: /k="nflc\.'\+m\.key/, gm: /k="gm\.\$\{k\}/, draft: /k="draft\.'\+m\.key/, ufc: /k="ufc\.'\+m\.key/ }

for (const [page, keys] of Object.entries(STATS)) {
  test(`${page}: every stat on the card is either explained or marked as not ours`, () => {
    assert.ok(keys.length > 20)
    const not = new Set(NOT[page])
    assert.deepEqual(keys.filter((k) => !by[`${page}.${k}`] && !not.has(k)), [], 'new stat: give it an entry in public/wce-why.js if we work it out, or add it to tools/why/not-ours.json')
    assert.deepEqual(keys.filter((k) => by[`${page}.${k}`] && not.has(k)), [], 'has an entry and is on the not-ours list')
    assert.deepEqual([...not].filter((k) => !keys.includes(k)), [], 'on the not-ours list, no longer on the page')
  })
}

test('every key an entry answers to is a stat or a place that exists, once', () => {
  const seen = new Set()
  for (const [id, e] of Object.entries(entries)) for (const k of e.keys) {
    assert.ok(!seen.has(k), `${k} is in two entries`); seen.add(k)
    const [page, key] = k.split('.')
    if (/^tm_/.test(key) && page !== 'nba') continue   // a team stat only the Lab shows: tools/lab/check.mjs builds the Lab and follows each one to its card
    if (PLACES.includes(k)) assert.ok(PAGES[page].some((f) => read(f).includes(`k="${k}"`)), `${k}: its icon is gone from the page`)
    else assert.ok(STATS[page].includes(key), `${id}: ${k} is not a stat on that page`)
  }
})

test('every page loads the script and put the icon on their stat rows', () => {
  for (const [page, [f]] of Object.entries(PAGES)) {
    assert.match(read(f), /<script src="\/wce-why\.js" defer><\/script>/, f)
    assert.match(read(f), ROWS[page], f)
  }
  for (const [f, tag] of Object.entries(TABS)) assert.match(read(f), tag, f)
})

for (const [id, e] of Object.entries(entries)) {
  test(`${id}: every number has a source that still says it`, () => {
    const src = SOURCES[id]
    assert.ok(src, 'no sources listed')
    const say = new Set(src.say || []), shown = numbers(words(e))
    for (const n of shown) {
      if (src[n] == null) { assert.ok(say.has(n), `${n} has no source`); continue }
      for (const s of [].concat(src[n])) {
        if (s.near) { assert.ok(rounds(n, s.near()), `${n} is not ${s.near()} rounded`); continue }
        if (s.fn) { assert.equal(plain(s.fn()), n, 'the site\'s data now says something else'); continue }
        assert.ok(read(s.file).includes(s.text), `${n}: ${s.file} no longer says "${s.text}"`)
        if (s.was != null) assert.ok(rounds(n, s.was), `${n} is not ${s.was} rounded`)
      }
    }
    for (const n of [...Object.keys(src).filter((k) => k !== 'say'), ...say]) assert.ok(shown.includes(n), `${n} is sourced but no longer on the card`)
    if (CLAIMS[id]) assert.ok(read(CLAIMS[id].file).includes(CLAIMS[id].text), `${CLAIMS[id].file} no longer says "${CLAIMS[id].text}"`)
  })
}

test('every card answers its own question in one bold line, right under it', () => {
  for (const [id, e] of Object.entries(entries)) {
    if (id.startsWith('gm.') && !e.tldr) continue   // GM Savant's come with its own branch (PR 319)
    assert.ok(e.tldr, `${id}: no tldr, the one-line answer to "${e.ask}"`)
    assert.ok(e.tldr.length <= 110, `${id}: ${e.tldr.length} characters is more than a line or two on a phone`)
    assert.match(e.tldr, /[.!]$/, id)
    assert.ok(!e.why.startsWith(e.tldr.split('. ')[0]), `${id}: the text under it starts by saying it again`)
  }
  assert.ok(read('public/wce-why.js').includes(`esc(e.ask) + '</h2>' + (e.tldr ? '<p class="tl">' + esc(e.tldr) + '</p>' : '')`), 'the card no longer shows it')
})

test('a stat may only say it looks ahead with a measured test on the card, and every card says what it can’t do', () => {
  for (const [id, e] of Object.entries(entries)) {
    for (const f of ['name', 'ask', 'why', 'read', 'limit']) assert.ok(e[f], `${id}: no ${f}`)
    assert.ok(['ahead', 'back', 'context', 'style'].includes(e.kind), id)
    if (e.kind === 'ahead') assert.ok(Object.keys(SOURCES[id]).some((k) => k !== 'say'), `${id} looks ahead with nothing measured`)
    if (e.proof.rows) for (const r of e.proof.rows) assert.ok(Number.isFinite(parseFloat(r[1])), id)
  }
})

test('no card claims what we never claim', () => {
  for (const [id, e] of Object.entries(entries)) {
    const t = words(e)
    assert.doesNotMatch(t, /—/, `${id}: em dash`)
    assert.doesNotMatch(t, /EvanMiya|BPR/i, id)
    assert.doesNotMatch(t.replace(/(doesn|don|didn)’t beat/g, ''), /\bbeats? (vegas|the (betting )?line|the books)/i, id)
    assert.doesNotMatch(t, /guarantee|can’t miss|always right/i, id)
  }
})

test('numbers() finds what a reader would', () => assert.deepEqual(numbers('+0.10 in 2,920 games, .096, 2005-06 to 11.19%'), ['+0.10', '2920', '.096', '2005-06', '11.19']))

/* ---------- the two proofs worked out for these cards, on cases small enough to do by hand ---------- */
test('team ratings: A beats B by 6 twice, so they sit 6 apart around zero', () => {
  const r = ratings([{ team: 'A', opp: 'B', margin: 6 }, { team: 'B', opp: 'A', margin: -6 }, { team: 'A', opp: 'B', margin: 6 }, { team: 'B', opp: 'A', margin: -6 }])
  assert.ok(Math.abs(r.get('A') - 3) < 1e-6 && Math.abs(r.get('B') + 3) < 1e-6)
})

test('an absence: +10 with him, even without him, is 10 a game, whatever the building', () => {
  const rows = []
  for (let g = 0; g < 30; g++) {
    const played = g < 20, home = g % 2, edge = home ? 2.7 : -2.7
    if (played) rows.push({ game_id: g, team: 'A', opponent: 'B', home, player_id: 1, min: 36, pts: 30 })
    rows.push({ game_id: g, team: 'A', opponent: 'B', home, player_id: 2, min: 36, pts: (played ? 80 : 100) + edge })
    rows.push({ game_id: g, team: 'B', opponent: 'A', home: 1 - home, player_id: 3, min: 36, pts: 100 })
  }
  const out = absences(rows, new Map([['1', 8], ['2', 1], ['3', 1]]))
  assert.equal(out.length, 1)                                    // the two who never missed are not absences
  assert.equal(out[0].missed, 10)
  assert.ok(Math.abs(out[0].drop - 10) < 1e-6)
  assert.equal(out[0].worth, 6)                                  // 8 per 100 at 36 of 48 minutes
  assert.equal(absences(rows.filter((r) => !(r.player_id === 1 && r.game_id > 15)), new Map([['1', 8]])).length, 0)   // under 20 games
})

test('season to season: a straight line is 1, reversed is -1, and only men with enough plays in a row count', () => {
  assert.equal(corr([[1, 2, 1], [2, 4, 5], [3, 6, 1]]).toFixed(6), '1.000000')
  assert.equal(corr([[1, 3, 1], [2, 2, 1], [3, 1, 1]]).toFixed(6), '-1.000000')
  const p = (id, v, n, pos = 'WR') => ({ id, pos, m: { x: v }, d: { n } })
  assert.deepEqual(pairs({ 2014: { players: [p('a', 1, 200), p('b', 5, 200), p('c', 1, 200)] }, 2015: { players: [p('a', 2, 300), p('b', 6, 10), p('c', 1, 200, 'TE')] }, 2017: { players: [p('a', 9, 200)] } }, 'x', 'n', 150, 'WR'), [[1, 2, 200]])
})

test('a coach: five better than his peers each year is a habit; the league drifting upward is not', () => {
  const row = (coach, year, team, v) => ({ coach, year, team, v })
  const r = repeats([row('a', 2001, 'X', 15), row('b', 2001, 'Y', 5), row('a', 2002, 'X', 25), row('b', 2002, 'Z', 15), row('a', 2004, 'X', 0)])
  assert.deepEqual(r.same, [[5, 5]])                              // measured against that year's average, 10 then 20
  assert.deepEqual(r.moved, [[-5, -5]])                           // and a year out of the job is not a season in a row
})

test('UFC: a man is graded on his record walking in, and only once both have fought enough', () => {
  const fight = (day, a, b, ea, eb) => ({ date: `2020-01-0${day}`, f: [{ id: a, res: 'W', elo: ea }, { id: b, res: 'L', elo: eb }] })
  const early = [fight(1, 'a', 'x', 1500, 1500), fight(2, 'y', 'b', 1500, 1500)]
  const o = grade([...early, fight(3, 'a', 'b', 1490, 1510)], { least: 1 })
  assert.deepEqual([o.fights, o.right, o.both, o.rating, o.record], [1, 0, 1, 0, 1])   // the rating liked b, the record liked a, a won
  assert.equal(grade(early, { least: 1 }).fights, 0)
})

test('a team’s first games against the rest: the luck is the other side’s shooting above the league’s', () => {
  /* A and B meet three times; the first game sets the league rates (6 of 12 from three, 10 of 20 at the line) */
  const g = (n, team, opp, pts, m3, fm) => ({ game: n, date: '2020-01-0' + n, team, opp, poss: 100, pts, m3, a3: 6, fm, fa: 10 })
  const [a, b] = teams([g(1, 'A', 'B', 100, 4, 5), g(1, 'B', 'A', 90, 2, 5), g(2, 'A', 'B', 80, 2, 5), g(2, 'B', 'A', 100, 2, 5), g(3, 'A', 'B', 80, 2, 5), g(3, 'B', 'A', 90, 2, 5)], 1)
  assert.deepEqual([a.was.net, a.was.luck, a.was.won, a.then.net, a.then.won], [10, -3, 1, -15, 0])   // B made one three fewer than usual: A was 3 points lucky
  assert.deepEqual([b.was.net, b.was.luck], [-10, 3])
})

test('a lineup: the pull is all team at no minutes, half at k, and the order of the five names doesn’t matter', () => {
  const s = (date, home5, m) => ({ date, home: 'A', away: 'B', home5, away5: [6, 7, 8, 9, 10], poss_home: 100, poss_away: 100, pts_home: 100 + m, pts_away: 100, ...Object.fromEntries(['h', 'a'].flatMap((t) => [[t + '_fg3m', 1], [t + '_fg3a', 2], [t + '_ftm', 1], [t + '_fta', 2]])) })
  const rows = [s('2020-01-01', [1, 2, 3, 4, 5], 20), s('2020-01-01', [1, 2, 3, 4, 11], 0), s('2020-01-02', [5, 4, 3, 2, 1], 6)]
  const u = lineups(rows, { k: 100, least: 100 }).find((x) => x.then === 6)
  assert.deepEqual([u.net, u.team, u.est, u.poss, u.after], [20, 10, 15, 100, 100])
  assert.equal(lineups(rows, { k: 0, least: 100 }).find((x) => x.then === 6).est, 20)
  assert.equal(lineups(rows, { least: 101 }).length, 0)                   // both sides of the season count, not the total
})

test('against(): a perfect line, and a miss weighted by what came after', () => {
  const r = against([[1, 2, 1], [2, 4, 3]])
  assert.equal(r.r.toFixed(6), '1.000000')
  assert.equal(r.miss, 1.75)
})

test('team luck: only the same team in the very next season', () => {
  assert.deepEqual(nextSeason({ 2020: [{ id: 1, luck: 2 }, { id: 2, luck: 3 }], 2021: [{ id: 1, luck: -1 }], 2023: [{ id: 1, luck: 9 }] }, 'luck'), [[2, -1]])
})

test('NBA Teams tab: the explainer says what the test found about luck-adjusted net, not that it forecasts better (B581)', () => {
  for (const f of ['public/basketball-savant.html', 'tools/savant-explainers/explainers_tabs.py']) {
    const t = read(f).match(/"?tm_adjnet"?:[^\n]*(?:\n[^\n]*){0,2}/)[0]
    assert.doesNotMatch(t, /better than raw net/i, f)
    assert.match(t, /\.72 against \.74, 30 seasons/, f)
  }
})

test('the write-ups the cards point to are there', () => { for (const f of ['WHY-CARE.md', 'research/why-care/README.md']) assert.ok(existsSync(new URL('../../' + f, import.meta.url)), f) })
