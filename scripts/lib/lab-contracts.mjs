// WCE Lab: the money. Every NBA player's salary, what his play was worth, what a new deal would be worth and what each $1M
// of his pay bought, and every team's payroll, as stats the Lab can rank, chart, filter and put in a formula like any other.
//
// The per-$1M stats would add half again to every NBA download, so each season's sit in a file of their own beside it
// (player/<season>.per1m.json.gz), which the Lab fetches only when one of them is in use (engine.js loadSeason).
//
// Nothing is worked out in a new way here. Players: the page's own public/savant-paid.js, run on the files the Value tab
// reads (contracts/s, contract-value/model.json and forecast.json), with the page's own rules for what is left blank:
//   - a salary under a full season's minimum has no worth and no per-$1M number (a week's pay would top every list)
//   - no worth before 2005-06, nor until every team has played 10 games; nothing for a season held back by the nightly gate
//   - with too few salaries on file to rank (1986-87, 1989-90, 1994-95) the salaries show and nothing is ranked
// Teams: the payrolls the Contract tab and GM Savant read (pipeline/basketball/contracts/data). A payroll with a salary
// missing is left blank, not shown low.
//
// tools/lab/contracts.mjs holds every number to a second calculation.

import '../../public/savant-value.js'
import '../../public/savant-paid.js'
import '../../public/savant-paid-guide.js'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import path from 'node:path'
import { readSavantData } from './savant-merge.mjs'

const SP = globalThis.SavantPaid, GUIDE = globalThis.SavantPaidGuide, SV = globalThis.SavantValue
const json = (...p) => JSON.parse(readFileSync(path.join(...p), 'utf8'))
const plain = (s) => (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
const four = (x) => (x === 0 ? 0 : +x.toPrecision(4))
const label = (y) => `${y}-${String((y + 1) % 100).padStart(2, '0')}`

export const MONEY_GROUP = 'Contract'
const TAB = 'WCE Value tab (savant-paid.js)', NEW = 'WCE new-deal forecast (contract_value/forecast.py)', WHOLE = 'WCE whole-contract value (savant-paid.js wholeDeals)'
// [key, sub, unit, context, first season, source]; what each one means is in public/savant-paid-guide.js
// The four most people need come first, under "Start here": worth, then worth minus pay, this season and over the whole contract (Adam, Dec 29,
// 2026: "the flagship stat should be worth, and then the next one should be worth minus pay"). The list was 29 long until he said "there's no way we
// need them all": what was cut is still on the card and in the connector (worth with missed games counted, by VORP, on this season alone, with
// injuries ignored; an extension by itself; guaranteed money; deals of 1, 2, 4 and 5 years; next season's minutes and level).
const HERE = 'Start here', MORE = 'More on contracts', TITLES = 'Titles'
export const FIXED = [
  ['worthfull', HERE, 'usd', false, '2005-06', TAB], ['yearnet', HERE, 'usds', false, '2005-06', TAB], ['dealnet', HERE, 'usds', false, 'live', WHOLE], ['addpg', HERE, 'snum', false, '2005-06', TAB],
  ['salary', 'Salary', 'usd', true, '1984-85', 'The Contract tab'], ['capshare', 'Salary', 'pct1', true, '1984-85', 'The Contract tab'],
  ['yrsleft', 'Salary', 'num0', true, 'live', 'The Contract tab'], ['moneyleft', 'Salary', 'usd', true, 'live', 'The Contract tab'],
  ['dealworth', MORE, 'usd', false, 'live', WHOLE], ['yearedge', MORE, 'usds', false, '2005-06', TAB], ['dealedge', MORE, 'usds', false, 'live', WHOLE], ['deal3', MORE, 'usd', false, 'live', NEW],
  ['titleodds', TITLES, 'snum', false, '2005-06', TAB], ['homeodds', TITLES, 'snum', false, 'live', TAB],
]
// said in the line under the list's title while one of them ranks it, so nobody takes a hurt man's number for what he has done
export const HURT = { worthfull: 'Missed games don’t count against anyone: everybody is priced on all 82, hurt or not', yearnet: 'Missed games don’t count against anyone: everybody is priced on all 82, hurt or not' }
export const PRESETS = [
  { name: 'Worth over a full season', rank: 'worthfull', cols: ['yearnet', 'dealnet', 'salary', 'addpg'] },
  { name: 'Best contracts, this season', rank: 'yearnet', cols: ['worthfull', 'salary', 'yrsleft', 'addpg'] },
  { name: 'Worst contracts, this season', rank: 'yearnet', rev: true, cols: ['worthfull', 'salary', 'yrsleft', 'addpg'] },
  { name: 'Best contracts', rank: 'dealnet', cols: ['dealworth', 'moneyleft', 'yrsleft', 'yearnet'] },
  { name: 'Worst contracts', rank: 'dealnet', rev: true, cols: ['dealworth', 'moneyleft', 'yrsleft', 'yearnet'] },
  { name: 'How good, per game', rank: 'addpg', cols: ['titleodds', 'worthfull', 'mpg', 'usg', 'bpm'] },
  { name: 'Best contracts, against others paid like him', rank: 'dealedge', cols: ['dealworth', 'moneyleft', 'yrsleft', 'dealnet'] },
  { name: 'Worst contracts, against others paid like him', rank: 'dealedge', rev: true, cols: ['dealworth', 'moneyleft', 'yrsleft', 'dealnet'] },
  { name: 'Championship value', rank: 'titleodds', cols: ['worthfull', 'salary', 'mpg', 'usg', 'bpm'] },
  { name: 'His own team’s title chance', rank: 'homeodds', cols: ['titleodds', 'addpg', 'mpg', 'usg', 'bpm'] },
  { name: 'Worth on a new deal', rank: 'deal3', cols: ['salary', 'yrsleft', 'mpg', 'bpm'] },
  { name: 'Points per $1M', rank: 'pm_pts', cols: ['salary', 'pm_reb75', 'pm_ast75', 'pm_stk75', 'pm_tp3'] },
]
export const CHARTS = [['salary', 'worthfull', 'Whose play is worth more than his pay?'], ['moneyleft', 'dealworth', 'Which contracts are worth more than what is left on them?']]

/* The Value tab's files, and its numbers for one season as the page works them out (SavantPaid.season). `config` is
   readPageConfig()'s: the card's stats and position fixes. Used here and for the connector's files (savant-api-contract.mjs). */
export function openMoney({ publicDir, config }) {
  const model = json(publicDir, 'contract-value', 'model.json'), weights = json(publicDir, 'savant-value.json')
  const foreFile = path.join(publicDir, 'contract-value', 'forecast.json'), fore = existsSync(foreFile) ? json(foreFile) : null
  const homeFile = path.join(publicDir, 'contract-value', 'own.json'), home = existsSync(homeFile) ? json(homeFile) : null
  const DATA = readSavantData(publicDir), now = DATA.current ? DATA.current.season : null
  const posOf = (p) => config.posFixId[p.id] || config.posFixName[plain(p.name)] || p.pos
  const rowsOf = (s) => (DATA.data[s] || { players: [] }).players
  const value = (rows) => SV.season(rows, weights, posOf)
  const held = (s) => !!(model.hold && model.hold.season === s)
  const salaries = (s) => { const f = path.join(publicDir, 'contracts', 's', s + '.json'); return existsSync(f) ? json(f) : null }
  const court = (s) => { const f = path.join(publicDir, 'contract-value', 'court', s + '.json'); return existsSync(f) ? json(f) : null }
  /* null with no salaries on file. Call it once a season: it lays the More stats over the card's, as the page does once their file is in. */
  const seasonOf = (s) => {
    const sal = salaries(s), rows = rowsOf(s), live = s === now, y = +s.slice(0, 4)
    if (!sal) return null
    const xf = path.join(publicDir, 'savant-ext', 's', s + '.json')
    if (existsSync(xf)) {
      const x = json(xf)
      for (const p of rows) (x.players[p.id]?.season || []).forEach((c, i) => { if (c) (p.m[x.keys[i]] ||= {}).season = c[2] ? { v: c[0], n: c[1], note: c[2] } : { v: c[0], n: c[1] } })
    }
    const past = live ? { seasons: [1, 2, 3].map((i) => ({ season: label(y - i), players: rowsOf(label(y - i)) })), value, posOf } : null
    const S = SP.season({ season: s, players: rows, sal, model, live, value: model.seasons[s] ? value(rows) : null, court: court(s), past })
    if (S.live && home && home.teams) SP.homeTitles(S, home)
    return S
  }
  return { model, fore, home, DATA, now, posOf, rowsOf, held, salaries, seasonOf, paidStats: config.cfg.metrics.filter((m) => SP.counts(m.key)) }
}

/* Adds the money to NBA Savant's players, in place. */
export function addNbaMoney({ publicDir, config, entity, files }) {
  const { model, fore, now, held, salaries, seasonOf, paidStats } = openMoney({ publicDir, config })
  const stats = [
    ...FIXED.map(([key, sub, unit, ctx, since, source]) => {
      const g = GUIDE.MONEY[key]
      return { key, label: g.label, group: 'con', sub, unit, lower: false, since: since === 'live' ? now || '' : since, thr: 0, ctx, ext: false, seasonOnly: true, ...(sub === 'Salary' || source === WHOLE ? { everyone: true } : {}), what: g.what, formula: g.how, use: g.use, not: g.not, source, sample: '', ...(HURT[key] ? { say: HURT[key] } : {}) }
    }),
    ...paidStats.map((m) => {
      const g = GUIDE.per(m.key, { label: m.label, what: config.explain[m.key]?.what, first: m.first || m.since })
      return { key: 'pm_' + m.key, label: g.label, group: 'con', sub: 'Per $1M', unit: 'per1m', lower: false, since: g.since, thr: 0, ctx: g.more_is_worse, ext: !!m.ext, seasonOnly: true,
        what: g.what, formula: g.how, use: g.use, not: g.not + (g.also ? ' ' + g.also : ''), source: TAB, sample: '' }
    }),
  ]
  const more = {}
  for (const season of entity.seasons) {
    const d = files[`player/${season}.json.gz`], sal = salaries(season)
    if (!d || !sal) continue
    const live = season === now, n = d.id.length, at = new Map(d.id.map((id, i) => [id, i]))
    const own = { schema: d.schema, sport: 'nba', entity: 'player', season, v: {}, lo: {} }
    const low = (k, i, to = d) => ((to.lo ||= {})[k] ||= []).push(i)
    const put = (k, i, v, to = d) => { if (v != null && Number.isFinite(v)) (to.v[k] || (to.v[k] = new Array(n).fill(null)))[i] = v }
    for (const [id, [dollars]] of Object.entries(sal.players)) { const i = at.get(id); if (i != null && dollars > 0) { put('salary', i, dollars); put('capshare', i, +((100 * dollars) / sal.cap).toFixed(2)) } }
    if (live) d.id.forEach((id, i) => {
      const f = path.join(publicDir, 'contracts', 'p', id + '.json')
      const c = existsSync(f) ? json(f) : null
      if (!c || c.season !== season || !c.current || !c.current.salary) return
      put('yrsleft', i, c.current.years_left); put('moneyleft', i, c.current.dollars_left)
    })
    if (live && fore && fore.players && fore.season === season) d.id.forEach((id, i) => {
      const q = SP.newDeal(fore, id, 3)
      if (q) { put('deal3', i, Math.round(q.dollars)); if (SP.thin(fore, id)) low('deal3', i) }
      if (fore.gone && fore.gone[id]) (d.out ||= []).push(i)          // out for the season: said by his name
    })
    if (held(season)) { for (const s of stats) if (s.source === TAB || s.source === WHOLE) (d.wh ||= {})[s.key] = 'These numbers failed a check overnight, so they are held back until they pass.'; continue }
    const S = seasonOf(season)
    if (!S.ranks) {
      d.xp = { ...d.xp, salary: d.id.map((_, i) => i), capshare: d.id.map((_, i) => i) }
      for (const s of stats) if (s.sub === 'Per $1M') (d.wh ||= {})[s.key] = `Only ${S.pool.length} salaries are on file for ${season}, too few to compare.`
      continue
    }
    if (live && fore && fore.terms && fore.season === season && !fore.hold && !fore.wait) for (const [id, w] of Object.entries(SP.wholeDeals(S, fore).by)) {
      const i = at.get(id)
      if (i == null || w.none) continue
      put('dealedge', i, Math.round(w.edge)); put('dealnet', i, Math.round(w.net)); put('dealworth', i, Math.round(w.worth))
      if (SP.thin(fore, id)) for (const k of ['dealedge', 'dealnet', 'dealworth']) low(k, i)
    }
    const year = S.pool.some((r) => r.worth != null) ? SP.oneSeason(S, live ? fore : null, 0).by : {}
    const paid = S.all.map((r) => [r, at.get(r.id)]).filter(([r, i]) => i != null && r.pay >= model.floor)
    for (const [r, i] of paid) {
      if (r.worth == null) continue
      if (r.full != null && !r.fullLow) { put('worthfull', i, Math.round(r.full * S.cap)); put('yearnet', i, Math.round((r.full - r.pay) * S.cap)); if (year[r.id]) put('yearedge', i, Math.round(year[r.id].edge)) }
      if (r.level && r.level.rank) put('addpg', i, +r.level.game.toFixed(2))
      if (r.title) put('titleodds', i, +(100 * r.title.odds).toFixed(2))
      if (r.home && r.home.rank) put('homeodds', i, +(100 * r.home.odds).toFixed(2))
      if (r.gp < 0.6 * r.g) for (const k of [...(r.full != null && !r.fullLow ? ['worthfull', 'yearnet', ...(year[r.id] ? ['yearedge'] : [])] : []), ...(r.title ? ['titleodds'] : []), ...(r.level && r.level.rank ? ['addpg'] : []), ...(r.home && r.home.rank ? ['homeodds'] : [])]) low(k, i)
    }
    for (const m of paidStats) {
      const T = SP.perMillion(S, m.key), k = 'pm_' + m.key
      if (!T.any) continue
      for (const [r, i] of paid) {
        const x = T.by[r.id]
        if (!x || x.total == null || !r.gp) continue
        put(k, i, four(x.per), own)
        // a loss ranks behind every gain by its size, not by how little he was paid for it
        if (x.total < 0) ((own.ord ||= {})[k] ||= new Array(n).fill(null))[i] = four(x.order)
        if (r.gp < Math.min(10, 0.35 * r.g)) low(k, i, own)
      }
    }
    if (Object.keys(own.v).length) more[season] = own
  }
  for (const [season, own] of Object.entries(more)) files[`player/${season}.per1m.json.gz`] = own
  if (Object.keys(more).length) entity.more = { prefix: 'pm_', name: 'per1m', seasons: Object.keys(more) }
  entity.stats.push(...stats.filter((s) => entity.seasons.some((q) => files[`player/${q}.json.gz`]?.v[s.key] || more[q]?.v[s.key])))
  entity.groups.con = MONEY_GROUP
  const has = (k) => entity.stats.some((s) => s.key === k)
  entity.presets.push(...PRESETS.filter((p) => [p.rank, ...p.cols].every(has)))
  entity.charts.push(...CHARTS.filter((c) => has(c[0]) && has(c[1])))
  return entity
}

// ---- teams --------------------------------------------------------------------------------

export const TEAM_SOURCE = 'WCE team payrolls (Contract tab and GM Savant): salaries on file, dead money included'
export const TEAM_MONEY = [['payroll', 'usd'], ['payshare', 'pct1'], ['overtax', 'usds'], ['taxbill', 'usd'], ['deadcap', 'usd', 'live'], ['payperwin', 'usd']]
  .map(([key, unit, since = '']) => ({ key, unit, since, label: GUIDE.TEAM[key].label, what: GUIDE.TEAM[key].what, formula: GUIDE.TEAM[key].how, use: GUIDE.TEAM[key].use, not: GUIDE.TEAM[key].not }))

/* {season: {team: {payroll, ...}}} for the seasons asked for. */
export function teamMoney({ publicDir, seasons, records }) {
  const dir = path.join(publicDir, '..', 'pipeline', 'basketball', 'contracts', 'data')
  const old = json(dir, 'team_payroll_history.json').teams, nowFile = readdirSync(dir).filter((f) => /^team_payroll_\d{4}_\d\d\.json$/.test(f)).sort().pop(), now = json(dir, nowFile)
  const lines = json(publicDir, 'contracts', 'thresholds.json')
  const out = {}
  for (const s of seasons) {
    const T = lines.seasons[s], live = s === now.season
    out[s] = {}
    for (const [team, { w, gp }] of Object.entries(records[s])) {
      const t = live ? now.teams[team] : old[`${s}|${team}`]
      if (!t || !T || !T.salary_cap.value || (live ? !t.complete : t.coverage !== 'complete') || !(t.team_salary > 0)) continue
      const over = T.tax_level.value ? (live ? t.team_salary : t.tax_team_salary) - T.tax_level.value : null
      out[s][team] = { payroll: t.team_salary, payshare: +((100 * t.team_salary) / T.salary_cap.value).toFixed(1), overtax: over, taxbill: live || over == null ? null : over <= 0 ? 0 : t.tax_bill, deadcap: live ? t.dead_money : null,
        payperwin: w ? Math.round((t.team_salary * Math.min(1, live ? gp / 82 : 1)) / w) : null }
    }
  }
  return out
}
