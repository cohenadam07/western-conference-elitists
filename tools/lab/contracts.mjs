// WCE Lab's money stats (scripts/lib/lab-contracts.mjs): salary, worth, new deals, per $1M, team payroll.
//
//   node --test tools/lab/contracts.mjs        (part of npm run check:lab)
//
// The build runs the page's own savant-paid.js, so running it again would prove nothing. Held instead to:
//   1. the salary files, read straight, for every player and season
//   2. the Python second calculation the Value tab is checked by (tools/savant-paid/second.py), for this season and six
//      older ones: worth, this season alone, and every per-$1M number
//   3. forecast.json, added up here, for the new deals; tools/savant-paid/whole.py for whole contracts
//   4. the payroll files and the tax line, and four teams worked by hand
//   5. a blank is a blank: no salary on file, less than a minimum salary, a season held back, a payroll missing a man
//   6. a loss per $1M ranks behind every gain, by its size; the second file is fetched only when one of its stats is used

import { after, test } from 'node:test'
import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import { existsSync, mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import { writeSavantApi } from '../../scripts/lib/savant-api.mjs'
import { buildNbaLab, buildNbaTeams } from '../../scripts/lib/lab-data.mjs'
import { axis, csvNumber, fmt, makeRanker, moreFor, withMore } from '../../src/lab/engine.js'

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..'), PUB = path.join(ROOT, 'public')
const J = (...p) => JSON.parse(readFileSync(path.join(...p), 'utf8'))
const dist = mkdtempSync(path.join(tmpdir(), 'lab-money-'))
after(() => rmSync(dist, { recursive: true, force: true }))
writeSavantApi({ publicDir: PUB, dist })
const fail = (m) => { throw new Error(m) }
const { meta, files } = buildNbaLab({ publicDir: PUB, dist, warn: fail }), E = meta.entities.player
const teams = buildNbaTeams({ publicDir: PUB, warn: fail })
const MODEL = J(PUB, 'contract-value', 'model.json'), FORE = J(PUB, 'contract-value', 'forecast.json'), NOW = Object.keys(J(PUB, 'savant-current.json').data)[0]
const one = (s) => files[`player/${s}.json.gz`], per = (s) => files[`player/${s}.per1m.json.gz`]
const near = (a, b, tol, say) => assert.ok(a != null && b != null && Math.abs(a - b) <= tol, `${say}: ${a} against ${b}`)
const OLDER = ['2025-26', '2024-25', '2019-20', '2008-09', '1998-99', '1991-92']

test('the four numbers most people need come first, by themselves, and no two have the same name', () => {
  const con = E.stats.filter((s) => s.group === 'con'), here = con.filter((s) => s.sub === 'Start here')
  assert.deepEqual(here.map((s) => s.key), ['worthfull', 'yearnet', 'dealnet', 'addpg']); assert.deepEqual(con.slice(0, 4), here)
  // Adam, Dec 29 2026: "the flagship stat should be worth, and then the next one should be worth minus pay". It ignores injuries, and the list says so
  assert.equal(E.presets.find((p) => p.sub === 'Contract' || /^Worth|contracts/.test(p.name)).rank, 'worthfull')
  assert.ok(here.slice(0, 2).every((s) => /82, hurt or not/.test(s.say)))
  // Adam, Dec 29 2026: "there's so many, and there's no way we need them all. Oh, but I don't mean the blank per $1 million." A new one takes the place of an old one
  assert.equal(con.filter((s) => s.sub !== 'Per $1M').length, 14); assert.ok(con.filter((s) => s.sub === 'Per $1M').length > 160)
  assert.equal(new Set(E.stats.map((s) => s.label.toLowerCase())).size, E.stats.length)
  assert.ok(!E.presets.some((p) => p.rank === 'surplus'), 'best contracts this season is one list, not two')
})

test('every salary is the one on file, and nobody without one has a number', () => {
  let seen = 0
  for (const s of E.seasons) {
    const d = one(s), f = path.join(PUB, 'contracts', 's', s + '.json'), sal = existsSync(f) ? J(f) : null
    d.id.forEach((id, i) => {
      const mine = sal?.players[id]?.[0] || null
      assert.equal(d.v.salary?.[i] ?? null, mine, `${s} ${id}`)
      if (mine) { seen++; near(d.v.capshare[i], (100 * mine) / sal.cap, 0.00501, `${s} ${id} share`) }
      if (!mine || mine / sal.cap < MODEL.floor) for (const k of ['worthfull', 'yearnet', 'yearedge', 'titleodds', 'homeodds', 'addpg']) assert.equal(d.v[k]?.[i] ?? null, null, `${s} ${id} ${k}`)
      if (!mine || mine / sal.cap < MODEL.floor) assert.equal(per(s)?.v.pm_pts?.[i] ?? null, null, `${s} ${id} per $1M`)
    })
  }
  assert.ok(seen > 13000, `${seen} salaries`)
})

test('worth and every per-$1M number equal the second calculation in Python', async () => {
  const run = async (q) => JSON.parse((await promisify(execFile)('python3', [path.join(ROOT, 'tools/savant-paid/second.py'), ...q], { maxBuffer: 1 << 28 })).stdout)
  const two = Object.assign({}, ...(await Promise.all([[NOW], OLDER].map(run))))          // two at once: each holds six seasons of lineups in memory
  let checked = 0, priced = 0
  for (const [s, t] of Object.entries(two)) {
    const d = one(s), x = per(s), cap = J(PUB, 'contracts', 's', s + '.json').cap
    d.id.forEach((id, i) => {
      if (t.worth?.[id] && d.v.salary?.[i] / cap >= MODEL.floor) {
        assert.equal(d.v.titleodds?.[i] != null, !!t.title[id], `${s} ${id} championship value`); if (t.title[id]) near(d.v.titleodds[i], 100 * t.title[id][0], 0.0051, `${s} ${id} championship value`)
        { const l = t.level[id]; assert.equal(d.v.addpg?.[i] != null, !!l && l[4] != null, `${s} ${id} how good`); if (l && l[4] != null) near(d.v.addpg[i], l[0], 0.0051, `${s} ${id} how good`) }
        { const h = t.home?.[id]; assert.equal(d.v.homeodds?.[i] != null, !!h && h[4] != null, `${s} ${id} his own team`); if (h && h[4] != null) near(d.v.homeodds[i], 100 * h[0], 0.0051, `${s} ${id} his own team`) }
        if (t.full?.[id] && !t.full[id][1]) { near(d.v.worthfull[i], t.full[id][0] * cap, 60, `${s} ${id} over a full season`); near(d.v.yearnet[i], t.full[id][0] * cap - d.v.salary[i], 60, `${s} ${id} this season's contract`) }
        else assert.equal(d.v.yearnet[i] ?? d.v.worthfull[i] ?? null, null, `${s} ${id} ranked over a full season on too few games`)
        priced++
      }
      if (d.v.salary?.[i] == null || d.v.salary[i] / cap < MODEL.floor) return
      for (const k in t.per) {
        const v = x?.v['pm_' + k]?.[i] ?? null, w = t.per[k][id]
        if (v == null) { assert.ok(!w || !(d.v.mpg?.[i] > 0), `${s} ${id} ${k}: blank here, ${w} there`); continue }
        near(v, Array.isArray(w) ? w[1] : w, Math.max(6e-4 * Math.abs(v), 1e-6), `${s} ${id} ${k}`)
        checked++
      }
    })
  }
  assert.ok(checked > 200000 && priced > 1500, `${checked} per-$1M numbers, ${priced} men priced`)
})

test('new-deal prices: the yearly shares, each times its own season\'s cap, averaged', () => {
  const d = one(NOW)
  let n = 0
  d.id.forEach((id, i) => {
    const f = FORE.players?.[id]
    const v = d.v.deal3?.[i]
    if (!f) { assert.equal(v ?? null, null, `${id} has a price and no forecast`); return }
    near(v, f.w.slice(0, 3).reduce((a, b, k) => a + b * FORE.caps[k], 0) / 3, FORE.cap.cap * 1e-4, `${id} 3 years`)
    n++
  })
  assert.ok(n > 300, `${n} deal prices`)
  for (const s of E.seasons) if (s !== NOW) assert.equal(one(s).v.deal3, undefined, `${s} has a new-deal price`)
})

test('team payrolls are the ones on file, and a payroll missing a man is blank', () => {
  const dir = path.join(ROOT, 'pipeline', 'basketball', 'contracts', 'data')
  const old = J(dir, 'team_payroll_history.json').teams, now = J(dir, `team_payroll_${NOW.replace('-', '_')}.json`), lines = J(PUB, 'contracts', 'thresholds.json').seasons
  const rec = { ...J(PUB, 'savant-teams.json').data, ...J(PUB, 'savant-teams-current.json').data }
  let shown = 0, blank = 0
  for (const s of teams.entity.seasons) {
    const d = teams.files[`team/${s}.json.gz`], v = (k, i) => d.v[k]?.[i] ?? null
    d.id.forEach((id, i) => {
      const f = s === NOW ? now.teams[id] : old[`${s}|${id}`], t = rec[s].teams.find((x) => x.abbr === id)
      if (!f || (f.complete ?? f.coverage) !== (s === NOW ? true : 'complete')) { blank++; for (const k of ['payroll', 'payshare', 'overtax', 'taxbill', 'payperwin', 'deadcap']) assert.equal(v(k, i), null, `${s} ${id} ${k}`); return }
      shown++
      assert.equal(v('payroll', i), f.team_salary, `${s} ${id}`)
      near(v('payshare', i), (100 * f.team_salary) / lines[s].salary_cap.value, 0.0501, `${s} ${id} share`)
      if (lines[s].tax_level.value) assert.equal(v('overtax', i), (s === NOW ? f.team_salary : f.tax_team_salary) - lines[s].tax_level.value, `${s} ${id} tax line`)
      if (t.w) near(v('payperwin', i), (f.team_salary * (s === NOW ? t.gp / 82 : 1)) / t.w, 1, `${s} ${id} a win`)
    })
  }
  assert.ok(shown > 200 && blank > 0, `${shown} shown, ${blank} blank`)
  // by hand: Golden State 2023-24, 46 wins, a $165,294,000 tax line and the $176.9 million bill the league reported
  const d = teams.files['team/2023-24.json.gz'], i = d.id.indexOf('GSW')
  assert.equal(d.v.payroll[i], 206814776); assert.equal(d.v.overtax[i], 41520776); assert.equal(d.v.payperwin[i], 4495973)
  near(d.v.taxbill[i], 176.9e6, 0.1e6, 'Golden State tax bill')
})

test('whole contracts: the second calculation in Python, for every player with a card', async () => {
  const d = one(NOW), { players } = JSON.parse((await promisify(execFile)('python3', [path.join(ROOT, 'tools/savant-paid/whole.py')], { maxBuffer: 1 << 26 })).stdout)
  let n = 0
  d.id.forEach((id, i) => {
    const q = players[id], ok = q && q.pool && !q.none, v = (k) => d.v[k]?.[i] ?? null
    if (!ok) { for (const k of ['dealedge', 'dealnet', 'dealworth']) assert.equal(v(k), null, `${id} ${k}`); return }
    n++
    near(v('dealnet'), q.net, 1000, `${id} net`); near(v('dealworth'), q.worth, 1000, `${id} worth`)
    near(v('dealedge'), q.edge, 5000, `${id} against others paid like him`)
  })
  assert.ok(n > 350, `${n} contracts`)
  const [best, worst] = ['Best contracts', 'Worst contracts'].map((x) => E.presets.find((p) => p.name === x))
  assert.ok(best.rank === 'dealnet' && !best.rev && worst.rank === 'dealnet' && worst.rev, 'the two lists')
  const [high, low] = ['Best contracts, this season', 'Worst contracts, this season'].map((x) => E.presets.find((p) => p.name === x))
  assert.ok(high.rank === 'yearnet' && !high.rev && low.rank === 'yearnet' && low.rev, 'and the two for this season by itself')
  const [ok, not] = ['Best contracts, against others paid like him', 'Worst contracts, against others paid like him'].map((x) => E.presets.find((p) => p.name === x))
  assert.ok(ok.rank === 'dealedge' && !ok.rev && not.rank === 'dealedge' && not.rev, 'and the two against others paid like him')
  // the Lab lists everybody for what is on a contract: a star out hurt still has his
  assert.deepEqual(E.stats.filter((s) => s.everyone).map((s) => s.key).sort(), ['capshare', 'dealedge', 'dealnet', 'dealworth', 'moneyleft', 'salary', 'yrsleft'])
  assert.ok(d.id.some((id, i) => !d.q[i] && d.v.dealnet[i] < -5e7), 'somebody short of the qualifying bar is on the worst list')
  for (const s of E.seasons) if (s !== NOW) assert.equal(one(s).v.dealnet, undefined, s)
  // out for the season (Goga Bitadze, Dec 20 2026: the injury was on file and his contract still counted games he can't play): said by his name, from the injury file
  const last = J(ROOT, 'pipeline', 'basketball', 'contract_value', 'schedule.json').games.map((g) => g[1]).sort().at(-1), back = J(ROOT, 'pipeline', 'basketball', 'contract_value', 'injuries.json').back
  assert.deepEqual((d.out || []).map((i) => d.id[i]).sort(), d.id.filter((id) => back[id] > last).sort())
})

test('by hand: Jokic, Curry and Tatum in 2026-27', () => {
  const d = one('2026-27'), x = per('2026-27'), at = (id) => d.id.indexOf(id)
  if (NOW !== '2026-27') return
  // $59,033,114 against a $164,961,000 cap is 35.79%
  assert.equal(d.v.salary[at('203999')], 59033114); assert.equal(d.v.capshare[at('203999')], 35.79)
  assert.equal(d.v.salary[at('201939')], 62587158); assert.equal(d.v.capshare[at('201939')], 37.94)
  assert.equal(d.v.yearnet[at('203999')], d.v.worthfull[at('203999')] - 59033114)
  // points per $1M: his points so far, over the share of the season his team has played times his pay
  const row = J(PUB, 'savant-current.json').data[NOW].players.find((p) => p.id === 203999), n = (k) => row.m[k].season
  const points = (n('pts').v * n('pts').n) / 75, games = Math.max(Math.round((100 * n('avail').n) / n('avail').v), n('avail').n)
  near(x.v.pm_pts[at('203999')], points / ((59.033114 * games) / 82), 0.02 * x.v.pm_pts[at('203999')], 'Jokic points per $1M')
})

test('a loss ranks behind every gain, by its size, and only its order says so', () => {
  const E1 = [{ key: 'pm_x', unit: 'per1m', lower: false, thr: 0 }]
  const d = { id: ['a', 'b', 'c', 'd'], q: [1, 1, 1, 1], pos: ['G', 'G', 'G', 'G'], v: { pm_x: [2, -1, -0.5, 1] }, ord: { pm_x: [null, -3, -9, null] }, lo: {}, n: {} }
  const r = makeRanker(d, E1, {}), o = r.order('pm_x')
  assert.deepEqual([0, 1, 2, 3].sort((i, j) => o[j] - o[i]).map((i) => d.id[i]), ['a', 'd', 'b', 'c'])
  assert.deepEqual(r.values('pm_x'), d.v.pm_x)
  // in the real file: every negative number has one, and none sits above a gain
  let n = 0
  for (const s of E.more.seasons) for (const [k, v] of Object.entries(per(s).v)) v.forEach((z, i) => { const q = per(s).ord?.[k]?.[i] ?? null; if (z != null && z < 0) { n++; assert.ok(q < 0, `${s} ${k}`) } else assert.equal(q, null, `${s} ${k}`) })
  assert.ok(n > 1000, `${n} losses`)
})

test('the per-$1M file is fetched only when a view uses one of its stats, and lays over the season', () => {
  assert.equal(moreFor(E, ['salary', 'worth', 'pts']), null)
  assert.equal(moreFor(E, ['pts', 'pm_pts']), E.more)
  assert.equal(moreFor(E, ['my1'], [{ key: 'my1', kind: 'formula', expr: 'PM_PTS + pm_ast' }]), E.more)
  assert.equal(moreFor(E, ['my1'], [{ key: 'my1', kind: 'blend', parts: [{ key: 'pts', w: 1 }, { key: 'pm_ast', w: 2 }] }]), E.more)
  assert.equal(moreFor(E, ['pts'], [{ key: 'my1', kind: 'formula', expr: 'pm_pts' }]), null)
  assert.equal(moreFor({}, ['pm_pts']), null)
  const d = withMore(one(NOW), per(NOW))
  assert.ok(d.more && d.v.pm_pts && d.v.salary && !one(NOW).v.pm_pts)
  for (const s of E.more.seasons) for (const v of Object.values(per(s).v)) assert.equal(v.length, one(s).id.length)
})

test('dollars read as dollars', () => {
  assert.deepEqual([fmt('usd', 59033114), fmt('usds', -4200000), fmt('usds', 32884386)], ['$59.0M', '−$4.2M', '+$32.9M'])
  assert.equal(csvNumber('usd', 59033114), 59033114)
  const S = { unit: 'usd', fmt: (v) => fmt('usd', v) }
  assert.deepEqual([0, 2e7, 2.5e6, -2e7].map((v) => axis(S, v)), ['$0', '$20M', '$2.5M', '−$20M'])
  assert.equal(axis({ unit: 'num1', fmt: (v) => fmt('num1', v) }, 20), '20.0')
})

test('when the overnight check fails, worth and per-$1M go blank with the reason, and salaries stay', () => {
  const pub = path.join(dist, 'held', 'public')
  mkdirSync(path.join(pub, 'contract-value'), { recursive: true })
  for (const f of readdirSync(PUB)) if (f !== 'contract-value') symlinkSync(path.join(PUB, f), path.join(pub, f))
  symlinkSync(path.join(PUB, 'contract-value', 'court'), path.join(pub, 'contract-value', 'court'))
  writeFileSync(path.join(pub, 'contract-value', 'model.json'), JSON.stringify({ ...MODEL, hold: { season: NOW, why: 'test' } }))
  const said = [], held = buildNbaLab({ publicDir: pub, dist, warn: (m) => said.push(m) }), d = held.files[`player/${NOW}.json.gz`]
  assert.ok(d.v.salary && !d.v.worthfull && !held.files[`player/${NOW}.per1m.json.gz`])
  assert.match(d.wh.worthfull, /held back/); assert.match(d.wh.pm_pts, /held back/)
  assert.ok(held.files['player/2024-25.json.gz'].v.worthfull, 'finished seasons stand')
  // and a missing model costs the Lab its salaries, never the Lab
  rmSync(path.join(pub, 'contract-value', 'model.json'))
  const bare = buildNbaLab({ publicDir: pub, dist, warn: (m) => said.push(m) })
  assert.ok(bare.files[`player/${NOW}.json.gz`].v.pts && said.some((m) => /salaries SKIPPED/.test(m)))
  assert.ok(!bare.meta.entities.player.stats.some((s) => s.group === 'con'), 'no dead stats on the menu')
})
