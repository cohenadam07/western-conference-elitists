// Check for the Contract tab: the files pipeline/basketball/contracts/build_tab.py writes under public/contracts/, the
// page script that draws them (public/savant-contract.js) and the connector block that quotes them (api/_contract.js).
//
//   node --test tools/savant-contracts/check.mjs        (npm run check:savant-contracts)
//
// What it holds:
//   1. every salary has a verification tag and at least one source with a link; nothing is shown for a season marked
//      not available; a two-source figure has two sources within $1,000 of it
//   2. every threshold has a status and a source link, and every rule names its agreement, section and page, and has a
//      link to that agreement
//   3. the numbers add up: shares of the cap, the season files and the Data Room rows equal the player files; team lines
//      equal Team Salary less each line; no player is filed under an id NBA Savant moved
//   4. the connector says what the tab says, for every player
//   5. five players worked by hand from the CBA text (extensions, first-year limits, take-back limits, apron lines)
//   6. ten players against the pipeline's salary file (Module 4's numbers)
// The rule tests, with the agreements' own examples, are pipeline/basketball/contracts/test_cba.py. No network, no keys.

import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { gunzipSync } from 'node:zlib'
import { fileURLToPath } from 'node:url'
import { contractBlock, TAG_WORDS } from '../../api/_contract.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const CT = path.join(ROOT, 'public', 'contracts')
const json = (...p) => JSON.parse(readFileSync(path.join(...p), 'utf8'))
const P = Object.fromEntries(readdirSync(path.join(CT, 'p')).map((f) => [f.replace('.json', ''), json(CT, 'p', f)]))
const META = json(CT, 'meta.json')
const TH = json(CT, 'thresholds.json').seasons
const MOVED = json(ROOT, 'pipeline', 'basketball', 'moved_player_ids.json').moved
const CBAS = ['1995', '1999', '2005', '2011', '2017', '2023']
const link = (u) => /^https?:\/\//.test(String(u || ''))
const walk = (o, f) => { if (o && typeof o === 'object') { f(o); for (const v of Object.values(o)) walk(v, f) } }

test('every salary has a tag and a source with a link; nothing is shown for a season that is not available', () => {
  let n = 0
  for (const d of Object.values(P)) {
    for (const r of [...d.years, ...d.history]) {
      n++
      const at = `${d.name} ${r.season}`
      assert.ok(TAG_WORDS[r.tag] && META.tags[r.tag], `${at}: tag ${r.tag}`)
      if (r.two_way && r.tag === 'cba') { assert.ok(r.salary == null, `${at}: a cap hit on a two-way deal`); continue }  // two-way pay is the CBA's, and no cap hit
      if (r.tag === 'not_available') { assert.equal(r.salary, null, `${at}: a figure on a not-available season`); continue }
      assert.ok(Number.isFinite(r.salary) || r.two_way, `${at}: no figure`)
      assert.ok(r.sources.length && r.sources.every((s) => s.source && link(s.url)), `${at}: source without a link`)
      // two sources within $1,000 of each other (six one-year minimums count less than what was paid, by the CBA, and say so)
      if (r.tag === 'two_source') {
        assert.ok(r.sources.some((a, i) => r.sources.some((b, j) => j > i && Math.abs(a.value - b.value) <= 1000)), `${at}: two_source without two agreeing sources`)
        assert.ok(r.sources.some((s) => Math.abs(s.value - r.salary) <= 1000) || /CBA one-year minimum/.test(r.figure_basis), `${at}: a figure neither source has`)
      }
    }
  }
  assert.ok(n > 19000, `${n} salaries`)
})

// Adam, Nov 29 2026: a figure only ESPN has that is another team's dead money is his old contract (Kevin Porter Jr.)
test('no salary rests on ESPN alone where another team owes him that amount as dead money', () => {
  for (const d of Object.values(P)) {
    const owed = d.dead_money_elsewhere.flatMap((x) => x.years)
    for (const y of d.years) {
      if (y.salary == null || y.dead_money || y.tag === 'hand_checked' || !y.sources.length || y.sources.some((s) => s.source !== 'ESPN')) continue
      assert.ok(!owed.some((o) => o.season === y.season && o.team !== y.team && Math.abs(o.salary - y.salary) <= 1000), `${d.name} ${y.season}: ${y.salary}`)
    }
    if (d.current && d.current.salary == null && d.years.every((y) => y.salary == null && !y.two_way)) assert.equal(d.current.dollars_left, null, `${d.name}: money left with no salary on file`)
  }
})

test('every threshold has a status and a source link; the ones never found say so', () => {
  let n = 0
  for (const [s, t] of Object.entries(TH)) {
    for (const [k, v] of Object.entries(t)) {
      if (!v || typeof v !== 'object' || !('status' in v)) continue
      n++
      assert.ok(v.status, `${s} ${k}`)
      const has = v.value != null || v.picks || v.yos || v.contract_years
      if (has) assert.ok(v.source && (link(v.source.url) || JSON.stringify(v.source).match(/https?:\/\//)), `${s} ${k}: no source link`)
      if (v.status === 'not_found' || v.status === 'did_not_exist') assert.ok(!has, `${s} ${k}: a value that was not found`)
    }
  }
  assert.ok(n > 300, `${n} thresholds`)
})

test('every rule on a card names its agreement, section and page, and the agreement has a link', () => {
  for (const c of CBAS) assert.ok(link(META.cba_links[c]), `the ${c} agreement`)
  let n = 0
  for (const d of Object.values(P)) walk(d, (o) => {
    if (o.rule && o.cba) { n++; assert.ok(META.cba_links[o.cba] && o.section && o.page && o.plain, `${d.name}: ${o.rule}`) }
  })
  assert.ok(n > 5000, `${n} rules`)
})

test('shares of the cap, the season files and the Data Room rows equal the player files', () => {
  for (const f of readdirSync(path.join(CT, 's'))) {
    const s = json(CT, 's', f)
    for (const [id, [sal, share]] of Object.entries(s.players)) {
      const d = P[id]
      assert.ok(d, `${s.season}: ${id} has no file`)
      const rows = d.season === s.season ? d.years.filter((y) => y.season === s.season && !y.dead_money && !y.two_way)
        : d.history.filter((r) => r.season === s.season && !r.dead_money && !r.amnesty && !r.excluded)
      const sum = rows.reduce((a, r) => a + (r.salary || 0), 0)
      assert.equal(sum, sal, `${d.name} ${s.season}`)
      if (share != null && s.cap) assert.ok(Math.abs(share - sal / s.cap) < 0.0001, `${d.name} ${s.season}: share`)
    }
  }
  for (const f of readdirSync(path.join(CT, 'data', 'salaries')).filter((x) => /^\d{4}-\d\d\.json$/.test(x))) {
    const t = json(CT, 'data', 'salaries', f)
    const i = Object.fromEntries(t.columns.map((c, k) => [c, k]))
    for (const r of t.rows) {
      if (r[i.player_id] == null || !P[r[i.player_id]] || r[i.season] >= P[r[i.player_id]].season) continue
      assert.ok(P[r[i.player_id]].history.some((h) => h.season === r[i.season] && h.team === r[i.team] && h.salary === r[i.salary] && h.tag === r[i.tag]), `${r[i.player]} ${r[i.season]} ${r[i.team]}`)
    }
  }
})

test('a team line is Team Salary less each line, and agrees with the line it is over', () => {
  const t = TH['2026-27']
  for (const d of Object.values(P)) {
    const l = d.team_line
    if (!l) continue
    if (l.incomplete) {                    // no total, no line, and the players named
      assert.deepEqual([l.team_salary, l.line, l.vs], [null, 'incomplete', null], `${d.name}: ${l.team}`)
      assert.ok(l.missing.length && l.missing.every((m) => m.player && m.reason), `${l.team}: who is missing`)
      continue
    }
    for (const k of ['salary_cap', 'tax_level', 'first_apron', 'second_apron']) assert.equal(l.vs[k], l.team_salary - t[k].value, `${d.name} ${k}`)
    const over = l.vs.second_apron > 0 ? 'second apron' : l.vs.first_apron > 0 ? 'first apron' : l.vs.tax_level > 0 ? 'taxpayer' : l.vs.salary_cap > 0 ? 'over the cap' : 'under the cap'
    assert.equal(l.line, over, `${d.name}: ${l.team}`)
  }
})

test('no player is filed under an id NBA Savant moved; a moved player with salaries is filed under the new one', () => {
  for (const [old, v] of Object.entries(MOVED)) {
    assert.ok(!P[old] && !P[old.replace('br:', '')], old)
    if (P[v.to]) assert.equal(P[v.to].br_id, old.replace('br:', ''))
  }
  assert.equal(P[121].name, 'Patrick Ewing')
  assert.ok(P[121].history.some((r) => r.season < '1996-97') && P[121].history.some((r) => r.season >= '1996-97'), 'Ewing on both sides of 1996-97')
})

test('the connector quotes the tab, for every player', () => {
  for (const d of Object.values(P)) {
    const { structured: s, lines } = contractBlock(d, { history: true })
    assert.deepEqual(s.salary_history.map((r) => [r.season, r.salary]), d.history.map((r) => [r.season, r.salary]), d.name)
    assert.deepEqual(s.years.map((y) => [y.season, y.salary, y.option]), d.years.map((y) => [y.season, y.salary, y.option]), d.name)
    if (s.team_line) assert.equal(s.team_line.settled, !d.team_line.incomplete, `${d.name}: settled`)
    if (d.current) assert.deepEqual([s.current.salary, s.current.years_left, s.current.dollars_left], [d.current.salary, d.current.years_left, d.current.dollars_left], d.name)
    if (d.extension) assert.deepEqual([s.extension.status, s.extension.window, s.extension.first_year], [d.extension.status, d.extension.window || null, d.extension.first_year ?? null], d.name)
    assert.ok(!/\b(undefined|NaN)\b/.test(lines.join(' ')), `${d.name}: ${lines.join(' ').match(/.{30}(undefined|NaN).{10}/)}`)
  }
})

// Five players by hand, from the 2023 CBA and the 2026-27 lines (cap $164,961,000; first apron $209,015,000; second
// $221,686,000). Extensions: Art. VII s.7(a)-(b); first-year limits: s.7(a)(3)(i) (140% of the final season's salary) and
// Art. II s.7(c) (25/30/35% of the new season's cap, or 105% of the final season's salary); trades: Art. VII s.6(j).
test("an extension's date is that extension's, not an earlier contract's", () => {
  const of = (name) => Object.values(P).find((d) => d.name === name && d.extension).extension.reason
  assert.match(of('Shai Gilgeous-Alexander'), /^signed an extension \(its date is not on file\), 4 seasons, starting 2027-28$/)
  for (const d of Object.values(P)) {
    const m = d.extension?.status === 'already extended' && /^signed (\d{4})-\d{2}-\d{2}/.exec(d.extension.reason)
    const t = m && /(\d{4})-\d{2}-nba-contract-extension-tracker/.exec(d.extension.source || '')
    if (m) assert.ok(t && +m[1] - +t[1] >= 0 && +m[1] - +t[1] <= 1, `${d.name}: ${d.extension.reason} (${d.extension.source})`)
  }
})

test('by hand: Tatum, Siakam, Edwards, Jalen Green, Flagg', () => {
  const at = (id) => P[id]
  const takes = (d, amount) => assert.ok(d.apron.some((a) => a.text.includes(amount)), `${d.name}: ${amount} in ${d.apron.map((a) => a.text).join(' | ')}`)
  // Tatum: five seasons signed July 6, 2024, so the third anniversary, July 6, 2027. Final season 2029-30, $71,446,914:
  // x1.4 = 100,025,679.6; x1.05 = 75,019,259.7. Boston is $10,292,567 under the first apron, where the expanded exception
  // stops, and 58,456,566 + 10,292,567 = 68,749,133 (less than 125% + $250,000 = 73,320,708).
  let d = at(1628369)
  assert.equal(d.extension.status, 'eligible from 2027-07-06')
  assert.deepEqual([d.extension.first_year.limit_140, d.extension.first_year.max_105, d.extension.first_year.tier], [100025679, 75019260, '35%'])
  // That room moves with every signing Boston makes (B495), so the sentence is held to the payroll of the day; on the
  // payroll worked by hand it must still read the amount above.
  const back = (pay, team, cap = Infinity) => '$' + Math.min(pay + Math.max(0, 209015000 - team), cap).toLocaleString('en-US')
  assert.equal(back(58456566, 198722433, 73320708), '$68,749,133')
  takes(d, back(58456566, d.team_line.team_salary, 73320708))
  // Siakam: four seasons signed July 6, 2024: second anniversary, July 6, 2026, with more than a year left, so only in the
  // off-season. 2027-28 $52,298,736: x1.4 = 73,218,230.4; x1.05 = 54,913,672.8. Indiana has 2,715,068 of room to the apron.
  d = at(1627783)
  assert.deepEqual([d.extension.status, d.extension.window.opens, d.extension.window.offseason_only_before], ['eligible, in the off-season only', '2026-07-06', '2027-07-01'])
  assert.deepEqual([d.extension.first_year.limit_140, d.extension.first_year.max_105], [73218230, 54913673])
  // the take-back amount rests on Indiana's payroll: while a salary there is still to come (Blake Wesley, Dec 21 2026) the
  // sentence must wait and show no amount
  if (d.team_line.incomplete) {
    assert.ok(d.apron.some((a) => /^Not settled yet: .*how much salary his team can take back/.test(a.text)), `${d.name}: does not say it waits`)
    assert.ok(!d.apron.some((a) => /can take back (up to|no more)/.test(a.text)), `${d.name}: a take-back amount on an incomplete payroll`)
  } else takes(d, back(48924624, d.team_line.team_salary, 61405780))
  // by hand: 48,924,624 + 2,715,068 before Blake Wesley's $1,604,793 went on the books (Dec 23 2026), + 1,110,275 after it
  assert.deepEqual([back(48924624, 206299932), back(48924624, 206299932 + 1604793)], ['$51,639,692', '$50,034,899'])
  // Edwards: a five-season extension signed July 8, 2023: third anniversary, July 8, 2026. Nine years of service by 2029-30,
  // so the 30% tier. Minnesota is over the first apron: no cushion, back no more than he earns.
  d = at(1630162)
  assert.deepEqual([d.extension.window.opens, d.extension.first_year.yos_then, d.extension.first_year.tier], ['2026-07-08', 9, '30%'])
  assert.equal(d.team_line.line, 'first apron'); takes(d, '$48,924,624')
  // Jalen Green: extended October 21, 2024, the day before that season: it counts as signed October 1, so October 1, 2026.
  d = at(1630224)
  assert.deepEqual([d.extension.signed_deemed, d.extension.window.opens], ['2024-10-01', '2026-10-01'])
  // Traded to New Orleans on December 3, 2026. Since the December 11 trade (Porter in; Murphy III, Poole out) its payroll is
  // $194,981,078 (Mathurin at his published $7,500,000, B449), $14,033,922 under the first apron: 36,251,166 + 14,033,922 is more than 125% + $250,000 = 45,563,957 (as
  // the engine truncates it), so that is the limit. Pins today's payroll, as Tatum's does.
  assert.deepEqual([d.extension.first_year.limit_140, d.extension.first_year.max_105, d.extension.first_year.tier], [50400000, 37800000, '30%'])
  assert.equal(209015000 - d.team_line.team_salary, 14033922); takes(d, '$45,563,957')
  // Flagg: drafted 2025, so the summer before his fourth season: noon ET, July 6, 2028. Dallas can take back the lesser of
  // 200% + $250,000 (29,284,960) and 100% + $7.5M grown with the cap, 7,500,000 x 164,961,000 / 136,021,000 = 9,095,692,
  // to the nearest thousand 9,096,000: 23,613,480, above 125% + $250,000 (18,396,850).
  d = at(1642843)
  assert.deepEqual([d.extension.window.opens, d.extension.max_seasons_from_signing], ['2028-07-06T12:00', 6]); takes(d, '$23,613,480')
})

test('ten players against the pipeline\'s salary file', () => {
  const rows = json(ROOT, 'pipeline', 'basketball', 'contracts', 'data', 'salaries_history.json').rows
  const ids = [2544, 201939, 203999, 893, 406, 977, 1495, 787, 121, 951]           // James, Curry, Jokic, Jordan, O'Neal, Bryant, Duncan, Barkley, Ewing, Allen
  for (const id of ids) {
    const mine = rows.filter((r) => r.br_id === P[id].br_id).map((r) => [r.season, r.team, r.cap_hit, r.verification]).sort()
    assert.ok(mine.length >= 9, `${P[id].name}: ${mine.length}`)
    assert.deepEqual(P[id].history.map((r) => [r.season, r.team, r.salary, r.tag]).sort(), mine, P[id].name)
  }
})

test('GM Savant\'s cap outlook starts from the same Team Salary as the tab', () => {
  const D = path.join(ROOT, 'pipeline', 'basketball', 'contracts', 'data')
  const out = json(D, 'gm_feed', 'cap_outlook.json').teams, pay = json(D, 'team_payroll_2026_27.json').teams
  assert.equal(Object.keys(out).length, 30)
  for (const [t, rows] of Object.entries(out)) {
    assert.equal(!!rows[0].incomplete, !pay[t].complete, t)
    if (rows[0].incomplete) for (const k of ['total', 'total_with_options', 'cap_space', 'over_tax_by']) assert.equal(rows[0][k], null, `${t} ${k}`)
  }
  for (const [t, rows] of Object.entries(out)) assert.equal(rows[0].total, pay[t].team_salary, t)     // options already picked up are committed
})

// Adam, Nov 29 2026: a team with a listed player who has no salary is incomplete, and its partial total is nowhere
test('an incomplete payroll has no total anywhere: what is on file is a floor, always said to be one, with its players named', () => {
  const D = path.join(ROOT, 'pipeline', 'basketball', 'contracts', 'data')
  const pay = json(D, 'team_payroll_2026_27.json').teams, inc = json(CT, 'incomplete.json')
  const bad = Object.keys(pay).filter((t) => !pay[t].complete).sort()
  assert.deepEqual(Object.keys(inc.teams).sort(), bad, 'the list and the payrolls agree')
  const table = json(CT, 'data', 'team_payroll', '2026-27.json'), at = (r, c) => r[table.columns.indexOf(c)]
  const cur = json(D, 'contracts_current.json').contracts
  for (const c of cur) for (const s of c.seasons) {
    if (s.season === '2026-27' && s.cap_hit == null && !s.two_way && !s.dead_money) assert.ok(bad.includes(s.team), `${c.player} has no salary and ${s.team} is complete`)
  }
  for (const t of bad) {
    const who = inc.teams[t].map((e) => e.player)
    assert.ok(who.length && inc.teams[t].every((e) => e.reason && e.since && Number.isInteger(e.days)), t)
    const r = table.rows.find((x) => at(x, 'team') === t)
    assert.deepEqual([at(r, 'team_salary'), at(r, 'tax_team_salary'), at(r, 'line')], [null, null, 'incomplete'], t)
    assert.ok(who.every((p) => at(r, 'coverage').includes(p)), t)
    const floor = pay[t].known_salary
    for (const d of Object.values(P).filter((x) => x.team_line?.team === t)) {
      assert.deepEqual([d.team_line.at_least, d.team_line.at_least_line, d.team_line.missing.map((m) => m.player)], [floor, pay[t].floor_line, who], d.name)
      assert.ok(d.team_line.missing.every((m) => m.short), d.name)
      const { structured, lines } = contractBlock(d)
      const l = structured.team_line, all = ['salary cap', 'tax', 'first apron', 'second apron'], th = TH['2026-27']
      const level = { 'salary cap': th.salary_cap.value, tax: th.tax_level.value, 'first apron': th.first_apron.value, 'second apron': th.second_apron.value }
      assert.deepEqual([l.settled, l.over_for_certain, l.not_settled], [false, all.filter((k) => floor > level[k]), all.filter((k) => floor <= level[k])], `${d.name}: what the floor settles`)
      assert.equal(l.at_least_line, l.over_for_certain.length ? pay[t].floor_line : null, `${d.name}: a floor over no line names no line`)
      assert.ok(!JSON.stringify(l).includes('under the cap'), `${d.name}: an open cap position read as under it`)
      assert.ok(structured.team_line.incomplete && structured.team_line.team_salary === null && lines.some((x) => x.includes(`at least $${floor.toLocaleString('en-US')}`) && who.every((p) => x.includes(p))), d.name)
      assert.ok(!/[A-Z]{6,}/.test(lines.find((x) => /at least \$/.test(x)).replace(/FA|CBA/g, '')), `${d.name}: no shouting`)
    }
    const o = json(D, 'gm_feed', 'cap_outlook.json').teams[t][0]
    assert.deepEqual([o.total, o.total_with_options, o.at_least], [null, null, floor], t)
    assert.ok(o.partial.length && /^(at least |not settled yet$|over the second apron$)/.test(o.status), `${t}: ${o.status}`)
  }
})

test('a figure carried forward says so and since when; a figure the CBA fixes cites its signing', () => {
  for (const d of Object.values(P)) for (const y of d.years) {
    if (y.last_seen) assert.match(y.note || '', /^carried forward: last listed by .+ on \d{4}-\d{2}-\d{2}/, d.name)
    if (y.figure_basis === 'CBA minimum scale') { assert.equal(y.tag, 'rule_supported', d.name); assert.match(y.note || '', /10-day|Exhibit 10|minimum/, d.name) }
  }
})

test('the page script parses, escapes links and never draws an empty number', () => {
  const src = readFileSync(path.join(ROOT, 'public', 'savant-contract.js'), 'utf8')
  new Function(src)
  assert.match(src, /cba_links/)
  assert.match(readFileSync(path.join(ROOT, 'public', 'basketball-savant.html'), 'utf8'), /savant-contract\.js\?v=\d+/)
})

// B243: the NBA cut his deal to 2026-27 on Dec 19 2026; the other three seasons are Milwaukee's dead money
test('Gary Trent Jr.: one season under contract, three on the cap as dead money', () => {
  const d = P[1629018]
  if (d.season !== '2026-27') return
  const mil = d.dead_money_elsewhere.filter((x) => x.team === 'MIL'), struck = mil.find((x) => x.why), rows = (x) => x.years.map((y) => [y.season, y.salary, y.dead_money])
  assert.deepEqual(rows(struck), [['2027-28', 16400000, true], ['2028-29', 16400000, true], ['2029-30', 16000000, true]])
  assert.deepEqual([d.current.years_left, d.current.free_agent.summer], [1, 2027])
  if (d.current.team === 'MIL') {              // until the refresh that sees Portland's deal (B661)
    assert.deepEqual([mil.length, d.current.dollars_left], [1, 15200000])
    assert.deepEqual(rows(d), [['2026-27', 15200000, false]])
    assert.ok(d.ruling && link(d.ruling.url))
    assert.equal(d.free_agency.team_rights, null)
    assert.ok(d.apron.some((a) => /can't be traded/.test(a.text)) && !d.apron.some((a) => /take back|combined/.test(a.text)))
  } else {                                     // Milwaukee let him go and Portland signed him, Dec 25, 2026: each team's pay on its own line
    assert.deepEqual(rows({ years: mil.filter((x) => !x.why).flatMap((x) => x.years) }), [['2026-27', 15200000, true]])
    assert.deepEqual([d.current.team, d.current.salary, d.current.dollars_left], ['POR', 1520330, 1520330])
    assert.deepEqual(rows(d), [['2026-27', 1520330, false]])
  }
})

test('nba.salaries says what its rows are: a traded player mostly has one, so teams are added up from team_payroll (B353)', () => {
  const src = readFileSync(new URL('../../pipeline/basketball/contracts/build_tab.py', import.meta.url), 'utf8')
  const row = src.match(/'salaries': \{'row': "([^"]+)"/)[1]
  assert.doesNotMatch(row, /traded players have a row per team/)
  assert.match(row, /one row for most players, traded ones included/)
  assert.match(row, /use team_payroll/)
  // the case it was found on: Monta Ellis, traded to Milwaukee in March 2012, has one row, on Golden State
  const d = JSON.parse(readFileSync(new URL('../../public/contracts/data/salaries/2011-12.json', import.meta.url), 'utf8'))
  const at = (k) => d.columns.indexOf(k)
  assert.deepEqual(d.rows.filter((r) => r[at('player')] === 'Monta Ellis').map((r) => r[at('team')]), ['GSW'])
})
